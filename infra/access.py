"""Issue or revoke an operator-approved OAuth login key in Seoul."""

import argparse
import hashlib
import json
import re
import secrets
import subprocess
import time


def aws(*args, data=None):
    result = subprocess.run(
        ["aws", "--region", "ap-northeast-2", "--output", "json", *args],
        input=data,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(
            f"AWS {args[0]} {args[1]} failed. Check permissions and existing parameters."
        )
    return json.loads(result.stdout or "{}")


def manage(action, name):
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name):
        raise ValueError("Use lowercase ASCII letters, numbers or hyphens")
    parameter = "/lawdiff/oauth/" + name
    table = aws(
        "cloudformation",
        "describe-stacks",
        "--stack-name",
        "LawDiffService",
        "--query",
        "Stacks[0].Outputs[?OutputKey=='OAuthTable'].OutputValue | [0]",
    )
    if action == "issue":
        key = secrets.token_urlsafe(32)
        aws(
            "ssm",
            "put-parameter",
            "--name",
            parameter,
            "--type",
            "SecureString",
            "--value",
            "file:///dev/stdin",
            data=key,
        )
    else:
        key = aws("ssm", "get-parameter", "--name", parameter, "--with-decryption")[
            "Parameter"
        ]["Value"]
    subject = hashlib.sha256(key.encode()).hexdigest()
    index = {"id": {"S": "user:" + hashlib.sha256(subject.encode()).hexdigest()}}
    if action == "issue":
        row = {
            **index,
            "data": {"S": "true"},
            "expires": {"N": str(int(time.time()) + 365 * 86400)},
        }
        aws("dynamodb", "put-item", "--table-name", table, "--item", json.dumps(row))
    else:
        aws(
            "dynamodb", "delete-item", "--table-name", table, "--key", json.dumps(index)
        )
        aws("ssm", "delete-parameter", "--name", parameter)
    print(action, parameter)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("issue", "revoke"))
    parser.add_argument("name")
    args = parser.parse_args()
    manage(args.action, args.name)
