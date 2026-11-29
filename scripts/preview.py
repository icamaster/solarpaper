"""Screenshot a trmnlp render the way an e-paper panel would show it.

    python scripts/preview.py [view] [out_dir]     (needs Pillow + Edge)

Expects `trmnlp serve` on :4567 (run in trmnl/) and scripts/sample_server.py
running. Writes <view>.png (browser), <view>-2bit.png (4 greys, nearest
level, like the TRMNL OG) and <view>-1bit.png (dithered black/white).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
TRMNLP = "http://127.0.0.1:4567"
LEVELS = (0, 85, 170, 255)
# What the TRMNL OG gets: 2-bit greys, 800x480.
SCREEN = "screen screen--2bit screen--og screen--md screen--1x"


def main() -> None:
    view = sys.argv[1] if len(sys.argv) > 1 else "full"
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "preview").resolve()
    out.mkdir(parents=True, exist_ok=True)

    urllib.request.urlopen(f"{TRMNLP}/poll").read()  # refresh sample data
    shot = out / f"{view}.png"
    shot.unlink(missing_ok=True)
    profile = tempfile.mkdtemp(prefix="sp-edge-")  # don't attach to a running Edge
    result = subprocess.run(
        [
            EDGE,
            "--headless=new",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=800,480",
            "--virtual-time-budget=8000",
            f"--screenshot={shot}",
            f"{TRMNLP}/render/{view}.html?"
            + urllib.parse.urlencode({"screen_classes": SCREEN}),
        ],
        capture_output=True,
        text=True,
    )
    # The Edge launcher can return before its headless child writes the file.
    for _ in range(60):
        if shot.exists() and shot.stat().st_size:
            time.sleep(0.5)
            break
        time.sleep(0.5)
    if not shot.exists():
        sys.exit("Edge wrote no screenshot:\n" + result.stderr[-2000:])

    grey = Image.open(shot).convert("L")
    lut = [min(LEVELS, key=lambda lv: abs(lv - v)) for v in range(256)]
    grey.point(lut).save(out / f"{view}-2bit.png")
    grey.convert("1").save(out / f"{view}-1bit.png")  # Floyd-Steinberg
    print(f"wrote {shot.name}, {view}-2bit.png, {view}-1bit.png in {out}")


if __name__ == "__main__":
    main()
