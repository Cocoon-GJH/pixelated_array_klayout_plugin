"""Statistical charts of the design table (matplotlib, no display required).

Only the *statistics* need drawing - the geometric checks are reported as text, tables
or markers.  KLayout's bundled Python already ships matplotlib, so this module adds no
dependency.
"""
import csv
import math
import os

import matplotlib
matplotlib.use("Agg")                       # must happen before pyplot is imported
import matplotlib.pyplot as plt              # noqa: E402


def read_rows(csv_path):
    """Read ``idx, Px_nm, Py_nm, R_nm`` rows (comments and blank lines ignored)."""
    rows = []
    with open(csv_path, encoding="utf-8", errors="replace") as fp:
        for line in fp:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 4:
                continue
            rows.append(dict(idx=int(parts[0]), px_nm=int(parts[1]),
                             py_nm=int(parts[2]), r_nm=int(parts[3])))
    rows.sort(key=lambda r: r["idx"])
    return rows


def parameter_figure(csv_path, png_path):
    """Px / Py / R / fill factor over the patch index (4 stacked panels)."""
    rows = read_rows(csv_path)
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
    axes[-1].set_xlabel("patch index  (id = row*10 + col, row 0 = TOP)")
    axes[-1].set_xlim(-1, max(idx) + 1)
    axes[-1].set_xticks(range(0, max(idx) + 1, 10))
    fig.suptitle("design_100: design parameters of the %d patches" % len(rows), fontsize=12)
    fig.tight_layout()

    os.makedirs(os.path.dirname(png_path) or ".", exist_ok=True)
    fig.savefig(png_path, dpi=130)
    plt.close(fig)
    return png_path


def gap_histogram(csv_path, png_path, pitch_um=100.0, field_um=50.0):
    """Histogram of the horizontal / vertical gaps implied by the table.

    ``gap = pitch - n * P`` with ``n = round(field / P)`` - the same rule the builder uses.
    """
    rows = read_rows(csv_path)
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
    ax.set_title("design_100: gap distribution (%d values)" % len(gaps), fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()

    os.makedirs(os.path.dirname(png_path) or ".", exist_ok=True)
    fig.savefig(png_path, dpi=130)
    plt.close(fig)
    return png_path
