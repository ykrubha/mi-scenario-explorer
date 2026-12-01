"""Benchmark: full scan vs inverted index as the dataset grows.

For each dataset size (cumulative years, oldest first, or fractions of the data
when there are fewer than two years) the benchmark

1. builds the index and records build time and memory (tracemalloc peak),
2. runs the same seeded query workload on both engines, timing each query
   (median of ``repeats`` runs),
3. asserts both engines return identical ID sets for every query,
4. groups queries by selectivity: the size of the smallest candidate set as a
   share of the dataset (rare < 1%, medium 1-10%, common >= 10%).

Outputs go to ``out_dir``: ``benchmark_queries.csv`` (one row per query and
size), ``benchmark_summary.csv``, ``benchmark.md`` (tables to paste in
SPEC.md), and ``benchmark.png``.
"""

from __future__ import annotations

import csv
import random
import statistics
import time
import tracemalloc
from dataclasses import dataclass, asdict
from pathlib import Path

from .analysis import facet_counts, facet_counts_scan
from .engines import FullScanEngine, InvertedIndexEngine
from .query import Query
from .records import Dataset
from .schema import CLOSED_VOCAB, SCENARIO_ATTRIBUTES

WORKLOAD_ATTRIBUTES = SCENARIO_ATTRIBUTES + ("severity",)
FACET_BUDGET_MS = 100.0


def random_query(rng: random.Random, dataset: Dataset, max_conditions: int = 3,
                 multi_value_p: float = 0.15, random_value_p: float = 0.2) -> Query:
    """A random scenario query.

    Values are mostly copied from a random real record (so most queries match
    something), sometimes drawn uniformly from the vocabulary (so some match
    nothing), and sometimes a condition lists two values (an OR).
    """
    k = rng.randint(1, max_conditions)
    attributes = rng.sample(WORKLOAD_ATTRIBUTES, k)
    anchor = dataset[rng.randrange(len(dataset))]
    conditions = {}
    for attribute in attributes:
        vocab = CLOSED_VOCAB[attribute]
        value = rng.choice(vocab) if rng.random() < random_value_p else anchor.value(attribute)
        values = {value}
        if rng.random() < multi_value_p:
            values.add(rng.choice(vocab))
        conditions[attribute] = values
    return Query.of(conditions)


def make_workload(dataset: Dataset, n_queries: int, seed: int = 507) -> list[Query]:
    rng = random.Random(seed)
    return [random_query(rng, dataset) for _ in range(n_queries)]


def selectivity_class(smallest: int, n: int) -> str:
    share = smallest / n if n else 0
    if share < 0.01:
        return "rare (<1%)"
    if share < 0.10:
        return "medium (1-10%)"
    return "common (>=10%)"


def order_by_year(dataset: Dataset) -> Dataset:
    """Same records, renumbered so that each year's crashes (from every source) are
    contiguous. Prefixes of the result are then "the first k years" of all data."""
    from dataclasses import replace
    ordered = sorted(dataset, key=lambda r: (r.year, r.source, r.record_id))
    return Dataset(replace(r, record_id=i) for i, r in enumerate(ordered))


def default_sizes(dataset: Dataset) -> list[tuple[str, int]]:
    """(label, n) pairs: cumulative years if >= 2 years, else fractions."""
    years = []
    for record in dataset:
        if not years or years[-1][0] != record.year:
            years.append([record.year, 0])
        years[-1][1] = record.record_id + 1
    ordered = all(years[i][0] < years[i + 1][0] for i in range(len(years) - 1))
    if len(years) >= 2 and ordered:
        first = years[0][0]
        return [(f"{first}-{year}" if year != first else year, end) for year, end in years]
    n = len(dataset)
    return [(f"{int(f * 100)}%", max(1, int(n * f))) for f in (0.1, 0.25, 0.5, 1.0)]


@dataclass
class QueryTiming:
    size_label: str
    n: int
    query: str
    conditions: int
    smallest_candidate: int
    selectivity: str
    result_size: int
    scan_ms: float
    index_ms: float


@dataclass
class SizeSummary:
    size_label: str
    n: int
    queries: int
    build_s: float
    index_mb: float
    scan_ms_median: float
    index_ms_median: float
    speedup_median: float
    break_even_queries: float | None
    facet_scan_ms_median: float = 0.0
    facet_index_ms_median: float = 0.0
    facet_index_ms_p95: float = 0.0


def _time(fn, repeats: int) -> tuple[float, object]:
    times = []
    result = None
    for _ in range(repeats):
        start = time.perf_counter()
        result = fn()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times), result


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]


def measure_index_memory(dataset: Dataset) -> float:
    """Peak MB allocated while building the index (tracemalloc)."""
    tracemalloc.start()
    try:
        index = InvertedIndexEngine(dataset)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    del index
    return peak / 1e6


def run_benchmark(dataset: Dataset, sizes: list[tuple[str, int]] | None = None,
                  n_queries: int = 200, repeats: int = 3, seed: int = 507,
                  facet_queries: int = 30, progress=print) -> tuple[list[QueryTiming], list[SizeSummary]]:
    if sizes is None:
        dataset = order_by_year(dataset)
        sizes = default_sizes(dataset)
    workload = make_workload(dataset, n_queries, seed)
    timings: list[QueryTiming] = []
    summaries: list[SizeSummary] = []
    for label, n in sizes:
        subset = dataset.prefix(n)
        build_start = time.perf_counter()
        index = InvertedIndexEngine(subset)
        build_s = time.perf_counter() - build_start
        memory_mb = measure_index_memory(subset)
        scan = FullScanEngine(subset)
        rows = []
        for q in workload:
            scan_ms, scan_ids = _time(lambda: scan.query(q), repeats)
            index_ms, index_ids = _time(lambda: index.query(q), repeats)
            if scan_ids != index_ids:
                raise AssertionError(f"engines disagree on {q.describe()} at n={n}")
            smallest = min(size for _, size in index.plan(q))
            rows.append(QueryTiming(label, n, q.describe(), len(q), smallest,
                                    selectivity_class(smallest, n), len(index_ids), scan_ms, index_ms))
        facet_scan, facet_index = [], []
        for q in workload[:facet_queries]:
            fs_ms, fs = _time(lambda: facet_counts_scan(subset, q), 1)
            fi_ms, fi = _time(lambda: facet_counts(index, q), repeats)
            if fs != fi:
                raise AssertionError(f"facet counts disagree on {q.describe()} at n={n}")
            facet_scan.append(fs_ms)
            facet_index.append(fi_ms)
        scan_med = statistics.median(r.scan_ms for r in rows)
        index_med = statistics.median(r.index_ms for r in rows)
        saved_ms = statistics.mean(r.scan_ms - r.index_ms for r in rows)
        summaries.append(SizeSummary(
            label, n, len(rows), build_s, memory_mb, scan_med, index_med,
            scan_med / index_med if index_med else float("inf"),
            (build_s * 1000) / saved_ms if saved_ms > 0 else None,
            statistics.median(facet_scan) if facet_scan else 0.0,
            statistics.median(facet_index) if facet_index else 0.0,
            _p95(facet_index),
        ))
        timings.extend(rows)
        progress(f"  {label:>12}  n={n:>8,}  scan={scan_med:8.3f} ms  index={index_med:7.3f} ms  "
                 f"speedup={summaries[-1].speedup_median:6.1f}x  build={build_s:.2f}s  index={memory_mb:.1f} MB  "
                 f"facets scan/index={summaries[-1].facet_scan_ms_median:.0f}/{summaries[-1].facet_index_ms_median:.1f} ms")
    return timings, summaries


def by_selectivity(timings: list[QueryTiming], n: int) -> list[dict]:
    rows = [t for t in timings if t.n == n]
    out = []
    for cls in ("rare (<1%)", "medium (1-10%)", "common (>=10%)"):
        group = [t for t in rows if t.selectivity == cls]
        if not group:
            continue
        scan = statistics.median(t.scan_ms for t in group)
        index = statistics.median(t.index_ms for t in group)
        out.append({"selectivity": cls, "queries": len(group), "scan_ms_median": scan,
                    "index_ms_median": index, "speedup_median": scan / index if index else float("inf")})
    return out


def write_outputs(timings: list[QueryTiming], summaries: list[SizeSummary], out_dir: str | Path,
                  data_note: str = "") -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {"queries": out / "benchmark_queries.csv", "summary": out / "benchmark_summary.csv",
             "markdown": out / "benchmark.md", "chart": out / "benchmark.png"}
    with paths["queries"].open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(timings[0])))
        w.writeheader()
        w.writerows(asdict(t) for t in timings)
    with paths["summary"].open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(summaries[0])))
        w.writeheader()
        w.writerows(asdict(s) for s in summaries)

    largest = summaries[-1].n
    lines = ["# Benchmark results", ""]
    if data_note:
        lines += [data_note, ""]
    lines += ["| Data | Records | Index build (s) | Index memory (MB) | Scan median (ms) | Index median (ms) | Speedup | Queries to repay build |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in summaries:
        be = f"{s.break_even_queries:.0f}" if s.break_even_queries else "never"
        lines.append(f"| {s.size_label} | {s.n:,} | {s.build_s:.2f} | {s.index_mb:.1f} | {s.scan_ms_median:.3f} | "
                     f"{s.index_ms_median:.3f} | {s.speedup_median:.1f}x | {be} |")
    lines += ["", "## Drill-down facet counts (one count per value of every scenario attribute)", "",
              f"Latency budget for interactive use: {FACET_BUDGET_MS:.0f} ms.", "",
              "| Data | Records | Scan median (ms) | Index median (ms) | Index p95 (ms) | Scan within budget? | Index within budget (median)? |",
              "|---|---:|---:|---:|---:|---|---|"]
    for s in summaries:
        lines.append(f"| {s.size_label} | {s.n:,} | {s.facet_scan_ms_median:.1f} | {s.facet_index_ms_median:.1f} | "
                     f"{s.facet_index_ms_p95:.1f} | {'yes' if s.facet_scan_ms_median <= FACET_BUDGET_MS else 'no'} | "
                     f"{'yes' if s.facet_index_ms_median <= FACET_BUDGET_MS else 'no'} |")
    lines += ["", f"## By selectivity at the largest size ({largest:,} records)", "",
              "| Smallest candidate set | Queries | Scan median (ms) | Index median (ms) | Speedup |",
              "|---|---:|---:|---:|---:|"]
    for row in by_selectivity(timings, largest):
        lines.append(f"| {row['selectivity']} | {row['queries']} | {row['scan_ms_median']:.3f} | "
                     f"{row['index_ms_median']:.3f} | {row['speedup_median']:.1f}x |")
    lines += ["", f"All {len(timings)} timed queries returned identical results from both engines."]
    paths["markdown"].write_text("\n".join(lines) + "\n")
    _chart(timings, summaries, paths["chart"])
    return paths


def _chart(timings: list[QueryTiming], summaries: list[SizeSummary], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    scan_color, index_color = "#f47230", "#257de0"   # validated categorical slots 2 and 1
    thousands = FuncFormatter(lambda v, _: f"{v / 1e6:.1f}M" if v >= 1e6 else f"{v / 1e3:.0f}k")
    fig, (left, middle, right) = plt.subplots(1, 3, figsize=(15, 4.4))
    ns = [s.n for s in summaries]

    left.plot(ns, [s.scan_ms_median for s in summaries], "o-", lw=2, ms=6, color=scan_color, label="Full scan")
    left.plot(ns, [s.index_ms_median for s in summaries], "o-", lw=2, ms=6, color=index_color, label="Inverted index")
    left.set_yscale("log")
    left.set_ylabel("Median query time (ms, log scale)")
    left.set_title("Scenario query time as the data grows")

    middle.plot(ns, [s.facet_scan_ms_median for s in summaries], "o-", lw=2, ms=6, color=scan_color, label="Full scan")
    middle.plot(ns, [s.facet_index_ms_median for s in summaries], "o-", lw=2, ms=6, color=index_color, label="Inverted index")
    middle.axhline(FACET_BUDGET_MS, color="#6b6b6b", lw=1, ls="--")
    middle.text(ns[-1], FACET_BUDGET_MS * 1.12, f"{FACET_BUDGET_MS:.0f} ms interactive budget",
                color="#6b6b6b", fontsize=9, ha="right")
    middle.set_yscale("log")
    facet_values = [v for s in summaries for v in (s.facet_scan_ms_median, s.facet_index_ms_median) if v > 0]
    middle.set_ylim(min(facet_values + [FACET_BUDGET_MS]) / 2, max(facet_values + [FACET_BUDGET_MS]) * 3)
    middle.set_ylabel("Median time for all facet counts (ms, log)")
    middle.set_title("Drill-down facet counts")
    for ax in (left, middle):
        ax.set_xlabel("Records in dataset")
        ax.xaxis.set_major_formatter(thousands)
        ax.legend(frameon=False, loc="lower right")
        ax.grid(alpha=0.25)

    largest = summaries[-1].n
    groups = by_selectivity(timings, largest)
    x = list(range(len(groups)))
    width = 0.36
    right.bar([i - width / 2 - 0.01 for i in x], [g["scan_ms_median"] for g in groups], width,
              color=scan_color, label="Full scan", edgecolor="white", linewidth=2)
    right.bar([i + width / 2 + 0.01 for i in x], [g["index_ms_median"] for g in groups], width,
              color=index_color, label="Inverted index", edgecolor="white", linewidth=2)
    for i, g in enumerate(groups):
        right.text(i + width / 2, g["index_ms_median"] * 1.1, f"{g['speedup_median']:.0f}x faster",
                   ha="center", va="bottom", fontsize=9)
    right.set_yscale("log")
    right.set_xticks(x, [g["selectivity"] for g in groups])
    right.set_xlabel("Size of the rarest condition's match set")
    right.set_ylabel("Median query time (ms, log)")
    right.set_title(f"Where the index helps ({largest:,} records)")
    right.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 1.0))
    right.set_ylim(top=max(g["scan_ms_median"] for g in groups) * 8)
    right.grid(alpha=0.25, axis="y")
    for ax in (left, middle, right):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
