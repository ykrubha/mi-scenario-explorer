"""Download NHTSA FARS and CRSS CSV files and keep only accident.csv for each year.

    python scripts/download_data.py                       # FARS 2015-2023 + CRSS 2016-2023
    python scripts/download_data.py --dataset crss --years 2021 2022

Writes data/raw/<dataset>/<year>/accident.csv. Each zip is 25-60 MB and is
deleted after extraction unless --keep-zips is given. By default FARS covers
2015-2023 and CRSS 2016-2023 (2016 is the first CRSS year); these are the years
behind the results in SPEC.md and REPORT.md.

If NHTSA moves the files, download "FARS<year>NationalCSV.zip" / "CRSS<year>CSV.zip"
by hand from https://www.nhtsa.gov/file-downloads?p=nhtsa/downloads/ and run
with --from-zips <folder>.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_YEARS = {"fars": list(range(2015, 2024)), "crss": list(range(2016, 2024))}

DATASETS = {
    "fars": ("https://static.nhtsa.gov/nhtsa/downloads/FARS/{year}/National/FARS{year}NationalCSV.zip",
             "FARS{year}NationalCSV.zip"),
    "crss": ("https://static.nhtsa.gov/nhtsa/downloads/CRSS/{year}/CRSS{year}CSV.zip",
             "CRSS{year}CSV.zip"),
}


def extract_accident(zip_path: Path, year: int, out_root: Path) -> Path:
    """Copy the accident.csv member (any folder, any case) to out_root/<year>/accident.csv."""
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.namelist() if Path(m).name.lower() == "accident.csv"]
        if not members:
            raise RuntimeError(f"{zip_path} has no accident.csv (members: {archive.namelist()[:10]})")
        target = out_root / str(year) / "accident.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(members[0]) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    return target


def download(dataset: str, years: list[int], out: Path, keep_zips: bool, from_zips: Path | None) -> int:
    url_pattern, name_pattern = DATASETS[dataset]
    root = out / dataset
    zips = root / "_zips"
    zips.mkdir(parents=True, exist_ok=True)
    failures = 0
    for year in years:
        zip_path = (from_zips or zips) / name_pattern.format(year=year)
        if not zip_path.exists():
            url = url_pattern.format(year=year)
            print(f"[{dataset}] downloading {url}")
            try:
                urllib.request.urlretrieve(url, zip_path)
            except Exception as err:  # noqa: BLE001 - report and continue with the other years
                print(f"  failed: {err}", file=sys.stderr)
                failures += 1
                continue
        target = extract_accident(zip_path, year, root)
        print(f"  {dataset} {year}: {target} ({target.stat().st_size / 1e6:.1f} MB)")
        if not keep_zips and not from_zips:
            zip_path.unlink()
    if not keep_zips and not any(zips.iterdir()):
        zips.rmdir()
    return failures


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", choices=["fars", "crss", "both"], default="both")
    p.add_argument("--years", nargs="+", type=int, help="default: FARS 2015-2023, CRSS 2016-2023")
    p.add_argument("--out", type=Path, default=Path("data/raw"))
    p.add_argument("--keep-zips", action="store_true")
    p.add_argument("--from-zips", type=Path, help="folder of already-downloaded zip files")
    args = p.parse_args()
    datasets = ["fars", "crss"] if args.dataset == "both" else [args.dataset]
    failures = sum(download(d, args.years or DEFAULT_YEARS[d], args.out, args.keep_zips, args.from_zips)
                   for d in datasets)
    if failures:
        print(f"{failures} download(s) failed; see messages above", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
