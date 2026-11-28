#!/usr/bin/env python3
"""Record the guided tour of the showcase site as an MP4 (LinkedIn-ready, 16:9, H.264).

How it works: starts a headless Google Chrome with a debugging port, plays the site's built-in tour (?tour=1)
and captures Chrome's screencast frames with their timestamps, then encodes them at a steady 30 fps with ffmpeg.
(Playwright's own launcher/recorder is not used because some managed machines block it.)

Usage:
  python scripts/record_demo.py                                   # records the live site
  python scripts/record_demo.py --url http://127.0.0.1:8767/ --out demo/test.mp4

Needs:  pip install playwright imageio-ffmpeg    and Google Chrome installed.
"""
from __future__ import annotations

import argparse
import base64
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

LIVE = "https://cloudops-devyani.github.io/db-promotion-pipeline/"
W, H = 1600, 900
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_chrome(explicit: str | None) -> str:
    for c in ([explicit] if explicit else []) + CHROME_CANDIDATES:
        if c and Path(c).exists():
            return c
    raise SystemExit("Google Chrome not found. Pass --chrome <path>.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=LIVE)
    ap.add_argument("--out", default="demo/db-promotion-pipeline-demo.mp4")
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--timeout", type=int, default=420, help="max seconds to wait for the tour to finish")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="tour_"))
    frames_dir = work / "frames"
    frames_dir.mkdir()
    profile = work / "profile"
    port = free_port()
    target = args.url + ("&" if "?" in args.url else "?") + "tour=1"

    chrome = subprocess.Popen(
        [find_chrome(args.chrome), "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
         "--mute-audio", f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
         f"--window-size={W},{H}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise SystemExit("Chrome did not start")

        frames: list[tuple[float, Path]] = []
        pending: list[tuple[int, float, str]] = []

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            ctx = browser.contexts[0]
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.set_viewport_size({"width": W, "height": H})
            page.on("pageerror", lambda e: print("PAGE ERROR:", e))
            cdp = ctx.new_cdp_session(page)
            cdp.on("Page.screencastFrame", lambda ev: pending.append((ev["sessionId"], ev["metadata"]["timestamp"], ev["data"])))

            def drain() -> None:
                while pending:
                    sid, ts, data = pending.pop(0)
                    path = frames_dir / f"f{len(frames):06d}.jpg"
                    path.write_bytes(base64.b64decode(data))
                    frames.append((ts, path))
                    cdp.send("Page.screencastFrameAck", {"sessionId": sid})

            page.goto(target, wait_until="load")
            cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H, "everyNthFrame": 1})
            t0 = time.time()
            done = False
            while time.time() - t0 < args.timeout:
                page.wait_for_timeout(40)
                drain()
                if len(frames) % 50 == 0 and frames:
                    done = bool(page.evaluate("window.__tourDone === true"))
                    if done:
                        break
                elif page.evaluate("window.__tourDone === true"):
                    done = True
                    break
            page.wait_for_timeout(600)
            drain()
            cdp.send("Page.stopScreencast")
            browser.close()
        if not done:
            raise SystemExit("Tour did not finish in time")
        print(f"Captured {len(frames)} frames over {time.time() - t0:.0f}s")
    finally:
        subprocess.run(["taskkill", "/PID", str(chrome.pid), "/T", "/F"], capture_output=True) if chrome.poll() is None and __import__("os").name == "nt" else chrome.terminate()

    # Build a variable-frame-rate list, then resample to a steady 30 fps.
    lst = work / "frames.txt"
    with lst.open("w") as f:
        for i, (ts, path) in enumerate(frames):
            dur = (frames[i + 1][0] - ts) if i + 1 < len(frames) else 1.2
            f.write(f"file '{path.as_posix()}'\nduration {max(dur, 0.001):.4f}\n")
        f.write(f"file '{frames[-1][1].as_posix()}'\n")
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-vf", f"fps=30,scale={W}:{H},format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "19",
         "-movflags", "+faststart", "-an", str(out)],
        check=True, capture_output=True,
    )
    shutil.rmtree(work, ignore_errors=True)
    print(f"Saved {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
