#!/usr/bin/env python3
"""Summarise a list of HEART properties, and see what a "null it out" filter would have leaked.

Usage:
  python3 props.py FILE              how many properties, at which levels, and distance_from_home_m
  python3 props.py --nulled FILE     the wrong Valve: keep every name, set hidden values to null.
                                     What would a public caller learn from the names alone?

FILE is the JSON a HEART answers to GET /heart/v1/properties ({"items": [...]}), or - for standard input.
Standard library only; nothing is sent anywhere.
"""
import json, sys

LOOK_FOR = "distance_from_home_m"


def load(arg):
    text = sys.stdin.read() if arg == "-" else open(arg, encoding="utf-8").read()
    return [item["data"] for item in json.loads(text)["items"]]


def short(name):
    """org.heartaispec.demo.dog-collar.battery_pct -> battery_pct"""
    return name.rsplit(".", 1)[-1]


def summary(props):
    levels = {}
    for p in props:
        levels[p["privacy"]] = levels.get(p["privacy"], 0) + 1
    print(f"{len(props)} properties: " + ", ".join(f"{n} {lvl}" for lvl, n in levels.items()))
    found = next((p for p in props if short(p["name"]) == LOOK_FOR), None)
    if found:
        print(f"{LOOK_FOR}: {found['value']} {found.get('unit', '')} ({found['privacy']})")
    else:
        # A missing field never means zero, false or empty: it means "not available to you".
        print(f"{LOOK_FOR}: not in this view (not available to you)")


def nulled(props):
    """What the wrong design would send a public caller: every name, with the hidden values set to null."""
    hidden = [short(p["name"]) for p in props if p["privacy"] != "public"]
    print(f"a null-blanking filter would still send {len(hidden)} hidden names, with value null:")
    for i in range(0, len(hidden), 4):
        print("  " + ", ".join(hidden[i:i + 4]))
    if any("position" in h or "distance" in h for h in hidden):
        print("so anyone learns that this device tracks where it is, and how far from home.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--nulled" and len(args) == 2:
        nulled(load(args[1]))
    elif len(args) == 1:
        summary(load(args[0]))
    else:
        sys.exit(__doc__)
