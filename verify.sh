#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked python -m unittest -v
uv run --locked formalize.py examples/model/vote.txt examples/election/vote_2020.json --replay examples/model/output.json
for spec in examples/election/*.json; do
    echo "$spec"
    uv run --locked lawdiff.py "$spec" --fail-on lost
done
uv run --locked lawdiff.py examples/transition.json --fail-on gained
uv run --locked benchmark_age.py --check
uv run --locked dual_check.py --check > /dev/null
uv run --locked cross_check.py --check > /dev/null
uv run --locked compound_check.py
