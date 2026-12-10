"""Rebuild employment time from annual death differences along birth cohorts."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
PATH = ["spec", "timing", "scenario"]
YEAR = PATH + ["year"]
CELL = YEAR + ["sex", "age"]
PY = ["extra_survival_py", "extra_employed_py"]
BASE = "b0_employed_py_proxy"
TOL = 0.0005


def match(table, expected, keys, columns):
    a = table.set_index(keys)[columns].sort_index()
    b = expected.set_index(keys)[columns].sort_index()
    pd.testing.assert_index_equal(a.index, b.index)
    if not a.index.is_unique:
        raise ValueError("Duplicate output keys")
    np.testing.assert_allclose(a, b, rtol=0, atol=TOL)


def main():
    src = pd.read_csv(ROOT / "step2_round3/data/mortality_survivors.csv.gz")
    emp = pd.read_csv(ROOT / "round2/data/employment_census2020.csv").query("in_main_age_range")
    ratio = emp.set_index(["sex", "age_group"]).eval("sample_employed / sample_population")
    # Calculate each year's time contribution directly from current and earlier death
    # differences in a single birth cohort. A new 20-year-old has no prior contribution.
    rules = pd.read_csv(ROOT / "step2_round3/data/settings.csv")[PATH[:2]]
    grid = rules
    for k, vs in [("scenario", ["B0", "P15", "R1"]), ("year", range(2025, 2031)),
                  ("sex", ["Male", "Female"]), ("age", range(20, 65))]:
        grid = grid.merge(pd.DataFrame({k: vs}), how="cross")
    assert grid.set_index(CELL).sort_index().index.equals(src.set_index(CELL).sort_index().index)
    src["cohort"] = src.year - src.age
    src = src.sort_values(PATH + ["sex", "cohort", "year"])
    carried = src.groupby(PATH + ["sex", "cohort"]).net_deaths_averted.cumsum() - src.net_deaths_averted
    np.testing.assert_allclose(carried, src.start_extra, atol=1e-7, rtol=0)
    assert (src.query("age==20").start_extra == 0).all()
    src["extra_survival_py"] = carried + 0.5 * src.net_deaths_averted
    src["census_ratio"] = src.set_index(["sex", "age_group"]).index.map(ratio)
    src["extra_employed_py"] = src.extra_survival_py * src.census_ratio
    # The frozen lookup is published to ten decimals. Recreate that precision
    # for the much larger national baseline denominator from the original counts.
    src[BASE] = src.risk_population * src.census_ratio.round(10)
    single = pd.read_csv(DATA / "employment_single_age.csv.gz")
    match(single, src, CELL, PY)
    np.testing.assert_array_equal(src.loc[(src.scenario=="B0") | (src.year==2025), PY].values, 0)
    assert np.all(src.extra_employed_py.between(0, src.extra_survival_py))
    for file, keys, cols in [("national_annual", YEAR, PY+[BASE]),
                             ("national_cumulative", PATH, PY+[BASE]),
                             ("age_sex_cumulative", PATH+["sex","age_group"], PY)]:
        expected = src.groupby(keys, as_index=False)[cols].sum()
        stored = pd.read_csv(DATA / (file+".csv"))
        match(stored, expected, keys, cols)
        if BASE in cols:
            np.testing.assert_allclose(stored.extra_per_million_b0_employed_py,
                                       1e6*stored.extra_employed_py/stored[BASE], atol=1e-8, rtol=0)

    # Within-year diagnostic. Keep exactly the same opening population and frozen
    # annual probabilities; integrate exponential survival within each annual interval.
    def time_alive(q):
        return q / -np.log1p(-q)
    base, scenario = time_alive(src.q_baseline), time_alive(src.q_scenario)
    src["constant_hazard_employed_py"] = (carried*scenario + src.risk_population*(scenario-base)) * src.census_ratio
    checks = src.groupby(PATH, as_index=False)[["extra_employed_py","constant_hazard_employed_py"]].sum()
    denom = checks.extra_employed_py.replace(0, np.nan)
    checks["difference_pct"] = 100*(checks.constant_hazard_employed_py-checks.extra_employed_py) / denom
    checks.to_csv(DATA / "within_year_check.csv", index=False, float_format="%.12g")
    print(f"{len(single):,} single-age outputs and all national and demographic totals reproduced.")
    print(checks.query("spec=='reference' and scenario=='P15'").to_string(index=False))


if __name__ == "__main__":
    main()
