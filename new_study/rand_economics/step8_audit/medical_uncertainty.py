"""Propagate V1.2L health draws to the seven matched Step 7 care pathways."""
import argparse
import hashlib
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit, logit, ndtri

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "step7_medical_close"))
from extract import cohort

N = 10000
GRID = ndtri((np.arange(N) + .5) / N)
Z = ndtri(.975)
CORE = {"IHD","IS"}
KEY = ["year","sex","age_group"]
TARGETS = {"B0 固定":"B0","P15 渐进":"P15","R1 渐进":"R1"}


def split_normal(row, scores, transform, inverse):
    lo, mid, hi = transform(row[["低端","中心","高端"]].to_numpy(dtype=float))
    return inverse(mid + scores * np.where(scores < 0, mid - lo, hi - mid) / Z)


def cost_weights(records, hazards):
    """Each row is a vector of calendar-year spending for one avoided incident case."""
    stroke = ROOT/"step7_stroke_breast"
    units = pd.read_csv(stroke/"output/unit_costs.csv").set_index("item").unit_CNY2025
    params = pd.read_csv(stroke/"data/parameters.csv").set_index("key").value
    survival = (1 - params.stroke_inpatient_fatality) * (1 - params.stroke_postdischarge_fatality)
    admit = pd.read_csv(stroke/"data/admissions.csv").set_index(["sex","age_group"])
    rates = admit.admitted / admit.incident_IS
    colon = pd.read_csv(ROOT/"step7_colon/output/unit_costs.csv").query("price_id=='ningbo' and stratum=='all'").cny_2025.item()
    others = pd.read_csv(ROOT/"step7_medical_close/output/summary.csv").query(
        "scenario=='P15' and variant in ['coverage_10pct','one_index_admission_per_10_incident']").set_index("disease")
    weights = np.zeros((len(records), 7))  # 2025–2030 plus an uncounted 2031 bin.
    for i, row in enumerate(records.itertuples(index=False)):
        d, age, t = row.disease, row.age_start, row.year - 2025
        if d == "IS" and age < 80:
            band = "20-44" if age < 45 else "45-64" if age < 65 else "65+"
            q = rates.loc[row.sex,band]
            weights[i,t] += q * units.stroke_HQMS_2023_admission
            weights[i,t:t+2] += .5 * q * survival * units.stroke_survivor_follow
        elif d == "breast_cancer":
            assert row.sex == "Female"
            weights[i,t:t+2] = .5 * params.coverage_illustration * units.breast_case_mix
        elif d == "colorectal_cancer":
            weights[i,t] = .8 * colon
        elif d in ["IHD","stomach_cancer"]:
            weights[i,t] = .1 * others.loc[d,"unit_cny2025"]
        elif d == "hypertension" or (d == "T2D" and 35 <= age < 80):
            for period in cohort(row._replace(avoided_events=1.), hazards):
                spending_year, py = period[5], period[7]
                weights[i,spending_year-2025] += .1 * py * others.loc[d,"unit_cny2025"]
    return weights[:,:6] / 1e8


def main(path):
    with path.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest() == "c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8"
    with zipfile.ZipFile(path) as z:
        def read(member):
            with z.open(member) as f:
                return pd.read_csv(f,compression="gzip" if member.endswith(".gz") else None)
        raw = read("audit/prior/scenario_cells.csv.gz")
        params = read("audit/core/output/parameters.csv").set_index(["输入","键"])
        archived = read("audit/core/output/core_draws.csv.gz")
        with np.load(io.BytesIO(z.read("audit/core/output/ranks.npz"))) as ranks:
            scores = {k:GRID[ranks[k]] for k in ranks.files}
        c18 = read("audit/cancer/output/GLOBOCAN_2024_by_age.csv").query("cancer_code==8")
        hazards = read("branch/input/background.csv").set_index("age")
        health = read("data/policy_intervals.csv").set_index("key")
        alt_ht = read("audit/prior/annual.csv").query("source=='Liu_point' and year!='2025–2030'")
    # Check the entire common exposure grid independently of both costing implementations.
    src = raw[raw.scenario.isin(TARGETS)].copy()
    src.scenario = src.scenario.map(TARGETS)
    fields = ["scenario",*KEY]
    v = src[fields+["population","p_inactive","policy_p"]].drop_duplicates().set_index(fields).sort_index()
    e = pd.read_csv(ROOT/"round1/data/scenario_cells.csv").set_index(fields).loc[:,v.columns].sort_index()
    pd.testing.assert_frame_equal(e,v,check_dtype=False,atol=1e-10,rtol=0)
    assert len(e) == 612
    panel = pd.read_csv(HERE/"output/annual_comparison.csv",na_values="NE").set_index(["scenario","year"])
    national = pd.read_csv(ROOT/"step6_medical/data/annual_health.csv",na_values="NE").set_index(["disease","scenario","year"])
    branches = ["IHD","IS","T2D","hypertension","breast_cancer","colorectal_cancer","stomach_cancer"]
    report = []
    for disease in branches:
        d = src[(src.disease==disease)&(src.scenario=="P15")].copy().reset_index(drop=True)
        assert not d.duplicated(KEY).any()
        d["age_start"] = d.age_group.str.extract(r"^(\d+)")[0].astype(int)
        if disease=="colorectal_cancer":
            ages = pd.MultiIndex.from_arrays([d.sex,d.age_start.clip(upper=85)])
            rate = c18.set_index(["sex","age_start"]).eval("total / total_pop").reindex(ages).to_numpy()
            d["eligible_baseline"] = d.population * rate
        cost_by_year = cost_weights(d,hazards)
        annual_goal = (d.year.to_numpy()-2025)/5.
        p0 = d.p_inactive.to_numpy()
        def events(risk, p, base):
            excess = risk - 1
            return base * p * excess / (1 + p*excess)
        if disease == "hypertension":
            full = d.attributable.to_numpy()
        else:
            full = events(d.effective_ratio.to_numpy(),p0,d.eligible_baseline.to_numpy())
        for sc, target in [("B0",0.),("P15",.15),("R1",1.)]:
            numbers = full * annual_goal * target
            check = pd.Series(numbers).groupby(d.year).sum()
            np.testing.assert_allclose(check,national.loc[(disease,sc),"avoided_events"].sort_index(),atol=1e-6,rtol=0)
            np.testing.assert_allclose(numbers @ cost_by_year, panel.loc[sc,"medical_100m_"+disease],atol=1e-8,rtol=0)

        # Draws affect incidence; prices, care, survival and payment dates remain at Step 7 reference.
        unit_value = np.column_stack([np.ones(len(d)),cost_by_year.sum(axis=1),cost_by_year @ (1.03**(-np.arange(6)))])
        modes = ["joint_health","risk_only"] if disease in CORE else ["risk_only"]
        if disease=="hypertension":
            modes = ["alternative_Liu_RR"]
        for mode in modes:
            if mode=="alternative_Liu_RR":
                changed = events(1/.94,p0,d.eligible_baseline) * annual_goal
                alt = pd.Series(changed*.15).groupby(d.year).sum().to_numpy()
                np.testing.assert_allclose(alt,alt_ht.sort_values("year").hypertension_events,rtol=0,atol=1e-6)
                draws = (changed @ unit_value)[:,None]
            else:
                risk = split_normal(params.loc[("RR",disease)],scores["rr|"+disease],np.log,np.exp)
                draws = np.zeros((3,N))
                for i, row in enumerate(d.itertuples(index=False)):
                    p, base = row.p_inactive, row.eligible_baseline
                    if mode=="joint_health":
                        low = row.age_start
                        band = "18-29" if low<30 else "70+" if low>=70 else f"{low//10*10}-{low//10*10+9}"
                        code = "95+" if low>=95 else row.age_group
                        prob = params.loc[("不足率",f"{row.sex} {band}")]
                        p = split_normal(prob,scores[f"p|{row.sex}|{band}"],logit,expit)
                        incidence = params.loc[("发病率",f"{disease} {row.sex} {code}")]
                        sigma = np.log(incidence["高端"]/incidence["低端"])/(2*Z)
                        base *= np.exp(-sigma*sigma/2 + sigma*scores[f"inc|{disease}|{row.sex}|{code}"])
                    draws += unit_value[i,:,None] * (annual_goal[i] * events(risk,p,base))
                if disease in CORE:
                    label = {"risk_only":"仅RR","joint_health":"联合参考"}[mode]
                    old = archived[(archived["方案"]==label)&(archived["病种"]==disease)].sort_values("draw_id")
                    np.testing.assert_array_equal(old.draw_id,np.arange(1,N+1))
                    np.testing.assert_allclose(draws[0]*.15,old["六年P15"],atol=1e-6,rtol=0)
                if mode=="joint_health" or disease not in CORE:
                    np.testing.assert_allclose(np.quantile(draws[0]*.15,[.025,.975]),
                                          health.loc[disease,["low","high"]].astype(float),atol=.6,rtol=0)
            for sc, target in [("P15",.15),("R1",1.)]:
                amount = draws * target
                point = (full*annual_goal*target) @ unit_value
                for j, metric in enumerate(["avoided_cases","savings_100m","pv3_100m"]):
                    if mode=="alternative_Liu_RR":
                        stats = [np.nan,amount[j,0],np.nan,np.nan]
                    else:
                        stats = [*np.quantile(amount[j],[.025,.5,.975]),np.mean(amount[j]<0)]
                    report.append([sc,disease,mode,metric,point[j],*stats,amount.shape[1]])
    pd.DataFrame(report,columns=["scenario","disease","mode","metric","reference_point","p025",
                 "median_or_alternative","p975","fraction_below_zero","n"]).to_csv(
                 HERE/"output/medical_uncertainty.csv",index=False,na_rep="NA")
    print("All 7 care pathways match frozen annual counts and costs. All 40,000 paired core incidence values match their original draw IDs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
