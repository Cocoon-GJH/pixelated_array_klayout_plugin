"""Headless test: failures must carry marker geometry.

Builds a deliberately broken chip (pitch 45 um < 50 um field -> arrays overlap) and
checks that the verification reports failures *with* geometry for the GUI to highlight.

    klayout -b -r tests/smoke_violations.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import design100                                       # noqa: E402
from design100 import build as chip_build, checks      # noqa: E402

CSV = os.path.join(PKG_ROOT, "data", "design_100_patches_1nm.csv")


def main():
    out_dir = os.path.join(PKG_ROOT, "out")

    # --- good chip: no failures, no markers -------------------------------------
    good_gds = os.path.join(out_dir, "design_100_10x10_pcell.gds")
    good_cfg = dict(chip_build.CFG)
    good_cfg["out_dir"] = out_dir
    if not os.path.exists(good_gds):
        chip_build.build(good_cfg)
    good = checks.run(good_gds, CSV, cfg=good_cfg)
    print("good  : failed=%d skipped=%d markers=%d"
          % (len(good["failed"]), len(good["skipped"]), len(good["markers"])))

    # --- broken chip: overlapping arrays ----------------------------------------
    cfg = dict(chip_build.CFG)
    cfg["pitch_um"] = 45.0
    cfg["out_dir"] = os.path.join(out_dir, "broken")
    _ly, _table, summary = chip_build.build(cfg)
    bad = checks.run(summary["gds"], CSV, cfg=cfg)
    print("broken: failed=%d skipped=%d markers=%d"
          % (len(bad["failed"]), len(bad["skipped"]), len(bad["markers"])))
    for marker in bad["markers"][:4]:
        print("   - %-46s %d box(es), first=%s"
              % (marker["name"][:46], len(marker["geom"]),
                 tuple(round(v, 3) for v in marker["geom"][0])))

    ok = (not good["failed"] and not good["markers"]
          and bad["failed"] and bad["markers"])
    print("\nviolations: %s" % ("OK" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
