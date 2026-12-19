"""
03_impedance_calibration.py

Calibrates the sigmoid (log-logistic) travel-time impedance function per mode
and per mode group, for the accessibility metric in 05:

    f(t) = 1 / (1 + (t / x0) ** k)

f(t) is the share of commuters using a mode whose trip lasts longer than t
minutes; x0 is the time at which f = 0.5 and k sets how steeply it falls. The
curves describe observed commuting durations, not stated preferences.

Data: INE indicator 0012233, Census 2021: main mode x commuting duration of the
employed and students living in the Lisbon Metropolitan Area (NUTS III 170),
to any destination.

The census gives duration bands only (<=15, 16-30, 31-60, 61-90, >90 min), so
each curve is fitted by maximum likelihood on the band counts (interval
censoring): no band midpoints are assumed.

Groups. The census records one main mode per commuter, so a group pools the
commuters of its modes; it is not a chain of legs. Walking to and from stops is
already part of the duration of a PT trip.

    walk, bike, bus, metro, train, ship, car_driver, car_passenger,
    motorcycle   single INE modes
    car        car driver + car passenger
    car_moto   car driver + car passenger + motorcycle (the "car" group of the
               TSI in 01)
    pt         bus + metro + train + ship (company/school transport left out:
               it is not public)
    pt_walk    pt + walk
    local_pt   bus + metro ("local public transport": no train, no ferry)
    local_pt_walk  local_pt + walk
    bus_walk   bus + walk  ("Bus" covers every bus operator in the AML)
    active     walk + bike

Two ways to aggregate a group, both weighted by the modes' INE shares among
the AML residents of the group:

    pooled     (default, used in 05) the group is fitted on the SUM of its
               modes' band counts: each commuter counts once, so larger modes
               weigh more (pt is dominated by bus, 48 %, and train, 33 %). The
               curve is the best log-logistic fit to the group's own observed
               durations.
    wavg       share-weighted average of the parameters fitted per mode:
               x0 = sum(w_i x0_i), k = sum(w_i k_i), w_i = N_i / N_group. Rows
               "<group>_wavg". f(t) is non-linear in x0 and k, so this curve is
               not fitted to any observed durations; its rmse_pp is measured
               against the pooled group's observed f(t).

Outputs:
    config.INE_DURATION_COUNTS_PATH   band counts (downloaded once; delete to refresh)
    config.IMPEDANCE_CENSUS_PATH      the census figures per INE mode and per group:
                                      counts, % per band, cumulative %, observed f(t)
    config.IMPEDANCE_PARAMS_PATH      x0, k and fit statistics per group
    config.IMPEDANCE_VALUES_PATH      f(t) per group, t = 0..120 min, 1-min steps
    config.IMPEDANCE_OBSERVED_PATH    observed vs fitted f(t) at the band limits
    config.FIGS_DIR/impedance_single_modes.{png,pdf}
    config.FIGS_DIR/impedance_mode_groups.{png,pdf}
    config.FIGS_DIR/impedance_car_vs_pt.{png,pdf}
    config.FIGS_DIR/impedance_pooled_vs_wavg.{png,pdf}
    config.FIGS_DIR/impedance_lisbon_amsterdam.{png,pdf}   (a) Lisbon, as above, next to
                                      (b) the delivered Amsterdam (MRA, ODiN) figure
    config.FIGS_DIR/impedance_pooled_vs_wavg_comparison.{png,pdf}   pooled vs weighted average
                                      (pt, pt_walk), in the style of impedance_comparison
    config.FIGS_DIR/impedance_comparison.{png,pdf}   walking, cycling, car, bus/metro,
                                      rail, in the layout of the NL/UK comparison figure
    STATS_DIR/mode_shares_durations.csv   share of AML commuters and mean trip
                                      duration per mode (paper table)

Mean duration: the mean of the fitted log-logistic, x0 (pi/k) / sin(pi/k); as a
check, the mean of the band midpoints (7.5, 23, 45.5, 75.5 and 105 min for >90).
Shares: of all AML commuters (INE total, every main mode).
"""

from __future__ import annotations

import json
import urllib.request

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from config import (
    FIGS_DIR, IMPEDANCE_CENSUS_PATH, IMPEDANCE_OBSERVED_PATH, IMPEDANCE_PARAMS_PATH, IMPEDANCE_VALUES_PATH,
    INE_DURATION_COUNTS_PATH, STATS_DIR,
)

INE_URL = ("https://www.ine.pt/ine/json_indicador/pindica.jsp"
           "?op=2&varcd=0012233&Dim1=S7A2021&Dim2=170&lang=EN")

BANDS = ["n1", "n2", "n3", "n4", "n5"]
BAND_NAMES = ["0-15", "16-30", "31-60", "61-90", "gt90"]
EDGES = np.array([15.0, 30.0, 60.0, 90.0])   # upper limits of the first four bands, minutes
T_MAX = 120
AMSTERDAM_IMPEDANCE_PNG = FIGS_DIR / "amsterdam_impedence.png"   # MRA curves (ODiN), delivered as an image

# group -> (legend label, INE main-mode codes)
GROUPS: dict[str, tuple[str, list[str]]] = {
    "walk":          ("Walking",                   ["01"]),
    "bike":          ("Bicycle",                   ["09"]),
    "bus":           ("Bus",                       ["04"]),
    "metro":         ("Metro",                     ["06"]),
    "train":         ("Rail",                      ["07"]),
    "ship":          ("Ferry",                     ["10"]),
    "car":           ("Car",                       ["02", "03"]),
    "car_moto":      ("Car + motorcycle",          ["02", "03", "08"]),
    "car_driver":    ("Car (driver)",              ["02"]),
    "car_passenger": ("Car (passenger)",           ["03"]),
    "motorcycle":    ("Motorcycle",                ["08"]),
    "pt":            ("Public transport",          ["04", "06", "07", "10"]),
    "pt_walk":       ("Public transport + walking", ["04", "06", "07", "10", "01"]),
    "local_pt":      ("Local public transport",    ["04", "06"]),
    "local_pt_walk": ("Local public transport + walking", ["04", "06", "01"]),
    "bus_walk":      ("Bus + walking",             ["04", "01"]),
    "active":        ("Walking + bicycle",         ["01", "09"]),
}

# Comparison figure (same layout as the NL/UK one): group -> (legend label, colour).
COMPARISON = {
    "walk":     ("Walking",   "#F8766D"),
    "bike":     ("Cycling",   "#A3A500"),
    "car":      ("Car",       "#00BF7D"),
    "local_pt": ("Bus/Metro", "#00B0F6"),
    "train":    ("Rail",      "#E76BF3"),
}
SHARE_ROWS = ["walk", "bike", "local_pt", "train", "car", "pt", "ship"]
BAND_MIDPOINTS = np.array([7.5, 23.0, 45.5, 75.5, 105.0])   # minutes; >90 taken as 105

# Figures: lines are the fitted functions, filled markers the census
# observations at the band limits. "<group>_wavg" curves reuse the colour of
# their group, dashed and without markers.
STYLE = {   # group -> (colour, marker)
    "walk":     ("#3b7dd8", "o"),
    "bike":     ("#e4773f", "s"),
    "bus":      ("#4fb39b", "^"),
    "metro":    ("#e8a838", "D"),
    "train":    ("#e086b5", "v"),
    "ship":     ("#2f8a2f", "h"),
    "car":      ("#6a4ee0", "X"),
    "car_moto": ("#6a4ee0", "P"),
    "pt":       ("#2b2b2b", "o"),
    "pt_walk":  ("#c2403a", "s"),
    "bus_walk": ("#4fb39b", "^"),
    "active":   ("#3b7dd8", "D"),
}
FIGURES = {
    "impedance_single_modes":   ["walk", "bike", "bus", "metro", "train", "ship", "car"],
    "impedance_mode_groups":    ["pt", "pt_walk", "bus_walk", "active"],
    "impedance_car_vs_pt":      ["pt", "car"],
    "impedance_pooled_vs_wavg": ["pt", "pt_wavg", "pt_walk", "pt_walk_wavg"],
}
GUIDES = {"impedance_car_vs_pt"}   # figures with f = 0.5 and x0 guide lines


# ---------------------------------------------------------------------------
# 1. Band counts
# ---------------------------------------------------------------------------

def load_counts() -> pd.DataFrame:
    """Mode x duration band counts for AML residents (activity status: total).
    INE marks the two empty long-walk cells 'x'; they are zero, since the three
    published walking bands already add up to the walking total."""
    if not INE_DURATION_COUNTS_PATH.exists():
        print(f"  Downloading INE 0012233 -> {INE_DURATION_COUNTS_PATH}")
        with urllib.request.urlopen(INE_URL, timeout=120) as response:
            rows = json.load(response)[0]["Dados"]["2021"]
        raw = pd.DataFrame(rows)
        raw = raw[raw["dim_3"] == "T"].copy()
        raw["n"] = pd.to_numeric(raw["valor"], errors="coerce")
        wide = raw.pivot(index=["dim_4", "dim_4_t"], columns="dim_5", values="n").fillna(0).astype(int)
        wide.columns = [f"n{c}" if c != "T" else "total" for c in wide.columns]
        wide.index.names = ["mode_code", "mode"]
        INE_DURATION_COUNTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        wide.reset_index().to_csv(INE_DURATION_COUNTS_PATH, index=False)
    counts = pd.read_csv(INE_DURATION_COUNTS_PATH, dtype={"mode_code": str})
    gap = counts[BANDS].sum(axis=1) - counts["total"]
    if gap.abs().max() > 0:
        raise ValueError(f"Band counts do not add up to the published totals:\n{counts[gap != 0]}")
    return counts


def group_counts(counts: pd.DataFrame, codes: list[str]) -> np.ndarray:
    missing = set(codes) - set(counts["mode_code"])
    if missing:
        raise ValueError(f"INE mode codes not found: {sorted(missing)}")
    return counts.loc[counts["mode_code"].isin(codes), BANDS].sum().to_numpy(float)


def census_table(counts: pd.DataFrame) -> pd.DataFrame:
    """The census figures as published, per INE mode, then summed per group:
    counts and % per band, cumulative % up to each band limit, and the observed
    f(t) = share with a longer trip (100 % minus cumulative %), / 100."""
    targets = [("INE mode", r["mode_code"], r["mode"], [r["mode_code"]])
               for _, r in counts[counts["mode_code"] != "T"].iterrows()]
    targets += [("INE total", "T", "Total", counts.loc[counts["mode_code"] != "T", "mode_code"].tolist())]
    targets += [("group", group, label, codes) for group, (label, codes) in GROUPS.items()]
    rows = []
    for kind, key, label, codes in targets:
        n = group_counts(counts, codes)
        share = 100 * n / n.sum()
        cumulative = np.cumsum(share)[:4]
        rows.append({
            "kind": kind, "key": key, "label": label, "ine_mode_codes": "+".join(codes),
            **{f"n_{b}": int(v) for b, v in zip(BAND_NAMES, n)}, "n_total": int(n.sum()),
            **{f"pct_{b}": v for b, v in zip(BAND_NAMES, share)},
            **{f"cum_pct_le{int(e)}": v for e, v in zip(EDGES, cumulative)},
            **{f"f_obs_{int(e)}": 1 - v / 100 for e, v in zip(EDGES, cumulative)},
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 2. Fit
# ---------------------------------------------------------------------------

def impedance(t, x0: float, k: float) -> np.ndarray:
    return 1.0 / (1.0 + (np.asarray(t, float) / x0) ** k)


def band_probabilities(x0: float, k: float) -> np.ndarray:
    s = impedance(EDGES, x0, k)
    return np.array([1 - s[0], s[0] - s[1], s[1] - s[2], s[2] - s[3], s[3]])


def fit(n: np.ndarray) -> dict:
    """Maximum likelihood on the band counts. rmse_pp: RMSE of f(t) at the four
    band limits, in percentage points. deviance: against the observed bands."""
    def nll(theta):
        return -(n * np.log(band_probabilities(*np.exp(theta)).clip(1e-300))).sum()

    result = minimize(nll, np.log([30.0, 3.0]), method="Nelder-Mead",
                      options={"xatol": 1e-8, "fatol": 1e-8, "maxiter": 10_000})
    if not result.success:
        raise RuntimeError(f"Fit did not converge: {result.message}")
    x0, k = np.exp(result.x)
    share = n / n.sum()
    observed = 1 - np.cumsum(share)[:4]
    fitted = impedance(EDGES, x0, k)
    saturated = -(n[n > 0] * np.log(share[n > 0])).sum()
    return {
        "x0": x0, "k": k, "n": int(n.sum()),
        "t_f90": x0 * (1 / 9) ** (1 / k),   # time at which f = 0.9
        "t_f10": x0 * 9 ** (1 / k),         # time at which f = 0.1
        "rmse_pp": 100 * np.sqrt(np.mean((observed - fitted) ** 2)),
        "deviance": 2 * (result.fun - saturated),
        "observed": observed, "fitted": fitted,
    }


# ---------------------------------------------------------------------------
# 3. Figures
# ---------------------------------------------------------------------------

def plot(name: str, groups: list[str], params: pd.DataFrame, observed: pd.DataFrame) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 12, "axes.linewidth": 0.8,
        "axes.edgecolor": "#8a8a8a", "axes.labelcolor": "#222222",
        "xtick.color": "#8a8a8a", "ytick.color": "#8a8a8a",
        "xtick.labelcolor": "#555555", "ytick.labelcolor": "#555555",
        "xtick.direction": "out", "ytick.direction": "out",
        "xtick.major.size": 4, "ytick.major.size": 4,
        "xtick.minor.visible": False, "ytick.minor.visible": False,
        "xtick.top": False, "ytick.right": False,
        "pdf.fonttype": 42, "ps.fonttype": 42,
    })
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    t = np.linspace(0, T_MAX, 961)
    ax.grid(True, color="#e3e3e3", lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    if name in GUIDES:
        ax.axhline(0.5, color="#9a9a9a", lw=0.8, ls=(0, (3, 3)), zorder=1)
        for group in groups:
            ax.plot([params.loc[group, "x0"]] * 2, [0, 0.5], color=STYLE[group][0],
                    lw=0.9, ls=(0, (3, 3)), zorder=1)

    for group in groups:
        row = params.loc[group]
        base = group.removesuffix("_wavg")
        color, marker = STYLE[base]
        curve = impedance(t, row["x0"], row["k"])
        if group.endswith("_wavg"):
            ax.plot(t, curve, color=color, lw=2.0, ls=(0, (4, 2)), zorder=2, label=row["label"])
            continue
        obs = observed[observed["group"] == group]
        ax.plot(t, curve, color=color, lw=2.2, zorder=2)
        ax.plot(obs["t_min"], obs["observed"], ls="none", marker=marker, ms=8,
                mfc=color, mec="white", mew=1.0, zorder=3)
        ax.plot([], [], color=color, lw=2.2, marker=marker, ms=8, mfc=color, mec="white",
                mew=1.0, label=row["label"])

    ax.set_xlim(0, T_MAX)
    ax.set_ylim(0, 1.02)
    ax.set_xticks(np.arange(0, T_MAX + 1, 15))
    ax.set_yticks(np.arange(0, 1.01, 0.2))
    ax.set_xlabel("Travel time (minutes)")
    ax.set_ylabel("Impedance, f(t)")
    ax.legend(loc="upper right", frameon=False, handlelength=2.6)

    fig.tight_layout()
    for ext in ("png", "pdf"):
        out = FIGS_DIR / f"{name}.{ext}"
        fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


def comparison_axes(ax, params: pd.DataFrame, lw: float = 2.4) -> None:
    """Fitted curves only, no observations: the layout of the NL/UK comparison figure."""
    t = np.linspace(0.5, T_MAX, 960)
    ax.grid(True, color="#ebebeb", lw=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, colors="#4d4d4d")
    ax.axhline(0.05, color="#7f7f7f", lw=0.9, ls=(0, (4, 3)), zorder=1)
    ax.axhline(0.01, color="#7f7f7f", lw=0.9, ls=(0, (1, 2.5)), zorder=1)
    for group, (label, color) in COMPARISON.items():
        if group not in params.index:
            continue
        row = params.loc[group]
        ax.plot(t, impedance(t, row["x0"], row["k"]), color=color, lw=lw, label=label, zorder=2)
    ax.set_xlim(0, T_MAX)
    ax.set_ylim(0, 1.0)
    ax.set_xticks(np.arange(0, T_MAX + 1, 20))
    ax.set_yticks(np.round(np.arange(0, 1.01, 0.1), 1))
    ax.set_xlabel("Travel time (minutes)", fontsize=12)
    ax.set_ylabel("Impedance weight", fontsize=12)
    ax.legend(title="Travel mode", loc="center left", bbox_to_anchor=(1.02, 0.6), frameon=False,
              handlelength=1.6, alignment="left")


def plot_comparison(params: pd.DataFrame) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, ax = plt.subplots(figsize=(7.5, 5.6))
    comparison_axes(ax, params)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        out = FIGS_DIR / f"impedance_comparison.{ext}"
        fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


POOLED_VS_WAVG = [   # group, legend label, colour, dashed
    ("pt",           "Public transport",                          "#00B0F6", False),
    ("pt_wavg",      "Public transport (weighted avg.)",          "#00B0F6", True),
    ("pt_walk",      "Public transport + walking",                "#F8766D", False),
    ("pt_walk_wavg", "Public transport + walking (weighted avg.)", "#F8766D", True),
]


def plot_pooled_vs_wavg(params: pd.DataFrame) -> None:
    """Pooled fit vs share-weighted average of the single-mode parameters, in the comparison style."""
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, ax = plt.subplots(figsize=(6.6, 5.6))
    comparison_axes(ax, params.iloc[0:0])   # grid, reference lines and axes only
    t = np.linspace(0.5, T_MAX, 960)
    for group, label, color, dashed in POOLED_VS_WAVG:
        row = params.loc[group]
        ax.plot(t, impedance(t, row["x0"], row["k"]), color=color, lw=2.4, ls=(0, (5, 2.5)) if dashed else "-",
                label=label, zorder=2)
    ax.legend(title="Mode group", loc="upper right", frameon=True, facecolor="white", edgecolor="none",
              framealpha=1, handlelength=2.4, alignment="left")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        out = FIGS_DIR / f"impedance_pooled_vs_wavg_comparison.{ext}"
        fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


def plot_lisbon_amsterdam(params: pd.DataFrame) -> None:
    """(a) Lisbon, drawn here at the size and text scale of (b), the Amsterdam figure delivered as a PNG
    (AMSTERDAM_IMPEDANCE_PNG, fitted on ODiN); both are placed side by side as images."""
    if not AMSTERDAM_IMPEDANCE_PNG.exists():
        print(f"  Skipped impedance_lisbon_amsterdam: {AMSTERDAM_IMPEDANCE_PNG} not found")
        return
    ams = plt.imread(AMSTERDAM_IMPEDANCE_PNG)[:-3, :-3, :3]   # drop the 3-px dark frame on its right/bottom edge
    h_px, w_px = ams.shape[:2]
    dpi = 220   # the delivered PNG: 1271 x 919 px at 220 dpi
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.2, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig = plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi)
    # plot area placed as in the Amsterdam PNG (fractions of its width and height)
    ax = fig.add_axes((90 / w_px, 1 - 835 / h_px, (998 - 90) / w_px, (835 - 13) / h_px))
    comparison_axes(ax, params, lw=1.6)
    ax.xaxis.label.set_size(8.6)
    ax.yaxis.label.set_size(8.6)
    ax.xaxis.labelpad = 1
    ax.yaxis.labelpad = 2
    ax.legend(title="Travel mode", loc="center left", bbox_to_anchor=(1.03, 0.6), frameon=False,
              handlelength=1.6, alignment="left", fontsize=7.2, title_fontsize=7.8)
    fig.canvas.draw()
    lis = np.asarray(fig.canvas.buffer_rgba())[..., :3] / 255.0
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 7.2 / 2 * h_px / w_px + 0.3))
    fig.subplots_adjust(left=0.005, right=0.995, bottom=0.005, top=0.93, wspace=0.03)
    for ax, img, letter in zip(axes, [lis, ams], "ab"):
        ax.imshow(img, interpolation="lanczos")
        ax.set_axis_off()
        ax.set_title(f"({letter})", fontsize=9, fontweight="bold", pad=3)
    for ext in ("png", "pdf"):
        out = FIGS_DIR / f"impedance_lisbon_amsterdam.{ext}"
        fig.savefig(out, dpi=600, facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


def mode_shares(counts: pd.DataFrame, params: pd.DataFrame) -> pd.DataFrame:
    total = counts.loc[counts["mode_code"] != "T", "total"].sum()
    rows = []
    for group in SHARE_ROWS:
        label, codes = GROUPS[group]
        n = group_counts(counts, codes)
        x0, k = params.loc[group, ["x0", "k"]]
        rows.append({"group": group, "label": label, "ine_mode_codes": "+".join(codes), "n": int(n.sum()),
                     "share_pct": 100 * n.sum() / total,
                     "mean_min_fitted": x0 * (np.pi / k) / np.sin(np.pi / k),
                     "mean_min_midpoints": float(n @ BAND_MIDPOINTS / n.sum()),
                     "median_min_fitted": x0})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 78)
    print("03  Impedance calibration per mode (INE 0012233, Census 2021, AML residents)")
    print("=" * 78)
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    FIGS_DIR.mkdir(parents=True, exist_ok=True)

    counts = load_counts()
    param_rows, observed_rows = [], []
    for group, (label, codes) in GROUPS.items():
        n = group_counts(counts, codes)
        result = fit(n)
        param_rows.append({
            "group": group, "label": label, "ine_mode_codes": "+".join(codes),
            **{key: result[key] for key in ("n", "x0", "k", "t_f90", "t_f10", "rmse_pp", "deviance")},
        })
        for edge, obs, fitted in zip(EDGES, result["observed"], result["fitted"]):
            observed_rows.append({"group": group, "label": label, "t_min": edge,
                                  "observed": obs, "fitted": fitted, "residual": obs - fitted})
        print(f"  {label:28s} N={result['n']:>9,}  x0={result['x0']:6.2f}  k={result['k']:5.2f}  "
              f"rmse={result['rmse_pp']:5.2f} pp")

    # Share-weighted average of the single-mode parameters, per multi-mode group.
    single = {row["ine_mode_codes"]: row for row in param_rows if "+" not in row["ine_mode_codes"]}
    for group, (label, codes) in GROUPS.items():
        if len(codes) == 1:
            continue
        modes = [single[c] for c in codes]
        w = np.array([m["n"] for m in modes], float)
        w /= w.sum()
        x0 = float(w @ [m["x0"] for m in modes])
        k = float(w @ [m["k"] for m in modes])
        obs = [r["observed"] for r in observed_rows if r["group"] == group]
        fitted = impedance(EDGES, x0, k)
        n = group_counts(counts, codes)
        probs = band_probabilities(x0, k).clip(1e-300)
        share = n / n.sum()
        deviance = 2 * ((n * np.log(1 / probs)).sum() - (n[n > 0] * np.log(1 / share[n > 0])).sum())
        wlabel = f"{label} (weighted avg.)"
        param_rows.append({
            "group": f"{group}_wavg", "label": wlabel, "ine_mode_codes": "+".join(codes),
            "n": int(n.sum()), "x0": x0, "k": k,
            "t_f90": x0 * (1 / 9) ** (1 / k), "t_f10": x0 * 9 ** (1 / k),
            "rmse_pp": 100 * np.sqrt(np.mean((np.array(obs) - fitted) ** 2)), "deviance": deviance,
            "weights": " ".join(f"{c}:{v:.3f}" for c, v in zip(codes, w)),
        })
        for edge, o, f in zip(EDGES, obs, fitted):
            observed_rows.append({"group": f"{group}_wavg", "label": wlabel, "t_min": edge,
                                  "observed": o, "fitted": f, "residual": o - f})
        print(f"  {wlabel:44s} x0={x0:6.2f}  k={k:5.2f}  rmse={param_rows[-1]['rmse_pp']:5.2f} pp")

    params = pd.DataFrame(param_rows)
    params.round(4).to_csv(IMPEDANCE_PARAMS_PATH, index=False)
    observed = pd.DataFrame(observed_rows)
    observed.round(4).to_csv(IMPEDANCE_OBSERVED_PATH, index=False)
    census_table(counts).round(4).to_csv(IMPEDANCE_CENSUS_PATH, index=False)

    minutes = np.arange(0, T_MAX + 1)
    values = pd.DataFrame({"travel_time_min": minutes})
    for row in params.itertuples():
        values[row.group] = impedance(minutes, row.x0, row.k)
    values.round(4).to_csv(IMPEDANCE_VALUES_PATH, index=False)
    for path in (IMPEDANCE_CENSUS_PATH, IMPEDANCE_PARAMS_PATH, IMPEDANCE_VALUES_PATH,
                 IMPEDANCE_OBSERVED_PATH):
        print(f"  Saved -> {path}")

    params = params.set_index("group")
    for name, groups in FIGURES.items():
        plot(name, groups, params, observed)
    plot_comparison(params)
    plot_lisbon_amsterdam(params)
    plot_pooled_vs_wavg(params)
    shares = mode_shares(counts, params)
    shares.round(4).to_csv(STATS_DIR / "mode_shares_durations.csv", index=False)
    print(f"  Saved -> {STATS_DIR / 'mode_shares_durations.csv'}")
    print(shares.round(2).to_string(index=False))
    print("\nDone.")


if __name__ == "__main__":
    main()
