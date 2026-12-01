"""Canonical attribute vocabulary shared by every data source.

Every loader maps its raw codes or text onto these values, so a query such as
``weather=rain`` means the same thing whether the record came from FARS or from
Michigan Traffic Crash Facts (MTCF).

Design rules (these are part of the data contract in SPEC.md):

* ``unknown`` is an ordinary value, not a wildcard. A record whose weather was
  not reported does NOT match ``weather=rain``; it only matches ``weather=unknown``.
* Closed attributes have a fixed vocabulary; any other value is rejected.
* ``year`` (any four-digit year) and ``state`` (two-digit FIPS code, e.g. "26" =
  Michigan, or ``unknown``) are open attributes.
"""

from __future__ import annotations

UNKNOWN = "unknown"

CLOSED_VOCAB: dict[str, tuple[str, ...]] = {
    "weather": (
        "clear", "cloudy", "rain", "freezing_rain", "sleet_hail", "snow",
        "fog", "wind", "other", UNKNOWN,
    ),
    "lighting": (
        "daylight", "dawn_dusk", "dark_lighted", "dark_unlighted",
        "dark_unknown_lighting", "other", UNKNOWN,
    ),
    "area": ("urban", "rural", UNKNOWN),
    "road_class": ("interstate_freeway", "arterial", "collector", "local", "non_interstate", "other", UNKNOWN),
    "region": ("northeast", "midwest", "south", "west", UNKNOWN),
    "time_of_day": ("overnight", "morning", "midday", "afternoon_rush", "evening", UNKNOWN),
    "day_type": ("weekday", "weekend", UNKNOWN),
    "severity": ("fatal", "serious", "minor", "possible", "none", UNKNOWN),
    "source": ("fars", "crss", "mtcf"),
}

OPEN_ATTRIBUTES: tuple[str, ...] = ("year", "state")  # state = 2-digit FIPS code or "unknown"

ATTRIBUTES: tuple[str, ...] = tuple(CLOSED_VOCAB) + OPEN_ATTRIBUTES

# Attributes that describe the driving scenario (what a user filters on).
# ``severity`` is the outcome; ``source`` and ``year`` are bookkeeping.
SCENARIO_ATTRIBUTES: tuple[str, ...] = (
    "weather", "lighting", "area", "road_class", "time_of_day", "day_type",
)

# "Killed or seriously injured" (KSI), the standard traffic-safety outcome.
KSI = frozenset({"fatal", "serious"})

# Inclusive hour ranges for each time-of-day bucket. Together they cover 0..23
# exactly once (checked by tests/test_normalize.py).
TIME_OF_DAY_HOURS: dict[str, range] = {
    "overnight": range(0, 6),        # 00:00-05:59
    "morning": range(6, 10),         # 06:00-09:59 (includes morning rush)
    "midday": range(10, 16),         # 10:00-15:59
    "afternoon_rush": range(16, 19), # 16:00-18:59
    "evening": range(19, 24),        # 19:00-23:59
}


def is_valid_value(attribute: str, value: str) -> bool:
    """Return True if ``value`` is allowed for ``attribute``."""
    if attribute in CLOSED_VOCAB:
        return value in CLOSED_VOCAB[attribute]
    if attribute == "year":
        return len(value) == 4 and value.isdigit()
    if attribute == "state":
        return value == UNKNOWN or (len(value) == 2 and value.isdigit())
    return False


def values_for(attribute: str) -> tuple[str, ...]:
    """The fixed vocabulary of a closed attribute (raises for open ones)."""
    if attribute not in CLOSED_VOCAB:
        raise KeyError(f"{attribute!r} has no fixed vocabulary")
    return CLOSED_VOCAB[attribute]


# Census regions by state FIPS code (FARS has the state; CRSS only has the region).
_REGION_STATES = {
    "northeast": "09 23 25 33 44 50 34 36 42",
    "midwest": "17 18 26 39 55 19 20 27 29 31 38 46",
    "south": "10 11 12 13 24 37 45 51 54 01 21 28 47 05 22 40 48",
    "west": "04 08 16 30 32 35 49 56 02 06 15 41 53",
}
STATE_REGION: dict[str, str] = {fips: region for region, codes in _REGION_STATES.items() for fips in codes.split()}
MICHIGAN = "26"
