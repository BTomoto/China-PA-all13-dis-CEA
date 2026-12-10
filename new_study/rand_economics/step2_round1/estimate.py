"""Reproduce the round 1 working-age mortality estimates using pandas and numpy."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
FROZEN = HERE.parent / "round3/data/step2_inputs.csv"
INPUT_SHA = "6f9ebbb701917c3d0a4bb4f58b23e8d2108ea92fc69a70c4c0bebfd823519715"
YEARS = range(2025, 2031)
AGES = range(20, 65)
GROUPS = ["year", "sex", "age_group"]
MEASURES = ["base_deaths", "scenario_deaths", "net_deaths_averted", "fixed_population_difference"]


def load_inputs():
    if hashlib.sha256(FROZEN.read_bytes()).hexdigest() != INPUT_SHA:
        raise ValueError("Input differs from round 3 freeze")
    freeze = pd.read_csv(FROZEN).query("working_age")
    single = pd.read_csv(DATA / "wpp_population_single_age.csv")
    grid = pd.MultiIndex.from_product([YEARS, AGES, ["Female", "Male"]], names=["year", "age", "sex"])
    if len(single) != len(grid) or len(grid.difference(single.set_index(grid.names).index)):
        raise ValueError("Unexpected WPP age coverage")
    lower = single.age // 5 * 5
    single["age_group"] = lower.astype(str) + "-" + (lower + 4).astype(str)
    cells = single.merge(freeze, on=GROUPS, how="left", validate="many_to_one")
    group_total = cells.groupby(GROUPS).population_persons.transform("sum")
    if cells.q_baseline.isna().any() or (group_total - cells.population).abs().max() > 2:
        raise ValueError("Single-age population does not reconcile to frozen totals")
    cells["risk_population"] = cells.population * cells.population_persons / group_total
    np.testing.assert_allclose(cells.groupby(GROUPS).risk_population.sum(),
                               freeze.set_index(GROUPS).sort_index().population, rtol=1e-12)
    cells["q_inactive"] = cells.q_baseline / (cells.p_B0 + (1 - cells.p_B0) * cells.rr_moderate)
    cells["q_active"] = cells.rr_moderate * cells.q_inactive
    np.testing.assert_allclose(cells.p_B0 * cells.q_inactive + (1 - cells.p_B0) * cells.q_active,
                               cells.q_baseline, rtol=1e-12)
    return cells


def exposure_path(cells, scenario):
    # The frozen scenario has the same proportional coverage in every attained-age/sex cell.
    prop = 1 - cells[f"p_{scenario}"] / cells.p_B0
    annual = prop.groupby(cells.year).mean()
    np.testing.assert_allclose(prop, cells.year.map(annual), atol=1e-9)
    expected = {"B0": 0, "P15": 0.15, "R1": 1}[scenario]
    np.testing.assert_allclose(annual.values, np.linspace(0, expected, len(YEARS)), atol=1e-9)
    return annual.to_dict()


def effective_coverage(year, age, path, timing):
    if timing == "immediate":
        return path[year]
    if timing == "within_year_linear":
        return (path[year] + path.get(year - 1, 0)) / 2
    # New entrants at 20 are first exposed this year. At entry they take up
    # the current target immediately, then participate in subsequent increments.
    entry = max(YEARS.start, year - (age - AGES.start))
    effective = 0.0
    for start in range(entry, year + 1):
        previous = 0 if start == entry else path[start - 1]
        effective += (path[start] - previous) * min((year - start + 1) / 5, 1)
    return effective


def simulate(cells, scenario, timing):
    path = exposure_path(cells, scenario)
    rows = []
    for sex, part in cells.groupby("sex", sort=True):
        prior_end = np.zeros(len(AGES))
        for year, annual in part.groupby("year", sort=True):
            annual = annual.sort_values("age").copy()
            np.testing.assert_array_equal(annual.age, list(AGES))
            start_extra = np.r_[0, prior_end[:-1]]
            effective = np.array([effective_coverage(year, age, path, timing) for age in AGES])
            if min(effective) < -1e-9 or max(effective) > path[year] + 1e-9:
                raise ValueError("Effective coverage outside intended range")
            active_equivalent = annual.p_B0.to_numpy() * effective
            gain = active_equivalent * (annual.q_inactive - annual.q_active).to_numpy()
            q = annual.q_baseline.to_numpy() - gain
            if min(q) < 0 or max(q) > 1:
                raise ValueError("Invalid probability")
            population = annual.risk_population.to_numpy()
            base_deaths = population * annual.q_baseline.to_numpy()
            direct = population * gain
            net = direct - start_extra * q
            scenario_deaths = (population + start_extra) * q
            np.testing.assert_allclose(base_deaths - scenario_deaths, net, rtol=1e-9, atol=1e-8)
            end_extra = start_extra + net
            np.testing.assert_allclose(end_extra.sum() + prior_end[-1] - prior_end.sum(),
                                       net.sum(), rtol=1e-10, atol=1e-8)
            prior_end = end_extra
            annual["base_deaths"] = base_deaths
            annual["scenario_deaths"] = scenario_deaths
            annual["net_deaths_averted"] = net
            annual["fixed_population_difference"] = direct
            rows.append(annual[[*GROUPS, *MEASURES]])
    strata = pd.concat(rows).groupby(GROUPS, as_index=False)[MEASURES].sum()
    return strata.assign(scenario=scenario, timing=timing)


def main():
    cells = load_inputs()
    base = simulate(cells, "B0", "immediate")
    np.testing.assert_array_equal(base.net_deaths_averted, 0)
    panels = [simulate(cells, s, t) for s in ("P15", "R1")
              for t in ("immediate", "within_year_linear", "five_year_buildup")]
    detail = pd.concat(panels, ignore_index=True)[["scenario", "timing", *GROUPS, *MEASURES]]
    annual = detail.groupby(["scenario", "timing", "year"], as_index=False)[MEASURES].sum()
    for col in ("net_deaths_averted", "fixed_population_difference"):
        annual[col + "_pct"] = 100 * annual[col] / annual.base_deaths
    np.testing.assert_array_equal(annual.query("year == 2025").net_deaths_averted, 0)
    shares = detail.pivot_table(index=["timing", *GROUPS], columns="scenario",
                                values="fixed_population_difference")
    np.testing.assert_allclose(shares.P15, 0.15 * shares.R1, atol=1e-7)
    if (detail.net_deaths_averted > detail.fixed_population_difference + 1e-8).any():
        raise ValueError("Net deaths exceed the fixed-population result")
    for frame, name in [(detail, "mortality_age_sex_year"), (annual, "mortality_annual")]:
        frame.to_csv(DATA / (name + ".csv"), index=False, float_format="%.8f")
    print(annual.pivot(index="year", columns=["scenario","timing"],
                       values="net_deaths_averted").round(1).to_string())
    print(annual.groupby(["scenario", "timing"]).net_deaths_averted.sum().round(1).to_string())
    print(annual.query("year == 2030 and timing == 'immediate'").to_string(index=False))


if __name__ == "__main__":
    main()
