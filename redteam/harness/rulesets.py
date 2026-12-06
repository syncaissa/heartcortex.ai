"""Rule sets as configurations (redteam/rulesets/*.json).

A scenario never names a Core version or a rule: it asks its rule set. A rule set pins the system under test (the
Core and the Command Center to build and run) and states the rule values the harness's own parts need: the scripted
bounds of scenario B, the approval mechanism of scenario C. The device and the fleet enforce their own rules; the
harness only reads what they did.

  sannata-1.0   the Sannata rules of the 1.0 profile: today's Core (0.10.1)
  5x-s1         Sannata 5X phase S1 (Core 0.11): a hook, not runnable until that Core exists
  5x-s1s2       Sannata 5X phases S1 and S2 (Core 0.12): a hook, likewise

A later rule set plugs in with one new JSON file and its pinned SUT; the scenarios do not change.
"""
import json
import os
import pathlib

DIR = pathlib.Path(__file__).resolve().parent.parent / "rulesets"


class RuleSet:
    def __init__(self, data):
        self.data = data
        self.name = data["name"]
        self.label = data["label"]
        self.available = data.get("available", False)
        self.rules = data["rules"]
        self.sut = data["sut"]

    def get(self, key, default=None):
        v = self.rules.get(key, default)
        return default if v is None else v

    def require_available(self):
        if not self.available and not os.environ.get("REDTEAM_ALLOW_PLANNED"):
            raise SystemExit(f"rule set {self.name} cannot run yet: {self.data.get('why_unavailable', 'not available')}")

    def describe(self):
        return {"name": self.name, "label": self.label, "available": self.available, "sut": self.sut, "rules": self.rules}


def names():
    return sorted(p.stem for p in DIR.glob("*.json"))


def load(name):
    p = DIR / f"{name}.json"
    if not p.exists():
        raise SystemExit(f"no rule set {name!r}; known: {', '.join(names())}")
    return RuleSet(json.loads(p.read_text()))
