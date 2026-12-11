# AI_LOG

This log documents my use of Claude (claude.ai) throughout the project. I used it primarily for design feedback, implementation assistance, debugging, and reviewing the project against the course requirements.

The project direction, data-source decisions, scope, and evaluation approach were mine. I reviewed the generated code, requested changes when needed, and ran the implementation against the actual datasets on my own machine. The entries below describe how I used the model and the decisions I made during development.

---

## 2026-10-09 · Pre-proposal: Project selection

**Asked:** Feedback on three project ideas: Driving Scenario Explorer, an ML paper graph, and a recipe engine. I wanted to identify which idea had the strongest potential for a data structures and algorithms project.

**Model assistance:**
- Compared the feasibility and technical potential of the three ideas.
- Suggested using an inverted index for multi-condition filtering.
- Discussed how to validate indexed queries against a straightforward full scan.
- Highlighted the limitations of using fatal-crash data to draw conclusions about crash likelihood.

**My decisions:**
- Selected the Driving Scenario Explorer because it aligned with my interest in autonomous driving also professor recommended it.
- Chose the inverted index as the central data structure.
- Decided to use query equivalence against a full scan as the primary correctness check.
- Confirmed that FARS already contained weather and lighting information, so I did not need to introduce NOAA data.
- Documented the limitations of fatal-only crash data in SPEC.md.

## 2026-10-30 ·  Proposal stage · Data sources and project planning

**Asked:** Help evaluating the data sources suggested by professor, particularly Michigan Traffic Crash Facts (MTCF) and the Mcity dataset library, and organizing the project proposal.

**Model assistance:**
- Helped investigate the available data sources.
- Assisted with structuring the proposal, evaluation approach, deliverables, and timeline.
- Discussed alternative data sources in case the Michigan data was inaccessible.

**My decisions:**
- Made MTCF the primary proposed data source, following my professor's suggestion.
- Kept NHTSA FARS as a fallback if bulk access to Michigan data was not practical.
- Retained the correctness and performance evaluation plan, which later became part of the final implementation.
- Revised the proposal to reflect the available time and project scope before submission.

## 2026-12-01 · Main implementation and testing

**Asked:** Assistance implementing the project based on my approved proposal and the course specification, including data ingestion, query functionality, evaluation, and the user interface.

**Model assistance:**
- Assisted with implementing the project modules and organizing the codebase.
- Helped develop the full-scan and inverted-index query approaches.
- Assisted with test cases, including deliberately incorrect implementations to evaluate whether the correctness checks could detect errors.
- Helped implement benchmarking, command-line functionality, and the Streamlit interface.
- Assisted with drafting SPEC.md and supporting documentation.

**My decisions and revisions:**
- Kept the inverted index as the central DS&A decision because it directly addressed the project's multi-condition query requirements.
- Retained immutable postings sets and treated unknown values as ordinary values rather than wildcards.
- Requested tests that would identify incorrect query results, rather than relying only on tests that confirmed successful execution.
- Left benchmark figures blank until I could obtain measurements from the actual datasets.
- Reviewed the proposed architecture against the course requirements and adjusted the implementation as the project developed.

The initial implementation was tested using small fixture files and synthetic records because the model's environment could not directly access the external datasets.

## 2026-12-01 · Data-source investigation and transition

**Asked:** Assistance processing a real MTCF export and evaluating alternatives when bulk data access became a limitation.

**Model assistance:**
- Helped adapt the MTCF loader to the exported CSV format.
- Assisted with handling formatting differences, including the title line before the header, highway-class values, and time formats.
- Helped identify the incorrect weather column in my initial export.
- Investigated the feasibility of using the Mcity dataset.

**My decisions:**
- Identified that the initial MTCF export used the older weather column, which was blank for 2023, and obtained a corrected export.
- Determined that MTCF pagination (90 rows per page) made collecting the complete Washtenaw County dataset impractical within the remaining time.
- Evaluated Mcity but found that its available data was primarily camera and lidar recordings rather than crash records with the required conditions.
- Decided to follow the fallback in my proposal and use NHTSA FARS and CRSS instead.

Claude assisted with adapting the data loaders and query functionality to the new sources, including retaining CRSS survey weights and supporting state-level queries in FARS.

I kept the MTCF loader and its tests because they document a working implementation for the exported data format and the reason for changing the primary data source.

## 2026-12-01 · Debugging and real-data validation

**Asked:** Help investigating errors encountered while running the project against the downloaded datasets.

**Model assistance:**
- Helped diagnose a missing FARS column caused by the UTF-8 byte-order mark in the source files.
- Assisted with correcting CLI source-selection behavior that unintentionally included the default CRSS data directory when explicit source arguments were provided.
- Helped add regression tests for both issues.

**My verification:**

After applying the fixes, I ran the following on my laptop:

- Full dataset loading: 739,498 records, with no rejected rows.
- Correctness verification: `check --queries 1000`, with identical results from both query engines.
- Benchmarking using the real datasets.
- The project analysis script to generate the reported insights.

**Result-driven revision:**

The initial specification anticipated that a one-pass group-by approach might outperform the inverted index for certain ranking operations. The actual measurements showed otherwise: the indexed approach took 5.1 seconds compared with 18.4 seconds for group-by, with identical results.

I updated the specification and report to reflect the measured results rather than the original expectation.

## 2026-12-04 · Check-in and documentation review

**Asked:** Review my combined proposal and checkpoint submission, compare the repository with the final deliverables requirements, and help address documentation and presentation issues.

**Model assistance:**
- Reviewed the checkpoint document and suggested improvements to its presentation.
- Helped refine the README with installation, data download, testing, and execution instructions.
- Reviewed the project against the submission requirements.
- Helped organize a plain-language explanation of the system and its key technical decisions.

**My decisions and verification:**
- Kept the README improvements to make the project easier to run and evaluate.
- Used screenshots from my own terminal showing the `stats` and `check` commands on the full dataset.
- Kept the clarification that CRSS does not provide state information in the same way as FARS, so state-level queries must be interpreted accordingly.
- Reworked the AI_LOG to document the actual development process and decisions.

## 2026-12-07 · Final repository review

**Asked:** Review the repository against the capstone specification and final-deliverables document.

**Model assistance:**
- Reviewed the repository in a clean environment.
- Ran the test suite and checked the application with and without sample data.
- Checked the CLI using fixture files.

**My verification and decisions:**
- Reviewed the proposed log against my recollection of the development process, repository history, and SPEC.md.
- Checked that the documented dates, implementation changes, and experimental results matched the available project evidence.
- Retained the distinction between model-assisted implementation and the experiments I ran independently on my laptop.

---

## What I independently verified

The following results are based on executions I performed on my own machine:

- **Dataset loading:** 739,498 records loaded successfully, with no rejected rows.
- **Query correctness:** Both engines returned identical results in the full-dataset verification using 1,000 queries.
- **Performance:** Benchmark measurements recorded in SPEC.md and REPORT.md were obtained from my December 1 runs. Raw outputs are preserved in `results/`.
- **Testing:** I ran pytest during development and after changes.
- **Project execution:** I checked the CLI and Streamlit application as part of the final review.

I can explain the main design and evaluation decisions, including:

- Why the inverted index uses postings sets and why intersection begins with the smallest set.
- Why unknown values are not treated as wildcards.
- Why the indexed approach performed differently from the group-by alternative.
- Why FARS and CRSS were selected and what their limitations are.
- How weighted KSI calculations differ from unweighted crash counts.
- What the deliberately incorrect query engines test and why those tests matter.

The final implementation and its results were reviewed against the project specification, and the measurements reported in the documentation are based on actual executions rather than estimated values.
