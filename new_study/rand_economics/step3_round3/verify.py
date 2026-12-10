"""Independently reconstruct each annual shock and exercise the macro reader."""
import csv
import gzip
import itertools
import math
import tempfile
from collections import defaultdict
from pathlib import Path

from read_labour import DATA, YEARS, read_labour_path

ROOT = DATA.parent.parent
WEIGHTS = ("census_2020", "survey_2024_calibrated")
SCENARIOS = ("B0", "P15", "R1")


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rebuilt_shocks():
    rates = {}
    for r in read(ROOT / "round2/data/employment_census2020.csv"):
        if r["in_main_age_range"] == "True":
            rates[WEIGHTS[0], r["sex"], r["age_group"]] = int(r["sample_employed"]) / int(r["sample_population"])
    for r in read(ROOT / "step3_round2/data/employment_rates.csv"):
        if r["age_group"] not in ("16-19", "65+"):
            rates[WEIGHTS[1], r["sex"], r["age_group"]] = float(r["rate_2025_2030"])
    assert len(rates) == 36
    annual = defaultdict(float)
    with gzip.open(ROOT / "step2_round3/data/mortality_survivors.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            key = r["spec"], r["timing"], r["scenario"], int(r["year"])
            # Within-year survival from the opening cohort and when net mortality gains arise.
            survival = float(r["start_extra"]) + 0.5 * float(r["net_deaths_averted"])
            for w in WEIGHTS:
                annual[(*key, w)] += survival * rates[w, r["sex"], r["age_group"]]
    return annual


def verify():
    expected = rebuilt_shocks()
    baselines = {int(r["year"]): float(r["national_16plus"])
                 for r in read(ROOT / "step3_round2/data/employment_baseline.csv")}
    upstream = read(ROOT / "step3_round2/data/cumulative.csv")
    cumulative = {(r["spec"], r["timing"], r["scenario"], w): float(r[col])
                  for r in upstream for w, col in zip(WEIGHTS, ["census_employed_py", "updated_employed_py"])}
    settings = [(r["spec"], r["timing"]) for r in read(ROOT / "step2_round3/data/settings.csv")]
    grid = {(s, t, c, y, w) for (s, t), c, y, w in itertools.product(settings, SCENARIOS, YEARS, WEIGHTS)}
    assert set(expected) == grid and len(grid) == 396
    assert len(read(DATA / "annual_labour_supply.csv")) == len(grid)
    max_error = 0.
    max_sum_error = 0.
    for spec, timing in settings:
        for scenario, w in itertools.product(SCENARIOS, WEIGHTS):
            result = read_labour_path(spec, timing, w, scenario)
            total = math.fsum(row["extra_employed_py"] for row in result)
            error = abs(total - cumulative[spec, timing, scenario, w])
            max_sum_error = max(max_sum_error, error)
            assert error < 1e-6
            for row in result:
                year = row["year"]
                delta = row["extra_employed_py"]
                base = baselines[year]
                error = abs(delta - expected[spec, timing, scenario, year, w])
                max_error = max(max_error, error)
                # Census input ratios in the upstream calculation were stored to 10 decimals.
                assert error < 1e-4
                assert row["national_baseline_employed_py"] == base
                assert abs((row["scenario_employed_py"] - base) - delta) < 1e-6
                assert abs((row["multiplier_vs_same_year_B0"] - 1) * base - delta) < 1e-6
                if scenario == "B0" or year == 2025:
                    assert delta == 0 and row["multiplier_vs_same_year_B0"] == 1

    # An explicitly supplied same-unit baseline replaces the proxy denominator only.
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "baseline.csv"
        target.write_text("year,national_baseline_employed_py\n" +
                          "".join(f"{y},{700000000 + (y-2025)*1000000}\n" for y in YEARS))
        orig = read_labour_path("reference", "immediate", WEIGHTS[0], "P15")
        other = read_labour_path("reference", "immediate", WEIGHTS[0], "P15", target)
        for a, b in zip(orig, other):
            assert a["extra_employed_py"] == b["extra_employed_py"]
            newbase = 700000000 + (a["year"] - 2025) * 1000000
            assert abs(b["multiplier_vs_same_year_B0"] * newbase - newbase - a["extra_employed_py"]) < 1e-6
    print(f"396 annual shocks, 66 six-year totals, baseline replacement and zero paths passed. "
          f"Max annual reconstruction difference = {max_error:.9g} PY; "
          f"max six-year difference = {max_sum_error:.9g} PY.")


if __name__ == "__main__":
    verify()
