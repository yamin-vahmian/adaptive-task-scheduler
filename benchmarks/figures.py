import csv
from pathlib import Path
from statistics import mean

from scheduler.policy import POLICIES

ROOT = Path(__file__).parent
LABELS = ["FCFS", "SJF", "EDF", "Critical path", "Work stealing", "Adaptive"]


def draw(rows, field, title, unit, multiplier=1):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="366" viewBox="0 0 960 366" font-family="Arial,sans-serif" font-size="14" fill="#203451">',
        '<rect width="960" height="366" fill="white"/>',
        f'<text x="20" y="34" font-size="21" font-weight="bold">{title} ({unit})</text>',
    ]
    for i, label in enumerate(LABELS):
        svg.append(f'<text x="20" y="{108 + i * 37}">{label}</text>')
    for j, size in enumerate(("100", "1000", "10000")):
        x = 144 + j * 270
        svg.append(
            f'<text x="{x}" y="72" font-weight="bold">{int(size):,} tasks</text>'
        )
        values = [
            mean(
                float(r[field]) * multiplier
                for r in rows
                if r["policy"] == p and r["size"] == size
            )
            for p in POLICIES
        ]
        limit = 40 if field == "miss_rate" else max(values) * 1.06
        for i, value in enumerate(values):
            y = 92 + i * 37
            width = 184 * value / limit
            color = "#0b786e" if i == 5 else "#47658d"
            svg.extend(
                [
                    f'<rect x="{x}" y="{y}" width="{width:.1f}" height="20" fill="{color}"/>',
                    f'<text x="{x + width + 6:.1f}" y="{y + 16}">{value:.2f}</text>',
                ]
            )
    svg.append(
        '<text x="20" y="345" fill="#506580">Simulation · Mean of 18 trials per bar · Zero baseline · '
        + ("Common scale" if field == "miss_rate" else "Scale varies by panel")
        + "</text></svg>"
    )
    (ROOT.parent / "docs" / f"{field}.svg").write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    with (ROOT / "results.csv").open() as source:
        data = list(csv.DictReader(source))
    draw(data, "makespan", "Time to complete all tasks", "simulated seconds")
    draw(data, "miss_rate", "Tasks completed after their deadline", "%", 100)
