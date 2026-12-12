"""Standard view boxes and image export ("one action -> one picture").

The boxes are derived from the layout itself (``Instance.dbbox()`` in microns), so they
follow any parameter change instead of being hard-coded coordinates.
"""
import os

import pya

#: name -> (width, height) of the exported PNG
SIZES = {
    "chip": (1600, 1600),
    "patch": (1200, 640),
    "detail": (1200, 1200),
    "label": (1350, 900),
}


def build_boxes(ly):
    """Return ``[(name, (x0, y0, x1, y1), width, height), ...]`` for the standard views.

    ``ly`` must be a layout containing ``CHIP_DESIGN_100`` with ``PATCH_00`` / ``LBL_00``.
    """
    top = ly.cell("CHIP_DESIGN_100")
    if top is None:
        raise ValueError("layout has no CHIP_DESIGN_100 cell")

    insts = {i.cell.name: i for i in top.each_inst()}
    p00 = insts["PATCH_00"].dbbox()          # um
    l00 = insts["LBL_00"].dbbox()

    boxes = {
        # whole chip: 2 x 2 mm die plus a small margin
        "chip": (-1005.0, -1005.0, 1005.0, 1005.0),
        # top-left corner of patch 00 plus its id label
        "patch": (p00.left - 20.0, p00.top - 4.0, p00.left + 10.0, p00.top + 12.0),
        # a handful of individual pillars
        "detail": (p00.left + 1.0, p00.bottom + 1.0, p00.left + 7.0, p00.bottom + 7.0),
        # the two-digit id at pixel level
        "label": (l00.left - 2.0, l00.bottom - 2.0, l00.right + 2.0, l00.top + 2.0),
    }
    out = []
    for name in ("chip", "patch", "detail", "label"):
        width, height = SIZES[name]
        out.append((name, boxes[name], width, height))
    return out


def export_view(view, box_um, path, width, height):
    """Zoom the view to ``box_um`` and save it as PNG."""
    view.zoom_box(pya.DBox(*[float(v) for v in box_um]))
    view.save_image(path, int(width), int(height))
    return path


def export_all(view, out_dir, prefix="preview"):
    """Export every standard view; returns the list of written files."""
    os.makedirs(out_dir, exist_ok=True)
    try:
        view.max_hier()                      # large AREFs are not drawn otherwise
    except Exception:
        pass
    written = []
    for name, box, width, height in build_boxes(view.active_cellview().layout()):
        written.append(export_view(view, box, os.path.join(out_dir, "%s_%s.png" % (prefix, name)),
                                   width, height))
    return written
