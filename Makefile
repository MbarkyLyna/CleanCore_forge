# CleanCore Forge task runner. Needs: Node >= 20, Python >= 3.10, make.
PY     ?= python3
VENV   := .venv
PYBIN  := $(VENV)/bin/python
export PYTHONPATH := checker:agent:agent/tests:.

.PHONY: install test test-cap abap-test test-py run-app analytics demo-analytics benchmark dashboard check agent-demo eval mta clean

install:            ## install Node tools, CAP app deps and the Python venv
	npm install
	cd cap-app && npm install
	$(PY) -m venv $(VENV)
	$(PYBIN) -m pip install -r requirements.txt

test: test-cap abap-test test-py   ## everything

test-cap:           ## unit tests (node:test) + service tests (Jest)
	cd cap-app && npm test

abap-test:          ## abaplint, ABAP Unit via the transpiler, and a negative control proving failures fail
	cd abap && ../node_modules/.bin/abaplint abaplint.json
	cd abap/rap && ../../node_modules/.bin/abaplint abaplint.json
	cd abap && rm -rf output && ../node_modules/.bin/abap_transpile abap_transpile.json && node output/index.mjs
	./scripts/abap_negative_control.sh

test-py:            ## checker, agent and analytics tests (pytest)
	$(PYBIN) -m pytest

run-app:            ## CAP app (mocked users, in-memory DB) on http://localhost:4004
	cd cap-app && npx cds watch

analytics:          ## load a real extract, build views, forecast:  make analytics INVOICES=path/to/invoices.csv
	@test -n "$(INVOICES)" || { echo "usage: make analytics INVOICES=path/to/invoices.csv (format: see analytics/ingest.py)"; exit 2; }
	$(PYBIN) analytics/ingest.py "$(INVOICES)"
	$(PYBIN) analytics/forecast.py

demo-analytics:     ## the same pipeline on SYNTHETIC demo data (the dashboard shows a DEMO banner)
	$(PYBIN) analytics/demo_data.py
	$(MAKE) analytics INVOICES=analytics/demo/demo_invoices.csv

benchmark:          ## time flat table vs modeled views on the loaded data
	$(PYBIN) analytics/benchmark.py

dashboard:          ## Streamlit dashboard (run `make analytics` first). No login: see analytics/dashboard.py
	$(PYBIN) -m streamlit run analytics/dashboard.py

check:              ## Clean Core checker on the CAP app
	$(PYBIN) -m cleancore_check cap-app

# The agent executes model-written code. Run these inside a container/VM without secrets or network, then add
# AGENT_FLAGS=--allow-host-execution. Needs CLEANCORE_PROVIDER (+ its variables); a real provider is required.
agent-demo:         ## generate + validate one extension with a real LLM
	$(PYBIN) -m cleancore_agent "Supplier invoice approval: approvers approve or reject invoices, amounts above 10000 need a senior approver" \
	  --name demo-invoice --abap --contract eval/contract-invoice.json $(AGENT_FLAGS)

eval:               ## run the agent on eval/requirements.yaml, write eval/results.md
	$(PYBIN) eval/run_eval.py $(AGENT_FLAGS)

mta:                ## regenerate the real mta.yaml (overwrites the hand-written one)
	cd cap-app && npx cds add hana,xsuaa,mta --force

clean:
	rm -rf node_modules cap-app/node_modules $(VENV) abap/output generated/* analytics/demo
