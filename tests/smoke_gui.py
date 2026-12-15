"""Automated headless GUI smoke test of the single dialog.

    klayout -b -r tests/smoke_gui.py

This creates a QApplication explicitly (KLayout batch mode has none) and drives the
modeless ChipBuilderDialog without showing the real main window.  It checks the
progressive-disclosure contract: result actions are hidden before a build, appear after a
successful build, and hide again when a setting changes.
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG_ROOT, "python"))

import pya                                             # noqa: E402


def main():
    qapp = None
    if pya.Application.instance().main_window() is None:
        qapp = pya.QApplication([])
    import design100                                   # noqa: E402
    from design100 import builder, ui                  # noqa: E402

    check_list = []

    def check(name, ok, detail=""):
        check_list.append((name, bool(ok), detail))
        print("%s  %-42s %s" % ("PASS" if ok else "FAIL", name, detail))

    def pump():
        if qapp is not None:
            qapp.processEvents()

    try:
        view = pya.LayoutView()
        errors = []
        out_dir = os.path.join(PKG_ROOT, "out", "gui_smoke")
        dlg = builder.ChipBuilderDialog(
            None, None,
            status=lambda *a: None,
            error=lambda *a: errors.append(a),
            get_view=lambda mw: view,
            out_dir=out_dir)
        dlg.show()
        pump()

        check("dialog constructed", True)
        check("result hidden before build", not dlg.result_group.isVisible(),
              dlg.result_group.isVisible())
        check("advanced hidden initially", not dlg.advanced_group.isVisible(),
              dlg.advanced_group.isVisible())

        dlg.n_spin.setValue(10)
        dlg.rows_spin.setValue(4)
        dlg.cols_spin.setValue(3)
        pump()
        check("layout hint updates", "10 patch(es) in 4 x 3, 2 empty slot(s)" in dlg.layout_hint.text,
              dlg.layout_hint.text)

        dlg._on_build()
        pump()
        summary = dlg._built_summary
        check("build succeeded", summary is not None and not errors, errors)
        if summary:
            check("build layout N/rows/cols",
                  (summary["patches"], summary["rows"], summary["cols"],
                   summary["empty_slots"]) == (10, 4, 3, 2),
                  (summary["patches"], summary["rows"], summary["cols"],
                   summary["empty_slots"]))
            check("GDS written", os.path.exists(summary["gds"]), summary["gds"])
            check("result visible after build", dlg.result_group.isVisible())
            check("verify enabled", dlg.verify_btn.isEnabled())
            check("result text mentions paste count",
                  "Definitions used: 10 of 100 supplied" in dlg.result_text.toPlainText())

        dlg._on_verify()
        pump()
        check("verification ran", dlg._report is not None and not errors)
        if dlg._report:
            check("verification has no failures", not dlg._report["failed"],
                  (dlg._report["total"], len(dlg._report["failed"])))

        dlg._toggle_advanced()
        pump()
        check("advanced expands", dlg.advanced_group.isVisible())

        dlg._on_export_views()
        pump()
        check("views exported", "Exported 4 view image(s)" in dlg.result_text.toPlainText())

        dlg.n_spin.setValue(9)
        pump()
        check("result hides after edit", not dlg.result_group.isVisible())
        check("built state cleared", dlg._built_summary is None)

        # paste 3-column definitions into the text box and rebuild
        pasted = "Px_nm, Py_nm, R_nm\n" + "\n".join(
            "%d, 310, 54" % (308 + i) for i in range(10))
        dlg.defs_edit.setPlainText(pasted)
        dlg.n_spin.setValue(10)
        dlg.rows_spin.setValue(4)
        dlg.cols_spin.setValue(3)
        pump()
        dlg._on_build()
        pump()
        summary2 = dlg._built_summary
        check("pasted 3-column definitions build",
              summary2 is not None and summary2["definition_count"] == 10
              and summary2["patches"] == 10,
              summary2 and (summary2["definition_count"], summary2["patches"]))
        check("pasted text result shows 10 of 10",
              "Definitions used: 10 of 10 supplied" in dlg.result_text.toPlainText())

        check("dialog visible before close", dlg.isVisible())
        dlg.close_btn.click()
        pump()
        check("close button hides dialog", not dlg.isVisible(), dlg.isVisible())
    except Exception:
        print(traceback.format_exc())
        check("no exception", False)

    failed = sum(0 if ok else 1 for _n, ok, _d in check_list)
    print("\ngui smoke: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
