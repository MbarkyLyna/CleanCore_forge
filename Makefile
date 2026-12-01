# CleanCore Forge task runner. Needs: Node >= 20, Python >= 3.10, make.
PY     ?= python3
VENV   := .venv
PYBIN  := $(VENV)/bin/python
export PYTHONPATH := checker:agent:.

.PHONY: install test test-cap abap-test test-py run-app analytics dashboard check agent-demo eval mta clean

install:            ## install Node tools, CAP app deps and the Python venv
	npm install
	cd cap-app && npm install
	$(PY) -m venv $(VENV)
	$(PYBIN) -m pip install -r requirements.txt

test: test-cap abap-test test-py   ## everything

test-cap:           ## CAP service + action tests (Jest)
	cd cap-app && npm test

abap-test:          ## abaplint (plain + RAP files) and ABAP Unit via the transpiler
	cd abap && ../node_modules/.bin/abaplint abaplint.json
	cd abap/rap && ../../node_modules/.bin/abaplint abaplint.json
	cd abap && rm -rf output && ../node_modules/.bin/abap_transpile abap_transpile.json && node output/index.mjs

test-py:            ## checker, agent and analytics tests (pytest)
	$(PYBIN) -m pytest

run-app:            ## CAP app with Fiori preview on http://localhost:4004
	cd cap-app && npx cds watch

analytics:          ## build DuckDB star schema, benchmark, forecast
	$(PYBIN) analytics/build.py
	$(PYBIN) analytics/benchmark.py
	$(PYBIN) analytics/forecast.py

dashboard:          ## Streamlit dashboard (run `make analytics` first)
	$(PYBIN) -m streamlit run analytics/dashboard.py

check:              ## Clean Core checker on the hand-written CAP app
	$(PYBIN) -m cleancore_check cap-app

agent-demo:         ## generate + validate one extension with the mock provider
	$(PYBIN) -m cleancore_agent "Supplier invoice approval: approvers approve or reject invoices, amounts above 10000 need a senior approver" --name demo-invoice --abap

eval:               ## run the agent on eval/requirements.yaml, write eval/results.md
	$(PYBIN) eval/run_eval.py

mta:                ## regenerate the real mta.yaml (overwrites the hand-written one)
	cd cap-app && npx cds add hana,xsuaa,mta --force

clean:
	rm -rf node_modules cap-app/node_modules $(VENV) abap/output generated/*
