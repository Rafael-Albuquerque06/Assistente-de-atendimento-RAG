#!/usr/bin/env sh
set -eu

python -m scripts.seed --if-missing
python -m scripts.indexar --if-missing

exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
