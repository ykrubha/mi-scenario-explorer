"""Equivalence checking: the falsification test for the index contract."""

from __future__ import annotations

import random
from typing import Iterable

from .benchmark import random_query
from .query import Query
from .records import Dataset


def find_disagreements(candidate, reference, queries: Iterable[Query], limit: int = 5) -> list[Query]:
    """Queries on which ``candidate`` and ``reference`` return different ID sets.

    Each query is run twice on the candidate, so an engine whose answers change
    between calls (for example because a query mutated its index) is caught too.
    """
    bad = []
    for q in queries:
        expected = reference.query(q)
        first = frozenset(candidate.query(q))
        second = frozenset(candidate.query(q))
        if first != expected or second != expected:
            bad.append(q)
            if len(bad) >= limit:
                break
    return bad


def random_queries(dataset: Dataset, n: int, seed: int = 0) -> list[Query]:
    rng = random.Random(seed)
    return [random_query(rng, dataset) for _ in range(n)]
