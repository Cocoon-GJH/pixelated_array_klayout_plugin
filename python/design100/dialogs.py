"""Qt dialogs for the GUI actions.

Only meaningful inside the KLayout application: without a main window (``klayout -b`` or
plain Python) :func:`ask_patch_params` returns ``None`` instead of creating widgets.
"""
import pya

from . import geometry

#: sensible starting values = the first row of the design table
DEFAULTS = dict(px_nm=308, py_nm=310, r_nm=54, size_um=50.0, npts=12, mode="inscribed")


def _has_gui():
    try:
        return pya.Application.instance().main_window() is not None
    except Exception:
        return False


def _connect(widget, event, callback):
    """KLayout events are connected by assignment; fall back to the call form."""
    try:
        setattr(widget, event, callback)
        return True
    except Exception:
        pass
    try:
        getattr(widget, event)(callback)
        return True
    except Exception:
        return False


class PatchDialog(pya.QDialog):
    """Ask for the parameters of one patch (Px / Py / R / field size / vertices / mode)."""

    def __init__(self, parent=None, defaults=None):
        super(PatchDialog, self).__init__(parent)
        values = dict(DEFAULTS)
        values.update(defaults or {})
        self.setWindowTitle("design_100: single patch")

        self.px = pya.QSpinBox()
        self.px.setRange(2, 5000)
        self.px.setValue(int(values["px_nm"]))

        self.py = pya.QSpinBox()
        self.py.setRange(2, 5000)
        self.py.setValue(int(values["py_nm"]))

        self.r = pya.QSpinBox()
        self.r.setRange(1, 2000)
        self.r.setValue(int(values["r_nm"]))

        self.size = pya.QDoubleSpinBox()
        self.size.setRange(1.0, 1000.0)
        self.size.setValue(float(values["size_um"]))

        self.npts = pya.QSpinBox()
        self.npts.setRange(3, 64)
        self.npts.setValue(int(values["npts"]))

        self.mode = pya.QComboBox()
        self.mode.addItems(list(geometry.R_MODES))
        try:
            self.mode.setCurrentIndex(list(geometry.R_MODES).index(values["mode"]))
        except Exception:
            pass

        form = pya.QFormLayout()
        form.addRow("Px (nm)", self.px)
        form.addRow("Py (nm)", self.py)
        form.addRow("R (nm)", self.r)
        form.addRow("field size (um)", self.size)
        form.addRow("polygon vertices", self.npts)
        form.addRow("radius mode", self.mode)

        ok = pya.QPushButton("OK")
        cancel = pya.QPushButton("Cancel")
        _connect(ok, "clicked", self.accept)
        _connect(cancel, "clicked", self.reject)

        buttons = pya.QHBoxLayout()
        buttons.addWidget(ok)
        buttons.addWidget(cancel)

        box = pya.QVBoxLayout()
        box.addLayout(form)
        box.addLayout(buttons)
        self.setLayout(box)

    def values(self):
        """Current dialog contents as keyword arguments for ``build_single_patch``."""
        return dict(px_nm=self.px.value(), py_nm=self.py.value(), r_nm=self.r.value(),
                    size_um=self.size.value(), npts=self.npts.value(),
                    mode=str(self.mode.currentText()))


def ask_patch_params(parent=None, defaults=None):
    """Show the dialog; returns the parameter dict, or None when cancelled / no GUI."""
    if not _has_gui():
        return None
    try:
        dlg = PatchDialog(parent, defaults)
        if dlg.exec_():
            return dlg.values()
    except Exception as exc:                    # never let a dialog break the session
        print("design_100: parameter dialog failed: %s" % exc)
    return None


def show_report(report, parent=None, title="design_100 verification"):
    """Show the verification report in a scrollable dialog.

    Returns True if a dialog was shown; False without a GUI (the caller then falls back
    to the status bar / console).
    """
    if not _has_gui():
        return False
    try:
        from . import checks                    # local import keeps this module light

        dlg = pya.QDialog(parent)
        dlg.setWindowTitle(title)
        dlg.resize(760, 560)

        view = pya.QTextEdit()
        view.setPlainText(checks.format_report(report))
        view.setReadOnly(True)

        close = pya.QPushButton("Close")
        _connect(close, "clicked", dlg.accept)

        box = pya.QVBoxLayout()
        box.addWidget(view)
        box.addWidget(close)
        dlg.setLayout(box)
        dlg.exec_()
        return True
    except Exception as exc:
        print("design_100: report dialog failed: %s" % exc)
        return False
