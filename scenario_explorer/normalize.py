"""Map raw source codes and text onto the canonical vocabulary in ``schema``.

Two families of normalizers:

* ``fars_*``  take FARS numeric codes (as strings from the CSV) and use the
  code tables in the FARS Analytical User's Manual (2015+ layout).
* ``text_*``  take free-text labels such as Michigan Traffic Crash Facts
  exports ("Dark - unlighted", "Suspected minor injury (B)") and match keywords.
  Order of the checks matters: e.g. "non-incapacitating" contains
  "incapacitating", and "unlighted" contains "lighted".

Unrecognised codes map to ``unknown``; unrecognised non-empty text maps to
``other``. Blank, "unknown", "not reported", "uncoded" map to ``unknown``.
"""

from __future__ import annotations

import re

from .schema import TIME_OF_DAY_HOURS, UNKNOWN

# ---------------------------------------------------------------- FARS codes

FARS_WEATHER = {
    "1": "clear", "2": "rain", "3": "sleet_hail", "4": "snow", "5": "fog",
    "6": "wind", "7": "other", "8": "other", "10": "cloudy", "11": "snow",
    "12": "freezing_rain", "98": UNKNOWN, "99": UNKNOWN,
}
FARS_LIGHT = {
    "1": "daylight", "2": "dark_unlighted", "3": "dark_lighted", "4": "dawn_dusk",
    "5": "dawn_dusk", "6": "dark_unknown_lighting", "7": "other", "8": UNKNOWN, "9": UNKNOWN,
}
FARS_RUR_URB = {"1": "rural", "2": "urban", "6": UNKNOWN, "8": UNKNOWN, "9": UNKNOWN}
FARS_FUNC_SYS = {
    "1": "interstate_freeway", "2": "interstate_freeway", "3": "arterial", "4": "arterial",
    "5": "collector", "6": "collector", "7": "local",
    "96": UNKNOWN, "97": UNKNOWN, "98": UNKNOWN, "99": UNKNOWN,
}
# FARS DAY_WEEK: 1 = Sunday ... 7 = Saturday, 9 = unknown.
FARS_DAY_WEEK = {"1": "weekend", "7": "weekend", "2": "weekday", "3": "weekday",
                 "4": "weekday", "5": "weekday", "6": "weekday", "9": UNKNOWN}

# ---------------------------------------------------------------- CRSS codes
# CRSS shares WEATHER, LGT_COND, HOUR and DAY_WEEK codes with FARS.
CRSS_MAX_SEV = {  # KABCO; 5 = injured, severity unknown; 6 = died prior to crash
    "0": "none", "1": "possible", "2": "minor", "3": "serious", "4": "fatal",
    "5": UNKNOWN, "6": UNKNOWN, "8": UNKNOWN, "9": UNKNOWN,
}
CRSS_URBANICITY = {"1": "urban", "2": "rural"}
CRSS_INT_HWY = {"1": "interstate_freeway", "0": "non_interstate", "9": UNKNOWN}
CRSS_REGION = {"1": "northeast", "2": "midwest", "3": "south", "4": "west"}


def _code(raw: str | None) -> str:
    """'02' / ' 2' / '2.0' -> '2'; blank -> ''."""
    if raw is None:
        return ""
    raw = raw.strip()
    try:
        return str(int(float(raw)))
    except ValueError:
        return raw


def fars_lookup(table: dict[str, str], raw: str | None) -> str:
    return table.get(_code(raw), UNKNOWN)


def fars_hour(raw: str | None) -> int | None:
    code = _code(raw)
    if code.isdigit() and 0 <= int(code) <= 23:
        return int(code)
    return None  # 99 = unknown, 24/88 = not reported in older years


# ---------------------------------------------------------------- hours

def hour_bucket(hour: int | None) -> str:
    if hour is None:
        return UNKNOWN
    for bucket, hours in TIME_OF_DAY_HOURS.items():
        if hour in hours:
            return bucket
    return UNKNOWN


_TIME_RE = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?", re.IGNORECASE)


def parse_hour(raw: str | None) -> int | None:
    """Parse '13', '1:30 PM', '13:45', '12 AM', '1:00 PM - 1:59 PM', '0930'."""
    if raw is None:
        return None
    text = raw.strip()
    if not text or _is_missing_text(text):
        return None
    if text.isdigit() and len(text) in (3, 4):          # military time, e.g. 0930
        hour = int(text[:-2])
        return hour if 0 <= hour <= 23 else None
    match = _TIME_RE.match(text)
    if not match:
        return None
    hour = int(match.group(1))
    meridiem = (match.group(3) or "").lower().replace(".", "")
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    return hour if 0 <= hour <= 23 else None


# ---------------------------------------------------------------- free text

_MISSING = ("unknown", "not reported", "uncoded", "not stated", "n/a", "none reported")


def _is_missing_text(text: str) -> bool:
    t = text.strip().lower()
    return t == "" or any(t.startswith(m) for m in _MISSING) or t in {"-", "na", "nan", "?"}


def text_weather(raw: str | None) -> str:
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower()
    if "freezing" in t:
        return "freezing_rain"
    if "sleet" in t or "hail" in t:
        return "sleet_hail"
    if "snow" in t:
        return "snow"
    if "rain" in t:
        return "rain"
    if "fog" in t or "smog" in t or "smoke" in t:
        return "fog"
    if "wind" in t:
        return "wind"
    if "cloud" in t:
        return "cloudy"
    if "clear" in t:
        return "clear"
    return "other"


def text_lighting(raw: str | None) -> str:
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower()
    if "daylight" in t:
        return "daylight"
    if "dawn" in t or "dusk" in t:
        return "dawn_dusk"
    if "dark" in t:
        # "unlighted" / "not lighted" must be checked before "lighted".
        if "unlighted" in t or "not lighted" in t or "unlit" in t:
            return "dark_unlighted"
        if "unknown" in t:
            return "dark_unknown_lighting"
        if "lighted" in t or "lit" in t:
            return "dark_lighted"
        return "dark_unknown_lighting"
    return "other"


def text_severity(raw: str | None) -> str:
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower().strip()
    letter = re.search(r"\(([kabco])\)\s*$", t)
    if letter:
        return {"k": "fatal", "a": "serious", "b": "minor", "c": "possible", "o": "none"}[letter.group(1)]
    if t in {"k", "a", "b", "c", "o"}:
        return {"k": "fatal", "a": "serious", "b": "minor", "c": "possible", "o": "none"}[t]
    if "fatal" in t or "killed" in t:
        return "fatal"
    # "non-incapacitating" contains "incapacitating": check it first.
    if "non-incapacitating" in t or "nonincapacitating" in t or "minor" in t:
        return "minor"
    if "serious" in t or "incapacitating" in t:
        return "serious"
    if "possible" in t:
        return "possible"
    if "no injury" in t or "property damage" in t or "pdo" in t or t == "none":
        return "none"
    return UNKNOWN


def text_area(raw: str | None) -> str:
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower()
    if "rural" in t:
        return "rural"
    if "urban" in t:
        return "urban"
    return UNKNOWN


def text_road_class(raw: str | None) -> str:
    """Functional-class text, or MTCF "Highway Class" (a trunkline classification):

    * "Interstate Route"                            -> interstate_freeway
    * "Interstate Business Loop or Spur", "US Route", "US Business Route",
      "Michigan Route" (other state trunklines)    -> arterial
    * "County Road, City Street, or Unknown"         -> local  (non-trunkline roads)
    """
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower()
    if "business" in t and ("interstate" in t or "loop" in t or "spur" in t or t.startswith("us")):
        return "arterial"
    if "interstate" in t or "freeway" in t or "expressway" in t:
        return "interstate_freeway"
    if ("arterial" in t or "trunkline" in t or t.startswith("us ") or "us route" in t
            or "state route" in t or "michigan route" in t or t.startswith("m-")):
        return "arterial"
    if "county road" in t and "city street" in t:
        return "local"
    if "collector" in t:
        return "collector"
    if "local" in t or "city street" in t:
        return "local"
    return "other"


def text_day_type(raw: str | None) -> str:
    if raw is None or _is_missing_text(raw):
        return UNKNOWN
    t = raw.lower().strip()
    if t.startswith(("sat", "sun")):
        return "weekend"
    if t.startswith(("mon", "tue", "wed", "thu", "fri")):
        return "weekday"
    return UNKNOWN
