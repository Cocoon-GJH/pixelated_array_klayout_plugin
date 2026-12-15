"""Build specification, patch-definition parsing and derived layout metadata.

The GUI, the builder and the verifier all consume the same resolved specification from
``resolve_config``.  Keeping the parsing and validation here means a pasted text table is
accepted once and checked consistently everywhere.
"""
import os
import re

PKG_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CSV = os.path.join(PKG_ROOT, "data", "design_100_patches_1nm.csv")
DEFAULT_TOP_CELL = "CHIP_DESIGN_100"

#: default build specification (the original 100-patch, 10 x 10 design)
DEFAULT_CFG = dict(
    csv=DEFAULT_CSV,
    table_text=None,       # optional text pasted in the GUI; takes precedence over csv
    patches=100,           # N: number of patches to place
    rows=10,               # grid rows
    cols=10,               # grid columns; rows * cols may be larger than N
    pitch_um=100.0,        # centre-to-centre distance of two patch fields
    field_um=50.0,         # pillar array field size
    npts=12,               # pillar polygon vertices
    r_mode="inscribed",    # reference 9-patch style: flat sides tangent to R
    label_h_um=7.0,        # glyph height
    label_track=0.2,       # glyph gap, fraction of glyph width
    label_right_um=-5.0,   # label right edge relative to the array left edge
    label_dy_um=1.0,       # label bottom relative to the array top edge
    marks=True,            # alignment marks on layer 3/0
    mark_grid=((-1.0, -1.0),),  # virtual patch-slot coordinates
    mark_size_um=50.0,
    mark_centre=False,
    die_frame=True,
    die_frame_um=2.0,
    die_half_um=1000.0,
    out_dir=None,
    output_stem=None,      # derived from patches / rows / cols when None
)

_DELIM = re.compile(r"[,;\s]+")


def _header_like(parts):
    """True for an identifier-only header such as ``idx,Px_nm,Py_nm,R_nm``."""
    return all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p) for p in parts)


def parse_table_text(text):
    """Parse pasted patch definitions into ``(idx, px_nm, py_nm, r_nm)`` tuples.

    Accepted input (blank lines and ``#`` / ``//`` comments are ignored):

      * 3 numeric columns per row: ``Px_nm, Py_nm, R_nm`` (indices 0, 1, 2, ... in order)
      * 4 numeric columns per row: ``idx, Px_nm, Py_nm, R_nm`` (sorted by idx)
      * comma, semicolon or whitespace separated
      * one optional text header line (e.g. ``idx,Px_nm,Py_nm,R_nm``) is skipped

    A mixture of 3-column and 4-column data rows is rejected to keep the order unambiguous.
    """
    if text is None:
        raise ValueError("no patch definitions supplied")
    lines = text.replace("\ufeff", "").splitlines()
    data = []
    explicit = None

    for lineno, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        if not line:
            continue

        parts = [p for p in _DELIM.split(line) if p]
        if not parts:
            continue

        # Identifier-only header lines are ignored (also when several blocks are pasted).
        if _header_like(parts):
            continue
        if any(re.search(r"[A-Za-z_]", p) for p in parts):
            raise ValueError("line %d: non-numeric token in %r" % (lineno, raw.strip()))

        try:
            values = [float(p) for p in parts]
        except ValueError:
            raise ValueError("line %d: expected numbers, got %r" % (lineno, raw.strip()))
        if any(abs(v - round(v)) > 1e-6 for v in values):
            raise ValueError("line %d: values must be whole nanometres" % lineno)
        values = [int(round(v)) for v in values]

        if len(values) == 3:
            if explicit is True:
                raise ValueError("line %d: cannot mix 3-column and 4-column rows" % lineno)
            explicit = False
            px, py, r = values
            data.append((None, px, py, r, lineno))
        elif len(values) == 4:
            if explicit is False:
                raise ValueError("line %d: cannot mix 3-column and 4-column rows" % lineno)
            explicit = True
            idx, px, py, r = values
            data.append((idx, px, py, r, lineno))
        else:
            raise ValueError("line %d: expected 3 or 4 columns, got %d"
                             % (lineno, len(values)))

    if not data:
        raise ValueError("no patch definitions found")

    if explicit:
        seen = set()
        for idx, px, py, r, lineno in data:
            if idx < 0:
                raise ValueError("line %d: index must be >= 0" % lineno)
            if idx in seen:
                raise ValueError("line %d: duplicate index %d" % (lineno, idx))
            seen.add(idx)
        data.sort(key=lambda row: row[0])

    rows = []
    for pos, (idx, px, py, r, lineno) in enumerate(data):
        if px < 2 or py < 2:
            raise ValueError("line %d: Px and Py must be >= 2 nm" % lineno)
        if px > 5000 or py > 5000:
            raise ValueError("line %d: Px and Py must be <= 5000 nm" % lineno)
        if r < 1 or r > 2000:
            raise ValueError("line %d: R must be in 1..2000 nm" % lineno)
        max_r = (min(px, py) - 2) // 2
        if r > max_r:
            raise ValueError("line %d: R=%d is too large for Px=%d, Py=%d "
                             "(at least 2 nm gap requires R <= %d)" % (lineno, r, px, py, max_r))
        rows.append((int(idx) if idx is not None else pos, px, py, r))
    return rows


def read_table(path):
    """Read and parse a patch-definition file (same formats as :func:`parse_table_text`)."""
    with open(path, encoding="utf-8", errors="replace") as fp:
        return parse_table_text(fp.read())


def default_table_text():
    """The packaged design table as text, for pre-filling the GUI text box."""
    with open(DEFAULT_CSV, encoding="utf-8", errors="replace") as fp:
        return fp.read()


def output_stem(patches, rows, cols, prefix="design"):
    """Stable output basename; the default 100 / 10 / 10 keeps the historical name."""
    return "%s_%d_%dx%d_pcell" % (prefix, int(patches), int(rows), int(cols))


def grid_to_nm(u, v, cols, rows, pitch_nm):
    """Patch-grid coordinates (row counted from the TOP) -> layout nm.

    The whole ``rows x cols`` matrix is centred on the origin, even when the last row is
    only partially filled.  ``u`` is the column, ``v`` the row, both float grid units.
    """
    mid_x = (cols - 1) / 2.0
    mid_y = (rows - 1) / 2.0
    return int(round((u - mid_x) * pitch_nm)), int(round((mid_y - v) * pitch_nm))


def resolve_config(cfg=None, table_text=None):
    """Return a fully validated configuration plus derived metadata.

    ``table_text`` (if given) takes precedence over ``cfg['table_text']`` and the CSV file.
    Selected patches are renumbered 0..N-1; an input index column is used only for order.
    """
    base = dict(DEFAULT_CFG)
    if cfg:
        base.update(cfg)

    text = table_text
    if text is None:
        text = base.get("table_text")
    if text is None:
        with open(base["csv"], encoding="utf-8", errors="replace") as fp:
            text = fp.read()

    all_defs = parse_table_text(text)
    try:
        n = int(base["patches"])
        rows = int(base["rows"])
        cols = int(base["cols"])
    except (TypeError, ValueError):
        raise ValueError("patches, rows and columns must be integers")
    if n < 1:
        raise ValueError("patches N must be >= 1")
    if rows < 1 or cols < 1:
        raise ValueError("rows and columns must be >= 1")
    if n > len(all_defs):
        raise ValueError("N=%d requires %d patch definitions, but only %d were supplied"
                         % (n, n, len(all_defs)))
    slots = rows * cols
    if slots < n:
        raise ValueError("layout %d rows x %d columns has %d slots, fewer than N=%d"
                         % (rows, cols, slots, n))

    selected = [(k, px, py, r) for k, (_idx, px, py, r) in enumerate(all_defs[:n])]

    pitch_um = float(base["pitch_um"])
    field_um = float(base["field_um"])
    if pitch_um <= 0 or field_um <= 0:
        raise ValueError("pitch and field size must be > 0")

    base["patches"] = n
    base["rows"] = rows
    base["cols"] = cols
    base["slots"] = slots
    base["empty_slots"] = slots - n
    base["definitions"] = selected
    base["definition_count"] = len(all_defs)
    base["pitch_nm"] = int(round(pitch_um * 1000.0))
    base["field_nm"] = int(round(field_um * 1000.0))
    base["die_half_nm"] = int(round(float(base["die_half_um"]) * 1000.0))
    base["top_cell"] = DEFAULT_TOP_CELL
    base["output_stem"] = base.get("output_stem") or output_stem(n, rows, cols)

    # Conservative extents for the GUI warning: patch fields plus alignment marks.
    half_fields = []
    for k in range(n):
        row, col = divmod(k, cols)
        cx, cy = grid_to_nm(col, row, cols, rows, base["pitch_nm"])
        half_fields.append((cx, cy))
    xs, ys = [], []
    half = base["field_nm"] / 2.0
    for cx, cy in half_fields:
        xs += [cx - half, cx + half]
        ys += [cy - half, cy + half]
    if base.get("marks"):
        mh = float(base["mark_size_um"]) * 1000.0 / 2.0
        for u, v in base["mark_grid"]:
            cx, cy = grid_to_nm(u, v, cols, rows, base["pitch_nm"])
            xs += [cx - mh, cx + mh]
            ys += [cy - mh, cy + mh]
    if xs:
        base["layout_extent_um"] = [min(xs) / 1000.0, min(ys) / 1000.0,
                                    max(xs) / 1000.0, max(ys) / 1000.0]
    else:
        base["layout_extent_um"] = [0.0, 0.0, 0.0, 0.0]
    ext = base["layout_extent_um"]
    base["fits_die"] = (not base.get("die_frame")) or (
        max(abs(ext[0]), abs(ext[1]), abs(ext[2]), abs(ext[3]))
        <= float(base["die_half_um"]) + 1e-6)
    return base
