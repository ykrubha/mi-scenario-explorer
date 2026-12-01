"""Does the eval discriminate? Plausible broken engines must FAIL the equivalence check.

Each mutant below is a bug that a hurried implementation (or an LLM) could
plausibly write. If ``find_disagreements`` ever stops catching one of them, the
test suite has lost its teeth, and this file fails.
"""

import pytest

from scenario_explorer.engines import FullScanEngine, InvertedIndexEngine
from scenario_explorer.query import Query
from scenario_explorer.schema import UNKNOWN
from scenario_explorer.verify import find_disagreements, random_queries

from .conftest import make_dataset


class UnionAcrossAttributes(InvertedIndexEngine):
    """Bug: combines conditions with OR instead of AND."""

    def query(self, q):
        if not q.conditions:
            return super().query(q)
        return frozenset().union(*(self.candidate_set(a, v) for a, v in q.conditions))


class UnknownIsWildcard(InvertedIndexEngine):
    """Bug: treats records with an unknown value as matching any value."""

    def candidate_set(self, attribute, values):
        base = super().candidate_set(attribute, values)
        return base | self.postings[attribute].get(UNKNOWN, frozenset())


class MutatesPostings(InvertedIndexEngine):
    """Bug: intersects in place, corrupting the index for later queries."""

    def __init__(self, dataset):
        super().__init__(dataset)
        self.postings = {a: {v: set(ids) for v, ids in by.items()} for a, by in self.postings.items()}

    def query(self, q):
        if not q.conditions:
            return super().query(q)
        sets = sorted((self.postings[a].setdefault(next(iter(v)), set()) if len(v) == 1
                       else set().union(*(self.postings[a].get(x, set()) for x in v))
                       for a, v in q.conditions), key=len)
        result = sets[0]
        for other in sets[1:]:
            result &= other            # mutates the posting list
        return frozenset(result)


class FirstValueOnly(InvertedIndexEngine):
    """Bug: an OR condition (weather=rain|snow) only uses one of its values."""

    def candidate_set(self, attribute, values):
        return self.postings[attribute].get(sorted(values)[0], frozenset())


class DropsRecordZero(InvertedIndexEngine):
    """Bug: filters IDs by truthiness (``if rid``), losing record 0."""

    def query(self, q):
        return frozenset(r for r in super().query(q) if r)


class OffByOneBuild(InvertedIndexEngine):
    """Bug: builds the index from records[1:], so the first record is never found."""

    def __init__(self, dataset):
        super().__init__(dataset.prefix(len(dataset)))
        for by in self.postings.values():
            for value in list(by):
                by[value] = by[value] - {0}


class StopsAfterTwoConditions(InvertedIndexEngine):
    """Bug: ignores the third and later conditions."""

    def query(self, q):
        trimmed = Query(q.conditions[:2])
        return super().query(trimmed)


MUTANTS = [UnionAcrossAttributes, UnknownIsWildcard, MutatesPostings, FirstValueOnly,
           DropsRecordZero, OffByOneBuild, StopsAfterTwoConditions]


@pytest.fixture(scope="module")
def setup():
    dataset = make_dataset(2000, seed=11)
    # Include the record-0 query so ID-0 bugs are exercised deterministically.
    queries = random_queries(dataset, 800, seed=12)
    r0 = dataset[0]
    queries.append(Query.of(weather=r0.weather, lighting=r0.lighting))
    return dataset, FullScanEngine(dataset), queries


@pytest.mark.parametrize("mutant", MUTANTS, ids=lambda m: m.__name__)
def test_equivalence_check_catches_mutant(setup, mutant):
    dataset, scan, queries = setup
    assert find_disagreements(mutant(dataset), scan, queries), f"{mutant.__name__} slipped through"


def test_correct_engine_passes_same_check(setup):
    dataset, scan, queries = setup
    assert find_disagreements(InvertedIndexEngine(dataset), scan, queries) == []
