"""Reconcile both economic endpoints under the same policy, calendar and price year."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "output"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "step4_gdp"))
from run import Economy, simulate

KEY = ["scenario", "year"]
YEARS = range(2025, 2031)
SCENARIOS = ["B0", "P15", "R1"]
GRID = pd.MultiIndex.from_product([SCENARIOS, YEARS], names=KEY)


def read(path):
    return pd.read_csv(ROOT / path, na_values=["NE"])


def checked(series, index):
    assert series.index.is_unique and set(series.index) == set(index)
    return series.reindex(index)


def equal(a, b, atol=1e-7):
    np.testing.assert_allclose(a, b, rtol=1e-10, atol=atol, equal_nan=True)


def audit():
    cells = read("round1/data/scenario_cells.csv")
    keys = KEY + ["age_group", "sex"]
    assert len(cells) == len(cells.drop_duplicates(keys)) == 612
    target = cells.scenario.map({"B0": 0, "P15": .15, "R1": 1}) * (cells.year - 2025) / 5
    equal(cells.policy_p, cells.p_inactive * (1 - target), 1e-10)
    base = cells[cells.scenario.eq("B0")].drop(columns="scenario")
    paired = cells.merge(base, on=["year","age_group","sex"], validate="many_to_one", suffixes=("", "_b0"))
    equal(paired.p_inactive, paired.p_inactive_b0)
    equal(paired.population, paired.population_b0)
    panel = pd.DataFrame(index=GRID)
    panel["relative_reduction_inactivity"] = cells.assign(target=target).groupby(KEY).target.first()
    panel["additional_active_people_20plus"] = cells.groupby(KEY).extra_active_vs_B0.sum()

    annual = read("step4_gdp/data/gdp_annual.csv")
    main = annual.query("macro_variant=='central' and spec=='reference' and employment_weight=='census_2020'")
    deaths = read("step2_round3/data/national_handoff.csv").query("spec=='reference'")
    labour = read("step3_round3/data/annual_labour_supply.csv").query("spec=='reference' and employment_weight=='census_2020'")
    decomposed = read("step5_gdp_audit/data/annual_decomposition.csv")
    records = []
    for timing in ["immediate", "five_year_buildup"]:
        source = main[main.timing.eq(timing)].set_index(KEY)
        gain = checked(source.gain_100m, GRID)
        equal(gain, (source.real_gdp_100m - source.baseline_real_gdp_100m).reindex(GRID))
        decomp = decomposed[decomposed.timing.eq(timing)].set_index(KEY)
        equal((decomp.labour_contribution_100m + decomp.capital_contribution_100m), gain.loc[decomp.index])
        loss = deaths[deaths.timing.eq(timing)].set_index(KEY)
        panel["avoided_deaths_20_64_" + timing] = checked(loss.net_deaths_averted, GRID)
        emp = checked(labour[labour.timing.eq(timing)].set_index(KEY).extra_employed_py, GRID)
        equal(emp, source.extra_employed_py.reindex(GRID))
        panel["added_employed_py_" + timing] = emp
        panel["real_GDP_100m_" + timing] = gain
        for scenario in SCENARIOS:
            src = read("step4_gdp/data/gdp_summary.csv").query(
                "macro_variant=='central' and spec=='reference' and employment_weight=='census_2020' and scenario==@scenario and timing==@timing").iloc[0]
            path = gain.loc[scenario]
            pv = sum(path / 1.03 ** (path.index - 2025))
            equal([path.sum(), pv], [src.cumulative_gain_100m, src.pv3_gain_100m])
            records.append([scenario, "GDP_" + timing, "20–64岁早死途径", path.sum(), pv, path.loc[2030]])

    clinical = read("step7_medical_close/output/results_13.csv")
    assert len(clinical) == clinical.disease.nunique() == 13
    a = read("step7_stroke_breast/output/annual.csv").rename(columns={"cost_year":"year"})
    b = read("step7_colon/output/annual.csv").query("variant=='coverage_80'").copy()
    b["disease"] = "colorectal_cancer"
    c = read("step7_medical_close/output/annual.csv").query("variant in ['coverage_10pct','one_index_admission_per_10_incident']")
    source = pd.concat([a[KEY + ["disease","amount_CNY2025","pv_2025"]],
        b.rename(columns={"savings_cny_2025":"amount_CNY2025","present_value_3pct_cny_2025":"pv_2025"}),
        c.rename(columns={"spending_year":"year","savings_cny2025":"amount_CNY2025","pv3_cny2025":"pv_2025"})])
    assert set(source.scenario) == set(SCENARIOS) and set(source.year) == set(YEARS)
    assert not source[["amount_CNY2025","pv_2025"]].isna().any().any()
    equal(source.pv_2025, source.amount_CNY2025 / 1.03 ** (source.year - 2025), atol=1e-4)
    for row in clinical.to_dict("records"):
        disease = row["disease"]
        name = "medical_100m_" + disease
        if pd.isna(row["P15_savings_cny2025"]):
            assert pd.isna(row["R1_savings_cny2025"]) and disease not in set(source.disease)
            panel[name] = np.nan
            for scenario in SCENARIOS:
                records.append([scenario,disease,row["本次报告的口径或暂缓原因"],np.nan,np.nan,np.nan])
            continue
        annual_cost = checked(source[source.disease.eq(disease)].groupby(KEY).amount_CNY2025.sum(), GRID)
        panel[name] = annual_cost / 1e8
        for scenario in SCENARIOS:
            path = annual_cost.loc[scenario]
            pv = sum(path / 1.03 ** (path.index - 2025))
            expected = [0, 0] if scenario == "B0" else [row[scenario+"_savings_cny2025"],row[scenario+"_pv3_cny2025"]]
            equal([path.sum(), pv], expected, atol=1e-4)
            records.append([scenario,disease,row["本次报告的口径或暂缓原因"],path.sum()/1e8,pv/1e8,path.loc[2030]/1e8])
    assert panel.isna().all().sum() == 6
    quantitative = panel.dropna(axis=1, how="all")
    assert quantitative.notna().all().all()
    equal(quantitative.loc["B0"].values, 0)
    equal(quantitative.xs(2025, level="year").values, 0)
    panel.to_csv(OUT/"annual_comparison.csv", na_rep="NE")
    pd.DataFrame(records, columns=["scenario","outcome","scope","six_years_100m","pv3_100m",
                 "year2030_100m"]).to_csv(OUT/"totals.csv",index=False,na_rep="NE")


def labour_sensitivity():
    base = read("step4_gdp/data/baseline.csv")
    shocks = read("step3_round3/data/annual_labour_supply.csv").query("spec=='reference' and employment_weight=='census_2020'")
    ref = read("step4_gdp/data/gdp_annual.csv").query("spec=='reference' and macro_variant=='central' and employment_weight=='census_2020'")
    economy = Economy()
    zero = simulate(economy, base, np.zeros(len(base)))
    equal(zero.real_gdp_100m, base.real_gdp_100m)
    rows = []
    for (timing, scenario), g in shocks.groupby(["timing","scenario"]):
        if timing == "within_year_linear" or scenario == "B0":
            continue
        g = g.sort_values("year")
        equal(g.year, base.year)
        for share in [0., .5, 1.]:
            result = simulate(economy, base, share * g.extra_employed_py.to_numpy())
            gain = result.real_gdp_100m - zero.real_gdp_100m
            assert result.max_equation_residual.max() < 2e-12 and result.production_minus_expenditure_100m.abs().max() < 1e-5
            equal(gain.iloc[0], 0)
            if share == 1:
                equal(gain, ref.query("timing==@timing and scenario==@scenario").sort_values("year").gain_100m)
            if share == 0:
                equal(gain, 0)
            rows.append([scenario,timing,share,result.extra_employed_py.sum(),gain.sum(),
                         sum(gain/1.03**(base.year-2025)),gain.iloc[-1]])
    pd.DataFrame(rows, columns=["scenario","timing","effective_labour_fraction","six_years_effective_labour_py",
                 "six_years_GDP_100m","pv3_GDP_100m","year2030_GDP_100m"]).to_csv(OUT/"labour_sensitivity.csv",index=False)


if __name__ == "__main__":
    audit()
    labour_sensitivity()
    print("18 matched policy-years, 13 disease decisions, 2 GDP timings and 12 labour/time combinations verified.")
