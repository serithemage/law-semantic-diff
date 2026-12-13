"""Generate a typed model from statutory text without a supplied variable list."""

import argparse
from pathlib import Path

from compound_generate import generate

ROOT = Path(__file__).resolve().parent / "discovery"
PROMPT = ROOT / "prompt.txt"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", type=Path)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    generate(args.text, args.record, PROMPT)
