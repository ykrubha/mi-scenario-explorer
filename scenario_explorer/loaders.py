"""Source loaders: turn raw CSV exports into canonical record drafts.

Each loader is a :class:`SourceLoader` that yields record drafts (dicts accepted
by ``CrashRecord`` minus ``record_id``) and fills in a :class:`LoadReport` that
says what it kept, filtered, dropped, and could not decode. ``load_dataset``
combines any number of loaders into one de-duplicated ``Dataset``.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

from . import normalize as nz
from .records import Dataset
from .schema import ATTRIBUTES, STATE_REGION, UNKNOWN

MICHIGAN_FIPS = "26"


@dataclass
class LoadReport:
    """What happened while loading one source. Shown in the CLI/app and SPEC."""

    source: str
    files: list[str] = field(default_factory=list)
    rows_read: int = 0
    rows_kept: int = 0
    rows_filtered: int = 0          # e.g. other states in FARS
    rows_rejected: int = 0          # unusable rows (no year)
    missing_columns: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unknown_counts: Counter = field(default_factory=Counter)
    unmapped_codes: Counter = field(default_factory=Counter)  # (attribute, raw) -> n

    def summary(self) -> str:
        lines = [
            f"[{self.source}] files={len(self.files)} read={self.rows_read} kept={self.rows_kept} "
            f"filtered={self.rows_filtered} rejected={self.rows_rejected}"
        ]
        if self.missing_columns:
            lines.append(f"  missing columns (attribute set to unknown): {', '.join(self.missing_columns)}")
        if self.rows_kept:
            shares = ", ".join(
                f"{a}={100 * self.unknown_counts[a] / self.rows_kept:.1f}%"
                for a in ATTRIBUTES if self.unknown_counts[a]
            )
            if shares:
                lines.append(f"  unknown share: {shares}")
        for warning in self.warnings:
            lines.append(f"  WARNING: {warning}")
        if self.unmapped_codes:
            top = ", ".join(f"{a}:{c!r}x{n}" for (a, c), n in self.unmapped_codes.most_common(8))
            lines.append(f"  unmapped raw values: {top}")
        return "\n".join(lines)


class SourceLoader:
    """Base class. Subclasses implement :meth:`drafts`."""

    name = "base"

    def __init__(self) -> None:
        self.report = LoadReport(source=self.name)

    def drafts(self) -> Iterator[dict]:  # pragma: no cover - abstract
        raise NotImplementedError

    def _finish(self, draft: dict) -> dict:
        for attribute in ATTRIBUTES:
            if draft.get(attribute, UNKNOWN) == UNKNOWN:
                self.report.unknown_counts[attribute] += 1
        self.report.rows_kept += 1
        return draft


def _open_csv(path: Path, encoding: str) -> Iterator[dict[str, str]]:
    """Stream rows (never holds the whole file in memory). Repeated strings are
    interned so millions of records share one copy of "Rain", "Daylight", ..."""
    intern = sys.intern
    with path.open("rb") as raw:
        if raw.read(3) == b"\xef\xbb\xbf":   # UTF-8 byte-order mark (NHTSA files from 2021 on)
            encoding = "utf-8-sig"
    with path.open(newline="", encoding=encoding, errors="replace") as handle:
        # MTCF exports start with a title line ("Crashes for the Year 2023 for ...") and a
        # blank line before the real header. Skip lines until one has >= 2 columns.
        while True:
            position = handle.tell()
            line = handle.readline()
            if not line:
                return
            if len(next(csv.reader([line]), [])) >= 2:
                handle.seek(position)
                break
        for row in csv.DictReader(handle):
            yield {k: intern(v) if isinstance(v, str) and len(v) < 40 else v for k, v in row.items()}


# ====================================================================== FARS

class FarsLoader(SourceLoader):
    """NHTSA FARS ``accident.csv`` files (one per year), 2015+ layout.

    ``root`` may be a single accident.csv or a directory searched recursively for
    files named accident.csv (any case). ``state`` optionally filters by FIPS
    code ("26" = Michigan); the default ``None`` keeps every state, and each
    record carries its ``state`` and census ``region`` so Michigan remains a
    query (``state=26``) rather than a load-time choice.
    Every FARS crash is fatal by definition, so severity is always ``fatal``.
    """

    name = "fars"
    REQUIRED = ("ST_CASE", "STATE")
    COLUMNS = {  # attribute -> FARS column (first present wins)
        "weather": ("WEATHER", "WEATHER1"),
        "lighting": ("LGT_COND",),
        "area": ("RUR_URB",),
        "road_class": ("FUNC_SYS",),
        "hour": ("HOUR",),
        "day_type": ("DAY_WEEK",),
        "fatalities": ("FATALS",),
        "year": ("YEAR",),
        "county": ("COUNTYNAME", "COUNTY"),
    }
    TABLES = {
        "weather": nz.FARS_WEATHER, "lighting": nz.FARS_LIGHT, "area": nz.FARS_RUR_URB,
        "road_class": nz.FARS_FUNC_SYS, "day_type": nz.FARS_DAY_WEEK,
    }
    RAW_FIELDS = ("ST_CASE", "STATE", "COUNTYNAME", "CITYNAME", "MONTH", "DAY", "HOUR", "MINUTE",
                  "WEATHERNAME", "LGT_CONDNAME", "RUR_URBNAME", "FUNC_SYSNAME", "FATALS",
                  "LATITUDE", "LONGITUD")

    def __init__(self, root: str | Path, state: str | None = None):
        super().__init__()
        self.root = Path(root)
        self.state = state

    def files(self) -> list[Path]:
        return find_accident_files(self.root)

    def drafts(self) -> Iterator[dict]:
        for path in self.files():
            self.report.files.append(str(path))
            rows = _open_csv(path, "latin-1")   # FARS is distributed as latin-1
            first = next(rows, None)
            if first is None:
                continue
            header = {_clean_header(k): k for k in first}
            for column in self.REQUIRED:
                if column not in header:
                    raise ValueError(f"{path}: required FARS column {column} is missing")
            chosen = {}
            for attribute, candidates in self.COLUMNS.items():
                chosen[attribute] = next((header[c] for c in candidates if c in header), None)
                if chosen[attribute] is None and attribute not in ("county", "year", "fatalities"):
                    if attribute not in self.report.missing_columns:
                        self.report.missing_columns.append(attribute)
            for row in _chain_first(first, rows):
                draft = self._row(row, header, chosen, path)
                if draft is not None:
                    yield self._finish(draft)

    def _row(self, row, header, chosen, path) -> dict | None:
        self.report.rows_read += 1
        get = lambda attr: row.get(chosen[attr]) if chosen.get(attr) else None  # noqa: E731
        state = nz._code(row[header["STATE"]])
        if self.state is not None and state != str(int(self.state)):
            self.report.rows_filtered += 1
            return None
        year = nz._code(get("year")) or _year_from_path(path)
        if not (year and len(year) == 4 and year.isdigit()):
            self.report.rows_rejected += 1
            return None
        draft = {}
        for attribute, table in self.TABLES.items():
            raw = get(attribute)
            value = nz.fars_lookup(table, raw)
            code = nz._code(raw)
            if raw is not None and code not in table:
                self.report.unmapped_codes[(attribute, code)] += 1
            draft[attribute] = value
        hour = nz.fars_hour(get("hour"))
        fatals = nz._code(get("fatalities"))
        raw_fields = tuple((k, row[header[k]].strip()) for k in self.RAW_FIELDS if k in header)
        state_code = state.zfill(2) if state.isdigit() else UNKNOWN
        draft.update(
            source_key=f"fars:{year}:{nz._code(row[header['ST_CASE']])}",
            source="fars",
            state=state_code,
            region=STATE_REGION.get(state_code, UNKNOWN),
            year=year,
            hour=hour,
            time_of_day=nz.hour_bucket(hour),
            severity="fatal",
            fatalities=int(fatals) if fatals.isdigit() else None,
            county=(get("county") or "").strip() or None,
            raw=raw_fields,
        )
        return draft


def _clean_header(name: str) -> str:
    """Upper-case a column name and drop any byte-order mark, however it was decoded."""
    return name.replace("\ufeff", "").replace("ï»¿", "").strip().strip('"').upper()


def find_accident_files(root: Path) -> list[Path]:
    """``root`` itself if it is a file, else every accident.csv below it (any case), sorted."""
    root = Path(root)
    if root.is_file():
        return [root]
    found = [p for p in root.rglob("*") if p.is_file() and p.name.lower() == "accident.csv"]
    if not found:
        raise FileNotFoundError(f"no accident.csv under {root}")
    return sorted(found)


def _chain_first(first, rest):
    yield first
    yield from rest


def _year_from_path(path: Path) -> str:
    for part in reversed(path.parts):
        digits = "".join(ch for ch in part if ch.isdigit())
        if len(digits) == 4 and digits.startswith(("19", "20")):
            return digits
    return ""


# ====================================================================== CRSS

class CrssLoader(SourceLoader):
    """NHTSA CRSS ``accident.csv`` files (2016+): a national probability sample of
    police-reported crashes of every severity.

    Each row carries ``WEIGHT``, the number of crashes it represents nationally.
    The weight is kept on the record and used for every rate and estimate, so
    over-sampled strata (e.g. severe crashes) do not bias the results. CRSS has
    no state, only the census ``REGION``; ``state`` is therefore ``unknown``.

    Road type: CRSS has no functional class; ``INT_HWY`` (interstate yes/no) maps
    to ``interstate_freeway`` / ``non_interstate``. If a column is missing in a
    given year, the attribute is ``unknown`` and listed in the report.
    """

    name = "crss"
    REQUIRED = ("CASENUM",)
    COLUMNS = {
        "weather": ("WEATHER",),
        "lighting": ("LGT_COND",),
        "area": ("URBANICITY",),
        "road_class": ("INT_HWY",),
        "hour": ("HOUR",),
        "day_type": ("DAY_WEEK",),
        "severity": ("MAX_SEV",),
        "region": ("REGION",),
        "weight": ("WEIGHT",),
        "year": ("YEAR",),
    }
    TABLES = {
        "weather": nz.FARS_WEATHER, "lighting": nz.FARS_LIGHT, "area": nz.CRSS_URBANICITY,
        "road_class": nz.CRSS_INT_HWY, "day_type": nz.FARS_DAY_WEEK, "severity": nz.CRSS_MAX_SEV,
        "region": nz.CRSS_REGION,
    }
    RAW_FIELDS = ("CASENUM", "REGION", "URBANICITY", "MONTH", "DAY_WEEK", "HOUR", "WEATHER", "LGT_COND",
                  "INT_HWY", "MAX_SEV", "WEIGHT", "WEATHERNAME", "LGT_CONDNAME", "MAX_SEVNAME")

    def __init__(self, root: str | Path):
        super().__init__()
        self.root = Path(root)

    def files(self) -> list[Path]:
        return find_accident_files(self.root)

    def drafts(self) -> Iterator[dict]:
        for path in self.files():
            self.report.files.append(str(path))
            rows = _open_csv(path, "latin-1")
            first = next(rows, None)
            if first is None:
                continue
            header = {_clean_header(k): k for k in first}
            for column in self.REQUIRED:
                if column not in header:
                    raise ValueError(f"{path}: required CRSS column {column} is missing")
            chosen = {a: next((header[c] for c in cands if c in header), None) for a, cands in self.COLUMNS.items()}
            for attribute, column in chosen.items():
                if column is None and attribute != "year" and attribute not in self.report.missing_columns:
                    self.report.missing_columns.append(attribute)
            for row in _chain_first(first, rows):
                draft = self._row(row, header, chosen, path)
                if draft is not None:
                    yield self._finish(draft)

    def _row(self, row, header, chosen, path) -> dict | None:
        self.report.rows_read += 1
        get = lambda attr: row.get(chosen[attr]) if chosen.get(attr) else None  # noqa: E731
        year = nz._code(get("year")) or _year_from_path(path)
        if not (year and len(year) == 4 and year.isdigit()):
            self.report.rows_rejected += 1
            return None
        try:
            weight = float((get("weight") or "").strip())
        except ValueError:
            weight = 0.0
        if not weight > 0:
            self.report.rows_rejected += 1   # a sample row that represents no crashes
            return None
        draft = {}
        for attribute, table in self.TABLES.items():
            raw = get(attribute)
            code = nz._code(raw)
            if raw is not None and code not in table:
                self.report.unmapped_codes[(attribute, code)] += 1
            draft[attribute] = nz.fars_lookup(table, raw)
        hour = nz.fars_hour(get("hour"))
        draft.update(
            source_key=f"crss:{year}:{nz._code(row[header['CASENUM']])}",
            source="crss",
            state=UNKNOWN,
            year=year,
            hour=hour,
            time_of_day=nz.hour_bucket(hour),
            weight=weight,
            fatalities=None,
            county=None,
            raw=tuple((k, row[header[k]].strip()) for k in self.RAW_FIELDS if k in header),
        )
        return draft


# ====================================================================== MTCF

class MtcfLoader(SourceLoader):
    """Michigan Traffic Crash Facts CSV export (all severities).

    MTCF's query tool lets the user pick which columns to export, so headers
    are matched against a list of aliases (exact match first, then substring).
    Pass ``columns`` (or a JSON file of the same shape) to override the mapping:
    ``{"weather": "Weather Conditions (2016+)", "key": "Crash Instance", ...}``.
    Attributes with no matching column are set to ``unknown`` and listed in the
    report's ``missing_columns``.
    """

    name = "mtcf"
    ALIASES: dict[str, tuple[str, ...]] = {
        "key": ("crash instance", "crash id", "crash_id", "crash number", "report number", "crashid"),
        "year": ("crash year", "year"),
        "weather": ("weather conditions (2016+)", "weather condition", "weather"),
        "lighting": ("lighting conditions", "lighting condition", "lighting", "light condition"),
        "area": ("rural/urban", "urban/rural", "rural urban", "area type", "urban rural"),
        "road_class": ("highway class", "road class", "functional class", "roadway class", "route class"),
        # NB: MTCF "Highway Class" is a trunkline classification, mapped by text_road_class.
        "hour": ("time of day", "crash hour", "hour of day", "hour", "crash time", "time"),
        "day_type": ("day of week", "crash day of week", "weekday"),
        "severity": ("worst injury in crash", "worst injury", "crash severity", "injury severity", "severity"),
        "county": ("county",),
    }

    def __init__(self, path: str | Path, columns: dict[str, str] | str | Path | None = None):
        super().__init__()
        self.path = Path(path)
        if isinstance(columns, (str, Path)):
            columns = json.loads(Path(columns).read_text())
        self.overrides = columns or {}

    def resolve_columns(self, headers: Iterable[str]) -> dict[str, str | None]:
        headers = list(headers)
        lowered = {h.strip().lower(): h for h in headers}
        resolved: dict[str, str | None] = {}
        used: set[str] = set()
        for attribute, aliases in self.ALIASES.items():
            if attribute in self.overrides:
                if self.overrides[attribute] not in headers:
                    raise ValueError(f"override column {self.overrides[attribute]!r} not in file")
                resolved[attribute] = self.overrides[attribute]
                used.add(resolved[attribute])
                continue
            hit = next((lowered[a] for a in aliases if a in lowered and lowered[a] not in used), None)
            if hit is None:
                hit = next((orig for a in aliases for low, orig in lowered.items()
                            if a in low and orig not in used), None)
            resolved[attribute] = hit
            if hit:
                used.add(hit)
        return resolved

    def drafts(self) -> Iterator[dict]:
        self.report.files.append(str(self.path))
        rows = _open_csv(self.path, "utf-8-sig")  # MTCF exports: UTF-8, maybe with BOM
        first = next(rows, None)
        if first is None:
            return
        cols = self.resolve_columns(first.keys())
        self.report.missing_columns = [a for a, c in cols.items() if c is None and a != "county"]
        weather_col = (cols.get("weather") or "").lower()
        old_weather = "2004-2015" in weather_col
        if old_weather:
            self.report.warnings.append(
                f"weather column is {cols['weather']!r}; it is blank ('Uncoded') for 2016+ crashes. "
                "Re-export with 'Weather Conditions (2016+)'.")
        for index, row in enumerate(_chain_first(first, rows)):
            self.report.rows_read += 1
            get = lambda attr: row.get(cols[attr]) if cols[attr] else None  # noqa: E731
            year = nz._code(get("year"))
            if not (len(year) == 4 and year.isdigit()):
                self.report.rows_rejected += 1
                continue
            key = (get("key") or "").strip() or f"{self.path.name}#{index}"
            hour = nz.parse_hour(get("hour"))
            draft = {
                "source_key": f"mtcf:{year}:{key}",
                "source": "mtcf",
                "state": MICHIGAN_FIPS,
                "region": "midwest",
                "year": year,
                "weather": nz.text_weather(get("weather")),
                "lighting": nz.text_lighting(get("lighting")),
                "area": nz.text_area(get("area")),
                "road_class": nz.text_road_class(get("road_class")),
                "hour": hour,
                "time_of_day": nz.hour_bucket(hour),
                "day_type": nz.text_day_type(get("day_type")),
                "severity": nz.text_severity(get("severity")),
                "fatalities": None,
                "county": (get("county") or "").strip() or None,
                "raw": tuple((c, (row.get(c) or "").strip()) for c in cols.values() if c),
            }
            for attribute in ("weather", "lighting", "road_class"):
                if draft[attribute] == "other":
                    self.report.unmapped_codes[(attribute, (get(attribute) or "").strip())] += 1
            yield self._finish(draft)


# ====================================================================== combine

def load_dataset(loaders: Iterable[SourceLoader]) -> tuple[Dataset, list[LoadReport], int]:
    """Load every source into one Dataset. Returns (dataset, reports, duplicates_dropped)."""
    loaders = list(loaders)

    def all_drafts():
        for loader in loaders:
            yield from loader.drafts()

    dataset, duplicates = Dataset.build(all_drafts())
    return dataset, [l.report for l in loaders], duplicates


def load_sources(fars: Iterable[str | Path] = (), mtcf: Iterable[str | Path] = (),
                 state: str | None = None,
                 mtcf_columns: dict | str | Path | None = None,
                 crss: Iterable[str | Path] = ()) -> tuple[Dataset, list[LoadReport], int]:
    """Convenience wrapper used by the CLI and the Streamlit app.

    ``state`` filters FARS only (e.g. "26"); by default every state is kept.
    """
    loaders: list[SourceLoader] = [FarsLoader(p, state=state) for p in fars]
    loaders += [CrssLoader(p) for p in crss]
    loaders += [MtcfLoader(p, columns=mtcf_columns) for p in mtcf]
    if not loaders:
        raise ValueError("no data sources given: pass a FARS and/or CRSS folder (or an MTCF export)")
    return load_dataset(loaders)


CACHE_VERSION = 3


def load_sources_cached(fars: Iterable[str | Path] = (), mtcf: Iterable[str | Path] = (),
                        state: str | None = None, mtcf_columns: dict | str | Path | None = None,
                        cache_dir: str | Path = "data/cache",
                        crss: Iterable[str | Path] = ()) -> tuple[Dataset, list[LoadReport], int]:
    """Like :func:`load_sources`, but reuses a pickle when no input file changed.

    The cache key covers every input file's path, size and modification time,
    the state filter, the column overrides and ``CACHE_VERSION`` (bump it when
    normalisation rules change), so a stale cache cannot be served.
    """
    import hashlib
    import pickle

    fars, mtcf, crss = [Path(p) for p in fars], [Path(p) for p in mtcf], [Path(p) for p in crss]
    files = [f for p in fars + crss for f in find_accident_files(p)] + mtcf
    fingerprint = json.dumps({
        "v": CACHE_VERSION, "state": state, "columns": str(mtcf_columns),
        "fars": [str(p) for p in fars], "crss": [str(p) for p in crss],
        "files": [(str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in files],
    }, sort_keys=True)
    key = hashlib.sha256(fingerprint.encode()).hexdigest()[:16]
    path = Path(cache_dir) / f"dataset-{key}.pkl"
    if path.exists():
        with path.open("rb") as handle:
            return pickle.load(handle)
    result = load_sources(fars, mtcf, state, mtcf_columns, crss)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        pickle.dump(result, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return result
