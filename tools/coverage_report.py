#!/usr/bin/env python3
"""Static rendering coverage of the Vulkan compositor against the OpenGL one.

For every fixture under ``tools/coverage/`` the report renders the page twice
with the same servoshell, once with the OpenGL compositor (the reference) and
once with the Vulkan compositor selected by ``dom_vulkan_compositor_enabled``,
and measures the difference between the two captures.

The report prints, for every fixture, whether the captures are byte-identical,
the largest channel difference, the fraction of pixels that differ at all and
the mean channel difference. A fixture is a failure only when its difference is
outside its tolerance.

Profiles scope the tolerance to one documented cause:

  strict             byte-identical output is required.
  one-level          at most one level per channel may differ; no pixel may
                     differ by more, and the mean stays tiny. Sampling and
                     blending round the last bit differently in the two
                     rasterisers, which is 1 LSB and never more.
  gradient-rounding  same 1-LSB bound, but the fraction of the page that may
                     carry it is larger and the mean is looser, because a
                     dithered gradient covers a large area.
  filter-rounding    filters (blur, colour matrices) may round up to three
                     levels; anything above three is a failure.
  subpixel-text      text is allowed to differ inside glyphs, because the wgpu
                     backend reports no dual-source blending and WebRender thus
                     cannot use subpixel text antialiasing on Vulkan. This is a
                     known capability gap, not a bug of the bridge: the same
                     page rendered with subpixel antialiasing disabled on both
                     backends is the ``text-grayscale`` fixture and matches.

Requirements: a servoshell built with the ``vulkan`` feature on a
Vulkan-capable machine, a desktop session (headless servoshell renders with
software only) and Pillow.

Usage:
  python tools/coverage_report.py [--servoshell ...] [--size 800x600] \
      [--output-dir out/coverage] [--only text,svg] [--json-out out/coverage.json]
"""

import argparse
import json
import os
import subprocess
import sys

CAUSE_ONE_LEVEL = "sampling and blending round the last bit differently"
CAUSE_GRADIENT = "a dithered gradient rounds the last bit differently over a large area"
CAUSE_FILTER = "a blur or a colour matrix rounds up to three levels differently"
CAUSE_SUBPIXEL_TEXT = (
    "the wgpu backend reports no dual-source blending, so WebRender cannot use "
    "subpixel text antialiasing on Vulkan"
)

PROFILES = {
    # name: (max channel delta, max fraction above it, max mean delta)
    "strict": (0, 0.0, 0.0),
    "one-level": (1, 0.05, 0.02),
    "gradient-rounding": (1, 0.05, 0.5),
    "filter-rounding": (3, 0.001, 0.05),
    "subpixel-text": (0, 0.10, 5.0),
}

FIXTURES = [
    {
        "name": "flat",
        "page": "flat.html",
        "expectation": "exact",
        "profile": "strict",
    },
    {
        "name": "colors",
        "page": "colors.html",
        "expectation": "exact",
        "profile": "strict",
    },
    {
        "name": "images",
        "page": "images.html",
        "expectation": "exact",
        "profile": "one-level",
        "note": CAUSE_ONE_LEVEL,
    },
    {
        "name": "svg",
        "page": "svg.html",
        "expectation": "exact",
        "profile": "one-level",
        "note": CAUSE_ONE_LEVEL,
    },
    {
        "name": "transforms",
        "page": "transforms.html",
        "expectation": "exact",
        "profile": "one-level",
        "note": CAUSE_ONE_LEVEL,
    },
    {
        "name": "blend",
        "page": "blend.html",
        "expectation": "exact",
        "profile": "one-level",
        "note": CAUSE_ONE_LEVEL,
    },
    {
        "name": "filters",
        "page": "filters.html",
        "expectation": "exact",
        "profile": "filter-rounding",
        "note": CAUSE_FILTER,
    },
    {
        "name": "gradients",
        "page": "gradients.html",
        "expectation": "exact",
        "profile": "gradient-rounding",
        "note": CAUSE_GRADIENT,
    },
    {
        "name": "scrolled",
        "page": "scrolled.html",
        "expectation": "exact",
        "profile": "strict",
        "note": "the page scrolls to a fixed offset on load",
    },
    {
        "name": "text-grayscale",
        "page": "text.html",
        "expectation": "exact",
        "profile": "one-level",
        "prefs": ["gfx_subpixel_text_antialiasing_enabled=false"],
        "note": CAUSE_ONE_LEVEL,
    },
    {
        "name": "text",
        "page": "text.html",
        "expectation": "documented",
        "profile": "subpixel-text",
        "note": CAUSE_SUBPIXEL_TEXT,
    },
]


def capture(tool, page, size, servoshell, output, prefs, timeout):
    command = [
        sys.executable,
        tool,
        "capture",
        "--headed",
        "--page",
        page,
        "--size",
        size,
        "--servoshell",
        servoshell,
        "--output",
        output,
        "--timeout",
        str(timeout),
    ]
    for pref in prefs:
        command += ["--pref", pref]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)


def compare(tool, reference, candidate, max_channel_delta, max_diff_fraction, max_mean_delta):
    command = [
        sys.executable,
        tool,
        "compare",
        "--reference",
        reference,
        "--candidate",
        candidate,
        "--max-channel-delta",
        str(max_channel_delta),
        "--max-diff-fraction",
        str(max_diff_fraction),
        "--max-mean-delta",
        str(max_mean_delta),
        "--json",
    ]
    completed = subprocess.run(
        command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return json.loads(completed.stdout.decode("utf-8")), completed.returncode == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servoshell", default="target/release/servoshell.exe")
    parser.add_argument("--size", default="800x600")
    parser.add_argument("--output-dir", default="out/coverage")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--only",
        default=None,
        help="comma-separated fixture names to run (default: all)",
    )
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    tool = os.path.join(here, "capture_compare.py")
    coverage_dir = os.path.join(here, "coverage")
    os.makedirs(args.output_dir, exist_ok=True)

    wanted = set(args.only.split(",")) if args.only else None
    fixtures = [f for f in FIXTURES if wanted is None or f["name"] in wanted]
    if not fixtures:
        raise SystemExit("no fixture selected by --only")

    report = []
    failed = 0
    for fixture in fixtures:
        page = os.path.join(coverage_dir, fixture["page"])
        prefs = fixture.get("prefs", [])
        gl_image = os.path.join(args.output_dir, f"{fixture['name']}-gl.png")
        vk_image = os.path.join(args.output_dir, f"{fixture['name']}-vulkan.png")
        capture(tool, page, args.size, args.servoshell, gl_image, prefs, args.timeout)
        capture(
            tool,
            page,
            args.size,
            args.servoshell,
            vk_image,
            prefs + ["dom_vulkan_compositor_enabled=true"],
            args.timeout,
        )

        # The observation is always strict, so that the report shows how much
        # of the page differs at all, whatever tolerance the fixture has.
        observed, _ = compare(tool, gl_image, vk_image, *PROFILES["strict"])
        _, inside_tolerance = compare(
            tool, gl_image, vk_image, *PROFILES[fixture["profile"]]
        )

        exact = bool(observed.get("byte_identical"))
        if not inside_tolerance:
            verdict = "FAIL"
            failed += 1
        elif exact:
            verdict = "exact"
        else:
            verdict = "within"
        entry = {
            "name": fixture["name"],
            "expectation": fixture["expectation"],
            "profile": fixture["profile"],
            "verdict": verdict,
            "byte_identical": exact,
            "max_channel_delta": observed.get("max_channel_delta"),
            "diff_fraction": observed.get("diff_fraction"),
            "mean_abs_delta": observed.get("mean_abs_delta"),
            "diff_bbox": observed.get("diff_bbox"),
        }
        if "note" in fixture:
            entry["note"] = fixture["note"]
        report.append(entry)

    width = max(len(entry["name"]) for entry in report)
    header = (
        f"{'fixture':<{width}}  {'verdict':<8} {'exact':<5} "
        f"{'max_d':>5} {'differs':>8} {'mean':>8}  {'profile':<16} note"
    )
    print(header)
    print("-" * len(header))
    for entry in report:
        note = entry.get("note", "")
        if entry["verdict"] == "FAIL":
            note = f"outside the {entry['profile']} tolerance"
        print(
            f"{entry['name']:<{width}}  {entry['verdict']:<8} "
            f"{str(entry['byte_identical']):<5} "
            f"{entry['max_channel_delta']:>5} "
            f"{entry['diff_fraction'] * 100:>7.3f}% "
            f"{entry['mean_abs_delta']:>8.4f}  "
            f"{entry['profile']:<16} {note}"
        )

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")

    print()
    print(f"captures: {args.output_dir}")
    if failed:
        raise SystemExit(f"{failed} fixture(s) outside their tolerance")
    print("every fixture is inside its documented expectation")


if __name__ == "__main__":
    main()