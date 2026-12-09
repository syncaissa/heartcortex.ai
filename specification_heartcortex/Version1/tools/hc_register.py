#!/usr/bin/env python3
"""hc_register.py: the HC rule register, every requirement of HEART-CORTEX once, with a permanent number.

    python3 tools/hc_register.py --build [--base DIR] [--force]  # first run only: write rules/hc-register.json
    python3 tools/hc_register.py --tag                           # print each rule's tag and tier marker in its document
    python3 tools/hc_register.py --sync                          # after a document edit: register follows the tags
    python3 tools/hc_register.py --check                         # CI: documents and register agree
    python3 tools/hc_register.py --since                         # recompute every rule's since from the 1.0 text
    python3 tools/hc_register.py --rebaseline                    # knownUntested := the shall rules untested today
    python3 tools/hc_register.py --apply PATCH.json              # set tier, upgrades, aliases ... from a patch file
    python3 tools/hc_register.py --md HC-RULES.md                # the register for the website and repository
    python3 tools/hc_register.py --tex OUT.tex [--print]         # the register for the book; --print: the printed
                                                                 # book's cut (every active rule, its tier, version
                                                                 # mark, text, tests and evidence, but no informative
                                                                 # notes and no lookup tables: the key points to
                                                                 # HC-RULES.md, which --md always writes in full).
                                                                 # --print also shortens the evidence to one word or
                                                                 # two (Built / Specified / Not executable: <kind>),
                                                                 # set flush right at the end of the rule's last line,
                                                                 # with "Tests: ..." only for a cited test the rule's
                                                                 # text does not name; and tightens the spacing (rule
                                                                 # text 8 pt on 9 pt). For KDP's 828-page limit.
    python3 tools/hc_register.py --stats [--review]              # counts and the tier review list (Markdown)

The design is in REGISTER-DESIGN.md and the clause style in CLAUSE-STYLE.md (owner decisions of 9 Dec 2026).

**The tag is the key.** Every rule is printed in its document with its number and tier, at the start of its
sentence, list item or table cell:

    **HC 6.2.3(5)** *[Advanced; upgrades HC 6.2.3(1)]* When the Autonomy Level is below 5, the system shall ...

The register follows the tag, not the text: a rule can be rewritten freely and keeps its number. A clause runs from
its tag to the next tag or the end of its paragraph; a tag in a list item or table row takes the whole item or row
(with its indented paragraphs and bullets; a tag inside it starts a sub-clause). A list item under a lead-in
("An A3 system shall:") reads as lead-in + item. The register's `text` is the clause without its tag and marker.

**Numbers.** `HC <doc>.<section>(<n>)`, sub-clauses `HC <doc>.<section>(<n>)(<a>)`: the document's fixed number
(DOCS below), a section number and the rule's number in that section. A number is never changed or reused: a new
clause takes the next free `n` of its section (the highest ever given, withdrawn included, plus one) or the next
free letter under its parent, whose number stays. A rule whose tag is removed is kept as `state: withdrawn`
(optionally `mergedInto`). Write the new tag in the document and run --sync, or leave a new requirement untagged and
let --tag number it.

**--tag** writes the tier marker of every tag from the register, and tags each untagged requirement unit (a list
item, a table row or a sentence with `shall` / `shall not`, or MUST/SHOULD/MAY in capitals, in a normative section):
with the number of the untagged active rule whose text it holds, else a new number.

**--sync** reads every tagged clause: an active rule gets its `text`, verb, tests, old IDs, evidence and status from
it; a new valid tag becomes a new rule; an active rule with no tag becomes withdrawn. A tag of a withdrawn rule or an
invalid new number stops it (nothing written).

**--check fails** when a tag names no active rule, an active rule has no tag or more than one, a tag stands outside a
normative clause (an informative section, a note, a code block), a `shall` stands in a normative section outside
every clause, a tier marker differs from the register (run --tag), a rule's text, tests or old IDs differ from its
clause (run --sync), a number is malformed or a sub-clause has no parent, a tier or upgrade is invalid (unknown or
withdrawn target, the rule itself, a cycle), `mergedInto` is not a list of other rules, or a `shall` has no
test and is not `not-executable` and is not in the register's knownUntested list (a ratchet, like must_trace's
baseline).

**--apply PATCH.json**: a list (or `{"patches": [...]}`) of `{"hc": "HC ...", "set": {...}}` with any of `tier`,
`upgrades` (the full list), `aliases` (added), `appliesTo`, `state`, `mergedInto`, `evidence` (the full list),
`status`, `since`. `mergedInto` is a list of HC numbers, the first where the rule mainly went (a string is
read as a list of one). The whole register is validated before it is written; a patch that breaks a rule writes nothing.

**Old IDs, tests and evidence.** Old IDs (aliases) are the kill-switch rule IDs of tools/trace_matrix.py
(API-7.4.n, CC-x.y.z, W-x.y.z, Part6-6.2.n) whose text holds the clause, and KSR-n. Tests are the Part 9 test IDs the
clause's paragraph, list item or row cites (without the text of its sub-clauses), plus those that cite its
kill-switch rule or a rule it cites (as must_trace judges "tested"). A sub-clause `(n)(a)` gets only the tests its
own text cites, and evidence only through the old IDs set on it: a tagged lead-in's citation is its parent's, unless
the lead-in says it covers every item ("(tests ... for every item)"); an untagged lead-in is part of each item. Evidence is where a test or rule was actually run, read from the result files only: the
reference HEART-Rating run (test-results/logs/rating-reference-heartd.txt), the conformance results
(heart-core-rs/conformance/*-results.json), repository tests that cite the test or rule with their suite's line in
test-results/SUMMARY.txt, kill-switch vectors, the TLA+ and proof results (heart-core-rs/formal/results/), and
rules/evidence-map.json when it exists (`{"tests": {test ID: [item]}, "rules": {old ID or HC number: [item]}}`).
No result is ever made up: with none found, evidence is `kind: none`.

**Status.** `specified` for a rule with no evidence (every 1.1 rule until it is built); `not-executable` for a rule
only a hardware, review or ceremony check can test (trace_matrix's NOT_EXECUTABLE, as must_trace judges); `built`
when evidence of a run exists.

**Tier.** The first pass was automatic and conservative (a rule is Basic unless a reason says Advanced);
`tierBasis` gives the reason and `tierConfidence` how sure it is (`reviewed` once set by --apply). `upgrades` names
the rules an Advanced rule tightens: any active rule, Basic or Advanced, of any document, as long as no
upgrade cycle forms. --sync never changes a tier.

Python 3 standard library only. Output is deterministic.
"""

import difflib
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import must_trace as mt  # noqa: E402  (same folder, standard library only)
import trace_matrix as tm  # noqa: E402

REPO = tm.REPO                                  # the repository root (results, tests, heart-rating)
REGISTER = os.path.join(SPEC, "rules", "hc-register.json")
EVIDENCE_MAP = os.path.join(SPEC, "rules", "evidence-map.json")
SPEC_REL = tm.SPEC_REL

# Document numbers, fixed forever (REGISTER-DESIGN.md). The documents and their order are must_trace's.
DOC_NUMBERS = {
    "HEART-Part-1-Basics-1.0.md": 1,
    "HEART-Part-2-Autonomy-Levels-1.0.md": 2,
    "HEART-Part-3-Information-Model-1.0.md": 3,
    "HEART-Part-4-Connections-1.0.md": 4,
    "HEART-Part-5-Privacy-1.0.md": 5,
    "HEART-Part-6-Human-Control-and-Safety-1.0.md": 6,
    "HEART-Core-Standard-1.0.md": 7,
    "HEART-Part-8-Product-Fit-1.0.md": 8,
    "HEART-Part-9-Testing-and-Certification-1.0.md": 9,
    "HEART-Kill-Switch-1.0.md": 10,
    "HEART-Command-Center-1.0.md": 11,
    "HEART-Warden-1.0.md": 12,
    "HEART-Monitor-1.0.md": 13,
    "HEART-API-Standard-1.0.md": 14,
    "HEART-Signal-Tables-1.0.md": 15,
    "HEART-Agents-1.1.md": 16,
    "HEART-AI-Inputs-1.1.md": 17,
    "HEART-Physical-AI-1.1.md": 18,
    "HEART-AI-Judgement-and-People-1.1.md": 19,
    "HEART-Model-Lifecycle-1.1.md": 20,
    "HEART-Medical-Robots-1.1.md": 21,
}
DOCS = sorted(((DOC_NUMBERS[f], label, f) for label, f in mt.DOCS), key=lambda d: d[0])
LABEL = {f: label for _n, label, f in DOCS}
NUMBER = {f: n for n, _l, f in DOCS}
BY_NUMBER = {n: f for n, _l, f in DOCS}
V11 = {f for f in DOC_NUMBERS if f.endswith("-1.1.md")}
KILL_SWITCH_DOCS = {"HEART-Kill-Switch-1.0.md", "HEART-Command-Center-1.0.md", "HEART-Warden-1.0.md"}
PART9 = mt.PART9

VERBS = ["shall", "shall not", "should", "should not", "may"]
# Outside a tagged clause a requirement is found only by `shall` (or a BCP 14 word in capitals, before the switch):
# lowercase should and may are plain English there. Inside a clause, all five ISO words count.
KEYWORD = re.compile(r"\b(MUST NOT|MUST|SHALL NOT|SHALL|SHOULD NOT|SHOULD|MAY)\b|\b(shall not|shall)\b")
KEYWORD_ISO = re.compile(r"\b(MUST NOT|MUST|SHALL NOT|SHALL|SHOULD NOT|SHOULD|MAY|shall not|shall|should not|should|may)\b")
# A requirement word that is named, not used: in quotes or emphasis ("shall", *may*, **MUST**).
NAMED = re.compile(r"([\"“'*_]+)(shall not|shall|should not|should|may|must not|must)([\"”'*_]+)", re.I)
NUMBERED = re.compile(r"^(\s*)(\d+)\.\s+")
BULLET = re.compile(r"^(\s*)[-*]\s+")
HC_RE = re.compile(r"^HC (\d+)\.([0-9.]+|0)\((\d+(?:\.\d+)?)\)(?:\(([a-z])\))?$")
TAG_BODY = r"HC \d+\.[0-9.]+\(\d+(?:\.\d+)?\)(?:\([a-z]\))?"
# "**HC 6.2.3(5)** *[Advanced; upgrades HC 6.2.3(1)]* ": group 1 the number, 2 the tier, 3 the upgrades
TAG = re.compile(r"\*\*(" + TAG_BODY + r")\*\*(?:[ \t]+\*\[(Basic|Advanced)(?:; upgrades ([^\]]*))?\]\*)?[ \t]*")
TEST_ID = mt.TEST_ID


# ---------------------------------------------------------------- text helpers

def strip_tags(text):
    return TAG.sub("", text)


def used(text):
    """The text with code spans, tags and named requirement words removed: what is left uses its words."""
    return NAMED.sub(" ", mt.CODE_SPAN.sub("", strip_tags(text)))


def keywords(text, iso=False):
    """The requirement verbs of a text, in order, as ISO words. iso: lowercase should/may count too (in a clause)."""
    rx = KEYWORD_ISO if iso else KEYWORD
    out = []
    for m in rx.finditer(used(text)):
        w = m.group(0).lower().replace("must", "shall")
        out.append(w)
    return out


def marker(e):
    """The tier marker printed after a tag."""
    if e["tier"] == "advanced":
        return "*[Advanced%s]*" % ("; upgrades " + ", ".join(e["upgrades"]) if e["upgrades"] else "")
    return "*[Basic]*"


def tag_of(e):
    return "**%s** %s " % (e["hc"], marker(e))


def has_req(text):
    return bool(keywords(text))


def verb_of(text, iso=True):
    """The strongest verb family of a clause (shall > should > may); within it, the first written."""
    ws = keywords(text, iso)
    for fam in ("shall", "should", "may"):
        for w in ws:
            if w.startswith(fam):
                return w
    return ws[0] if ws else ""


def key(text):
    """Normalised text for matching: no tags, ISO verbs, one space, lower case."""
    t = re.sub(r"\bMUST NOT\b", "shall not", strip_tags(text))
    t = re.sub(r"\bMUST\b", "shall", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def nkey(n, sub=""):
    """Sort key for a rule number: 5 < 5(a) < 5.1 < 6."""
    return tuple(int(x) for x in str(n).split(".")) + ((0,) if not sub else (0, ord(sub)))


def sec_key(s):
    return tuple(int(x) for x in str(s).split(".")) if s and s != "0" else (0,)


def hc_number(docnum, section, n, sub=None):
    return "HC %d.%s(%s)%s" % (docnum, section or "0", n, "(%s)" % sub if sub else "")


def parse_hc(h):
    """(doc number, section, n as written, sub letter or None), or None."""
    m = HC_RE.match(h or "")
    return (int(m.group(1)), m.group(2), m.group(3), m.group(4)) if m else None


# ---------------------------------------------------------------- 1. extraction

HEADING = re.compile(r"^#{1,6}\s")
# A lead-in that says its citation covers every item ("(tests P6-X, P6-Y for every item)"): the items share it.
COVERS_ALL = re.compile(r"\b(?:for|to|in|covers?|of) (?:every|each|all(?: the)?) (?:items?|sub-clauses?|cases? below)\b",
                        re.I)


LIST_MARK_END = re.compile(r"\s+(?:[-*+]|\d{1,3}[.)])\s*$")


def heading_between(lines, start, end):
    """A heading line in lines[start:end] (between two blocks): it ends every open list and lead-in."""
    fence = False
    for ln in lines[start:end]:
        if ln.lstrip().startswith("```"):
            fence = not fence
        elif not fence and HEADING.match(ln):
            return True
    return False


def item_body(joined, num):
    """A list item's text without its marker ('3. ', '- ')."""
    return mt.LIST_ITEM.sub("", joined, count=1).strip()


def extract(fname, text):
    """The requirement units of one document, in order: dicts with section, n, kind, text, lines (the raw block
    lines, for old IDs and citations), listnum, lead.

    - A list item (numbered or bullet) with a requirement verb anywhere in it, or in its indented paragraphs and
      bullets, is one unit; its text is the whole item (its title, the rule and its citations).
    - A paragraph sentence that ends in ':' with a verb ("An A3 system MUST:") is a lead-in: each item of the list
      after it is one unit, its text the lead-in and the item ("An A3 system MUST: Offer a specific fix ...").
    - A table row with a verb is one unit; any other sentence with a verb is one unit.
    """
    units = []
    cur = None          # the open list unit that indented blocks join
    top = None          # the open top-level numbered item number
    lead = None         # the open lead-in sentence
    lead_used = False
    top_module = None   # the module a top-level item is about ("4. **`software`.** ...")
    last_sec = object()
    all_lines = text.split("\n")
    prev_end = 0

    def close_lead():
        nonlocal lead, lead_used
        if lead is not None and not lead_used:
            units.append(lead)
        lead, lead_used = None, False

    for sec, raw, at in mt.section_blocks_at(text):
        if sec != last_sec:
            close_lead()
            cur, top, last_sec = None, None, sec
        elif heading_between(all_lines, prev_end, at):
            close_lead()
            cur, top = None, None
        prev_end = at + len(raw)
        first = raw[0]
        indent = len(first) - len(first.lstrip(" "))
        stripped = [x.strip() for x in raw]
        joined = " ".join(stripped)
        num = NUMBERED.match(first)
        bullet = BULLET.match(first)
        if joined.startswith("|"):
            if indent >= 2 and cur is not None:
                cur["parts"].append(joined)
                cur["lines"] += stripped
                continue
            close_lead()
            cur, top = None, None
            if has_req(joined):
                units.append({"section": sec, "kind": "row", "parts": [joined], "lines": stripped, "listnum": None,
                              "at": at, "own": joined})
            continue
        if num or bullet:
            if indent >= 2 and cur is not None and not (num and top is not None and indent <= 7):
                cur["parts"].append(joined)            # an indented bullet of the open item
                cur["lines"] += stripped
                continue
            listnum = None
            if num and indent <= 1:
                top = listnum = num.group(2)
                mm = re.match(r"^\*\*(?:`([\w-]+)`\.|(Machine modules))\*\*", item_body(joined, num))
                top_module = (mm.group(1) or mm.group(2)) if mm else None
            elif num and top is not None and indent <= 7:
                listnum = "%s.%s" % (top, num.group(2))
            elif bullet and indent <= 1:
                top = None
            cur = {"section": sec, "kind": "item" if num else "bullet", "parts": [item_body(joined, num)],
                   "lines": stripped, "listnum": listnum, "lead": None,
                   "module": top_module if listnum is not None else None, "at": at}
            if lead is not None and indent <= 1 or lead is not None and cur["listnum"] and "." in cur["listnum"]:
                cur["lead"] = lead
                lead_used = True
            units.append(cur)
            continue
        if indent >= 2 and cur is not None:
            cur["parts"].append(joined)                # an indented paragraph of the open item
            cur["lines"] += stripped
            continue
        close_lead()
        cur, top = None, None
        sents = mt.SENTENCE_END.split(joined)
        starts = [0] + [m.end() for m in mt.SENTENCE_END.finditer(joined)]
        for i, s in enumerate(sents):
            if not has_req(s):
                continue
            u = {"section": sec, "kind": "sentence", "parts": [s], "lines": stripped, "listnum": None,
                 "at": at, "raw": raw, "off": starts[i], "own": s}
            if i == len(sents) - 1 and s.rstrip().endswith(":"):
                lead, lead_used = u, False
            else:
                units.append(u)
    close_lead()
    out = []
    for u in units:
        u.setdefault("own", " ".join(u["parts"]))
        if u.get("lead") is not None:
            u["parts"] = u["lead"]["parts"] + u["parts"]
            u["lines"] = u["lead"]["lines"] + u["lines"]
        if any(has_req(p) for p in u["parts"]):
            out.append(u)
    units = out
    # numbers within each section
    by_sec = {}
    for u in units:
        by_sec.setdefault(u["section"], []).append(u)
    for sec, us in by_sec.items():
        nums = [u["listnum"] for u in us if u["listnum"] is not None]
        if nums and len(set(nums)) == len(nums):
            nxt = max(int(str(x).split(".")[0]) for x in nums) + 1
            for u in us:
                if u["listnum"] is not None:
                    u["n"] = u["listnum"]
                else:
                    u["n"] = str(nxt)
                    nxt += 1
        else:
            for i, u in enumerate(us, 1):
                u["n"] = str(i)
    for u in units:
        u["text"] = " ".join(p.strip() for p in u["parts"])
        u["key"] = key(u["text"])
        u["doc"] = fname
        u["sentences"] = [s for p in u["parts"] for s in mt.SENTENCE_END.split(p) if has_req(s)]
    return units


def all_units():
    out = []
    for _n, _label, fname in DOCS:
        text = read(os.path.join(SPEC, fname))
        if text is not None:
            out += extract(fname, text)
    return out


def doc_tags(text):
    """Every tag in a document outside code blocks: [(number, line index)]."""
    out, fence = [], False
    for i, ln in enumerate(text.split("\n")):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            out += [(m.group(1), i) for m in TAG.finditer(ln)]
    return out


def has_shall(text):
    return bool(keywords(text))


def clauses(fname, text):
    """Tag-keyed: (clauses, untagged) of one document.

    clauses: one dict per tag in a normative block, in order: hc, tier and upgrades as the marker says (None if no
    marker), section, kind, text (the clause without tags), lines (its block's lines without tags; a lead-in's lines
    first), key, sentences, module, doc, line (the tag's line index).
    untagged: (section, line index, text) for each requirement (a `shall`, or a BCP 14 word in capitals) in a
    normative block outside every clause. A lead-in sentence ("An A3 system shall:") whose list items are tagged is
    not untagged: it is part of each item's clause.
    """
    units = []
    cur = top = lead = None
    top_module = None
    last_sec = object()
    all_lines = text.split("\n")
    prev_end = 0
    for sec, raw, at in mt.section_blocks_at(text):
        if sec != last_sec:
            cur, top, lead, last_sec = None, None, None, sec
        if heading_between(all_lines, prev_end, at):
            cur, top, lead = None, None, None      # a heading ends every list and lead-in, numbered or not
        prev_end = at + len(raw)
        first = raw[0]
        indent = len(first) - len(first.lstrip(" "))
        stripped = [x.strip() for x in raw]
        joined = " ".join(stripped)
        num = NUMBERED.match(first)
        bullet = BULLET.match(first)
        if joined.startswith("|"):
            if indent >= 2 and cur is not None:
                cur["parts"].append(joined)
                cur["lines"] += stripped
                cur["end"] = prev_end
                continue
            cur, top, lead = None, None, None
            units.append({"section": sec, "kind": "row", "parts": [joined], "lines": stripped, "lead": None,
                          "at": at, "module": None, "end": prev_end})
            continue
        if num or bullet:
            if indent >= 2 and cur is not None and not (num and top is not None and indent <= 7):
                cur["parts"].append(joined)
                cur["lines"] += stripped
                cur["end"] = prev_end
                continue
            listnum = None
            if num and indent <= 1:
                top = listnum = num.group(2)
                mm = re.match(r"^\*\*(?:`([\w-]+)`\.|(Machine modules))\*\*", strip_tags(item_body(joined, num)))
                top_module = (mm.group(1) or mm.group(2)) if mm else None
            elif num and top is not None and indent <= 7:
                listnum = "%s.%s" % (top, num.group(2))
            elif bullet and indent <= 1:
                top = None
            cur = {"section": sec, "kind": "item" if num else "bullet", "parts": [item_body(joined, num)],
                   "lines": stripped, "lead": None, "at": at, "end": prev_end,
                   "module": top_module if listnum is not None else None}
            if lead is not None and (indent <= 1 or listnum and "." in listnum):
                cur["lead"] = lead
            units.append(cur)
            continue
        if indent >= 2 and cur is not None:
            cur["parts"].append(joined)
            cur["lines"] += stripped
            cur["end"] = prev_end
            continue
        cur, top = None, None
        u = {"section": sec, "kind": "para", "parts": [joined], "lines": stripped, "lead": None, "at": at,
             "module": None, "raw": raw, "end": prev_end}
        units.append(u)
        sents = mt.SENTENCE_END.split(joined)
        last = sents[-1].strip()
        lead = None
        if last.endswith(":") and keywords(last, iso=True):
            # tagged: the lead-in is (the end of) a clause of its own, the parent; its citations are the parent's
            lead = {"text": strip_tags(last).strip(), "lines": stripped, "para": u, "used": False,
                    "tagged": bool(TAG.search(joined)), "all": bool(COVERS_ALL.search(last))}
    out, untagged = [], []
    for u in units:
        text = " ".join(p.strip() for p in u["parts"])
        ms = list(TAG.finditer(text))
        lead = u["lead"]
        if lead is not None and ms:
            lead["used"] = True
        u["text"], u["ms"] = text, ms
    for u in units:
        text, ms, lead = u["text"], u["ms"], u["lead"]
        clean_lines = [strip_tags(x).strip() for x in u["lines"]]
        if not ms:
            if u["kind"] == "para":
                sents = mt.SENTENCE_END.split(text)
                for i, snt in enumerate(sents):
                    if not has_shall(snt):
                        continue
                    if i == len(sents) - 1 and snt.strip().endswith(":") and any(
                            x["lead"] is not None and x["lead"]["para"] is u and x["lead"]["used"] for x in units):
                        continue
                    untagged.append((u["section"], u["at"], snt))
            elif has_shall(text) or lead is not None and has_shall(lead["text"]):
                untagged.append((u["section"], u["at"], text))
            continue
        if u["kind"] == "para" and has_shall(text[:ms[0].start()]):
            sents = mt.SENTENCE_END.split(text[:ms[0].start()])
            for snt in sents:
                if has_shall(snt):
                    untagged.append((u["section"], u["at"], snt))
        # The text whose test citations are a clause's own: a sub-clause `(n)(a)` gets only its own segment; any
        # other clause gets its block (the text before the first tag and every clause of the block that is not a
        # sub-clause: sibling clauses of one paragraph share its citations, as must_trace judges), never the text
        # of the sub-clauses under it. An untagged lead-in is part of each item; a tagged one is its parent's
        # unless it says it covers every item ("(tests ... for every item)").
        segs = []
        for i, m in enumerate(ms):
            end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
            seg = text[m.end():end]
            if i + 1 < len(ms) and any(re.match(r"^(?:[-*+]|\d{1,3}[.)])\s+\*\*%s\*\*" % re.escape(ms[i + 1].group(1)),
                                                 x) for x in u["lines"]):
                seg = LIST_MARK_END.sub("", seg)     # the bullet or number of the next tag's nested list item
            segs.append(seg)
        subs = [bool(parse_hc(m.group(1)) and parse_hc(m.group(1))[3]) for m in ms]
        if len(ms) == 1:
            block_own = " ".join(clean_lines)
        else:
            block_own = strip_tags(" ".join([text[:ms[0].start()]] + [s for s, b in zip(segs, subs) if not b]))
        for i, m in enumerate(ms):
            seg = segs[i]
            if i == 0 and u["kind"] != "para":
                seg = text[:m.start()] + seg
            ctext = strip_tags(seg).strip()
            own = ctext if subs[i] and len(ms) > 1 else block_own
            lines = clean_lines
            if lead is not None and i == 0:
                ctext = lead["text"] + " " + ctext
                lines = [strip_tags(x).strip() for x in lead["lines"]] + clean_lines
                if not lead["tagged"] or lead["all"]:
                    own = " ".join([strip_tags(x).strip() for x in lead["lines"]]) + " " + own
            line = u["at"]
            if u["kind"] == "para":
                pos, acc = m.start(), 0
                for k, sl in enumerate(u["lines"]):
                    if pos <= acc + len(sl):
                        line = u["at"] + k
                        break
                    acc += len(sl) + 1
            ups = [x.strip() for x in m.group(3).split(",")] if m.group(3) else []
            out.append({"hc": m.group(1), "tier": m.group(2).lower() if m.group(2) else None, "upgrades": ups,
                        "section": u["section"], "kind": u["kind"], "text": ctext, "lines": lines,
                        "own": own, "span": (u["at"], u["end"]),
                        "key": key(ctext), "module": u["module"], "doc": fname, "line": line,
                        "sentences": [x for x in mt.SENTENCE_END.split(ctext) if keywords(x, iso=True)]})
    return out, untagged


def all_clauses():
    """{file: (clauses, untagged, tags)} for every normative document."""
    out = {}
    for _n, _label, fname in DOCS:
        text = read(os.path.join(SPEC, fname))
        if text is not None:
            cl, un = clauses(fname, text)
            out[fname] = (cl, un, doc_tags(text))
    return out


# ---------------------------------------------------------------- 2. Part 9, tracks, kill-switch rules

class Context:
    """Everything the derived fields need, read once."""

    def __init__(self):
        p9 = read(os.path.join(SPEC, PART9)) or ""
        self.tests = {}           # test ID -> {"weight", "applies", "row"}
        for m in re.finditer(r"^\| `((?:P\d|SEC)-[A-Z0-9-]+)` \| (critical|must|should|may) \|([^|]*)\|", p9, re.M):
            self.tests[m.group(1)] = {"weight": m.group(2), "applies": m.group(3).strip()}
        self.track1_always = self._track1_always()
        try:
            common = json.loads(read(os.path.join(SPEC, "schemas", "1.1", "common.schema.json")) or "{}")
            self.modules = set(common["$defs"]["module"]["enum"])
        except (ValueError, KeyError):
            self.modules = set()
        self.rules = tm.build()
        self.by_line, self.idx, self.ks_status = mt.kill_switch_rules(self.rules)
        self.rule_by_id = {r["id"]: r for r in self.rules}
        files = {k: f for k, f, _t in tm.DOCS}
        self.alias_lines = {}     # file -> {normalised line: {rule IDs}}
        for r in self.rules:
            if r["doc"] not in ("API", "CC", "W", "Part6"):
                continue
            d = self.alias_lines.setdefault(files[r["doc"]], {})
            for ln in r["body"]:
                n = mt.norm(ln)
                if n:
                    d.setdefault(n, set()).add(r["id"])
        self.ksr = {k: (title, cites) for k, title, cites in tm.ksr_rows()}
        self.track1 = {f: track1_sections(read(os.path.join(SPEC, f)) or "") for _n, _l, f in DOCS}
        self.evidence = Evidence(self)
        self.evmap = load_evidence_map()

    def mapped(self, tests, ids):
        """Evidence items of rules/evidence-map.json for these test IDs and rule IDs (old IDs, HC numbers)."""
        out = []
        for t in tests:
            out += [dict(x) for x in self.evmap["tests"].get(t, [])]
        for r in ids:
            out += [dict(x) for x in self.evmap["rules"].get(r, [])]
        return out

    def _track1_always(self):
        t = read(os.path.join(SPEC, "HEART-Track-1.md")) or ""
        out = set()
        for ln in t.split("\n"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[2].startswith("Always"):
                out |= set(TEST_ID.findall(cells[0]))
        return out

    def test_is_basic(self, t):
        a = self.tests.get(t, {}).get("applies", "")
        return t in self.track1_always or bool(re.match(r"^(All\b|A1\+$)", a))


def load_evidence_map():
    """rules/evidence-map.json ({"tests": {test ID: [item]}, "rules": {rule ID: [item]}}); missing means empty."""
    out = {"tests": {}, "rules": {}}
    t = read(EVIDENCE_MAP)
    if t is None:
        return out
    try:
        data = json.loads(t)
    except ValueError as e:
        print("hc_register: note: %s is not valid JSON (%s); ignored" % (os.path.relpath(EVIDENCE_MAP, SPEC), e))
        return out
    for k in ("tests", "rules"):
        for rid, items in (data.get(k) or {}).items():
            good = [x for x in (items or []) if isinstance(x, dict) and x.get("kind")]
            if good:
                out[k][rid] = good
    return out


def track1_sections(text):
    """(all of it?, set of section numbers) from the document's **Track:** line for Track 1."""
    for ln in text.split("\n")[:30]:
        if ln.startswith("**Track:**"):
            m = re.search(r"Track 1(?: or 2)?:(.*?)(?:Track [23]\b|$)", ln)
            if not m:
                return False, set()
            part = m.group(1)
            if re.search(r"\ball of it\b", part):
                return True, set()
            part = re.sub(r"\(not [^)]*\)", "", part)
            secs = set()
            for mm in re.finditer(r"(\d+(?:\.\d+)*(?:\s*(?:,\s*and|,|and|to)\s*\d+(?:\.\d+)*)*)", part):
                secs |= set(tm.expand(mm.group(1)))
            return False, secs
    return False, set()


def in_sections(sec, secs):
    if not sec:
        return False
    return any(sec == s or sec.startswith(s + ".") for s in secs)


# ---------------------------------------------------------------- 3. evidence

SUITES = [   # (path prefix in the repository, SUMMARY.txt suite, its log)
    ("heart-core-rs/crates/", "cargo-test"),
    ("heart-core-rs/conformance/run.py", "e2e-heartd"),
    ("heart-core-rs/conformance/brain.py", "e2e-brain-switch"),
    ("heart-monitor/test/", "hub-tests"),
    ("heart-monitor/tools/frost.py", "frost-root"),
    ("heart-templates/tools/", "templates"),
    ("greenhouseSimulator/run_vectors.py", "vectors-greenhouse"),
    ("greenhouseSimulator/", "sim-greenhouseSimulator"),
    (SPEC_REL + "/tools/killswitch/", "spec-killswitch"),
]
RATING_LOG = "test-results/logs/rating-reference-heartd.txt"
RATING_CLIENT = "heart-rating/client/heart_rating.py"
METRICS = "heart-rating/metrics/heart-metrics.json"
SUMMARY = "test-results/SUMMARY.txt"
FORMAL_RESULTS = "heart-core-rs/formal/results"


def mdate(path):
    """A file's modification date, '30 Nov 2026' (stated as the file's date, never as a run date)."""
    import time
    t = time.gmtime(os.path.getmtime(path))
    return "%d %s %d" % (t.tm_mday, time.strftime("%b", t), t.tm_year)


class Evidence:
    """Where each Part 9 test and each kill-switch rule was run, and its result, from the result files."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.by_test = {}
        self.suite = self._summary()
        self._rating()
        self._conformance()
        self._repo_tests()
        self.formal_lines = self._formal()
        self.auto = {}
        m = read(os.path.join(REPO, METRICS))
        if m:
            try:
                for t in json.loads(m).get("tests", []):
                    self.auto[t.get("id")] = t.get("kind", "")
            except ValueError:
                pass

    def add(self, t, ev):
        self.by_test.setdefault(t, []).append(ev)

    def _summary(self):
        text = read(os.path.join(REPO, SUMMARY)) or ""
        m = re.search(r"HEART test round, (\d{4}-\d\d-\d\d)", text)
        date = m.group(1) if m else "undated"
        out = {}
        for ln in text.split("\n"):
            mm = re.match(r"^(\S+)\s+(PASS|FAIL)\s+\(([^)]*)\)\s*(.*?)\s*$", ln)
            if mm:
                detail = re.sub(r"\s*\((?:logs in|simulator log)[^)]*\)?", "", mm.group(4)).strip()
                detail = re.sub(r"\s+", " ", detail.replace("ℹ", "")).strip()
                out[mm.group(1)] = "suite %s %s%s (test round %s)" % (
                    mm.group(1), mm.group(2), ": " + tm.short(detail, 90) if detail else "", date)
        return out

    def suite_of(self, path):
        for prefix, name in SUITES:
            if path.startswith(prefix):
                log = "test-results/logs/%s.txt" % name
                return (log if os.path.exists(os.path.join(REPO, log)) else SUMMARY), self.suite.get(name)
        m = re.match(r"heart-core-rs/conformance/(\w+)\.py$", path)
        if m:
            name = "e2e-" + m.group(1)
            log = "test-results/logs/%s.txt" % name
            if name in self.suite:
                return log, self.suite[name]
        return "", None

    def _rating(self):
        text = read(os.path.join(REPO, RATING_LOG))
        if not text:
            return
        m = re.search(r"^\s*metrics\s+(\S+)", text, re.M)
        metrics = m.group(1) if m else "unknown"
        lines = text.split("\n")
        for i, ln in enumerate(lines):
            mm = re.match(r"^\s+(PASS|FAIL|----|n/a)\s+(critical|must|should|may)\s+(\S+)\s", ln)
            if not mm:
                continue
            res, t = mm.group(1), mm.group(3)
            why = ""
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("->"):
                why = lines[i + 1].strip()[2:].strip()
            if res in ("PASS", "FAIL"):
                self.add(t, {"kind": "rating-run", "script": RATING_CLIENT, "result": RATING_LOG,
                             "summary": "%s: %s in the reference HEART-Rating run of heartd (simulated pump station), "
                                        "metrics %s%s" % (t, res, metrics, "; " + why if why else "")})

    def _conformance(self):
        d = os.path.join(REPO, "heart-core-rs/conformance")
        self.conf_scripts = set()
        for p in sorted(glob.glob(os.path.join(d, "*results.json"))):
            try:
                data = json.loads(read(p) or "")
            except ValueError:
                continue
            base = os.path.basename(p)
            stem = "run" if base == "results.json" else base[:-len("-results.json")]
            script = "heart-core-rs/conformance/%s.py" % stem
            hits = {}
            for t in data.get("tests", []):
                for tid in set(TEST_ID.findall(str(t.get("name", "")))):
                    hits.setdefault(tid, []).append(bool(t.get("passed")))
            for tid, ok in sorted(hits.items()):
                self.conf_scripts.add((tid, script))
                self.add(tid, {"kind": "conformance", "script": script, "result": tm.rel(p),
                               "summary": "%s: %d/%d tests naming it pass; suite %s/%s pass (results file of %s)" % (
                                   tid, sum(ok), len(ok), data.get("passed"), data.get("total"), mdate(p))})

    def _repo_tests(self):
        """Repository tests whose text cites a Part 9 test ID."""
        for folder, want in tm.TEST_LOCATIONS:
            d = os.path.join(REPO, folder)
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if not os.path.isfile(p) or not want(f):
                    continue
                us, _h = tm.units(p)
                found = {}
                for name, body in us:
                    for tid in set(TEST_ID.findall(body)):
                        found.setdefault(tid, []).append(bool(tm.IGNORED_RE.search(body)))
                path = tm.rel(p)
                for tid, ign in sorted(found.items()):
                    if (tid, path) in self.conf_scripts:
                        continue
                    self.add(tid, self.repo_evidence(path, len(ign), sum(ign)))

    def repo_evidence(self, path, n, ignored=0, via=""):
        log, line = self.suite_of(path)
        s = "%d test%s cite%s it%s" % (n, "" if n == 1 else "s", "s" if n == 1 else "", via)
        if ignored:
            s += ", %d marked to be skipped (a known failure)" % ignored
        s += "; " + (line if line else "no suite result recorded for this file")
        return {"kind": "repo-test", "script": path, "result": log, "summary": s}

    def _formal(self):
        out = {}
        d = os.path.join(REPO, FORMAL_RESULTS)
        for kind in ("check", "prove"):
            files = sorted(glob.glob(os.path.join(d, kind + "-*.txt")))
            if not files:
                continue
            p = files[-1]
            text = read(p) or ""
            m = re.search(r"(\d{4}-\d\d-\d\d)T", text)
            date = m.group(1) if m else ""
            for ln in text.split("\n"):
                mm = re.match(r"^(ok|FAIL|fail)\s+(?:tlaps\s+)?(\w+)-Design:\s*(.*)$", ln)
                if mm:
                    out.setdefault(mm.group(2), []).append((tm.rel(p), "%s %s-Design: %s (%s)" % (
                        mm.group(1), mm.group(2), mm.group(3), date)))
                mm = re.match(r"^(ok|FAIL|fail)\s+tlaps\s+(\w+)_Proofs:\s*(.*)$", ln)
                if mm:
                    out.setdefault(mm.group(2), []).append((tm.rel(p), "%s %s_Proofs: %s (%s)" % (
                        mm.group(1), mm.group(2), tm.short(mm.group(3), 80), date)))
        return out

    def for_test(self, t):
        return list(self.by_test.get(t, []))

    def for_rule(self, rid, via=""):
        r = self.ctx.rule_by_id.get(rid)
        out = []
        if not r:
            return out
        tag = " (via %s)" % rid if via else ""
        for f in sorted(r["repo"]):
            out.append(self.repo_evidence(f, len(r["repo"][f]), 0, tag))
        for f in sorted(r["failing"]):
            out.append(self.repo_evidence(f, len(r["failing"][f]), len(r["failing"][f]), tag))
        if r["vec"]:
            log = "test-results/logs/spec-killswitch.txt"
            out.append({"kind": "vectors", "script": SPEC_REL + "/tools/killswitch/test_vectors.py",
                        "result": log if os.path.exists(os.path.join(REPO, log)) else SUMMARY,
                        "summary": "%d vectors cite it%s; %s" % (len(r["vec"]), tag,
                                                                 self.suite.get("spec-killswitch", "no result"))})
        models = sorted({m.split(":")[0].split(" ")[0] for m in r["model"]})
        for mf in models:
            name = mf[:-4] if mf.endswith(".tla") else mf
            props = sorted(m.partition(": ")[2] or "header" for m in r["model"] if m.startswith(mf))
            res = self.formal_lines.get(name, [])
            if not res:
                out.append({"kind": "formal", "script": "heart-core-rs/formal/" + mf, "result": "",
                            "summary": "TLA+ %s cites it%s (%s); no result line found" % (mf, tag, ", ".join(props))})
            for path, line in res:
                out.append({"kind": "formal", "script": "heart-core-rs/formal/" + mf, "result": path,
                            "summary": "%s cites it%s (%s); %s" % (mf, tag, ", ".join(props[:4]), line)})
        return out


# ---------------------------------------------------------------- 4. derived fields of one unit

COND = [   # (regex on the rule text, appliesTo label)
    (r"`brain`(?: module)?|\bbrain module\b|\bbrain\.\w+|\bCommand Centers?\b|\bWarden\b|\bKS-[123]\b",
     "brain module (kill switch)"),
    (r"(?:with|has|have|offers?|lists?|without) the `(\w[\w-]*)` module|`(\w[\w-]*)` module", "module {0}"),
    (r"\bA[2-5]\b(?:\+| or above| or higher| and above)?|Autonomy Level (?:of )?A?[2-5]", "autonomy {0}"),
    (r"\bFull (?:system|product|Feature Set|claim)s?\b|\bFeature Set (?:Full|Connected)\b|\bConnected "
     r"(?:system|product)s?\b|\bclaims? (?:Full|Connected)\b", "Feature Set {0}"),
    (r"`(mobile-robot|space|manipulator|medical|medical-robot)`|\bprofiles?\b", "profile {0}"),
    (r"`(physical|hazardous)` capabilit|\b(physical|hazardous) capabilit", "{0} capability"),
    (r"\bmission\b|\bPlaybooks?\b|\bsignal tables?\b|\bGateways?\b|\bmonitor sites?\b|\bHEART Hub\b",
     "{0}"),
]
COND_STRONG = 6   # the first six are conditions of the design's tier rule; the last only hints


def conditions(text, strong_only=False):
    t = tm.plain(text)
    out = []
    for i, (rx, label) in enumerate(COND):
        if strong_only and i >= COND_STRONG:
            break
        m = re.search(rx, t)
        if m:
            g = next((x for x in m.groups() if x), None) if m.groups() else None
            out.append(label.format(g or m.group(0)).strip())
    return out


def cited_rules(block, ctx):
    return set(tm.canonical(block, ctx.idx)) | set(tm.prose(block, ctx.idx)[0])


def derive(u, ctx):
    """tests, aliases, evidence, judge status for one unit."""
    fname = u["doc"]
    block = " ".join(u["lines"])
    # Tests are those cited in the clause's own text (clauses() sets "own"; a legacy unit is its whole block).
    tests = {t for t in TEST_ID.findall(u.get("own", block)) if t in ctx.tests}
    aliases = set()
    for ln in u["lines"]:
        aliases |= ctx.alias_lines.get(fname, {}).get(mt.norm(ln), set())
    m = re.match(r"^\*\*(KSR-\d+)\.", u["text"])
    if m:
        aliases.add(m.group(1))
    # A sub-clause shares its parent's block, so the old rule IDs of the block; it gets no tests or evidence through
    # them (a test that cites the old rule is the parent's): only what its own text cites.
    p = parse_hc(u.get("hc", ""))
    via_ids = not (p and p[3])
    # A KSR states the rules it cites ("the statement and the rules it cites are one requirement", Kill Switch 3):
    # their tests and evidence are its own. Any other citation is a reference, not a test of this rule.
    cited = cited_rules(block, ctx) - aliases if any(a.startswith("KSR-") for a in aliases) else set()
    if not via_ids:
        cited = set()
    for rid in sorted(aliases | cited) if via_ids else []:
        r = ctx.rule_by_id.get(rid)
        if r:
            tests |= {t for t in r["p6"] if t in ctx.tests}
    judge = mt.judge(u["lines"], fname, set(ctx.tests), ctx.by_line, ctx.idx, ctx.ks_status)
    ev = []
    for t in sorted(tests):
        ev += ctx.evidence.for_test(t)
    for rid in sorted(a for a in aliases if a in ctx.rule_by_id) if via_ids else []:
        ev += ctx.evidence.for_rule(rid)
    for rid in sorted(cited):
        ev += ctx.evidence.for_rule(rid, via=True)
    seen, evidence = set(), []
    for e in ev:
        k = (e["kind"], e["script"], e["result"]) + ((e["summary"],) if e["kind"] in ("rating-run", "conformance") else ())
        if k not in seen:
            seen.add(k)
            evidence.append(e)
    return sorted(tests), sorted(aliases, key=alias_sort), evidence, judge


def alias_sort(a):
    m = re.match(r"^([A-Za-z0-9]+?)-([\d.]+)$", a)
    if not m:
        return (a, ())
    return (m.group(1), tuple(int(x) for x in m.group(2).split(".") if x))


def fmt_applies(applies, default):
    """At most two Applies-to values of the cited tests; more than two, or none, give the default."""
    return "; ".join(applies) if applies and len(applies) <= 2 else default


def tier_of(u, tests, ctx):
    """(tier, appliesTo, tierBasis, tierConfidence): automatic, conservative first pass."""
    f = u["doc"]
    sec = u["section"] or ""
    text = u["text"]
    applies = sorted({ctx.tests[t]["applies"] for t in tests if not ctx.test_is_basic(t)})
    adv_tests = [t for t in tests if not ctx.test_is_basic(t)]
    basic_tests = [t for t in tests if ctx.test_is_basic(t)]
    conds = conditions(text, strong_only=True)
    if f in V11:
        return ("advanced", fmt_applies(applies, "%s (1.1)" % LABEL[f]), "1.1 document (%s)" % LABEL[f], "high")
    if f in KILL_SWITCH_DOCS:
        return ("advanced", fmt_applies(applies, "systems with the brain module (kill switch)"),
                "kill-switch document (%s)" % LABEL[f], "high")
    if f == "HEART-API-Standard-1.0.md" and (sec == "7.4" or sec.startswith("7.4.")):
        return ("advanced", fmt_applies(applies, "systems with the brain module"),
                "API Standard 7.4 (the brain switch)", "high")
    if f == "HEART-Part-6-Human-Control-and-Safety-1.0.md" and (sec == "6.2" or sec.startswith("6.2.")):
        return ("advanced", fmt_applies(applies, "systems with the brain module"),
                "Part 6 Section 6.2 (the brain switch)", "high")
    if f == "HEART-Core-Standard-1.0.md":
        return ("advanced", fmt_applies(applies, "products that claim a Core class (Part 7)"),
                "Part 7 applies only when a Core class is claimed (Part 1, Section 14 rule 1)", "high")
    if f == "HEART-Part-8-Product-Fit-1.0.md":
        return ("advanced", fmt_applies(applies, "products that claim a profile (Part 8)"),
                "Part 8 applies only to a claimed profile", "high")
    if f == "HEART-Signal-Tables-1.0.md":
        return ("advanced", fmt_applies(applies, "systems that load a signal table"),
                "Signal Tables apply only to systems that load one", "high")
    if f == "HEART-Monitor-1.0.md":
        return ("advanced", fmt_applies(applies, "systems that report to a monitor site, and monitor sites"),
                "HEART Hub applies only to systems that report to a monitor site", "medium")
    if u.get("module") and (u["module"] in ctx.modules or u["module"] == "Machine modules"):
        m = u["module"]
        return ("advanced", fmt_applies(applies, "systems with the `%s` module" % m if m in ctx.modules
                                        else "systems with a machine module"),
                "a rule for the `%s` module (its list item is headed by the module)" % m, "high")
    all_of, t1 = ctx.track1.get(f, (False, set()))
    track1 = all_of or in_sections(sec, t1)
    if adv_tests and conds:
        return ("advanced", fmt_applies(applies, ", ".join(conds)), "condition in the text (%s) and the tests' Applies to (%s)" % (
            ", ".join(conds), ", ".join(adv_tests)), "high")
    if adv_tests and not basic_tests:
        return ("advanced", fmt_applies(applies, "see the tests' Applies to"),
                "every test it cites applies only to: %s" % "; ".join(applies),
                "medium")
    if conds and not tests:
        return ("advanced", "; ".join(conds), "condition in the text (%s); no test" % ", ".join(conds),
                "low" if track1 else "medium")
    if conds and basic_tests:
        return ("basic", "every system", "tests %s apply to all, but the text names %s" % (
            ", ".join(basic_tests), ", ".join(conds)), "low")
    if basic_tests and not adv_tests:
        return ("basic", "every system", "every test it cites applies to all (%s)%s" % (
            ", ".join(basic_tests), "; Track 1 section" if track1 else ""), "high" if track1 else "medium")
    if basic_tests and adv_tests:
        return ("basic", "every system", "mixed tests: %s apply to all, %s do not" % (
            ", ".join(basic_tests), ", ".join(adv_tests)), "low")
    if track1:
        return ("basic", "every system", "Track 1 section, no condition in the text", "medium")
    return ("basic", "every system", "no condition found (default Basic)", "low")


PART_REF = re.compile(r"\bPart (\d),? Sections? (\d+(?:\.\d+)*)(?:,? rules? (\d+(?:\.\d+)?))?")
SAME_DOC_REF = re.compile(r"(?<!Part \d, )(?<!Part \d )\bSection (\d+(?:\.\d+)*),? rules? (\d+(?:\.\d+)?)")


def upgrade_targets(e, entries, by_alias, by_place):
    """Register entries of another document that the text of an Advanced entry cites explicitly (a rule, or a
    section with one rule)."""
    text = tm.plain(e["text"])
    out = []
    for m in PART_REF.finditer(text):
        doc = int(m.group(1))
        if doc == 7:
            continue
        if m.group(3):
            out += by_place.get((doc, m.group(2), m.group(3)), [])
        else:
            cand = [x for (d, s, _n), xs in by_place.items() if d == doc and s == m.group(2) for x in xs]
            if len(cand) == 1:
                out += cand
    for m in SAME_DOC_REF.finditer(re.sub(PART_REF, "", text)):
        out += by_place.get((e["_docnum"], m.group(1), m.group(2)), [])
    if not e["hc"].startswith("HC 10."):          # a KSR restates the rules it cites, it does not upgrade them
        for a in re.findall(r"\b(?:API-7\.4\.[\d.]+|CC-[\d.]+\d|W-[\d.]+\d|Part6-6\.2\.\d+|KSR-\d+)\b", text):
            xs = by_alias.get(a, [])
            if len(xs) <= 3:
                out += xs
    # a citation inside the same document is a cross-reference, not an upgrade
    doc = e["hc"].split(".")[0]
    return [x for x in dict.fromkeys(out) if x.split(".")[0] != doc]


# ---------------------------------------------------------------- 5. build, sync, check

# `since`: 1.0 when the clause's requirement is in the frozen, published 1.0 text, else 1.1. The strictness pass
# rewrote and split many 1.0 rules (more words: status codes, fields, numbers taken from the code), so a clause is
# matched by its content words, not its wording, and by the old rule's place: its old ID (KSR-n, API-7.4.n, CC-,
# W-, Part6- as the 1.0 traceability lists them), its parent sub-clause's since, or its own number when that was
# already 1.0. The thresholds were checked against a copy of the merged documents before the strictness pass.
BASE_10 = os.environ.get("HC_BASE_1_0") or os.path.join(os.path.dirname(REPO), "forGithub", SPEC_REL)
STOPWORDS = set("""a an the and or of to in on for by with at from as is are be been was were it its this that these
those than then shall must should may not no any every each all which who whom when where while if unless until only
also into onto per via has have had do does did can cannot will would one two own other such same more most less least
out over under up down after before there their they them so but nor about above below between both either neither
test tests yet""".split())
SINCE_SECTION, SINCE_WHOLE_SECTION, SINCE_ANY, SINCE_PLACE, SINCE_NEW_TEXT = 0.45, 0.85, 0.85, 0.55, 0.6


def content_words(text):
    """The content words of a text (lower case, no tags, links, test IDs, bare numbers or stop words)."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", strip_tags(text)).lower()
    ws = re.findall(r"[a-z0-9]+(?:[-.:/][a-z0-9]+)*", t)
    return {w for w in ws if w not in STOPWORDS and len(w) > 2 and not re.fullmatch(r"\d+(?:\.\d+)*", w)
            and not re.match(r"^(?:p\d|sec)-", w)}


def md_blocks(text):
    """(section number or None, block text) for every paragraph, list item group or table of a Markdown text."""
    out, cur, sec, fence = [], [], None, False
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        h = None if fence else re.match(r"^#{1,6}\s+(.*)$", ln)
        if h or not ln.strip():
            if cur:
                out.append((sec, " ".join(cur)))
                cur = []
            if h:
                m = re.match(r"^(\d+(?:\.\d+)*)\.?\s", h.group(1).strip())
                if m:
                    sec = m.group(1)
            continue
        cur.append(ln.strip())
    if cur:
        out.append((sec, " ".join(cur)))
    return out


def flat_key(text):
    return re.sub(r"\s+", " ", key(re.sub(r"[*_]", "", text)))


class Base10:
    """The frozen, published 1.0 documents (read only): their blocks, words, sections and old rule IDs."""

    def __init__(self, base_dir=None):
        self.dir = base_dir or BASE_10
        self.docs, self.flat, self.secs = {}, {}, {}
        for _n, _l, f in DOCS:
            t = read(os.path.join(self.dir, f))
            if t is None:
                continue
            self.docs[f] = [(s or "0", content_words(b)) for s, b in md_blocks(t)]
            self.flat[f] = flat_key(t)
            self.secs[f] = {s for s, _w in self.docs[f]}
        self.ok = bool(self.docs)
        self.vocab = set()
        for bl in self.docs.values():
            for _s, w in bl:
                self.vocab |= w
        trace = read(os.path.join(self.dir, "KILL-SWITCH-TRACEABILITY.md")) or ""
        ks = read(os.path.join(self.dir, "HEART-Kill-Switch-1.0.md")) or ""
        self.old_ids = set(re.findall(r"`((?:API-7\.4|CC|W|Part6)-[\d.]*\d)`", trace)) | set(
            re.findall(r"\b(KSR-\d+)\b", ks))

    def since(self, c, own_ids=(), parent_since=None, was=None):
        """(since, basis) of a clause c (doc, section, text, sentences). own_ids: its own old IDs; parent_since: its
        parent's since (a sub-clause); was: its since before (an existing number)."""
        f = c["doc"]
        if f in V11:
            return "1.1", "a 1.1 document"
        if not self.ok:
            return (parent_since or "1.1"), "no 1.0 baseline found (%s)" % self.dir
        if f not in self.docs:
            return "1.1", "document not in 1.0"
        sec = c["section"] or "0"
        if not any(s == sec or s.startswith(sec + ".") or sec.startswith(s + ".") for s in self.secs[f]):
            return "1.1", "section %s is not in the 1.0 document" % sec
        sents = [flat_key(x) for x in (c.get("sentences") or [])] or [flat_key(c["text"])]
        if all(x.strip() and x.strip() in self.flat[f] for x in sents):
            return "1.0", "1.0 text"
        words = content_words(c["text"])
        if not words:
            return "1.0", "1.0 text (no content words)"
        top = sec.split(".")[0]
        same = [w for s, w in self.docs[f] if s.split(".")[0] == top]
        cands = same + [same[i] | same[i + 1] for i in range(len(same) - 1)]
        s_sec = max([len(words & w) / len(words) for w in cands] or [0])
        s_whole = len(words & set().union(*same)) / len(words) if same else 0
        s_any = max(len(words & w) / len(words) for bl in self.docs.values() for _s, w in bl)
        novel = sorted(w for w in words - self.vocab if "." not in w)
        ids = sorted(set(own_ids) & self.old_ids)
        score = "words %.2f in a block of its 1.0 section, %.2f in all of it, %.2f in a block anywhere in 1.0" % (
            s_sec, s_whole, s_any)
        if len(novel) >= 2 and s_sec < SINCE_NEW_TEXT and not ids:
            return "1.1", "new text (%s; words not in 1.0: %s)" % (score, ", ".join(novel[:5]))
        if s_sec >= SINCE_SECTION or s_whole >= SINCE_WHOLE_SECTION or s_any >= SINCE_ANY:
            return "1.0", "1.0 text, reworded (%s)" % score
        place = ("old ID %s" % ", ".join(ids) if ids else "parent since 1.0" if parent_since == "1.0" else
                 "its number since 1.0" if was == "1.0" else "")
        if place and s_any >= SINCE_PLACE:
            return "1.0", "a rewritten 1.0 rule (%s; %s)" % (place, score)
        return "1.1", "new text (%s)" % score


def since_ids(e):
    """The old IDs that place a rule: all of them, but for a sub-clause only those a writer set on it."""
    return list(e.get("addedAliases", [])) if e.get("sub") else list(e.get("aliases", []))


def assign_since(entries, clauses_by_hc, base, only=None):
    """Set since (and sinceBasis) of active entries in register order, parents first; only: a set of HC numbers
    (new rules), else all. An entry with sinceSet (--apply) keeps it. Returns the number changed."""
    by_hc = {e["hc"]: e for e in entries}
    changed = 0
    for e in sorted(entries, key=order_key):
        if e["state"] != "active" or (only is not None and e["hc"] not in only):
            continue
        c = clauses_by_hc.get(e["hc"])
        if c is None:
            continue
        if e.get("sinceSet"):
            new, basis = e["sinceSet"], "set by --apply"
        else:
            parent = by_hc.get(e["hc"].rsplit("(", 1)[0]) if e.get("sub") else None
            new, basis = base.since(c, since_ids(e), parent["since"] if parent else None,
                                    None if only is not None else e.get("since"))
        if new != e.get("since"):
            changed += 1
        e["since"], e["sinceBasis"] = new, basis
    return changed


def ev_key(x):
    return (x.get("kind"), x.get("script"), x.get("test", ""), x.get("result"),
            x.get("summary") if x.get("kind") in ("rating-run", "conformance") else "")


def merge_evidence(evidence, extra):
    seen = {ev_key(x) for x in evidence}
    out = list(evidence)
    for x in extra:
        if ev_key(x) not in seen:
            seen.add(ev_key(x))
            out.append(x)
    return out


def fill(e, u, ctx):
    """Set the derived fields of an entry from its clause (or legacy unit)."""
    tests, aliases, evidence, judge = derive(u, ctx)
    e["verb"] = verb_of(u["text"])
    e["text"] = u["text"]
    e["tests"] = tests
    e["aliases"] = sorted(set(aliases) | set(e.get("addedAliases", [])), key=alias_sort)
    # a sub-clause's evidence by rule ID: its own number and the old IDs a writer set on it, not its block's
    ids = (list(e.get("addedAliases", [])) if e.get("sub") else e["aliases"]) + [e["hc"]]
    extra = ctx.mapped(tests, ids) + [dict(x) for x in e.get("patchEvidence", [])]
    _fill_evidence(e, u, ctx, evidence, judge, extra)
    if e.get("statusSet"):
        e["status"] = e["statusSet"]
    if e["status"] != "not-executable":
        e.pop("statusReason", None)


def not_executable(aliases, judge):
    """The reason a rule only a hardware, inspection, review or ceremony check can test (trace_matrix's
    NOT_EXECUTABLE, as must_trace judges), or None."""
    for a in aliases:
        if a in tm.NOT_EXECUTABLE:
            kind, why = tm.NOT_EXECUTABLE[a]
            return "%s (%s): %s" % (kind, a, why)
    if judge == "notexec":
        return "trace_matrix lists its kill-switch rule as not executable"
    return None


def _fill_evidence(e, u, ctx, evidence, judge, extra):
    tests, aliases = e["tests"], e["aliases"]
    nx = not_executable(aliases, judge)
    e.pop("statusReason", None)
    if e["since"] == "1.1":
        if extra:
            e["evidence"] = extra
            e["status"] = "built"
            return
        e["evidence"] = [{"kind": "none", "script": "", "result": "",
                          "summary": "1.1 rule, specified; not built, no run" if u["doc"] in V11 else
                          "added in 1.1 (not in the 1.0 text); not built, no run"}]
        e["status"] = "specified"
        if nx:
            e["status"], e["statusReason"] = "not-executable", nx
        return
    evidence = merge_evidence(evidence, extra)
    if not evidence:
        note = []
        for t in tests:
            k = ctx.evidence.auto.get(t)
            if k and k not in ("manual", "hands-on"):
                note.append("%s is automated in the rating client (kind %s) but no recorded run includes it" % (
                    t, k))
        evidence = [{"kind": "none", "script": "", "result": "",
                     "summary": "; ".join(note) if note else "no recorded run found"}]
    e["evidence"] = evidence
    if any(x["kind"] != "none" for x in evidence):
        e["status"] = "built"
    elif nx:
        e["status"], e["statusReason"] = "not-executable", nx
    else:
        e["status"] = "specified"


def new_entry(u, n, ctx, base=None, since=None, hc=None):
    docnum = NUMBER[u["doc"]]
    sub = None
    section = u["section"] or "0"
    if hc:
        _d, section, n, sub = parse_hc(hc)
        n = int_n(n)
    e = {"hc": hc or hc_number(docnum, section, n), "doc": u["doc"], "section": section, "n": n,
         "verb": "", "text": "", "tier": "", "appliesTo": "", "upgrades": [], "aliases": [], "tests": [],
         "evidence": [], "status": "", "since": since or (base.since(u)[0] if base else "1.0"), "state": "active"}
    if sub:
        e["sub"] = sub
    fill(e, u, ctx)
    tier, applies, basis, conf = tier_of(u, e["tests"], ctx)
    e["tier"], e["appliesTo"], e["tierBasis"], e["tierConfidence"] = tier, applies, basis, conf
    return e


def order_key(e):
    return (int(e["hc"].split(" ")[1].split(".")[0]), sec_key(e["section"]), nkey(e["n"], e.get("sub")))


def set_upgrades(entries):
    """First pass: upgrades from explicit citations; keep only valid targets (any active rule, Basic or Advanced,
    of any document, as long as no cycle forms)."""
    by_alias, by_place = {}, {}
    by_hc = {e["hc"]: e for e in entries}
    for e in entries:
        e["_docnum"] = int(e["hc"].split(" ")[1].split(".")[0])
        for a in e["aliases"]:
            by_alias.setdefault(a, []).append(e["hc"])
        by_place.setdefault((e["_docnum"], e["section"], str(e["n"])), []).append(e["hc"])
    dropped = []
    for e in entries:
        if e["tier"] != "advanced":
            continue
        ups = []
        for t in upgrade_targets(e, entries, by_alias, by_place):
            x = by_hc[t]
            if x["state"] != "active" or t == e["hc"]:
                continue
            e["upgrades"] = ups + [t]
            if cycles([y for y in entries if y["state"] == "active"]):
                dropped.append((e["hc"], t))
            else:
                ups.append(t)
        e["upgrades"] = ups
    for e in entries:
        e.pop("_docnum", None)
    return dropped


def dump(reg):
    os.makedirs(os.path.dirname(REGISTER), exist_ok=True)
    with open(REGISTER, "w", encoding="utf-8", newline="\n") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
        f.write("\n")


FIELD_ORDER = ["hc", "doc", "section", "n", "sub", "verb", "text", "tier", "appliesTo", "upgrades", "aliases", "tests",
               "evidence", "status", "statusReason", "since", "sinceBasis", "state", "mergedInto", "tierBasis", "tierConfidence"]


def ordered(e):
    out = {k: e[k] for k in FIELD_ORDER if k in e}
    for k in sorted(e):
        if k not in out:
            out[k] = e[k]
    return out


def register_doc(entries, known):
    return {
        "format": "hc-register/1",
        "note": "The HC rule register of HEART-CORTEX (REGISTER-DESIGN.md). Written by tools/hc_register.py: --build "
                "once; then each rule's tag in its document is the key (--tag prints tags, --sync follows them after "
                "each document edit, --apply sets tier, upgrades and other metadata). Numbers are permanent and never "
                "reused; a removed rule stays as 'withdrawn'. knownUntested: the shall rules without a test when the "
                "register was built (a ratchet: --check fails on any other).",
        "documents": [{"number": n, "label": l, "file": f} for n, l, f in DOCS],
        "knownUntested": sorted(known, key=lambda h: order_key({"hc": h, "section": parse_hc(h)[1],
                                                                "n": parse_hc(h)[2], "sub": parse_hc(h)[3]})),
        "rules": [ordered(e) for e in entries],
    }


def untested_shall(e):
    return (e["state"] == "active" and e["verb"].startswith("shall") and not e["tests"]
            and not any(x["kind"] != "none" for x in e["evidence"]) and e["status"] != "not-executable")


def int_n(n):
    return int(n) if re.fullmatch(r"\d+", str(n)) else n


def cmd_build(argv):
    if os.path.exists(REGISTER) and "--force" not in argv:
        print("hc_register: %s exists; --build is the first run only (use --sync, or --force to rebuild)" %
              os.path.relpath(REGISTER, SPEC))
        return 1
    base = None
    if "--base" in argv:
        base = Base10(argv[argv.index("--base") + 1])
    ctx = Context()
    entries = []
    for u in all_units():
        entries.append(new_entry(u, int_n(u["n"]), ctx, base))
    entries.sort(key=order_key)
    dup = {}
    for e in entries:
        dup.setdefault(e["hc"], []).append(e)
    for h, es in dup.items():
        if len(es) > 1:
            print("hc_register: FAILED: %s given twice in extraction" % h)
            return 1
    dropped = set_upgrades(entries)
    known = [e["hc"] for e in entries if untested_shall(e)]
    dump(register_doc(entries, known))
    print("hc_register: built %d rules (%d without a test kept in knownUntested); %d upgrade citations dropped "
          "(target withdrawn, or a cycle)" % (len(entries), len(known), len(dropped)))
    return 0


def load():
    t = read(REGISTER)
    if t is None:
        print("hc_register: FAILED: no register; run --build")
        sys.exit(1)
    return json.loads(t)


def match(units, entries):
    """Pair units with active entries by (document, normalised text); returns pairs, lone units, lone entries."""
    pool = {}
    for e in entries:
        if e["state"] == "active":
            pool.setdefault((e["doc"], key(e["text"])), []).append(e)
    pairs, lone_u = [], []
    for u in units:
        es = pool.get((u["doc"], u["key"]))
        if es:
            pairs.append((u, es.pop(0)))
        else:
            lone_u.append(u)
    lone_e = [e for es in pool.values() for e in es]
    return pairs, lone_u, lone_e


def mask(t):
    """The text with tags, code spans and named words blanked out, same length (positions stay)."""
    for rx in (TAG, mt.CODE_SPAN, NAMED):
        t = rx.sub(lambda m: "x" * len(m.group(0)), t)
    return t


def row_cell(ln):
    """The column where a table row's tag goes: the start of the first cell with a requirement word."""
    mk = mask(ln)
    m = KEYWORD.search(mk)
    pos = m.start() if m else len(ln)
    pipes = [i for i, ch in enumerate(mk) if ch == "|" and (i == 0 or mk[i - 1] != "\\") and i < pos]
    col = pipes[-1] + 1 if pipes else 0
    while col < len(ln) and ln[col] == " ":
        col += 1
    return col


def insert_col(u, lines):
    """(line index, column) where the tag of a legacy unit goes."""
    if u["kind"] in ("item", "bullet"):
        return u["at"], mt.LIST_ITEM.match(lines[u["at"]]).end()
    if u["kind"] == "row":
        return u["at"], row_cell(lines[u["at"]])
    off, acc = u["off"], 0
    for k, r in enumerate(u["raw"]):
        st = r.strip()
        if off < acc + len(st):
            return u["at"] + k, len(r) - len(r.lstrip()) + off - acc
        acc += len(st) + 1
    raise ValueError("sentence offset outside its block")


def next_free(entries, fname, section):
    used = [int(str(e["n"]).split(".")[0]) for e in entries if e["doc"] == fname and e["section"] == section]
    return max(used) + 1 if used else 1


def next_letter(entries, parent):
    subs = [e["sub"] for e in entries if e.get("sub") and e["hc"].rsplit("(", 1)[0] == parent]
    return chr(ord(max(subs)) + 1) if subs else "a"


def refresh_markers(text, by_hc):
    """Rewrite the tier marker of every tag from the register."""
    out, fence = [], False
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fence = not fence
        elif not fence and "**HC " in ln:
            def rep(m, ln=ln):
                e = by_hc.get(m.group(1))
                if e is None:
                    return m.group(0)
                t = tag_of(e)
                return t.rstrip() if m.end() == len(ln) else t
            ln = TAG.sub(rep, ln)
        out.append(ln)
    return "\n".join(out)


def cmd_tag(argv):
    reg = load()
    entries = reg["rules"]
    by_hc = {e["hc"]: e for e in entries}
    texts = {}
    tagged = set()
    for _n, _l, f in DOCS:
        t = read(os.path.join(SPEC, f))
        if t is not None:
            texts[f] = t
            tagged |= {h for h, _i in doc_tags(t)}
    free = [e for e in entries if e["state"] == "active" and e["hc"] not in tagged]
    pool = {}
    for e in free:
        pool.setdefault((e["doc"], key(e["text"])), []).append(e)
    taken = set()
    ctx = base = None
    placed, new, changed = 0, [], []
    for f, text in texts.items():
        lines = text.split("\n")
        ins = []
        for u in extract(f, text):
            if TAG.search(u["own"]):
                continue
            e = None
            for c in pool.get((f, u["key"]), []):
                if c["hc"] not in taken:
                    e = c
                    break
            if e is None:
                best, score = None, 0.0
                for c in free:
                    if c["doc"] != f or c["hc"] in taken:
                        continue
                    r = difflib.SequenceMatcher(None, u["key"], key(c["text"]), autojunk=False).ratio()
                    r += 0.05 if c["section"] == (u["section"] or "0") else 0
                    if r > score:
                        best, score = c, r
                if best is not None and score >= 0.80:
                    e = best
            if e is None:
                ctx = ctx or Context()
                base = base or Base10()
                sec = u["section"] or "0"
                e = new_entry(u, next_free(entries, f, sec), ctx, since=base.since(u)[0])
                e["tierBasis"] = "automatic (numbered by --tag): " + e["tierBasis"]
                e["tierConfidence"] = "low"
                entries.append(e)
                by_hc[e["hc"]] = e
                new.append(e["hc"])
            taken.add(e["hc"])
            line, col = insert_col(u, lines)
            ins.append((line, col, e))
        for line, col, e in sorted(ins, key=lambda x: (x[0], x[1]), reverse=True):
            lines[line] = lines[line][:col] + tag_of(e) + lines[line][col:]
        placed += len(ins)
        out = refresh_markers("\n".join(lines), by_hc)
        if out != text:
            with open(os.path.join(SPEC, f), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(out)
            changed.append(f)
    entries.sort(key=order_key)
    dump(register_doc(entries, reg.get("knownUntested", [])))
    left = [e["hc"] for e in entries if e["state"] == "active" and e["hc"] not in tagged and e["hc"] not in taken]
    print("hc_register: tag: %d tags placed (%d new numbers: %s), markers refreshed, %d documents changed" % (
        placed, len(new), ", ".join(new[:10]) or "none", len(changed)))
    if left:
        print("hc_register: tag: %d active rules found no untagged text (withdrawn at the next --sync): %s" % (
            len(left), ", ".join(left[:20])))
    print("hc_register: tag: now run --sync, then --check")
    return 0


def cmd_sync(argv):
    reg = load()
    entries = reg["rules"]
    by_hc = {e["hc"]: e for e in entries}
    allc = all_clauses()
    errors = []
    seen = {}
    for f, (cl, _un, _tags) in allc.items():
        for c in cl:
            seen.setdefault(c["hc"], []).append(c)
    for h, cs in seen.items():
        if len(cs) > 1:
            errors.append("%s is tagged %d times (%s)" % (h, len(cs), ", ".join(
                "%s line %d" % (c["doc"], c["line"] + 1) for c in cs)))
        e = by_hc.get(h)
        if e is not None and e["state"] != "active":
            errors.append("%s is withdrawn: a number is never reused; give the clause a new number" % h)
    ctx = Context()
    base = Base10()
    added = []
    news = [h for h in seen if h not in by_hc]
    news.sort(key=lambda h: (parse_hc(h) is None, order_key({"hc": h, "section": parse_hc(h)[1], "n": parse_hc(h)[2],
                                                             "sub": parse_hc(h)[3]}) if parse_hc(h) else ()))
    for h in news:
        p = parse_hc(h)
        c = seen[h][0]
        where = "%s line %d" % (c["doc"], c["line"] + 1)
        if p is None:
            errors.append("%s (%s): malformed number" % (h, where))
            continue
        docnum, sec, n, sub = p
        if BY_NUMBER.get(docnum) != c["doc"]:
            errors.append("%s (%s): a new number names document %d, but the clause is in %s" % (
                h, where, docnum, c["doc"]))
            continue
        if sub:
            parent = h.rsplit("(", 1)[0]
            if parent not in by_hc:
                errors.append("%s (%s): sub-clause of %s, which is not in the register" % (h, where, parent))
                continue
            want = next_letter(entries, parent)
            if sub != want:
                errors.append("%s (%s): the next free letter under %s is (%s)" % (h, where, parent, want))
                continue
        else:
            want = next_free(entries, c["doc"], sec)
            if n != str(want):
                errors.append("%s (%s): the next free number in %s section %s is (%d)" % (
                    h, where, LABEL[c["doc"]], sec, want))
                continue
        # since from the 1.0 baseline: 1.0 text newly tagged, a sub-clause split from a 1.0 rule, or new (1.1)
        par = by_hc.get(h.rsplit("(", 1)[0]) if sub else None
        ids = [] if sub else derive(c, ctx)[1]
        since, basis = base.since(c, ids, par["since"] if par else None)
        e = new_entry(c, n, ctx, since=since, hc=h)
        e["sinceBasis"] = basis
        e["tierBasis"] = "automatic (added by --sync): " + e["tierBasis"]
        e["tierConfidence"] = "low"
        entries.append(e)
        by_hc[h] = e
        added.append(h)
    if errors:
        for x in errors[:60]:
            print("hc_register: " + x)
        print("hc_register: sync FAILED: %d problems; nothing written" % len(errors))
        return 1
    for h, cs in seen.items():
        fill(by_hc[h], cs[0], ctx)
    gone = [e for e in entries if e["state"] == "active" and e["hc"] not in seen]
    for e in gone:
        e["state"] = "withdrawn"
    entries.sort(key=order_key)
    dump(register_doc(entries, reg.get("knownUntested", [])))
    print("hc_register: sync: %d clauses read, %d new (%s), %d withdrawn (%s)" % (
        sum(len(cs) for cs in seen.values()), len(added), ", ".join(added[:10]) or "none", len(gone),
        ", ".join(e["hc"] for e in gone[:10]) or "none"))
    return 0


def cmd_since(argv):
    """Recompute since of every active rule from the frozen 1.0 baseline, then refill each rule from its clause
    (evidence and status depend on since)."""
    reg = load()
    entries = reg["rules"]
    base = Base10()
    if not base.ok:
        print("hc_register: since FAILED: no 1.0 baseline at %s (set HC_BASE_1_0)" % base.dir)
        return 1
    by_clause = {}
    for f, (cl, _un, _t) in all_clauses().items():
        for c in cl:
            by_clause.setdefault(c["hc"], c)
    before = {e["hc"]: e.get("since") for e in entries}
    n = assign_since(entries, by_clause, base)
    ctx = Context()
    for e in entries:
        if e["state"] == "active" and e["hc"] in by_clause:
            fill(e, by_clause[e["hc"]], ctx)
    entries.sort(key=order_key)
    dump(register_doc(entries, reg.get("knownUntested", [])))
    act = [e for e in entries if e["state"] == "active"]
    print("hc_register: since: %d changed (%d to 1.0, %d to 1.1); now 1.0 %d, 1.1 %d" % (
        n, sum(before.get(e["hc"]) == "1.1" and e["since"] == "1.0" for e in act),
        sum(before.get(e["hc"]) == "1.0" and e["since"] == "1.1" for e in act),
        sum(e["since"] == "1.0" for e in act), sum(e["since"] == "1.1" for e in act)))
    return 0


def cmd_rebaseline(argv):
    """Set knownUntested to the shall rules that have no test today (the ratchet's new base). Only after a change
    of how tests are attributed, with the reason logged (PLAN.md); never to hide a new untested rule."""
    reg = load()
    entries = reg["rules"]
    known = set(reg.get("knownUntested", []))
    gaps = {e["hc"] for e in entries if untested_shall(e)}
    dump(register_doc(entries, gaps))
    print("hc_register: rebaseline: knownUntested %d -> %d (%d added, %d closed and removed)" % (
        len(known), len(gaps), len(gaps - known), len(known - gaps)))
    for h in sorted(gaps - known, key=lambda h: order_key({"hc": h, "section": parse_hc(h)[1], "n": parse_hc(h)[2],
                                                           "sub": parse_hc(h)[3]})):
        print("hc_register:   added " + h)
    return 0


def cycles(entries):
    graph = {e["hc"]: e["upgrades"] for e in entries}
    state, bad = {}, []

    def visit(h, path):
        state[h] = 1
        for t in graph.get(h, []):
            if state.get(t) == 1:
                bad.append(" -> ".join(path + [h, t]))
            elif state.get(t) is None:
                visit(t, path + [h])
        state[h] = 2

    for h in graph:
        if state.get(h) is None:
            visit(h, [])
    return bad


def validate(entries):
    """Errors in the register itself: numbers, fields, sub-clause parents, mergedInto, tiers and upgrades."""
    errors = []
    seen = {}
    for e in entries:
        if e["hc"] in seen:
            errors.append("%s used twice" % e["hc"])
        seen[e["hc"]] = e
    for e in entries:
        p = parse_hc(e["hc"])
        if not p or p[0] != NUMBER.get(e["doc"]) or p[1] != e["section"] or p[2] != str(e["n"]) or \
                p[3] != e.get("sub"):
            errors.append("%s: number does not match doc %s, section %s, n %s, sub %s" % (
                e["hc"], e["doc"], e["section"], e["n"], e.get("sub")))
        elif p[3] and e["hc"].rsplit("(", 1)[0] not in seen:
            errors.append("%s: a sub-clause whose parent %s is not in the register" % (
                e["hc"], e["hc"].rsplit("(", 1)[0]))
        if e["verb"] not in VERBS:
            errors.append("%s: verb %r" % (e["hc"], e["verb"]))
        if e["tier"] not in ("basic", "advanced"):
            errors.append("%s: tier %r" % (e["hc"], e["tier"]))
        if e["status"] not in ("built", "specified", "not-executable"):
            errors.append("%s: status %r" % (e["hc"], e["status"]))
        if e["state"] not in ("active", "withdrawn"):
            errors.append("%s: state %r" % (e["hc"], e["state"]))
        if e.get("mergedInto") is not None:
            ts = e["mergedInto"]
            if e["state"] != "withdrawn":
                errors.append("%s: mergedInto is for a withdrawn rule" % e["hc"])
            if not isinstance(ts, list) or not ts or not all(isinstance(t, str) for t in ts):
                errors.append("%s: mergedInto is a non-empty list of HC numbers" % e["hc"])
                ts = []
            if len(set(ts)) != len(ts):
                errors.append("%s: mergedInto names a rule twice" % e["hc"])
            for t in ts:
                if t == e["hc"] or t not in seen:
                    errors.append("%s: mergedInto %s, which is not another rule of the register" % (e["hc"], t))
    for e in entries:
        if e["state"] != "active":
            continue
        if e["tier"] == "basic" and e["upgrades"]:
            errors.append("%s: a Basic rule upgrades nothing" % e["hc"])
        if len(set(e["upgrades"])) != len(e["upgrades"]):
            errors.append("%s: an upgrade target is named twice" % e["hc"])
        for t in e["upgrades"]:
            x = seen.get(t)
            if x is None:
                errors.append("%s upgrades %s, which is not in the register" % (e["hc"], t))
            elif x["state"] != "active":
                errors.append("%s upgrades %s, which is withdrawn" % (e["hc"], t))
            elif t == e["hc"]:
                errors.append("%s upgrades itself" % e["hc"])
    for c in cycles([e for e in entries if e["state"] == "active"]):
        errors.append("upgrade cycle: " + c)
    return errors


def cmd_check(argv):
    reg = load()
    entries = reg["rules"]
    errors = validate(entries)
    by_hc = {e["hc"]: e for e in entries}
    adv_no_up = sum(e["state"] == "active" and e["tier"] == "advanced" and not e["upgrades"] for e in entries)
    ctx = Context()
    allc = all_clauses()
    count = {}
    nclauses, moved = 0, 0
    stale_text = stale = 0
    for f, (cl, un, tags) in allc.items():
        for h, i in tags:
            count[h] = count.get(h, 0) + 1
            e = by_hc.get(h)
            if e is None:
                errors.append("%s (%s line %d) is not in the register (a new number? run --sync)" % (h, f, i + 1))
            elif e["state"] != "active":
                errors.append("%s (%s line %d) is withdrawn: a number is never reused" % (h, f, i + 1))
        inclause = {}
        for c in cl:
            inclause[c["hc"]] = inclause.get(c["hc"], 0) + 1
        intags = {}
        for h, i in tags:
            intags[h] = intags.get(h, 0) + 1
            if intags[h] > inclause.get(h, 0):
                errors.append("%s (%s line %d) stands outside a normative clause (an informative section, a "
                              "note or a code block)" % (h, f, i + 1))
        for sec, i, t in un:
            errors.append("untagged requirement in %s section %s (line %d): %s (add a tag, or run --tag)" % (
                f, sec, i + 1, tm.short(t, 110)))
        for c in cl:
            nclauses += 1
            e = by_hc.get(c["hc"])
            if e is None or e["state"] != "active":
                continue
            if (c["section"] or "0") != e["section"]:
                moved += 1
            if c["tier"] is None:
                errors.append("%s (%s line %d): no tier marker (run --tag)" % (c["hc"], f, c["line"] + 1))
            elif c["tier"] != e["tier"] or c["upgrades"] != e["upgrades"]:
                errors.append("%s (%s line %d): the tier marker differs from the register (run --tag)" % (
                    c["hc"], f, c["line"] + 1))
            if key(c["text"]) != key(e["text"]):
                stale_text += 1
                if stale_text <= 10:
                    errors.append("%s: the register text differs from the clause (run --sync)" % c["hc"])
            tests, aliases, _ev, _j = derive(c, ctx)
            aliases = sorted(set(aliases) | set(e.get("addedAliases", [])), key=alias_sort)
            if tests != e["tests"] or aliases != e["aliases"]:
                stale += 1
                if stale <= 10:
                    errors.append("%s: tests or old IDs differ from the documents (run --sync)" % e["hc"])
    if stale_text > 10:
        errors.append("... %d rules in all whose text differs from the clause (run --sync)" % stale_text)
    if stale > 10:
        errors.append("... %d rules in all whose tests or old IDs differ (run --sync)" % stale)
    for e in entries:
        if e["state"] == "active" and count.get(e["hc"], 0) != 1:
            errors.append("%s: an active rule needs exactly one tag in the documents, found %d" % (
                e["hc"], count.get(e["hc"], 0)))
    known = set(reg.get("knownUntested", []))
    gaps = [e for e in entries if untested_shall(e)]
    for e in gaps:
        if e["hc"] not in known:
            errors.append("%s: a shall with no test, not marked not-executable: %s" % (e["hc"],
                                                                                       tm.short(e["text"], 100)))
    closed = len(known - {e["hc"] for e in gaps})
    active = [e for e in entries if e["state"] == "active"]
    print("hc_register: %d rules (%d active, %d withdrawn), %d tagged clauses in the documents" % (
        len(entries), len(active), len(entries) - len(active), nclauses))
    print("hc_register: %d shall without a test (knownUntested %d%s); %d Advanced rules name no upgrade yet "
          "(to review)%s" % (len(gaps), len(known), ", %d since closed" % closed if closed else "", adv_no_up,
                             "; %d clauses stand in another section than their number's" % moved if moved else ""))
    if errors:
        for x in errors[:60]:
            print("hc_register: " + x)
        if len(errors) > 60:
            print("hc_register: ... and %d more" % (len(errors) - 60))
        print("hc_register: FAILED: %d problems" % len(errors))
        return 1
    print("hc_register: check passed")
    return 0


PATCH_FIELDS = {"tier", "upgrades", "aliases", "appliesTo", "state", "mergedInto", "evidence", "status", "since"}


def cmd_apply(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as x:
        print("hc_register: apply FAILED: cannot read %s (%s)" % (path, x))
        return 1
    patches = data.get("patches") if isinstance(data, dict) else data
    if not isinstance(patches, list):
        print("hc_register: apply FAILED: a patch file is a list of {hc, set}, or {\"patches\": [...]}")
        return 1
    reg = load()
    entries = reg["rules"]
    by_hc = {e["hc"]: e for e in entries}
    errors, done = [], 0
    for i, p in enumerate(patches):
        where = "patch %d" % (i + 1)
        if not isinstance(p, dict) or not isinstance(p.get("set"), dict):
            errors.append("%s: not {hc, set: {...}}" % where)
            continue
        e = by_hc.get(p.get("hc"))
        if e is None:
            errors.append("%s: %s is not in the register" % (where, p.get("hc")))
            continue
        where += " (%s)" % e["hc"]
        st = p["set"]
        for k in sorted(set(st) - PATCH_FIELDS):
            errors.append("%s: unknown field %r" % (where, k))
        if "tier" in st:
            if st["tier"] not in ("basic", "advanced"):
                errors.append("%s: tier %r" % (where, st["tier"]))
            else:
                e["tier"] = st["tier"]
                e["tierBasis"] = "set by --apply"
                e["tierConfidence"] = "reviewed"
        if "upgrades" in st:
            v = st["upgrades"]
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                errors.append("%s: upgrades is a list of HC numbers" % where)
            else:
                e["upgrades"] = list(dict.fromkeys(v))
        if "aliases" in st:
            v = st["aliases"]
            if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v):
                errors.append("%s: aliases is a list of old IDs" % where)
            else:
                e["addedAliases"] = sorted(set(e.get("addedAliases", [])) | set(v), key=alias_sort)
                e["aliases"] = sorted(set(e["aliases"]) | set(v), key=alias_sort)
        if "appliesTo" in st:
            if not isinstance(st["appliesTo"], str):
                errors.append("%s: appliesTo is a string" % where)
            else:
                e["appliesTo"] = st["appliesTo"]
        if "state" in st:
            if st["state"] not in ("active", "withdrawn"):
                errors.append("%s: state %r" % (where, st["state"]))
            else:
                e["state"] = st["state"]
        if "mergedInto" in st:
            v = st["mergedInto"]
            if isinstance(v, str):
                v = [v]
            if v is None:
                e.pop("mergedInto", None)
            elif not isinstance(v, list) or not v or not all(isinstance(x, str) for x in v):
                errors.append("%s: mergedInto is a list of HC numbers (the first is where the rule mainly went)"
                              % where)
            else:
                e["mergedInto"] = list(dict.fromkeys(v))
                if "state" not in st:
                    e["state"] = "withdrawn"
        if "since" in st:
            if st["since"] not in ("1.0", "1.1"):
                errors.append("%s: since %r" % (where, st["since"]))
            else:
                e["since"] = e["sinceSet"] = st["since"]
        if "evidence" in st:
            v = st["evidence"]
            if not isinstance(v, list) or not all(isinstance(x, dict) and x.get("kind") for x in v):
                errors.append("%s: evidence is a list of items with a kind" % where)
            else:
                e["patchEvidence"] = v
                real = [x for x in e["evidence"] if x.get("kind") != "none"]
                e["evidence"] = merge_evidence(real, v) or e["evidence"]
                if any(x.get("kind") != "none" for x in e["evidence"]) and "status" not in st and \
                        not e.get("statusSet"):
                    e["status"] = "built"
        if "status" in st:
            if st["status"] not in ("built", "specified", "not-executable"):
                errors.append("%s: status %r" % (where, st["status"]))
            else:
                e["status"] = e["statusSet"] = st["status"]
        done += 1
    errors += validate(entries)
    if errors:
        for x in errors[:60]:
            print("hc_register: " + x)
        print("hc_register: apply FAILED: %d problems; nothing written" % len(errors))
        return 1
    entries.sort(key=order_key)
    dump(register_doc(entries, reg.get("knownUntested", [])))
    print("hc_register: apply: %d patches applied. Run --tag to print the new tier markers in the documents, "
          "then --check." % done)
    return 0


# ---------------------------------------------------------------- 6. Markdown and LaTeX

def doc_title(f):
    t = read(os.path.join(SPEC, f)) or ""
    m = re.match(r"^# (.*)$", t, re.M)
    return m.group(1).strip() if m else f


def outline(text):
    """{section number: its heading title, without the number and *(informative)*} of a document."""
    out, fence = {}, False
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        h = None if fence else re.match(r"^#{2,6}\s+(\d+(?:\.\d+)*)\.?\s+(.*)$", ln)
        if h and h.group(1) not in out:
            out[h.group(1)] = re.sub(r"\s*\*\(informative\)\*\s*", " ", h.group(2)).strip()
    return out


NOTE_SKIP = re.compile(r"^\*\*(?:Status|Conformance language|Track)\b")


def notes_of(text, cl):
    """{HC number: [note text]}: each blockquote (a `> *Note (informative).*` block, or other informative
    commentary in a blockquote) after a clause goes under the last clause of the list item, row or paragraph it
    follows, when no heading and no other paragraph stands between."""
    lines = text.split("\n")
    blocks = sorted((at, at + len(raw)) for _s, raw, at in mt.section_blocks_at(text))
    groups, cur, fence = [], None, False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fence = not fence
        q = None if fence else re.match(r"^\s*>\s?(.*)$", ln)
        if q:
            if cur is None:
                cur = (i, [])
                groups.append(cur)
            cur[1].append(q.group(1))
        else:
            cur = None
    out = {}
    for start, body in groups:
        paras, acc = [], []
        for b in body:
            if b.strip():
                acc.append(b.strip())
            elif acc:
                paras.append(" ".join(acc))
                acc = []
        if acc:
            paras.append(" ".join(acc))
        if not paras or NOTE_SKIP.match(paras[0]):
            continue
        prev = [b for b in blocks if b[1] <= start]
        if not prev:
            continue
        b0 = prev[-1]
        if heading_between(lines, b0[1], start):
            continue
        holders = [c for c in cl if c["span"][0] <= b0[0] < c["span"][1] and c["line"] < start]
        if not holders:
            # a note after an untagged list item, a table or a list's end: the last clause before it, when no
            # heading stands between (the note comments on the clauses it follows)
            holders = [c for c in cl if c["line"] < start and not heading_between(lines, c["line"], start)]
        if not holders:
            continue
        c = max(holders, key=lambda x: x["line"])
        out.setdefault(c["hc"], []).append(paras)
    return out


TABLE_REF = re.compile(r"\b(?:this|the following|the) table\b|\btable (?:below|above)\b", re.I)
TABLE_SEP = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


def tables_of(text, cl):
    """{HC number: [table lines]}: an untagged table (with a header row) that directly follows a clause which points
    to it ("as this table says", "the table below") or ends with a colon is part of that clause."""
    lines = text.split("\n")
    last = {}
    for c in cl:
        if c["kind"] != "row" and (c["span"][1] not in last or last[c["span"][1]]["line"] < c["line"]):
            last[c["span"][1]] = c
    out = {}
    for end, c in last.items():
        i = end
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i + 1 >= len(lines) or not lines[i].lstrip().startswith("|") or not TABLE_SEP.match(lines[i + 1]):
            continue
        j = i
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            j += 1
        rows = [x.strip() for x in lines[i:j]]
        if any(TAG.search(r) for r in rows):
            continue
        if c["text"].rstrip().endswith(":") or TABLE_REF.search(c["text"]):
            out[c["hc"]] = rows
    return out


def clause_parts(c):
    """[("text", md) | ("table", [row lines])]: a clause's text with each table it holds (two or more rows in a
    list item or paragraph, the first its header) set apart, or None when it holds none."""
    text = c["text"]
    lines = [x for x in c["lines"]]
    runs, i = [], 0
    while i < len(lines):
        if lines[i].startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            runs.append(lines[i:j])
            i = j
        else:
            i += 1
    out, rest = [], text
    for rows in runs:
        joined = " ".join(rows)
        k = rest.find(joined)
        if k < 0:
            continue
        if rest[:k].strip():
            out.append(("text", rest[:k].strip()))
        out.append(("table", rows))
        rest = rest[k + len(joined):]
    if not any(kind == "table" for kind, _x in out):
        return None
    if rest.strip():
        out.append(("text", rest.strip()))
    return out


def table_cells(row):
    return [x.strip() for x in re.split(r"(?<!\\)\|", row.strip().strip("|"))]


ROW_HEADS = {}


def row_heads(text):
    """{HC number: [header cells]} for every table row that holds a tag, from the table's header row."""
    out = {}
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1].strip()):
            head = table_cells(lines[i])
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                m = re.search(r"\*\*(HC [\d.]+\([^*]*?\))\*\*", lines[j])
                if m:
                    out[m.group(1)] = head
                j += 1
            i = j
        else:
            i += 1
    return out


def row_prose(md, heads):
    """A table-row clause ('| a | b |') as running text, each cell after the first under its column head."""
    cells = table_cells(md)
    out = cells[0]
    if heads and heads[0] and not re.search(r"\b(shall|should|may)\b", out):
        out = "%s %s:" % (heads[0], out)
    first = True
    for h, c in zip(heads[1:], cells[1:]):
        if c:
            sep = " " if first and out.rstrip().endswith(":") else "; "
            out += sep + ("%s: %s" % (h, c) if h else c)
            first = False
    return out


def with_heads(e, md):
    md = re.sub(r"\s+", " ", md).strip()
    heads = ROW_HEADS.get(e["hc"])
    if heads and md.startswith("|"):
        return row_prose(md, heads)
    return md


def appendix(reg):
    """The FULL appendix: [(doc number, file, title, [(section, section title, [entry])])], {hc: [note]} and
    {hc: [table lines]}."""
    entries = sorted(reg["rules"], key=order_key)
    out, notes, tables, parts = [], {}, {}, {}
    for n, _label, f in DOCS:
        es = [e for e in entries if e["doc"] == f and e["state"] == "active"]
        if not es:
            continue
        text = read(os.path.join(SPEC, f)) or ""
        cl, _un = clauses(f, text)
        ROW_HEADS.update(row_heads(text))
        notes.update(notes_of(text, cl))
        tables.update(tables_of(text, cl))
        for c in cl:
            ps = clause_parts(c)
            if ps:
                parts[c["hc"]] = ps
        titles = outline(text)
        secs = []
        for e in es:
            if not secs or secs[-1][0] != e["section"]:
                secs.append((e["section"], titles.get(e["section"], ""), []))
            secs[-1][2].append(e)
        out.append((n, f, doc_title(f), secs))
    return out, notes, tables, parts


EV_KIND = {"rating-run": "rating run", "conformance": "conformance", "repo-test": "repository test",
           "rust-test": "Rust test", "e2e": "end-to-end", "site-test": "site test", "redteam": "red team",
           "simulator": "simulator", "vectors": "vectors", "formal": "TLA+/proof"}
NOTEXEC_KIND = {"hardware": "hardware bench test", "review": "review", "procedural": "ceremony check",
                "controller": "controller test", "certification": "certification check"}


def ev_summary(e):
    """One line: what evidence the rule has."""
    if e["status"] == "not-executable":
        why = e.get("statusReason", "")
        m = re.search(r"not executable: ([^)]+)\)", e["text"])
        kind = NOTEXEC_KIND.get(why.split(" ")[0], "") if why else ""
        if "inspection" in why or (m and "inspection" in m.group(1)):
            kind = "inspection"
        if not kind and m:
            kind = m.group(1).strip()
        return "Not executable: %s" % (kind or "only a hardware, review or ceremony check can test it")
    real = [x for x in e["evidence"] if x.get("kind") != "none"]
    if not real:
        return "Specified, not built" + (" (new in 1.1)" if e["since"] == "1.1" else "")
    kinds = []
    for x in real:
        k = EV_KIND.get(x["kind"], x["kind"])
        if k not in kinds:
            kinds.append(k)
    first = re.sub(r"\s*\((?:results file of|test round)[^)]*\)", "", real[0]["summary"])
    first = re.split(r";\s", first)[0]
    if len(first) > 90:
        first = first[:88].rsplit(" ", 1)[0] + " ..."
    return "Built: %d record%s (%s); e.g. %s" % (len(real), "" if len(real) == 1 else "s", ", ".join(kinds), first)


def ev_short(e):
    """--print: the evidence in a word or two: Built, Specified or Not executable: <kind>."""
    s = ev_summary(e)
    if s.startswith("Built"):
        return "Built"
    if s.startswith("Specified"):
        return "Specified"
    kind = s.split(": ", 1)[1]
    return "Not executable: " + (kind.split(" ")[0] if len(kind) > 24 else kind)


def tier_text(e):
    return "Advanced" + ("; upgrades " + ", ".join(e["upgrades"]) if e["upgrades"] else "") \
        if e["tier"] == "advanced" else "Basic"


def state_note(e):
    if e["state"] == "active":
        return ""
    return "withdrawn" + ("; merged into %s" % ", ".join(e["mergedInto"]) if e.get("mergedInto") else "")


def lookup(entries):
    """Old ID -> active HC numbers that carry it."""
    m = {}
    for e in sorted(entries, key=order_key):
        if e["state"] == "active":
            for a in e["aliases"]:
                m.setdefault(a, []).append(e["hc"])
    return sorted(m.items(), key=lambda kv: alias_sort(kv[0]))


def totals_rows(entries):
    act = [e for e in entries if e["state"] == "active"]
    rows = []
    for n, label, f in DOCS:
        es = [e for e in act if e["doc"] == f]
        if es:
            rows.append((str(n), label, es))
    rows.append(("", "All", act))

    def cnt(es):
        return [len(es), sum(e["tier"] == "basic" for e in es), sum(e["tier"] == "advanced" for e in es),
                sum(e["status"] == "built" for e in es), sum(e["status"] == "specified" for e in es),
                sum(e["status"] == "not-executable" for e in es), sum(e["since"] == "1.1" for e in es)]
    return [(n, label, cnt(es)) for n, label, es in rows]


MD_INTRO = ("**How to read a rule.** `HC <document>.<section>(<n>)`: `HC 6.2.3(5)` is Part 6, Section 2.3, "
            "requirement 5; a sub-clause adds a letter, `HC 6.2.3(5)(a)`. Documents 1 to 9 are Parts 1 to 9 (Part 7 is "
            "the HEART Core Standard); 10 Kill Switch, 11 Command Center, 12 Warden, 13 Hub (Monitor), 14 API Standard, "
            "15 Signal Tables, 16 to 21 the 1.1 documents. A number is never changed or reused; a removed rule stays, "
            "withdrawn, and the last table says where it went. Some numbers carry a decimal, such as HC 6.3.6(7.2): "
            "they are old printed rule numbers kept as permanent numbers, not sub-rules of HC 6.3.6(7). The numbers "
            "printed before list items in the documents (\"rule 19\") are not HC numbers: a clause cites another rule "
            "by its HC number, and keeps an old printed reference only in square brackets, such as \"HC 14.7.4(46) to "
            "(50) [API Standard 7.4 rule 19]\". **Tier**: *Basic* applies to every HEART system (a Part 9 Basic rule "
            "binds every claim); *Advanced* applies only with a module, Autonomy Level, Feature Set, profile, binding "
            "(such as HEART Line or a HEART Gateway) or 1.1 document, and, where it tightens another rule, names it "
            "(*upgrades*). An Advanced rule never loosens what it upgrades; the only exceptions are the owner-approved "
            "ones listed in [Start Here](HEART-Start-Here.md), \"Looser than 1.0\". Each rule is printed in full, as in its document, with its informative notes under "
            "it, the Part 9 tests its own text cites, and one line of evidence: *Built* (a recorded run exists), "
            "*Specified, not built* (no run yet), or *Not executable* (only a hardware, inspection, review, audit or "
            "ceremony check can test it; such a rule may still name a Part 9 hands-on test). A *Built* rule whose text "
            "says \"not executable\" has a software run (for example the Warden simulation) while its hardware part "
            "needs a bench test. A table row is printed with its column heads. \"shall\", \"should\" and \"may\" are used as in the ISO/IEC Directives, Part 2.")


def cmd_md(out):
    reg = load()
    entries = reg["rules"]
    groups, notes, tables, parts = appendix(reg)
    L = ["# HEART-CORTEX rules: the HC register",
         "**Track:** Every track, optional: every requirement once, in full, with its HC number, tier, notes, tests "
         "and evidence.", "",
         "> **Status:** HEART-CORTEX 1.0 Candidate and 1.1 Candidate. Informative: this file adds no requirements. "
         "The rules are in the normative documents listed in [Start Here](HEART-Start-Here.md), \"The normative "
         "document set\"; where this file and a document differ, the document is right.", "",
         "Generated by `tools/hc_register.py --md HC-RULES.md` from `rules/hc-register.json` and the documents; do "
         "not edit by hand. `python3 tools/hc_register.py --check` checks that every active rule has exactly one tag "
         "in its document and that the register's text is the clause's.", "", MD_INTRO, "", "## Totals", "",
         "| No. | Document | Rules | Basic | Advanced | Built | Specified | Not executable | New in 1.1 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for n, label, c in totals_rows(entries):
        if n:
            L.append("| %s | %s | %s |" % (n, label, " | ".join(str(x) for x in c)))
        else:
            L.append("| | **All** | %s |" % " | ".join("**%d**" % x for x in c))
    L.append("")
    for n, f, title, secs in groups:
        L += ["## %d. %s" % (n, title), "", "File: [%s](%s)." % (f, f), ""]
        for sec, stitle, es in secs:
            L += ["### Section %s%s" % (sec, (". " + stitle) if stitle else ""), ""]
            for e in es:
                text = with_heads(e, e["text"])
                ind = "  " if e.get("sub") else ""
                ps = parts.get(e["hc"]) or [("text", text)]
                first = ps[0][1] if ps[0][0] == "text" else ""
                L.append("%s**%s** *[%s]*%s %s" % (ind, e["hc"], tier_text(e),
                                                   " *(new in 1.1)*" if e["since"] == "1.1" else "", first))
                L.append("")
                for kind, x in ps[1:] if first else ps:
                    L += ([ind + r for r in x] if kind == "table" else [ind + x]) + [""]
                if e["hc"] in tables:
                    L += [ind + r for r in tables[e["hc"]]] + [""]
                for note in notes.get(e["hc"], []):
                    for k, p in enumerate(note):
                        L.append("%s> %s" % (ind, p))
                        if k + 1 < len(note):
                            L.append("%s>" % ind)
                    L.append("")
                L.append("%s<sub>Tests: %s. %s.</sub>" % (ind, ", ".join("`%s`" % t for t in e["tests"]) or "none",
                                                         ev_summary(e)))
                L.append("")
    L += ["## Old ID to HC number", "", "| Old ID | HC |", "|---|---|"]
    for a, hs in lookup(entries):
        L.append("| `%s` | %s |" % (a, ", ".join(hs)))
    L += ["", "## HC number to old ID", "", "| HC | Old IDs |", "|---|---|"]
    for e in sorted(entries, key=order_key):
        if e["state"] == "active" and e["aliases"]:
            L.append("| %s | %s |" % (e["hc"], ", ".join("`%s`" % a for a in e["aliases"])))
    L += ["", "## Withdrawn numbers", "", "A withdrawn number is never reused. Where its requirement went:", "",
          "| Withdrawn | Old IDs | Where it went |", "|---|---|---|"]
    for e in sorted(entries, key=order_key):
        if e["state"] != "active":
            L.append("| %s | %s | %s |" % (e["hc"], ", ".join("`%s`" % a for a in e["aliases"]) or "",
                                          ", ".join(e.get("mergedInto") or []) or "removed (not a requirement)"))
    L.append("")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("hc_register: wrote %s (%d active rules in full, %d withdrawn)" % (
        out, sum(e["state"] == "active" for e in entries), sum(e["state"] != "active" for e in entries)))
    return 0


TEX_CHARS = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
             "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}",
             ">": r"\textgreater{}", "|": r"\textbar{}", "\"": r"\textquotedbl{}"}
TEX_UNICODE = {"−": r"\ensuremath{-}", "÷": r"\ensuremath{\div}", "≤": r"\ensuremath{\le}", "≥": r"\ensuremath{\ge}",
               "→": r"\ensuremath{\rightarrow}", "←": r"\ensuremath{\leftarrow}", "↔": r"\ensuremath{\leftrightarrow}",
               "×": r"\ensuremath{\times}", "±": r"\ensuremath{\pm}", "µ": r"\ensuremath{\mu}",
               "μ": r"\ensuremath{\mu}", "°": r"\textdegree{}", "§": r"\S{}", "…": r"\dots{}", "–": "--",
               "—": "---", "‘": "`", "’": "'", "“": "``", "”": "''", "·": r"\textperiodcentered{}",
               "≠": r"\ensuremath{\neq}", "≈": r"\ensuremath{\approx}", "⇒": r"\ensuremath{\Rightarrow}",
               "✓": "yes", "✔": "yes", "ℹ": "i", "•": r"\textbullet{}", " ": "~", " ": "~",
               "′": "'", "″": "''", "∞": r"\ensuremath{\infty}", "Ω": r"\ensuremath{\Omega}",
               "α": r"\ensuremath{\alpha}", "β": r"\ensuremath{\beta}", "Δ": r"\ensuremath{\Delta}",
               "√": r"\ensuremath{\surd}", "€": "EUR", "²": r"\textsuperscript{2}", "³": r"\textsuperscript{3}",
               "½": "1/2", "¼": "1/4", "≡": r"\ensuremath{\equiv}", "∈": r"\ensuremath{\in}", "⊆": r"\ensuremath{\subseteq}",
               "∧": r"\ensuremath{\wedge}", "‖": r"\ensuremath{\|}", "∨": r"\ensuremath{\vee}", "¬": r"\ensuremath{\neg}"}
# every Greek letter, in case a rule names one (epsilon as \varepsilon, the usual form for a tolerance)
TEX_UNICODE.update({c: r"\ensuremath{\%s}" % n for c, n in zip(
    "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ",
    "alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi "
    "omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split())})
TEX_UNICODE.update({"ο": "o", "ς": r"\ensuremath{\varsigma}", "ϵ": r"\ensuremath{\epsilon}", "ϕ": r"\ensuremath{\phi}",
                    "‐": "-", "‑": "-", "‒": "--", "―": "---", "‚": ",", "„": ",,", "«": r"\guillemotleft{}",
                    "»": r"\guillemotright{}", "≪": r"\ensuremath{\ll}", "≫": r"\ensuremath{\gg}", "∑": r"\ensuremath{\sum}",
                    "∀": r"\ensuremath{\forall}", "∃": r"\ensuremath{\exists}", "∅": r"\ensuremath{\emptyset}",
                    "∉": r"\ensuremath{\notin}", "∩": r"\ensuremath{\cap}", "∪": r"\ensuremath{\cup}",
                    "⊂": r"\ensuremath{\subset}", "⊇": r"\ensuremath{\supseteq}", "↑": r"\ensuremath{\uparrow}",
                    "↓": r"\ensuremath{\downarrow}", "⇔": r"\ensuremath{\Leftrightarrow}", "·": r"\textperiodcentered{}",
                    "\u00ad": "", "\u200b": "", "\ufeff": "", "\u2009": r"\,", "\u202f": r"\,", "\u2002": r"\enspace{}",
                    "\u2003": r"\quad{}"})
TEX_UNKNOWN = set()


def tex_plain(s):
    out = []
    for ch in s:
        if ch in TEX_CHARS:
            out.append(TEX_CHARS[ch])
        elif ord(ch) < 128:
            out.append(ch)
        elif ch in TEX_UNICODE:
            out.append(TEX_UNICODE[ch])
        elif ch in "éèêëàâäôöüùûçñíóúÉÖÜÄßåøæ":
            out.append(ch)                       # T1 + utf8 handle these
        else:
            TEX_UNKNOWN.add(ch)
            out.append("[U+%04X]" % ord(ch))
    return "".join(out)


def tex_code(s):
    # break points: after - . _ / and a %xx escape, and inside a long camelCase word (narrow book columns)
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", "\x00", s) if re.search(r"[A-Za-z]{13,}", s) else s
    return r"\texttt{%s}" % (tex_plain(s).replace("-", "-\\allowbreak{}").replace(".", ".\\allowbreak{}")
                              .replace(r"\_", r"\_\allowbreak{}").replace("/", "/\\allowbreak{}")
                              .replace(r"\%", r"\%\allowbreak{}").replace("\x00", "\\allowbreak{}"))


def tex(md):
    """Markdown inline text to LaTeX: code spans, bold, italics, links; everything else escaped."""
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    out = []
    for i, part in enumerate(re.split(r"(`[^`]*`)", md)):
        if i % 2:
            out.append(tex_code(part[1:-1]))
            continue
        segs = re.split(r"(\*\*[^*]+\*\*)", part)
        for j, sg in enumerate(segs):
            if j % 2:
                out.append(r"\textbf{%s}" % tex_ital(sg[2:-2]))
            else:
                out.append(tex_ital(sg))
    return "".join(out)


def tex_ital(s):
    parts = re.split(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", s)
    out = []
    for k, p in enumerate(parts):
        out.append(r"\emph{%s}" % tex_plain(p) if k % 2 else tex_plain(p.replace("*", "")))
    return "".join(out)


def tex_row(md):
    """A table-row clause ('| a | b |') as running text: its cells separated by a bar."""
    cells = [c.strip() for c in re.split(r"(?<!\\)\|", md.strip().strip("|"))]
    return r"\enspace\textbar\enspace{}".join(tex(c) for c in cells if c)


def tex_text(md):
    md = re.sub(r"\s+", " ", md).strip()
    md = re.sub(r"<br\s*/?>", " ", md)
    if md.startswith("|"):
        return tex_row(md)
    return tex(md)


TEX_TABLE_MAX = 2400     # characters: a longer table is printed row by row (a tabularx box cannot break a page)
TEX_PRINT_COL_TABLE_MAX = 1000  # --print: a longer in-column (two-column) table is printed row by row (the tighter
#                                 cut otherwise leaves one too tall for its column: overfull columns)


def tex_hc(h):
    return r"\mbox{%s}" % tex_plain(h)


TEX_PREAMBLE = r"""% hc-rules.tex: the HEART-CORTEX rules in full, for the book's rules appendix.
% Generated by tools/hc_register.py --tex from rules/hc-register.json and the documents; do not edit by hand.
% Input it inside a chapter (it starts with the key, then a heading per document). Needs what book-style.tex
% loads (T1 fonts, utf8, xcolor, booktabs, array, tabularx, hyperref) and multicol. Black and white. The book may
% \renewcommand (or \def before \input) any \hc... macro: \hcfont, \hcnotefont and \hcmetafont set the sizes.
% Layout (the NEC Handbook look): two columns per document. Each rule: its number in bold sans serif, its version
% mark (1.0 framed; 1.1 white on black), its tier, then the rule text in roman. Its informative note under it in a
% smaller sans serif, set in, with a bar at the left. Then one small line with its tests and evidence. A table of
% two columns stays in the column; a wider one spans the page (\hcwide); a very long one is printed row by row.
% The lookup tables at the end are set in three columns.
\providecommand{\hcfont}{\fontsize{8}{9.4}\selectfont}
\providecommand{\hcnotefont}{\fontsize{7.2}{8.5}\selectfont\sffamily}
\providecommand{\hcmetafont}{\fontsize{6.6}{7.6}\selectfont}
\providecommand{\hcragged}{\rightskip=0pt plus 4em\relax}
\providecommand{\hcverbox}[1]{\ifnum\pdfstrcmp{#1}{1.1}=0
  {\setlength{\fboxsep}{0.8pt}\colorbox{black}{\color{white}\sffamily\bfseries\strut#1}}\else
  {\setlength{\fboxsep}{0.6pt}\setlength{\fboxrule}{0.4pt}\fbox{\sffamily\strut#1}}\fi}
\providecommand{\hcmark}[2]{{\scriptsize\hcverbox{#1}\enspace\textsf{[#2]}}}
\providecommand{\hcneed}[1]{\par\vskip 0pt plus #1\penalty-300\vskip 0pt plus -#1\relax}
\providecommand{\hcdocument}[1]{\hcneed{12\baselineskip}\vspace{12pt}
  {\csname phantomsection\endcsname\addcontentsline{toc}{section}{#1}\markright{#1}%
   \noindent\normalfont\sffamily\large\bfseries\raggedright #1\par}\nopagebreak
  \vspace{2pt}{\noindent\rule{\linewidth}{0.8pt}}\par\nopagebreak\vspace{2pt}}
\providecommand{\hcsection}[2]{\par\penalty-200\vspace{6pt}
  {\hcfont\sffamily\bfseries\raggedright\noindent\S\,#1\enspace #2\par}\nopagebreak\vspace{1.5pt}}
\providecommand{\hcintro}[1]{{\small\noindent #1\par}\medskip}
\providecommand{\hcrule}[5]{\par\vspace{2.5pt}%
  {\hcfont\setlength{\leftskip}{#5}\hcragged\noindent{\sffamily\bfseries\mbox{#1}}\hspace{0.5em}\hcmark{#2}{#3}\hspace{0.5em}#4\par}%
  \nopagebreak}
\providecommand{\hcnote}[2]{\par\nopagebreak\vspace{1.5pt}%
  {\setlength{\leftskip}{\dimexpr#2+0.9em\relax}\hcnotefont\hcragged\noindent
   \llap{\vrule width 1.2pt height 1.6ex depth 0.5ex\hspace{0.45em}}#1\par}}
\providecommand{\hcmeta}[3]{\par\nopagebreak\vspace{1pt}%
  {\setlength{\leftskip}{#3}\hcmetafont\hcragged\noindent\textit{Tests:} #1.\enspace\textit{Evidence:} #2.\par}}
\providecommand{\hccont}[2]{\par\nopagebreak\vspace{1.5pt}%
  {\hcfont\setlength{\leftskip}{#2}\hcragged\noindent #1\par}\nopagebreak}
\providecommand{\hctrow}[2]{\par\nopagebreak
  {\setlength{\leftskip}{\dimexpr#1+1em\relax}\footnotesize\hcragged\noindent\hspace{-1em}#2\par}}
\providecommand{\hctable}[4]{\par\nopagebreak\vspace{2pt}%
  {\setlength{\leftskip}{#1}\footnotesize\noindent
   \begin{tabularx}{\dimexpr\linewidth-#1\relax}{@{}#2@{}}\toprule #3\midrule #4\bottomrule\end{tabularx}\par}}
\providecommand{\hccols}{\setcounter{collectmore}{-5}\begin{multicols}{2}\setlength{\parindent}{0pt}\setlength{\parskip}{0pt}\sloppy\setlength{\emergencystretch}{2em}}
\providecommand{\hcendcols}{\end{multicols}}
\providecommand{\hcwide}[1]{\hcendcols#1\par\vspace{6pt}\hccols}
\providecommand{\hclookup}[2]{\hcneed{12\baselineskip}\vspace{14pt}%
  {\csname phantomsection\endcsname\addcontentsline{toc}{section}{#1}\markright{#1}%
   \noindent\normalfont\sffamily\large\bfseries #1\par}\nopagebreak\vspace{2pt}%
  {\noindent\rule{\linewidth}{0.8pt}}\par\nopagebreak\vspace{2pt}{\small\noindent #2\par}\vspace{6pt}}
\providecommand{\hclookcols}[1]{\setcounter{collectmore}{-8}\begin{multicols}{#1}\sloppy\raggedright\footnotesize}
\providecommand{\hcendlookcols}{\end{multicols}}
\providecommand{\hcrow}[2]{{\setlength{\hangindent}{1.2em}\hangafter=1\noindent #1\enspace\ensuremath{\rightarrow}\hspace{0.5em}#2\par}}
"""

TEX_KEY_HEAD = (
    r"\noindent This appendix prints every active rule of HEART-CORTEX 1.1 in full, as its document states it, "
    r"grouped by document and section. It adds no requirement; where it and a document differ, the document is "
    r"right. \emph{shall}, \emph{should} and \emph{may} are used as in the ISO/IEC Directives, Part~2."
    r"\par\smallskip\noindent\textbf{Key to each rule.}"
    r"\par\smallskip{\setlength{\leftskip}{1.2em}\setlength{\parindent}{-1.2em}"
    r"\textbf{Number.} \textsf{\textbf{HC 6.2.3(5)}} is document~6, Section~2.3, requirement~5; a sub-clause adds a "
    r"letter, \textsf{\textbf{HC 6.2.3(5)(a)}}, and is set in. Documents 1 to 9 are Parts 1 to 9 (Part 7 is the HEART "
    r"Core Standard); 10 Kill Switch, 11 Command Center, 12 Warden, 13 Hub (Monitor), 14 API Standard, 15 Signal "
    r"Tables, 16 to 21 the 1.1 documents. A number is never changed or reused: ")
TEX_KEY_WITHDRAWN = r"a withdrawn number stays in the last table, with where its requirement went.\par"
TEX_KEY_WITHDRAWN_PRINT = r"a withdrawn number stays listed in HC-RULES.md, with where its requirement went.\par"
TEX_KEY_MID = (
    r"\textbf{Version mark.} \hcverbox{1.0}~the rule is in HEART-CORTEX 1.0; \hcverbox{1.1}~the rule is new in 1.1 "
    r"(its requirement is not in the 1.0 text). A 1.0 rule may have been reworded in 1.1; its requirement is the "
    r"same or stricter, except the owner-approved exceptions listed in Start Here, ``Looser than 1.0''.\par"
    r"\textbf{Tier.} \textsf{[Basic]} applies to every HEART system (a Part~9 Basic rule binds every claim). "
    r"\textsf{[Advanced]} applies only with a module, Autonomy Level, Feature Set, profile, binding or 1.1 document, "
    r"and, where it tightens another rule, names it (upgrades).\par"
    r"\textbf{Numbers in a rule.} A decimal, as in HC 6.3.6(7.2), is an old printed rule number kept as a permanent "
    r"number. A rule cites another by its HC number; an old printed reference, where kept, is in square brackets: "
    r"HC 14.7.4(46) to (50) [API Standard 7.4 rule 19].\par")
TEX_KEY_NOTE = (
    r"\textbf{Note.} {\hcnotefont Informative commentary is set like this: smaller, sans serif, set in, with a bar "
    r"at the left.} It explains the rule and adds no requirement.\par")
TEX_KEY_TAIL = (
    r"\textbf{Tests line.} {\hcmetafont\textit{Tests:}} the Part~9 test IDs the rule's own text cites "
    r"(``none cited'' when it cites none).\par"
    r"\textbf{Evidence line.} {\hcmetafont\textit{Evidence:}} \emph{Built} (a recorded run exists: how many records, "
    r"of what kind, and one example), \emph{Specified, not built} (no run yet), or \emph{Not executable} (only a "
    r"hardware, inspection, review or ceremony check can test it).\par}"
    r"\smallskip\noindent Example:\par\smallskip"
    r"{\hcfont\noindent{\sffamily\bfseries HC 1.14.1(4)}\enspace\hcmark{1.0}{Advanced; upgrades HC 1.14.1(1)}"
    r"\enspace A system that offers any operation that changes something \dots{} shall also offer \dots\par}")

# --print: the key's last lines for the book's cut, whose tests and evidence are one short line per rule.
TEX_KEY_TAIL_PRINT = (
    r"\textbf{Tests and evidence.} At the end of each rule, flush right in small type: \emph{Built} (a recorded run "
    r"exists), \emph{Specified} (no run yet), or \emph{Not executable} and what alone can test it (a hardware bench "
    r"test, inspection, review, ceremony, controller or certification check). The Part~9 tests a rule cites are named "
    r"in its text, as \texttt{P3-CARD}; a cited test its text does not name comes first, as {\hcmetafont\textit{Tests:} "
    r"\texttt{P6-SURVIVE}\enspace\textperiodcentered\enspace Specified}. The records behind \emph{Built} are listed "
    r"in HC-RULES.md.\par}"
    r"\smallskip\noindent Example:\par\smallskip"
    r"{\hcfont\hcragged\noindent{\sffamily\bfseries HC 1.14.1(4)}\enspace\hcmark{1.0}{Advanced; upgrades HC 1.14.1(1)}"
    r"\enspace A system that offers any operation that changes something \dots{} shall also offer \dots\hcevin{Specified}"
    r"\par}")

# --print: the one short evidence line (only the --print cut uses it): \hcevin sets it flush right at the end of the
# rule's last line (on a line of its own when it does not fit there), \hcev under a table.
TEX_PRINT_MACROS = r"""% --print: each rule's evidence (and any cited test its text does not name) is set flush right at the end of its
% last line (\hcevin), or on a line of its own under a table (\hcev); rule leading 9 pt, 1.2 pt between rules.
\providecommand{\hcevin}[1]{\unskip\nobreak\hfil\penalty50\hskip0.8em\hbox{}\nobreak\hfill
  {\hcmetafont#1}\parfillskip=0pt\finalhyphendemerits=0\relax}
\providecommand{\hcev}[2]{\par\nopagebreak\vspace{0.5pt}%
  {\setlength{\leftskip}{#2}\hcmetafont\hcragged\noindent #1\par}}"""

# --print: tighter spacing (the rule text stays 8 pt): rule leading 9.4 -> 9 pt, 1.2 pt (not 2.5) before each rule.
TEX_PRINT_SPACING = [(r"\providecommand{\hcfont}{\fontsize{8}{9.4}\selectfont}",
                      r"\providecommand{\hcfont}{\fontsize{8}{9}\selectfont}"),
                     (r"\providecommand{\hcrule}[5]{\par\vspace{2.5pt}%", r"\providecommand{\hcrule}[5]{\par\vspace{1.2pt}%")]


def tex_preamble(printed):
    """The macros; --print adds \hcevin and \hcev and tightens the spacing."""
    if not printed:
        return TEX_PREAMBLE.rstrip()
    pre = TEX_PREAMBLE.rstrip()
    for a, b in TEX_PRINT_SPACING:
        assert a in pre, a
        pre = pre.replace(a, b)
    return pre + "\n" + TEX_PRINT_MACROS


# --print: where the notes and lookup tables are. True before and after 1.1 is published: the repository file always
# exists; the heartcortex.ai address is named as 1.1's home from its publication.
TEX_KEY_ONLINE = (
    r"\par\smallskip\noindent\textbf{Online.} The rules' informative notes and the three lookup tables (old rule ID "
    r"to HC number, HC number to old rule ID, and the withdrawn numbers with where each went) are not printed here. "
    r"They are in HC-RULES.md, the full register, in the HEART-CORTEX repository "
    r"(\url{https://github.com/syncaissa/heartcortex.ai}); from the publication of HEART-CORTEX 1.1 it is also at "
    r"\url{https://heartcortex.ai/spec/HC-RULES.md}.")


def tex_key(printed):
    """The appendix's opening key. printed: the book's cut (no note line in the key; the notes and lookups online)."""
    if not printed:
        return TEX_KEY_HEAD + TEX_KEY_WITHDRAWN + TEX_KEY_MID + TEX_KEY_NOTE + TEX_KEY_TAIL
    return TEX_KEY_HEAD + TEX_KEY_WITHDRAWN_PRINT + TEX_KEY_MID + TEX_KEY_TAIL_PRINT + TEX_KEY_ONLINE


TEX_SPAN_COLS = 3          # a table of this many columns or more spans the page (a column is too narrow for it)


def tex_mbox_code(a):
    """An old rule ID kept on one line (KSR-10 never splits after its hyphen) in the narrow lookup columns."""
    return r"\mbox{\texttt{%s}}" % tex_plain(a)


def cmd_tex(out, printed=False):
    """printed (--print): the printed book's cut, every active rule with its number, tier, version mark, text, tests
    and evidence, but no informative notes and no lookup tables (they stay in HC-RULES.md and on the website); the
    evidence is one short run-in line (ev_short, \hcevin) and the spacing is tighter (TEX_PRINT_SPACING)."""
    reg = load()
    entries = reg["rules"]
    groups, notes, tables, parts = appendix(reg)
    act = [e for e in entries if e["state"] == "active"]
    L = [tex_preamble(printed)] + ["{\\raggedbottom\\setlength{\\multicolsep}{6pt}% fixed: shrinkable glue overfills multicol columns",
         "% \\hccols and \\hclookcols set multicol's collectmore below 0 (collect less before balancing: mixed small type\n"
         "% otherwise overfills the last column); reset to 0 at the end"]
    L.append("\\hcintro{%s\\par\\smallskip\\noindent In all: %d active rules (%d marked 1.0, %d marked 1.1; %d Basic, "
             "%d Advanced) and %d withdrawn numbers.}" % (
                 tex_key(printed), len(act), sum(e["since"] != "1.1" for e in act), sum(e["since"] == "1.1" for e in act),
                 sum(e["tier"] == "basic" for e in act), sum(e["tier"] == "advanced" for e in act),
                 len(entries) - len(act)))
    for n, f, title, secs in groups:
        L.append("\\hcdocument{%d.\\texorpdfstring{\\enspace}{ }%s}" % (n, tex_plain(title)))
        L.append("\\hccols")
        for sec, stitle, es in secs:
            L.append("\\hcsection{%s}{%s}" % (tex_plain(sec), tex(stitle)))
            for e in es:
                ind = "1em" if e.get("sub") else "0pt"
                tier = tier_text(e)
                tier = re.sub(r"HC [0-9.]+\([0-9.]+\)(?:\([a-z]\))?", lambda m: tex_hc(m.group(0)), tex_plain(tier))
                ver = "1.1" if e["since"] == "1.1" else "1.0"
                ps = parts.get(e["hc"]) or [("text", with_heads(e, e["text"]))]
                first = ps[0][1] if ps[0][0] == "text" else ""
                L.append("\\hcrule{%s}{%s}{%s}{%s}{%s}" % (tex_plain(e["hc"]), ver, tier, tex_text(first), ind))
                rest = list(ps[1:] if first else ps)
                if e["hc"] in tables:
                    rest.append(("table", tables[e["hc"]]))
                for kind, x in rest:
                    if kind == "text":
                        L.append("\\hccont{%s}{%s}" % (tex_text(x), ind))
                        continue
                    rows = [table_cells(r) for r in x if not TABLE_SEP.match(r)]
                    k = max(len(r) for r in rows)
                    if sum(len(r) for r in x) > (TEX_PRINT_COL_TABLE_MAX if printed and k < TEX_SPAN_COLS
                                                 else TEX_TABLE_MAX):
                        # too tall for one page: each row as a paragraph, "header: cell" for every cell
                        head = rows[0] + [""] * (k - len(rows[0]))
                        L.append("\\hctrow{%s}{%s}" % (ind, r"\enspace\textbar\enspace{}".join(
                            r"\textbf{%s}" % tex(h) for h in head if h)))
                        for r in rows[1:]:
                            cells = r + [""] * (k - len(r))
                            L.append("\\hctrow{%s}{%s}" % (ind, "; ".join(
                                ("%s: %s" % (r"\emph{%s}" % tex(head[j]) if head[j] else "", tex(c))).lstrip(": ")
                                if j else tex(c) for j, c in enumerate(cells) if c)))
                        continue
                    body = ["%s \\\\" % " & ".join(tex(c) for c in (r + [""] * (k - len(r)))) for r in rows]
                    tab = "\\hctable{%s}{%s}{%s}{%s}" % (ind, "*{%d}{>{\\raggedright\\arraybackslash}X}" % k,
                                                        body[0], "\n".join(body[1:]))
                    # a table of three or more columns is too wide for a column: it spans the page
                    L.append("\\hcwide{%s}" % tab.replace("{%s}" % ind, "{0pt}", 1) if k >= TEX_SPAN_COLS else tab)
                for note in [] if printed else notes.get(e["hc"], []):
                    L.append("\\hcnote{%s}{%s}" % ("\\par ".join(tex_text(p) for p in note), ind))
                if printed:
                    # one short line, "Tests: P6-X, P6-Y · Built" (Tests only for a cited test the text does not name), flush
                    # right at the end of the rule's last paragraph (\hcevin), or on its own line after a table
                    # the tests the printed text already names are not repeated
                    shown = " ".join([x if k == "text" else " ".join(x) for k, x in ps] +
                                     list(tables.get(e["hc"], [])))
                    extra = [t for t in e["tests"] if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(t), shown)]
                    ev = "".join([r"\textit{Tests:} %s\enspace\textperiodcentered\enspace " % ", ".join(
                        tex_code(t) for t in extra)] if extra else []) + tex_plain(ev_short(e))
                    tail = "}{%s}" % ind
                    if L[-1].startswith(("\\hcrule{", "\\hccont{")) and L[-1].endswith(tail) and \
                            not L[-1].endswith("{}" + tail):
                        L[-1] = L[-1][:-len(tail)] + "\\hcevin{%s}" % ev + tail
                    else:
                        L.append("\\hcev{%s}{%s}" % (ev, ind))
                    continue
                L.append("\\hcmeta{%s}{%s}{%s}" % (", ".join(tex_code(t) for t in e["tests"]) or "none cited",
                                                   tex_plain(ev_summary(e)), ind))
        L.append("\\hcendcols")
    if printed:
        L.append("\\setcounter{collectmore}{0}}")
    else:
        lookups(L, entries)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    if TEX_UNKNOWN:
        print("hc_register: note: characters with no LaTeX mapping, written as [U+XXXX]: %s" % " ".join(
            "U+%04X" % ord(c) for c in sorted(TEX_UNKNOWN)))
    print("hc_register: wrote %s (%d active rules in full, %d marked 1.1, %s, %d withdrawn%s)" % (
        out, len(act), sum(e["since"] == "1.1" for e in act),
        "notes omitted (%d in HC-RULES.md)" % sum(len(v) for v in notes.values()) if printed
        else "%d notes" % sum(len(v) for v in notes.values()),
        len(entries) - len(act), ", lookup tables omitted (--print)" if printed else ""))
    return 0


def lookups(L, entries):
    """The three lookup tables at the end of the full --tex appendix (the --print cut leaves them to HC-RULES.md)."""
    L.append("\\hclookup{Old ID to HC number}{Every old rule ID (the kill-switch rule IDs API-7.4.n, CC-, W-, "
             "Part6- and the KSR-n of HEART Kill Switch 1.0) and the active HC clauses that carry it.}")
    L.append("\\hclookcols{3}")
    for a, hs in lookup(entries):
        L.append("\\hcrow{%s}{%s}" % (tex_mbox_code(a), ", ".join(tex_hc(h) for h in hs)))
    L.append("\\hcendlookcols")
    L.append("\\hclookup{HC number to old ID}{Each active HC clause that carries an old rule ID.}")
    L.append("\\hclookcols{3}")
    for e in sorted(entries, key=order_key):
        if e["state"] == "active" and e["aliases"]:
            L.append("\\hcrow{%s}{%s}" % (tex_hc(e["hc"]), ", ".join(tex_mbox_code(a) for a in e["aliases"])))
    L.append("\\hcendlookcols")
    L.append("\\hclookup{Withdrawn numbers}{A withdrawn number is never reused. Each is listed with its old IDs and "
             "the clauses its requirement went to; ``removed'' means it was not a requirement (a keyword table "
             "or a definition).}")
    L.append("\\hclookcols{2}")
    for e in sorted(entries, key=order_key):
        if e["state"] != "active":
            where = ", ".join(tex_hc(h) for h in e.get("mergedInto") or []) or "removed (not a requirement)"
            ids = ", ".join(tex_mbox_code(a) for a in e["aliases"])
            L.append("\\hcrow{%s}{%s%s}" % (tex_hc(e["hc"]), (ids + " \\ensuremath{\\rightarrow} ") if ids else "",
                                            where))
    L.append("\\hcendlookcols")
    L.append("\\setcounter{collectmore}{0}}")


# ---------------------------------------------------------------- 7. statistics for the report

def cmd_stats(argv):
    reg = load()
    act = [e for e in reg["rules"] if e["state"] == "active"]
    print("| No. | Document | Rules | shall | shall not | should | should not | may | Basic | Advanced | Built | "
          "Specified | Not executable | With evidence | Without |")
    print("|" + "---|" * 15)
    tot = [0] * 13
    for n, label, f in DOCS:
        es = [e for e in act if e["doc"] == f]
        row = [len(es)] + [sum(e["verb"] == v for e in es) for v in VERBS] + [
            sum(e["tier"] == "basic" for e in es), sum(e["tier"] == "advanced" for e in es),
            sum(e["status"] == "built" for e in es), sum(e["status"] == "specified" for e in es),
            sum(e["status"] == "not-executable" for e in es),
            sum(any(x["kind"] != "none" for x in e["evidence"]) for e in es),
            sum(not any(x["kind"] != "none" for x in e["evidence"]) for e in es)]
        tot = [a + b for a, b in zip(tot, row)]
        print("| %d | %s | %s |" % (n, label, " | ".join(str(x) for x in row)))
    print("| | **All** | %s |" % " | ".join("**%d**" % x for x in tot))
    conf = {}
    for e in act:
        conf.setdefault((e["tier"], e["tierConfidence"]), 0)
        conf[(e["tier"], e["tierConfidence"])] += 1
    print("\nTier x confidence: " + ", ".join("%s/%s %d" % (k[0], k[1], v) for k, v in sorted(conf.items())))
    kinds = {}
    for e in act:
        for x in e["evidence"]:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    print("Evidence items by kind: " + ", ".join("%s %d" % kv for kv in sorted(kinds.items())))
    print("Since: " + ", ".join("%s %d" % (s, sum(e["since"] == s for e in act)) for s in ("1.0", "1.1")))
    print("With upgrades: %d; Advanced without: %d" % (sum(bool(e["upgrades"]) for e in act),
                                                       sum(e["tier"] == "advanced" and not e["upgrades"]
                                                           for e in act)))
    if "--review" in argv:
        print("\n## Review list (tierConfidence low)\n")
        for e in act:
            if e["tierConfidence"] == "low":
                print("- %s (%s): %s. *%s*" % (e["hc"], e["tier"], e["tierBasis"], tm.short(e["text"], 110)))
    return 0


def main(argv):
    if "--build" in argv:
        return cmd_build(argv)
    if "--tag" in argv:
        return cmd_tag(argv)
    if "--apply" in argv:
        return cmd_apply(argv[argv.index("--apply") + 1])
    if "--sync" in argv:
        return cmd_sync(argv)
    if "--since" in argv:
        return cmd_since(argv)
    if "--rebaseline" in argv:
        return cmd_rebaseline(argv)
    if "--check" in argv:
        return cmd_check(argv)
    if "--md" in argv:
        return cmd_md(argv[argv.index("--md") + 1])
    if "--tex" in argv:
        return cmd_tex(argv[argv.index("--tex") + 1], printed="--print" in argv)
    if "--stats" in argv:
        return cmd_stats(argv)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
