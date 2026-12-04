# Driving Scenario Explorer (Michigan + US)

Explore real US crash records by **driving scenario**, meaning a combination of weather, lighting, road type, rural or urban area, time of day, weekday or weekend, and region or state. You can compare two scenarios side by side, drill down interactively, rank every scenario by how severe its crashes are, and compare Michigan's fatal crashes with the national picture.

The data comes from two public NHTSA sources:
- **FARS:** every fatal crash in the US.
- **CRSS:** a weighted national sample of police-reported crashes of every severity.

Under the hood are two query engines with identical answers: a full scan, and an **inverted index** (attribute value → set of record IDs, intersected smallest set first). The comparison between them is the point of the project. See [SPEC.md](SPEC.md) for the contract and evidence, and [REPORT.md](REPORT.md) for the results and findings.

## Quick start

Needs **Python 3.10 or newer** and about 1.5 GB of free memory for the full dataset. Run every command from the repository's top folder.

**1. Install**

```bash
git clone https://github.com/ykrubha/mi-scenario-explorer.git
cd mi-scenario-explorer
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

**2. Run the tests** (no data needed, about 5 seconds)

```bash
python -m pytest
```

**3. Get the data** (FARS 2015–2023 + CRSS 2016–2023 from NHTSA, about 5–15 minutes, ~400 MB)

```bash
python scripts/download_data.py
python -m scenario_explorer.cli stats --by source      # should report 739,498 crashes
```

The first load parses every CSV (about 30 s) and caches the result in `data/cache/`; later commands start in a few seconds.

**4. Start the interface**

```bash
streamlit run app.py                                   # the app, at http://localhost:8501
python -m scenario_explorer.cli --help                 # or the command line
```

**5. Reproduce the evidence in SPEC.md and REPORT.md** (optional)

```bash
python -m scenario_explorer.cli check --queries 1000   # falsification check, ~3 min
python -m scenario_explorer.cli bench                  # benchmark, ~20 min -> results/benchmark.{md,png,csv}
python scripts/find_insights.py                        # findings -> results/insights.md
```

(`make install test data app check bench insights` run the same steps.)

## CLI examples

```bash
python -m scenario_explorer.cli query   "weather=rain|snow lighting=dark_unlighted area=rural source=crss"
python -m scenario_explorer.cli compare "weather=snow source=crss" "weather=clear source=crss" --by severity time_of_day
python -m scenario_explorer.cli query   "source=fars state=26 lighting=dark_unlighted"     # Michigan fatal crashes
python -m scenario_explorer.cli rank    --metric ksi_rate --min-support 500                # within CRSS
python -m scenario_explorer.cli rank    --metric deaths_per_crash --within "source=fars state=26"
python -m scenario_explorer.cli record  12345
```

Parsed data is cached in `data/cache/`. The cache is invalidated automatically when any input file changes; pass `--no-cache` to force a re-parse.

## Layout

```
scenario_explorer/
  schema.py      canonical vocabulary (unknown is a value, not a wildcard), state -> region
  records.py     CrashRecord (immutable, validated, carries a survey weight) and Dataset (dense IDs)
  query.py       Query: AND across attributes, OR within one
  normalize.py   FARS and CRSS code tables, MTCF text rules
  loaders.py     FarsLoader, CrssLoader, MtcfLoader, LoadReport, cache
  engines.py     FullScanEngine, InvertedIndexEngine (+ QueryStats cost counters)
  analysis.py    summarize, compare, facet_counts, rank_scenarios (+ brute-force references), weighting
  benchmark.py   scaling benchmark, writes results/
  verify.py      equivalence checker used by tests and `check`
  cli.py         command-line interface
app.py           Streamlit app
scripts/         download_data.py, find_insights.py
tests/           pytest suite, incl. test_mutants.py (broken engines that must be caught)
```
