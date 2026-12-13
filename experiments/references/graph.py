"""Follow explicit Korean article citations in a pinned set of statute versions."""

import argparse
import html
import json
import re
import subprocess
from collections import deque
from pathlib import Path

from lawdiff.io import digest

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "discovery/texts/local.txt"
VERSIONS = {"공직선거법": ("211805", "20200604"), "지방자치법": ("206054", "20191225")}
ARTICLE = r"제\s*\d+\s*조(?:의\s*\d+)?"
LINK = re.compile(
    rf"(?:「(?P<law>[^「」\n]+)」\s*)?(?P<number>{ARTICLE})(?P<part>\s*제\s*\d+\s*항)?"
)
HEADER = re.compile(rf"^({ARTICLE})")
START = "공직선거법 제16조"


def url(seq, date):
    return f"https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq={seq}&efYd={date}&viewCls=lsInfoR&urlMode=lsInfoP"


def extract(page, law, seq, date):
    for field, expected in [("lsNm", law), ("lsiSeq", seq), ("efYd", date)]:
        if f'name="{field}" value="{expected}"' not in page:
            raise ValueError(f"unexpected version: {law}/{field}")
    articles = {}
    current = None
    for kind, body in re.findall(r'<p class="(pty1_[^"]+)">(.*?)</p>', page, re.DOTALL):
        if kind == "pty1_p4":
            current = None
        if kind == "pty1_de2":
            continue
        body = body.split('<span class="sfon">')[0]
        line = " ".join(html.unescape(re.sub("<[^>]*>", "", body)).split())
        if kind == "pty1_p4" and (m := HEADER.match(line)):
            current = law + " " + m[1].replace(" ", "")
            if current in articles:
                raise ValueError(f"duplicate article {current}")
            articles[current] = []
        if current and line:
            articles[current].append(line)
    if not articles:
        raise ValueError("no articles")
    return {name: "\n".join(lines) for name, lines in articles.items()}


def fetch():
    articles = {}
    for law, (seq, date) in VERSIONS.items():
        page = subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "45", url(seq, date)],
            capture_output=True,
            check=True,
        ).stdout.decode()
        articles.update(extract(page, law, seq, date))
    return articles


def links(name, text):
    law = name.rsplit(" ", 1)[0]
    for table in re.finditer(r"별표\s*\d+(?:의\d+)?", text):
        yield law + " " + table[0], table[0]
    for match in LINK.finditer(text):
        if (
            match.start() == 0
            and match["number"] == name.rsplit(" ", 1)[1]
            and not match["part"]
        ):
            continue
        yield (match["law"] or law) + " " + match["number"].replace(" ", ""), match[0]


def walk(articles, start, depth):
    queue = deque([(start, 0)])
    distances = {start: 0}
    edges = []
    while queue:
        key, d = queue.popleft()
        for target, quote in dict.fromkeys(links(key, articles[key])):
            if target not in distances and target in articles and d < depth:
                distances[target] = d + 1
                queue.append((target, d + 1))
            edges.append({"from": key, "to": target, "quote": quote})
    for edge in edges:
        target = edge["to"]
        edge["status"] = (
            "included"
            if target in distances
            else "limit"
            if target in articles
            else "missing"
        )
    return distances, edges


def build(articles, seed, depth, article=None):
    if article:
        if article not in articles:
            raise ValueError(f"unknown article: {article}")
        root = article
        corpus = articles
        prefix = []
    else:
        primary, amendment = seed.strip().split("\n\n", 1)
        law, title, paragraph = primary.splitlines()
        article_id = law + " " + HEADER.match(title)[1]
        lines = articles[article_id].splitlines()
        if paragraph not in lines or not 0x2460 <= ord(paragraph[0]) <= 0x2473:
            raise ValueError("seed does not match the pinned law")
        root = article_id + f"제{ord(paragraph[0]) - 0x245F}항"
        corpus = {**articles, root: paragraph}
        prefix = [seed.strip()]
    nodes, edges = walk(corpus, root, depth)
    if not article:
        act = re.search(r"법률 제[0-9]+호", amendment)[0]
        for match in LINK.finditer(amendment):
            if match["number"] != article_id.split()[-1] or not match["part"]:
                continue
            number = int(re.search(r"\d+", match["part"])[0])
            target = f"{article_id}제{number}항"
            if target in nodes:
                continue
            sibling = next(
                (line for line in lines if line.startswith(chr(0x245F + number))), None
            )
            if sibling:
                prefix.append(article_id + "\n" + sibling)
                nodes[target] = 1
            edges.append(
                {
                    "from": act,
                    "to": target,
                    "quote": match[0],
                    "status": "included" if sibling else "missing",
                }
            )
        edges.append(
            {
                "from": act,
                "to": root,
                "quote": next(
                    (
                        q
                        for q in re.findall(r"같은 조 제\d+항", amendment)
                        if root.endswith(q.split()[-1])
                    ),
                    primary.splitlines()[1],
                ),
                "status": "included",
            }
        )
    for key in nodes:
        if key in articles:
            prefix.append(key.rsplit(" ", 1)[0] + " " + articles[key])
    context = "\n\n".join(prefix) + "\n"
    return {
        "sources": {law: url(*ver) for law, ver in VERSIONS.items()},
        "seed": root,
        "depth": depth,
        "nodes": nodes,
        "edges": edges,
        "context_sha256": digest(context.encode()),
    }, context


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument(
        "--article", help="Start at a whole article, e.g. 공직선거법 제28조"
    )
    args = parser.parse_args()
    if not 1 <= args.depth <= 5:
        parser.error("depth must be 1..5")
    graph, context = build(fetch(), SEED.read_text(), args.depth, args.article)
    args.output.mkdir(parents=True, exist_ok=True)
    for file, body in [
        ("graph.json", json.dumps(graph, ensure_ascii=False, indent=2) + "\n"),
        ("context.txt", context),
    ]:
        with (args.output / file).open("x", encoding="utf-8") as f:
            f.write(body)
