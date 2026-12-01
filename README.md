# Michigan Driving Scenario Explorer

Explore real Michigan crash records by **driving scenario**, meaning a combination of weather, lighting, road type, rural or urban area, time of day and weekday or weekend. You can compare two scenarios side by side, drill down interactively, and rank every scenario by how severe its crashes are.

Under the hood are two query engines with identical answers: a full scan, and an **inverted index** (attribute value → set of record IDs, intersected smallest set first). The comparison between them is the point of the project. See [SPEC.md](SPEC.md).

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pytest                                  # 183 tests, ~3 s, no data needed

python scripts/download_fars.py                   # FARS 2015-2023 -> data/raw/fars/
# + export Michigan Traffic Crash Facts CSVs into data/raw/mtcf/  (see data/README.md)

python -m scenario_explorer.cli check --queries 5000   # falsification check on real data
python -m scenario_explorer.cli bench                  # writes results/benchmark.{md,png,csv}
python scripts/find_insights.py                        # writes results/insights.md
streamlit run app.py
```

(`make install data test check bench bench-national insights app` do the same.)

## CLI examples

```bash
python -m scenario_explorer.cli query   "weather=rain|snow lighting=dark_unlighted area=rural source=mtcf"
python -m scenario_explorer.cli compare "weather=snow source=mtcf" "weather=clear source=mtcf" --by severity time_of_day
python -m scenario_explorer.cli rank    --metric ksi_rate --min-support 500
python -m scenario_explorer.cli rank    --metric deaths_per_crash --within source=fars
python -m scenario_explorer.cli record  12345
python -m scenario_explorer.cli stats   --by weather lighting --within "area=rural"
```

Parsed data is cached in `data/cache/`. The cache is invalidated automatically when any input file changes; pass `--no-cache` to force a re-parse.

## Layout

```
scenario_explorer/
  schema.py      canonical vocabulary (unknown is a value, not a wildcard)
  records.py     CrashRecord (immutable, validated) and Dataset (dense IDs)
  query.py       Query: AND across attributes, OR within one
  normalize.py   FARS code tables and MTCF text rules
  loaders.py     FarsLoader, MtcfLoader, LoadReport, cache
  engines.py     FullScanEngine, InvertedIndexEngine (+ QueryStats cost counters)
  analysis.py    summarize, compare, facet_counts, rank_scenarios (+ brute-force references)
  benchmark.py   scaling benchmark, writes results/
  verify.py      equivalence checker used by tests and `check`
  cli.py         command-line interface
app.py           Streamlit app
scripts/         download_fars.py, find_insights.py
tests/           pytest suite, incl. test_mutants.py (broken engines that must be caught)
```
