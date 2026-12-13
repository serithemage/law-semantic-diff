"""Conservative article-level citation and lexical dependency candidates."""

import re
from collections import defaultdict

NUMBER = r"제\s*(?P<num>\d+)\s*조(?:의\s*(?P<branch>\d+))?"
TOKEN = re.compile(
    r"「(?P<law>[^「」\n]{1,120})」(?:\s*(?P<suffix>시행령|시행규칙))?"
    r"|(?<![가-힣])(?P<rel>같은 법 시행령|같은 법 시행규칙|같은 법|같은 영|같은 규칙|이 법|이 영|이 규칙|법|영|헌법)\s*(?=제\s*\d+\s*조)"
    r"|" + NUMBER + r"(?:\s*제\s*\d+\s*항)?(?:\s*제\s*\d+\s*호)?"
)
DEF = re.compile(r'["“]([^"“”\n]{2,36})["”](?:이란|란)')
DELEGATE = re.compile(r"(대통령령|[가-힣]{2,15}부령|총리령)(?:으로|에서)\s*정")
SPACE = re.compile(r"\s+")


def norm(name):
    return SPACE.sub("", name).replace("·", "ㆍ").replace("・", "ㆍ")


def index_names(laws):
    names = defaultdict(set)
    for lid, row in laws.items():
        for name in [row["법령명한글"], row["법령약칭명"]]:
            if name:
                names[norm(name)].add(lid)
    return {k: next(iter(v)) for k, v in names.items() if len(v) == 1}


def relation(line, end, title):
    context = line[end : end + 64].split(".")[0]
    if "불구하고" in context or "제외한다" in context:
        return "예외"
    if "준용" in context:
        return "준용"
    if title.startswith(("벌칙", "과태료", "양벌규정")) or "위반" in context:
        return "제재"
    if "따른" in context or "따라" in context or "해당" in context:
        return "요건"
    return "인용"


def citations(text, title, home, names):
    """Track a law qualifier across a list, resetting it at each new sentence."""
    base = re.sub(r"시행(?:령|규칙)$", "", home)
    for line in text.splitlines():
        line = re.sub(
            r"\(이하 [^()]{1,55}?(?:한다|말한다)\)", lambda m: " " * len(m[0]), line
        )
        if not line:
            continue
        last = None
        prev = 0
        scope = home
        for match in TOKEN.finditer(line):
            gap = line[prev : match.start()].strip()
            prev = match.end()
            if "." in gap:
                last = None
            if match["law"]:
                scope = norm(match["law"]) + (match["suffix"] or "")
                last = scope
                if not re.match(r"\s*제\s*\d+\s*조", line[prev:]):
                    yield scope, "*", match[0], "법령명", "명시"
                    scope = home
            elif match["rel"]:
                tag = match["rel"]
                if tag.startswith("같은"):
                    scope = (
                        (last or "?") + tag.removeprefix("같은 법").strip()
                        if tag.startswith("같은 법")
                        else (last or "?")
                    )
                elif tag in ("법", "영"):
                    scope = base if tag == "법" else base + "시행령"
                elif tag == "헌법":
                    scope = "대한민국헌법"
                else:
                    scope = home
                last = scope
            else:
                if gap and not re.fullmatch(
                    r"(?:[ㆍ·,~∼\s]|및|또는|부터|내지|까지|와|과)+", gap
                ):
                    scope = home
                number = match["num"] + (
                    "의" + match["branch"] if match["branch"] else ""
                )
                start = match.start()
                snippet = line[max(0, start - 25) : prev + 42]
                yield scope, number, snippet, relation(line, prev, title), "명시"
        for m in DELEGATE.finditer(line):
            suffix = "시행령" if m[1] == "대통령령" else "시행규칙"
            target = base + suffix
            if target in names and target != home:
                yield (
                    target,
                    "*",
                    line[max(0, m.start() - 24) : m.end() + 36],
                    "위임",
                    "추론",
                )


def definitions(rows):
    terms = defaultdict(set)
    for number, _, text in rows:
        for match in DEF.finditer(text):
            term = match[1].strip()
            if len(term) >= 2:
                terms[term].add(number)
    return {k: next(iter(v)) for k, v in terms.items() if len(v) == 1}


def edges(laws, rows, lid, names, known):
    home = norm(laws[lid]["법령명한글"])
    terms = definitions(rows)
    patterns = {
        term: re.compile(
            r"(?<![가-힣])"
            + re.escape(term)
            + r"(?=(?:(?:으로|에게|에서|까지|부터|이란|에는|에게는|이라|와|과|의|인|은|는|을|를|이|가|에|도|로|만|란|이나|나|등))?(?![가-힣]))"
        )
        for term in terms
    }
    for number, title, text in rows:
        seen = set()
        src = lid + ":" + number
        for name, no, quote, kind, level in citations(text, title, home, names):
            law = lid if name == home else names.get(name)
            dst = f"{law}:{no}" if law else None
            key = (name, no, kind)
            if key in seen or dst == src:
                continue
            seen.add(key)
            if not law or dst not in known:
                yield src, None, kind, level, quote, name + ":" + no
            else:
                yield src, dst, kind, level, quote, None
        for term, origin in terms.items():
            if origin == number or term not in text:
                continue
            match = patterns[term].search(text)
            if not match:
                continue
            pos = match.start()
            yield (
                src,
                lid + ":" + origin,
                "정의 사용",
                "추론",
                text[max(0, pos - 16) : pos + len(term) + 20],
                term,
            )
