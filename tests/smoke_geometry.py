"""Headless unit tests of the pure geometry helpers (no layout is built).

    klayout -b -r tests/smoke_geometry.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

from design100 import geometry                          # noqa: E402


def shoelace(pts):
    """Area of a simple polygon given as [(x, y), ...]."""
    twice = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        twice += x0 * y1 - x1 * y0
    return abs(twice) / 2.0


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def main():
    checks = []

    # --- inscribed 12-gon at R = 98 nm matches the reference style --------------
    pts = geometry.pillar_points(98, 12, "inscribed")
    checks.append(("12 vertices", len(pts) == 12, len(pts)))
    checks.append(("bbox = +/-R", bbox(pts) == (-98, -98, 98, 98), bbox(pts)))
    checks.append(("vertex (98, 26) present", (98, 26) in pts, (98, 26) in pts))
    checks.append(("vertex (26, 98) present", (26, 98) in pts, (26, 98) in pts))

    # --- circumscribed: vertices lie on the R circle ----------------------------
    circ = geometry.pillar_points(90, 12, "circumscribed")
    radii = [math.hypot(x, y) for x, y in circ]
    # points are rounded to the 1 nm grid, so allow a 0.1 nm deviation
    checks.append(("circumscribed max radius ~= R", abs(max(radii) - 90.0) <= 0.1,
                   round(max(radii), 2)))

    # --- equal_area: polygon area == pi R^2 ------------------------------------
    area_pts = geometry.pillar_points(100, 12, "equal_area")
    ratio = shoelace(area_pts) / (math.pi * 100 ** 2)
    checks.append(("equal_area within 2 %", 0.98 <= ratio <= 1.02, round(ratio, 4)))

    # --- vertex count is honoured and clamped ----------------------------------
    checks.append(("npts = 6 respected", len(geometry.pillar_points(50, 6, "inscribed")) == 6,
                   len(geometry.pillar_points(50, 6, "inscribed"))))
    checks.append(("npts clamped to >= 3", len(geometry.pillar_points(50, 1, "inscribed")) >= 3,
                   len(geometry.pillar_points(50, 1, "inscribed"))))

    # --- pillar count rule (round(size / pitch)) -------------------------------
    for (size, pitch, want) in ((50000, 308, 162), (50000, 310, 161), (50000, 600, 83)):
        got = geometry.pillar_count(size, pitch)
        checks.append(("pillar_count(%d, %d) = %d" % (size, pitch, want), got == want, got))

    # --- two-digit label: 11 x 7 um, 4 polygons for "00" ------------------------
    polys = geometry.label_points("00", 7000.0, 0.2)
    all_pts = [p for poly in polys for p in poly]
    checks.append(("label '00' polygon count", len(polys) == 4, len(polys)))
    checks.append(("label bbox 11 x 7 um", bbox(all_pts) == (0, 0, 11000, 7000),
                   bbox(all_pts)))

    failed = 0
    for name, ok, detail in checks:
        failed += 0 if ok else 1
        print("%s  %-40s %s" % ("PASS" if ok else "FAIL", name, detail))
    print("\ngeometry: %d checks, %d failed" % (len(checks), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
