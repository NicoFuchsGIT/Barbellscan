"""Statistik des Manuskripts "Static Load-Deflection Behavior Across Barbell Types" (Methods 2.5).

Eingang ist ``deflection.csv``. Unterschiede zum eingefrorenen Analyseplan (``stats.py``):

- Steigung je Zyklus aus Be- *und* Entlastung: erst je Zusatzmasse gemittelt, dann OLS über die
  neun Mittelwerte (gleiche Gewichte, freier Achsenabschnitt).
- Alle 78 Stangenpaare: zweiseitige Welch-Tests auf die drei Zyklussteigungen, dazu exakte
  Permutationstests (20 Zuordnungen); Holm-Korrektur je Testverfahren und Zielgröße.
- Power gegen Deadlift: eine mittlere Steigung je Stange, exakter Permutationstest (165
  Zuordnungen), zweiseitig = doppelte kleinere Randwahrscheinlichkeit, höchstens 1.
- Sensitivität: Normierung auf die Gesamtlänge (%), Skala aus dem Kugelabstand statt der Ringe.

Fehlende Messwerte werden nicht ersetzt.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats as st

from .config import AnalysisConfig, BarCatalog
from .stats import permutation_test_greater, welch_diff

KEY = ["bar_id", "cycle"]
CATEGORY_ORDER = ["power", "deadlift", "squat", "weightlifting"]
# Zielgröße: (Skala, Spalte in der Zyklustabelle)
OUTCOMES = {
    "absolute": ("ring", "slope_mm_per_100kg"),
    "normalized": ("ring", "slope_pct_per_100kg"),
    "absolute_end_scale": ("end", "slope_mm_per_100kg"),
    "normalized_end_scale": ("end", "slope_pct_per_100kg"),
}


def load_specs(bars: BarCatalog, path: Path | str = "config/paper.yaml") -> pd.DataFrame:
    """Code, Kategorie und nominelle Maße je Stange (Table 1), Index ``bar_id``."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    codes, lengths = raw["codes"], raw.get("total_length_mm") or {}
    if set(codes) != set(bars.bar_ids()) or len(set(codes.values())) != len(codes):
        raise ValueError(f"{path}: codes müssen jede Stange aus bars.yaml genau einmal enthalten")
    if unknown := set(lengths) - set(codes):
        raise ValueError(f"{path}: unbekannte Stangen in total_length_mm: {sorted(unknown)}")
    rows = [
        {
            "bar_id": b,
            "code": code,
            "category": bars.bar(b).category,
            "total_length_mm": float(lengths.get(b, bars.bar(b).total_length_mm)),
            "ring_spacing_mm": bars.bar(b).ring_spacing_mm,
        }
        for b, code in codes.items()
    ]
    return pd.DataFrame(rows).set_index("bar_id")


# --------------------------------------------------------------------------- Tests


def permutation_test_two_sided(a, b) -> dict:
    """Exakter Test auf mean(a) = mean(b): doppelte kleinere Randwahrscheinlichkeit, max. 1."""
    upper, lower = permutation_test_greater(a, b), permutation_test_greater(b, a)
    # np.fmin würde NaN verschlucken; hier soll NaN erhalten bleiben
    p = float(np.minimum(1.0, 2 * np.minimum(upper["p_exact"], lower["p_exact"])))
    return {
        "diff": upper["mean_diff"],
        "p_perm": p,
        "n_permutations": upper["n_permutations"],
    }


def holm(p) -> np.ndarray:
    """Holm-adjustierte p-Werte; NaN bleibt NaN und zählt nicht zur Testfamilie."""
    p = np.asarray(p, float)
    out = np.full(p.shape, np.nan)
    idx = np.flatnonzero(~np.isnan(p))
    order = idx[np.argsort(p[idx], kind="stable")]
    factors = np.arange(len(order), 0, -1)
    out[order] = np.minimum(1.0, np.maximum.accumulate(factors * p[order]))
    return out


def welch_p(a, b) -> float:
    """Zweiseitiger p-Wert des Welch-Tests."""
    return float(st.ttest_ind(a, b, equal_var=False, nan_policy="omit").pvalue)


# --------------------------------------------------------------------------- Messwerte


def rescale(deflection: pd.DataFrame, specs: pd.DataFrame, cfg: AnalysisConfig) -> pd.DataFrame:
    """Durchbiegungen in mm für beide Skalen, lang nach ``scale`` (``ring`` und ``end``).

    Beide Skalen kommen aus den leeren Stangen am Anfang und Ende des Zyklus. Referenz ist der
    Ringabstand bzw. die Gesamtlänge plus der Kugelüberstand an beiden Enden.
    """
    d = deflection.copy()
    d["cycle"] = d["cycle"].astype(str)
    empty = d[d["step"].isin([0, cfg.final_step])]
    px = empty.groupby(KEY)[["ring_dist_px", "ball_dist_px"]].mean()
    bar = px.index.get_level_values("bar_id")
    end_mm = specs["total_length_mm"] + 2 * cfg.geometry.ball_offset_mm
    scales = {
        "ring": px["ring_dist_px"] / specs["ring_spacing_mm"].loc[bar].to_numpy(),
        "end": px["ball_dist_px"] / end_mm.loc[bar].to_numpy(),
    }
    first = d[d["step"] == 0].set_index(KEY)[["d1_px", "dring_px"]]
    d = d.join(first, on=KEY, rsuffix="_first")
    length = d["bar_id"].map(specs["total_length_mm"])
    frames = []
    for name, scale in scales.items():
        f = d[[*KEY, "step", "phase", "added_mass_kg"]].copy()
        f.insert(0, "scale", name)
        f["px_per_mm"] = d.join(scale.rename("s"), on=KEY)["s"]
        f["deflection_mm"] = (d["d1_px"] - d["d1_px_first"]) / f["px_per_mm"]
        f["ring_deflection_mm"] = (d["dring_px"] - d["dring_px_first"]) / f["px_per_mm"]
        f["deflection_pct"] = 100 * f["deflection_mm"] / length
        frames.append(f)
    return pd.concat(frames, ignore_index=True)


def cycle_slopes(meas: pd.DataFrame, specs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Steigung und R² je Zyklus sowie die Residuen der Regression je Zusatzmasse."""
    rows, residuals = [], []
    ok = meas.dropna(subset=["deflection_mm"])
    for (scale, bar_id, cycle), g in ok.groupby(["scale", *KEY], sort=False):
        level = g.groupby("added_mass_kg")["deflection_mm"].mean()
        x, y = level.index.to_numpy(float), level.to_numpy()
        key = {"scale": scale, "bar_id": bar_id, "cycle": cycle}
        if len(level) < 3:
            continue
        b1, b0 = np.polyfit(x, y, 1)
        res = y - (b0 + b1 * x)
        sst = ((y - y.mean()) ** 2).sum()
        rows.append(
            key
            | {
                "n_photos": len(g),
                "n_levels": len(level),
                "slope_mm_per_100kg": 100 * b1,
                "slope_pct_per_100kg": 100 * 100 * b1 / specs.at[bar_id, "total_length_mm"],
                "intercept_mm": b0,
                "r2": 1 - (res**2).sum() / sst if sst > 0 else np.nan,
            }
        )
        residuals.append(pd.DataFrame(key | {"added_mass_kg": x, "residual_mm": res}))
    return pd.DataFrame(rows), pd.concat(residuals, ignore_index=True)


def loading_pairs(meas: pd.DataFrame, cfg: AnalysisConfig) -> pd.DataFrame:
    """Entlastung minus Belastung bei gleicher Zusatzmasse im selben Zyklus (ohne leere Stange)."""
    d = meas[(meas["scale"] == "ring") & (meas["added_mass_kg"] > 0)]
    d = d[d["step"] != cfg.peak_step].dropna(subset=["deflection_mm"])
    wide = d.pivot(index=[*KEY, "added_mass_kg"], columns="phase", values="deflection_mm").dropna()
    wide["diff_mm"] = wide["down"] - wide["up"]
    return wide.reset_index().rename(columns={"up": "loading_mm", "down": "unloading_mm"})


# --------------------------------------------------------------------------- Tabellen


def deflection_by_mass(meas: pd.DataFrame, specs: pd.DataFrame) -> pd.DataFrame:
    """Mittel aller Fotos je Stange und Zusatzmasse; SD zwischen den Zyklusmitteln."""
    d = meas[meas["scale"] == "ring"]
    keys = ["bar_id", "added_mass_kg"]
    cols = ["deflection_mm", "deflection_pct", "ring_deflection_mm"]
    mean = d.groupby(keys, sort=False)[cols].mean().add_suffix("_mean")
    per_cycle = d.groupby([*keys, "cycle"], sort=False)[cols].mean()
    sd = per_cycle.groupby(level=keys, sort=False).std().add_suffix("_sd")
    out = mean.join(sd)
    out.insert(0, "n_photos", d.groupby(keys, sort=False)["deflection_mm"].count())
    out = out.reset_index()
    out.insert(1, "code", out["bar_id"].map(specs["code"]))
    return out


def specimen_table(slopes: pd.DataFrame, specs: pd.DataFrame) -> pd.DataFrame:
    """Mittel ± SD der Zyklussteigungen je Stange, für beide Skalen."""
    cols = ["slope_mm_per_100kg", "slope_pct_per_100kg"]
    g = slopes.groupby(["scale", "bar_id"], sort=False)
    out = g[cols].mean().add_suffix("_mean").join(g[cols].std().add_suffix("_sd"))
    out.insert(0, "n_cycles", g.size())
    out = out.reset_index()
    out.insert(2, "code", out["bar_id"].map(specs["code"]))
    out.insert(3, "category", out["bar_id"].map(specs["category"]))
    return out.sort_values(["scale", f"{cols[0]}_mean"], ascending=[False, True], ignore_index=True)


def pairwise_table(slopes: pd.DataFrame, specs: pd.DataFrame, alpha: float) -> pd.DataFrame:
    """Alle Stangenpaare je Zielgröße; Differenz = zweite minus erste Stange."""
    frames = []
    for outcome, (scale, col) in OUTCOMES.items():
        s = slopes[slopes["scale"] == scale]
        values = {b: s.loc[s["bar_id"] == b, col].to_numpy() for b in specs.index}
        rows = []
        for a, b in combinations(specs.index, 2):
            cats = sorted((specs.at[a, "category"], specs.at[b, "category"]), key=_category_rank)
            ci = welch_diff(values[b], values[a])
            perm = permutation_test_two_sided(values[b], values[a])
            rows.append(
                {
                    "outcome": outcome,
                    "comparison": "-".join(cats),
                    "code_a": specs.at[a, "code"],
                    "code_b": specs.at[b, "code"],
                    "diff": ci["diff"],
                    "ci_low": ci["ci_low"],
                    "ci_high": ci["ci_high"],
                    "p_welch": welch_p(values[b], values[a]),
                    "p_perm": perm["p_perm"],
                }
            )
        f = pd.DataFrame(rows)
        for test in ("welch", "perm"):
            f[f"p_{test}_holm"] = holm(f[f"p_{test}"])
            f[f"significant_{test}"] = f[f"p_{test}_holm"] < alpha
        frames.append(f)
    return pd.concat(frames, ignore_index=True)


def _category_rank(category: str) -> int:
    return CATEGORY_ORDER.index(category)


def significance_counts(pairwise: pd.DataFrame) -> pd.DataFrame:
    """Table 2: Zahl der Holm-signifikanten Welch-Vergleiche je Typpaar und Zielgröße."""
    labels = [
        f"{a}-{b}" for i, a in enumerate(CATEGORY_ORDER) for b in CATEGORY_ORDER[i:]
    ]  # fmt: skip
    g = pairwise.groupby(["comparison", "outcome"])["significant_welch"]
    counts = g.sum().unstack("outcome")[list(OUTCOMES)]
    counts.insert(0, "total", g.size().unstack("outcome").iloc[:, 0])
    # innerhalb eines Typs mit nur einer Stange gibt es keinen Vergleich; dann im Typ zuerst
    order = sorted(
        (x for x in labels if x in counts.index), key=lambda x: len(set(x.split("-"))) > 1
    )
    counts = counts.loc[order].astype(int)
    counts.loc["total"] = counts.sum()
    return counts.reset_index(names="comparison")


def type_comparison(specimens: pd.DataFrame) -> pd.DataFrame:
    """Deadlift minus Power mit einer mittleren Steigung je Stange."""
    rows = []
    for outcome, (scale, col) in OUTCOMES.items():
        s = specimens[specimens["scale"] == scale].set_index("category")[f"{col}_mean"]
        dead, power = s.loc["deadlift"], s.loc["power"]
        ci, perm = welch_diff(dead, power), permutation_test_two_sided(dead, power)
        rows.append(
            {
                "outcome": outcome,
                "n_deadlift": len(dead),
                "n_power": len(power),
                "mean_deadlift": dead.mean(),
                "sd_deadlift": dead.std(),
                "mean_power": power.mean(),
                "sd_power": power.std(),
                "diff": ci["diff"],
                "ci_low": ci["ci_low"],
                "ci_high": ci["ci_high"],
                "p_perm": perm["p_perm"],
                "n_permutations": perm["n_permutations"],
            }
        )
    return pd.DataFrame(rows)


def scale_table(meas: pd.DataFrame, specimens: pd.DataFrame, specs: pd.DataFrame) -> pd.DataFrame:
    """Ring- gegen Kugelskala je Stange: Unterschied der Skalen, Steigungen und Ränge."""
    px = meas.groupby(["bar_id", "scale"], sort=False)["px_per_mm"].mean().unstack("scale")
    slope = specimens.pivot(index="bar_id", columns="scale", values="slope_mm_per_100kg_mean")
    out = pd.DataFrame({"code": specs["code"]})
    out["px_per_mm_ring"], out["px_per_mm_end"] = px["ring"], px["end"]
    out["scale_diff_pct"] = 100 * (1 - px["end"] / px["ring"])
    out["slope_ring"], out["slope_end"] = slope["ring"], slope["end"]
    out["slope_change_pct"] = 100 * (slope["end"] / slope["ring"] - 1)
    out["rank_ring"] = slope["ring"].rank().astype(int)
    out["rank_end"] = slope["end"].rank().astype(int)
    return out.reset_index()


def _by_mass(values: pd.DataFrame, col: str) -> pd.DataFrame:
    g = values.groupby("added_mass_kg")[col]
    return g.agg(["count", "median", "mean", "std", "min", "max"]).reset_index()


def overview(tables: dict[str, pd.DataFrame], meas: pd.DataFrame, cfg: AnalysisConfig):
    """Einzelwerte aus dem Results-Teil (Vollständigkeit, Hysterese, Restverformung, Güte)."""
    ring = meas[meas["scale"] == "ring"]
    diff = tables["loading_pairs"]["diff_mm"]
    residual = ring.loc[ring["step"] == cfg.final_step, "deflection_mm"].dropna()
    r2 = tables["cycles"].query("scale == 'ring'")["r2"]
    rows = {
        "n_photos": len(ring),
        "n_measured": int(ring["deflection_mm"].notna().sum()),
        "n_loading_pairs": len(diff),
        "unloading_minus_loading_mean_mm": diff.mean(),
        "unloading_minus_loading_mean_abs_mm": diff.abs().mean(),
        "n_residual": len(residual),
        "residual_mean_mm": residual.mean(),
        "residual_sd_mm": residual.std(),
        "residual_min_mm": residual.min(),
        "residual_max_mm": residual.max(),
        "n_slopes": len(r2),
        "r2_median": r2.median(),
        "r2_min": r2.min(),
        "r2_max": r2.max(),
    }
    return pd.DataFrame({"quantity": rows.keys(), "value": rows.values()})


def run_paper(
    deflection: pd.DataFrame, specs: pd.DataFrame, cfg: AnalysisConfig
) -> dict[str, pd.DataFrame]:
    """Alle Tabellen der Auswertung im Manuskript."""
    meas = rescale(deflection, specs, cfg)
    slopes, residuals = cycle_slopes(meas, specs)
    specimens = specimen_table(slopes, specs)
    pairs = loading_pairs(meas, cfg)
    pairwise = pairwise_table(slopes, specs, cfg.alpha)
    tables = {
        "specimens": specimens,
        "type_comparison": type_comparison(specimens),
        "significance_counts": significance_counts(pairwise),
        "pairwise": pairwise,
        "scale_sensitivity": scale_table(meas, specimens, specs),
        "deflection_by_mass": deflection_by_mass(meas, specs),
        "cycles": slopes,
        "regression_residuals": _by_mass(
            residuals[residuals["scale"] == "ring"], "residual_mm"
        ),
        "loading_pairs": pairs,
        "loading_differences": _by_mass(pairs, "diff_mm"),
    }  # fmt: skip
    return {"overview": overview(tables, meas, cfg)} | tables
