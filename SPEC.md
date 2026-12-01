# SPEC: Driving Scenario Explorer (Michigan + US)

> Every number in this file comes from running the code on the real data
> (`stats`, `check`, `bench`, `scripts/find_insights.py`) on 2026-12-01, on a MacBook Pro.
> Raw outputs are in `results/`.

## 1. What the system claims to do

**Purpose.** It lets a user describe a driving scenario as a combination of
conditions, such as *rain or snow, after dark on an unlighted road, in a rural
area*. The system returns every crash record that matches, together with how
severe those crashes were. Two scenarios can be compared side by side, every
scenario can be ranked by severity, and Michigan's fatal crashes (`state=26`) can
be compared with the US. This is the same question an
autonomous-driving team asks about its operating domain: which conditions produce
the worst outcomes when something does go wrong?

**Inputs.**
- FARS `accident.csv` files (one per year): every fatal crash in the US.
- CRSS `accident.csv` files (one per year): a weighted national sample of police-reported crashes of every severity.
- Optionally, a Michigan Traffic Crash Facts (MTCF) list export (section 2.4).
- A scenario query of the form `attribute=value[|value…] …`.

**Query semantics.** Values joined with `|` inside one attribute are OR'ed.
Different attributes are AND'ed. The empty query matches everything.

**Outputs, through five interaction modes (CLI and Streamlit):**

| Mode | CLI | App tab | Uses the index? |
|---|---|---|---|
| Scenario search: count, share, severity mix, KSI rate with 95% CI, example records | `query` | Explore | yes, intersection |
| Drill-down facet counts: how many matches each possible next filter would leave | (app) | Explore | yes, one intersection per value |
| Side-by-side comparison of two scenarios | `compare` | Compare scenarios | yes |
| Ranking of every 1- and 2-condition scenario by KSI rate, deaths per crash or count | `rank` | Riskiest scenarios | yes, posting-list intersections |
| Detail view of one crash, with canonical fields and original source values | `record` | Record lookup | O(1) ID lookup |
| Value counts | `stats` | Data quality | yes |

**Guarantees.**
1. **G1: Exact answers.** The index returns exactly the set of IDs that the full scan returns, for every valid query.
2. **G2: Exact facet counts.** Facet counts and rankings equal their brute-force reference implementations.
3. **G3: Index invariants.** The index's postings partition the record IDs for every attribute, and no query can mutate them.
4. **G4: Bounded work.** The work the index does on a query is bounded by the sizes of its candidate sets, not by *n* (section 3.2).
5. **G5: Canonical records only.** Every record carries canonical values only. Raw codes the loader cannot decode become `unknown` and are counted in the load report. They are never silently guessed.

**Non-guarantees (what the system does NOT claim).**
- **No exposure, so no crash risk.** The KSI rate is the share of reported crashes in a scenario that killed or seriously injured someone. It describes **severity given a crash**. It does not say how *likely* a crash is in that scenario: the data contains no miles driven, so "rain is dangerous" cannot be concluded from crash counts alone.
- **Correlation, not cause.** Rankings are associations. Speed, alcohol and seat-belt use are not controlled for.
- **Severity is the police assessment at the scene.** "Suspected serious injury (A)" is coded by the officer, not confirmed medically.
- **The two sources overlap.** Fatal crashes appear in FARS and also, as sampled cases, in CRSS. The system does not link them, so rates must be computed within one source. The app and CLI default to `source=crss` for KSI and `source=fars` for deaths per crash, and warn when a query mixes sources.
- **CRSS is a sample, and the intervals are approximate.** All CRSS rates use the case weights (`WEIGHT`), so they estimate national rates. The 95% intervals use the number of sample records and ignore CRSS's clustered, stratified design, so the true uncertainty is wider than shown. A correct design-based variance would need the PSU and stratum variables and is out of scope.
- **Region, not state, for all-severity data.** CRSS publishes only the census region. Michigan-specific analysis is therefore possible for fatal crashes (FARS `state=26`) but not for all severities; the closest all-severity view is `region=midwest`.
- **Facets have no latency guarantee for very broad scenarios.** Their cost grows with the number of matches (section 3.3).

## 2. Data contract

### 2.1 Canonical schema (`scenario_explorer/schema.py`)

| Attribute | Values | Notes |
|---|---|---|
| weather | clear, cloudy, rain, freezing_rain, sleet_hail, snow, fog, wind, other, unknown | |
| lighting | daylight, dawn_dusk, dark_lighted, dark_unlighted, dark_unknown_lighting, other, unknown | |
| area | urban, rural, unknown | |
| road_class | interstate_freeway, arterial, collector, local, non_interstate, other, unknown | FARS uses functional class; CRSS only has interstate yes/no (`non_interstate`). Compare road types within a source. |
| region | northeast, midwest, south, west, unknown | Census regions; FARS derives it from the state, CRSS publishes it |
| time_of_day | overnight 00–05, morning 06–09, midday 10–15, afternoon_rush 16–18, evening 19–23, unknown | Buckets cover the 24 hours exactly once (tested) |
| day_type | weekday, weekend, unknown | |
| severity | fatal (K), serious (A), minor (B), possible (C), none (O), unknown | KABCO scale; KSI = fatal ∪ serious |
| source | fars, crss, mtcf | |
| year | any 4-digit year | Open vocabulary |
| state | 2-digit FIPS code (26 = Michigan) or unknown | Open vocabulary; FARS only (CRSS and MTCF: unknown / 26) |

Every record also carries a **weight**: the number of crashes it represents. It is 1 for the census sources (FARS, MTCF) and the CRSS case weight for CRSS. Counts in the app are sample records; every rate is weighted.

**Missing values.** `unknown` is an ordinary value, **not a wildcard**. A record
whose weather was not reported matches `weather=unknown` and nothing else. This
choice is deliberate: treating unknown as "could be anything" would inflate every
scenario. A test checks it, and a mutant engine that makes the opposite choice is
caught (`tests/test_mutants.py::UnknownIsWildcard`).

### 2.2 FARS (`FarsLoader`)

- **Where.** NHTSA, `https://static.nhtsa.gov/nhtsa/downloads/FARS/<year>/National/FARS<year>NationalCSV.zip`. `scripts/download_data.py` downloads it and keeps `accident.csv` only. Encoding is latin-1.
- **Years.** 2015–2023 (9 files). CRSS starts in 2016, so the 2015 FARS file has no all-severity counterpart.
- **Fields used.** `ST_CASE`, `STATE`, `YEAR`, `WEATHER` (falls back to `WEATHER1`), `LGT_COND`, `RUR_URB`, `FUNC_SYS`, `HOUR`, `DAY_WEEK`, `FATALS`, `COUNTYNAME`. A few name and location columns are kept for the detail view.
- **Transformations.** The code tables are in `normalize.py` (`FARS_*`):
  - Codes 98 and 99 (and 8 and 9 for one-digit fields) become `unknown`.
  - Codes absent from the table become `unknown` and are counted in `LoadReport.unmapped_codes`.
  - `HOUR` 99 becomes no hour, so `time_of_day=unknown`.
  - `DAY_WEEK` 1 (Sunday) and 7 (Saturday) are `weekend`.
  - Severity is `fatal` by definition.
- **State and region.** Every state is loaded. Each record stores `state` (2-digit FIPS) and the census `region` derived from it, so Michigan is a query (`state=26`) rather than a load-time filter. `--michigan-only` drops other states at load time.
- **Key.** `fars:<YEAR>:<ST_CASE>`. ST_CASE is unique only within a year, which is why the year is part of the key (tested).
- **Assumptions.** One row per crash. The column layout matches the 2015+ Analytical User's Manual. If a required column (`ST_CASE`, `STATE`) is missing, loading fails loudly. A missing optional column makes that attribute `unknown` and is listed in the report.
- **Measured.** 322,163 rows read and kept, with no rows rejected and no unrecognized codes; 8,789 are Michigan (`state=26`). Unknown share: weather 5.2%, lighting 0.6%, area 0.4%, road_class 0.5%, time_of_day 0.7%.
- **Byte-order mark.** Files from 2021 on start with a UTF-8 byte-order mark, which first made the loader fail with "required FARS column STATE is missing". The loader now detects the mark, and a test covers it.

### 2.3 CRSS (`CrssLoader`)

- **Where.** NHTSA, `https://static.nhtsa.gov/nhtsa/downloads/CRSS/<year>/CRSS<year>CSV.zip`, accident file only. Encoding is latin-1. CRSS starts in 2016.
- **Fields used.** `CASENUM`, `YEAR`, `WEATHER`, `LGT_COND`, `URBANICITY`, `INT_HWY`, `HOUR`, `DAY_WEEK`, `MAX_SEV`, `REGION`, `WEIGHT`.
- **Transformations** (`normalize.py`, `CRSS_*`; weather, lighting, hour and day codes are shared with FARS):
  - `MAX_SEV`: 0 → none (O), 1 → possible (C), 2 → minor (B), 3 → serious (A), 4 → fatal (K). Code 5 ("injured, severity unknown"), 6 ("died prior to crash") and 9 become `unknown`. They are not guessed, and they are excluded from the KSI denominator.
  - `URBANICITY` 1/2 → urban/rural. `REGION` 1–4 → northeast/midwest/south/west.
  - `INT_HWY` 1 → interstate_freeway, 0 → non_interstate, 9 → unknown.
  - The reported variables are used, not NHTSA's imputed `*_IM` versions, so missing values stay `unknown`, as in FARS.
- **Weight.** `WEIGHT` is kept on the record. Rows without a positive weight are rejected and counted.
- **Key.** `crss:<YEAR>:<CASENUM>`.
- **Measured.** 417,335 rows read and kept across 2016–2023 (about 52,000 a year), with no rows rejected and no unrecognized codes. Unknown share: weather 4.4%, lighting 0.7%, road_class < 0.1%, time_of_day 0.5%, severity 2.2%. `state` is 100% unknown by design. About 8,700 CRSS records are fatal crashes that FARS also contains, which is why rates are computed within one source.

### 2.4 Michigan Traffic Crash Facts (`MtcfLoader`, optional)

The proposal's main source. The MTCF Data Query Tool shows crashes in pages of 90 and exports only the current page (e.g. "Records 1 to 90 of 10,037" for Washtenaw County 2023). There was no bulk export, so per the proposal's fallback the project uses NHTSA data. The loader is kept and tested on the first rows of a real export:

- **Where.** UMTRI, michigantrafficcrashfacts.org, crash-level CSV export (instructions in `data/README.md`). Encoding is UTF-8, possibly with a byte-order mark.
- **Fields used.** Crash ID, year, weather, lighting, time of day, day of week, rural/urban, highway class, worst injury in crash, and county.
- **Export format.** Data Query Tool → Crashes → List output → export. The file starts with a title line (e.g. "Crashes for the Year 2023 for County (Washtenaw)") and a blank line; the loader skips lines until the header row.
- **Header matching.** Verified headers: `Crash Instance`, `Crash Year`, `Weather Conditions (2016+)`, `Lighting Conditions`, `Time of Day`, `Day of Week`, `Rural/Urban Area (2016+)`, `Highway Class`, `Worst Injury in Crash`, `County`. The loader matches headers against an alias list: an exact match first, then a substring match, with no column used twice. An explicit JSON override (`--mtcf-columns`) takes precedence. If the export uses `Weather Conditions (2004-2015)`, which is blank ("Uncoded & Errors") for 2016+ crashes, the load report prints a warning.
- **Road type is not the same measure in both sources.** MTCF `Highway Class` is a *trunkline* classification, not FHWA functional class:
  - `Interstate Route` → interstate_freeway;
  - `Interstate Business Loop or Spur`, `US Route`, `US Business Route` and `Michigan Route` → arterial (state trunklines);
  - `County Road, City Street, or Unknown` → local (non-trunkline roads, which includes some major county roads and some unknowns).

  So `road_class` is comparable *within* a source, and only approximately *across* sources.
- **Time of day.** `Time of Day` is an hour band such as "4:00 PM - 4:59 PM" or "12:00 Noon - 12:59 PM", parsed to the starting hour.
- **Transformations.** Keyword rules in `normalize.py` (`text_*`). The order of the checks is part of the contract and is tested:
  - "Non-incapacitating" is `minor`, not `serious`.
  - "Dark – unlighted" is `dark_unlighted`, not `dark_lighted`.
  - "Freezing rain" is `freezing_rain`, not `rain`.
  - KABCO letters in parentheses take priority.
  - Blank, "Unknown", "Uncoded…" and "Not reported" become `unknown`.
  - Unrecognised non-empty text becomes `other` and is counted in the report.
- **Rows rejected.** Rows with no valid 4-digit year are rejected and counted.
- **Key.** `mtcf:<year>:<crash id>`. Repeated IDs across export files are dropped (the first one is kept) and counted.

### 2.5 Record and dataset invariants (`records.py`)

- `CrashRecord` is immutable (a frozen dataclass), and its constructor rejects any non-canonical value. This prevents the index from drifting out of sync with the records.
- `Dataset` guarantees `records[i].record_id == i` (dense IDs, so ID lookup is O(1)), and unique `source_key`s. Negative or out-of-range IDs raise `KeyError`. They never wrap around, which is tested.

## 3. DS&A decision: inverted index with smallest-first set intersection

### 3.1 The choice

- **Alternative (baseline): `FullScanEngine`.** Test every record against every condition.
- **Chosen: `InvertedIndexEngine`.** `postings[attribute][value] = frozenset(record IDs)`.

A query works in three steps:
1. Take one candidate set per condition: the posting itself for a single value, or the union of the postings for an OR.
2. Sort the candidate sets by size.
3. Intersect them in that order, stopping early once the running result is empty.

Postings are `frozenset`s, so a query cannot corrupt the index. The broken version
of this, intersecting in place with `&=`, is a classic bug. A test catches it
(`MutatesPostings`).

### 3.2 Complexity (n records, a = 11 indexed attributes, k conditions, Sᵢ = candidate set i, M = result)

| Operation | Full scan | Inverted index |
|---|---|---|
| Build | none | O(n·a) time, O(n·a) IDs of memory |
| Single-value lookup | O(n) | O(1) to get the posting |
| k-condition query | O(n·k) | O(Σ unions + k log k + Σᵢ≥₂ min(\|acc\|, \|Sᵢ\|)) ≤ O(k·\|S_min\|) when every condition has one value |
| Facet counts for a scenario | O(n·a), one pass | O(\|M\| + Σ_values min(\|M\|, \|P_v\|)) ≤ O(V·\|M\|), V ≈ 42 values |
| Rank all 1–2 condition scenarios | O(n·C), one group-by pass with C = 21 attribute combos | O(Σ over ≈ 300 scenarios of min(\|P_a\|, \|P_b\|)) |
| ID lookup | O(1) | O(1) |

The O(k·|S_min|) bound on intersection work is tested directly: the engine
records `elements_examined`, and `test_intersection_work_bounded_by_smallest_set`
asserts `elements_examined ≤ (k−1)·|S_min|` on 300 random queries.

### 3.3 Why it matters, and when it does not

**Where the index wins.** It wins when one condition is selective. The scan's
cost is fixed at *n*, while the index's cost tracks the smallest candidate set.
For a fixed mix of query selectivities, both grow linearly with *n*. The index's
speedup is then roughly a constant, about 1 / (k · selectivity of S_min). So the
honest asymptotic statement is this: **the index is sublinear only for scenarios
whose rarest condition has bounded size.** Real crash data is full of such
conditions (fog, freezing rain, dawn/dusk, sleet). Those are exactly the
scenarios an AV engineer cares about.

**The case the alternative cannot handle: interactive drill-down at full scale.**
- **What drill-down needs.** Every time the user adds a filter, the app recomputes facet counts for about 42 values. An interactive tool needs that to stay under a **100 ms budget**.
- **Why the scan can't meet it.** The scan's facet pass is O(n·a). Its median goes over the budget at **203,326 records** (108.7 ms) and reaches **392.3 ms** at the full 739,498. It grows linearly, so no amount of the same data fits.
- **What the index costs.** Facet cost depends on |M|, the size of the current scenario, not on n. At full size the index's median is **76.8 ms**, within budget and 5.1× faster than the scan.
- **Honest limit.** The index's 95th percentile is 167.4 ms at full size, and it goes over budget from 558,249 records. Those slow cases are broad scenarios (|M| close to n), where an index can't help much. Narrowing the scenario brings them back under budget.

**Where the gap shrinks (stated honestly).**
- **Broad scenarios.** When every condition is common (smallest candidate set ≥ 10% of the data), the index is still faster, but only **12.9×** (60.2 ms vs 4.7 ms). For rare conditions it is **1,432.9×** faster (45.5 ms vs 0.03 ms).
- **Exhaustive ranking.** I expected a single group-by pass, O(n·21), to match or beat about 300 posting intersections. **The measurement says otherwise:** index **5.12 s** vs group-by **18.37 s**, with identical results (268 scenarios, `deaths_per_crash`, all 739,498 records). The group-by's Python loop over 21 attribute combinations per record costs more than C-level set intersections. The group-by version stays as the test oracle.
- **Build cost.** Building the index takes **1.82 s** and **790 MB** at full size. It repays itself after **33 queries** (the "Queries to repay build" column). For a single question, the scan is cheaper.

**Bottleneck.** At full scale, the bottleneck is memory, not query time. Each ID
is stored once per attribute (11×), as a Python int inside a hash set, at roughly
40–50 bytes each. **Next step (not implemented):** a bitmap index, using one
Python `int` per value as an n-bit set. It would cut memory to about V·n/8 bytes
(under 10 MB per million records). Facet counts would become `(m & p).bit_count()`,
which is O(n/64) word operations. Decoding a large result into IDs would get
slower, though.

### 3.4 Evidence

Produced by `make bench`, which writes `results/benchmark.md`, `benchmark.png`
and the two CSV files. Every timed query is also checked for equal results
across engines, and the benchmark aborts on any mismatch.

![Benchmark: query time, facet time and speedup by selectivity](results/benchmark.png)

**Setup.** 200 seeded random queries (1–3 conditions, some with OR), each timed as the median of 3 runs, on cumulative years of FARS + CRSS (739,498 records in total).

| Data | Records | Index build (s) | Index memory (MB) | Scan median (ms) | Index median (ms) | Speedup | Queries to repay build |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2015* | 32,538 | 0.05 | 40.5 | 2.559 | 0.002 | 1215.9× | 19 |
| 2015–2016 | 113,797 | 0.16 | 135.8 | 9.077 | 0.413 | 22.0× | 18 |
| 2015–2017 | 203,326 | 0.32 | 216.6 | 16.328 | 0.730 | 22.4× | 21 |
| 2015–2018 | 285,688 | 0.48 | 306.5 | 23.031 | 1.006 | 22.9× | 22 |
| 2015–2019 | 373,584 | 0.59 | 389.7 | 29.949 | 1.405 | 21.3× | 21 |
| 2015–2020 | 464,264 | 1.07 | 480.2 | 37.567 | 1.589 | 23.6× | 30 |
| 2015–2021 | 558,249 | 1.18 | 575.4 | 46.236 | 2.127 | 21.7× | 28 |
| 2015–2022 | 651,626 | 1.48 | 696.3 | 53.635 | 2.519 | 21.3× | 30 |
| 2015–2023 | 739,498 | 1.82 | 790.0 | 59.424 | 2.788 | 21.3× | 33 |

\*The 2015 row is not comparable: 2015 holds only FARS (CRSS starts in 2016). Many workload queries (e.g. `severity=minor`, `road_class=non_interstate`) therefore have an empty candidate set and stop at once. Read the trend from 2015–2016 onward.

**Reading the table.** Both engines grow linearly in n, and the speedup holds at about 21–24×. This is what section 3.3 predicts for a fixed mix of query selectivities: the index's work tracks |S_min|, which grows with n for the same selectivity. Memory also grows linearly, at about 1.07 KB per record across 11 attributes.

**Facet counts (drill-down), 100 ms budget:**

| Data | Records | Scan median (ms) | Index median (ms) | Index p95 (ms) |
|---|---:|---:|---:|---:|
| 2015–2016 | 113,797 | 62.3 | 10.9 | 20.6 |
| 2015–2017 | 203,326 | **108.7** | 22.6 | 39.6 |
| 2015–2019 | 373,584 | 201.2 | 36.3 | 70.2 |
| 2015–2021 | 558,249 | 289.5 | 58.5 | **121.7** |
| 2015–2023 | 739,498 | 392.3 | 76.8 | 167.4 |

**By selectivity at 739,498 records:**

| Smallest candidate set | Queries | Scan median (ms) | Index median (ms) | Speedup |
|---|---:|---:|---:|---:|
| rare (< 1%) | 20 | 45.523 | 0.032 | 1432.9× |
| medium (1–10%) | 30 | 53.362 | 1.379 | 38.7× |
| common (≥ 10%) | 150 | 60.219 | 4.660 | 12.9× |

All 1,800 timed queries returned identical results from both engines.

## 4. Falsification line

**The spec is broken if, for any valid query on the loaded data, `InvertedIndexEngine.query` returns a different set of record IDs than `FullScanEngine.query`, or `facet_counts` differs from `facet_counts_scan`.** It is checked by `make check`. **Last result: OK, 1,000 random queries, identical results from both engines on 739,498 records.** It is also checked by `tests/test_engines.py` and `tests/test_analysis.py`. The benchmark also checks every query it times.

Secondary, also checkable:
- If `elements_examined > (k−1)·|S_min|` for any query, the complexity claim in section 3.2 is false.
- If any record in the dataset holds a value outside `schema.CLOSED_VOCAB`, the data contract is false.

## 5. How the tests discriminate

- **Equivalence.** Random queries are run against both engines, which must agree exactly. This covers 1,500 queries on a skewed 3,000-record set, 5 datasets of different shapes, every single-value query, and the real-format fixture CSVs.
- **Mutants** (`tests/test_mutants.py`). Seven plausible broken engines must each fail the same equivalence check:
  - OR across attributes instead of AND;
  - unknown treated as a wildcard;
  - in-place intersection that corrupts the postings;
  - only the first value of an OR used;
  - record 0 dropped by a truthiness check;
  - an off-by-one build;
  - conditions after the second ignored.

  If the check ever stops catching one of them, the suite fails.
- **Cost model.** The intersection plan must be sorted smallest-first, work must stay within (k−1)·|S_min|, the engine must exit early on an empty smallest set, and a rare query must examine fewer than n/10 elements.
- **Data contract.** Ordering traps in the normalizers (unlighted vs lighted, non-incapacitating vs incapacitating, freezing rain vs rain), hour-bucket boundaries, the Michigan filter, ST_CASE reuse across years, duplicate handling, missing columns, header aliasing and overrides, and cache invalidation when a file changes.
- **Survey weights.** One serious crash weighted 10 and one no-injury crash weighted 990 must give a KSI rate of 1%, not 50%. Weighted rates must match a by-hand computation, and the index ranking must equal the brute-force ranking on weighted data.
- **CRSS codes.** `MAX_SEV` 5 ("injured, severity unknown") becomes unknown, zero-weight rows are rejected, and `INT_HWY` maps to interstate / non-interstate.
- **Analysis.** The KSI denominator must exclude unknown severity: 1 fatal, 1 none and 2 unknown gives 50%, not 25%. Facet counts must match the scan and sum to the match count. The index ranking must equal the brute-force ranking for every metric, with and without `within`.

## 6. Scope notes

- **Data sources changed from the proposal, following its own risk plan.**
  - *Michigan Traffic Crash Facts* exports only 90 records per page (section 2.4), so a statewide dataset was not obtainable in time. The proposal named NHTSA data as the fallback for exactly this case.
  - *Mcity Mobility Dataset Library*: its driving datasets are mainly sensor recordings (camera, lidar) from Ann Arbor and the Mcity test facility, not tabular records with weather, lighting and road-type fields. Using them would have meant building a labeling pipeline, which is outside this project's DS&A focus.
  - *Result:* two integrated NHTSA sources. FARS (census of fatal crashes, all states, with state-level Michigan analysis) and CRSS (weighted sample of all severities) share one canonical schema.
- **Data-access difficulty handled:** survey weights, two coding schemes mapped to one vocabulary, an overlap between sources, and the MTCF pagination limit (documented and tested on a real export).
- An LLM is not part of the product.
