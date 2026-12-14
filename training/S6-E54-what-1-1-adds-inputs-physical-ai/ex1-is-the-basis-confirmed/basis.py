#!/usr/bin/env python3
"""Is the basis confirmed? The confirmed-basis rule of HEART AI Inputs 1.1, on input declarations.

An automatic Action (from an AI, a peer or a rule) that depends on readings has a basis: the inputs it rests on.
This script first checks the product's input declarations (HC 17.2.1), then says whether a basis is confirmed
(Section 1.3), and what the gate does when it is not (HC 17.4.3(6)). It is a teaching aid: the reference HEART Core
does not implement these rules yet. Standard library only; it reads the 1.1 schemas from the repository.

Usage:
  python3 basis.py PRODUCT INPUT [INPUT ...] [--doubt ID,ID] [--fail ID,ID] [--min N] [--not-physical]
  python3 basis.py PRODUCT            (only check the declarations)
PRODUCT is a key of inputs.json: robot (the delivery robot), greenhouse or bad-robot.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The repository root is three folders up from this example (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SCHEMAS = os.path.join(REPO, "specification_heartcortex", "Version1", "schemas", "1.1")

# HC 17.2.1(4): every input on one of these channels can be changed by an outsider, so it must be declared exposed.
EXPOSED_CHANNELS = {"camera", "microphone", "radio", "gnss", "lidar", "radar", "ultrasonic"}


def load_schema_rules():
    """Read, from the 1.1 schemas, the fields every input must declare and the allowed kinds."""
    try:
        card = json.load(open(os.path.join(SCHEMAS, "card.schema.json")))
        common = json.load(open(os.path.join(SCHEMAS, "common.schema.json")))
    except OSError as e:
        sys.exit(f"Cannot read the 1.1 schemas ({e}). Set REPO to the repository root.")
    required = card["properties"]["inputs"]["items"]["required"]
    kinds = common["$defs"]["inputKind"]["enum"]
    return required, kinds


def check_declarations(inputs, required, kinds):
    """Return a list of (rule, problem) for every declaration that breaks HC 17.2.1."""
    problems = []
    by_id = {i.get("id"): i for i in inputs}
    for i in inputs:
        name = i.get("id", "?")
        missing = [f for f in required if f not in i]
        if missing:
            problems.append(("HC 17.2.1(1)", f"{name}: missing {', '.join(missing)}"))
            continue
        if i["kind"] not in kinds:
            problems.append(("HC 17.2.1(1)", f"{name}: kind {i['kind']!r} is not one of {', '.join(kinds)}"))
        if i["kind"] in ("learned", "recognised"):
            src = by_id.get(i.get("from"))
            if src is None:
                problems.append(("HC 17.2.1(2)(a)", f"{name}: a {i['kind']} input must name its source input in from"))
            elif src["group"] != i["group"]:
                problems.append(("HC 17.2.1(2)(a)", f"{name}: must share the group of {src['id']}"))
        if i["channel"] in EXPOSED_CHANNELS and i["exposed"] is not True:
            problems.append(("HC 17.2.1(4)", f"{name}: a {i['channel']} input must be declared exposed: true"))
        if i["authenticated"] is True and not i.get("authentication"):
            problems.append(("HC 17.2.1(4)(a)", f"{name}: authenticated: true needs the method in authentication"))
    return problems


def is_strong(i):
    """Section 1.3: measured or message, and not exposed or authenticated. Learned or recognised is never strong."""
    return i["kind"] in ("measured", "message") and (not i["exposed"] or i["authenticated"])


def confirmed(basis, states, min_independent, physical):
    """Section 1.3, confirmed basis. Returns (yes/no, a list of lines that explain why)."""
    ok = [i for i in basis if states[i["id"]] == "ok"]
    groups = sorted({i["group"] for i in ok})
    why = [f"groups with an ok input: {', '.join(groups) or 'none'} ({len(groups)}; at least {min_independent} needed)"]
    yes = len(groups) >= min_independent
    if physical:
        strong = [i["id"] for i in ok if is_strong(i)]
        measured_groups = sorted({i["group"] for i in ok if i["kind"] == "measured"})
        two_with_measured = len(groups) >= 2 and len(measured_groups) >= 1
        why.append(f"physical: a strong ok input: {', '.join(strong) or 'none'}; "
                   f"two groups, one measured: {'yes' if two_with_measured else 'no'}")
        yes = yes and (bool(strong) or two_with_measured)
    return yes, why


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("product")
    ap.add_argument("basis", nargs="*", help="the input ids the automatic Action rests on")
    ap.add_argument("--doubt", default="", help="comma-separated input ids that are doubtful")
    ap.add_argument("--fail", default="", help="comma-separated input ids that are failed")
    ap.add_argument("--min", type=int, default=1, help="inputBasis.minIndependent (default 1)")
    ap.add_argument("--not-physical", action="store_true", help="the capability is not physical")
    a = ap.parse_args()

    products = json.load(open(os.path.join(HERE, "inputs.json")))
    if a.product not in products or a.product.startswith("_"):
        sys.exit(f"Unknown product {a.product!r}: use one of "
                 + ", ".join(k for k in products if not k.startswith("_")))
    inputs = products[a.product]
    required, kinds = load_schema_rules()

    # 1. The declarations themselves. A Card that breaks HC 17.2.1(4) or (4)(a) is refused (HC 17.2.1(4)(b)).
    problems = check_declarations(inputs, required, kinds)
    if problems:
        print(f"{a.product}: the declarations break HC 17.2.1:")
        for rule, text in problems:
            print(f"  {rule:<16} {text}")
        if any(rule.startswith("HC 17.2.1(4)") for rule, _ in problems):
            print("=> the Card is refused with 400 invalid-request (HC 17.2.1(4)(b))")
        sys.exit(1)
    print(f"{a.product}: {len(inputs)} declared input(s) pass HC 17.2.1")
    if not a.basis:
        return

    # 2. The basis, with each input's state.
    by_id = {i["id"]: i for i in inputs}
    unknown = [b for b in a.basis if b not in by_id]
    if unknown:  # HC 17.2.1(4)(b): an inputBasis that names an undeclared input is refused too
        sys.exit(f"400 invalid-request: the basis names undeclared input(s): {', '.join(unknown)}")
    states = {i: "ok" for i in by_id}
    for i in filter(None, a.doubt.split(",")):
        states[i] = "doubtful"
    for i in filter(None, a.fail.split(",")):
        states[i] = "failed"
    for i in inputs:  # HC 17.4.1(7): a learned or recognised input is no better than its source
        order = ["ok", "doubtful", "failed"]
        if i.get("from") and order.index(states[i["from"]]) > order.index(states[i["id"]]):
            states[i["id"]] = states[i["from"]]
    basis = [by_id[b] for b in a.basis]
    physical = not a.not_physical
    print(f"basis of an automatic Action, {'physical' if physical else 'not physical'} capability:")
    for i in basis:
        print(f"  {i['id']:<20} {i['kind']:<10} group {i['group']:<17} "
              f"{'exposed' if i['exposed'] else 'not exposed':<11} "
              f"{'authenticated' if i['authenticated'] else 'unauthenticated':<15} "
              f"{states[i['id']]:<8} {'strong' if is_strong(i) else 'weak'}")
    yes, why = confirmed(basis, states, a.min, physical)
    for line in why:
        print("  " + line)
    if yes:
        print("=> confirmed: the 1.0 gate decides, as before")
        print("   (an allowlist entry or an adopted Playbook may apply)")
    else:
        print("=> NOT confirmed: it waits for a person")
        print("   not treated as allowlisted; the destructive row applies:")
        print("   approval with proof of presence (HC 17.4.3(6));")
        print("   tending.input.unconfirmed is recorded (HC 17.4.3(6)(a))")


if __name__ == "__main__":
    main()
