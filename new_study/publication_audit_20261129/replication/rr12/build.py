from pathlib import Path
import numpy as np,pandas as pd,matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from docx import Document
from docx.shared import Cm,Pt
from openpyxl.utils import get_column_letter
f=Path('rr12');s=next(Path('santos10').glob('*.xlsx'));a=pd.read_excel(s,'分层计算');b=pd.read_excel(next(Path('current9').glob('*.xlsx')),'当前分层复算')
keys=['年份','疾病','性别','年龄'];a=a[keys+['人口','B0不足率','B0新发事件','S1风险比','归因']].merge(b[keys+['不足／达标 RR']],on=keys,validate='one_to_one')
assert len(a)==2448
a.rename(columns={'归因':'替换前事件','S1风险比':'运行底稿RR','不足／达标 RR':'历史底稿RR'},inplace=True)
p=a.B0不足率
def update(col):
 return a[col].mask(a.疾病=='抑郁症',.82/.75).mask(a.疾病=='高血压',1/.886)
def frac(r):return p*(r-1)/(1+p*(r-1))
a['更新RR']=update('运行底稿RR');a['PAF']=frac(a.更新RR);a['归因事件']=a.B0新发事件*a.PAF
a['参数表替代RR']=update('历史底稿RR');a['参数表替代事件']=a.B0新发事件*frac(a.参数表替代RR)
a.疾病=a.疾病.replace({'抑郁症':'抑郁障碍'})
events=a.pivot_table(index='疾病',columns='年份',values='归因事件',aggfunc='sum',sort=False)
events.loc['总计']=events.sum()
events['2026构成']=events[2026]/events.loc['总计',2026]
t=events/1e4;t['2026构成']=events['2026构成']*100
control=Document(next(Path('upload').glob('*交接文件.docx'))).tables[4]
for row in control.rows[1:]:
 n,*v=[c.text for c in row.cells];n='总计' if n=='合计' else n
 assert np.allclose(t.loc[n,[2025,2026,2030,'2026构成']],list(map(float,[*v[:3],v[3].strip('%') ])),atol=.005001,rtol=0)
a['覆盖比例']=(a.年份-2025)*.03;a['P15渐进']=a.归因事件*a.覆盖比例;a['P15立即']=a.归因事件*.15
v=a.query('年份==2026').groupby('疾病',sort=False).agg({'运行底稿RR':'first','更新RR':'first','参数表替代RR':'first','替换前事件':'sum','归因事件':'sum','参数表替代事件':'sum'})
m='使用原工作簿2,448个年份、疾病、性别和年龄分层单元。每层归因发病事件数等于同期新发事件数乘以 p(RR−1)/[1+p(RR−1)]，p 为该层活动不足率。2025年不足率为21.9661%（2018年中国监测资料按WPP人口重加权），后续各层不足率固定。'
note='交接文件的逐病结果取决于上一运行版本其余11病种的RR。文件第3节所列的缺血性心脏病、缺血性卒中、2型糖尿病、女性乳腺癌及痴呆RR与该版本不同；其中痴呆分别为1.01和1.40。以指定工作簿和逐病控制表为准，并用未取整的原始比值计算。'
hyp='高血压采用Chen等独立效应模型中达标对不足的HR 0.886（0.858–0.916），取倒数作为RR近似，应用于20–44岁属于外推。抑郁采用Pearce表2整体Depression行，RR为0.82/0.75；用4.4与8.8净MET·小时/周代表不足与达标为情景假设，整体抑郁与GBD抑郁障碍诊断范围有差异。该比值未赋予置信区间。'
txt='2026年，中国大陆20岁及以上人群在所研究的13种疾病中，估计有273.89万起新发事件可归因于身体活动不足。高血压为104.36万起（38.10%），抑郁障碍为91.12万起（33.27%），两者合计占71.37%。在采用运行底稿痴呆RR 1.40的条件下，痴呆占13.77%。以分层不足率和疾病发病率保持稳定为假设，13病种归因发病从2025年的269.28万起增至2030年的290.79万起，年度差异反映人口规模及年龄性别构成变化。'
with pd.ExcelWriter(f/'归因发病_RR更新分层复算.xlsx',engine='openpyxl') as w:
 for name,x in [('逐病年度（起）',events),('2026参数与版本比较',v),('年龄性别',a.groupby(keys[:2]+['年龄','性别']).归因事件.sum().to_frame()),('分层输入与结果',a.set_index(keys)),('年度交叉核验',a.groupby('年份')[['归因事件','P15渐进','P15立即']].sum()),('计算口径',pd.DataFrame({'说明':[m,note,hyp,'来源 Chen doi:10.1038/s41598-025-09341-z；Pearce doi:10.1001/jamapsychiatry.2022.0609。']}))]:
  x.to_excel(w,sheet_name=name);ws=w.sheets[name];ws.freeze_panes='B2'
  for i in range(1,ws.max_column+1):ws.column_dimensions[get_column_letter(i)].width=20
doc=Document();doc.sections[0].top_margin=Cm(1.8);doc.sections[0].bottom_margin=Cm(1.8);doc.add_heading('身体活动不足的归因发病',0);doc.add_paragraph(txt)
axfont=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc').get_name();plt.rcParams['font.family']=axfont
fig,(ax,bx)=plt.subplots(1,2,figsize=(9,4.3),gridspec_kw={'width_ratios':[1,1.65]});ds=t.iloc[:-1].sort_values(2026,ascending=False);cs=['#227969','#d27e35','#5e79a4']+list(plt.cm.tab20(np.linspace(.18,.94,10)));ax.pie(ds[2026],colors=cs,startangle=90,wedgeprops=dict(width=.35,edgecolor='white',linewidth=.45));ax.text(0,0,'273.89\n万起',ha='center',va='center',fontsize=15);bx.barh(ds.index[::-1],ds[2026][::-1],color=cs[::-1]);bx.bar_label(bx.containers[0],fmt='%.2f',fontsize=8);bx.set_xlim(0,125);bx.set_xlabel('2026年归因发病（万起）');bx.spines[['right','top']].set_visible(False);fig.tight_layout();fig.savefig(f/'2026归因发病.png',dpi=320);doc.add_picture(str(f/'2026归因发病.png'),width=Cm(16));doc.add_paragraph('图1　2026年13病种归因发病构成及数量。两图颜色对应同一病种。事件按病种统计，同一个人可贡献多起事件。')
doc.add_page_break();doc.add_heading('分病种归因发病（万起）',1);table=doc.add_table(rows=0,cols=5);table.style='Light Shading Accent 1'
for row in [['疾病','2025年','2026年','2030年','2026年构成']]+[[n,*[f'{z:.2f}' for z in vals.iloc[:3]],f'{vals.iloc[3]:.2f}%'] for n,vals in t[[2025,2026,2030,'2026构成']].iterrows()]:
 for c,vv in zip(table.add_row().cells,row):c.text=str(vv);c.paragraphs[0].runs[0].font.size=Pt(9)
doc.add_paragraph(m);doc.add_paragraph(hyp);doc.add_heading('供作者核对的版本说明',2);doc.add_paragraph(note+' 第3节参数分支的2026年合计为236.62万起。');doc.add_paragraph('来源：Chen等，Scientific Reports，2025，doi:10.1038/s41598-025-09341-z。Pearce等，JAMA Psychiatry，2022，表2，doi:10.1001/jamapsychiatry.2022.0609。');doc.save(f/'身体活动不足的归因发病_修订正文与图表.docx')
print(t.round(2).to_string())
