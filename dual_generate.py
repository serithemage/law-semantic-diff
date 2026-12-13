"""Collect raw model outputs in separate processes, without reference thresholds."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "dual/generate.swift"
GUIDED = ROOT / "dual/guided.swift"
STRUCTURED = ROOT / "dual/structured.swift"
DATA = ROOT / "benchmark/cases.json"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def inputs():
    for key, _, old, new, long, short in json.loads(DATA.read_text()):
        for style, source in [("long", long), ("short", short)]:
            yield f"{key}/{style}", source, old, new


def infer(name, source, language, script):
    row = {
        "name": name,
        "language": language,
        "source": digest(source.encode()),
        "script": digest(script.read_bytes()),
    }
    try:
        result = subprocess.run(
            ["swift", str(script), language],
            input=source.encode(),
            capture_output=True,
            timeout=120,
            check=True,
        )
        row["raw"] = result.stdout.decode()
    except (
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
    ) as exc:
        row["error"] = (
            "refusal"
            if script != SCRIPT and getattr(exc, "returncode", None) == 3
            else type(exc).__name__
        )
    return row


def generate(path, guided=False, structured=False):
    guided = guided or structured
    script = STRUCTURED if structured else GUIDED if guided else SCRIPT
    with path.open("x", encoding="utf-8") as out:
        for name, source, _, _ in inputs():
            for language in ("catala",) if guided else ("json", "catala"):
                row = infer(name, source, language, script)
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                print(name, language, row.get("raw", row.get("error")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--guided", action="store_true")
    modes.add_argument("--structured", action="store_true")
    args = parser.parse_args()
    generate(args.output, args.guided, args.structured)
