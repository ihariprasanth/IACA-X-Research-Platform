"""Plot observed flash-run trade-offs. Run after iacax.benchmark."""
import csv
from pathlib import Path
import sys
from xml.sax.saxutils import escape


def main(directory):
    with (directory / "paired.csv").open(newline="", encoding="utf-8") as file:
        rows = [r for r in csv.DictReader(file) if r["scenario"] == "flash"]
    names = ("fifo", "priority", "fair", "edf", "reactive", "adaptive", "predictive", "max_min", "psis")
    stats = {(int(r["category"]), r["metric"], r["comparator"]): r for r in rows}

    def value(category, metric, name):
        row = stats[category, metric, "fifo" if name == "psis" else name]
        return float(row["psis" if name == "psis" else "baseline"])

    points = [(name, sum(value(k, "bytes", name) for k in range(3)) / 1_000_000,
               value(0, "p99_ms", name), value(0, "useful_fraction", name)) for name in names]
    frontier = [(name, x, y, success) for name, x, y, success in points if not any(
        a <= x and b <= y and rate >= success and (a, b, rate) != (x, y, success)
        for _, a, b, rate in points
    )]
    xmax = max(x for _, x, _, _ in points) * 1.15
    ymax = max(y for _, _, y, _ in points) * 1.1
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 530">',
           '<rect width="900" height="530" fill="white"/>',
           '<g font-family="sans-serif" font-size="14" fill="#17233b">',
           '<text x="55" y="28" font-size="20">Flash-sale trade-offs across test seeds</text>',
           '<text x="55" y="52">Red marker = Pareto frontier across bytes ↓, critical p99 ↓, completion ↑</text>',
           '<path d="M70 78v355h785" fill="none" stroke="#7d8796"/>',
           '<text x="69" y="72">Critical p99 (ms)</text>',
           '<text x="420" y="492">Total wire bytes (MB)</text>']
    for i in range(6):
        x = 70 + 780 * i / 5
        y = 433 - 350 * i / 5
        svg.append(f'<text x="{x:.1f}" y="455">{xmax*i/5:.1f}</text>')
        svg.append(f'<text x="32" y="{y:.1f}">{ymax*i/5:.0f}</text>')
    labels = []
    for point in points:
        name, x, y, rate = point
        px = 70 + 780 * x / xmax
        py = 433 - 350 * y / ymax
        color = "#a52d24" if point in frontier else "#225ba4"
        svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{color}"/>')
        labels.append((py, px, color, f"{name} {rate:.0%}"))
    last = 45
    for py, px, color, label in sorted(labels):
        ly = max(py, last + 16)
        lx = min(px + 9, 770)
        svg.append(f'<path d="M{px:.1f},{py:.1f}L{lx:.1f},{ly:.1f}" stroke="{color}" opacity=".5"/>')
        svg.append(f'<text x="{lx:.1f}" y="{ly+4:.1f}" fill="{color}">{escape(label)}</text>')
        last = ly
    svg.append("</g></svg>")
    (directory / "pareto.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))


