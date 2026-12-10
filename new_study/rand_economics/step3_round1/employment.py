"""Calculate additional working-age person-years and employed person-years."""
import gzip
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ECON = HERE.parent
DATA = HERE / "data"
MORTALITY = ECON / "step2_round3/data/mortality_survivors.csv.gz"
EMPLOYMENT = ECON / "round2/data/employment_census2020.csv"
PATH_KEYS = ["spec", "timing", "scenario"]
LAYER = ["sex", "age_group"]
ANNUAL = PATH_KEYS + ["year"]
PY_FIELDS = ["extra_survival_py", "extra_employed_py"]
FROZEN = {
    MORTALITY: "3f48677661d2336b5ac9b59cb2e53183c3942fc2b9eb3ac880c9bcb35d171b65",
    EMPLOYMENT: "c602a2e468283f14938bbe34b479300c60cf2a221e51455ad30c29dd9e23b384",
}


def compute():
    for file, digest in FROZEN.items():
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Input has changed: {file.name}")
    stocks = pd.read_csv(MORTALITY)
    employment = pd.read_csv(EMPLOYMENT).loc[lambda d: d.in_main_age_range]
    ratios = employment[LAYER + ["census_ratio"]]
    np.testing.assert_allclose(employment.census_ratio,
                               employment.sample_employed / employment.sample_population,
                               rtol=0, atol=5.1e-11)
    frame = stocks.merge(ratios, on=LAYER, how="left", validate="many_to_one")
    if len(ratios) != 18 or not frame.census_ratio.between(0, 1).all():
        raise ValueError("Age/sex lookup incomplete")
    if len(frame) != 17820 or frame.duplicated(ANNUAL + ["sex", "age"]).any():
        raise ValueError("Unexpected mortality handoff grid")

    # Both endpoints refer to this year's attained age. start_extra already excludes
    # people who aged out at the transition from last year to this year.
    frame["extra_survival_py"] = (frame.start_extra + frame.end_extra) / 2
    frame["extra_employed_py"] = frame.extra_survival_py * frame.census_ratio
    # Midyear WPP population multiplied by a one-year interval approximates exposure.
    frame["b0_employed_py_proxy"] = frame.risk_population * frame.census_ratio
    np.testing.assert_allclose(frame.extra_survival_py,
                               frame.start_extra + frame.net_deaths_averted / 2,
                               rtol=0, atol=1e-7)
    with (DATA / "employment_single_age.csv.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed:
            cols = ANNUAL + ["sex", "age", "age_group", "census_ratio", *PY_FIELDS]
            compressed.write(frame[cols].to_csv(index=False, float_format="%.14g").encode("utf-8"))
    sums = PY_FIELDS + ["b0_employed_py_proxy"]
    annual = frame.groupby(ANNUAL, as_index=False)[sums].sum()
    annual["extra_per_million_b0_employed_py"] = 1e6 * annual.extra_employed_py / annual.b0_employed_py_proxy
    annual.to_csv(DATA / "national_annual.csv", index=False, float_format="%.13g")
    cum = annual.groupby(PATH_KEYS, as_index=False)[sums].sum()
    cum["extra_per_million_b0_employed_py"] = 1e6 * cum.extra_employed_py / cum.b0_employed_py_proxy
    cum.to_csv(DATA / "national_cumulative.csv", index=False, float_format="%.13g")
    layers = frame.groupby(PATH_KEYS + LAYER, as_index=False)[PY_FIELDS].sum()
    layers.to_csv(DATA / "age_sex_cumulative.csv", index=False, float_format="%.13g")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    compute()
