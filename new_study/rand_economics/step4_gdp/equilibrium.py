"""Price-taking imports, finite-elasticity exports, Armington sourcing and full employment."""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import root

DATA = Path(__file__).resolve().parent / "data"


class Economy:
    def __init__(self, sigma=1., export_elasticity=1., labour_share=None,
                 investment_rule="nominal_share", armington=2.):
        self.sigma, self.eta, self.armington = sigma, export_elasticity, armington
        self.investment_rule = investment_rule
        if investment_rule not in {"nominal_share","real_share","fixed_volume"}:
            raise ValueError(investment_rule)
        use = pd.read_csv(DATA/"use_2025.csv",index_col=0)
        fac = pd.read_csv(DATA/"value_added_2025.csv",index_col=0)
        sectors = fac.columns
        d = use.loc[["domestic_"+s for s in sectors]]
        m = use.loc[["import_"+s for s in sectors]]
        positive_uses = [*sectors,"households","government","fixed_capital"]
        self.d0 = d[positive_uses].to_numpy()
        self.m0 = m[positive_uses].to_numpy()
        self.mix = self.d0+self.m0
        self.d_share = np.divide(self.d0,self.mix,out=np.zeros_like(self.mix),where=self.mix!=0)
        self.x0 = d.sum(axis=1).to_numpy()
        self.tax = fac.loc["tax"].to_numpy()
        self.va = fac.sum().to_numpy()
        self.factor = self.va - self.tax
        self.gdp0 = self.va.sum()
        labour = fac.loc["labour"].to_numpy(copy=True)
        if labour_share is not None:
            surplus = self.factor-labour
            labour += (labour_share*self.gdp0-labour.sum())*surplus/surplus.sum()
        self.alpha = labour/self.factor
        assert np.all((self.alpha>0) & (self.alpha<1))
        self.labour_distribution = labour/labour.sum()
        self.stocks = d.inventories.to_numpy()
        self.exports = d.exports.to_numpy()
        self.mstocks = m.inventories.sum()
        self.reexports = m.exports.sum()
        self.i0 = self.mix[:,-1].sum()
        self.base_imports = m.to_numpy().sum()
        self.balance = self.exports.sum()+self.reexports-self.base_imports
        self.initial_jacobian = None

    def evaluate(self, z, labour_ratio, capital_ratio):
        n = len(self.x0)
        labour, p = np.exp(z[:n]),np.exp(z[n:2*n])
        wage, house_budget = np.exp(z[2*n:])
        a = self.alpha
        if self.sigma == 1:
            output = np.exp(a*np.log(labour)+(1-a)*np.log(capital_ratio))
        else:
            rho = (self.sigma-1)/self.sigma
            output = np.exp(np.log1p(a*np.expm1(rho*np.log(labour)) +
                                     (1-a)*np.expm1(rho*np.log(capital_ratio)))/rho)
        va_price = wage*(labour/output)**(1/self.sigma)
        # Dual price index, separately by product and purchaser. Baseline origin
        # shares can be zero or one. Signed inventories stay outside CES demands.
        k = 1-self.armington
        log_p = z[n:2*n,None]
        log_mix_price = (self.d_share*log_p if k==0 else
                         np.log1p(self.d_share*np.expm1(k*log_p))/k)
        mix_price = np.exp(log_mix_price)
        nva = (p*self.x0 - (mix_price[:,:n]*self.mix[:,:n]).sum(axis=0))*output
        nominal_ratio = nva.sum()/self.gdp0
        inv_price = self.mix[:,-1]@mix_price[:,-1]/self.i0
        investment = 1. if self.investment_rule=="fixed_volume" else nominal_ratio/inv_price
        private_ratio = house_budget / mix_price[:,n]
        # Unit conditional origin demands for the intermediate and final composites.
        d_unit = self.d0*np.exp(self.armington*(log_mix_price-log_p))
        m_unit = self.m0*np.exp(self.armington*log_mix_price)
        interm_real = ((d_unit[:,:n]+m_unit[:,:n]).sum(axis=0)*output).sum()
        real_ratio = (self.x0@output-interm_real)/self.gdp0
        if self.investment_rule=="real_share":
            investment = real_ratio
        volumes = np.broadcast_to(np.r_[output,1.,1.,investment],self.mix.shape).copy()
        volumes[:,n] = private_ratio
        d_use,m_use = d_unit*volumes,m_unit*volumes
        exp_vol = self.exports*np.exp(-self.eta*z[n:2*n])
        goods_gap = self.x0*output - d_use.sum(axis=1)-self.stocks-exp_vol
        import_total = m_use.sum()+self.mstocks+self.reexports
        trade_gap = p@exp_vol+self.reexports-import_total-self.balance
        price_gap = (p*(self.x0-self.tax) - (mix_price[:,:n]*self.mix[:,:n]).sum(axis=0)
                     - self.factor*va_price)
        labour_gap = self.labour_distribution@labour-labour_ratio
        residual = np.r_[goods_gap/self.x0,price_gap/self.x0,labour_gap,trade_gap/self.base_imports]
        exp_gdp = ((d_use[:,n:]+m_use[:,n:]).sum()+self.stocks.sum()+self.mstocks+
                   exp_vol.sum()+self.reexports-import_total)
        return residual, {
            "output":output,"prices":p,"labour":labour,"wage":wage,"investment_ratio":investment,
            "real_ratio":real_ratio,"expenditure_ratio":exp_gdp/self.gdp0,
            "nominal_ratio":nominal_ratio,"investment_price":inv_price,
            "goods_gap":abs(goods_gap).max(),"trade_gap":trade_gap,"labour_gap":labour_gap,
            "price_gap":abs(price_gap).max()}

    def solve(self, labour_ratio, capital_ratio, start=None):
        size = 2*len(self.x0)+2
        start = np.zeros(size) if start is None else start
        # Supply a benchmark finite-difference Jacobian; MINPACK updates it at
        # each root search. Always check actual nonlinear residuals at the solution.
        if self.initial_jacobian is None:
            columns = []
            for step in np.eye(size)*1e-5:
                columns.append((self.evaluate(step,1.,1.)[0]-self.evaluate(-step,1.,1.)[0])/2e-5)
            self.initial_jacobian = np.column_stack(columns)
        run = root(lambda z:self.evaluate(z,labour_ratio,capital_ratio)[0],start,method="hybr",
                   jac=lambda z:self.initial_jacobian, options={"xtol":1e-10})
        residual,details = self.evaluate(run.x,labour_ratio,capital_ratio)
        if not np.isfinite(residual).all() or np.max(abs(residual))>2e-12:
            raise RuntimeError(f"Equilibrium failed: {run.message}; residual {residual}")
        if np.min(details["prices"])<=0 or details["investment_ratio"]<=0:
            raise ValueError("Inadmissible equilibrium")
        details["residual"] = np.max(abs(residual))
        return details
