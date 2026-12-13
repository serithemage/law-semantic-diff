"""Compare two eligibility predicates on a common integer domain."""

import argparse
import json
from pathlib import Path

import z3

from .engine import compare
from .io import read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--fail-on", choices=["lost", "gained", "change"])
    args = parser.parse_args()
    try:
        spec = read(args.spec)
        result = compare(spec)
    except (ValueError, OSError, RuntimeError, z3.Z3Exception) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.fail_on == "change":
        return int(not result["equivalent"])
    return int(result.get(args.fail_on) is not None)
