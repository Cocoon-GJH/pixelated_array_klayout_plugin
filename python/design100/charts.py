"""Statistical charts of the patch definitions (matplotlib, no display required).

Only the *statistics* need drawing - the geometric checks are reported as text, tables
or markers.  KLayout's bundled Python already ships matplotlib, so this module adds no
dependency.
"""
import math
import os

import matplotlib
matplotlib.use("Agg")                       # must happen before pyplot is imported
import matplotlib.pyplot as plt              # noqa: E402

from . import spec


def read_rows(csv_path):
    """Read patch definitions and return ``[{idx, px_nm, py_nm, r_nm}, ...]``."""
    return [dict(idx=idx, px_nm=px, py_nm=py, r_nm=r)
            for idx, px, py, r in spec.read_table(csv_path)]


def _rows(source):
    """Normalise a CSV path, resolved definitions or row dicts to row dicts."""
    if isinstance(source, str):
        return read_rows(source)
    rows = []
    for item in source:
        if isinstance(item, dict):
            rows.append(dict(idx=int(item["idx"]), px_nm=int(item["px_nm"]),
                             py_nm=int(item["py_nm"]), r_nm=int(item["r_nm"])))
        elif len(item) == 3:
            px, py, r = item
            rows.append(dict(idx=len(rows), px_nm=int(px), py_nm=int(py), r_nm=int(r)))
        else:
            idx, px, py, r = item
            rows.append(dict(idx=int(idx), px_nm=int(px), py_nm=int(py), r_nm=int(r)))
    return rows


def parameter_figure(source, png_path):
    """Px / Py / R / fill factor over the patch index (4 stacked panels).

    ``source`` can be a CSV path or the resolved ``definitions`` list.
    """
    rows = _rows(source)
    idx = [r["idx"] for r in rows]
    px = [r["px_nm"] / 1000.0 for r in rows]
    py = [r["py_nm"] / 1000.0 for r in rows]
    rr = [r["r_nm"] for r in rows]
    fill = [math.pi * r["r_nm"] ** 2 / (r["px_nm"] * r["py_nm"]) for r in rows]

    fig, axes = plt.subplots(4, 1, figsize=(10, 8), sharex=True)
    for ax, data, label, colour in (
            (axes[0], px, "Px (um)", "#1f77b4"),
            (axes[1], py, "Py (um)", "#2ca02c"),
            (axes[2], rr, "R (nm)", "#d62728"),
            (axes[3], fill, "fill factor  pi R^2 / (Px Py)", "#9467bd")):
        ax.plot(idx, data, "o-", ms=3.5, lw=1.0, color=colour)
        ax.set_ylabel(label, fontsize=9)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("patch index")
    axes[-1].set_xlim(-1, max(idx) + 1)
    step = 10 if len(rows) > 20 else 1
    axes[-1].set_xticks(range(0, max(idx) + 1, step))
    fig.suptitle("pixelated array: design parameters of the %d patches" % len(rows),
                 fontsize=12)
    fig.tight_layout()

    os.makedirs(os.path.dirname(png_path) or ".", exist_ok=True)
    fig.savefig(png_path, dpi=130)
    plt.close(fig)
    return png_path


def gap_histogram(source, png_path, pitch_um=100.0, field_um=50.0):
    """Histogram of the horizontal / vertical gaps implied by the definitions.

    ``gap = pitch - n * P`` with ``n = round(field / P)`` - the same rule the builder uses.
    """
    rows = _rows(source)
    gaps = []
    for r in rows:
        nx = max(1, int(round(field_um * 1000.0 / r["px_nm"])))
        ny = max(1, int(round(field_um * 1000.0 / r["py_nm"])))
        gaps.append(pitch_um - nx * r["px_nm"] / 1000.0)
        gaps.append(pitch_um - ny * r["py_nm"] / 1000.0)

    fig, ax = plt.subplots(figsize=(9, 6))
    ax.hist(gaps, bins=30, color="#1f77b4", edgecolor="white")
    ax.axvline(pitch_um - field_um, color="#d62728", ls="--", lw=1.2,
               label="nominal gap = %.1f um" % (pitch_um - field_um))
    ax.set_xlabel("gap between neighbouring arrays (um)")
    ax.set_ylabel("count")
    ax.set_title("pixelated array: gap distribution (%d values)" % len(gaps), fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()

    os.makedirs(os.path.dirname(png_path) or ".", exist_ok=True)
    fig.savefig(png_path, dpi=130)
    plt.close(fig)
    return png_path
