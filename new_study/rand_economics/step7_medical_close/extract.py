"""From the versioned V1.2L archive, recover annual living time of avoided incident cohorts."""
import argparse
import hashlib
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
SCENARIOS = {"B0 固定": "B0", "P15 渐进": "P15", "R1 渐进": "R1"}
KEYS = ["disease", "scenario", "year", "sex", "age_group"]


def cohort(record, hazards):
    age = int(record.age_group.split("-")[0].rstrip("+"))
    diabetic = record.disease == "T2D"
    if diabetic and not 30 <= age < 80:
        return []
    if not diabetic and age < 45:
        raise ValueError("Hypertension source outside its risk set")
    onset_age = age + 2.5
    months = (2030 - record.year) * 12 + 6
    time = np.arange(months + 1) / 12
    dt = np.diff(time)
    mid = (time[1:] + time[:-1]) / 2
    age_band = np.minimum(95, 5 * ((onset_age + mid) // 5)).astype(int)
    hr = 1.76 if diabetic else np.select([age < 55, age < 65], [2.12, 1.30], 1.29)
    rate = hazards.loc[age_band, record.sex].to_numpy()
    base_survival = np.exp(-np.r_[0, np.cumsum(rate * dt)])
    survival = base_survival ** hr
    count = record.avoided_events
    lived = count * dt * (survival[1:] + survival[:-1]) / 2
    ly_gap = count * dt * (base_survival[1:] + base_survival[:-1]) / 2 - lived
    deaths = -np.diff(survival) * count
    # Exact integral of the piecewise-constant monthly hazards checks both scenarios
    # independently of the trapezoid approximation retained for frozen-model parity.
    continuous_py = count * (survival[:-1] * -np.expm1(-rate * hr * dt) / (rate * hr)).sum()
    np.testing.assert_allclose(lived.sum(), continuous_py, rtol=0.0001, atol=1e-10)
    years = np.floor(record.year + 0.5 + mid).astype(int)
    result = []
    for year in np.unique(years):
        within = years == year
        result.append([record.disease, record.scenario, record.year, record.sex, record.age_group,
                       year, count, lived[within].sum(), lived[within & (mid >= 0.5)].sum(),
                       ly_gap[within].sum(), deaths[within].sum(), age])
    return result


def check(original, rebuilt, keys, cols):
    pair = original.merge(rebuilt, on=keys, how="outer", validate="one_to_one",
                          suffixes=("_old", "_new"), indicator=True)
    assert pair._merge.eq("both").all()
    for col in cols:
        np.testing.assert_allclose(pair[col + "_old"], pair[col + "_new"], rtol=0, atol=1e-7)


def main(archive_path):
    with open(archive_path, "rb") as handle:
        assert hashlib.file_digest(handle, "sha256").hexdigest() == (
            "c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8")
    with zipfile.ZipFile(archive_path) as bundle:
        def read(name):
            with bundle.open(name) as stream:
                return pd.read_csv(stream, compression="gzip" if name.endswith(".gz") else None)
        cells = read("audit/prior/scenario_cells.csv.gz")
        national = read("audit/results/all29_disease_year.csv")
        hazards = read("branch/input/background.csv").set_index("age")
        alternate = read("audit/prognosis/data/age.csv")
        np.testing.assert_allclose(hazards.reset_index().to_numpy(), alternate.to_numpy())
        clinical = read("data/clinical_strata.csv").query("disease == 'hypertension'")
        diabetes = read("audit/prognosis/output/cohort_calendar.csv").query("disease == 'T2D'")
    selected = ["hypertension", "T2D"]
    cells = cells[cells.scenario.isin(SCENARIOS) & cells.disease.isin(selected)].copy()
    assert not cells.duplicated(KEYS).any() and cells.avoided_events.notna().all()
    keys = ["disease", "scenario", "year"]
    national = national[national.scenario.isin(SCENARIOS) & national.disease.isin(selected)]
    assert len(national) == 36
    check(national, cells.groupby(keys, as_index=False).avoided_events.sum(), keys, ["avoided_events"])
    cells["scenario"] = cells.scenario.map(SCENARIOS)
    rows = [r for item in cells.itertuples(index=False) for r in cohort(item, hazards)]
    detail = pd.DataFrame(rows, columns=KEYS + ["outcome_year", "n", "case_years", "after_6m_py",
                                                "window_ly", "case_deaths", "age"])
    h = detail.query("disease == 'hypertension' and scenario == 'P15'")
    strata = ["year", "sex", "age"]
    check(clinical, h.groupby(strata, as_index=False).agg(eligible=("n", "first"),
          case_years=("case_years", "sum")), strata, ["eligible", "case_years"])
    d = detail.query("disease == 'T2D' and scenario == 'P15'")
    check(diabetes, d, ["year", "sex", "age_group", "outcome_year"], ["n", "window_ly", "case_deaths"])
    np.testing.assert_allclose(d.case_years.sum(), 72554.57180447219, atol=1e-5, rtol=0)
    detail["price_eligible"] = detail.disease.eq("hypertension") | detail.age.ge(35)
    detail["incident_cases"] = detail.n.where(detail.year.eq(detail.outcome_year), 0)
    grouped = detail.groupby(["disease", "scenario", "year", "outcome_year", "price_eligible"],
                             as_index=False)[["incident_cases", "case_years", "after_6m_py"]].sum()
    grouped = grouped.rename(columns={"year": "onset_year", "outcome_year": "spending_year"})
    grouped.to_csv(ROOT / "data/cohorts.csv", index=False)
    print(f"{len(national)} annual incidence totals, {len(clinical)} hypertension strata, "
          f"{len(diabetes)} diabetes cohort-years verified; {len(grouped)} summary rows.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    main(parser.parse_args().archive)
