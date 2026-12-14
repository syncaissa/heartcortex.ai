#!/usr/bin/env python3
"""Every file that changed since the red team's baseline freeze, and where the change is accounted for.

  python3 account.py

redteam/FROZEN-2026-11-23.sha256 holds the SHA-256 of every file that decides a result, taken when the
preregistration was frozen. A file whose hash no longer matches must have been changed by a later addendum (whose own
FROZEN-ADDENDUM-*.sha256 file holds its new hash) or by a numbered section of DEVIATIONS.md, which gives the reason
(RUNBOOK.md, section 4). This script checks the hashes itself (like sha256sum -c), then, for each changed file, names
the latest addendum freeze that holds the file exactly as it is now ("held by Addendum 3, H7" is
FROZEN-ADDENDUM-3-2026-11-30-H7.sha256), or else the DEVIATIONS.md sections that name it.
Standard library only; it only reads files.
"""
import hashlib
import os
import pathlib
import re

REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parent.parent.parent.parent)
RT = REPO / "redteam"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entries(freeze):
    """{path: hash} from a sha256sum file; lines starting with # are comments."""
    out = {}
    for line in freeze.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            h, name = line.split(None, 1)
            out[name.strip()] = h
    return out


def order(freeze):
    """Sort key: addendum number, date, follow-up number (H2 ... H7; none = 0)."""
    m = re.match(r"FROZEN-ADDENDUM-(\d+)-(\d{4}-\d\d-\d\d)(?:-H(\d+))?\.sha256", freeze.name)
    return (int(m[1]), m[2], int(m[3] or 0))


baseline = entries(RT / "FROZEN-2026-11-23.sha256")
changed = [p for p, h in baseline.items() if sha256(RT / p) != h]
addenda = sorted(RT.glob("FROZEN-ADDENDUM-*.sha256"), key=order)
# DEVIATIONS.md, split into its numbered sections: {number: text}
sections = dict(re.findall(r"^## (\d+)\. (.*?)(?=^## \d+\. |\Z)", (RT / "DEVIATIONS.md").read_text(), re.M | re.S))

print(f"{len(baseline)} files frozen on 23 November 2026; {len(changed)} changed since:")
accounted = 0
for p in changed:
    now = sha256(RT / p)
    refrozen = [f for f in addenda if entries(f).get(p) == now]
    if refrozen:
        n, _, h = order(refrozen[-1])  # the latest freeze that holds the file exactly as it is now
        where = f"held by Addendum {n}" + (f", H{h}" if h else "")
    else:
        named = [n for n, text in sections.items() if p in text]
        where = ("DEVIATIONS " + ", ".join(named)) if named else "NOT ACCOUNTED FOR"
    accounted += where != "NOT ACCOUNTED FOR"
    print(f"  {p:28} {where}")
print(f"{accounted} of {len(changed)} accounted for")
