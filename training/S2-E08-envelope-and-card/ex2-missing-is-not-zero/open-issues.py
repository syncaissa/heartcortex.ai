#!/usr/bin/env python3
"""How many open issues does this system have? Two readers answer, side by side.

Usage:
  curl -s <pulse url> | python3 open-issues.py
  python3 open-issues.py pulse.json [more.json ...]

The naive reader does what many API clients do: a missing field gets a default, here 0.
The HEART reader follows rule two of the five rules for change: a missing box never means zero,
false or empty. It means "not available to you". Standard library only.
"""
import json, sys


def naive(pulse):
    # The common habit, and the dangerous one: absent becomes 0.
    return pulse["data"].get("tending", {}).get("openIssues", 0)


def heart(pulse):
    tending = pulse["data"].get("tending")
    if tending is not None and "openIssues" in tending:
        return tending["openIssues"]
    # Absent: say so, and say whether the envelope admits that the Valve removed something.
    why = "heartredacted: true, the Valve removed fields" if pulse.get("heartredacted") else "not in this view"
    return f"not available to you ({why})"


def main():
    sources = sys.argv[1:] or ["-"]
    for name in sources:
        text = sys.stdin.read() if name == "-" else open(name).read()
        pulse = json.loads(text)
        label = "stdin" if name == "-" else name.rsplit("/", 1)[-1]
        print(f"{label}  (heartprivacy: {pulse.get('heartprivacy')})")
        print("  naive reader:", naive(pulse))
        print("  HEART reader:", heart(pulse))


if __name__ == "__main__":
    main()
