"""Statistik des Manuskripts: Bausteine und Abgleich mit den dort berichteten Zahlen."""

import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

from barbellscan.config import load_analysis, load_bars
from barbellscan.paper_stats import (
    cycle_slopes,
    holm,
    load_specs,
    permutation_test_two_sided,
    rescale,
    run_paper,
    welch_p,
)

CFG = load_analysis()
SPECS = load_specs(load_bars())


@pytest.fixture(scope="module")
def measured():
    return pd.read_csv("data/derived/deflection.csv", dtype={"cycle": str})


@pytest.fixture(scope="module")
def tables(measured):
    return run_paper(measured, SPECS, CFG)


# --------------------------------------------------------------------------- Bausteine


def test_two_sided_permutation_doubles_smaller_tail():
    res = permutation_test_two_sided([1, 2, 3], [4, 5, 6])
    assert res["n_permutations"] == 20
    assert res["p_perm"] == pytest.approx(2 / 20)
    assert permutation_test_two_sided([4, 5, 6], [1, 2, 3])["p_perm"] == pytest.approx(2 / 20)
    assert permutation_test_two_sided([1, 2], [1, 2])["p_perm"] == 1.0  # gedeckelt


def test_holm_reference_and_missing_values():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    out = holm([0.01, np.nan, 0.04])
    assert np.isnan(out[1]) and out[[0, 2]] == pytest.approx([0.02, 0.04])


def test_welch_p_matches_scipy():
    a, b = [10.1, 10.4, 9.9], [9.0, 9.6, 9.2]
    assert welch_p(a, b) == pytest.approx(st.ttest_ind(a, b, equal_var=False).pvalue)


def test_slope_weights_masses_equally_when_a_photo_is_missing():
    # Entlastung liegt 1 mm höher; fehlt ein Foto, zählt die Stufe trotzdem nur einmal
    steps = CFG.schedule()
    g = pd.DataFrame(
        {
            "bar_id": "ohio_power",
            "cycle": "A",
            "step": [s.step for s in steps],
            "phase": [s.phase for s in steps],
            "added_mass_kg": [s.added_mass_kg for s in steps],
            "ring_dist_px": 2 * 810.0,
            "ball_dist_px": 2 * (2198.0 + 70),
        }
    )
    g["d1_px"] = 2 * (5 + 0.1 * g["added_mass_kg"] + (g["phase"] == "down"))
    g["dring_px"] = 0.0
    g.loc[g["step"] == 3, "d1_px"] = np.nan
    meas = rescale(g, SPECS, CFG)
    assert meas["px_per_mm"].to_numpy() == pytest.approx(2.0)
    slopes, _ = cycle_slopes(meas, SPECS)
    up = 0.1 * np.array([CFG.added_mass_kg(n) for n in range(9)])
    y = up + np.array([0.5, 0.5, 0.5, 1.0, 0.5, 0.5, 0.5, 0.5, 0.0])
    expected = 100 * np.polyfit(10 * up, y, 1)[0]
    s = slopes.set_index("scale").loc["ring"]
    assert s["n_photos"] == 16 and s["n_levels"] == 9
    assert s["slope_mm_per_100kg"] == pytest.approx(expected)
    assert s["slope_pct_per_100kg"] == pytest.approx(100 * expected / 2198)


def test_specs_reject_incomplete_config(tmp_path):
    p = tmp_path / "paper.yaml"
    p.write_text("codes: {ohio_power: ROG-P}\n")
    with pytest.raises(ValueError, match="genau einmal"):
        load_specs(load_bars(), p)


# --------------------------------------------------------------------------- Abgleich


def test_reported_overview(tables):
    v = tables["overview"].set_index("quantity")["value"]
    assert (v["n_photos"], v["n_measured"], v["n_loading_pairs"]) == (663, 662, 272)
    assert round(v["unloading_minus_loading_mean_mm"], 1) == 0.4
    assert round(v["unloading_minus_loading_mean_abs_mm"], 1) == 0.6
    residual = [v[f"residual_{k}_mm"] for k in ("mean", "sd", "min", "max")]
    assert np.round(residual, 1).tolist() == [0.2, 0.4, -0.5, 1.3]
    assert v["n_slopes"] == 39
    assert np.round([v["r2_median"], v["r2_min"], v["r2_max"]], 3).tolist() == [0.994, 0.992, 0.996]
    med = tables["regression_residuals"].set_index("added_mass_kg")["median"]
    assert med.loc[[0, 205, 405]].round(1).tolist() == [2.4, -1.7, 2.4]


def test_reported_slopes(tables):
    # Figure 2C und 2D: Code -> (mm/100 kg, SD, %/100 kg, SD)
    reported = {
        "ELE-C16": (13.43, 0.13, 0.611, 0.006),
        "ELE-C26": (13.53, 0.05, 0.615, 0.002),
        "ELE-T16": (13.53, 0.11, 0.615, 0.005),
        "ROG-P": (13.99, 0.05, 0.637, 0.002),
        "LEO-P": (14.29, 0.05, 0.649, 0.002),
        "ELE-T26": (14.30, 0.15, 0.650, 0.007),
        "TEX-S": (15.35, 0.11, 0.626, 0.005),
        "IVA-P": (15.76, 0.06, 0.716, 0.003),
        "ZKC-W": (16.14, 0.02, 0.733, 0.001),
        "TEX-P": (16.44, 0.17, 0.753, 0.008),
        "ROG-D": (24.21, 0.22, 1.053, 0.010),
        "SS-D": (25.41, 0.04, 1.105, 0.002),
        "TEX-D": (26.53, 0.09, 1.148, 0.004),
    }
    ring = tables["specimens"].query("scale == 'ring'").set_index("code")
    assert ring.index.tolist() == list(reported)
    for code, values in reported.items():
        r = ring.loc[code]
        got = (
            round(r["slope_mm_per_100kg_mean"], 2),
            round(r["slope_mm_per_100kg_sd"], 2),
            round(r["slope_pct_per_100kg_mean"], 3),
            round(r["slope_pct_per_100kg_sd"], 3),
        )
        assert got == pytest.approx(values), code


def test_reported_deflection_at_peak(tables):
    peak = tables["deflection_by_mass"].query("added_mass_kg == 405").set_index("code")
    reported = {
        "ELE-C16": (54.2, 0.5), "TEX-P": (66.7, 0.9), "ROG-D": (98.1, 0.9),
        "TEX-D": (108.0, 0.4), "TEX-S": (62.9, 0.8), "ZKC-W": (65.5, 0.1),
    }  # fmt: skip
    for code, (mean, sd) in reported.items():
        assert round(peak.loc[code, "deflection_mm_mean"], 1) == mean
        assert round(peak.loc[code, "deflection_mm_sd"], 1) == sd
    ring = peak["ring_deflection_mm_mean"].round(1)
    assert (ring.filter(like="-D").min(), ring.filter(like="-D").max()) == (15.0, 16.4)
    assert (ring["TEX-S"], ring["ZKC-W"]) == (8.8, 13.9)


def test_reported_type_comparison(tables):
    t = tables["type_comparison"].set_index("outcome")
    a = t.loc["absolute"]
    got = a[["mean_deadlift", "sd_deadlift", "mean_power", "sd_power", "diff", "ci_low", "ci_high"]]
    assert got.astype(float).round(2).tolist() == [25.38, 1.16, 14.41, 1.11, 10.97, 8.69, 13.25]
    assert round(t.loc["normalized", "diff"], 3) == 0.446
    assert round(t.loc["absolute_end_scale", "diff"], 2) == 11.09
    assert (t["n_permutations"] == 165).all()
    assert t["p_perm"].to_numpy() == pytest.approx(2 / 165)


def test_reported_pairwise_comparisons(tables):
    counts = tables["significance_counts"].set_index("comparison")
    # Table 2: Gesamtzahl, absolut, normiert
    assert counts[["total", "absolute", "normalized"]].to_numpy().tolist() == [
        [28, 17, 16], [3, 2, 2], [24, 24, 24], [8, 7, 2], [8, 6, 6],
        [3, 3, 3], [3, 3, 3], [1, 0, 1], [78, 62, 57],
    ]  # fmt: skip
    assert counts.loc["total", ["absolute_end_scale", "normalized_end_scale"]].tolist() == [59, 55]
    p = tables["pairwise"]
    assert p["p_perm"].min() == pytest.approx(0.1)
    assert (p["p_perm_holm"] == 1).all()
    size = p[p["outcome"] == "absolute"].set_index("comparison")["diff"].abs()
    assert size["power-power"].min() < 0.01 and round(size["power-power"].max(), 2) == 3.01
    for pair, limits in {
        "deadlift-deadlift": (1.12, 2.32),
        "power-deadlift": (7.77, 13.09),
    }.items():
        assert (round(size[pair].min(), 2), round(size[pair].max(), 2)) == limits


def test_reported_scale_sensitivity(tables):
    s = tables["scale_sensitivity"]
    limits = s["scale_diff_pct"].agg(["min", "max"]).round(1).tolist()
    assert limits == [0.7, 1.6]
    assert s["slope_change_pct"].agg(["min", "max"]).round(2).tolist() == [0.71, 1.65]
    assert (s["rank_ring"] == s["rank_end"]).all()
