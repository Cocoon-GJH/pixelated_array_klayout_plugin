"""KLayout GUI integration: one Tools entry that opens the Pixelated Array dialog.

The autorun macro calls :func:`install_menu_once`.  Every entry point degrades to a
no-op when there is no main window (``klayout -b`` / plain Python), so the package keeps
working headless and is safe to import anywhere.

All user tasks live inside the single modeless dialog (``builder.ChipBuilderDialog``):
layout settings first, advanced settings folded away, and verification / export actions
revealed only after a successful build.
"""
import os

import pya

MENU = "tools_menu"

#: the only menu entry exposed by this package
ACTIONS = (
    ("design100_open", "Pixelated Array...", "_open_builder"),
)

#: flat entries added by earlier releases; removed when present in an already-open session
LEGACY_ACTIONS = (
    "design100_build_chip",
    "design100_single_patch",
    "design100_verify",
    "design100_show_violations",
    "design100_export_png",
    "design100_export_views",
    "design100_statistics",
)

#: keep the modeless dialog alive for the lifetime of the KLayout session
_builder_dialog = None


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
    """Install the single Tools entry and remove the old flat entries if present.

    Returns True when the menu changed (an item was added or a legacy item removed).
    """
    mw = _main_window()
    if mw is None:
        return False

    menu = mw.menu()
    changed = False
    for legacy in LEGACY_ACTIONS:
        path = "%s.%s" % (MENU, legacy)
        if menu.action(path) is not None:
            menu.delete_item(path)
            changed = True

    for name, title, handler in ACTIONS:
        path = "%s.%s" % (MENU, name)
        if menu.action(path) is not None:
            continue
        action = pya.Action()
        action.title = title
        _connect(action, globals()[handler])
        menu.insert_item(MENU + ".end", name, action)
        changed = True
    return changed


# --------------------------------------------------------------------------- actions
def _open_builder():
    """Open (or raise) the single modeless Pixelated Array dialog."""
    global _builder_dialog
    mw = _main_window()
    if mw is None:
        return
    try:
        if _builder_dialog is None:
            from . import builder
            _builder_dialog = builder.ChipBuilderDialog(
                mw, mw, status=_status, error=_error,
                get_view=_view_or_new, out_dir=out_dir())
        _builder_dialog.show()
        try:
            _builder_dialog.raise_()
        except Exception:
            pass
    except Exception as exc:
        _error("Pixelated Array: failed to open dialog", str(exc))
