"""Apply annual mortality-only labour shocks and update next year's installed capital."""
from pathlib import Path

import numpy as np
import pandas as pd

from equilibrium import DATA, Economy

ROOT = DATA.parent.parent
KEY = ["spec","timing","employment_weight","scenario"]


def simulate(model, baseline, increments):
    stock = float(baseline.iloc[0].opening_stock_100m)
    records = []
    for row,extra in zip(baseline.itertuples(),increments, strict=True):
        shock = extra/row.employed_py
        eq = model.solve(1+shock,stock/row.opening_stock_100m)
        real = row.real_gdp_100m*eq["real_ratio"]
        invest = row.fixed_investment_100m*eq["investment_ratio"]
        records.append([row.year,extra,stock,real,invest,eq["residual"],
                        (eq["real_ratio"]-eq["expenditure_ratio"])*row.real_gdp_100m])
        stock = stock*(1-row.depreciation_rate)+invest
    return pd.DataFrame(records,columns=["year","extra_employed_py","opening_stock_100m",
                       "real_gdp_100m","real_fixed_investment_100m","max_equation_residual",
                       "production_minus_expenditure_100m"])


def run():
    baseline = pd.read_csv(DATA/"baseline.csv")
    shocks = pd.read_csv(ROOT/"step3_round3/data/annual_labour_supply.csv")
    pwt = pd.read_csv(DATA/"macro_sources.csv").query("item=='labsh'").value.item()
    variants = {
        "central":Economy(), "fixed_investment":Economy(investment_rule="fixed_volume"),
        "real_investment_share":Economy(investment_rule="real_share"),
        "armington_1":Economy(armington=1.), "armington_3":Economy(armington=3.),
        "sigma_0.5":Economy(sigma=.5),"sigma_2":Economy(sigma=2.),
        "export_elasticity_0.75":Economy(export_elasticity=.75),
        "export_elasticity_2":Economy(export_elasticity=2.),
        "pwt_labour_share":Economy(labour_share=pwt),
    }
    results = []
    for variant,model in variants.items():
        b0 = simulate(model,baseline,np.zeros(len(baseline)))
        paths = shocks if variant=="central" else shocks.query("spec=='reference' and timing!='within_year_linear'")
        for keys,g in paths.groupby(KEY):
            g=g.sort_values("year")
            np.testing.assert_array_equal(g.year,baseline.year)
            out=simulate(model,baseline,g.extra_employed_py.to_numpy())
            out["baseline_real_gdp_100m"]=b0.real_gdp_100m
            out["gain_100m"]=out.real_gdp_100m-b0.real_gdp_100m
            out["gain_pct"]=100*out.gain_100m/b0.real_gdp_100m
            out["extra_opening_stock_100m"]=out.opening_stock_100m-b0.opening_stock_100m
            out["extra_fixed_investment_100m"]=out.real_fixed_investment_100m-b0.real_fixed_investment_100m
            out["macro_variant"]=variant
            for k,v in zip(KEY,keys):
                out[k]=v
            results.append(out)
    x=pd.concat(results,ignore_index=True)
    assert x.max_equation_residual.max()<2e-12 and x.production_minus_expenditure_100m.abs().max()<1e-5
    assert x.query("year==2025 or scenario=='B0'").gain_100m.abs().max()<1e-7
    fields=["macro_variant",*KEY]
    x=x[fields+[c for c in x.columns if c not in fields]].copy()
    x.to_csv(DATA/"gdp_annual.csv",index=False,float_format="%.15g")
    x["pv3"]=x.gain_100m/(1.03**(x.year-2025))
    sums=x.groupby(fields).agg(cumulative_employed_py=("extra_employed_py","sum"),
                               cumulative_gain_100m=("gain_100m","sum"),
                               pv3_gain_100m=("pv3","sum"))
    sums=sums.join(x.query("year==2030").set_index(fields)[["gain_100m","gain_pct"]].rename(
        columns={"gain_100m":"gain_2030_100m","gain_pct":"gain_2030_pct"}))
    sums.to_csv(DATA/"gdp_summary.csv",float_format="%.15g")
    print(sums.query("macro_variant=='central' and spec=='reference' and scenario!='B0'").round(5).to_string())


if __name__=="__main__":
    run()
