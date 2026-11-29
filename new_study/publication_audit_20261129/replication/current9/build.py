from pathlib import Path
import json,io
import pandas as pd,numpy as np
from docx import Document
from docx.shared import Cm,Pt
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties,fontManager
from openpyxl.utils import get_column_letter
F=Path('current9');j=json.load(open('burden25/data.json'));d=pd.DataFrame(j['分层底数'][1:],columns=j['分层底数'][0]);a=pd.read_excel(next(Path('outputs/policy3a').glob('*.xlsx')),'年度分层明细')
names=list(d.疾病.unique());rr=dict(zip(names,[1.19,1.19,1.17,1.06,1.28,1.40,1.08,1.09,1.11,1.09,1.28,1.27,1.28]))
assert names[3:6]==['高血压','抑郁症','痴呆']
paf=lambda p,r:p*(r-1)/(1+p*(r-1))
a['归因']=a.B0新发事件*paf(a.B0不足率,a['不足／达标 RR']);assert np.allclose(a['归因'],a['R1 立即'])
a['半量敏感性']=np.where(a.疾病=='抑郁症',a.B0新发事件*paf(a.B0不足率,.83/.75),a.归因)
annual=a.groupby(['年份','疾病'],sort=False)[['B0新发事件','归因','半量敏感性']].sum().reset_index()
b=d[d.疾病==names[0]];p=np.average(b.不足率,weights=b.人口);assert abs(p-.219661)<.00001
k=d.groupby('疾病',sort=False)['总发病事件'].sum().rename('中国2025新发底数').to_frame();k['全国不足率']=p;k['S1风险比']=pd.Series(rr);k['全国PAF']=paf(p,k['S1风险比']);k['发病口径归因']=k.iloc[:,0]*k.全国PAF
h=d[d.疾病=='高血压'];k['仿原文底数']=k.iloc[:,0];k.loc['高血压','仿原文底数']=(h.人口*h.高血压患病率).sum();k['仿原文归因数量']=k.仿原文底数*k.全国PAF
pop=[1426106093,1426437267,1425179569,1422584932,1419321278,1416096094,1412914088,1409679406,1406136743,1402282753,1398153832]
rows=[]
for y,n in enumerate(pop,2020):
 for name,r in k.iterrows():rows.append([y,name,n,n/pop[5],r['发病口径归因']*n/pop[5],r['仿原文归因数量']*n/pop[5]])
hist=pd.DataFrame(rows,columns=['年份','疾病','中国全年龄人口','相对2025人口','发病口径归因','仿原文归因数量']);s=hist.groupby('疾病',sort=False).sum()
tab=pd.concat([annual.query('年份==2025').set_index('疾病').归因.rename('2025归因'),annual.query('年份==2026').set_index('疾病')[['归因','半量敏感性']].rename(columns={'归因':'2026归因','半量敏感性':'2026半量替代'}),k['发病口径归因'],k['仿原文归因数量'],s['仿原文归因数量'].rename('11年仿原文数量')],axis=1)
orig=pd.Series({'七癌合计':568870,'缺血性心脏病':1050261,'抑郁症':19493977,'高血压':21897988,'卒中（缺血性）':1169515,'2型糖尿病':989399,'痴呆':np.nan},name='S6中国原值')
g=s['仿原文归因数量'].iloc[:6].copy();g['七癌合计']=s['仿原文归因数量'].iloc[6:].sum();cmp=pd.concat([orig,g.rename('中国输入仿原文')],axis=1)
assert np.isclose(tab['2025归因'].sum(),3957230.095) and np.isclose(cmp.iloc[:,1].sum(),s.iloc[:,-1].sum())
tab.loc['合计']=tab.sum();print(tab.round().to_string());print(cmp.round());print('p',p)
foot='高血压采用无病者发病密度；抑郁用重性抑郁的零至推荐量风险对比，外推到GBD抑郁障碍。半量替代仅把抑郁改为从一半推荐量到推荐量。两档均为剂量假设。卒中仅含缺血性卒中；结肠、内膜、食管腺癌、胃贲门癌的风险分别映射到较宽底数。'
method='Santos等正文图1、附表S1与S6。固定全国不足率21.9661%，逐病采用原文S1的13个效应量，按 p(RR−1)/[1+p(RR−1)] 求全国PAF，乘中国2025年底数。依原文写法，高血压另用中国项目分层患病率×人口充当底数。依原文全国总人口增速，按各年与2025年人口之比回推或外推至2020—2030年（含两端）。'
limit='这是采用中国更新输入的同方法比较。原文研究18岁以上，使用WHO活动率、GBD 2019等底数及WHO 2014年血压升高患病率；本研究20岁以上，使用2018年活动监测、GBD 2023及项目的中国高血压校准患病率。本文仅纳入抑郁障碍与缺血性卒中，原图标记抑郁与焦虑、卒中。高血压患病代理每年可重复计算同一病例，仿原文合计只能称归因数量，不能解读为累计新发。'
with pd.ExcelWriter(F/'中国当前归因发病与Santos对照.xlsx',engine='openpyxl') as w:
 for sh,t in [('结果对照',tab),('当前分层复算',a[['年份','疾病','性别','年龄','人口','B0不足率','不足／达标 RR','B0新发事件','归因','半量敏感性']]),('S1参数与底数',k),('高血压患病代理',h[['性别','年龄','人口','高血压患病率']]),('同窗口逐年结果',hist),('S6中国原值对照',cmp),('说明',pd.DataFrame({'来源与解释':[foot,method,limit,'人口序列 WPP 2024，中方案，2020至2030年：https://www.populationpyramid.net/china/年份/','Santos DOI 10.1016/S2214-109X(22)00464-8；S6中国行未列痴呆。','当前归因使用分层暴露与项目风险系数。模拟事件不可视为去重患者数。']}))]:
  t.to_excel(w,sheet_name=sh,index=sh in ['结果对照','S1参数与底数','S6中国原值对照']);ws=w.sheets[sh];ws.freeze_panes='B2'
  for i in range(1,ws.max_column+1):ws.column_dimensions[get_column_letter(i)].width=90 if sh=='说明' else 22
font='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc';fontManager.addfont(font);plt.rcParams['font.family']=FontProperties(fname=font).get_name()
def picture(doc,fig):
 img=io.BytesIO();fig.tight_layout();fig.savefig(img,dpi=220,format='png',bbox_inches='tight');plt.close(fig);img.seek(0);doc.add_picture(img,width=Cm(15))
def table(doc,frame):
 t=doc.add_table(rows=0,cols=1+frame.shape[1]);t.style='Light Shading Accent 1'
 for row in [['疾病']+list(frame.columns)]+[[n]+[f'{v/1e4:,.2f}' if pd.notna(v) else '未列' for v in r] for n,r in frame.iterrows()]:
  for c,v in zip(t.add_row().cells,row):c.text=str(v);c.paragraphs[0].runs[0].font.size=Pt(9)
for src in sorted(Path('paired8').glob('*.docx')):
 doc=Document(src);doc.add_page_break()
 if '上册' in src.name:
  doc.add_heading('单年负担｜目前可归因的疾病有多少？',0)
  doc.add_paragraph('中国大陆20岁及以上。2025为研究基准年，2026为当前年度的模型推算。每层总新发事件乘该层归因分值后求和。2018年中国慢性病及其危险因素监测的分层不足率与疾病率在两年间保持固定，WPP 2024逐年更新人口。2025年模型不足率为21.9661%。')
  table(doc,tab.iloc[:,:3]);doc.add_paragraph('表中单位为万起。'+foot)
  doc.add_page_break();doc.add_heading('当前负担的构成与绝对数',1);fig,ax=plt.subplots(figsize=(7,4));v=tab.iloc[:-1].sort_values('2026归因');ax.barh(v.index,v['2026归因']/1e4,color='#237875');ax.set_xlabel('2026年可归因的新发事件（万起）');picture(doc,fig)
  doc.add_paragraph('各行均为模型期望事件数。一人可发生多种疾病，抑郁障碍发病事件亦不能直接视为首次诊断人数。')
  doc.add_page_break();doc.add_heading('Santos方法下的中国结果',1);doc.add_paragraph(method);table(doc,tab.iloc[:,3:].rename(columns={'发病口径归因':'2025发病口径','仿原文归因数量':'2025患病代理版','11年仿原文数量':'11年患病代理版'}));doc.add_paragraph('单位为万。前两列仅改变高血压底数。'+limit)
 else:
  doc.add_heading('Santos正文图1与中国附表S6',0);doc.add_paragraph(method);table(doc,cmp);doc.add_paragraph('两列均为2020—2030年累计，单位万。第一列为原文中国行，第二列为使用中国项目输入的独立计算。表中疾病名称按中国项目标识，原文冠心病、卒中与精神健康口径详见下文。');doc.add_paragraph(limit)
  fig,ax=plt.subplots(figsize=(7,3.2));(cmp/1e4).plot(kind='bar',ax=ax,color=['#778596','#247975']);ax.set_ylabel('11年累计归因数量（万）');ax.tick_params(axis='x',labelrotation=24);ax.set_xlabel('');picture(doc,fig)
 doc.save(F/src.name.replace('双问题图表版','当前负担与Lancet复算版'))
