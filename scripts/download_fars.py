"""Download NHTSA FARS national CSV files and keep only accident.csv for each year.

    python scripts/download_fars.py                 # 2015-2023
    python scripts/download_fars.py --years 2019 2020 2021

Writes data/raw/fars/<year>/accident.csv. The zips are large (~30-60 MB each)
and are deleted after extraction unless --keep-zips is given. 2015 is the
first year with the RUR_URB and FUNC_SYS columns this project relies on.

If NHTSA moves the files, download "FARS<year>NationalCSV.zip" manually from
https://www.nhtsa.gov/file-downloads?p=nhtsa/downloads/FARS/ and run with
--from-zips <folder>.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://static.nhtsa.gov/nhtsa/downloads/FARS/{year}/National/FARS{year}NationalCSV.zip"


def extract_accident(zip_path: Path, year: int, out_root: Path) -> Path:
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.namelist() if Path(m).name.lower() == "accident.csv"]
        if not members:
            raise RuntimeError(f"{zip_path} has no accident.csv (members: {archive.namelist()[:10]})")
        target = out_root / str(year) / "accident.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(members[0]) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    return target


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--years", nargs="+", type=int, default=list(range(2015, 2024)))
    p.add_argument("--out", type=Path, default=Path("data/raw/fars"))
    p.add_argument("--keep-zips", action="store_true")
    p.add_argument("--from-zips", type=Path, help="folder of already-downloaded FARS<year>NationalCSV.zip files")
    args = p.parse_args()
    zips = args.out / "_zips"
    zips.mkdir(parents=True, exist_ok=True)
    for year in args.years:
        zip_path = (args.from_zips or zips) / f"FARS{year}NationalCSV.zip"
        if not zip_path.exists():
            url = URL.format(year=year)
            print(f"downloading {url}")
            try:
                urllib.request.urlretrieve(url, zip_path)
            except Exception as err:  # noqa: BLE001 - report and continue with other years
                print(f"  failed: {err}", file=sys.stderr)
                continue
        target = extract_accident(zip_path, year, args.out)
        print(f"  {year}: {target} ({target.stat().st_size / 1e6:.1f} MB)")
        if not args.keep_zips and not args.from_zips:
            zip_path.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
