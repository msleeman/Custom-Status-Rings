r"""Make the Custom Status Rings icon: a black ring with "CUSTOM STATUS" in yellow letters.

"CUSTOM" runs over the top and "STATUS" along the bottom, both reading upright, in the same
Tahoma Bold lettering the rings use. Writes assets/icon.png (256 px) and assets/icon.ico
(16-256 px) for the window and taskbar. Needs Pillow (requirements-dev.txt).

    py tools\make_icon.py
"""
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import status_ring as s  # noqa: E402

BLACK, RIM, YELLOW = (17, 17, 17, 255), (70, 70, 70, 255), (255, 204, 0, 255)
SIZE = 1024                      # drawn big, then scaled down for smooth edges
R_OUT, R_IN = 1.00, 0.56         # ring radii (icon units; 1 = outer edge)
CAP = 0.27                       # letter height
R_MID = (R_OUT + R_IN) / 2       # letters are centred on the band
SPACING = 0.10                   # extra letter spacing, in letter heights


def word_shapes(word: str, top: bool):
    """The word bent along the band, upright: over the top it reads clockwise with the letter
    tops outward, along the bottom counter-clockwise with the tops toward the centre."""
    p = s.RingParams(cap_height=1.0, letter_spacing=SPACING)
    lay = s.layout_text(word, p)
    w = lay.width
    lo, hi = R_MID - CAP / 2, R_MID + CAP / 2

    def bend(coords):
        u = coords[:, 0] * CAP
        v = coords[:, 1] * CAP
        if top:   # centred at 90 deg, left to right = clockwise
            theta = math.pi / 2 + (w * CAP / 2 - u) / R_MID
            r = lo + v
        else:     # centred at 270 deg, left to right = counter-clockwise
            theta = 3 * math.pi / 2 - (w * CAP / 2 - u) / R_MID
            r = hi - v
        return np.column_stack((r * np.cos(theta), r * np.sin(theta)))

    return [shapely.transform(shapely.segmentize(g, 0.02), bend).buffer(0) for g in lay.glyphs]


def main():
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c, sc = SIZE / 2, SIZE / 2 * 0.97

    def px(x, y):
        return c + x * sc, c - y * sc

    # the ring: a thin grey rim so it still shows on a dark taskbar, then the black band
    rim = 0.025
    d.ellipse([c - sc, c - sc, c + sc, c + sc], fill=RIM)
    d.ellipse([c - sc * (1 - rim)] * 2 + [c + sc * (1 - rim)] * 2, fill=BLACK)
    hole = R_IN * sc
    d.ellipse([c - hole - rim * sc] * 2 + [c + hole + rim * sc] * 2, fill=RIM)
    d.ellipse([c - hole, c - hole, c + hole, c + hole], fill=(0, 0, 0, 0))

    for word, top in (("CUSTOM", True), ("STATUS", False)):
        for g in word_shapes(word, top):
            for poly in s._parts(g):
                d.polygon([px(*xy) for xy in poly.exterior.coords], fill=YELLOW)
                for h in poly.interiors:
                    d.polygon([px(*xy) for xy in h.coords], fill=BLACK)
    for ang in (0, math.pi):                      # yellow dots at 3 and 9 o'clock
        x, y = R_MID * math.cos(ang), R_MID * math.sin(ang)
        r = 0.045 * sc
        cx, cy = px(x, y)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YELLOW)

    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    big = img.resize((256, 256), Image.LANCZOS)
    big.save(out / "icon.png")
    big.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", out / "icon.png", out / "icon.ico")


if __name__ == "__main__":
    main()
