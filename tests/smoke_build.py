"""Headless smoke test: build the whole chip with the packaged modules.

Run it with KLayout (that is the interpreter that owns the PCells):

    klayout -b -r tests/smoke_build.py

It writes into ``<repo>/out`` and fails (non-zero exit) if the result deviates from the
reference numbers of the design (1 400 231 pillars, 113 306 byte GDS on KLayout 0.29.4).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)                      # tests/ -> package root
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import design100                                       # noqa: E402
from design100 import build as chip_build              # noqa: E402

EXPECTED = dict(pillars=1400231, gds_bytes=113306, patches=100, cells=228)


def main():
    cfg = dict(chip_build.CFG)
    cfg["out_dir"] = os.path.join(PKG_ROOT, "out")
    ly, table, summary = chip_build.build(cfg)

    checks = [
        ("patches", summary["patches"], EXPECTED["patches"]),
        ("pillars", summary["pillars_total"], EXPECTED["pillars"]),
        ("cells", summary["cells_in_layout"], EXPECTED["cells"]),
        ("gds bytes", summary["gds_bytes"], EXPECTED["gds_bytes"]),
    ]
    failed = 0
    for name, got, want in checks:
        ok = got == want
        failed += 0 if ok else 1
        print("%s  %-10s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))

    print("chip size (um):", summary["bbox_size_um"])
    print("smoke: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
