"""Pure geometry helpers for the pixelated array chip (all lengths in integer nm).

This module has no GUI or PCell dependency beyond ``pya`` for polygon construction,
so it can be unit-tested from a plain batch script.
"""
import math

try:                       # inside KLayout / klayout -b -r
    import pya
except ImportError:        # plain CPython with the `klayout` pip package
    import klayout.db as pya

from . import font

# --- layers (identical to the reference 9-patch file) -------------------------------
LAYER_PILLAR = (1, 0)      # metal pillars (Al)
LAYER_LABEL = (2, 0)       # patch id labels, vector font polygons
LAYER_MARK = (3, 0)        # alignment / fiducial marks
LAYER_FRAME = (0, 0)       # die outline (thin frame, keeps the 2 x 2 mm die defined)

DBU = 0.001                # 1 nm database unit

R_MODES = ("inscribed", "circumscribed", "equal_area")


def pillar_points(r_nm, npts=12, mode="inscribed"):
    """Return the hull of a regular n-gon pillar as a list of (x, y) in nm.

    mode = "inscribed"    flat sides tangent to the circle of radius R; the polygon
                          touches R on both axes (this is what ref_gds does, a 12-gon
                          with R=98 nm has vertices (98,26) (72,72) (26,98)).
         = "circumscribed" vertices lie on the circle of radius R.
         = "equal_area"    polygon area == pi R^2.
    """
    n = max(3, int(round(npts)))
    r = float(r_nm)
    if mode == "circumscribed":
        a, ang0 = r, 0.0
    elif mode == "equal_area":
        a = r * math.sqrt(math.pi / (0.5 * n * math.sin(2.0 * math.pi / n)))
        ang0 = math.pi / n
    else:                                   # "inscribed" (reference style)
        a, ang0 = r / math.cos(math.pi / n), math.pi / n
    pts = []
    for k in range(n):
        t = ang0 + 2.0 * math.pi * k / n
        p = (int(round(a * math.cos(t))), int(round(a * math.sin(t))))
        if not pts or p != pts[-1]:
            pts.append(p)
    return pts


def pillar_count(size_nm, pitch_nm):
    """Number of pillars that covers `size_nm` with period `pitch_nm` (ref_gds rule)."""
    return max(1, int(round(float(size_nm) / float(pitch_nm))))


def to_polygon(pts):
    """[(x, y), ...] (nm) -> pya.Polygon on the 1 nm grid."""
    return pya.Polygon([pya.Point(int(x), int(y)) for (x, y) in pts])


def label_points(text, height_nm, track=0.2):
    """Return [(polygon_points), ...] for `text` scaled to `height_nm`.

    Glyph box is 500 x 700 font units -> scale = height_nm / 700.  The original
    coordinates are rounded to integer nm after scaling, so the label obeys the
    1 nm grid.  `track` is the whitespace between two glyphs as a fraction of the
    glyph width (0.2 = reference look: 500 nm glyph + 100 nm gap at 0.7 um height).
    """
    s = float(height_nm) / float(font.GLYPH_H)
    w = font.GLYPH_W * s
    track_nm = track * w
    out = []
    for i, ch in enumerate(text):
        glyph = font.FONT.get(ch)
        if glyph is None:
            continue
        dx = i * (w + track_nm)
        for poly in glyph:
            pts = []
            for (x, y) in poly:
                p = (int(round(x * s + dx)), int(round(y * s)))
                if not pts or p != pts[-1]:
                    pts.append(p)
            if len(pts) >= 3:
                out.append(pts)
    return out
