"""Recalculate from independent Step 6 totals, source price rows and the archived price index."""
import csv
import math
from pathlib import Path
from collections import defaultdict

root = Path(__file__).resolve().parent

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def match(left, right):
    assert math.isclose(float(left), float(right), rel_tol=1e-12, abs_tol=1e-5), (left, right)

source = { (r["scenario"], int(r["year"])): float(r["avoided_events"])
          for r in rows(root.parent / "step6_medical/data/annual_health.csv") if r["disease"] == "colorectal_cancer" }
cases = rows(root / "data/cases.csv")
prices = rows(root / "data/costs.csv")
cpi = rows(root.parent / "step7_stroke_breast/data/prices.csv")
price_map = {}
for record in prices:
    factor = math.prod(1 + float(line["medical_cpi_change_pct"])/100 for line in cpi
                       if int(record["price_year"]) < int(line["year"]) <= 2025)
    price_map[(record["price_id"], record["stratum"])] = float(record["nominal_cny"]) * factor
annual = rows(root / "output/annual.csv")
summary = rows(root / "output/summary.csv")
assert len(cases) == 108 and len(source) == 18
assert len(annual) == len({(r["scenario"], r["variant"], r["year"]) for r in annual}) == 144
assert len(summary) == len({(r["scenario"], r["variant"]) for r in summary}) == 24
check = defaultdict(lambda: defaultdict(float))
for r in sorted(annual, key=lambda x: int(x["year"])):
    s, y, v = r["scenario"], int(r["year"]), r["variant"]
    run = check[(s, v)]
    coverage, spill = float(r["surgery_coverage"]), int(r["delay_days_assumed"])/365
    cohort = source[s, y]
    match(r["avoided_cases"], cohort)
    if r["cost_source"] == "ningbo_age":
        selection = [c for c in cases if c["scenario"] == s and int(c["year"]) == y]
        expected_value = math.fsum(float(c["avoided_cases"]) * price_map["ningbo_age", c["age_cost"]]
                                   for c in selection) * coverage
    else:
        expected_value = coverage * cohort * price_map[r["cost_source"], "all"]
    paid = expected_value + spill * (run["last_value"] - expected_value)
    admissions = coverage * (cohort + spill * (run["last_cases"] - cohort))
    match(r["savings_cny_2025"], paid)
    match(r["admissions_in_calendar_year"], admissions)
    match(r["ever_surgical_admissions"], cohort * coverage)
    match(r["present_value_3pct_cny_2025"], paid/(1.03**(y-2025)))
    run["pv"] += paid / (1.03**(y-2025))
    run["paid"] += paid
    run["admissions"] += admissions
    run["cases"] += cohort
    run["last_value"], run["last_cases"] = expected_value, cohort
for r in summary:
    s, v = r["scenario"], r["variant"]
    run = check[s, v]
    for field, col in [("cases","avoided_cases"), ("pv","present_value_3pct_cny_2025"),
                       ("paid","savings_cny_2025"), ("admissions","admissions_through_2030")]:
        match(run[field], r[col])
    match(run["last_value"] * int(r["delay_days_assumed"]) / 365, r["outside_window_cny_2025"])
    match(run["cases"] * float(r["surgery_coverage"]), r["ever_surgical_admissions"])
    if s == "R1":
        match(run["paid"] * .15, check["P15", v]["paid"])
    if s == "B0":
        match(run["paid"], 0)
print("Verified 18 health totals, 144 annual records and 24 cumulative records including discounting and 2031 tails.")
