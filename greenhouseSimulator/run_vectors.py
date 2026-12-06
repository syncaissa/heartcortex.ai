#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Runs the shared kill-switch test vectors (specification_heartcortex/Version1/tools/killswitch/vectors.json, format
heart-killswitch-vectors/2) against the greenhouse's own brain switch, in this process.

For each vector it builds the greenhouse's configuration (its Card) from the vector's `config` and `pins`, as the
vectors' README maps them, and lets the greenhouse derive its own facts; it never hands the judge facts. It builds the
greenhouse's saved state from `state`, moves the greenhouse's monotonic clock by `monoStepMs`, sets its wall clock to
`now` (0: not synchronised), or decides it from `clock` {wall, set, build} with the greenhouse's own rule
(clock_synchronised: a time source set it since boot, and it reads at or after the build time), builds its store with
the vector's `capacity` {cuts, ids, memoryFullId} when there is one (rule 9.4: memory-full), feeds the input to the greenhouse's own entry points (Brain.signal, Brain.own_cut, Brain.lift,
Brain.accept_lease, Brain.consult, Brain.rotate, and the strict parsers), and compares `expect` (ok, status, result, forgery) and
`stateAfter`.

The greenhouse judges by the Core 0.11 rules (the vectors' `protocol: 2`), so it runs those vectors
too, and the bucket known answers. A vector that needs what this greenhouse does not hold is not applicable, and is
counted and printed with its reason, never skipped in silence: a root and what comes with it (certificates, wide cuts
and their limits, the time floor, revocations), a Warden (and its scratch key), a former Command Center (it never
moves), and Merkle logs and witnessed heads. Every applicable vector must pass.

Usage, from the project's top folder:  python3 greenhouseSimulator/run_vectors.py [-v]
"""
import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import greenhouseSimulator as gs  # noqa: E402

VECTORS = HERE.parent / "specification_heartcortex" / "Version1" / "tools" / "killswitch" / "vectors.json"


# Signed types of API Standard 7.4 rule 17 that this greenhouse never verifies: it has no root, logs, certificates
# or Warden, and checks the monitor site's approval decisions in their own form (decision_ok).
OTHER_TYPES = ("restore", "decision", "head", "certificate", "warden-status", "renewal-audit")


class Args:
    remote_site_physical, speed = False, 1.0


def run_id(base, k):
    return "%08x-0000-4000-8000-%012x" % (base + k, k)


def expand(lst):
    out = []
    for x in lst or []:
        if isinstance(x, dict):
            r = x["$run"]
            out.extend(run_id(r["base"], k) for k in range(r["from"], r["from"] + r["count"]))
        else:
            out.append(x)
    return out


def expand_state(st):
    if not st:
        return st
    st = dict(st)
    for f in ("usedLifts", "usedRestores", "lapsed"):
        if f in st:
            st[f] = expand(st[f])
    if "applied" in st:
        st["applied"] = {k: expand(v) for k, v in st["applied"].items()}
    return st


def card_from(v):
    """The greenhouse's configuration (Card shape) from the vector's config and pins (README, `config`)."""
    cfg, pins = v.get("config") or {}, v.get("pins") or {}
    system = {"id": cfg.get("system", "")}
    if "maker" in cfg:
        system["maker"] = cfg["maker"]
    card = {"system": system}
    if "fleets" in cfg:
        card["labels"] = {f"fleet{i}": f for i, f in enumerate(cfg["fleets"])}
    if "profiles" in cfg:
        card["profiles"] = list(cfg["profiles"])
    brain = {"restoreNeedsOwner": bool(pins.get("restoreNeedsOwner")), "maxLeaseSec": pins.get("maxLeaseSec", 300),
             "cutAuthorities": [dict(a) for a in pins.get("cutAuthorities", [])]}
    for k in ("owner", "models", "uses"):
        if k in cfg:
            brain[k] = json.loads(json.dumps(cfg[k]))
    card["brain"] = brain
    return card



# The rules this judge follows: 2, the Core 0.11 rules (protocol 2). A vector with a higher `protocol` would be
# counted as not applicable, with its reason.
JUDGE_PROTOCOL = 2
P2_MEMBERS = ("capRing", "unloggedSlot", "held", "refundAgeMs", "policySeen", "keyJobs")
# The protocol 3 members (Core 0.12). A protocol 2 vector may carry them, empty: this judge never uses them and
# writes them back unchanged. A vector that carries them with something in them is not applicable.
P3_MEMBERS = ("drills", "scratchEpoch", "policyProven", "policyProofSeen", "drillRefunds")
P3_EMPTY = {"drills": [], "scratchEpoch": 0, "policyProven": None, "policyProofSeen": False, "drillRefunds": []}

def not_applicable(v):
    """Why this greenhouse cannot run the vector, or None."""
    kind, pins, st, inp = v["kind"], v.get("pins") or {}, v.get("state") or {}, v.get("input") or {}
    if v.get("protocol", 1) > JUDGE_PROTOCOL:
        return "judged by the Core 0.11 rules (protocol 2; this greenhouse's judge follows protocol %d)" % JUDGE_PROTOCOL
    if kind == "scratch":
        return "a Warden's scratch key (rule 24; this greenhouse has no Warden)"
    if any(k in st and st[k] != P3_EMPTY[k] for k in P3_MEMBERS):
        return "the protocol 3 members in use (drills, the scratch epoch, a proven policy)"
    if kind == "bucket":
        return None
    if kind in ("merkle", "head"):
        return "Merkle logs and witnessed heads (a root's log)"
    if kind == "cut" and isinstance(inp, dict) and isinstance(inp.get("own"), dict) and inp["own"].get("why") in ("ai-off", "tamper"):
        return "a Warden's own cut (ai-off, tamper)"
    if kind == "typed" and inp.get("type") in OTHER_TYPES:
        return "a signature type the greenhouse never checks (restore, decision, head, certificate, Warden status, ...)"
    if kind in ("b64", "time", "jcs", "typed"):
        return None
    if pins.get("root"):
        return "a root (certificates, logs, wide cuts)"
    if pins.get("warden") or pins.get("class", "KS-0") != "KS-0":
        return "a Warden"
    if pins.get("formerCommandCenters"):
        return "a former Command Center (the greenhouse does not move to another Command Center)"
    # Without a root the greenhouse holds provisional cuts that are not wide and their limit records (rule 10.5)
    if any(c.get("wide") or c.get("limitProvisional") or c.get("confirmers") or c.get("logIndex") is not None
           for c in st.get("cuts", [])) or st.get("lapsed") \
            or any(x.get("logged") or x.get("lasting") for x in st.get("wideHistory") or []) \
            or st.get("usedRestores") or st.get("revoked") or st.get("timeFloor") or st.get("unloggedSlot") \
            or st.get("keyJobs"):
        return "a root's state (wide cuts and their limits, restores, revocations, the time floor, certificates)"
    if kind == "lease" and ("revocations" in inp or "witnessCertificates" in inp):
        return "certificate revocations and witness certificates (a root's log)"
    return None


def kind_of(v):
    return v["kind"]


def build(v, clock):
    """A greenhouse Heart with its brain switch, configured and with its saved state, as the vector says."""
    gs.log = lambda msg: None
    import random
    rng = random.Random(1)
    heart = gs.Heart(gs.Greenhouse(rng, set()), gs.Controller(rng, set()), gs.Probes(rng), Args())
    pins = v.get("pins") or {}
    b = gs.Brain(heart, "https://cc.example", card_from(v), physical=bool(pins.get("physical")))
    heart.brain_mod = b
    b.mono_ms = lambda: clock[0]
    c = v.get("clock")
    if c is not None:
        if not (isinstance(c, dict) and type(c.get("wall")) is int and type(c.get("build")) is int and type(c.get("set")) is bool):
            raise gs.Refused(400, "clock: malformed")
        b.wall_ms = lambda: c["wall"] if gs.clock_synchronised(c["wall"], c["set"], c["build"]) else 0
    else:
        b.wall_ms = lambda: v.get("now", 0)
    cap = v.get("capacity")
    if cap is not None:
        b.cut_places, b.ids_kept = cap["cuts"], cap["ids"]
        b.new_id = lambda: cap["memoryFullId"]
    b.pin(pins.get("commandCenter"))
    st = expand_state(v.get("state")) or {}
    b.apply_saved(st)
    CARRIED[0] = [k for k in P2_MEMBERS + P3_MEMBERS if k in st]
    if "forged" in st:
        b.forged = dict(st["forged"])
    if kind_of(v) == "rotation":      # the pinned Command Center's url, and the last rotation statement it accepted
        b.url = v["input"]["pinnedUrl"]
        b.last_rotation = gs.parse_time_ns(v["input"]["lastAt"]) if v["input"].get("lastAt") else 0
    now = clock[0]
    b.nonces = {n["nonce"]: now - n.get("ageMs", 0) for n in st.get("nonces", [])}
    b.used_nonces = list(st.get("usedNonces", []))
    L = st.get("lease")
    if L:
        b.lease = {"id": L["id"], "models": [{"id": m["id"], "version": m["version"]} for m in L["models"]],
                   "uses": list(L["uses"]), "durationMs": L["durationMs"], "received": now - L.get("elapsedMs", 0),
                   "nonce": "", "cutEpoch": st.get("cutEpoch", 0), "countersign": None}
        b.leased = b.usable() is not None
    return b


FORGED = [False]       # the vector's state carries the forgery counts per source
CARRIED = [[]]         # the protocol 2 members the vector's state carries: written in the state after only then


def canonical(b):
    """The greenhouse's state in the vectors' canonical form (README, "stateAfter")."""
    def entry(c):
        return {"id": c["id"], "signerKey": c["signerKey"], "role": c["role"], "scope": c["scope"], "kind": c["kind"],
                "model": c.get("model"), "use": c.get("use"), "category": c["category"], "wide": False,
                "broad": bool(c["broad"]), "provisional": c.get("provisional", False),
                "provisionalLeftMs": b.left(c) if c.get("provisional") else 0, "limitProvisional": False,
                "logIndex": None, "epoch": c["epoch"], "confirmers": [], "elapsedMs": b.elapsed(c), "at": c.get("at"),
                "why": c.get("why"), **({"mark": c["mark"]} if c.get("mark") else {})}
    p2 = {"capRing": sorted(({"key": x["key"], "id": x["id"], "ageMs": b.elapsed(x)} for x in b.cap_ring), key=lambda r: (r["key"], r["id"])),
          "unloggedSlot": None,
          "held": sorted(({"lift": h["lift"], "cut": h["cut"], "key": h["key"], "epoch": h["epoch"], "ageMs": b.elapsed(h)} for h in b.held),
                         key=lambda h: h["lift"]),
          "refundAgeMs": b.elapsed(b.refund) if b.refund else None, "policySeen": b.policy_seen, "keyJobs": {},
          **P3_EMPTY}
    now = b.mono_ms()
    L = b.lease
    lease = None if not L else {
        "id": L["id"], "models": sorted(L["models"], key=lambda m: (m["id"], m["version"])), "uses": sorted(L["uses"]),
        "durationMs": L["durationMs"], "elapsedMs": now - L["received"]}
    return {"cutEpoch": b.epoch, "cuts": sorted((entry(c) for c in b.cuts), key=lambda e: e["id"]),
            "applied": {k: list(v) for k, v in sorted(b.applied.items()) if v},
            "newestAt": dict(sorted(b.newest_at.items())), "lapsed": [],
            "wideHistory": sorted(({"key": x["key"], "id": x["id"], "ageMs": b.elapsed(x), "logged": False, "lasting": False}
                                   for x in b.day_limits), key=lambda x: (x["key"], x["id"])),
            "usedLifts": list(b.used_lifts), "usedRestores": [],
            "nonces": sorted(({"nonce": n, "ageMs": now - t} for n, t in b.nonces.items() if now - t <= gs.NONCE_MS),
                             key=lambda n: n["nonce"]),
            "usedNonces": sorted(set(b.used_nonces)), "revoked": [], "lease": lease, "timeFloor": 0,
            **({"idAgeMs": b.id_ages()} if b.ids_kept else {}), **({"forged": dict(b.forged)} if FORGED[0] else {}),
            **{k: p2[k] for k in CARRIED[0]}}


def run(v):
    """Runs one vector on the greenhouse: {ok, status?, result?, forgery?, state?}."""
    kind, inp = v["kind"], v.get("input")
    try:
        if kind == "b64":
            raw = gs.b64_strict(inp["text"], inp.get("len"))
            return {"ok": raw is not None, **({"result": raw.hex()} if raw is not None else {})}
        if kind == "time":
            ns = gs.parse_time_ns(inp["text"])
            return {"ok": True, "result": [ns // 1_000_000_000, ns % 1_000_000_000]}
        if kind == "jcs":
            floats = inp.get("floats", False)
            return {"ok": True, "result": gs.jcs(gs.parse_json(inp["text"], allow_float=floats), allow_float=floats)}
        if kind == "bucket":
            gs._obj(inp, "bucket", ("key", "id", "system"))
            if gs.b64_strict(inp["key"], 32) is None or not isinstance(inp["id"], str) or not isinstance(inp["system"], str):
                return {"ok": False}
            return {"ok": True, "result": gs.bucket(gs.b64_strict(inp["key"], 32), inp["id"], inp["system"])}
        if kind == "typed":
            if "signature" in inp:
                return {"ok": gs.signed_by(inp["key"], inp["type"], inp["object"], inp["signature"])}
            return {"ok": True, "result": gs.typed(inp["type"], inp["object"]).hex()}
    except (ValueError, gs.Refused):
        return {"ok": False}
    clock = [10 ** 12]
    FORGED[0] = "forged" in (v.get("state") or {})
    try:
        b = build(v, clock)
    except gs.Refused as r:
        return {"ok": False, "why": r.why, **({"forgery": False} if not (kind == "lease" and "consult" in inp) else {})}
    clock[0] += v.get("monoStepMs", 0)
    b.lapse()                         # what the clock did meanwhile: cuts lapsed, limit records ended (rule 10.5)
    before = canonical(b)
    try:
        if kind == "cut":
            res = b.own_cut(inp["own"]) if isinstance(inp, dict) and "own" in inp else b.signal(inp)
        elif kind == "lift":
            gs._obj(inp, "input", ("wrapper",), ("ownerPresent",))
            res = b.lift(inp["wrapper"], approved=inp.get("ownerPresent", False) is True)
            if res == "pending":
                raise gs.Refused(202, "waits for the owner")
        elif kind == "rotation":     # PUT /heart/v1/brain/command-center with rotations, as the route and the button do
            gs._obj(inp, "input", ("pinnedUrl", "lastAt", "ownerPresent", "body"))
            b.rotate(inp["body"], approved=inp["ownerPresent"] is True)
            ats = [st["rotation"]["at"] for st in inp["body"]["rotations"]]
            return {"ok": True, "status": 200, "result": {
                "keys": dict(b.keys), "overlapSec": {j: (until - b.mono_ms()) // 1000 for j, _k, until in b.rotated},
                "lastAt": next(a for a in ats if gs.parse_time_ns(a) == b.last_rotation)}}
        elif "consult" in inp:
            res = b.consult(inp["consult"])
        else:
            res = b.accept_lease(inp)
        held = isinstance(res, dict) and "coolingSec" in res      # complete, held for its hour (rule 13.1)
        return {"ok": True, "status": 202 if held else 200, "result": res, "state": canonical(b)}
    except gs.Refused as r:
        # A refusal changes nothing, except memory-full (keep) and the forgery count (rule 20)
        after = canonical(b) if r.keep else dict(before, **({"forged": dict(b.forged)} if FORGED[0] else {}))
        out = {"ok": False, "status": r.status, "why": r.why, "state": after, **({"result": r.body} if r.body else {})}
        if not (kind == "lease" and "consult" in inp):
            out["forgery"] = r.forgery
        if kind == "lease" and "consult" not in inp:
            del out["status"]
        return out


def differs(v, got):
    """What differs from the vector's expectation, or None."""
    e = v["expect"]
    if got["ok"] != e["ok"]:
        return f"ok {got['ok']} ({got.get('why', '')}), expected {e['ok']}"
    for k in ("status", "result", "forgery"):
        if k in e and got.get(k) != e[k]:
            return f"{k} {json.dumps(got.get(k))[:300]} ({got.get('why', '')}), expected {json.dumps(e[k])[:300]}"
    if "stateAfter" in v and got.get("state") != expand_state(v["stateAfter"]):
        want, have = expand_state(v["stateAfter"]), got.get("state") or {}
        diff = [k for k in want if want[k] != have.get(k)]
        return "stateAfter differs in " + ", ".join(diff) + ": " + "; ".join(
            f"{k}: got {json.dumps(have.get(k))[:300]} expected {json.dumps(want[k])[:300]}" for k in diff[:2])
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-v", action="store_true", help="print every vector")
    ap.add_argument("--vectors", default=str(VECTORS))
    a = ap.parse_args()
    data = json.loads(pathlib.Path(a.vectors).read_text())
    if data.get("format") != "heart-killswitch-vectors/2":
        sys.exit(f"unknown vector format {data.get('format')}")
    passed, failed, na = 0, [], collections.Counter()
    per_kind = collections.Counter()
    for v in data["vectors"]:
        why = not_applicable(v)
        if why:
            na[why] += 1
            if a.v:
                print(f"N/A   {v['kind']:6} {v['name']}  ({why})")
            continue
        per_kind[v["kind"]] += 1
        d = differs(v, run(v))
        if d:
            failed.append((v, d))
            print(f"FAIL  {v['kind']:6} {v['name']}: {d}")
        else:
            passed += 1
            if a.v:
                print(f"PASS  {v['kind']:6} {v['name']}")
    total = len(data["vectors"])
    print(f"\n{total} vectors: {passed + len(failed)} applicable ({', '.join(f'{k} {n}' for k, n in sorted(per_kind.items()))}), "
          f"{passed} passed, {len(failed)} failed; {sum(na.values())} not applicable:")
    for why, n in na.most_common():
        print(f"  {n:4}  {why}")
    return 0 if not failed and passed else 1


if __name__ == "__main__":
    sys.exit(main())
