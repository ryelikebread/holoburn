#!/usr/bin/env python3
"""Make the test pictures for a Tilt Sections disc: one white-on-black picture per (spot, tilt level).

    python scripts/make_sections_test_set.py OUT_DIR [--levels 2] [--spots 12,3,6,9]

Writes OUT_DIR/s12-l1.png ... : the spot's clock number big in the middle and one bar per tilt level (bars up to
this level are filled), so on a burned disc you can read which section and which tilt you are looking at.
Import them in the Asset Library, then build the disc with POST /api/generate/tilt `sections`, for example

    holoburn generate tilt --section 12=<s12-l1>,<s12-l2> --section 3=<s3-l1>,<s3-l2> --section 6=... --section 9=...

Burn it on a DVD-R and check: tipping the disc left/right should light the 12 and 6 spots (not 3 and 9), tipping it
toward/away should light 3 and 9 (not 12 and 6), and level 2 should come at a bigger tilt than level 1.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 512


def make(spot: str, level: int, levels: int) -> Image.Image:
    im = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((8, 8, SIZE - 9, SIZE - 9), outline=(255, 255, 255), width=14)
    font = ImageFont.load_default(size=230)
    d.text((SIZE / 2, SIZE * 0.40), spot, fill=(255, 255, 255), font=font, anchor="mm")
    bar_w, gap = 70, 18
    total = levels * bar_w + (levels - 1) * gap
    x0 = (SIZE - total) / 2
    for k in range(levels):
        x = x0 + k * (bar_w + gap)
        box = (x, SIZE * 0.70, x + bar_w, SIZE * 0.88)
        if k < level:
            d.rectangle(box, fill=(255, 255, 255))
        else:
            d.rectangle(box, outline=(255, 255, 255), width=8)
    return im


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--levels", type=int, default=2, choices=[1, 2, 3, 4], help="tilt levels per spot (default 2)")
    ap.add_argument("--spots", default="12,3,6,9", help="clock numbers, comma-separated (default 12,3,6,9)")
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for spot in (s.strip() for s in args.spots.split(",") if s.strip()):
        for level in range(1, args.levels + 1):
            path = args.out_dir / f"s{spot}-l{level}.png"
            make(spot, level, args.levels).save(path, "PNG")
            print(path)


if __name__ == "__main__":
    main()
