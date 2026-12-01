"""Streamlit front end:  streamlit run app.py

Tabs: Explore (scenario builder + drill-down facets) | Compare | Riskiest scenarios |
Record lookup | Performance | Data quality.
"""

from __future__ import annotations

import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from scenario_explorer import analysis
from scenario_explorer.engines import FullScanEngine, InvertedIndexEngine
from scenario_explorer.loaders import load_sources_cached
from scenario_explorer.query import Query
from scenario_explorer.schema import CLOSED_VOCAB, SCENARIO_ATTRIBUTES, UNKNOWN

BLUE, ORANGE = "#257de0", "#f47230"   # categorical slots 1 and 2 (validated palette)
STATE_NAMES = {"26": "Michigan", "39": "Ohio", "18": "Indiana", "17": "Illinois", "55": "Wisconsin",
               "06": "California", "48": "Texas", "12": "Florida", "36": "New York"}
LABELS = {
    "region": "Region", "state": "State (FARS only)",
    "weather": "Weather", "lighting": "Lighting", "area": "Rural / urban", "road_class": "Road type",
    "time_of_day": "Time of day", "day_type": "Day", "severity": "Worst injury", "source": "Source",
}
PRETTY = lambda v: v.replace("_", " ")  # noqa: E731

st.set_page_config(page_title="Michigan Driving Scenario Explorer", page_icon="🚗", layout="wide")


# ------------------------------------------------------------------ data
def _has_accident_files(folder: str) -> bool:
    root = Path(folder) if folder else None
    return bool(root and root.exists() and any(p.name.lower() == "accident.csv" for p in root.rglob("*")))


@st.cache_resource(show_spinner="Loading crash records and building the index…")
def load(fars_dir: str, crss_dir: str, mtcf_dir: str, michigan_only: bool):
    fars = [Path(fars_dir)] if _has_accident_files(fars_dir) else []
    crss = [Path(crss_dir)] if _has_accident_files(crss_dir) else []
    mtcf = sorted(Path(mtcf_dir).glob("*.csv")) if mtcf_dir and Path(mtcf_dir).exists() else []
    if not fars and not crss and not mtcf:
        return None
    dataset, reports, duplicates = load_sources_cached(fars, mtcf, state="26" if michigan_only else None, crss=crss)
    return dataset, reports, duplicates, InvertedIndexEngine(dataset), FullScanEngine(dataset)


with st.sidebar:
    st.header("Data")
    fars_dir = st.text_input("FARS folder (fatal crashes, census)", "data/raw/fars")
    crss_dir = st.text_input("CRSS folder (all severities, weighted sample)", "data/raw/crss")
    mtcf_dir = st.text_input("Optional: Michigan Traffic Crash Facts exports", "data/raw/mtcf")
    michigan_only = st.checkbox("FARS: load Michigan crashes only", value=False,
                                help="Off: every state is loaded and you can filter State = Michigan.")

loaded = load(fars_dir, crss_dir, mtcf_dir, michigan_only)
st.title("Michigan Driving Scenario Explorer")
if loaded is None:
    st.warning("No data found. Run `python scripts/download_data.py`, then reload. See data/README.md.")
    st.stop()
dataset, reports, duplicates, index, scan = loaded
sources = sorted(dataset.sources())
st.caption(f"{len(dataset):,} crashes · years {dataset.years()[0]}–{dataset.years()[-1]} · "
           f"sources: {', '.join(sources)} · index built in {index.build_seconds:.1f}s")


def scenario_builder(key: str, defaults: dict | None = None) -> Query:
    """Multiselects for each attribute -> Query. Empty multiselect = no condition."""
    defaults = defaults or {}
    conditions = {}
    attrs = list(SCENARIO_ATTRIBUTES)
    location = ["region", "state"] + (["source"] if len(sources) > 1 else [])
    for row in (attrs, location):
        cols = st.columns(len(attrs))
        for col, attribute in zip(cols, row):
            if attribute == "state":
                options = sorted(v for v in index.postings["state"] if v != UNKNOWN)
                fmt = lambda v: f"{STATE_NAMES.get(v, 'FIPS ' + v)}"  # noqa: E731
            else:
                options = [v for v in CLOSED_VOCAB[attribute] if v in index.postings[attribute]]
                fmt = PRETTY
            chosen = col.multiselect(LABELS[attribute], options,
                                     default=[v for v in defaults.get(attribute, []) if v in options],
                                     format_func=fmt, key=f"{key}-{attribute}")
            if chosen:
                conditions[attribute] = chosen
    return Query.of(conditions)


def pct(x):
    return "—" if x is None else f"{100 * x:.1f}%"


def metric_row(s: analysis.ScenarioSummary):
    c1, c2, c3, c4 = st.columns(4)
    weighted = abs(s.estimated_crashes - s.count) > 0.5
    c1.metric("Matching crashes", f"{s.count:,}",
              help=f"Sample records. After CRSS survey weighting these represent about {s.estimated_crashes:,.0f} crashes."
              if weighted else None)
    c2.metric("Share of all crashes", pct(s.share_of_dataset))
    low, high = s.ksi_interval
    c3.metric("Killed or seriously injured", pct(s.ksi_rate),
              help=f"95% CI {pct(low)}–{pct(high)}. Share of crashes with known severity that were fatal or "
                   "suspected-serious. This is severity, not crash risk: the data has no exposure (miles driven).")
    c4.metric("Deaths per fatal crash", "—" if s.deaths_per_crash is None else f"{s.deaths_per_crash:.2f}")


tab_explore, tab_compare, tab_rank, tab_record, tab_perf, tab_data = st.tabs(
    ["Explore", "Compare scenarios", "Riskiest scenarios", "Record lookup", "Performance", "Data quality"])

# ------------------------------------------------------------------ explore
with tab_explore:
    st.subheader("Build a scenario")
    q = scenario_builder("explore")
    s = analysis.summarize(index, q, examples=200)
    metric_row(s)
    note = analysis.overlap_warning(index, q)
    if note:
        st.info(note)
    st.caption(f"Query: `{q.describe()}` · inverted index {1000 * index.last_stats.seconds:.2f} ms")

    st.markdown("**Drill down.** How many of these crashes fall under each value — i.e. what each next filter would leave.")
    t0 = time.perf_counter()
    facets = analysis.facet_counts(index, q)
    facet_ms = 1000 * (time.perf_counter() - t0)
    st.caption(f"All facet counts computed with the index in {facet_ms:.1f} ms")
    grid = st.columns(4)
    for i, attribute in enumerate(list(SCENARIO_ATTRIBUTES) + ["severity"]):
        counts = facets.get(attribute, {})
        if not counts:
            continue
        frame = pd.DataFrame({"value": [PRETTY(v) for v in counts], "crashes": list(counts.values())})
        chart = (alt.Chart(frame, title=LABELS[attribute], height=24 * len(frame) + 30)
                 .mark_bar(color=BLUE, cornerRadiusEnd=4)
                 .encode(y=alt.Y("value:N", sort="-x", title=None), x=alt.X("crashes:Q", title=None),
                         tooltip=["value", alt.Tooltip("crashes:Q", format=",")]))
        grid[i % 4].altair_chart(chart, width="stretch")

    with st.expander(f"First {len(s.example_ids)} matching records"):
        rows = [dataset[rid].as_dict() for rid in s.example_ids]
        if rows:
            st.dataframe(pd.DataFrame(rows).drop(columns=["raw"]), hide_index=True, width="stretch")

# ------------------------------------------------------------------ compare
with tab_compare:
    st.subheader("Two scenarios side by side")
    st.markdown("**Scenario A**")
    qa = scenario_builder("A", {"weather": ["rain", "snow"], "lighting": ["dark_unlighted"], "area": ["rural"],
                                "source": ["crss"]})
    st.markdown("**Scenario B**")
    qb = scenario_builder("B", {"weather": ["clear"], "lighting": ["daylight"], "road_class": ["interstate_freeway"],
                                "source": ["crss"]})
    sa, sb = analysis.compare(index, qa, qb)
    left, right = st.columns(2)
    with left:
        st.markdown(f"**A** · `{qa.describe()}`")
        metric_row(sa)
    with right:
        st.markdown(f"**B** · `{qb.describe()}`")
        metric_row(sb)
    if sa.ksi_rate is not None and sb.ksi_rate:
        st.success(f"Crashes in A are **{sa.ksi_rate / sb.ksi_rate:.2f}×** as likely to kill or seriously injure "
                   f"someone as crashes in B (A: {pct(sa.ksi_rate)}, B: {pct(sb.ksi_rate)}).")
    note = analysis.overlap_warning(index, qa)
    if note:
        st.info(note)
    by = st.selectbox("Compare the mix of", ["severity", "time_of_day", "road_class", "weather", "lighting", "day_type"],
                      format_func=lambda a: LABELS[a])
    da, db = analysis.distribution(index, by, qa), analysis.distribution(index, by, qb)
    frame = pd.DataFrame(
        [{"value": PRETTY(v), "scenario": "A", "share": n / sa.count} for v, n in da.items() if sa.count]
        + [{"value": PRETTY(v), "scenario": "B", "share": n / sb.count} for v, n in db.items() if sb.count])
    if not frame.empty:
        chart = (alt.Chart(frame, height=320).mark_bar(cornerRadiusEnd=4)
                 .encode(x=alt.X("value:N", title=None, sort=[PRETTY(v) for v in CLOSED_VOCAB[by]]),
                         xOffset="scenario:N", y=alt.Y("share:Q", axis=alt.Axis(format="%"), title="Share of crashes"),
                         color=alt.Color("scenario:N", scale=alt.Scale(domain=["A", "B"], range=[BLUE, ORANGE])),
                         tooltip=["scenario", "value", alt.Tooltip("share:Q", format=".1%")]))
        st.altair_chart(chart, width="stretch")

# ------------------------------------------------------------------ ranking
with tab_rank:
    st.subheader("Which scenarios are most severe?")
    c1, c2, c3, c4 = st.columns(4)
    metric = c1.selectbox("Outcome", ["ksi_rate", "deaths_per_crash", "count"],
                          format_func={"ksi_rate": "Killed or seriously injured rate", "deaths_per_crash": "Deaths per fatal crash",
                                       "count": "Number of crashes"}.get)
    default_source = "fars" if metric == "deaths_per_crash" else ("crss" if "crss" in sources else "mtcf")
    within_source = c2.selectbox("Within source", sources, index=sources.index(default_source) if default_source in sources else 0)
    min_support = c3.number_input("Minimum crashes per scenario", 10, 100_000, 300, step=50)
    depth = c4.radio("Conditions per scenario", [1, 2], index=1, horizontal=True)
    t0 = time.perf_counter()
    ranked = analysis.rank_scenarios(index, metric, int(min_support), depth, Query.of(source=within_source), top=25)
    took = time.perf_counter() - t0
    if metric == "ksi_rate" and within_source == "fars":
        st.warning("Every FARS crash is fatal, so the KSI rate is 100% everywhere. Use CRSS for this outcome.")
    if ranked:
        fmt = {"ksi_rate": pct, "deaths_per_crash": lambda v: f"{v:.2f}", "count": lambda v: f"{v:,.0f}"}[metric]
        st.caption(f"Ranked every scenario with ≥{min_support} crashes in {took:.2f}s using posting-list intersections. "
                   f"Baseline: {fmt(ranked[0].baseline)}.")
        st.dataframe(pd.DataFrame([{
            "Scenario": r.query.describe().replace("_", " "), "Crashes": r.support, "Outcome": fmt(r.value),
            "95% CI": f"{pct(r.low)}–{pct(r.high)}" if r.low is not None else "",
            "Lift vs baseline": f"{r.lift:.2f}×" if r.lift else ""} for r in ranked]),
            hide_index=True, width="stretch")
    else:
        st.info("No scenario has that many crashes. Lower the minimum.")

# ------------------------------------------------------------------ record
with tab_record:
    st.subheader("Look up one crash")
    rid = st.number_input("Record ID", 0, len(dataset) - 1, 0)
    record = dataset[int(rid)]
    left, right = st.columns(2)
    left.markdown("**Canonical fields**")
    left.table(pd.DataFrame([(k, str(v)) for k, v in record.as_dict().items() if k != "raw"], columns=["field", "value"]))
    right.markdown("**Original source values**")
    right.table(pd.DataFrame(list(record.as_dict()["raw"].items()), columns=["column", "value"]))

# ------------------------------------------------------------------ performance
with tab_perf:
    st.subheader("Full scan vs inverted index, live")
    q = scenario_builder("perf", {"weather": ["fog"], "lighting": ["dark_unlighted"]})
    reps = 5
    scan_times, index_times = [], []
    for _ in range(reps):
        t0 = time.perf_counter(); a = scan.query(q); scan_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter(); b = index.query(q); index_times.append(time.perf_counter() - t0)
    scan_ms, index_ms = 1000 * sorted(scan_times)[reps // 2], 1000 * sorted(index_times)[reps // 2]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Full scan", f"{scan_ms:.2f} ms", help=f"tested all {len(dataset):,} records")
    c2.metric("Inverted index", f"{index_ms:.3f} ms",
              help=f"candidate set sizes {index.last_stats.candidate_sizes}, "
                   f"{index.last_stats.elements_examined:,} elements examined")
    c3.metric("Speedup", f"{scan_ms / index_ms:,.0f}×" if index_ms else "∞")
    c4.metric("Same answer?", "yes ✓" if a == b else "NO ✗")
    plan = index.plan(q)
    if plan:
        st.caption("Intersection order (smallest first): " + " → ".join(f"{a} ({n:,})" for a, n in plan))
    md, png = Path("results/benchmark.md"), Path("results/benchmark.png")
    if png.exists():
        st.image(str(png))
    if md.exists():
        st.markdown(md.read_text())
    else:
        st.info("Run `python -m scenario_explorer.cli bench` to generate the full benchmark.")

# ------------------------------------------------------------------ data quality
with tab_data:
    st.subheader("What the loaders kept and dropped")
    st.write(f"Duplicate crash keys dropped: **{duplicates:,}**")
    for report in reports:
        st.code(report.summary(), language=None)
    unknown = pd.DataFrame([{"attribute": LABELS.get(a, a), "source": src,
                             "unknown share": len(index.postings[a].get(UNKNOWN, frozenset()) & index.postings["source"][src])
                             / len(index.postings["source"][src])}
                            for src in sources for a in list(SCENARIO_ATTRIBUTES) + ["severity", "region"]])
    st.dataframe(unknown.style.format({"unknown share": "{:.1%}"}), hide_index=True)
