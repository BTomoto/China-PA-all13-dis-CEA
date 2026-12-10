"""从完整的 V1.2L 复算包提取经济分析所需的暴露轨迹。用法见 README。"""

import argparse
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd


ARCHIVE_SHA256 = "c23ed10cf947c4aa95be78ec557570fc6f9009baae0e21992d0f2f78ac5ef2b8"
SCENARIOS = {"B0 固定": "B0", "P15 渐进": "P15", "R1 渐进": "R1"}
TARGET = {"B0": 0.0, "P15": 0.15, "R1": 1.0}
GROUP = ["year", "age_group", "sex"]


def main(archive: Path, destination: Path):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("需要 README 中指定的 V1.2L 归档。")
    with ZipFile(archive) as source:
        exposure = pd.read_csv(io.BytesIO(source.read("audit/prior/scenario_cells.csv.gz")), compression="gzip")
        population = pd.read_csv(source.open("audit/core/input/population.csv"))
        employment = pd.read_csv(source.open("audit/core/input/employment.csv"))
        reference = pd.read_csv(source.open("audit/core/input/employment_annual.csv"))

    columns = ["scenario", *GROUP, "population", "p_inactive", "policy_p"]
    cells = exposure.loc[exposure.scenario.isin(SCENARIOS), columns].drop_duplicates().copy()
    cells["scenario"] = cells.scenario.map(SCENARIOS)
    assert len(cells) == 3 * 6 * 17 * 2 and not cells.duplicated(["scenario", *GROUP]).any()
    assert set(cells.year) == set(range(2025, 2031))
    pop = population.set_index(GROUP)["val"]
    assert pop.index.is_unique and len(pop) == 6 * 17 * 2
    np.testing.assert_array_equal(cells.population, pop.reindex(pd.MultiIndex.from_frame(cells[GROUP])).to_numpy())
    fraction = (cells.year - 2025) / 5 * cells.scenario.map(TARGET)
    np.testing.assert_allclose(cells.policy_p, cells.p_inactive * (1 - fraction), rtol=0, atol=1e-10)
    assert ((cells.policy_p >= 0) & (cells.policy_p <= cells.p_inactive + 1e-12)).all()

    cells["age_start"] = cells.age_group.str.extract(r"^(\d+)")[0].astype(int)
    cells["extra_active_vs_B0"] = cells.population * (cells.p_inactive - cells.policy_p)
    employment["sex"] = employment["性别"].map({"男": "Male", "女": "Female"})
    work = cells[cells.age_start < 65].merge(
        employment[["sex", "年龄", "七普局部分性别近似"]].rename(columns={"年龄": "age_group"}),
        on=["sex", "age_group"], how="left", validate="many_to_one"
    )
    assert len(work) == 3 * 6 * 9 * 2 and work["七普局部分性别近似"].notna().all()
    work["active_employed"] = work.extra_active_vs_B0 * work["七普局部分性别近似"]
    key = ["scenario", "year"]
    emp_total = work.groupby(key).active_employed.sum().sort_index()
    reference = reference[(reference.age_cap == 64) & (reference.setting == "七普局部分性别近似")
                          & reference.scenario.isin(SCENARIOS)].copy()
    reference["scenario"] = reference.scenario.map(SCENARIOS)
    old = reference.set_index(key).employment_years.sort_index()
    assert old.index.equals(emp_total.index)
    np.testing.assert_allclose(emp_total, old, rtol=0, atol=0.1)

    cells["inactive_modelled"] = cells.population * cells.policy_p
    annual = cells.groupby(key)[["population", "inactive_modelled", "extra_active_vs_B0"]].sum()
    annual["inactivity_fraction"] = annual.inactive_modelled / annual.population
    annual["extra_active_employed_20_64_vs_B0"] = emp_total
    destination.mkdir(parents=True, exist_ok=True)
    annual.reset_index().to_csv(destination / "scenario_annual.csv", index=False, float_format="%.10f")
    cells.sort_values(["scenario", "year", "age_start", "sex"])[
        ["scenario", *GROUP, "population", "p_inactive", "policy_p", "extra_active_vs_B0"]
    ].to_csv(destination / "scenario_cells.csv", index=False, float_format="%.10f")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    main(args.archive, args.destination)
