"""Independent 2025-SAM primal solution, zero-shock and one-time labour perturbations."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from equilibrium import DATA, Economy
from run import KEY, simulate

ROOT = DATA.parent.parent


def blocks():
    sam = pd.read_csv(DATA/"sam_2025.csv",index_col=0)
    assert len(sam)==80 and set(sam.index)==set(sam.columns)
    assert abs(sam.sum(axis=1)-sam.sum(axis=0)).max()<2e-6
    ids = [f"S{i:02}" for i in range(1,21)]
    d = ["domestic_"+s for s in ids]
    m = ["import_"+s for s in ids]
    src = pd.read_csv(DATA/"macro_sources.csv").set_index(["item","year"]).value
    use = sam.loc[d+m,ids+["households","government","fixed_capital","inventories","rest_of_world"]]
    x = np.diag(sam.loc[ids,d]); v = sam.loc[["labour","gross_surplus","tax"],ids].to_numpy()
    inc = v.sum()
    out = x.sum()-use[ids].to_numpy().sum()
    exp = use.iloc[:,20:].to_numpy().sum()-sam.loc["rest_of_world",m].sum()
    for amount in [inc,out,exp]:
        assert abs(amount-1401879)<2e-6
    assert abs(use.rest_of_world.sum()-src["NE.EXP.GNFS.CN",2025]/1e8)<1e-6
    assert abs(sam.loc["rest_of_world",m].sum()-src["NE.IMP.GNFS.CN",2025]/1e8)<1e-6
    assert abs((use.fixed_capital+use.inventories).sum()/inc-0.388)<1e-12
    return x,v,use.iloc[:20].to_numpy(),use.iloc[20:].to_numpy()


def separate_solver(accounts, labour_ratio, k, starting_offset=0.002):
    # Alternate unknowns include gross output, rather than sectoral labour.
    # At sigma_KL=1 and sigma_Arm=2 all unit costs have closed-form expressions.
    x,va,D,M=accounts
    lab,kap,tax=va
    gross=D[:,:23]+M[:,:23]
    sd=np.divide(D[:,:23],gross,out=np.zeros_like(gross),where=gross!=0)
    n=len(lab)
    def calc(z):
        q,prices=np.exp(z[:n]),np.exp(z[n:2*n])
        w,h=np.exp(z[-2:])
        ell=np.exp((np.log(q)-(kap/(lab+kap))*np.log(k))/(lab/(lab+kap)))
        rental=w*ell/k
        ces=1/(sd/prices[:,None]+(1-sd))
        costs=(gross*ces)[:,:n].sum(axis=0)
        nom_gdp=np.sum((x*prices-costs)*q)
        I=(nom_gdp/va.sum())*gross[:,-1].sum()/(gross[:,-1]@ces[:,-1])
        quantities=np.ones_like(gross)
        quantities[:,:n]*=q
        quantities[:,n]=h/ces[:,n]
        quantities[:,-1]=I
        dom=(ces/prices[:,None])**2*quantities*D[:,:23]
        imp=ces**2*quantities*M[:,:23]
        imports=imp.sum()+M[:,23:].sum()
        exports=D[:,-1]/prices
        gap_x=x*q-dom.sum(axis=1)-D[:,23]-exports
        gap_profit=(prices*(x-tax)-costs)*q-w*lab*ell-rental*kap*k
        # Unit export elasticity means the value of each export is fixed in
        # world currency. With fixed trade balance this also fixes import value.
        res=np.r_[gap_x/x,gap_profit/x,(lab@ell)/lab.sum()-labour_ratio,(imports-M.sum())/M.sum()]
        exp_gdp=(dom[:,n:]+imp[:,n:]).sum()+D[:,23].sum()+M[:,23:].sum()+exports.sum()-imports
        return res,exp_gdp/va.sum(),I
    start=starting_offset*np.sin(np.arange(2*n+2)+1)
    fit=least_squares(lambda z:calc(z)[0],start,gtol=1e-13,ftol=1e-14,xtol=1e-14)
    residual,rg,invest=calc(fit.x)
    assert max(abs(residual))<1e-11
    return rg,invest


def baseline_check(b,accounts):
    m=Economy()
    for _,r in b.iterrows():
        eq=m.solve(1.,1.,start=.004*np.cos(np.arange(42)))
        g,i=separate_solver(accounts,1.,1.)
        assert max(abs(eq["output"]-1))<1e-10 and max(abs(eq["prices"]-1))<1e-10
        for val in [eq["real_ratio"],eq["investment_ratio"],g,i]:
            assert abs(val-1)*r.real_gdp_100m<1e-5
    np.testing.assert_allclose(b.opening_stock_100m.iloc[1:],
                               (b.opening_stock_100m*(1-b.depreciation_rate)+b.fixed_investment_100m).iloc[:-1],rtol=1e-12)
    print("Balanced 2025 SAM; production, income and expenditure GDP agree. Six perturbed-start B0 equilibria and capital path pass.")


def check_paths(b,accounts):
    annual=pd.read_csv(DATA/"gdp_annual.csv")
    x=annual[annual.macro_variant=="central"].copy()
    shocks=pd.read_csv(ROOT/"step3_round3/data/annual_labour_supply.csv")
    paired=x.merge(shocks,on=KEY+["year"],validate="one_to_one",suffixes=("","_frozen"))
    assert len(paired)==len(shocks)==396
    assert abs(paired.extra_employed_py-paired.extra_employed_py_frozen).max()<1e-7
    assert annual.query("scenario=='B0' or year==2025").gain_100m.abs().max()<1e-7
    max_gap=0.
    for _,path in x.query("spec=='reference' and timing!='within_year_linear' and scenario!='B0'").groupby(KEY):
        stock=b.iloc[0].opening_stock_100m
        for v,r in zip(path.sort_values("year").itertuples(),b.itertuples(),strict=True):
            g,i=separate_solver(accounts,1+v.extra_employed_py/r.employed_py,stock/r.opening_stock_100m)
            max_gap=max(max_gap,abs((g-1)*r.real_gdp_100m-v.gain_100m))
            assert abs(stock-v.opening_stock_100m)<1e-4
            stock=stock*(1-r.depreciation_rate)+i*r.fixed_investment_100m
    assert max_gap<1e-5
    print("Independent annual GDP reconciliation, eight reference policy paths, max difference (100m):", max_gap)


def pulse(b):
    rows=[]
    for rule in ["nominal_share","fixed_volume"]:
        model=Economy(investment_rule=rule)
        zero=simulate(model,b,np.zeros(6))
        for size in [-1000.,1000.,2000.]:
            shocks=np.zeros(6); shocks[1]=size
            path=simulate(model,b,shocks)
            for i,r in path.iterrows():
                rows.append([rule,size,int(r.year),shocks[i], r.real_gdp_100m-zero.real_gdp_100m[i],
                             r.real_fixed_investment_100m-zero.real_fixed_investment_100m[i],
                             r.opening_stock_100m-zero.opening_stock_100m[i]])
    out=pd.DataFrame(rows,columns=["investment_rule","pulse_size_2026","year","injected_py","gain_100m",
                                   "extra_fixed_investment_100m","extra_opening_stock_100m"])
    x=out.query("investment_rule=='nominal_share' and year==2026").set_index("pulse_size_2026").gain_100m
    assert x[1000]>0 and abs(x[2000]/x[1000]-2)<1e-5 and abs(x[-1000]/x[1000]+1)<1e-5
    assert out.query("investment_rule=='fixed_volume' and year>2026").gain_100m.abs().max()<1e-7
    assert (out.query("investment_rule=='nominal_share' and pulse_size_2026==1000 and year>2026").extra_opening_stock_100m>0).all()
    out.to_csv(DATA/"one_year_pulse.csv",index=False,float_format="%.15g")
    stress=[]
    for eta in [.5,.75,.85,.9,1,1.5,2]:
        model=Economy(export_elasticity=eta)
        eq=model.solve(1.00001,1.)
        stress.append([eta,model.armington,np.linalg.cond(model.initial_jacobian),eq["residual"],
                       (eq["real_ratio"]-1)/.00001,(eq["investment_ratio"]-1)/.00001])
    pd.DataFrame(stress,columns=["export_elasticity","armington","benchmark_jacobian_condition",
                 "max_residual","local_real_gdp_elasticity","local_investment_elasticity"]).to_csv(
                 DATA/"trade_stress.csv",index=False,float_format="%.13g")
    print("2026 GDP change for 1,000 extra employed PY:",x[1000], "CNY 100m")


if __name__=="__main__":
    b=pd.read_csv(DATA/"baseline.csv")
    a=blocks()
    baseline_check(b,a)
    if "--baseline-only" not in sys.argv:
        check_paths(b,a)
        pulse(b)
