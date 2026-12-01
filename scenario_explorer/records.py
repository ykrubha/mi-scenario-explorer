"""Domain objects: a single crash record and the dataset that owns them."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Iterable, Iterator, Mapping

from .schema import ATTRIBUTES, KSI, is_valid_value


@dataclass(frozen=True, slots=True)
class CrashRecord:
    """One police-reported crash, with every condition in canonical form.

    Invariants (enforced in ``__post_init__``):
      * every attribute in ``schema.ATTRIBUTES`` holds a value allowed by the schema;
      * ``record_id`` is a non-negative int (its uniqueness and density are the
        Dataset's job);
      * ``hour`` is None or 0..23; ``fatalities`` is None or >= 0; ``weight`` > 0.

    Records are immutable so the index can never drift out of sync with them.
    """

    record_id: int
    source_key: str          # stable key from the source, e.g. "fars:2022:260012"
    source: str
    year: str
    weather: str
    lighting: str
    area: str
    road_class: str
    time_of_day: str
    day_type: str
    severity: str
    region: str = "unknown"
    state: str = "unknown"
    weight: float = 1.0      # crashes this record represents (1 for census sources, CRSS case weight)
    hour: int | None = None
    fatalities: int | None = None
    county: str | None = None
    raw: tuple[tuple[str, str], ...] = field(default=(), compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, int) or self.record_id < 0:
            raise ValueError(f"record_id must be a non-negative int, got {self.record_id!r}")
        for attribute in ATTRIBUTES:
            value = getattr(self, attribute)
            if not is_valid_value(attribute, value):
                raise ValueError(f"{attribute}={value!r} is not in the canonical vocabulary")
        if self.hour is not None and not 0 <= self.hour <= 23:
            raise ValueError(f"hour must be 0..23 or None, got {self.hour}")
        if not self.weight > 0:
            raise ValueError(f"weight must be positive, got {self.weight}")
        if self.fatalities is not None and self.fatalities < 0:
            raise ValueError("fatalities cannot be negative")

    def value(self, attribute: str) -> str:
        """Canonical value of a queryable attribute."""
        if attribute not in ATTRIBUTES:
            raise KeyError(attribute)
        return getattr(self, attribute)

    @property
    def is_ksi(self) -> bool:
        """True if the crash killed or seriously injured someone."""
        return self.severity in KSI

    def as_dict(self) -> dict:
        """All fields as a plain dict (for display); ``raw`` becomes a dict."""
        out = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "raw"}
        out["raw"] = dict(self.raw)
        return out


class Dataset:
    """An ordered, de-duplicated collection of CrashRecords.

    Invariants:
      * ``records[i].record_id == i`` for every i (IDs are dense, 0..n-1), so an
        ID is also a list position and lookup is O(1);
      * ``source_key`` values are unique.

    Build one with :meth:`build`, which assigns IDs and drops duplicates.
    """

    def __init__(self, records: Iterable[CrashRecord]):
        self._records: list[CrashRecord] = list(records)
        seen: set[str] = set()
        for position, record in enumerate(self._records):
            if record.record_id != position:
                raise ValueError(f"record at position {position} has id {record.record_id}")
            if record.source_key in seen:
                raise ValueError(f"duplicate source_key {record.source_key!r}")
            seen.add(record.source_key)

    @classmethod
    def build(cls, drafts: Iterable[Mapping]) -> tuple["Dataset", int]:
        """Assign dense IDs to record drafts (dicts without ``record_id``).

        Returns ``(dataset, duplicates_dropped)``. The first record with a given
        ``source_key`` wins; later ones are dropped and counted.
        """
        records: list[CrashRecord] = []
        seen: set[str] = set()
        duplicates = 0
        for draft in drafts:
            key = draft["source_key"]
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            records.append(CrashRecord(record_id=len(records), **draft))
        return cls(records), duplicates

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterator[CrashRecord]:
        return iter(self._records)

    def __getitem__(self, record_id: int) -> CrashRecord:
        if not isinstance(record_id, int) or not 0 <= record_id < len(self._records):
            raise KeyError(f"no record with id {record_id!r}")
        return self._records[record_id]

    @property
    def records(self) -> list[CrashRecord]:
        """The records in ID order (a copy, so callers cannot break the invariant)."""
        return list(self._records)

    def prefix(self, n: int) -> "Dataset":
        """The first ``n`` records. IDs stay valid because they are dense from 0."""
        return Dataset(self._records[:n])

    def sources(self) -> set[str]:
        return {r.source for r in self._records}

    def years(self) -> list[str]:
        return sorted({r.year for r in self._records})
