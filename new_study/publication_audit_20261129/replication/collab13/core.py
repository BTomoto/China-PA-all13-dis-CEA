from pathlib import Path
import pandas as pd,numpy as np,json
from scipy.special import ndtri
F=Path('collab13')
def df(d,s):
 z=json.load(open(Path(d)/'data.json'))[s];return pd.DataFrame(z[1:],columns=z[0])
a=pd.read_excel(next(Path('rr12').glob('*.xlsx')),'分层输入与结果',index_col=[0,1,2,3]).reset_index();a.疾病=a.疾病.replace({'抑郁障碍':'抑郁症'})
K=['年份','疾病','性别','年龄'];assert not a.duplicated(K).any()
a['周岁']=a.年龄.str.extract(r'^(\d+)')[0].astype(int)
a['年龄段']=pd.cut(a.周岁,[19,29,39,49,59,69,200],labels=['20–29','30–39','40–49','50–59','60–69','70+'])
h=df('health5b','分层病例系数').rename(columns={'发病年':'年份','发病年龄':'年龄','病种':'疾病'})
a=a.merge(h,on=K,how='left',validate='1:1')
names=a.疾病.unique().tolist();r=a.groupby('疾病').更新RR.first().reindex(names)
c=df('med4b','发病队列计价').query("情景=='P15 渐进'").copy()
for name,fac in [('窗内',c.当年占比+c.前一年占比*(c.诊断年>2025)+c.后一年占比*(c.诊断年<2030)),('窗外前',c.前一年占比*(c.诊断年==2025)),('窗外后',c.后一年占比*(c.诊断年==2030)),('时点低',((c.前一年占比==0)|(c.诊断年>2025))&((c.后一年占比==0)|(c.诊断年<2030))),('完整疗程',np.ones(len(c)))]:
 c[name]=c['计价单元（元）']*fac
cost=['窗内','窗外前','窗外后','时点低','完整疗程'];unit=c.groupby(['疾病','诊断年'])[cost].sum().rename_axis(['疾病','年份']).reset_index();a=a.merge(unit,on=['年份','疾病'],how='left',validate='m:1');a.loc[(a.疾病==names[1])&(a.周岁>=80),cost]=np.nan
t=(a.年份-2025)/5;fractions={}
for goal,val in [('P15',.15),('P25',.25),('P50',.5),('P75',.75),('R1',1)]:
 for n,sh in [('渐进',t),('立即',t*0+1),('前快后慢',2*t-t*t),('前慢后快',t*t)]:fractions[goal+' '+n]=val*sh
e=df('eq2030','分层分配')
for (g,l),v in e.groupby(['目标','方案']):
 if l=='普遍改善':continue
 x=a.merge(v[['年份','性别','年龄','层内转变比例']],on=['年份','性别','年龄'],validate='m:1');fractions[g+' '+l]=x.层内转变比例
base='P15 渐进';main=['P15 渐进','P15 立即','P25 渐进','P50 渐进','P75 渐进','R1 立即']
parts=[];health=['死亡差','YLL','YLD','DALY']
for sc,p in fractions.items():
 n=a.归因事件*p
 z=a[K+['年龄段']].copy();z['避免事件']=n
 for l in health:z[l]=n*a['每例'+l]
 for l in cost:z[l]=n*a[l]/1e8
 z['情景']=sc;parts.append(z)
q=pd.concat(parts,ignore_index=True);detail=q.groupby(['情景','疾病'],sort=False)[['避免事件',*health,*cost]].sum(min_count=1);yrs=q.groupby(['情景','年份']).避免事件.sum().unstack()
x=a[a.年份==2026];current=x.groupby('疾病',sort=False)[['B0新发事件','归因事件']].sum();current['占比']=current.归因事件/current.归因事件.sum()
ages=x.groupby(['年龄段','性别'],observed=True).归因事件.sum().unstack()
lab=df('labor6b','六年结果');ls=lab.query("年龄上限==64 and 就业设定=='七普局部分性别近似' and 劳动口径=='两项合计'").set_index('情景')
laborannual=df('labor6b','年度就业人年').query("年龄上限==64 and 就业设定=='七普局部分性别近似'")
ex=df('policy3a','年度路径').query("情景=='P15' and 路径=='渐进'")
de=a.疾病.eq('抑郁症');lag={}
for k in [0,1,2,3]:lag[str(k)+'年延迟']=(a.归因事件*.03*(a.年份-2025-k).clip(lower=0)).sum()
lag['改善仅维持一年']=(a.归因事件*.03*(a.年份>2025)).sum()
for labl,rr in [('抑郁：重性半量',.83/.75),('抑郁：零活动',1/.75),('抑郁：Santos',1.28)]:
 rr=a.更新RR.mask(de,rr);n=a.B0新发事件*a.B0不足率*(rr-1)/(1+a.B0不足率*(rr-1));lag[labl]=(n*.15*t).sum()
lag['交接参数表替代']=(a.参数表替代事件*.15*t).sum()
ci=np.array([[1.13,1.26],[1.09,1.28],[1.11,1.23],[1/.916,1/.858],[.82/.75,.82/.75],[1.2,1.7],[.93,1.25],[1.03,1.15],[1.03,1.19],[.96,1.22],[.85,1.96],[.93,1.69],[1.06,1.54]])
assert names[4]=='抑郁症' and names[7]=='女性乳腺癌'
g=ndtri((np.arange(10000)+.5)/10000);rng=np.random.default_rng(20261127);ix=[rng.permutation(10000) for _ in names];groups=[rng.permutation(10000) for _ in range(5)];groupids=[0,0,0,1,2,3,4,4,4,4,4,4,4]
risks=[]
for sc in main:
 matrix=[]
 for j,nm in enumerate(names):
  m=a.疾病==nm;pp=a.loc[m,'B0不足率'];weights=(a.loc[m,'B0新发事件']*fractions[sc][m]).groupby(pp).sum();mu=r[nm];lo,hi=ci[j];vals=mu*np.exp(g*np.where(g<0,np.log(mu/lo),np.log(hi/mu))/ndtri(.975));v=(vals[:,None]-1)*weights.index.to_numpy();matrix.append((v/(1+v))@weights.values)
 for mode,idx in [('独立',ix),('同组共秩',[groups[k] for k in groupids]),('全病共秩',[np.arange(10000)]*13)]:
  draws=sum(z[i] for z,i in zip(matrix,idx));risks.append([sc,mode,*np.quantile(draws,[.025,.975])])
risk=pd.DataFrame(risks,columns=['情景','依赖','P2.5','P97.5'])
assert len(a)==2448 and np.isclose(current.归因事件.sum()/1e4,273.89,atol=.005) and np.isclose(yrs.loc[base].sum()/1e4,128.52,atol=.005) and np.isclose(yrs.loc['R1 立即'].sum(),a.归因事件.sum())
assert np.allclose((detail.loc[base].YLL+detail.loc[base].YLD).dropna(),detail.loc[base].DALY.dropna())
if __name__=='__main__':
 print(detail.loc[base].round(2).to_string());print(yrs.sum(axis=1).round().to_string());print(risk.head(3));print(lag);print(ages/1e4);print(ex.iloc[-1].to_list());print(ls.loc[main].iloc[:,:5])
