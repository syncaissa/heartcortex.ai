#!/usr/bin/env python3
"""must_trace.py: is every MUST tested?

    python3 tools/must_trace.py                   # summary per document
    python3 tools/must_trace.py --list            # also every MUST sentence that cites no test
    python3 tools/must_trace.py --check           # fail if MUST sentences without a test went up
    python3 tools/must_trace.py --write-baseline  # record today's counts in must_trace_baseline.json

It reads the normative documents of HEART-CORTEX 1.0 Candidate (the set in the
streamline conventions; a document that does not exist yet is shown as absent)
and finds every sentence with MUST or MUST NOT in capitals, outside code blocks,
code spans, block quotes and informative sections. A section is informative when its heading
says "(informative)", when the document's status line names it as informative
("Normative, except Sections 1 and 9 (informative)"), or when it is "In one
minute" or "Open items". A document whose status line says "Informative:" has
no MUST to count.

A MUST sentence counts as **tested** when the sentence, or the paragraph, list
item or table row it stands in:

  - cites a Part 9 test ID (P2-A1-1, P6-GATE, SEC-03-TOKEN-EXPIRED ...) that
    Part 9, Section 6 lists; or
  - stands inside, or cites, a numbered kill-switch rule (API Standard 7.4,
    HEART Command Center 1.0, HEART Warden 1.0, Part 6 Section 6.2, written
    as API-7.4.13, "7.4 rule 13", "Warden 1.0, Section 5 rule 7" ...) that
    tools/trace_matrix.py maps to an executable test or a Part 9 test.

A sentence inside or citing such a rule that trace_matrix lists as not
executable (hardware, inspection, review) counts as **not executable**. Every
other MUST sentence is **untested**.

--check is a ratchet for continuous integration: it fails only when the total
number of untested MUST sentences is higher than in the baseline file. Moving
text between documents, or adding tested MUSTs, never fails it. Write a new
baseline only when the number goes down, or when a change request accepts a
rise. Output is deterministic. Python 3 standard library only.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.dirname(HERE)
BASELINE = os.path.join(HERE, "must_trace_baseline.json")
PART9 = "HEART-Part-9-Testing-and-Certification-1.0.md"

sys.path.insert(0, HERE)
import trace_matrix as tm  # noqa: E402  (same folder, standard library only)

# The normative set of HEART-CORTEX 1.0 Candidate, in reading order.
DOCS = [
    ("Part 1", "HEART-Part-1-Basics-1.0.md"),
    ("Part 2", "HEART-Part-2-Autonomy-Levels-1.0.md"),
    ("Part 3", "HEART-Part-3-Information-Model-1.0.md"),
    ("Part 4", "HEART-Part-4-Connections-1.0.md"),
    ("Part 5", "HEART-Part-5-Privacy-1.0.md"),
    ("Part 6", "HEART-Part-6-Human-Control-and-Safety-1.0.md"),
    ("Part 7 (Core)", "HEART-Core-Standard-1.0.md"),
    ("Part 8", "HEART-Part-8-Product-Fit-1.0.md"),
    ("Signal Tables", "HEART-Signal-Tables-1.0.md"),
    ("Part 9", PART9),
    ("Kill Switch", "HEART-Kill-Switch-1.0.md"),
    ("Command Center", "HEART-Command-Center-1.0.md"),
    ("Warden", "HEART-Warden-1.0.md"),
    ("Hub (Monitor)", "HEART-Monitor-1.0.md"),
    ("API Standard", "HEART-API-Standard-1.0.md"),
]

ALWAYS_INFORMATIVE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:In one minute|Open items)\b", re.I)
MUST = re.compile(r"\bMUST\b")
TEST_ID = re.compile(r"(?<![\w-])((?:P\d|SEC)-[A-Z0-9]+(?:-[A-Z0-9]+)*)")
LIST_ITEM = re.compile(r"^\s*(?:\d+\.|[-*])\s+")
CODE_SPAN = re.compile(r"`[^`]*`")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*(\"])")


def has_must(text):
    """MUST in capitals, outside `code spans` (where the keyword is named, not used)."""
    return bool(MUST.search(CODE_SPAN.sub("", text)))


def read(name):
    try:
        with open(os.path.join(SPEC, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def norm(line):
    line = LIST_ITEM.sub("", line.strip())
    return re.sub(r"\s+", " ", line).strip()


def status_skips(text):
    """(whole document informative?, section numbers, section names) from the status line."""
    for ln in text.split("\n")[:40]:
        if ln.startswith("> **Status:**"):
            if re.search(r"\bInformative:", ln):
                return True, set(), set()
            m = re.search(r"\bexcept\b(.*?)\(informative\)", ln)
            if not m:
                return False, set(), set()
            part = m.group(1)
            names = set(re.findall(r"\"([^\"]+)\"", part))
            nums = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)*(?![\w])", re.sub(r"\"[^\"]*\"", "", part)))
            return False, nums, names
    return False, set(), set()


def blocks(text):
    """Yield the normative blocks of a document: paragraphs, list items and table rows."""
    whole, nums, names = status_skips(text)
    if whole:
        return
    skip_level = None
    fence = False
    cur = []

    def flush():
        if cur:
            out = [x.strip() for x in cur]
            cur.clear()
            return out
        return None

    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            b = flush()
            if b:
                yield b
            fence = not fence
            continue
        if fence:
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if h:
            b = flush()
            if b:
                yield b
            level, title = len(h.group(1)), h.group(2).strip()
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None:
                num = re.match(r"^(\d+(?:\.\d+)*)\.?\s", title)
                informative = ("(informative)" in title or ALWAYS_INFORMATIVE.match(title)
                               or (num and any(num.group(1) == n or num.group(1).startswith(n + ".") for n in nums))
                               or any(title.startswith(n) for n in names))
                if informative and level >= 2:
                    skip_level = level
            continue
        if skip_level is not None:
            continue
        s = ln.strip()
        if not s or s.startswith(">") or s == "---":
            b = flush()
            if b:
                yield b
            continue
        if s.startswith("|"):
            b = flush()
            if b:
                yield b
            if not re.match(r"^\|[\s|:-]+\|$", s):
                yield [s]
            continue
        if LIST_ITEM.match(ln):
            b = flush()
            if b:
                yield b
        cur.append(ln)
    b = flush()
    if b:
        yield b


def kill_switch_rules():
    """Rule statuses from trace_matrix: {file: {normalised body line: status}}, the index and {rule ID: status}."""
    rules = tm.build()
    idx = tm.Index(rules)
    files = {key: fname for key, fname, _t in tm.DOCS}
    by_line = {}
    by_id = {}
    rank = {"tested": 2, "notexec": 1, "untested": 0}
    for r in rules:
        st = "tested" if r["status"] in ("executable", "part9") else "notexec" if r["status"] == "notexec" else "untested"
        by_id[r["id"]] = st
        lines = by_line.setdefault(files[r["doc"]], {})
        for ln in r["body"]:
            n = norm(ln)
            if n and rank[st] >= rank[lines.get(n, "untested")]:
                lines[n] = st
    return by_line, idx, by_id


def judge(lines_of_block, fname, test_ids, by_line, idx, by_id):
    """'tested', 'notexec' or 'untested' for one block (a list of its lines)."""
    block = " ".join(lines_of_block)
    if any(t in test_ids for t in TEST_ID.findall(block)):
        return "tested"
    best = "untested"
    lines = by_line.get(fname, {})
    for part in lines_of_block:
        st = lines.get(norm(part))
        if st == "tested":
            return "tested"
        if st == "notexec":
            best = "notexec"
    cited = set(tm.canonical(block, idx)) | set(tm.prose(block, idx)[0])
    sts = {by_id.get(c, "untested") for c in cited}
    if "tested" in sts:
        return "tested"
    if "notexec" in sts:
        best = "notexec"
    return best


def measure():
    p9 = read(PART9) or ""
    test_ids = set(re.findall(r"^\| `((?:P\d|SEC)-[A-Z0-9-]+)` \| (?:critical|must|should|may) \|", p9, re.M))
    by_line, idx, by_id = kill_switch_rules()
    report = []
    for label, fname in DOCS:
        text = read(fname)
        row = {"doc": label, "file": fname, "present": text is not None,
               "must": 0, "tested": 0, "notexec": 0, "untested": 0, "untestedSentences": []}
        if text is not None:
            for bl in blocks(text):
                b = " ".join(bl)
                if b.startswith("|"):
                    sents = [b] if has_must(b) else []
                else:
                    sents = [x for x in SENTENCE_END.split(b) if has_must(x)]
                if not sents:
                    continue
                st = judge(bl, fname, test_ids, by_line, idx, by_id)
                for x in sents:
                    row["must"] += 1
                    row[st] += 1
                    if st == "untested":
                        row["untestedSentences"].append(tm.short(x, 200))
        report.append(row)
    return report


def totals(report):
    t = {"must": 0, "tested": 0, "notexec": 0, "untested": 0}
    for r in report:
        for k in t:
            t[k] += r[k]
    return t


def print_summary(report, listing=False):
    print("| Document | MUST sentences | Tested | Not executable | Untested |")
    print("|---|---|---|---|---|")
    for r in report:
        if not r["present"]:
            print("| %s | absent | | | |" % r["doc"])
            continue
        print("| %s | %d | %d | %d | %d |" % (r["doc"], r["must"], r["tested"], r["notexec"], r["untested"]))
    t = totals(report)
    print("| **All** | **%d** | **%d** | **%d** | **%d** |" % (t["must"], t["tested"], t["notexec"], t["untested"]))
    if listing:
        for r in report:
            if r["untestedSentences"]:
                print("\n## %s (%s)" % (r["doc"], r["file"]))
                for s in r["untestedSentences"]:
                    print("- " + s)
    print("must_trace: %d MUST sentences, %d tested, %d not executable, %d untested" % (
        t["must"], t["tested"], t["notexec"], t["untested"]))


def baseline_of(report):
    return {
        "note": "Written by tools/must_trace.py --write-baseline. --check fails if 'untested' in total rises.",
        "total": totals(report),
        "documents": {r["doc"]: {k: r[k] for k in ("must", "tested", "notexec", "untested")}
                      for r in report if r["present"]},
    }


def main(argv):
    report = measure()
    print_summary(report, listing="--list" in argv)
    if "--write-baseline" in argv:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
            json.dump(baseline_of(report), f, indent=2, sort_keys=True)
            f.write("\n")
        print("must_trace: baseline written to tools/%s" % os.path.basename(BASELINE))
        return 0
    if "--check" in argv:
        try:
            with open(BASELINE, encoding="utf-8") as f:
                base = json.load(f)
        except (OSError, ValueError) as e:
            print("must_trace: FAILED: no readable baseline (%s); run --write-baseline" % e)
            return 1
        now = totals(report)["untested"]
        was = base["total"]["untested"]
        for r in report:
            b = base["documents"].get(r["doc"])
            if r["present"] and b and r["untested"] > b["untested"]:
                print("must_trace: note: %s has %d untested MUST sentences, %d in the baseline" % (
                    r["doc"], r["untested"], b["untested"]))
        if now > was:
            print("must_trace: FAILED: %d untested MUST sentences, more than the baseline's %d. "
                  "Cite a Part 9 test in each new MUST (see --list)." % (now, was))
            return 1
        print("must_trace: check passed: %d untested MUST sentences, baseline %d" % (now, was))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
