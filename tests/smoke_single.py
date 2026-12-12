"""Headless test of the single-patch builder (the GUI "Single patch..." action).

    klayout -b -r tests/smoke_single.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

from design100 import build as chip_build, geometry     # noqa: E402

PX, PY, R = 308, 310, 54


def main():
    ly = chip_build.build_single_patch(PX, PY, R)
    top = ly.cell("SINGLE_PATCH")
    insts = list(top.each_inst())
    array = [i for i in insts if i.cell.name.startswith("PatchArray")][0]
    label = [i for i in insts if not i.cell.name.startswith("PatchArray")][0]

    inner = next(iter(array.cell.each_inst()))          # the AREF inside the patch cell
    nx = geometry.pillar_count(50000, PX)
    ny = geometry.pillar_count(50000, PY)

    ab = array.dbbox()                                  # instance bbox, micron
    lb = label.dbbox()

    checks = [
        ("two instances (array + label)", len(insts) == 2, len(insts)),
        ("inner AREF na/nb = ny/nx", (inner.na, inner.nb) == (ny, nx),
         (inner.na, inner.nb, ny, nx)),
        ("AREF periods a=(0,Py) b=(Px,0)",
         (inner.a.x, inner.a.y, inner.b.x, inner.b.y) == (0, PY, PX, 0),
         (inner.a.x, inner.a.y, inner.b.x, inner.b.y)),
        ("pillar count = 26082", inner.na * inner.nb == 26082, inner.na * inner.nb),
        ("array centred on the origin",
         abs(ab.left + ab.right) < 0.01 and abs(ab.bottom + ab.top) < 0.01,
         (round(ab.left, 3), round(ab.right, 3))),
        ("array span ~50 um", 49.5 < ab.width() < 50.0, round(ab.width(), 3)),
        ("label right edge = array left - 5 um",
         abs(lb.right - (ab.left - 5.0)) <= 0.001, (round(lb.right, 3), round(ab.left - 5.0, 3))),
        ("label bottom = array top + 1 um",
         abs(lb.bottom - (ab.top + 1.0)) <= 0.001, (round(lb.bottom, 3), round(ab.top + 1.0, 3))),
        ("label 11 x 7 um", (round(lb.width(), 3), round(lb.height(), 3)) == (11.0, 7.0),
         (round(lb.width(), 3), round(lb.height(), 3))),
    ]

    failed = 0
    for name, ok, detail in checks:
        failed += 0 if ok else 1
        print("%s  %-38s %s" % ("PASS" if ok else "FAIL", name, detail))
    print("\nsingle patch: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
