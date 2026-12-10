"""Audit persisted stocks by tracing single birth cohorts and reconciling previous mortality outputs."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ROOT = HERE.parent
PATH = ["spec", "timing", "scenario"]
MEASURES = ["base_deaths", "scenario_deaths", "net_deaths_averted", "fixed_population_difference"]


def max_error(actual, expected, atol=1e-5):
    actual, expected = np.asarray(actual, float), np.asarray(expected, float)
    np.testing.assert_allclose(actual, expected, atol=atol, rtol=0)
    return float(np.max(np.abs(actual - expected)))


def main():
    d = pd.read_csv(DATA / "mortality_survivors.csv.gz")
    setup = pd.read_csv(DATA / "settings.csv")
    choices = list(setup[["spec", "timing"]].itertuples(index=False, name=None))
    assert len(set(choices)) == len(choices) == 11
    design = pd.MultiIndex.from_tuples(choices, names=PATH[:2]).to_frame(index=False)
    for key, values in [("scenario", ("P15", "R1", "B0")), ("year", range(2025, 2031)),
                        ("sex", ("Male", "Female")), ("age", range(20, 65))]:
        design = design.merge(pd.DataFrame({key: values}), how="cross")
    keys = list(design.columns)
    assert d.set_index(keys).index.is_unique
    assert d.set_index(keys).sort_index().index.equals(design.set_index(keys).sort_index().index)
    assert np.isfinite(d.select_dtypes("number")).all().all()
    assert np.all((d.q_scenario >= 0) & (d.q_scenario <= d.q_baseline) & (d.q_baseline < 1))
    baseline = d[(d.scenario == "B0") | (d.year == 2025)]
    max_error(baseline.q_scenario, baseline.q_baseline, 0)
    for c in ("net_deaths_averted", "start_extra", "end_extra"):
        max_error(baseline[c], 0, 0)
    max_error(d.query("age==20").start_extra, 0, 0)
    assert (d.query("age==20 and scenario!='B0' and year>2025").net_deaths_averted > 0).all()

    # Rebuild the closing stock along each birth-cohort diagonal. Each year's newly
    # spared people survive subsequent years under that year's scenario probability.
    d["cohort"] = d.year - d.age
    max_cohort = 0.
    for _, group in d.groupby(PATH + ["sex", "cohort"]):
        g = group.sort_values("year")
        assert g.year.iloc[0] == 2025 or g.age.iloc[0] == 20
        assert g.year.iloc[-1] == 2030 or g.age.iloc[-1] == 64
        assert (np.diff(g.age) == 1).all() and (np.diff(g.year) == 1).all()
        carried = np.array([], float)
        for row in g.itertuples():
            max_cohort = max(max_cohort, abs(carried.sum()-row.start_extra))
            carries_on = carried * (1 - row.q_scenario)
            direct = row.risk_population * (row.q_baseline - row.q_scenario)
            carried = np.append(carries_on, direct)
            max_cohort = max(max_cohort, abs(carried.sum()-row.end_extra))
    assert max_cohort < 1e-5

    # Match each previous policy mortality cell after summing back into the five-year bins.
    agekeys = PATH + ["year", "sex", "age_group"]
    grouped = d[d.scenario != "B0"].groupby(agekeys)[MEASURES].sum().sort_index()
    earlier = pd.read_csv(ROOT / "step2_round2/data/age_sex_year.csv.gz").merge(
        setup, on=PATH[:2], validate="many_to_one").set_index(agekeys)[MEASURES].sort_index()
    assert grouped.index.equals(earlier.index)
    max_prior = max_error(grouped, earlier)

    sexkeys = PATH + ["sex", "year"]
    bounds = pd.read_csv(DATA / "boundary_age_sex_year.csv").set_index(sexkeys).sort_index()
    block = d.groupby(sexkeys)[["start_extra", "net_deaths_averted", "end_extra"]].sum().sort_index()
    pd.testing.assert_index_equal(bounds.index, block.index)
    max_error(bounds[block.columns], block)
    max_error(bounds.age20_start_extra, d.query("age==20").set_index(sexkeys).sort_index().start_extra)
    max_error(bounds.age20_net_deaths_averted, d.query("age==20").set_index(sexkeys).sort_index().net_deaths_averted)
    max_error(bounds.age64_end_extra, d.query("age==64").set_index(sexkeys).sort_index().end_extra)
    sexpath = PATH + ["sex"]
    max_error(bounds.previous_year_end_extra, block.end_extra.groupby(level=sexpath).shift(fill_value=0))
    max_error(bounds.exit65_at_year_start, bounds.age64_end_extra.groupby(level=sexpath).shift(fill_value=0))
    max_error(bounds.start_extra + bounds.exit65_at_year_start, bounds.previous_year_end_extra)
    yearly = pd.read_csv(DATA / "national_handoff.csv").set_index(PATH+["year"]).sort_index()
    from_sex = bounds.groupby(level=PATH+["year"])[yearly.columns].sum().sort_index()
    pd.testing.assert_index_equal(yearly.index, from_sex.index)
    max_error(yearly, from_sex)
    accumulated = (yearly.net_deaths_averted - yearly.exit65_at_year_start).groupby(level=PATH).cumsum()
    max_stock = max_error(yearly.end_extra, accumulated)
    max_error(d.base_deaths - d.scenario_deaths, d.net_deaths_averted)

    # Check availability and key cardinality only; employment weights belong to step 3.
    emp = pd.read_csv(ROOT / "round2/data/employment_census2020.csv").query("in_main_age_range")
    j = d[["age_group", "sex"]].drop_duplicates().merge(emp, on=["age_group","sex"], how="left", validate="one_to_one")
    assert len(j) == 18 and j.census_ratio.between(0, 1).all()
    print(f"{len(d):,} single-age records verified; {len(grouped):,} five-year policy cells reconciled.")
    print(f"Maximum discrepancies (persons): cohort {max_cohort:.3g}, past results {max_prior:.3g}, period balance {max_stock:.3g}.")
    print("All 18 employment lookup keys matched.")


if __name__ == "__main__":
    main()
