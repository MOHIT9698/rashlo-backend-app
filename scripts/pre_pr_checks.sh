#!/usr/bin/env bash
# The full gate before a PR: format, lint, tests, single Alembic head.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-env/bin}
$PY/ruff format --check .
$PY/ruff check .
$PY/python -m pytest -q
heads=$($PY/alembic heads | wc -l)
[ "$heads" -eq 1 ] || { echo "Expected one Alembic head, found $heads"; exit 1; }
git ls-files --error-unmatch .env >/dev/null 2>&1 && { echo ".env is committed!"; exit 1; } || true
echo "All checks passed."
