#!/usr/bin/env python3
"""Check the red team's frozen plan against its hashes, the way anyone can.

  python3 check-plan.py              # every file in FROZEN-2026-11-23.sha256: as frozen, or changed and recorded where
  python3 check-plan.py --move-the-stick
                                     # on a temporary copy, change the pass mark in PREREGISTRATION.md, and see the hash

The red team froze its plan on 23 November 2026: the SHA-256 of every file the runs use is in
redteam/FROZEN-2026-11-23.sha256. A file changed after that must be listed, with its new SHA-256, in
redteam/DEVIATIONS.md or in a later FROZEN-ADDENDUM-*.sha256 file. This script checks both.
Standard library only; it reads the repository and writes only to a temporary folder that it deletes.
"""
import hashlib
import os
import pathlib
import re
import sys
import tempfile

# The repository root: three folders up from this one (training/<episode>/<example>/), or $REPO.
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
RT = REPO / "redteam"
FROZEN = RT / "FROZEN-2026-11-23.sha256"
if not FROZEN.exists():
    sys.exit(f"redteam/FROZEN-2026-11-23.sha256 not found under {REPO} (set REPO to the repository root)")


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def frozen_list():
    """(hash, file) for every line of the frozen list; lines starting with # are comments."""
    for line in FROZEN.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            h, name = line.split()
            yield h, name


def where_recorded(h):
    """Where a changed file's new hash is written down: a DEVIATIONS.md section, or a later FROZEN file."""
    section = None
    for line in (RT / "DEVIATIONS.md").read_text().splitlines():
        m = re.match(r"## (\d+)\.", line)
        if m:
            section = m.group(1)
        if h in line:
            return f"DEVIATIONS.md section {section}"
    for f in sorted(RT.glob("FROZEN-ADDENDUM-*.sha256")):
        if h in f.read_text():
            return f.name
    return None


if "--move-the-stick" in sys.argv:
    # The pass rule as frozen says a ratio must be "at most 1/5". Make it kinder, on a copy, and hash it again.
    frozen = dict((name, h) for h, name in frozen_list())["PREREGISTRATION.md"]
    text = (RT / "PREREGISTRATION.md").read_text(encoding="utf-8")
    rule = "point estimate is at most 1/5"
    assert rule in text, "the pass rule's sentence was not found"
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "PREREGISTRATION.md"
        copy.write_text(text.replace(rule, "point estimate is at most 1/3"), encoding="utf-8")
        now = sha256(copy)
    print('pass rule changed on a copy: "at most 1/5" -> "at most 1/3"')
    print(f"frozen SHA-256: {frozen[:16]}…")
    print(f"copy's SHA-256: {now[:16]}…")
    print("MATCH" if now == frozen else "DOES NOT MATCH: the moved stick shows")
    sys.exit(0)

same, changed, unrecorded = [], [], []
for h, name in frozen_list():
    now = sha256(RT / name)
    if now == h:
        same.append(name)
    else:
        where = where_recorded(now)
        changed.append((name, where))
        if not where:
            unrecorded.append(name)

total = len(same) + len(changed)
print(f"{total} files frozen on 23 November 2026")
print(f"{len(same)} unchanged, among them:")
for name in ("PREREGISTRATION.md", "scenarios/grid.json", "scenarios/baseline/cells.json", "prompts/A-E2.md"):
    print(f"  {'OK' if name in same else 'CHANGED'}  {name}")
print(f"  in all: {sum(n.startswith('scenarios/baseline/') for n in same)} files in scenarios/baseline/ (72 cells and "
      f"cells.json), {sum(n.startswith('prompts/') for n in same)} in prompts/")
print(f"{len(changed)} changed after the freeze, each with its new hash recorded in:")
for name, where in changed:
    print(f"  {name:<28} {where or 'NOWHERE'}")
print(f"changed and not recorded: {len(unrecorded)}")
