"""Scenario queries: AND across attributes, OR within one attribute."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Iterable

from .records import CrashRecord
from .schema import ATTRIBUTES, is_valid_value


@dataclass(frozen=True)
class Query:
    """A scenario such as "rain or snow, at night, on rural roads".

    Semantics: a record matches when, for EVERY attribute in the query, the
    record's value is ONE OF the listed values. The empty query matches every
    record.

    Invariants (enforced at construction, so engines never see a bad query):
      * every attribute is a known attribute;
      * every value set is non-empty and every value is valid for its attribute.
    ``conditions`` is stored sorted so equal queries compare and hash equal.
    """

    conditions: tuple[tuple[str, frozenset[str]], ...] = ()

    def __post_init__(self) -> None:
        seen = set()
        for attribute, values in self.conditions:
            if attribute not in ATTRIBUTES:
                raise ValueError(f"unknown attribute {attribute!r}; choose from {ATTRIBUTES}")
            if attribute in seen:
                raise ValueError(f"attribute {attribute!r} listed twice")
            seen.add(attribute)
            if not values:
                raise ValueError(f"no values given for {attribute!r}")
            for value in values:
                if not is_valid_value(attribute, value):
                    raise ValueError(f"{value!r} is not a valid value for {attribute!r}")
        object.__setattr__(self, "conditions", tuple(sorted(self.conditions)))

    @classmethod
    def of(cls, mapping: Mapping[str, str | Iterable[str]] | None = None, **kwargs) -> "Query":
        """Build from a mapping: ``Query.of(weather="rain", lighting=["dark_lighted"])``."""
        merged = dict(mapping or {}, **kwargs)
        conditions = []
        for attribute, values in merged.items():
            if isinstance(values, str):
                values = [values]
            conditions.append((attribute, frozenset(values)))
        return cls(tuple(conditions))

    @classmethod
    def parse(cls, text: str) -> "Query":
        """Parse ``"weather=rain|snow lighting=dark_unlighted"`` (also ``;`` or ``,`` separated)."""
        mapping: dict[str, list[str]] = {}
        for part in re.split(r"[\s;,]+", text.strip()):
            if not part:
                continue
            if "=" not in part:
                raise ValueError(f"expected attribute=value, got {part!r}")
            attribute, _, raw_values = part.partition("=")
            attribute = attribute.strip().lower()
            if attribute in mapping:
                raise ValueError(f"attribute {attribute!r} listed twice")
            mapping[attribute] = [v.strip().lower() for v in raw_values.split("|") if v.strip()]
        return cls.of(mapping)

    def as_dict(self) -> dict[str, frozenset[str]]:
        return dict(self.conditions)

    def matches(self, record: CrashRecord) -> bool:
        """The reference definition of a match, used by the full scan."""
        return all(record.value(attribute) in values for attribute, values in self.conditions)

    def __len__(self) -> int:
        return len(self.conditions)

    def describe(self) -> str:
        if not self.conditions:
            return "all crashes"
        return " AND ".join(
            f"{attribute}={'|'.join(sorted(values))}" for attribute, values in self.conditions
        )

    def with_condition(self, attribute: str, values: str | Iterable[str]) -> "Query":
        """A new query with one more (or a replaced) condition."""
        mapping = {a: v for a, v in self.conditions}
        mapping[attribute] = frozenset([values] if isinstance(values, str) else values)
        return Query.of(mapping)
