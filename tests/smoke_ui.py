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
from design100 import ui, builder                      # noqa: E402


def main():
    print("version            :", design100.__version__)
    print("package root       :", ui.package_root())
    print("actions            :", [name for name, _title, _fn in ui.ACTIONS])

    if len(ui.ACTIONS) != 1:
        print("FAIL: expected exactly one top-level menu action")
        return 1
    if ui.ACTIONS[0][0] != "design100_open":
        print("FAIL: unexpected action name")
        return 1
    if not hasattr(builder, "ChipBuilderDialog"):
        print("FAIL: builder dialog class missing")
        return 1

    installed = ui.install_menu_once()
    print("install_menu_once  :", installed)
    if installed:
        print("FAIL: expected no-op without a main window")
        return 1

    # the single handler must return quietly when there is no GUI
    ui._open_builder()
    print("open builder no-op : OK")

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
