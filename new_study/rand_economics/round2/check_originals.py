"""Cross-check public numeric files against the original NBS images and UN downloads.

Pass a directory containing the files named in data/sources.csv.
"""
import argparse
import csv
import gzip
import hashlib
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

DATA = Path(__file__).resolve().parent / "data"
# Bounds of the number columns and top scanline of each numeric row, in the source JPEGs.
GRIDS = {
    "21": (list(range(313, 2414, 100)), [225, 257, 289, 321, 353, 384] + list(range(415, 1056, 32))),
    "22": (list(range(322, 1475, 96)), list(range(250, 891, 32))),
    "23": ([322, 417, 512, 607, 702, 802, 897, 992, 1087, 1187] + list(range(1282, 2993, 95)),
           list(range(226, 867, 32)) + list(range(930, 1763, 32))),
    "15": (list(range(175, 1520, 96)),
           [175, 207, 239, 271, 303, 335, 367, 399, 431, 463, 495, 527, 591, 623, 655, 687, 719, 751,
            783, 815, 847, 879, 911, 943, 975, 1007, 1039, 1071, 1103, 1135, 1199]),
}
TABLES = {"21": "io_3_21", "22": "io_3_22", "23": "io_3_23", "15": "fof_3_15"}


def window(image, row_y, slot_x):
    return image[row_y:row_y + 10, slot_x:slot_x + 7]


def read_tables(folder):
    images = {}
    for table in GRIDS:
        with Image.open(folder / f"C03-{table}.jpg") as img:
            images[table] = np.asarray(img.convert("L"), dtype=float) / 255
    # Known cells from the first data and subtotal rows supply the two printed type weights.
    exemplars = defaultdict(list)
    seeds = {
        ("21", 225): "22600.7 56.0 42072.1 4133.0 6215.8 6198.0",
        ("21", 863): "64548.2 31069.0 78819.0 45532.6 54140.9 180389.9",
        ("21", 927): "-4280.8",
    }

    def label(text, image, y, right):
        integer, fraction = text.split(".")
        exemplars[fraction].append(window(image, y, right - 9))
        for i, char in enumerate(reversed(integer)):
            exemplars[char].append(window(image, y, right - 20 - 7 * i))

    for (table, y), row in seeds.items():
        for j, number in enumerate(row.split()):
            label(number, images[table], y, GRIDS[table][0][j + 1])
    label("-27176.5", images["15"], 175, GRIDS["15"][0][-1])
    exemplars = {k: np.stack(v) for k, v in exemplars.items()}

    def identify(glyph):
        error, character = min(
            (np.square(stack - glyph).mean(axis=(1, 2)).min(), c) for c, stack in exemplars.items()
        )
        if error > 0.017:
            raise ValueError("Printed glyph does not match its reference.")
        return character

    for table, (bounds, baselines) in GRIDS.items():
        image = images[table]
        parsed = np.full((len(baselines), len(bounds) - 1), np.nan)
        for i, y in enumerate(baselines):
            for j, (left, right) in enumerate(zip(bounds, bounds[1:])):
                if image[y:y + 10, left + 2:right].min() > 0.65:
                    continue
                fraction = identify(window(image, y, right - 9))
                integer = ""
                for slot in range(right - 20, left + 2, -7):
                    glyph = window(image, y, slot)
                    if glyph.min() > 0.6:
                        break
                    integer = identify(glyph) + integer
                parsed[i, j] = float(f"{integer}.{fraction}")
        expected = pd.read_csv(DATA / (TABLES[table] + ".csv")).drop(columns=["block", "row"], errors="ignore")
        np.testing.assert_allclose(parsed, expected, atol=0, rtol=0, equal_nan=True)
        print(f"表3-{table} 核对 {parsed.size} 个单元格，含原表空白")


def check_mortality(folder):
    path = folder / "wpp.gz"
    with gzip.open(path, "rt", encoding="utf-8-sig") as source:
        # Filter before CSV parsing to avoid materializing the entire world table.
        names = next(csv.reader(source))
        selected = csv.DictReader((line for line in source if ",CHN,CN," in line), fieldnames=names)
        rows = [(int(r["Time"]), r["Sex"], r["AgeGrp"], int(r["AgeGrpSpan"]), float(r["mx"]), float(r["qx"]))
                for r in selected
                if 2025 <= int(r["Time"]) <= 2030 and int(r["AgeGrpStart"]) >= 20
                and r["Sex"] in ("Male", "Female") and r["Variant"] == "Medium"]
    key = ["year", "sex", "age_group"]
    columns = [*key, "age_span", "mx", "qx_interval"]
    expected = pd.read_csv(DATA / "mortality_wpp.csv")[columns].set_index(key).sort_index()
    actual = pd.DataFrame(rows, columns=columns).set_index(key).sort_index()
    pd.testing.assert_frame_equal(expected, actual, check_exact=True)
    with gzip.open(folder / "annual.gz", "rt", encoding="utf-8-sig") as source:
        annual = [r for r in csv.DictReader(source)
                  if r["ISO3_code"] == "CHN" and r["Variant"] == "Medium" and 2025 <= int(r["Time"]) <= 2030]
    stored = pd.read_csv(DATA / "mortality_national_check.csv").set_index("year")
    assert len(annual) == len(stored) == 6
    for row in annual:
        published = stored.loc[int(row["Time"])]
        np.testing.assert_allclose([float(row["Deaths"])*1000, float(row["CDR"])],
                                   [published.wpp_deaths_people, published.wpp_crude_rate_per_1000],
                                   atol=1e-6, rtol=0)
    print("WPP 204组死亡率和6年死亡总量、粗死亡率已核对")


def main(folder):
    manifest = pd.read_csv(DATA / "sources.csv").dropna(subset=["sha256_download"])
    for entry in manifest.itertuples():
        with (folder / entry.local_source_name).open("rb") as src:
            digest = hashlib.file_digest(src, "sha256").hexdigest()
        if digest != entry.sha256_download:
            raise ValueError(f"源文件版本与本轮不同：{entry.local_source_name}")
    read_tables(folder)
    check_mortality(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    main(parser.parse_args().sources)
