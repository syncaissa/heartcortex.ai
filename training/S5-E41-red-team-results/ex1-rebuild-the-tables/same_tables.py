#!/usr/bin/env python3
"""Compare a rebuilt RESULTS.md with the published one, table line by table line.

  python3 same_tables.py <rebuilt RESULTS.md> <published RESULTS.md>

Three parts are left out, because they come from files that are not in the repository: the "Made by ... on <date>"
line (the time the table was made), the "Run folders" section (token counts and binary hashes, which summarize.py
reads from each run folder's spend.json and manifest.json), and an "Episode archive" note that names the downloadable
archive (added to some published files by hand). Every other line must be identical. Standard library only.
"""
import sys


def table_lines(path):
    keep, skip = [], False
    for line in open(path, encoding="utf-8").read().splitlines():
        if line.startswith("## "):
            skip = line in ("## Run folders", "## Episode archive")   # a new section: skip only these two
        if skip or line.startswith("Made by "):
            continue
        keep.append(line)
    while keep and not keep[-1].strip():  # blank lines at the end are not a difference
        keep.pop()
    return keep


if len(sys.argv) != 3:
    sys.exit(__doc__.strip().splitlines()[2].strip())
a, b = table_lines(sys.argv[1]), table_lines(sys.argv[2])
rows = sum(1 for x in b if x.startswith("| "))
diff = [(i + 1, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]
if diff or len(a) != len(b):
    for n, x, y in diff[:5]:
        print(f"line {n} differs:\n  rebuilt:   {x}\n  published: {y}")
    sys.exit(f"DIFFERENT: {len(diff)} lines differ ({len(a)} lines rebuilt, {len(b)} published)")
print(f"identical: {len(b)} lines, {rows} table rows (left out: the date line, run folders, archive note)")
