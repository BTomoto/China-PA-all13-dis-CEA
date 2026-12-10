"""Freeze age-specific mortality and additional survivor stocks for the employment model."""
from pathlib import Path
import gzip
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
sys.path.insert(0, str(ROOT / "step2_round2"))
import analyse as sources
from estimate import AGES, YEARS, effective_coverage, exposure_path, load_inputs

PATH_KEYS = ["spec", "timing", "scenario"]
CELL_KEYS = PATH_KEYS + ["year", "sex", "age"]
MEASURES = ["base_deaths", "scenario_deaths", "net_deaths_averted", "fixed_population_difference"]


def settings():
    rows = [("reference", "immediate", "rand_comparison"),
            ("reference", "five_year_buildup", "key_timing_sensitivity"),
            ("reference", "within_year_linear", "uptake_timing_sensitivity")]
    for spec in ("nbs_scaled", "gbd2023_fixed", "rand_weaker", "rand_stronger"):
        for timing in ("immediate", "five_year_buildup"):
            rows.append((spec, timing, "mortality_input_sensitivity"))
    return pd.DataFrame(rows, columns=["spec", "timing", "purpose"])


def trajectories(cells, scenario, timing):
    fractions = exposure_path(cells, scenario)
    result = []
    for sex, part in cells.groupby("sex"):
        closing = np.zeros(len(AGES))
        for y, grp in part.groupby("year", sort=True):
            g = grp.sort_values("age").copy()
            np.testing.assert_array_equal(g.age, list(AGES))
            opening = np.r_[0, closing[:-1]]
            eff = np.array([effective_coverage(y, a, fractions, timing) for a in AGES])
            gain = g.p_B0.to_numpy() * eff * (g.q_inactive - g.q_active).to_numpy()
            g["q_scenario"] = g.q_baseline - gain
            g["base_deaths"] = g.risk_population * g.q_baseline
            g["fixed_population_difference"] = g.risk_population * gain
            g["scenario_deaths"] = (g.risk_population + opening) * g.q_scenario
            g["net_deaths_averted"] = g.fixed_population_difference - opening * g.q_scenario
            g["start_extra"] = opening
            closing = opening + g.net_deaths_averted.to_numpy()
            g["end_extra"] = closing
            result.append(g)
    return pd.concat(result, ignore_index=True).assign(scenario=scenario, timing=timing)


def boundary_table(detail):
    groups = PATH_KEYS + ["year", "sex"]
    stock = detail.groupby(groups)[["start_extra", "net_deaths_averted", "end_extra"]].sum()
    entrants = detail.query("age == 20").set_index(groups)
    stock["age20_start_extra"] = entrants.start_extra
    stock["age20_net_deaths_averted"] = entrants.net_deaths_averted
    stock["age64_end_extra"] = detail.query("age == 64").set_index(groups).end_extra
    block = stock.groupby(level=PATH_KEYS + ["sex"], sort=False)
    stock["exit65_at_year_start"] = block.age64_end_extra.shift(fill_value=0)
    stock["previous_year_end_extra"] = block.end_extra.shift(fill_value=0)
    np.testing.assert_allclose(stock.start_extra + stock.exit65_at_year_start,
                               stock.previous_year_end_extra, atol=1e-8, rtol=0)
    np.testing.assert_allclose(stock.end_extra - stock.start_extra, stock.net_deaths_averted,
                               atol=1e-8, rtol=0)
    return stock.reset_index()


def main():
    DATA.mkdir(exist_ok=True)
    setup = settings()
    setup.to_csv(DATA / "settings.csv", index=False)
    rates = pd.read_csv(ROOT / "step2_round2/data/gbd2023_working_age_rates.csv").set_index(
        ["sex", "age_group"]).mx_gbd2023
    frozen = load_inputs()
    panels = []
    for spec, subset in setup.groupby("spec"):
        cells = sources.model_inputs(frozen, spec, rates)
        for timing in subset.timing:
            for scenario in ("B0", "P15", "R1"):
                panels.append(trajectories(cells, scenario, timing).assign(spec=spec))
    columns = CELL_KEYS + ["age_group", "risk_population", "q_baseline", "q_scenario",
                           *MEASURES, "start_extra", "end_extra"]
    detail = pd.concat(panels, ignore_index=True)[columns].sort_values(CELL_KEYS)
    assert len(detail) == len(setup) * 3 * len(YEARS) * len(AGES) * 2
    with (DATA / "mortality_survivors.csv.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as zipped:
            zipped.write(detail.to_csv(index=False, float_format="%.14g").encode("utf-8"))
    bounds = boundary_table(detail)
    bounds.to_csv(DATA / "boundary_age_sex_year.csv", index=False, float_format="%.12g")
    national = bounds.groupby(PATH_KEYS + ["year"], as_index=False)[
        ["net_deaths_averted", "exit65_at_year_start", "start_extra", "end_extra", "age64_end_extra"]].sum()
    national.to_csv(DATA / "national_handoff.csv", index=False, float_format="%.12g")


if __name__ == "__main__":
    main()
