#!/usr/bin/env python3
"""Measure OpenGL versus Vulkan rendering cost with identical builds and fixtures.

This is the P4.3.5 baseline harness, not an optimization. It produces a
repeatable, backend-verified comparison and a report that separates startup
(load + first stable frame + the readback that `--output`/`-x` performs) from
steady-state animation cost (CPU only, no capture).

Two preconditions run before any measurement and abort the whole session if they
fail:

  * The effective backend in the servoshell log matches the requested one. A
    plain `cargo build -p servoshell` is OpenGL-only, so a "Vulkan" run on such
    a binary silently measures OpenGL. This check makes that impossible.
  * The flat-colour page renders the expected pixels, so a fast-but-wrong
    backend does not count as a pass.

Usage:
  python tools/perf_harness.py --compositor opengl
  python tools/perf_harness.py --compositor vulkan --runs 7

Requires: Pillow, psutil, and a servoshell built with `--features vulkan` for
the Vulkan compositor.
"""

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time

try:
    import psutil
except ImportError:  # pragma: no cover
    sys.exit("psutil is required: pip install psutil")

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.exit("Pillow is required: pip install pillow")


STATIC_FIXTURES = [
    "text.html",
    "images.html",
    "gradients.html",
    "filters.html",
    "blend.html",
    "transforms.html",
    "svg.html",
    "scrolled.html",
]

# (x fraction, y fraction, expected RGB) for tools/coverage/flat.html.
FLAT_PIXELS = [
    (0.05, 0.5, (255, 0, 0)),
    (0.5, 0.5, (0, 255, 0)),
    (0.95, 0.1, (0, 0, 255)),
]

BACKEND_RE = re.compile(r"\b(Vulkan|OpenGl)\s+backend\b")
PROFILE_RE = re.compile(
    r"\[FRAMEPROF\] frames=(\d+) update_ms=([\d.]+) render_ms=([\d.]+) "
    r"readback_ms=([\d.]+) present_ms=([\d.]+) readback_mb=([\d.]+) "
    r"readback_phys_mb=([\d.]+) readback_size=(\d+)x(\d+)"
)
PROFILE_FIELDS = (
    "update_ms",
    "render_ms",
    "readback_ms",
    "present_ms",
    "readback_mb",
    "readback_phys_mb",
)


def last_profile(log_text):
    """Return the last per-frame stage sample, or None if profiling was off."""
    matches = PROFILE_RE.findall(log_text)
    if not matches:
        return None
    frames, *values = matches[-1]
    *numbers, width, height = values
    sample = {"frames": int(frames), "readback_size": f"{width}x{height}"}
    for field, value in zip(PROFILE_FIELDS, numbers):
        sample[field] = float(value)
    return sample


def file_url(path):
    return "file:///" + os.path.abspath(path).replace("\\", "/")


def effective_backend(log_text):
    match = BACKEND_RE.search(log_text)
    return match.group(1) if match else None


def read_text(path):
    try:
        with open(path, "rb") as handle:
            return handle.read().decode("utf-8", "replace")
    except OSError:
        return ""


def tree_usage(process):
    """Return (cumulative_cpu_seconds, resident_bytes) for the process tree."""
    cpu = 0.0
    rss = 0
    try:
        processes = [process] + process.children(recursive=True)
    except psutil.Error:
        processes = [process]
    for item in processes:
        try:
            times = item.cpu_times()
            cpu += times.user + times.system
            rss += item.memory_info().rss
        except psutil.Error:
            pass
    return cpu, rss


def run_measured(command, cwd, log_path, duration=None, profile=False):
    """Run a command, polling the process tree for CPU and peak RSS.

    With ``duration`` the process is terminated after that many seconds
    (steady-state). Without it the command is expected to exit on its own
    (startup, where ``-x`` exits after a stable frame).

    ``profile`` enables the in-tree per-frame stage timers (WR_FRAME_PROFILE).
    That adds overhead, so use it for attribution, not for the CPU baseline.
    """
    cpu = 0.0
    peak_rss = 0
    env = dict(os.environ)
    env.setdefault("RUST_LOG", "info")
    if profile:
        env["WR_FRAME_PROFILE"] = "1"
    with open(log_path, "wb") as log:
        process = psutil.Popen(
            command,
            cwd=cwd,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
        )
        start = time.perf_counter()
        try:
            if duration is None:
                while process.poll() is None:
                    sample_cpu, sample_rss = tree_usage(process)
                    cpu = max(cpu, sample_cpu)
                    peak_rss = max(peak_rss, sample_rss)
                    time.sleep(0.05)
                wall = time.perf_counter() - start
            else:
                deadline = start + duration
                while time.perf_counter() < deadline and process.poll() is None:
                    sample_cpu, sample_rss = tree_usage(process)
                    cpu = max(cpu, sample_cpu)
                    peak_rss = max(peak_rss, sample_rss)
                    time.sleep(0.05)
                wall = time.perf_counter() - start
                try:
                    for child in process.children(recursive=True):
                        child.terminate()
                except psutil.Error:
                    pass
                process.terminate()
                try:
                    process.wait(timeout=10)
                except psutil.TimeoutExpired:
                    process.kill()
                    process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    log_text = read_text(log_path)
    return {
        "wall_s": wall,
        "cpu_s": cpu,
        "peak_rss_mb": peak_rss / (1024 * 1024),
        "log": log_text,
        "stages": last_profile(log_text),
    }


def aggregate(samples, key):
    values = [sample[key] for sample in samples]
    return {
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def scale(summary, factor):
    return {key: value * factor for key, value in summary.items()}


def format_spread(summary):
    return f"{summary['median']:.1f} [{summary['min']:.1f}-{summary['max']:.1f}]"


def format_ms3(summary):
    return f"{summary['median']:.3f} [{summary['min']:.3f}-{summary['max']:.3f}]"


STAGE_LABELS = {
    "update_ms": "update (WebRender)",
    "render_ms": "render (WebRender encode+submit)",
    "readback_ms": "readback (GPU->CPU)",
    "present_ms": "present (CPU upload)",
    "readback_mb": "readback volume, logical (MB/frame)",
    "readback_phys_mb": "readback volume, physical (MB/frame)",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--servoshell", default="target/release/servoshell.exe")
    parser.add_argument("--compositor", choices=("opengl", "vulkan"), default="opengl")
    parser.add_argument("--runs", type=int, default=5, help="repetitions per fixture")
    parser.add_argument("--duration", type=float, default=5.0, help="steady-state seconds per run")
    parser.add_argument("--size", default="800x600")
    parser.add_argument("--coverage", default="tools/coverage")
    parser.add_argument("--steady-fixture", default="tools/perf/fixtures/animation-loop.html")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--json", default=None, help="write the raw results to this JSON path")
    parser.add_argument("--skip-static", action="store_true")
    parser.add_argument("--skip-steady", action="store_true")
    parser.add_argument(
        "--profile",
        action="store_true",
        help="enable per-frame stage timers (WR_FRAME_PROFILE; adds overhead, use for attribution only)",
    )
    args = parser.parse_args()

    servoshell = os.path.abspath(args.servoshell)
    if not os.path.exists(servoshell):
        sys.exit(f"servoshell not found: {servoshell}")
    cwd = os.path.dirname(servoshell)

    output_dir = os.path.abspath(args.output_dir or tempfile.mkdtemp(prefix="servo-perf-"))
    os.makedirs(output_dir, exist_ok=True)
    prefs = ["dom_vulkan_compositor_enabled=true"] if args.compositor == "vulkan" else []
    expected = "Vulkan" if args.compositor == "vulkan" else "OpenGl"
    pref_args = [f"--pref={pref}" for pref in prefs]
    size_arg = f"--window-size={args.size}"

    # --- Precondition 1: effective backend. -------------------------------
    probe_png = os.path.join(output_dir, "probe.png")
    probe_log = os.path.join(output_dir, "probe.log")
    run_measured(
        [servoshell, size_arg, "-x", "-o", probe_png, *pref_args, file_url(os.path.join(args.coverage, "flat.html"))],
        cwd,
        probe_log,
    )
    log_text = read_text(probe_log)
    actual = effective_backend(log_text)
    if actual is None:
        sys.exit("could not find the backend line in the servoshell log:\n" + log_text[-2000:])
    if actual != expected:
        hint = ""
        if "still builds the OpenGL device" in log_text:
            hint = "\nThe binary was built without `--features vulkan`."
        sys.exit(
            f"requested the {expected} backend but servoshell used {actual}.{hint}\n"
            + log_text[-2000:]
        )

    # --- Precondition 2: correctness of the flat page. --------------------
    if not os.path.exists(probe_png):
        sys.exit("the probe screenshot was not written; cannot verify correctness")
    image = Image.open(probe_png).convert("RGB")
    for fx, fy, expected_rgb in FLAT_PIXELS:
        x = min(image.size[0] - 1, int(fx * image.size[0]))
        y = min(image.size[1] - 1, int(fy * image.size[1]))
        got = image.getpixel((x, y))
        if got != expected_rgb:
            sys.exit(f"flat page pixel at ({fx},{fy}) was {got}, expected {expected_rgb}")
    print(f"precondition: backend={actual}, flat page pixels correct")

    results = {
        "compositor": args.compositor,
        "backend": actual,
        "size": args.size,
        "runs": args.runs,
        "duration_s": args.duration,
        "static": [],
        "steady": [],
    }

    # --- Static startup cost (load + first stable frame + readback). ------
    if not args.skip_static:
        for fixture in STATIC_FIXTURES:
            path = os.path.join(args.coverage, fixture)
            if not os.path.exists(path):
                print(f"skip {fixture}: missing")
                continue
            samples = []
            for index in range(args.runs):
                png = os.path.join(output_dir, f"static-{fixture}-{index}.png")
                log = os.path.join(output_dir, f"static-{fixture}-{index}.log")
                samples.append(
                    run_measured(
                        [servoshell, size_arg, "-x", "-o", png, *pref_args, file_url(path)],
                        cwd,
                        log,
                    )
                )
            entry = {
                "fixture": fixture,
                "mode": "startup+capture",
                "wall_ms": scale(aggregate(samples, "wall_s"), 1000.0),
                "cpu_ms": scale(aggregate(samples, "cpu_s"), 1000.0),
                "peak_rss_mb": aggregate(samples, "peak_rss_mb"),
            }
            results["static"].append(entry)

    # --- Steady-state cost (continuous animation, no capture). ------------
    if not args.skip_steady:
        steady_path = os.path.join(os.getcwd(), args.steady_fixture)
        if not os.path.exists(steady_path):
            print(f"skip steady: missing {steady_path}")
        else:
            samples = []
            for index in range(args.runs):
                log = os.path.join(output_dir, f"steady-{index}.log")
                samples.append(
                    run_measured(
                        [servoshell, size_arg, *pref_args, file_url(steady_path)],
                        cwd,
                        log,
                        duration=args.duration,
                        profile=args.profile,
                    )
                )
            entry = {
                "fixture": os.path.basename(args.steady_fixture),
                "mode": f"steady {args.duration:g}s (no capture)",
                "cpu_pct": {
                    "median": statistics.median([s["cpu_s"] / args.duration * 100 for s in samples]),
                    "min": min(s["cpu_s"] / args.duration * 100 for s in samples),
                    "max": max(s["cpu_s"] / args.duration * 100 for s in samples),
                },
                "peak_rss_mb": aggregate(samples, "peak_rss_mb"),
            }
            stage_samples = [s["stages"] for s in samples if s.get("stages")]
            if stage_samples:
                entry["stages"] = {
                    field: {
                        "median": statistics.median(s[field] for s in stage_samples),
                        "min": min(s[field] for s in stage_samples),
                        "max": max(s[field] for s in stage_samples),
                    }
                    for field in PROFILE_FIELDS
                }
                entry["stage_frames"] = int(
                    statistics.median(s["frames"] for s in stage_samples)
                )
                entry["readback_size"] = stage_samples[0].get("readback_size")
            results["steady"].append(entry)

    # --- Report. ----------------------------------------------------------
    lines = [
        f"# Performance baseline: {args.compositor} ({actual})",
        "",
        f"servoshell: `{servoshell}`",
        f"window: {args.size}, runs: {args.runs}, steady duration: {args.duration:g}s",
        "",
        "Startup numbers are load + first stable frame + the `--output` readback;",
        "they are not pure rendering time. Steady numbers are CPU over the",
        "animation loop with no capture. CPU % is summed across Servo's",
        "processes, so 100% is one core. GPU time is not instrumented yet.",
        "",
        "| fixture | mode | wall ms (med [min-max]) | cpu ms (med [min-max]) | peak RSS MB (med [min-max]) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in results["static"]:
        lines.append(
            f"| {entry['fixture']} | {entry['mode']} | "
            f"{format_spread(entry['wall_ms'])} | {format_spread(entry['cpu_ms'])} | "
            f"{format_spread(entry['peak_rss_mb'])} |"
        )
    for entry in results["steady"]:
        lines.append(
            f"| {entry['fixture']} | {entry['mode']} | - | "
            f"{format_spread(entry['cpu_pct'])}% | {format_spread(entry['peak_rss_mb'])} |"
        )
    for entry in results["steady"]:
        if "stages" not in entry:
            continue
        lines += [
            "",
            f"### Per-frame stages: {entry['fixture']}",
            "",
            f"Profiled run (WR_FRAME_PROFILE, ~{entry['stage_frames']} frames, "
            f"readback {entry.get('readback_size', '?')}). Includes profiler overhead, "
            "so use for attribution, not throughput. GPU execution time is not measured "
            "(timestamp queries not implemented).",
            "",
            "| stage | per frame (med [min-max]) |",
            "| --- | --- |",
        ]
        for field in PROFILE_FIELDS:
            lines.append(f"| {STAGE_LABELS[field]} | {format_ms3(entry['stages'][field])} |")
    report = "\n".join(lines) + "\n"
    report_path = os.path.join(output_dir, "report.md")
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(report)
    print()
    print(report)
    print(f"report: {report_path}")

    json_path = os.path.abspath(args.json) if args.json else os.path.join(output_dir, "results.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)
    print(f"json:   {json_path}")


if __name__ == "__main__":
    main()
