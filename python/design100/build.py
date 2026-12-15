#!/usr/bin/env python3
"""Build a pixelated-array chip: N patches arranged in an explicit rows x cols grid.

Input :  patch definitions (CSV file or pasted text; Px_nm, Py_nm, R_nm per patch)
Output:  out/design_<N>_<rows>x<cols>_pcell.gds / .oas / .lyp
         out/patch_table.csv, out/summary.json

Layout rules (see README.md)
  1. one definition -> one patch cell, drawn as ONE regular-array (AREF) instance of
     a pillar PCell, periods Px / Py in x / y,
  2. the pillar array field is field_um x field_um (n = round(field / P)),
  3. the first N definitions are placed row-major from the TOP-LEFT in a rows x cols
     grid; trailing slots stay empty when rows * cols > N,
  4. each field carries an id 00..N-1 (vector font, layer 2/0),
  5. alignment marks sit in the configured virtual patch slots (default (-1,-1)),
  6. the die outline defaults to 2 x 2 mm and is decoupled from the patch pitch.

Run inside KLayout (preferred, that is the tool that owns the PCells):
    klayout -b -r build_design100.py
or with the pip KLayout bindings:
    python build_design100.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(os.path.dirname(HERE))      # <package>/python/design100 -> <package>
DATA_DIR = os.path.join(PKG_ROOT, "data")

try:                              # inside KLayout / klayout -b -r
    import pya
except ImportError:               # plain CPython with the pip `klayout` package
    import klayout.db as pya

from . import pcell
from . import spec

DEFAULT_CSV = spec.DEFAULT_CSV
OUT_DIR = os.path.join(os.getcwd(), "out")   # overridable with cfg["out_dir"]

TOP_CELL = spec.DEFAULT_TOP_CELL

#: default build configuration; see spec.DEFAULT_CFG for the full field list
CFG = dict(spec.DEFAULT_CFG)


# ------------------------------------------------------------------------------------
ENV_PREFIX = "D100_"          # D100_PITCH_UM=250 klayout -b -r build_design100.py


def _coerce(ref, val):
    """Convert a string to the type of the default value `ref`."""
    if isinstance(ref, bool):
        return val.strip().lower() in ("1", "true", "yes", "on", "y", "t")
    if isinstance(ref, int):
        return int(val)
    if isinstance(ref, float):
        return float(val)
    return val


def parse_args(argv):
    """Overrides for the CFG entries.

    Two ways in, because `klayout -b -r script.py` hands the *KLayout* command line to
    the script (sys.argv is just the executable, and unknown options make KLayout abort):

      1. environment variables  D100_<KEY>=value   (works everywhere, preferred)
      2. `--key=value` arguments (only when run as plain `python build_design100.py`)
    """
    cfg = dict(CFG)
    for key, ref in CFG.items():
        if isinstance(ref, (list, tuple)):
            continue                       # grid lists are edited in the file only
        raw = os.environ.get(ENV_PREFIX + key.upper())
        if raw is None:
            continue
        try:
            cfg[key] = _coerce(ref, raw)
        except ValueError:
            print("ignoring %s%s=%r (expected %s)"
                  % (ENV_PREFIX, key.upper(), raw, type(ref).__name__))
    for arg in argv:
        if not arg.startswith("--"):
            continue
        key, _, val = arg[2:].partition("=")
        if key not in cfg or isinstance(cfg[key], (list, tuple)):
            continue
        try:
            cfg[key] = _coerce(cfg[key], val)
        except ValueError:
            print("ignoring %s=%r" % (key, val))
    return cfg


def read_table(path):
    """Read patch definitions; see :func:`spec.parse_table_text` for the formats."""
    return spec.read_table(path)


def grid_to_nm(u, v, cols, rows, pitch_nm):
    """Patch-grid coordinates (row counted from the TOP) -> layout nm."""
    return spec.grid_to_nm(u, v, cols, rows, pitch_nm)


def build(cfg, table_text=None):
    """Build a chip from a configuration.

    ``cfg`` accepts the fields of :data:`spec.DEFAULT_CFG`; ``table_text`` overrides the
    patch definitions with pasted text.  The layout is ``rows x cols`` with the first
    ``patches`` definitions placed row-major from the top-left; trailing slots stay empty.
    """
    resolved = spec.resolve_config(cfg, table_text=table_text)
    out_dir = resolved.get("out_dir") or OUT_DIR
    definitions = resolved["definitions"]
    n = resolved["patches"]
    grid_rows = resolved["rows"]
    grid_cols = resolved["cols"]
    pitch_nm = resolved["pitch_nm"]
    field_nm = resolved["field_nm"]

    ly = pya.Layout()
    ly.dbu = pcell.DBU
    pcell.register_pcells(ly)
    top = ly.create_cell(resolved["top_cell"])

    table = []
    for idx, px, py, r in definitions:
        # ids are sequential and grow rightwards, then downwards from the TOP-LEFT
        row, col = divmod(idx, grid_cols)
        cx, cy = spec.grid_to_nm(col, row, grid_cols, grid_rows, pitch_nm)

        nx = pcell.pillar_count(field_nm, px)
        ny = pcell.pillar_count(field_nm, py)
        ex, ey = nx * px, ny * py                     # true array extent, nm

        patch = ly.create_cell("PatchArray", {
            "px_nm": px, "py_nm": py, "r_nm": r,
            "size_um": resolved["field_um"], "npts": int(resolved["npts"]),
            "mode": resolved["r_mode"], "tag": "%02d" % idx,
            "l_pillar": pya.LayerInfo(*pcell.LAYER_PILLAR),
        })
        if patch is None:
            raise SystemExit("could not instantiate the PatchArray PCell")
        # centre the *physical* array footprint (bbox, not pitch grid) on (cx, cy)
        pbb = patch.bbox()
        x0 = int(round(cx - (pbb.left + pbb.right) / 2.0))
        y0 = int(round(cy - (pbb.bottom + pbb.top) / 2.0))
        top.insert(pya.CellInstArray(patch.cell_index(), pya.Trans(x0, y0)))

        # two-character id at the TOP-LEFT corner of the array, reference layout/style
        label = ly.create_cell("MetaLabel", {
            "text": "%02d" % idx,
            "h_um": resolved["label_h_um"],
            "track": float(resolved["label_track"]),
            "l_text": pya.LayerInfo(*pcell.LAYER_LABEL),
        })
        # right-aligned, like the single reference glyph: its right edge stays 5 um
        # left of the array edge, a second digit simply extends further left
        lbl_w = label.bbox().width()
        lbl_x = int(round(x0 + pbb.left + resolved["label_right_um"] * 1000.0 - lbl_w))
        lbl_y = int(round(y0 + pbb.top + resolved["label_dy_um"] * 1000.0))
        top.insert(pya.CellInstArray(label.cell_index(), pya.Trans(lbl_x, lbl_y)))

        table.append(dict(idx=idx, row=row, col=col, px_nm=px, py_nm=py, r_nm=r,
                          nx=nx, ny=ny, extent_x_um=ex / 1000.0, extent_y_um=ey / 1000.0,
                          pillars=nx * ny,
                          x0_nm=x0 + pbb.left, y0_nm=y0 + pbb.bottom,
                          x1_nm=x0 + pbb.right, y1_nm=y0 + pbb.top,
                          label_x_nm=lbl_x, label_y_nm=lbl_y,
                          patch_cell="PATCH_%02d" % idx, label_cell="LBL_%02d" % idx,
                          cell=patch, lbl_cell=label))

    marks = add_marks(ly, top, resolved) if resolved["marks"] else []
    if resolved["die_frame"]:
        add_die_frame(ly, top, resolved)
    rename_cells(ly, table, int(resolved["npts"]))

    # ---- report -------------------------------------------------------------------
    total = sum(t["pillars"] for t in table)
    bb = top.dbbox()
    summary = dict(
        top_cell=resolved["top_cell"], dbu_um=ly.dbu, patches=len(table),
        rows=grid_rows, cols=grid_cols, slots=resolved["slots"],
        empty_slots=resolved["empty_slots"], grid=[grid_rows, grid_cols],
        definition_count=resolved["definition_count"],
        pitch_um=resolved["pitch_um"], field_um=resolved["field_um"],
        pitch_nm=pitch_nm, field_nm=field_nm,
        npts=int(resolved["npts"]), r_mode=resolved["r_mode"],
        pillars_per_patch_min=min(t["pillars"] for t in table),
        pillars_per_patch_max=max(t["pillars"] for t in table),
        pillars_total=total,
        extent_x_um=[min(t["x0_nm"] for t in table) / 1000.0,
                     max(t["x1_nm"] for t in table) / 1000.0],
        extent_y_um=[min(t["y0_nm"] for t in table) / 1000.0,
                     max(t["y1_nm"] for t in table) / 1000.0],
        bbox_um=[bb.left, bb.bottom, bb.right, bb.top],
        bbox_size_um=[bb.width(), bb.height()],
        coverage_of_pitch=float(resolved["field_um"]) ** 2 / float(resolved["pitch_um"]) ** 2,
        coverage_of_grid=(len(table) * float(resolved["field_um"]) ** 2
                          / (resolved["slots"] * float(resolved["pitch_um"]) ** 2)),
        marks=len(marks), mark_grid=list(resolved["mark_grid"]),
        mark_size_um=resolved["mark_size_um"],
        mark_positions_um=[[m["x_nm"] / 1000.0, m["y_nm"] / 1000.0] for m in marks],
        die_frame_um=resolved["die_frame_um"] if resolved["die_frame"] else 0.0,
        die_half_um=resolved["die_half_um"] if resolved["die_frame"] else 0.0,
        layout_extent_um=resolved["layout_extent_um"],
        fits_die=resolved["fits_die"],
        label=dict(h_um=resolved["label_h_um"], track=resolved["label_track"],
                   right_um=resolved["label_right_um"], dy_um=resolved["label_dy_um"],
                   size_um=[round(1.1 * resolved["label_h_um"] / 0.7, 3),
                            resolved["label_h_um"]],
                   anchor="top-left corner of the array, right-aligned"),
        numbering=("id = sequential placement index 0..N-1, row-major; "
                   "row 0 at the TOP, col 0 at the LEFT"),
        cells_in_layout=ly.cells(),
    )

    os.makedirs(out_dir, exist_ok=True)
    stem = resolved["output_stem"]
    gds = os.path.join(out_dir, stem + ".gds")
    ly.write(gds)
    summary["gds"] = gds
    summary["gds_bytes"] = os.path.getsize(gds)
    oas = os.path.join(out_dir, stem + ".oas")
    ly.write(oas)
    summary["oas"] = oas
    summary["oas_bytes"] = os.path.getsize(oas)
    summary["output_stem"] = stem

    write_lyp(os.path.join(out_dir, stem + ".lyp"))
    write_table(os.path.join(out_dir, "patch_table.csv"), table)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8",
              newline="\n") as fp:
        json.dump(summary, fp, indent=2)

    print("cells in layout      :", ly.cells())
    print("patches              :", summary["patches"], "in",
          summary["rows"], "x", summary["cols"], "(%d empty slots)" % summary["empty_slots"])
    print("pillars / patch      :", summary["pillars_per_patch_min"], "..",
          summary["pillars_per_patch_max"])
    print("pillars total        :", total)
    print("array field (um)     :", summary["extent_x_um"], "x", summary["extent_y_um"])
    print("chip bbox (um)       :", ["%.3f" % v for v in summary["bbox_um"]])
    print("chip size (um)       :", ["%.3f" % v for v in summary["bbox_size_um"]])
    print("fits die             :", summary["fits_die"])
    print("gds                  :", gds, "(%d bytes)" % summary["gds_bytes"])
    print("oas                  :", oas, "(%d bytes)" % summary["oas_bytes"])
    return ly, table, summary


def rename_cells(ly, table, npts):
    """Give the PCell variants stable, readable names (PATCH_00, LBL_00, PILLAR_R..)."""
    pillar_name = {}
    for t in table:
        cell, lbl = t.pop("cell"), t.pop("lbl_cell")
        ly.rename_cell(cell.cell_index(), t["patch_cell"])
        ly.rename_cell(lbl.cell_index(), t["label_cell"])
        for inst in cell.each_inst():
            idx = inst.cell.cell_index()
            if idx not in pillar_name:
                pillar_name[idx] = "PILLAR_R%03d_N%02d" % (t["r_nm"], npts)
    for idx, name in pillar_name.items():
        ly.rename_cell(idx, name)


def add_die_frame(ly, top, cfg):
    """Thin outline on layer 0/0 around the die.

    ``die_half_nm`` (derived from ``die_half_um``) is used when set; otherwise the die
    falls back to the full ``rows x cols`` tiling.
    """
    li = ly.layer(pya.LayerInfo(*pcell.LAYER_FRAME))
    w = int(round(cfg["die_frame_um"] * 1000.0))
    edge = int(cfg.get("die_half_nm") or 0)
    if edge <= 0:                                  # legacy rule: die = full tiling
        edge = int(round(max(cfg["rows"], cfg["cols"]) * cfg["pitch_nm"] / 2.0))
    top.shapes(li).insert(pya.Box(-edge, -edge, edge, -edge + w))
    top.shapes(li).insert(pya.Box(-edge, edge - w, edge, edge))
    top.shapes(li).insert(pya.Box(-edge, -edge + w, -edge + w, edge - w))
    top.shapes(li).insert(pya.Box(edge - w, -edge + w, edge, edge - w))


def add_marks(ly, top, cfg):
    """Fiducials on layer 3/0, positioned in the resolved ``rows x cols`` grid."""
    li = ly.layer(pya.LayerInfo(*pcell.LAYER_MARK))
    box = int(round(cfg["mark_size_um"] * 1000.0))
    marks = []
    for (u, v) in cfg["mark_grid"]:
        cx, cy = spec.grid_to_nm(u, v, cfg["cols"], cfg["rows"], cfg["pitch_nm"])
        top.shapes(li).insert(pya.Box(cx - box // 2, cy - box // 2,
                                      cx + box // 2, cy + box // 2))
        marks.append(dict(kind="square", u=u, v=v, x_nm=cx, y_nm=cy, size_nm=box))
    if cfg["mark_centre"]:
        top.shapes(li).insert(pya.Box(-5000, -5000, 5000, 5000))
        marks.append(dict(kind="centre", u=None, v=None, x_nm=0, y_nm=0, size_nm=10000))
    return marks


def write_lyp(path):
    """Minimal KLayout layer-properties file so the GDS opens with sensible colours."""
    props = [
        (0, 0, "0/0 DIE OUTLINE", "#C0C0C0", "#C0C0C0", True),
        (1, 0, "1/0 PILLAR (Al)", "#FF4040", "#FF4040", True),
        (2, 0, "2/0 LABEL (id)", "#40A0FF", "#40A0FF", True),
        (3, 0, "3/0 ALIGN MARKS", "#40FF80", "#40FF80", True),
    ]
    body = ['<?xml version="1.0" encoding="utf-8"?>', "<layer-properties>"]
    for num, dt, name, fill, frame, _ in props:
        body += [
            " <properties>",
            "  <frame-color>%s</frame-color>" % frame,
            "  <fill-color>%s</fill-color>" % fill,
            "  <frame-brightness>0</frame-brightness>",
            "  <fill-brightness>0</fill-brightness>",
            "  <dither-pattern>I0</dither-pattern>",
            "  <line-style/>",
            "  <valid>true</valid>",
            "  <visible>true</visible>",
            "  <transparent>false</transparent>",
            "  <width>1</width>",
            "  <marked>false</marked>",
            "  <xfill>false</xfill>",
            "  <animation>0</animation>",
            "  <name>%s</name>" % name,
            "  <source>%d/%d@1</source>" % (num, dt),
            " </properties>",
        ]
    body.append("</layer-properties>")
    # newline="\n": Windows would otherwise turn every line into CRLF and the file
    # would no longer match the one generated on the Linux build host
    with open(path, "w", encoding="utf-8", newline="\n") as fp:
        fp.write("\n".join(body) + "\n")


def write_table(path, table):
    cols = ["idx", "row", "col", "px_nm", "py_nm", "r_nm", "nx", "ny",
            "extent_x_um", "extent_y_um", "pillars", "x0_nm", "y0_nm", "x1_nm", "y1_nm",
            "label_x_nm", "label_y_nm", "patch_cell", "label_cell"]
    with open(path, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(",".join(cols) + "\n")
        for t in table:
            vals = []
            for c in cols:
                v = t[c]
                vals.append(("%.4f" % v) if isinstance(v, float) else str(v))
            fp.write(",".join(vals) + "\n")



def build_single_patch(px_nm, py_nm, r_nm, size_um=50.0, npts=12, mode="inscribed",
                       label="00", label_h_um=7.0, top_name="SINGLE_PATCH"):
    """Build one patch (pillar array + id label) centred on the origin.

    This is the "single patch" GUI action: the same rules as the full chip, but one
    field only, so a parameter change can be inspected immediately.
    """
    ly = pya.Layout()
    ly.dbu = pcell.DBU
    pcell.register_pcells(ly)
    top = ly.create_cell(top_name)

    patch = ly.create_cell("PatchArray", {
        "px_nm": int(px_nm), "py_nm": int(py_nm), "r_nm": int(r_nm),
        "size_um": float(size_um), "npts": int(npts), "mode": mode, "tag": "single",
        "l_pillar": pya.LayerInfo(*pcell.LAYER_PILLAR)})
    pbb = patch.bbox()
    x0 = -int(round((pbb.left + pbb.right) / 2.0))
    y0 = -int(round((pbb.bottom + pbb.top) / 2.0))
    top.insert(pya.CellInstArray(patch.cell_index(), pya.Trans(x0, y0)))

    if label:
        lbl = ly.create_cell("MetaLabel", {
            "text": str(label), "h_um": float(label_h_um), "track": 0.2,
            "l_text": pya.LayerInfo(*pcell.LAYER_LABEL)})
        lb = lbl.bbox()
        # right-aligned like the chip: right edge 5 um left of the array, bottom 1 um above
        lx = x0 + pbb.left - 5000 - lb.width()
        lyy = y0 + pbb.top + 1000
        top.insert(pya.CellInstArray(lbl.cell_index(), pya.Trans(int(lx), int(lyy))))

    return ly
