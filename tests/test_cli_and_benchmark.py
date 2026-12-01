"""End-to-end: the CLI runs on real-format files, and the benchmark writes its evidence."""

import csv

from scenario_explorer import benchmark
from scenario_explorer.cli import main
from scenario_explorer.query import Query

from .conftest import make_dataset


def _args(fixtures_dir):
    return ["--quiet", "--no-cache", "--fars", str(fixtures_dir / "fars"), "--mtcf", str(fixtures_dir / "mtcf_sample.csv")]


def test_cli_query(fixtures_dir, capsys):
    assert main(_args(fixtures_dir) + ["query", "weather=rain|snow source=mtcf"]) == 0
    out = capsys.readouterr().out
    assert "crashes: 2" in out


def test_cli_scan_and_index_agree(fixtures_dir, capsys):
    main(_args(fixtures_dir) + ["query", "area=rural", "--engine", "scan"])
    scan_out = capsys.readouterr().out.split("engine=")[0]
    main(_args(fixtures_dir) + ["query", "area=rural", "--engine", "index"])
    index_out = capsys.readouterr().out.split("engine=")[0]
    assert scan_out == index_out


def test_cli_other_modes(fixtures_dir, capsys):
    for command in (["compare", "weather=rain", "weather=clear"], ["record", "0"],
                    ["rank", "--min-support", "1"], ["stats", "--by", "weather"], ["check", "--queries", "100"]):
        assert main(_args(fixtures_dir) + command) == 0, command
    assert "OK: 100 random queries" in capsys.readouterr().out


def test_cli_reports_bad_input(fixtures_dir, capsys):
    assert main(_args(fixtures_dir) + ["query", "weather=sunny"]) == 2
    assert main(_args(fixtures_dir) + ["record", "999"]) == 2
    assert "error" in capsys.readouterr().err


def test_default_sizes_follow_years():
    dataset = make_dataset(400, seed=3)
    # unordered years fall back to fractions ...
    assert [label for label, _ in benchmark.default_sizes(dataset)] == ["10%", "25%", "50%", "100%"]
    # ... and after re-ordering by year, sizes are cumulative years
    ordered = benchmark.order_by_year(dataset)
    assert [r.record_id for r in ordered] == list(range(400))
    assert sorted(r.source_key for r in ordered) == sorted(r.source_key for r in dataset)
    assert benchmark.default_sizes(ordered)[-1] == ("2019-2022", 400)


def test_selectivity_class():
    assert benchmark.selectivity_class(5, 1000) == "rare (<1%)"
    assert benchmark.selectivity_class(50, 1000) == "medium (1-10%)"
    assert benchmark.selectivity_class(500, 1000) == "common (>=10%)"


def test_workload_is_seeded():
    dataset = make_dataset(300, seed=1)
    assert benchmark.make_workload(dataset, 50, seed=7) == benchmark.make_workload(dataset, 50, seed=7)
    assert all(isinstance(q, Query) for q in benchmark.make_workload(dataset, 50))


def test_benchmark_writes_outputs(tmp_path):
    dataset = make_dataset(1500, seed=2)
    timings, summaries = benchmark.run_benchmark(dataset, n_queries=30, repeats=1, progress=lambda *_: None)
    # records are re-ordered by year, so the sizes are cumulative years 2019, 2019-2020, ...
    assert [s.size_label for s in summaries] == ["2019", "2019-2020", "2019-2021", "2019-2022"]
    assert summaries[-1].n == 1500 and [s.n for s in summaries] == sorted(s.n for s in summaries)
    assert len(timings) == 30 * 4
    paths = benchmark.write_outputs(timings, summaries, tmp_path)
    assert all(p.exists() for p in paths.values())
    with paths["summary"].open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4 and float(rows[-1]["index_mb"]) > 0
    assert "identical results" in paths["markdown"].read_text()


def test_cache_round_trip_and_invalidation(fixtures_dir, tmp_path):
    import shutil
    from scenario_explorer.loaders import load_sources_cached
    export = tmp_path / "export.csv"
    shutil.copy(fixtures_dir / "mtcf_sample.csv", export)
    first, _, _ = load_sources_cached([], [export], cache_dir=tmp_path / "cache")
    again, _, _ = load_sources_cached([], [export], cache_dir=tmp_path / "cache")
    assert [r.source_key for r in first] == [r.source_key for r in again]
    assert len(list((tmp_path / "cache").glob("*.pkl"))) == 1
    with export.open("a") as f:                     # changing the file must invalidate the cache
        f.write("2023000099,2023,,,Monday,Snow,Daylight,Urban,Interstate,No injury (O),Kent\n")
    changed, _, _ = load_sources_cached([], [export], cache_dir=tmp_path / "cache")
    assert len(changed) == len(first) + 1


def test_download_script_extracts_accident_csv(tmp_path):
    import importlib.util
    import zipfile
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("dl", Path(__file__).parents[1] / "scripts" / "download_data.py")
    dl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dl)
    zip_path = tmp_path / "FARS2021NationalCSV.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("FARS2021NationalCSV/ACCIDENT.CSV", "STATE,ST_CASE\n26,1\n")
        z.writestr("FARS2021NationalCSV/person.csv", "x\n")
    target = dl.extract_accident(zip_path, 2021, tmp_path / "out")
    assert target == tmp_path / "out" / "2021" / "accident.csv"
    assert target.read_text().startswith("STATE,ST_CASE")


def test_download_urls_follow_nhtsa_layout():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("dl2", Path(__file__).parents[1] / "scripts" / "download_data.py")
    dl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dl)
    assert dl.DATASETS["crss"][0].format(year=2022) == \
        "https://static.nhtsa.gov/nhtsa/downloads/CRSS/2022/CRSS2022CSV.zip"
    assert dl.DATASETS["fars"][0].format(year=2022).endswith("/FARS/2022/National/FARS2022NationalCSV.zip")


def test_cli_with_crss(fixtures_dir, capsys):
    base = ["--quiet", "--no-cache", "--fars", str(fixtures_dir / "fars"), "--crss", str(fixtures_dir / "crss")]
    assert main(base + ["query", "source=crss area=rural"]) == 0
    out = capsys.readouterr().out
    assert "crashes: 3 records" in out and "after survey weighting" in out
    assert main(base + ["query", "source=fars state=26"]) == 0
    assert "crashes: 9 records" in capsys.readouterr().out
    assert main(base + ["--michigan-only", "query", "source=fars"]) == 0
    assert "crashes: 9 records" in capsys.readouterr().out
    assert main(base + ["rank", "--min-support", "1"]) == 0
    assert "source=crss" in capsys.readouterr().err   # ranking defaults to the all-severity source


def test_explicit_sources_do_not_pull_in_default_folders(tmp_path, monkeypatch, fixtures_dir, capsys):
    """Passing --fars must not silently add data/raw/crss (regression: tests loaded real data)."""
    import shutil
    (tmp_path / "data" / "raw").mkdir(parents=True)
    shutil.copytree(fixtures_dir / "crss", tmp_path / "data" / "raw" / "crss")
    monkeypatch.chdir(tmp_path)
    assert main(["--no-cache", "--fars", str(fixtures_dir / "fars"), "stats", "--by", "source"]) == 0
    captured = capsys.readouterr()
    assert "crss" not in captured.out and "loaded 11 crashes" in captured.err
    assert main(["--no-cache", "stats", "--by", "source"]) == 0      # no flags: defaults are used
    assert "crss" in capsys.readouterr().out
