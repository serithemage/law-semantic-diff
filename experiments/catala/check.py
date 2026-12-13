"""Run independent Catala rules on the same inputs as lawdiff."""

import json
import re
import subprocess
import tempfile
from itertools import product
from pathlib import Path

from lawdiff import compare, unique_keys

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "registry.gitlab.inria.fr/catala/ci-images@sha256:dfaeab308ec167297e8e1ceb8b8023689e25a256a78db9544f300194dd3d47d7"
FLAGS = (0, 1)
CASES = {
    "Transition": (
        "transition.json",
        {
            "income": (44999999, 45000000, 49999999, 50000000),
            "existing": FLAGS,
            "day": (-1, 0, 89, 90),
        },
    ),
    "LocalElection": (
        "election/local_2022.json",
        {
            "age": (17, 18, 24, 25),
            "days_from_effect": (-1, 0),
            "registration_days": (59, 60),
            "special_return": FLAGS,
            "registered_since_roll": FLAGS,
            "citizen": FLAGS,
        },
    ),
}


def expected(spec, point):
    if set(spec["domain"]) != set(point):
        raise ValueError("different variables")
    for k, v in point.items():
        lo, hi = spec["domain"][k]
        if not lo <= v <= hi:
            raise ValueError(f"out of bounds: {k}")
    fixed = {k: [v, v] for k, v in point.items()}
    key = next(iter(point))
    # Against a false predicate, a gained witness means eligibility.
    for side in ("before", "after"):
        result = compare(
            {
                **spec,
                "domain": fixed,
                "before": [key, "!=", point[key]],
                "after": spec[side],
            }
        )
        yield result["gained"] is not None


def harness(scope, points):
    lines = ["```catala", "#[test] declaration scope CrossCheck:"]
    lines += [
        f"  output case_{i}_{side} content boolean"
        for i in range(len(points))
        for side in ("prior", "revised")
    ]
    lines.append("scope CrossCheck:")
    for i, point in enumerate(points):
        args = " ".join(
            f"-- {'elapsed_days' if k == 'day' else k}: ({v})" for k, v in point.items()
        )
        for side in ("prior", "revised"):
            lines.append(
                f"  definition case_{i}_{side} equals (output of {scope} with {{ {args} }}).{side}"
            )
    return "\n".join([*lines, "```", ""])


def execute(source):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "check.catala_en"
        path.write_text(source)
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--platform",
                "linux/amd64",
                "--network",
                "none",
                "-v",
                f"{path}:/check.catala_en:ro",
                "--entrypoint",
                "opam",
                IMAGE,
                "exec",
                "--",
                "catala",
                "interpret",
                "--no-stdlib",
                "--color=never",
                "-s",
                "CrossCheck",
                "/check.catala_en",
            ],
            stdout=subprocess.PIPE,
            text=True,
            check=True,
            timeout=600,
        )
    return dict(
        re.findall(r"(case_\d+_(?:prior|revised))\s*=\s*(true|false)", result.stdout)
    )


def main():
    rules = (Path(__file__).with_name("rules.catala_en")).read_text()
    for scope, (filename, grid) in CASES.items():
        spec = json.loads(
            (ROOT / "examples" / filename).read_text(), object_pairs_hook=unique_keys
        )
        points = [
            dict(zip(grid, values, strict=True)) for values in product(*grid.values())
        ]
        actual = execute(rules + "\n" + harness(scope, points))
        for i, point in enumerate(points):
            for side, value in zip(
                ("prior", "revised"), expected(spec, point), strict=True
            ):
                found = actual.get(f"case_{i}_{side}")
                if found != str(value).lower():
                    raise SystemExit(
                        f"{scope} {point} {side}: Catala={found}, Z3={value}"
                    )
        print(f"{scope}: {len(points)} inputs, {2 * len(points)} matching decisions")


if __name__ == "__main__":
    main()
