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

**Limits of that session:** The model's sandbox could not reach NHTSA or MTCF. All code was tested only on small hand-made fixture CSVs in the real column formats, plus synthetic records for the engine tests. The MTCF header aliases are a guess at the export format.

**What I verified / kept / changed:** ⟨FILL after review, for example:
- ran `make data`, exported MTCF for years …, and found the headers were … so I …;
- checked the FARS code tables against the 2022 FARS Analytical User's Manual: …;
- changed time-of-day buckets / min support / … because …;
- the benchmark showed …, so I rewrote section 3.3 to say …⟩
