#!/usr/bin/env python3
"""Compare two perf_harness.py results files (OpenGL versus Vulkan).

Usage:
  python tools/perf_compare.py \
      --opengl target/perf-baseline-opengl/results.json \
      --vulkan target/perf-baseline-vulkan/results.json \
      --out target/perf-baseline-comparison.md

The ratio is Vulkan divided by OpenGL: below 1.0 means Vulkan is cheaper,
above 1.0 means it is more expensive, for the same build, fixtures, window
size and run count.
"""

import argparse
import json
import os


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def median(entry, key):
    return entry[key]["median"]


def ratio(vulkan, opengl):
    return vulkan / opengl if opengl else float("inf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opengl", required=True)
    parser.add_argument("--vulkan", required=True)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    gl = load(args.opengl)
    vk = load(args.vulkan)

    if gl["backend"] != "OpenGl" or vk["backend"] != "Vulkan":
        raise SystemExit(
            f"unexpected backends: opengl file says {gl['backend']}, "
            f"vulkan file says {vk['backend']}"
        )

    gl_static = {entry["fixture"]: entry for entry in gl["static"]}
    vk_static = {entry["fixture"]: entry for entry in vk["static"]}
    fixtures = [name for name in gl_static if name in vk_static]

    lines = [
        "# OpenGL vs Vulkan baseline",
        "",
        f"servoshell: `{gl.get('servoshell', '') or vk.get('servoshell', '')}`",
        f"window: {gl['size']}, runs: {gl['runs']}, steady: {gl['duration_s']:g}s",
        "",
        "Startup includes the `--output` readback, so it is not pure rendering.",
        "CPU is summed across Servo processes. Ratio is Vulkan / OpenGL.",
        "",
        "| fixture | wall ms GL | wall ms VK | ratio | cpu ms GL | cpu ms VK | ratio | RSS MB GL | RSS MB VK | ratio |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name in fixtures:
        g = gl_static[name]
        v = vk_static[name]
        lines.append(
            "| {name} | {gw:.1f} | {vw:.1f} | {wr:.2f} | "
            "{gc:.1f} | {vc:.1f} | {cr:.2f} | {gr:.1f} | {vr:.1f} | {rr:.2f} |".format(
                name=name,
                gw=median(g, "wall_ms"),
                vw=median(v, "wall_ms"),
                wr=ratio(median(v, "wall_ms"), median(g, "wall_ms")),
                gc=median(g, "cpu_ms"),
                vc=median(v, "cpu_ms"),
                cr=ratio(median(v, "cpu_ms"), median(g, "cpu_ms")),
                gr=median(g, "peak_rss_mb"),
                vr=median(v, "peak_rss_mb"),
                rr=ratio(median(v, "peak_rss_mb"), median(g, "peak_rss_mb")),
            )
        )

    if gl["steady"] and vk["steady"]:
        g = gl["steady"][0]
        v = vk["steady"][0]
        gc = g["cpu_pct"]["median"]
        vc = v["cpu_pct"]["median"]
        lines += [
            "",
            "| steady fixture | cpu % GL | cpu % VK | ratio | RSS MB GL | RSS MB VK |",
            "| --- | --- | --- | --- | --- | --- |",
            "| {name} | {gc:.1f} | {vc:.1f} | {cr:.2f} | {gr:.1f} | {vr:.1f} |".format(
                name=v["fixture"],
                gc=gc,
                vc=vc,
                cr=ratio(vc, gc),
                gr=g["peak_rss_mb"]["median"],
                vr=v["peak_rss_mb"]["median"],
            ),
        ]

    report = "\n".join(lines) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(report)
    print(report)
    if args.out:
        print(f"comparison: {args.out}")


if __name__ == "__main__":
    main()
