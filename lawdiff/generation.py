"""Run isolated Codex inference and record the request digest."""

import json
import subprocess
import tempfile
from pathlib import Path

from .io import digest

MODEL = "gpt-6.3-astra"


def infer(prompt, *, timeout=180):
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
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-500:])
        return target.read_text(encoding="utf-8")


def generate(source, output, prompt_file):
    text = source.read_text(encoding="utf-8")
    prompt = prompt_file.read_text(encoding="utf-8") + text
    record = {
        "model": MODEL,
        "prompt_sha256": digest(prompt.encode()),
        "raw": infer(prompt),
    }
    with output.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
        f.write("\n")
