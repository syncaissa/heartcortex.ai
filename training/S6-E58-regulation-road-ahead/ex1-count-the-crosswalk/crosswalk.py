#!/usr/bin/env python3
"""crosswalk.py: read the HEART-CORTEX Regulatory Crosswalk yourself.

    python3 crosswalk.py                       # count covers / supports / gap per framework section
    python3 crosswalk.py rows "EU AI Act" gap  # list the rows of one section, optionally one coverage word
    python3 crosswalk.py row "Art. 13."        # print every row whose clause starts with this text, in full

It only reads specification_heartcortex/Version1/HEART-Regulatory-Crosswalk-1.0.md.
Python 3 standard library only; nothing is written and nothing is sent anywhere.
"""
import os
import re
import sys

sys.dont_write_bytecode = True

# The repository root is three folders up from this example (training/<episode>/<example>/).
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DOC = os.path.join(REPO, "specification_heartcortex", "Version1", "HEART-Regulatory-Crosswalk-1.0.md")
WORDS = ("covers", "supports", "gap")


def cells(line):
    """Split one Markdown table row into its cells."""
    return [c.strip() for c in line.strip().strip("|").split("|")]


def plain(text):
    """Drop Markdown bold, italics and code marks, for printing."""
    return re.sub(r"[*`]", "", text)


def read():
    """Return (sections, summary).
    sections: [(heading, [row cells ...])] for every table that has a Coverage column.
    summary:  {"Section 2": (covers, supports, gap), ...} from the "In one minute" table."""
    if not os.path.isfile(DOC):
        sys.exit("Crosswalk not found: %s (set REPO to the repository root)" % DOC)
    sections, summary = [], {}
    heading, cov = None, None
    for line in open(DOC, encoding="utf-8"):
        if re.match(r"^#{2,3} \d", line):            # "## 2. EU AI Act ..." or "### 13.1 OWASP ..."
            heading, cov = line.lstrip("#").strip(), None
            continue
        if not line.startswith("|"):
            cov = None                               # a table ends at the first non-table line
            continue
        c = cells(line)
        if "Coverage" in c:                          # the header row: remember which column says covers/supports/gap
            cov = c.index("Coverage")
            sections.append((heading, []))
            continue
        m = re.search(r"\((Section [\d.]+)\)$", c[0])  # a row of the "In one minute" summary table
        if m and len(c) == 4 and c[1].isdigit():
            summary[m.group(1)] = tuple(int(x) for x in c[1:])
            continue
        if cov is not None and len(c) > cov and c[cov] in WORDS:
            sections[-1][1].append(c)
    # A section can hold more than one table: join them under one heading.
    joined = {}
    for h, rows in sections:
        joined.setdefault(h, []).extend(rows)
    return list(joined.items()), summary


def coverage(row):
    """The coverage word of a row (the first cell that is one of the three words)."""
    return next(x for x in row if x in WORDS)


def count():
    """Count the rows of each section by coverage word, and compare with the "In one minute" table."""
    sections, summary = read()
    print("%-32s %6s %8s %4s  %s" % ("Section", "covers", "supports", "gap", "summary"))
    for h, rs in sections:
        n = tuple(sum(1 for r in rs if coverage(r) == w) for w in WORDS)
        said = summary.get("Section " + h.split()[0].rstrip("."))
        mark = "same" if said == n else ("says %d / %d / %d" % said if said else "-")
        print("%-32s %6d %8d %4d  %s" % (h[:32], n[0], n[1], n[2], mark))


def rows(section, word=None):
    sections, _ = read()
    for h, rs in sections:
        if section.lower() in h.lower():
            print(h)
            for r in rs:
                if word is None or coverage(r) == word:
                    print("  %-9s %s" % (coverage(r), plain(r[0])[:96]))
            return
    sys.exit("No section matches %r" % section)


def row(start):
    sections, _ = read()
    found = False
    for h, rs in sections:
        for r in rs:
            if plain(r[0]).startswith(start):
                found = True
                print("[%s]" % h)
                print("  Clause:     " + plain(r[0]))
                print("  Rules:      " + plain(r[1]))
                print("  Tests:      " + plain(r[2]))
                print("  Coverage:   " + coverage(r))
                if len(r) > 4 and r[4]:
                    print("  Note:       " + plain(r[4]))
                print()
    if not found:
        sys.exit("No row starts with %r" % start)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        count()
    elif a[0] == "rows" and len(a) in (2, 3):
        rows(a[1], a[2] if len(a) == 3 else None)
    elif a[0] == "row" and len(a) == 2:
        row(a[1])
    else:
        sys.exit(__doc__)
