"""Headless sanity test of the GUI module: everything must no-op without a main window.

    klayout -b -r tests/smoke_ui.py
    python tests/smoke_ui.py        # same expectation (pya from the pip package)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import design100                                       # noqa: E402
from design100 import ui                               # noqa: E402


def main():
    print("version            :", design100.__version__)
    print("package root       :", ui.package_root())
    print("actions            :", [name for name, _title, _fn in ui.ACTIONS])

    installed = ui.install_menu_once()
    print("install_menu_once  :", installed)
    if installed:
        print("FAIL: expected no-op without a main window")
        return 1

    # every handler must return quietly when there is no GUI
    for handler in (ui._build_full_chip, ui._single_patch, ui._verify_chip, ui._show_violations,
                    ui._export_view, ui._export_views, ui._statistics):
        handler()
    print("handlers no-op     : OK")

    from design100 import dialogs
    no_dialog = dialogs.ask_patch_params() is None
    print("dialog no-op       :", no_dialog)
    empty_report = dict(results=[], total=0, failed=[], skipped=[], markers=[])
    no_report = dialogs.show_report(empty_report) is False
    print("report dialog no-op:", no_report)
    if not (no_dialog and no_report):
        print("FAIL: dialogs must not open without a main window")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
