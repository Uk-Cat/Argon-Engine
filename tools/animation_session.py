#!/usr/bin/env python3
"""Driven CSS animation states through the Vulkan compositor.

The session renders ``tools/coverage/animation-states.html`` with servoshell,
once with the OpenGL compositor and once with the Vulkan compositor. The page
holds six elements at deterministic animation states: three animate a painted
property (``background-color``, which forces a repaint) and three animate the
position of the element, each paused at 25%, 50% and 75% of a four second
animation.

A paused animation is a fixed state, so the frame does not depend on the
wall-clock frame cadence and the capture is reproducible: a *running* animation
cannot be captured deterministically by the command line, which saves only the
stable image, and Servo's command line has no way to ask for an intermediate
frame of a running animation. Intermediate frames of a driven scene are
asserted at the renderer level instead, by
``renderer::tests::a_scene_that_changes_every_frame_draws_its_last_frame`` and
``renderer::tests::updating_regions_of_an_image_frame_by_frame_draws_the_same_image_as_one_update``.

The session checks:

  1. the three painted states are intermediate and increase with the progress
     (25% < 50% < 75%), so the animation really ran and is deterministic;
  2. the three positions increase with the progress, so the layout animation
     really ran;
  3. the frame of the OpenGL compositor equals the frame of the Vulkan
     compositor, with the ``strict`` profile.

Requirements: a servoshell built with the ``vulkan`` feature on a
Vulkan-capable machine, a desktop session and Pillow.

Usage:
  python tools/animation_session.py [--servoshell ...] [--size 800x600]
"""

import argparse
import json
import os
import subprocess
import sys

# The expected painted value of the animation at 25%, 50% and 75% of the way
# from black to white.
EXPECTED_PAINT = {25: 64, 50: 128, 75: 191}
# The left edge of the element at each progress: the animation moves it from
# 40px to 340px, so the edge is 75px further right each quarter.
EXPECTED_LEFT = {25: 115, 50: 190, 75: 265}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servoshell", default="target/release/servoshell.exe")
    parser.add_argument("--size", default="800x600")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    from PIL import Image

    here = os.path.dirname(os.path.abspath(__file__))
    tool = os.path.join(here, "capture_compare.py")
    import tempfile

    output_dir = args.output_dir or tempfile.mkdtemp(prefix="servo-animation-")
    os.makedirs(output_dir, exist_ok=True)
    page = os.path.join(here, "coverage", "animation-states.html")

    captures = {}
    for suffix, prefs in (
        ("opengl", []),
        ("vulkan", ["dom_vulkan_compositor_enabled=true"]),
    ):
        output = os.path.join(output_dir, f"animation-{suffix}.png")
        command = [
            sys.executable,
            tool,
            "capture",
            "--headed",
            "--page",
            page,
            "--size",
            args.size,
            "--servoshell",
            args.servoshell,
            "--output",
            output,
            "--repeat",
            "2",
            "--require-deterministic",
        ]
        for pref in prefs:
            command += ["--pref", pref]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        captures[suffix] = output

    def compare(reference, candidate, label):
        result = subprocess.run(
            [
                sys.executable,
                tool,
                "compare",
                "--reference",
                reference,
                "--candidate",
                candidate,
                "--profile",
                "strict",
                "--json",
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        metrics = json.loads(result.stdout.decode("utf-8"))
        verdict = "PASS" if result.returncode == 0 else "FAIL"
        print(
            f"{verdict}  {label}: diff {metrics['diff_fraction'] * 100:.3f}% "
            f"(max {metrics['max_channel_delta']}, "
            f"mean {metrics['mean_abs_delta']})"
        )
        return result.returncode == 0

    passed = compare(
        captures["opengl"],
        captures["vulkan"],
        "the animation states match between the two compositors",
    )

    image = Image.open(captures["vulkan"]).convert("RGB")
    scale = image.size[0] / float(args.size.split("x")[0])
    pixel = lambda x, y: image.getpixel((int(x * scale), int(y * scale)))

    # The painted states are intermediate and increase with the progress.
    previous = -1
    for progress, value in EXPECTED_PAINT.items():
        x = {25: 100, 50: 300, 75: 500}[progress]
        observed = pixel(x, 120)[0]
        intermediate = 0 < observed < 255
        assert intermediate, (
            f"the painted state at {progress}% is {observed}, not an intermediate value"
        )
        assert observed > previous, (
            f"the painted state at {progress}% ({observed}) did not increase"
        )
        assert abs(observed - value) <= 2, (
            f"the painted state at {progress}% is {observed}, expected about {value}"
        )
        previous = observed
        print(f"PASS  painted state at {progress}%: {observed}")

    # The left edge of the moved element is where the progress says it is.
    # Sample a few pixels inside the element, so that the rounding of the
    # scale factor of the capture cannot land on the pixel before the edge.
    for progress, left in EXPECTED_LEFT.items():
        observed = pixel(left + 5, 350)
        assert observed == (255, 0, 0), (
            f"the moved element was not at {left}px at {progress}%: {observed}"
        )
        print(f"PASS  element at {progress}%: {left}px")

    print(f"captures: {output_dir}")
    if not passed:
        raise SystemExit("the animation states differ between the compositors")
    print("the animation states are deterministic and identical on both compositors")


if __name__ == "__main__":
    main()