"""Extract national survey employment composition and WPP midyear populations.
Usage: python extract_inputs.py path/to/2-5.xlsx path/to/2-10.xlsx path/to/WPP.csv.gz
"""
import csv
import gzip
import hashlib
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

import openpyxl

DATA = Path(__file__).resolve().parent / "data"
DIGESTS = [
    "cdcc37c98f52ec20ac4f8b5d00f857ede1e56aedf791d684b70081c8a6c9741a",
    "15f8e9ff939c76784473afc5fcf59280a52f6e17eca155210fbe711cd77ce43a",
    "31804a296b663716236cd26c46415271cc9386fb3b2be56aff6467ad32283dc8",
]
BANDS = ["16-19"] + [f"{a}-{a+4}" for a in range(20, 65, 5)] + ["65+"]


def write(name, header, rows):
    with (DATA / name).open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def read_shares(path):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    shares = {}
    sex = None
    for label, value, *_ in book.active.values:
        if not isinstance(label, str):
            continue
        label = label.strip()
        if "Total" in label or "Male" in label or "Female" in label:
            sex = label.split()[-1]
        elif label in BANDS:
            assert sex in ("Total", "Male", "Female") and (sex, label) not in shares
            shares[sex, label] = value
    book.close()
    assert len(shares) == 33
    return shares


def populations(path):
    counts = Counter()
    seen = set()
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
        fields = next(csv.reader([next(stream)]))
        for row in csv.DictReader((line for line in stream if ",CHN," in line), fieldnames=fields):
            year, age = int(row["Time"]), int(row["AgeGrpStart"])
            if not (row["LocID"] == "156" and row["Variant"] == "Medium"
                    and 2024 <= year <= 2030 and 16 <= age <= 100):
                continue
            assert (year, age) not in seen and (age == 100 or row["AgeGrpSpan"] == "1")
            seen.add((year, age))
            band = BANDS[0] if age < 20 else BANDS[-1] if age >= 65 else f"{age//5*5}-{age//5*5+4}"
            for sex in ("Female", "Male"):
                people = Decimal(row[f"Pop{sex}"]) * 1000
                assert people == int(people)
                counts[year, sex, band] += int(people)
    assert len(seen) == 7 * 85 and len(counts) == 7 * 22
    return counts


if __name__ == "__main__":
    files = list(map(Path, sys.argv[1:]))
    assert len(files) == 3
    for path, digest in zip(files, DIGESTS):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    shares = read_shares(files[0])
    assert shares == read_shares(files[1]), "Yearbook tables 2-5 and 2-10 disagree"
    pop = populations(files[2])
    write("employed_age_shares_2024.csv", ["sex", "age_group", "within_sex_employed_percent"],
          [(sex, band, shares[sex, band]) for sex in ("Total", "Female", "Male") for band in BANDS])
    write("population_wpp.csv", ["year", "sex", "age_group", "population_persons"],
          [(*key, val) for key, val in sorted(pop.items())])
