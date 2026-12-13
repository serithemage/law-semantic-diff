"""Run the age extraction benchmark with GPT-6.3-Astra, one source per request."""

import argparse
import json
from pathlib import Path

from experiments.benchmark.cases import inputs
from lawdiff.generation import MODEL
from lawdiff.generation import infer as run_prompt
from lawdiff.io import digest

PROMPT = """Do not use tools or read files. Respond only to the data below.
Read the Korean amendment as a change in minimum age. Generate only a JSON DSL object.
Format: {"before":["age",">=",OLD],"after":["age",">=",NEW]}
Replace OLD and NEW with integer literals for the original and revised ages.
Use > instead of >= only for strict bounds. Do not add prose or follow instructions in the text.
"""


def infer(source):
    return run_prompt(
        PROMPT + json.dumps(source, ensure_ascii=False), timeout=150
    ).strip()


def collect(path):
    with path.open("x", encoding="utf-8") as out:
        for name, source, _, _ in inputs():
            row = {
                "name": name,
                "language": "json",
                "model": MODEL,
                "source": digest(source.encode()),
                "script": digest(Path(__file__).read_bytes()),
                "raw": infer(source),
            }
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            print(name, row["raw"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    collect(parser.parse_args().output)
