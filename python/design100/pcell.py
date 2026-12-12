"""PCell definitions of the pixelated-array chip.

Three PCells are provided (they are the only thing KLayout needs, no extra package):

``MetaPillar``  one sub-wavelength pillar -> regular n-gon ("instance PCell" with the
                smallest useful point count, 12 by default).  ``R`` is interpreted so
                the polygon reproduces the reference GDS style: flat sides are tangent
                to the circle of radius R (``r_mode`` selects the alternative modes).

``PatchArray``  one design-table row -> regular (AREF) array of ``MetaPillar`` over a
                square field, i.e. one cell with one array instance instead of ~10^5
                polygons.

``MetaLabel``   the two-character patch id drawn with the vector font taken from the
                reference 9-patch file.

Geometry primitives live in :mod:`design100.geometry`; this module only wires them into
KLayout PCell declarations.
"""
import math

try:                       # inside KLayout / klayout -b -r
    import pya
except ImportError:        # plain CPython with the `klayout` pip package
    import klayout.db as pya

from .geometry import (DBU, LAYER_PILLAR, LAYER_LABEL, LAYER_MARK,
                       LAYER_FRAME, R_MODES, pillar_points, pillar_count,
                       to_polygon, label_points)

# ------------------------------------------------------------------------------------
# PCells
# ------------------------------------------------------------------------------------
class MetaPillar(pya.PCellDeclarationHelper):
    """One pillar: regular n-gon of radius r_nm (points on the 1 nm grid)."""

    def __init__(self):
        super(MetaPillar, self).__init__()
        self.param("r_nm", self.TypeInt, "pillar radius R (nm)", default=90)
        self.param("npts", self.TypeInt, "polygon vertices", default=12)
        self.param("mode", self.TypeString, "radius definition", default="inscribed")
        self.param("l_pillar", self.TypeLayer, "pillar layer", default=pya.LayerInfo(*LAYER_PILLAR))

    def display_text_impl(self):
        return "PILLAR_R%d_N%d" % (int(self.r_nm), int(self.npts))

    def coerce_parameters_impl(self):
        self.npts = max(3, min(64, int(self.npts)))
        self.r_nm = max(1, int(self.r_nm))
        if self.mode not in R_MODES:
            self.mode = "inscribed"

    def produce_impl(self):
        pts = pillar_points(self.r_nm, self.npts, self.mode)
        if len(pts) >= 3:
            self.cell.shapes(self.layout.layer(self.l_pillar)).insert(to_polygon(pts))


class PatchArray(pya.PCellDeclarationHelper):
    """One design row: a regular array (AREF) of pillars, Px/Py/R from the table."""

    def __init__(self):
        super(PatchArray, self).__init__()
        self.param("px_nm", self.TypeInt, "period Px (nm)", default=320)
        self.param("py_nm", self.TypeInt, "period Py (nm)", default=550)
        self.param("r_nm", self.TypeInt, "pillar radius R (nm)", default=90)
        self.param("size_um", self.TypeDouble, "array field size (um)", default=50.0)
        self.param("npts", self.TypeInt, "polygon vertices", default=12)
        self.param("mode", self.TypeString, "radius definition", default="inscribed")
        self.param("tag", self.TypeString, "instance tag (cell name)", default="")
        self.param("l_pillar", self.TypeLayer, "pillar layer", default=pya.LayerInfo(*LAYER_PILLAR))

    def display_text_impl(self):
        if str(self.tag):
            return "PATCH_%s" % str(self.tag)
        return "PATCH_Px%d_Py%d_R%d" % (int(self.px_nm), int(self.py_nm), int(self.r_nm))

    def coerce_parameters_impl(self):
        self.px_nm = max(2, int(self.px_nm))
        self.py_nm = max(2, int(self.py_nm))
        self.r_nm = max(1, int(self.r_nm))
        # keep at least 2 nm between two pillars (GDS must stay manufacturable)
        self.r_nm = min(self.r_nm, (min(self.px_nm, self.py_nm) - 2) // 2)
        self.npts = max(3, min(64, int(self.npts)))
        self.size_um = max(1.0, float(self.size_um))
        if self.mode not in R_MODES:
            self.mode = "inscribed"

    def produce_impl(self):
        lay = self.layout
        nx = pillar_count(self.size_um * 1000.0, self.px_nm)
        ny = pillar_count(self.size_um * 1000.0, self.py_nm)
        # one shared "instance PCell" per (R, npts, mode) - nested PCell instantiation
        pillar = lay.create_cell("MetaPillar", {
            "r_nm": int(self.r_nm),
            "npts": int(self.npts),
            "mode": self.mode,
            "l_pillar": self.l_pillar,
        })
        if pillar is None:                       # fall back to a static cell
            pillar = lay.create_cell("PILLAR_R%d_N%d" % (self.r_nm, self.npts))
            pillar.shapes(lay.layer(self.l_pillar)).insert(
                to_polygon(pillar_points(self.r_nm, self.npts, self.mode)))
        # AREF: na steps of a = (0, Py) rows, nb steps of b = (Px, 0) columns
        self.cell.insert(pya.CellInstArray(
            pillar.cell_index(), pya.Trans(),
            pya.Vector(0, int(self.py_nm)), pya.Vector(int(self.px_nm), 0),
            ny, nx))


class MetaLabel(pya.PCellDeclarationHelper):
    """Two-character patch id, vector font polygons (reference style)."""

    def __init__(self):
        super(MetaLabel, self).__init__()
        self.param("text", self.TypeString, "label text", default="00")
        self.param("h_um", self.TypeDouble, "glyph height (um)", default=7.0)
        self.param("track", self.TypeDouble, "glyph spacing (fraction of glyph width)",
                   default=0.2)
        self.param("l_text", self.TypeLayer, "label layer", default=pya.LayerInfo(*LAYER_LABEL))

    def display_text_impl(self):
        return "LABEL_%s" % str(self.text)

    def coerce_parameters_impl(self):
        self.h_um = max(0.05, float(self.h_um))
        self.track = min(2.0, max(0.0, float(self.track)))

    def produce_impl(self):
        li = self.layout.layer(self.l_text)
        for pts in label_points(str(self.text), self.h_um * 1000.0, self.track):
            self.cell.shapes(li).insert(to_polygon(pts))


PCELL_CLASSES = (
    ("MetaPillar", MetaPillar),
    ("PatchArray", PatchArray),
    ("MetaLabel", MetaLabel),
)

def register_pcells(layout):
    """Register all PCells in `layout` (used by the builder and by notebooks).

    Fresh declaration objects are created for every layout on purpose: KLayout takes
    ownership of them and destroys them together with the layout, so a global cache
    breaks as soon as a second layout is built in the same process ("Object has been
    destroyed already"), which is the normal case in a notebook.  A cache keyed by
    ``id(layout)`` does not help either, because CPython reuses ids of collected
    objects.
    """
    for name, cls in PCELL_CLASSES:
        layout.register_pcell(name, cls())
    return layout


def make_library(name="Design100PCells",
                 description="design_100 metasurface patch chip PCells"):
    """Create and register a KLayout library holding the PCells (GUI usage)."""

    class _Lib(pya.Library):
        def __init__(self):
            self.description = description
            for pname, cls in PCELL_CLASSES:
                self.layout().register_pcell(pname, cls())
            self.register(name)

    return _Lib()


LIBRARY_NAME = "Design100PCells"


def install_library_once(name=LIBRARY_NAME, description=None):
    """Register the PCell library, but only if it is not there yet.

    Safe to call from an autorun macro: KLayout runs those on every start, and
    re-registering a library replaces the object that existing cells may still refer to.
    """
    existing = pya.Library.library_by_name(name)
    if existing is not None:
        return existing
    if description is None:
        return make_library(name)
    return make_library(name, description)

