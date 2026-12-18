"""Treat issue text as untrusted data. Pin approval to one exact, validated test."""

import json
import os
import re
import subprocess
from pathlib import Path

from experiments.compound.check import REFERENCES
from experiments.compound.check import ROOT as EXPERIMENTS
from lawdiff.io import digest, read, unique_keys

HERE = Path(__file__).resolve().parent
REPO = "serithemage/law-semantic-diff"
IMPACT = HERE.parent / "impact"
STATES = {"changed", "equivalent", "review", "unrelated"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    require(type(value) is int and value > 0, "expected a positive GitHub ID")
    return value


def fingerprint(value):
    return digest(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    )


def source_hash(test):
    require(isinstance(test, dict), "case must be a JSON object")
    name = test.get("case")
    if name == "amendment":
        from .evaluation import evidence

        return evidence(test)
    if name == "impact":
        require(
            set(test) == {"case", "article", "status"}
            and isinstance(test["status"], str)
            and test["status"] in STATES,
            "invalid impact case",
        )
        require(
            isinstance(test["article"], str)
            and test["article"] in read(IMPACT / "results.json")["results"],
            "unknown article",
        )
        return fingerprint(
            [
                read(IMPACT / "proposal.json"),
                read(HERE.parent / "national/snapshot/sha256.json"),
            ]
        )
    require(isinstance(name, str) and name in REFERENCES, "unknown case")
    require(
        set(test) == {"case", "input", "before", "after"}, "unexpected decision fields"
    )
    require(
        all(type(test[s]) is bool for s in ("before", "after")), "use true or false"
    )
    source = read(EXPERIMENTS / "inputs" / f"{name}.json")
    point = test["input"]
    require(
        isinstance(point, dict) and point.keys() == source["domain"].keys(),
        "input fields mismatch",
    )
    for k, (lo, hi) in source["domain"].items():
        require(
            type(point[k]) is int and lo <= point[k] <= hi,
            "integer input out of bounds",
        )
    return fingerprint(source)


def github(endpoint):
    response = subprocess.run(
        ["gh", "api", f"repos/{REPO}/issues/{endpoint}"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(response.stdout)


def draft(issue, test=None):
    n = number(issue["number"])
    require(
        "pull_request" not in issue
        and issue["html_url"] == f"https://github.com/{REPO}/issues/{n}",
        "unexpected issue",
    )
    require(
        "legal-review" in {label["name"] for label in issue["labels"]},
        "missing legal-review label",
    )
    body = issue.get("body") or ""
    if test is None:
        section = re.search(
            r"^### 회귀 테스트 입력[^\n]*\n(.*?)(?=^### |\Z)",
            body,
            re.MULTILINE | re.DOTALL,
        )
        if section:
            value = section[1].strip()
            if value and value != "_No response_":
                require(len(value) <= 2000, "case too large")
                test = json.loads(
                    value.removeprefix("```json").removesuffix("```").strip(),
                    object_pairs_hook=unique_keys,
                )
                require(test is not None, "empty test")
    payload = {
        "issue": n,
        "body_sha256": digest(body.encode()),
        "test": test,
        "source_sha256": source_hash(test) if test is not None else None,
    }
    return {"status": "pending", "payload": payload, "sha256": fingerprint(payload)}


def verify_document(doc, status):
    require(
        isinstance(doc, dict) and doc.get("status") == status, "unexpected review state"
    )
    payload = doc["payload"]
    number(payload["issue"])
    require(
        set(payload) == {"issue", "body_sha256", "test", "source_sha256"},
        "unexpected payload",
    )
    require(re.fullmatch("[0-9a-f]{64}", payload["body_sha256"]), "invalid body hash")
    require(
        payload["source_sha256"] == source_hash(payload["test"]),
        "source or case changed",
    )
    require(fingerprint(payload) == doc["sha256"], "approval digest mismatch")
    if status == "approved":
        number(doc["comment"])
        require(re.fullmatch("[A-Za-z0-9-]+", doc["reviewer"]), "invalid reviewer")
    return payload


def authorize(doc, comment_id, reviewers, fetch=None):
    fetch = fetch or github
    payload = verify_document(doc, "pending")
    issue = fetch(str(payload["issue"]))
    require(draft(issue, payload["test"]) == doc, "issue or draft changed")
    comment = fetch(f"comments/{number(comment_id)}")
    require(
        comment["issue_url"] == issue["url"] and comment["id"] == comment_id,
        "wrong issue comment",
    )
    user = comment["user"]
    login = user["login"].lower()
    require(
        user["type"] == "User"
        and login in reviewers
        and user["id"] != issue["user"]["id"],
        "independent authorized reviewer required",
    )
    require(
        comment["body"].strip() == "/approve-case " + doc["sha256"],
        "approval must match exact case",
    )
    return {**doc, "status": "approved", "reviewer": login, "comment": comment_id}


def trusted():
    return {
        x.strip().lower()
        for x in os.environ.get("LEGAL_REVIEWERS", "").split(",")
        if x.strip()
    }


def approved_cases(folder, online=False):
    for path in sorted(folder.glob("*.json")):
        doc = read(path)
        payload = verify_document(doc, "approved")
        require(
            path.name == f"issue-{payload['issue']}.json", "one case file per issue"
        )
        if online:
            pending = {"status": "pending", "payload": payload, "sha256": doc["sha256"]}
            require(
                authorize(pending, doc["comment"], trusted()) == doc,
                "approval differs from GitHub",
            )
        yield path.stem, payload["test"]
