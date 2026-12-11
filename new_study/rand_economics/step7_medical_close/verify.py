"""Independently price the aggregate ledgers and check scope (Python standard library)."""
import csv
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def same(a, b, tol=1e-4):
    assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=tol), (a, b)


cohort = read("data/cohorts.csv")
assert len({(r["disease"], r["scenario"], r["onset_year"], r["spending_year"], r["price_eligible"])
            for r in cohort}) == len(cohort)
for r in cohort:
    assert 2025 <= int(r["onset_year"]) <= int(r["spending_year"]) <= 2030
    assert 0 <= float(r["after_6m_py"]) <= float(r["case_years"]) + 1e-6
    if r["onset_year"] == r["spending_year"]:
        assert float(r["case_years"]) <= 0.5 * float(r["incident_cases"]) + 1e-6
        same(r["after_6m_py"], 0)
    else:
        same(r["incident_cases"], 0)
    if r["scenario"] == "B0":
        same(r["case_years"], 0)

origin = read("../step6_medical/data/annual_health.csv")
incidence = {(r["disease"], r["scenario"], int(r["year"])): float(r["avoided_events"])
             for r in origin if r["avoided_events"] != "NE"}
for x in read("../step6_medical/data/P15_case_years.csv"):
    if x["disease"] in ["hypertension", "T2D"]:
        rows = [r for r in cohort if r["disease"] == x["disease"] and r["scenario"] == "P15"]
        same(sum(float(r["incident_cases"]) for r in rows), x["P15_eligible_incident_cases"])
        same(sum(float(r["case_years"]) for r in rows), x["P15_disease_case_years_through_2030"])

cpi = {int(r["year"]): 1 + float(r["medical_cpi_change_pct"]) / 100
       for r in read("../step7_stroke_breast/data/prices.csv")}
source_prices = {"hypertension": (1616, 2021), "T2D": (1878, 2015),
                 "IHD": (14060.2, 2019), "stomach_cancer": (50330, 2016)}
totals = defaultdict(lambda: [0., 0.])
annual = read("output/annual.csv")
assert len(annual) == 14 * 3 * 6
for r in annual:
    disease, scenario, variant = (r[k] for k in ["disease", "scenario", "variant"])
    year = int(r["spending_year"])
    unit_price, source_year = source_prices[disease]
    if disease in ["hypertension", "T2D"]:
        field = "after_6m_py" if variant.startswith("entry_after") else "case_years"
        units = sum(float(x[field]) for x in cohort if x["disease"] == disease and
                    x["scenario"] == scenario and int(x["spending_year"]) == year
                    and x["price_eligible"] == "True")
        if variant.startswith("coverage"):
            rate = int(variant.split("_")[1][:-3]) / 100
        elif variant.startswith("entry_after"):
            rate = 0.1
        else:
            assert variant == "yunnan_annual_transfer" and disease == "hypertension"
            rate, unit_price = 1, (228.4 + 1664.2 + 249) * 6.45
    else:
        rate, units = .1, incidence[disease, scenario, year]
        if variant.startswith("hqms"):
            unit_price, source_year = 14234.6, 2023
        if variant.startswith("price_as"):
            source_year = int(variant.split("_")[2])
    unit_price *= math.prod(cpi[y] for y in range(source_year + 1, 2026))
    expected = units * rate * unit_price
    discount = 1.03 ** (2025 - year)
    same(units, r["eligible_units"])
    same(rate, r["fraction_applied"])
    same(unit_price, r["unit_cny2025"])
    same(rate * units, r["costed_units"])
    same(expected, r["savings_cny2025"])
    same(expected * discount, r["pv3_cny2025"])
    total = totals[disease, scenario, variant]
    total[0] += expected
    total[1] += expected * discount

summary = read("output/summary.csv")
assert len(totals) == len(summary) == 42
for r in summary:
    pair = totals[r["disease"], r["scenario"], r["variant"]]
    same(pair[0], r["savings_cny2025"])
    same(pair[1], r["pv3_cny2025"])
    assert 0 <= pair[1] <= pair[0] + 1e-6

prior = {(r["disease"], r["scenario"]): (r["amount_CNY2025"], r["pv_2025"])
         for r in read("../step7_stroke_breast/output/summary.csv") if r["variant"] == "reference"}
for r in read("../step7_colon/output/summary.csv"):
    if r["variant"] == "coverage_80":
        prior["colorectal_cancer", r["scenario"]] = (r["savings_cny_2025"], r["present_value_3pct_cny_2025"])
disposition = read("output/results_13.csv")
names = {r["disease"] for r in origin}
assert len(disposition) == len(names) == 13 and {r["disease"] for r in disposition} == names
for r in disposition:
    d = r["disease"]
    for scenario in ["P15", "R1"]:
        if d in ["T2D", "hypertension"]:
            pair = totals[d, scenario, "coverage_10pct"]
        elif d in ["IHD", "stomach_cancer"]:
            pair = totals[d, scenario, "one_index_admission_per_10_incident"]
        elif (d, scenario) in prior:
            pair = prior[d, scenario]
        else:
            assert r[scenario + "_savings_cny2025"] == r[scenario + "_pv3_cny2025"] == "NE"
            continue
        same(pair[0], r[scenario + "_savings_cny2025"])
        same(pair[1], r[scenario + "_pv3_cny2025"])
assert sum(r["P15_savings_cny2025"] != "NE" for r in disposition) == 7
print("Verified 252 annual monetary estimates, 42 summaries and 13 disease decisions.")
