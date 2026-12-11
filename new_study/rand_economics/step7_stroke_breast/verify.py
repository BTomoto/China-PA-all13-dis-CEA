"""Independent closed-form annual check using the archived aggregate inputs."""
from pathlib import Path
import csv
import math

root = Path(__file__).resolve().parent
def read(path):
    with (root/path).open(encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))
def close(observed, expected):
    assert math.isclose(observed,expected,abs_tol=1e-5,rel_tol=1e-12),(observed,expected)

params = {r['key']:float(r['value']) for r in read('data/parameters.csv')}
prices = {int(r['year']):float(r['medical_cpi_change_pct']) for r in read('data/prices.csv')}
def convert(year):
    return math.prod(1+prices[y]/100 for y in range(year+1,2026))

rates = {(r['sex'],r['age_group']):int(r['admitted'])/int(r['incident_IS']) for r in read('data/admissions.csv')}
cases = read('data/cases.csv')
results = read('output/annual.csv')
summaries = read('output/summary.csv')
units = ['admission','follow','surgical_initial','nonsurgical_initial']
surgery_share = 4078/4211
for scenario in ['B0','P15','R1']:
    prior_h = prior_b = 0
    totals = {u:0 for u in units}
    pvs = {u:0 for u in units}
    for year in range(2025,2031):
        sub = [r for r in cases if r['scenario']==scenario and int(r['year'])==year]
        h = sum(float(r['avoided_events'])*rates[r['sex'],r['age'].replace('65-79','65+')]
                for r in sub if r['disease']=='IS' and r['age']!='80+')
        b = sum(float(r['avoided_events']) for r in sub if r['disease']=='breast_cancer')
        expected = [
            h*params['stroke_admission']*convert(2023),
            (h+prior_h)/2*(1-0.009)*(1-0.06)*params['stroke_follow']*convert(2018),
            (b+prior_b)/2*.8*surgery_share*8622*6.73*convert(2022),
            (b+prior_b)/2*.8*(1-surgery_share)*11118*6.73*convert(2022),
        ]
        actual = {r['component']:r for r in results if r['scenario']==scenario and int(r['cost_year'])==year}
        assert len(actual)==4
        for u,val in zip(units,expected):
            close(float(actual[u]['amount_CNY2025']),val)
            pv=val/(1.03**(year-2025))
            close(float(actual[u]['pv_2025']),pv)
            totals[u]+=val
            pvs[u]+=pv
        prior_h,prior_b=h,b
    for disease,components in [('IS',units[:2]),('breast_cancer',units[2:])]:
        total=next(r for r in summaries if r['scenario']==scenario and r['disease']==disease and r['variant']=='reference')
        close(float(total['amount_CNY2025']),sum(totals[u] for u in components))
        close(float(total['pv_2025']),sum(pvs[u] for u in components))
        remaining = prior_h*.991*.94*params['stroke_follow']*convert(2018)/2 if disease=='IS' else prior_b*.8*(surgery_share*8622+(1-surgery_share)*11118)*6.73*convert(2022)/2
        close(float(total['after_2030_CNY2025']),remaining)
for r in summaries:
    if r['scenario'] == 'P15':
        other = next(s for s in summaries if s['scenario']=='R1' and s['disease']==r['disease'] and s['variant']==r['variant'])
        for field in ['amount_CNY2025','pv_2025','after_2030_CNY2025']:
            close(float(other[field]),float(r[field])/0.15)
print('Pass: 72 annual component amounts and 72 present values, 6 reference cumulative amounts, present values and tails; all R1/P15 scenario ratios.')
