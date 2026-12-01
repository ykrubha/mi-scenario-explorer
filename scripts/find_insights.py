"""Generate candidate findings for the report from the real data.

    python scripts/find_insights.py            # writes results/insights.md

It runs the comparisons a reader would ask first (bad weather vs clear, dark vs
daylight, rural vs urban) and the top of the severity ranking, with confidence
intervals, so you can pick the one or two findings worth writing up. The
numbers are computed; the interpretation is yours to write.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scenario_explorer import analysis  # noqa: E402
from scenario_explorer.cli import build_parser, load  # noqa: E402
from scenario_explorer.engines import InvertedIndexEngine  # noqa: E402
from scenario_explorer.query import Query  # noqa: E402

COMPARISONS = [
    ("Snow vs clear", "weather=snow", "weather=clear"),
    ("Rain vs clear", "weather=rain", "weather=clear"),
    ("Dark, unlighted vs daylight", "lighting=dark_unlighted", "lighting=daylight"),
    ("Dark, lighted vs dark, unlighted", "lighting=dark_lighted", "lighting=dark_unlighted"),
    ("Rural vs urban", "area=rural", "area=urban"),
    ("Freeway vs local road", "road_class=interstate_freeway", "road_class=local"),
    ("Rain at night on rural roads vs clear daytime freeway",
     "weather=rain lighting=dark_unlighted|dark_lighted area=rural",
     "weather=clear lighting=daylight road_class=interstate_freeway"),
    ("Weekend overnight vs weekday midday", "day_type=weekend time_of_day=overnight",
     "day_type=weekday time_of_day=midday"),
]


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def main() -> int:
    args = build_parser().parse_args(sys.argv[1:] + ["stats"])
    dataset = load(args)
    index = InvertedIndexEngine(dataset)
    sources = dataset.sources()
    lines = ["# Candidate findings", "",
             f"{len(dataset):,} crashes; years {', '.join(dataset.years())}; sources {', '.join(sorted(sources))}.",
             "KSI = killed or seriously injured, as a share of crashes with known severity. "
             "It measures how bad crashes are in a scenario, not how likely they are.", ""]
    if "mtcf" in sources:
        mtcf = "source=mtcf"
        lines += ["## Severity comparisons (MTCF, all severities)", "",
                  "| Comparison | A crashes | A KSI (95% CI) | B crashes | B KSI (95% CI) | A/B |", "|---|---:|---|---:|---|---:|"]
        for title, a, b in COMPARISONS:
            sa, sb = analysis.compare(index, Query.parse(f"{a} {mtcf}"), Query.parse(f"{b} {mtcf}"))
            ratio = f"{sa.ksi_rate / sb.ksi_rate:.2f}x" if sa.ksi_rate and sb.ksi_rate else "n/a"
            ci = lambda s: f"{pct(s.ksi_rate)} ({pct(s.ksi_interval[0])}-{pct(s.ksi_interval[1])})"  # noqa: E731
            lines.append(f"| {title} | {sa.count:,} | {ci(sa)} | {sb.count:,} | {ci(sb)} | {ratio} |")
        lines += ["", "## Most severe two-condition scenarios (MTCF, >= 500 crashes)", ""]
        for r in analysis.rank_scenarios(index, "ksi_rate", 500, 2, Query.of(source="mtcf"), top=15):
            lines.append(f"- {r.query.describe()}: KSI {pct(r.value)} (CI {pct(r.low)}-{pct(r.high)}), "
                         f"n={r.support:,}, lift {r.lift:.2f}x")
        lines += ["", "## Least severe two-condition scenarios (MTCF, >= 500 crashes)", ""]
        everything = analysis.rank_scenarios(index, "ksi_rate", 500, 2, Query.of(source="mtcf"), top=None)
        for r in everything[-8:]:
            lines.append(f"- {r.query.describe()}: KSI {pct(r.value)}, n={r.support:,}, lift {r.lift:.2f}x")
    if "fars" in sources:
        lines += ["", "## Deaths per fatal crash (FARS)", ""]
        for r in analysis.rank_scenarios(index, "deaths_per_crash", 100, 2, Query.of(source="fars"), top=12):
            lines.append(f"- {r.query.describe()}: {r.value:.3f} deaths per crash, n={r.support:,}, lift {r.lift:.2f}x")
        lines += ["", "## Where fatal crashes happen (FARS share vs MTCF share)", ""]
        if "mtcf" in sources:
            lines += ["Over-representation = share of fatal (FARS) crashes in a scenario / share of all (MTCF) crashes.", "",
                      "| Scenario | Share of fatal crashes | Share of all crashes | Over-representation |", "|---|---:|---:|---:|"]
            n_f, n_m = index.count(Query.of(source="fars")), index.count(Query.of(source="mtcf"))
            rows = []
            for attribute in ("lighting", "area", "road_class", "time_of_day", "weather"):
                for value in analysis._scenario_values(attribute):
                    f = index.count(Query.of({attribute: value, "source": "fars"})) / n_f
                    m = index.count(Query.of({attribute: value, "source": "mtcf"})) / n_m
                    if m > 0.005:
                        rows.append((f / m, attribute, value, f, m))
            for ratio, attribute, value, f, m in sorted(rows, reverse=True):
                lines.append(f"| {attribute}={value} | {pct(f)} | {pct(m)} | {ratio:.2f}x |")
    out = Path("results/insights.md")
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
