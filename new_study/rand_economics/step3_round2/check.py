"""Independent reconciliation from source extracts and frozen age-sex survival totals."""
import csv
import math
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
OLD = DATA.parent.parent / "step3_round1/data"


def read(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check(values, expected):
    assert math.isclose(values, expected, abs_tol=1e-6, rel_tol=1e-10), (values, expected)


def verify():
    controls = {int(r["year"]): r for r in read(DATA / "nbs_employment_controls.csv")}
    pop = {(int(r["year"]), r["sex"], r["age_group"]): int(r["population_persons"])
           for r in read(DATA / "population_wpp.csv")}
    for r in read(DATA.parent.parent / "round3/data/step2_inputs.csv"):
        if r["working_age"] == "True":
            pop[int(r["year"]), r["sex"], r["age_group"]] = int(r["population"])
    shares = {(r["sex"], r["age_group"]): float(r["within_sex_employed_percent"])
              for r in read(DATA / "employed_age_shares_2024.csv")}
    rates = {}
    for sex in ["Male", "Female"]:
        # The 2024 control cancels in the later multiplicative calibration.
        # This alternative expression independently computes the calibrated rates.
        bands = [age for g, age in shares if g == sex]
        base = sum(shares[sex, a] * pop[2025, sex, a] / pop[2024, sex, a] for a in bands)
        stock_sum = 0
        for y in [2024, 2025]:
            c = controls[y]
            female = float(c["year_end_female_share"])
            stock_sum += float(c["year_end_employed_persons"]) * (female if sex == "Female" else 1-female)
        for a in bands:
            rates[sex, a] = shares[sex, a] / pop[2024, sex, a] * (stock_sum / 2) / base
    for row in read(DATA / "employment_rates.csv"):
        check(rates[row["sex"], row["age_group"]], float(row["rate_2025_2030"]))
    sums = defaultdict(float)
    for row in read(OLD / "age_sex_cumulative.csv"):
        k = row["spec"], row["timing"], row["scenario"]
        sums[k] += float(row["extra_survival_py"]) * rates[row["sex"], row["age_group"]]
    cum = read(DATA / "cumulative.csv")
    assert len(cum) == len(sums) == 33
    for row in cum:
        check(sums[row["spec"], row["timing"], row["scenario"]], float(row["updated_employed_py"]))
    for row in read(DATA / "employment_baseline.csv"):
        y = int(row["year"])
        check(sum(pop[y, sex, a] * r for (sex, a), r in rates.items()), float(row["national_16plus"]))
    return pop


def age_check(pop):
    stocks = {int(r["year"]): int(r["end_population_60plus"]) - int(r["end_population_65plus"])
              for r in read(DATA / "nbs_older_population.csv")}
    rate = {r["sex"]: r for r in read(DATA / "employment_rates.csv") if r["age_group"] == "60-64"}
    with (DATA / "age60_64_check.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["year", "employment_numerator_estimate", "wpp_midyear_pop",
                     "nbs_midyear_pop_approx", "rate_wpp", "rate_nbs", "difference_pp"])
        for y in [2024, 2025]:
            den_wpp = sum(pop[y, s, "60-64"] for s in rate)
            den_nbs = (stocks[y-1] + stocks[y]) / 2
            field = "rate_2024" if y == 2024 else "rate_2025_2030"
            num = sum(pop[y, s, "60-64"] * float(r[field]) for s, r in rate.items())
            wr.writerow([y, round(num, 5), den_wpp, int(den_nbs), round(num/den_wpp, 10),
                         round(num/den_nbs, 10), round(100*num*(1/den_wpp-1/den_nbs), 8)])


if __name__ == "__main__":
    age_check(verify())
    print("Reconciled 22 rates, 33 six-year results and 6 national annual denominators.")
