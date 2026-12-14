#!/usr/bin/env python3
"""scopes.py: which cut scopes reach YOUR program? Standard library only.

A device obeys a cut only when its own facts fall inside the cut's scope, and those facts come from its
configuration alone (API Standard 7.4 rule 9.2): its ID, owner, fleets (its labels), profiles, maker, models
and uses. A fact the configuration does not state matches nothing.

This script loads the heart.py in the folder you give it (your my-heart, from S1-E05 Example 1), asks it for
its own facts (brain_facts()) and runs its own scope_matches() on each scope. It starts nothing and changes
nothing: it only imports your file and asks two of its functions.

Run:  python3 scopes.py ~/my-heart                 (the default scopes below)
      python3 scopes.py ~/my-heart fleet:row-2 all (scopes of your own)
The same environment variables your HEART reads (HEART_BRAIN_MODELS, HEART_BRAIN_OWNER, ...) count here too.
"""
import os, sys

folder = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/my-heart")
if not os.path.isfile(os.path.join(folder, "heart.py")):
    sys.exit(f"No heart.py in {folder}: run S1-E05 Example 1's start.sh first")
sys.dont_write_bytecode = True        # leave no __pycache__ in your folder
sys.path.insert(0, folder)
import heart  # noqa: E402  (your own program: importing it runs nothing, main() runs only as a script)

facts = heart.brain_facts()           # from the configuration only: the CHANGE lines and HEART_BRAIN_* variables
print(f"Facts of {facts['system']}, from its configuration:")
for name in ("system", "owner", "fleets", "profiles", "maker", "models", "uses"):
    v = facts[name]
    if name == "models":
        v = [m["id"] + ("@" + m["version"] if m.get("version") else " (every version)") for m in v]
    if v in (None, []):
        v = "(not stated: matches nothing)"
    elif isinstance(v, list):
        v = ", ".join(v)
    print(f"  {name:<9} {v}")

# One scope of each kind of the one grammar, as the episode lists them.
scopes = sys.argv[2:] or [f"device:{facts['system']}", "owner:acme-farms", "fleet:row-2", "profile:greenhouse",
                          "maker:example-maker", "model:example/robot-small", "model:example/robot-small@3.1",
                          "model:example/robot-small@3.0", "use:explain", "use:plan", "all"]
print()
print(f"  {'a cut with scope':<34} reaches this program?")
for s in scopes:
    print(f"  {s:<34} {'yes' if heart.scope_matches(s, facts) else 'no'}")
