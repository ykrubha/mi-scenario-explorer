"""Command-line interface.

    python -m scenario_explorer.cli query   "weather=rain|snow lighting=dark_unlighted area=rural"
    python -m scenario_explorer.cli compare "weather=rain lighting=dark_unlighted" "weather=clear lighting=daylight"
    python -m scenario_explorer.cli record  1234
    python -m scenario_explorer.cli rank    --metric ksi_rate --min-support 200
    python -m scenario_explorer.cli stats   --by weather --within "area=rural"
    python -m scenario_explorer.cli check   --queries 2000
    python -m scenario_explorer.cli bench   --queries 200 --out results/

With no --fars/--crss/--mtcf flags, data is read from data/raw/fars/, data/raw/crss/
and (optionally) data/raw/mtcf/*.csv.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

from . import analysis, benchmark
from .engines import FullScanEngine, InvertedIndexEngine, make_engine
from .loaders import load_sources, load_sources_cached
from .query import Query
from .schema import ATTRIBUTES, CLOSED_VOCAB

DEFAULT_FARS = Path("data/raw/fars")
DEFAULT_CRSS = Path("data/raw/crss")
DEFAULT_MTCF = Path("data/raw/mtcf")


def _has_accident_files(root: Path) -> bool:
    return root.exists() and any(p.name.lower() == "accident.csv" for p in root.rglob("*"))


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def load(args):
    if args.fars or args.crss or args.mtcf:
        # Explicit sources: use exactly these, never mix in the default folders.
        fars, crss, mtcf = args.fars or [], args.crss or [], args.mtcf or []
    else:
        fars = [DEFAULT_FARS] if _has_accident_files(DEFAULT_FARS) else []
        crss = [DEFAULT_CRSS] if _has_accident_files(DEFAULT_CRSS) else []
        mtcf = sorted(DEFAULT_MTCF.glob("*.csv")) if DEFAULT_MTCF.exists() else []
    if args.only:
        fars, crss, mtcf = [x if args.only == name else [] for name, x in
                            (("fars", fars), ("crss", crss), ("mtcf", mtcf))]
    start = time.perf_counter()
    loader = load_sources if args.no_cache else load_sources_cached
    dataset, reports, duplicates = loader(fars, mtcf, state="26" if args.michigan_only else None,
                                          mtcf_columns=args.mtcf_columns, crss=crss)
    if not args.quiet:
        for report in reports:
            print(report.summary(), file=sys.stderr)
        print(f"loaded {len(dataset):,} crashes ({', '.join(dataset.years())}) in "
              f"{time.perf_counter() - start:.1f}s; duplicates dropped: {duplicates}", file=sys.stderr)
    return dataset


def _warn(engine, query: Query) -> None:
    message = analysis.overlap_warning(engine, query)
    if message:
        print(f"   note: {message}")


def print_summary(title: str, s: analysis.ScenarioSummary) -> None:
    print(f"\n== {title}: {s.query.describe()}")
    print(f"   crashes: {s.count:,} records ({_pct(s.share_of_dataset)} of dataset)"
          + (f", ~{s.estimated_crashes:,.0f} crashes after survey weighting"
             if abs(s.estimated_crashes - s.count) > 0.5 else ""))

    if s.count:
        sev = ", ".join(f"{k}={v:,}" for k, v in sorted(s.severity_counts.items(), key=lambda kv: -kv[1]))
        print(f"   severity: {sev}")
        low, high = s.ksi_interval
        print(f"   killed-or-seriously-injured rate: {_pct(s.ksi_rate)}  (95% CI {_pct(low)}-{_pct(high)})")
        if s.deaths_per_crash is not None:
            print(f"   deaths per fatal crash: {s.deaths_per_crash:.2f}")
        print(f"   example record ids: {', '.join(map(str, s.example_ids))}")


def cmd_query(args):
    dataset = load(args)
    engine = make_engine(args.engine, dataset)
    q = Query.parse(args.scenario)
    s = analysis.summarize(engine, q, examples=args.show)
    print_summary("Scenario", s)
    _warn(engine, q)
    print(f"   engine={engine.name} query time={1000 * engine.last_stats.seconds:.3f} ms")
    for rid in s.example_ids:
        r = dataset[rid]
        print(f"   #{rid:<7} {r.year} {r.source:<4} {r.weather:<12} {r.lighting:<16} {r.area:<7} "
              f"{r.road_class:<18} {r.time_of_day:<14} {r.severity}")


def cmd_compare(args):
    dataset = load(args)
    engine = InvertedIndexEngine(dataset)
    a, b = analysis.compare(engine, Query.parse(args.a), Query.parse(args.b))
    print_summary("A", a)
    print_summary("B", b)
    _warn(engine, a.query)
    if a.ksi_rate is not None and b.ksi_rate:
        print(f"\n   A's KSI rate is {a.ksi_rate / b.ksi_rate:.2f}x B's.")
    for attribute in args.by:
        print(f"\n   {attribute} mix:   A / B")
        da = analysis.distribution(engine, attribute, a.query)
        db = analysis.distribution(engine, attribute, b.query)
        for value in sorted(set(da) | set(db), key=lambda v: -(da.get(v, 0) + db.get(v, 0))):
            print(f"     {value:<22} {_pct(da.get(value, 0) / a.count if a.count else None):>7} / "
                  f"{_pct(db.get(value, 0) / b.count if b.count else None):>7}")


def cmd_record(args):
    dataset = load(args)
    record = dataset[args.id]
    for key, value in record.as_dict().items():
        if key == "raw":
            print("raw source fields:")
            for k, v in value.items():
                print(f"    {k:<24} {v}")
        else:
            print(f"{key:<14} {value}")


def cmd_rank(args):
    dataset = load(args)
    index = InvertedIndexEngine(dataset)
    within = Query.parse(args.within) if args.within else None
    if within is None and len(dataset.sources()) > 1:
        severity_source = "crss" if "crss" in dataset.sources() else "mtcf"
        within = Query.of(source="fars" if args.metric == "deaths_per_crash" else severity_source)
        print(f"note: both sources loaded; ranking within {within.describe()} to avoid double-counting",
              file=sys.stderr)
    start = time.perf_counter()
    ranked = analysis.rank_scenarios(index, args.metric, args.min_support, args.depth, within, top=args.top)
    took = time.perf_counter() - start
    if not ranked:
        print("no scenario meets the minimum support; lower --min-support")
        return
    base = ranked[0].baseline
    fmt = (lambda v: f"{v:.2f}") if args.metric == "deaths_per_crash" else (
        (lambda v: f"{v:,.0f}") if args.metric == "count" else _pct)
    print(f"\nTop scenarios by {args.metric} (baseline {fmt(base)}; min support {args.min_support}) "
          f"computed in {took:.2f}s")
    for i, r in enumerate(ranked, 1):
        ci = f"  CI {_pct(r.low)}-{_pct(r.high)}" if r.low is not None else ""
        lift = f"  lift {r.lift:.2f}x" if r.lift else ""
        print(f"{i:>3}. {fmt(r.value):>8}  n={r.support:<7,} {r.query.describe()}{lift}{ci}")


def cmd_stats(args):
    dataset = load(args)
    engine = InvertedIndexEngine(dataset)
    within = Query.parse(args.within) if args.within else Query()
    total = engine.count(within)
    print(f"\n{total:,} crashes in {within.describe()}")
    for attribute in args.by:
        print(f"\n{attribute}:")
        for value, n in analysis.distribution(engine, attribute, within).items():
            print(f"   {value:<24} {n:>9,}  {_pct(n / total if total else None):>6}")


def cmd_check(args):
    dataset = load(args)
    scan, index = FullScanEngine(dataset), InvertedIndexEngine(dataset)
    index.check_invariants()
    rng = random.Random(args.seed)
    for i in range(args.queries):
        q = benchmark.random_query(rng, dataset)
        if scan.query(q) != index.query(q):
            print(f"MISMATCH on query {i}: {q.describe()}")
            sys.exit(1)
    print(f"OK: {args.queries} random queries, identical results from both engines on {len(dataset):,} records")


def cmd_bench(args):
    dataset = load(args)
    print(f"benchmarking {args.queries} queries x {args.repeats} repeats per size")
    timings, summaries = benchmark.run_benchmark(dataset, n_queries=args.queries, repeats=args.repeats,
                                                 seed=args.seed)
    note = f"Data: {len(dataset):,} crashes, years {', '.join(dataset.years())}."
    paths = benchmark.write_outputs(timings, summaries, args.out, note)
    within = Query.of(source="mtcf") if "mtcf" in dataset.sources() else None
    metric = "ksi_rate" if within else "deaths_per_crash"
    index = InvertedIndexEngine(dataset)
    t0 = time.perf_counter()
    fast = analysis.rank_scenarios(index, metric, 100, 2, within, top=None)
    t1 = time.perf_counter()
    slow = analysis.rank_scenarios_bruteforce(dataset, metric, 100, 2, within, top=None)
    t2 = time.perf_counter()
    same = [(r.query, r.support) for r in fast] == [(r.query, r.support) for r in slow]
    with paths["markdown"].open("a") as f:
        f.write(f"\n## Exhaustive ranking ({metric}, 1-2 conditions, min support 100, {len(dataset):,} records)\n\n"
                f"| Method | Seconds | Scenarios | Same result |\n|---|---:|---:|---|\n"
                f"| Index (posting intersections) | {t1 - t0:.2f} | {len(fast)} | {'yes' if same else 'NO'} |\n"
                f"| One-pass group-by | {t2 - t1:.2f} | {len(slow)} | |\n")
    print("\n" + paths["markdown"].read_text())
    print(f"wrote {', '.join(str(p) for p in paths.values())}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scenario_explorer", description="Explore Michigan crashes by driving scenario.")
    p.add_argument("--fars", action="append", type=Path, help="FARS accident.csv or a folder of them (repeatable)")
    p.add_argument("--crss", action="append", type=Path, help="CRSS accident.csv or a folder of them (repeatable)")
    p.add_argument("--mtcf", action="append", type=Path, help="Michigan Traffic Crash Facts CSV export (repeatable)")
    p.add_argument("--mtcf-columns", type=Path, help="JSON mapping attribute -> MTCF column header")
    p.add_argument("--michigan-only", action="store_true",
                   help="drop non-Michigan FARS crashes at load time (by default every state is kept; filter with state=26)")
    p.add_argument("--only", choices=["fars", "crss", "mtcf"], help="load just one of the sources")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="re-parse the CSVs instead of using data/cache")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("query", help="find crashes matching a scenario")
    s.add_argument("scenario", help='e.g. "weather=rain|snow lighting=dark_unlighted area=rural"')
    s.add_argument("--engine", choices=["index", "scan"], default="index")
    s.add_argument("--show", type=int, default=10)
    s.set_defaults(func=cmd_query)

    s = sub.add_parser("compare", help="compare two scenarios side by side")
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("--by", nargs="*", default=["time_of_day", "road_class"], choices=ATTRIBUTES)
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("record", help="show every field of one crash")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_record)

    s = sub.add_parser("rank", help="rank scenarios by severity outcome")
    s.add_argument("--metric", choices=analysis.METRICS, default="ksi_rate")
    s.add_argument("--min-support", type=int, default=200)
    s.add_argument("--depth", type=int, choices=[1, 2, 3], default=2)
    s.add_argument("--within", help='restrict the population, e.g. "source=mtcf"')
    s.add_argument("--top", type=int, default=20)
    s.set_defaults(func=cmd_rank)

    s = sub.add_parser("stats", help="value counts for attributes")
    s.add_argument("--by", nargs="+", default=["weather", "lighting"], choices=ATTRIBUTES)
    s.add_argument("--within")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("check", help="verify both engines agree on random queries")
    s.add_argument("--queries", type=int, default=1000)
    s.add_argument("--seed", type=int, default=507)
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("bench", help="benchmark scan vs index across dataset sizes")
    s.add_argument("--queries", type=int, default=200)
    s.add_argument("--repeats", type=int, default=3)
    s.add_argument("--seed", type=int, default=507)
    s.add_argument("--out", type=Path, default=Path("results"))
    s.set_defaults(func=cmd_bench)

    p.epilog = "values: " + "; ".join(f"{a}: {', '.join(v)}" for a, v in CLOSED_VOCAB.items())
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (ValueError, KeyError, FileNotFoundError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
