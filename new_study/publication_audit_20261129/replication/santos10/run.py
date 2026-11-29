from pathlib import Path
import pandas as pd,numpy as np,io,json
from docx import Document
from docx.shared import Cm,Pt
from openpyxl.utils import get_column_letter
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
f=Path('santos10')
src=next(Path('current9').glob('*.xlsx'))
a=pd.read_excel(src,'当前分层复算').iloc[:,:8].copy()
rr=pd.read_excel(src,'S1参数与底数').set_index('疾病')['S1风险比']
h=pd.read_excel(src,'高血压患病代理')
a=a.merge(h,on=['性别','年龄'],how='left',validate='many_to_one',suffixes=('','_2025'))
a['S1风险比']=a.疾病.map(rr); p=a.B0不足率;r=a.S1风险比
frac=lambda p,r:p*(r-1)/(1+p*(r-1))
a['归因']=a.B0新发事件*frac(p,r)
a['R1']=a['归因'];a['P15渐进']=a.归因*(a.年份-2025)*.03;a['P15立即']=a.归因*.15
for n,x in [('Pearce零',1/.75),('Pearce半量',.83/.75)]:
 a[n]=a.B0新发事件*frac(p,r.mask(a.疾病=='抑郁症',x))
pop=a[a.疾病==rr.index[0]].groupby('年份')[['人口','B0不足率']].apply(lambda g:np.average(g.B0不足率,weights=g.人口))
a['全国不足率']=a.年份.map(pop);a['全国PAF']=frac(a.全国不足率,r)
a['Santos代理']=a.B0新发事件.where(a.疾病!='高血压',a.人口*a.高血压患病率)*a.全国PAF
cols=['归因','R1','P15渐进','P15立即','Pearce零','Pearce半量','Santos代理']
by=a.groupby(['年份','疾病'],sort=False)[cols].sum(); y=by.groupby(level=0).sum()
now=by.loc[2026];cum=by.groupby(level=1,sort=False).sum()
out=pd.DataFrame({'2026归因':now.归因,'2026原文代理口径':now.Santos代理,'2030渐进':by.loc[2030].P15渐进,'六年渐进':cum.P15渐进,'六年全部达标':cum.R1})
out.loc['合计']=out.sum()
sens=[]
for col in ['归因','Pearce零','Pearce半量']:
 v=by[col];sens.append([col,v.loc[2026,'抑郁症'],v.loc[2026].sum(),sum(y[col]*(y.index-2025)*.03),y[col].sum()])
sens=pd.DataFrame(sens,columns=['风险设定','2026抑郁','2026合计','六年P15','六年R1'])
assert len(out)==14 and np.isclose(now.loc['抑郁症','归因'],2625575.681794176) and np.isclose(y.loc[2030,'P15渐进'],y.loc[2030,'P15立即']) and y.loc[2025,'P15渐进']==0
assert np.isfinite(a[cols]).all().all() and np.allclose(out.iloc[:-1,3].sum(),y.P15渐进.sum())
settings=['Santos（Lancet Glob Health 2023，附表S1）：所有13病均采用原表风险参数。中国大陆20岁及以上，2018年CCDRFS年龄×性别不足率固定，按WPP 2024逐年人口计算；2025年模型不足率21.9661%。','发病使用GBD 2023分层底数或由归档发病数折算的率。高血压由无病者人数和CHNS年龄别发病密度推算。分层PAF=p(RR−1)/[1+p(RR−1)]，乘同期总新发。每年疾病率固定，同期起效，跨年累计事件允许重复计人。','原文代理对照使用当年全国统一不足率，另以人口×分层高血压患病率替代该病新发底数。该列混合指标，仅供与Santos方法对照。原文18岁以上、不同数据年份及精神健康口径亦有区别。','RAND RR4291第4.1节：R1自2025年全部不足者达标。P15为中国应用情景，在各层相对于同期固定基准逐年下降0/3/6/9/12/15%，非相对2010年WHO目标的实际进度。假设改善者具有组内平均风险。','Pearce（JAMA Psychiatry 2022，表2）：只替换抑郁RR为1/0.75或0.83/0.75；用重性抑郁剂量曲线外推至抑郁障碍。两情景均非全国不足组平均剂量；Santos抑郁RR=1.28也是最低活动相对推荐量的分类代理。','卒中仅含缺血性卒中；部分癌症将亚型风险转用于宽病种底数。痴呆采用Santos的1.40，不能解读为消除了反向因果影响。各病数量为模型事件，表中无统计置信区间。']
with pd.ExcelWriter(f/'13病种重算明细.xlsx',engine='openpyxl') as w:
 for sh,t in [('13病种比较',out),('年度情景',y),('剂量检验',sens.set_index('风险设定')),('年度逐病',by),('分层计算',a.drop(columns=['人口_2025','不足／达标 RR']).set_index('年份')),('来源与口径',pd.Series(settings,name='说明').to_frame())]:
  t.to_excel(w,sheet_name=sh);ws=w.sheets[sh];ws.freeze_panes='B2'
  for i in range(ws.max_column):ws.column_dimensions[get_column_letter(i+1)].width=22 if sh!='来源与口径' else 90
print(out.round().to_string());print(y.round().to_string());print(sens.round().to_string())
d=Document();d.sections[0].top_margin=Cm(1.7);d.sections[0].bottom_margin=Cm(1.7);d.add_heading('中国成年人身体活动不足的归因发病与达标收益',0)
d.add_paragraph('13种疾病｜2025—2030年｜中国大陆20岁及以上')
for x in settings[:5]:d.add_paragraph(x)
d.add_heading('结果一　目前可归因的发病',1)
d.add_paragraph(f'按2026年人口和逐病种新发底数估计，可归因事件为{y.loc[2026,"归因"]/1e4:.2f}万起。若对标原文，使用全国不足率并以患病代理高血压，该口径归因数量为{y.loc[2026,"Santos代理"]/1e4:.2f}万，两者分母不同。')
plt.rcParams['font.family']=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc').get_name()
def pic(fig):
 b=io.BytesIO();fig.tight_layout();fig.savefig(b,format='png',dpi=220,bbox_inches='tight');plt.close(fig);b.seek(0);d.add_picture(b,width=Cm(15))
def table(t):
 g=d.add_table(rows=0,cols=len(t.columns)+1);g.style='Light Shading Accent 1'
 for row in [[t.index.name or '类别',*t.columns]]+[[i,*[f'{v/1e4:,.2f}' for v in vs]] for i,vs in t.iterrows()]:
  for c,v in zip(g.add_row().cells,row):c.text=str(v);c.paragraphs[0].runs[0].font.size=Pt(9)
fig,ax=plt.subplots(figsize=(7,2.3));groups=list(now.归因.iloc[:6])+[now.归因.iloc[6:].sum()];ax.pie(groups,wedgeprops={'width':.4},startangle=90);ax.legend([f'{n}  {v/sum(groups):.1%}' for n,v in zip(list(rr.index[:6])+['七种癌症'],groups)],loc='center left',bbox_to_anchor=(1,0.5));ax.set_title('2026年归因新发事件构成');pic(fig)
d.add_heading('结果二　各疾病的负担与达标收益',1).paragraph_format.page_break_before=True;d.add_paragraph('表中单位为万。原文代理列含高血压患病代理，其余列均为发病事件。六年指2025—2030年，含首尾年份。');table(out);d.add_paragraph(settings[-1])
d.add_page_break();d.add_heading('结果三　达标速度与剂量假设',1)
fig,axs=plt.subplots(1,2,figsize=(8,3));s=y[['P15渐进','P15立即','R1']]/1e4;s.plot(ax=axs[0]);s.cumsum().plot(ax=axs[1]);axs[0].set_title('当年避免事件（万起）');axs[1].set_title('累计避免事件（万起）');pic(fig)
d.add_paragraph('静态二分类模型中，固定其他条件时，当年避免发病数与不足率的相对降幅成正比。R1与全年归因数相等，是模型的数学关系。')
d.add_paragraph('仅替换抑郁风险后，比较当年负担与六年政策收益（万起）。');table(sens.set_index('风险设定').rename(index={'归因':'Santos主分析','Pearce零':'零至推荐量','Pearce半量':'半量至推荐量'}));d.save(f/'归因负担与政策达标收益_13病种重算.docx')
