"""Extract the frozen six-year health outcomes and verify the cost denominators."""
import argparse
import hashlib
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path, help="V1.2L corrected results archive")
parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "data")
args = parser.parse_args()
with args.archive.open("rb") as handle:
    digest = hashlib.sha256(handle.read()).hexdigest()
if digest != "c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8":
    raise ValueError("Expected the frozen V1.2L archive")

scenarios = {"B0 固定": "B0", "P15 渐进": "P15", "R1 渐进": "R1"}
with zipfile.ZipFile(args.archive) as archive:
    def read(name):
        with archive.open(name) as member:
            return pd.read_csv(member, compression="gzip" if name.endswith(".gz") else None)

    annual = read("audit/results/all29_disease_year.csv")
    frozen = read("data/diseases.csv").set_index("disease")
    strata = read("data/clinical_strata.csv")
    clinical = read("data/prognosis_extensions.csv").query(
        "model == 'Reference' and exposure in ['Chen', 'Kyu']"
    ).set_index("disease")
    detail = read("audit/prognosis/data/events.csv.gz")
    events = detail[detail.disease == "T2D"]
    hazards = read("audit/prognosis/data/age.csv").set_index("年龄段起点")
    ledger = read("audit/prognosis/output/cohort_calendar.csv").query("disease == 'T2D'")

annual = annual[annual.scenario.isin(scenarios)].copy()
annual["scenario"] = annual.scenario.map(scenarios)
keys = ["disease", "scenario", "year"]
assert len(annual) == 234 and not annual.duplicated(keys).any()
assert set(annual.year) == set(range(2025, 2031))
assert set(annual.disease) == set(frozen.index) and len(frozen) == 13
assert annual.groupby(["scenario", "disease"]).size().eq(6).all()
missing = set(frozen.index[frozen.six_years.isna()])
assert missing == {"AD_and_other_dementias", "uterine_cancer", "depression"}
for scenario in ["P15", "R1"]:
    subset = annual[annual.scenario == scenario]
    assert (subset.avoided_events.isna() == subset.disease.isin(missing)).all()
    assert subset[subset.year.eq(2025)].avoided_events.dropna().eq(0).all()
assert annual[annual.scenario == "B0"].avoided_events.dropna().eq(0).all()
cumulative = annual.groupby(["disease", "scenario"]).avoided_events.sum(min_count=1).unstack()
np.testing.assert_allclose(cumulative.loc[frozen.index, "P15"], frozen.six_years,
                           rtol=0, atol=1e-6, equal_nan=True)
assert cumulative.R1.dropna().ge(cumulative.P15.dropna()).all()
args.out.mkdir(parents=True, exist_ok=True)
annual.sort_values(keys).to_csv(args.out / "annual_health.csv", index=False, na_rep="NE")
cumulative.loc[frozen.index, ["P15", "R1"]].to_csv(args.out / "six_year_health.csv", na_rep="NE")

# Whole five-year age bands only. These counts precede admission or treatment.
age_low = detail.age_group.str.extract(r"^(\d+)")[0].astype(int)
age_filters = [
    ("IS", "20–79", age_low.lt(80)),
    ("bladder_cancer", "60+", age_low.ge(60)),
    ("kidney_cancer", "60+", age_low.ge(60)),
    ("breast_cancer", "female 20+", detail.sex.eq("Female")),
]
age_rows = []
for disease, label, mask in age_filters:
    all_cases = detail.loc[detail.disease.eq(disease), "avoided_events"].sum(min_count=1)
    np.testing.assert_allclose(all_cases, cumulative.loc[disease, "P15"], atol=1e-6, rtol=0)
    selected = detail.loc[detail.disease.eq(disease) & mask, "avoided_events"].sum(min_count=1)
    age_rows.append([disease, label, selected, all_cases])
pd.DataFrame(age_rows, columns=["disease", "selected_strata", "P15_cases_in_strata",
             "P15_all_cases"]).to_csv(args.out / "P15_age_screen.csv", index=False)

# Kyu/Chen are the reference exposures. Check the separately archived age-sex totals.
check_cols = ["eligible", "case_years"]
by_disease = strata.groupby("disease")[check_cols].sum()
np.testing.assert_allclose(by_disease.loc[clinical.index], clinical[check_cols], rtol=0, atol=1e-6)
denominators = []
for disease, ages in [("IHD", "40–89"), ("hypertension", "45+")]:
    row = clinical.loc[disease]
    denominators.append([disease, ages, row.eligible, row.case_years])

# Reconstruct T2D case survival from the frozen prognosis model. Validate every
# cohort/calendar cell against two archived quantities before using the new integral.
records = []
for row in events.itertuples(index=False):
    age_low = int(row.age_group.split("-")[0].rstrip("+"))
    if not 30 <= age_low < 80:
        continue
    months = (2030 - row.year) * 12 + 6
    t = np.arange(months + 1) / 12
    dt = np.diff(t)
    mid = (t[:-1] + t[1:]) / 2
    age_keys = np.minimum(95, 5 * ((age_low + 2.5 + mid) // 5)).astype(int)
    column = {"Male": "男性全因年率", "Female": "女性全因年率"}[row.sex]
    hazard = hazards.loc[age_keys, column].to_numpy()
    background = np.exp(-np.r_[0, np.cumsum(hazard * dt)])
    case = background ** 1.76
    case_py = (case[:-1] + case[1:]) / 2 * dt
    background_py = (background[:-1] + background[1:]) / 2 * dt
    years = np.floor(row.year + 0.5 + mid).astype(int)
    for calendar in np.unique(years):
        mask = years == calendar
        records.append([row.year, row.sex, row.age_group, calendar, row.avoided_events,
                        row.avoided_events * case_py[mask].sum(),
                        row.avoided_events * (background_py - case_py)[mask].sum(),
                        row.avoided_events * (-np.diff(case))[mask].sum()])
cohort_keys = ["year", "sex", "age_group", "outcome_year"]
derived = pd.DataFrame(records, columns=cohort_keys + ["n", "case_years", "window_ly", "case_deaths"])
compare = derived.merge(ledger, how="outer", on=cohort_keys, validate="one_to_one",
                        indicator=True, suffixes=("_new", "_frozen"))
assert compare._merge.eq("both").all()
for column in ["n", "window_ly", "case_deaths"]:
    np.testing.assert_allclose(compare[column + "_new"], compare[column + "_frozen"], rtol=0, atol=1e-7)
eligible = derived.drop_duplicates(["year", "sex", "age_group"]).n.sum()
np.testing.assert_allclose(eligible, frozen.loc["T2D", "health_age_events"], rtol=0, atol=1e-6)
assert 0 < derived.case_years.sum() < (eligible * 5.5)
denominators.append(["T2D", "30–79", eligible, derived.case_years.sum()])
pd.DataFrame(denominators, columns=["disease","age_at_onset","P15_eligible_incident_cases",
             "P15_disease_case_years_through_2030"]).to_csv(args.out / "P15_case_years.csv", index=False)
print("Verified 234 annual records, all 13 frozen P15 totals and", len(compare),
      "T2D cohort/calendar cells. Disease years are not treated years.")
