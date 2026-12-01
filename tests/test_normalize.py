"""Normalization contract: raw codes/text -> canonical vocabulary."""

import pytest

from scenario_explorer import normalize as nz
from scenario_explorer.schema import CLOSED_VOCAB, TIME_OF_DAY_HOURS, UNKNOWN


def test_time_buckets_cover_every_hour_exactly_once():
    hours = [h for r in TIME_OF_DAY_HOURS.values() for h in r]
    assert sorted(hours) == list(range(24))


@pytest.mark.parametrize("hour, bucket", [
    (0, "overnight"), (5, "overnight"), (6, "morning"), (9, "morning"), (10, "midday"),
    (15, "midday"), (16, "afternoon_rush"), (18, "afternoon_rush"), (19, "evening"),
    (23, "evening"), (None, UNKNOWN),
])
def test_hour_bucket_boundaries(hour, bucket):
    assert nz.hour_bucket(hour) == bucket


@pytest.mark.parametrize("raw, hour", [
    ("13", 13), ("0", 0), ("1:30 PM", 13), ("12:00 AM - 12:59 AM", 0), ("12 PM", 12),
    ("11:00 PM - 11:59 PM", 23), ("13:45", 13), ("0930", 9), ("Unknown", None), ("", None),
    ("25", None), ("13 PM", None),
])
def test_parse_hour(raw, hour):
    assert nz.parse_hour(raw) == hour


@pytest.mark.parametrize("raw, hour", [("0", 0), ("23", 23), ("99", None), ("24", None), (" 7", 7), ("", None)])
def test_fars_hour(raw, hour):
    assert nz.fars_hour(raw) == hour


def test_fars_tables_only_produce_canonical_values():
    for attribute, table in [("weather", nz.FARS_WEATHER), ("lighting", nz.FARS_LIGHT),
                             ("area", nz.FARS_RUR_URB), ("road_class", nz.FARS_FUNC_SYS),
                             ("day_type", nz.FARS_DAY_WEEK)]:
        assert set(table.values()) <= set(CLOSED_VOCAB[attribute]), attribute


@pytest.mark.parametrize("table, raw, expected", [
    (nz.FARS_WEATHER, "2", "rain"), (nz.FARS_WEATHER, "02", "rain"), (nz.FARS_WEATHER, "12", "freezing_rain"),
    (nz.FARS_WEATHER, "11", "snow"), (nz.FARS_WEATHER, "98", UNKNOWN), (nz.FARS_WEATHER, "99", UNKNOWN),
    (nz.FARS_WEATHER, "13", UNKNOWN),  # unmapped code is unknown, never silently "clear"
    (nz.FARS_LIGHT, "2", "dark_unlighted"), (nz.FARS_LIGHT, "3", "dark_lighted"),
    (nz.FARS_LIGHT, "5", "dawn_dusk"), (nz.FARS_FUNC_SYS, "2", "interstate_freeway"),
    (nz.FARS_FUNC_SYS, "96", UNKNOWN), (nz.FARS_DAY_WEEK, "1", "weekend"), (nz.FARS_DAY_WEEK, "7", "weekend"),
    (nz.FARS_DAY_WEEK, "2", "weekday"), (nz.FARS_RUR_URB, "6", UNKNOWN), (nz.FARS_WEATHER, None, UNKNOWN),
])
def test_fars_lookup(table, raw, expected):
    assert nz.fars_lookup(table, raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("Dark - unlighted", "dark_unlighted"),   # contains "lighted": order of checks matters
    ("Dark - not lighted", "dark_unlighted"),
    ("Dark - lighted", "dark_lighted"),
    ("Dark - unknown lighting", "dark_unknown_lighting"),
    ("Daylight", "daylight"), ("Dusk", "dawn_dusk"), ("Dawn", "dawn_dusk"),
    ("Unknown", UNKNOWN), ("", UNKNOWN), (None, UNKNOWN), ("Glare", "other"),
])
def test_text_lighting(raw, expected):
    assert nz.text_lighting(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("Fatal injury (K)", "fatal"), ("Suspected serious injury (A)", "serious"),
    ("Suspected minor injury (B)", "minor"), ("Possible injury (C)", "possible"),
    ("No injury (O)", "none"), ("Non-incapacitating injury", "minor"),  # not "serious"
    ("Incapacitating injury", "serious"), ("Property damage only", "none"),
    ("K", "fatal"), ("Unknown", UNKNOWN), ("", UNKNOWN), ("gibberish", UNKNOWN),
])
def test_text_severity(raw, expected):
    assert nz.text_severity(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("Freezing rain", "freezing_rain"),  # not plain "rain"
    ("Rain", "rain"), ("Snow", "snow"), ("Blowing snow", "snow"), ("Sleet/hail", "sleet_hail"),
    ("Fog, smog, smoke", "fog"), ("Severe crosswinds", "wind"), ("Cloudy", "cloudy"),
    ("Clear", "clear"), ("Uncoded & errors", UNKNOWN), ("Blowing sand", "other"), (None, UNKNOWN),
])
def test_text_weather(raw, expected):
    assert nz.text_weather(raw) == expected


@pytest.mark.parametrize("fn, raw, expected", [
    (nz.text_area, "Rural", "rural"), (nz.text_area, "Urban area", "urban"), (nz.text_area, "", UNKNOWN),
    (nz.text_road_class, "Interstate", "interstate_freeway"), (nz.text_road_class, "US route", "arterial"),
    (nz.text_road_class, "City street", "local"), (nz.text_road_class, "Gravel track", "other"),
    (nz.text_day_type, "Saturday", "weekend"), (nz.text_day_type, "Wed", "weekday"),
    (nz.text_day_type, "Unknown", UNKNOWN),
])
def test_other_text_normalizers(fn, raw, expected):
    assert fn(raw) == expected
