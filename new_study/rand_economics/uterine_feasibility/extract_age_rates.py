"""Extract the historical (2015) incidence series from Sun et al., Fig. 1A.

Supply the original PNG path. The optional second argument is the output CSV.
Coordinates refer to the unmodified 2274 x 920 image. The shadowed young-age
markers are bracketed by the urban and rural curves instead of filled in.
"""
import argparse
import csv
import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image

FIG_SHA256 = "e3867cafbdb13ada415d23be9ccb08c1294101398ebb97f8cd0cc8c04346a881"
X = (427, 470, 512, 554, 596, 639, 680, 723, 765, 807, 849, 892, 934, 976)
AGE = (*range(20, 85, 5), 85)
TICK_Y = (24, 149, 271, 410, 523, 645, 765)
TICK_RATE = (30, 25, 20, 15, 10, 5, 0)
ORANGE = (217, 119, 51)
RED = (210, 62, 69)
OCHRE = (176, 130, 51)


def rate(y):
    return float(np.interp(y, TICK_Y, TICK_RATE))


def marker(column, rgb):
    rows = np.flatnonzero(np.max(np.abs(column[140:770] - rgb), axis=1) < 28)
    return rows + 140


def extract(source):
    if hashlib.sha256(source.read_bytes()).hexdigest() != FIG_SHA256:
        raise ValueError("Image differs from the published figure used for calibration")
    rgba = Image.open(source).convert("RGBA")
    white = Image.new("RGBA", rgba.size, "white")
    white.alpha_composite(rgba)
    image = np.array(white.convert("RGB"), dtype=np.int16)
    for age, x in zip(AGE, X):
        column = image[:, x]
        all_areas = marker(column, ORANGE)
        if age < 45:
            # Rural and urban line strokes bound their population-weighted total.
            if all_areas.size:
                raise ValueError("Review overlapping markers at young ages")
            strokes = np.concatenate((marker(column, RED), marker(column, OCHRE)))
            lo = math.floor(10 * rate(strokes.max() + 2)) / 10
            hi = math.ceil(10 * rate(strokes.min() - 2)) / 10
            yield age, x, "", lo, hi, "bounded_by_urban_rural_traces"
        else:
            val = rate(np.median(all_areas))
            if age == 55:
                if abs(val - 21.96) > 0.2:
                    raise ValueError("Digitised peak disagrees with the original label")
                yield age, x, 21.96, "", "", "published_text_and_figure_label"
            else:
                yield age, x, round(val, 1), "", "", "digitised_national_marker"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path)
    parser.add_argument("output", type=Path, nargs="?", default=Path(__file__).with_name("age_rates_2015.csv"))
    args = parser.parse_args()
    with args.output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("age_start", "marker_x_px", "rate_per_100k_women", "graph_lower", "graph_upper", "basis"))
        writer.writerows(extract(args.png))
