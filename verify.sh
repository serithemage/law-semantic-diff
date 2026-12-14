#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked python -m unittest -v
uv run --locked python -m experiments.benchmark.formalize examples/model/vote.txt examples/election/vote_2020.json --replay examples/model/output.json
for spec in examples/election/*.json; do
    echo "$spec"
    uv run --locked lawdiff.py "$spec" --fail-on lost
done
uv run --locked lawdiff.py examples/transition.json --fail-on gained
uv run --locked python -m experiments.benchmark.age --check
uv run --locked python -m experiments.dual.check --check > /dev/null
uv run --locked python -m experiments.cross_model.check --check > /dev/null
uv run --locked python -m experiments.compound.check
uv run --locked python -m harness check
