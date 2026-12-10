"""Read one 2025–2030 labour path in national annual employed person-years."""
import argparse
import csv
import math
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
YEARS = tuple(range(2025, 2031))
BASE = "national_baseline_employed_py"


def year_series(rows, field):
    series = {}
    for row in rows:
        year, value = int(row["year"]), float(row[field])
        if year in series or not math.isfinite(value):
            raise ValueError(f"Duplicate year or non-finite {field} for {year}")
        series[year] = value
    if sorted(series) != list(YEARS):
        raise ValueError(f"Expected one value per year in 2025–2030 for {field}")
    return series


def read_labour_path(spec, timing, weight, scenario, baseline_path=None):
    """Return policy levels and level multipliers relative to the same year's B0."""
    with (DATA / "annual_labour_supply.csv").open(encoding="utf-8", newline="") as f:
        selected = (r for r in csv.DictReader(f)
                    if (r["spec"], r["timing"], r["employment_weight"], r["scenario"])
                    == (spec, timing, weight, scenario))
        extra = year_series(selected, "extra_employed_py")
    if baseline_path is None:
        baseline_path = DATA / "national_baseline.csv"
    with Path(baseline_path).open(encoding="utf-8-sig", newline="") as f:
        base = year_series(csv.DictReader(f), BASE)
    result = []
    for year in YEARS:
        b, d = base[year], extra[year]
        if b <= 0 or d < 0:
            raise ValueError(f"Invalid labour level in {year}")
        result.append({"year": year, BASE: b, "extra_employed_py": d,
                       "scenario_employed_py": b + d, "multiplier_vs_same_year_B0": 1 + d/b})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec")
    parser.add_argument("timing")
    parser.add_argument("weight", choices=["census_2020", "survey_2024_calibrated"])
    parser.add_argument("scenario", choices=["B0", "P15", "R1"])
    parser.add_argument("--baseline", type=Path, help="CSV: year,national_baseline_employed_py")
    args = parser.parse_args()
    path = read_labour_path(args.spec, args.timing, args.weight, args.scenario, args.baseline)
    out = csv.DictWriter(sys.stdout, fieldnames=list(path[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(path)
