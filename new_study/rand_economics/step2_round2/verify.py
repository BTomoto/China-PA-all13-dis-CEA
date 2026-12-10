"""Verify stored summaries, baseline sources and transition risks independently of analyse.py."""
from pathlib import Path
from math import expm1

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
KEY = ["spec", "scenario", "timing"]
OUTCOMES = ["base_deaths", "scenario_deaths", "net_deaths_averted", "fixed_population_difference"]


def check_table(detail, filename, keys):
    published = pd.read_csv(DATA / filename).set_index(keys)[OUTCOMES].sort_index()
    totals = detail.groupby(keys)[OUTCOMES].sum().sort_index()
    pd.testing.assert_frame_equal(totals, published, rtol=0, atol=1e-6)


def immediate_fraction(m, q, spec):
    p = m.p_B0
    if spec == "he2024_external":
        # h_stable / h_inactive = 1/4. Let z = survival for those stably active.
        # B0 survival = p*z^4 + (1-p)*z. Solve for z by Newton steps on [0,1].
        z = 1.0
        for _ in range(12):
            z -= (p*z**4 + (1-p)*z - (1-q)) / (4*p*z**3 + 1-p)
        inactive_survival = z**4
        new_survival = inactive_survival**0.36
        return p * (new_survival - inactive_survival)
    rr = {"rand_weaker": m.rr_hi, "rand_stronger": m.rr_lo}.get(spec, m.rr_moderate)
    return p * q * (1-rr) / (p + (1-p)*rr)


def main():
    detail = pd.read_csv(DATA / "age_sex_year.csv.gz")
    assert not detail.duplicated(KEY + ["year", "sex", "age_group"]).any()
    assert len(detail) == 4536
    for filename, keys in [("national_annual.csv", KEY + ["year"]),
                           ("national_cumulative.csv", KEY),
                           ("age_sex_cumulative.csv", KEY + ["age_group", "sex"])]:
        check_table(detail, filename, keys)
    np.testing.assert_allclose(detail.base_deaths-detail.scenario_deaths,
                               detail.net_deaths_averted, rtol=0, atol=2e-8)
    fields = ["year", "sex", "age_group"]
    inputs = pd.read_csv(ROOT / "round3/data/step2_inputs.csv").query("working_age").set_index(fields)
    rates = pd.read_csv(DATA / "gbd2023_working_age_rates.csv").set_index(["sex", "age_group"]).mx_gbd2023
    # Compare same-population differences for all instantaneous annual cells,
    # constructed from original scenario prevalence contrasts with no survivor recurrence.
    for row in detail.query("timing == 'immediate'").itertuples():
        idx = row.year, row.sex, row.age_group
        m = inputs.loc[idx]
        mx = m.mx
        if row.spec == "gbd2023_fixed":
            mx = rates.loc[(row.sex, row.age_group)]
        if row.spec == "nbs_scaled":
            mx *= 8.04/8.274
        if row.spec == "wpp2025_fixed":
            mx = inputs.loc[(2025, row.sex, row.age_group)].mx
        q = -expm1(-mx)
        expected = m.population * immediate_fraction(m, q, row.spec) * (1-m["p_"+row.scenario]/m.p_B0)
        if abs(expected-row.fixed_population_difference) > 0.00005:
            raise ValueError(f"Risk estimate disagrees: {row.spec}, {idx}, {row.scenario}")
    print("4536 cell balances and all annual/cumulative summaries verified.")
    print("1512 instantaneous fixed-population estimates verified from original risks and rates.")


if __name__ == "__main__":
    main()
