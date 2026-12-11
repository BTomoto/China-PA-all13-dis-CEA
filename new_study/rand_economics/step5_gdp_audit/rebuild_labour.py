"""Rebuild each policy's employment flow from frozen exposures, mortality and population."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
KEY = ["spec", "timing", "employment_weight", "scenario"]
YEARS = range(2025, 2031)
AGES = np.arange(20, 65)
WEIGHTS = ["census_2020", "survey_2024_calibrated"]


def age_cells():
    strata = pd.read_csv(ROOT / "round3/data/step2_inputs.csv").query("working_age")
    single = pd.read_csv(ROOT / "step2_round1/data/wpp_population_single_age.csv")
    low = single.age // 5 * 5
    single["age_group"] = low.astype(str) + "-" + (low + 4).astype(str)
    groups = ["year", "sex", "age_group"]
    single["age_share"] = single.population_persons / single.groupby(groups).population_persons.transform("sum")
    cells = single.merge(strata, on=groups, validate="many_to_one")
    cells["population_at_risk"] = cells.population * cells.age_share
    rates = pd.read_csv(ROOT / "step2_round2/data/gbd2023_working_age_rates.csv")
    census = pd.read_csv(ROOT / "round2/data/employment_census2020.csv").query("in_main_age_range").copy()
    census[WEIGHTS[0]] = census.sample_employed / census.sample_population
    survey = pd.read_csv(ROOT / "step3_round2/data/employment_rates.csv").rename(columns={"rate_2025_2030":WEIGHTS[1]})
    for table, field in [(rates, "mx_gbd2023"), (census, WEIGHTS[0]), (survey, WEIGHTS[1])]:
        cells = cells.merge(table[["sex", "age_group", field]], on=["sex", "age_group"], validate="many_to_one")
    assert len(cells) == 540 and not cells.duplicated(["sex", "age", "year"]).any()
    assert cells[WEIGHTS].gt(0).all().all() and cells[WEIGHTS].le(1).all().all()
    return cells.sort_values(["sex", "year", "age"])


def compute():
    cells = age_cells()
    settings = pd.read_csv(ROOT / "step2_round3/data/settings.csv")
    totals = {}
    for cfg in settings.itertuples():
        for scenario in ["B0", "P15", "R1"]:
            for _, group in cells.groupby("sex"):
                # Same-cohort coverage k years before this year's attained age.
                coverage = (1 - group["p_" + scenario] / group.p_B0).to_numpy().reshape(6, 45)
                assert np.max(np.ptp(coverage, axis=1)) < 1e-9
                assert np.allclose(coverage[:, 0], np.linspace(0, {"B0":0, "P15":.15, "R1":1}[scenario], 6), rtol=0, atol=1e-9)
                effective = coverage.copy()
                if cfg.timing == "five_year_buildup":
                    # Equal fifths of current and past coverage. Before age 20 or 2025,
                    # past coverage is zero. This sums the remaining effect of each new cohort.
                    effective = coverage / 5
                    for lag in range(1, 5):
                        effective[lag:, lag:] += coverage[:-lag, :-lag] / 5
                elif cfg.timing == "within_year_linear":
                    effective *= .5
                    effective[1:] += .5 * coverage[:-1]
                else:
                    assert cfg.timing == "immediate"

                previous = np.zeros(45)
                for i, (year, g) in enumerate(group.groupby("year", sort=True)):
                    np.testing.assert_array_equal(g.age, AGES)
                    before = np.r_[0., previous[:-1]]
                    rate = {"nbs_scaled":"mx_sensitivity_crude_anchor", "gbd2023_fixed":"mx_gbd2023"}.get(cfg.spec, "mx")
                    q = -np.expm1(-g[rate].to_numpy())
                    rr_col = {"rand_weaker":"rr_hi", "rand_stronger":"rr_lo"}.get(cfg.spec, "rr_moderate")
                    rr, p = g[rr_col].to_numpy(), g.p_B0.to_numpy()
                    decrease = q * p * effective[i] * (1 - rr) / (p + (1 - p) * rr)
                    previous = before * (1 - q + decrease) + g.population_at_risk.to_numpy() * decrease
                    worker_years = ((before + previous) / 2) @ g[WEIGHTS].to_numpy()
                    for weight, count in zip(WEIGHTS, worker_years, strict=True):
                        key = cfg.spec, cfg.timing, weight, scenario, year
                        totals[key] = totals.get(key, 0.) + count
    out = pd.Series(totals, name="rebuilt_py").rename_axis(KEY + ["year"])
    assert len(out) == 396 and (out >= -1e-8).all()
    return out.sort_index()
