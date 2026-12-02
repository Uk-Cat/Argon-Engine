#!/usr/bin/env python3
"""Deterministic capture and tolerant image comparison for the Vulkan port.

P0-5 policy: captures are byte-identical run-to-run on one machine/driver, but
are compared across machines/drivers with documented pixel tolerances instead
of byte equality.

Comparison policy (two gates, standard perceptual-diff semantics):
  1. no more than `max_diff_fraction` of pixels may have any channel delta
     greater than `max_channel_delta`;
  2. the mean absolute channel delta over all pixels must not exceed
     `max_mean_delta`.
The `strict` profile uses (0, 0.0, 0.0), so it reduces to exact pixel equality.
`max_channel_delta` is a per-pixel tolerance, not a hard cap: a handful of
antialiased edge pixels differing by 255 is acceptable as long as gates 1-2 hold.


Usage:
  python tools/capture_compare.py capture --page <path-or-url> --size 1024x768 \
      --output out.png [--repeat 3] [--servoshell target/release/servoshell.exe] [--json]
  python tools/capture_compare.py compare --reference a.png --candidate b.png \
      [--profile strict|cross-driver|cross-machine] [--json]
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

PROFILES = {
    "strict": {"max_channel_delta": 0, "max_diff_fraction": 0.0, "max_mean_delta": 0.0},
    "cross-driver": {"max_channel_delta": 3, "max_diff_fraction": 0.002, "max_mean_delta": 0.5},
    "cross-machine": {"max_channel_delta": 6, "max_diff_fraction": 0.01, "max_mean_delta": 1.5},
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def run_capture(args):
    servoshell = os.path.abspath(args.servoshell)
    if not os.path.isfile(servoshell):
        raise SystemExit(f"servoshell not found: {servoshell}")
    if not (args.size and "x" in args.size):
        raise SystemExit("--size must be WIDTHxHEIGHT, e.g. 1024x768")

    page = args.page
    if os.path.isfile(page):
        page = "file:///" + os.path.abspath(page).replace("\\", "/")

    workdir = os.path.dirname(os.path.abspath(args.output)) or "."
    os.makedirs(workdir, exist_ok=True)

    runs = []
    tempdir = tempfile.mkdtemp(prefix="servo-capture-")
    try:
        for index in range(args.repeat):
            target = args.output if index == 0 else os.path.join(
                tempdir, f"run-{index}.png"
            )
            if os.path.exists(target):
                os.remove(target)
            command = [
                servoshell,
                *([] if args.headed else ["-z"]),
                "-x",
                f"--output={os.path.abspath(target)}",
                f"--window-size={args.size}",
                *[f"--pref={pref}" for pref in getattr(args, "prefs", [])],
                *args.extra_arg,
                page,
            ]
            completed = subprocess.run(
                command,
                cwd=os.path.dirname(servoshell),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=args.timeout,
            )
            if completed.returncode != 0 or not os.path.isfile(target):
                sys.stderr.write(completed.stderr.decode("utf-8", "replace"))
                raise SystemExit(
                    f"capture run {index} failed (exit {completed.returncode})"
                )
            runs.append(
                {
                    "run": index,
                    "path": target,
                    "sha256": sha256_file(target),
                    "bytes": os.path.getsize(target),
                }
            )
        first = runs[0]["sha256"]
        deterministic = all(run["sha256"] == first for run in runs[1:])
        result = {
            "page": page,
            "size": args.size,
            "runs": runs,
            "deterministic": deterministic,
            "output": os.path.abspath(args.output),
        }
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"output:        {result['output']}")
            print(f"sha256:        {first}")
            print(f"bytes:         {runs[0]['bytes']}")
            print(f"runs:          {len(runs)}")
            print(f"deterministic: {deterministic}")
        if args.require_deterministic and not deterministic:
            raise SystemExit("captures differ between runs")
    finally:
        shutil.rmtree(tempdir, ignore_errors=True)


def compare_images(args):
    try:
        from PIL import Image, ImageChops
    except ImportError:
        raise SystemExit("Pillow is required: <mach venv python> -m pip install pillow")

    profile = PROFILES[args.profile]
    max_channel_delta = args.max_channel_delta
    if max_channel_delta is None:
        max_channel_delta = profile["max_channel_delta"]
    max_diff_fraction = args.max_diff_fraction
    if max_diff_fraction is None:
        max_diff_fraction = profile["max_diff_fraction"]
    max_mean_delta = args.max_mean_delta
    if max_mean_delta is None:
        max_mean_delta = profile["max_mean_delta"]

    reference = Image.open(args.reference).convert("RGBA")
    candidate = Image.open(args.candidate).convert("RGBA")
    if reference.size != candidate.size:
        result = {
            "reference": args.reference,
            "candidate": args.candidate,
            "same_size": False,
            "reference_size": list(reference.size),
            "candidate_size": list(candidate.size),
            "passed": False,
        }
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"MISMATCH: sizes {reference.size} vs {candidate.size}")
        raise SystemExit(1)

    identical_bytes = sha256_file(args.reference) == sha256_file(args.candidate)

    diff = ImageChops.difference(reference, candidate)
    channels = diff.split()
    selected = channels[:3] if not args.include_alpha else channels
    channels_count = len(selected)
    pixels = reference.size[0] * reference.size[1]

    per_pixel_max = None
    total = 0
    max_channel = 0
    for channel in selected:
        max_channel = max(max_channel, channel.getextrema()[1])
        histogram = channel.histogram()
        total += sum(value * count for value, count in enumerate(histogram))
        per_pixel_max = (
            channel
            if per_pixel_max is None
            else ImageChops.lighter(per_pixel_max, channel)
        )

    histogram = per_pixel_max.histogram()
    exceeding = sum(histogram[max_channel_delta + 1 :])
    bbox = per_pixel_max.getbbox()

    mean_abs_delta = total / float(pixels * channels_count)
    diff_fraction = exceeding / float(pixels)

    passed = (
        diff_fraction <= max_diff_fraction
        and mean_abs_delta <= max_mean_delta
    )

    result = {
        "reference": args.reference,
        "candidate": args.candidate,
        "same_size": True,
        "size": list(reference.size),
        "byte_identical": identical_bytes,
        "profile": args.profile,
        "tolerances": {
            "max_channel_delta": max_channel_delta,
            "max_diff_fraction": max_diff_fraction,
            "max_mean_delta": max_mean_delta,
        },
        "max_channel_delta": max_channel,
        "mean_abs_delta": round(mean_abs_delta, 6),
        "pixels_exceeding_channel_delta": exceeding,
        "diff_fraction": round(diff_fraction, 8),
        "diff_bbox": list(bbox) if bbox else None,
        "passed": passed,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"size:                {tuple(result['size'])}")
        print(f"byte_identical:      {identical_bytes}")
        print(f"profile:             {args.profile}")
        print(f"max_channel_delta:   {max_channel} (tolerance {max_channel_delta})")
        print(f"mean_abs_delta:      {result['mean_abs_delta']} (allowed {max_mean_delta})")
        print(
            f"diff_fraction:       {result['diff_fraction']} (allowed {max_diff_fraction})"
        )
        print(f"diff_bbox:           {result['diff_bbox']}")
        print(f"PASS:                {passed}")
        if not passed:
            reasons = []
            if diff_fraction > max_diff_fraction:
                reasons.append("too many pixels exceed tolerance")
            if mean_abs_delta > max_mean_delta:
                reasons.append("mean delta too high")
            print("FAIL reason:         " + "; ".join(reasons))
    raise SystemExit(0 if passed else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    capture = subparsers.add_parser("capture", help="capture a page with servoshell")
    capture.add_argument("--page", required=True, help="URL or local file")
    capture.add_argument("--size", required=True, help="WIDTHxHEIGHT")
    capture.add_argument("--output", required=True, help="output PNG path")
    capture.add_argument("--repeat", type=int, default=1)
    capture.add_argument(
        "--servoshell-arg",
        action="append",
        default=[],
        dest="extra_arg",
        help="extra servoshell argument (repeatable)",
    )
    capture.add_argument(
        "--pref",
        action="append",
        default=[],
        dest="prefs",
        help="preference as name=value (repeatable)",
    )
    capture.add_argument("--servoshell", default="target/release/servoshell.exe")
    capture.add_argument(
        "--headed",
        action="store_true",
        help="run with a window instead of headless. Headless servoshell "
        "renders with software only and cannot use the Vulkan compositor.",
    )
    capture.add_argument("--timeout", type=int, default=180)
    capture.add_argument("--require-deterministic", action="store_true")
    capture.add_argument("--json", action="store_true")
    capture.set_defaults(func=run_capture)

    compare = subparsers.add_parser("compare", help="compare two PNGs")
    compare.add_argument("--reference", required=True)
    compare.add_argument("--candidate", required=True)
    compare.add_argument("--profile", choices=sorted(PROFILES), default="strict")
    compare.add_argument("--max-channel-delta", type=int)
    compare.add_argument("--max-diff-fraction", type=float)
    compare.add_argument("--max-mean-delta", type=float)
    compare.add_argument("--include-alpha", action="store_true")
    compare.add_argument("--json", action="store_true")
    compare.set_defaults(func=compare_images)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
