"""Extract non-identifying national aggregates from the frozen V1.2L archive."""
import argparse
import hashlib
import zipfile
from pathlib import Path
import pandas as pd
import numpy as np

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('archive', type=Path)
args = parser.parse_args()
assert hashlib.sha256(args.archive.read_bytes()).hexdigest() == 'c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8'
with zipfile.ZipFile(args.archive) as z:
    detail = pd.read_csv(z.open('audit/core/input/events.csv.gz'), compression='gzip')
    prices = pd.read_csv(z.open('audit/core/input/prices.csv'))
mapping = {'B0 固定':'B0', 'P15 渐进':'P15', 'R1 渐进':'R1'}
detail = detail[detail.scenario.isin(mapping) & detail.disease.isin(['IS','breast_cancer'])].copy()
assert len(detail) == 918 and detail.lag_years.eq(0).all()
assert not detail.duplicated(['scenario','year','sex','age_group','disease']).any()
assert detail.avoided_events.notna().all() and detail.avoided_events.ge(0).all()
assert detail[detail.disease == 'breast_cancer'].sex.eq('Female').all()
detail['scenario'] = detail.scenario.map(mapping)
age = detail.age_group.str.extract(r'^(\d+)')[0].astype(int)
detail['age'] = pd.cut(age, [19,44,64,79,np.inf], labels=['20-44','45-64','65-79','80+']).astype(str)
ref = pd.read_csv(root.parent/'step6_medical/data/annual_health.csv')
cols = ['scenario','year','disease']
sums = detail.groupby(cols).avoided_events.sum().rename('rebuilt').reset_index()
joined = sums.merge(ref[ref.disease.isin(detail.disease.unique())], on=cols, validate='one_to_one')
assert len(joined) == 36
np.testing.assert_allclose(joined.rebuilt, joined.avoided_events.astype(float), atol=1e-7, rtol=0)
output = detail.groupby(cols + ['sex','age'], as_index=False).avoided_events.sum()
output.to_csv(root/'data/cases.csv', index=False)
# Compare same-year effects to the scenario-free incidence used in the health model.
reference = detail[detail.scenario.eq('B0')].groupby(['year','disease']).counterfactual_events.sum()
check = detail.groupby(['year','disease','scenario'])[['counterfactual_events','avoided_events']].sum().reset_index()
check = check.merge(reference.rename('baseline_events'),on=['year','disease'],validate='many_to_one')
np.testing.assert_allclose(check.counterfactual_events + check.avoided_events,check.baseline_events,
                           atol=1e-6,rtol=0)
check['avoided_pct_of_baseline'] = 100*check.avoided_events/check.baseline_events
check.to_csv(root/'data/health_scale.csv',index=False)
prices.rename(columns={'年份':'year','医疗保健同比（%）':'medical_cpi_change_pct'}).loc[
    prices['年份'].between(2015,2025), ['year','medical_cpi_change_pct']
].to_csv(root/'data/prices.csv',index=False)
