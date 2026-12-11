"""Estimate two defined treatment pathways; annual cash flows in constant 2025 CNY."""
from pathlib import Path
import numpy as np
import pandas as pd

base = Path(__file__).resolve().parent
src, out = base/'data', base/'output'
out.mkdir(exist_ok=True)
cases = pd.read_csv(src/'cases.csv')
prices = pd.read_csv(src/'prices.csv').set_index('year').medical_cpi_change_pct
p = pd.read_csv(src/'parameters.csv').set_index('key').value
rates = pd.read_csv(src/'admissions.csv').set_index(['sex','age_group'])
rates['h'] = rates.admitted / rates.incident_IS
assert (rates.admitted.sum(),rates.incident_IS.sum()) == (314,645)
assert np.isclose(p.stroke_original_index + p.stroke_follow, p.stroke_original_total)
s = (1 - p.stroke_inpatient_fatality) * (1 - p.stroke_postdischarge_fatality)
op = p.op_count / p.treated_count
coverage = p.coverage_illustration

def cpi(year):
    series = prices.reindex(range(year+1, 2026))
    assert series.notna().all()
    return (1 + series / 100).prod()

def breast_price(weight=op, without_comp=False):
    surgery = p.breast_op_excl_comp if without_comp else p.breast_op
    other = p.breast_nonop_excl_comp if without_comp else p.breast_nonop
    return (weight*surgery + (1-weight)*other) * p.fx_2022 * cpi(2022)

# Each row represents one incidence year. Uniform spending over the stated
# duration following mid-year onset is a timing assumption, not a payment record.
records = []
def accrue(scenario, disease, variant, onset, component, n, unit, months):
    if months == 0:
        records.append((scenario,disease,variant,onset,onset,component,n,unit,1.0,n*unit))
        return
    start = onset + 0.5
    end = start + months/12
    for calendar in range(onset, int(np.ceil(end))):
        share = max(0, min(end,calendar+1)-max(start,calendar)) / (months/12)
        if share:
            records.append((scenario,disease,variant,onset,calendar,component,n,unit,share,n*unit*share))

stroke = cases[cases.disease.eq('IS')].copy()
stroke['rate_age'] = stroke.age.replace({'65-79':'65+','80+':'65+'})
stroke = stroke.merge(rates.h, left_on=['sex','rate_age'], right_index=True, validate='many_to_one')
counts = []
for (scenario, year), strata in stroke.groupby(['scenario','year']):
    core = strata[strata.age.ne('80+')]
    n = core.avoided_events.to_numpy()
    h = core.h.to_numpy()
    admitted = np.dot(n,h)
    all_admitted = np.dot(strata.avoided_events,strata.h)
    survivors = admitted*s
    counts.append([scenario,year,'IS',strata.avoided_events.sum(),n.sum(),admitted,survivors,np.nan,np.nan])
    index_unit = p.stroke_admission*cpi(2023)
    follow_unit = p.stroke_follow*cpi(2018)
    for variant, count, idx, fu, duration in [
        ('reference',admitted,index_unit,follow_unit,12),
        ('admission_rate_minus10pp',np.dot(n,np.clip(h-.10,0,1)),index_unit,follow_unit,12),
        ('admission_rate_plus10pp',np.dot(n,np.clip(h+.10,0,1)),index_unit,follow_unit,12),
        ('acute_price_2019',admitted,p.stroke_admission_2019*cpi(2019),follow_unit,12),
        ('follow_price_2017',admitted,index_unit,p.stroke_follow*cpi(2017),12),
        ('follow_price_2019',admitted,index_unit,p.stroke_follow*cpi(2019),12),
        ('follow_frontload_6m',admitted,index_unit,follow_unit,6),
        ('follow_paid_at_12m',admitted,index_unit,follow_unit,0),
        ('eligibility_90pct',admitted*.9,index_unit,follow_unit,12),
    ]:
        accrue(scenario,'IS',variant,year,'admission',count,idx,0)
        if variant == 'follow_paid_at_12m':
            records.append((scenario,'IS',variant,year,year+1,'follow',count*s,fu,1.,count*s*fu))
        else:
            accrue(scenario,'IS',variant,year,'follow',count*s,fu,duration)
    # Alternative stand-alone routes; never sum them with the reference.
    accrue(scenario,'IS','all_20plus_admission_only',year,'admission',all_admitted,index_unit,0)
    accrue(scenario,'IS','survivor_cohort_only',year,'admission',survivors,p.stroke_original_index*cpi(2018),0)
    accrue(scenario,'IS','survivor_cohort_only',year,'follow',survivors,follow_unit,12)

bc = cases[cases.disease.eq('breast_cancer')]
assert bc.sex.eq('Female').all()
for (scenario,year), strata in bc.groupby(['scenario','year']):
    n = strata.avoided_events.sum()
    counts.append([scenario,year,'breast_cancer',n,n,np.nan,np.nan,n*coverage*op,n*coverage*(1-op)])
    for variant,q,w,months,exclude in [
        ('reference',coverage,op,12,False),('coverage_100pct',1,op,12,False),
        ('coverage_60pct',.6,op,12,False),('per_10pp_coverage',.1,op,12,False),
        ('op_mix_80pct',coverage,.8,12,False),('op_mix_100pct',coverage,1,12,False),
        ('accrual_6m',coverage,op,6,False),('accrual_18m',coverage,op,18,False),
        ('exclude_complications',coverage,op,12,True)
    ]:
        accrue(scenario,'breast_cancer',variant,year,'surgical_initial',n*q*w,breast_price(1,exclude),months)
        accrue(scenario,'breast_cancer',variant,year,'nonsurgical_initial',n*q*(1-w),breast_price(0,exclude),months)

cols = ['scenario','disease','variant','onset_year','cost_year','component','eligible_units','unit_CNY2025','share','amount_CNY2025']
ledger = pd.DataFrame(records,columns=cols)
group = ['scenario','disease','variant']
np.testing.assert_allclose(ledger.groupby(group+['onset_year','component']).share.sum(),1,rtol=0,atol=1e-12)
assert ledger.cost_year.ge(ledger.onset_year).all() and ledger.amount_CNY2025.ge(0).all()
assert ledger[ledger.scenario.eq('B0')].amount_CNY2025.eq(0).all()
ledger['pv_2025'] = ledger.amount_CNY2025 / 1.03**(ledger.cost_year-2025)
within = ledger[ledger.cost_year.le(2030)]
annual = within.groupby(group+['cost_year','component'],as_index=False)[['amount_CNY2025','pv_2025']].sum()
summary = annual.groupby(group,as_index=False)[['amount_CNY2025','pv_2025']].sum()
tail = ledger[ledger.cost_year.gt(2030)].groupby(group).amount_CNY2025.sum().rename('after_2030_CNY2025')
summary = summary.merge(tail,how='left',on=group).fillna({'after_2030_CNY2025':0})
entire = ledger.groupby(group).amount_CNY2025.sum()
np.testing.assert_allclose((summary.set_index(group).eval('amount_CNY2025 + after_2030_CNY2025')).reindex(entire.index),entire,rtol=1e-12)
assert summary.pv_2025.le(summary.amount_CNY2025+1e-5).all()
pd.DataFrame(counts,columns=['scenario','year','disease','all_events','events_in_age_scope',
    'stroke_admitted','stroke_one_year_survivors','breast_completed_surgical','breast_completed_nonsurgical']).to_csv(out/'cohort_counts.csv',index=False)
annual[annual.variant.eq('reference')].to_csv(out/'annual.csv',index=False)
summary.sort_values(group).to_csv(out/'summary.csv',index=False)
ledger[ledger.variant.eq('reference')].to_csv(out/'reference_cohorts.csv',index=False)
pd.DataFrame([
    ['stroke_HQMS_2023_admission',p.stroke_admission*cpi(2023)],
    ['stroke_2019_admission',p.stroke_admission_2019*cpi(2019)],
    ['stroke_survivor_index',p.stroke_original_index*cpi(2018)],
    ['stroke_survivor_follow',p.stroke_follow*cpi(2018)],
    ['breast_surgical_initial',breast_price(1)],['breast_nonsurgical_initial',breast_price(0)],
    ['breast_case_mix',breast_price()],['breast_37_hospitals_2014_external',p.breast_compare_2014*p.breast_compare_fx*cpi(2014)]
],columns=['item','unit_CNY2025']).to_csv(out/'unit_costs.csv',index=False)
