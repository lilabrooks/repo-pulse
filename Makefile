VENV := .venv
PY := $(VENV)/bin/python

.PHONY: test run venv

venv: $(VENV)/.requirements-installed

$(PY):
	python3 -m venv $(VENV)

$(VENV)/.requirements-installed: requirements.txt $(PY)
	$(PY) -m pip install -q -r requirements.txt
	$(PY) -m pip check
	@touch $@

test: venv
	$(PY) -m pytest -q

run: venv
	set -a; [ -f .env ] && . ./.env; set +a; \
	$(VENV)/bin/uvicorn app.main:app --port 8000
