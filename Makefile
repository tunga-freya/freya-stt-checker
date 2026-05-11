.PHONY: setup check run clean

PY ?= python3

setup:
	$(PY) -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt
	@test -f .env || cp .env.example .env
	@echo
	@echo "Next: edit .env with your FREYA_API_KEY and GOOGLE_API_KEY,"
	@echo "then run 'make check' to validate setup, then 'make run'."

check:
	. .venv/bin/activate && $(PY) -m src.check_setup

run:
	. .venv/bin/activate && $(PY) -m src.run

clean:
	rm -rf output/ __pycache__/ src/__pycache__/
