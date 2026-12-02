#!/usr/bin/env python3
"""End-to-end check of the Vulkan compositor of Servo.

The check renders ``tools/vulkan-e2e.html`` twice with the same servoshell:
once with the OpenGL compositor (the baseline) and once with the Vulkan
compositor selected by the ``dom_vulkan_compositor_enabled`` preference. The
two images are then compared with the ``strict`` profile, which is exact pixel
equality.

The page is made of flat colours on purpose. The Vulkan backend of WebRender
does not support subpixel text antialiasing yet, and the gradient dithering can
differ by one least significant bit; either would mask the comparison of the
compositors themselves. Those differences are recorded in ``VULKAN_PORT.md``
(Phase P4.2), not tolerated here.

Requirements:
  * a servoshell built with the ``vulkan`` feature, on a Vulkan-capable
    machine (``cargo build --release -p servoshell --features vulkan``);
  * a desktop session, because headless servoshell renders with software only;
  * Pillow (``python -m pip install pillow``).

Usage:
  python tools/vulkan_e2e.py [--servoshell target/release/servoshell.exe] \
      [--size 1024x768] [--output-dir out/]
"""

import argparse
import os
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servoshell", default="target/release/servoshell.exe")
    parser.add_argument("--size", default="1024x768", help="WIDTHxHEIGHT")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="where to keep the two captures (default: a temporary directory)",
    )
    args = parser.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    tool = os.path.join(here, "capture_compare.py")
    page = os.path.join(here, "coverage", "flat.html")
    output_dir = args.output_dir or tempfile.mkdtemp(prefix="servo-vulkan-e2e-")
    os.makedirs(output_dir, exist_ok=True)
    gl_image = os.path.join(output_dir, "compositor-gl.png")
    vulkan_image = os.path.join(output_dir, "compositor-vulkan.png")

    def capture(output, prefs):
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
        ]
        for pref in prefs:
            command += ["--pref", pref]
        subprocess.run(command, check=True)

    capture(gl_image, [])
    capture(vulkan_image, ["dom_vulkan_compositor_enabled=true"])

    subprocess.run(
        [
            sys.executable,
            tool,
            "compare",
            "--reference",
            gl_image,
            "--candidate",
            vulkan_image,
            "--profile",
            "strict",
        ],
        check=True,
    )
    print(f"captures: {output_dir}")


if __name__ == "__main__":
    main()