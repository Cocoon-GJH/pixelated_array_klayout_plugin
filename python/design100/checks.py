"""Independent verification of a built pixelated-array chip GDS.

Everything is re-read from the written file (nothing is taken from the builder), so the
checks also catch a builder that silently produced wrong geometry.

The expected layout (N, rows, cols, pitch, field, die, ...) is resolved from the same
configuration text that was used for the build.  The default is the original 100-patch,
10 x 10 design; arbitrary N / rows / cols configurations are verified too.

Status model: **PASS / FAIL / SKIP**.
SKIP is reserved for optional third-party cross-checks (gdstk): a missing optional
dependency must never be reported as a pass, which is exactly the trap the old
``verify_design100.py`` fell into.
"""
import os

try:                                        # inside KLayout / klayout -b -r
    import pya
except ImportError:                         # plain CPython with the pip klayout package
    import klayout.db as pya

from . import geometry, spec

TOL = 1                     # nm

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"

_results = []
_geometry = {}          # check name -> list of (x0, y0, x1, y1) boxes in micron units


def check(name, ok, detail="", geom=None):
    status = PASS if ok else FAIL
    _results.append((status, name, detail))
    if geom:
        _geometry[name] = [tuple(float(v) for v in box) for box in geom]
    print("%s  %-58s %s" % (status, name, detail))
    return bool(ok)


def _um(box):
    """KLayout Box in database units -> (x0, y0, x1, y1) in micron (Marker units)."""
    return (box.left / 1000.0, box.bottom / 1000.0,
            box.right / 1000.0, box.top / 1000.0)


def _box_tuple(box):
    return (box.left, box.bottom, box.right, box.top)


def _intersect(a, b):
    """Intersection of two KLayout Box objects (returns an empty box if disjoint)."""
    return pya.Box(max(a.left, b.left), max(a.bottom, b.bottom),
                   min(a.right, b.right), min(a.top, b.top))


def skip(name, detail=""):
    _results.append((SKIP, name, detail))
    print("%s  %-58s %s" % (SKIP, name, detail))


def summary(report_path=None):
    """Print the totals, optionally write them, and return a summary dict."""
    failed = [r for r in _results if r[0] == FAIL]
    skipped = [r for r in _results if r[0] == SKIP]
    markers = [dict(name=name, detail=detail, geom=_geometry[name])
               for status, name, detail in _results
               if status == FAIL and name in _geometry]
    line = "%d checks, %d failed, %d skipped" % (len(_results), len(failed), len(skipped))
    print("\n" + line)

    if report_path:
        with open(report_path, "w", encoding="utf-8", newline="\n") as fp:
            for status, name, detail in _results:
                fp.write("%-4s  %-58s %s\n" % (status, name, detail))
            fp.write("\n" + line + "\n")

    return dict(results=list(_results), total=len(_results),
                failed=failed, skipped=skipped, markers=markers, ok=not failed)


def format_report(report):
    """Plain-text rendering of a report, kept free of Qt for tests and dialogs."""
    lines = ["%-4s  %-56s %s" % (status, name, detail)
             for status, name, detail in report["results"]]
    lines.append("")
    lines.append("%d checks, %d failed, %d skipped"
                 % (report["total"], len(report["failed"]), len(report["skipped"])))
    return "\n".join(lines)


def canon(pts):
    """Polygon point list in a rotation/reversal independent canonical form."""
    pts = [tuple(p) for p in pts]
    best = None
    for seq in (pts, pts[::-1]):
        for i in range(len(seq)):
            r = tuple(seq[i:] + seq[:i])
            if best is None or r < best:
                best = r
    return best


def _label_bbox(text, height_nm, track):
    """Expected (width, height) of the font label in nm."""
    polys = geometry.label_points(text, height_nm, track)
    if not polys:
        return 0, 0
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    return max(xs) - min(xs), max(ys) - min(ys)


def read_input_table(path):
    """Compatibility helper: ``{idx: (px, py, r)}`` from a definition file."""
    return {idx: (px, py, r) for idx, px, py, r in spec.read_table(path)}


def run(gds, csv_path=None, report_path=None, cfg=None, table_text=None):
    """Re-read `gds`, run every check and return the summary dict from `summary()`.

    ``cfg`` / ``table_text`` describe the layout that was built.  If neither is given,
    the canonical 100 / 10 x 10 configuration is assumed (or ``csv_path`` is used as
    the definition file, as before).
    """
    _results.clear()
    _geometry.clear()

    base = dict(spec.DEFAULT_CFG)
    if cfg:
        base.update(cfg)
    if csv_path:
        base["csv"] = csv_path
    resolved = spec.resolve_config(base, table_text=table_text)

    table = {idx: (px, py, r) for idx, px, py, r in resolved["definitions"]}
    n = resolved["patches"]
    grid_rows = resolved["rows"]
    grid_cols = resolved["cols"]
    slots = resolved["slots"]
    pitch_nm = resolved["pitch_nm"]
    field_nm = resolved["field_nm"]
    npts = int(resolved["npts"])
    label_h_nm = int(round(float(resolved["label_h_um"]) * 1000.0))
    label_track = float(resolved["label_track"])
    label_right_nm = int(round(float(resolved["label_right_um"]) * 1000.0))
    label_dy_nm = int(round(float(resolved["label_dy_um"]) * 1000.0))
    die_half_nm = resolved["die_half_nm"] if resolved["die_frame"] else 0
    die_frame_nm = int(round(float(resolved["die_frame_um"]) * 1000.0))
    mark_size_nm = int(round(float(resolved["mark_size_um"]) * 1000.0))

    ly = pya.Layout()
    try:
        ly.read(gds)
    except Exception as exc:                 # unreadable file -> hard failure, stop here
        check("GDS opens", False, "%s: %s" % (os.path.basename(gds), exc))
        return summary(report_path)
    check("GDS opens", True, "%s (%d bytes)" % (os.path.basename(gds), os.path.getsize(gds)))
    check("database unit = 1 nm", abs(ly.dbu - geometry.DBU) < 1e-12, "dbu=%g um" % ly.dbu)

    top = ly.cell(resolved["top_cell"])
    check("top cell %s present" % resolved["top_cell"], top is not None,
          top.name if top else "")

    layers = {ly.get_info(li) for li in ly.layer_indexes()}
    want = {pya.LayerInfo(0, 0), pya.LayerInfo(1, 0), pya.LayerInfo(2, 0),
            pya.LayerInfo(3, 0)}
    check("layers 0/0 (die), 1/0 (pillar), 2/0 (label), 3/0 (mark)",
          {str(l) for l in layers} == {str(l) for l in want},
          ", ".join(sorted(str(l) for l in layers)))

    bb = top.bbox()
    if resolved["die_frame"]:
        fits = (bb.left >= -die_half_nm and bb.bottom >= -die_half_nm and
                bb.right <= die_half_nm and bb.top <= die_half_nm)
        check("layout fits inside the die frame", fits,
              "%d x %d nm" % (bb.width(), bb.height()),
              geom=[_um(bb)])
    else:
        check("die frame disabled", True, "layout bbox %d x %d nm"
              % (bb.width(), bb.height()))

    # ---------------- patch cells and their array instances ------------------------
    insts = list(top.each_inst())
    patch_insts = [i for i in insts if i.cell.name.startswith("PATCH_")]
    label_insts = [i for i in insts if i.cell.name.startswith("LBL_")]
    check("%d patch instances in the top cell" % n, len(patch_insts) == n, str(len(patch_insts)))
    check("%d label instances in the top cell" % n, len(label_insts) == n, str(len(label_insts)))

    expected_patch_names = ["PATCH_%02d" % i for i in range(n)]
    names = sorted(i.cell.name for i in patch_insts)
    check("patch cells named PATCH_00 .. PATCH_%02d" % (n - 1),
          names == sorted(expected_patch_names), "%d distinct" % len(set(names)))

    problems = []
    pillar_r = {}
    for inst in patch_insts:
        try:
            idx = int(inst.cell.name.split("_")[1])
        except (IndexError, ValueError):
            problems.append("%s: bad patch name" % inst.cell.name)
            continue
        if idx not in table:
            problems.append("%s: no definition for id %d" % (inst.cell.name, idx))
            continue
        px, py, r = table[idx]
        cell = inst.cell
        arr = list(cell.each_inst())
        if len(arr) != 1:
            problems.append("%s: %d instances (expected 1 array)" % (cell.name, len(arr)))
            continue
        a = arr[0]
        nx = geometry.pillar_count(field_nm, px)
        ny = geometry.pillar_count(field_nm, py)
        if not a.is_regular_array():
            problems.append("%s: not a regular array" % cell.name)
        if (a.a.x, a.a.y) != (0, py) or (a.b.x, a.b.y) != (px, 0):
            problems.append("%s: periods a=%s b=%s, expected (0,%d)/(%d,0)"
                            % (cell.name, a.a, a.b, py, px))
        if (a.na, a.nb) != (ny, nx):
            problems.append("%s: na/nb=%d/%d expected %d/%d" % (cell.name, a.na, a.nb, ny, nx))
        pil = a.cell
        polys = []
        for li in ly.layer_indexes():
            if str(ly.get_info(li)) == "1/0":
                polys = [s.polygon for s in pil.shapes(li).each() if s.polygon]
        if len(polys) != 1:
            problems.append("%s: pillar cell has %d polygons" % (cell.name, len(polys)))
            continue
        pts = [(p.x, p.y) for p in polys[0].each_point_hull()]
        pb = polys[0].bbox()
        if len(pts) != npts:
            problems.append("%s: pillar has %d points (expected %d)" % (cell.name, len(pts), npts))
        if (pb.left, pb.bottom, pb.right, pb.top) != (-r, -r, r, r):
            problems.append("%s: pillar bbox %s, expected +/-%d" % (cell.name, pb, r))
        pillar_r[pil.name] = (r, pts)

        # placement: physical bbox centre must be the lattice point
        # (id 00 at the top-left, ids grow rightwards and downwards)
        row, col = divmod(idx, grid_cols)
        cx, cy = spec.grid_to_nm(col, row, grid_cols, grid_rows, pitch_nm)
        dbb = inst.bbox()
        ecx = (dbb.left + dbb.right) / 2.0
        ecy = (dbb.bottom + dbb.top) / 2.0
        if abs(ecx - cx) > TOL or abs(ecy - cy) > TOL:
            problems.append("%s: centre (%.0f,%.0f) expected (%.0f,%.0f)"
                            % (cell.name, ecx, ecy, cx, cy))
    check("every patch = one AREF with periods (Px, Py) and n = round(field / P)",
          not problems, "; ".join(problems[:3]) + (" ..." if len(problems) > 3 else ""))
    check("pillar PCell = %d-point polygon, bbox = +/-R (R from the table)" % npts,
          len(pillar_r) > 0 and len(pillar_r) == len(set(t[2] for t in table.values())),
          "%d distinct R values -> %d pillar cells" % (len(set(t[2] for t in table.values())),
                                                       len(pillar_r)))

    # ---------------- gaps / occupancy --------------------------------------------
    boxes = {}
    for inst in patch_insts:
        idx = int(inst.cell.name.split("_")[1])
        boxes[idx] = inst.bbox()
    gaps, bad = [], []
    for k in range(n):
        row, col = divmod(k, grid_cols)
        if col + 1 < grid_cols and k + 1 < n and (k + 1) // grid_cols == row:
            j = k + 1
            g = boxes[j].left - boxes[k].right
            gaps.append(g)
            if not (pitch_nm - field_nm - 2000 <= g <= pitch_nm - field_nm + 2000):
                bad.append((k, j, g))
        if row + 1 < grid_rows and k + grid_cols < n:   # id below id
            j = k + grid_cols
            g = boxes[k].bottom - boxes[j].top
            gaps.append(g)
            if not (pitch_nm - field_nm - 2000 <= g <= pitch_nm - field_nm + 2000):
                bad.append((k, j, g))
    bad_geom = []
    for i, j, _g in bad:
        a, b = boxes[i], boxes[j]
        if j == i + 1:                         # horizontal neighbours
            bad_geom.append(_um(pya.Box(min(a.right, b.left), min(a.bottom, b.bottom),
                                        max(a.right, b.left), max(a.top, b.top))))
        else:                                  # vertical neighbours
            bad_geom.append(_um(pya.Box(min(a.left, b.left), min(a.top, b.bottom),
                                        max(a.right, b.right), max(a.bottom, b.top))))
    if gaps:
        detail = ("min %.3f um, max %.3f um, mean %.3f um"
                  % (min(gaps) / 1000.0, max(gaps) / 1000.0, sum(gaps) / len(gaps) / 1000.0))
    else:
        detail = "no neighbouring occupied slots"
    check("gap between neighbouring arrays = pitch - field +/- 2 um", not bad,
          detail, geom=bad_geom)

    keys = sorted(boxes)
    overlap_pairs = []
    for i, k in enumerate(keys):
        for m in keys[i + 1:]:
            if boxes[k].overlaps(boxes[m]):
                overlap_pairs.append((k, m, _intersect(boxes[k], boxes[m])))
    check("no two arrays overlap", not overlap_pairs,
          "%d overlapping pairs" % len(overlap_pairs),
          geom=[_um(iv) for _k, _m, iv in overlap_pairs])

    area = sum(float(boxes[k].width()) * boxes[k].height() for k in keys)
    tiling = float(grid_rows * pitch_nm) * float(grid_cols * pitch_nm)
    cov = area / tiling if tiling else 0.0
    expected_cov = (n * float(field_nm) ** 2) / (slots * float(pitch_nm) ** 2)
    check("array field coverage matches the occupied slots",
          abs(cov - expected_cov) < 0.02,
          "bbox coverage = %.2f %% (expected %.2f %%, %d/%d slots)"
          % (100.0 * cov, 100.0 * expected_cov, n, slots))

    # ---------------- labels -------------------------------------------------------
    bad_lbl = []
    for inst in label_insts:
        idx = int(inst.cell.name.split("_")[1])
        want = geometry.label_points("%02d" % idx, label_h_nm, label_track)
        got = []
        for li in ly.layer_indexes():
            if str(ly.get_info(li)) == "2/0":
                for s in inst.cell.shapes(li).each():
                    if s.polygon:
                        got.append([(p.x, p.y) for p in s.polygon.each_point_hull()])
        if sorted(map(canon, got)) != sorted(map(canon, want)):
            bad_lbl.append(inst.cell.name)
    check("label cells contain the digits of their id ('00'...'%02d')" % (n - 1),
          len(bad_lbl) == 0, "%d wrong" % len(bad_lbl))

    lbl_bad, lbl_bad_geom = [], []
    for inst in label_insts:
        for k in boxes:
            if inst.bbox().overlaps(boxes[k]):
                lbl_bad.append(inst.cell.name)
                lbl_bad_geom.append(_um(_intersect(inst.bbox(), boxes[k])))
                break
    check("labels do not overlap any pillar array", not lbl_bad, "%d overlapping" % len(lbl_bad),
          geom=lbl_bad_geom)

    pos_bad = []
    for inst in label_insts:
        idx = int(inst.cell.name.split("_")[1])
        ab = boxes[idx]
        lb = inst.bbox()
        exp_w, exp_h = _label_bbox("%02d" % idx, label_h_nm, label_track)
        exp_right = ab.left + label_right_nm
        exp_bottom = ab.top + label_dy_nm
        if (lb.right != exp_right or lb.bottom != exp_bottom or
                lb.width() != exp_w or lb.height() != exp_h):
            pos_bad.append("%s right=%d bottom=%d %dx%d nm"
                           % (inst.cell.name, lb.right, lb.bottom, lb.width(), lb.height()))
    check("labels sit at the TOP-LEFT, right edge offset %d nm, bottom offset %d nm"
          % (label_right_nm, label_dy_nm),
          not pos_bad, "; ".join(pos_bad[:3]))

    if resolved["die_frame"]:
        outer_left = outer_bottom = -die_half_nm
        outer_right = outer_top = die_half_nm
    else:
        outer_left, outer_bottom, outer_right, outer_top = bb.left, bb.bottom, bb.right, bb.top
    lbl_out = [i.cell.name for i in label_insts
               if i.bbox().left < outer_left or i.bbox().right > outer_right or
               i.bbox().bottom < outer_bottom or i.bbox().top > outer_top]
    check("labels inside the chip outline", not lbl_out, "%d outside" % len(lbl_out),
          geom=[_um(i.bbox()) for i in label_insts if i.cell.name in lbl_out])

    # ---------------- marks --------------------------------------------------------
    mark_shapes = []
    for li in ly.layer_indexes():
        if str(ly.get_info(li)) == "3/0":
            mark_shapes = [s for s in top.shapes(li).each()]
    actual_marks = sorted((b.left, b.bottom, b.right, b.top)
                          for b in (s.box for s in mark_shapes if s.is_box()))
    expected_marks = []
    for (u, v) in resolved["mark_grid"]:
        cx, cy = spec.grid_to_nm(u, v, grid_cols, grid_rows, pitch_nm)
        expected_marks.append((cx - mark_size_nm // 2, cy - mark_size_nm // 2,
                               cx + mark_size_nm // 2, cy + mark_size_nm // 2))
    if resolved["mark_centre"]:
        expected_marks.append((-5000, -5000, 5000, 5000))
    expected_marks = sorted(expected_marks)
    check("alignment marks match the resolved mark_grid",
          actual_marks == expected_marks,
          "%d mark(s), expected %d" % (len(actual_marks), len(expected_marks)),
          geom=[_um(pya.Box(*b)) for b in actual_marks])
    check("no fiducial overlaps a pillar array",
          not any(pya.Box(*b).overlaps(bx) for b in actual_marks for bx in boxes.values()),
          "%d mark(s) checked" % len(actual_marks))

    # ---------------- die outline ---------------------------------------------------
    frame = []
    for li in ly.layer_indexes():
        if str(ly.get_info(li)) == "0/0":
            frame = [s.box for s in top.shapes(li).each() if s.is_box()]
    if resolved["die_frame"]:
        edge = die_half_nm
        w = die_frame_nm
        expected_frame = sorted([(-edge, -edge, edge, -edge + w),
                                 (-edge, edge - w, edge, edge),
                                 (-edge, -edge + w, -edge + w, edge - w),
                                 (edge - w, -edge + w, edge, edge - w)])
        actual_frame = sorted(_box_tuple(b) for b in frame)
        check("die outline = %.1f um frame on 0/0, %d x %d nm"
              % (resolved["die_frame_um"], 2 * edge, 2 * edge),
              actual_frame == expected_frame, "%d boxes" % len(frame))
    else:
        check("die frame disabled", len(frame) == 0, "%d boxes" % len(frame))

    # ---------------- pillar budget -------------------------------------------------
    total = sum(geometry.pillar_count(field_nm, px) * geometry.pillar_count(field_nm, py)
                for px, py, _r in table.values())
    check("total pillar instances", total > 0, "%d (%.2f x 10^6)" % (total, total / 1e6))
    check("file size stays small thanks to the AREF (no flattening)",
          os.path.getsize(gds) < 2_000_000,
          "%d bytes for %d pillar instances (%.3f bytes/pillar)"
          % (os.path.getsize(gds), total, os.path.getsize(gds) / float(total)))

    # ---------------- optional third-party reader ---------------------------------
    # A missing optional dependency is SKIP, never PASS.
    try:
        import gdstk
    except ImportError:
        skip("gdstk (independent reader) cross-check", "gdstk not installed")
    else:
        lib = gdstk.read_gds(gds)
        top_cells = [c for c in lib.cells if c.name == resolved["top_cell"]]
        refs = list(top_cells[0].references) if top_cells else []
        patch_refs = [r for r in refs if r.cell.name.startswith("PATCH_")]
        ok = (len(top_cells) == 1 and len(patch_refs) == n)
        n_aref = 0
        if patch_refs:
            inner = list(patch_refs[0].cell.references)
            n_aref = len(inner)
            ok = ok and n_aref == 1 and inner[0].repetition.columns * inner[0].repetition.rows > 5000
        check("gdstk (independent reader) decodes the same hierarchy", ok,
              "top refs=%d, array refs per patch=%d" % (len(refs), n_aref))

    return summary(report_path)
