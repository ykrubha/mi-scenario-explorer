"""The two query engines compared in this project.

Both implement the same contract, ``query(q) -> frozenset[int]`` of record IDs
such that ``id in result  <=>  q.matches(dataset[id])``.

FullScanEngine     -- the baseline: test every record against every condition.
                      O(n * k) per query (n records, k conditions).
InvertedIndexEngine -- postings[attribute][value] = frozenset of record IDs.
                      A query takes one candidate set per condition (a union when
                      the condition lists several values), then intersects them
                      smallest first. Cost ~ O(sum of union sizes + k * |smallest|),
                      independent of n when conditions are selective.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from .query import Query
from .records import Dataset
from .schema import ATTRIBUTES


@dataclass
class QueryStats:
    """Work done by the last query, so tests can check the cost model."""

    engine: str
    conditions: int = 0
    records_tested: int = 0       # full scan: records examined
    candidate_sizes: tuple[int, ...] = ()  # index: sizes of candidate sets, in plan order
    elements_examined: int = 0    # index: sum over intersection steps of min(|acc|, |next|)
    early_exit: bool = False      # index: stopped because the running result became empty
    result_size: int = 0
    seconds: float = 0.0


class QueryEngine(Protocol):
    name: str
    last_stats: QueryStats

    def query(self, q: Query) -> frozenset[int]: ...
    def count(self, q: Query) -> int: ...


class FullScanEngine:
    """Baseline: check every record. Needs no build step and no extra memory."""

    name = "full_scan"

    def __init__(self, dataset: Dataset):
        self.dataset = dataset
        self.last_stats = QueryStats(self.name)

    def query(self, q: Query) -> frozenset[int]:
        start = time.perf_counter()
        conditions = q.conditions
        hits = []
        for record in self.dataset:
            for attribute, values in conditions:
                if getattr(record, attribute) not in values:
                    break
            else:
                hits.append(record.record_id)
        result = frozenset(hits)
        self.last_stats = QueryStats(
            self.name, conditions=len(conditions), records_tested=len(self.dataset),
            result_size=len(result), seconds=time.perf_counter() - start,
        )
        return result

    def count(self, q: Query) -> int:
        return len(self.query(q))


class InvertedIndexEngine:
    """Inverted index over every attribute in ``schema.ATTRIBUTES``.

    Invariants (checked by :meth:`check_invariants` and the test suite):
      * for every attribute, the postings of its values partition the ID space
        0..n-1: each record ID appears under exactly one value per attribute;
      * postings are frozensets, so no query can mutate the index.
    """

    name = "inverted_index"

    def __init__(self, dataset: Dataset):
        start = time.perf_counter()
        self.dataset = dataset
        building: dict[str, dict[str, set[int]]] = {a: {} for a in ATTRIBUTES}
        for record in dataset:
            rid = record.record_id
            for attribute in ATTRIBUTES:
                building[attribute].setdefault(getattr(record, attribute), set()).add(rid)
        self.postings: dict[str, dict[str, frozenset[int]]] = {
            attribute: {value: frozenset(ids) for value, ids in by_value.items()}
            for attribute, by_value in building.items()
        }
        self._all = frozenset(range(len(dataset)))
        # Survey weights by record ID (all 1.0 for census sources such as FARS).
        self.weights: list[float] = [record.weight for record in dataset]
        self.unweighted = all(w == 1.0 for w in self.weights)
        self.build_seconds = time.perf_counter() - start
        self.last_stats = QueryStats(self.name)

    # -- planning ----------------------------------------------------------
    def candidate_set(self, attribute: str, values: frozenset[str]) -> frozenset[int]:
        """IDs whose ``attribute`` is any of ``values``. One value -> the posting itself (no copy)."""
        by_value = self.postings[attribute]
        if len(values) == 1:
            (value,) = values
            return by_value.get(value, frozenset())
        return frozenset().union(*(by_value.get(v, frozenset()) for v in values))

    def plan(self, q: Query) -> list[tuple[str, int]]:
        """(attribute, candidate size) in the order they will be intersected: ascending size."""
        return sorted(
            ((attribute, len(self.candidate_set(attribute, values))) for attribute, values in q.conditions),
            key=lambda pair: pair[1],
        )

    # -- querying ----------------------------------------------------------
    def query(self, q: Query) -> frozenset[int]:
        start = time.perf_counter()
        if not q.conditions:
            self.last_stats = QueryStats(self.name, result_size=len(self._all),
                                         seconds=time.perf_counter() - start)
            return self._all
        candidates = sorted(
            (self.candidate_set(attribute, values) for attribute, values in q.conditions), key=len
        )
        result = candidates[0]
        examined = 0
        early_exit = False
        for other in candidates[1:]:
            if not result:
                early_exit = True
                break
            examined += min(len(result), len(other))
            result = result & other          # new frozenset; postings untouched
        self.last_stats = QueryStats(
            self.name, conditions=len(q.conditions),
            candidate_sizes=tuple(len(c) for c in candidates), elements_examined=examined,
            early_exit=early_exit,
            result_size=len(result), seconds=time.perf_counter() - start,
        )
        return result

    def count(self, q: Query) -> int:
        return len(self.query(q))

    def weight_of(self, ids) -> float:
        """Sum of survey weights over ``ids``: O(1) per ID, or just len() when unweighted."""
        if self.unweighted:
            return float(len(ids))
        weights = self.weights
        return sum(weights[i] for i in ids)

    # -- introspection -----------------------------------------------------
    def value_counts(self, attribute: str, within: frozenset[int] | None = None) -> dict[str, int]:
        """How many records (optionally within an ID set) have each value of ``attribute``."""
        by_value = self.postings[attribute]
        if within is None:
            return {v: len(ids) for v, ids in by_value.items()}
        return {v: len(ids & within) for v, ids in by_value.items() if ids & within}

    def check_invariants(self) -> None:
        n = len(self.dataset)
        for attribute, by_value in self.postings.items():
            total = sum(len(ids) for ids in by_value.values())
            union = frozenset().union(*by_value.values()) if by_value else frozenset()
            if total != n or union != self._all:
                raise AssertionError(f"postings for {attribute} do not partition 0..{n - 1}")
            for value, ids in by_value.items():
                if not isinstance(ids, frozenset):
                    raise AssertionError(f"posting {attribute}={value} is mutable")


def make_engine(kind: str, dataset: Dataset):
    if kind in ("index", "inverted_index"):
        return InvertedIndexEngine(dataset)
    if kind in ("scan", "full_scan"):
        return FullScanEngine(dataset)
    raise ValueError(f"unknown engine {kind!r}")
