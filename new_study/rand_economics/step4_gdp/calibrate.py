"""Estimate the 2025 benchmark in 100m CNY and derive the physical factor baselines."""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
PREV = ROOT / "step4_round1/data"
sys.path.insert(0, str(PREV.parent))
from production import gras, scale, SECTORS

FINAL = ["households", "government", "fixed_capital", "inventories", "exports"]
ROW = "rest_of_world"
DOM = ["nonfinancial_corporations", "financial_corporations", "government", "households"]


def sources():
    return pd.read_csv(DATA/"macro_sources.csv").set_index(["item","year"]).value


def benchmark():
    src = sources()
    s23 = pd.read_csv(PREV/"sam_2023.csv",index_col=0)
    use23 = pd.read_csv(PREV/"use_by_origin.csv",index_col=0)
    fac23 = pd.read_csv(PREV/"value_added.csv",index_col=0)
    n25 = pd.read_csv(PREV/"official_industry_2025.csv").set_index("item").annual_current_100m_cny
    n23 = pd.read_csv(ROOT/"round3/data/nbs_2023_controls.csv")
    n23 = n23[n23.yearbook_table_suffix==6].set_index("item").value
    other = ["research","environment","resident_services","education","health","culture","public_admin"]
    n23["other"] = n23[other].sum()
    n23["residual_industry"] = n23.mining + n23.utilities
    n25["residual_industry"] = n25.industry - n25.manufacturing
    groups = ["agriculture","residual_industry"] + ["manufacturing"]*8 + [
        "residual_industry","construction","trade","transport","hotel","information",
        "finance","real_estate","business","other"]
    growth = pd.Series([n25[k]/n23[k] for k in groups],index=SECTORS)
    factor = growth * n25.gdp / (fac23.sum()*growth).sum()
    fac = fac23.mul(factor,axis=1)
    gross0 = s23.loc[SECTORS].sum(axis=1)
    gross = gross0*factor
    exports = src["NE.EXP.GNFS.CN",2025]/1e8
    imports = src["NE.IMP.GNFS.CN",2025]/1e8
    formation = n25.gdp*src["gross_formation_pct_gdp",2025]/100
    consumption = n25.gdp - formation - exports + imports
    col23 = use23.sum()
    final_totals = [*scale(col23[["households","government"]],consumption),
                    *scale(col23[["fixed_capital","inventories"]],formation),exports]
    imported = s23.loc[ROW,["import_"+s for s in SECTORS]].to_numpy()
    row_targets = np.r_[gross,scale(imported,imports)]
    col_targets = np.r_[gross-fac.sum(),final_totals]
    values,_ = gras(use23.to_numpy(),row_targets,col_targets)
    use = pd.DataFrame(values,index=use23.index,columns=use23.columns)
    np.testing.assert_array_equal(np.sign(values),np.sign(use23))
    for frame,file in [(fac,"value_added_2025.csv"),(use,"use_2025.csv")]:
        frame.to_csv(DATA/file,index_label="account",float_format="%.15g")
    bridge = pd.DataFrame({"industry_growth_proxy":groups,"nominal_growth_25_over_23":growth,
                           "normalised_factor":factor,"estimated_value_added_2025":fac.sum()})
    bridge.to_csv(DATA/"industry_bridge.csv",index_label="sector",float_format="%.15g")

    # Carry over unobserved distribution/transfer flows at the aggregate nominal
    # growth rate. Recompute institutional saving and borrowing after inserting
    # the new production, trade and final-demand blocks.
    sam = s23*(n25.gdp/fac23.to_numpy().sum())
    sam.loc[use.index,SECTORS+FINAL[:-1]] = use[SECTORS+FINAL[:-1]]
    sam.loc[use.index,ROW] = use.exports
    for j,s in enumerate(SECTORS):
        sam.at[s,"domestic_"+s] = gross[s]
        sam.at[ROW,"import_"+s] = row_targets[20+j]
    sam.loc[fac.index,SECTORS] = fac
    sam.at["government","tax"] = fac.loc["tax"].sum()
    sam.loc[DOM,"gross_surplus"] = scale(sam.loc[DOM,"gross_surplus"],fac.loc["gross_surplus"].sum())
    sam.at["households","labour"] = fac.loc["labour"].sum()+sam.at["labour",ROW]-sam.at[ROW,"labour"]
    for c in ("fixed_capital","inventories"):
        kcols = ["ka_"+s for s in DOM]
        sam.loc[c,kcols] = scale(sam.loc[c,kcols],use[c].sum())
    sam.loc["financial_balance",:] = 0.
    sam.loc[:,"financial_balance"] = 0.
    for s in DOM+[ROW]:
        ka = "ka_"+s
        sam.at[ka,s] = 0.
        sam.at[ka,s] = sam.loc[s].sum()-sam[s].sum()
        lending = sam.loc[ka].sum()-sam[ka].sum()
        if lending>=0:
            sam.at["financial_balance",ka]=lending
        else:
            sam.at[ka,"financial_balance"]=-lending
    np.testing.assert_allclose(sam.sum(axis=0),sam.sum(axis=1),rtol=0,atol=1e-6)
    sam.to_csv(DATA/"sam_2025.csv",index_label="receiving_account",float_format="%.15g")

    wpp = pd.read_csv(ROOT/"step3_round3/data/national_baseline.csv").set_index("year").national_baseline_employed_py
    delta = src["delta",2023]
    stock_inv = sum(src["Nc_"+k,2023] for k in ("Struc","Mach","TraEq","Other"))/sum(
        src["Ic_"+k,2023] for k in ("Struc","Mach","TraEq","Other"))
    stock = stock_inv * use.fixed_capital.sum()
    gdp = float(n25.gdp)
    path = []
    for year in range(2025,2031):
        growth_pct = 0 if year==2025 else src["real_GDP_growth",year]
        gdp *= 1+growth_pct/100
        investment = use.fixed_capital.sum()*gdp/n25.gdp
        path.append([year,gdp,wpp[year],stock,investment,delta])
        stock = (1-delta)*stock+investment
    pd.DataFrame(path,columns=["year","real_gdp_100m","employed_py","opening_stock_100m",
                                "fixed_investment_100m","depreciation_rate"]).to_csv(
        DATA/"baseline.csv",index=False,float_format="%.15g")


if __name__=="__main__":
    for line in (HERE/"upstream.sha256").read_text().splitlines():
        digest,path=line.split()
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest:
            raise ValueError(f"Upstream file changed: {path}")
    benchmark()
