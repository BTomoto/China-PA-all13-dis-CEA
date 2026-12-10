"""Compare the 2025 annual source extract with a local copy of official table 1."""
import csv
import sys
from html.parser import HTMLParser
from pathlib import Path


class TableRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.row = None
        self.cell = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th","td"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("td","th") and self.cell is not None:
            if self.row is not None:
                self.row.append("".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


if __name__ == "__main__":
    parser = TableRows()
    parser.feed(Path(sys.argv[1]).read_text(encoding="utf-8"))
    with (Path(__file__).resolve().parent/"data/official_industry_2025.csv").open(encoding="utf-8") as f:
        extract = list(csv.DictReader(f))
    for r in extract:
        label = {"gdp":"GDP", "manufacturing":"#制造业"}.get(r["item"],r["项目"])
        matches = [(row[2],row[4]) for row in parser.rows if len(row)==5 and row[0]==label]
        if not matches or set(matches)!={(r["annual_current_100m_cny"],r["annual_real_growth_pct"])}:
            raise ValueError(f"Published annual data differ for {label}")
    print(f"All {len(extract)} annual values and growth rates match the official HTML.")
