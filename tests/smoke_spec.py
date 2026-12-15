"""Headless tests for the shared spec/parser layer.

    klayout -b -r tests/smoke_spec.py

Covers the pasted patch-definition formats and N / rows / columns validation.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

from design100 import spec                              # noqa: E402


def main():
    checks = []

    # 3 columns, comma + whitespace + comments + header
    text3 = ("# pasted definitions\n"
             "Px_nm, Py_nm, R_nm\n"
             "308, 310, 54\n"
             "312 580 80\n"
             "318;512;73\n")
    rows = spec.parse_table_text(text3)
    checks.append(("3-column parsed", len(rows) == 3, len(rows)))
    checks.append(("3-column values", rows[0] == (0, 308, 310, 54)
                   and rows[2] == (2, 318, 512, 73), rows))

    # 4 columns are sorted by the leading index
    text4 = "idx,Px_nm,Py_nm,R_nm\n2,320,549,93\n0,308,310,54\n1,312,580,80\n"
    rows4 = spec.parse_table_text(text4)
    checks.append(("4-column sorted", rows4 == [(0, 308, 310, 54),
                                               (1, 312, 580, 80),
                                               (2, 320, 549, 93)], rows4))

    # default CSV still parses to 100 rows, 0..99
    default_rows = spec.read_table(spec.DEFAULT_CSV)
    checks.append(("default table", len(default_rows) == 100
                   and [r[0] for r in default_rows] == list(range(100)),
                   len(default_rows)))

    # N=10 in 4 rows x 3 columns leaves 2 empty slots and uses the first 10 definitions
    resolved = spec.resolve_config(
        dict(spec.DEFAULT_CFG, patches=10, rows=4, cols=3), table_text=text3 * 4)
    checks.append(("resolved N/rows/cols",
                   (resolved["patches"], resolved["rows"], resolved["cols"],
                    resolved["slots"], resolved["empty_slots"]) == (10, 4, 3, 12, 2),
                   (resolved["patches"], resolved["rows"], resolved["cols"],
                    resolved["empty_slots"])))
    checks.append(("selected renumbered",
                   [r[0] for r in resolved["definitions"]] == list(range(10)),
                   [r[0] for r in resolved["definitions"]]))
    checks.append(("custom output stem",
                   resolved["output_stem"] == "design_10_4x3_pcell",
                   resolved["output_stem"]))
    checks.append(("default output stem",
                   spec.output_stem(100, 10, 10) == "design_100_10x10_pcell",
                   spec.output_stem(100, 10, 10)))

    # capacity smaller than N is rejected
    try:
        spec.resolve_config(dict(spec.DEFAULT_CFG, patches=10, rows=3, cols=3),
                            table_text=text3 * 4)
        capacity_ok = False
    except ValueError:
        capacity_ok = True
    checks.append(("capacity < N rejected", capacity_ok, capacity_ok))

    # N larger than supplied definitions is rejected
    try:
        spec.resolve_config(dict(spec.DEFAULT_CFG, patches=13, rows=4, cols=4),
                            table_text=text3 * 4)
        supply_ok = False
    except ValueError:
        supply_ok = True
    checks.append(("N > definitions rejected", supply_ok, supply_ok))

    # mixing 3- and 4-column rows is rejected
    try:
        spec.parse_table_text("308,310,54\n0,312,580,80\n")
        mixed_ok = False
    except ValueError:
        mixed_ok = True
    checks.append(("mixed row formats rejected", mixed_ok, mixed_ok))

    failed = 0
    for name, ok, detail in checks:
        failed += 0 if ok else 1
        print("%s  %-32s %s" % ("PASS" if ok else "FAIL", name, detail))
    print("\nspec: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
