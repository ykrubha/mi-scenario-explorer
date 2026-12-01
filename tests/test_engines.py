"""Engine contract: the index returns exactly what the full scan returns, at the promised cost.

The falsification line in SPEC.md is checked here: if the inverted index ever
returns a different ID set from the brute-force scan for the same query, the
index contract is broken.
"""

import pytest

from scenario_explorer.engines import FullScanEngine, InvertedIndexEngine, make_engine
from scenario_explorer.loaders import load_sources
from scenario_explorer.query import Query
from scenario_explorer.schema import ATTRIBUTES, CLOSED_VOCAB, UNKNOWN
from scenario_explorer.verify import find_disagreements, random_queries

from .conftest import make_dataset


@pytest.fixture(scope="module")
def engines():
    dataset = make_dataset(3000, seed=507)
    return dataset, FullScanEngine(dataset), InvertedIndexEngine(dataset)


# ---------------------------------------------------------------- equivalence

def test_random_queries_agree(engines):
    dataset, scan, index = engines
    queries = random_queries(dataset, 1500, seed=1)
    assert find_disagreements(index, scan, queries) == []


@pytest.mark.parametrize("seed", range(5))
def test_agree_on_differently_shaped_datasets(seed):
    dataset = make_dataset(200 + 300 * seed, seed=seed)
    scan, index = FullScanEngine(dataset), InvertedIndexEngine(dataset)
    assert find_disagreements(index, scan, random_queries(dataset, 300, seed=seed)) == []


def test_agree_on_real_format_fixtures(fixtures_dir):
    dataset, _, _ = load_sources([fixtures_dir / "fars"], [fixtures_dir / "mtcf_sample.csv"])
    scan, index = FullScanEngine(dataset), InvertedIndexEngine(dataset)
    exhaustive = [Query.of({a: v}) for a in CLOSED_VOCAB for v in CLOSED_VOCAB[a]]
    assert find_disagreements(index, scan, exhaustive + random_queries(dataset, 500, seed=3)) == []


def test_every_single_value_query_on_random_data(engines):
    dataset, scan, index = engines
    for attribute, vocab in CLOSED_VOCAB.items():
        for value in vocab:
            q = Query.of({attribute: value})
            assert index.query(q) == scan.query(q), q.describe()


# ---------------------------------------------------------------- edge cases

def test_empty_query_returns_everything(engines):
    dataset, scan, index = engines
    assert index.query(Query()) == scan.query(Query()) == frozenset(range(len(dataset)))


def test_value_with_no_records_returns_empty(fixtures_dir):
    dataset, _, _ = load_sources([fixtures_dir / "fars"])
    index = InvertedIndexEngine(dataset)
    q = Query.of(weather="sleet_hail")           # valid value, absent from the fixture
    assert index.query(q) == frozenset() == FullScanEngine(dataset).query(q)


def test_unknown_is_not_a_wildcard(fixtures_dir):
    dataset, _, _ = load_sources([fixtures_dir / "fars"])
    index = InvertedIndexEngine(dataset)
    unknown_weather = {r.record_id for r in dataset if r.weather == UNKNOWN}
    assert unknown_weather                         # fixture has some
    assert not unknown_weather & index.query(Query.of(weather="rain"))
    assert index.query(Query.of(weather=UNKNOWN)) == unknown_weather


def test_or_within_attribute_is_union(engines):
    _, _, index = engines
    rain, snow = index.query(Query.of(weather="rain")), index.query(Query.of(weather="snow"))
    assert index.query(Query.of(weather=["rain", "snow"])) == rain | snow


def test_and_across_attributes_is_intersection(engines):
    _, _, index = engines
    a, b = index.query(Query.of(weather="rain")), index.query(Query.of(area="rural"))
    assert index.query(Query.of(weather="rain", area="rural")) == a & b


def test_record_zero_can_be_returned(engines):
    dataset, _, index = engines
    r0 = dataset[0]
    q = Query.of({a: r0.value(a) for a in ATTRIBUTES})
    assert index.query(q) == FullScanEngine(dataset).query(q) and 0 in index.query(q)


def test_contradictory_query_is_empty(engines):
    _, _, index = engines
    rain = index.query(Query.of(weather="rain"))
    snow = index.query(Query.of(weather="snow"))
    assert not (rain & snow)


def test_empty_dataset():
    dataset = make_dataset(0)
    assert InvertedIndexEngine(dataset).query(Query.of(weather="rain")) == frozenset()
    assert InvertedIndexEngine(dataset).query(Query()) == frozenset()


# ---------------------------------------------------------------- invariants

def test_postings_partition_the_ids(engines):
    _, _, index = engines
    index.check_invariants()


def test_queries_do_not_mutate_the_index(engines):
    dataset, _, index = engines
    before = {a: {v: len(ids) for v, ids in by.items()} for a, by in index.postings.items()}
    for q in random_queries(dataset, 300, seed=9):
        index.query(q)
    after = {a: {v: len(ids) for v, ids in by.items()} for a, by in index.postings.items()}
    assert before == after
    index.check_invariants()


def test_results_are_immutable(engines):
    _, _, index = engines
    result = index.query(Query.of(weather="rain"))
    with pytest.raises(AttributeError):
        result.add(-1)


# ---------------------------------------------------------------- cost model

def test_plan_is_sorted_smallest_first(engines):
    dataset, _, index = engines
    for q in random_queries(dataset, 200, seed=4):
        sizes = [size for _, size in index.plan(q)]
        assert sizes == sorted(sizes)


def test_intersection_work_bounded_by_smallest_set(engines):
    """Each step touches at most |running result| <= |smallest| elements, so work <= (k-1)*|smallest|."""
    dataset, _, index = engines
    for q in random_queries(dataset, 300, seed=5):
        index.query(q)
        stats = index.last_stats
        if stats.candidate_sizes:
            smallest = stats.candidate_sizes[0]
            assert stats.candidate_sizes == tuple(sorted(stats.candidate_sizes))
            assert stats.elements_examined <= (len(stats.candidate_sizes) - 1) * smallest


def test_early_exit_when_smallest_set_is_empty(fixtures_dir):
    dataset, _, _ = load_sources([fixtures_dir / "fars"])
    index = InvertedIndexEngine(dataset)
    index.query(Query.of(weather="sleet_hail", area="urban", lighting="daylight"))
    assert index.last_stats.early_exit and index.last_stats.elements_examined == 0


def test_rare_condition_costs_less_than_scan(engines):
    """A selective query touches far fewer elements than the n records a scan tests."""
    dataset, scan, index = engines
    rare = min(CLOSED_VOCAB["weather"], key=lambda v: len(index.postings["weather"].get(v, ())))
    q = Query.of(weather=rare, area="urban", day_type="weekday")
    index.query(q)
    scan.query(q)
    assert scan.last_stats.records_tested == len(dataset)
    assert index.last_stats.elements_examined <= 2 * index.last_stats.candidate_sizes[0] < len(dataset) // 10


def test_make_engine():
    dataset = make_dataset(10)
    assert make_engine("index", dataset).name == "inverted_index"
    assert make_engine("scan", dataset).name == "full_scan"
    with pytest.raises(ValueError):
        make_engine("btree", dataset)
