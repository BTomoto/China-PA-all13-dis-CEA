"""Estimate window-specific conditional savings from aggregate cases and case-years."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
STEP6 = ROOT.parent / "step6_medical/data"
cpi = pd.read_csv(ROOT.parent / "step7_stroke_breast/data/prices.csv").set_index("year")
prices = pd.read_csv(ROOT / "data/prices.csv").set_index("key")
cohorts = pd.read_csv(ROOT / "data/cohorts.csv")
health = pd.read_csv(STEP6 / "annual_health.csv", na_values=["NE"])
annual_keys = ["scenario", "spending_year"]
money_cols = ["savings_cny2025", "pv3_cny2025"]
rows = []


def price(keys, year=None):
    total = 0.0
    for key in keys:
        p = prices.loc[key]
        start = int(p.price_year) if year is None else year
        changes = cpi.loc[list(range(start + 1, 2026)), "medical_cpi_change_pct"]
        total += p.value * p.cny_per_unit * (1 + changes / 100).prod()
    return total


def cost(disease, counts, variant, rate, unit, unit_price):
    """Rate is a stipulated joint pathway share, or 1 for the separate Yunnan transfer."""
    series = counts.rename("eligible_units").reset_index()
    series["disease"] = disease
    series["variant"] = variant
    series["unit"] = unit
    series["fraction_applied"] = rate
    series["unit_cny2025"] = unit_price
    series["costed_units"] = series.eligible_units * rate
    series["savings_cny2025"] = series.costed_units * unit_price
    series["pv3_cny2025"] = series.savings_cny2025 / 1.03 ** (series.spending_year - 2025)
    rows.append(series)


for disease, key in [("hypertension", "HT_out"), ("T2D", "DM_claim")]:
    group = cohorts.loc[cohorts.disease.eq(disease) & cohorts.price_eligible].groupby(annual_keys)
    years = group.case_years.sum()
    for share in [0.1, 0.3, 0.5]:
        cost(disease, years, f"coverage_{round(share * 100)}pct", share, "patient_year", price([key]))
    cost(disease, group.after_6m_py.sum(), "entry_after_6m_at_10pct", 0.1, "patient_year", price([key]))
    if disease == "hypertension":
        cost(disease, years, "yunnan_annual_transfer", 1, "patient_year",
             price(["HT_yunnan_out", "HT_yunnan_in", "HT_yunnan_rx"]))

for disease, key in [("IHD", "IHD_admit"), ("stomach_cancer", "cardia_admit")]:
    h = health.loc[health.disease.eq(disease)].rename(columns={"year": "spending_year"})
    n = h.set_index(annual_keys).avoided_events
    cost(disease, n, "one_index_admission_per_10_incident", 0.1, "incident_case", price([key]))
    if disease == "IHD":
        cost(disease, n, "hqms_price_per_10_incident", 0.1, "incident_case", price(["IHD_hqms"]))
    else:
        for year in [2014, 2018]:
            cost(disease, n, f"price_as_{year}_per_10_incident", 0.1, "incident_case", price([key], year))

OUT.mkdir(exist_ok=True)
annual = pd.concat(rows, ignore_index=True)
annual.to_csv(OUT / "annual.csv", index=False)
keys = ["disease", "scenario", "variant", "unit", "fraction_applied", "unit_cny2025"]
summary = annual.groupby(keys, as_index=False)[["eligible_units", "costed_units", *money_cols]].sum()
summary.to_csv(OUT / "summary.csv", index=False)

# Carry forward only the already checked reference pathway from each prior round.
prior = pd.read_csv(ROOT.parent / "step7_stroke_breast/output/summary.csv").query("variant == 'reference'")
prior = prior.rename(columns={"amount_CNY2025": money_cols[0], "pv_2025": money_cols[1]})
colon = pd.read_csv(ROOT.parent / "step7_colon/output/summary.csv").query("variant == 'coverage_80'")
colon = colon.rename(columns={"savings_cny_2025": money_cols[0], "present_value_3pct_cny_2025": money_cols[1]})
colon["disease"] = "colorectal_cancer"
narrow = summary[summary.variant.isin(["coverage_10pct", "one_index_admission_per_10_incident"])]
values = pd.concat([prior, colon, narrow])[["disease", "scenario", *money_cols]]
screen = pd.read_csv(ROOT / "data/disposition.csv")
wide = values.loc[values.scenario.isin(["P15", "R1"])].pivot(index="disease", columns="scenario",
                                                            values=money_cols)
wide.columns = [f"{scenario}_{measure}" for measure, scenario in wide.columns]
ledger = screen.merge(wide, on="disease", how="left", validate="one_to_one")
ledger.to_csv(OUT / "results_13.csv", index=False, na_rep="NE")
