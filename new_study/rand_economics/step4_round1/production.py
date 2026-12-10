"""Join national controls to the 2023 split-origin supply and use tables (CNY 100m)."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT / "round2/data"
DATA = HERE / "data"
SECTORS = pd.read_csv(RAW / "sectors.csv").sector.tolist()
FINAL = ["households", "government", "fixed_capital", "inventories", "exports"]
FACTORS = ["labour", "tax", "gross_surplus"]


def table(file):
    return pd.read_csv(RAW / file).set_index("row")


def scale(series, control):
    return series * (control / series.sum())


def gras(seed, rows, cols):
    """Signed GRAS on the active support. Inactive margins must be zero."""
    r = np.asarray(rows)
    c = np.asarray(cols)
    assert abs(r.sum()-c.sum()) < 1e-7
    active = (seed != 0).any(axis=1)
    assert np.max(np.abs(r[~active]), initial=0) < 1e-8
    z = seed[active]
    pos, neg = z.clip(min=0), (-z).clip(min=0)
    # All active rows and columns in these data contain a positive entry.
    assert (pos.sum(axis=0) > 0).all() and (pos.sum(axis=1) > 0).all()
    def multiplier(p, n, margin):
        return (margin + np.sqrt(margin**2 + 4*p*n)) / (2*p)
    v = np.ones(len(c))
    for iteration in range(1, 10001):
        u = multiplier(pos @ v, neg @ (1/v), r[active])
        v = multiplier(u @ pos, (1/u) @ neg, c)
        product = np.outer(u, v)
        x = pos * product - neg / product
        if max(abs(x.sum(axis=0)-c).max(), abs(x.sum(axis=1)-r[active]).max()) < 2e-8:
            balanced = np.zeros_like(seed)
            balanced[active] = x
            return balanced, iteration
    raise ArithmeticError("GRAS did not converge")


def production():
    ctrl = pd.read_csv(ROOT / "round3/data/national_account_bridge.csv").set_index("项目").control_amount
    io = table("io_3_21.csv")
    final = table("io_3_22.csv").loc[SECTORS].fillna(0)
    split = pd.read_csv(RAW / "io_3_23.csv").set_index(["block","row"])
    uses = []
    for origin in ("domestic","import"):
        block = split.loc[origin].loc[SECTORS].fillna(0)
        use = block[SECTORS + ["fixed_capital","inventories","exports"]].copy()
        # The split-origin table publishes consumption jointly. Use the product's
        # household/government proportions from the competitive table for both origins.
        hh_share = (final.hh / (final.hh + final.government).replace(0, np.nan)).fillna(0)
        assert (block.consumption[final.hh+final.government == 0] == 0).all()
        use["households"] = block.consumption * hh_share
        use["government"] = block.consumption * (1-hh_share)
        use.index = [origin+"_"+s for s in SECTORS]
        uses.append(use[SECTORS+FINAL])
    seed = pd.concat(uses)
    supply = pd.Series(np.r_[final.gross_output, scale(final.imports, ctrl["进口"])], index=seed.index)
    factor_seed = io.loc[["labour","net_production_taxes"], SECTORS].copy()
    factor_seed.index = ["labour","tax"]
    factor_seed.loc["gross_surplus"] = io.loc[["depreciation","operating_surplus"],SECTORS].sum()
    fac = factor_seed.copy()
    for name, chinese in zip(FACTORS, ["劳动者报酬","生产税净额","其余增加值合计"]):
        fac.loc[name] = scale(factor_seed.loc[name], ctrl[chinese])
    use = seed.copy()
    for name, chinese in [("exports","出口"),("government","政府最终消费支出")]:
        use[name] = scale(seed[name], ctrl[chinese])
    change = SECTORS + ["households","fixed_capital","inventories"]
    margins = np.r_[final.gross_output-fac.sum(), ctrl["居民最终消费支出"], ctrl["固定资本形成"],
                    ctrl["资本形成"] - ctrl["固定资本形成"]]
    use[change], iterations = gras(seed[change].to_numpy(), supply-use[["government","exports"]].sum(axis=1), margins)
    # Alternative structure: allocate the national inventory correction in
    # proportion to each signed stock change and fit the other cells anew.
    alt = use.copy()
    alt["inventories"] = scale(seed.inventories, margins[-1])
    variable = change[:-1]
    free_rows = supply - alt[["government","exports","inventories"]].sum(axis=1)
    alt[variable], _ = gras(seed[variable].to_numpy(), free_rows, margins[:-1])
    assert (np.sign(alt) == np.sign(seed)).all().all()
    np.testing.assert_allclose(alt.sum(axis=1),supply,rtol=0,atol=3e-8)
    np.testing.assert_allclose(alt.sum(),use.sum(),rtol=0,atol=3e-8)
    # Input coefficients use each sector's gross output as denominator.
    differences = (alt[SECTORS]-use[SECTORS]).div(final.gross_output,axis=1)
    coefficients = pd.DataFrame({"gross_output":final.gross_output,
                                 "max_input_cell_gap_pp":100*differences.abs().max(),
                                 "sum_abs_input_cell_gaps_pp":100*differences.abs().sum()})
    coefficients.to_csv(DATA/"inventory_sensitivity.csv",index_label="sector",float_format="%.10f")
    assert (np.sign(use) == np.sign(seed)).all().all()
    assert (np.sign(fac) == np.sign(factor_seed)).all().all()
    np.testing.assert_allclose(use.sum(axis=1),supply,rtol=0,atol=3e-8)
    def save(frame, name):
        frame.to_csv(DATA/name,index_label="account",float_format="%.12f")
    save(use,"use_by_origin.csv")
    save(fac,"value_added.csv")
    # Full cell-wise record of the adjustment. Blank source entries in the original
    # files remain available there; structural zeros are explicit in the model.
    audits = []
    for initial, fitted in [(seed,use),(factor_seed,fac)]:
        a = initial.stack().rename("seed")
        b = fitted.stack().rename("balanced")
        d = pd.concat([a,b],axis=1)
        d.index.names = ["receiving_account","paying_account"]
        d = d[(d.seed != 0) | (d.balanced != 0)].copy()
        d["change"] = d.balanced-d.seed
        d["pct_of_abs_seed"] = 100*d.change/d.seed.abs()
        audits.append(d)
    pd.concat(audits).to_csv(DATA/"cell_adjustments.csv",float_format="%.12g")
    print("GRAS iterations:",iterations)
    return use, fac, supply
