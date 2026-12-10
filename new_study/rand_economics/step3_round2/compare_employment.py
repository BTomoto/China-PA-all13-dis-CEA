"""Compare census weights with a 2024 survey profile anchored to 2025 employment."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ECON = HERE.parent
LAYER = ["sex", "age_group"]
PATH = ["spec", "timing", "scenario"]
ANNUAL = [*PATH, "year"]
OLD = ECON / "step3_round1/data"
FROZEN = {
    OLD / "employment_single_age.csv.gz": "1365ff6775b03f4ff827c876279e3d140c8062a6a1adfdc9d012fbe726756c44",
    OLD / "national_annual.csv": "f56eeb981505c783660c20fe9ce6437d36af7951d0c0c65cec47c825a41c9565",
    ECON / "round3/data/step2_inputs.csv": "6f9ebbb701917c3d0a4bb4f58b23e8d2108ea92fc69a70c4c0bebfd823519715",
}


def sex_controls():
    c = pd.read_csv(DATA / "nbs_employment_controls.csv").set_index("year").sort_index()
    stock = pd.DataFrame({"Female": c.year_end_female_share * c.year_end_employed_persons})
    stock["Male"] = c.year_end_employed_persons - stock.Female
    return (stock + stock.shift()) / 2


def build_profiles():
    controls = sex_controls()
    shares = pd.read_csv(DATA / "employed_age_shares_2024.csv").set_index(LAYER)
    shares = shares.drop(index="Total", level="sex").within_sex_employed_percent
    np.testing.assert_allclose(shares.groupby(level="sex").sum(), 100, rtol=0, atol=.0001)
    fractions = shares / shares.groupby(level="sex").transform("sum")

    pop = pd.read_csv(DATA / "population_wpp.csv")
    study = pd.read_csv(ECON / "round3/data/step2_inputs.csv").query("working_age")
    pop = pop.merge(study[["year", *LAYER, "population", "census_ratio"]],
                    how="left", on=["year", *LAYER], validate="one_to_one")
    overlap = pop.dropna(subset=["population"])
    assert len(overlap) == 108 and (overlap.population - overlap.population_persons).abs().max() <= 2
    pop["population_used"] = pop.population.fillna(pop.population_persons).astype(int)
    y24 = pop.query("year == 2024").set_index(LAYER).population_used
    rates = pd.DataFrame({"rate_2024": (fractions * controls.loc[2024].rename_axis("sex")) / y24})
    y25 = pop.query("year == 2025").set_index(LAYER)
    implied = (y25.population_used * rates.rate_2024).groupby(level="sex").sum()
    factor = controls.loc[2025].rename_axis("sex") / implied
    rates["calibration_multiplier_2025"] = rates.index.get_level_values("sex").map(factor)
    rates["rate_2025_2030"] = rates.rate_2024 * rates.calibration_multiplier_2025
    assert rates[["rate_2024", "rate_2025_2030"]].stack().between(0, 1).all()
    rates["census_rate_2020_study"] = y25.census_ratio
    rates["population_2024"] = y24
    rates["estimated_employed_2024"] = rates.rate_2024 * y24
    rates.reset_index().to_csv(DATA / "employment_rates.csv", index=False, float_format="%.14g")
    pop = pop.query("year >= 2025").merge(rates[["rate_2025_2030"]], on=LAYER, validate="many_to_one")
    pop["employed_updated"] = pop.population_used * pop.rate_2025_2030
    pop["employed_census"] = pop.population_used * pop.census_ratio
    sex25 = pop.query("year == 2025").groupby("sex").employed_updated.sum()
    np.testing.assert_allclose(sex25, controls.loc[2025, sex25.index], rtol=0, atol=1e-5)

    pop["band"] = pop.age_group.where(pop.age_group.isin(["16-19", "65+"]), "20-64")
    base = pop.pivot_table(index="year", columns="band", values="employed_updated", aggfunc="sum")
    base.columns = ["updated_" + band.replace("-", "_").replace("+", "plus") for band in base.columns]
    base["national_16plus"] = base.sum(axis=1)
    base["census_20_64"] = pop.groupby("year").employed_census.sum()
    base.to_csv(DATA / "employment_baseline.csv", float_format="%.14g")
    return rates, base


def results(rates, base):
    cells = pd.read_csv(OLD / "employment_single_age.csv.gz").merge(
        rates[["rate_2025_2030"]], on=LAYER, validate="many_to_one")
    assert len(cells) == 17820 and not cells.duplicated([*ANNUAL, "sex", "age"]).any()
    cells["updated_employed_py"] = cells.extra_survival_py * cells.rate_2025_2030
    cells["census_employed_py"] = cells.extra_survival_py * cells.census_ratio
    cells["weight_effect_py"] = cells.updated_employed_py - cells.census_employed_py
    cols = ["extra_survival_py", "census_employed_py", "updated_employed_py", "weight_effect_py"]
    annual = cells.groupby(ANNUAL)[cols].sum().reset_index().merge(base, on="year", validate="many_to_one")
    prev = pd.read_csv(OLD / "national_annual.csv").merge(annual, on=ANNUAL, validate="one_to_one")
    assert len(annual) == len(prev) == 198
    np.testing.assert_allclose(prev.census_employed_py, prev.extra_employed_py, rtol=1e-10, atol=1e-7)
    np.testing.assert_allclose(prev.census_20_64, prev.b0_employed_py_proxy, rtol=1e-10, atol=.1)
    assert (annual.loc[(annual.year == 2025) | (annual.scenario == "B0"), cols] == 0).all().all()
    assert (cells.updated_employed_py >= 0).all() and (cells.updated_employed_py <= cells.extra_survival_py).all()
    for frame, name in [(annual, "annual"), (annual.groupby(PATH, as_index=False)[cols + list(base.columns)].sum(), "cumulative")]:
        frame["change_percent"] = 100 * frame.weight_effect_py / frame.census_employed_py.replace(0, np.nan)
        for mode in ("census", "updated"):
            for scope, den in (("same_age", mode+"_20_64"), ("national", "national_16plus")):
                frame[f"{mode}_per_million_{scope}"] = 1e6 * frame[mode+"_employed_py"] / frame[den]
        frame.to_csv(DATA / f"{name}.csv", index=False, float_format="%.14g")
    cells.groupby([*PATH, *LAYER])[cols].sum().to_csv(DATA / "age_sex_cumulative.csv", float_format="%.14g")


if __name__ == "__main__":
    for path, digest in FROZEN.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    results(*build_profiles())
