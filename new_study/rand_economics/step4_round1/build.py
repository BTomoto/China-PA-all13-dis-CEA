"""Build a balanced 2023 China social accounting matrix from the frozen national tables."""
import hashlib

import numpy as np
import pandas as pd

from production import DATA, FACTORS, HERE, ROOT, SECTORS, production, scale, table

DOM = ["nonfinancial_corporations","financial_corporations","government","households"]
ALL = DOM + ["rest_of_world"]
ROW = "rest_of_world"


def build():
    for line in (HERE/"upstream.sha256").read_text().splitlines():
        digest, path = line.split()
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen input differs: {path}")
    DATA.mkdir(exist_ok=True)
    use, fac, supply = production()
    funds = table("fof_3_15.csv").fillna(0)
    accounts = [*SECTORS, *use.index, *FACTORS, *ALL, "property", "current_transfers", "capital_transfers",
                "nonproduced_assets","financial_balance","fixed_capital","inventories", *["ka_"+s for s in ALL]]
    sam = pd.DataFrame(0.,index=accounts,columns=accounts)
    for s in SECTORS:
        sam.at[s,"domestic_"+s] = supply["domestic_"+s]
        sam.at[ROW,"import_"+s] = supply["import_"+s]
    sam.loc[use.index,SECTORS+["households","government","fixed_capital","inventories"]] = use.drop(columns="exports").to_numpy()
    sam.loc[use.index,ROW] = use.exports
    sam.loc[FACTORS,SECTORS] = fac
    sam.at["government","tax"] = fac.loc["tax"].sum()
    wages = funds.loc["劳动者报酬"]
    sam.at["labour",ROW] = wages.rest_of_world_use
    sam.at[ROW,"labour"] = wages.rest_of_world_resource
    sam.at["households","labour"] = wages.households_resource

    def vec(row, side):
        return pd.Series({s: funds.at[row,s+"_"+side] for s in DOM})
    surplus = vec("增加值","resource") - vec("劳动者报酬","use") - vec("生产税净额","use")
    sam.loc[DOM,"gross_surplus"] = scale(surplus, fac.loc["gross_surplus"].sum())

    # Gross receipts and payments are known by institution; the FOF does not
    # identify every counterparty. Clearing accounts preserve these margins.
    for name, source in [("property","财产收入"),("current_transfers","经常转移"),("capital_transfers","资本转移")]:
        prefix = "ka_" if name == "capital_transfers" else ""
        for side in ["use","resource"]:
            foreign = funds.at[source, ROW+"_"+side]
            dom = scale(vec(source,side), funds.at[source,"total_"+side] - foreign)
            amounts = {**dom.to_dict(), ROW:foreign}
            for s, value in amounts.items():
                if side == "use":
                    sam.at[name,prefix+s] = value
                else:
                    sam.at[prefix+s,name] = value

    # Positive nonproduced asset purchases pay the clearing account; negative
    # purchases receive proceeds. The separate accounts retain all FOF signs.
    def settle(account, payer, net_payment):
        if net_payment >= 0:
            sam.at[account,payer] += net_payment
        else:
            sam.at[payer,account] -= net_payment

    for acc, key in [("fixed_capital","固定资本形成总额"),("inventories","存货变动")]:
        amounts = scale(vec(key,"use"),use[acc].sum())
        for s, v in amounts.items():
            sam.at[acc,"ka_"+s] = v
    audit = []
    for s in ALL:
        savings = sam.loc[s].sum() - sam[s].sum()
        sam.at["ka_"+s,s] = savings
        settle("nonproduced_assets","ka_"+s,funds.at["其他非金融资产获得减处置",s+"_use"])
        lending = sam.loc["ka_"+s].sum() - sam["ka_"+s].sum()
        settle("financial_balance","ka_"+s,lending)
        consumption = sam.loc[use.index,s].sum() if s in DOM else np.nan
        audit.append((s,consumption,savings,funds.at["总储蓄",s+"_resource"],lending,
                      funds.at["净金融投资",s+"_use"]))
    inst = pd.DataFrame(audit,columns=["institution","consumption_expenditure","saving_sam","saving_fof",
                                       "net_lending_sam","net_lending_fof"])
    inst["saving_difference"] = inst.saving_sam-inst.saving_fof
    inst["net_lending_difference"] = inst.net_lending_sam-inst.net_lending_fof
    inst.to_csv(DATA/"institution_checks.csv",index=False,float_format="%.10f")

    balance = pd.DataFrame({"receipts":sam.sum(axis=1),"payments":sam.sum(axis=0)})
    balance["difference"] = balance.receipts-balance.payments
    assert np.isfinite(sam.to_numpy()).all() and balance.difference.abs().max() < 1e-6
    balance.to_csv(DATA/"account_balances.csv",index_label="account",float_format="%.10f")
    sam.to_csv(DATA/"sam_2023.csv",index_label="receiving_account",float_format="%.15g")
    print(f"{len(sam)} accounts, maximum difference {balance.difference.abs().max():.3g} CNY 100m")
    print(inst.round(3).to_string(index=False))


if __name__ == "__main__":
    build()
