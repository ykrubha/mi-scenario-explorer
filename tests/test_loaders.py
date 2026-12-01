"""Data contract: loaders filter, de-duplicate, assign dense IDs and report what they dropped."""

import json

import pytest

from scenario_explorer.loaders import FarsLoader, MtcfLoader, load_dataset, load_sources
from scenario_explorer.records import CrashRecord, Dataset
from scenario_explorer.schema import UNKNOWN


@pytest.fixture
def fars(fixtures_dir):
    loader = FarsLoader(fixtures_dir / "fars", state="26")
    dataset, reports, duplicates = load_dataset([loader])
    return dataset, reports[0], duplicates


@pytest.fixture
def mtcf(fixtures_dir):
    loader = MtcfLoader(fixtures_dir / "mtcf_sample.csv")
    dataset, reports, duplicates = load_dataset([loader])
    return dataset, reports[0], duplicates


def test_fars_keeps_only_michigan(fars):
    dataset, report, _ = fars
    assert report.rows_read == 12
    assert report.rows_filtered == 2          # the two Ohio crashes
    assert all(r.source_key.startswith("fars:") for r in dataset)
    assert {dict(r.raw)["STATE"] for r in dataset} == {"26"}


def test_fars_keeps_all_states_by_default_with_state_and_region(fixtures_dir):
    dataset, _, _ = load_dataset([FarsLoader(fixtures_dir / "fars")])
    assert len(dataset) == 11
    by_key = {r.source_key: r for r in dataset}
    assert (by_key["fars:2021:390001"].state, by_key["fars:2021:390001"].region) == ("39", "midwest")
    assert (by_key["fars:2021:260001"].state, by_key["fars:2021:260001"].region) == ("26", "midwest")
    assert all(r.weight == 1.0 for r in dataset)   # FARS is a census: each row is one crash


def test_fars_duplicate_dropped_but_same_case_number_in_other_year_kept(fars):
    dataset, _, duplicates = fars
    assert duplicates == 1
    keys = [r.source_key for r in dataset]
    assert len(keys) == len(set(keys)) == 9
    assert "fars:2021:260001" in keys and "fars:2022:260001" in keys


def test_ids_are_dense_and_match_positions(fars):
    dataset, _, _ = fars
    assert [r.record_id for r in dataset] == list(range(len(dataset)))
    assert dataset[4].source_key == "fars:2021:260005"


def test_fars_record_decoded(fars):
    dataset, _, _ = fars
    r = dataset[0]   # 260001 / 2021: rain, dark-lighted, urban interstate, Saturday 22:00
    assert (r.weather, r.lighting, r.area, r.road_class) == ("rain", "dark_lighted", "urban", "interstate_freeway")
    assert (r.hour, r.time_of_day, r.day_type, r.severity, r.fatalities) == (22, "evening", "weekend", "fatal", 1)


def test_fars_unknown_codes_become_unknown_and_are_reported(fars):
    dataset, report, _ = fars
    all_unknown = dataset[3]  # 260004: codes 99/9
    for attribute in ("weather", "lighting", "area", "road_class", "time_of_day"):
        assert all_unknown.value(attribute) == UNKNOWN
    assert dataset[8].weather == UNKNOWN          # code 13 is not in the table
    assert report.unmapped_codes[("weather", "13")] == 1


def test_fars_missing_required_column(tmp_path):
    (tmp_path / "accident.csv").write_text("STATE,YEAR\n26,2021\n")
    with pytest.raises(ValueError, match="ST_CASE"):
        list(FarsLoader(tmp_path).drafts())


def test_fars_missing_optional_column_reported(tmp_path):
    (tmp_path / "accident.csv").write_text("STATE,ST_CASE,YEAR,WEATHER\n26,1,2021,2\n")
    dataset, reports, _ = load_dataset([FarsLoader(tmp_path)])
    assert dataset[0].weather == "rain" and dataset[0].road_class == UNKNOWN
    assert "road_class" in reports[0].missing_columns


def test_fars_no_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        FarsLoader(tmp_path).files()


def test_mtcf_header_aliases_resolved(fixtures_dir):
    cols = MtcfLoader(fixtures_dir / "mtcf_sample.csv").resolve_columns(
        ["Crash Instance", "Crash Year", "Time of Day", "Day of Week", "Weather Conditions (2016+)",
         "Lighting Conditions", "Rural/Urban Area", "Highway Class", "Worst Injury in Crash", "County"])
    assert cols["weather"] == "Weather Conditions (2016+)"
    assert cols["severity"] == "Worst Injury in Crash"
    assert cols["hour"] == "Time of Day"
    assert cols["day_type"] == "Day of Week"   # not grabbed by "time"/"hour" aliases


def test_mtcf_records(mtcf):
    dataset, report, duplicates = mtcf
    assert duplicates == 1 and report.rows_rejected == 1   # repeated crash; row with no year
    assert len(dataset) == 7
    first = dataset[0]
    assert (first.weather, first.lighting, first.severity, first.hour, first.day_type) == (
        "rain", "dark_lighted", "fatal", 23, "weekend")
    by_key = {r.source_key: r for r in dataset}
    assert by_key["mtcf:2023:2023000007"].severity == "minor"   # Non-incapacitating
    assert by_key["mtcf:2023:2023000004"].time_of_day == UNKNOWN
    assert by_key["mtcf:2023:2023000005"].weather == UNKNOWN
    assert by_key["mtcf:2023:2023000005"].area == UNKNOWN


def test_mtcf_column_override(tmp_path):
    path = tmp_path / "export.csv"
    path.write_text("ID,Yr,Wx,Sev\nA1,2022,Snow,Fatal\n")
    mapping = tmp_path / "cols.json"
    mapping.write_text(json.dumps({"key": "ID", "year": "Yr", "weather": "Wx", "severity": "Sev"}))
    dataset, reports, _ = load_dataset([MtcfLoader(path, columns=mapping)])
    assert dataset[0].source_key == "mtcf:2022:A1" and dataset[0].weather == "snow"
    assert "lighting" in reports[0].missing_columns


def test_mtcf_bad_override(tmp_path):
    path = tmp_path / "export.csv"
    path.write_text("ID,Yr\nA1,2022\n")
    with pytest.raises(ValueError, match="not in file"):
        list(MtcfLoader(path, columns={"weather": "Nope"}).drafts())


def test_combined_sources_keep_ids_dense(fixtures_dir):
    dataset, reports, duplicates = load_sources([fixtures_dir / "fars"], [fixtures_dir / "mtcf_sample.csv"],
                                                state="26")
    assert len(dataset) == 16 and duplicates == 2 and len(reports) == 2
    assert [r.record_id for r in dataset] == list(range(16))
    assert dataset.sources() == {"fars", "mtcf"}


def test_load_sources_requires_input():
    with pytest.raises(ValueError):
        load_sources([], [])


# ---- record / dataset invariants

def _draft(**kw):
    base = dict(source_key="k", source="fars", year="2021", weather="rain", lighting="daylight", area="urban",
                road_class="local", time_of_day="midday", day_type="weekday", severity="fatal")
    base.update(kw)
    return base


def test_record_rejects_non_canonical_values():
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(weather="Rain"))
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(year="21"))
    with pytest.raises(ValueError):
        CrashRecord(record_id=-1, **_draft())
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(hour=24))


def test_dataset_rejects_gaps_and_duplicate_keys():
    a = CrashRecord(record_id=0, **_draft(source_key="a"))
    b = CrashRecord(record_id=2, **_draft(source_key="b"))
    with pytest.raises(ValueError):
        Dataset([a, b])
    with pytest.raises(ValueError):
        Dataset([a, CrashRecord(record_id=1, **_draft(source_key="a"))])


def test_dataset_lookup_and_prefix():
    dataset, _ = Dataset.build([_draft(source_key=str(i)) for i in range(5)])
    assert dataset[4].source_key == "4"
    with pytest.raises(KeyError):
        dataset[5]
    with pytest.raises(KeyError):
        dataset[-1]           # negative indexing would silently return the last record
    assert len(dataset.prefix(3)) == 3


def test_real_mtcf_export_format(fixtures_dir):
    """First rows of an actual MTCF List export: title line + blank line before the header."""
    dataset, reports, _ = load_dataset([MtcfLoader(fixtures_dir / "mtcf_real_format.csv")])
    report = reports[0]
    assert len(dataset) == 5 and report.rows_rejected == 0
    first = dataset[0]
    assert first.source_key == "mtcf:2023:2023413"
    assert (first.road_class, first.area, first.lighting, first.severity) == ("arterial", "urban", "daylight", "none")
    assert (first.hour, first.day_type) == (16, "weekday")
    # The export used the 2004-2015 weather column, which is blank for 2023: flagged, not guessed.
    assert all(r.weather == UNKNOWN for r in dataset)
    assert any("2016+" in w for w in report.warnings)


@pytest.mark.parametrize("raw, expected", [
    ("Interstate Route", "interstate_freeway"), ("Interstate Business Loop or Spur", "arterial"),
    ("US Route", "arterial"), ("US Business Route", "arterial"), ("Michigan Route", "arterial"),
    ("County Road, City Street, or Unknown", "local"),
])
def test_mtcf_highway_class(raw, expected):
    from scenario_explorer.normalize import text_road_class
    assert text_road_class(raw) == expected


def test_noon_is_hour_12():
    from scenario_explorer.normalize import parse_hour
    assert parse_hour("12:00 Noon - 12:59 PM") == 12


# ---- CRSS

@pytest.fixture
def crss(fixtures_dir):
    from scenario_explorer.loaders import CrssLoader
    dataset, reports, duplicates = load_dataset([CrssLoader(fixtures_dir / "crss")])
    return dataset, reports[0], duplicates


def test_crss_rows_weights_and_rejections(crss):
    dataset, report, duplicates = crss
    assert report.rows_read == 9 and report.rows_rejected == 1     # zero-weight row
    assert duplicates == 1 and len(dataset) == 7
    by_key = {r.source_key: r for r in dataset}
    first = by_key["crss:2021:202100001"]
    assert (first.weather, first.lighting, first.area, first.road_class, first.severity) == (
        "rain", "dark_unlighted", "rural", "non_interstate", "fatal")
    assert (first.region, first.state, first.weight, first.time_of_day, first.day_type) == (
        "midwest", UNKNOWN, 12.5, "evening", "weekend")
    assert by_key["crss:2021:202100002"].road_class == "interstate_freeway"


def test_crss_severity_codes(crss):
    dataset, _, _ = crss
    sev = {r.source_key.rsplit(":", 1)[1]: r.severity for r in dataset}
    assert sev["202100003"] == "serious" and sev["202200001"] == "possible"
    assert sev["202100005"] == UNKNOWN      # 5 = injured, severity unknown: not guessed
    assert sev["202100004"] == UNKNOWN


def test_crss_unknown_codes(crss):
    dataset, report, _ = crss
    r = {x.source_key: x for x in dataset}["crss:2021:202100004"]
    assert (r.weather, r.lighting, r.road_class, r.time_of_day) == (UNKNOWN,) * 4
    assert report.unknown_counts["severity"] == 2


def test_record_rejects_bad_weight_and_state():
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(weight=0))
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(state="MI"))
    with pytest.raises(ValueError):
        CrashRecord(record_id=0, **_draft(region="great_lakes"))


def test_load_sources_with_crss(fixtures_dir):
    dataset, reports, _ = load_sources([fixtures_dir / "fars"], crss=[fixtures_dir / "crss"])
    assert dataset.sources() == {"fars", "crss"} and len(dataset) == 11 + 7


@pytest.mark.parametrize("loader_name", ["fars", "crss"])
def test_files_with_byte_order_mark(tmp_path, loader_name):
    """NHTSA CSVs from 2021 on start with a UTF-8 BOM; the first column must still be found."""
    from scenario_explorer.loaders import CrssLoader
    folder = tmp_path / "2021"
    folder.mkdir()
    if loader_name == "fars":
        text = "STATE,ST_CASE,YEAR,WEATHER\n26,260001,2021,2\n"
        loader = FarsLoader(tmp_path)
    else:
        text = "CASENUM,YEAR,WEATHER,WEIGHT,MAX_SEV\n202100001,2021,2,10.5,3\n"
        loader = CrssLoader(tmp_path)
    (folder / "accident.csv").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    dataset, _, _ = load_dataset([loader])
    assert len(dataset) == 1 and dataset[0].weather == "rain"
