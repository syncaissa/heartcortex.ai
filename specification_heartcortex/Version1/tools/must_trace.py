#!/usr/bin/env python3
"""must_trace.py: is every requirement tested?

    python3 tools/must_trace.py                   # summary per document
    python3 tools/must_trace.py --list            # also every requirement clause that cites no test
    python3 tools/must_trace.py --check           # fail if requirement clauses without a test went up
    python3 tools/must_trace.py --write-baseline  # record today's counts in must_trace_baseline.json

It reads the normative documents of HEART-CORTEX 1.0 Candidate and 1.1 Candidate (the set
below; a document that does not exist yet is shown as absent) and counts every **requirement
clause**: a numbered clause (`**HC 6.2.3(5)**`, read by tools/hc_register.py) whose text
uses "shall" or "shall not" (outside code spans, quotes and emphasis; a list item under a
lead-in such as "An A3 system shall:" reads as lead-in + item). Clauses stand only in
normative sections. A section is informative when its heading says "(informative)", when the
document's status line names it as informative ("Normative, except Sections 1 and 9
(informative)"), or when it is "In one minute" or "Open items". A document whose status
line says "Informative:" has no clause to count.

A requirement clause counts as **tested** when the paragraph, list item or table row it
stands in (with its lead-in):

  - cites a Part 9 test ID (P2-A1-1, P6-GATE, SEC-03-TOKEN-EXPIRED ...) that
    Part 9, Section 6 lists; or
  - stands inside, or cites, a numbered kill-switch rule (API Standard 7.4,
    HEART Command Center 1.0, HEART Warden 1.0, Part 6 Section 6.2, written
    as API-7.4.13, "7.4 rule 13", "Warden 1.0, Section 5 rule 7" ...) that
    tools/trace_matrix.py maps to an executable test or a Part 9 test.

A clause inside or citing such a rule that trace_matrix lists as not executable
(hardware, inspection, review) counts as **not executable**. Every other requirement
clause is **untested**.

--check is a ratchet for continuous integration: it fails only when the total
number of untested requirement clauses is higher than in the baseline file. Moving
text between documents, or adding tested clauses, never fails it. Write a new
baseline only when the number goes down, or when a change request accepts a
rise. Output is deterministic. Python 3 standard library only.

(Until 9 Dec 2026 the unit was the sentence with MUST in capitals: 907 sentences, 214
untested. Since the switch to ISO wording and numbered clauses it is the requirement
clause: 844 clauses, 206 untested, on the same text.)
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

# The normative set of HEART-CORTEX 1.0 Candidate, in reading order, then the 1.1 Candidate documents.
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
    # HEART-CORTEX 1.1 Candidate
    ("Agents", "HEART-Agents-1.1.md"),
    ("AI Inputs", "HEART-AI-Inputs-1.1.md"),
    ("Physical AI", "HEART-Physical-AI-1.1.md"),
    ("AI Judgement", "HEART-AI-Judgement-and-People-1.1.md"),
    ("Model Lifecycle", "HEART-Model-Lifecycle-1.1.md"),
    ("Medical Robots", "HEART-Medical-Robots-1.1.md"),
]

ALWAYS_INFORMATIVE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:In one minute|Open items)\b", re.I)
TEST_ID = re.compile(r"(?<![\w-])((?:P\d|SEC)-[A-Z0-9]+(?:-[A-Z0-9]+)*)")
LIST_ITEM = re.compile(r"^\s*(?:\d+\.|[-*])\s+")
CODE_SPAN = re.compile(r"`[^`]*`")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*(\"])")


def read(name):
    try:
        with open(os.path.join(SPEC, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def norm(line):
    line = LIST_ITEM.sub("", tm.strip_hc_tags(line).strip())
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
    for _sec, raw in section_blocks(text):
        yield [x.strip() for x in raw]


def section_blocks(text):
    """Yield (section, raw lines) for each normative block of a document: paragraphs, list items and table rows.
    The section is the number of the nearest numbered heading above the block ("2.3"), or None. The lines keep
    their indentation (tools/hc_register.py reads list numbers and nesting from it)."""
    for sec, raw, _at in section_blocks_at(text):
        yield sec, raw


def section_blocks_at(text):
    """As section_blocks, with the index of the block's first line in text.split("\n") (the lines of a block are
    consecutive)."""
    whole, nums, names = status_skips(text)
    if whole:
        return
    skip_level = None
    fence = False
    cur = []
    stack = []          # (heading level, its section number or None)

    def section():
        for _lv, n in reversed(stack):
            if n is not None:
                return n
        return None

    start = [0]

    def flush():
        if cur:
            out = (list(cur), start[0])
            cur.clear()
            return out
        return None

    for i, ln in enumerate(text.split("\n")):
        if ln.lstrip().startswith("```"):
            b = flush()
            if b:
                yield section(), b[0], b[1]
            fence = not fence
            continue
        if fence:
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if h:
            b = flush()
            if b:
                yield section(), b[0], b[1]
            level, title = len(h.group(1)), h.group(2).strip()
            num = re.match(r"^(\d+(?:\.\d+)*)\.?\s", title)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, num.group(1) if num else None))
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None:
                informative = ("(informative)" in title.replace("*", "") or ALWAYS_INFORMATIVE.match(title)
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
                yield section(), b[0], b[1]
            continue
        if s.startswith("|"):
            b = flush()
            if b:
                yield section(), b[0], b[1]
            if not re.match(r"^\|[\s|:-]+\|$", s):
                yield section(), [ln], i
            continue
        if LIST_ITEM.match(ln):
            b = flush()
            if b:
                yield section(), b[0], b[1]
        if not cur:
            start[0] = i
        cur.append(ln)
    b = flush()
    if b:
        yield section(), b[0], b[1]


def kill_switch_rules(rules=None):
    """Rule statuses from trace_matrix: {file: {normalised body line: status}}, the index and {rule ID: status}.
    `rules` is trace_matrix.build()'s result when the caller has it already."""
    if rules is None:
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
    import hc_register  # noqa: E402  (imports this module; imported here to avoid a cycle)
    p9 = read(PART9) or ""
    test_ids = set(re.findall(r"^\| `((?:P\d|SEC)-[A-Z0-9-]+)` \| (?:critical|must|should|may) \|", p9, re.M))
    by_line, idx, by_id = kill_switch_rules()
    report = []
    for label, fname in DOCS:
        text = read(fname)
        row = {"doc": label, "file": fname, "present": text is not None,
               "clauses": 0, "tested": 0, "notexec": 0, "untested": 0, "untestedClauses": []}
        if text is not None:
            for c in hc_register.clauses(fname, text)[0]:
                if not any(w.startswith("shall") for w in hc_register.keywords(c["text"], iso=True)):
                    continue
                st = judge(c["lines"], fname, test_ids, by_line, idx, by_id)
                row["clauses"] += 1
                row[st] += 1
                if st == "untested":
                    row["untestedClauses"].append("%s %s" % (c["hc"], tm.short(c["text"], 200)))
        report.append(row)
    return report


def totals(report):
    t = {"clauses": 0, "tested": 0, "notexec": 0, "untested": 0}
    for r in report:
        for k in t:
            t[k] += r[k]
    return t


def print_summary(report, listing=False):
    print("| Document | Requirement clauses | Tested | Not executable | Untested |")
    print("|---|---|---|---|---|")
    for r in report:
        if not r["present"]:
            print("| %s | absent | | | |" % r["doc"])
            continue
        print("| %s | %d | %d | %d | %d |" % (r["doc"], r["clauses"], r["tested"], r["notexec"], r["untested"]))
    t = totals(report)
    print("| **All** | **%d** | **%d** | **%d** | **%d** |" % (t["clauses"], t["tested"], t["notexec"], t["untested"]))
    if listing:
        for r in report:
            if r["untestedClauses"]:
                print("\n## %s (%s)" % (r["doc"], r["file"]))
                for s in r["untestedClauses"]:
                    print("- " + s)
    print("must_trace: %d requirement clauses, %d tested, %d not executable, %d untested" % (
        t["clauses"], t["tested"], t["notexec"], t["untested"]))


def baseline_of(report):
    return {
        "note": "Written by tools/must_trace.py --write-baseline. Unit: the requirement clause (a numbered HC clause "
                "with shall or shall not). --check fails if 'untested' in total rises.",
        "total": totals(report),
        "documents": {r["doc"]: {k: r[k] for k in ("clauses", "tested", "notexec", "untested")}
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
                print("must_trace: note: %s has %d untested requirement clauses, %d in the baseline" % (
                    r["doc"], r["untested"], b["untested"]))
        if now > was:
            print("must_trace: FAILED: %d untested requirement clauses, more than the baseline's %d. "
                  "Cite a Part 9 test in each new clause (see --list)." % (now, was))
            return 1
        print("must_trace: check passed: %d untested requirement clauses, baseline %d" % (now, was))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
