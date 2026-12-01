# AI_LOG

One entry per session where I used an LLM. "What I kept / changed" is written by
me after reviewing the output.

---

## 2026-10-09 · Claude · pre-proposal feedback
**Asked:** Feedback on my three pre-proposal ideas (Driving Scenario Explorer, an ML paper graph and a recipe engine).
**Model suggested:**
- Make the inverted index concrete: attribute value → set of IDs, intersected smallest first.
- Use brute-force equivalence as the falsification test.
- State upfront that FARS is fatal-only.
- Drop the vague graph sentence.
**Kept / changed:** ⟨FILL: e.g. chose Idea 1; added the smallest-first intersection and the FARS-only limitation to the proposal; switched the main source to Michigan Traffic Crash Facts on my professor's advice.⟩

## ⟨date⟩ · ⟨model⟩ · proposal / checkpoint
⟨FILL any other sessions you had, for example proposal drafting or checkpoint code. An empty log for model-generated code is penalised.⟩

## 2026-12-01 · Claude (Opus) · build the full system
**Asked:** Build the project from my proposal and the course spec, targeting Exceptional: loaders, both engines, tests, benchmark, CLI, Streamlit app, SPEC and this log.

**Model produced:**
- **Package and design.** The `scenario_explorer` package, organised as schema → records → query → normalize → loaders → engines → analysis → benchmark → cli. Its design choices:
  - frozen records, with dense IDs as an invariant;
  - frozenset postings, so queries cannot mutate the index;
  - `unknown` as a value, not a wildcard;
  - a canonical vocabulary shared by FARS and MTCF.
- **Second interaction mode built on the index:** drill-down facet counts, with a 100 ms latency budget as the case the full scan can't meet at full scale.
- **Tests.** A pytest suite of 183 tests, including `test_mutants.py`, where seven deliberately broken engines must be caught by the equivalence check.
- **Scripts.** `scripts/download_fars.py`, `scripts/find_insights.py`, and a benchmark that writes CSV, markdown and a chart.
- **Docs.** A SPEC.md draft with ⟨FILL⟩ markers wherever a number has to come from real data.

**Limits of that session:** The model's sandbox could not reach NHTSA or MTCF. All code was tested only on small hand-made fixture CSVs in the real column formats, plus synthetic records for the engine tests.

**Same session, later:**
- **Real MTCF export.** I exported a Washtenaw 2023 list from MTCF and gave it to the model. It fixed the loader for the real format (a title line before the header, `Highway Class` values, "12:00 Noon") and added a fixture taken from my file.
- **Wrong weather column.** My first export used `Weather Conditions (2004-2015)`, which is blank for 2023. The model made the loader warn about it, and I re-exported with the 2016+ column.
- **Pagination.** We found MTCF exports only 90 rows per page (10,037 crashes for Washtenaw alone).
- **Mcity.** I asked about switching to Mcity; the model checked and found its data is mostly camera/lidar recordings.
- **Decision.** I chose FARS + CRSS. The model added a CRSS loader with survey weights, `state`/`region` attributes (so Michigan is a query, `state=26`, on all-states FARS), weighted KSI rates and rankings with tests that an unweighted version fails, and `scripts/download_data.py` for both datasets.

**Running it on the real data (same day):**
- **Download.** `scripts/download_data.py` fetched FARS 2016–2023 and CRSS 2016–2023 (FARS 2015 was already there from an earlier download).
- **Bug 1, found by running on real data.** Loading failed with "required FARS column STATE is missing". NHTSA files from 2021 on start with a UTF-8 byte-order mark. The model fixed the loader and added a regression test.
- **Bug 2, found by my test run.** A CLI test took 2 minutes and failed: when a test passed `--fars`, the CLI still added my real `data/raw/crss` folder. The model changed the CLI so the default folders are used only when no source flags are given, and added a regression test.
- **Results.** The data load (739,498 records, no rejected rows), `check` (1,000 queries OK), `bench` and `find_insights.py` all ran on my machine. The model filled SPEC.md section 3.4 and wrote REPORT.md from those outputs.
- **A prediction the data corrected.** SPEC.md had predicted that the group-by ranking might beat the index, but the measurement showed the index faster (5.1 s vs 18.4 s), so the text was changed to match the data.

**What I verified / kept / changed:** ⟨In your own words, 3–5 sentences. For example:
- which numbers in SPEC.md and REPORT.md you checked against results/;
- whether you agree with the findings, or reworded them;
- what you would do differently;
- anything you changed in the code yourself.⟩
