"""Rebuild C18 case aggregates from the corrected V1.2L archive."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path)
archive = parser.parse_args().archive
expected = "c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8"
if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
    raise ValueError("The supplied file differs from the frozen V1.2L archive.")

with zipfile.ZipFile(archive) as bundle:
    def read(name):
        with bundle.open(name) as member:
            return pd.read_csv(member)

    rates = read("audit/cancer/output/GLOBOCAN_2024_by_age.csv").query("cancer_code == 8").copy()
    raw_total = json.loads(bundle.read("audit/cancer/input/gco2024/0_17.json"))["dataset"]
    population = read("audit/cancer/input/population.csv")
    survey = read("audit/cancer/input/survey.csv").rename(columns={"age_group": "survey_age"})
    published = read("audit/results/all29_disease_year.csv").query("disease == 'colorectal_cancer'")
    published_ages = read("audit/results/age_sex_disease.csv").query("disease == 'colorectal_cancer'")
    annual_baseline = read("audit/cancer/output/annual.csv").query(
        "disease == 'colon' and scenario == 'national_C18_rate'"
    ).set_index("year").B

for sex, code in [("Male", 1), ("Female", 2)]:
    reference = next(row for row in raw_total if row["cancer_code"] == 8 and row["sex"] == code)
    assert rates.loc[rates.sex.eq(sex), "total"].sum() == reference["total"]
rates["c18_rate"] = rates.total / rates.total_pop
rates = rates.rename(columns={"age_start": "source_age"})
population["source_age"] = population.age_start.clip(upper=85)
population["survey_age"] = pd.cut(
    population.age_start, [19, 29, 39, 49, 59, 69, np.inf],
    labels=["18-29", "30-39", "40-49", "50-59", "60-69", "70+"]
)
strata = population.merge(rates[["sex", "source_age", "c18_rate"]], on=["sex", "source_age"],
                          how="left", validate="many_to_one")
strata = strata.merge(survey, on=["sex", "survey_age"], how="left", validate="many_to_one")
assert len(strata) == 204 and not strata.isna().any().any()
assert not strata.duplicated(["year", "sex", "age_group"]).any()
strata["age_cost"] = pd.cut(strata.age_start, [19, 59, 79, np.inf], labels=["20-59", "60-79", "80+"])
strata["band"] = pd.cut(strata.age_start, [19, 44, 59, 69, np.inf],
                        labels=["20–44", "45–59", "60–69", "≥70"])
strata["baseline_cases"] = strata.val * strata.c18_rate
np.testing.assert_allclose(strata.groupby("year").baseline_cases.sum(), annual_baseline.sort_index(),
                           rtol=0, atol=1e-6)
risk_excess = 1 / 0.903 - 1
rows = []
for label, name, target in [("B0 固定", "B0", 0), ("P15 渐进", "P15", .15), ("R1 渐进", "R1", 1)]:
    reduction = strata.p_inactive * target * (strata.year - 2025) / 5
    strata["avoided_cases"] = strata.baseline_cases * reduction * risk_excess / (1 + strata.p_inactive * risk_excess)
    reference = published.loc[published.scenario.eq(label)].set_index("year").avoided_events.sort_index()
    np.testing.assert_allclose(strata.groupby("year").avoided_cases.sum(), reference, rtol=0, atol=1e-7)
    if name == "P15":
        check = strata.groupby(["sex", "band"], observed=True).avoided_cases.sum()
        compare = check.reset_index().merge(published_ages, on=["sex", "band"], validate="one_to_one")
        assert len(compare) == 8
        np.testing.assert_allclose(compare.avoided_cases, compare.avoided_events, rtol=0, atol=1e-7)
    table = strata.groupby(["year", "sex", "age_cost"], as_index=False, observed=True)[
        ["baseline_cases", "avoided_cases"]
    ].sum()
    table["scenario"] = name
    rows.append(table)
cases = pd.concat(rows, ignore_index=True)
out = ROOT / "data"
out.mkdir(exist_ok=True)
cases[["scenario", "year", "sex", "age_cost", "baseline_cases", "avoided_cases"]].to_csv(out / "cases.csv", index=False)
print("Rebuilt C18 from national incidence by age and sex; verified 18 scenario-years and 8 P15 sex/age cells.")
