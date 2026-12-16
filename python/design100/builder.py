"""The single, task-oriented Pixelated Array dialog.

Only the top-level action lives in the Tools menu.  The dialog starts with the layout
settings (N / rows / columns), the pasted patch definitions and one primary button.
Advanced geometry and the result actions (verify, violations, export, statistics) are
revealed only after the user opens Advanced or finishes a successful build.
"""
import os

import klayout.db as kdb
import klayout.lay as klay
from klayout import QtWidgets as qw

from . import build as chip_build
from . import checks
from . import geometry
from . import spec
from . import views


def _connect(widget, event, callback):
    """KLayout Qt events can be assigned (preferred) or connected as a callable."""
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


class ChipBuilderDialog(qw.QDialog):
    """Modeless builder dialog: Preview first, then Build expands the results."""

    def __init__(self, parent, main_window, status, error, get_view, out_dir,
                 defaults=None, table_text=None):
        super(ChipBuilderDialog, self).__init__(parent)
        self.mw = main_window
        self._status_cb = status
        self._error_cb = error
        self._get_view_cb = get_view
        self.out_dir = out_dir
        self._advanced_open = False
        self._preview_view = None
        self._preview_layout = None
        self._built_view = None
        self._built_cfg = None
        self._built_text = None
        self._built_resolved = None
        self._built_summary = None
        self._report = None

        values = dict(
            patches=100, rows=10, cols=10,
            pitch_um=100.0, field_um=50.0,
            npts=12, r_mode="inscribed",
        )
        values.update(defaults or {})
        text = table_text if table_text is not None else spec.default_table_text()

        self.setWindowTitle("Pixelated Array")
        self.setModal(False)

        self.layout_group = qw.QGroupBox("Layout")
        self.n_spin = qw.QSpinBox()
        self.n_spin.setRange(1, 1000)
        self.n_spin.setValue(int(values["patches"]))
        self.rows_spin = qw.QSpinBox()
        self.rows_spin.setRange(1, 1000)
        self.rows_spin.setValue(int(values["rows"]))
        self.cols_spin = qw.QSpinBox()
        self.cols_spin.setRange(1, 1000)
        self.cols_spin.setValue(int(values["cols"]))
        self.layout_hint = qw.QLabel("")
        self.layout_hint.setWordWrap(True)

        layout_form = qw.QFormLayout()
        layout_form.addRow("Patches (N)", self.n_spin)
        layout_form.addRow("Rows", self.rows_spin)
        layout_form.addRow("Columns", self.cols_spin)
        layout_form.addRow("", self.layout_hint)
        self.layout_group.setLayout(layout_form)
        self.layout_group.setMinimumWidth(320)

        self.defs_group = qw.QGroupBox("Patch definitions")
        self.defs_help = qw.QLabel(
            "One patch per line: Px_nm, Py_nm, R_nm (optional leading idx). "
            "Comma, semicolon or whitespace separated; # or // comments are ignored.")
        self.defs_help.setWordWrap(True)
        self.defs_edit = qw.QTextEdit()
        self.defs_edit.setPlainText(text)
        self.defs_edit.setReadOnly(False)
        self.defs_edit.setAcceptRichText(False)
        self.defs_edit.setMinimumHeight(180)
        defs_box = qw.QVBoxLayout()
        defs_box.addWidget(self.defs_help)
        defs_box.addWidget(self.defs_edit)
        self.defs_group.setLayout(defs_box)
        self.defs_group.setMinimumWidth(600)

        self.advanced_toggle = qw.QPushButton("Advanced \u25b8")
        self.advanced_group = qw.QGroupBox("Advanced")
        self.pitch_spin = qw.QDoubleSpinBox()
        self.pitch_spin.setRange(1.0, 10000.0)
        self.pitch_spin.setDecimals(3)
        self.pitch_spin.setSuffix(" um")
        self.pitch_spin.setValue(float(values["pitch_um"]))
        self.field_spin = qw.QDoubleSpinBox()
        self.field_spin.setRange(1.0, 10000.0)
        self.field_spin.setDecimals(3)
        self.field_spin.setSuffix(" um")
        self.field_spin.setValue(float(values["field_um"]))
        self.npts_spin = qw.QSpinBox()
        self.npts_spin.setRange(3, 64)
        self.npts_spin.setValue(int(values["npts"]))
        self.mode_combo = qw.QComboBox()
        self.mode_combo.addItems(list(geometry.R_MODES))
        try:
            self.mode_combo.setCurrentIndex(list(geometry.R_MODES).index(values["r_mode"]))
        except Exception:
            pass
        advanced_form = qw.QFormLayout()
        advanced_form.addRow("Pitch", self.pitch_spin)
        advanced_form.addRow("Field size", self.field_spin)
        advanced_form.addRow("Pillar vertices", self.npts_spin)
        advanced_form.addRow("Radius mode", self.mode_combo)
        self.advanced_group.setLayout(advanced_form)
        self.advanced_group.setVisible(False)

        self.preview_btn = qw.QPushButton("Preview")
        self.build_btn = qw.QPushButton("Build")
        self.build_btn.setDefault(True)
        self.single_btn = qw.QPushButton("Single patch...")
        self.close_btn = qw.QPushButton("Close")

        buttons = qw.QHBoxLayout()
        buttons.addWidget(self.preview_btn)
        buttons.addWidget(self.build_btn)
        buttons.addWidget(self.single_btn)
        buttons.addStretch()
        buttons.addWidget(self.close_btn)

        self.result_group = qw.QGroupBox("Result")
        self.result_text = qw.QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMinimumHeight(130)
        self.verify_btn = qw.QPushButton("Verify")
        self.violations_btn = qw.QPushButton("Show violations")
        self.export_btn = qw.QPushButton("Export views")
        self.charts_btn = qw.QPushButton("Statistics")
        for button in (self.verify_btn, self.violations_btn,
                       self.export_btn, self.charts_btn):
            button.setEnabled(False)
        result_buttons = qw.QHBoxLayout()
        result_buttons.addWidget(self.verify_btn)
        result_buttons.addWidget(self.violations_btn)
        result_buttons.addWidget(self.export_btn)
        result_buttons.addWidget(self.charts_btn)
        result_buttons.addStretch()
        result_box = qw.QVBoxLayout()
        result_box.addWidget(self.result_text)
        result_box.addLayout(result_buttons)
        self.result_group.setLayout(result_box)
        self.result_group.setVisible(False)

        left_column = qw.QVBoxLayout()
        left_column.addWidget(self.layout_group)
        left_column.addWidget(self.advanced_toggle)
        left_column.addWidget(self.advanced_group)
        left_column.addStretch()

        right_column = qw.QVBoxLayout()
        right_column.addWidget(self.defs_group)
        right_column.addStretch()

        main_row = qw.QHBoxLayout()
        main_row.addLayout(left_column, 0)
        main_row.addLayout(right_column, 1)

        box = qw.QVBoxLayout()
        box.addLayout(main_row)
        box.addLayout(buttons)
        box.addWidget(self.result_group)
        self.setLayout(box)

        _connect(self.n_spin, "valueChanged", self._on_config_changed)
        _connect(self.rows_spin, "valueChanged", self._on_config_changed)
        _connect(self.cols_spin, "valueChanged", self._on_config_changed)
        _connect(self.pitch_spin, "valueChanged", self._on_config_changed)
        _connect(self.field_spin, "valueChanged", self._on_config_changed)
        _connect(self.npts_spin, "valueChanged", self._on_config_changed)
        _connect(self.mode_combo, "currentIndexChanged", self._on_config_changed)
        _connect(self.defs_edit, "textChanged", self._on_config_changed)
        _connect(self.advanced_toggle, "clicked", self._toggle_advanced)
        _connect(self.preview_btn, "clicked", self._on_preview)
        _connect(self.build_btn, "clicked", self._on_build)
        _connect(self.single_btn, "clicked", self._on_single_patch)
        # clicked passes a checked boolean; absorb it before calling reject()
        _connect(self.close_btn, "clicked", lambda *args: self.reject())
        _connect(self.verify_btn, "clicked", self._on_verify)
        _connect(self.violations_btn, "clicked", self._on_show_violations)
        _connect(self.export_btn, "clicked", self._on_export_views)
        _connect(self.charts_btn, "clicked", self._on_statistics)

        self.setMinimumWidth(960)
        self.resize(1000, 420)
        self._refresh_validation()
        self.adjustSize()

    # ------------------------------------------------------------------ helpers
    def _config(self):
        return dict(
            patches=self.n_spin.value,
            rows=self.rows_spin.value,
            cols=self.cols_spin.value,
            pitch_um=self.pitch_spin.value,
            field_um=self.field_spin.value,
            npts=self.npts_spin.value,
            r_mode=str(self.mode_combo.currentText),
            out_dir=self.out_dir,
        )

    def _definition_text(self):
        return self.defs_edit.toPlainText()

    def _resolve_current(self):
        cfg = self._config()
        text = self._definition_text()
        return spec.resolve_config(cfg, table_text=text), cfg, text

    def _refresh_validation(self):
        try:
            resolved, _cfg, _text = self._resolve_current()
        except Exception as exc:
            message = str(exc).splitlines()[0]
            if len(message) > 150:
                message = message[:147] + "..."
            self.layout_hint.setText("Invalid: " + message)
        else:
            self.layout_hint.setText(
                "%d patch(es) in %d x %d, %d empty slot(s); %d definition(s) supplied"
                % (resolved["patches"], resolved["rows"], resolved["cols"],
                   resolved["empty_slots"], resolved["definition_count"]))
        self.adjustSize()

    def _invalidate_result(self):
        if (self._built_summary is None and self._report is None
                and not self.result_group.isVisible()):
            return
        self._built_view = None
        self._built_cfg = None
        self._built_text = None
        self._built_resolved = None
        self._built_summary = None
        self._report = None
        self.result_text.setPlainText("")
        self.result_group.setVisible(False)
        for button in (self.verify_btn, self.violations_btn,
                       self.export_btn, self.charts_btn):
            button.setEnabled(False)
        self.adjustSize()

    def _on_config_changed(self, *args):
        self._invalidate_result()
        self._refresh_validation()

    def _toggle_advanced(self, *args):
        self._advanced_open = not self._advanced_open
        self.advanced_group.setVisible(self._advanced_open)
        self.advanced_toggle.setText("Advanced \u25be" if self._advanced_open
                                     else "Advanced \u25b8")
        self.adjustSize()

    def _erase_preview_layout(self):
        """Remove the cellview created by this dialog in the previous preview/build."""
        view = self._preview_view
        layout = self._preview_layout
        self._preview_view = None
        self._preview_layout = None
        if view is None or layout is None:
            return
        try:
            for i in range(view.cellviews()):
                if view.cellview(i).layout() == layout:
                    view.erase_cellview(i)
                    break
        except Exception:
            pass

    def _show_preview_layout(self, layout):
        """Show `layout` as the single overwritable preview cellview."""
        self._erase_preview_layout()
        view = self._get_view_cb(self.mw)
        if view is None:
            return None
        view.show_layout(layout, True)
        self._preview_view = view
        self._preview_layout = layout
        view.zoom_fit()
        return view

    def _summary_text(self, summary):
        lines = [
            "Built %d patch(es) in %d x %d grid (%d empty slot(s))."
            % (summary["patches"], summary["rows"], summary["cols"],
               summary["empty_slots"]),
            "Definitions used: %d of %d supplied."
            % (summary["patches"], summary["definition_count"]),
            "Pillars total: %d." % summary["pillars_total"],
            "Chip bbox: %.1f x %.1f um." % (summary["bbox_size_um"][0],
                                            summary["bbox_size_um"][1]),
            "GDS: %s (%d bytes)." % (summary["gds"], summary["gds_bytes"]),
        ]
        return "\n".join(lines)

    def _show_error(self, title, exc):
        self._error_cb(title, str(exc))

    # ------------------------------------------------------------------ actions
    def _on_preview(self, *args):
        """Draft round: build in memory, overwrite the single preview layout."""
        try:
            cfg = self._config()
            text = self._definition_text()
            layout, _table, summary = chip_build.build(
                cfg, table_text=text, write_outputs=False)
            self._invalidate_result()
            self._show_preview_layout(layout)
        except Exception as exc:
            self._show_error("Pixelated Array: preview failed", exc)
            return
        self._status_cb(
            self.mw,
            "Pixelated Array preview: %d patch(es), %d pillar(s)"
            % (summary["patches"], summary["pillars_total"]))

    def _on_build(self, *args):
        try:
            resolved, cfg, text = self._resolve_current()
            layout, _table, summary = chip_build.build(cfg, table_text=text)
        except Exception as exc:
            self._show_error("Pixelated Array: build failed", exc)
            return

        self._built_cfg = cfg
        self._built_text = text
        self._built_resolved = resolved
        self._built_summary = summary
        self._report = None

        self._built_view = self._show_preview_layout(layout)

        self.result_text.setPlainText(self._summary_text(summary))
        self.result_group.setVisible(True)
        self.verify_btn.setEnabled(True)
        self.violations_btn.setEnabled(False)
        self.export_btn.setEnabled(True)
        self.charts_btn.setEnabled(True)
        self.adjustSize()
        self._status_cb(
            self.mw,
            "Pixelated Array: %d patches, %d pillars, GDS %d B"
            % (summary["patches"], summary["pillars_total"], summary["gds_bytes"]))

    def _on_single_patch(self, *args):
        try:
            from . import dialogs
            params = dialogs.ask_patch_params(self)
            if not params:
                self._status_cb(self.mw, "Pixelated Array: single patch cancelled")
                return
            layout = chip_build.build_single_patch(**params)
        except Exception as exc:
            self._show_error("Pixelated Array: single patch failed", exc)
            return

        view = None
        try:
            self.mw.create_view()
            view = self.mw.current_view()
        except Exception:
            view = None
        if view is None:
            view = self._get_view_cb(self.mw)
        if view is not None:
            view.show_layout(layout, True)
            view.zoom_fit()
        self._status_cb(
            self.mw,
            "Pixelated Array: single patch Px=%d Py=%d R=%d, %d vertices"
            % (params["px_nm"], params["py_nm"], params["r_nm"], params["npts"]))

    def _on_verify(self, *args):
        if not self._built_summary:
            return
        try:
            report_path = os.path.join(self.out_dir, "verify_report.txt")
            report = checks.run(self._built_summary["gds"], cfg=self._built_cfg,
                                table_text=self._built_text, report_path=report_path)
        except Exception as exc:
            self._show_error("Pixelated Array: verification failed", exc)
            return

        self._report = report
        text = self._summary_text(self._built_summary) + "\n\n--- Verification ---\n"
        text += checks.format_report(report)
        self.result_text.setPlainText(text)
        self.violations_btn.setEnabled(bool(report["markers"]))
        self._status_cb(
            self.mw,
            "Pixelated Array: %d checks, %d failed, %d skipped"
            % (report["total"], len(report["failed"]), len(report["skipped"])))
        self.adjustSize()

    def _current_built_view(self):
        if self._built_view is not None:
            return self._built_view
        return self.mw.current_view()

    def _on_show_violations(self, *args):
        if not self._report:
            return
        try:
            view = self._current_built_view()
            if view is None:
                self._status_cb(self.mw, "Pixelated Array: no view to annotate")
                return
            view.clear_markers()
            count = 0
            for item in self._report["markers"]:
                for box in item["geom"]:
                    marker = klay.Marker()
                    marker.set_box(kdb.DBox(float(box[0]), float(box[1]),
                                            float(box[2]), float(box[3])))
                    view.add_marker(marker)
                    count += 1
            if count:
                view.zoom_fit()
                self._status_cb(
                    self.mw, "Pixelated Array: %d violation marker(s) for %d check(s)"
                    % (count, len(self._report["markers"])))
            else:
                self._status_cb(self.mw, "Pixelated Array: no violations to show")
        except Exception as exc:
            self._show_error("Pixelated Array: marker display failed", exc)

    def _on_export_views(self, *args):
        try:
            view = self._current_built_view()
            if view is None:
                self._status_cb(self.mw, "Pixelated Array: no view to export")
                return
            written = views.export_all(view, self.out_dir, prefix="view")
            self.result_text.append(
                "\nExported %d view image(s) to %s." % (len(written), self.out_dir))
            self._status_cb(
                self.mw, "Pixelated Array: wrote %d images to %s"
                % (len(written), self.out_dir))
        except Exception as exc:
            self._show_error("Pixelated Array: view export failed", exc)

    def _on_statistics(self, *args):
        if not self._built_resolved:
            return
        try:
            from . import charts
            definitions = self._built_resolved["definitions"]
            paths = [
                charts.parameter_figure(definitions,
                                        os.path.join(self.out_dir, "chart_parameters.png")),
                charts.gap_histogram(
                    definitions,
                    os.path.join(self.out_dir, "chart_gaps.png"),
                    pitch_um=float(self._built_resolved["pitch_um"]),
                    field_um=float(self._built_resolved["field_um"])),
            ]
            self.result_text.append(
                "\nWrote %d statistics chart(s) to %s." % (len(paths), self.out_dir))
            self._status_cb(
                self.mw, "Pixelated Array: wrote %d charts to %s"
                % (len(paths), self.out_dir))
        except Exception as exc:
            self._show_error("Pixelated Array: statistics failed", exc)
