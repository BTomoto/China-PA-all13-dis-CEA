"""Plot the published GDP paths and disease-specific conditional uncertainty separately."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import pandas as pd

ROOT = Path(__file__).resolve().parent
out = ROOT/"output"
annual = pd.read_csv(out/"annual_comparison.csv")
unc = pd.read_csv(out/"medical_uncertainty.csv").query("scenario=='P15' and metric=='savings_100m'")
unc = unc[(unc["mode"]!="risk_only") | ~unc.disease.isin(["IHD","IS"])].set_index("disease")
plt.rcParams.update({"font.family":"Noto Sans CJK JP","font.size":10,"axes.unicode_minus":False,
                     "axes.spines.top":False,"axes.spines.right":False})
fig, (g,m) = plt.subplots(1,2,figsize=(13.5,6.9),gridspec_kw={"width_ratios":[1,1.2]})
fig.subplots_adjust(left=.075,right=.965,top=.845,bottom=.195,wspace=.56)
blue,green,orange = "#24577A","#13806C","#AD512F"
for scenario,color in [("R1",blue),("P15",green)]:
    df = annual[annual.scenario==scenario]
    for timing,style,label in [("immediate","-","当年充分"),("five_year_buildup","--","五年逐步")]:
        g.plot(df.year,df["real_GDP_100m_"+timing],color=color,linestyle=style,lw=2,marker="o",
               markersize=3,label=f"{scenario} · {label}")
g.set_title("A   减少早死带来的年度实际GDP收益",loc="left",fontweight="bold",pad=18)
g.set_ylim(-4,141); g.set_xticks(range(2025,2031)); g.set_yticks(range(0,141,20))
g.set_ylabel("当年相对基准的GDP增量（亿元）"); g.set_xlabel("年份")
g.grid(axis="y",color="#e4e8ea"); g.legend(frameon=False,loc="upper left")
names=[("IS","缺血性卒中"),("IHD","缺血性心脏病"),("colorectal_cancer","结肠癌"),
       ("breast_cancer","女性乳腺癌"),("T2D","2型糖尿病"),("stomach_cancer","胃贲门癌"),
       ("hypertension","高血压"),("bladder_cancer","膀胱癌"),("kidney_cancer","肾癌"),
       ("oesophageal_cancer","食管腺癌"),("depression","抑郁障碍"),
       ("AD_and_other_dementias","痴呆"),("uterine_cancer","子宫内膜癌")]
m.set_title("B   P15情景下六年直接医疗支出节约",loc="left",fontweight="bold",pad=18)
m.axvline(0,color="#829099",lw=.9,zorder=0)
for y,(d,name) in enumerate(names):
    if d not in unc.index:
        msg="缺匹配的就医利用量" if y<10 else "六年政策发病差待定"
        m.text(.10,y,msg,color="#6b7580",va="center",fontsize=9)
        continue
    row=unc.loc[d]
    if d=="hypertension":
        m.scatter(row.median_or_alternative,y,marker="D",color=orange,s=35,zorder=3)
    else:
        m.plot([row.p025,row.p975],[y,y],color=blue,lw=2.3,solid_capstyle="round")
    m.scatter(row.reference_point,y,color=blue,s=32,zorder=3)
m.set_yticks(range(len(names)),[name for _,name in names])
m.set_ylim(12.7,-.75);m.set_xlim(-.28,5.65);m.set_xticks([0,1,2,3,4,5])
m.tick_params(axis="y",length=0,pad=7);m.spines["left"].set_visible(False)
m.set_xlabel("2025—2030年累计（亿元）")
m.axhline(6.5,color="#d8dedf",lw=.8)
handles=[Line2D([],[],marker="o",color=blue,lw=0,label="原设定点值"),
         Line2D([],[],color=blue,lw=2,label="健康参数抽样的95%区间"),
         Line2D([],[],marker="D",color=orange,lw=0,label="替换高血压效应来源")]
fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.67,.075),ncol=3,
           frameon=False,handletextpad=.4,columnspacing=1.1,fontsize=9)
fig.suptitle("身体活动改善的经济影响  |  中国，2025—2030年",x=.075,ha="left",y=.965,
             fontsize=17,fontweight="bold",color="#223742")
fig.text(.075,.045,"金额为2025年不变价。右图沿用各病诊疗与覆盖条件，横线仅反映纳入抽样的健康参数。",fontsize=10,color="#425560")
fig.savefig(out/"economic_results.png",dpi=155,facecolor="white")
