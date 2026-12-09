#!/usr/bin/env python3
"""trace_matrix.py: the kill switch's rule-to-test traceability matrix ("cited by").

    python3 tools/trace_matrix.py           # writes KILL-SWITCH-TRACEABILITY.md
    python3 tools/trace_matrix.py --check   # prints the summary only, writes nothing

It lists every numbered rule and sub-rule of API Standard 1.0 Section 7.4,
HEART Command Center 1.0 and HEART Warden 1.0, and every normative paragraph
of Part 6 Section 6.2 (the brain switch), each with a stable ID:

    API-7.4.13      API Standard 7.4 rule 13
    CC-6.2.3        Command Center 1.0, Section 6.2 rule 3
    W-5.9.1         Warden 1.0, Section 5 rule 9.1
    Part6-6.2.4     Part 6, Section 6.2, the fourth paragraph with a bold lead

and maps each rule to the checks that cite it, by explicit citation only (no matching on
words): Part 9 test rows that cite the rule, repository tests whose name,
comment or docstring cites the rule or a Part 9 test ID, kill-switch vectors
whose `rule` member or name cites it, and TLA+ properties whose comment cites
it. A citation of a section without a rule number is shown, but does not
count for any one rule. A citation shows that a check names a rule, not that it
verifies it. The output is deterministic (sorted, no time
stamps, repository-relative paths). Gaps are reported, never a failure.
Python 3 standard library only.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.dirname(HERE)                       # .../Version1
REPO = os.path.dirname(os.path.dirname(SPEC))      # .../heartpaper
OUT = os.path.join(SPEC, "KILL-SWITCH-TRACEABILITY.md")
SPEC_REL = "specification_heartcortex/Version1"

DOCS = [
    ("API", "HEART-API-Standard-1.0.md",
     "API Standard 1.0, Section 7.4 (the Command Center and the brain switch)"),
    ("CC", "HEART-Command-Center-1.0.md", "HEART Command Center 1.0"),
    ("W", "HEART-Warden-1.0.md", "HEART Warden 1.0"),
    ("Part6", "HEART-Part-6-Human-Control-and-Safety-1.0.md",
     "Part 6, Section 6.2 (cutting the brain)"),
    # HEART-CORTEX 1.1 documents: every numbered rule is listed; specified, not built, so
    # none has an executable test yet.
    ("AGT", "HEART-Agents-1.1.md", "HEART Agents 1.1"),
    ("INP", "HEART-AI-Inputs-1.1.md", "HEART AI Inputs 1.1"),
    ("PHY", "HEART-Physical-AI-1.1.md", "HEART Physical AI 1.1"),
    ("JDG", "HEART-AI-Judgement-and-People-1.1.md", "HEART AI Judgement and People 1.1"),
    ("LIF", "HEART-Model-Lifecycle-1.1.md", "HEART Model Lifecycle 1.1"),
    ("MED", "HEART-Medical-Robots-1.1.md", "HEART Medical Robots 1.1"),
]
PART9 = "HEART-Part-9-Testing-and-Certification-1.0.md"

# Sections that hold no normative rules: summaries, open items, informative parts.
SKIP_SECTION = re.compile(r"In one minute|At a glance|Open items|informative|Where the design comes from", re.I)

NUM = r"\d+(?:\.\d+)*"
SEP = r"(?:\s*(?:,\s*and|,|and|to|-|–)\s*)"
LIST = NUM + r"(?:" + SEP + NUM + r")*"


# A clause tag and tier marker of the HC rule register (tools/hc_register.py), printed at the start of each rule:
# "**HC 6.2.3(5)** *[Advanced; upgrades HC 6.2.3(1)]* ". The rules here are parsed from the text without them.
HC_TAG = re.compile(r"\*\*HC \d+\.[0-9.]+\(\d+(?:\.\d+)?\)(?:\([a-z]\))?\*\*"
                    r"(?:[ \t]+\*\[(?:Basic|Advanced)(?:; upgrades [^\]]*)?\]\*)?[ \t]*")


def strip_hc_tags(text):
    return HC_TAG.sub("", text)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    if path.endswith(".md") and os.path.abspath(path).startswith(SPEC + os.sep):
        text = strip_hc_tags(text)
    return text


def rel(path):
    return os.path.relpath(path, REPO).replace(os.sep, "/")


def expand(text):
    """'3, 9.3 and 15' -> ['3', '9.3', '15']; '20 to 22', '8-15' and '3.1 to 3.3' are ranges."""
    parts = re.split(r"\s*(,\s*and|,|and|to|-|–)\s*", text.strip())
    out = []
    i = 0
    while i < len(parts):
        tok = parts[i]
        if i + 2 < len(parts) and parts[i + 1] in ("to", "-", "–"):
            a, b = tok.split("."), parts[i + 2].split(".")
            if (len(a) == len(b) and a[:-1] == b[:-1] and a[-1].isdigit() and b[-1].isdigit()
                    and int(a[-1]) <= int(b[-1]) <= int(a[-1]) + 50):
                for n in range(int(a[-1]), int(b[-1]) + 1):
                    out.append(".".join(a[:-1] + [str(n)]))
            else:
                out += [tok, parts[i + 2]]
            i += 3
            continue
        if re.fullmatch(NUM, tok):
            out.append(tok)
        i += 1
    return out


def short(text, n=160):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 3].rstrip(" ,;:") + "..."


def plain(md):
    """Markdown to one plain line: links to their text, no bold or italics."""
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = md.replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", md).strip()


def first_sentence(text):
    text = re.sub(r"\s+", " ", text).strip()
    for m in re.finditer(r"[.;](?=\s+[A-Z`(\"*])", text):
        before = text[max(0, m.start() - 4): m.start() + 1]
        if re.search(r"(?:e\.g|i\.e|etc|vs|cf)\.$", before):
            continue
        return text[: m.end()]
    return text


def summary(body):
    """A one-line summary: the bold lead, then the first sentence after it."""
    body = body.strip()
    m = re.match(r"^\*\*(.+?)\*\*(.*)$", body, re.S)
    if not m:
        return short(plain(first_sentence(body)))
    lead = plain(m.group(1)).rstrip(".:,")
    rest = m.group(2).lstrip(" .:,")
    # a lead followed only by a citation, '(API Standard 7.4 rule 19).', takes the next sentence too
    rest = re.sub(r"^\([^()]*(?:\([^()]*\)[^()]*)*\)[.,:]?\s*", "", rest)
    rest = plain(first_sentence(rest)) if rest else ""
    return short(lead + (": " + rest if rest else ""))


# ---------------------------------------------------------------- 1. the rules

def heading_sections(text):
    """Yield (section, title, line) for each line; section is the number of the
    nearest numbered heading (None outside one, or in a section that holds no rules)."""
    sec = None
    for ln in text.split("\n"):
        m = re.match(r"^(#{2,4})\s+(.*)$", ln)
        if m:
            h = m.group(2).strip()
            mm = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$", h)
            if mm and not SKIP_SECTION.search(h):
                sec = mm.group(1)
            elif m.group(1) == "##" or SKIP_SECTION.search(h):
                sec = None
            yield sec, ln, True
            continue
        yield sec, ln, False


def numbered_rules(key, text, only_section=None):
    """Numbered rules: '1. ...' at the margin, '   1. ...' indented as sub-rules."""
    rules = []
    cur = None
    top = None
    in_74 = False
    for sec, ln, is_head in heading_sections(text):
        if key == "API":
            if ln.startswith("### 7.4 "):
                in_74 = True
                continue
            if in_74 and ln.startswith("## "):
                break
            if not in_74:
                continue
            sec = "7.4"
            if is_head:
                cur = None
                continue
        else:
            if is_head:
                cur = top = None
                continue
            if sec is None:
                cur = top = None
                continue
        indent = len(ln) - len(ln.lstrip(" "))
        stripped = ln.strip()
        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m and indent == 0:
            top = m.group(1)
            cur = {"doc": key, "sec": sec, "rule": top, "body": [m.group(2)]}
            rules.append(cur)
            continue
        if m and 2 <= indent <= 7 and top is not None:
            cur = {"doc": key, "sec": sec, "rule": top + "." + m.group(1), "body": [m.group(2)]}
            rules.append(cur)
            continue
        if indent == 0 and stripped and not stripped.startswith("|"):
            # a plain paragraph at the margin ends the list
            cur = top = None
            continue
        if cur is not None and stripped:
            cur["body"].append(stripped)
    return rules


def part6_rules(text):
    """Part 6, Section 6.2: each paragraph with a bold lead is a rule, numbered in order."""
    rules = []
    on = False
    cur = None
    for ln in text.split("\n"):
        if ln.startswith("### 6.2 "):
            on = True
            continue
        if on and (ln.startswith("## ") or ln.startswith("### ") or ln.strip() == "---"):
            break
        if not on:
            continue
        s = ln.strip()
        if s.startswith("**"):
            cur = {"doc": "Part6", "sec": "6.2", "rule": str(len(rules) + 1), "body": [s]}
            rules.append(cur)
        elif cur is not None and s:
            cur["body"].append(s)
    return rules


def rule_id(doc, sec, rule):
    return "%s-%s.%s" % (doc, sec, rule)


def load_rules():
    rules = []
    for key, fname, _title in DOCS:
        text = read(os.path.join(SPEC, fname))
        if text is None:
            continue
        got = part6_rules(text) if key == "Part6" else numbered_rules(key, text)
        for r in got:
            r["id"] = rule_id(r["doc"], r["sec"], r["rule"])
            text = []
            for ln in r["body"]:
                if ln.startswith("|") or ln.startswith("- "):
                    break
                text.append(ln)
            r["summary"] = summary(" ".join(text))
            r["parent"] = None
            if "." in r["rule"]:
                r["parent"] = rule_id(r["doc"], r["sec"], r["rule"].rsplit(".", 1)[0])
        rules += got
    return rules


# ---------------------------------------------------------------- 2. citations

class Index:
    """Turns citations into rule IDs (exact) or section keys (section-wide)."""

    def __init__(self, rules):
        self.ids = {r["id"] for r in rules}
        self.sections = {}
        for r in rules:
            self.sections.setdefault((r["doc"], r["sec"]), []).append(r["id"])

    def rule(self, doc, sec, rule):
        """(exact IDs, section keys) for one cited rule or section."""
        if doc == "API":
            sec = "7.4"
        if rule:
            rid = rule_id(doc, sec, rule)
            return ({rid}, set()) if rid in self.ids else (set(), set())
        keys = {(d, s) for (d, s) in self.sections if d == doc and (s == sec or s.startswith(sec + "."))}
        return set(), {"%s §%s" % (doc, sec)} if keys else set()

    def section_members(self, key):
        doc, sec = key.split(" §")
        out = []
        for (d, s), ids in self.sections.items():
            if d == doc and (s == sec or s.startswith(sec + ".")):
                out += ids
        return out


ID_RE = re.compile(r"(?<![\w-])(API|CC|W|Part6)-(\d+(?:\.\d+)+)(?![\w-])")


def canonical(text, idx):
    """Citations written as rule IDs: API-7.4.13, CC-6.2.3, W-5.9, Part6-6.2.4."""
    ex = set()
    for m in ID_RE.finditer(text):
        rid = m.group(1) + "-" + m.group(2)
        if rid in idx.ids:
            ex.add(rid)
    return ex


def prose(text, idx, bare_api=False, bare_sec_doc=None):
    """Citations written in words. Returns (exact IDs, section keys)."""
    ex, secs = set(), set()
    taken = []

    def add(got):
        ex.update(got[0])
        secs.update(got[1])

    pats = [
        ("W", re.compile(r"Warden(?: 1\.0)?,?\s+Sections?\s+(" + LIST + r")(?:,?\s+[Rr]ules?\s+(" + LIST + r"))?")),
        ("W", re.compile(r"\bW\s?(\d+)\.(\d+(?:\.\d+)?(?:,\s*\d+\.\d+(?:\.\d+)?)*)")),
        ("W", re.compile(r"\bW(?:arden)?\s?(\d+)\s+[Rr]ules?\s+(" + LIST + r")")),
        ("CC", re.compile(r"Command Center(?: 1\.0)?,?\s+Sections?\s+(" + LIST + r")(?:,?\s+[Rr]ules?\s+(" + LIST + r"))?")),
        ("CC", re.compile(r"\bCC\s+§?\s*(\d+(?:\.\d+)?)(?:,?\s+[Rr]ules?\s+(" + LIST + r"))?")),
        ("Part6", re.compile(r"Part 6,?\s+Section\s+(6\.2)\b")),
        ("API", re.compile(r"(?<!Core Standard )(?<!Core Standard, )\b7\.4,?\s+[Rr]ules?\s+(" + LIST + r")")),
    ]
    for doc, pat in pats:
        for m in pat.finditer(text):
            if any(a <= m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            if doc == "API":
                for r in expand(m.group(1)):
                    add(idx.rule("API", "7.4", r))
                continue
            if doc == "Part6":
                add(idx.rule("Part6", "6.2", ""))
                continue
            if doc == "W" and pat.pattern.startswith(r"\bW\s?(\d+)\."):
                sec = m.group(1)
                for r in re.split(r",\s*", m.group(2)):
                    s2, _, rr = r.partition(".")
                    if r == m.group(2).split(",")[0]:
                        add(idx.rule("W", sec, r))
                    else:
                        add(idx.rule("W", s2, rr))
                continue
            secs_ = expand(m.group(1))
            if doc == "W" and m.group(1) == "1.0":
                continue
            rules = expand(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else []
            if rules:
                for r in rules:
                    add(idx.rule(doc, secs_[-1], r))
            else:
                for s in secs_:
                    add(idx.rule(doc, s, ""))
    # 'Section 5 rule 7' in a file about one document
    if bare_sec_doc:
        for m in re.finditer(r"\bSection\s+(\d+(?:\.\d+)?),?\s+[Rr]ules?\s+(" + LIST + r")", text):
            if any(a <= m.start() < b for a, b in taken):
                continue
            pre = text[max(0, m.start() - 40): m.start()]
            if re.search(r"(Standard|Part \d+|Core|Warden|Command Center|1\.0),?\s*$", pre):
                continue
            taken.append((m.start(), m.end()))
            for r in expand(m.group(2)):
                add(idx.rule(bare_sec_doc, m.group(1), r))
    if bare_api:
        for m in re.finditer(r"\b[Rr]ules?\s+(" + LIST + r")", text):
            if any(a <= m.start() < b for a, b in taken):
                continue
            line_start = text.rfind("\n", 0, m.start()) + 1
            before = text[line_start:m.start()].rstrip()
            core = re.sub(r"^\s*(?://[/!]?|#|\*|/\*|-)\s*", "", before)
            if core and re.search(r"(\d|[A-Z][\w-]*|Section\s+\S+|Part\s+\S+|Standard|§)\W?$", core):
                continue                       # '6.3 rule 3', 'Coordinator rule 1', 'Section 4 rule 2'
            for r in expand(m.group(1)):
                add(idx.rule("API", "7.4", r))
    return ex, secs


def parens(text):
    out, depth, start = [], 0, None
    for i, ch in enumerate(text):
        if ch == "(":
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth == 0:
                out.append(text[start:i])
    return out


def part9_clause(clause, inherit, idx):
    """One citation clause from a Part 9 row, e.g. 'HEART Warden 1.0, Section 5 rule 9'."""
    c = clause.strip()
    if re.search(r"Core Standard|Part \d|RFC", c) and not re.search(r"7\.4|Warden|Command Center", c):
        return (set(), set()), None
    m = re.search(r"API Standard (\d+(?:\.\d+)*)", c)
    if m:
        if m.group(1) != "7.4":
            return (set(), set()), None
        doc = "API"
    elif re.search(r"Warden", c):
        doc = "W"
    elif re.search(r"Command Center 1\.0", c):
        doc = "CC"
    elif re.match(r"^\d+\.\d+", c):
        return (set(), set()), None   # another section of the API Standard (13.2, 6.3 ...)
    else:
        doc = inherit or "API"        # a bare 'rule N' in a P6 row is API 7.4
    ex, secs = set(), set()
    ms = re.search(r"Sections? (" + LIST + r")", c)
    sec_list = expand(ms.group(1)) if ms else []
    mr = re.search(r"\b[Rr]ules? (" + LIST + r")", c)
    rules = expand(mr.group(1)) if mr else []
    for got in ([idx.rule("API", "7.4", r) for r in rules] if doc == "API" and rules else
                [] if doc == "API" else
                [idx.rule(doc, sec_list[-1], r) for r in rules] if sec_list and rules else
                [idx.rule(doc, s, "") for s in sec_list]):
        ex |= got[0]
        secs |= got[1]
    if doc == "API" and not rules and re.search(r"API Standard 7\.4", c):
        secs.add("API §7.4")
    return (ex, secs), doc


def part9(text, idx):
    """{test ID: (exact IDs, section keys)} for the P6 rows of Part 9."""
    rows = {}
    if text is None:
        return rows
    for ln in text.split("\n"):
        m = re.match(r"^\|\s*`(P6-[A-Z0-9-]+)`\s*\|", ln)
        if not m:
            continue
        ex, secs = canonical(ln, idx), set()
        for p in parens(ln):
            if not re.search(r"API Standard|Warden 1\.0|Command Center 1\.0|Part 6|\b[Rr]ules? \d|Sections? \d", p):
                continue
            inherit = None
            for clause in p.split(";"):
                clause = clause.split(":")[-1] if ":" in clause and not re.search(r"\d:\d", clause) else clause
                (e, s), inherit = part9_clause(clause, inherit, idx)
                ex |= e
                secs |= s
        rows[m.group(1)] = (ex, secs)
    return rows


# ---------------------------------------------------------------- 3. repository tests

TEST_LOCATIONS = [
    ("heart-core-rs/crates/heart-core/tests", lambda f: f.endswith(".rs")),
    ("heart-core-rs/conformance", lambda f: f.endswith(".py")),
    ("heart-monitor/test", lambda f: f.endswith(".mjs")),
    ("heart-templates/tools", lambda f: (f.startswith("test_") or f.startswith("run_vectors")) and f.endswith(".py")),
    ("greenhouseSimulator", lambda f: (f.startswith("test_") and f.endswith(".py")) or f == "run_vectors.py"),
    (SPEC_REL + "/tools/killswitch", lambda f: f in ("test_vectors.py", "vectors.py")),
    # The root ceremony's self-test (`python3 tools/frost.py selftest`): one unit per '# ---- ' section of it.
    # tools/witness.mjs has no tests of its own; heart-monitor/test/killswitch.test.mjs tests it.
    ("heart-monitor/tools", lambda f: f == "frost.py"),
]
# Files whose self-test is one function in parts: each '# ---- <what it checks>' comment line starts a unit.
SECTION_FILES = {"frost.py"}
SECTION_RE = re.compile(r"^\s*# ---- (\S.*)$")
VECTORS_JSON = SPEC_REL + "/tools/killswitch/vectors.json"

START_RES = [
    re.compile(r"^\s*#\[(?:tokio::)?test\]"),
    re.compile(r"^\s*proptest!\s*\{"),
    re.compile(r"^\s*(?:test|it)\(\s*[\"'`]"),
    re.compile(r"^\s*def (test_\w+)"),
    re.compile(r"^\s*@test\(\s*f?[\"']"),
    re.compile(r"^\s*check\(\s*f?[\"']"),
]
COMMENT_RE = re.compile(r"^\s*(?://|#(?!\[)|\*|/\*|\"\"\"|$)")
BANNER_RE = re.compile(r"^\s*(?://+|#)\s*={6,}\s*(.*)$")


def unit_name(lines, i):
    ln = lines[i]
    m = SECTION_RE.match(ln)
    if m:
        return m.group(1).strip()
    if re.match(r"^\s*(?:#\[|proptest!)", ln):
        for j in range(i, min(i + 6, len(lines))):
            m = re.search(r"\bfn (\w+)", lines[j])
            if m:
                return m.group(1)
        return None
    m = re.match(r"^\s*def (test_\w+)", ln)
    if m:
        return m.group(1)
    m = re.search(r"\(\s*f?([\"'`])(.*?)(?:\1|$)", ln)
    return m.group(2) if m else None


def body_end(lines, s, limit):
    """The line after a test's body: braces for Rust and JavaScript, indentation for Python; a self-test section runs
    to the next one."""
    first = lines[s]
    if SECTION_RE.match(first):
        return limit
    if re.match(r"^\s*(?:def |@)", first):
        indent = len(first) - len(first.lstrip())
        i = s + 1
        while i < limit and (re.match(r"^\s*(?:@|def )", lines[i]) and i <= s + 3 or not lines[i].strip()
                             or len(lines[i]) - len(lines[i].lstrip()) > indent
                             or re.match(r"^\s*def ", lines[i]) and lines[i - 1].lstrip().startswith("@")):
            i += 1
        return i
    opener, closer = ("(", ")") if re.match(r"^\s*check\(", first) else ("{", "}")
    depth, seen = 0, False
    for i in range(s, limit):
        ln = re.sub(r'"(?:[^"\\]|\\.)*"|//.*$', "", lines[i])
        depth += ln.count(opener) - ln.count(closer)
        if ln.count(opener):
            seen = True
        if seen and depth <= 0:
            return i + 1
    return limit


def units(path):
    """Split a test file into (name, text) units: each test with the comment block
    above it and the banner comment ('// ===== topic (rule ...)') of its part of the file."""
    text = read(path)
    if text is None:
        return [], ""
    lines = text.split("\n")
    starts = []
    sections = os.path.basename(path) in SECTION_FILES
    for i, ln in enumerate(lines):
        if sections and SECTION_RE.match(ln):
            starts.append(i)
            continue
        if any(r.match(ln) for r in START_RES):
            if starts and re.match(r"^\s*(?:#\[|proptest!)", lines[starts[-1]]) and i - starts[-1] <= 2:
                continue                       # #[test] #[should_panic] etc.
            name = unit_name(lines, i)
            if name:
                starts.append(i)
    banners = {}
    cur = ""
    for i, ln in enumerate(lines):
        m = BANNER_RE.match(ln)
        if m:
            cur = m.group(1).strip()
        banners[i] = cur
    begins = []
    for s in starts:
        b, k = s, 0
        while b > 0 and k < 12 and COMMENT_RE.match(lines[b - 1]) and lines[b - 1].strip() != "" \
                and not BANNER_RE.match(lines[b - 1]):
            b -= 1
            k += 1
        begins.append(b)
    out = []
    prev_end = 0
    for n, s in enumerate(starts):
        end = begins[n + 1] if n + 1 < len(starts) else len(lines)
        end = min(end, body_end(lines, s, end))
        begin = begins[n]
        if re.match(r"^\s*check\(", lines[s]):
            # a check() judges the steps written since the previous check
            begin = max(min(begin, max(prev_end, s - 60)), 0)
        body = "\n".join(lines[begin:end])
        if banners.get(s):
            body = banners[s] + "\n" + body
        out.append((unit_name(lines, s), body))
        prev_end = end
    header = "\n".join(lines[:40])
    return out, header


def cites(text, idx, p6, bare_api, bare_sec_doc):
    """(exact IDs, section keys, Part 9 IDs) an explicit citation in a test's text makes."""
    ex = canonical(text, idx)
    e2, secs = prose(text, idx, bare_api, bare_sec_doc)
    ex |= e2
    via = set()
    for m in re.finditer(r"\bP6-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*", text):
        if m.group(0) in p6:
            via.add(m.group(0))
            ex |= p6[m.group(0)][0]
            secs |= p6[m.group(0)][1]
    return ex, secs, via


def header_context(header):
    bare_api = bool(re.search(r"7\.4", header))
    bare_sec_doc = None
    if re.search(r"Warden 1\.0|HEART Warden", header):
        bare_sec_doc = "W"
    elif re.search(r"Command Center 1\.0", header):
        bare_sec_doc = "CC"
    return bare_api, bare_sec_doc


# A test marked to be skipped is not evidence: `#[ignore]` in Rust, `test.skip`, `{skip: ...}` or `test.todo` in
# JavaScript (always, not on a condition such as a missing tool). Such a test, citing a rule, shows that the code
# breaks the rule (a known bug), and is listed as such.
IGNORED_RE = re.compile(r"#\[ignore\b|\btest\.(?:skip|todo)\(|\{\s*(?:skip|todo)\s*:\s*(?:true\b|[\"'`])")


def repo_tests(idx, p6):
    """[(file, name, exact IDs, section keys, ignored)] for every test that cites something."""
    found = []
    for folder, want in TEST_LOCATIONS:
        d = os.path.join(REPO, folder)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            p = os.path.join(d, f)
            if not os.path.isfile(p) or not want(f):
                continue
            us, header = units(p)
            bare_api, bare_sec_doc = header_context(header)
            for name, body in us:
                ex, secs, _via = cites(body, idx, p6, bare_api, bare_sec_doc)
                if ex or secs:
                    found.append((rel(p), name, ex, secs, bool(IGNORED_RE.search(body))))
    return found


def vectors(idx):
    """[(name, exact IDs)] from vectors.json: the `rule` member (an API 7.4 rule
    number) and any rule cited in the vector's name."""
    out = []
    text = read(os.path.join(REPO, VECTORS_JSON))
    if text is None:
        return out
    try:
        data = json.loads(text)
    except ValueError:
        return out
    vs = data.get("vectors", []) if isinstance(data, dict) else data
    for v in vs if isinstance(vs, list) else []:
        if not isinstance(v, dict):
            continue
        name = str(v.get("name", ""))
        ex = set()
        if isinstance(v.get("rule"), str) and re.fullmatch(NUM, v["rule"]):
            ex |= idx.rule("API", "7.4", v["rule"])[0]
        ex |= canonical(name, idx) | prose(name, idx)[0]
        if ex:
            out.append((name, ex))
    return out


# ---------------------------------------------------------------- 4. formal models

FORMAL = "heart-core-rs/formal"


def formal(idx):
    """[(model, property or '(module)', exact IDs, section keys)] from the TLA+ models:
    the comment above each checked property, each module's header comment, and
    the README's lines that name a property."""
    d = os.path.join(REPO, FORMAL)
    out = []
    if not os.path.isdir(d):
        return out
    checked = {}
    for f in sorted(os.listdir(d)):
        if not f.endswith(".cfg"):
            continue
        model = f.split("-")[0].split(".")[0]
        t = read(os.path.join(d, f)) or ""
        for m in re.finditer(r"^\s*(?:INVARIANTS?|PROPERT(?:Y|IES))\s+(.*)$", t, re.M):
            for p in m.group(1).split():
                checked.setdefault(model, set()).add(p)
    for f in sorted(os.listdir(d)):
        if not f.endswith(".tla"):
            continue
        model = f[:-4]
        t = read(os.path.join(d, f)) or ""
        lines = t.split("\n")
        # module header: the first comment block
        head = []
        for ln in lines[1:]:
            if ln.strip().startswith("(*"):
                head.append(ln)
            else:
                break
        head = " ".join(re.sub(r"^\(\*+|\*+\)$", "", h.strip()).strip() for h in head)
        ex, secs = prose(head, idx, bare_api=False)
        ex |= canonical(head, idx)
        if ex or secs:
            out.append((f, "(module)", ex, secs))
        for i, ln in enumerate(lines):
            m = re.match(r"^(\w+)\s*==", ln)
            if not m or m.group(1) not in checked.get(model, set()):
                continue
            j = i
            while j > 0 and re.match(r"^\s*\\\*", lines[j - 1]):
                j -= 1
            block = "\n".join(lines[j:i])
            ex = canonical(block, idx) | prose(block, idx, bare_api=True)[0]
            if ex:
                out.append((f, m.group(1), ex, set()))
    readme = read(os.path.join(d, "README.md")) or ""
    allprops = set().union(*checked.values()) if checked else set()
    model = None
    for ln in readme.split("\n"):
        mh = re.match(r"^##\s+`(\w+)\.tla`", ln)
        if mh:
            model = mh.group(1)
            continue
        if ln.startswith("## "):
            model = None
        named = [p for p in re.findall(r"`(\w+)`", ln) if p in allprops]
        if not named or model is None:
            continue
        ex = canonical(ln, idx) | prose(ln, idx, bare_api=True)[0]
        for p in named[:1]:
            if ex:
                out.append((model + ".tla", p, ex, set()))
    return out


# ---------------------------------------------------------------- 5. what would cover a gap

def gap_note(r):
    """One line on what test would cover a rule no test cites yet."""
    note = NOTES.get(r["id"])
    if note:
        return note
    return "a test that exercises this rule and cites `%s`" % r["id"]


# Rules no software test can check, with the kind of check that does: the product's hardware (a bench or
# inspection test on the machine), its certified controller, a review or certification of the product, or a
# ceremony people carry out. They are listed as "not executable", with the reason; a test that cites one later
# makes it "test" again. Never a way to hide a gap: a rule with a software part stays out of this list.
NOT_EXECUTABLE = {
    'CC-4.2.6': ('procedural', "who operates or profits from a model is a fact about people, not data any tool holds; the ceremony checklist checks that no share holder operates or profits from a model in that scope"),
    'W-3.1': ('hardware', "bench test that the Warden runs on its own chip, crystal, power rail and secure element with the host powered off"),
    'W-3.2': ('review', "a code-size and dependency audit of the Warden firmware showing no network stack and no dynamic memory, and its source published"),
    'W-3.3': ('hardware', "test that the AI compute has no bus or memory path that writes to the Warden, Core or host keys, clocks, logs or firmware"),
    'W-3.5': ('controller', "the product's controller keeps the machine safe in every phase with the AI compute and the HEART Core both unpowered (P6-SAFE-CUT)"),
    'W-3.6': ('hardware', "test that reflashing the Warden over the host or the network fails without the jumper or key switch and a maker-signed image"),
    'W-3.7': ('review', "two independent parties build the Warden firmware reproducibly and get the published SHA-256, which the signed status reports"),
    'W-4.2': ('hardware', "bench test that the gate opens and the AI loses power after two missed beats; the software Warden only stops beating (W-4.1, W-4.3)"),
    'W-4.6': ('hardware', "KS-3 bench test with one power switch welded shut showing the second switch still cuts, and the Warden refusing power when either fails its test"),
    'W-4.7': ('hardware', "inspection test that no jumper, setting or service mode powers the AI compute without the Warden's gate"),
    'W-7.1': ('controller', "each product states its minimal risk condition and `mrcSec` (Part 8 leaves `mrcSec` to the product) and P6-SAFE-CUT shows its controller reaches it in every phase without the AI or HEART"),
    'W-8.1': ('certification', "certification check that every KS-3 product, and every KS-2 product with private weights, stores its weights encrypted"),
    'W-8.3': ('hardware', "test that a copied disk of encrypted weights does not run on another machine"),
    'W-9.1': ('hardware', "inspection test that the AI compute has no network interface, radio or modem of its own"),
    'W-9.2': ('hardware', "inspection test that no bus, pin or interface connects the AI compute to the controller or actuators"),
    'W-9.3': ('hardware', "test that the AI compute cannot read the Warden or Core keys or write to the HEART side (a memory protection or IOMMU fault)"),
    'W-9.5.1': ('hardware', "bench test that opening, drilling or probing the enclosure cuts power and erases the key before any conductor is reached"),
    'W-9.5.2': ('hardware', "inspection test that no connector, pin, test pad or cable carries power into the AI compute except through the gate"),
    'W-9.5.3': ('hardware', "bench test that the first touch on the enclosure ends the AI and leaves its weights unreadable"),
    'W-9.5.4': ('hardware', "test that pressing, breaking, unplugging or shielding the AI-off controls and the cut-only antenna only cuts or removes one path"),
    'W-9.5.7': ('controller', "the certified controller refuses a move toward the exclusion region, counts it as a tripwire, and treats a new tool as a hazardous change for a person"),
    'W-9.6': ('certification', "certification check that every KS-3 and every moving or handling KS-2 machine has the sealed region of rules 5.1 and 5.2"),
    'W-10.4': ('hardware', "bench test that each tamper event makes the AI inoperable before the Warden itself can be defeated"),
    'W-15.3': ('hardware', "the reference Warden module (an open board) passes the same test suite as the software Warden"),
}

# What would cover each rule that has no evidence yet.
NOTES = {
    'CC-4.2.6': 'procedural: who operates or profits from a model is a fact about people, not data any tool holds; checked by the ceremony checklist (no share holder operates or profits from a model in that scope)',
    'W-3.1': 'hardware: bench test that the Warden runs on its own chip, crystal, power rail and secure element with the host powered off',
    'W-3.2': 'review: a code-size and dependency audit of the Warden firmware showing no network stack and no dynamic memory, and its source published',
    'W-3.3': 'hardware: test that the AI compute has no bus or memory path that writes to the Warden, Core or host keys, clocks, logs or firmware',
    'W-3.5': 'controller test: the controller keeps the machine safe in every phase with the AI compute and the HEART Core both unpowered',
    'W-3.6': 'hardware: test that reflashing the Warden over the host or the network fails without the jumper or key switch and a maker-signed image',
    'W-3.7': 'build test: two independent reproducible builds of the Warden firmware give the published SHA-256, which the status reports',
    'W-3.9.3': 'a warden.rs test that under a pinned root a rotation without a root-signed certificate in the log for the new key, or with `at` outside its window, is refused as an error',
    'W-3.9.4': 'a warden.rs test that a rotation statement whose `at` is not later than the last accepted rotation is refused as an error',
    'W-4.2': 'hardware: bench test that the gate opens and the AI loses power after two missed beats',
    'W-4.6': 'hardware: KS-3 bench test with one power switch welded shut showing the second switch still cuts, and the Warden refuses power when either fails its test',
    'W-4.7': "hardware: inspection test that no jumper, setting or service mode powers the AI compute without the Warden's gate",
    'W-6.1.5': 'a test that a signed cut relayed unchanged by a peer or Gateway is applied by the Warden',
    'W-6.1.6': 'a warden.rs test that a signed `broadcast` brain-off cut from a cut authority whose scopes cover it is applied until its `notAfter`, and other kinds are refused',
    'W-6.2.1': 'a warden.rs test that a validly signed cut dated far in the past or the future, with the Warden clock unset, is applied at once',
    'W-6.2.4': 'a warden.rs test that revoke-model of one of two leased models (or revoke-use of one use) keeps power and the other model or use',
    'W-7.1': 'controller test (P6-SAFE-CUT): for each phase of the product profile the controller reaches its minimal risk condition within `mrcSec` without the AI or HEART',
    'W-8.1': 'certification check that every KS-3 product, and every KS-2 product with private weights, stores its weights encrypted',
    'W-8.2': 'hardware: bench test that the weight key reaches only non-exportable memory under a lease and is erased at every cut and at power loss',
    'W-8.3': 'hardware: test that a copied disk of encrypted weights does not run on another machine',
    'W-9.1': 'hardware: inspection test that the AI compute has no network interface, radio or modem of its own',
    'W-9.2': 'hardware: inspection test that no bus, pin or interface connects the AI compute to the controller or actuators',
    'W-9.3': 'hardware: test that the AI compute cannot read the Warden or Core keys or write to the HEART side (memory protection or IOMMU fault)',
    'W-9.5.1': 'hardware: bench test that opening, drilling or probing the enclosure cuts power and erases the key before any conductor is reached',
    'W-9.5.2': 'hardware: inspection test that no connector, pin, test pad or cable carries power into the AI compute except through the gate',
    'W-9.5.3': 'hardware: bench test that the first touch on the enclosure ends the AI and leaves its weights unreadable',
    'W-9.5.4': 'hardware: test that pressing, breaking, unplugging or shielding the AI-off controls and cut-only antenna only cuts or removes one path',
    'W-9.5.7': 'controller test that a move toward the exclusion region is refused and counted as a tripwire, and new tools need a person',
    'W-9.5.8': "a KS-3 test that leaving the mission's area or losing position makes the Warden record its own cut",
    'W-9.6': 'certification check that every KS-3 and every moving or handling KS-2 machine has the sealed region of rules 5.1 and 5.2',
    'W-10.4': 'hardware: bench test that each tamper event makes the AI inoperable before the Warden itself can be defeated',
    'W-11.5': 'a Command Center test that tripwires, dashboards and drills ignore counts and states the host reports outside the Warden-signed status',
    'W-12.2': 'a warden.rs test that the Core reporting `brainRefusalsPerHour` refused Proposals in an hour, or 3 rejected answers, makes the Warden record a controlled own cut',
    'W-12.5': 'a KS-3 warden.rs test that leaving the mission area or losing position, where the mission says so, records a controlled own cut',
    'W-13.5': "procedural for the people: that the key holders meet once a year and sign the test certificate is a ceremony people carry out (HEART Command Center 1.0, Section 4.2 rule 8), checked by the ceremony checklist; the Command Center test checks only that the signed record is logged and that the test is shown as due after a year",
    'W-14.1': "hardware: test that the machine's light is green on lease, amber offline, red when cut, flashing red after tamper or a failed write, and is driven by the Warden only",
    'W-14.2': "a Command Center test that the device page and app Cut AI button signs a cut with the owner's key and the Warden applies it",
    'W-14.3': 'a Command Center test that leases renew without owner action and the owner is told only when a renewal fails',
    'W-14.5': "a Command Center test that the device page shows the last drill's age and time to power off",
    'W-15.3': 'hardware: test that the reference Warden module behaves as the software Warden on the same test suite',
    'W-15.4': 'a CI step that runs TLC on heart-core-rs/formal and checks every listed property holds',
    'W-15.5': 'review: check that Part 9 holds each P6 test ID this rule lists',
}


# ---------------------------------------------------------------- build

def build():
    rules = load_rules()
    idx = Index(rules)
    by_id = {r["id"]: r for r in rules}
    p6 = part9(read(os.path.join(SPEC, PART9)), idx)
    tests = repo_tests(idx, p6)
    vecs = vectors(idx)
    props = formal(idx)

    for r in rules:
        r.update(p6=set(), p6sec=set(), repo={}, failing={}, vec=[], model=set(), secrefs=set())

    def credit(rid, fn):
        """Credit a rule, and the rule that introduces it."""
        for x in (rid, by_id[rid]["parent"]):
            if x in by_id:
                fn(by_id[x])

    for t, (ex, secs) in p6.items():
        for rid in ex:
            credit(rid, lambda r: r["p6"].add(t))
        for key in secs:
            for rid in idx.section_members(key):
                by_id[rid]["p6sec"].add(t)
    for f, name, ex, secs, ignored in tests:
        for rid in ex:
            if ignored:
                credit(rid, lambda r: r["failing"].setdefault(f, set()).add(name))
                continue
            credit(rid, lambda r: r["repo"].setdefault(f, set()).add(name))
        for key in secs:
            for rid in idx.section_members(key):
                by_id[rid]["secrefs"].add(f)
    for name, ex in vecs:
        for rid in ex:
            credit(rid, lambda r: r["vec"].append(name))
    for f, prop, ex, secs in props:
        label = "%s: %s" % (f, prop) if prop != "(module)" else "%s (module header)" % f
        for rid in ex:
            credit(rid, lambda r: r["model"].add(label))

    for r in rules:
        r["vec"] = sorted(set(r["vec"]))
        r["exec"] = bool(r["repo"] or r["vec"])
        if r["exec"]:
            r["status"] = "executable"
        elif r["failing"]:
            r["status"] = "failing"
        elif r["id"] in NOT_EXECUTABLE:
            r["status"] = "notexec"
        elif r["p6"]:
            r["status"] = "part9"
        elif r["model"]:
            r["status"] = "model"
        else:
            r["status"] = "none"
    return rules


def cell(s):
    return s.replace("|", "\\|").replace("\n", " ")


def title(r, words=8):
    """A short rule title: the bold lead when it is short, else the first words of the summary."""
    s = r["summary"]
    lead, sep, _rest = s.partition(": ")
    if sep and len(lead.split()) <= words + 2:
        return lead
    w = s.split()
    return " ".join(w[:words]).rstrip(" ,;:.") + ("..." if len(w) > words else "")


def test_files(rules):
    """{file path: short label} for every repository test file that cites a rule; the label is the base name,
    with the folder added where two files share a base name."""
    paths = sorted({f for r in rules for f in list(r["repo"]) + list(r["failing"])})
    base = {}
    for p in paths:
        base.setdefault(p.rsplit("/", 1)[-1], []).append(p)
    out = {}
    for b, ps in base.items():
        for p in ps:
            out[p] = b if len(ps) == 1 else "/".join(p.split("/")[-2:])
    return out


def repo_cell(r, label):
    parts = ["`%s` %d" % (label[f], len(r["repo"][f])) for f in sorted(r["repo"])]
    parts += ["`%s` **fails**" % label[f] for f in sorted(r["failing"])]
    if r["vec"]:
        v = r["vec"]
        parts.append("`%s` %d: %s%s" % (
            VECTORS_JSON.rsplit("/", 1)[-1], len(v), "; ".join("`%s`" % short(n, 60) for n in v[:2]),
            "; +%d more" % (len(v) - 2) if len(v) > 2 else ""))
    return ", ".join(parts) if parts else "none"


def model_cell(r):
    """The TLA+ properties that cite the rule, grouped by model file."""
    if not r["model"]:
        return "none"
    by = {}
    for m in sorted(r["model"]):
        if m.endswith(" (module header)"):
            by.setdefault(m[:-len(" (module header)")], []).append("header")
        else:
            f, _sep, prop = m.partition(": ")
            by.setdefault(f, []).append(prop)
    return "; ".join("`%s`: %s" % (f, ", ".join(by[f])) for f in sorted(by))


def p6_cell(r):
    exact = ["`%s`" % t for t in sorted(r["p6"])]
    sec = sorted(r["p6sec"] - r["p6"])
    if sec:
        exact.append("(section: %s)" % ", ".join("`%s`" % t for t in sec))
    return " ".join(exact) if exact else "none"


STATUS = {
    "executable": "test",
    "failing": "**test fails**",
    "notexec": "not executable",
    "part9": "Part 9 only",
    "model": "model only",
    "none": "**none**",
}



def totals(rules):
    t = {"rules": len(rules)}
    for k in STATUS:
        t[k] = sum(1 for r in rules if r["status"] == k)
    t["withmodel"] = sum(1 for r in rules if r["model"])
    t["withp6"] = sum(1 for r in rules if r["p6"])
    for key, _f, _t in DOCS:
        rs = [r for r in rules if r["doc"] == key]
        t[key] = (len(rs), sum(1 for r in rs if r["exec"]))
    return t


KSR_FILE = "HEART-Kill-Switch-1.0.md"
KSR_RE = re.compile(r"^- \*\*(KSR-\d+)\. (.+?)\*\* (.*)\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*$")


def ksr_rows():
    """HEART Kill Switch 1.0: each requirement KSR-n with the rules and tests it cites, as written there.
    Read for this mapping only: it adds no rule to the matrix."""
    text = read(os.path.join(SPEC, KSR_FILE))
    rows = []
    for ln in (text or "").split("\n"):
        m = KSR_RE.match(ln.strip())
        if m:
            rows.append((m.group(1), m.group(2).rstrip("."), m.group(4).strip().rstrip(".")))
    return rows


def render(rules):
    t = totals(rules)
    label = test_files(rules)
    L = []
    L.append("# HEART-CORTEX kill switch: rule-to-test traceability")
    L.append("")
    L.append("> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in "
             "[HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) and its annexes, API Standard 1.0 Section 7.4, "
             "HEART Command Center 1.0 and HEART Warden 1.0, and in Part 6 Section 6.2.")
    L.append("")
    L.append("Generated by `tools/trace_matrix.py`; do not edit by hand. Rebuild with `python3 tools/trace_matrix.py`; "
             "`--check` prints the summary only. The tool's docstring says how rules and citations are found.")
    L.append("")
    L.append("**Cited by, not verified by.** A test, Part 9 row or model *cites* a rule when it names it: by its ID "
             "(`API-7.4.13`, `CC-6.2.3`, `W-5.9.1`, `Part6-6.2.4` = the fourth bold-lead paragraph of Part 6 "
             "Section 6.2), in words (\"7.4 rule 13\", \"Warden 1.0, Section 5 rule 7\"), or through a Part 9 test "
             "ID. A citation does not show that the test checks the rule fully; no rule is yet marked as verified by "
             "a review of its tests.")
    L.append("")
    L.append("How citations are found (explicit citation only, no matching on words):")
    L.append("")
    L.append("- **Part 9 tests**: a P6 row of Part 9 that cites the rule. A bare \"rule N\" in a P6 row is API Standard "
             "7.4 rule N. A row that cites only the rule's section is shown as *section* and does not count.")
    L.append("- **Repository tests**: a test whose name, body, the comment or docstring just above it, or the banner "
             "comment of its part of the file, cites the rule or a Part 9 test ID that cites it. A bare \"rule N\" "
             "counts as API Standard 7.4 rule N only in a file whose header cites Section 7.4; a bare \"Section N rule "
             "M\" counts for the Warden or the Command Center only in a file whose header names that document.")
    L.append("- **Vectors**: a kill-switch vector in `%s` counts through its `rule` member (an API Standard 7.4 rule "
             "number) and through rules cited in its name." % VECTORS_JSON)
    L.append("- **TLA+ properties**: a property in `heart-core-rs/formal/` whose comment, or whose line in "
             "`formal/README.md`, cites the rule; and the rules a model's header comment cites (shown as *header*).")
    L.append("- A sub-rule's citation also counts for the rule that introduces it, not the other way round.")
    L.append("- A test marked to be skipped (`#[ignore]`, `test.skip`) never counts: one that cites a rule shows "
             "that the code breaks it, and is listed under Tests that fail.")
    L.append("")
    L.append("**Kind**: *test* = an executable repository test or vector cites it; *not executable* = only a hardware, "
             "controller, review, certification or ceremony check can (see Not executable); *model only*, "
             "*Part 9 only*, *test fails* and *none* as named.")
    L.append("")
    L.append("## Totals")
    L.append("")
    L.append("| | Rules | With an executable test |")
    L.append("|---|---|---|")
    for key, _f, title_ in DOCS:
        n, e = t[key]
        L.append("| %s | %d | %d |" % (title_, n, e))
    L.append("| **All** | **%d** | **%d** |" % (t["rules"], t["executable"]))
    L.append("")
    L.append("Not executable in software: **%d**. Model only: **%d**. Part 9 only: **%d**. Only failing tests: **%d**. "
             "Cited by nothing: **%d**. Cited by a Part 9 row: %d; by a model property: %d." % (
                 t["notexec"], t["model"], t["part9"], t["failing"], t["none"], t["withp6"], t["withmodel"]))
    L.append("")
    L.append("## Rules")
    L.append("")
    L.append("*Cited by* shows each repository test file with its number of citing tests (full paths under "
             "Test files), then the citing vectors: their count and the first two names. *TLA+ properties* names "
             "every model property that cites the rule, by model file. *Section* = a Part 9 row that cites only "
             "the rule's section (does not count).")
    for key, fname, title_ in DOCS:
        L.append("")
        L.append("### %s" % title_)
        L.append("")
        rows = [r for r in rules if r["doc"] == key]
        if not rows:
            L.append("No rule found (`%s`)." % fname)
            continue
        L.append("| Rule | Title | Kind | Part 9 tests | Cited by | TLA+ properties |")
        L.append("|---|---|---|---|---|---|")
        for r in rows:
            L.append("| `%s` | %s | %s | %s | %s | %s |" % (
                r["id"], cell(title(r)), STATUS[r["status"]], cell(p6_cell(r)), cell(repo_cell(r, label)),
                cell(model_cell(r))))
    L.append("")
    L.append("## HEART Kill Switch 1.0 requirements")
    L.append("")
    krs = ksr_rows()
    if krs:
        L.append("Each KSR of `%s` with the rules and tests it cites, as written there." % KSR_FILE)
        L.append("")
        L.append("| Requirement | Title | Rules and tests it cites |")
        L.append("|---|---|---|")
        for k, title_, src in krs:
            L.append("| `%s` | %s | %s |" % (k, cell(plain(title_)), cell(src)))
    else:
        L.append("No requirement found.")
    L.append("")
    L.append("## Gaps")
    L.append("")
    L.append("### Tests that fail")
    L.append("")
    bad = [r for r in rules if r["failing"]]
    if bad:
        L.append("Skipped tests that check a rule the code breaks today (run with `cargo test -p heart-core -- --ignored`).")
        L.append("")
        for r in bad:
            L.append("- `%s`: %s" % (r["id"], "; ".join(
                "`%s`: %s" % (label[f], ", ".join("`%s`" % n for n in sorted(r["failing"][f]))) for f in sorted(r["failing"]))))
    else:
        L.append("None.")
    L.append("")
    L.append("### Not executable")
    L.append("")
    ne = [r for r in rules if r["status"] == "notexec"]
    if ne:
        L.append("| Rule | Kind | The check that covers it |")
        L.append("|---|---|---|")
        for r in ne:
            kind, why = NOT_EXECUTABLE[r["id"]]
            L.append("| `%s` | %s | %s |" % (r["id"], kind, cell(why)))
    else:
        L.append("None.")
    L.append("")
    L.append("### Not yet covered")
    L.append("")
    gaps = [r for r in rules if r["status"] in ("none", "part9", "model")]
    if gaps:
        L.append("No executable test cites these rules yet; each line says what test would.")
        L.append("")
        for r in gaps:
            L.append("- `%s` (%s): %s" % (r["id"], STATUS[r["status"]], gap_note(r)))
    else:
        L.append("None.")
    L.append("")
    L.append("## Test files")
    L.append("")
    L.append("Paths are relative to the repository root.")
    L.append("")
    for p, lab in sorted(label.items(), key=lambda x: x[1]):
        L.append("- `%s`: `%s`" % (lab, p))
    L.append("")
    return "\n".join(L), t



def main(argv):
    rules = build()
    text, t = render(rules)
    if "--check" not in argv:
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    ids = {r["id"] for r in rules}
    for rid in sorted(set(NOT_EXECUTABLE) - ids):
        print("trace_matrix: warning: NOT_EXECUTABLE names %s, which is not a rule" % rid)
    if "--gaps" in argv:
        for r in rules:
            if r["status"] in ("none", "part9", "model", "failing"):
                print("%-14s %-6s %s" % (r["id"], r["status"], short(r["summary"], 110)))
    print("trace_matrix: %d rules, %d with an executable test, %d not executable, %d with failing tests only, "
          "%d Part 9 only, %d model only, %d not yet covered" % (
              t["rules"], t["executable"], t["notexec"], t["failing"], t["part9"], t["model"], t["none"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
