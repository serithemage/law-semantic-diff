"""Create a fresh response for a compound eligibility input."""

import argparse
from pathlib import Path

from lawdiff.generation import generate

ROOT = Path(__file__).resolve().parent
PROMPT = ROOT / "prompt.txt"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.source, args.output, PROMPT)
