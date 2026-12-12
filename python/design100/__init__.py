"""design100 - pixelated-array chip generator for KLayout.

This package holds everything needed to draw the ``design_100`` EBL test chip:
layers and geometry primitives (:mod:`design100.geometry`), the three PCells
(:mod:`design100.pcell`), the chip builder (:mod:`design100.build`) and the
verification checks (:mod:`design100.checks`).

It runs both inside KLayout (GUI / ``klayout -b -r``) and on plain CPython with the
``klayout`` pip package, and it does not depend on anything outside the KLayout Python
distribution.
"""
__version__ = "0.1.0"

from . import geometry, font, pcell, build, checks, ui, views   # noqa: F401  (re-exported)
# NOTE: ``charts`` is deliberately not imported here - it pulls in matplotlib and the
# KLayout autorun macro should stay light.  Import it explicitly where needed.
