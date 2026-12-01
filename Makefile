PY ?= python

.PHONY: install data test check bench insights app

install:
	$(PY) -m pip install -r requirements.txt

data:            ## FARS 2015-2023 (MTCF exports go in data/raw/mtcf/ by hand, see data/README.md)
	$(PY) scripts/download_fars.py

test:
	$(PY) -m pytest

check:           ## falsification check on the real data
	$(PY) -m scenario_explorer.cli check --queries 5000

bench:           ## Michigan data (FARS + MTCF)
	$(PY) -m scenario_explorer.cli bench --queries 200 --out results

bench-national:  ## all-states FARS, for a second scale series
	$(PY) -m scenario_explorer.cli --all-states --only fars bench --queries 200 --out results/national

insights:
	$(PY) scripts/find_insights.py

app:
	streamlit run app.py
