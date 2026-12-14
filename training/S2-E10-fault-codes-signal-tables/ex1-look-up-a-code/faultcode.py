#!/usr/bin/env python3
"""Look up a HEART fault code by its name or its H-number, or list an area.

Usage:
  python3 faultcode.py sensors.drift        a code by name
  python3 faultcode.py H-04002              a code by its H-number
  python3 faultcode.py sensors              every code in one area
  python3 faultcode.py --areas              the 11 areas and how many codes each has
  python3 faultcode.py system.started       not a fault code? it says so, and whether it is an event type

It reads the standard's own list, specification_heartcortex/Version1/fault-codes/1.0/fault-codes.json, and the
event types table in Part 3, Section 5.8. Standard library only; nothing is sent anywhere.
"""
import json, os, re, sys

# The repository root is three folders up from this example (training/<episode>/<example>/), or set REPO.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
CODES = os.path.join(SPEC, "fault-codes", "1.0", "fault-codes.json")
PART3 = os.path.join(SPEC, "HEART-Part-3-Information-Model-1.0.md")


def event_types():
    """The standard event types: the first column of the table in Part 3, Section 5.8."""
    names, inside = set(), False
    for line in open(PART3, encoding="utf-8"):
        if line.startswith("### 5.8"):
            inside = True
        elif inside and line.startswith("### "):
            break
        elif inside and line.startswith("| `"):
            first = line.split("|")[1]
            names.update(re.findall(r"`([^`]+)`", first))
    return names


def show(c, areas):
    """One code: its name, H-number and how the H-number is built, then its meaning and what a HEART does."""
    area, place = c["h"][2:4], c["h"][4:]
    print(f"{c['code']}   {c['h']}   (H- a HEART code, {area} = area {c['area']}, {place} = place {int(place)} in its area)")
    print(f"  Outside messages, write:  HEART {c['code']}")
    print(f"  Title:    {c['title']}   (usual severity: {c['severity']})")
    print(f"  Meaning:  {c['meaning']}")
    print(f"  HEART:    {c['heartDoes']}")
    if c.get("related"):
        print(f"  Related:  {', '.join(c['related'])}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if not os.path.exists(CODES):
        sys.exit(f"{CODES} not found: run this from the repository's training folder, or set REPO")
    data = json.load(open(CODES, encoding="utf-8"))
    codes, areas = data["codes"], {a["area"]: a for a in data["areas"]}
    q = sys.argv[1].strip()
    if q == "--areas":
        for a in data["areas"]:
            n = sum(1 for c in codes if c["area"] == a["area"])
            print(f"{a['number']}  {a['area']:<13} {n:>2} codes   {a['covers']}")
        print(f"{len(codes)} standard codes in {len(areas)} areas")
        return
    if q.upper().startswith("HEART "):          # "HEART sensors.drift", as written outside messages
        q = q[6:].strip()
    hit = [c for c in codes if c["code"] == q or c["h"] == q.upper()]
    if hit:
        show(hit[0], areas)
        return
    if q in areas:
        a = areas[q]
        print(f"Area {a['number']}  {q}: {a['covers']}")
        for c in codes:
            if c["area"] == q:
                print(f"  {c['h']}  {c['code']:<34} {c['meaning']}")
        return
    if q in event_types():
        print(f"{q} is not a fault code. It is a standard event type (Part 3, Section 5.8):")
        print("  something that happened, with no H-number. Never use it as an alert's code or cause.code.")
    else:
        print(f"{q} is not a standard fault code. If none fits, use a profile code, then a product code")
        print("  under a domain the maker owns, such as com.example.filter-clogged (Part 3, Section 5.3).")
    sys.exit(1)


if __name__ == "__main__":
    main()
