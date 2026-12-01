PY ?= python

.PHONY: install data test check bench bench-fars insights app

install:
	$(PY) -m pip install -r requirements.txt

data:            ## FARS + CRSS 2016-2023 into data/raw/
	$(PY) scripts/download_data.py

test:
	$(PY) -m pytest

check:           ## falsification check on the real data
	$(PY) -m scenario_explorer.cli check --queries 1000

bench:           ## all loaded data (FARS + CRSS)
	$(PY) -m scenario_explorer.cli bench --queries 200 --out results

bench-fars:      ## FARS only, a second scale series
	$(PY) -m scenario_explorer.cli --only fars bench --queries 200 --out results/fars

insights:
	$(PY) scripts/find_insights.py

app:
	streamlit run app.py
