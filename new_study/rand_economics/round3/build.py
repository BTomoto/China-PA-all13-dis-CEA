"""Build the step-one input handoff, without estimating policy outcomes."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
ECON = ROOT.parent
DATA = ROOT / "data"
R1, R2 = ECON / "round1" / "data", ECON / "round2" / "data"
KEY = ["year", "age_group", "sex"]


def check_same(a, b, atol=1e-7):
    np.testing.assert_allclose(a, b, rtol=0, atol=atol)


def mortality_inputs():
    exposure = pd.read_csv(R1 / "scenario_cells.csv")
    death = pd.read_csv(R2 / "mortality_wpp.csv")
    employment = pd.read_csv(R2 / "employment_census2020.csv")
    observations = pd.read_csv(R2 / "mortality_national_check.csv").set_index("year").loc[2025]
    crude_factor = observations.nbs_crude_rate_per_1000 / observations.wpp_crude_rate_per_1000
    count_ratio = observations.nbs_deaths_people / observations.wpp_deaths_people
    anchor = pd.DataFrame([
        ("原始WPP", 1.0, "主分析", "各年各层采用WPP原始中心死亡率"),
        ("2025中外粗死亡率比", crude_factor, "结构敏感性", "该系数乘各年各层mx，保留逐年变化，假设年龄性别间偏差同比例"),
        ("2025中外死亡总数比", count_ratio, "仅核对", "同时受人口规模和率影响，不用于调整各层mx")
    ], columns=["方案", "factor", "用途", "说明"])
    stock = exposure.loc[exposure.scenario == "B0", KEY + ["population", "p_inactive"]]
    assert stock.set_index(KEY).index.is_unique and len(stock) == 204
    for _, group in exposure.groupby("scenario"):
        linked = group.merge(stock, on=KEY, suffixes=("", "_base"), validate="one_to_one")
        assert len(linked) == 204
        check_same(linked.population, linked.population_base)
        check_same(linked.p_inactive, linked.p_inactive_base)
    p = exposure.pivot(index=KEY, columns="scenario", values="policy_p").rename(
        columns={s: "p_" + s for s in ["B0", "P15", "R1"]}).reset_index()
    panel = stock.merge(p, on=KEY, validate="one_to_one").merge(death, on=KEY, validate="one_to_one")
    assert len(panel) == 204 and set(panel.year) == set(range(2025, 2031))
    check_same(panel.p_inactive, panel.p_B0)
    panel["start_age"] = panel.age_group.str.extract(r"^(\d+)")[0].astype(int)
    panel["working_age"] = panel.start_age.between(20, 64)
    workers = employment.loc[employment.in_main_age_range, ["age_group", "sex", "census_ratio"]]
    panel = panel.merge(workers, on=["age_group", "sex"], how="left", validate="many_to_one")
    assert panel.census_ratio.notna().equals(panel.working_age) and panel.working_age.sum() == 108
    rr = pd.read_csv(R1 / "pa_mortality_candidates.csv").query("research == 'RAND2019'").copy()
    rr["sex"] = rr["性别"].map({"女": "Female", "男": "Male"})
    rr = rr.set_index("sex")
    for field, name in [("估计值", "rr_moderate"), ("95%下限", "rr_lo"), ("95%上限", "rr_hi")]:
        panel[name] = panel.sex.map(rr[field]).where(panel.working_age)
    panel["q_baseline"] = -np.expm1(-panel.mx)
    check_same(panel.q_baseline, panel.annual_probability_constant_mx, 1e-10)
    panel["mx_sensitivity_crude_anchor"] = panel.mx * crude_factor
    check_same((panel.p_P15 + (panel.year - 2025) / 5 * 0.15 * panel.p_B0), panel.p_B0, 1e-10)
    check_same(panel.p_R1, panel.p_B0 * (1 - (panel.year - 2025) / 5), 1e-10)
    assert panel.loc[panel.working_age, ["rr_moderate", "rr_lo", "rr_hi"]].notna().all().all()
    # Input compatibility check on the annual probability scale, under the binary exposure model.
    w = panel[panel.working_age]
    q_low = w.q_baseline / (w.p_B0 + (1 - w.p_B0) * w.rr_moderate)
    q_active = q_low * w.rr_moderate
    assert q_low.between(0, 1).all() and q_active.between(0, 1).all()
    check_same(w.p_B0 * q_low + (1 - w.p_B0) * q_active, w.q_baseline, 1e-14)
    out = panel.sort_values(["year", "start_age", "sex"])[KEY + [
        "working_age", "population", "p_B0", "p_P15", "p_R1", "mx", "q_baseline",
        "mx_sensitivity_crude_anchor", "census_ratio", "rr_moderate", "rr_lo", "rr_hi"]]
    return out, anchor


def economic_controls():
    ref = pd.read_csv(DATA / "nbs_2023_controls.csv", dtype={"yearbook_table_suffix": str})
    v = ref.set_index(["yearbook_table_suffix", "item"]).value
    fof = pd.read_csv(R2 / "fof_3_15.csv").set_index("row")
    io_va = pd.read_csv(R2 / "io_3_21.csv").set_index("row")
    use = pd.read_csv(R2 / "io_3_22.csv").set_index("row").loc["total"]
    national = v["01", "gdp"]
    c = fof.at["实际最终消费", "domestic_use"]
    k = fof.at["资本形成总额", "domestic_use"]
    nx = use.exports - use.imports
    tax = fof.at["生产税净额", "domestic_resource"]
    labour = fof.at["劳动者报酬", "domestic_use"]
    transfers = fof.at["实物社会转移", "households_resource"]
    hh = fof.at["实际最终消费", "households_use"] - transfers
    gov = fof.at["实际最终消费", "government_use"] + transfers
    check_same(national, c + k + nx)
    check_same(national, fof.at["增加值", "domestic_resource"])
    check_same(national, v["06", "gdp"])
    check_same(hh + gov, c)
    for tag, val in [("gdp", national), ("consumption", c), ("capital", k), ("net_exports", nx)]:
        check_same(val, v["10", tag], .51)
    for tag, val in [("exports", use.exports), ("imports", use.imports), ("households", hh), ("government", gov),
                     ("fixed", fof.at["固定资本形成总额", "domestic_use"]), ("inventories", fof.at["存货变动", "domestic_use"])]:
        check_same(val, v["11", tag], .51)
    hard = "基年全国总量"
    sub = "与上级总量嵌套；保留原表取整差"
    bank = [
        ("GDP", io_va.at["value_added", "sum"], national, "表3-1、3-6、3-15；表3-10独立核对", hard),
        ("劳动者报酬", io_va.at["labour", "sum"], labour, "表3-15国内运用；表3-21同值", hard),
        ("生产税净额", io_va.at["net_production_taxes", "sum"], tax, "表3-15国内来源", hard),
        ("其余增加值合计", io_va.at["depreciation", "sum"] + io_va.at["operating_surplus", "sum"],
         national-labour-tax, "GDP扣劳动者报酬和生产税净额；投入产出列为折旧加营业盈余", "派生余额；资本分项随后处理"),
        ("最终消费", use.consumption, c, "表3-15国内合计，与表3-10核对", hard),
        ("居民最终消费支出", use.hh, hh, "表3-15住户实际消费扣实物社会转移，与表3-11核对", sub),
        ("政府最终消费支出", use.government, gov, "表3-15政府实际消费加实物社会转移，与表3-11核对", sub),
        ("资本形成", use.capital, k, "表3-15国内合计，与表3-10核对", hard),
        ("固定资本形成", use.fixed_capital, fof.at["固定资本形成总额", "domestic_use"], "表3-15与3-11", sub),
        ("存货变动", use.inventories, fof.at["存货变动", "domestic_use"], "表3-15与3-11", sub),
        ("出口", use.exports, use.exports, "表3-22与3-11", hard),
        ("进口", use.imports, use.imports, "表3-22与3-11", hard),
        ("货物服务净出口", nx, nx, "出口减进口，与表3-10核对", "派生检查"),
        ("资金流量表净出口转贸易口径", -fof.at["净出口", "rest_of_world_resource"], nx, "左值为表3-15国外来源取相反数", "机构对外账户差额单列；不计入情景收益"),
    ]
    bridge = pd.DataFrame(bank, columns=["项目", "source_amount", "control_amount", "control_basis", "用途"])
    bridge["control_minus_source"] = bridge.control_amount - bridge.source_amount
    reclass = bridge.set_index("项目").control_minus_source
    check_same(reclass["最终消费"] + reclass["资本形成"], reclass["GDP"])
    check_same(national - c - k + fof.at["净出口","rest_of_world_resource"], reclass["资金流量表净出口转贸易口径"])
    check_same(labour, io_va.at["labour", "sum"])
    anchors = pd.read_csv(R1 / "nbs_2025_benchmarks.csv").set_index("id")["值"] * 10
    broad = []
    for tag, n in [("gdp","全国"),("primary","第一产业"),("secondary","第二产业"),("tertiary","第三产业")]:
        finish = anchors["gdp" if tag=="gdp" else "va_"+tag]
        begin = v["01", tag]
        broad.append((n, begin, finish, finish/begin))
    broad = pd.DataFrame(broad, columns=["范围","current_2023","current_2025","nominal_ratio"])
    check_same(broad.current_2023.iloc[1:].sum(),national)
    check_same(broad.current_2025.iloc[1:].sum(),broad.current_2025.iloc[0])
    ids = pd.read_csv(R2 / "sectors.csv").sector.tolist()
    groups = [
        ("农林牧渔业",ids[0:1],["agriculture"]),("采矿业",ids[1:2],["mining"]),
        ("制造业",ids[2:10],["manufacturing"]),("电热燃水",ids[10:11],["utilities"]),
        ("建筑",ids[11:12],["construction"]),("批发零售",ids[12:13],["trade"]),
        ("交通仓储邮政",ids[13:14],["transport"]),("住宿餐饮",ids[14:15],["hotel"]),
        ("信息服务",ids[15:16],["information"]),("金融",ids[16:17],["finance"]),
        ("房地产",ids[17:18],["real_estate"]),("租赁商务",ids[18:19],["business"]),
        ("其余服务",ids[19:20],["research","environment","resident_services","education","health","culture","public_admin"])]
    assert [i for _, ss, _ in groups for i in ss] == ids
    assert set(x for _,_,gg in groups for x in gg) == set(v["06"].index)-{"gdp"}
    cross = pd.DataFrame([(label,"|".join(ss),"|".join(gg),
                           io_va.loc["value_added", ss].sum(),sum(v["06", g] for g in gg))
                          for label,ss,gg in groups],
                         columns=["比较组","product_ids","industry_ids","io_product_va","industry_va"])
    cross["industry_minus_product"] = cross.industry_va-cross.io_product_va
    check_same(cross.industry_va.sum(),national,1)
    check_same(cross.io_product_va.sum(),io_va.at["value_added","sum"],1.05)
    return bridge,broad,cross


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    verify_only=parser.parse_args().verify_only
    panel,anchor=mortality_inputs()
    bridge,broad,cross=economic_controls()
    tables=[("step2_inputs",panel,"%.12g"),("death_anchor_rules",anchor,"%.12g"),
            ("national_account_bridge",bridge,"%.1f"),("gdp_price_year_anchors",broad,"%.11g"),
            ("product_industry_check",cross,"%.1f")]
    for name, data, fmt in tables:
        rendered=data.to_csv(index=False,float_format=fmt,lineterminator="\n").encode()
        path=DATA/(name+".csv")
        if verify_only:
            if rendered != path.read_bytes(): raise ValueError(f"{name} differs from stored result")
        else:
            path.write_bytes(rendered)
        print(name,len(data),hashlib.sha256(rendered).hexdigest()[:12])


if __name__ == "__main__":
    main()
