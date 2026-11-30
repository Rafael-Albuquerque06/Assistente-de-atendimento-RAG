PY := .venv/bin/python
UV := uv

.PHONY: setup run seed index test lint format

setup:
	$(UV) venv --python 3.12 --allow-existing .venv
	$(UV) pip install --python $(PY) -r requirements.txt
	$(PY) -m scripts.seed --if-missing

run:
	$(PY) -m uvicorn app.main:app --reload

seed:
	$(PY) -m scripts.seed

index:
	$(PY) -m scripts.indexar

test:
	$(PY) -m pytest

security:
	$(PY) -m eval.avaliar_seguranca

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .
