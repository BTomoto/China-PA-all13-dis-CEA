"""Recheck each result by following separate annual cohorts of additional survivors."""
import csv
import math
from collections import defaultdict
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def read_table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    inputs = {(int(r["year"]), r["sex"], int(r["age_group"].split("-")[0])): r
              for r in read_table(ROOT.parent / "round3/data/step2_inputs.csv")
              if r["working_age"] == "True"}
    counts = {(int(r["year"]), r["sex"], int(r["age"])): int(r["population_persons"])
              for r in read_table(DATA / "wpp_population_single_age.csv")}
    output = {(int(r["year"]), r["scenario"], r["timing"]): r
              for r in read_table(DATA / "mortality_annual.csv")}
    for scenario, goal in [("P15", 0.15), ("R1", 1)]:
        for timing in ["immediate", "within_year_linear", "five_year_buildup"]:
            cohorts = defaultdict(list)
            for year in range(2025, 2031):
                t = year - 2025
                fixed = net = base = 0.0
                for sex, age in product(("Male", "Female"), range(20, 65)):
                    group = age // 5 * 5
                    r = inputs[year, sex, group]
                    total = sum(counts[year, sex, a] for a in range(group, group + 5))
                    population = float(r["population"]) * counts[year, sex, age] / total
                    q = -math.expm1(-float(r["mx"]))
                    p, rr = float(r["p_B0"]), float(r["rr_moderate"])
                    full_effect = q * p * (1 - rr) / (p + rr * (1 - p))
                    # The mean of the last five annual coverage fractions reproduces
                    # linear five-year buildup. Pre-programme and pre-entry exposure is zero.
                    fraction = goal * t / 5
                    if timing == "five_year_buildup":
                        fraction = sum(goal * (t - j) / 5 for j in range(5)
                                       if t >= j and age - j >= 20) / 5
                    elif timing == "within_year_linear":
                        fraction = goal * (max(0, t - 1) + t) / 10
                    direct = population * full_effect * fraction
                    policy_q = q - full_effect * fraction
                    carries = cohorts.pop((year, sex, age), [])
                    base += population * q
                    fixed += direct
                    net += direct - sum(v * policy_q for v in carries)
                    if age < 64:
                        cohorts[year + 1, sex, age + 1] = [v * (1 - policy_q) for v in carries] + [direct]
                row = output[year, scenario, timing]
                for col, num in [("base_deaths", base), ("net_deaths_averted", net),
                                 ("fixed_population_difference", fixed)]:
                    if abs(float(row[col]) - num) >= 0.0001:
                        raise ValueError(f"Difference: {year}, {scenario}, {timing}, {col}")
    print("All 36 annual estimates independently reproduced within 0.0001 person.")


if __name__ == "__main__":
    verify()
