"""Create a fresh raw GPT-6.3-Astra response for each compound input."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from astra_generate import MODEL
from dual_generate import digest

ROOT = Path(__file__).resolve().parent / "compound"
PROMPT = ROOT / "prompt.txt"


def generate(source, output, prompt_file=PROMPT):
    text = source.read_text(encoding="utf-8")
    prompt = prompt_file.read_text(encoding="utf-8") + text
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "response"
        result = subprocess.run(
            [
                "codex",
                "exec",
                "--model",
                MODEL,
                "--ephemeral",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--color",
                "never",
                "--output-last-message",
                str(target),
                "-",
            ],
            cwd=folder,
            input=prompt,
            text=True,
            capture_output=True,
            timeout=180,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-500:])
        record = {
            "model": MODEL,
            "prompt_sha256": digest(prompt.encode()),
            "raw": target.read_text(),
        }
    with output.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.source, args.output)
