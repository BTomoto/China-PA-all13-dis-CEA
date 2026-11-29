from core import *
import io
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from openpyxl.utils import get_column_letter
plt.rcParams.update({'font.family':FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc').get_name(),'axes.spines.top':False,'axes.spines.right':False,'font.size':9,'axes.prop_cycle':plt.cycler(color=['#1a7169','#d07844','#506996','#a04462','#929452','#494b62'])})
def doc(title,sub):
 d=Document();sec=d.sections[0];sec.page_height=Cm(29.7);sec.page_width=Cm(21);sec.top_margin=Cm(1.7);sec.bottom_margin=Cm(1.7);sec.left_margin=Cm(2);sec.right_margin=Cm(2);sec.header.paragraphs[0].text='中国成年人身体活动不足研究   |   合作者审阅稿'
 for sty in ['Normal','Title','Heading 1','Heading 2']:
  s=d.styles[sty];s.font.name='Times New Roman';s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体' if sty=='Normal' else '黑体')
 d.styles['Normal'].font.size=Pt(11);d.styles['Normal'].paragraph_format.line_spacing=1.12;d.styles['Normal'].paragraph_format.space_after=Pt(4);d.add_heading(title,0);d.add_paragraph(sub)
 foot=sec.footer.paragraphs[0];foot.alignment=2;foot.add_run('第 ');field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');foot._p.append(field);foot.add_run(' 页')
 return d
def heading(d,title,page=False):
 h=d.add_heading(title,1);h.paragraph_format.page_break_before=page
def tbl(d,cols,rows):
 t=d.add_table(rows=0,cols=len(cols));t.style='Light Shading Accent 1'
 for row in [cols,*rows]:
  for c,v in zip(t.add_row().cells,row):
   c.text=str(v);p=c.paragraphs[0];p.paragraph_format.space_after=Pt(2);p.runs[0].font.size=Pt(9)
def fig(d,f,caption):
 b=io.BytesIO();f.tight_layout();f.savefig(b,dpi=260,bbox_inches='tight');plt.close(f);b.seek(0);d.add_picture(b,width=Cm(16));d.add_paragraph(caption)
def val(v,k=0):return '—' if pd.isna(v) else f'{v:,.{k}f}'
def nm(n):return n.replace('抑郁症','抑郁障碍').replace('卒中（缺血性）','缺血性卒中')
S='Santos等，Lancet Global Health，2023。';R='Hafner等，RAND RR-4291，第4章；期刊版见BJSM，2020。'
refs=[
 '1　Santos AC 等. The cost of inaction on physical inactivity to public health-care systems. Lancet Glob Health. 2023;11:e32–e39. doi:10.1016/S2214-109X(22)00464-8。正文图1–5及附录S1–S11。',
 '2　Hafner M 等. Estimating the global economic benefits of physically active populations over 30 years (2020–2050). Br J Sports Med. 2020;54:1482–1487. doi:10.1136/bjsports-2020-102590。表4.x和附录字母均指同团队的RAND报告 The economic benefits of a more physically active population，2019，doi:10.7249/RR4291。',
 '3　Lee IM 等. Effect of physical inactivity on major non-communicable diseases worldwide. Lancet. 2012;380:219–229. doi:10.1016/S0140-6736(12)61031-9。',
 '4　Pearce M 等. Association Between Physical Activity and Risk of Depression. JAMA Psychiatry. 2022;79:550–559. 表2，doi:10.1001/jamapsychiatry.2022.0609。',
 '5　Chen Y 等. Physical activity in the relationship between multiple air pollutants exposure and risk of hypertension. Sci Rep. 2025;15:24625. Model IV，doi:10.1038/s41598-025-09341-z。',
 '6　GBD 2021 Diseases and Injuries Collaborators. Lancet. 2024;403:2133–2161. doi:10.1016/S0140-6736(24)00757-8。此文用于结局定义；疾病输入取项目归档的GBD 2023中国数据。',
 '7　Kyu HH 等. BMJ. 2016;354:i3857。Kivimäki M 等. BMJ. 2019;365:l1495。前者用于活动类别的风险证据，后者用于痴呆远期随访对照。',
 '8　高星星等. 中华流行病学杂志，2018年中国成人资料，表2，https://html.rhhz.net/zhlxbx/20230803.htm 。联合国 WPP 2024 中方案，中国大陆，https://population.un.org/wpp/ 。高血压无病人群发病密度见Liang等，PMID 24833472。']
matches=[
 ['01 归因负担','Santos图1；S2、S6','全球11年4.992亿起；中国行抑郁1,949.40万、高血压2,189.80万','2026年273.89万；六年1,683.15万。下表给13病种'],
 ['02 人群分布','Santos图2；S3、S7','以WHO区域、国家收入组比较负担','中国以年龄和性别分层；见图2'],
 ['03 目标与速度','Lee部分改善；RAND §4.1、表4.1','Lee考察不足率下降10%、25%；RAND考察不足者达标等三种情景','P15、P25、P50、P75及R1。达标速度由本研究规定'],
 ['04 死亡与健康寿命','GBD疾病研究；RAND附录B','GBD报告YLD及DALY；RAND用全因死亡风险推算经济影响','按避免发病队列追踪分病种预后；见表3'],
 ['05 医疗服务费用','Santos图3–5、S4–5、S8–11；RAND表4.17–19','全球11年约5,200亿国际元公共医疗费用；痴呆约占费用22%','三癌同价小计与卒中原价分列；全服务匹配条件'],
 ['06 劳动及GDP','RAND图4.1–2、表4.2–4.16、附录A与D','全体达标全球累计GDP增益6.0–8.6万亿美元，2019年现值','按年列达标就业人年，附条件劳动日及工资折算；GDP未估'],
 ['07 稳健性','Santos附录、S11；Pearce表2','原文检验风险边界、医疗单价或活动剂量','年龄优先、起效延迟、风险依赖结构为本研究扩展']]
D=doc('身体活动不足与中国成年人的疾病负担','研究结果  |  2025—2030年  |  13种疾病')
D.add_paragraph('2026年归因新发事件为273.89万起。各年龄性别层的不足率若在2030年前相对同期基准降低15%，六年累计可避免128.52万起。高血压和抑郁障碍合计占当年归因发病的71.37%。')
tbl(D,['结果模块','原文位置','标杆研究报告什么','本研究的对应展示'],matches)
heading(D,'01　归因发病的病种构成',True);D.add_paragraph('中国大陆20岁及以上。2026年使用分层监测不足率、固定疾病率及当年人口推算。Santos图1展示全球累计构成；下表同时给出中国单年与六年累计，以便对应。')
D.add_picture(str(next(Path('rr12').glob('*.png'))),width=Cm(16))
tbl(D,['疾病','2026归因（万起）','病内归因比例','占13病构成','六年归因（万起）'],[[nm(n),val(v.归因事件/1e4,2),f'{100*v.归因事件/v.B0新发事件:.2f}%',f'{100*v.占比:.2f}%',val(detail.loc[('R1 立即',n),'避免事件']/1e4,2)] for n,v in current.iterrows()])
D.add_paragraph('图1与表1　病内归因比例以本病全部新发事件为分母；构成比以13病种归因事件为分母。各病可重复计人。')
heading(D,'02　年龄、性别与达标时间',True);f,axs=plt.subplots(1,2,figsize=(9,3.1));(ages/1e4).plot.bar(ax=axs[0],rot=0);axs[0].set_ylabel('2026年归因发病（万起）');axs[0].legend(title='性别');(yrs.loc[['P15 渐进','P15 立即','R1 立即']].T/1e4).plot(ax=axs[1],marker='o');axs[1].set_ylabel('当年避免发病（万起）');fig(D,f,'图2　左图对标Santos图2的分层展示；右图沿用RAND的年度情景比较形式。')
D.add_paragraph('2026年70岁及以上人群约93.22万起。2030年P15比同期基准多3,757.96万人达标，不足率由22.01%降至18.71%。中国情景以同期基准作比较；WHO的2030年目标以2010年为参照。')
tbl(D,['情景','2030当年（万起）','六年累计（万起）'],[[sc,val(yrs.loc[sc,2030]/1e4,2),val(yrs.loc[sc].sum()/1e4,2)] for sc in [*main,'P15 前快后慢','P15 前慢后快','P15 60岁及以上优先','P15 20–64岁优先']])
D.add_paragraph('表2　相同比例的立即与渐进路径到2030年汇合。年龄优先比较固定的是每年全国新增达标人数，允许目标人群组成不同。R1为RAND情景1的中国健康扩展。')
heading(D,'03　避免发病后的死亡与伤残',True)
D.add_paragraph('P15渐进，2025—2030年累计。死亡差表示避免事件队列按病例与对照生存差折算的窗内死亡差异；每个疾病独立估计，多个疾病可涉及同一次死亡。')
hb=detail.loc[base];tbl(D,['疾病','避免发病（起）','死亡差（例）','YLL（年）','YLD（年）','DALY（年）'],[[nm(n),*[val(v[k]) for k in ['避免事件',*health]]] for n,v in hb.iterrows()])
D.add_paragraph('表3　YLL为早死损失寿命年，YLD为伤残生存年，DALY为两者之和。— 表示该指标缺少适配系数。卒中预后限35–74岁，糖尿病限30–79岁，痴呆限60岁以上确诊首年；癌症最长五年。高血压避免发病仍列入；与下游心脑血管并发症的重复归属尚未解决。')
D.add_paragraph('对标：GBD 2021疾病研究采用上述健康寿命计量；Santos附表S6只给归因发病。中国逐病队列系数来自预后文献，具体来源见方法报告。')
heading(D,'04　避免发病对应的直接医疗费用',True)
cancers=names[8],names[10],names[11]
f,ax=plt.subplots(figsize=(6,2.6));cs=hb.loc[list(cancers),['避免事件','窗内']];(cs/cs.sum()*100).rename(columns={'避免事件':'三癌病例构成','窗内':'三癌费用构成'}).plot.bar(ax=ax,rot=0);ax.set_ylabel('占同口径三癌合计（%）');fig(D,f,'图3　对应Santos图3。结直肠癌、食管癌与胃癌采用2025年人民币；此处的分母为三癌小计。')
tbl(D,['疾病或价格组','避免发病（起）','窗内（亿元）','时点下界','完整疗程上界'],[[nm(n),val(hb.loc[n,'避免事件']),*[val(hb.loc[n,k],2) for k in ['窗内','时点低','完整疗程']]] for n in [*cancers,names[1]]])
D.add_paragraph('表4　P15渐进下，三癌窗内合计15.68亿元。缺血性卒中为10.90亿元（原价），计价限20–79岁且须匹配首发、住院、存活及随访。各项按100%服务匹配计算。其余9病的发病数见表3，医疗单价或服务分母未能匹配。不同价格组各自报告。')
subcost=q.query("情景==@base").groupby(['疾病','年龄段','性别'],observed=True).窗内.sum(min_count=1).dropna()
heading(D,'05　劳动参与与产出估值',True)
j=laborannual.query("情景 in @main").pivot(index='年份',columns='情景',values='达标就业人年')
f,axs=plt.subplots(1,2,figsize=(9,3)); jj=j[['P15 渐进','P15 立即','R1 立即']]/1e4
for ax,vs,ti in [(axs[0],jj,'年度新增达标就业人年'),(axs[1],jj.cumsum(),'累计新增达标就业人年')]:vs.plot(ax=ax);ax.set_title(ti);ax.set_ylabel('万人年')
fig(D,f,'图4　对标RAND图4.1与4.2的年度和累计视图。RAND纵轴为GDP，中国纵轴为就业人年。')
tbl(D,['情景','六年新增达标就业（万人年）','条件劳动日（亿日）'],[[sc,val(ls.loc[sc,'达标就业人年']/1e4,2),f"{ls.loc[sc,'低值万日']/1e4:.2f}–{ls.loc[sc,'高值万日']/1e4:.2f}"] for sc in main])
D.add_paragraph('表5　P15渐进采用城镇私营单位工资折算为570.92–858.26亿元，采用非私营工资为1,032.28–1,551.82亿元。两类工资是互斥估值。RAND表4.5中国情景1到2030年的GDP年度增益为130.2亿–190.3亿美元（2019年现值）。中国项目没有估计一般均衡GDP变化。')
heading(D,'06　结论对设定的敏感程度',True)
tbl(D,['P15渐进替代设定','六年累计避免事件（万起）'],[[k,val(v/1e4,2)] for k,v in lag.items()])
tbl(D,['RR抽样相关结构','六年事件数条件区间（万起）'],[[v['依赖'],f"{v['P2.5']/1e4:.2f}–{v['P97.5']/1e4:.2f}"] for _,v in risk[risk.情景==base].iterrows()])
D.add_paragraph('表6　剂量与时滞为单项结构替换；风险传播以10,000次抽样的2.5%和97.5%分位数表示。抑郁RR固定，抽样只涵盖具有风险区间的参数。按交接表另一组5病参数，2026年全国数为236.62万起，六年P15为110.11万起。')
heading(D,'补充材料对照与证据覆盖',True)
tbl(D,['标杆附录','本研究对应分析与定位'],[
 ['Santos图S1–2、S1–3','暴露、风险、PAF及分层底数，方法表1及电子附表。'],['S4–5、S8–11','服务单位、价格年、疾病费用、跨窗时点和分层。中国不具备13病种统一支付方价格。'],['S6–7','13病种六年归因与政策收益；中国单国研究以年龄和性别替代地区分组。'],['RAND表4.5–19','中国分情景年度、人群与服务量；原报告含国家GDP、累计人均收益和医疗费用。'],['RAND附录A、B','原报告估计工作损失、健康与死亡关系；中国使用外部劳动系数及分病种预后，未重估原研究雇员回归。'],['RAND附录C、D、E','原研究估计活动量分布、人口与一般均衡效应。中国二分类资料支持R1；R2全人群活动量提高20%、R3组合情景的额外剂量收益不可识别。'],['旧研究经济决策分析','旧版实施成本、ICER、阈值投入及历史PSA与本轮政策目标和健康口径不同，不作为新版投资结论。']])
D.add_paragraph('电子附表提供24个改善路径或覆盖组合的逐年发病与分病种窗内结局、基准负担、费用与劳动结果。基准自比的增量为零。')
D.save(F/'01_综合结果与标杆对照.docx')
old=pd.read_excel(next(Path('rr12').glob('*.xlsx')),'2026参数与版本比较')
def bibliog(d):
 heading(d,'参考文献与数据出处')
 for ref in refs:d.add_paragraph(ref)
D.add_page_break()
heading(D,'同一底数下替换风险参数的影响')
tbl(D,['2026年','替换前（万起）','替换后（万起）','差值（万起）'],[[s,val(u/1e4,2),val(v/1e4,2),val((v-u)/1e4,2)] for s,u,v in [(row.疾病,row.替换前事件,row.归因事件) for _,row in old.iloc[3:5].iterrows()]+[('13病种合计',old.替换前事件.sum(),old.归因事件.sum())]])
D.add_paragraph('该比较固定人口、发病率和分层暴露。高血压从Santos附表S1的休闲活动对比换为Chen中国队列达标对不足的反向HR；抑郁从最低活动与达标的比较换为Pearce曲线的半推荐量与推荐量。更新后的中国排序由新参数及底数共同决定。')
heading(D,'负担构成与政策收益构成');f,axs=plt.subplots(1,2,figsize=(9,2.9));cats=[names[3],names[4],names[5],names[1],names[2],names[0],'七种癌症'];colors=['#39857c','#db9553','#617495','#a75c71','#9f9d5e','#9b80a0','#bbb6aa']
for ax,ss,tt in [(axs[0],current.归因事件,'2026年归因发病'),(axs[1],hb.避免事件,'P15渐进六年避免发病')]:
 values=[ss[k] for k in cats[:-1]]+[ss.loc[names[6:]].sum()];ax.pie(values,colors=colors,startangle=90,wedgeprops={'width':.4,'edgecolor':'white'});ax.set_title(tt);ax.text(0,0,f'{sum(values)/1e4:.2f}万',ha='center')
f.legend([nm(k) for k in cats],loc='lower center',ncol=4,fontsize=8);f.subplots_adjust(bottom=.22);bb=io.BytesIO();f.savefig(bb,format='png',bbox_inches='tight',dpi=230);plt.close(f);bb.seek(0);D.add_picture(bb,width=Cm(15.5));D.add_paragraph('图5　各图各自以其总事件为分母。面积表示构成，中心数字表示总量；七类癌症各自的估计见表1与表3。')


I=doc('中国身体活动不足研究结果解读','供合作者讨论研究结论、政策含义与投稿措辞')
heading(I,'当前负担与政策目标回答两个问题')
I.add_paragraph('按2026年中国大陆20岁及以上人口、所选13种疾病及更新的相对风险计算，身体活动不足对应273.89万起新发事件。这个数字回答当年不足者若具有达标组的模型风险，发病事件总量相差多少。现实中多少人能改变并持续活动，以及从何时开始受益，需要另给情景。')
I.add_paragraph('在逐步降低不足率的情景中，2030年不足率从同期基准22.01%降到18.71%，当年可避免43.62万起，六年累计128.52万起。两个百分数相差3.30个百分点，相当于相对下降15%。它们都来自模型；据此无法判断中国距离以2010年为基准的WHO正式目标还有多少。')
heading(I,'高血压与抑郁为何发生排序变化')
I.add_paragraph('同一底数下，高血压由49.41万起升至104.36万起，抑郁由262.56万起降至91.12万起。高血压换用中国队列有关达标活动的风险比近似；抑郁比较的是从半推荐量到推荐量的边际差异，所取两点距离比原设定更小。尚缺全国不足组的平均剂量，因此这一排序仍依赖于剂量代表值。')
I.add_paragraph('疾病现患人数由发病、病程和生存共同决定；年度归因事件另取决于新发底数和归因比例。旧稿图中的避免疾病负担还含类别特异单位。复核排序应先统一年度、结局与人群。不能从全国高血压现患人数更多直接推导两病归因发病的高低。')
I.add_paragraph('Santos全球估计中，高血压与精神健康结局分别约占47%与43%。本研究高血压占38.10%，抑郁障碍占33.27%。原文图含抑郁和焦虑标签，高血压底数使用血压升高患病资料；这里使用抑郁障碍发病及无高血压者发病密度。对照可帮助理解构成，无法独立验证中国点估计。')
heading(I,'同一终点下实施速度和覆盖对象影响累计收益',True)
I.add_paragraph('若2025年即达到相对下降15%并保持，六年可避免252.47万起，比渐进路径多123.95万起；到2030年，两条路径的当年收益相同。差额来自较早年份积累的获益。前快后慢和前慢后快分别对应162.22万和94.83万起，说明终点不足率不能替代过程监测。')
I.add_paragraph('保持每年全国新增达标人数相同，60岁及以上优先预计避免207.55万起，20–64岁优先约96.86万起。比较反映年龄构成与基线疾病风险的差异。两组在60–64岁重叠，各自与同一普遍改善情景比较。实施难度、运动安全、老年人可及性和公平权重均未计价，尚不足以给出最优覆盖顺序。')
I.add_paragraph('R1假设2025年起全部不足者达标并保持，六年为1,683.15万起。静态二分类模型下，消除所有不足即消除该模型界定的归因量，两项在数学上相等。P25、P50、P75的相对收益随降幅线性增加；这种线性来自公式，无法据此判断每多投入一元的边际回报。')
heading(I,'发病减少如何传递到伤残与死亡')
I.add_paragraph('以P15为例，缺血性卒中累计避免5.85万起，35–74岁可对接预后的新发队列对应约2,015例窗内死亡差和9,539个伤残生存年。抑郁对应约3.41万伤残生存年；伤残年是健康时间损失，无法据此直接统计伤残人数。高血压的下游心脑血管后果与其他行交叉，保留发病数，暂缺可独立归属的死亡与DALY。')
I.add_paragraph('痴呆的短随访风险比1.40产生较大的病例与死亡差，可能混入发病前活动下降造成的反向因果。改用长期随访1.01时，单年痴呆归因从37.72万降至约1.04万起。此项是合作审阅时最值得先决定的证据选择。')
heading(I,'费用、劳动与财政决策的解释边界',True)
I.add_paragraph('三种消化道癌症合计的15.68亿元为2025年价、六年窗内同类治疗费用估值。若各层实际服务匹配率均为一半，对应金额为7.84亿元；一半仅为算例。缺血性卒中的10.90亿元使用原研究价格，且仅在首次住院并存活一年等条件下适用。医疗费用分母和计价年影响金额，报表未将四项合为全国总额。')
I.add_paragraph('P15渐进对应6,505.85万新增达标就业人年；同一就业者可在多个年份计入。将RAND相关研究中观察到的工作损失差异应用于这些人年，得1.98亿至2.97亿个条件劳动日。工资折算衡量劳动时间的货币价值；宏观经济中的劳动力替代、资本、价格和产业反应需要另行建模。')
I.add_paragraph('疾病RR替换会传到同一疾病的发病、相应伤残和费用。劳动结果由达标就业人数与工作日系数推得，替换疾病RR不改变该计算。全国预算节约、政策实施成本、ICER与GDP增量在本轮均没有新的估计。')
heading(I,'哪些结论对假设最敏感')
I.add_paragraph('P15渐进的同期起效给128.52万起；若所有病种平均延后一年或三年起效，六年内分别剩86.11万与26.07万起。这个差异说明，在短随访窗内先改变活动、再改变结局的时间次序很重要。统一延迟是压力测试，不能据此指定各病真实潜伏期。')
I.add_paragraph('传播可获得的RR区间后，按疾病独立抽样得111.83万至146.78万起；完全同秩时扩为94.84万至164.97万。抑郁剂量代表值、我国未来不足率与服务覆盖的误差均未在这个区间充分体现。建议正文将条件与数字写在同一句，附录展示其余剂量、时滞和参数版本。')
I.add_paragraph('对标原文：Santos等，Lancet Global Health，doi:10.1016/S2214-109X(22)00464-8；Pearce等，JAMA Psychiatry，doi:10.1001/jamapsychiatry.2022.0609；RAND RR4291，doi:10.7249/RR4291。逐方法对应位置及原始中国数据出处见方法报告。')
I.save(F/'02_研究结果的解释与政策含义.docx')
M=doc('中国成年人身体活动不足研究方法','研究设定、数据来源、分层计算与标杆文献对应关系')
heading(M,'研究问题与反事实定义')
M.add_paragraph('研究限定中国大陆20岁及以上人群，观察窗口为2025—2030年。首先比较实际活动分组与全体达标两种状态的年度发病，衡量现有不足的归因负担；其次把不足者按目标和年份移入达标组，估计政策情景相对同期基准的增量。两问共用分母、风险参数与年龄性别分层。因果解释要求暴露改变后的风险可由观察性文献转用。')
tbl(M,['方法','对应研究','中国研究的处理'],[
 ['疾病别PAF与新发数量','Santos等[1]，图1、附表S1、S2、S6','沿用公式与病种列表，改用中国分层暴露与当年新发底数。'],['部分改善与全部达标','Lee等[3]；Hafner等[2] §4.1','借鉴反事实，考察不同目标、速度和等人数覆盖；具体路径自定。'],['抑郁与高血压的替换','Pearce等[4]表2；Chen等[5]独立效应分析','前者提供剂量曲线；后者是中国人群的参数出处。分组代表值与HR近似由本研究规定。'],['健康寿命','GBD[6]；中国卒中队列、糖尿病队列等','借鉴YLL/YLD定义，另构造避免事件队列。两篇标杆没有给出这套中国预后算法。'],['直接医疗费','Santos[1]正文费用表与图3–5','沿用按新发事件计价；中国按服务人群与疗程匹配并拆分窗口。'],['劳动与经济','RAND[2]附录A、D；期刊版BJSM','沿用劳动参与渠道与情景展示，中国估算至工资折值。'],['敏感性与不确定性','Santos[1]附录；Pearce[4]剂量分析','跨病相关、延迟路径、分层分配与跨窗费用属于本研究的检验。']])
heading(M,'人口、活动与发病底数',True)
M.add_paragraph('人口采用联合国WPP 2024中方案逐年人口。活动资料来自高星星等基于2018年全国监测的年龄性别表[8]。各层不足率在窗口内固定，20–29岁用调查18–29岁组近似；按每年人口重加权。2025年不足率为21.9661%。较早轮次的23.6441%源于另一套暴露构建，不能互换。')
M.add_paragraph('疾病率取GBD 2023中国分层发病导出或项目归档发病数。IHD及缺血性卒中使用直接分层率至95+；另10项按归档数量除以对应年份人口估算率，70岁及以上部分使用共同率。女性乳腺癌与子宫内膜癌仅用女性人口。所有年度固定年龄性别发病率。高龄细层的差异可来自人口分配。')
M.add_paragraph('高血压单独构造无病人口发病底数：各层人口×（1−该层高血压患病率）×［1−exp(−年龄别年发病密度)］。发病密度来自Liang等CHNS随访[8]，三个年龄档依次为每100无病人年2.6、5.7、11；性别共用。全层活动不足率代理无病者不足率。患病率使用项目既有分层校准值。')
heading(M,'由分层风险到归因发病')
M.add_paragraph('令p为分层不足率、R为不足相对达标的疾病风险比、I为同期总新发事件。PAF=p(R−1)/[1+p(R−1)]；归因事件A=I×PAF。将该层不足者的比例f移入达标组，更新后不足率为p(1−f)，PIF=fp(R−1)/[1+p(R−1)]，故避免事件=fA。全国结果先逐层计算再求和。该式要求层内改善者风险具代表性、参照风险稳定。Santos提供归因框架[1]；将分层PIF用于部分改善对应Lee等的研究问题[3]。')
M.add_paragraph('2026为窗口内的单年示例，六年为2025—2030含首尾年份。死亡等后果另循预后队列估算。数据单位为事件，可由同一人产生多种疾病事件。')
heading(M,'13种疾病风险参数与结局映射',True)
why=['Kyu分类；低达标类别代表合并达标组','Kyu分类；中国底数仅缺血性卒中','Kyu分类；低达标类别代表合并达标组','Chen模型IV，HR取倒数；20–44岁外推','Pearce整体抑郁，半量／推荐量；表型外推','Kivimäki短随访；远期1.01另检验','休闲活动分组代理全域活动','限女性；休闲活动分组','结肠风险外推结直肠','子宫内膜风险与子宫体归档口径匹配','食管腺癌风险外推整个食管癌','贲门癌风险外推整个胃癌','休闲活动分组代理全域活动']
tbl(M,['疾病','不足／达标风险比','用于风险传播的端点','来源与近似'],[[nm(n),f'{r[n]:.4f}','固定' if j==4 else f'{ci[j,0]:.3f}–{ci[j,1]:.3f}',why[j]] for j,n in enumerate(names)])
M.add_paragraph('除两项替换，其余11病沿用Santos附表S1[1]。七癌的原始活动对比来自Matthews等（J Clin Oncol，doi:10.1200/JCO.19.02407）。高血压R=1/0.886；抑郁R=0.82/0.75，其中4.4与8.8净MET·小时/周分别代表不足和达标，文献直接提供的是相对零活动的两点风险，同一曲线两点的协方差未取得。')
M.add_paragraph('研究以总活动量低于600 MET-min/周界定不足；休闲活动、净MET、参照类别与病例定义之间仍有差异。任何要求抑郁低于高血压的先验排序均未写入公式。痴呆远期对照及其余参数版本见电子附表。')
heading(M,'达标路径与等人数分配',True)
M.add_paragraph('设t=(年份−2025)/5，目标降幅g∈{0.15,0.25,0.50,0.75,1.00}。立即、线性、前快后慢及前慢后快的年度覆盖分别为g、gt、g(2t−t²)、gt²。线性P15六年覆盖依次为0%、3%、6%、9%、12%、15%，指原不足者当年已经达标的比例；各年的改善存量不能再跨年相加当作独立改善人数。R1立即取f=1。')
M.add_paragraph('P15借用WHO全球目标的幅度，采用中国同期模型基准；WHO以2010年为参照（who.int/news-room/fact-sheets/detail/physical-activity）。P25/P50/P75为梯度情景。RAND[2]情景1提供“不足者达标”的反事实，情景2与3还需要活动剂量分布；二分类不足率不足以识别其全部收益。')
M.add_paragraph('P15/P25等人数分配：先定当年全国转变人数M=全国不足人数×gt，再使目标年龄组内各层转变相同比例M/组内不足人数，其余层取零。对每年核对各方案总数相等且层内比例≤1。此项为本研究扩展，未估计实施费用。基准与24个改善方案并行，组内选择均不依个体健康状态。')
heading(M,'队列预后与健康寿命')
M.add_paragraph('每个年度新发队列年中进入，追踪至2030年末。死亡差来自病例与参照生存曲线差的逐期变化；YLL为相应死亡差×死亡年龄参考余寿，YLD为带病存活时间×年龄性别有效伤残权重，DALY仅在两项齐备时相加。GBD[6]提供定义；这些曲线与有限跟踪窗为本项目的本土化实现。')
M.add_paragraph('卒中采用中国CKB队列的生存曲线（Lancet Glob Health，doi:10.1016/S2214-109X(20)30069-3），限35–74岁；糖尿病采用中国队列HR（JAMA，doi:10.1001/jama.2016.19720），限30–79岁。癌症以全国五年相对生存重标上海登记的曲线形状（doi:10.1016/j.jncc.2024.06.005）。痴呆仅用香港病例与对照首年风险（doi:10.1159/000551194），抑郁仅按当次发作平均0.65年估算YLD。完整病种准入与系数见附表。')
heading(M,'医疗计价与劳动估值',True)
M.add_paragraph('参照Santos按归因新发事件乘医疗单价的方法[1]，将各年避免事件与中国受治患者对齐。用事件数×适龄比例×服务匹配比例×匹配均价×窗内支出占比求和。展示值取服务匹配率100%。三癌2011年价以一般CPI换为2025年价，固定疗程含诊前2月至诊后10月；均摊到诊断年前、当年、次年的权重为1/72、46/72、25/72。卒中首住院按发病年计，后续一年均摊两年；完整首年单价26,612.67元。中国研究原始出处、单位与价格年逐项列于附表。金额未贴现。')
M.add_paragraph('就业人年按各层新增达标人数×就业率计算；主口径20–64岁，另考察至74岁及就业率来源。既有2010年长表与七普局部信息匹配，60–64岁合计就业率34.43%，性别拆分为近似。沿用RAND研究的劳动损失渠道[2]，取每就业人年相当于3.04–4.57个工作日的低高设定。工资折算=劳动日×城镇单位年工资/248；两种工资分别为71,590、129,441元。未用工资折算值推导GDP。')
heading(M,'敏感性检验与复核')
M.add_paragraph('另比较同步起效、延迟1–3年、改善只维持一年及抑郁剂量代表值。10,000次分位抽样以RR对数尺度的分段正态近似分别匹配区间两端。同病各层与情景共享风险抽样。比较病种独立、同类共秩（三项心代谢同组、七癌同组，其余分别独立）、全病同秩三种设定。抽样只传播风险参数；抑郁点比值固定，端点跨1时保留负方向。')
M.add_paragraph('比较同一疾病同一发生年的分层系数时，以同一批模拟事件贯穿病例、健康和费用，劳动另由就业人年驱动。附表给出逐病结局分位、三癌同价合计的费用区间。全病死亡差涉及全因死亡重叠，未跨病种加总。文献提供比较风险和敏感性分析范式；具体抽样依赖与服务时点方案由本研究规定。')
M.add_page_break();bibliog(M);M.save(F/'03_研究方法与逐项文献依据.docx')
metrics=['避免事件',*health,'窗内']
jrows=[];crows=[]
for sc in main:
 csims={}
 for j,n in enumerate(names):
  m=a.疾病==n;ag=a.loc[m];p=ag.B0不足率;w=ag.B0新发事件*fractions[sc][m]
  ww=pd.DataFrame({'避免事件':w,**{me:w*ag['每例'+me] for me in health},'窗内':w*ag['窗内']/1e8}).groupby(p).sum(min_count=1)
  lo,hi=ci[j];mu=r[n];vr=mu*np.exp(g*np.where(g<0,np.log(mu/lo),np.log(hi/mu))/ndtri(.975));v=(vr[:,None]-1)*ww.index.to_numpy()
  draws=(v/(1+v))@ww.fillna(0).to_numpy()
  for k,me in enumerate(metrics):
   if ww[me].notna().any():
    low,hi2=np.quantile(draws[:,k],[.025,.975]);jrows.append([sc,n,me,detail.loc[(sc,n),me],low,hi2])
    if me=='窗内' and n in cancers:csims[j]=draws[:,k]
 for mode,indexes in [('独立',ix),('同组共秩',[groups[k] for k in groupids]),('全病共秩',[np.arange(10000)]*13)]:
  low,hi2=np.quantile(sum(v[indexes[j]] for j,v in csims.items()),[.025,.975]);crows.append([sc,mode,sum(detail.loc[(sc,n),'窗内'] for n in cancers),low,hi2])
yearby=q.groupby(['情景','年份','疾病'],sort=False)[['避免事件',*health,*cost]].sum(min_count=1).reset_index()
control=yearby[yearby.情景==base].copy();control.情景='B0 固定';control.loc[:,['避免事件',*health,*cost]]=control[['避免事件',*health,*cost]]*0
joint=pd.DataFrame(jrows,columns=['情景','疾病','指标','点估计','P2.5','P97.5'])
comp=json.load(open('burden25/data.json'));src=pd.DataFrame(comp['方法与来源'][1:5],columns=comp['方法与来源'][0])
previous=pd.read_excel(next(Path('current9').glob('*.xlsx')),'S6中国原值对照').rename(columns={'Unnamed: 0':'原分组','中国输入仿原文':'旧仿原文数量（含高血压患病代理，非新版发病）'})
meta=pd.DataFrame([
 ['窗口与范围','2025—2030年，中国大陆20岁及以上。主文2026为单年。'],
 ['汇总','事件单位为起；死亡差为例，YLL、YLD、DALY为年。各病死亡差不能相加。空白为缺乏适配的系数。'],
 ['费用','情景和病例分组金额单位均为亿元。三癌2025年价；卒中原价，100%服务匹配。各年结局按发病年分类。'],
 ['人口与分层','分层底数逐疾病重复人口，不能跨病种相加。补充表中的抑郁症=抑郁障碍；卒中（缺血性）=缺血性卒中。'],
 ['参数','主方案从Santos S1仅替换高血压与抑郁；历史及5病参数替代是同底数比较。'],
 ['风险区间','传播已提供的RR范围；逐病使用同一批抽样贯穿健康、费用。共秩假设只影响跨疾病的和。'],
 ['劳动','估算由活动变化驱动，与疾病RR无关；金额未贴现。既有劳动表中两项合计仅作比较，工资折算不能与医疗费用合计。'],
 ['历史对标','S6中国对照沿用2020—2030年仿原文的混合数量，不得与新版六年新发数合并。']],columns=['阅读项','定义'])
pr=df('policy3a','年度路径').iloc[:,:8].copy()
rc=pd.DataFrame({'疾病':names,'更新RR':r.values,'抽样低端':ci[:,0],'抽样高端':ci[:,1],'映射与限制':why})
asub=q.groupby(['情景','疾病','年龄段','性别'],observed=True)[['避免事件',*health,'窗内']].sum(min_count=1).reset_index()
# Calendar-year medical spending; preserve unit and service population.
cc=c[['疾病','诊断年','项目','计价单元（元）','前一年占比','当年占比','后一年占比']].copy()
qc=q.loc[(q.疾病.isin([*cancers,names[1]])) & ~((q.疾病==names[1]) & (q.年龄.str.extract(r'^(\d+)')[0].astype(int)>=80))]
cc=qc.groupby(['情景','疾病','年份'],as_index=False).避免事件.sum().merge(cc,left_on=['疾病','年份'],right_on=['疾病','诊断年'])
cal=[]
for off,labtime in [(-1,'前一年占比'),(0,'当年占比'),(1,'后一年占比')]:
 v=cc[['情景','疾病','诊断年','项目']].copy();v['支出日历年']=cc.诊断年+off;v['金额（亿元）']=cc.避免事件*cc['计价单元（元）']*cc[labtime]/1e8;cal.append(v)
cal=pd.concat(cal,ignore_index=True);costcal=cal.groupby(['情景','疾病','支出日历年'],as_index=False)['金额（亿元）'].sum()
assert np.allclose(costcal[costcal.支出日历年.between(2025,2030)].groupby(['情景','疾病'])['金额（亿元）'].sum().sort_index(),detail.窗内.dropna().sort_index())
subtypes=df('burden25','癌症亚型依据')
msub=pd.Series(np.nan,index=a.index)
msub[a.疾病==names[8]]=9779/20739;msub[a.疾病==names[10]]=.11
msub[a.疾病==names[11]]=np.where(a.loc[a.疾病==names[11],'性别']=='男',83167/319470,27281/136654)
st=[]
for scen,frac in fractions.items():
 for cancer in [names[8],names[10],names[11]]:
  mm=a.疾病==cancer;w=(a.归因事件*frac)[mm];st.append([scen,cancer,w.sum(),(w*msub[mm]).sum(),(w*a.窗内[mm]/1e8).sum(),(w*msub[mm]*a.窗内[mm]/1e8).sum()])
st=pd.DataFrame(st,columns=['情景','疾病','宽口径事件','匹配亚型事件','宽口径亿元','亚型亿元（沿用病种均价）'])
D.add_page_break();heading(D,'补充结果　费用的人群分布与临床亚型')
f,ax=plt.subplots(1,2,figsize=(9,3))
cg=q[q.情景.eq(base)].copy()
for axis,ll,tt in zip(ax,[list(cancers),[names[1]]],['三癌合计（2025年价）','卒中（研究原价）']):
 pvt=cg[cg.疾病.isin(ll)].groupby(['年龄段','性别'],observed=True).窗内.sum(min_count=1).unstack()
 pvt.plot.bar(ax=axis,rot=0);axis.set_title(tt);axis.set_ylabel('窗内直接医疗费用（亿元）')
fig(D,f,'图S1　P15渐进情景。对应Santos图4–5按人群分组并列费用的做法；原文分组为国家收入和地区，中国资料支持年龄及性别。')
tb=st[st.情景==base];tbl(D,['疾病','宽口径避免事件','限匹配亚型','宽口径费用（亿元）','限亚型费用（亿元）'],[[row.疾病,val(row.iloc[2]),val(row.iloc[3]),val(row.iloc[4],2),val(row.iloc[5],2)] for _,row in tb.iterrows()])
D.add_paragraph(f'表S1　将风险限用于结肠、食管腺癌及胃贲门癌时，P15三癌费用由15.68亿元变为{tb.iloc[:,5].sum():.2f}亿元。构成比来自中国医院样本或癌症登记，并假设匹配亚型仍适用病种均价。其余亚型在该敏感性计算的风险增量取零。该检验同时解释健康终点映射对经济估计的影响。')
D.save(F/'01_综合结果与标杆对照.docx')

hist=pd.DataFrame([
 ['Round 8　原三病主表','2025年',220107,None,None],
 ['Round 8　原三病主表','2025—2030年',None,113624,1451990],
 ['Round 8　原三病主表','2025—2034年',None,287615,2611925],
 ['Round 8　原三病主表','2025—2050年',None,1260019,9094618],
 ],columns=['版本','窗口','归因发病（起）','P15避免事件（起）','R1避免事件（起）'])
D.add_page_break();heading(D,'补充结果　与标杆中国估计及历史版本对照')
D.add_paragraph('Santos附表S6给出2020—2030年中国行。此前按原文的全国单一不足率、病例定义代理和全国人口增速进行同窗复算。下表保留该项比对，以显示仅更换数据来源与底数也会显著改变结果。')
tbl(D,['原表分组','Santos中国行（万）','中国资料仿原文（万）'],[[nm(str(v.iloc[0])),val(v.iloc[1]/1e4,2),val(v.iloc[2]/1e4,2)] for _,v in previous.iterrows()])
D.add_paragraph('表S2　两列均为11年。高血压使用患病底数代理，仿原文合计会混用存量与发病；原表中国行的痴呆字段缺值。2026年中国本研究的13病归因发病另见表1。')
heading(D,'较早的长期结果')
tbl(D,['原三病窗口','P15避免事件（起）','R1避免事件（起）'],[[v.iloc[1],val(v.iloc[3]),val(v.iloc[4])] for _,v in hist.iloc[1:].iterrows()])
D.add_paragraph('表S3　所据Round 8主表只含缺血性心脏病、缺血性卒中、女性乳腺癌，2025年不足率23.6441%。本次13病整合使用21.9661%的2025年起点，复算窗口至2030年。表S3保留原版公开的取整值，供追溯长期估计的出处。')
D.add_page_break();bibliog(D);D.save(F/'01_综合结果与标杆对照.docx')

excel={'历史三病与长期窗口':hist,'医疗费按支出日历年':costcal,'癌症亚型覆盖比较':st,'亚型原始构成来源':subtypes,
 '阅读说明':meta,'文献结果逐项对照':pd.DataFrame(matches,columns=['结果模块','原文定位','原文结果','中国对应']),
 '主方案与版本并列':old,'分层底数与系数':a,'原始暴露与底数出处':src,
 '风险参数与范围':rc,'年度分层负担':a.groupby(['年份','疾病','年龄段','性别'],observed=True)[['B0新发事件','归因事件']].sum().reset_index(),
 '政策年度暴露':pr,'等人数分配':df('eq2030','分层分配'),
 '逐年逐病政策结局':pd.concat([control,yearby]),'六年情景与病种':detail.reset_index(),'分年龄性别政策收益':asub,
 'P15时滞与剂量':pd.Series(lag,name='六年避免事件').rename_axis('设定').reset_index(),'风险传播与依赖':risk,
 '同批风险逐病健康及费用':joint,'三癌同价费用风险传播':pd.DataFrame(crows,columns=['情景','依赖','三癌亿元点估计','P2.5','P97.5']),
 '预后模型方法':df('health5b','方法说明'),'预后原始数据来源':df('health5b','来源与输入'),
 '医保与医疗价格适配':df('med4audit','13病种费用判断'),'医疗服务价格来源':df('med4b','每千例费用'),'费用价格换算':df('med4b','价格换算'),
 '劳动逐年分层方案':df('labor6b','年度就业人年'),'劳动六年结果':lab,'就业等资料出处':df('labor6b','说明与出处'),
 'S6同窗历史仿原文':previous}
with pd.ExcelWriter(F/'04_综合结果分层数据与文献对照.xlsx',engine='xlsxwriter') as ew:
 for sn,data in excel.items():
  data.to_excel(ew,sheet_name=sn,index=False);w=ew.sheets[sn];w.freeze_panes(1,1);w.autofilter(0,0,len(data),len(data.columns)-1)
  for j,col in enumerate(data.columns):
   w.set_column(j,j,min(88,max(14,len(str(col))*2+2,2*int(data.iloc[:30,j].astype(str).str.len().quantile(.8))+1)))
# independent checks on derived outcomes and coverage
assert np.allclose(yrs.loc['P15 渐进',2030],.15*yrs.loc['R1 立即',2030])
assert np.allclose((a.PAF*a.B0新发事件),a.归因事件)
assert np.allclose(q.loc[q.情景==base,'避免事件'],a.P15渐进)
assert np.isclose(a.loc[(a.年份==2026),'参数表替代事件'].sum()/1e4,236.62,atol=.005)
assert len(fractions)==24 and len(detail)==24*13 and len(yearby)==24*13*6
b=e.groupby(['目标','方案','年份']).多达标人数.sum().unstack('方案');assert np.allclose(b,b.iloc[:,[0]].to_numpy())
assert (e.层内转变比例.between(0,1)).all()
assert np.allclose(risk.query("依赖=='全病共秩'")['P2.5'],joint.query("指标=='避免事件'").groupby('情景',sort=False)['P2.5'].sum().reindex(main))
print('Verified',len(a),'input strata,',len(yearby),'scenario-year-disease rows,',len(excel),'worksheets.')
