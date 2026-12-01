"""Interaction modes built on top of the engines.

* :func:`summarize`  -- one scenario: count, share, severity mix, KSI rate.
* :func:`compare`    -- two scenarios side by side.
* :func:`rank_scenarios` -- every 1- or 2-condition scenario ranked by an outcome
  metric, computed with posting-list intersections from the inverted index.
  :func:`rank_scenarios_bruteforce` is the one-pass group-by alternative, kept as
  the reference implementation for tests and as the comparison in SPEC.md.

Important limitation (repeated in SPEC.md): a KSI rate is the share of
*reported crashes in that scenario* that killed or seriously injured someone.
It is a severity measure, not crash risk; the data has no exposure (miles driven
in rain at night), so it cannot say how *likely* a crash is in a scenario.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations, product
from typing import Iterable

from .engines import InvertedIndexEngine
from .query import Query
from .records import Dataset
from .schema import CLOSED_VOCAB, KSI, SCENARIO_ATTRIBUTES, UNKNOWN

METRICS = ("ksi_rate", "deaths_per_crash", "count")
EXCLUDED_VALUES = frozenset({UNKNOWN, "other"})


def wilson_interval(successes: float, trials: float, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion (stable for small counts)."""
    if trials == 0:
        return (0.0, 0.0)
    return wilson_from_rate(successes / trials, trials, z)


def wilson_from_rate(p: float, trials: float, z: float = 1.96) -> tuple[float, float]:
    """Wilson interval for an observed rate ``p`` from ``trials`` records.

    For weighted CRSS data ``p`` is the weighted rate and ``trials`` the number of
    sample records, which ignores the CRSS design effect (clustering, strata):
    the interval is a rough lower bound on the true uncertainty (see SPEC.md).
    """
    if trials == 0:
        return (0.0, 0.0)
    denom = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass(frozen=True)
class ScenarioSummary:
    """One scenario's results. Counts are sample records; ``*_weight`` fields are
    weighted (estimated crashes), and every rate uses the weights."""

    query: Query
    count: int
    share_of_dataset: float
    severity_counts: dict[str, int]
    ksi: int
    known_severity: int
    deaths: int
    crashes_with_death_count: int
    example_ids: tuple[int, ...]
    estimated_crashes: float = 0.0
    ksi_weight: float = 0.0
    known_weight: float = 0.0

    @property
    def ksi_rate(self) -> float | None:
        """Weighted share of crashes with known severity that were fatal or serious; None if none known."""
        return self.ksi_weight / self.known_weight if self.known_weight else None

    @property
    def ksi_interval(self) -> tuple[float, float]:
        rate = self.ksi_rate
        return wilson_from_rate(rate, self.known_severity) if rate is not None else (0.0, 0.0)

    @property
    def deaths_per_crash(self) -> float | None:
        return self.deaths / self.crashes_with_death_count if self.crashes_with_death_count else None


def summarize_ids(dataset: Dataset, query: Query, ids: Iterable[int], examples: int = 10) -> ScenarioSummary:
    ids = sorted(ids)
    severity = Counter()
    deaths = with_deaths = 0
    total_w = ksi_w = known_w = 0.0
    for rid in ids:
        record = dataset[rid]
        severity[record.severity] += 1
        total_w += record.weight
        if record.severity != UNKNOWN:
            known_w += record.weight
            if record.severity in KSI:
                ksi_w += record.weight
        if record.fatalities is not None:
            deaths += record.fatalities
            with_deaths += 1
    known = sum(n for s, n in severity.items() if s != UNKNOWN)
    return ScenarioSummary(
        query=query,
        count=len(ids),
        share_of_dataset=len(ids) / len(dataset) if len(dataset) else 0.0,
        severity_counts=dict(severity),
        ksi=sum(severity[s] for s in KSI),
        known_severity=known,
        deaths=deaths,
        crashes_with_death_count=with_deaths,
        example_ids=tuple(ids[:examples]),
        estimated_crashes=total_w,
        ksi_weight=ksi_w,
        known_weight=known_w,
    )


def summarize(engine, query: Query, examples: int = 10) -> ScenarioSummary:
    """Run ``query`` on any engine and summarise the matching crashes."""
    return summarize_ids(engine.dataset, query, engine.query(query), examples)


def compare(engine, a: Query, b: Query) -> tuple[ScenarioSummary, ScenarioSummary]:
    return summarize(engine, a), summarize(engine, b)


def overlap_warning(engine, query: Query) -> str | None:
    """Fatal crashes are in FARS and also in CRSS/MTCF, so mixing sources double-counts them."""
    if "source" in query.as_dict():
        return None
    sources = engine.dataset.sources()
    if len(sources) > 1:
        severity_source = "crss" if "crss" in sources else "mtcf"
        return (f"{', '.join(sorted(sources))} are loaded together and fatal crashes appear in more than one; "
                f"add source={severity_source} for severity rates or source=fars for deaths per crash")
    return None


def distribution(engine, attribute: str, within: Query | None = None) -> dict[str, int]:
    """Value counts of ``attribute`` among crashes matching ``within`` (all if None)."""
    ids = engine.query(within or Query())
    counts = Counter(engine.dataset[rid].value(attribute) for rid in ids)
    return dict(counts.most_common())


# ---------------------------------------------------------------- ranking

@dataclass(frozen=True)
class RankedScenario:
    query: Query
    support: int
    metric: str
    value: float
    baseline: float
    low: float | None = None   # Wilson bounds for ksi_rate
    high: float | None = None

    @property
    def lift(self) -> float | None:
        return self.value / self.baseline if self.baseline else None


def _metric(index: InvertedIndexEngine, metric: str, ids: frozenset[int], ksi_ids: frozenset[int],
            known_ids: frozenset[int]) -> tuple[float | None, float | None, float | None]:
    dataset = index.dataset
    if metric == "count":
        return float(len(ids)), None, None
    if metric == "ksi_rate":
        known = ids & known_ids
        if not known:
            return None, None, None
        rate = index.weight_of(ids & ksi_ids) / index.weight_of(known)
        low, high = wilson_from_rate(rate, len(known))
        return rate, low, high
    if metric == "deaths_per_crash":
        values = [dataset[r].fatalities for r in ids if dataset[r].fatalities is not None]
        return (sum(values) / len(values), None, None) if values else (None, None, None)
    raise ValueError(f"unknown metric {metric!r}; choose from {METRICS}")


def _scenario_values(attribute: str) -> list[str]:
    return [v for v in CLOSED_VOCAB[attribute] if v not in EXCLUDED_VALUES]


def rank_scenarios(
    index: InvertedIndexEngine,
    metric: str = "ksi_rate",
    min_support: int = 100,
    max_conditions: int = 2,
    within: Query | None = None,
    attributes: Iterable[str] = SCENARIO_ATTRIBUTES,
    top: int | None = 20,
) -> list[RankedScenario]:
    """Rank every scenario of 1..max_conditions scenario attributes by ``metric``.

    Scenarios with fewer than ``min_support`` crashes are skipped, as are the
    values ``unknown`` and ``other``. Ties break by support (desc), then by the
    query text, so the order is deterministic. ``within`` restricts the
    population (e.g. ``source=mtcf``) and is also the baseline for ``lift``.
    """
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}; choose from {METRICS}")
    dataset = index.dataset
    population = index.query(within or Query())
    sev = index.postings["severity"]
    ksi_ids = frozenset().union(*(sev.get(s, frozenset()) for s in KSI)) & population
    known_ids = population - sev.get(UNKNOWN, frozenset())
    baseline, _, _ = _metric(index, metric, population, ksi_ids, known_ids)
    if metric == "count":
        baseline = float(len(population))

    results: list[RankedScenario] = []
    attributes = list(attributes)
    for size in range(1, max_conditions + 1):
        for attrs in combinations(attributes, size):
            for values in product(*(_scenario_values(a) for a in attrs)):
                ids = population
                for attribute, val in sorted(zip(attrs, values),
                                             key=lambda av: len(index.postings[av[0]].get(av[1], ()))):
                    ids = ids & index.postings[attribute].get(val, frozenset())
                    if len(ids) < min_support:
                        break
                if len(ids) < min_support:
                    continue
                score, low, high = _metric(index, metric, ids, ksi_ids, known_ids)
                if score is None:
                    continue
                results.append(RankedScenario(Query.of(dict(zip(attrs, values))), len(ids),
                                              metric, score, baseline or 0.0, low, high))
    results.sort(key=lambda r: (-r.value, -r.support, r.query.describe()))
    return results[:top] if top else results


def rank_scenarios_bruteforce(
    dataset: Dataset,
    metric: str = "ksi_rate",
    min_support: int = 100,
    max_conditions: int = 2,
    within: Query | None = None,
    attributes: Iterable[str] = SCENARIO_ATTRIBUTES,
    top: int | None = 20,
) -> list[RankedScenario]:
    """Same contract as :func:`rank_scenarios`, by a single group-by pass: O(n * C)."""
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}; choose from {METRICS}")
    attributes = list(attributes)
    within = within or Query()
    support = Counter()
    known = Counter()
    ksi = Counter()
    deaths = defaultdict(lambda: [0, 0])
    pop = pop_deaths = pop_with = 0
    pop_known = pop_ksi = 0.0
    known_n = Counter()
    combos = [c for size in range(1, max_conditions + 1) for c in combinations(attributes, size)]
    for record in dataset:
        if not within.matches(record):
            continue
        pop += 1
        w = record.weight
        is_known = record.severity != UNKNOWN
        pop_known += w * is_known
        pop_ksi += w * record.is_ksi
        if record.fatalities is not None:
            pop_deaths += record.fatalities
            pop_with += 1
        for attrs in combos:
            vals = tuple(record.value(a) for a in attrs)
            if any(v in EXCLUDED_VALUES for v in vals):
                continue
            key = (attrs, vals)
            support[key] += 1
            known[key] += w * is_known
            known_n[key] += is_known
            ksi[key] += w * record.is_ksi
            if record.fatalities is not None:
                deaths[key][0] += record.fatalities
                deaths[key][1] += 1
    if metric == "ksi_rate":
        baseline = pop_ksi / pop_known if pop_known else 0.0
    elif metric == "deaths_per_crash":
        baseline = pop_deaths / pop_with if pop_with else 0.0
    else:
        baseline = float(pop)
    results = []
    for key, n in support.items():
        if n < min_support:
            continue
        attrs, vals = key
        low = high = None
        if metric == "count":
            value = float(n)
        elif metric == "ksi_rate":
            if not known[key]:
                continue
            value = ksi[key] / known[key]
            low, high = wilson_from_rate(value, known_n[key])
        else:
            if not deaths[key][1]:
                continue
            value = deaths[key][0] / deaths[key][1]
        results.append(RankedScenario(Query.of(dict(zip(attrs, vals))), n, metric, value, baseline, low, high))
    results.sort(key=lambda r: (-r.value, -r.support, r.query.describe()))
    return results[:top] if top else results


# ---------------------------------------------------------------- facets (drill-down)

def facet_counts(index: InvertedIndexEngine, query: Query,
                 attributes: Iterable[str] = SCENARIO_ATTRIBUTES + ("severity",)) -> dict[str, dict[str, int]]:
    """For each attribute, how many of the query's matches have each value.

    This is what powers interactive drill-down: before the user adds a filter,
    show how many crashes every possible next filter would leave. With the index
    it costs one query plus, per attribute value, an intersection whose cost is
    min(|matches|, |posting|), i.e. bounded by (#values) * |matches|. Zero counts
    are omitted.
    """
    matches = index.query(query)
    out = {}
    for attribute in attributes:
        counts = {}
        for value, posting in index.postings[attribute].items():
            n = len(matches & posting)
            if n:
                counts[value] = n
        out[attribute] = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    return out


def facet_counts_scan(dataset: Dataset, query: Query,
                      attributes: Iterable[str] = SCENARIO_ATTRIBUTES + ("severity",)) -> dict[str, dict[str, int]]:
    """Reference implementation: one full pass, O(n * a)."""
    attributes = list(attributes)
    counters = {a: Counter() for a in attributes}
    for record in dataset:
        if query.matches(record):
            for attribute in attributes:
                counters[attribute][record.value(attribute)] += 1
    return {a: dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))) for a, c in counters.items()}
