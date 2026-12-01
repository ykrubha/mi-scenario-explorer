"""Generate candidate findings for the report from the real data.

    python scripts/find_insights.py            # writes results/insights.md

It runs the comparisons a reader would ask first (bad weather vs clear, dark vs
daylight, rural vs urban), the top and bottom of the severity ranking, Michigan
vs the US for fatal crashes, and which conditions are over-represented among
fatal crashes. Numbers are computed; the interpretation is yours to write.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scenario_explorer import analysis  # noqa: E402
from scenario_explorer.analysis import _scenario_values  # noqa: E402
from scenario_explorer.cli import build_parser, load  # noqa: E402
from scenario_explorer.engines import InvertedIndexEngine  # noqa: E402
from scenario_explorer.query import Query  # noqa: E402

COMPARISONS = [
    ("Snow vs clear", "weather=snow", "weather=clear"),
    ("Rain vs clear", "weather=rain", "weather=clear"),
    ("Dark, unlighted vs daylight", "lighting=dark_unlighted", "lighting=daylight"),
    ("Dark, lighted vs dark, unlighted", "lighting=dark_lighted", "lighting=dark_unlighted"),
    ("Rural vs urban", "area=rural", "area=urban"),
    ("Interstate vs other roads", "road_class=interstate_freeway", "road_class=non_interstate"),
    ("Rain at night on rural roads vs clear daytime interstate",
     "weather=rain lighting=dark_unlighted|dark_lighted area=rural",
     "weather=clear lighting=daylight road_class=interstate_freeway"),
    ("Weekend overnight vs weekday midday", "day_type=weekend time_of_day=overnight",
     "day_type=weekday time_of_day=midday"),
    ("Midwest snow vs Midwest clear", "region=midwest weather=snow", "region=midwest weather=clear"),
]


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def ci(s):
    low, high = s.ksi_interval
    return f"{pct(s.ksi_rate)} ({pct(low)}-{pct(high)})"


def main() -> int:
    args = build_parser().parse_args(sys.argv[1:] + ["stats"])
    dataset = load(args)
    index = InvertedIndexEngine(dataset)
    sources = dataset.sources()
    severity_source = "crss" if "crss" in sources else ("mtcf" if "mtcf" in sources else None)
    lines = ["# Candidate findings", "",
             f"{len(dataset):,} crash records; years {', '.join(dataset.years())}; sources {', '.join(sorted(sources))}.",
             "KSI = killed or seriously injured, as a weighted share of crashes with known severity. "
             "It measures how bad crashes are in a scenario, not how likely they are.", ""]

    if severity_source:
        src = f"source={severity_source}"
        lines += [f"## Severity comparisons ({severity_source.upper()}, all severities, survey-weighted)", "",
                  "| Comparison | A records | A KSI (95% CI) | B records | B KSI (95% CI) | A/B |",
                  "|---|---:|---|---:|---|---:|"]
        for title, a, b in COMPARISONS:
            sa, sb = analysis.compare(index, Query.parse(f"{a} {src}"), Query.parse(f"{b} {src}"))
            ratio = f"{sa.ksi_rate / sb.ksi_rate:.2f}x" if sa.ksi_rate and sb.ksi_rate else "n/a"
            lines.append(f"| {title} | {sa.count:,} | {ci(sa)} | {sb.count:,} | {ci(sb)} | {ratio} |")
        within = Query.of(source=severity_source)
        everything = analysis.rank_scenarios(index, "ksi_rate", 500, 2, within, top=None)
        lines += ["", "## Most severe two-condition scenarios (>= 500 records)", ""]
        for r in everything[:15]:
            lines.append(f"- {r.query.describe()}: KSI {pct(r.value)} (CI {pct(r.low)}-{pct(r.high)}), "
                         f"n={r.support:,}, lift {r.lift:.2f}x")
        lines += ["", "## Least severe two-condition scenarios (>= 500 records)", ""]
        for r in everything[-8:]:
            lines.append(f"- {r.query.describe()}: KSI {pct(r.value)}, n={r.support:,}, lift {r.lift:.2f}x")

    if "fars" in sources:
        fars = Query.of(source="fars")
        lines += ["", "## Deaths per fatal crash (FARS, all states)", ""]
        for r in analysis.rank_scenarios(index, "deaths_per_crash", 300, 2, fars, top=12):
            lines.append(f"- {r.query.describe()}: {r.value:.3f} deaths per crash, n={r.support:,}, lift {r.lift:.2f}x")

        mi, us = Query.of(source="fars", state="26"), fars
        n_mi, n_us = index.count(mi), index.count(us)
        if n_mi and n_us > n_mi:
            lines += ["", "## Michigan vs the US: what Michigan's fatal crashes look like (FARS)", "",
                      f"Michigan: {n_mi:,} fatal crashes; US: {n_us:,}.", "",
                      "| Condition | Share of Michigan fatal crashes | Share of US fatal crashes | Michigan / US |",
                      "|---|---:|---:|---:|"]
            rows = []
            for attribute in ("weather", "lighting", "area", "road_class", "time_of_day", "day_type"):
                for value in _scenario_values(attribute):
                    m = index.count(mi.with_condition(attribute, value)) / n_mi
                    u = index.count(us.with_condition(attribute, value)) / n_us
                    if u > 0.005:
                        rows.append((m / u, attribute, value, m, u))
            for ratio, attribute, value, m, u in sorted(rows, reverse=True):
                lines.append(f"| {attribute}={value} | {pct(m)} | {pct(u)} | {ratio:.2f}x |")

        if "crss" in sources:
            crss = Query.of(source="crss")
            total_w = index.weight_of(index.query(crss))
            lines += ["", "## Which conditions are over-represented among fatal crashes? (FARS vs weighted CRSS)", "",
                      "Ratio = share of US fatal crashes (FARS) / share of all US police-reported crashes (CRSS, weighted).", "",
                      "| Condition | Share of fatal crashes | Share of all crashes | Over-representation |",
                      "|---|---:|---:|---:|"]
            rows = []
            for attribute in ("weather", "lighting", "area", "time_of_day", "day_type"):
                for value in _scenario_values(attribute):
                    f = index.count(fars.with_condition(attribute, value)) / n_us
                    a = index.weight_of(index.query(crss.with_condition(attribute, value))) / total_w
                    if a > 0.005:
                        rows.append((f / a, attribute, value, f, a))
            for ratio, attribute, value, f, a in sorted(rows, reverse=True):
                lines.append(f"| {attribute}={value} | {pct(f)} | {pct(a)} | {ratio:.2f}x |")

    out = Path("results/insights.md")
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
