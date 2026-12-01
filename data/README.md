# Getting the data

Raw data is not committed (see `.gitignore`). Two sources, both public.

## 1. FARS (NHTSA Fatality Analysis Reporting System): automatic

```bash
python scripts/download_fars.py            # 2015-2023, about 9 zips of 30-60 MB
```

This writes `data/raw/fars/<year>/accident.csv`. One row per fatal crash, all
states; the loader keeps Michigan (STATE = 26) unless you pass `--all-states`.
If the download URL has moved, download `FARS<year>NationalCSV.zip` by hand from
https://www.nhtsa.gov/file-downloads?p=nhtsa/downloads/FARS/ and run
`python scripts/download_fars.py --from-zips <folder>`.

## 2. Michigan Traffic Crash Facts (UMTRI): manual export

All police-reported Michigan crashes, all severities. From
https://www.michigantrafficcrashfacts.org use the data query tool, pick crash-level
data, choose a year range, and include at least these columns:

| Needed for | Column to include (name in the export may differ slightly) |
|---|---|
| unique key | Crash Instance / Crash ID |
| year | Crash Year |
| weather | Weather Conditions |
| lighting | Lighting Conditions |
| time of day | Time of Day (or crash hour) |
| weekday/weekend | Day of Week |
| rural / urban | Rural/Urban Area |
| road type | Highway Class (or functional class) |
| severity | Worst Injury in Crash |
| (optional) | County |

Save each export as CSV in `data/raw/mtcf/` (any file name ending `.csv`). If the
tool limits rows per export, export one year per file; the loader reads them all
and drops repeated Crash IDs.

**Check the headers once:** run `python -m scenario_explorer.cli stats`. The load
report lists any attribute whose column it could not find ("missing columns") and
any text it could not decode ("unmapped raw values"). If a header was not matched,
write `data/mtcf_columns.json`, for example

```json
{"key": "Crash Instance", "weather": "Weather Conditions (2016+)", "severity": "Worst Injury in Crash"}
```

and pass `--mtcf-columns data/mtcf_columns.json`. Record what you found in the
SPEC.md data contract.
