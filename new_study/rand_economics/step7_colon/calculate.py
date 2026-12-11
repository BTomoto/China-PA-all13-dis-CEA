"""Conditional direct medical savings from at most one C18 surgical admission per incident patient."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
cases = pd.read_csv(ROOT / "data/cases.csv")
costs = pd.read_csv(ROOT / "data/costs.csv")
index = pd.read_csv(ROOT.parent / "step7_stroke_breast/data/prices.csv").set_index("year").medical_cpi_change_pct
assert set(index.index) >= set(range(2021, 2026))
costs["cny_2025"] = [r.nominal_cny * (1 + index.loc[r.price_year + 1:2025] / 100).prod()
                      for r in costs.itertuples()]
costs.to_csv(OUT / "unit_costs.csv", index=False)

scenarios = [("per_10pp", .1, "ningbo", 0), ("coverage_60", .6, "ningbo", 0),
             ("coverage_80", .8, "ningbo", 0), ("coverage_100", 1, "ningbo", 0),
             ("age_cost_80", .8, "ningbo_age", 0), ("county_cost_80", .8, "guzhen", 0),
             ("lag_30d_80", .8, "ningbo", 30), ("lag_90d_80", .8, "ningbo", 90)]
annual_rows = []
summary_rows = []
for variant, coverage, price_id, days in scenarios:
    prices = costs.loc[costs.price_id.eq(price_id)].set_index("stratum").cny_2025
    amount = (prices["all"] if "all" in prices.index else cases.age_cost.map(prices))
    cohorts = cases.assign(ever_surgical_admissions=cases.avoided_cases * coverage)
    cohorts["cohort_value"] = cohorts.ever_surgical_admissions * amount
    assert cohorts.cohort_value.notna().all()
    for scenario, group in cohorts.groupby("scenario"):
        cohort = group.groupby("year")[["baseline_cases", "avoided_cases", "ever_surgical_admissions",
                                        "cohort_value"]].sum().sort_index()
        # Uniform diagnosis across the year and fixed time to the index bill in sensitivity runs.
        # 365-day convention. 2025 is baseline, so the incoming 2024 policy difference is zero.
        next_year = days / 365
        outcome = cohort[["ever_surgical_admissions", "cohort_value"]]
        within = (1 - next_year) * outcome + next_year * outcome.shift(1, fill_value=0)
        cohort["admissions_in_calendar_year"] = within.ever_surgical_admissions
        cohort["savings_cny_2025"] = within.cohort_value
        cohort["present_value_3pct_cny_2025"] = cohort.savings_cny_2025 / 1.03 ** (cohort.index - 2025)
        tail = next_year * cohort.cohort_value.iloc[-1]
        np.testing.assert_allclose(cohort.savings_cny_2025.sum() + tail, cohort.cohort_value.sum(), rtol=1e-13)
        annual_rows.append(cohort.drop(columns="cohort_value").assign(
            scenario=scenario, variant=variant, surgery_coverage=coverage, cost_source=price_id,
            delay_days_assumed=days).reset_index())
        summary_rows.append(dict(scenario=scenario, variant=variant, surgery_coverage=coverage,
            cost_source=price_id, delay_days_assumed=days, avoided_cases=cohort.avoided_cases.sum(),
            ever_surgical_admissions=cohort.ever_surgical_admissions.sum(),
            admissions_through_2030=cohort.admissions_in_calendar_year.sum(),
            savings_cny_2025=cohort.savings_cny_2025.sum(),
            present_value_3pct_cny_2025=cohort.present_value_3pct_cny_2025.sum(),
            outside_window_cny_2025=tail))
pd.concat(annual_rows, ignore_index=True).to_csv(OUT / "annual.csv", index=False)
pd.DataFrame(summary_rows).to_csv(OUT / "summary.csv", index=False)
