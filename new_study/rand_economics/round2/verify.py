"""Verify the published round-two inputs. Run from any directory with pandas and numpy."""
from pathlib import Path
import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
checks = []


def read(name):
    return pd.read_csv(DATA / (name + ".csv"))


def check(name, residuals, tolerance, unit="亿元"):
    values = np.asarray(residuals, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{name}: non-finite residual")
    maximum = float(np.max(np.abs(values)))
    if maximum > tolerance + 1e-8:
        raise ValueError(f"{name}: {maximum} exceeds {tolerance}")
    checks.append((name, values.size, maximum, tolerance, unit))


sectors = read("sectors").sector.tolist()
io = read("io_3_21").set_index("row")
final = read("io_3_22").set_index("row")
split = read("io_3_23").set_index(["block", "row"])
funds = read("fof_3_15").set_index("row")
assert len(set(sectors)) == 20
assert io.shape == (27, 21) and final.shape == (21, 12) and split.shape == (48, 28)
assert funds.shape == (31, 14)
z = io.loc[sectors, sectors]
check("中间使用行合计", z.sum(axis=1) - io.loc[sectors, "sum"], 1.05)
check("中间投入列合计", z.sum(axis=0) - io.loc["intermediate_inputs", sectors], 1.05)
va_accounts = ["labour", "net_production_taxes", "depreciation", "operating_surplus"]
check("增加值构成", io.loc[va_accounts].sum() - io.loc["value_added"], 0.25)
check("总投入", io.loc["value_added"] + io.loc["intermediate_inputs"] - io.loc["gross_input"], 0.15)
check("两表同部门产出", io.loc["gross_input", sectors].to_numpy() - final.loc[sectors, "gross_output"].to_numpy(), 0.01)
check("各部门供给与使用", io.loc[sectors, "sum"] + final.loc[sectors, "final_use"] - final.loc[sectors, "imports"].fillna(0) - final.loc[sectors, "gross_output"], 0.20)
for components, total in [
    (["rural_hh", "urban_hh"], "hh"), (["hh", "government"], "consumption"),
    (["fixed_capital", "inventories"], "capital"), (["consumption", "capital", "exports"], "final_use")
]:
    check("最终使用构成 " + total, final[components].sum(axis=1) - final[total].fillna(0), 0.20)
check("最终使用表列合计", final.loc[sectors].sum() - final.loc["total"], 1.05)
home = split.loc["domestic"].fillna(0)
imports = split.loc["import"].fillna(0)
check("国产加进口与竞争型中间使用逐格比对", home.loc[sectors, sectors] + imports.loc[sectors, sectors] - z, 0.15)
for origin, frame in [("国内", home), ("进口", imports)]:
    check(origin + "中间使用行合计", frame.loc[sectors, sectors].sum(axis=1) - frame.loc[sectors, "intermediate"], 1.05)
    check(origin + "表列合计", frame.loc[sectors].sum() - frame.loc["subtotal"], 1.05)
    check(origin + "最终使用合计", frame[["consumption", "fixed_capital", "inventories", "exports"]].sum(axis=1) - frame.final_use, 0.25)
check("国产品供用", home.domestic_output - home.intermediate - home.final_use, 0.15)
check("进口品供用", imports.imports - imports.intermediate - imports.final_use, 0.15)
for account in ["consumption", "fixed_capital", "inventories", "exports", "final_use"]:
    check("最终使用国产与进口 " + account, (home[account] + imports[account]).iloc[:20].to_numpy() - final.loc[sectors, account].fillna(0).to_numpy(), 0.15)
check("两种投入产出表增加值", split.loc["value_or_total", sectors].to_numpy() - io.loc[va_accounts + ["value_added", "gross_input"], sectors].to_numpy(), 0.01)
for flow in ("use", "resource"):
    # Blank source cells stay blank in CSV. The identity treats them as zero contributions.
    component_cols = [f"{s}_{flow}" for s in ["nonfinancial_corporations", "financial_corporations", "government", "households"]]
    domestic = funds[f"domestic_{flow}"]
    report = domestic.notna()
    check("国内机构合计 " + flow, funds.loc[report, component_cols].sum(axis=1) - domestic[report], 0.25)
    tot = funds[f"total_{flow}"]
    report = tot.notna()
    derived = funds[[f"domestic_{flow}", f"rest_of_world_{flow}"]].sum(axis=1)
    check("国内国外加总 " + flow, derived[report] - tot[report], 0.15)
check("劳动报酬跨表核对", io.at["labour", "sum"] - funds.at["劳动者报酬", "domestic_use"], 0.01)

m = read("mortality_wpp")
assert len(m) == 204 and not m.duplicated(["age_group", "sex", "year"]).any()
assert (m.groupby(["year", "sex"]).size() == 17).all()
assert ((m.mx > 0) & m.qx_interval.between(0, 1)).all()
check("死亡率年概率换算", -np.expm1(-m.mx) - m.annual_probability_constant_mx, 1e-9, "概率")
e = read("employment_census2020")
assert len(e) == 22 and e.in_main_age_range.sum() == 18
check("普查就业人口比分母", e.sample_employed / e.sample_population - e.census_ratio, 1e-9, "比例")
sc = pd.read_csv(DATA.parents[1] / "round1" / "data" / "scenario_cells.csv")
working = sc.merge(e[e.in_main_age_range], on=["age_group", "sex"], validate="many_to_one")
assert len(working) == 3 * 6 * 9 * 2
annual = read("employment_exposure_check").set_index(["scenario", "year"])
for col in ["round1_ratio", "census_ratio"]:
    rep = (working.extra_active_vs_B0 * working[col]).groupby([working.scenario, working.year]).sum()
    check(col + "年度达标就业人数", rep - annual[col + "_active_employed"], 0.1, "人")
qc = pd.DataFrame(checks, columns=["check", "comparisons", "max_abs_residual", "rounding_tolerance", "unit"])
if __name__ == "__main__":
    import sys
    if "--write" in sys.argv:
        qc.to_csv(DATA / "checks.csv", index=False, float_format="%.10g")
    print(qc.to_string(index=False))
