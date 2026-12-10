"""Check demographic contributions and mortality source sensitivity in the RAND pathway."""
from pathlib import Path
import gzip
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
sys.path.insert(0, str(ROOT / "step2_round1"))
import estimate as mortality

NATIONAL = ["spec", "scenario", "timing"]
SPECS = ("reference", "nbs_scaled", "gbd2023_fixed", "wpp2025_fixed",
         "rand_weaker", "rand_stronger", "he2024_external")
TIMINGS = ("immediate", "within_year_linear", "five_year_buildup")
MEASURES = mortality.MEASURES


def calibrate_he(q, p):
    # Match all-cause mortality to a mixture of annual probabilities, not a mean of hazards.
    stable = pd.read_csv(DATA / "he2024_stable_activity.csv").set_index("contrast")
    stable_hr = stable.loc["moderate_to_moderate", "adjusted_hr"]
    assert stable.loc["high_to_high", "adjusted_hr"] == stable_hr
    source = pd.read_csv(ROOT / "round1/data/pa_mortality_candidates.csv")
    changed_hr = source.loc[(source.research == "He2024") & (source["暴露或变化"] == "低至中"), "估计值"].item()
    lo = -np.log1p(-q)
    hi = lo / stable_hr
    for _ in range(55):
        h = (lo + hi) / 2
        risk = p * -np.expm1(-h) + (1 - p) * -np.expm1(-stable_hr * h)
        lo, hi = np.where(risk < q, h, lo), np.where(risk < q, hi, h)
    h = (lo + hi) / 2
    return -np.expm1(-h), -np.expm1(-stable_hr * h), -np.expm1(-changed_hr * h)


def model_inputs(frozen, spec, gbd):
    cells = frozen.copy()
    groups = ["sex", "age_group"]
    mx = cells.mx
    if spec == "nbs_scaled":
        mx = cells.mx_sensitivity_crude_anchor
    elif spec == "gbd2023_fixed":
        mx = pd.Series(cells.set_index(groups).index.map(gbd), index=cells.index)
    elif spec == "wpp2025_fixed":
        rates = cells.loc[cells.year == 2025, groups + ["mx"]].drop_duplicates().set_index(groups).mx
        mx = pd.Series(cells.set_index(groups).index.map(rates), index=cells.index)
    q = -np.expm1(-mx.to_numpy())
    if spec not in ("nbs_scaled", "gbd2023_fixed", "wpp2025_fixed"):
        np.testing.assert_allclose(q, cells.q_baseline, rtol=1e-10)
        q = cells.q_baseline.to_numpy()
    p = cells.p_B0.to_numpy()
    if spec == "he2024_external":
        qi, stable, changed = calibrate_he(q, p)
    else:
        rr_name = {"rand_weaker": "rr_hi", "rand_stronger": "rr_lo"}.get(spec, "rr_moderate")
        rr = cells[rr_name].to_numpy()
        qi = q / (p + (1 - p) * rr)
        stable = changed = qi * rr
    np.testing.assert_allclose(p * qi + (1 - p) * stable, q, atol=1e-13, rtol=0)
    assert np.all((qi >= changed) & (qi < 1) & (changed > 0))
    cells["q_baseline"] = q
    cells["q_inactive"] = qi
    # simulate() uses q_active only for risk among NEWLY active people.
    cells["q_active"] = changed
    return cells


def summarise(detail):
    annual = detail.groupby(NATIONAL + ["year"], as_index=False)[MEASURES].sum()
    annual["net_pct_baseline"] = 100 * annual.net_deaths_averted / annual.base_deaths
    annual["fixed_pct_baseline"] = 100 * annual.fixed_population_difference / annual.base_deaths
    cumulative = annual.groupby(NATIONAL, as_index=False)[MEASURES].sum()
    ref = cumulative.query("spec == 'reference'")[["scenario", "timing", "net_deaths_averted"]]
    cumulative = cumulative.merge(ref.rename(columns={"net_deaths_averted": "reference_net"}),
                                  on=["scenario", "timing"], validate="many_to_one")
    cumulative["change_vs_reference_pct"] = 100 * (cumulative.net_deaths_averted / cumulative.reference_net - 1)
    by_age_sex = detail.groupby(NATIONAL + ["age_group", "sex"], as_index=False)[MEASURES].sum()
    by_age_sex["share_of_net_pct"] = (100 * by_age_sex.net_deaths_averted /
                                       by_age_sex.groupby(NATIONAL).net_deaths_averted.transform("sum"))
    return annual, cumulative, by_age_sex


def main():
    frozen = mortality.load_inputs()
    rates = pd.read_csv(DATA / "gbd2023_working_age_rates.csv").set_index(["sex", "age_group"]).mx_gbd2023
    assert rates.index.is_unique and len(rates) == 18
    # Independent prior-round check uses rates times midyear person-years, before conversion to q.
    check = pd.read_csv(ROOT / "round2/data/mortality_same_population_check.csv").query("age_scope == '20-64'")
    gbd_exposure = frozen.risk_population * frozen.set_index(["sex", "age_group"]).index.map(rates).to_numpy()
    totals = gbd_exposure.groupby([frozen.year, frozen.sex]).sum()
    np.testing.assert_allclose(totals, check.set_index(["year", "sex"]).sort_index().gbd2023_rate_times_population,
                               atol=1e-5, rtol=0)
    panels = []
    for spec in SPECS:
        cells = model_inputs(frozen, spec, rates)
        base = mortality.simulate(cells, "B0", "immediate")
        np.testing.assert_array_equal(base.net_deaths_averted, 0)
        for scenario in ("P15", "R1"):
            for timing in TIMINGS:
                panels.append(mortality.simulate(cells, scenario, timing).assign(spec=spec))
    detail = pd.concat(panels, ignore_index=True)
    keys = ["scenario", "timing", "year", "age_group", "sex"]
    previous = pd.read_csv(ROOT / "step2_round1/data/mortality_age_sex_year.csv")
    pd.testing.assert_frame_equal(detail.query("spec=='reference'").set_index(keys)[MEASURES].sort_index(),
                                  previous.set_index(keys)[MEASURES].sort_index(), rtol=0, atol=1e-7)
    assert len(detail) == len(SPECS)*2*len(TIMINGS)*108 and not detail.duplicated(["spec", *keys]).any()
    assert (detail.net_deaths_averted >= 0).all()
    annual, cumulative, age_sex = summarise(detail)
    np.testing.assert_array_equal(annual.query("year==2025").net_deaths_averted, 0)
    np.testing.assert_allclose(age_sex.groupby(NATIONAL).share_of_net_pct.sum(), 100)
    for table, name in [(annual, "national_annual"), (cumulative, "national_cumulative"),
                        (age_sex, "age_sex_cumulative")]:
        table.to_csv(DATA / (name + ".csv"), index=False, float_format="%.8f")
    detail = detail[[*NATIONAL, *mortality.GROUPS, *MEASURES]].sort_values(NATIONAL + mortality.GROUPS)
    # Specify the gzip header to make repeated builds byte-identical.
    with (DATA / "age_sex_year.csv.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
            zipped.write(detail.to_csv(index=False, float_format="%.8f").encode("utf-8"))


if __name__ == "__main__":
    main()
