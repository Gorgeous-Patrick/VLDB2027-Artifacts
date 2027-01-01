"""Summarize validated process means from a new two-host run using only stdlib."""

import csv
from collections import defaultdict
from html import escape
import json
from statistics import mean


def plot_run(directory):
    if not json.loads((directory / "complete.json").read_text())["passed"]:
        raise ValueError("Use a completed measurement directory")
    from check_receipts import check

    check(directory)
    groups = defaultdict(list)
    if not (directory / "processes.csv").exists():
        print("Verified diagnostic CSVs in", directory)
        return

    with (directory / "processes.csv").open() as f:
        for row in csv.DictReader(f):
            key = tuple(row[k] for k in ("app", "study", "point", "metric", "mode"))
            groups[key].append(row)
    values = defaultdict(list)
    for (app, study, point, layer, mode), rows in groups.items():
        label = f"{app} / {study} / {point} / {mode}"
        for field in ("server_ms", "exchanges"):
            if not all(r.get(field) for r in rows):
                continue
            samples = [float(r[field]) for r in rows]
            values[field].append((label, mean(samples), min(samples), max(samples)))
        ms = [float(r[layer + "_ms"]) for r in rows]
        values[layer].append((label, mean(ms), min(ms), max(ms)))
    for layer, rows in values.items():
        title = {
            "exchanges": "Protocol exchanges",
            "server_ms": "PostgreSQL statement duration",
            "protocol": "Client protocol time",
            "http": "Jac HTTP workflow latency",
        }[layer]
        width = 520 / max(1e-12, max(high for _, _, _, high in rows))
        unit = "exchanges" if layer == "exchanges" else "ms"
        with (directory / (layer + ".svg")).open("w") as f:
            print(
                f'<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="{66 + 27 * len(rows)}" font-family="sans-serif" font-size="14">',
                file=f,
            )
            print('<rect width="100%" height="100%" fill="white"/>', file=f)
            print(
                f'<text x="18" y="30" font-weight="bold">{title} ({unit}/workflow) · mean and range of process means</text>',
                file=f,
            )
            for i, (label, value, low, high) in enumerate(rows):
                y = 56 + 27 * i
                print(f'<text x="18" y="{y + 5}">{escape(label)}</text>', file=f)
                print(
                    f'<rect x="515" y="{y - 8}" height="16" width="{width * value}" fill="#348691"/>',
                    file=f,
                )
                print(
                    f'<path d="M{515 + width * low} {y} H{515 + width * high}" stroke="#132845" stroke-width="3"/>',
                    file=f,
                )
                print(f'<text x="1050" y="{y + 5}">{value:.3f}</text>', file=f)
            print("</svg>", file=f)
        print(directory / (layer + ".svg"))
