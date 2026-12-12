"""Independent verification of a built pixelated-array chip GDS.

Everything is re-read from the written file (nothing is taken from the builder), so the
checks also catch a builder that silently produced wrong geometry.

Status model: **PASS / FAIL / SKIP**.
SKIP is reserved for optional third-party cross-checks (gdstk): a missing optional
dependency must never be reported as a pass, which is exactly the trap the old
``verify_design100.py`` fell into.
"""
import math
import os

try:                                        # inside KLayout / klayout -b -r
    import pya
except ImportError:                         # plain CPython with the pip klayout package
    import klayout.db as pya

from . import geometry

GRID = 10
PITCH_NM = 100000          # 50 um field + 50 um gap
FIELD_NM = 50000
NPTS = 12
DBU = 0.001
TOL = 1                    # nm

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
    # geometry is only useful for failures; a passing check has nothing to point at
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
    """Plain-text rendering of a report: one line per check plus the summary line.

    Kept free of Qt so it can be used by the dialog, by the console and by tests.
    """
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


def read_input_table(path):
    rows = {}
    with open(path, encoding="utf-8", errors="replace") as fp:
        for line in fp:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            p = [q.strip() for q in line.split(",")]
            if len(p) >= 4:
                rows[int(p[0])] = (int(p[1]), int(p[2]), int(p[3]))
    return rows


def run(gds, csv_path, report_path=None):
    """Re-read `gds`, run every check and return the summary dict from `summary()`."""
    _results.clear()
    _geometry.clear()
    table = read_input_table(csv_path)

    ly = pya.Layout()
    try:
        ly.read(gds)
    except Exception as exc:                 # unreadable file -> hard failure, stop here
        check("GDS opens", False, "%s: %s" % (os.path.basename(gds), exc))
        return summary(report_path)
    check("GDS opens", True, "%s (%d bytes)" % (os.path.basename(gds), os.path.getsize(gds)))
    check("database unit = 1 nm", abs(ly.dbu - DBU) < 1e-12, "dbu=%g um" % ly.dbu)

    top = ly.cell("CHIP_DESIGN_100")
    check("top cell CHIP_DESIGN_100 present", top is not None, top.name if top else "")

    layers = {ly.get_info(li) for li in ly.layer_indexes()}
    want = {pya.LayerInfo(0, 0), pya.LayerInfo(1, 0), pya.LayerInfo(2, 0),
            pya.LayerInfo(3, 0)}
    check("layers 0/0 (die), 1/0 (pillar), 2/0 (label), 3/0 (mark)",
          {str(l) for l in layers} == {str(l) for l in want},
          ", ".join(sorted(str(l) for l in layers)))

    bb = top.bbox()
    check("chip bbox = 2000 x 2000 um, centred on the origin",
          bb.left == -1000000 and bb.bottom == -1000000 and
          bb.right == 1000000 and bb.top == 1000000,
          "%d x %d nm" % (bb.width(), bb.height()))

    # ---------------- patch cells and their array instances ------------------------
    insts = list(top.each_inst())
    patch_insts = [i for i in insts if i.cell.name.startswith("PATCH_")]
    label_insts = [i for i in insts if i.cell.name.startswith("LBL_")]
    check("100 patch instances in the top cell", len(patch_insts) == 100, str(len(patch_insts)))
    check("100 label instances in the top cell", len(label_insts) == 100, str(len(label_insts)))

    names = sorted(i.cell.name for i in patch_insts)
    check("patch cells named PATCH_00 .. PATCH_99",
          names == ["PATCH_%02d" % i for i in range(100)], "%d distinct" % len(set(names)))

    problems = []
    pillar_r = {}
    for inst in patch_insts:
        idx = int(inst.cell.name.split("_")[1])
        px, py, r = table[idx]
        cell = inst.cell
        arr = list(cell.each_inst())
        if len(arr) != 1:
            problems.append("%s: %d instances (expected 1 array)" % (cell.name, len(arr)))
            continue
        a = arr[0]
        nx = geometry.pillar_count(FIELD_NM, px)
        ny = geometry.pillar_count(FIELD_NM, py)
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
        if len(pts) != NPTS:
            problems.append("%s: pillar has %d points (expected %d)" % (cell.name, len(pts), NPTS))
        if (pb.left, pb.bottom, pb.right, pb.top) != (-r, -r, r, r):
            problems.append("%s: pillar bbox %s, expected +/-%d" % (cell.name, pb, r))
        pillar_r[pil.name] = (r, pts)

        # placement: physical bbox centre must be the lattice point
        # (id 00 at the top-left, ids grow rightwards and downwards)
        dbb = inst.bbox()
        cx = (idx % GRID) * PITCH_NM - (GRID - 1) / 2.0 * PITCH_NM
        cy = ((GRID - 1) / 2.0 - idx // GRID) * PITCH_NM
        ecx = (dbb.left + dbb.right) / 2.0
        ecy = (dbb.bottom + dbb.top) / 2.0
        if abs(ecx - cx) > TOL or abs(ecy - cy) > TOL:
            problems.append("%s: centre (%.0f,%.0f) expected (%.0f,%.0f)"
                            % (cell.name, ecx, ecy, cx, cy))
        if cell.name != "PATCH_%02d" % idx or inst.cell.name != "PATCH_%02d" % idx:
            pass
    check("every patch = one AREF with periods (Px, Py) and n = round(100um/P)",
          not problems, "; ".join(problems[:3]) + (" ..." if len(problems) > 3 else ""))
    check("pillar PCell = %d-point polygon, bbox = +/-R (R from the table)" % NPTS,
          len(pillar_r) > 0 and len(pillar_r) == len(set(t[2] for t in table.values())),
          "%d distinct R values -> %d pillar cells" % (len(set(t[2] for t in table.values())),
                                                       len(pillar_r)))

    # ---------------- gaps / occupancy --------------------------------------------
    boxes = {}
    for inst in patch_insts:
        idx = int(inst.cell.name.split("_")[1])
        boxes[idx] = inst.bbox()
    gaps, bad = [], []
    for idx in range(100):
        col, row = idx % GRID, idx // GRID
        if col + 1 < GRID:
            g = boxes[idx + 1].left - boxes[idx].right
            gaps.append(g)
            if not (PITCH_NM - FIELD_NM - 2000 <= g <= PITCH_NM - FIELD_NM + 2000):
                bad.append((idx, idx + 1, g))
        if row + 1 < GRID:                     # idx + GRID sits BELOW idx (ids top-down)
            g = boxes[idx].bottom - boxes[idx + GRID].top
            gaps.append(g)
            if not (PITCH_NM - FIELD_NM - 2000 <= g <= PITCH_NM - FIELD_NM + 2000):
                bad.append((idx, idx + GRID, g))
    bad_geom = []
    for i, j, _g in bad:
        a, b = boxes[i], boxes[j]
        if j == i + 1:                         # horizontal neighbours
            bad_geom.append(_um(pya.Box(min(a.right, b.left), min(a.bottom, b.bottom),
                                        max(a.right, b.left), max(a.top, b.top))))
        else:                                  # vertical neighbours (j == i + GRID)
            bad_geom.append(_um(pya.Box(min(a.left, b.left), min(a.top, b.bottom),
                                        max(a.right, b.right), max(a.bottom, b.top))))
    check("gap between neighbouring arrays = 50 um +/- 2 um", not bad,
          "min %.3f um, max %.3f um, mean %.3f um"
          % (min(gaps) / 1000.0, max(gaps) / 1000.0, sum(gaps) / len(gaps) / 1000.0),
          geom=bad_geom)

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
    tiling = float(GRID * PITCH_NM) * float(GRID * PITCH_NM)     # 1 x 1 mm array matrix
    cov = area / tiling
    check("array field fills 25 % of the 100 um tile", abs(cov - 0.25) < 0.01,
          "bbox coverage = %.2f %% of the 10 x 10 matrix" % (100.0 * cov))

    # ---------------- labels -------------------------------------------------------
    bad_lbl = []
    for inst in label_insts:
        idx = int(inst.cell.name.split("_")[1])
        want = geometry.label_points("%02d" % idx, 7000.0, 0.2)
        got = []
        for li in ly.layer_indexes():
            if str(ly.get_info(li)) == "2/0":
                for s in inst.cell.shapes(li).each():
                    if s.polygon:
                        got.append([(p.x, p.y) for p in s.polygon.each_point_hull()])
        if sorted(map(canon, got)) != sorted(map(canon, want)):
            bad_lbl.append(inst.cell.name)
    check("label cells contain the two digits of their id ('00'...'99')",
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
        if (lb.right != ab.left - 5000 or lb.bottom != ab.top + 1000 or
                lb.width() != 11000 or lb.height() != 7000):
            pos_bad.append("%s right=%d bottom=%d %dx%d um*1000"
                           % (inst.cell.name, lb.right, lb.bottom,
                              lb.width(), lb.height()))
    check("labels: 5 x 7 um glyphs (ref cell x mag 10, stroke 1 um) at the TOP-LEFT,"
          " right edge 5 um left of the array", not pos_bad, "; ".join(pos_bad[:3]))

    lbl_out = [i.cell.name for i in label_insts
               if i.bbox().left < bb.left or i.bbox().right > bb.right or
               i.bbox().bottom < bb.bottom or i.bbox().top > bb.top]
    check("labels inside the chip outline", not lbl_out, "%d outside" % len(lbl_out),
          geom=[_um(i.bbox()) for i in label_insts if i.cell.name in lbl_out])

    # ---------------- marks --------------------------------------------------------
    mark_shapes = []
    for li in ly.layer_indexes():
        if str(ly.get_info(li)) == "3/0":
            mark_shapes = [s for s in top.shapes(li).each()]
    big = [s.box for s in mark_shapes if s.is_box() and s.box.width() == 50000]
    small = [s.box for s in mark_shapes if s.is_box() and s.box.width() == 10000]

    def grid_nm(u, v):
        mid = (GRID - 1) / 2.0
        return (u - mid) * PITCH_NM, (mid - v) * PITCH_NM

    want_marks = [(float(grid_nm(-1, -1)[0]), float(grid_nm(-1, -1)[1]))]
    got_marks = sorted(((b.left + b.right) / 2.0, (b.bottom + b.top) / 2.0) for b in big)
    expected_mark = pya.Box(int(want_marks[0][0]) - 25000, int(want_marks[0][1]) - 25000,
                            int(want_marks[0][0]) + 25000, int(want_marks[0][1]) + 25000)
    check("one 50 um fiducial in the virtual patch slot (-1,-1) = (-550,+550) um",
          len(big) == 1 and got_marks == want_marks,
          "at " + ", ".join("(%d,%d)um" % (x / 1000, y / 1000) for x, y in got_marks),
          geom=[_um(expected_mark)] + [_um(b) for b in big])
    check("no fiducial overlaps a pillar array",
          not any(b.overlaps(bx) for b in big + small for bx in boxes.values()),
          "%d+%d shapes checked" % (len(big), len(small)))
    check("round-2: the 10 x 10 um centre fiducial is gone", len(small) == 0,
          "%d shapes" % len(small))

    # ---------------- die outline ---------------------------------------------------
    frame = []
    for li in ly.layer_indexes():
        if str(ly.get_info(li)) == "0/0":
            frame = [s.box for s in top.shapes(li).each() if s.is_box()]
    ok_frame = (len(frame) == 4 and
                min(b.left for b in frame) == -1000000 and
                max(b.right for b in frame) == 1000000 and
                min(b.bottom for b in frame) == -1000000 and
                max(b.top for b in frame) == 1000000 and
                all(min(b.width(), b.height()) == 2000 for b in frame))
    check("die outline = 2 um frame on 0/0, 2000 x 2000 um", ok_frame,
          "%d boxes" % len(frame))

    # ---------------- pillar budget -------------------------------------------------
    total = sum(geometry.pillar_count(FIELD_NM, t[0]) * geometry.pillar_count(FIELD_NM, t[1])
                for t in table.values())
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
        top_cells = [c for c in lib.cells if c.name == "CHIP_DESIGN_100"]
        refs = list(top_cells[0].references) if top_cells else []
        patch_refs = [r for r in refs if r.cell.name.startswith("PATCH_")]
        ok = (len(top_cells) == 1 and len(patch_refs) == 100)
        n_aref = 0
        if patch_refs:
            inner = list(patch_refs[0].cell.references)
            n_aref = len(inner)
            # 50 um field -> 7.5 k ... 26 k pillars per patch
            ok = ok and n_aref == 1 and inner[0].repetition.columns * inner[0].repetition.rows > 5000
        check("gdstk (independent reader) decodes the same hierarchy", ok,
              "top refs=%d, array refs per patch=%d" % (len(refs), n_aref))

    return summary(report_path)
