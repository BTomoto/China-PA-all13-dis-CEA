"""Compute incidence-compatible cost ceilings and frozen-figure checks from this archive.
Run in the archive root: python audit/check_review.py. Writes derived UTF-8 CSVs only.
"""
from pathlib import Path
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[1]
book = root / 'current/P15_13_diseases.xlsx'
annual = pd.read_csv(root / 'current/disease_year_strategy.csv')
diseases = pd.read_excel(book, '13病种比较', header=3)
costs = pd.read_excel(book, '医疗费用', header=3)
paths = pd.read_excel(book, '逐年路径', header=3)
ref = annual.query("goal == 0.15 and strategy == '普遍改善' and exposure == 'survey'").copy()
assert len(ref) == 78 and not ref.duplicated(['year', 'disease']).any()
target = paths.query("策略=='普遍改善' and 路径=='渐进'").sort_values('年')
for k in target.itertuples(index=False, name=None):
    mask = ref.disease.eq('高血压') & ref.year.eq(k[2])
    assert mask.sum() == 1 and ref.loc[mask,'Incidence'].isna().all()
    ref.loc[mask, 'Incidence'] = k[8]
result = []
for name, one in ref.groupby('disease'):
    one = one.sort_values('year')
    label = name.replace('¹','')
    item = diseases[diseases.iloc[:,0].eq(label)].iloc[0]
    cost = costs[costs.iloc[:,0].eq(name)].iloc[0]
    assert one.year.tolist() == list(range(2025,2031))
    assert np.isclose(one.Incidence.sum(), item.iloc[3]) and np.isclose(one.medical.sum(), item.iloc[7])
    if '人年' in cost.iloc[2]:
        ceiling = (one.Incidence * (2031-one.year)).sum()  # includes full onset year
        amount = ceiling * cost.iloc[1]/1e8
        result.append([label,one.Incidence.sum(),cost.iloc[1],one.medical.sum()*1e8/cost.iloc[1],
                       ceiling,one.medical.sum(),amount,one.medical.sum()/amount])
    else:
        assert np.isclose(one.Incidence.sum()*cost.iloc[1]/1e8,one.medical.sum())
tab = pd.DataFrame(result, columns=['病种','避免新发事件','年单价_2025元','原金额对应的患病人年',
                   '仅预防新发可贡献的最多人年','原全覆盖存量估值_亿元','统一单价下新发机制对应金额上限_亿元','原金额除以上限'])
tab.to_csv(root/'audit/medical_coherence.csv',index=False,encoding='utf-8-sig')
final = diseases.iloc[-1]
assert np.allclose(diseases.iloc[:-1,1:10].sum(),final.iloc[1:10].astype(float))
assert np.isclose(final.iloc[3], target.iloc[:,9].sum())
assert np.isclose(final.iloc[2], target.iloc[-1,9])
assert np.isclose(final.iloc[7], ref.medical.sum())
for s, col in [('60岁及以上优先',5),('20–64岁优先',6)]:
    match=paths[(paths.策略==s)&(paths.路径=='渐进')].sort_values('年')
    assert np.allclose(match.iloc[:,6],target.iloc[:,6])
    assert np.isclose(match.iloc[:,9].sum(),final.iloc[col])
ht=ref[ref.disease=='高血压']
assert ht.Deaths.isna().all() and ht.DALY.isna().all()
frozen=pd.DataFrame([
 ['2025模型身体活动不足率','%',100*target.iloc[0,4],'普遍/基准，按中国20岁及以上当年人口加权'],
 ['2030模型情景不足率','%',100*target.iloc[-1,5],'相对同年基准下降15%'],
 ['六年13病种避免发病','起',final.iloc[3],'含高血压近似发病；未贴现，非去重人数'],
 ['六年12病种避免发病','起',ref.Incidence.sum()-ht.Incidence.sum(),'排除高血压，用于衔接旧口径'],
 ['六年高血压避免新发','起',ht.Incidence.sum(),'队列率外推，与患者年分列'],
 ['可计病种六年避免死亡','例',final.iloc[8],'同期跨结局外推，限探索性展示'],
 ['可计病种六年避免DALY','年',final.iloc[9],'同上，高血压独立DALY未计'],
 ['六年存量及首年混合费用','亿元（2025年价格）',final.iloc[7],'历史全覆盖条件估值，不能解释为六年实省'],
 ['其中七癌新发首年费用','亿元（2025年价格）',ref[ref.disease.str.contains('癌')].medical.sum(),'七个病种的首年代理单价，标清首年跨年归属及覆盖条件'],
],columns=['指标','单位','未舍入值','P15普遍渐进口径'])
frozen.to_csv(root/'audit/result_register.csv',index=False,encoding='utf-8-sig')
print(tab.round(3).to_string(index=False))
print(frozen.to_string(index=False))
