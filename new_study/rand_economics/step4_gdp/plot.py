"""Annual mortality-channel GDP paths under the two principal timing assumptions."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pandas as pd
from pathlib import Path

HERE=Path(__file__).resolve().parent
plt.rcParams.update({"font.family":["Noto Sans CJK JP","DejaVu Sans"],"svg.fonttype":"path",
                     "svg.hashsalt":"china-pa-gdp-2025","axes.unicode_minus":False})
x=pd.read_csv(HERE/"data/gdp_annual.csv").query(
    "macro_variant=='central' and spec=='reference' and employment_weight=='census_2020'")
fig,axes=plt.subplots(1,2,figsize=(9,3.8))
for ax,scenario,title in zip(axes,["P15","R1"],["P15 · 不足率相对降低15%","R1 · 全部不足者达标"]):
    for t,c,style,label in [("immediate","#155C66","-","达标当年完整起效"),
                            ("five_year_buildup","#AD582A","--","五年逐步起效")]:
        d=x[(x.scenario==scenario)&(x.timing==t)].sort_values("year")
        ax.plot(d.year,d.gain_100m,style,color=c,marker="o",markersize=4,lw=2,label=label)
        ax.annotate(f"{d.gain_100m.iloc[-1]:.2f}",(2030,d.gain_100m.iloc[-1]),
                    xytext=(5,0),textcoords="offset points",va="center",color=c,fontsize=9)
    ax.set_title(title,loc="left",fontsize=13)
    ax.set(xlim=(2024.85,2030.85),ylim=(0,22 if scenario=="P15" else 145),xticks=list(range(2025,2031)))
    ax.yaxis.set_major_locator(MaxNLocator(5));ax.grid(axis="y",color="#dde2e3",linewidth=.65)
    ax.spines[["right","top"]].set_visible(False);ax.tick_params(axis="both",labelsize=9)
axes[0].set_ylabel("年度实际GDP增量（亿元，2025年价格）")
fig.legend(*axes[0].get_legend_handles_labels(),loc="lower center",ncol=2,frameon=False)
fig.subplots_adjust(left=.11,right=.98,bottom=.22,top=.88,wspace=.27)
fig.savefig(HERE/"gdp_paths.svg",metadata={"Date":None},bbox_inches="tight")
