"""Extract China's midyear single-age population from an official WPP 2024 bulk file."""
import argparse
import csv
import gzip
import hashlib
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WPP_SHA256 = "31804a296b663716236cd26c46415271cc9386fb3b2be56aff6467ad32283dc8"
WPP_URL = ("https://population.un.org/wpp/assets/Excel%20Files/"
           "1_Indicator%20(Standard)/CSV_FILES/"
           "WPP2024_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz")


def extract(source):
    if hashlib.sha256(source.read_bytes()).hexdigest() != WPP_SHA256:
        raise ValueError("WPP source checksum differs")
    records = []
    with gzip.open(source, "rt", encoding="utf-8-sig", newline="") as stream:
        lines = (line for line in stream if ",CHN," in line)
        columns = next(csv.reader([next(stream)]))
        for row in csv.DictReader(lines, fieldnames=columns):
            year, age = int(row["Time"]), int(row["AgeGrpStart"])
            if (row["LocID"], row["Variant"], row["AgeGrpSpan"]) != ("156", "Medium", "1"):
                continue
            if 2025 <= year <= 2030 and 20 <= age <= 64:
                for sex in ("Female", "Male"):
                    people = Decimal(row[f"Pop{sex}"]) * 1000
                    if people != int(people):
                        raise ValueError("Unanticipated WPP source precision")
                    records.append((year, age, sex, int(people)))
    if len(records) != 540 or len({r[:3] for r in records}) != 540:
        raise ValueError("Incomplete or duplicate single-age data")
    dest = ROOT / "data" / "wpp_population_single_age.csv"
    with dest.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("year", "age", "sex", "population_persons"))
        writer.writerows(sorted(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help=WPP_URL)
    extract(parser.parse_args().source)
