#!/usr/bin/env python3
"""Build the tscbgroup.com favicon set from one design definition.

    python3 tools/make_favicon.py

Design
  * Tile 64 x 64 viewBox, radius 12.16 (= 0.19 x 64), transparent corners.
  * Background #0B192C — the site's theme-color and the colour of the brand's
    browser-tab mark.
  * Letterform: `B` from Inter Black (wght 900, optical size 32), the same
    heavy grotesque the wordmark uses. It is converted to outlines, so
    favicon.svg needs no font and the PNGs follow the same geometry.
  * Ink box: height = CAP_RATIO of the tile, horizontally and vertically
    centred, so the letter stays readable in a 16 px search-result icon.

Outputs (site root)
  favicon.svg
  favicon.ico            16, 32, 48, 64, 128, 256 (PNG-in-ICO)
  favicon-16x16.png      16
  favicon-32x32.png      32
  favicon-48x48.png      48
  favicon-96x96.png      96
  favicon-192x192.png    192
  apple-touch-icon.png   180, opaque (iOS masks it itself)
"""
import os
import struct

from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONT = "/workspace/work/favicon-build/Inter-w900-o32.ttf"
GLYPH = "B"

TILE = 64.0
RX = 12.16
BG = (11, 25, 44)          # #0B192C
BG_HEX = "#0B192C"
FG = (255, 255, 255)

CAP_RATIO = 0.755          # ink height / tile
NUDGE_X = 0.0              # tile units; positive moves right
NUDGE_Y = 0.0              # tile units; positive moves down

SIZES = (16, 32, 48, 96, 192)
ICO = (16, 32, 48, 64, 128, 256)
SS = 8                     # supersample factor for the PNG rasteriser
MASTER_PX = 2048           # size of the glyph bitmap everything else is cut from


# --- geometry shared by the SVG and the PNGs ------------------------------

def glyph_metrics():
    global GLYPH_METRICS
    if GLYPH_METRICS is None:
        GLYPH_METRICS = _measure()
    return GLYPH_METRICS


def _measure():
    font = TTFont(FONT)
    glyf = font["glyf"]
    g = glyf[GLYPH]
    g.recalcBounds(glyf)
    w_u, h_u = g.xMax - g.xMin, g.yMax - g.yMin
    s = CAP_RATIO * TILE / h_u
    w, h = w_u * s, h_u * s
    return dict(font=font, xMin=g.xMin, yMin=g.yMin, w_u=w_u, h_u=h_u,
                s=s, w=w, h=h,
                left=(TILE - w) / 2.0 + NUDGE_X,
                top=(TILE - h) / 2.0 + NUDGE_Y)


def svg_master():
    m = glyph_metrics()
    pen = SVGPathPen(m["font"].getGlyphSet(), ntos=lambda v: f"{round(float(v), 2):g}")
    t = Transform(m["s"], 0, 0, -m["s"], m["left"] - m["s"] * m["xMin"],
                  TILE - m["top"] - m["s"] * m["yMin"])
    m["font"].getGlyphSet()[GLYPH].draw(TransformPen(pen, t))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" '
        'width="64" height="64" role="img" aria-label="The Solution Company B">\n'
        f'  <rect width="64" height="64" rx="{RX:g}" fill="{BG_HEX}"/>\n'
        f'  <path fill="#FFFFFF" d="{pen.getCommands()}"/>\n'
        "</svg>\n"
    )


# --- rasteriser -----------------------------------------------------------

_MASTER = None
GLYPH_METRICS = None


def glyph_master():
    """White `B` on transparent, cropped exactly to its ink box."""
    global _MASTER
    if _MASTER is None:
        font = ImageFont.truetype(FONT, MASTER_PX)
        cap_px = int(MASTER_PX * glyph_metrics()["h_u"] / 2048.0)
        box = (MASTER_PX * 4, MASTER_PX * 4)
        im = Image.new("L", box, 0)
        ImageDraw.Draw(im).text((MASTER_PX, MASTER_PX + cap_px), GLYPH, font=font,
                                fill=255, anchor="ls")
        bbox = im.getbbox()
        ink = im.crop(bbox)
        rgba = Image.new("RGBA", ink.size, FG + (0,))
        rgba.putalpha(ink)
        _MASTER = rgba
    return _MASTER


def clamp_outline(im, rx=RX):
    """Force everything outside the rounded-square silhouette to alpha 0."""
    size = im.width
    m = Image.new("L", (size * 8, size * 8), 0)
    r = int(round(rx * 8 * size / TILE))
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size * 8 - 1, size * 8 - 1], radius=r, fill=255)
    m = m.resize((size, size), Image.LANCZOS)
    im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", (size, size), 0), m))
    return im


def render(size, opaque=False):
    px = size * SS
    if opaque:
        tile = Image.new("RGB", (px, px), BG)
    else:
        tile = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        ImageDraw.Draw(tile).rounded_rectangle(
            [0, 0, px - 1, px - 1], radius=int(round(RX * px / TILE)), fill=BG + (255,))

    m = glyph_metrics()
    ink_h = int(round(CAP_RATIO * px))
    ink_w = int(round(ink_h * m["w_u"] / m["h_u"]))
    ink = glyph_master().resize((ink_w, ink_h), Image.LANCZOS)
    x = int(round(px / 2.0 - ink_w / 2.0 + NUDGE_X * px / TILE))
    y = int(round(px / 2.0 - ink_h / 2.0 + NUDGE_Y * px / TILE))
    tile.paste(ink, (x, y), ink)

    out = tile.resize((size, size), Image.LANCZOS)
    if opaque:
        return out.convert("RGB")
    return clamp_outline(out)


def write_ico(path, images):
    blobs = []
    for im in images:
        tmp = path + f".tmp{im.width}.png"
        im.save(tmp, "PNG", optimize=True)
        blobs.append((im.width, open(tmp, "rb").read()))
        os.remove(tmp)
    n = len(blobs)
    header = struct.pack("<HHH", 0, 1, n)
    offset = 6 + 16 * n
    entries, data = b"", b""
    for size, blob in blobs:
        s = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        data += blob
    with open(path, "wb") as f:
        f.write(header + entries + data)


def main():
    with open(os.path.join(ROOT, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg_master())

    for s in SIZES:
        render(s).save(os.path.join(ROOT, f"favicon-{s}x{s}.png"), "PNG", optimize=True)

    render(180, opaque=True).save(os.path.join(ROOT, "apple-touch-icon.png"), "PNG",
                                  optimize=True)

    write_ico(os.path.join(ROOT, "favicon.ico"), [render(s) for s in ICO])
    print("wrote favicon.svg, favicon.ico,", ", ".join(f"favicon-{s}x{s}.png" for s in SIZES),
          "apple-touch-icon.png")


if __name__ == "__main__":
    main()
