"""Shared age-amendment inputs, in stable benchmark order."""

import json
from pathlib import Path

DATA = Path(__file__).with_name("cases.json")


def inputs():
    for key, _, old, new, long, short in json.loads(DATA.read_text()):
        for style, source in [("long", long), ("short", short)]:
            yield f"{key}/{style}", source, old, new
