"""Interaction modes: summary, comparison, facets and ranking return the right numbers."""

import pytest

from scenario_explorer import analysis
from scenario_explorer.engines import FullScanEngine, InvertedIndexEngine
from scenario_explorer.loaders import load_sources
from scenario_explorer.query import Query
from scenario_explorer.schema import KSI, UNKNOWN

from .conftest import make_dataset


@pytest.fixture(scope="module")
def index():
    return InvertedIndexEngine(make_dataset(4000, seed=21))


def _ksi_by_hand(dataset, ids):
    known = [dataset[i] for i in ids if dataset[i].severity != UNKNOWN]
    return sum(r.severity in KSI for r in known) / len(known)


def test_summary_counts_match_hand_computation(index):
    q = Query.of(weather="rain", area="rural")
    s = analysis.summarize(index, q)
    ids = [r.record_id for r in index.dataset if q.matches(r)]
    assert s.count == len(ids)
    assert s.share_of_dataset == pytest.approx(len(ids) / len(index.dataset))
    assert sum(s.severity_counts.values()) == s.count
    assert s.ksi_rate == pytest.approx(_ksi_by_hand(index.dataset, ids))
    assert s.example_ids == tuple(sorted(ids)[:10])
    low, high = s.ksi_interval
    assert low <= s.ksi_rate <= high


def test_ksi_rate_on_mtcf_fixture(fixtures_dir):
    dataset, _, _ = load_sources([], [fixtures_dir / "mtcf_sample.csv"])
    s = analysis.summarize(InvertedIndexEngine(dataset), Query())
    # 7 MTCF crashes: K, A, B, C, O, O, B(non-incapacitating) -> 2 KSI out of 7 known
    assert (s.ksi, s.known_severity) == (2, 7)
    assert s.ksi_rate == pytest.approx(2 / 7)


def test_empty_scenario_summary(index):
    s = analysis.summarize(index, Query.of(year="1999"))
    assert s.count == 0
    assert s.ksi_rate is None and s.deaths_per_crash is None and s.example_ids == ()


def test_unknown_severity_excluded_from_denominator():
    from scenario_explorer.records import Dataset
    base = dict(source="mtcf", year="2022", weather="rain", lighting="daylight", area="urban",
                road_class="local", time_of_day="midday", day_type="weekday")
    severities = ["fatal", "none", UNKNOWN, UNKNOWN]
    dataset, _ = Dataset.build([dict(base, source_key=str(i), severity=s) for i, s in enumerate(severities)])
    s = analysis.summarize(InvertedIndexEngine(dataset), Query())
    assert (s.ksi, s.known_severity, s.count) == (1, 2, 4)
    assert s.ksi_rate == 0.5        # not 1/4: unknown outcomes are not counted as non-severe


def test_compare_returns_both(index):
    a, b = analysis.compare(index, Query.of(weather="rain"), Query.of(weather="clear"))
    assert a.query == Query.of(weather="rain") and b.query == Query.of(weather="clear")
    assert a.count == index.count(a.query) and b.count == index.count(b.query)


def test_facets_match_full_scan(index):
    for q in [Query(), Query.of(weather="snow"), Query.of(area="rural", lighting="dark_unlighted"),
              Query.of(weather=["rain", "fog"], day_type="weekend")]:
        assert analysis.facet_counts(index, q) == analysis.facet_counts_scan(index.dataset, q)


def test_facets_sum_to_match_count(index):
    q = Query.of(lighting="daylight")
    facets = analysis.facet_counts(index, q)
    for attribute, counts in facets.items():
        assert sum(counts.values()) == index.count(q), attribute


@pytest.mark.parametrize("metric", analysis.METRICS)
@pytest.mark.parametrize("within", [None, Query.of(source="mtcf")])
def test_index_ranking_equals_bruteforce(index, metric, within):
    fast = analysis.rank_scenarios(index, metric, min_support=60, within=within, top=None)
    slow = analysis.rank_scenarios_bruteforce(index.dataset, metric, min_support=60, within=within, top=None)
    assert [(r.query, r.support) for r in fast] == [(r.query, r.support) for r in slow]
    assert [r.value for r in fast] == pytest.approx([r.value for r in slow])
    assert fast[0].baseline == pytest.approx(slow[0].baseline)


def test_ranking_respects_min_support_and_order(index):
    ranked = analysis.rank_scenarios(index, "ksi_rate", min_support=150, top=None)
    assert ranked and all(r.support >= 150 for r in ranked)
    values = [r.value for r in ranked]
    assert values == sorted(values, reverse=True)
    for r in ranked:
        assert not ({UNKNOWN, "other"} & {v for vs in r.query.as_dict().values() for v in vs})


def test_ranking_value_is_correct_for_top_scenario(index):
    top = analysis.rank_scenarios(index, "ksi_rate", min_support=100, top=1)[0]
    ids = [r.record_id for r in index.dataset if top.query.matches(r)]
    assert top.support == len(ids)
    assert top.value == pytest.approx(_ksi_by_hand(index.dataset, ids))
    assert top.lift == pytest.approx(top.value / top.baseline)


def test_ranking_rejects_unknown_metric(index):
    with pytest.raises(ValueError):
        analysis.rank_scenarios(index, "risk")


def test_wilson_interval():
    assert analysis.wilson_interval(0, 0) == (0.0, 0.0)
    low, high = analysis.wilson_interval(5, 10)
    assert low < 0.5 < high
    assert analysis.wilson_interval(10, 10)[1] == pytest.approx(1.0)


def test_overlap_warning(fixtures_dir):
    dataset, _, _ = load_sources([fixtures_dir / "fars"], [fixtures_dir / "mtcf_sample.csv"])
    engine = FullScanEngine(dataset)
    assert analysis.overlap_warning(engine, Query.of(weather="rain"))
    assert analysis.overlap_warning(engine, Query.of(source="mtcf")) is None


def test_distribution(index):
    counts = analysis.distribution(index, "weather", Query.of(area="urban"))
    assert sum(counts.values()) == index.count(Query.of(area="urban"))


# ---- survey weights (CRSS)

@pytest.fixture(scope="module")
def weighted_index():
    return InvertedIndexEngine(make_dataset(4000, seed=31, weighted=True))


def test_weighted_ksi_rate_matches_hand_computation(weighted_index):
    q = Query.of(area="rural")
    s = analysis.summarize(weighted_index, q)
    rows = [r for r in weighted_index.dataset if q.matches(r)]
    known = [r for r in rows if r.severity != UNKNOWN]
    expected = sum(r.weight for r in known if r.severity in KSI) / sum(r.weight for r in known)
    assert s.ksi_rate == pytest.approx(expected)
    assert s.estimated_crashes == pytest.approx(sum(r.weight for r in rows))
    assert s.count == len(rows)                     # counts stay sample records


def test_weights_change_the_rate():
    """Discriminating: an unweighted implementation gives a different (wrong) answer here."""
    from scenario_explorer.records import Dataset
    base = dict(source="crss", year="2022", weather="rain", lighting="daylight", area="urban",
                road_class="local", time_of_day="midday", day_type="weekday")
    rows = [dict(base, source_key="a", severity="serious", weight=10.0),
            dict(base, source_key="b", severity="none", weight=990.0)]
    dataset, _ = Dataset.build(rows)
    s = analysis.summarize(InvertedIndexEngine(dataset), Query())
    assert s.ksi_rate == pytest.approx(0.01)        # not 0.5
    assert s.estimated_crashes == pytest.approx(1000)


@pytest.mark.parametrize("metric", ["ksi_rate", "count"])
def test_weighted_index_ranking_equals_bruteforce(weighted_index, metric):
    fast = analysis.rank_scenarios(weighted_index, metric, min_support=60, top=None)
    slow = analysis.rank_scenarios_bruteforce(weighted_index.dataset, metric, min_support=60, top=None)
    assert [(r.query, r.support) for r in fast] == [(r.query, r.support) for r in slow]
    assert [r.value for r in fast] == pytest.approx([r.value for r in slow])
    assert fast[0].baseline == pytest.approx(slow[0].baseline)
