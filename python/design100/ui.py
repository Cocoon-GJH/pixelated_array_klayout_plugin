"""GUI integration for the KLayout application: menu entries and their actions.

The autorun macro calls :func:`install_menu_once`.  Every entry point degrades to a
no-op when there is no main window (``klayout -b`` / plain Python), so the package keeps
working headless and is safe to import anywhere.

Menu layout note: the entries are currently added flat to ``Tools`` with a
``design_100:`` prefix.  A real sub-menu (``Tools > design_100 > ...``) needs
``AbstractMenu.insert_menu`` whose path syntax is still unverified on 0.29.4 (see the
development plan, section 12), so this is the conservative version.
"""
import os

import pya

from . import build as chip_build
from . import checks
from . import views

MENU = "tools_menu"
GDS_NAME = "design_100_10x10_pcell.gds"
REPORT_NAME = "verify_report.txt"
PNG_NAME = "design100_view.png"

#: (internal action name, menu title, handler name)
ACTIONS = (
    ("design100_build_chip", "design_100: build full chip", "_build_full_chip"),
    ("design100_single_patch", "design_100: single patch...", "_single_patch"),
    ("design100_verify", "design_100: verify chip", "_verify_chip"),
    ("design100_show_violations", "design_100: show violations", "_show_violations"),
    ("design100_export_png", "design_100: export view as PNG", "_export_view"),
    ("design100_export_views", "design_100: export standard views", "_export_views"),
    ("design100_statistics", "design_100: statistics charts", "_statistics"),
)

#: report of the most recent verification, used by the "show violations" action
_last_report = None


# --------------------------------------------------------------------------- helpers
def package_root():
    """<package>/python/design100/ui.py -> <package>"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def out_dir():
    path = os.path.join(package_root(), "out")
    os.makedirs(path, exist_ok=True)
    return path


def _main_window():
    try:
        return pya.Application.instance().main_window()
    except Exception:                    # not running inside the GUI
        return None


def _connect(action, callback):
    """KLayout events are connected by assignment; keep a fallback for older APIs."""
    try:
        action.on_triggered = callback
        return True
    except Exception:
        pass
    try:
        action.on_triggered(callback)
        return True
    except Exception:
        return False


def _status(mw, text, timeout=5000):
    try:
        mw.statusBar().showMessage(text, timeout)
    except Exception:
        print(text)


def _info(title, text):
    try:
        pya.QMessageBox.information(None, title, text)
    except Exception:
        print("%s: %s" % (title, text))


def _error(title, text):
    try:
        pya.QMessageBox.critical(None, title, text)
    except Exception:
        print("ERROR %s: %s" % (title, text))


def _view_or_new(mw):
    """Current view, or a fresh empty one (a brand-new KLayout session has none)."""
    view = mw.current_view()
    if view is not None:
        return view
    try:
        mw.create_layout(0)
    except Exception:
        return None
    return mw.current_view()


# --------------------------------------------------------------------------- menu
def install_menu_once():
    """Add the ``Tools`` entries if missing.  Returns True when something was added."""
    mw = _main_window()
    if mw is None:
        return False

    menu = mw.menu()
    added = False
    for name, title, handler in ACTIONS:
        path = "%s.%s" % (MENU, name)
        if menu.action(path) is not None:        # already installed
            continue
        action = pya.Action()
        action.title = title
        _connect(action, globals()[handler])
        menu.insert_item(MENU + ".end", name, action)
        added = True
    return added


# --------------------------------------------------------------------------- actions
def _build_full_chip():
    mw = _main_window()
    if mw is None:
        return
    try:
        cfg = dict(chip_build.CFG)
        cfg["out_dir"] = out_dir()
        layout, _table, summary = chip_build.build(cfg)

        view = _view_or_new(mw)
        if view is not None:
            view.show_layout(layout, True)
            view.zoom_fit()

        _status(mw, "design_100: %d patches, %d pillars, GDS %d B"
                % (summary["patches"], summary["pillars_total"], summary["gds_bytes"]))
    except Exception as exc:
        _error("design_100: build failed", str(exc))


def _run_checks():
    """Verify the chip in ``out/`` (building it first if needed); returns the report."""
    gds = os.path.join(out_dir(), GDS_NAME)
    if not os.path.exists(gds):
        cfg = dict(chip_build.CFG)
        cfg["out_dir"] = out_dir()
        chip_build.build(cfg)
    return checks.run(gds,
                      os.path.join(package_root(), "data", "design_100_patches_1nm.csv"),
                      os.path.join(out_dir(), REPORT_NAME))


def _single_patch():
    """Ask for one patch's parameters and show the resulting field in the current view."""
    mw = _main_window()
    if mw is None:
        return
    try:
        from . import dialogs                        # lazy: only needed in the GUI

        params = dialogs.ask_patch_params(mw)
        if not params:
            _status(mw, "design_100: single patch cancelled")
            return

        layout = chip_build.build_single_patch(**params)
        view = _view_or_new(mw)
        if view is not None:
            view.show_layout(layout, True)
            view.zoom_fit()
        _status(mw, "design_100: single patch Px=%d Py=%d R=%d, %d vertices"
                % (params["px_nm"], params["py_nm"], params["r_nm"], params["npts"]))
    except Exception as exc:
        _error("design_100: single patch failed", str(exc))


def _verify_chip():
    global _last_report
    mw = _main_window()
    if mw is None:
        return
    try:
        _last_report = _run_checks()
        text = "%d checks, %d failed, %d skipped" % (
            _last_report["total"], len(_last_report["failed"]), len(_last_report["skipped"]))
        _status(mw, "design_100: " + text)

        from . import dialogs                    # lazy: GUI-only helper
        if not dialogs.show_report(_last_report, mw):
            _info("design_100 verification", text)
    except Exception as exc:
        _error("design_100: verification failed", str(exc))


def _show_violations():
    """Draw the geometry of the last verification's failures as view markers."""
    global _last_report
    mw = _main_window()
    if mw is None:
        return
    try:
        view = mw.current_view()
        if view is None:
            _status(mw, "design_100: no view to annotate")
            return

        if _last_report is None:
            _last_report = _run_checks()

        view.clear_markers()
        count = 0
        for item in _last_report["markers"]:
            for box in item["geom"]:
                marker = pya.Marker()
                marker.set_box(pya.DBox(float(box[0]), float(box[1]),
                                        float(box[2]), float(box[3])))
                view.add_marker(marker)
                count += 1

        if count == 0:
            _status(mw, "design_100: no violations to show")
        else:
            view.zoom_fit()
            _status(mw, "design_100: %d violation marker(s) for %d check(s)"
                    % (count, len(_last_report["markers"])))
    except Exception as exc:
        _error("design_100: marker display failed", str(exc))


def _export_view():
    mw = _main_window()
    if mw is None:
        return
    try:
        view = mw.current_view()
        if view is None:
            _status(mw, "design_100: no view to export")
            return
        path = os.path.join(out_dir(), PNG_NAME)
        view.save_image(path, 1600, 1600)
        _status(mw, "design_100: wrote " + path)
    except Exception as exc:
        _error("design_100: export failed", str(exc))


def _export_views():
    """Export the standard set of views (chip / patch / detail / label)."""
    mw = _main_window()
    if mw is None:
        return
    try:
        view = mw.current_view()
        if view is None:
            _status(mw, "design_100: no view to export")
            return
        written = views.export_all(view, out_dir(), prefix="view")
        _status(mw, "design_100: wrote %d images to %s" % (len(written), out_dir()))
    except Exception as exc:
        _error("design_100: view export failed", str(exc))


def _statistics():
    """Draw the parameter / gap charts (matplotlib is imported lazily)."""
    mw = _main_window()
    if mw is None:
        return
    try:
        from . import charts                       # lazy: keeps KLayout startup light

        csv_path = os.path.join(package_root(), "data", "design_100_patches_1nm.csv")
        figs = (charts.parameter_figure(csv_path, os.path.join(out_dir(), "chart_parameters.png")),
                charts.gap_histogram(csv_path, os.path.join(out_dir(), "chart_gaps.png")))
        _status(mw, "design_100: wrote %d charts to %s" % (len(figs), out_dir()))
    except Exception as exc:
        _error("design_100: statistics failed", str(exc))
