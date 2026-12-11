"""Verify fifth-step GDP outputs and allocate the same mortality-channel GDP gain by factor."""
import hashlib
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from rebuild_labour import KEY, ROOT, compute

HERE = Path(__file__).resolve().parent
OUT = HERE / "data"
GDP = ROOT / "step4_gdp/data"
sys.path.insert(0, str(GDP.parent))
from verify import blocks, separate_solver

GROUP = ["macro_variant", *KEY]


def check_upstream():
    for line in (HERE / "upstream.sha256").read_text().splitlines():
        digest, path = line.split(maxsplit=1)
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen input changed: {path}")


def discrepancy(left, right, limit):
    a, b = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if a.shape != b.shape:
        raise ValueError((a.shape, b.shape))
    np.testing.assert_allclose(a, b, atol=limit, rtol=0)
    return float(np.abs(a-b).max())


def audit_outputs(annual, summary, baseline, rebuilt):
    if annual.duplicated(GROUP + ["year"]).any() or summary.duplicated(GROUP).any():
        raise ValueError("Duplicate path or path/year")
    frozen = pd.read_csv(ROOT / "step3_round3/data/annual_labour_supply.csv").set_index(KEY + ["year"]).sort_index()
    pd.testing.assert_index_equal(frozen.index, rebuilt.index)
    checks = {"employment_rebuild_max_py":discrepancy(rebuilt, frozen.extra_employed_py, 1e-4)}
    all_paths = annual.merge(rebuilt.reset_index(), on=KEY+["year"], validate="many_to_one").sort_values(GROUP+["year"])
    assert len(all_paths) == len(annual) == 1044
    macro_variants = {"central", "fixed_investment", "real_investment_share", "pwt_labour_share",
                      "armington_1", "armington_3", "sigma_0.5", "sigma_2",
                      "export_elasticity_0.75", "export_elasticity_2"}
    assert set(all_paths.macro_variant) == macro_variants
    full_grid = set(rebuilt.index)
    sensitivity_grid = {k for k in full_grid if k[0] == "reference" and k[1] != "within_year_linear"}
    for variant, group in all_paths.groupby("macro_variant"):
        domain = set(group.set_index(KEY + ["year"]).index)
        assert domain == (full_grid if variant == "central" else sensitivity_grid)

    calculated = []
    max_baseline = max_gain = max_rate = max_capital = 0.
    finance = baseline.loc[2025, "real_gdp_100m"]
    for keys, group in all_paths.groupby(GROUP, sort=True):
        x = group.set_index("year").sort_index()
        pd.testing.assert_index_equal(x.index, baseline.index)
        ref = baseline.real_gdp_100m.to_numpy()
        max_baseline = max(max_baseline, discrepancy(x.baseline_real_gdp_100m, ref, 1e-6))
        gain = x.real_gdp_100m.to_numpy() - ref
        max_gain = max(max_gain, discrepancy(x.gain_100m, gain, 1e-6))
        max_rate = max(max_rate, discrepancy(x.gain_pct, 100 * gain / ref, 1e-9))
        next_k = (x.opening_stock_100m * (1-baseline.depreciation_rate) + x.real_fixed_investment_100m).iloc[:-1]
        max_capital = max(max_capital, discrepancy(x.opening_stock_100m.iloc[1:], next_k, 1e-6))
        assert abs(x.iloc[0].real_gdp_100m - finance) < 1e-6
        discrepancy(x.extra_employed_py, x.rebuilt_py, 1e-4)
        pv3 = sum(v / 1.03**(year-2025) for year, v in zip(x.index,gain, strict=True))
        calculated.append([*keys, x.rebuilt_py.sum(), sum(gain), pv3, gain[-1], gain[-1] * 100 / ref[-1]])
    regenerated = pd.DataFrame(calculated, columns=GROUP+[
        "cumulative_employed_py", "cumulative_gain_100m", "pv3_gain_100m", "gain_2030_100m", "gain_2030_pct"]).set_index(GROUP).sort_index()
    original = summary.set_index(GROUP).sort_index()
    pd.testing.assert_index_equal(regenerated.index, original.index)
    assert len(regenerated) == 174
    for col in original:
        tol = 1e-4 if col.endswith("_py") else 1e-6
        checks["summary_max_diff_"+col] = discrepancy(regenerated[col], original[col], tol)
    checks.update(annual_rows=len(annual), six_year_paths=len(summary), central_employment_rows=len(rebuilt),
                  zero_gain_max_100m=float(annual.query("year==2025 or scenario=='B0'").gain_100m.abs().max()),
                  baseline_max_diff_100m=max_baseline, annual_gain_max_diff_100m=max_gain, pct_max_diff=max_rate,
                  stock_recursion_max_diff_100m=max_capital,
                  production_expenditure_max_diff_100m=float(annual.production_minus_expenditure_100m.abs().max()))
    assert checks["zero_gain_max_100m"] < 1e-6 and checks["production_expenditure_max_diff_100m"] < 1e-6
    return checks


def central_recalculation(annual, baseline, rebuilt, checks):
    accounts = blocks()
    @lru_cache(maxsize=2048)
    def solve(labour_ratio, capital_ratio):
        return separate_solver(accounts, labour_ratio, capital_ratio)
    zero, invest0 = solve(1., 1.)
    assert abs(zero-1) < 1e-12 and abs(invest0-1) < 1e-12
    work = annual.query("macro_variant=='central'").merge(rebuilt.reset_index(), on=KEY+["year"], validate="one_to_one")
    assert len(work) == 396
    results = []
    independent = []
    for keys, group in work.groupby(KEY):
        # Recursively accumulate extra capital only, avoiding subtraction of two large stocks.
        extra_stock = 0.
        decompose = keys[0]=="reference" and keys[1] in ["immediate", "five_year_buildup"] and keys[2]=="census_2020" and keys[3]!="B0"
        for row in group.sort_values("year").itertuples():
            base = baseline.loc[row.year]
            labour = 1 + row.rebuilt_py / base.employed_py
            capital = 1 + extra_stock / base.opening_stock_100m
            ratio, investment = solve(labour, capital)
            total = (ratio - zero) * base.real_gdp_100m
            extra_inv = (investment - invest0) * base.fixed_investment_100m
            independent.append([*keys, row.year, total, row.gain_100m, extra_stock-row.extra_opening_stock_100m,
                                extra_inv-row.extra_fixed_investment_100m])
            if decompose:
                labour_only = (solve(labour, 1.)[0] - zero) * base.real_gdp_100m
                capital_only = (solve(1., capital)[0] - zero) * base.real_gdp_100m
                interaction = total - labour_only - capital_only
                labour_contribution = labour_only + interaction/2
                capital_contribution = capital_only + interaction/2
                assert abs(labour_contribution + capital_contribution-total) < 1e-9
                results.append([keys[3], keys[1], row.year, row.rebuilt_py, labour_only, capital_only, interaction,
                                labour_contribution, capital_contribution, total])
            extra_stock = (1-base.depreciation_rate)*extra_stock + extra_inv
    audit = pd.DataFrame(independent, columns=KEY+["year","rebuilt_gain_100m","original_gain_100m",
                                                  "opening_stock_difference_100m","investment_difference_100m"])
    checks["independent_central_max_diff_100m"] = discrepancy(audit.rebuilt_gain_100m, audit.original_gain_100m, 1e-6)
    for col in ["opening_stock_difference_100m","investment_difference_100m"]:
        checks["max_abs_"+col] = discrepancy(audit[col], np.zeros(len(audit)), 1e-6)
    audit.to_csv(OUT/"reconciled_annual.csv", index=False, float_format="%.12g")
    parts = pd.DataFrame(results, columns=["scenario","timing","year","extra_employed_py","labour_only_100m",
                                          "capital_only_100m","interaction_100m","labour_contribution_100m",
                                          "capital_contribution_100m","total_gain_100m"])
    assert len(parts)==24
    assert parts.query("year<=2026").capital_contribution_100m.abs().max() < 1e-6
    assert parts.query("year>2026").capital_contribution_100m.min() > 0
    parts.to_csv(OUT/"annual_decomposition.csv",index=False,float_format="%.12g")
    summed = parts.groupby(["scenario","timing"])[["extra_employed_py","labour_contribution_100m",
                                                   "capital_contribution_100m","total_gain_100m"]].sum()
    summed["capital_share_pct"] = 100*summed.capital_contribution_100m/summed.total_gain_100m
    summed.to_csv(OUT/"cumulative_decomposition.csv",float_format="%.12g")
    return summed


if __name__ == "__main__":
    check_upstream()
    OUT.mkdir(exist_ok=True)
    annual = pd.read_csv(GDP/"gdp_annual.csv")
    baseline = pd.read_csv(GDP/"baseline.csv").set_index("year")
    summary = pd.read_csv(GDP/"gdp_summary.csv")
    rebuilt = compute()
    validation = audit_outputs(annual, summary, baseline, rebuilt)
    summed = central_recalculation(annual, baseline, rebuilt, validation)
    (OUT/"validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2)+"\n")
    print(summed.to_string())
    print(json.dumps(validation, indent=2))
