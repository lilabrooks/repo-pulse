VENV := .venv
PY := $(VENV)/bin/python

.PHONY: test browser-install browser-test run venv

venv: $(VENV)/.requirements-installed

$(PY):
	python3 -m venv $(VENV)

$(VENV)/.requirements-installed: requirements.txt $(PY)
	$(PY) -m pip install -q -r requirements.txt
	$(PY) -m pip check
	@touch $@

test: venv
	$(PY) -m pytest -q

# Optional development tools. Keep downloads out of the test commands.
browser-install: venv
	$(PY) -m pip install -q -r requirements-browser.txt
	$(PY) -m pip check
	$(PY) -m playwright install --only-shell chromium

browser-test: venv
	$(PY) -m pytest -q browser_tests/recovery.py

run: venv
	set -a; [ -f .env ] && . ./.env; set +a; \
	$(VENV)/bin/uvicorn app.main:app --port 8000
