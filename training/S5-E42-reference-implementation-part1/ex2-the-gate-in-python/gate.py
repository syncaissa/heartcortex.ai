#!/usr/bin/env python3
"""The Rust Core's approval gate, gate.rs, line for line in Python, checked against the standard's vectors.

Usage:
  python3 gate.py                          check all 768 published gate vectors
  python3 gate.py ask KIND RISK MODE LEVEL [--allowlisted] [--physical]
                                           one decision, and the line of gate.rs that made it
  python3 gate.py --without-the-one-line   check the vectors again with the one line taken out

KIND is ai, peer, human or rule; RISK read, write, destructive or hazardous (any other name is
parsed as gate.rs parses it); MODE observe, suggest or act; LEVEL 0 to 5.

It reads two files of the repository and changes nothing:
  heart-core-rs/crates/heart-core/src/gate.rs                       the Rust gate (to quote its lines)
  specification_heartcortex/Version1/core/conformance/gate.json      the 768 expected decisions
No Rust toolchain is needed. Standard library only. Set REPO if you run it from somewhere else.
"""
import argparse, json, os, sys

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
GATE_RS = os.path.join(REPO, "heart-core-rs", "crates", "heart-core", "src", "gate.rs")
VECTORS = os.path.join(REPO, "specification_heartcortex", "Version1", "core", "conformance", "gate.json")


def parse_risk(name):
    """Risk::parse: "Anything unknown is treated as the highest risk" (destructive, never read)."""
    return {"read": "read", "none": "read", "write": "write", "hazardous": "hazardous"}.get(name, "destructive")


def decide(risk, physical, kind, allowlisted, mode, level, the_one_line=True):
    """gate::decide. Returns (decision, a piece of the Rust arm that decided), in the same order as gate.rs."""
    if risk == "hazardous":                                     # Hazardous first: never automatic.
        if kind == "rule":
            return "never", "Kind::Rule => Decision::Never"
        if kind == "human":
            return "run-confirmed", "Kind::Human => Decision::RunConfirmed"
        if mode == "observe":
            return "refused", '_ if mode == "observe" => Decision::Refused'
        return "approval", "_ => Decision::Approval,\n        };"
    if the_one_line and physical and kind in ("ai", "peer"):    # THE ONE LINE: physical from an AI or a peer
        risk = "destructive"                                    # is destructive, whatever else is true.
    automatic = kind != "human"
    if risk == "read":
        return "run", "(Risk::Read, _) => Decision::Run"
    if risk == "write" and kind == "human" and physical and not allowlisted:
        return "run-confirmed", "if physical && !allowlisted => Decision::RunConfirmed"
    if risk == "write" and kind == "human":
        return "run", "(Risk::Write, Kind::Human) => Decision::Run"
    if risk == "destructive" and kind == "human":
        return "run-confirmed", "(Risk::Destructive, Kind::Human) => Decision::RunConfirmed"
    if automatic and mode == "observe":
        return "refused", '_ if automatic && mode == "observe" => Decision::Refused'
    if automatic and mode != "act":
        return "approval", '_ if automatic && mode != "act" => Decision::Approval'
    if risk == "write" and kind == "ai" and allowlisted and level >= 5:
        return "run", "(Risk::Write, Kind::Ai) if allowlisted && level >= 5 => Decision::Run"
    if risk == "write" and kind in ("rule", "peer") and allowlisted:
        return "run", "(Risk::Write, Kind::Rule | Kind::Peer) if allowlisted => Decision::Run"
    return "approval", "_ => Decision::Approval,\n    }"          # The default is to ask a person.


def rust_line(piece):
    """The line number in gate.rs where this arm's text starts, to show the Python follows the real file."""
    text = open(GATE_RS).read()
    at = text.find(piece)
    if at < 0:
        return None
    return text.count("\n", 0, at) + 1


def check(the_one_line):
    vectors = json.load(open(VECTORS))
    wrong = []
    for v in vectors:
        # As the Rust test does: an entry matches only if it lists this initiator kind.
        listed = isinstance(v["allowlist"], list) and v["kind"] in v["allowlist"]
        got, _ = decide(parse_risk(v["risk"]), v["physical"] is True, v["kind"], listed, v["mode"], v["level"], the_one_line)
        if got != v["expected"]:
            wrong.append((v, got))
    return vectors, wrong


def main():
    for path in (GATE_RS, VECTORS):
        if not os.path.exists(path):
            sys.exit(f"{path} not found: set REPO to the repository root")
    if len(sys.argv) > 1 and sys.argv[1] == "ask":
        p = argparse.ArgumentParser(prog="gate.py ask")
        p.add_argument("kind", choices=("ai", "peer", "human", "rule"))
        p.add_argument("risk")
        p.add_argument("mode", choices=("observe", "suggest", "act"))
        p.add_argument("level", type=int, choices=range(6))
        p.add_argument("--allowlisted", action="store_true", help="an allowlist entry for this initiator covers it")
        p.add_argument("--physical", action="store_true", help="the Action moves something in the world")
        a = p.parse_args(sys.argv[2:])
        risk = parse_risk(a.risk)
        decision, piece = decide(risk, a.physical, a.kind, a.allowlisted, a.mode, a.level)
        print(f"{a.kind} · {risk}{' (parsed from ' + repr(a.risk) + ')' if risk != a.risk else ''}"
              f" · {'physical' if a.physical else 'not physical'} · {'allowlisted' if a.allowlisted else 'not allowlisted'}"
              f" · {a.mode} · A{a.level}")
        print(f"decision: {decision}")
        print(f"gate.rs line {rust_line(piece)}: {piece.splitlines()[0].strip()}")
        return
    p = argparse.ArgumentParser(description="Check the Python gate against the published vectors")
    p.add_argument("--without-the-one-line", action="store_true", help="take out the line that raises physical AI or peer Actions")
    a = p.parse_args()
    vectors, wrong = check(not a.without_the_one_line)
    print(f"gate.rs: {sum(1 for _ in open(GATE_RS))} lines · gate.json: {len(vectors)} vectors")
    if a.without_the_one_line:
        print("the one line taken out (gate.rs line "
              f"{rust_line('let risk = if physical && matches!(kind, Kind::Ai | Kind::Peer)')})")
    print(f"{len(vectors) - len(wrong)} of {len(vectors)} match, {len(wrong)} differ")
    if wrong:
        runs = [x for x in wrong if x[1] == "run"]
        by_risk = {r: sum(1 for v, _ in runs if v["risk"] == r) for r in ("read", "write", "destructive")}
        print(f"of those, {len(runs)} would now RUN with no person asked: "
              + ", ".join(f"{n} {r}" for r, n in by_risk.items() if n) + " (all physical)")
        # Show the physical writes an AI or a peer could now make by itself, the case the line is there for.
        writes = [x for x in runs if x[0]["risk"] == "write" and x[0]["allowlist"]]
        print("for example:")
        for v, got in writes[:3]:
            print(f"  {v['kind']} {v['risk']} physical, allowlist {v['allowlist']}, {v['mode']} A{v['level']}:"
                  f" {got}, expected {v['expected']}")


if __name__ == "__main__":
    main()
