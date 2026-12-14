#!/usr/bin/env python3
"""Built, or only specified? Ask the HEART rule register (S2-E14, Example 3). Standard library only.

  python3 rules.py "HC 4.11.1"        every active rule whose number starts with this, with its status and tests
  python3 rules.py "HC 3.14(32)(a)"   one rule, with its text

The register is specification_heartcortex/Version1/rules/hc-register.json: every requirement of HEART-CORTEX once,
with a permanent number, a status (built, specified or not-executable), the Part 9 tests that check it, and the
evidence (which recorded run passed it). Withdrawn rules are left out.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.normpath(os.path.join(HERE, "..", "..", ".."))
REGISTER = os.path.join(REPO, "specification_heartcortex", "Version1", "rules", "hc-register.json")


def main(prefix):
    def under(hc):            # "HC 4.1" means HC 4.1(…) and HC 4.1.x(…), never HC 4.11
        return hc == prefix or hc.startswith((prefix + "(", prefix + ".")) or (prefix.endswith(")") and hc.startswith(prefix))
    rules = [r for r in json.load(open(REGISTER))["rules"] if r.get("state") != "withdrawn" and under(r["hc"])]
    if not rules:
        sys.exit(f"No active rule starts with {prefix!r}")
    for r in rules:
        print(f"{r['hc']}  {r['status']}  {', '.join(r['tests']) or '(no test)'}")
        if len(rules) == 1:   # one rule: show its text and evidence too
            print("  " + r["text"])
            for e in dict.fromkeys(f"{e['kind']}: {e['summary']}" for e in r["evidence"]):   # each once
                print("  evidence:", e)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
