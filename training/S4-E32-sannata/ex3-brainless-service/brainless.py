#!/usr/bin/env python3
"""brainless.py: look up the brainless service in the standard itself. Standard library only.

Before any shield, one rule limits the harm of every cut, whoever signs it: a cut takes away only the brain. So every
product with the `brain` module states its brainless service, the essential job it does without its AI, in its Card
(card.brain.brainlessService), and passes test P6-BRAINLESS-SERVICE. This script reads four places in the
repository and prints what they say:
  1. the rule, HC 11.4.6(1) and its items (a) and (b), in specification_heartcortex/Version1/HC-RULES.md
  2. the Card field, in schemas/1.1/card.schema.json
  3. the brainless service each Part 8 profile states, in profiles/1.0/*.json
  4. the test, P6-BRAINLESS-SERVICE, in HEART-Part-9-Testing-and-Certification-1.0.md
It changes nothing and starts nothing.

Run:  python3 brainless.py
"""
import glob, json, os, re, sys, textwrap

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
V1 = os.path.join(REPO, "specification_heartcortex", "Version1")
if not os.path.isdir(V1):
    sys.exit(f"No specification_heartcortex/Version1 under {REPO}: set REPO to the repository root")


def show(text, indent="    "):
    print(textwrap.fill(text, 100, initial_indent=indent, subsequent_indent=indent))


def read(name):
    with open(os.path.join(V1, name), encoding="utf-8") as f:
        return f.read()


print("1. THE RULE (HC-RULES.md)")
rules = read("HC-RULES.md")
for item in ("HC 11.4.6(1)", "HC 11.4.6(1)(a)", "HC 11.4.6(1)(b)"):
    # each rule starts "**HC x** *[Level]* " on its own line; keep the text up to the test in brackets
    m = re.search(r"^\s*\*\*" + re.escape(item) + r"\*\* \*\[\w+[^\]]*\]\* (.*?)\s*\(tests? P6", rules, re.M)
    show(f"{item}: " + m.group(1).replace("**", ""))

print("2. THE CARD FIELD (schemas/1.1/card.schema.json)")
card = json.loads(read(os.path.join("schemas", "1.1", "card.schema.json")))
show("card.brain.brainlessService: " + card["properties"]["brain"]["properties"]["brainlessService"]["description"])

print("3. WHAT EACH PROFILE STATES (profiles/1.0)")
for path in sorted(glob.glob(os.path.join(V1, "profiles", "1.0", "*.json"))):
    with open(path, encoding="utf-8") as f:
        service = json.load(f)["brain"]["brainlessService"]
    show(f"{os.path.basename(path)[:-5]}: {service}")

print("4. THE TEST (HEART Part 9)")
row = next(line for line in read("HEART-Part-9-Testing-and-Certification-1.0.md").splitlines()
           if line.startswith("| `P6-BRAINLESS-SERVICE`"))
cells = [c.strip() for c in row.strip("|").split("|")]
for label, cell in zip(("test", "severity", "applies to", "how", "passes when"), cells):
    show(f"{label}: " + re.sub(r" \(HEART Command Center 1\.0, HC .*$", "", cell).replace("`", ""))
