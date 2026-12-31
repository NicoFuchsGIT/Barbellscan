"""Plausibility check of the ring-chord deflection against a simple Euler-Bernoulli beam model.

Not part of the frozen analysis plan (exploratory, reported as such in the manuscript).
Model: shaft between the ring tapes with nominal diameter d (I = pi d^4 / 64), steel E = 205 GPa,
supports at the outer hook edges (+-362.5 mm), plates at sleeve stop + (i - 1/2) * plate thickness,
collar behind the last plate. The bending moment is constant between the supports and decreases
linearly outside them. Delta_ring = integral_0^r (r - x) * M(x) / (E I) dx.

Usage: uv run python paper/beam_check.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
E_PA = 205e9
G = 9.81


def ring_deflection_mm(d_mm, shaft_len_mm, ring_mm, geo, cfg, plates=8):
    a = geo["hook_outer_mm"] / 2
    s = shaft_len_mm / 2
    t = geo["plate_thickness_mm"]
    loads = [(cfg["plate_mass_kg"], s + (i - 0.5) * t) for i in range(1, plates + 1)]
    loads.append((cfg["collar_mass_kg"], s + plates * t + geo["collar_centre_mm"]))
    r = ring_mm / 2
    x = np.linspace(0.0, r, 4001)  # mm
    lever = np.clip(np.array([xi for _, xi in loads])[:, None] - np.maximum(x, a)[None, :], 0, None)
    moment_nmm = G * (np.array([m for m, _ in loads])[:, None] * lever).sum(axis=0)  # N*mm
    inertia = np.pi * d_mm**4 / 64  # mm^4
    kappa = moment_nmm / (E_PA * 1e-6 * inertia)  # 1/mm (E in N/mm^2)
    return float(np.trapezoid((r - x) * kappa, x))


def main():
    bars = yaml.safe_load((ROOT / "config/bars.yaml").read_text())["bars"]
    cfg = yaml.safe_load((ROOT / "config/analysis.yaml").read_text())
    geo = cfg["geometry"]
    meas = pd.read_csv(ROOT / "data/derived/bar_summary.csv").set_index("bar_id")
    rows = []
    for b in bars:
        model = ring_deflection_mm(
            b["shaft_diameter_mm"], b["shaft_length_mm"], b["ring_spacing_mm"], geo, cfg
        )
        m = meas.loc[b["bar_id"], "delta_dring_peak_mm_mean"]
        rows.append(
            {
                "bar_id": b["bar_id"],
                "category": b["category"],
                "d_mm": b["shaft_diameter_mm"],
                "model_dring_405_mm": model,
                "measured_dring_405_mm": m,
                "ratio_measured_model": m / model,
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "paper/beam_check.csv", index=False)
    print(out.round(2).to_string(index=False))
    print(
        out.groupby("category")[
            ["model_dring_405_mm", "measured_dring_405_mm", "ratio_measured_model"]
        ]
        .mean()
        .round(2)
    )


if __name__ == "__main__":
    main()
