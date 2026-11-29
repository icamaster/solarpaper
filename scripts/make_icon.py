"""Draw the solarpaper icon: an e-paper screen with a sun over a solar curve.

Drawn at 2048 px and downsampled for anti-aliasing. Uses only the 4 greys
a 2-bit e-paper panel can show. Needs Pillow. Usage:
    python scripts/make_icon.py custom_components/solarpaper/brand
"""

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

S = 2048
BLACK = (34, 34, 34, 255)
DARK = (96, 96, 96, 255)
LIGHT = (176, 176, 176, 255)
PAPER = (240, 238, 232, 255)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Device body and screen
m = 64
d.rounded_rectangle([m, m + 160, S - m, S - m - 160], radius=200, fill=BLACK)
b = 150  # bezel
sx0, sy0, sx1, sy1 = m + b, m + 160 + b, S - m - b, S - m - 160 - b
d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=70, fill=PAPER)

# Solar bell curve, filled light grey, outlined dark
base = sy1 - 120
left, right = sx0 + 110, sx1 - 110
peak = 520
pts = []
for i in range(201):
    t = i / 200
    x = left + t * (right - left)
    y = base - peak * math.sin(math.pi * t) ** 1.6
    pts.append((x, y))
d.polygon([(left, base), *pts, (right, base)], fill=LIGHT)
d.line(pts, fill=DARK, width=46, joint="curve")
d.line([(sx0 + 70, base), (sx1 - 70, base)], fill=BLACK, width=40)

# Sun above the peak
cx, cy, r = (sx0 + sx1) / 2, sy0 + 300, 135
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
for k in range(8):
    a = k * math.pi / 4
    r0, r1 = r + 55, r + 140
    d.line(
        [(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
         (cx + r1 * math.cos(a), cy + r1 * math.sin(a))],
        fill=BLACK, width=44,
    )

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
img.resize((512, 512), Image.LANCZOS).save(out / "icon@2x.png", optimize=True)
img.resize((256, 256), Image.LANCZOS).save(out / "icon.png", optimize=True)
print("written to", out)
