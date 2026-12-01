"""Shared fixtures: a seeded random dataset with skewed value frequencies, and the fixture CSVs."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from scenario_explorer.records import Dataset
from scenario_explorer.schema import CLOSED_VOCAB, SCENARIO_ATTRIBUTES

FIXTURES = Path(__file__).parent / "fixtures"


def make_dataset(n: int, seed: int = 0, weighted: bool = False) -> Dataset:
    """Random records with Zipf-like skew so some values are rare and some common.

    Synthetic data is used ONLY to exercise the engines' contract on many shapes
    of input; it never feeds a result reported in SPEC.md.
    """
    rng = random.Random(seed)
    weights = {}
    for attribute in SCENARIO_ATTRIBUTES + ("severity",):
        vocab = CLOSED_VOCAB[attribute]
        weights[attribute] = [1 / (i + 1) ** 1.3 for i in range(len(vocab))]
    drafts = []
    for i in range(n):
        draft = {a: rng.choices(CLOSED_VOCAB[a], weights[a])[0] for a in weights}
        draft.update(source_key=f"synthetic:{i}", source=rng.choice(["fars", "crss", "mtcf"]),
                     year=str(rng.choice([2019, 2020, 2021, 2022])),
                     region=rng.choice(["northeast", "midwest", "south", "west", "unknown"]),
                     state=rng.choice(["26", "39", "06", "unknown"]),
                     weight=round(rng.uniform(5, 500), 2) if weighted else 1.0,
                     fatalities=rng.choice([None, 1, 1, 2, 3]))
        drafts.append(draft)
    dataset, _ = Dataset.build(drafts)
    return dataset


@pytest.fixture(scope="session")
def random_dataset() -> Dataset:
    return make_dataset(3000, seed=507)


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES
