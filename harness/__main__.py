"""Issue intake, approval and offline regression runner."""

import argparse
import json
from pathlib import Path

from lawdiff.io import read

from .checks import run
from .intake import HERE, authorize, draft, github, number, trusted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    intake = commands.add_parser("draft")
    origin = intake.add_mutually_exclusive_group(required=True)
    origin.add_argument("--issue", type=int)
    origin.add_argument("--event", type=Path)
    intake.add_argument("--case", type=Path)
    accept = commands.add_parser("approve")
    accept.add_argument("pending", type=Path)
    accept.add_argument("--comment", type=int, required=True)
    check = commands.add_parser("check")
    check.add_argument("--impact", type=Path)
    check.add_argument("--online", action="store_true")
    check.add_argument("--amendments", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.command == "draft":
        issue = (
            read(args.event)["issue"] if args.event else github(str(number(args.issue)))
        )
        result = draft(issue, read(args.case) if args.case else None)
    elif args.command == "approve":
        result = authorize(read(args.pending), args.comment, trusted())
        dest = HERE / "approved" / f"issue-{result['payload']['issue']}.json"
        with dest.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(dest)
        return 0
    else:
        result = run(args.impact, online=args.online, amendments=args.amendments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result.get("errors")))


if __name__ == "__main__":
    raise SystemExit(main())
