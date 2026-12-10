"""Freeze employment-year shocks and reconcile the national labour-account controls."""
import csv
import hashlib
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
OLD = ROOT / "step3_round2/data"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(file, fields, records):
    with (DATA / file).open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(fields)
        out.writerows(records)


def national_inputs():
    settings = {(r["spec"], r["timing"]): r["purpose"]
                for r in rows(ROOT / "step2_round3/data/settings.csv")}
    shocks = []
    for r in rows(OLD / "annual.csv"):
        for weight, column in [("census_2020", "census_employed_py"),
                               ("survey_2024_calibrated", "updated_employed_py")]:
            shocks.append((r["spec"], r["timing"], weight, r["scenario"], r["year"],
                           r[column], settings[r["spec"], r["timing"]]))
    write("annual_labour_supply.csv",
          ("spec", "timing", "employment_weight", "scenario", "year", "extra_employed_py", "mortality_setting_role"),
          sorted(shocks))
    write("national_baseline.csv", ("year", "national_baseline_employed_py", "basis"),
          [(r["year"], r["national_16plus"],
            "mean_of_year_end_stocks" if r["year"] == "2025" else "fixed_sex_age_rates_population_projection")
           for r in rows(OLD / "employment_baseline.csv")])


def account_checks():
    io = next(r for r in rows(ROOT / "round2/data/io_3_21.csv") if r["row"] == "labour")
    funds = next(r for r in rows(ROOT / "round2/data/fof_3_15.csv") if r["row"] == "劳动者报酬")
    controls = {r["项目"]: r for r in rows(ROOT / "round3/data/national_account_bridge.csv")}
    labour = Decimal(controls["劳动者报酬"]["control_amount"])
    sector_sum = sum(Decimal(io[f"S{i:02}"]) for i in range(1, 21))
    domestic_use, domestic_receipts = map(Decimal, (funds["domestic_use"], funds["domestic_resource"]))
    rest_net = Decimal(funds["rest_of_world_use"]) - Decimal(funds["rest_of_world_resource"])
    benchmarks = {r["id"]: r for r in rows(ROOT / "round1/data/nbs_2025_benchmarks.csv")}
    end = {r["year"]: Decimal(r["year_end_employed_persons"]) for r in rows(OLD / "nbs_employment_controls.csv")}
    y25 = next(r for r in rows(DATA / "national_baseline.csv") if r["year"] == "2025")
    checks = [
        ("io_published_vs_domestic_compensation", 2023, "100m_current_CNY", Decimal(io["sum"]), domestic_use, 0),
        ("io_sector_sum_vs_published", 2023, "100m_current_CNY", sector_sum, Decimal(io["sum"]), "0.1"),
        ("domestic_payments_vs_control", 2023, "100m_current_CNY", domestic_use, labour, 0),
        ("net_cross_border_compensation", 2023, "100m_current_CNY", domestic_receipts - domestic_use, rest_net, 0),
        ("year_end_vs_2025_statistical_bulletin", 2025, "persons_end_year", end["2025"],
         Decimal(benchmarks["employed"]["值"]) * 10**6, 0),
        ("base_vs_endpoint_average", 2025, "employed_person_years", Decimal(y25["national_baseline_employed_py"]),
         (end["2024"] + end["2025"]) / 2, 0),
    ]
    for name, _, _, left, right, tol in checks:
        if abs(left - right) > Decimal(tol):
            raise ValueError(f"National-account mismatch in {name}")
    write("account_checks.csv", ("check", "year", "unit", "left", "right", "left_minus_right"),
          [(n, y, u, l, r, l-r) for n, y, u, l, r, _ in checks])


if __name__ == "__main__":
    for line in (HERE / "upstream.sha256").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Input checksum mismatch: {name}")
    DATA.mkdir(exist_ok=True)
    national_inputs()
    account_checks()
