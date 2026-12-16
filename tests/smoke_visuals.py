"""Headless test for the view boxes and the statistical charts.

    klayout -b -r tests/smoke_visuals.py

It needs an existing ``out/design_100_10x10_pcell.gds`` (build it with tests/smoke_build.py
or this script will build it) and uses offscreen Qt for the LayoutView export.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import klayout.db as kdb                               # noqa: E402
import klayout.lay as klay                             # noqa: E402

from design100 import build as chip_build, views, charts   # noqa: E402

GDS_NAME = "design_100_10x10_pcell.gds"
CSV = os.path.join(PKG_ROOT, "data", "design_100_patches_1nm.csv")


def main():
    out_dir = os.path.join(PKG_ROOT, "out")
    gds = os.path.join(out_dir, GDS_NAME)
    if not os.path.exists(gds):
        cfg = dict(chip_build.CFG)
        cfg["out_dir"] = out_dir
        chip_build.build(cfg)

    ly = kdb.Layout()
    ly.read(gds)

    print("== view boxes (um) ==")
    boxes = views.build_boxes(ly)
    for name, box, w, h in boxes:
        print("  %-8s %-38s %dx%d" % (name, tuple(round(v, 2) for v in box), w, h))

    lv = klay.LayoutView()
    lv.show_layout(ly, False)
    written = views.export_all(lv, out_dir, prefix="view")
    for path in written:
        print("  wrote %-52s %d B" % (os.path.basename(path), os.path.getsize(path)))

    figs = [charts.parameter_figure(CSV, os.path.join(out_dir, "chart_parameters.png")),
            charts.gap_histogram(CSV, os.path.join(out_dir, "chart_gaps.png"))]
    for path in figs:
        print("  wrote %-52s %d B" % (os.path.basename(path), os.path.getsize(path)))

    small = [p for p in written + figs if os.path.getsize(p) < 2000]
    print("\nvisuals: %d images, %d suspiciously small" % (len(written + figs), len(small)))
    return 1 if small else 0


if __name__ == "__main__":
    sys.exit(main())
