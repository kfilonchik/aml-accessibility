"""
09_tsi_accessibility.py

Relation between the Travel Sustainability Index (TSI) and the public
transport accessibility index (A, 0-100), fitted as a power law:

    TSI = b0 + b1 * A ** g

by non-linear least squares, unweighted (each zone counts once), separately
for the Lisbon Metropolitan Area (124 parishes, accessibility aggregated from
BGRI subsections, see 05) and the Amsterdam Metropolitan Area (PC4 postcode
areas with both indices, from the delivered MRA file, see 06b). g = 1 is a
straight line and g = 2 the quadratic used in the original MRA figure; both are
reported for comparison. Standard errors come from the covariance of the fit.

Outputs:
    STATS_DIR/tsi_accessibility_fit.csv      parameters and fit statistics per region and model
    FIGS_DIR/tsi_accessibility.{png,pdf}     (a) LMA, (b) MRA: zones as bubbles (size: population,
                                             colour: TSI), fitted power law; style of
                                             impedance_comparison (03)
"""

from __future__ import annotations

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from scipy.optimize import curve_fit
from scipy.stats import pearsonr

from config import DATA, FIGS_DIR, STATS_DIR, WEBSITE_DATA

LMA_PARISHES = DATA / "ine_statistics" / "AML_accessibility_parishes.csv"
MRA_POSTCODES = WEBSITE_DATA / "amsterdam" / "postcodes.geojson"

TSI_CMAP = LinearSegmentedColormap.from_list("tsi", ["#e7298a", "#f7f4f9", "#f1f1e6", "#4dac26"])
CURVE = "#1b7a4b"
GREY = "#4d4d4d"


def power(a, b0, b1, g):
    return b0 + b1 * np.power(a, g)


def load() -> dict[str, pd.DataFrame]:
    lma = pd.read_csv(LMA_PARISHES)
    lma = pd.DataFrame({"A": lma["access_raw_normalized"], "TSI": lma["TSI"], "pop": lma["N_INDIVIDUOS"]})
    mra = gpd.read_file(MRA_POSTCODES)
    mra = pd.DataFrame({"A": mra["MRA_access_to_population_index_0_100"], "TSI": mra["TSI_index_0_100"],
                        "pop": mra["Total_residence"].where(mra["Total_residence"] > 0)})   # -99997 = n/a
    return {"LMA": lma.dropna(subset=["A", "TSI"]), "MRA": mra.dropna(subset=["A", "TSI"])}


def fit(df: pd.DataFrame) -> list[dict]:
    a, y = df["A"].to_numpy(float), df["TSI"].to_numpy(float)
    sst = ((y - y.mean()) ** 2).sum()
    rows = []
    models = {"power": (power, [y.min(), 0.01, 1.5]),
              "linear (g = 1)": (lambda a, b0, b1: power(a, b0, b1, 1.0), [y.min(), 0.5]),
              "quadratic (g = 2)": (lambda a, b0, b1: power(a, b0, b1, 2.0), [y.min(), 0.005])}
    for name, (f, p0) in models.items():
        p, cov = curve_fit(f, a, y, p0=p0, maxfev=20_000)
        se = np.sqrt(np.diag(cov))
        rss = ((y - f(a, *p)) ** 2).sum()
        n, kpar = len(y), len(p)
        rows.append({
            "model": name, "n": n,
            "b0": p[0], "b0_se": se[0], "b1": p[1], "b1_se": se[1],
            "g": p[2] if kpar == 3 else (1.0 if "g = 1" in name else 2.0),
            "g_se": se[2] if kpar == 3 else np.nan,
            "r2": 1 - rss / sst, "rmse": np.sqrt(rss / n),
            "aic": n * np.log(rss / n) + 2 * kpar,
            "pearson_r": pearsonr(a, y)[0],
        })
    return rows


def style(ax):
    ax.grid(True, color="#ebebeb", lw=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, colors=GREY)


def plot(data: dict[str, pd.DataFrame], params: pd.DataFrame) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6), sharey=True)
    pop_max = max(d["pop"].max() for d in data.values())
    size = lambda pop: 4 + 260 * (pop.fillna(0) / pop_max)
    for ax, (region, df), letter in zip(axes, data.items(), "ab"):
        style(ax)
        order = df.sort_values("pop", ascending=False)   # small bubbles on top
        ax.scatter(order["A"], order["TSI"], s=size(order["pop"]), c=order["TSI"], cmap=TSI_CMAP,
                   vmin=0, vmax=100, edgecolors="#555555", linewidths=0.3, alpha=0.85, zorder=2)
        p = params[(params["region"] == region) & (params["model"] == "power")].iloc[0]
        a_line = np.linspace(df["A"].min(), df["A"].max(), 400)   # no extrapolation beyond the data
        ax.plot(a_line, power(a_line, p["b0"], p["b1"], p["g"]), color=CURVE, lw=2.2, zorder=3)
        ax.set_xlim(-2, 102)
        ax.set_ylim(-2, 102)
        ax.set_xticks(range(0, 101, 20))
        ax.set_yticks(range(0, 101, 25))
        ax.set_xlabel("Accessibility index (0–100)", fontsize=11)
        ax.set_title(f"({letter})", fontsize=11, fontweight="bold")
    axes[0].set_ylabel("Travel Sustainability Index", fontsize=11)

    sm = plt.cm.ScalarMappable(cmap=TSI_CMAP, norm=plt.Normalize(0, 100))
    cax = fig.add_axes((0.915, 0.52, 0.012, 0.3))
    cb = fig.colorbar(sm, cax=cax, ticks=[0, 25, 50, 75, 100])
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, colors=GREY)
    cb.ax.set_title("TSI", fontsize=10, loc="left", pad=6)
    handles = [plt.scatter([], [], s=size(pd.Series([v])), facecolors="none", edgecolors="#555555",
                           linewidths=0.5) for v in (10_000, 30_000, 60_000)]
    fig.legend(handles, ["10,000", "30,000", "60,000"], title="Population", loc="center left",
               bbox_to_anchor=(0.9, 0.27), frameon=False, labelspacing=1.2, borderpad=0, alignment="left")
    fig.subplots_adjust(left=0.06, right=0.89, bottom=0.12, top=0.92, wspace=0.06)
    for ext in ("png", "pdf"):
        out = FIGS_DIR / f"tsi_accessibility.{ext}"
        fig.savefig(out, dpi=300, facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


def main() -> None:
    print("=" * 78)
    print("09  TSI vs accessibility: power law TSI = b0 + b1 * A^g (LMA parishes, MRA PC4)")
    print("=" * 78)
    data = load()
    rows = [{"region": region, **row} for region, df in data.items() for row in fit(df)]
    params = pd.DataFrame(rows)
    out = STATS_DIR / "tsi_accessibility_fit.csv"
    params.round(5).to_csv(out, index=False)
    print(params.round(4).to_string(index=False))
    print(f"  Saved -> {out}")
    plot(data, params)
    print("\nDone.")


if __name__ == "__main__":
    main()
