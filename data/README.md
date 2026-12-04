# Getting the data

Raw data is not committed (see `.gitignore`). Both sources are public NHTSA files,
and one command downloads them:

```bash
python scripts/download_data.py          # FARS 2015-2023 + CRSS 2016-2023 (17 zips, 25-60 MB each)
```

This writes:

```
data/raw/fars/<year>/accident.csv   # FARS: every fatal crash in the US (census), one row per crash
data/raw/crss/<year>/accident.csv   # CRSS: a weighted national sample of police-reported crashes, every severity
```

Only `accident.csv` is kept from each zip. The zips are deleted after extraction.

Options:
- `--dataset fars` or `--dataset crss` downloads only one of the two.
- `--years 2021 2022` downloads only those years (for both datasets).
- `--keep-zips` keeps the zip files.

If NHTSA moves the files, download `FARS<year>NationalCSV.zip` and `CRSS<year>CSV.zip`
by hand from https://www.nhtsa.gov/file-downloads?p=nhtsa/downloads/ and run
`python scripts/download_data.py --from-zips ~/Downloads`.

## Check the load

```bash
python -m scenario_explorer.cli stats --by source region severity
```

The report at the top shows, for each source:
- rows read and kept;
- rows rejected (e.g. CRSS rows without a weight);
- missing columns;
- the share of `unknown` values per attribute;
- any codes the loader did not recognize.

Copy those numbers into the data contract in SPEC.md.

## Why not Michigan Traffic Crash Facts?

The proposal planned to use MTCF as the main source. The MTCF Data Query Tool
lists crashes in pages of 90 records, and its CSV export saves only the current
page. Washtenaw County alone has 10,037 crashes in 2023 (112 pages), and the state
has about 290,000 per year. A bulk export was not available in the time left, so,
following the proposal's fallback plan, the project uses NHTSA data. The MTCF
loader still works for a page export placed in `data/raw/mtcf/`; it is tested on
the first rows of a real export.
