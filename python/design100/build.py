#!/usr/bin/env python3
"""Build the design_100 patch chip: 10 x 10 arrays, each a KLayout PCell-array.

Input :  design_100/design_100_patches_1nm.csv   (idx, Px_nm, Py_nm, R_nm)
Output:  out/design_100_10x10_pcell.gds / .oas
         out/design_100_10x10_pcell.lyp          (layer colours for KLayout)
         out/patch_table.csv                     (derived numbers per patch)
         out/summary.json

Layout rules (see README.md)
  1. one table row  -> one patch cell, drawn as ONE regular-array (AREF) instance of
     a 12-point pillar PCell, periods Px / Py in x / y,
  2. the pillar array field is 50 um x 50 um  (n = round(50 um / P)),
  3. the 100 patches are tiled 10 x 10 with a 100 um centre-to-centre pitch, so the
     gap between two fields is ~50 um and every field fills 25 % of its 100 um cell,
  4. each field carries a two-character id 00...99 (vector font, layer 2/0),
     id = 10 * row + col, row/col counted from the bottom-left field,
  5. one 50 x 50 um alignment square on layer 3/0, sitting in the virtual patch slot
     (-1,-1) just outside the 10 x 10 matrix (no centre fiducial any more),
  6. the die outline stays 2 x 2 mm, i.e. it is no longer derived from the pitch.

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

def _default_csv():
    """The design table shipped with the package (``data/``)."""
    return os.path.join(DATA_DIR, "design_100_patches_1nm.csv")


DEFAULT_CSV = _default_csv()
OUT_DIR = os.path.join(os.getcwd(), "out")   # overridable with cfg["out_dir"]

TOP_CELL = "CHIP_DESIGN_100"

CFG = dict(
    csv=DEFAULT_CSV,
    grid=10,               # 10 x 10 patches
    pitch_um=100.0,        # centre-to-centre distance of two patch fields
    field_um=50.0,         # pillar array field size (the 25 % occupancy)
    npts=12,               # pillar polygon vertices ("few point" instance PCell)
    r_mode="inscribed",    # reference 9-patch style: flat sides tangent to R
    # reference 9-patch label layout: the text cells are 500 x 700 dbu and the
    # reference instantiates them with magnification 10 -> glyph 5 x 7 um, stroke 1 um.
    # A single glyph sits with its left edge 10 um left of the array origin, i.e. its
    # right edge 5 um left of the array edge and its bottom 1 um above the array top.
    label_h_um=7.0,        # glyph height (ref: 0.7 um cell x mag 10)
    label_track=0.2,       # glyph gap, fraction of the glyph width (1 um @ 7 um)
    label_right_um=-5.0,   # label right edge relative to the array left edge (ref)
    label_dy_um=1.0,       # label bottom relative to the array top edge (ref)
    marks=True,            # alignment marks on layer 3/0
    # mark centres in patch-grid units: patch (col,row) centre = (col,row),
    # row counted from the TOP (same frame as the patch id).
    # Round 2: ONE 50 x 50 um square in the *virtual* patch slot (-1,-1), i.e. just
    # above-left of PATCH_00 -> (-550, +550) um.  A 50 um square no longer fits in the
    # field gap (that is only 50 um wide now), so the marker moved outside the 10 x 10
    # matrix and keeps its round-1 size instead of being shrunk.
    mark_grid=((-1.0, -1.0),),
    mark_size_um=50.0,     # square fiducial, reference style (NOT scaled with the field)
    mark_centre=False,     # round 2: no extra 10 x 10 um fiducial at the die centre
    die_frame=True,        # 2 um outline on layer 0/0 = the 2 x 2 mm die boundary
    die_frame_um=2.0,      # frame line width
    # Round 2: the die is no longer n*pitch wide (that would now be 1 mm).  The 2 x 2 mm
    # outline of round 1 is kept, so the arrays just get more air around them.
    die_half_um=1000.0,    # die half size (um) -- 1000 -> 2 x 2 mm chip
    gds_name="design_100_10x10_pcell.gds",
    oas_name="design_100_10x10_pcell.oas",
    lyp_name="design_100_10x10_pcell.lyp",
)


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
    """Read  idx, Px_nm, Py_nm, R_nm  (comments/blank lines ignored)."""
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fp:
        for line in fp:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 4:
                continue
            rows.append((int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])))
    rows.sort(key=lambda r: r[0])
    if len(rows) != 100:
        raise SystemExit("expected 100 rows in %s, found %d" % (path, len(rows)))
    if [r[0] for r in rows] != list(range(100)):
        raise SystemExit("patch indices are not 0..99 in %s" % path)
    return rows


def grid_to_nm(u, v, n, pitch_nm):
    """Patch-grid coordinates (row counted from the TOP) -> layout nm.

    Patch (col, row) centre sits on the integer grid point (u, v) = (col, row), so the
    middle of the gap between patch i and i+1 is at u (or v) = i + 0.5.
    """
    mid = (n - 1) / 2.0
    return int(round((u - mid) * pitch_nm)), int(round((mid - v) * pitch_nm))


def build(cfg):
    out_dir = cfg.get("out_dir") or OUT_DIR
    rows = read_table(cfg["csv"])
    n = int(cfg["grid"])
    pitch_nm = int(round(cfg["pitch_um"] * 1000.0))
    field_nm = int(round(cfg["field_um"] * 1000.0))

    ly = pya.Layout()
    ly.dbu = pcell.DBU
    pcell.register_pcells(ly)
    top = ly.create_cell(TOP_CELL)

    table = []
    for idx, px, py, r in rows:
        # id 00 at the TOP-LEFT, ids grow to the right and downwards
        col, row = idx % n, idx // n
        cx, cy = grid_to_nm(col, row, n, pitch_nm)

        nx = pcell.pillar_count(field_nm, px)
        ny = pcell.pillar_count(field_nm, py)
        ex, ey = nx * px, ny * py                     # true array extent, nm

        patch = ly.create_cell("PatchArray", {
            "px_nm": px, "py_nm": py, "r_nm": r,
            "size_um": cfg["field_um"], "npts": int(cfg["npts"]),
            "mode": cfg["r_mode"], "tag": "%02d" % idx,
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
            "h_um": cfg["label_h_um"],
            "track": float(cfg["label_track"]),
            "l_text": pya.LayerInfo(*pcell.LAYER_LABEL),
        })
        # right-aligned, like the single reference glyph: its right edge stays 5 um
        # left of the array edge, a second digit simply extends further left
        lbl_w = label.bbox().width()
        lbl_x = int(round(x0 + pbb.left + cfg["label_right_um"] * 1000.0 - lbl_w))
        lbl_y = int(round(y0 + pbb.top + cfg["label_dy_um"] * 1000.0))
        top.insert(pya.CellInstArray(label.cell_index(), pya.Trans(lbl_x, lbl_y)))

        table.append(dict(idx=idx, row=row, col=col, px_nm=px, py_nm=py, r_nm=r,
                          nx=nx, ny=ny, extent_x_um=ex / 1000.0, extent_y_um=ey / 1000.0,
                          pillars=nx * ny,
                          x0_nm=x0 + pbb.left, y0_nm=y0 + pbb.bottom,
                          x1_nm=x0 + pbb.right, y1_nm=y0 + pbb.top,
                          label_x_nm=lbl_x, label_y_nm=lbl_y,
                          patch_cell="PATCH_%02d" % idx, label_cell="LBL_%02d" % idx,
                          cell=patch, lbl_cell=label))

    marks = add_marks(ly, top, cfg, n, pitch_nm) if cfg["marks"] else []
    if cfg["die_frame"]:
        add_die_frame(ly, top, cfg, n, pitch_nm)
    rename_cells(ly, table, int(cfg["npts"]))

    # ---- report -------------------------------------------------------------------
    total = sum(t["pillars"] for t in table)
    bb = top.dbbox()
    summary = dict(
        top_cell=TOP_CELL, dbu_um=ly.dbu, patches=len(table),
        grid=[n, n], pitch_um=cfg["pitch_um"], field_um=cfg["field_um"],
        pitch_nm=pitch_nm, npts=int(cfg["npts"]), r_mode=cfg["r_mode"],
        pillars_per_patch_min=min(t["pillars"] for t in table),
        pillars_per_patch_max=max(t["pillars"] for t in table),
        pillars_total=total,
        extent_x_um=[min(t["x0_nm"] for t in table) / 1000.0,
                     max(t["x1_nm"] for t in table) / 1000.0],
        extent_y_um=[min(t["y0_nm"] for t in table) / 1000.0,
                     max(t["y1_nm"] for t in table) / 1000.0],
        bbox_um=[bb.left, bb.bottom, bb.right, bb.top],
        bbox_size_um=[bb.width(), bb.height()],
        coverage_of_pitch=float(cfg["field_um"]) ** 2 / float(cfg["pitch_um"]) ** 2,
        marks=len(marks), mark_grid=list(cfg["mark_grid"]),
        mark_size_um=cfg["mark_size_um"],
        mark_positions_um=[[m["x_nm"] / 1000.0, m["y_nm"] / 1000.0] for m in marks],
        die_frame_um=cfg["die_frame_um"] if cfg["die_frame"] else 0.0,
        die_half_um=cfg["die_half_um"] if cfg["die_frame"] else 0.0,
        label=dict(h_um=cfg["label_h_um"], track=cfg["label_track"],
                   right_um=cfg["label_right_um"], dy_um=cfg["label_dy_um"],
                   size_um=[round(1.1 * cfg["label_h_um"] / 0.7, 3), cfg["label_h_um"]],
                   anchor="top-left corner of the array, right-aligned"),
        numbering="id = row*10 + col, row 0 at the TOP, col 0 at the LEFT",
        cells_in_layout=ly.cells(),
    )

    os.makedirs(out_dir, exist_ok=True)
    gds = os.path.join(out_dir, cfg["gds_name"])
    ly.write(gds)
    summary["gds"] = gds
    summary["gds_bytes"] = os.path.getsize(gds)
    oas = os.path.join(out_dir, cfg["oas_name"])
    ly.write(oas)
    summary["oas"] = oas
    summary["oas_bytes"] = os.path.getsize(oas)

    write_lyp(os.path.join(out_dir, cfg["lyp_name"]))
    write_table(os.path.join(out_dir, "patch_table.csv"), table)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8",
              newline="\n") as fp:
        json.dump(summary, fp, indent=2)

    print("cells in layout      :", ly.cells())
    print("patches              :", summary["patches"])
    print("pillars / patch      :", summary["pillars_per_patch_min"], "..",
          summary["pillars_per_patch_max"])
    print("pillars total        :", total)
    print("array field (um)     :", summary["extent_x_um"], "x", summary["extent_y_um"])
    print("chip bbox (um)       :", ["%.3f" % v for v in summary["bbox_um"]])
    print("chip size (um)       :", ["%.3f" % v for v in summary["bbox_size_um"]])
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


def add_die_frame(ly, top, cfg, n, pitch_nm):
    """Thin outline on layer 0/0 that defines the die = the whole 10 x 10 tiling.

    Since round 2 the die is *decoupled* from the patch pitch: `die_half_um`
    (default 1000, i.e. the 2 x 2 mm chip of round 1) is used when it is set,
    otherwise it falls back to the old rule n * pitch / 2.
    """
    li = ly.layer(pya.LayerInfo(*pcell.LAYER_FRAME))
    w = int(round(cfg["die_frame_um"] * 1000.0))
    edge = int(round(float(cfg.get("die_half_um") or 0.0) * 1000.0))
    if edge <= 0:                                  # legacy rule: die = full tiling
        edge = int(round(n * pitch_nm / 2.0))
    top.shapes(li).insert(pya.Box(-edge, -edge, edge, -edge + w))
    top.shapes(li).insert(pya.Box(-edge, edge - w, edge, edge))
    top.shapes(li).insert(pya.Box(-edge, -edge + w, -edge + w, edge - w))
    top.shapes(li).insert(pya.Box(edge - w, -edge + w, edge, edge - w))


def add_marks(ly, top, cfg, n, pitch_nm):
    """Fiducials on layer 3/0.

    Round 2 default: ONE 50 x 50 um square centred on the *virtual* patch slot
    (-1, -1) of the patch grid (row counted from the top), i.e. at (-550, +550) um --
    just above-left of PATCH_00 and outside the 10 x 10 matrix, because a 50 um square
    does not fit into the 50 um wide field gap any more.  The former 10 x 10 um centre
    fiducial is disabled (`mark_centre=False`).
    """
    li = ly.layer(pya.LayerInfo(*pcell.LAYER_MARK))
    box = int(round(cfg["mark_size_um"] * 1000.0))
    marks = []
    for (u, v) in cfg["mark_grid"]:
        cx, cy = grid_to_nm(u, v, n, pitch_nm)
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
