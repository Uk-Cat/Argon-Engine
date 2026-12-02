#!/usr/bin/env python3
"""Driven Servo window lifecycle session for the Vulkan compositor.

The session starts servoshell with its WebDriver server and drives the real
window of the embedder rather than one renderer:

  1. resize, in both directions and with an odd width, while a page is actively
     updating (the page repaints when it receives the resize event);
  2. navigate simple -> complex -> simple, and require the second simple page
     to be the first one, so the new document is the right document;
  3. restart servoshell and require the new process to draw the same frame, so
     a recreated rendering context draws a fresh frame.

Known result on the Vulkan compositor: servoshell panics as soon as the window
is resized (`Unexpected target 0` in the GL device of WebRender). The session
therefore fails at step 1 under ``--compositor vulkan`` and passes under
``--compositor opengl``, which is how the harness separates the compositor from
the window driver. It is kept as a failing test of that defect.

The window rectangle that WebDriver reports is the outer window, which includes
the decorations and the shell toolbar, while a screenshot is the page viewport.
The relation between the two is measured from the baseline frame (device pixel
ratio, decoration and toolbar) and then used to predict the frame of a resized
window, so the test does not hard-code the window manager's metrics.

What this interface cannot do, and therefore what is not claimed here:

  * "minimise": the WebDriver server of Servo implements Maximize Window but
    not Minimize Window, and Maximize Window is rejected (400) for the WebView
    context used here. A degenerate size can be requested, but the window
    system may clamp it, so a zero-sized surface is not produced reliably and is
    not asserted.
  * resource counts: WebDriver does not expose them. Counting textures around
    repeated cycles needs an embedder diagnostics interface, which does not
    exist yet; it is left to that interface rather than faked here.

The pages that are used are flat colours, so the comparison is exact and does
not depend on text or gradient rasterisation.

Requirements: a servoshell built with the ``vulkan`` feature on a
Vulkan-capable machine, a desktop session, and Pillow.

Usage:
  python tools/window_session.py [--servoshell ...] [--size 800x600] \
      [--compositor vulkan|opengl] [--port 9515]
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import re
import time
import urllib.error
import urllib.request


class Driver:
    def __init__(self, port, servoshell, size, prefs, page, log_path, expected_backend=None):
        self.base = f"http://127.0.0.1:{port}"
        self.servoshell = os.path.abspath(servoshell)
        self.log_path = log_path
        self.log = open(log_path, "wb")
        self.process = subprocess.Popen(
            [
                self.servoshell,
                f"--webdriver={port}",
                f"--window-size={size}",
                *[f"--pref={pref}" for pref in prefs],
                page,
            ],
            cwd=os.path.dirname(self.servoshell),
            stdout=self.log,
            stderr=subprocess.STDOUT,
            env={**os.environ, "RUST_LOG": os.environ.get("RUST_LOG", "info")},
        )
        self.session = None
        try:
            self.wait_until_ready()
            if expected_backend is not None:
                self.require_backend(expected_backend)
        except BaseException:
            self.stop()
            raise

    def wait_until_ready(self, timeout=60):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise SystemExit("servoshell exited while starting: " + self.log_tail())
            try:
                with urllib.request.urlopen(self.base + "/status", timeout=2) as response:
                    if response.status == 200:
                        return
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.2)
        raise SystemExit("the WebDriver server did not start: " + self.log_tail())

    def log_tail(self, lines=20):
        try:
            with open(self.log_path, "rb") as handle:
                return handle.read().decode("utf-8", "replace")[-4000:]
        except OSError:
            return ""

    def require_backend(self, expected, timeout=15):
        """Fail early if the effective backend is not the requested one.

        A plain `cargo build -p servoshell` is OpenGL-only, so a "vulkan"
        session on such a binary would silently exercise OpenGL. The
        `paint::painter` log line names the backend actually in use.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            text = self.log_tail(200)
            match = re.search(r"\b(Vulkan|OpenGl)\s+backend\b", text)
            if match:
                actual = match.group(1)
                if actual != expected:
                    hint = ""
                    if "still builds the OpenGL device" in text:
                        hint = "\nThe binary was built without `--features vulkan`."
                    raise SystemExit(
                        f"requested the {expected} backend but servoshell used {actual}.{hint}\n"
                        + text
                    )
                return
            if self.process.poll() is not None:
                break
            time.sleep(0.2)
        raise SystemExit(
            f"could not confirm the {expected} backend from the log:\n" + self.log_tail(200)
        )

    def request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
        except (urllib.error.URLError, ConnectionError) as error:
            raise SystemExit(
                f"{method} {path} failed: {error}\nservoshell: {self.log_tail()}"
            )
        return json.loads(payload.decode("utf-8"))["value"]

    def create_session(self):
        return self.request("POST", "/session", {"capabilities": {"alwaysMatch": {}}})[
            "sessionId"
        ]

    def delete_session(self):
        if self.session:
            try:
                self.request("DELETE", f"/session/{self.session}")
            finally:
                self.session = None

    def navigate(self, url):
        self.request("POST", f"/session/{self.session}/url", {"url": url})

    def rect(self):
        return self.request("GET", f"/session/{self.session}/window/rect")

    def set_rect(self, width, height):
        return self.request(
            "POST",
            f"/session/{self.session}/window/rect",
            {"x": 0, "y": 0, "width": width, "height": height},
        )

    def screenshot(self):
        return base64.b64decode(
            self.request("GET", f"/session/{self.session}/screenshot")
        )

    def stop(self):
        try:
            self.delete_session()
        except BaseException:
            pass
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
        try:
            self.log.close()
        except OSError:
            pass


def file_url(path):
    return "file:///" + os.path.abspath(path).replace("\\", "/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servoshell", default="target/release/servoshell.exe")
    parser.add_argument("--size", default="800x600")
    parser.add_argument(
        "--compositor",
        choices=("vulkan", "opengl"),
        default="vulkan",
        help="the compositor to drive; the Vulkan one currently panics on resize",
    )
    parser.add_argument("--port", type=int, default=9515)
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    from PIL import Image

    here = os.path.dirname(os.path.abspath(__file__))
    coverage = os.path.join(here, "coverage")
    flat = file_url(os.path.join(coverage, "flat.html"))
    colors = file_url(os.path.join(coverage, "colors.html"))
    resize_only = file_url(os.path.join(coverage, "resize-only.html"))
    resize_event = file_url(os.path.join(coverage, "resize-event.html"))
    requested_width, requested_height = (int(part) for part in args.size.split("x"))
    output_dir = args.output_dir or tempfile.mkdtemp(prefix="servo-window-")
    os.makedirs(output_dir, exist_ok=True)

    def save(png, name):
        with open(os.path.join(output_dir, name), "wb") as handle:
            handle.write(png)
        return Image.open(os.path.join(output_dir, name)).convert("RGB")

    def sample(image, fx, fy):
        return image.getpixel((int(fx * image.size[0]), int(fy * image.size[1])))

    prefs = ["dom_vulkan_compositor_enabled=true"] if args.compositor == "vulkan" else []
    driver = Driver(
        args.port,
        args.servoshell,
        args.size,
        prefs,
        flat,
        os.path.join(output_dir, "servoshell-1.log"),
        "Vulkan" if args.compositor == "vulkan" else "OpenGl",
    )
    try:
        driver.session = driver.create_session()
        # Wait for the initial page to load before the baseline frame: the
        # session can exist before the first frame is painted.
        driver.navigate(flat)

        # The baseline frame, and the relation between the outer window
        # rectangle and the frame (device pixel ratio, decorations, toolbar).
        baseline_rect = driver.rect()
        baseline = save(driver.screenshot(), "baseline.png")
        dpr = baseline.size[0] / float(requested_width)
        decoration_width = baseline_rect["width"] - requested_width
        decoration_height = baseline_rect["height"] - requested_height
        toolbar_height = requested_height - baseline.size[1] / dpr

        def expected_frame(rect):
            return (
                (rect["width"] - decoration_width) * dpr,
                (rect["height"] - decoration_height - toolbar_height) * dpr,
            )

        print(
            f"PASS  baseline: window {baseline_rect['width']}x{baseline_rect['height']}, "
            f"frame {baseline.size[0]}x{baseline.size[1]} (dpr {dpr:.2f})"
        )
        assert sample(baseline, 0.05, 0.5) == (255, 0, 0), "the flat page is not red on the left"
        assert sample(baseline, 0.5, 0.5) == (0, 255, 0), "the flat page has no green box"
        assert sample(baseline, 0.95, 0.1) == (0, 0, 255), "the flat page is not blue on the right"

        # 1a. Resize a page that has nothing but a solid fill, so the resize
        #     defect is shown to be independent of the page's resources.
        driver.navigate(resize_only)
        assert sample(save(driver.screenshot(), "resize-only-before.png"), 0.5, 0.5) == (32, 64, 128), (
            "the resize-only page is not the expected solid colour"
        )
        plain = driver.set_rect(701, 463)
        plain_frame = save(driver.screenshot(), "resize-only-after.png")
        expected = expected_frame(plain)
        assert abs(plain_frame.size[0] - expected[0]) <= 3, (
            f"the frame width {plain_frame.size[0]} did not follow the window {plain['width']}"
        )
        assert abs(plain_frame.size[1] - expected[1]) <= 3, (
            f"the frame height {plain_frame.size[1]} did not follow the window {plain['height']}"
        )
        assert sample(plain_frame, 0.5, 0.5) == (32, 64, 128), (
            "the resize-only page lost its fill after the resize"
        )
        print(f"PASS  resize a solid fill to {plain['width']}x{plain['height']}: "
              f"frame {plain_frame.size[0]}x{plain_frame.size[1]}")

        # 1b. Resize while the page is updating: the resize event repaints the
        #     page green, so the frame after the resize proves the update ran.
        driver.navigate(resize_event)
        assert sample(save(driver.screenshot(), "resize-before.png"), 0.5, 0.5) == (255, 0, 0), (
            "the resize page did not start red"
        )
        resized = driver.set_rect(601, 401)
        after = save(driver.screenshot(), "resize-after.png")
        expected = expected_frame(resized)
        assert abs(after.size[0] - expected[0]) <= 3, (
            f"the frame width {after.size[0]} did not follow the window {resized['width']} "
            f"(expected {expected[0]:.0f})"
        )
        assert abs(after.size[1] - expected[1]) <= 3, (
            f"the frame height {after.size[1]} did not follow the window {resized['height']} "
            f"(expected {expected[1]:.0f})"
        )
        assert sample(after, 0.5, 0.5) == (0, 255, 0), "the page did not repaint after the resize"
        print(f"PASS  resize to {resized['width']}x{resized['height']}: "
              f"frame {after.size[0]}x{after.size[1]} repainted green")

        # 2. Resize the other way, then back, so both directions are covered.
        larger = driver.set_rect(900, 500)
        larger_frame = save(driver.screenshot(), "resize-larger.png")
        expected = expected_frame(larger)
        assert abs(larger_frame.size[0] - expected[0]) <= 3, (
            f"the frame width {larger_frame.size[0]} did not follow the window {larger['width']}"
        )
        assert abs(larger_frame.size[1] - expected[1]) <= 3, (
            f"the frame height {larger_frame.size[1]} did not follow the window {larger['height']}"
        )
        restored = driver.set_rect(baseline_rect["width"], baseline_rect["height"])
        restored_frame = save(driver.screenshot(), "resize-restored.png")
        expected = expected_frame(restored)
        assert abs(restored_frame.size[0] - expected[0]) <= 3, (
            f"the restored frame width {restored_frame.size[0]} did not follow the window "
            f"{restored['width']} (expected {expected[0]:.0f})"
        )
        assert abs(restored_frame.size[1] - expected[1]) <= 3, (
            f"the restored frame height {restored_frame.size[1]} did not follow the window "
            f"{restored['height']} (expected {expected[1]:.0f})"
        )
        assert abs(restored_frame.size[0] - baseline.size[0]) <= 3, (
            "the frame did not return to the size of the restored window"
        )
        print(f"PASS  resize to {larger['width']}x{larger['height']} and back to "
              f"{restored['width']}x{restored['height']}")

        # 3. Navigate simple -> complex -> simple; the second simple page has to
        #    be the first one, so the new document is the right document.
        driver.navigate(flat)
        driver.set_rect(baseline_rect["width"], baseline_rect["height"])
        simple_again = save(driver.screenshot(), "simple-again.png")
        driver.navigate(colors)
        complex_frame = save(driver.screenshot(), "complex.png")
        assert complex_frame.size == simple_again.size, "the complex page has another size"
        driver.navigate(flat)
        driver.set_rect(baseline_rect["width"], baseline_rect["height"])
        simple_returned = save(driver.screenshot(), "simple-returned.png")
        assert simple_returned.tobytes() == simple_again.tobytes(), (
            "the simple page after the round trip is not the simple page"
        )
        print("PASS  simple -> complex -> simple: the returned document is the simple page")

        driver.stop()

        # 4. Restart servoshell: a new process, a new rendering context. The
        #    fresh frame has to be the baseline frame.
        driver = Driver(
            args.port,
            args.servoshell,
            args.size,
            prefs,
            flat,
            os.path.join(output_dir, "servoshell-2.log"),
            "Vulkan" if args.compositor == "vulkan" else "OpenGl",
        )
        driver.session = driver.create_session()
        driver.navigate(flat)
        driver.set_rect(baseline_rect["width"], baseline_rect["height"])
        restarted = save(driver.screenshot(), "restarted.png")
        assert abs(restarted.size[0] - baseline.size[0]) <= 3 and (
            abs(restarted.size[1] - baseline.size[1]) <= 3
        ), f"the restarted frame {restarted.size} is not the baseline frame {baseline.size}"
        assert sample(restarted, 0.05, 0.5) == (255, 0, 0), "the restarted frame is not the flat page"
        assert sample(restarted, 0.5, 0.5) == (0, 255, 0), "the restarted frame is not the flat page"
        assert sample(restarted, 0.95, 0.1) == (0, 0, 255), "the restarted frame is not the flat page"
        print("PASS  restart: the new rendering context draws the baseline frame")
    finally:
        driver.stop()

    print(f"captures: {output_dir}")
    print(f"the window lifecycle session passed on the {args.compositor} compositor")


if __name__ == "__main__":
    main()