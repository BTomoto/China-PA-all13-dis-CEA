"""Verify the saved SAM against independent national controls, without calling the builder."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE/"data"


def verify():
    sam = pd.read_csv(DATA/"sam_2023.csv",index_col=0)
    if sam.shape != (80,80) or list(sam.index) != list(sam.columns) or sam.index.has_duplicates:
        raise ValueError("Account labels or matrix shape differ")
    assert np.isfinite(sam.to_numpy()).all()
    sectors = pd.read_csv(ROOT/"round2/data/sectors.csv").sector.tolist()
    domestic = ["domestic_"+s for s in sectors]
    imports = ["import_"+s for s in sectors]
    goods = domestic+imports
    foreign = "rest_of_world"
    gdp = pd.read_csv(ROOT/"round3/data/nbs_2023_controls.csv")
    official = pd.read_csv(ROOT/"round3/data/national_account_bridge.csv").set_index("项目").control_amount
    actual = pd.read_csv(ROOT/"round2/data/fof_3_15.csv").set_index("row").fillna(0)
    observed = gdp.query("yearbook_table_suffix == 1 and item == 'gdp'").value.item()
    checks = []
    def check(name, measured, target, tol=2e-6, unit="100m_CNY"):
        diff = float(measured-target)
        if abs(diff)>tol:
            raise ValueError(f"{name}: residual {diff:.12g}, tolerance {tol}")
        checks.append((name,unit,measured,target,diff,tol))

    gross = sum(sam.at[s,"domestic_"+s] for s in sectors)
    intermediate = sam.loc[goods,sectors].to_numpy().sum()
    labour, taxes, gos = sam.loc[["labour","tax","gross_surplus"],sectors].sum(axis=1)
    hh, govt, fixed, inventories, exports = sam.loc[goods,["households","government","fixed_capital","inventories",foreign]].sum()
    imported = sam.loc[foreign,imports].sum()
    check("GDP_production",gross-intermediate,observed)
    check("GDP_income",labour+taxes+gos,observed)
    check("GDP_expenditure",hh+govt+fixed+inventories+exports-imported,observed)
    for name, value, k in [("labour",labour,"劳动者报酬"),("tax",taxes,"生产税净额"),
                           ("household_spending",hh,"居民最终消费支出"),("government_spending",govt,"政府最终消费支出"),
                           ("gross_formation",fixed+inventories,"资本形成"),("fixed_formation",fixed,"固定资本形成"),
                           ("exports",exports,"出口"),("imports",imported,"进口")]:
        check(name,value,official[k])
    check("inventory_published_subtotal_rounding",inventories,official["存货变动"],0.10001)
    check("max_abs_account_difference",abs(sam.sum(axis=1)-sam.sum(axis=0)).max(),0)
    check("residents_and_domestic_compensation_difference",sam.at["households","labour"]-labour,
          actual.at["劳动者报酬","rest_of_world_use"]-actual.at["劳动者报酬","rest_of_world_resource"])
    # Derive lending directly from the financial clearing account, independent
    # of the builder's order of computing institutional savings.
    locals_ = ["households","government","financial_corporations","nonfinancial_corporations"]
    for s in locals_+[foreign]:
        account = "ka_"+s
        net_lending = sam.at["financial_balance",account]-sam.at[account,"financial_balance"]
        net_saving = sam.at[account,s]
        diff = official["资金流量表净出口转贸易口径"] + actual.at["净出口","rest_of_world_resource"]
        check("net_lending_"+s,net_lending,actual.at["净金融投资",s+"_use"]-(diff if s==foreign else 0),.25)
        check("saving_"+s,net_saving,actual.at["总储蓄",s+"_resource"]-(diff if s==foreign else 0),.25)
    # Verify preservation of originally zero and signed cells using the source
    # split table and the independently saved final SAM.
    raw = pd.read_csv(ROOT/"round2/data/io_3_23.csv").set_index(["block","row"]).fillna(0)
    for block, labels in [("domestic",domestic),("import",imports)]:
        inp = raw.loc[block].loc[sectors]
        raw_sign = np.sign(inp[sectors+["fixed_capital","inventories","exports"]].to_numpy())
        fit_sign = np.sign(sam.loc[labels,sectors+["fixed_capital","inventories",foreign]].to_numpy())
        assert np.array_equal(raw_sign,fit_sign)
        assert np.array_equal(np.sign(inp.consumption),np.sign(sam.loc[labels,["households","government"]].sum(axis=1)))
    sec_tax = pd.read_csv(ROOT/"round2/data/io_3_21.csv").set_index("row").loc["net_production_taxes",sectors]
    assert np.array_equal(np.sign(sec_tax),np.sign(sam.loc["tax",sectors]))
    newer = pd.read_csv(DATA/"official_industry_2025.csv")
    total = newer.loc[newer.item=="gdp","annual_current_100m_cny"].item()
    from_bulletin = pd.read_csv(ROOT/"round3/data/gdp_price_year_anchors.csv").set_index("范围").current_2025
    check("2025_bulletin_total",total,from_bulletin["全国"])
    check("2025_three_sectors",newer.query("group_role=='three_sectors'").annual_current_100m_cny.sum(),total)
    check("2025_industries_rounding",newer.query("group_role=='industry'").annual_current_100m_cny.sum(),total,1.)
    report = pd.DataFrame(checks,columns=["check","unit","calculated","reference","difference","tolerance"])
    report.to_csv(DATA/"national_checks.csv",index=False,float_format="%.10f")
    print(report.iloc[:3].to_string(index=False))
    print(f"{len(report)} aggregate checks passed. Signs and zero support independently matched.")


if __name__ == "__main__":
    verify()
