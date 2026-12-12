"""Headless check test: build the chip, then run the packaged verification.

    klayout -b -r tests/smoke_checks.py      # 23 PASS + 1 SKIP (no gdstk in KLayout Python)
    python  tests/smoke_checks.py            # 24 PASS          (with gdstk installed)

Exit code 0 = no failed checks (SKIP is allowed).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import design100                                       # noqa: E402
from design100 import build as chip_build, checks      # noqa: E402

GDS_NAME = "design_100_10x10_pcell.gds"


def main():
    out_dir = os.path.join(PKG_ROOT, "out")
    gds = os.path.join(out_dir, GDS_NAME)
    csv = os.path.join(PKG_ROOT, "data", "design_100_patches_1nm.csv")

    if not os.path.exists(gds):
        cfg = dict(chip_build.CFG)
        cfg["out_dir"] = out_dir
        chip_build.build(cfg)

    rep = checks.run(gds, csv, os.path.join(out_dir, "verify_report.txt"))
    text = checks.format_report(rep)
    summary_line = "%d checks, %d failed, %d skipped" % (
        rep["total"], len(rep["failed"]), len(rep["skipped"]))
    print("\nreport text: %d lines, summary line present=%s"
          % (len(text.splitlines()), summary_line in text))
    print("summary: total=%d passed=%d failed=%d skipped=%d ok=%s"
          % (rep["total"],
             rep["total"] - len(rep["failed"]) - len(rep["skipped"]),
             len(rep["failed"]), len(rep["skipped"]), rep["ok"]))
    return 0 if (rep["ok"] and summary_line in text) else 1


if __name__ == "__main__":
    sys.exit(main())
