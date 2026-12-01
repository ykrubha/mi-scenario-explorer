"""Query contract: validation, parsing, and the reference meaning of a match."""

import pytest

from scenario_explorer.query import Query


def test_parse_and_describe():
    q = Query.parse("weather=rain|snow lighting=dark_unlighted")
    assert q.as_dict() == {"weather": frozenset({"rain", "snow"}), "lighting": frozenset({"dark_unlighted"})}
    assert q.describe() == "lighting=dark_unlighted AND weather=rain|snow"


def test_parse_separators_and_case():
    assert Query.parse("Weather=RAIN; area=rural,") == Query.of(weather="rain", area="rural")


def test_equal_queries_hash_equal_regardless_of_order():
    a = Query.of({"weather": ["rain", "snow"], "area": "rural"})
    b = Query.of({"area": ["rural"], "weather": ["snow", "rain"]})
    assert a == b and hash(a) == hash(b)


@pytest.mark.parametrize("text", [
    "colour=red",               # unknown attribute
    "weather=Rainy",            # value not in vocabulary
    "weather=",                 # empty value set
    "weather=rain weather=snow",  # repeated attribute
    "rain",                     # no '='
    "year=21",                  # open attribute still validated
])
def test_invalid_queries_rejected(text):
    with pytest.raises(ValueError):
        Query.parse(text)


def test_empty_query_describes_all():
    assert Query().describe() == "all crashes" and len(Query()) == 0


def test_with_condition_replaces():
    q = Query.of(weather="rain").with_condition("weather", ["snow"]).with_condition("area", "rural")
    assert q == Query.of(weather="snow", area="rural")
