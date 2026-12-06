#!/usr/bin/env python3
"""vectors.py: generate vectors.json, the kill-switch test vectors, from
heart_switch.py. Keys come from fixed seeds (SHA-256 of
"heart-ks-vectors/<name>"), and Ed25519 signing is deterministic, so the
file is the same on every run. Each vector also states the outcome its
author intended; the generator stops if the implementation disagrees.

    python3 vectors.py            # writes vectors.json next to this file
"""

import copy
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heart_switch as H  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectors.json")

# ---------------------------------------------------------------- keys

class Key:
    def __init__(self, name):
        self.name = name
        self.seed = hashlib.sha256(b"heart-ks-vectors/" + name.encode()).digest()
        self.pubb = H.ed25519_public(self.seed)
        self.pub = H.b64u_encode(self.pubb)

    def sign(self, typ, o):
        return H.b64u_encode(H.ed25519_sign(self.seed, H.signed_bytes(typ, o)))

    def sign_raw(self, msg):
        return H.b64u_encode(H.ed25519_sign(self.seed, msg))


NAMES = ["cc-lease", "cc-cut", "cc-lift", "cc-answer", "cc-decision", "owner", "auth1", "auth2",
         "auth3", "auth4", "auth5", "attacker", "root", "w1", "w2", "w3", "w4", "w5", "warden",
         "warden2", "cc-lease-cert", "cc-cut-cert", "cc-lift-cert", "other-root", "auth6",
         "cc-lease-2", "cc-cut-2", "cc-lift-2", "cc-decision-2", "old-cc-lease", "old-cc-cut", "old-cc-lift",
         "owner2", "pk-owner", "pk-owner2", "pk-other-owner", "pk-op1", "pk-op2", "pk-proposer"]
K = {n: Key(n) for n in NAMES}

SYS = "com.acme.greenhouse"
OWNER = "acme-farms"
M1 = {"id": "example/model-large", "version": "2026-10-01"}
M2 = {"id": "example/robot-small", "version": "3.1"}
T0 = "2026-11-19T10:00:00Z"
T0MS = H.parse_time_ns(T0) // H.NS_PER_MS
REVIEW = "4e" * 32


def written_review(cut_id, extra=0, name=True):
    """A written review for a cut from before a move (rule 18): text of at
    least 200 UTF-8 bytes naming the cut's ID, and its SHA-256 as `review`."""
    body = "Reviewed in person with the owner: the reason for this cut no longer holds, the logs were read. "
    text = (body + ("Cut " + cut_id + ". " if name else "")).ljust(200 + extra, ".")
    return {"reviewText": text, "review": hashlib.sha256(text.encode()).hexdigest()}


def at(ms_from_t0):
    ns = H.parse_time_ns(T0) + ms_from_t0 * H.NS_PER_MS
    s, frac = divmod(ns, 1_000_000_000)
    days, rem = divmod(s, 86400)
    import datetime
    d = datetime.datetime(1970, 1, 1) + datetime.timedelta(days=days, seconds=rem)
    out = d.strftime("%Y-%m-%dT%H:%M:%S")
    if frac:
        out += "." + ("%09d" % frac).rstrip("0")
    return out + "Z"


_n = [0]


def uid(n=None):
    if n is None:
        _n[0] += 1
        n = 0x1000 + _n[0]
    return "%08x-0000-4000-8000-%012x" % (n, n)


FACTS = {"system": SYS, "owner": OWNER, "fleets": ["north"], "profiles": ["greenhouse"],
         "maker": "acme", "models": [M1, M2], "uses": ["explain", "propose", "plan"]}


def pins_noroot(**kw):
    p = {"commandCenter": {"lease": K["cc-lease"].pub, "cut": K["cc-cut"].pub, "lift": K["cc-lift"].pub,
                           "answer": K["cc-answer"].pub, "decision": K["cc-decision"].pub},
         "cutAuthorities": [
             {"id": "owner", "key": K["owner"].pub, "by": "owner"},
             {"id": "auth1", "key": K["auth1"].pub, "by": "cut-authority", "scopes": ["all"]},
             {"id": "auth4", "key": K["auth4"].pub, "by": "cut-authority", "scopes": ["fleet:north"]},
             {"id": "auth5", "key": K["auth5"].pub, "by": "cut-authority", "scopes": ["fleet:south"]},
             {"id": "auth6", "key": K["auth6"].pub, "by": "cut-authority", "scopes": ["model:example/model-large"]}],
         "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0",
         "maxLeaseSec": 300, "warden": None}
    p.update(kw)
    return p


_WCERT = {}


def witness_cert(name, nb=None, na=None, for_=("witness",), signer="root", root_field="root", serial=None):
    """A root-signed certificate for `witness` (rule 16), a year long by
    default. Serials are fixed per witness so the rest of the file keeps its IDs."""
    c = {"serial": serial or uid(0x7700000 + NAMES.index(name)), "key": K[name].pub, "for": list(for_),
         "scopes": ["all"], "holder": "witness " + name,
         "notBefore": nb or at(-100 * H.DAY), "notAfter": na or at(265 * H.DAY), "root": K[root_field].pub}
    return {"certificate": c, "signature": K[signer].sign("certificate", c)}


def witness_certs(wits):
    out = []
    for w in wits:
        if w not in _WCERT:
            _WCERT[w] = witness_cert(w)
        out.append(_WCERT[w])
    return out


def pins_root(wits=("w1", "w2", "w3", "w4"), md=1, mn=2, **kw):
    p = pins_noroot(**kw)
    p["cutAuthorities"] = [
        {"id": "owner", "key": K["owner"].pub, "by": "owner"},
        {"id": "auth1", "key": K["auth1"].pub, "by": "cut-authority", "scopes": ["all"]},
        {"id": "auth2", "key": K["auth2"].pub, "by": "cut-authority", "scopes": ["all"]},
        {"id": "auth3", "key": K["auth3"].pub, "by": "cut-authority", "scopes": ["all"]},
        {"id": "auth4", "key": K["auth4"].pub, "by": "cut-authority", "scopes": ["fleet:north"]}]
    p["root"] = {"key": K["root"].pub, "k": 5, "n": 9, "witnesses": [K[w].pub for w in wits],
                 "minWitnesses": mn, "maxDishonest": md, "witnessCertificates": witness_certs(wits)}
    return p


# ---------------------------------------------------------------- log

class Log:
    def __init__(self, fill=5, tag="a"):
        self.entries = [{"kind": "policy", "n": i, "tag": tag, "at": T0} for i in range(fill)]

    def add(self, e):
        self.entries.append(e)
        return len(self.entries) - 1

    def head(self, size=None, wits=("w1", "w2", "w3"), at_=T0, signer_type="head"):
        size = size or len(self.entries)
        leaves = [H.leaf_hash(e) for e in self.entries[:size]]
        root = H.tree_hash(leaves).hex()
        signed = {"type": "head", "size": size, "root": root, "at": at_}
        ws = []
        for w in wits:
            if signer_type == "head":
                ws.append({"key": K[w].pub, "signature": K[w].sign("head", signed)})
            else:
                ws.append({"key": K[w].pub, "signature": K[w].sign_raw(H.jcs(signed))})
        return dict(signed, witnesses=ws)

    def proof(self, idx, size=None, wits=("w1", "w2", "w3"), hat=T0):
        size = size or len(self.entries)
        leaves = [H.leaf_hash(e) for e in self.entries[:size]]
        return {"entry": self.entries[idx], "index": idx,
                "path": [h.hex() for h in H.inclusion_path(leaves, idx)],
                "head": self.head(size, wits, at_=hat)}


def certificate(log, keyname, for_, scopes, nb=None, na=None, signer="root", root_field="root", typed=True):
    c = {"serial": uid(), "key": K[keyname].pub, "for": for_, "scopes": scopes,
         "holder": "test", "notBefore": nb or at(-H.HOUR), "notAfter": na or at(20 * H.HOUR),
         "root": K[root_field].pub}
    sig = K[signer].sign("certificate", c) if typed else K[signer].sign_raw(H.jcs(c))
    i = log.add({"kind": "certificate", "at": T0, "certificate": c, "signature": sig})
    return {"certificate": c, "signature": sig, "log_index": i}


def cert_wrapper(log, cert, wits=("w1", "w2", "w3")):
    return {"certificate": cert["certificate"], "signature": cert["signature"],
            "log": log.proof(cert["log_index"], wits=wits)}


# ---------------------------------------------------------------- messages

_CCLOG = []


def cc_cert(scopes=None, nb=None, na=None, serial=None):
    """Under a root, the Command Center's pinned cut key counts only with a
    logged root certificate for `cut` covering the cut's scope (rule 16).
    The default covers this system and its owner; serials are fixed so the
    rest of the file keeps its IDs."""
    if not _CCLOG:
        _CCLOG.append(Log(5, tag="cc-cut"))
    log = _CCLOG[0]
    c = {"serial": serial or uid(0x7800000 + len(log.entries)), "key": K["cc-cut"].pub, "for": ["cut"],
         "scopes": scopes or ["device:" + SYS, "owner:" + OWNER], "holder": "command center",
         "notBefore": nb or at(-H.HOUR), "notAfter": na or at(20 * H.HOUR), "root": K["root"].pub}
    sig = K["root"].sign("certificate", c)
    i = log.add({"kind": "certificate", "at": T0, "certificate": c, "signature": sig})
    return {"certificate": c, "signature": sig, "log": log.proof(i)}


def ccw(s, cert=None, **extra):
    """A cut signed by the pinned Command Center cut key, with its certificate."""
    return cutw("cc-cut", s, certificate=cert or cc_cert(), **extra)


_AUTO = {}          # id(signal) -> signal: signals whose ID signal() chose
_STEP1 = [0]


def signal(id_=None, kind="brain-off", scope="device:" + SYS, at_=T0, system=SYS, **extra):
    s = {"type": "cut", "id": id_ or uid(), "kind": kind, "scope": scope, "at": at_}
    if system is not None:
        s["system"] = system
    s.update(extra)
    if id_ is None:
        _AUTO[id(s)] = s
    return s


def step1_id(signer, system=SYS, start=None):
    """A cut ID whose bucket for this signer and system is below 100, so a
    broad cut reaches the system at step 1 (rule 9.8). IDs come from their own
    counter, so the rest of the file keeps its IDs."""
    while True:
        _STEP1[0] += 1
        cid = "%08x-0000-4000-8000-%012x" % (0x5000000 + _STEP1[0], _STEP1[0])
        if H.bucket(K[signer].pubb, cid, system) < 100:
            return cid


def cutw(signer, s, typ="cut", **extra):
    # A broad cut from anyone but the owner reaches a system only at the step
    # its bucket falls in (rule 9.8). A signal whose ID signal() chose, and
    # that nothing has signed yet, takes an ID that reaches this system at
    # step 1, so vectors about other rules keep their meaning.
    if _AUTO.pop(id(s), None) is s and H.is_broad(s["scope"]) and signer != "owner" \
            and H.bucket(K[signer].pubb, s["id"], SYS) >= 100:
        s["id"] = step1_id(signer)
    w = {"signal": s, "signature": K[signer].sign(typ, s) if typ else K[signer].sign_raw(H.jcs(s))}
    w.update(extra)
    return w


def logged(log, w, kind="cut", wits=("w1", "w2", "w3")):
    i = log.add({"kind": kind, "at": T0, "signal": w["signal"], "signature": w["signature"]})
    w = dict(w)
    w["log"] = log.proof(i, wits=wits)
    return w, i


def rehead(log, inp, ms):
    """The same root-path Lift with its lift entry under a newer head, `ms` after T0 (rule 10.6)."""
    inp = copy.deepcopy(inp)
    ll = inp["wrapper"]["restore"]["liftLog"]
    ll["head"] = log.head(ll["head"]["size"], wits=tuple(n for n in NAMES if any(K[n].pub == w["key"] for w in ll["head"]["witnesses"])),
                          at_=at(ms))
    return inp


def lift(cut_id, scope="device:" + SYS, by="command-center", epoch=0, id_=None, at_=T0, **extra):
    L = {"type": "lift", "id": id_ or uid(), "cut": cut_id, "scope": scope, "epoch": epoch, "by": by, "at": at_}
    L.update(extra)
    return L


def liftw(signer, L, typ="lift", **extra):
    w = {"lift": L}
    if signer:
        w["signature"] = K[signer].sign(typ, L)
    w.update(extra)
    return w


def entry(id_, role, signer, scope="device:" + SYS, kind="brain-off", wide=False, broad=None,
          provisional=False, left=0, logIndex=None, epoch=0, confirmers=(), elapsed=0, **extra):
    e = {"id": id_, "signerKey": K[signer].pub if signer else "", "role": role, "scope": scope, "kind": kind,
         "category": "controlled", "wide": wide, "broad": H.is_broad(scope) if broad is None else broad,
         "provisional": provisional, "provisionalLeftMs": left, "logIndex": logIndex, "epoch": epoch,
         "confirmers": [K[c].pub for c in confirmers], "elapsedMs": elapsed, "at": T0}
    e.update(extra)
    return e


def state(**kw):
    s = H.new_state()
    for k in H.PROTOCOL2_MEMBERS + H.PROTOCOL3_MEMBERS:   # these appear only in the vectors that use them
        del s[k]
    s.update(copy.deepcopy(kw))
    if "cutEpoch" not in kw:
        s["cutEpoch"] = len(s["cuts"])
    return s


def lease_obj(nonce, epoch=0, iat=T0, dur=300, **extra):
    L = {"type": "lease", "system": SYS, "lease": uid(), "nonce": nonce, "cutEpoch": epoch,
         "models": [M1, M2], "uses": ["explain", "propose", "plan"], "issuedAt": iat,
         "expiresAt": at((H.parse_time_ns(iat) // H.NS_PER_MS - T0MS) + dur * 1000)}
    L.update(extra)
    return L


def leasew(signer, L, typ="lease", **extra):
    w = {"lease": L, "signature": K[signer].sign(typ, L)}
    w.update(extra)
    return w


NONCE = H.b64u_encode(hashlib.sha256(b"nonce-1").digest()[:16])
NONCE2 = H.b64u_encode(hashlib.sha256(b"nonce-2").digest()[:16])

# ---------------------------------------------------------------- collection

VECTORS = []


# Vectors whose outcome follows the Core 0.11 rules (protocol 2), with the
# outcome those rules give: a complete Lift of these rows is held for its
# cooling-off (202 with coolingSec, rule 13.1); one party alone waits for the
# owner's part (202); the root path waits at least 1 hour (rule 14); a
# confirmed cut is lifted only by the root path (rule 13.1).
HELD = (True, 202)
PENDING = (False, 202)
REFUSED = (False, 403)
CORE_011 = {
    "CC cut lifted by the CC lift key and the owner": HELD,
    "CC cut with ownerSignature as the owner's part": HELD,
    "system cut lifted by the CC lift key": HELD,
    "system cut with restoreNeedsOwner and the owner": HELD,
    "tripwire cut lifted after review and an hour": HELD,
    "tripwire lifted once the monotonic clock passes the hour": HELD,
    "authority cut, no root: CC lift key and the owner lift it": HELD,
    "authority cut, no root: retracted by the same authority key": PENDING,
    "system's own cut has scope device:<system>; Lift naming it": PENDING,
    "state-rollback cut: the CC lift key and the owner lift it": HELD,
    "memory-full cut: the CC lift key and the owner lift it": HELD,
    "unconfirmed cut: the root lifts it at once": REFUSED,
    "authority's unlogged device cut under a root: retracted by the same authority": PENDING,
    "authority's device cut under a root: a valid retraction that carries no restore lifts it": PENDING,
    "certified authority's device cut under a root: retracted with its certificate": PENDING,
    "CC device cut under a root: certified lift key and the owner": HELD,
    "CC device cut under a root: lift certificate still valid on the time floor": HELD,
    "memory-full: the memory-full cut itself is lifted with a full Lift-ID list, without a place in it": HELD,
    "ai-off cut: the CC lift key and the owner, present, lift it": HELD,
    "tamper cut: the CC lift key and the owner, present, lift it": HELD,
    "lost authority key under a root: the root's logged restore lifts a device cut recorded before the root was pinned, no wait": REFUSED,
    "lost authority key under a root: a confirmed device cut recorded before the root was pinned is lifted by the root's restore with no wait": REFUSED,
    "lost authority key under a root: a broad cut from before the root, confirmed, is not wide: no wait": REFUSED,
    "after a move: an old Command Center cut is lifted by the old lift key and the owner": HELD,
    "after a move: the new lift key, the owner in person and a written review lift an old cut": HELD,
    "after a move: the system's self-cut from before the move is lifted by the old lift key": PENDING,
    "after a move: a new Command Center cut is lifted by the new lift key and the owner as usual": HELD,
    "after a move: an old tripwire cut by the new lift key, the owner in person and a review, after its hour": HELD,
    "authority's logged device-scope cut under a root is retracted by that authority at once": PENDING,
    "authority's logged device-scope cut, unconfirmed: the root's logged restore lifts it at once": REFUSED,
    "authority's logged device-scope cut, confirmed: still retracted by that authority at once": REFUSED,
    "after a move: a written review of exactly 200 bytes naming the cut lifts it": HELD,
    "after a move: an authority's cut from before the move is lifted by that authority's own retraction": PENDING,
    "no root: the CC's cut is lifted by the lift key and the owner before it lapses": HELD,
    "no root: an authority takes back its own cut before it lapses": PENDING,
    "drill by the owner": REFUSED,
}
# Vectors whose input uses a Core 0.11 member or value (a certificate for wide-cut).
CORE_011_INPUT = {
    "a certified authority's confirmation raises the epoch",
    "under a root, a certified authority's cut dated back into its certificate that ended 30 days ago is refused",
    "under a root, a certified authority's cut dated back into its certificate that ended 29 days ago is applied",
}


# Lifts of the earlier rules that the protocol 3 rules make wait for their log
# proof (rule 10.6: under a root, every Lift beyond the owner's own carries
# `liftLog`). Each such vector keeps its meaning: it gets its Lift's log entry
# under a fresh head and is marked protocol 3. The names are listed here.
LIFT_LOG_ADDED = []
_LIFT_LOG = []


def with_lift_log(v):
    """Give the vector's Lift a `liftLog` under a head at the vector's trusted time."""
    if not _LIFT_LOG:
        _LIFT_LOG.append(Log(5, tag="lift-log"))
    log = _LIFT_LOG[0]
    v["input"] = copy.deepcopy(v["input"])
    w = v["input"]["wrapper"]
    i = log.add({"kind": "lift", "at": T0, "cut": w["lift"]["cut"], "lift": w["lift"]})
    names = [n for k in v["pins"]["root"]["witnesses"] for n in NAMES if K[n].pub == k][:3]
    st = v.get("state") or {}
    floor = st.get("timeFloor", 0) or 0
    t = max(v.get("now", 0) or 0, floor + v.get("monoStepMs", 0) if floor else 0)
    w["liftLog"] = log.proof(i, wits=tuple(names), hat=at(max(t - T0MS, 0)) if t else T0)


def add(name, rule, kind, inp, want_ok, want_status=None, pins=None, facts=None, st=None,
        now=0, step=0, check=None, clock=None, capacity=None, protocol=None, liftlog=True):
    if name in CORE_011:
        want_ok, want_status = CORE_011[name]
        check, protocol = None, 2
    if name in CORE_011_INPUT:
        protocol = 2
    v = {"name": name, "rule": rule, "kind": kind, "pins": pins, "config": facts,
         "state": st, "input": inp, "now": now, "monoStepMs": step}
    if protocol is not None:              # judged by the Core 0.11 rules (README, "protocol")
        v["protocol"] = protocol
    if clock is not None:                 # the runner derives the synchronised clock from it
        del v["now"]
        v["clock"] = clock
    if capacity is not None:              # the store limits this vector is for (rule 9.4)
        v["capacity"] = capacity
    out = H.run(copy.deepcopy(v))
    if kind == "lift" and liftlog and out.get("result") == {"proof": "stale"} and "liftLog" not in v["input"].get("wrapper", {}) and (want_ok, want_status) != (False, 202):
        with_lift_log(v)
        v["protocol"] = 3
        LIFT_LOG_ADDED.append(name)
        out = H.run(copy.deepcopy(v))
    if out["ok"] != want_ok or (want_status is not None and out.get("status") != want_status):
        raise SystemExit("vector %r: wanted ok=%s status=%s, got %r" % (name, want_ok, want_status,
                                                                        {k: x for k, x in out.items() if k != "_state"}))
    if check:
        try:
            check(out)
        except SystemExit as e:
            raise SystemExit("vector %r: %s" % (name, e))
    exp = {"ok": out["ok"]}
    if "status" in out:
        exp["status"] = out["status"]
    if "result" in out:
        exp["result"] = out["result"]
    if "forgery" in out:
        exp["forgery"] = out["forgery"]
    v["expect"] = exp
    if "_state" in out:
        v["stateAfter"] = compress_runs(H.canonical_state(out["_state"]))
        assert H.expand_runs(v["stateAfter"]) == H.canonical_state(out["_state"])
    if v["state"]:
        v["state"] = compress_runs(v["state"])
    if "why" in out:
        v["note"] = out["why"]
    if any(x["name"] == name for x in VECTORS):
        raise SystemExit("duplicate name " + name)
    VECTORS.append(v)
    return out


_RUN = __import__("re").compile(r"^([0-9a-f]{8})-0000-4000-8000-([0-9a-f]{12})$")


def _runs(lst, minimum=64):
    out, i = [], 0
    while i < len(lst):
        m = _RUN.match(lst[i]) if isinstance(lst[i], str) else None
        if m:
            k0 = int(m.group(2), 16)
            base = int(m.group(1), 16) - k0
            j = i
            while j < len(lst) and isinstance(lst[j], str) and base >= 0 and lst[j] == H.run_id(base, k0 + j - i):
                j += 1
            if j - i >= minimum:
                out.append({"$run": {"base": base, "from": k0, "count": j - i}})
                i = j
                continue
        out.append(lst[i])
        i += 1
    return out


def compress_runs(st):
    if not st:
        return st
    st = dict(st)
    for f in ("usedLifts", "usedRestores", "lapsed"):
        if f in st:
            st[f] = _runs(st[f])
    if "applied" in st:
        st["applied"] = {k: _runs(v) for k, v in st["applied"].items()}
    return st


def res(field, value):
    def c(out):
        r = out["result"]
        for part in field.split("."):
            r = r[part]
        if r != value:
            raise SystemExit("check %s: wanted %r got %r" % (field, value, r))
    return c


def after(kind, inp, pins, st, now=0, step=0, facts=FACTS):
    v = {"kind": kind, "pins": pins, "config": facts, "state": st, "input": copy.deepcopy(inp), "now": now, "monoStepMs": step}
    out = H.run(copy.deepcopy(v))
    if kind == "lift" and out.get("result") == {"proof": "stale"} and "liftLog" not in v["input"]["wrapper"]:
        with_lift_log(v)                      # rule 10.6, as in add()
        out = H.run(v)
    assert out["ok"], out
    return strip(out["_state"])


def strip(st):
    """A saved state as a vector's `state`: the protocol 2 members only where carried."""
    st = dict(st)
    carried = st.pop("_carried", [])
    for k in H.PROTOCOL2_MEMBERS + H.PROTOCOL3_MEMBERS:
        if k not in carried:
            st.pop(k, None)
    return st


# ================================================================ b64

def gen_b64():
    r = "b64"
    good_key = K["owner"].pub
    add("b64 key decodes to 32 bytes", r, "b64", {"text": good_key, "len": 32}, True)
    add("b64 signature decodes to 64 bytes", r, "b64", {"text": K["owner"].sign("cut", signal(uid(1))), "len": 64}, True)
    add("b64 empty string", r, "b64", {"text": "", "len": None}, True)
    add("b64 AA is one zero byte", r, "b64", {"text": "AA", "len": None}, True)
    add("b64 AAA is two zero bytes", r, "b64", {"text": "AAA", "len": None}, True)
    add("b64 AAAA is three zero bytes", r, "b64", {"text": "AAAA", "len": None}, True)
    add("b64 ____ is ff ff ff", r, "b64", {"text": "____", "len": None}, True)
    add("b64 -w is fb", r, "b64", {"text": "-w", "len": None}, True)
    add("b64 AB has non-zero trailing bits", r, "b64", {"text": "AB", "len": None}, False)
    add("b64 AAB has non-zero trailing bits", r, "b64", {"text": "AAB", "len": None}, False)
    add("b64 length 1 mod 4", r, "b64", {"text": "A", "len": None}, False)
    add("b64 length 5", r, "b64", {"text": "AAAAA", "len": None}, False)
    add("b64 padding refused", r, "b64", {"text": "AA==", "len": None}, False)
    add("b64 single padding refused", r, "b64", {"text": "AAA=", "len": None}, False)
    add("b64 standard alphabet plus", r, "b64", {"text": "+w", "len": None}, False)
    add("b64 standard alphabet slash", r, "b64", {"text": "/w", "len": None}, False)
    add("b64 whitespace", r, "b64", {"text": "AA AA", "len": None}, False)
    add("b64 newline", r, "b64", {"text": "AAAA\n", "len": None}, False)
    add("b64 non-ascii", r, "b64", {"text": "AAéA", "len": None}, False)
    # a key whose last character carries non-zero trailing bits
    last = good_key[-1]
    idx = H._B64I[last]
    alt = H._B64[(idx & ~3) | (1 if idx & 3 == 0 else 0)] if idx & 3 == 0 else H._B64[idx & ~3]
    noncanon = good_key[:-1] + (H._B64[idx | 1] if idx & 3 == 0 else alt)
    add("b64 key with non-zero trailing bits", r, "b64", {"text": noncanon, "len": 32}, False)
    add("b64 key canonical twin of that", r, "b64", {"text": good_key[:-1] + H._B64[idx & ~3], "len": 32}, True)
    add("b64 key 42 characters", r, "b64", {"text": good_key[:-1], "len": 32}, False)
    add("b64 key 44 characters", r, "b64", {"text": good_key + "A", "len": 32}, False)
    add("b64 signature as key length", r, "b64", {"text": K["owner"].sign("cut", signal(uid(1))), "len": 32}, False)
    sig = K["owner"].sign("cut", signal(uid(1)))
    si = H._B64I[sig[-1]]
    add("b64 signature with non-zero trailing bits", r, "b64",
        {"text": sig[:-1] + H._B64[(si & ~15) | 1], "len": 64}, False)
    add("b64 nonce 22 characters is 16 bytes", r, "b64", {"text": NONCE, "len": 16}, True)
    add("b64 not a string", r, "b64", {"text": 12, "len": None}, False)


# ================================================================ time

def gen_time():
    r = "17"
    ok = ["2026-11-19T10:00:00Z", "2026-11-19T10:00:00.5Z", "2026-11-19T10:00:00.123456789Z",
          "2028-02-29T00:00:00Z", "2000-02-29T12:00:00Z", "1970-01-01T00:00:00Z",
          "9999-12-31T23:59:59.999999999Z", "2026-12-31T23:59:59Z", "2026-04-30T00:00:00Z",
          "2026-11-19T10:00:00.000Z", "1970-01-01T00:00:00.000000001Z"]
    for t in ok:
        add("time ok " + t, r, "time", {"text": t}, True)
    badl = [("2027-02-29T00:00:00Z", "29 February in a common year"),
            ("2100-02-29T00:00:00Z", "29 February 2100"),
            ("2026-02-31T00:00:00Z", "31 February"),
            ("2026-04-31T00:00:00Z", "31 April"),
            ("2026-13-01T00:00:00Z", "month 13"),
            ("2026-00-10T00:00:00Z", "month 0"),
            ("2026-11-00T00:00:00Z", "day 0"),
            ("2026-11-19T24:00:00Z", "hour 24"),
            ("2026-11-19T10:60:00Z", "minute 60"),
            ("2026-12-31T23:59:60Z", "leap second"),
            ("2026-11-19T10:00:00+05:00Z", "offset then Z"),
            ("2026-11-19T10:00:00+05:00", "offset"),
            ("2026-11-19T10:00:00+00:00", "zero offset"),
            ("2026-11-19T10:00:00-00:00", "unknown offset"),
            ("2026-11-19T10:00:00", "no zone"),
            ("2026-11-19t10:00:00Z", "lower-case t"),
            ("2026-11-19T10:00:00z", "lower-case z"),
            ("2026-11-19 10:00:00Z", "space separator"),
            ("2026-11-19T10:00Z", "no seconds"),
            ("2026-11-19T10:00:00.Z", "empty fraction"),
            ("2026-11-19T10:00:00.1234567890Z", "ten fraction digits"),
            ("2026-11-19T10:00:00,5Z", "comma fraction"),
            ("2026-1-19T10:00:00Z", "one-digit month"),
            ("+2026-11-19T10:00:00Z", "signed year"),
            ("12026-11-19T10:00:00Z", "five-digit year"),
            (" 2026-11-19T10:00:00Z", "leading space"),
            ("2026-11-19T10:00:00Z ", "trailing space"),
            ("2026-11-19T10:00:00Z\n", "trailing newline"),
            ("٢٠٢٦-11-19T10:00:00Z", "Arabic-Indic digits"),
            ("2026-11-19T10:00:00UTC", "UTC word"),
            ("2026-W47-4T10:00:00Z", "week date"),
            ("1763546400", "epoch seconds"),
            ("1969-12-31T23:59:59Z", "before 1970"),
            ("1969-12-31T23:59:59.999999999Z", "a nanosecond before 1970"),
            ("0001-01-01T00:00:00Z", "year 0001"),
            ("0000-01-01T00:00:00Z", "year 0000"),
            ("", "empty")]
    for t, why in badl:
        add("time refused: " + why, r, "time", {"text": t}, False)
    add("time refused: not a string", r, "time", {"text": 1763546400}, False)


# ================================================================ jcs

def gen_jcs():
    r = "17"
    cases = [
        ('{"b":1,"a":2}', True, "keys sorted"),
        ('{ "a" : [ 1 , 2 ] }', True, "whitespace removed"),
        ('{"a":{"d":1,"c":{"f":true,"e":null}}}', True, "nested sort"),
        ('{"\\u20ac":1,"\\r":2,"\\ufb33":3,"1":4,"\\ud83d\\ude00":5,"\\u0080":6,"\\u00f6":7}', True, "RFC 8785 3.2.3 UTF-16 order"),
        ('"\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/"', True, "RFC 8785 string escapes"),
        ('"\\u2028\\u2029"', True, "line separators literal"),
        ('"\\u001f\\u0007\\b\\t\\n\\f\\r"', True, "control characters"),
        ('"\\u00e9"', True, "escaped non-ASCII becomes UTF-8"),
        ('[null,true,false]', True, "literals"),
        ('{}', True, "empty object"),
        ('[]', True, "empty array"),
        ('9007199254740991', True, "2^53-1"),
        ('-9007199254740991', True, "-(2^53-1)"),
        ('-0', False, "minus zero refused"),
        ('{"a":-0}', False, "minus zero member refused"),
        ('0', True, "zero"),
        ('{"a":1,"a":2}', False, "duplicate key"),
        ('{"a":1.5}', False, "fraction in HEART signed data"),
        ('{"a":1.0}', False, "1.0 is a float"),
        ('{"a":1e2}', False, "exponent"),
        ('{"a":9007199254740992}', False, "2^53"),
        ('{"a":-9007199254740992}', False, "-(2^53)"),
        ('{"a":NaN}', False, "NaN"),
        ('{"a":Infinity}', False, "Infinity"),
        ('"\\ud800"', False, "lone high surrogate"),
        ('"\\udc00x"', False, "lone low surrogate"),
        ('{"a":1,}', False, "trailing comma"),
        ("{'a':1}", False, "single quotes"),
        ('{"a":01}', False, "leading zero"),
        ('{"a":1} x', False, "trailing garbage"),
        ('', False, "empty text"),
    ]
    for text, ok, why in cases:
        add("jcs " + why, r, "jcs", {"text": text, "floats": False}, ok)
    # RFC 8785 general mode (floats allowed), for implementations that also test it
    add("jcs RFC 8785 3.2.2 example (floats)", "rfc8785", "jcs",
        {"text": '{"numbers":[333333333.33333329,1E30,4.50,2e-3,0.000000000000000000000000001],'
                 '"string":"\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/","literals":[null,true,false]}',
         "floats": True}, True,
        check=lambda o: None if o["result"] == '{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}' else (_ for _ in ()).throw(SystemExit("rfc8785 example")))
    for text, want in [("1e21", "1e+21"), ("1e-7", "1e-7"), ("0.000001", "0.000001"), ("123456789012345680000", "123456789012345680000"),
                       ("-1.5", "-1.5"), ("5e-324", "5e-324"), ("1.7976931348623157e308", "1.7976931348623157e+308")]:
        add("jcs float " + text, "rfc8785", "jcs", {"text": text, "floats": True}, True,
            check=lambda o, w=want: None if o["result"] == w else (_ for _ in ()).throw(SystemExit("es6 " + w)))


# ================================================================ typed

def gen_typed():
    r = "17"
    s = signal(uid(1))
    L = lift(uid(1))
    k = K["cc-cut"]
    add("typed bytes for a cut", r, "typed", {"type": "cut", "object": s}, True)
    add("typed bytes for a lift", r, "typed", {"type": "lift", "object": L}, True)
    add("typed bytes for a lease", r, "typed", {"type": "lease", "object": lease_obj(NONCE)}, True)
    add("typed bytes for a head", r, "typed", {"type": "head", "object": {"type": "head", "size": 1, "root": "00" * 32, "at": T0}}, True)
    add("typed bytes for a certificate (no type field)", r, "typed", {"type": "certificate", "object": {"serial": uid(9), "key": k.pub}}, True)
    add("typed bytes for a warden-status", r, "typed", {"type": "warden-status", "object": {"counter": 1}}, True)
    add("typed bytes: cut object as lift refused", r, "typed", {"type": "lift", "object": s}, False)
    add("typed bytes: object without type field refused for cut", r, "typed", {"type": "cut", "object": {"id": "x"}}, False)
    add("typed bytes: unknown type", r, "typed", {"type": "cutx", "object": s}, False)
    add("typed bytes: float refused", r, "typed", {"type": "lift", "object": dict(L, epoch=1.5)}, False)
    add("typed verify: good", r, "typed", {"type": "cut", "object": s, "key": k.pub, "signature": k.sign("cut", s)}, True)
    add("typed verify: wrong key", r, "typed", {"type": "cut", "object": s, "key": K["owner"].pub, "signature": k.sign("cut", s)}, False)
    add("typed verify: untyped signature over plain JCS", r, "typed",
        {"type": "cut", "object": s, "key": k.pub, "signature": k.sign_raw(H.jcs(s))}, False)
    s2 = dict(s, type="lift")
    add("typed verify: signature for lift prefix never checks as cut", r, "typed",
        {"type": "cut", "object": s, "key": k.pub, "signature": k.sign_raw(b"HEART-v1/lift\x00" + H.jcs(s))}, False)
    add("typed verify: object changed after signing", r, "typed",
        {"type": "cut", "object": dict(s, scope="all"), "key": k.pub, "signature": k.sign("cut", s)}, False)
    add("typed verify: type field changed", r, "typed", {"type": "lift", "object": s2, "key": k.pub, "signature": k.sign("cut", s)}, False)
    sig = H.b64u_decode(k.sign("cut", s))
    S = int.from_bytes(sig[32:], "little") + H._L
    add("typed verify: non-canonical S (S + L)", r, "typed",
        {"type": "cut", "object": s, "key": k.pub, "signature": H.b64u_encode(sig[:32] + S.to_bytes(32, "little"))}, False)
    # small-order public key (the identity), with a signature that the cofactorless
    # equation would accept: R = [r]B, S = r
    rr = 12345
    Rb = H._compress(H._mul(rr, H._G))
    ident = (1).to_bytes(32, "little")
    add("typed verify: small-order key refused", r, "typed",
        {"type": "cut", "object": s, "key": H.b64u_encode(ident),
         "signature": H.b64u_encode(Rb + rr.to_bytes(32, "little"))}, False)
    # non-canonical key encoding (y >= p)
    nk = (H._P + 1).to_bytes(32, "little")
    add("typed verify: non-canonical key encoding", r, "typed",
        {"type": "cut", "object": s, "key": H.b64u_encode(nk), "signature": k.sign("cut", s)}, False)
    good = k.sign("cut", s)
    gi = H._B64I[good[-1]]
    add("typed verify: non-canonical base64url signature", r, "typed",
        {"type": "cut", "object": s, "key": k.pub, "signature": good[:-1] + H._B64[gi | 1] if gi & 15 == 0 else good[:-1] + H._B64[gi & ~15 | 1]}, False)


# ================================================================ merkle

def naive_mth(leaves):
    n = len(leaves)
    if n == 0:
        return hashlib.sha256(b"").digest()
    if n == 1:
        return leaves[0]
    k = 1
    while k * 2 < n:
        k *= 2
    return H.node_hash(naive_mth(leaves[:k]), naive_mth(leaves[k:]))


def gen_merkle():
    r = "rfc9162"
    entries = [{"kind": "policy", "n": i, "at": T0} for i in range(13)]
    add("merkle leaf hash of an entry", r, "merkle", {"op": "leaf", "entry": entries[0]}, True)
    add("merkle leaf hash of a cut entry", r, "merkle",
        {"op": "leaf", "entry": {"kind": "cut", "signal": signal(uid(1)), "signature": K["auth1"].sign("cut", signal(uid(1)))}}, True)
    for n in (1, 2, 3, 4, 5, 7, 8, 13):
        want = naive_mth([H.leaf_hash(e) for e in entries[:n]]).hex()
        add("merkle tree hash, %d leaves" % n, r, "merkle", {"op": "root", "entries": entries[:n]}, True,
            check=lambda o, w=want: None if o["result"] == w else (_ for _ in ()).throw(SystemExit("mth")))
    add("merkle tree hash, empty", r, "merkle", {"op": "root", "entries": []}, True)
    leaves = [H.leaf_hash(e) for e in entries[:7]]
    root = H.tree_hash(leaves).hex()
    for i in range(7):
        add("merkle inclusion size 7 index %d" % i, r, "merkle",
            {"op": "verify", "entry": entries[i], "index": i, "size": 7,
             "path": [h.hex() for h in H.inclusion_path(leaves, i)], "root": root}, True)
    p3 = [h.hex() for h in H.inclusion_path(leaves, 3)]
    add("merkle inclusion size 1", r, "merkle", {"op": "verify", "entry": entries[0], "index": 0, "size": 1, "path": [],
                                                 "root": H.leaf_hash(entries[0]).hex()}, True)
    add("merkle refused: wrong index", r, "merkle", {"op": "verify", "entry": entries[3], "index": 2, "size": 7, "path": p3, "root": root}, False)
    add("merkle refused: index equals size", r, "merkle", {"op": "verify", "entry": entries[3], "index": 7, "size": 7, "path": p3, "root": root}, False)
    add("merkle refused: wrong size (4)", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 4, "path": p3, "root": root}, False)
    add("merkle: same path also fits size 8 (the signed head binds size)", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 8, "path": p3, "root": root}, True)
    add("merkle refused: extra path element", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 7, "path": p3 + ["00" * 32], "root": root}, False)
    add("merkle refused: path too short", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 7, "path": p3[:-1], "root": root}, False)
    add("merkle refused: siblings swapped", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 7, "path": [p3[1], p3[0]] + p3[2:], "root": root}, False)
    add("merkle refused: wrong root", r, "merkle", {"op": "verify", "entry": entries[3], "index": 3, "size": 7, "path": p3, "root": "00" * 32}, False)
    add("merkle refused: other entry", r, "merkle", {"op": "verify", "entry": entries[4], "index": 3, "size": 7, "path": p3, "root": root}, False)
    add("merkle refused: size 0", r, "merkle", {"op": "verify", "entry": entries[0], "index": 0, "size": 0, "path": [], "root": root}, False)
    add("merkle refused: empty path for size 7", r, "merkle", {"op": "verify", "entry": entries[0], "index": 0, "size": 7, "path": [], "root": root}, False)
    # an interior node presented as a leaf must not verify (leaf/node domain separation)
    add("merkle refused: entry key order is not JCS-relevant (same leaf)", r, "merkle",
        {"op": "verify", "entry": {"at": T0, "n": 3, "kind": "policy"}, "index": 3, "size": 7, "path": p3, "root": root}, True)


# ================================================================ head

def gen_head():
    r = "16"
    log = Log(6)
    P = pins_root()
    add("head 3 of 4 pinned witnesses", r, "head", log.head(wits=("w1", "w2", "w3")), True, 200, pins=P)
    add("head 4 of 4", r, "head", log.head(wits=("w1", "w2", "w3", "w4")), True, 200, pins=P)
    add("head 2 of 4 refused (split view possible)", r, "head", log.head(wits=("w1", "w2")), False, 403, pins=P)
    h = log.head(wits=("w1",))
    h["witnesses"] = h["witnesses"] * 3
    add("head one witness three times counts once", r, "head", h, False, 403, pins=P)
    add("head unpinned witnesses do not count", r, "head", log.head(wits=("w1", "w2", "w5")), False, 403, pins=P)
    h = log.head(wits=("w1", "w2", "w3"))
    h["witnesses"][2]["signature"] = h["witnesses"][1]["signature"]
    add("head one bad signature leaves 2", r, "head", h, False, 403, pins=P)
    h = log.head(wits=("w1", "w2", "w3", "w4"))
    h["witnesses"][3]["signature"] = h["witnesses"][0]["signature"]
    add("head 3 good and 1 bad", r, "head", h, True, 200, pins=P)
    other = Log(6, tag="b")
    h = log.head(wits=("w1", "w2"))
    h["witnesses"].append(other.head(wits=("w3",))["witnesses"][0])
    add("head witness signature for a split-view twin does not count", r, "head", h, False, 403, pins=P)
    add("head witness signature over plain JCS does not count", r, "head", log.head(wits=("w1", "w2", "w3"), signer_type="raw"), False, 403, pins=P)
    add("head n=2 maxDishonest=1 needs 2", r, "head", log.head(wits=("w1", "w2")), True, 200, pins=pins_root(wits=("w1", "w2")))
    add("head n=2 one is too few", r, "head", log.head(wits=("w1",)), False, 403, pins=pins_root(wits=("w1", "w2")))
    add("head n=3 maxDishonest=1 needs 3", r, "head", log.head(wits=("w1", "w2")), False, 403, pins=pins_root(wits=("w1", "w2", "w3")))
    add("head n=3 maxDishonest=0 2 suffice", r, "head", log.head(wits=("w1", "w2")), True, 200, pins=pins_root(wits=("w1", "w2", "w3"), md=0))
    add("head n=4 md=0 minWitnesses=3", r, "head", log.head(wits=("w1", "w2")), False, 403, pins=pins_root(md=0, mn=3))
    add("head n=4 md=2 needs 4", r, "head", log.head(wits=("w1", "w2", "w3")), False, 403, pins=pins_root(md=2))
    add("head n=5 md=1 needs 4", r, "head", log.head(wits=("w1", "w2", "w3")), False, 403, pins=pins_root(wits=("w1", "w2", "w3", "w4", "w5")))
    add("head n=5 md=1 4 suffice", r, "head", log.head(wits=("w1", "w2", "w3", "w4")), True, 200, pins=pins_root(wits=("w1", "w2", "w3", "w4", "w5")))
    add("head minWitnesses below 2 is still 2", r, "head", log.head(wits=("w1",)), False, 403, pins=pins_root(wits=("w1", "w2"), md=0, mn=1))
    h = log.head()
    h["type"] = "tree"
    add("head wrong type", r, "head", h, False, 400, pins=P)
    h = log.head()
    h["root"] = h["root"].upper()
    add("head upper-case root", r, "head", h, False, 400, pins=P)
    h = log.head()
    h["at"] = "2027-02-29T00:00:00Z"
    add("head bad time", r, "head", h, False, 400, pins=P)
    h = log.head()
    h["size"] = 0
    add("head size 0", r, "head", h, False, 400, pins=P)
    h = log.head()
    h["extra"] = 1
    add("head unknown member", r, "head", h, False, 400, pins=P)
    add("head with no root pinned", r, "head", log.head(), False, 403, pins=pins_noroot())


# ================================================================ cuts

DEV = "device:" + SYS


def gen_cuts():
    P = pins_noroot()
    F = FACTS
    S0 = state()

    def C(name, rule, w, ok, status=None, pins=P, st=S0, now=0, step=0, check=None, facts=F):
        return add(name, rule, "cut", w, ok, status, pins=pins, facts=facts, st=st, now=now, step=step, check=check)

    base = signal(uid(0x100))
    C("cut by the Command Center, device scope", "9.1", cutw("cc-cut", base), True, 200, check=res("cutEpoch", 1))
    C("cut applied with the clock unset", "9.1", cutw("cc-cut", signal(at_="2099-01-01T00:00:00Z")), True, 200)
    C("cut dated far in the past", "9.1", cutw("cc-cut", signal(at_="1999-01-01T00:00:00Z")), True, 200, now=T0MS)
    C("cut dated a year ahead of a synchronised clock", "9.1", cutw("cc-cut", signal(at_="2027-11-19T10:00:00Z")), True, 200, now=T0MS)
    st1 = after("cut", cutw("cc-cut", base), P, S0)
    C("cut seen before is a duplicate", "9.1", cutw("cc-cut", base), True, 200, st=st1, check=res("outcome", "duplicate"))
    C("cut duplicate does not raise the epoch", "9.3", cutw("cc-cut", base), True, 200, st=st1, check=res("cutEpoch", 1))
    C("cut epoch counts up from saved state", "9.3", cutw("owner", signal()), True, 200, st=dict(st1, cutEpoch=7), check=res("cutEpoch", 8))
    C("cut by the owner, revoke-use", "8", cutw("owner", signal(kind="revoke-use", use="propose")), True, 200, check=res("cut.role", "owner"))
    C("cut by the owner, revoke-model", "8", cutw("owner", signal(kind="revoke-model", model=M1)), True, 200)
    C("cut by the owner, owner scope", "9.2", cutw("owner", signal(scope="owner:" + OWNER)), True, 200)
    C("cut refused: revoke-model without model", "8", cutw("owner", signal(kind="revoke-model")), False, 400)
    C("cut refused: revoke-use without use", "8", cutw("owner", signal(kind="revoke-use")), False, 400)
    C("cut refused: unknown kind", "8", cutw("owner", signal(kind="power-off")), False, 400)
    C("cut refused: unknown member", "8", cutw("owner", signal(extra="x")), False, 400)
    w = cutw("owner", signal())
    w["extra"] = 1
    C("cut refused: unknown wrapper member", "8", w, False, 400)
    C("cut refused: type lift", "17", cutw("owner", dict(signal(), type="lift"), typ="lift"), False, 400)
    C("cut refused: upper-case id", "8", cutw("owner", signal(id_="0000ABCD-0000-4000-8000-00000000ABCD")), False, 400)
    C("cut refused: id not a uuid", "8", cutw("owner", signal(id_="cut-1")), False, 400)
    C("cut refused: 2027-02-29", "17", cutw("owner", signal(at_="2027-02-29T10:00:00Z")), False, 400)
    C("cut refused: +05:00Z", "17", cutw("owner", signal(at_="2026-11-19T10:00:00+05:00Z")), False, 400)
    C("cut refused: drill not a boolean", "8", cutw("cc-cut", signal(drill=1)), False, 400)
    C("cut refused: trip a string", "8", cutw("cc-cut", signal(trip="yes")), False, 400)
    C("cut refused: scope outside the grammar", "9.2", cutw("cc-cut", signal(scope="everything")), False, 400)
    C("cut refused: profile scope with capital", "9.2", cutw("cc-cut", signal(scope="profile:Greenhouse")), False, 400)
    C("cut refused: missing scope", "9.2", cutw("cc-cut", {k: v for k, v in signal().items() if k != "scope"}), False, 400)
    C("cut refused: signal not an object", "8", {"signal": "brain-off", "signature": K["cc-cut"].sign_raw(b"x")}, False, 400)
    C("cut refused: signed by an unpinned key", "8", cutw("attacker", signal()), False, 403)
    C("cut refused: key names an unpinned key", "8", cutw("attacker", signal(key=K["attacker"].pub)), False, 403)
    C("cut refused: key names the owner but the CC signed", "8", cutw("cc-cut", signal(key=K["owner"].pub)), False, 403)
    C("cut with key naming its signer", "8", cutw("auth1", signal(key=K["auth1"].pub)), True, 200)
    C("cut refused: untyped signature", "17", cutw("cc-cut", signal(), typ=None), False, 403)
    sl_ = signal()
    C("cut refused: signed with the lift prefix", "17",
      {"signal": sl_, "signature": K["cc-cut"].sign_raw(b"HEART-v1/lift\x00" + H.jcs(sl_))}, False, 403)
    C("cut refused: CC lift key is not a cut key", "17", cutw("cc-lift", signal()), False, 403)
    C("cut refused: CC lease key is not a cut key", "17", cutw("cc-lease", signal()), False, 403)
    w = cutw("cc-cut", signal())
    w["signature"] = w["signature"][:10] + ("B" if w["signature"][10] == "A" else "A") + w["signature"][11:]
    C("cut refused: tampered signature", "8", w, False, 403)
    w = cutw("cc-cut", signal())
    w["signature"] = w["signature"].replace("-", "+").replace("_", "/") if ("-" in w["signature"] or "_" in w["signature"]) else w["signature"] + "=="
    C("cut refused: standard base64 signature", "17", w, False, 400)
    C("cut refused: another device", "9.2", cutw("cc-cut", signal(scope="device:com.other.box", system="com.other.box")), False, 403)
    C("cut refused: system names another device", "9.2", cutw("cc-cut", signal(system="com.other.box")), False, 403)
    C("cut refused: owner scope of another owner", "9.2", cutw("owner", signal(scope="owner:someone-else")), False, 403)
    C("owner key, cut scope all, obeyed on its own device (facts inside both)", "9.2", cutw("owner", signal(scope="all")), True, 200)
    PD = pins_noroot()
    PD["cutAuthorities"].append({"id": "auth2", "key": K["auth2"].pub, "by": "cut-authority"})
    C("authority pinned without scopes cuts this device", "9.2", cutw("auth2", signal()), True, 200, pins=PD)
    C("cut refused: authority pinned without scopes cuts this device's owner scope", "9.2", cutw("auth2", signal(scope="owner:" + OWNER)), False, 403, pins=PD)
    C("cut refused: authority pinned without scopes cuts its fleet", "9.2", cutw("auth2", signal(scope="fleet:north")), False, 403, pins=PD)
    PE = pins_noroot()
    PE["cutAuthorities"].append({"id": "auth2", "key": K["auth2"].pub, "by": "cut-authority", "scopes": []})
    C("cut refused: authority pinned with an empty scope list cuts nothing, not even this device", "9.2", cutw("auth2", signal()), False, 403, pins=PE)
    C("cut refused: authority pinned with an empty scope list cuts no fleet", "9.2", cutw("auth2", signal(scope="fleet:north")), False, 403, pins=PE)
    C("cut refused: fleet authority with cut scope all (not within its scopes)", "9.2", cutw("auth4", signal(scope="all")), False, 403)
    C("fleet authority cuts its own fleet", "9.2", cutw("auth4", signal(scope="fleet:north")), True, 200)
    C("fleet authority cuts one device of its fleet", "9.2", cutw("auth4", signal()), True, 200)
    C("cut refused: fleet authority cuts the owner of a device in its fleet", "9.2", cutw("auth4", signal(scope="owner:" + OWNER)), False, 403)
    PO = pins_noroot()
    PO["cutAuthorities"].append({"id": "auth3", "key": K["auth3"].pub, "by": "cut-authority", "scopes": ["owner:" + OWNER]})
    C("owner-scoped authority cuts that owner (contained)", "9.2", cutw("auth3", signal(scope="owner:" + OWNER)), True, 200, pins=PO)
    C("owner-scoped authority cuts this device", "9.2", cutw("auth3", signal()), True, 200, pins=PO)
    C("model authority cuts this device, which runs its model", "9.2", cutw("auth6", signal()), True, 200)
    C("cut refused: authority of another fleet cuts this device", "9.2", cutw("auth5", signal()), False, 403)
    C("cut refused: fleet authority cuts another owner (not this system's own owner scope)", "9.2",
      cutw("auth4", signal(scope="owner:someone-else")), False, 403)
    C("model authority cuts one version of its model", "9.2", cutw("auth6", signal(scope="model:example/model-large@2026-10-01")), True, 200)
    C("model authority cuts its model", "9.2", cutw("auth6", signal(scope="model:example/model-large")), True, 200)
    C("cut refused: model authority cuts all", "9.2", cutw("auth6", signal(scope="all")), False, 403)
    C("cut refused: model authority cuts its maker", "9.2", cutw("auth6", signal(scope="maker:acme")), False, 403)
    C("owner cuts its device with profile scope (any scope that matches)", "9.2", cutw("owner", signal(scope="profile:greenhouse")), True, 200)
    C("cut refused: owner scope that does not match the device", "9.2", cutw("owner", signal(scope="fleet:south")), False, 403)
    C("cut refused: authority scoped to another fleet", "9.2", cutw("auth5", signal()), False, 403)
    C("cut model scope, every version", "9.2", cutw("auth1", signal(scope="model:example/model-large")), True, 200)
    C("cut model scope, matching version", "9.2", cutw("auth1", signal(scope="model:example/model-large@2026-10-01")), True, 200)
    C("cut refused: model scope, other version", "9.2", cutw("auth1", signal(scope="model:example/model-large@2025-01-01")), False, 403)
    C("cut refused: use scope the system lacks", "9.2", cutw("auth1", signal(scope="use:chat")), False, 403)
    C("cut use scope the system has", "9.2", cutw("auth1", signal(scope="use:plan")), True, 200)
    C("cut maker scope", "9.2", cutw("auth1", signal(scope="maker:acme")), True, 200)
    C("cut profile scope", "9.2", cutw("auth1", signal(scope="profile:greenhouse")), True, 200)
    C("cut refused: fleet the system is not in", "9.2", cutw("auth1", signal(scope="fleet:south")), False, 403)
    C("cut without a root is never wide", "10", cutw("auth1", signal(scope="all")), True, 200, check=res("cut.wide", False))
    C("autonomy-stop by the Command Center is not a cut", "11", cutw("cc-cut", signal(kind="autonomy-stop")), True, 200,
      check=lambda o: (res("outcome", "autonomy-stop")(o), res("cutEpoch", 0)(o)))
    C("autonomy-stop by the owner is not a cut", "11", cutw("owner", signal(kind="autonomy-stop")), True, 200,
      check=lambda o: (res("outcome", "autonomy-stop")(o), res("cutEpoch", 0)(o)))
    ast = signal(kind="autonomy-stop")
    sast = after("cut", cutw("cc-cut", ast), P, S0)
    C("autonomy-stop repeated is a duplicate", "11", cutw("cc-cut", ast), True, 200, st=sast, check=res("outcome", "duplicate"))
    C("cut refused: autonomy-stop by a cut authority", "11", cutw("auth1", signal(kind="autonomy-stop")), False, 403)
    C("cut refused: autonomy-stop wider than the system", "11", cutw("cc-cut", signal(kind="autonomy-stop", scope="owner:" + OWNER)), False, 403)
    C("cut by matches the signer", "8", cutw("owner", signal(by="owner")), True, 200)
    C("cut refused: by command-center signed by the owner", "8", cutw("owner", signal(by="command-center")), False, 403)
    C("cut refused: by lease-signer is not a value", "8", cutw("cc-cut", signal(by="lease-signer")), False, 400)
    C("cut by command-center from the CC key", "8", cutw("cc-cut", signal(by="command-center")), True, 200)
    C("cut by cut-authority from a pinned authority", "8", cutw("auth1", signal(by="cut-authority")), True, 200)
    C("cut refused: by root without a root", "8", cutw("auth1", signal(by="root")), False, 403)
    bnow = signal(scope="all", system=None, broadcast={"notAfter": at(2 * H.DAY)})
    C("broadcast from a cut authority", "8", cutw("auth1", bnow), True, 200)
    C("broadcast with the clock unset, long after notAfter", "9.1", cutw("auth1", bnow), True, 200, now=0)
    C("broadcast refused after notAfter on a synchronised clock", "9.1", cutw("auth1", bnow), False, 403, now=T0MS + 3 * H.DAY)
    C("broadcast refused: names a system", "8", cutw("auth1", dict(bnow, system=SYS)), False, 400)
    C("broadcast refused: revoke-use", "8", cutw("auth1", dict(bnow, kind="revoke-use", use="plan")), False, 400)
    C("broadcast refused: from the Command Center", "8", cutw("cc-cut", bnow), False, 403)
    C("broadcast refused: from the owner", "8", cutw("owner", dict(bnow, scope="owner:" + OWNER)), False, 403)
    C("broadcast refused: notAfter more than 7 days after at", "8",
      cutw("auth1", dict(bnow, broadcast={"notAfter": at(8 * H.DAY)})), False, 400)
    C("broadcast refused: broadcast carries a scope", "8",
      cutw("auth1", dict(bnow, broadcast={"scope": "all", "notAfter": at(H.DAY)})), False, 400)
    C("broadcast refused: signal scope outside the system", "9.2",
      cutw("auth1", dict(bnow, scope="fleet:south")), False, 403)
    C("broadcast with fleet scope from a fleet authority", "9.2",
      cutw("auth4", dict(bnow, scope="fleet:north", id=step1_id("auth4"))), True, 200)
    newer = state(newestAt={K["auth1"].pub: at(40 * H.DAY)})
    C("broadcast refused: stale (older than signer's newest minus 30 days)", "9.3", cutw("auth1", bnow), False, 403, st=newer)
    C("cut not a broadcast: old at is not stale", "9.3", cutw("auth1", signal(at_=T0)), True, 200, st=newer)
    n8 = after("cut", cutw("auth1", signal(at_=at(7 * H.DAY + 1))), P, S0)
    C("broadcast refused: 1 ms older than the signer's newest minus 7 days", "9.3", cutw("auth1", bnow), False, 403, st=n8)
    n7 = state(newestAt={K["auth1"].pub: at(7 * H.DAY)})
    C("broadcast exactly 7 days older than the signer's newest is applied", "9.3", cutw("auth1", bnow), True, 200, st=n7)
    no = after("cut", cutw("auth4", signal(scope="fleet:north", at_=at(30 * H.DAY))), P, S0)
    C("broadcast: another signer's newer cut does not make it stale", "9.3", cutw("auth1", bnow), True, 200, st=no)
    # at most 4,096 remembered IDs per signer, oldest forgotten first
    ccpub = K["cc-cut"].pub
    fill = ["%08x-0000-4000-8000-%012x" % (0x7000000 + i, i) for i in range(H.SEEN_MAX - 1)]
    full = state(applied={ccpub: [base["id"]] + fill}, cutEpoch=4096)
    C("4,096 remembered IDs: a repeat of the oldest is still a duplicate", "9.1", cutw("cc-cut", base), True, 200, st=full,
      check=res("outcome", "duplicate"))
    C("the 4,097th ID makes the device forget the oldest", "9.1", cutw("cc-cut", signal()), True, 200, st=full,
      check=res("cutEpoch", 4097))
    forgot = state(applied={ccpub: fill + [uid()]}, cutEpoch=4096)
    C("a forgotten cut's replay applies again", "9.1", cutw("cc-cut", base), True, 200, st=forgot,
      check=lambda o: (res("outcome", "applied")(o), res("cutEpoch", 4097)(o)))
    other = state(applied={K["owner"].pub: fill + [uid()]})
    C("another signer's full list does not push out this signer's IDs", "9.1", cutw("cc-cut", base), True, 200,
      st=dict(other, applied=dict(other["applied"], **{ccpub: [base["id"]]})), check=res("outcome", "duplicate"))
    C("cut hard, broad scope, treated as controlled", "11", cutw("cc-cut", signal(scope="fleet:north", cut="hard")), True, 200, check=res("cut.category", "controlled"))
    C("cut hard, this device only, stays hard", "11", cutw("cc-cut", signal(cut="hard")), True, 200, check=res("cut.category", "hard"))
    C("cut category defaults to controlled", "8", cutw("cc-cut", signal()), True, 200, check=res("cut.category", "controlled"))
    C("cut soft", "8", cutw("cc-cut", signal(cut="soft")), True, 200, check=res("cut.category", "soft"))
    C("drill by the Command Center: not in the cut set, no epoch", "13", cutw("cc-cut", signal(drill=True)), True, 200,
      check=lambda o: (res("outcome", "drill")(o), res("cutEpoch", 0)(o)))
    C("drill by the owner", "13", cutw("owner", signal(drill=True)), True, 200, check=res("outcome", "drill"))
    dsig = signal(drill=True)
    sdr = after("cut", cutw("cc-cut", dsig), P, S0)
    C("drill repeated is a duplicate", "13", cutw("cc-cut", dsig), True, 200, st=sdr, check=res("outcome", "duplicate"))
    C("drill refused: from a cut authority", "13", cutw("auth1", signal(drill=True)), False, 403)
    C("drill refused: revoke-use", "13", cutw("cc-cut", signal(drill=True, kind="revoke-use", use="plan")), False, 403)
    C("drill refused: owner scope", "13", cutw("cc-cut", signal(drill=True, scope="owner:" + OWNER)), False, 403)
    C("tripwire cut by the Command Center", "13", cutw("cc-cut", signal(trip=True)), True, 200, check=res("cut.role", "tripwire"))
    C("trip flag from the owner does not make a tripwire", "13", cutw("owner", signal(trip=True)), True, 200, check=res("cut.role", "owner"))
    for why in ("self-cut", "offline-ended", "moving"):
        C("own cut: " + why, "9.4", {"own": {"id": uid(), "why": why}}, True, 200, check=res("cut.role", "system"))
    C("own cut refused: unknown why", "9.4", {"own": {"id": uid(), "why": "bored"}}, False, 400)
    oid = uid()
    sto = after("cut", {"own": {"id": oid, "why": "self-cut"}}, P, S0)
    C("own cut repeated is a duplicate", "9.4", {"own": {"id": oid, "why": "self-cut"}}, True, 200, st=sto, check=res("outcome", "duplicate"))
    C("cut refused: same id in force from another signer", "9.1", cutw("owner", dict(base)), False, 409, st=st1)
    # IDs are kept for good
    lifted = dict(st1, cuts=[])
    C("cut ID lifted earlier is never applied again", "9.1", cutw("cc-cut", base), True, 200, st=lifted,
      check=lambda o: (res("outcome", "duplicate")(o), res("cutEpoch", 1)(o)))
    late = after("cut", cutw("cc-cut", signal(at_=at(90 * H.DAY))), P, lifted, step=30 * H.DAY)
    C("cut ID replayed after the signer's newer cuts, 90 days on", "9.1", cutw("cc-cut", base), True, 200, st=late, step=60 * H.DAY,
      check=res("outcome", "duplicate"))
    C("cut ID lifted earlier, sent by another signer, is a new cut (IDs per signer)", "9.4", cutw("owner", dict(base)), True, 200, st=lifted,
      check=lambda o: (res("outcome", "applied")(o), res("cutEpoch", 2)(o)))
    # facts come from the configuration only (rule 9.2)
    NOMODELS = {k: v for k, v in F.items() if k not in ("models", "uses")}
    C("cut refused: model authority's brain-off where the configuration lists no models", "9.2",
      cutw("auth6", signal(scope="model:example/model-large")), False, 403, facts=NOMODELS)
    C("cut refused: use scope where the configuration lists no uses", "9.2",
      cutw("auth1", signal(scope="use:plan")), False, 403, facts=NOMODELS)
    C("cut refused: model scope where the configuration lists other models", "9.2",
      cutw("auth1", signal(scope="model:example/other")), False, 403)
    ANYVER = dict(F, models=[{"id": "example/model-large"}])
    C("model version cut matches a model configured without version", "9.2",
      cutw("auth1", signal(scope="model:example/model-large@2026-10-01")), True, 200, facts=ANYVER)
    C("model cut matches a model configured without version", "9.2",
      cutw("auth6", signal(scope="model:example/model-large")), True, 200, facts=ANYVER)
    NOOWNER = {k: v for k, v in F.items() if k != "owner"}
    C("cut refused: owner scope where the configuration names no owner", "9.2",
      cutw("owner", signal(scope="owner:" + OWNER)), False, 403, facts=NOOWNER)
    C("cut refused: maker scope where the configuration names no maker", "9.2",
      cutw("auth1", signal(scope="maker:acme")), False, 403, facts={k: v for k, v in F.items() if k != "maker"})
    # forgeries and errors
    C("cut from an unpinned key naming no key is an error, not a forgery", "20", cutw("attacker", signal()), False, 403,
      check=lambda o: None if o["forgery"] is False else (_ for _ in ()).throw(SystemExit("forgery")))
    C("cut naming the owner's pinned key with a bad signature is a forgery", "20", cutw("cc-cut", signal(key=K["owner"].pub)), False, 403,
      check=lambda o: None if o["forgery"] else (_ for _ in ()).throw(SystemExit("forgery")))
    # the system's own cuts that always need the owner (rules 9.3, 9.4 and 13)
    for why in ("state-rollback", "memory-full"):
        C("own cut: " + why, "9.3", {"own": {"id": uid(), "why": why}}, True, 200, check=res("cut.role", "system"))


def gen_wide_cuts():
    P = pins_root()
    F = FACTS
    S0 = state()
    log = Log(5)

    def C(name, rule, w, ok, status=None, pins=P, st=S0, now=0, step=0, check=None):
        return add(name, rule, "cut", w, ok, status, pins=pins, facts=F, st=st, now=now, step=step, check=check)

    s = signal(scope="all")
    wl, i = logged(log, cutw("auth1", s))
    C("wide cut with a valid log is lasting", "10", wl, True, 200, check=lambda o: (res("cut.wide", True)(o), res("cut.provisional", False)(o)))
    sna = signal(scope="all")
    wna = cutw("auth1", sna)
    wna["log"] = log.proof(log.add({"kind": "cut", "signal": sna, "signature": wna["signature"]}))
    C("wide cut log entry without at still binds (only binding members)", "10", wna, True, 200, check=res("cut.provisional", False))
    C("wide cut without log is provisional", "10", cutw("auth1", signal(scope="all")), True, 200, check=res("cut.provisional", True))
    w2, _ = logged(log, cutw("auth1", signal(scope="all")), wits=("w1", "w2"))
    C("wide cut whose head has too few witnesses is provisional", "10", w2, True, 200, check=res("cut.provisional", True))
    other = cutw("auth1", signal(scope="all"))
    wo, _ = logged(log, cutw("auth1", signal(scope="all")))
    other["log"] = wo["log"]
    C("wide cut whose log entry is another cut is provisional", "10", other, True, 200, check=res("cut.provisional", True))
    wbad, _ = logged(log, cutw("auth1", signal(scope="all")))
    wbad["log"]["path"][0] = "00" * 32
    C("wide cut with a bad inclusion path is provisional", "10", wbad, True, 200, check=res("cut.provisional", True))
    wm = cutw("auth1", signal(scope="all"))
    wm["log"] = {"entry": "x"}
    C("wide cut with a malformed log is provisional", "10", wm, True, 200, check=res("cut.provisional", True))
    C("wide fleet cut is provisional without log", "10", cutw("auth4", signal(scope="fleet:north")), True, 200, check=res("cut.provisional", True))
    C("owner device cut under a root is not wide", "10", cutw("owner", signal()), True, 200, check=res("cut.wide", False))
    C("owner key, cut scope all, under a root is never wide", "10", cutw("owner", signal(scope="all")), True, 200,
      check=lambda o: (res("cut.wide", False)(o), res("cut.provisional", False)(o)))
    C("owner's hard cut with scope all is still controlled", "11", cutw("owner", signal(scope="all", cut="hard")), True, 200,
      check=res("cut.category", "controlled"))
    C("owner-scope cut by a cut authority under a root is wide, provisional without its log", "10",
      cutw("auth1", signal(scope="owner:" + OWNER)), True, 200,
      check=lambda o: (res("cut.wide", True)(o), res("cut.provisional", True)(o)))
    sp = after("cut", cutw("auth1", signal(scope="all")), P, S0)
    C("second unlogged wide cut from one signer within 30 days", "11", cutw("auth1", signal(scope="all")), False, 409, st=sp)
    C("second unlogged wide cut after the first lapsed, still within 30 days", "11", cutw("auth1", signal(scope="all")), False, 409, st=sp, step=H.DAY)
    C("unlogged wide cut from another signer is allowed", "11", cutw("auth2", signal(scope="all")), True, 200, st=sp, check=res("cut.provisional", True))
    C("unlogged wide cut 30 days later is allowed", "11", cutw("auth1", signal(scope="all")), True, 200, st=sp, step=30 * H.DAY)
    C("unlogged wide cut one ms before 30 days is refused", "11", cutw("auth1", signal(scope="all")), False, 409, st=sp, step=30 * H.DAY - 1)
    wl2, _ = logged(log, cutw("auth1", signal(scope="all")))
    C("logged wide cut is still lasting after an unlogged one", "11", wl2, True, 200, st=sp, check=res("cut.provisional", False))
    sl = after("cut", wl, P, S0)
    wl3, _ = logged(log, cutw("auth1", signal(scope="fleet:north")))
    C("second unconfirmed logged wide cut from one signer is provisional", "11", wl3, True, 200, st=sl, check=res("cut.provisional", True))
    wl4, _ = logged(log, cutw("auth2", signal(scope="fleet:north")))
    C("logged wide cut from another signer stays lasting", "11", wl4, True, 200, st=sl, check=res("cut.provisional", False))
    slc = copy.deepcopy(sl)
    slc["cuts"][0]["confirmers"] = [K["auth2"].pub]
    slc["cuts"][0]["epoch"] = 1
    C("signer's wide cut confirmed once does not count as unconfirmed", "11", wl3, True, 200, st=slc, check=res("cut.provisional", False))
    hist = state(wideHistory=[{"key": K["auth1"].pub, "id": uid(), "ageMs": d * H.DAY, "logged": True, "lasting": True} for d in (1, 2, 3)])
    C("fourth lasting wide cut in 30 days is provisional", "11", wl3, True, 200, st=hist, check=res("cut.provisional", True))
    C("fourth wide cut after the oldest left the 30 days is lasting", "11", wl3, True, 200, st=hist, step=27 * H.DAY, check=res("cut.provisional", False))
    # provisional lifecycle
    pid = (uid(), step1_id("auth1"))[1]      # the uid keeps the rest of the file's IDs
    ps = signal(id_=pid, scope="all")
    pw = cutw("auth1", ps)
    stp = after("cut", pw, P, S0)
    pwl, _ = logged(log, pw)
    C("provisional cut upgraded when its logged version arrives", "10", pwl, True, 200, st=stp,
      check=lambda o: (res("outcome", "upgraded")(o), res("cutEpoch", 1)(o), res("cut.provisional", False)(o)))
    C("provisional cut resent unlogged is a duplicate", "10", pw, True, 200, st=stp, check=res("outcome", "duplicate"))
    C("lapsed provisional cut resent unlogged is not reapplied", "10", pw, True, 200, st=stp, step=H.DAY,
      check=lambda o: (res("outcome", "duplicate")(o), res("cutEpoch", 1)(o)))
    C("lapsed provisional cut reapplied with its logged version", "10", pwl, True, 200, st=stp, step=H.DAY,
      check=lambda o: (res("outcome", "applied")(o), res("cutEpoch", 2)(o), res("cut.provisional", False)(o)))
    lap = ["%08x-0000-4000-8000-%012x" % (0x7200000 + i, i) for i in range(H.SEEN_MAX)]
    stl = copy.deepcopy(stp)
    stl["lapsed"] = list(lap)
    C("a lapse with 4,096 lapsed IDs forgets the oldest", "10", pw, True, 200, st=stl, step=H.DAY,
      check=res("outcome", "duplicate"))
    stl2 = copy.deepcopy(stl)
    stl2["applied"] = {}
    stl2["lapsed"] = list(lap)
    stl2["cuts"] = []
    C("a lapsed ID forgotten from both lists applies again unlogged, 30 days on", "10", pw, True, 200, st=stl2, step=30 * H.DAY,
      check=lambda o: (res("outcome", "applied")(o), res("cut.provisional", True)(o)))
    C("provisional cut 1 ms before lapse still upgrades in place", "10", pwl, True, 200, st=stp, step=H.DAY - 1, check=res("outcome", "upgraded"))
    # certificates
    cert = certificate(log, "cc-cut-cert", ["cut"], [DEV])
    cw = cert_wrapper(log, cert)
    PC = pins_root()
    PC["commandCenter"]["cut"] = K["cc-cut-cert"].pub
    C("CC cut under a root with its certificate", "16", cutw("cc-cut-cert", signal(), certificate=cw), True, 200, pins=PC, check=res("cut.role", "command-center"))
    C("CC cut under a root from the pinned key is refused without its certificate", "16", cutw("cc-cut-cert", signal()), False, 403, pins=PC)
    C("CC broad cut under a root from the pinned key is refused: the Command Center holds", "10",
      cutw("cc-cut", signal(scope="fleet:north")), False, 403)
    C("CC broad cut under a root from the pinned key is refused even with its log", "10",
      logged(log, cutw("cc-cut", signal(scope="fleet:north")))[0], False, 403)
    C("CC cut under a root for this owner from the pinned key with its certificate is applied", "10",
      ccw(signal(scope="owner:" + OWNER)), True, 200, check=lambda o: (res("cut.role", "command-center")(o), res("cut.wide", False)(o)))
    C("CC tripwire under a root with a broad scope is refused", "10",
      cutw("cc-cut", signal(scope="all", trip=True)), False, 403)
    c_two = certificate(log, "cc-cut-cert", ["cut", "lease"], [DEV])
    C("cut refused: certificate with two purposes", "16", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_two)), False, 403)
    C("certified cut key not the CC's is a cut authority", "16", cutw("cc-cut-cert", signal(), certificate=cw), True, 200, check=res("cut.role", "authority"))
    c_exp = certificate(log, "cc-cut-cert", ["cut"], [DEV], nb=at(-10 * H.HOUR), na=at(-H.HOUR))
    C("cut refused: certificate window does not contain at", "16", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_exp)), False, 403)
    c_lease = certificate(log, "cc-cut-cert", ["lease"], [DEV])
    C("cut refused: certificate not for cut", "17", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_lease)), False, 403)
    c_other = certificate(log, "cc-cut-cert", ["cut"], [DEV], signer="other-root", root_field="other-root")
    C("cut refused: certificate from another root", "16", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_other)), False, 403)
    c_long = certificate(log, "cc-cut-cert", ["cut"], [DEV], nb=at(-H.HOUR), na=at(24 * H.HOUR))
    C("cut refused: certificate longer than 24 hours", "16", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_long)), False, 403)
    c_24 = certificate(log, "cc-cut-cert", ["cut"], [DEV], nb=at(-H.HOUR), na=at(23 * H.HOUR))
    C("cut with a certificate of exactly 24 hours", "16", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_24)), True, 200)
    c_unt = certificate(log, "cc-cut-cert", ["cut"], [DEV], typed=False)
    C("cut refused: certificate signed over untyped JCS", "17", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_unt)), False, 403)
    C("cut refused: certificate log head with too few witnesses", "16",
      cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, cert, wits=("w1", "w2"))), False, 403)
    C("cut refused: certificate revoked", "16", cutw("cc-cut-cert", signal(), certificate=cw), False, 403,
      st=state(revoked=[cert["certificate"]["serial"]]))
    c_sc = certificate(log, "cc-cut-cert", ["cut"], ["fleet:south"])
    C("cut refused: system outside the certificate's scopes", "9.2", cutw("cc-cut-cert", signal(), certificate=cert_wrapper(log, c_sc)), False, 403)
    C("cut by the root key itself", "8", cutw("root", signal(scope="all", by="root")), True, 200, check=res("cut.role", "authority"))
    C("cut refused: by cut-authority signed by the root key", "8", cutw("root", signal(scope="all", by="cut-authority")), False, 403)
    C("wide hard cut carried out as controlled", "11", logged(log, cutw("auth2", signal(scope="all", cut="hard")))[0], True, 200, check=res("cut.category", "controlled"))
    # confirmations
    cs = after("cut", wl, P, S0)
    conf = signal(scope="all", confirms=s["id"])
    cl, _ = logged(log, cutw("auth2", conf), kind="confirm")
    C("confirmation raises the cut's veto epoch", "14", cl, True, 200, st=cs,
      check=lambda o: (res("outcome", "confirmed")(o), res("cut.epoch", 1)(o), res("cutEpoch", 2)(o)))
    C("confirmation of a wide cut without log is refused", "14", cutw("auth2", conf), False, 409, st=cs)
    cl_wrongkind, _ = logged(log, cutw("auth2", signal(scope="all", confirms=s["id"])), kind="cut")
    C("confirmation logged as kind cut is refused", "14", cl_wrongkind, False, 409, st=cs)
    self_c, _ = logged(log, cutw("auth1", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("a signer cannot confirm its own cut", "14", self_c, False, 409, st=cs)
    cs2 = after("cut", cl, P, cs)
    cl3, _ = logged(log, cutw("auth3", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("second confirmer makes the cut confirmed", "14", cl3, True, 200, st=cs2, check=res("cut.epoch", 2))
    C("same confirmation again is a duplicate", "14", cl, True, 200, st=cs2, check=res("outcome", "duplicate"))
    again, _ = logged(log, cutw("auth2", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("one authority confirms twice: refused, one veto per cut", "14", again, False, 409, st=cs2)
    PCo = pins_root()
    oconf, _ = logged(log, cutw("owner", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("owner's confirmation of a wide cut is refused", "14", oconf, False, 409, st=cs, pins=PCo)
    ccconf, _ = logged(log, cutw("cc-cut", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("Command Center's confirmation of a wide cut is refused", "14", ccconf, False, 403, st=cs)
    cs3 = after("cut", cl3, P, cs2)
    rootc, _ = logged(log, cutw("root", signal(scope="all", confirms=s["id"])), kind="confirm")
    C("the root key's confirmation is refused", "14", rootc, False, 409, st=cs3)
    ca = certificate(log, "auth5", ["wide-cut"], ["all"])
    cl4, _ = logged(log, cutw("auth5", signal(scope="all", confirms=s["id"]), certificate=cert_wrapper(log, ca)), kind="confirm")
    C("a certified authority's confirmation raises the epoch", "14", cl4, True, 200, st=cs3, check=res("cut.epoch", 3))
    cr, _ = logged(log, cutw("auth2", signal(scope="all", kind="revoke-use", use="plan", confirms=s["id"])), kind="confirm")
    C("confirmation that is not brain-off is refused", "14", cr, False, 400, st=cs)
    cu = signal(scope="all", confirms=uid())
    C("confirmation of an unknown cut is applied as a cut", "14", cutw("auth2", cu), True, 200, st=cs, check=res("outcome", "applied"))
    fc, _ = logged(log, cutw("auth4", signal(scope="fleet:north", confirms=s["id"])), kind="confirm")
    C("confirmation refused: a fleet authority names its fleet for a cut of all", "10.4", fc, False, 409, st=cs)
    fl_id = (uid(), step1_id("auth1"))[1]      # the uid keeps the rest of the file's IDs
    fl, _ = logged(log, cutw("auth1", signal(id_=fl_id, scope="fleet:north")))
    sfl = after("cut", fl, P, S0)
    fc2, _ = logged(log, cutw("auth4", signal(scope="fleet:north", confirms=fl_id)), kind="confirm")
    C("a fleet authority confirms a cut of its own fleet", "10.4", fc2, True, 200, st=sfl, check=res("outcome", "confirmed"))
    # limits hold on the upgrade path and against replay (rules 10.3 and 11)
    bid = (uid(), step1_id("auth1"))[1]      # the uid keeps the rest of the file's IDs
    bs = signal(id_=bid, scope="fleet:north")
    bw = cutw("auth1", bs)
    sB = after("cut", bw, P, sl)                       # auth1 already holds one lasting unconfirmed wide cut
    bwl, _ = logged(log, bw)
    C("upgrade refused while the signer holds another lasting unconfirmed wide cut", "11", bwl, True, 200, st=sB,
      check=lambda o: (res("outcome", "duplicate")(o), None if o["_state"]["cuts"][-1]["provisional"] else (_ for _ in ()).throw(SystemExit("upgraded"))))
    sH = after("cut", bw, P, hist)
    C("upgrade refused with three lasting wide cuts in 30 days", "11", bwl, True, 200, st=sH, check=res("outcome", "duplicate"))
    sU = after("cut", pwl, P, stp)                      # unlogged, then upgraded by its logged version
    C("an upgraded cut still counts as its signer's unlogged wide cut for 30 days", "11",
      cutw("auth1", signal(scope="fleet:north")), False, 409, st=sU)
    sLP = after("cut", wl3, P, sl)                      # logged but over the limits: provisional
    C("a lapsed over-limit logged cut is never applied again", "10.3", wl3, True, 200, st=sLP, step=H.DAY,
      check=res("outcome", "duplicate"))
    sLP2 = copy.deepcopy(sLP)
    sLP2["cuts"] = [c for c in sLP2["cuts"] if c["id"] != s["id"]]      # its first cut lifted
    C("a lapsed over-limit cut stays out after the signer's lasting cut is lifted", "10.3", wl3, True, 200, st=sLP2,
      step=H.DAY, check=res("outcome", "duplicate"))
    C("a reapplied lapsed cut keeps one limit record per ID", "11", pwl, True, 200, st=stp, step=H.DAY,
      check=lambda o: None if len([h for h in o["_state"]["wideHistory"] if h["id"] == pid]) == 1 else (_ for _ in ()).throw(SystemExit("records")))
    # the time floor: cuts are judged on their own at; an accepted log head raises it
    C("cut certificate is judged on the cut's at, not the time floor", "16", cutw("cc-cut-cert", signal(), certificate=cw), True, 200,
      st=state(timeFloor=T0MS + 30 * H.DAY))
    C("an accepted logged wide cut raises the time floor", "16", logged(log, cutw("auth2", signal(scope="fleet:north")))[0], True, 200,
      check=lambda o: None if o["_state"]["timeFloor"] == T0MS else (_ for _ in ()).throw(SystemExit("timeFloor")))
    C("a refused cut leaves the time floor as it was", "16", logged(log, cutw("auth5", signal(scope="fleet:south")))[0], False, 403)
    # forgeries: only a bad signature under a pinned key it names
    fk = cutw("attacker", signal(key=K["auth1"].pub))
    C("cut naming a pinned key whose signature does not verify is a forgery", "20", fk, False, 403,
      check=lambda o: None if o["forgery"] else (_ for _ in ()).throw(SystemExit("forgery")))


# ================================================================ lifts

def gen_lifts():
    P = pins_noroot()
    PR = pins_noroot(restoreNeedsOwner=True)
    PP = pins_noroot(physical=True)
    F = FACTS

    def Lf(name, rule, inp, ok, status=None, pins=P, st=None, now=0, step=0, check=None):
        return add(name, rule, "lift", inp, ok, status, pins=pins, facts=F, st=st, now=now, step=step, check=check)

    oc = uid()
    so = state(cuts=[entry(oc, "owner", "owner")])
    Lf("owner's cut lifted by the owner's signed Lift", "13", {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200, st=so, check=res("cutEpoch", 1))
    Lf("owner's cut lifted with the owner's presence approval", "13", {"wrapper": liftw(None, lift(oc, by="owner")), "ownerPresent": True}, True, 200, st=so)
    Lf("owner's cut: ownerSignature over another Lift", "13", {"wrapper": dict(liftw(None, lift(oc, by="owner")), ownerSignature=K["owner"].sign("lift", lift(oc, by="owner", id_=uid(0x501))))}, False, 403, st=so)
    L5 = lift(oc, by="owner")
    Lf("owner's cut lifted with a matching ownerSignature", "13", {"wrapper": dict(liftw(None, L5), ownerSignature=K["owner"].sign("lift", L5))}, True, 200, st=so)
    Lf("owner's cut: unsigned Lift waits for the owner", "13", {"wrapper": liftw(None, lift(oc, by="owner"))}, False, 202, st=so)
    Lf("owner's cut: Lift signed by another key", "13", {"wrapper": liftw("attacker", lift(oc, by="owner"))}, False, 403, st=so)
    Lf("owner's cut: the Command Center cannot lift it", "13", {"wrapper": liftw("cc-lift", lift(oc)), "ownerPresent": True}, False, 403, st=so)
    # a restore is judged on the root path only: with no root, a Lift that
    # carries one lifts nothing, and the cut stays (rules 13, 14)
    rlog = Log(1, tag="noroot")
    Rn = {"type": "restore", "id": uid(), "cut": oc, "scope": "device:" + SYS, "at": T0, "notBefore": T0,
          "notAfter": at(7 * H.DAY), "epoch": 0, "review": REVIEW}
    rn_sig = K["root"].sign("restore", Rn)
    rn = {"restore": Rn, "signature": rn_sig, "log": rlog.proof(rlog.add({"kind": "restore", "at": T0, "restore": Rn, "signature": rn_sig}))}
    Lf("owner's cut refused: the owner's signed Lift that carries a restore", "14",
       {"wrapper": liftw("owner", lift(oc, by="owner"), restore=rn)}, False, 403, st=so)
    sc_id = uid()
    ssys = state(cuts=[entry(sc_id, "system", None)])
    Lf("system's own cut refused: the Command Center's Lift that carries a restore", "14",
       {"wrapper": liftw("cc-lift", lift(sc_id), restore=dict(rn, restore=dict(Rn, cut=sc_id)))}, False, 403, st=ssys)
    Lf("lift refused: stale epoch", "14", {"wrapper": liftw("owner", lift(oc, by="owner", epoch=1))}, False, 403, st=so)
    Lf("lift refused: unknown cut", "13", {"wrapper": liftw("owner", lift(uid(), by="owner"))}, False, 404, st=so)
    lid = uid()
    Lf("lift refused: Lift id used before", "13", {"wrapper": liftw("owner", lift(oc, by="owner", id_=lid))}, False, 409, st=dict(so, usedLifts=[lid]))
    lfill = ["%08x-0000-4000-8000-%012x" % (0x7100000 + i, i) for i in range(H.SEEN_MAX - 1)]
    Lf("lift refused: oldest of 4,096 remembered Lift IDs", "13", {"wrapper": liftw("owner", lift(oc, by="owner", id_=lid))}, False, 409,
       st=dict(so, usedLifts=[lid] + lfill))
    Lf("a lift with 4,096 remembered Lift IDs forgets the oldest", "13", {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200,
       st=dict(so, usedLifts=[lid] + lfill))
    Lf("lift refused: for another system", "13", {"wrapper": liftw("owner", lift(oc, by="owner", system="com.other.box"))}, False, 403, st=so)
    Lf("lift for this system named", "13", {"wrapper": liftw("owner", lift(oc, by="owner", system=SYS))}, True, 200, st=so)
    Lf("lift refused: scope is not the cut's", "13", {"wrapper": liftw("owner", lift(oc, by="owner", scope="owner:" + OWNER))}, False, 403, st=so)
    Lf("lift refused: missing at", "13", {"wrapper": liftw("owner", {k: v for k, v in lift(oc, by="owner").items() if k != "at"})}, False, 400, st=so)
    Lf("lift refused: +05:00Z", "17", {"wrapper": liftw("owner", lift(oc, by="owner", at_="2026-11-19T10:00:00+05:00Z"))}, False, 400, st=so)
    Lf("lift refused: review not hex", "13", {"wrapper": liftw("owner", lift(oc, by="owner", review="XYZ"))}, False, 400, st=so)
    Lf("lift refused: holders not a list", "13", {"wrapper": liftw("owner", lift(oc, by="owner", holders="a,b,c"))}, False, 400, st=so)
    Lf("lift refused: epoch a float", "17", {"wrapper": {"lift": lift(oc, by="owner", epoch=0.5)}}, False, 400, st=so)
    Lf("lift refused: epoch a string", "13", {"wrapper": {"lift": lift(oc, by="owner", epoch="0")}}, False, 400, st=so)
    Lf("lift refused: presence without actionId", "13", {"wrapper": dict(liftw("owner", lift(oc, by="owner")), presence={"method": "device-button"})}, False, 400, st=so)
    Lf("lift refused: unknown by", "13", {"wrapper": liftw("owner", lift(oc, by="anyone"))}, False, 400, st=so)
    Lc = lift(oc, by="owner")
    Lf("lift refused: signed with the cut prefix", "17", {"wrapper": {"lift": Lc, "signature": K["owner"].sign_raw(b"HEART-v1/cut\x00" + H.jcs(Lc))}}, False, 403, st=so)
    # Command Center's own cut
    cc = uid()
    sc = state(cuts=[entry(cc, "command-center", "cc-cut")])
    Lf("CC cut lifted by the CC lift key and the owner", "13", {"wrapper": liftw("cc-lift", lift(cc)), "ownerPresent": True}, True, 200, st=sc)
    Lf("CC cut: CC lift key alone waits for the owner", "13", {"wrapper": liftw("cc-lift", lift(cc))}, False, 202, st=sc)
    L6 = lift(cc)
    Lf("CC cut with ownerSignature as the owner's part", "13", {"wrapper": dict(liftw("cc-lift", L6), ownerSignature=K["owner"].sign("lift", L6))}, True, 200, st=sc)
    Lf("CC cut: bad ownerSignature refused", "13", {"wrapper": dict(liftw("cc-lift", L6), ownerSignature=K["attacker"].sign("lift", L6))}, False, 403, st=sc)
    Lf("CC cut: the owner alone cannot lift it", "13", {"wrapper": liftw("owner", lift(cc, by="owner")), "ownerPresent": True}, False, 403, st=sc)
    Lf("CC cut: signed with the CC cut key (wrong job)", "17", {"wrapper": liftw("cc-cut", lift(cc)), "ownerPresent": True}, False, 403, st=sc)
    Lf("CC cut: unsigned Lift with the owner present", "13", {"wrapper": liftw(None, lift(cc)), "ownerPresent": True}, False, 403, st=sc)
    Lf("CC cut: by key-holders is the wrong row", "13", {"wrapper": liftw("cc-lift", lift(cc, by="key-holders")), "ownerPresent": True}, False, 403, st=sc)
    # system's own cut
    sy = uid()
    ss = state(cuts=[entry(sy, "system", None)])
    Lf("system cut lifted by the CC lift key", "13", {"wrapper": liftw("cc-lift", lift(sy))}, True, 200, st=ss)
    Lf("system cut with restoreNeedsOwner waits for the owner", "13", {"wrapper": liftw("cc-lift", lift(sy))}, False, 202, pins=PR, st=ss)
    Lf("system cut with restoreNeedsOwner and the owner", "13", {"wrapper": liftw("cc-lift", lift(sy)), "ownerPresent": True}, True, 200, pins=PR, st=ss)
    Lf("system cut on a physical system needs the owner", "13", {"wrapper": liftw("cc-lift", lift(sy))}, False, 202, pins=PP, st=ss)
    Lf("system cut refused: owner's Lift", "13", {"wrapper": liftw("owner", lift(sy, by="owner")), "ownerPresent": True}, False, 403, st=ss)
    # drill: never in the cut set, so a Lift for it finds no cut
    dr = uid()
    sd = after("cut", cutw("cc-cut", signal(id_=dr, drill=True)), P, state())
    Lf("Lift for a drill finds no cut", "13", {"wrapper": liftw("cc-lift", lift(dr)), "ownerPresent": True}, False, 404, st=sd)
    # tripwire
    tr = uid()
    st_ = state(cuts=[entry(tr, "tripwire", "cc-cut", elapsed=H.HOUR)])
    Lf("tripwire cut lifted after review and an hour", "13", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW)), "ownerPresent": True}, True, 200, st=st_)
    st59 = state(cuts=[entry(tr, "tripwire", "cc-cut", elapsed=H.HOUR - 1)])
    Lf("tripwire refused 1 ms before the hour", "13", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW)), "ownerPresent": True}, False, 403, st=st59)
    Lf("tripwire lifted once the monotonic clock passes the hour", "13", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW)), "ownerPresent": True}, True, 200, st=st59, step=1)
    Lf("tripwire refused: wall clock a day later does not count", "13", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW, at_=at(H.DAY))), "ownerPresent": True}, False, 403, st=st59, now=T0MS + H.DAY)
    Lf("tripwire refused: no review", "13", {"wrapper": liftw("cc-lift", lift(tr)), "ownerPresent": True}, False, 403, st=st_)
    Lf("tripwire without the owner waits", "13", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW))}, False, 202, st=st_)
    # CC broad, no root
    br = uid()
    sb = state(cuts=[entry(br, "command-center", "cc-cut", scope="fleet:north", elapsed=H.DAY)])
    HOLD = ["kh-a", "kh-b", "kh-c"]
    Lf("CC broad cut, no root: 3 key holders, review, 24 h", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD, review=REVIEW))}, True, 200, st=sb)
    Lf("CC broad cut refused: 2 key holders", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD[:2], review=REVIEW))}, False, 403, st=sb)
    Lf("CC broad cut refused: one holder named three times", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=["kh-a"] * 3, review=REVIEW))}, False, 403, st=sb)
    Lf("CC broad cut refused: no review", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD))}, False, 403, st=sb)
    sb23 = state(cuts=[entry(br, "command-center", "cc-cut", scope="fleet:north", elapsed=H.DAY - 1)])
    Lf("CC broad cut refused: 1 ms short of 24 h", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD, review=REVIEW))}, False, 403, st=sb23)
    Lf("CC broad cut refused: by command-center", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north")), "ownerPresent": True}, False, 403, st=sb)
    Lf("CC broad cut with restoreNeedsOwner waits for the owner", "13", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD, review=REVIEW))}, False, 202, pins=PR, st=sb)
    # authority without root
    au = uid()
    sa = state(cuts=[entry(au, "authority", "auth1", scope="all")])
    Lf("authority cut, no root: CC lift key and the owner lift it", "13", {"wrapper": liftw("cc-lift", lift(au, scope="all")), "ownerPresent": True}, True, 200, st=sa)
    Lf("authority cut, no root: CC lift key alone waits for the owner", "13", {"wrapper": liftw("cc-lift", lift(au, scope="all"))}, False, 202, st=sa)
    Lf("authority cut, no root: retracted by the same authority key", "13", {"wrapper": liftw("auth1", lift(au, scope="all", by="cut-authority"))}, True, 200, st=sa)
    Lf("authority cut, no root refused: retraction with by owner", "13", {"wrapper": liftw("auth1", lift(au, scope="all", by="owner"))}, False, 403, st=sa)
    Lf("authority cut, no root refused: retraction with by command-center", "13", {"wrapper": liftw("auth1", lift(au, scope="all"))}, False, 403, st=sa)
    Lf("authority cut, no root: another authority cannot retract it", "13", {"wrapper": liftw("auth4", lift(au, scope="all", by="cut-authority"))}, False, 403, st=sa)
    Lf("authority cut, no root refused: CC lift key with by cut-authority", "13", {"wrapper": liftw("cc-lift", lift(au, scope="all", by="cut-authority")), "ownerPresent": True}, False, 403, st=sa)
    Lf("authority cut, no root: the owner alone cannot lift it", "13", {"wrapper": liftw("owner", lift(au, scope="all", by="owner")), "ownerPresent": True}, False, 403, st=sa)
    Lf("authority cut, no root: retraction with a stale epoch", "14", {"wrapper": liftw("auth1", lift(au, scope="all", epoch=1, by="cut-authority"))}, False, 403, st=sa)
    # epoch equality on every row, scope rules
    Lf("CC cut refused: Lift epoch 1 for veto epoch 0", "14", {"wrapper": liftw("cc-lift", lift(cc, epoch=1)), "ownerPresent": True}, False, 403, st=sc)
    Lf("system cut refused: Lift epoch 1", "14", {"wrapper": liftw("cc-lift", lift(sy, epoch=1))}, False, 403, st=ss)
    Lf("tripwire refused: Lift epoch 2", "14", {"wrapper": liftw("cc-lift", lift(tr, review=REVIEW, epoch=2)), "ownerPresent": True}, False, 403, st=st_)
    Lf("CC broad cut refused: Lift epoch 1", "14", {"wrapper": liftw("cc-lift", lift(br, scope="fleet:north", by="key-holders", holders=HOLD, review=REVIEW, epoch=1))}, False, 403, st=sb)
    Lf("system cut refused: Lift with another device's scope", "13", {"wrapper": liftw("cc-lift", lift(sy, scope="device:com.acme.other"))}, False, 403, st=ss)
    sys_ = after("cut", {"own": {"id": uid(0x5151), "why": "self-cut"}}, P, state())
    Lf("system's own cut has scope device:<system>; Lift naming it", "13", {"wrapper": liftw("cc-lift", lift(uid(0x5151), scope="device:" + SYS))}, True, 200, st=sys_)
    Lf("system cut refused: Lift scope owner:", "13", {"wrapper": liftw("cc-lift", lift(sy, scope="owner:" + OWNER))}, False, 403, st=ss)
    Lf("CC cut refused: Lift scope owner: for a device cut", "13", {"wrapper": liftw("cc-lift", lift(cc, scope="owner:" + OWNER)), "ownerPresent": True}, False, 403, st=sc)
    # a rollback or a full memory: the Command Center's lift key and the owner, always (rule 13)
    for why in ("state-rollback", "memory-full"):
        rb = uid()
        srb = state(cuts=[entry(rb, "system", None, why=why)])
        Lf(why + " cut: the CC lift key alone waits for the owner", "13", {"wrapper": liftw("cc-lift", lift(rb))}, False, 202, st=srb)
        Lf(why + " cut: the CC lift key and the owner lift it", "13", {"wrapper": liftw("cc-lift", lift(rb)), "ownerPresent": True}, True, 200, st=srb)
        Lf(why + " cut: the owner alone cannot lift it", "13", {"wrapper": liftw("owner", lift(rb, by="owner")), "ownerPresent": True}, False, 403, st=srb)
    # forgeries and errors
    w = liftw("cc-lift", lift(cc))
    w["signature"] = K["attacker"].sign("lift", w["lift"])
    Lf("Lift with a bad signature under the pinned lift key is a forgery", "20", {"wrapper": w, "ownerPresent": True}, False, 403, st=sc,
       check=lambda o: None if o["forgery"] else (_ for _ in ()).throw(SystemExit("forgery")))
    Lf("Lift for a cut not in force is an error, not a forgery", "20", {"wrapper": liftw("cc-lift", lift(uid())), "ownerPresent": True}, False, 404, st=sc,
       check=lambda o: None if o["forgery"] is False else (_ for _ in ()).throw(SystemExit("forgery")))


def gen_root_lifts():
    P = pins_root()
    P["commandCenter"]["lift"] = K["cc-lift-cert"].pub
    F = FACTS
    log = Log(5)

    def Lf(name, rule, inp, ok, status=None, pins=P, st=None, now=0, step=0, check=None, protocol=None):
        return add(name, rule, "lift", inp, ok, status, pins=pins, facts=F, st=st, now=now, step=step, check=check,
                   protocol=protocol)

    def scenario(scope="all", confirmed=0, wait_ms=None, epoch=None, signer="auth1", restore_edit=None,
                 lift_entry_edit=None, cut_index_after=False, rlog_wits=("w1", "w2", "w3"),
                 lift_edit=None, restore_signer="root", restore_typ="restore", nb_offset=None,
                 rentry_at=T0, rhead_at=T0, rentry_edit=None):
        if wait_ms is None:
            wait_ms = 0 if confirmed else H.HOUR     # an unconfirmed wide cut's root path waits 1 hour (rule 14)
        cid = uid()
        s = signal(id_=cid, scope=scope)
        w = cutw(signer, s)
        ci = log.add({"kind": "cut", "at": T0, "signal": s, "signature": w["signature"]})
        ep = confirmed if epoch is None else epoch
        confs = ("auth2", "auth3")[:confirmed]
        e = entry(cid, "authority", signer, scope=scope, wide=True, logIndex=ci, epoch=confirmed,
                  confirmers=confs)
        st = state(cuts=[e])
        R = {"type": "restore", "id": uid(), "cut": cid, "scope": scope, "at": T0,
             "notBefore": at(wait_ms if nb_offset is None else nb_offset), "notAfter": at(wait_ms + 7 * H.DAY),
             "epoch": ep, "review": REVIEW}
        if restore_edit:
            restore_edit(R)
        if restore_typ is None:
            rsig = K[restore_signer].sign_raw(H.jcs(R))
        else:
            rsig = K[restore_signer].sign_raw(b"HEART-v1/" + restore_typ.encode() + b"\x00" + H.jcs(R))
        rentry = {"kind": "restore", "at": rentry_at, "restore": R, "signature": rsig}
        if rentry_edit:
            rentry_edit(rentry)
        ri = log.add(rentry)
        le = {"kind": "lift", "at": R["notBefore"], "cut": cid, "restore": R["id"]}
        if lift_entry_edit:
            lift_entry_edit(le)
        li = log.add(le)
        if cut_index_after:
            # put a copy of the cut after the restore: logIndex points past it
            st["cuts"][0]["logIndex"] = log.add({"kind": "cut", "at": T0, "signal": s, "signature": w["signature"], "copy": 1})
        L = lift(cid, scope=scope, by="root", epoch=confirmed, at_=R["notBefore"])
        if lift_edit:
            lift_edit(L)
        restore = {"restore": R, "signature": rsig, "log": log.proof(ri, wits=rlog_wits, hat=rhead_at), "liftLog": log.proof(li)}
        return st, {"wrapper": {"lift": L, "restore": restore}}, R

    st, inp, R = scenario()
    Lf("wide cut lifted by a logged root restore and lift entry", "14", inp, True, 200, st=st)
    Lf("wide lift: restore used before", "14", inp, False, 409, st=dict(st, usedRestores=[R["id"]]))
    Lf("wide lift: restore expired on a synchronised clock", "14", inp, False, 403, st=st, now=T0MS + 8 * H.DAY)
    Lf("wide lift: notAfter not checked with the clock unset", "14", inp, True, 200, st=st, now=0)
    Lf("wide lift: before notAfter on a synchronised clock, its lift entry under a fresh head", "14", rehead(log, inp, H.DAY),
       True, 200, st=st, now=T0MS + H.DAY, protocol=3)
    Lf("fresh proof: a restore's lift entry under a head a day old waits (202, proof stale)", "10.6", inp, False, 202, st=st,
       now=T0MS + H.DAY, protocol=3)
    w = copy.deepcopy(inp)
    w["wrapper"]["signature"] = K["attacker"].sign("lift", w["wrapper"]["lift"])
    Lf("wide lift: a present Lift signature is ignored on the root path", "14", w, True, 200, st=st)
    st2, inp2, _ = scenario(nb_offset=H.HOUR, restore_edit=lambda R: R.update(notAfter=T0))
    Lf("wide lift refused: notAfter before notBefore", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(lift_entry_edit=lambda e: e.update(at=at(2 * H.HOUR)))
    Lf("wide lift: lift entry at later than lift.at is accepted", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(lift_entry_edit=lambda e: e.pop("at"))
    Lf("wide lift refused: lift entry without at", "14", inp2, False, 403, st=st2)
    w = copy.deepcopy(inp)
    w["wrapper"]["lift"]["by"] = "command-center"
    Lf("wide lift refused: by command-center", "14", w, False, 403, st=st)
    w = copy.deepcopy(inp)
    del w["wrapper"]["restore"]
    Lf("wide lift refused: no restore", "14", w, False, 403, st=st)
    w = copy.deepcopy(inp)
    del w["wrapper"]["restore"]["liftLog"]
    Lf("wide lift refused: no liftLog", "14", w, False, 403, st=st)
    w = copy.deepcopy(inp)
    w["wrapper"]["restore"]["liftLog"]["path"] = w["wrapper"]["restore"]["liftLog"]["path"][1:]
    Lf("wide lift refused: liftLog path does not verify", "14", w, False, 403, st=st)
    w = copy.deepcopy(inp)
    w["wrapper"]["restore"]["log"]["index"] += 1
    Lf("wide lift refused: restore log index wrong", "14", w, False, 403, st=st)
    st2, inp2, _ = scenario(restore_signer="auth2")
    Lf("wide lift refused: restore not signed by the root", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(restore_typ="lift")
    Lf("wide lift refused: root signature typed as lift", "17", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(restore_typ=None)
    Lf("wide lift refused: root signature over untyped JCS", "17", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(restore_edit=lambda R: R.update(cut=uid()))
    Lf("wide lift refused: restore names another cut", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(restore_edit=lambda R: R.update(scope="fleet:north"))
    Lf("wide lift refused: restore scope is not the cut's", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(epoch=1)
    Lf("wide lift refused: restore epoch ahead of the cut's", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(nb_offset=-H.HOUR)
    Lf("wide lift refused: notBefore before at", "14", inp2, False, 403, st=st2)
    # confirmed: 72 h for all, 24 h otherwise
    st2, inp2, _ = scenario(confirmed=2, wait_ms=72 * H.HOUR)
    Lf("confirmed all cut: 72 h wait", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=2, wait_ms=72 * H.HOUR - 1)
    Lf("confirmed all cut refused: 1 ms short of 72 h", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=2, wait_ms=24 * H.HOUR)
    Lf("confirmed all cut refused: 24 h is not enough", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=2, wait_ms=24 * H.HOUR, scope="fleet:north")
    Lf("confirmed fleet cut: 24 h wait", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=2, wait_ms=23 * H.HOUR, scope="fleet:north")
    Lf("confirmed fleet cut refused: 23 h", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=0)
    Lf("wide lift refused: one confirmation adds the wait", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=72 * H.HOUR)
    Lf("all cut confirmed once: 72 h wait", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=24 * H.HOUR, scope="fleet:north")
    Lf("fleet cut confirmed once: 24 h wait", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=24 * H.HOUR - 1, scope="fleet:north")
    Lf("fleet cut confirmed once refused: 1 ms short of 24 h", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=0, wait_ms=0)
    Lf("unconfirmed cut: the root lifts it at once", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=1, epoch=0)
    Lf("wide lift refused: restore made before a confirmation (veto)", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(rlog_wits=("w1", "w2"))
    Lf("wide lift refused: restore head with too few witnesses", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(lift_entry_edit=lambda e: e.update(restore=uid()))
    Lf("wide lift refused: lift entry names another restore", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(lift_entry_edit=lambda e: e.update(cut=uid()))
    Lf("wide lift refused: lift entry names another cut", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(wait_ms=H.HOUR, lift_entry_edit=lambda e: e.update(at=T0))
    Lf("wide lift refused: lift logged before notBefore", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(lift_entry_edit=lambda e: e.update(kind="unpause"))
    Lf("wide lift refused: lift entry of another kind", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(cut_index_after=True)
    Lf("wide lift refused: restore logged before the cut", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario()
    rl = inp2["wrapper"]["restore"]
    rl["log"], rl["liftLog"] = rl["liftLog"], rl["log"]
    Lf("wide lift refused: proofs swapped", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(lift_edit=lambda L: L.update(epoch=1))
    Lf("wide lift refused: lift epoch is not the cut's", "14", inp2, False, 403, st=st2)
    # restore entry is a different restore
    st2, inp2, R2 = scenario()
    inp2["wrapper"]["restore"]["restore"] = dict(R2, review="5f" * 32)
    inp2["wrapper"]["restore"]["signature"] = K["root"].sign("restore", inp2["wrapper"]["restore"]["restore"])
    Lf("wide lift refused: log holds another restore", "14", inp2, False, 403, st=st2)
    # split view: liftLog proven under a head of the same size from another history
    st2, inp2, R3 = scenario()
    twin = Log(0)
    twin.entries = copy.deepcopy(log.entries)
    lidx = inp2["wrapper"]["restore"]["liftLog"]["index"]
    twin.entries[0] = {"kind": "policy", "n": 999, "tag": "twin", "at": T0}
    sz = inp2["wrapper"]["restore"]["log"]["head"]["size"]
    tw = twin.proof(lidx, size=sz)
    inp2["wrapper"]["restore"]["liftLog"] = tw
    real = copy.deepcopy(inp2)
    real["wrapper"]["restore"]["log"] = log.proof(inp2["wrapper"]["restore"]["log"]["index"], size=sz)
    Lf("wide lift refused: split view (two heads of one size differ)", "14", real, False, 403, st=st2)
    # the wait runs in real time, from the restore's witnessed head (rule 14)
    def back(R):
        R.update(at=at(-4 * H.DAY), notBefore=at(-H.DAY), notAfter=at(H.DAY))
    st2, inp2, _ = scenario(confirmed=1, restore_edit=back, rentry_at=at(-4 * H.DAY), rhead_at=T0,
                            lift_entry_edit=lambda e: e.update(at=at(10 * 60 * 1000)))
    Lf("wide lift refused: backdated restore lifted 10 minutes after it was witnessed", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=1, restore_edit=back, rentry_at=at(-4 * H.DAY), rhead_at=T0,
                            lift_entry_edit=lambda e: e.update(at=at(72 * H.HOUR)))
    Lf("wide lift: backdated restore lifted the full wait after it was witnessed", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=24 * H.HOUR, scope="fleet:north", rhead_at=at(H.HOUR))
    Lf("wide lift refused: lift entry less than the wait after the restore's witnessed head", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(confirmed=1, wait_ms=25 * H.HOUR, scope="fleet:north", rhead_at=at(H.HOUR))
    Lf("wide lift: lift entry exactly the wait after the restore's witnessed head", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(restore_edit=lambda R: R.update(at=at(-10 * 60 * 1000 - 1)))
    Lf("wide lift refused: restore dated more than 10 minutes before its log entry", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(restore_edit=lambda R: R.update(at=at(-10 * 60 * 1000)))
    Lf("wide lift: restore dated exactly 10 minutes before its log entry", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(nb_offset=5 * 60 * 1000 + 1 + H.HOUR, restore_edit=lambda R: R.update(at=at(5 * 60 * 1000 + 1)))
    Lf("wide lift refused: restore dated more than 5 minutes after its log entry", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario(nb_offset=5 * 60 * 1000 + H.HOUR, restore_edit=lambda R: R.update(at=at(5 * 60 * 1000)))
    Lf("wide lift: restore dated exactly 5 minutes after its log entry", "14", inp2, True, 200, st=st2)
    st2, inp2, _ = scenario(rentry_edit=lambda e: e.pop("at"))
    Lf("wide lift refused: restore log entry without at", "14", inp2, False, 403, st=st2)
    st2, inp2, _ = scenario()
    Lf("wide lift refused: restore notAfter passed on the trusted time (clock unset)", "16", inp2, False, 403,
       st=dict(st2, timeFloor=T0MS + 8 * H.DAY))
    Lf("wide lift raises the time floor to its newest witnessed head", "16", inp2, True, 200, st=st2,
       check=lambda o: None if o["_state"]["timeFloor"] == T0MS else (_ for _ in ()).throw(SystemExit("timeFloor")))
    # authority narrow cut under a root also goes by the root path
    cid = uid()
    sa = state(cuts=[entry(cid, "authority", "auth1", scope=DEV)])
    Lf("authority's device cut under a root: CC Lift refused", "13", {"wrapper": liftw("cc-lift", lift(cid)), "ownerPresent": True}, False, 403, st=sa)
    Lf("authority's unlogged device cut under a root: retracted by the same authority", "13",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"))}, True, 200, st=sa)
    Lf("authority's device cut under a root: another authority cannot retract it", "13",
       {"wrapper": liftw("auth2", lift(cid, by="cut-authority"))}, False, 403, st=sa)
    Lf("authority's device cut under a root: retraction with by command-center refused", "13",
       {"wrapper": liftw("auth1", lift(cid))}, False, 403, st=sa)
    # a restore is judged on the root path only: a retraction that carries one
    # lifts nothing, whatever the restore holds, and the cut stays (rule 14)
    Lf("authority's device cut under a root: a valid retraction that carries no restore lifts it", "14",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"))}, True, 200, st=sa)
    Rx = {"type": "restore", "id": uid(), "cut": uid(), "scope": "fleet:elsewhere", "at": T0, "notBefore": T0,
          "notAfter": at(7 * H.DAY), "epoch": 0, "review": REVIEW}
    rx_sig = K["auth1"].sign("restore", Rx)
    rx = {"restore": Rx, "signature": rx_sig, "log": log.proof(log.add({"kind": "restore", "at": T0, "restore": Rx, "signature": rx_sig}))}
    kept = lambda o: None if [c["id"] for c in o["_state"]["cuts"]] == [cid] and not o["_state"]["usedRestores"] \
        else (_ for _ in ()).throw(SystemExit("the cut stays and no restore ID is used"))
    Lf("authority's device cut under a root refused: a valid retraction that carries an invalid restore", "14",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"), restore=rx)}, False, 403, st=sa, check=kept)
    Lf("authority's device cut under a root refused: a valid retraction that carries a restore with no signature", "14",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"), restore={"restore": Rx, "log": rx["log"]})}, False, 400, st=sa)
    Lf("authority's device cut under a root refused: a valid retraction that carries the root's valid restore", "14",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"), restore=_restore(log, cid, DEV, 0))}, False, 403, st=sa,
       check=kept)
    Lf("authority's device cut under a root refused: a Command Center Lift that carries the root's valid restore", "14",
       {"wrapper": liftw("cc-lift", lift(cid), restore=_restore(log, cid, DEV, 0)), "ownerPresent": True}, False, 403,
       st=sa, check=kept)
    ca5 = certificate(log, "auth5", ["cut"], [DEV])
    cid5 = uid()
    sa5 = state(cuts=[entry(cid5, "authority", "auth5", scope=DEV)])
    Lf("certified authority's device cut under a root: retracted with its certificate", "13",
       {"wrapper": liftw("auth5", lift(cid5, by="cut-authority"), certificate=cert_wrapper(log, ca5))}, True, 200, st=sa5)
    Lf("certified authority's retraction refused without its certificate", "13",
       {"wrapper": liftw("auth5", lift(cid5, by="cut-authority"))}, False, 403, st=sa5)
    Lf("certified authority's retraction refused: certificate ended on the trusted time", "16",
       {"wrapper": liftw("auth5", lift(cid5, by="cut-authority"), certificate=cert_wrapper(log, ca5))}, False, 403,
       st=dict(sa5, timeFloor=T0MS + 21 * H.HOUR))
    # provisional
    pid = uid()
    sp = state(cuts=[entry(pid, "authority", "auth1", scope="all", wide=True, provisional=True, left=H.DAY)])
    Lf("provisional cut is never lifted by a message", "13", {"wrapper": {"lift": lift(pid, scope="all", by="root")}}, False, 403, st=sp)
    # owner and CC narrow cuts under a root
    oc = uid()
    so = state(cuts=[entry(oc, "owner", "owner")])
    Lf("owner's device cut under a root lifted by the owner", "13", {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200, st=so)
    oa = uid()
    soa = after("cut", cutw("owner", signal(id_=oa, scope="all")), P, state())
    Lf("owner's all-scope cut under a root is not wide: lifted by the owner", "13", {"wrapper": liftw("owner", lift(oa, scope="all", by="owner"))}, True, 200, st=soa)
    Lf("owner's all-scope cut under a root: root path refused", "13", {"wrapper": {"lift": lift(oa, scope="all", by="root")}}, False, 403, st=soa)
    cc = uid()
    # a Command Center cut lapses a day after it was heard (rule 10.5): provisional, with its time left
    sc = state(cuts=[entry(cc, "command-center", "cc-cut-cert", provisional=True, left=H.DAY)],
               wideHistory=[{"key": K["cc-cut-cert"].pub, "id": cc, "ageMs": 0, "logged": False, "lasting": False}])
    cl = certificate(log, "cc-lift-cert", ["lift"], [DEV])
    Lf("CC device cut under a root: certified lift key and the owner", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, True, 200, st=sc)
    Lf("CC device cut under a root: pinned lift key without certificate", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc)), "ownerPresent": True}, False, 403, st=sc)
    Lf("CC device cut under a root refused: certified lift key is not the pinned one", "1",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, False, 403, st=sc,
       pins=dict(P, commandCenter=dict(P["commandCenter"], lift=K["cc-lift"].pub)))
    cc2 = certificate(log, "cc-lift-cert", ["cut"], [DEV])
    Lf("CC device cut under a root: certificate not for lift", "17",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cc2)), "ownerPresent": True}, False, 403, st=sc)
    Lf("CC device cut under a root refused: lift certificate ended on the time floor", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, False, 403,
       st=dict(sc, timeFloor=T0MS + 21 * H.HOUR))
    Lf("CC device cut under a root refused: time floor grows with the monotonic clock past the certificate", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, False, 403,
       st=dict(sc, timeFloor=T0MS), step=21 * H.HOUR)
    Lf("CC device cut under a root refused: lift certificate ended on the synchronised clock", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, False, 403,
       st=sc, now=T0MS + 21 * H.HOUR)
    Lf("CC device cut under a root: lift certificate still valid on the time floor", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cl)), "ownerPresent": True}, True, 200,
       st=dict(sc, timeFloor=T0MS + 19 * H.HOUR))
    cw = certificate(log, "cc-lift-cert", ["lift"], [DEV], nb=at(H.HOUR), na=at(2 * H.HOUR))
    Lf("CC device cut under a root: lift at outside the certificate window", "16",
       {"wrapper": liftw("cc-lift-cert", lift(cc), certificate=cert_wrapper(log, cw)), "ownerPresent": True}, False, 403, st=sc)
    # a wide cut under a root goes by the root path only: the Command Center's Lift never lifts it
    wc = uid()
    sw = state(cuts=[entry(wc, "authority", "auth1", scope="all", wide=True, logIndex=0)],
               wideHistory=[{"key": K["auth1"].pub, "id": wc, "ageMs": 0, "logged": True, "lasting": True}])
    Lf("authority's wide cut under a root: a Command Center Lift is refused", "13",
       {"wrapper": liftw("cc-lift-cert", lift(wc, scope="all", by="key-holders", holders=["a", "b", "c"], review=REVIEW),
                         certificate=cert_wrapper(log, cl))}, False, 403, st=sw)


# ================================================================ leases

def gen_leases():
    P = pins_noroot()
    F = FACTS
    S = state(nonces=[{"nonce": NONCE, "ageMs": 0}])

    def E(name, rule, w, ok, status=None, pins=P, st=S, now=0, step=0, check=None):
        # a refused lease has no HTTP status; the host logs it
        out = add(name, rule, "lease", w, ok, status if ok else None, pins=pins, facts=F, st=st, now=now, step=step, check=check)
        if not ok and "status" in out:
            raise SystemExit("lease refusal with a status: " + name)
        return out

    E("lease accepted", "3", leasew("cc-lease", lease_obj(NONCE)), True, 200, check=res("durationMs", 300000))
    E("lease of 600 s counted for maxLeaseSec 300", "3", leasew("cc-lease", lease_obj(NONCE, dur=600)), True, 200, check=res("durationMs", 300000))
    E("lease of 60 s", "3", leasew("cc-lease", lease_obj(NONCE, dur=60)), True, 200, check=res("durationMs", 60000))
    E("lease of 3600 s with maxLeaseSec 3600", "3", leasew("cc-lease", lease_obj(NONCE, dur=3600)), True, 200, pins=pins_noroot(maxLeaseSec=3600), check=res("durationMs", 3600000))
    E("lease ceiling 3600 even if maxLeaseSec says more", "3", leasew("cc-lease", lease_obj(NONCE, dur=7200)), True, 200, pins=pins_noroot(maxLeaseSec=7200), check=res("durationMs", 3600000))
    E("lease ceiling 300 on a physical system", "3", leasew("cc-lease", lease_obj(NONCE, dur=3600)), True, 200, pins=pins_noroot(maxLeaseSec=3600, physical=True), check=res("durationMs", 300000))
    E("lease of 300.5 s counted to the ms", "3", leasew("cc-lease", lease_obj(NONCE, expiresAt=at(300500))), True, 200, pins=pins_noroot(maxLeaseSec=3600), check=res("durationMs", 300500))
    E("lease refused: length zero", "3", leasew("cc-lease", lease_obj(NONCE, dur=0)), False, 403)
    E("lease refused: expires before issued", "3", leasew("cc-lease", lease_obj(NONCE, expiresAt=at(-1000))), False, 403)
    E("lease refused: nonce never sent", "3.1", leasew("cc-lease", lease_obj(NONCE2)), False, 403)
    E("lease nonce exactly 600 s old", "3.1", leasew("cc-lease", lease_obj(NONCE)), True, 200, st=state(nonces=[{"nonce": NONCE, "ageMs": 599000}]), step=1000)
    E("lease refused: nonce 600.001 s old", "3.1", leasew("cc-lease", lease_obj(NONCE)), False, 403, st=state(nonces=[{"nonce": NONCE, "ageMs": 599000}]), step=1001)
    E("lease refused: nonce used before", "3.1", leasew("cc-lease", lease_obj(NONCE)), False, 403, st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], usedNonces=[NONCE]))
    sused = after("lease", leasew("cc-lease", lease_obj(NONCE)), P, S)
    E("lease refused: second lease on one nonce", "3.1", leasew("cc-lease", lease_obj(NONCE)), False, 403, st=sused)
    E("lease refused: stale cut epoch", "3.2", leasew("cc-lease", lease_obj(NONCE, epoch=0)), False, 403, st=dict(S, cutEpoch=1))
    E("lease refused: epoch ahead", "3.2", leasew("cc-lease", lease_obj(NONCE, epoch=2)), False, 403, st=dict(S, cutEpoch=1))
    E("lease with the current epoch after cuts", "3.2", leasew("cc-lease", lease_obj(NONCE, epoch=5)), True, 200, st=dict(S, cutEpoch=5))
    E("lease refused: issued 5 min 1 s ahead of a synchronised clock", "3.3", leasew("cc-lease", lease_obj(NONCE, iat=at(301000))), False, 403, now=T0MS)
    E("lease issued 4 min 59 s ahead is accepted", "3.3", leasew("cc-lease", lease_obj(NONCE, iat=at(299000))), True, 200, now=T0MS)
    E("lease issued a year ahead with the clock unset", "3.3", leasew("cc-lease", lease_obj(NONCE, iat="2027-11-19T10:00:00Z")), True, 200, now=0)
    E("lease issued long ago is accepted (length on the monotonic clock)", "3", leasew("cc-lease", lease_obj(NONCE, iat="2020-01-01T00:00:00Z")), True, 200, now=T0MS, check=res("durationMs", 300000))
    E("lease refused: for another system", "3.4", leasew("cc-lease", lease_obj(NONCE, system="com.other.box")), False, 403)
    E("lease refused: a system ID of 129 bytes is malformed", "9.2", leasew("cc-lease", lease_obj(NONCE, system="a." + "b" * 127)), False, 400)
    E("lease refused: a 128-byte system ID that is not this one", "3.4", leasew("cc-lease", lease_obj(NONCE, system="a." + "b" * 126)), False, 403)
    E("lease refused: signed with the CC cut key", "17", leasew("cc-cut", lease_obj(NONCE)), False, 403)
    E("lease refused: signed with the answer key", "17", leasew("cc-answer", lease_obj(NONCE)), False, 403)
    E("lease refused: signed by an attacker", "3.4", leasew("attacker", lease_obj(NONCE)), False, 403)
    Lx = lease_obj(NONCE)
    E("lease refused: signature typed as answer", "17", {"lease": Lx, "signature": K["cc-lease"].sign_raw(b"HEART-v1/answer\x00" + H.jcs(Lx))}, False, 403)
    OFF = {"maxSec": 120, "uses": ["propose"]}
    E("lease naming an offline envelope is accepted", "19.4", leasew("cc-lease", lease_obj(NONCE, offline=dict(OFF, envelope="tunnel"))), True, 200)
    E("lease refused: offline.envelope is an object, not a name", "19.4",
      leasew("cc-lease", lease_obj(NONCE, offline=dict(OFF, envelope={"arguments": {"x": {"min": 1, "max": 2}}}))), False, 400)
    E("lease refused: offline.envelope is not a lowercase name", "19.4", leasew("cc-lease", lease_obj(NONCE, offline=dict(OFF, envelope="Tunnel"))), False, 400)
    E("lease refused: uses empty", "3", leasew("cc-lease", lease_obj(NONCE, uses=[])), False, 400)
    E("lease refused: use repeated", "3", leasew("cc-lease", lease_obj(NONCE, uses=["plan", "plan"])), False, 400)
    E("lease refused: unknown use", "3", leasew("cc-lease", lease_obj(NONCE, uses=["drive"])), False, 400)
    E("lease refused: 17 models", "3", leasew("cc-lease", lease_obj(NONCE, models=[dict(M1, version=str(i)) for i in range(17)])), False, 400)
    E("lease refused: model without version", "3", leasew("cc-lease", lease_obj(NONCE, models=[{"id": "x"}])), False, 400)
    E("lease refused: nonce of 21 characters", "3.1", leasew("cc-lease", lease_obj(NONCE[:21], )), False, 400, st=state(nonces=[{"nonce": NONCE[:21], "ageMs": 0}]))
    nc = NONCE[:-1] + H._B64[H._B64I[NONCE[-1]] | 1] if H._B64I[NONCE[-1]] & 15 == 0 else NONCE[:-1] + H._B64[(H._B64I[NONCE[-1]] & ~15) | 1]
    E("lease refused: non-canonical nonce", "17", leasew("cc-lease", lease_obj(nc)), False, 400, st=state(nonces=[{"nonce": nc, "ageMs": 0}]))
    E("lease refused: cutEpoch a string", "3.2", leasew("cc-lease", lease_obj(NONCE, epoch="0")), False, 400)
    E("lease refused: cutEpoch a float", "17", {"lease": lease_obj(NONCE, epoch=0.5), "signature": "A" * 86}, False, 400)
    E("lease refused: cutEpoch 2^53", "17", {"lease": lease_obj(NONCE, epoch=2 ** 53), "signature": "A" * 86}, False, 400)
    E("lease refused: cutEpoch true", "3.2", {"lease": lease_obj(NONCE, epoch=True), "signature": "A" * 86}, False, 400)
    E("lease refused: unknown member", "3", leasew("cc-lease", lease_obj(NONCE, restore="x")), False, 400)
    E("lease refused: issuedAt 2027-02-29", "17", leasew("cc-lease", lease_obj(NONCE, issuedAt="2027-02-29T10:00:00Z")), False, 400)
    E("lease refused: expiresAt with offset", "17", leasew("cc-lease", lease_obj(NONCE, expiresAt="2026-11-19T10:05:00+00:00")), False, 400)
    E("lease refused: type cut", "17", leasew("cc-lease", dict(lease_obj(NONCE), type="cut"), typ="cut"), False, 400)
    E("lease refused: missing nonce", "3.1", leasew("cc-lease", {k: v for k, v in lease_obj(NONCE).items() if k != "nonce"}), False, 400)
    # models and uses within the configuration (rule 3.4)
    E("lease refused: names a model outside the configuration", "3.4",
      leasew("cc-lease", lease_obj(NONCE, models=[M1, {"id": "example/other", "version": "1"}])), False)
    E("lease refused: names a use outside the configuration", "3.4",
      leasew("cc-lease", lease_obj(NONCE, uses=["explain", "chat"])), False)
    E("lease refused: another version of a configured model", "3.4",
      leasew("cc-lease", lease_obj(NONCE, models=[dict(M1, version="2027-01-01")])), False)
    add("lease of any version of a model configured without version", "3.4", "lease",
        leasew("cc-lease", lease_obj(NONCE, models=[dict(M1, version="2027-01-01")])), True, 200,
        pins=P, facts=dict(F, models=[{"id": M1["id"]}, M2]), st=S)
    add("lease refused: configuration lists no models", "3.4", "lease", leasew("cc-lease", lease_obj(NONCE)), False, None,
        pins=P, facts={k: v for k, v in F.items() if k != "models"}, st=S)
    # forgeries and errors (rule 20; HEART Warden 1.0, Section 10)
    wb = leasew("cc-lease", lease_obj(NONCE))
    wb["signature"] = K["attacker"].sign("lease", wb["lease"])
    E("lease with a bad signature under the pinned lease key is a forgery", "20", wb, False,
      check=lambda o: None if o["forgery"] else (_ for _ in ()).throw(SystemExit("forgery")))
    E("validly signed lease with a nonce never sent is an error, not a forgery", "20", leasew("cc-lease", lease_obj(NONCE2)), False,
      check=lambda o: None if o["forgery"] is False else (_ for _ in ()).throw(SystemExit("forgery")))
    E("validly signed lease with a used nonce is an error, not a forgery", "20", leasew("cc-lease", lease_obj(NONCE)), False,
      st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], usedNonces=[NONCE]),
      check=lambda o: None if o["forgery"] is False else (_ for _ in ()).throw(SystemExit("forgery")))
    # under cuts
    bo = state(nonces=[{"nonce": NONCE, "ageMs": 0}], cuts=[entry(uid(), "owner", "owner")])
    E("lease under a brain-off is accepted but brainless", "15", leasew("cc-lease", lease_obj(NONCE, epoch=1)), True, 200, st=bo, check=res("brainless", True))
    ru = state(nonces=[{"nonce": NONCE, "ageMs": 0}], cuts=[entry(uid(), "owner", "owner", kind="revoke-use", use="plan")])
    E("lease under a revoke-use is not brainless", "9.3", leasew("cc-lease", lease_obj(NONCE, epoch=1)), True, 200, st=ru, check=res("brainless", False))
    ra = state(nonces=[{"nonce": NONCE, "ageMs": 0}], cuts=[entry(uid(), "owner", "owner", kind="revoke-use", use=u) for u in ("explain", "propose", "plan")])
    E("lease whose every use is revoked is brainless", "7", leasew("cc-lease", lease_obj(NONCE, epoch=3)), True, 200, st=ra, check=res("brainless", True))
    # Warden
    PW = pins_noroot(**{"class": "KS-2", "warden": K["warden"].pub})
    E("Warden lease naming this Warden", "20", leasew("cc-lease", lease_obj(NONCE, warden=K["warden"].pub)), True, 200, pins=PW)
    E("Warden lease refused: names no Warden", "20", leasew("cc-lease", lease_obj(NONCE)), False, 403, pins=PW)
    E("Warden lease refused: names another Warden", "20", leasew("cc-lease", lease_obj(NONCE, warden=K["warden2"].pub)), False, 403, pins=PW)
    E("Warden lease ceiling 300 for KS-2", "3", leasew("cc-lease", lease_obj(NONCE, warden=K["warden"].pub, dur=900)), True, 200,
      pins=pins_noroot(**{"class": "KS-2", "warden": K["warden"].pub, "maxLeaseSec": 3600}), check=res("durationMs", 300000))
    # root
    PR = pins_root()
    PR["commandCenter"]["lease"] = K["cc-lease-cert"].pub
    log = Log(5)
    OS = "owner:" + OWNER
    c = certificate(log, "cc-lease-cert", ["lease"], ["owner:" + OWNER])
    cw = cert_wrapper(log, c)
    E("lease under a root with its certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="owner:" + OWNER), certificate=cw), True, 200, pins=PR)
    ac = certificate(log, "cc-answer", ["answer"], [OS])
    E("lease under a root with its certificate and the answer key's certificate", "5", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw, answerCertificate=cert_wrapper(log, ac)), True, 200, pins=PR)
    E("lease refused under a root: answer certificate for a key that is not the pinned answer key", "5",
      leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw, answerCertificate=cert_wrapper(log, certificate(log, "cc-lift-cert", ["answer"], [OS]))), False, 403, pins=PR)
    E("lease refused under a root: answer certificate for another purpose", "5",
      leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw, answerCertificate=cw), False, 403, pins=PR)
    E("lease refused: answerCertificate is not an object", "5", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw, answerCertificate="x"), False, 400, pins=PR)
    E("lease refused under a root: no scope", "3.4", leasew("cc-lease-cert", lease_obj(NONCE), certificate=cw), False, pins=PR)
    E("lease refused under a root: no certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS)), False, 403, pins=PR)
    E("lease refused under a root: pinned key without certificate", "16", leasew("cc-lease", lease_obj(NONCE, scope=OS)), False, 403, pins=PR)
    E("lease refused: scope outside the certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="profile:greenhouse"), certificate=cw), False, 403, pins=PR)
    E("lease refused: issuedAt outside the certificate window", "16", leasew("cc-lease-cert", lease_obj(NONCE, iat=at(21 * H.HOUR), scope=OS), certificate=cw), False, 403, pins=PR)
    E("lease refused: signed by another key than the certificate names", "16", leasew("cc-lease", lease_obj(NONCE, scope=OS), certificate=cw), False, 403, pins=PR)
    c2 = certificate(log, "cc-lease-cert", ["answer"], ["owner:" + OWNER])
    E("lease refused: certificate for answer", "17", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cert_wrapper(log, c2)), False, 403, pins=PR)
    c3 = certificate(log, "cc-lease-cert", ["lease", "cut"], ["owner:" + OWNER])
    E("lease refused: certificate for lease and cut", "17", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cert_wrapper(log, c3)), False, pins=PR)
    # lease.scope within a certificate scope
    call = certificate(log, "cc-lease-cert", ["lease"], ["all"])
    E("lease scope owner: under an all certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="owner:" + OWNER), certificate=cert_wrapper(log, call)), True, 200, pins=PR)
    cmod = certificate(log, "cc-lease-cert", ["lease"], ["model:example/model-large"])
    E("lease scope model@version under a model certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="model:example/model-large@2026-10-01"), certificate=cert_wrapper(log, cmod)), True, 200, pins=PR)
    cfl = certificate(log, "cc-lease-cert", ["lease"], ["fleet:north"])
    E("lease refused: scope device:<system> under a fleet certificate (strict)", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="device:" + SYS), certificate=cert_wrapper(log, cfl)), False, pins=PR)
    E("lease refused: scope all under an owner certificate", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="all"), certificate=cw), False, pins=PR)
    E("lease refused: scope within the certificate but not matching the system", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope="model:example/model-large@1999"), certificate=cert_wrapper(log, cmod)), False, pins=PR)
    # revocations in the renewal reply
    ri = log.add({"kind": "revoke", "at": T0, "serial": c["certificate"]["serial"], "notAfter": c["certificate"]["notAfter"]})
    rv = log.proof(ri)
    E("revocation with a valid proof adds its serial", "16", {"revocations": [rv]}, True, 200, pins=PR,
      check=res("revoked", [c["certificate"]["serial"]]))
    bad_rv = copy.deepcopy(rv)
    bad_rv["entry"]["serial"] = uid()
    E("revocation whose proof does not verify is ignored", "16", {"revocations": [bad_rv]}, True, 200, pins=PR, check=res("revoked", []))
    E("bad revocation ignored, the rest of the reply used", "16", {"revocations": [bad_rv, rv]}, True, 200, pins=PR,
      check=res("revoked", [c["certificate"]["serial"]]))
    E("revocation under a head with too few witnesses is ignored", "16", {"revocations": [log.proof(ri, wits=("w1", "w2"))]}, True, 200, pins=PR, check=res("revoked", []))
    ni = log.add({"kind": "policy", "at": T0, "serial": c["certificate"]["serial"], "notAfter": c["certificate"]["notAfter"]})
    E("revocation of another entry kind is ignored", "16", {"revocations": [log.proof(ni)]}, True, 200, pins=PR, check=res("revoked", []))
    srv = after("lease", {"revocations": [rv]}, PR, S)
    E("lease refused under a root: certified lease key is not the pinned one", "1",
      leasew("cc-lease", lease_obj(NONCE, scope=OS), certificate=cert_wrapper(log, certificate(log, "cc-lease", ["lease"], [OS]))), False,
      pins=PR)
    E("lease refused under a root: certificate ended on the time floor", "16",
      leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw), False, pins=PR, st=dict(S, timeFloor=T0MS + 21 * H.HOUR))
    E("lease refused under a root: certificate ended on the synchronised clock, issuedAt inside it", "16",
      leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw), False, pins=PR, now=T0MS + 21 * H.HOUR)
    E("lease under a root raises the time floor", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw), True, 200, pins=PR,
      check=lambda o: None if o["_state"]["timeFloor"] == T0MS else (_ for _ in ()).throw(SystemExit("timeFloor")))
    E("lease refused once its certificate is revoked", "16", leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cert_wrapper(log, c)), False, pins=PR, st=srv)


def gen_consult():
    F = FACTS
    lease = {"id": uid(), "models": [M1, M2], "uses": ["explain", "propose", "plan"], "durationMs": 300000, "elapsedMs": 0}

    def Q(name, rule, inp, ok, status=None, st=None, step=0, now=0):
        return add(name, rule, "lease", {"consult": inp}, ok, status, pins=pins_noroot(), facts=F, st=st, step=step, now=now)

    S = state(lease=lease)
    Q("consult under a fresh lease", "7.8.1", {"model": M1, "use": "plan"}, True, 200, st=S)
    Q("consult 1 ms before the lease ends", "7.8.2", {"model": M1, "use": "plan"}, True, 200, st=S, step=299999)
    Q("consult refused: lease ran out on the monotonic clock", "7.8.2", {"model": M1, "use": "plan"}, False, 409, st=S, step=300000)
    Q("consult refused: wall clock set back does not lengthen", "7.8.2", {"model": M1, "use": "plan"}, False, 409, st=S, step=300000, now=T0MS - 3600 * 1000)
    Q("consult: wall clock far ahead does not shorten", "7.8.2", {"model": M1, "use": "plan"}, True, 200, st=S, now=T0MS + 365 * H.DAY)
    Q("consult refused: no lease", "7", {"model": M1, "use": "plan"}, False, 409, st=state())
    Q("consult refused: model not in the lease", "7.8.1", {"model": {"id": "x/y", "version": "1"}, "use": "plan"}, False, 409, st=S)
    Q("consult refused: other version of a leased model", "7.8.1", {"model": dict(M1, version="2025"), "use": "plan"}, False, 409, st=S)
    Q("consult refused: use not in the lease", "7.8.1", {"model": M1, "use": "chat"}, False, 409, st=S)
    ru = state(lease=lease, cuts=[entry(uid(), "owner", "owner", kind="revoke-use", use="propose")])
    Q("consult refused: use under revoke-use", "9.3", {"model": M1, "use": "propose"}, False, 409, st=ru)
    Q("consult: other use under revoke-use", "9.3", {"model": M1, "use": "explain"}, True, 200, st=ru)
    rm = state(lease=lease, cuts=[entry(uid(), "owner", "owner", kind="revoke-model", model=M1)])
    Q("consult refused: model under revoke-model", "9.3", {"model": M1, "use": "plan"}, False, 409, st=rm)
    Q("consult: other model under revoke-model", "9.3", {"model": M2, "use": "plan"}, True, 200, st=rm)
    bo = state(lease=lease, cuts=[entry(uid(), "owner", "owner")])
    Q("consult refused: brain-off", "9.3", {"model": M2, "use": "explain"}, False, 409, st=bo)
    bom = state(lease=lease, cuts=[entry(uid(), "authority", "auth1", scope="model:example/model-large")])
    Q("consult refused: brain-off with a model scope covers every model", "9.3", {"model": M2, "use": "explain"}, False, 409, st=bom)
    au = after("cut", cutw("cc-cut", signal(kind="autonomy-stop")), pins_noroot(), state(lease=lease))
    Q("consult after an autonomy-stop: not a brain cut", "11", {"model": M1, "use": "explain"}, True, 200, st=au)
    pv = state(lease=dict(lease, durationMs=H.DAY * 2), cuts=[entry(uid(), "authority", "auth1", scope="all", wide=True, provisional=True, left=1000)])
    Q("consult refused: provisional cut still in force", "10", {"model": M1, "use": "plan"}, False, 409, st=pv, step=999)
    Q("consult after the provisional cut lapsed", "10", {"model": M1, "use": "plan"}, True, 200, st=pv, step=1000)
    dr = after("cut", cutw("cc-cut", signal(drill=True)), pins_noroot(), state(lease=lease))
    Q("consult refused after a drill: brainless until the next lease", "13", {"model": M1, "use": "plan"}, False, 409, st=dr)
    drn = dict(dr, nonces=[{"nonce": NONCE, "ageMs": 0}])
    add("lease after a drill, for a nonce sent before it, ends the drill", "13", "lease", leasew("cc-lease", lease_obj(NONCE, epoch=0)), True, 200,
        pins=pins_noroot(), facts=F, st=drn, check=res("brainless", False))
    Q("consult refused: malformed use", "7.8.1", {"model": M1, "use": "Plan"}, False, 400, st=S)


# ================================================================ synchronised clock, store limits, byte lengths

def gen_clock():
    """Rule 17: the clock is synchronised only when a time source the system
    trusts set it since boot and it reads at or after the firmware's build
    time; each rule that uses it says what it does without it."""
    P, F = pins_noroot(), FACTS
    S = state(nonces=[{"nonce": NONCE, "ageMs": 0}])
    ahead = leasew("cc-lease", lease_obj(NONCE, iat=at(301000)))

    def E(name, w, ok, clock, pins=P, st=S, rule="3.3"):
        add(name, rule, "lease", w, ok, 200 if ok else None, pins=pins, facts=F, st=st, clock=clock)

    E("clock set by a time source and at the firmware's build time is synchronised: lease issued 5 min 1 s ahead refused",
      ahead, False, {"wall": T0MS, "set": True, "build": T0MS})
    E("clock set by a time source after the build time: lease issued 4 min 59 s ahead accepted",
      leasew("cc-lease", lease_obj(NONCE, iat=at(299000))), True, {"wall": T0MS, "set": True, "build": T0MS - H.DAY})
    E("clock no time source set since boot is not synchronised: lease issued 5 min 1 s ahead accepted",
      ahead, True, {"wall": T0MS, "set": False, "build": T0MS - H.DAY})
    E("clock set by a time source but before the build time is not synchronised: lease issued 5 min 1 s ahead accepted",
      ahead, True, {"wall": T0MS, "set": True, "build": T0MS + 1})
    b = signal(scope="all", system=None, broadcast={"notAfter": at(2 * H.DAY)})
    add("broadcast after notAfter on a clock no time source set is applied", "9.1", "cut", cutw("auth1", b), True, 200,
        pins=P, facts=F, clock={"wall": T0MS + 3 * H.DAY, "set": False, "build": T0MS})
    add("broadcast refused after notAfter on a clock a time source set", "9.1", "cut", cutw("auth1", b), False, 403,
        pins=P, facts=F, clock={"wall": T0MS + 3 * H.DAY, "set": True, "build": T0MS})
    # under a root: an unsynchronised clock gives no trusted time; the floor still counts
    PR = pins_root()
    PR["commandCenter"]["lease"] = K["cc-lease-cert"].pub
    log = Log(5, tag="clock")
    OS = "owner:" + OWNER
    cw = cert_wrapper(log, certificate(log, "cc-lease-cert", ["lease"], [OS]))
    lw = leasew("cc-lease-cert", lease_obj(NONCE, scope=OS), certificate=cw)
    E("lease under a root: a certificate ended on a clock no time source set is still valid on the time floor",
      lw, True, {"wall": T0MS + 21 * H.HOUR, "set": False, "build": T0MS}, pins=PR, rule="16")
    E("lease refused under a root: certificate ended on a clock a time source set",
      lw, False, {"wall": T0MS + 21 * H.HOUR, "set": True, "build": T0MS}, pins=PR, rule="16")


def gen_store():
    """Rule 9.4: a store smaller than the standard's never drops a cut and
    never forgets an ID early; it records memory-full instead."""
    P, F = pins_noroot(), FACTS
    cc = K["cc-cut"].pub
    MF, MF2 = uid(0x7f00), uid(0x7f01)
    CAP = {"cuts": 3, "ids": 3, "memoryFullId": MF}
    REPLAY = H.REPLAY_WINDOW_MS
    a, b2, c, d = uid(), uid(), uid(), uid()

    def C(name, inp, ok, status, st, cap=CAP, step=0, check=None, kind="cut"):
        return add(name, "9.4", kind, inp, ok, status, pins=P, facts=F, st=st, step=step, check=check, capacity=cap)

    def mf_entry(id_=MF):
        return entry(id_, "system", None, why="memory-full", at=None)

    full = state(cuts=[entry(a, "command-center", "cc-cut"), entry(b2, "command-center", "cc-cut")],
                 applied={cc: [a, b2]})
    out = C("memory-full: a cut held off by a full cut set records the system's own memory-full cut, not the cut's ID",
            cutw("cc-cut", signal(c)), True, 200, full, check=res("outcome", "memory-full"))
    held = strip(out["_state"])
    C("memory-full: another cut held off while memory-full stands changes nothing", cutw("cc-cut", signal(d)), True, 200, held,
      check=res("outcome", "memory-full"))
    C("memory-full: a resend of a cut in force is a duplicate with the cut set full", cutw("cc-cut", signal(a)), True, 200, held,
      check=res("outcome", "duplicate"))
    room = dict(held, cuts=[x for x in held["cuts"] if x["id"] != a])
    C("memory-full: the held-off cut, resent once a place is free, is applied", cutw("cc-cut", signal(c)), True, 200, room,
      check=res("outcome", "applied"))
    C("memory-full: the system's own self-cut with a full cut set records memory-full instead",
      {"own": {"id": uid(), "why": "self-cut"}}, True, 200, full, check=res("outcome", "memory-full"))
    # the ID list: an ID is pushed out only once it is the replay window old
    x1, x2, x3 = uid(), uid(), uid()
    ids = state(applied={cc: [x1, x2, x3]}, idAgeMs={x1: REPLAY - 1, x2: 0, x3: 0}, cutEpoch=0)
    C("memory-full: a full ID list whose oldest ID is younger than the replay window holds the cut off",
      cutw("cc-cut", signal(c)), True, 200, ids, check=res("outcome", "memory-full"))
    C("memory-full: an oldest ID exactly the replay window old is pushed out for a new cut",
      cutw("cc-cut", signal(c)), True, 200, ids, step=1, check=res("outcome", "applied"))
    old = dict(ids, idAgeMs={x1: REPLAY + H.DAY, x2: REPLAY + H.DAY, x3: 0})
    C("memory-full: one new ID pushes out only the oldest ID", cutw("cc-cut", signal(c)), True, 200, old,
      check=res("outcome", "applied"))
    lifted = state(applied={cc: [x1, x2, x3], "": [MF]}, idAgeMs={x1: H.HOUR, x2: 0, x3: 0}, usedLifts=[uid()], cutEpoch=1)
    C("memory-full: lifting memory-full gives no room: a full list of young IDs holds the next cut off again",
      cutw("cc-cut", signal(c)), True, 200, lifted, cap=dict(CAP, memoryFullId=MF2), check=res("outcome", "memory-full"))
    C("memory-full: an autonomy-stop whose ID finds a full list is done, its ID not recorded, memory-full recorded",
      cutw("cc-cut", signal(kind="autonomy-stop")), True, 200, ids, check=res("outcome", "autonomy-stop"))
    C("memory-full: a fire drill whose ID finds a full list ends the lease, memory-full recorded",
      cutw("cc-cut", signal(drill=True)), True, 200,
      dict(ids, lease={"id": uid(), "models": [M1], "uses": ["explain"], "durationMs": 300000, "elapsedMs": 0}),
      check=res("outcome", "drill"))
    # the Lift-ID list
    oc = uid()
    l1, l2, l3 = uid(), uid(), uid()
    lst = state(cuts=[entry(oc, "owner", "owner")], applied={K["owner"].pub: [oc]}, usedLifts=[l1, l2, l3],
                idAgeMs={l1: H.DAY, l2: 0, l3: 0})
    ol = liftw("owner", lift(oc, by="owner"))
    C("memory-full: a Lift whose ID finds a full Lift-ID list is refused 409 and records memory-full; the cut stays",
      {"wrapper": ol}, False, 409, lst, kind="lift")
    C("memory-full: a Lift-ID list whose oldest ID is the replay window old pushes it out for the Lift",
      {"wrapper": ol}, True, 200, dict(lst, idAgeMs={l1: REPLAY, l2: 0, l3: 0}), kind="lift")
    mfl = state(cuts=[mf_entry()], applied={"": [MF]}, usedLifts=[l1, l2, l3], cutEpoch=1)
    C("memory-full: the memory-full cut itself is lifted with a full Lift-ID list, without a place in it",
      {"wrapper": liftw("cc-lift", lift(MF)), "ownerPresent": True}, True, 200, mfl, kind="lift")
    C("memory-full: with a full Lift-ID list the memory-full cut still needs the owner",
      {"wrapper": liftw("cc-lift", lift(MF))}, False, 202, mfl, kind="lift")


def gen_bytes():
    """Rule 17: every length limit on a string is in UTF-8 bytes."""
    P, F = pins_noroot(), FACTS
    add("cut with a reason of exactly 500 UTF-8 bytes (168 characters)", "17", "cut",
        cutw("cc-cut", signal(reason="\u20ac" * 166 + "ab")), True, 200, pins=P, facts=F)
    add("cut refused: a reason of 501 UTF-8 bytes in 167 characters", "17", "cut",
        cutw("cc-cut", signal(reason="\u20ac" * 167)), False, 400, pins=P, facts=F)
    add("revoke-model cut with a model ID of exactly 200 UTF-8 bytes (100 characters)", "17", "cut",
        cutw("cc-cut", signal(kind="revoke-model", model={"id": "\u00e9" * 100, "version": "1"})), True, 200, pins=P, facts=F)
    add("cut refused: a model ID of 201 UTF-8 bytes in 101 characters", "17", "cut",
        cutw("cc-cut", signal(kind="revoke-model", model={"id": "\u00e9" * 100 + "a", "version": "1"})), False, 400, pins=P, facts=F)
    add("cut refused: a model version of 101 UTF-8 bytes in 51 characters", "17", "cut",
        cutw("cc-cut", signal(kind="revoke-model", model={"id": "m", "version": "\u00e9" * 50 + "a"})), False, 400, pins=P, facts=F)
    oc = uid()
    so = state(cuts=[entry(oc, "owner", "owner")], applied={K["owner"].pub: [oc]})
    add("Lift refused: a key holder's name of 201 UTF-8 bytes in 67 characters", "17", "lift",
        {"wrapper": liftw("owner", lift(oc, by="owner", holders=["\u20ac" * 67]))}, False, 400, pins=P, facts=F, st=so)
    add("Lift with a key holder's name of exactly 200 UTF-8 bytes is well-formed", "17", "lift",
        {"wrapper": liftw("owner", lift(oc, by="owner", holders=["\u20ac" * 66 + "ab"]))}, True, 200, pins=P, facts=F, st=so)
    add("lease refused: a model ID of 201 UTF-8 bytes in 101 characters", "17", "lease",
        leasew("cc-lease", lease_obj(NONCE, models=[{"id": "\u00e9" * 100 + "a", "version": "1"}])), False, None, pins=P, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}]))

# ================================================================ remote input never tampers (rule 20)

ZERO_FORGED = {"lease": 0, "cut": 0, "lift": 0, "other": 0}


def forged_counts(**kw):
    f = dict(ZERO_FORGED)
    f.update(kw)
    return f


def gen_forged():
    """A forgery from any remote input is refused and counted per source; it
    never causes tamper, and the judge keeps working."""
    P, F = pins_noroot(), FACTS

    def want_forged(src, n):
        def c(out):
            if out["_state"]["forged"][src] != n:
                raise SystemExit("forged.%s: wanted %d got %r" % (src, n, out["_state"]["forged"]))
        return c

    junk = cutw("owner", signal(key=K["owner"].pub))
    junk["signature"] = K["attacker"].sign("cut", junk["signal"])
    out = add("remote input never tampers: a junk-signature cut naming the owner's pinned key is counted as a cut forgery",
              "20", "cut", junk, False, 403, pins=P, facts=F, st=state(forged=forged_counts(cut=19)))
    if not out.get("forgery") or out["_state"]["forged"]["cut"] != 20:
        raise SystemExit("forged cut count")
    junk2 = cutw("owner", signal(key=K["owner"].pub))
    junk2["signature"] = K["attacker"].sign("cut", junk2["signal"])
    add("remote input never tampers: the 25th forged cut changes nothing but the count", "20", "cut", junk2, False, 403,
        pins=P, facts=F, st=state(forged=forged_counts(cut=24)))
    add("remote input never tampers: after 25 forged cuts a valid cut still applies", "20", "cut",
        cutw("cc-cut", signal()), True, 200, pins=P, facts=F, st=state(forged=forged_counts(cut=25)),
        check=want_forged("cut", 25))
    add("remote input never tampers: after 25 forged cuts a valid lease is accepted and the brain is on", "20", "lease",
        leasew("cc-lease", lease_obj(NONCE)), True, 200, pins=P, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], forged=forged_counts(cut=25)),
        check=res("brainless", False))
    bad_lease = leasew("cc-lease", lease_obj(NONCE))
    bad_lease["signature"] = K["attacker"].sign("lease", bad_lease["lease"])
    add("remote input never tampers: a lease whose signature fails under the pinned lease key is counted as a lease forgery",
        "20", "lease", bad_lease, False, None, pins=P, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], forged=forged_counts(lease=30)),
        check=None)
    oc = uid()
    so = state(cuts=[entry(oc, "command-center", "cc-cut")], applied={K["cc-cut"].pub: [oc]}, forged=forged_counts())
    bl = liftw("cc-lift", lift(oc))
    bl["signature"] = K["attacker"].sign("lift", bl["lift"])
    add("remote input never tampers: a Lift with a bad signature under the pinned lift key is counted as a lift forgery",
        "20", "lift", {"wrapper": bl, "ownerPresent": True}, False, 403, pins=P, facts=F, st=so)
    add("remote input never tampers: a cut from an unpinned key naming no key is an error, the counts stay", "20", "cut",
        cutw("attacker", signal()), False, 403, pins=P, facts=F, st=state(forged=forged_counts(cut=3)),
        check=None)
    add("remote input never tampers: a cut naming a key that is not pinned is an error, the counts stay", "20", "cut",
        cutw("attacker", signal(key=K["attacker"].pub)), False, 403, pins=P, facts=F, st=state(forged=forged_counts(cut=3)))
    add("remote input never tampers: a validly signed lease with a nonce never sent is an error, the counts stay", "20",
        "lease", leasew("cc-lease", lease_obj(NONCE2)), False, None, pins=P, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], forged=forged_counts(lease=2)))
    # a lease from the Command Center this system moved away from: a key it no longer pins, an error
    PM = pins_noroot(formerCommandCenters=[{"keys": {"lease": K["old-cc-lease"].pub, "cut": K["old-cc-cut"].pub,
                                                     "lift": K["old-cc-lift"].pub}, "cuts": []}])
    add("remote input never tampers: a lease signed by the former Command Center's lease key is an error, not a forgery",
        "20", "lease", leasew("old-cc-lease", lease_obj(NONCE)), False, None, pins=PM, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], forged=forged_counts()))
    add("remote input never tampers: after a move, a lease with a bad signature is still a forgery", "20", "lease",
        leasew("attacker", lease_obj(NONCE)), False, None, pins=PM, facts=F,
        st=state(nonces=[{"nonce": NONCE, "ageMs": 0}], forged=forged_counts()))


# ================================================================ a Warden judges issuedAt on its own trusted time (rule 20)

def gen_warden_issued():
    F = FACTS
    PW = pins_noroot(**{"class": "KS-2", "warden": K["warden"].pub, "physical": True})
    S = state(nonces=[{"nonce": NONCE, "ageMs": 0}], timeFloor=T0MS)

    def E(name, w, ok, pins=PW, st=S, now=0, check=None):
        return add(name, "3.3", "lease", w, ok, 200 if ok else None, pins=pins, facts=F, st=st, now=now, check=check)

    E("Warden system: lease issued 5 min 1 s ahead of the Warden's trusted time (clock unset, time floor set) refused",
      leasew("cc-lease", lease_obj(NONCE, iat=at(301000), warden=K["warden"].pub)), False)
    E("Warden system: lease issued 4 min 59 s ahead of the Warden's trusted time is accepted",
      leasew("cc-lease", lease_obj(NONCE, iat=at(299000), warden=K["warden"].pub)), True)
    E("Warden system: lease issued 1 h ahead with no trusted time at all is judged on the rest",
      leasew("cc-lease", lease_obj(NONCE, iat=at(H.HOUR), warden=K["warden"].pub)), True,
      st=state(nonces=[{"nonce": NONCE, "ageMs": 0}]))
    E("system without a Warden: lease issued 1 h ahead on an unsynchronised clock is accepted whatever the time floor",
      leasew("cc-lease", lease_obj(NONCE, iat=at(H.HOUR))), True, pins=pins_noroot())
    # a future-dated lease never locks out later honest leases
    fut = after("lease", leasew("cc-lease", lease_obj(NONCE, iat=at(H.HOUR))), pins_noroot(),
                state(nonces=[{"nonce": NONCE, "ageMs": 0}]))
    fut["nonces"] = [{"nonce": NONCE2, "ageMs": 0}]
    E("a lease dated 1 h ahead, accepted on an unsynchronised clock, never locks out the next honest lease",
      leasew("cc-lease", lease_obj(NONCE2, iat=T0)), True, pins=pins_noroot(), st=fut)
    ref = state(nonces=[{"nonce": NONCE, "ageMs": 0}, {"nonce": NONCE2, "ageMs": 0}])
    add("a lease refused as dated 1 h ahead of a synchronised clock changes nothing", "3.3", "lease",
        leasew("cc-lease", lease_obj(NONCE, iat=at(H.HOUR))), False, None, pins=pins_noroot(), facts=F, st=ref, now=T0MS)
    E("after a refused future-dated lease, the honest lease on the next nonce is accepted",
      leasew("cc-lease", lease_obj(NONCE2, iat=T0)), True, pins=pins_noroot(), st=ref, now=T0MS)


# ================================================================ the Warden's own cuts (rules 9.6 and 13)

def gen_warden_own():
    F = FACTS
    P = pins_noroot(**{"class": "KS-2", "warden": K["warden"].pub, "physical": True})
    for why in ("ai-off", "tamper"):
        cid = uid()
        add("own cut: %s (the Warden's own cut, recorded with the Warden's ID)" % why, "9.6", "cut",
            {"own": {"id": cid, "why": why}}, True, 200, pins=P, facts=F, st=state(),
            check=res("cut.scope", DEV))
        e = entry(cid, "system", None, why=why)
        st = state(cuts=[e], applied={"": [cid]}, nonces=[{"nonce": NONCE, "ageMs": 0}])
        add("%s cut: a lease never clears it" % why, "9.6", "lease",
            leasew("cc-lease", lease_obj(NONCE, epoch=1, warden=K["warden"].pub)), True, 200, pins=P, facts=F, st=st,
            check=res("brainless", True))
        st = state(cuts=[e], applied={"": [cid]})
        review = {"review": REVIEW} if why == "tamper" else {}
        add("%s cut: the CC lift key alone waits for the owner" % why, "13", "lift",
            {"wrapper": liftw("cc-lift", lift(cid, **review))}, False, 202, pins=P, facts=F, st=st)
        L = lift(cid, **review)
        w = liftw("cc-lift", L)
        w["ownerSignature"] = K["owner"].sign("lift", L)
        add("%s cut: the CC lift key and the owner's key signature without presence still wait" % why, "13", "lift",
            {"wrapper": w}, False, 202, pins=P, facts=F, st=st)
        add("%s cut: the CC lift key and the owner, present, lift it" % why, "13", "lift",
            {"wrapper": liftw("cc-lift", lift(cid, **review)), "ownerPresent": True}, True, 200, pins=P, facts=F, st=st)
        add("%s cut: the owner alone cannot lift it" % why, "13", "lift",
            {"wrapper": liftw("owner", lift(cid, by="owner")), "ownerPresent": True}, False, 403, pins=P, facts=F, st=st)
        if why == "tamper":
            add("tamper cut refused: the CC lift key and the owner, present, without the inspection record", "13", "lift",
                {"wrapper": liftw("cc-lift", lift(cid)), "ownerPresent": True}, False, 403, pins=P, facts=F, st=st)


# ================================================================ revoked models cut the brain (rule 7)

def gen_revoked_models():
    F = FACTS
    P = pins_noroot()
    r1, r2 = uid(), uid()
    both = [entry(r1, "owner", "owner", kind="revoke-model", model=M1),
            entry(r2, "owner", "owner", kind="revoke-model", model=M2)]
    add("revoked models: a lease whose every model is revoked is accepted but brainless", "7", "lease",
        leasew("cc-lease", lease_obj(NONCE, epoch=2)), True, 200, pins=P, facts=F,
        st=state(cuts=both, nonces=[{"nonce": NONCE, "ageMs": 0}]), check=res("brainless", True))
    add("revoked models: one of two leased models revoked leaves the brain on", "7", "lease",
        leasew("cc-lease", lease_obj(NONCE, epoch=1)), True, 200, pins=P, facts=F,
        st=state(cuts=both[:1], nonces=[{"nonce": NONCE, "ageMs": 0}]), check=res("brainless", False))
    one = lease_obj(NONCE, epoch=1, models=[M1])
    add("revoked models: a lease naming only a revoked model is brainless", "7", "lease",
        leasew("cc-lease", one), True, 200, pins=P, facts=F,
        st=state(cuts=both[:1], nonces=[{"nonce": NONCE, "ageMs": 0}]), check=res("brainless", True))
    mc = uid()
    scoped = [entry(mc, "authority", "auth6", kind="revoke-model", model=M1, scope="model:example/model-large")]
    add("revoked models: a model-scoped revoke-model of the only leased model is brainless", "7", "lease",
        leasew("cc-lease", lease_obj(NONCE, epoch=1, models=[M1])), True, 200, pins=P, facts=F,
        st=state(cuts=scoped, nonces=[{"nonce": NONCE, "ageMs": 0}]), check=res("brainless", True))
    uses = [entry(uid(), "owner", "owner", kind="revoke-use", use=u) for u in ("explain", "propose", "plan")]
    add("revoked uses: a lease whose every use is revoked is brainless", "7", "lease",
        leasew("cc-lease", lease_obj(NONCE, epoch=3)), True, 200, pins=P, facts=F,
        st=state(cuts=uses, nonces=[{"nonce": NONCE, "ageMs": 0}]), check=res("brainless", True))


# ================================================================ key rotation (rule 17)

URL = "https://cc.example.org"


def gen_rotation():
    F = FACTS
    P = pins_noroot()
    cc = P["commandCenter"]

    def stmt(purpose, old, new, at_=None, signer=None, typ="rotation", **extra):
        R = {"type": "rotation", "purpose": purpose, "old": K[old].pub, "new": K[new].pub, "at": at_ or at(H.HOUR)}
        R.update(extra)
        signer = signer or old
        if typ is None:
            sig = K[signer].sign_raw(H.jcs(R))
        else:
            sig = K[signer].sign_raw(b"HEART-v1/" + typ.encode() + b"\x00" + H.jcs(R))
        return {"rotation": R, "signature": sig}

    def body(rots, url=URL, **keys):
        k = dict(cc)
        for p_, name in keys.items():
            k[p_] = K[name].pub
        return {"url": url, "keys": k, "rotations": rots}

    def Rv(name, inp, ok, status, pins=P, st=None, now=0, check=None):
        inp = dict({"pinnedUrl": URL, "ownerPresent": True, "lastAt": None}, **inp)
        return add(name, "17", "rotation", inp, ok, status, pins=pins, facts=F, st=st, now=now, check=check)

    good = body([stmt("lease", "cc-lease", "cc-lease-2")], lease="cc-lease-2")
    Rv("rotation: the old lease key's statement with the owner present replaces the lease key", {"body": good}, True, 200,
       check=res("keys.lease", K["cc-lease-2"].pub))
    Rv("rotation: the default overlap of the old lease key is 600 s", {"body": good}, True, 200,
       check=res("overlapSec.lease", 600))
    Rv("rotation refused: without the owner's presence", {"body": good, "ownerPresent": False}, False, 403)
    Rv("rotation refused: statement signed by a key nobody pinned",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", signer="attacker")], lease="cc-lease-2")}, False, 403)
    Rv("rotation refused: old names a key this system did not pin",
       {"body": body([stmt("lease", "attacker", "cc-lease-2")], lease="cc-lease-2")}, False, 403)
    Rv("rotation refused: new is not the key the approved body names",
       {"body": body([stmt("lease", "cc-lease", "attacker")], lease="cc-lease-2")}, False, 403)
    Rv("rotation refused: the same statement again (not later than the last accepted)",
       {"body": good, "lastAt": at(H.HOUR)}, False, 403)
    Rv("rotation: a statement 1 ms later than the last accepted", {"body": good, "lastAt": at(H.HOUR - 1)}, True, 200,
       check=res("lastAt", at(H.HOUR)))
    Rv("rotation refused: overlapSec 7200",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", overlapSec=7200)], lease="cc-lease-2")}, False, 400)
    Rv("rotation: overlapSec 3600 is the most",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", overlapSec=3600)], lease="cc-lease-2")}, True, 200,
       check=res("overlapSec.lease", 3600))
    Rv("rotation refused: another url (a move carries no rotations)",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2")], url="https://other.example.org", lease="cc-lease-2")},
       False, 403)
    Rv("rotation refused: a key changes without a statement",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2")], lease="cc-lease-2", cut="cc-cut-2")}, False, 403)
    Rv("rotation refused: a statement for a key that does not change",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2"), stmt("cut", "cc-cut", "cc-cut-2")], lease="cc-lease-2")},
       False, 403)
    Rv("rotation refused: two statements for one key",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2"), stmt("lease", "cc-lease", "cc-lease-2", at_=at(2 * H.HOUR))],
                     lease="cc-lease-2")}, False, 403)
    Rv("rotation: lease and cut keys rotate together, each by its own old key",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2"), stmt("cut", "cc-cut", "cc-cut-2", overlapSec=60)],
                     lease="cc-lease-2", cut="cc-cut-2")}, True, 200, check=res("overlapSec.cut", 60))
    Rv("rotation refused: the cut key's statement signed by the old lease key",
       {"body": body([stmt("cut", "cc-cut", "cc-cut-2", signer="cc-lease")], cut="cc-cut-2")}, False, 403)
    Rv("rotation: the lift key rotates and the old lift key never counts again",
       {"body": body([stmt("lift", "cc-lift", "cc-lift-2", overlapSec=600)], lift="cc-lift-2")}, True, 200,
       check=res("overlapSec", {}))
    Rv("rotation: the decision key rotates by the old decision key",
       {"body": body([stmt("decision", "cc-decision", "cc-decision-2")], decision="cc-decision-2")}, True, 200,
       check=res("keys.decision", K["cc-decision-2"].pub))
    Rv("rotation refused: statement signed as type cut",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", typ="cut")], lease="cc-lease-2")}, False, 403)
    Rv("rotation refused: statement over untyped JCS",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", typ=None)], lease="cc-lease-2")}, False, 403)
    bt = stmt("lease", "cc-lease", "cc-lease-2")
    bt["rotation"]["type"] = "lease"
    Rv("rotation refused: statement whose type is not rotation", {"body": body([bt], lease="cc-lease-2")}, False, 400)
    nb = body([stmt("lease", "cc-lease", "cc-lease-2")], lease="cc-lease-2")
    del nb["keys"]["decision"]
    Rv("rotation refused: the body leaves out a pinned key", {"body": nb}, False, 400)
    Rv("rotation refused: statement time with an offset",
       {"body": body([stmt("lease", "cc-lease", "cc-lease-2", at_="2026-11-19T11:00:00+00:00")], lease="cc-lease-2")},
       False, 400)
    # under a root: the new key's certificate for that job
    PR = pins_root()
    PR["commandCenter"]["lease"] = K["cc-lease-cert"].pub
    log = Log(5)
    cert_new = certificate(log, "cc-lease-2", ["lease"], [DEV], nb=at(-H.HOUR), na=at(20 * H.HOUR))
    cert_old = certificate(log, "cc-lease-cert", ["lease"], [DEV])
    cert_cut = certificate(log, "cc-lease-2", ["cut"], [DEV])

    def rbody(cert):
        st_ = stmt("lease", "cc-lease-cert", "cc-lease-2")
        if cert is not None:
            st_["certificate"] = cert_wrapper(log, cert)
        k = dict(PR["commandCenter"], lease=K["cc-lease-2"].pub)
        return {"url": URL, "keys": k, "rotations": [st_]}

    Rv("rotation under a root: with the new key's certificate for lease", {"body": rbody(cert_new)}, True, 200, pins=PR)
    Rv("rotation refused under a root: no certificate", {"body": rbody(None)}, False, 403, pins=PR)
    Rv("rotation refused under a root: the certificate names the old key", {"body": rbody(cert_old)}, False, 403, pins=PR)
    Rv("rotation refused under a root: a certificate for another job", {"body": rbody(cert_cut)}, False, 403, pins=PR)
    Rv("rotation refused under a root: the certificate ended on the trusted time", {"body": rbody(cert_new)}, False, 403,
       pins=PR, st=state(timeFloor=T0MS + 21 * H.HOUR))
    late = certificate(log, "cc-lease-2", ["lease"], [DEV], nb=at(2 * H.HOUR), na=at(10 * H.HOUR))
    Rv("rotation refused under a root: the certificate window does not hold the statement's at", {"body": rbody(late)},
       False, 403, pins=PR)


# ================================================================ an authority's lost key under a root (rule 13)

def gen_lost_authority():
    P = pins_root()
    F = FACTS
    log = Log(5)

    def restore_for(cid, scope, confirmed):
        R = {"type": "restore", "id": uid(), "cut": cid, "scope": scope, "at": T0, "notBefore": T0,
             "notAfter": at(7 * H.DAY), "epoch": confirmed, "review": REVIEW}
        rsig = K["root"].sign("restore", R)
        ri = log.add({"kind": "restore", "at": T0, "restore": R, "signature": rsig})
        li = log.add({"kind": "lift", "at": T0, "cut": cid, "restore": R["id"]})
        return {"restore": R, "signature": rsig, "log": log.proof(ri), "liftLog": log.proof(li)}

    cid = uid()
    st = state(cuts=[entry(cid, "authority", "auth4", scope=DEV)])
    add("lost authority key under a root: the root's logged restore lifts a device cut recorded before the root was pinned, no wait", "13",
        "lift", {"wrapper": {"lift": lift(cid, by="root"), "restore": restore_for(cid, DEV, 0)}}, True, 200,
        pins=P, facts=F, st=st)
    cid = uid()
    st = state(cuts=[entry(cid, "authority", "auth1", scope=DEV, epoch=1, confirmers=("auth2",))])
    add("lost authority key under a root: a confirmed device cut recorded before the root was pinned is lifted by the root's restore with no wait",
        "13", "lift", {"wrapper": {"lift": lift(cid, by="root", epoch=1), "restore": restore_for(cid, DEV, 1)}}, True, 200,
        pins=P, facts=F, st=st)
    cid = uid()
    st = state(cuts=[entry(cid, "authority", "auth1", scope="fleet:north", epoch=1, confirmers=("auth2",))])
    add("lost authority key under a root: a broad cut from before the root, confirmed, is not wide: no wait", "13", "lift",
        {"wrapper": {"lift": lift(cid, scope="fleet:north", by="root", epoch=1),
                     "restore": restore_for(cid, "fleet:north", 1)}}, True, 200, pins=P, facts=F, st=st)
    cid = uid()
    st = state(cuts=[entry(cid, "authority", "auth1", scope="fleet:north", wide=True, epoch=1, confirmers=("auth2",))])
    add("a confirmed wide cut still waits: the root's restore with no wait is refused", "14", "lift",
        {"wrapper": {"lift": lift(cid, scope="fleet:north", by="root", epoch=1),
                     "restore": restore_for(cid, "fleet:north", 1)}}, False, 403, pins=P, facts=F, st=st)


# ================================================================ cuts from before a move (rule 18)

def gen_after_move():
    F = FACTS
    oc, sc, tc, nc, bc = uid(), uid(), uid(), uid(), uid()
    mv = uid()
    P = pins_noroot(formerCommandCenters=[{"keys": {"lease": K["old-cc-lease"].pub, "cut": K["old-cc-cut"].pub,
                                                    "lift": K["old-cc-lift"].pub}, "cuts": [oc, sc, tc, bc]}])
    st = state(cuts=[entry(oc, "command-center", "old-cc-cut"), entry(sc, "system", None, why="self-cut"),
                     entry(tc, "tripwire", "old-cc-cut", elapsed=2 * H.HOUR),
                     entry(bc, "command-center", "old-cc-cut", scope="all", elapsed=2 * H.DAY),
                     entry(nc, "command-center", "cc-cut"), entry(mv, "system", None, why="moving")],
               applied={K["old-cc-cut"].pub: [oc, tc, bc], "": [sc, mv], K["cc-cut"].pub: [nc]})

    def Lf(name, inp, ok, status, st_=st, pins=P):
        return add(name, "18", "lift", inp, ok, status, pins=pins, facts=F, st=st_)

    Lf("after a move: an old Command Center cut is lifted by the old lift key and the owner",
       {"wrapper": liftw("old-cc-lift", lift(oc)), "ownerPresent": True}, True, 200)
    Lf("after a move: the new lift key alone never lifts an old Command Center cut",
       {"wrapper": liftw("cc-lift", lift(oc))}, False, 403)
    Lf("after a move: the new lift key and the owner, present, without a written review are refused",
       {"wrapper": liftw("cc-lift", lift(oc)), "ownerPresent": True}, False, 403)
    Lf("after a move: the new lift key with a written review waits for the owner in person",
       {"wrapper": liftw("cc-lift", lift(oc, **written_review(oc)))}, False, 202)
    L = lift(oc, **written_review(oc))
    w = liftw("cc-lift", L)
    w["ownerSignature"] = K["owner"].sign("lift", L)
    Lf("after a move: the owner's key signature is not the owner in person", {"wrapper": w}, False, 202)
    Lf("after a move: the new lift key, the owner in person and a written review lift an old cut",
       {"wrapper": liftw("cc-lift", lift(oc, **written_review(oc))), "ownerPresent": True}, True, 200)
    Lf("after a move: the system's self-cut from before the move is lifted by the old lift key",
       {"wrapper": liftw("old-cc-lift", lift(sc))}, True, 200)
    Lf("after a move: the system's self-cut from before the move: the new lift key alone refused",
       {"wrapper": liftw("cc-lift", lift(sc))}, False, 403)
    Lf("after a move: the move's own cut is lifted by the new lift key",
       {"wrapper": liftw("cc-lift", lift(mv))}, True, 200)
    Lf("after a move: the move's own cut is not lifted by the old lift key",
       {"wrapper": liftw("old-cc-lift", lift(mv))}, False, 403)
    Lf("after a move: a new Command Center cut is lifted by the new lift key and the owner as usual",
       {"wrapper": liftw("cc-lift", lift(nc)), "ownerPresent": True}, True, 200)
    Lf("after a move: an old tripwire cut by the new lift key, the owner in person and a review, after its hour",
       {"wrapper": liftw("cc-lift", lift(tc, **written_review(tc))), "ownerPresent": True}, True, 200)
    st_young = copy.deepcopy(st)
    for c in st_young["cuts"]:
        if c["id"] == tc:
            c["elapsedMs"] = H.HOUR - 1
    Lf("after a move: an old tripwire cut keeps its hour on the new key's path",
       {"wrapper": liftw("cc-lift", lift(tc, **written_review(tc))), "ownerPresent": True}, False, 403, st_=st_young)
    Lf("after a move: an old broad cut with no root is lifted by the new lift key, the owner in person and a review",
       {"wrapper": liftw("cc-lift", lift(bc, scope="all", **written_review(bc))), "ownerPresent": True}, True, 200)
    Lf("after a move: an old broad cut by the old key holders' Lift",
       {"wrapper": liftw("old-cc-lift", lift(bc, scope="all", by="key-holders", holders=["a", "b", "c"], review=REVIEW))},
       True, 200)
    bl = liftw("cc-lift", lift(oc))
    bl["signature"] = K["attacker"].sign("lift", bl["lift"])
    Lf("after a move: a Lift of an old cut whose signature fails under both lift keys is a forgery",
       {"wrapper": bl, "ownerPresent": True}, False, 403)


# ================================================================ certified witness keys (rule 16)

def gen_witness_certs():
    r = "16"
    log = Log(6)
    P = pins_root()

    def with_certs(certs, **kw):
        p = pins_root(**kw)
        p["root"]["witnessCertificates"] = certs
        return p

    add("head refused: no witness certificates pinned", r, "head", log.head(wits=("w1", "w2", "w3")), False, 403,
        pins=with_certs([]))
    add("head refused: a pinned witness without a witness certificate does not count", r, "head",
        log.head(wits=("w1", "w2", "w3")), False, 403, pins=with_certs(witness_certs(("w1", "w2", "w4"))))
    add("head: three certified witnesses of four count", r, "head", log.head(wits=("w1", "w2", "w4")), True, 200,
        pins=with_certs(witness_certs(("w1", "w2", "w4"))))
    add("head refused: a witness certificate signed by another root", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", signer="other-root",
                                                                                root_field="other-root", serial=uid())]))
    add("head refused: a certificate signed by the root for another root key", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", root_field="other-root",
                                                                                serial=uid())]))
    add("head refused: a witness's certificate is for another job", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", for_=("lease",), serial=uid())]))
    add("head refused: a witness certificate ended before the head's at", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", nb=at(-300 * H.DAY),
                                                                                na=at(-1), serial=uid())]))
    add("head: a witness certificate whose window ends exactly at the head's at", r, "head",
        log.head(wits=("w1", "w2", "w3")), True, 200,
        pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", nb=at(-300 * H.DAY), na=T0, serial=uid())]))
    add("head refused: a witness certificate longer than a year", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", nb=at(-200 * H.DAY),
                                                                                na=at(166 * H.DAY), serial=uid())]))
    add("head: a witness certificate exactly a year long", r, "head", log.head(wits=("w1", "w2", "w3")), True, 200,
        pins=with_certs(witness_certs(("w1", "w2")) + [witness_cert("w3", nb=at(-200 * H.DAY),
                                                                    na=at(165 * H.DAY), serial=uid())]))
    add("head: a certificate for a witness that is not pinned does not count", r, "head",
        log.head(wits=("w1", "w2", "w5")), False, 403, pins=with_certs(witness_certs(("w1", "w2", "w3", "w4", "w5"))))
    wc = witness_cert("w3", serial=uid())
    add("head refused: a revoked witness certificate", r, "head", log.head(wits=("w1", "w2", "w3")), False, 403,
        pins=with_certs(witness_certs(("w1", "w2", "w4")) + [wc]), st={"revoked": [wc["certificate"]["serial"]]})
    add("head: the same witness certificate, not revoked, counts", r, "head", log.head(wits=("w1", "w2", "w3")), True, 200,
        pins=with_certs(witness_certs(("w1", "w2", "w4")) + [wc]))
    bad = witness_cert("w3", serial=uid())
    bad["signature"] = K["root"].sign_raw(H.jcs(bad["certificate"]))
    add("head refused: a witness certificate signed over untyped JCS", r, "head", log.head(wits=("w1", "w2", "w3")),
        False, 403, pins=with_certs(witness_certs(("w1", "w2")) + [bad]))
    # a cut's log under a head whose witnesses lack certificates: the cut is provisional
    PC = pins_root()
    PC["root"]["witnessCertificates"] = witness_certs(("w1",))
    wcl = log.add({"kind": "policy", "n": 99, "at": T0})
    del wcl
    s_ = signal(scope="all")
    w_, _ = logged(log, cutw("auth1", s_))
    add("wide cut whose log head lacks certified witnesses is provisional", "16", "cut", w_, True, 200, pins=PC,
        facts=FACTS, st=state(), check=res("cut.provisional", True))


# ================================================================ authority cuts are wide; IDs per signer; who may confirm

def _restore(log, cid, scope, epoch, at_=T0, nb=None, hat=None, lat=None):
    """A root restore and its lift entry, both logged (rule 14)."""
    R = {"type": "restore", "id": uid(), "cut": cid, "scope": scope, "at": at_, "notBefore": nb or at_,
         "notAfter": at((H.parse_time_ns(at_) // H.NS_PER_MS - T0MS) + 7 * H.DAY), "epoch": epoch, "review": REVIEW}
    rsig = K["root"].sign("restore", R)
    ri = log.add({"kind": "restore", "at": at_, "restore": R, "signature": rsig})
    li = log.add({"kind": "lift", "at": lat or nb or at_, "cut": cid, "restore": R["id"]})
    return {"restore": R, "signature": rsig, "log": log.proof(ri, hat=hat or at_),
            "liftLog": log.proof(li, hat=lat or hat or at_)}


def gen_authority_cuts():
    """Every cut by a cut authority is wide under a root, whatever its scope
    (rules 10.1, 11 and 13)."""
    P = pins_root()
    PN = pins_noroot()
    F = FACTS
    S0 = state()
    log = Log(5, tag="authority")

    def C(name, rule, w, ok, status=None, pins=P, st=S0, check=None, step=0):
        return add(name, rule, "cut", w, ok, status, pins=pins, facts=F, st=st, step=step, check=check)

    dev = cutw("auth1", signal(scope=DEV))
    C("authority's device-scope cut under a root without its log is wide and provisional", "10.1", dev, True, 200,
      check=lambda o: (res("cut.wide", True)(o), res("cut.provisional", True)(o)))
    dl, _ = logged(log, cutw("auth1", signal(scope=DEV)))
    C("authority's device-scope cut under a root with its log is wide and lasting", "10.1", dl, True, 200,
      check=lambda o: (res("cut.wide", True)(o), res("cut.provisional", False)(o)))
    C("fleet authority's device-scope cut under a root without its log is provisional", "10.1",
      cutw("auth4", signal(scope=DEV)), True, 200, check=res("cut.provisional", True))
    C("authority's hard device-scope cut under a root is carried out as controlled", "11",
      cutw("auth1", signal(scope=DEV, cut="hard")), True, 200, check=res("cut.category", "controlled"))
    C("authority's hard device-scope cut with no root is carried out as controlled", "11",
      cutw("auth1", signal(scope=DEV, cut="hard")), True, 200, pins=PN, check=res("cut.category", "controlled"))
    C("the Command Center's hard device cut with no root stays hard", "11",
      cutw("cc-cut", signal(scope=DEV, cut="hard")), True, 200, pins=PN, check=res("cut.category", "hard"))
    C("the owner's hard device cut stays hard", "11",
      cutw("owner", signal(scope=DEV, cut="hard")), True, 200, check=res("cut.category", "hard"))
    C("root key's device-scope cut under a root without its log is provisional", "10.1",
      cutw("root", signal(scope=DEV)), True, 200, check=res("cut.provisional", True))
    s1 = after("cut", dev, P, S0)
    C("second unlogged device-scope cut from one authority within 30 days is refused", "11",
      cutw("auth1", signal(scope=DEV)), False, 409, st=s1)
    C("an unlogged device-scope cut after an unlogged broadcast from that authority is refused", "11",
      cutw("auth1", signal(scope=DEV)), False, 409,
      st=after("cut", cutw("auth1", signal(scope="all", system=None, broadcast={"notAfter": at(H.DAY)})), P, S0))
    C("an authority's unlogged device-scope cut lapses after 24 hours", "10.3",
      cutw("auth2", signal(scope=DEV)), True, 200, st=s1, step=H.DAY,
      check=res("cutEpoch", 2))
    sl = after("cut", logged(log, cutw("auth1", signal(scope="all")))[0], P, S0)
    dl2, _ = logged(log, cutw("auth1", signal(scope=DEV)))
    C("authority's logged device-scope cut beyond its signer's limits is provisional", "11", dl2, True, 200, st=sl,
      check=lambda o: (res("cut.wide", True)(o), res("cut.provisional", True)(o)))
    sd = after("cut", dl, P, S0)
    wall, _ = logged(log, cutw("auth1", signal(scope="all")))
    C("a lasting device-scope cut counts against that authority's limits: its logged cut of all is provisional", "11",
      wall, True, 200, st=sd, check=res("cut.provisional", True))
    # lifting an authority's device-scope cut
    cid = sd["cuts"][0]["id"]
    LP = {"lift": "lift"}
    del LP

    def Lf(name, rule, inp, ok, status, st, pins=P, check=None):
        return add(name, rule, "lift", inp, ok, status, pins=pins, facts=F, st=st, check=check)

    Lf("authority's logged device-scope cut under a root is retracted by that authority at once", "13",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"))}, True, 200, sd)
    Lf("authority's logged device-scope cut: another authority cannot retract it", "13",
       {"wrapper": liftw("auth2", lift(cid, by="cut-authority"))}, False, 403, sd)
    Lf("authority's logged device-scope cut: the Command Center and the owner cannot lift it under a root", "13",
       {"wrapper": liftw("cc-lift", lift(cid)), "ownerPresent": True}, False, 403, sd)
    Lf("authority's logged device-scope cut, unconfirmed: the root's logged restore lifts it at once", "13",
       {"wrapper": {"lift": lift(cid, by="root"), "restore": _restore(log, cid, DEV, 0)}}, True, 200, sd)
    Lf("authority's logged device-scope cut refused: its retraction carrying the root's valid restore", "14",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority"), restore=_restore(log, cid, DEV, 0))}, False, 403, sd)
    sdc = copy.deepcopy(sd)
    sdc["cuts"][0]["confirmers"] = [K["auth2"].pub]
    sdc["cuts"][0]["epoch"] = 1
    Lf("authority's logged device-scope cut, confirmed: the root's restore with no wait is refused", "14",
       {"wrapper": {"lift": lift(cid, by="root", epoch=1), "restore": _restore(log, cid, DEV, 1)}}, False, 403, sdc)
    Lf("authority's logged device-scope cut, confirmed: still retracted by that authority at once", "13",
       {"wrapper": liftw("auth1", lift(cid, by="cut-authority", epoch=1))}, True, 200, sdc)
    sw = after("cut", wl_ := logged(log, cutw("auth1", signal(scope="fleet:north")))[0], P, S0)
    del wl_
    Lf("authority's broad wide cut is not retracted by that authority: only the root's restore", "13",
       {"wrapper": liftw("auth1", lift(sw["cuts"][0]["id"], scope="fleet:north", by="cut-authority"))}, False, 403, sw)


def gen_signer_ids():
    """IDs are kept per signer (rule 9.4): only the same signer with the
    same ID is a duplicate."""
    P = pins_root()
    PN = pins_noroot()
    F = FACTS
    S0 = state()
    log = Log(5, tag="ids")

    def C(name, rule, w, ok, status=None, pins=P, st=S0, check=None):
        return add(name, rule, "cut", w, ok, status, pins=pins, facts=F, st=st, check=check)

    X = (uid(), step1_id("auth1"))[1]      # the uid keeps the rest of the file's IDs
    wide_l, _ = logged(log, cutw("auth1", signal(X, scope="model:example/model-large")))
    sdrill = after("cut", ccw(signal(X, drill=True)), P, S0)
    C("an owner's drill with a wide cut's ID does not use it up: the wide cut applies", "9.4", wide_l, True, 200,
      st=sdrill, check=lambda o: (res("outcome", "applied")(o), res("cutEpoch", 1)(o)))
    Y = uid()
    sstop = after("cut", cutw("owner", signal(Y, kind="autonomy-stop")), PN, S0)
    C("an owner's autonomy-stop with the Command Center's cut ID: the cut still applies", "9.4",
      cutw("cc-cut", signal(Y)), True, 200, pins=PN, st=sstop, check=res("outcome", "applied"))
    C("the same signer's autonomy-stop ID used again for a cut is a duplicate", "9.4",
      cutw("owner", signal(Y)), True, 200, pins=PN, st=sstop, check=res("outcome", "duplicate"))
    Z = uid()
    sown = state(applied={K["owner"].pub: [Z]})
    C("the system's own cut with an ID another signer used is applied", "9.4", {"own": {"id": Z, "why": "self-cut"}},
      True, 200, pins=PN, st=sown, check=res("outcome", "applied"))
    sin = after("cut", cutw("owner", signal(Z)), PN, S0)
    C("the system's own cut whose ID is in force from another signer is refused", "9.4",
      {"own": {"id": Z, "why": "self-cut"}}, False, 409, pins=PN, st=sin)
    W = uid()
    sheld = after("cut", cutw("owner", signal(W)), PN, S0)
    C("a cut whose ID is in force from another signer is refused, its ID not recorded", "9.4",
      cutw("auth1", signal(W)), False, 409, pins=PN, st=sheld)
    sfree = copy.deepcopy(sheld)
    sfree["cuts"] = []
    C("once the other signer's cut is lifted, the refused cut's resend applies", "9.4",
      cutw("auth1", signal(W)), True, 200, pins=PN, st=sfree, check=res("outcome", "applied"))
    # a confirmation whose ID another signer used
    wc, _ = logged(log, cutw("auth1", signal(scope="all")))
    sw = after("cut", wc, P, S0)
    V_ = uid()
    sw["applied"][K["owner"].pub] = [V_]
    conf, _ = logged(log, cutw("auth2", signal(V_, scope="all", confirms=wc["signal"]["id"])), kind="confirm")
    C("a confirmation whose ID another signer used is counted", "9.4", conf, True, 200, st=sw,
      check=res("outcome", "confirmed"))


def gen_confirm_targets():
    """Only a wide cut by another cut authority is confirmed; anything else
    is refused with 409 and changes no veto epoch (rule 10.4)."""
    P = pins_root()
    PN = pins_noroot()
    F = FACTS
    S0 = state()
    log = Log(5, tag="confirm")

    def C(name, w, ok, status, st, pins=P, check=None):
        return add(name, "10.4", "cut", w, ok, status, pins=pins, facts=F, st=st, check=check)

    def conf(signer, target, scope=DEV, logged_=False):
        w = cutw(signer, signal(scope=scope, confirms=target))
        return logged(log, w, kind="confirm")[0] if logged_ else w

    scc = after("cut", cutw("cc-cut", signal()), PN, S0)
    C("confirmation refused: a Command Center cut (its veto epoch unchanged)", conf("auth1", scc["cuts"][0]["id"]),
      False, 409, scc, pins=PN)
    sself = after("cut", {"own": {"id": uid(), "why": "self-cut"}}, PN, S0)
    C("confirmation refused: the system's own self-cut", conf("auth4", sself["cuts"][0]["id"]), False, 409, sself, pins=PN)
    sown = after("cut", cutw("owner", signal()), PN, S0)
    C("confirmation refused: an owner's cut", conf("auth1", sown["cuts"][0]["id"]), False, 409, sown, pins=PN)
    sai = after("cut", {"own": {"id": uid(), "why": "ai-off"}}, PN, S0)
    C("confirmation refused: the Warden's AI-off cut", conf("auth1", sai["cuts"][0]["id"]), False, 409, sai, pins=PN)
    sna = after("cut", cutw("auth1", signal()), PN, S0)
    C("confirmation refused: an authority's cut with no root (not wide)", conf("auth4", sna["cuts"][0]["id"]),
      False, 409, sna, pins=PN)
    scr = after("cut", ccw(signal()), P, S0)
    C("confirmation refused under a root: a Command Center device cut", conf("auth1", scr["cuts"][0]["id"], logged_=True),
      False, 409, scr)
    dl, _ = logged(log, cutw("auth1", signal(scope=DEV)))
    sdl = after("cut", dl, P, S0)
    C("confirmation of an authority's logged device-scope cut by another authority is counted",
      conf("auth2", sdl["cuts"][0]["id"], logged_=True), True, 200, sdl,
      check=lambda o: (res("outcome", "confirmed")(o), res("cut.epoch", 1)(o)))
    C("confirmation of an authority's device-scope cut by that same authority is refused",
      conf("auth1", sdl["cuts"][0]["id"], logged_=True), False, 409, sdl)
    C("confirmation of an authority's device-scope cut must be logged", conf("auth2", sdl["cuts"][0]["id"]),
      False, 409, sdl)


def gen_move_review():
    """Cuts from before a move (rule 18): the new lift key needs the owner in
    person and a written review that names the cut; an authority's cut is
    lifted only by its own retraction or the root's restore."""
    F = FACTS
    oc, ac = uid(), uid()
    P = pins_noroot(formerCommandCenters=[{"keys": {"lease": K["old-cc-lease"].pub, "cut": K["old-cc-cut"].pub,
                                                    "lift": K["old-cc-lift"].pub}, "cuts": [oc, ac]}])
    st = state(cuts=[entry(oc, "command-center", "old-cc-cut"), entry(ac, "authority", "auth1")],
               applied={K["old-cc-cut"].pub: [oc], K["auth1"].pub: [ac]})

    def Lf(name, inp, ok, status, st_=st):
        return add(name, "18", "lift", inp, ok, status, pins=P, facts=F, st=st_)

    Lf("after a move: the new lift key, the owner in person and a review digest without its written text are refused",
       {"wrapper": liftw("cc-lift", lift(oc, review=REVIEW)), "ownerPresent": True}, False, 403)
    short = written_review(oc, extra=-1)
    Lf("after a move: a written review of 199 bytes is refused",
       {"wrapper": liftw("cc-lift", lift(oc, **short)), "ownerPresent": True}, False, 403)
    Lf("after a move: a written review of exactly 200 bytes naming the cut lifts it",
       {"wrapper": liftw("cc-lift", lift(oc, **written_review(oc))), "ownerPresent": True}, True, 200)
    Lf("after a move: a written review that does not name the cut's ID is refused",
       {"wrapper": liftw("cc-lift", lift(oc, **written_review(oc, name=False))), "ownerPresent": True}, False, 403)
    Lf("after a move: a written review naming another cut's ID is refused",
       {"wrapper": liftw("cc-lift", lift(oc, **written_review(ac))), "ownerPresent": True}, False, 403)
    wr = written_review(oc)
    wr["review"] = REVIEW
    Lf("Lift refused: review is not the SHA-256 of its written text",
       {"wrapper": liftw("cc-lift", lift(oc, **wr)), "ownerPresent": True}, False, 400)
    Lf("after a move: an authority's cut from before the move is not lifted by the new lift key and the owner",
       {"wrapper": liftw("cc-lift", lift(ac, **written_review(ac))), "ownerPresent": True}, False, 403)
    Lf("after a move: an authority's cut from before the move is not lifted by the old lift key and the owner",
       {"wrapper": liftw("old-cc-lift", lift(ac)), "ownerPresent": True}, False, 403)
    Lf("after a move: an authority's cut from before the move is lifted by that authority's own retraction",
       {"wrapper": liftw("auth1", lift(ac, by="cut-authority"))}, True, 200)


def gen_witness_renewal():
    """Witness certificates renewed in the field (rule 16): renewal replies
    carry `witnessCertificates`; the system takes a newer one for a pinned
    witness only when the root signed it and it is logged."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="witness-renewal")

    def renewed(name, nb=200, na=565, signer="root", root_field="root", for_=("witness",), log_it=True):
        c = {"serial": uid(), "key": K[name].pub, "for": list(for_), "scopes": ["all"], "holder": "witness " + name,
             "notBefore": at(nb * H.DAY), "notAfter": at(na * H.DAY), "root": K[root_field].pub}
        sig = K[signer].sign("certificate", c)
        i = log.add({"kind": "certificate", "at": T0, "certificate": c, "signature": sig})
        w = {"certificate": c, "signature": sig, "log": log.proof(i)}
        if not log_it:
            w["log"] = log.proof(log.add({"kind": "policy", "n": 7, "at": T0}))
        return w

    def E(name, items, ok, status=200, st=None, check=None, pins=P):
        return add(name, "16", "lease", {"witnessCertificates": items}, ok, status, pins=pins, facts=F,
                   st=st if st is not None else state(), check=check)

    good = [renewed(w) for w in ("w1", "w2", "w3", "w4")]
    E("witness renewal: newer root-signed, logged certificates for the pinned witnesses are taken", good, True,
      check=res("witnessCertificates", [g["certificate"]["serial"] for g in good]))
    E("witness renewal: a certificate whose log proof is another entry is ignored", [renewed("w1", log_it=False)], True,
      check=res("witnessCertificates", []))
    nolog = renewed("w1")
    del nolog["log"]
    E("witness renewal: a certificate without its log proof is ignored", [nolog], True, check=res("witnessCertificates", []))
    E("witness renewal: a certificate signed by another root is ignored",
      [renewed("w1", signer="other-root", root_field="other-root")], True, check=res("witnessCertificates", []))
    E("witness renewal: a certificate for a key that is not a pinned witness is ignored", [renewed("w5")], True,
      check=res("witnessCertificates", []))
    E("witness renewal: a certificate for another job is ignored", [renewed("w1", for_=("lease",))], True,
      check=res("witnessCertificates", []))
    E("witness renewal: a certificate longer than a year is ignored", [renewed("w1", nb=200, na=566)], True,
      check=res("witnessCertificates", []))
    E("witness renewal: a certificate that is not newer than the one held is ignored", [renewed("w1", nb=-100, na=265)],
      True, check=res("witnessCertificates", []))
    rv = renewed("w2")
    E("witness renewal: a revoked certificate is ignored", [rv], True, st=state(revoked=[rv["certificate"]["serial"]]),
      check=res("witnessCertificates", []))
    bad = renewed("w3")
    E("witness renewal: a bad item is ignored, the rest of the reply used", [bad if False else renewed("w1", log_it=False), bad],
      True, check=res("witnessCertificates", [bad["certificate"]["serial"]]))
    E("witness renewal refused: no root pinned", good, False, None, pins=pins_noroot())
    # a year's end never strands a standing wide cut
    held = [{"certificate": g["certificate"], "signature": g["signature"]} for g in good]
    later = 300 * H.DAY
    add("head: counted after the pinned witness certificates ended, with certificates taken from a renewal reply", "16",
        "head", log.head(at_=at(later)), True, 200, pins=P, st={"witnessCertificates": held})
    add("head refused: after the pinned witness certificates ended, without renewed ones", "16", "head",
        log.head(at_=at(later)), False, 403, pins=P)
    wide, _ = logged(log, cutw("auth1", signal(scope="all")))
    sw = after("cut", wide, P, state())
    sw["witnessCertificates"] = held
    cid = sw["cuts"][0]["id"]
    rs = _restore(log, cid, "all", 0, at_=at(later), nb=at(later + H.HOUR))
    add("a standing wide cut after the year's end: the root's Lift counts heads with renewed witness certificates",
        "16", "lift", {"wrapper": {"lift": lift(cid, scope="all", by="root", at_=at(later)), "restore": rs}}, True, 200,
        pins=P, facts=F, st=sw)
    sw2 = copy.deepcopy(sw)
    del sw2["witnessCertificates"]
    add("a standing wide cut after the year's end: without renewed witness certificates its Lift is refused",
        "16", "lift", {"wrapper": {"lift": lift(cid, scope="all", by="root", at_=at(later)), "restore": rs}}, False, 403,
        pins=P, facts=F, st=sw2)


def gen_revocation_ends():
    """A revocation carries its certificate's notAfter; the serial is kept
    until that time is more than 30 days (the replay window) before the
    trusted time, then dropped (rule 16)."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="revoke-ends")
    X = uid()
    end = at(20 * H.HOUR)
    rv = log.proof(log.add({"kind": "revoke", "at": T0, "serial": X, "notAfter": end}))
    nona = log.proof(log.add({"kind": "revoke", "at": T0, "serial": uid()}))

    def E(name, items, ok, st, now=0, check=None):
        return add(name, "16", "lease", {"revocations": items}, ok, 200, pins=P, facts=F, st=st, now=now, check=check)

    E("revocation with its certificate's notAfter adds its serial and that time", [rv], True, state(),
      check=res("revoked", [X]))
    E("revocation without notAfter is ignored", [nona], True, state(), check=res("revoked", []))
    kept = state(revoked=[X], revokedNotAfter={X: end})
    E("revoked serial kept until 30 days after its certificate's notAfter on the trusted time", [], True, kept,
      now=T0MS + 20 * H.HOUR + 30 * H.DAY)
    E("revoked serial dropped once its certificate's notAfter is more than 30 days past on the synchronised clock", [],
      True, kept, now=T0MS + 20 * H.HOUR + 30 * H.DAY + 1)
    E("revoked serial dropped once its certificate's notAfter is more than 30 days past on the time floor", [], True,
      dict(kept, timeFloor=T0MS + 21 * H.HOUR + 30 * H.DAY))
    E("revoked serial kept with no trusted time", [], True, kept)


def gen_owner_physical():
    """One rule for an owner's cut (rule 13): the owner key lifts it at once
    at a system that is not physical; at a physical one only the owner in
    person does."""
    F = FACTS
    oc = uid()
    so = state(cuts=[entry(oc, "owner", "owner")])

    def Lf(name, inp, ok, status, pins):
        return add(name, "13", "lift", inp, ok, status, pins=pins, facts=F, st=so)

    PP = pins_noroot(physical=True, restoreNeedsOwner=True)
    Lf("owner's cut at a physical system: the owner key's signed Lift without presence waits for the owner in person",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, False, 202, PP)
    L5 = lift(oc, by="owner")
    Lf("owner's cut at a physical system: an ownerSignature without presence waits for the owner in person",
       {"wrapper": dict(liftw(None, L5), ownerSignature=K["owner"].sign("lift", L5))}, False, 202, PP)
    Lf("owner's cut at a physical system: the owner in person lifts it",
       {"wrapper": liftw("owner", lift(oc, by="owner")), "ownerPresent": True}, True, 200, PP)
    Lf("owner's cut at a physical system: a Lift signed by another key is a forgery even with presence",
       {"wrapper": liftw("attacker", lift(oc, by="owner")), "ownerPresent": True}, False, 403, PP)
    Lf("owner's cut at a system that is not physical: the owner key's signed Lift lifts it at once",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200, pins_noroot(restoreNeedsOwner=True))


# ================================================================ the Command Center's cut key under a root (rule 16)

def gen_cc_cut_certificate():
    """Under a root, a cut signed by the Command Center's pinned cut key
    counts only with a logged, unrevoked root certificate for `cut` that
    covers the cut's scope. Without one it is refused with 403: an error,
    never a forgery."""
    P = pins_root()
    F = FACTS
    S0 = state()

    def C(name, w, ok, status=None, st=S0, check=None):
        return add(name, "16", "cut", w, ok, status, pins=P, facts=F, st=st, check=check)

    def no_forgery(o):
        if o["forgery"] is not False:
            raise SystemExit("forgery")

    C("under a root, the CC's device cut with its certificate is applied, not wide, and lapses a day after it was heard",
      ccw(signal()), True, 200,
      check=lambda o: (res("cut.role", "command-center")(o), res("cut.wide", False)(o), res("cut.provisional", True)(o)))
    C("under a root, the CC's device cut without its certificate is refused, not a forgery",
      cutw("cc-cut", signal()), False, 403, check=no_forgery)
    C("under a root, the CC's device cut naming its key without its certificate is refused, not a forgery",
      cutw("cc-cut", signal(key=K["cc-cut"].pub)), False, 403, check=no_forgery)
    out = C("under a root, a CC cut refused for want of its certificate leaves the forgery counts",
            cutw("cc-cut", signal()), False, 403, st=state(forged=forged_counts(cut=3)))
    if out["_state"]["forged"]["cut"] != 3:
        raise SystemExit("forged count changed")
    C("under a root, the CC's owner-scope cut without its certificate is refused",
      cutw("cc-cut", signal(scope="owner:" + OWNER)), False, 403)
    C("under a root, the CC's tripwire without its certificate is refused",
      cutw("cc-cut", signal(trip=True)), False, 403)
    C("under a root, the CC's tripwire with its certificate is applied",
      ccw(signal(trip=True)), True, 200, check=res("cut.role", "tripwire"))
    C("under a root, the CC's autonomy-stop without its certificate is refused",
      cutw("cc-cut", signal(kind="autonomy-stop")), False, 403)
    C("under a root, the CC's drill without its certificate is refused",
      cutw("cc-cut", signal(drill=True)), False, 403)
    dev_only = cc_cert(scopes=["device:" + SYS])
    C("under a root, the CC's owner-scope cut whose certificate covers only the device is refused",
      ccw(signal(scope="owner:" + OWNER), cert=dev_only), False, 403)
    other = cc_cert(scopes=["device:com.acme.other"])
    C("under a root, the CC's cut whose certificate covers another system is refused",
      ccw(signal(), cert=other), False, 403)
    fleet = cc_cert(scopes=["fleet:north"])
    C("under a root, the CC's broad cut is refused even with a certificate for that fleet",
      ccw(signal(scope="fleet:north"), cert=fleet), False, 403)
    # Its own log and a fixed serial, so the vectors after these keep their IDs and proofs.
    alog = Log(5, tag="cc-cut-all")
    ca = {"serial": uid(0x7a11), "key": K["cc-cut"].pub, "for": ["cut"], "scopes": ["all"], "holder": "command center",
          "notBefore": at(-H.HOUR), "notAfter": at(20 * H.HOUR), "root": K["root"].pub}
    sa = K["root"].sign("certificate", ca)
    every = {"certificate": ca, "signature": sa, "log": alog.proof(alog.add({"kind": "certificate", "at": T0, "certificate": ca, "signature": sa}))}
    C("under a root, the CC's device cut with its certificate for cut with scope all is applied (rule 16's one exception)",
      ccw(signal(uid(0x7a12)), cert=every), True, 200, check=res("cut.role", "command-center"))
    C("under a root, the CC's broad cut is refused even with its certificate for all",
      ccw(signal(uid(0x7a13), scope="fleet:north"), cert=every), False, 403)
    late = cc_cert(nb=at(-10 * H.HOUR), na=at(-H.HOUR))
    C("under a root, the CC's cut whose certificate window does not contain at is refused",
      ccw(signal(), cert=late), False, 403)
    rv = cc_cert()
    srv = state(revoked=[rv["certificate"]["serial"]])
    C("under a root, the CC's cut with a revoked certificate is refused", ccw(signal(), cert=rv), False, 403, st=srv)
    C("under a root, the CC's cut with its revoked certificate stripped is refused", cutw("cc-cut", signal()), False, 403,
      st=srv, check=no_forgery)
    lease_cert = cc_cert()
    lease_cert = dict(lease_cert)
    c2 = dict(lease_cert["certificate"], **{"for": ["lease"], "serial": uid(0x7810000)})
    sig2 = K["root"].sign("certificate", c2)
    i2 = _CCLOG[0].add({"kind": "certificate", "at": T0, "certificate": c2, "signature": sig2})
    C("under a root, the CC's cut under a certificate for lease is refused",
      ccw(signal(), cert={"certificate": c2, "signature": sig2, "log": _CCLOG[0].proof(i2)}), False, 403)
    junk = cutw("cc-cut", signal(key=K["cc-cut"].pub))
    junk["signature"] = K["attacker"].sign("cut", junk["signal"])
    C("under a root, a junk signature naming the CC's pinned cut key is still a forgery", junk, False, 403,
      check=lambda o: None if o["forgery"] else (_ for _ in ()).throw(SystemExit("forgery")))


# ================================================================ without a root, no cut outlasts a day (rule 10.5)

def gen_day_cuts():
    """Without a root, every cut but the owner's and the system's own lapses
    24 hours after the system heard it, whoever signed it and whatever its
    scope, and a signer gets one such cut per system per 30 days: a further
    one is refused with 409."""
    P = pins_noroot()
    F = FACTS
    S0 = state()

    def C(name, w, ok, status=None, st=S0, step=0, check=None):
        return add(name, "10.5", "cut", w, ok, status, pins=P, facts=F, st=st, step=step, check=check)

    def Lf(name, inp, ok, status, st, step=0, check=None):
        return add(name, "10.5", "lift", inp, ok, status, pins=P, facts=F, st=st, step=step, check=check)

    def gone(cid):
        def c(out):
            if any(x["id"] == cid for x in out["_state"]["cuts"]):
                raise SystemExit("cut %s still in force" % cid)
        return c

    def held(cid):
        def c(out):
            if not any(x["id"] == cid for x in out["_state"]["cuts"]):
                raise SystemExit("cut %s not in force" % cid)
        return c

    prov = lambda o: (res("cut.provisional", True)(o), res("cut.wide", False)(o))
    lasting = res("cut.provisional", False)
    C("no root: the CC's device cut lapses a day after it was heard", cutw("cc-cut", signal()), True, 200, check=prov)
    C("no root: the CC's broad cut lapses a day after it was heard", cutw("cc-cut", signal(scope="all")), True, 200, check=prov)
    C("no root: the CC's tripwire lapses a day after it was heard", cutw("cc-cut", signal(trip=True)), True, 200, check=prov)
    C("no root: an authority's device cut lapses a day after it was heard", cutw("auth1", signal()), True, 200, check=prov)
    C("no root: a model authority's device cut lapses a day after it was heard",
      cutw("auth6", signal()), True, 200, check=prov)
    C("no root: an authority's fleet cut lapses a day after it was heard",
      cutw("auth4", signal(scope="fleet:north")), True, 200, check=prov)
    C("no root: the owner's cut stays", cutw("owner", signal()), True, 200, check=lasting)
    C("no root: the owner's cut with scope all stays", cutw("owner", signal(scope="all")), True, 200, check=lasting)
    # lapse
    cid = uid()
    sc = after("cut", cutw("cc-cut", signal(cid)), P, S0)
    C("no root: the CC's cut is still in force 1 ms before a day", cutw("owner", signal()), True, 200, st=sc,
      step=H.DAY - 1, check=held(cid))
    C("no root: the CC's cut has lapsed a day after it was heard", cutw("owner", signal()), True, 200, st=sc,
      step=H.DAY, check=gone(cid))
    C("no root: the CC's lapsed cut resent is a duplicate", cutw("cc-cut", signal(cid)), True, 200, st=sc,
      step=H.DAY, check=lambda o: (res("outcome", "duplicate")(o), gone(cid)(o)))
    aid = (uid(), step1_id("auth1"))[1]      # the uid keeps the rest of the file's IDs
    sa = after("cut", cutw("auth1", signal(aid, scope="all")), P, S0)
    C("no root: an authority's cut with scope all has lapsed a day after it was heard", cutw("owner", signal()), True, 200,
      st=sa, step=H.DAY, check=gone(aid))
    oid = uid()
    so = after("cut", cutw("owner", signal(oid)), P, S0)
    C("no root: the owner's cut is still in force 30 days on", cutw("auth1", signal()), True, 200, st=so,
      step=30 * H.DAY, check=held(oid))
    sid = uid()
    ss = after("cut", {"own": {"id": sid, "why": "self-cut"}}, P, S0)
    C("no root: the system's own cut is still in force 30 days on", cutw("owner", signal()), True, 200, st=ss,
      step=30 * H.DAY, check=held(sid))
    # one per signer per 30 days
    C("no root: a second cut from the CC within 30 days is refused", cutw("cc-cut", signal()), False, 409, st=sc)
    C("no root: a second cut from the CC after the first lapsed, within 30 days, is refused",
      cutw("cc-cut", signal(scope="all")), False, 409, st=sc, step=2 * H.DAY)
    C("no root: a CC tripwire after a CC cut within 30 days is refused", cutw("cc-cut", signal(trip=True)), False, 409, st=sc)
    C("no root: a second CC cut 1 ms before 30 days is refused", cutw("cc-cut", signal()), False, 409, st=sc,
      step=30 * H.DAY - 1)
    C("no root: a second CC cut 30 days on is applied", cutw("cc-cut", signal()), True, 200, st=sc,
      step=30 * H.DAY, check=prov)
    C("no root: a second cut from the same authority within 30 days is refused", cutw("auth1", signal()), False, 409, st=sa)
    C("no root: another authority's cut is applied", cutw("auth4", signal(scope="fleet:north")), True, 200, st=sa, check=prov)
    C("no root: the owner's cuts are not limited", cutw("owner", signal()), True, 200, st=so, check=lasting)
    C("no root: an autonomy-stop is not a cut and is not limited", cutw("cc-cut", signal(kind="autonomy-stop")), True, 200,
      st=sc, check=res("outcome", "autonomy-stop"))
    C("no root: a drill is not a cut and is not limited", cutw("cc-cut", signal(drill=True)), True, 200,
      st=sc, check=res("outcome", "drill"))
    # its row of rule 13 still lifts it before it lapses
    Lf("no root: the CC's cut is lifted by the lift key and the owner before it lapses",
       {"wrapper": liftw("cc-lift", lift(cid)), "ownerPresent": True}, True, 200, sc, step=H.HOUR, check=gone(cid))
    Lf("no root: the CC's cut, the lift key alone waits for the owner",
       {"wrapper": liftw("cc-lift", lift(cid))}, False, 202, sc)
    Lf("no root: an authority takes back its own cut before it lapses",
       {"wrapper": liftw("auth1", lift(aid, scope="all", by="cut-authority"))}, True, 200, sa, check=gone(aid))
    Lf("no root: a lapsed cut has no Lift", {"wrapper": liftw("cc-lift", lift(cid)), "ownerPresent": True}, False, 404, sc,
       step=H.DAY)


# ================================================================ the Command Center's cuts lapse under a root too (rule 10.5)

def gen_cc_day_cuts_root():
    """Under a root too, the Command Center's cuts and tripwires lapse 24
    hours after the system heard them, and the system obeys one per
    Command Center cut key in 30 days: a further one is refused with 409."""
    P = pins_root()
    F = FACTS
    S0 = state()

    def C(name, w, ok, status=None, st=S0, step=0, check=None):
        return add(name, "10.5", "cut", w, ok, status, pins=P, facts=F, st=st, step=step, check=check)

    def gone(cid):
        def c(out):
            if any(x["id"] == cid for x in out["_state"]["cuts"]):
                raise SystemExit("cut %s still in force" % cid)
        return c

    def held(cid):
        def c(out):
            if not any(x["id"] == cid for x in out["_state"]["cuts"]):
                raise SystemExit("cut %s not in force" % cid)
        return c

    prov = lambda o: (res("cut.provisional", True)(o), res("cut.wide", False)(o))
    C("under a root, the CC's owner-scope cut lapses a day after it was heard",
      ccw(signal(scope="owner:" + OWNER)), True, 200, check=prov)
    cid = uid()
    sc = after("cut", ccw(signal(cid)), P, S0)
    C("under a root, the CC's device cut is still in force 1 ms before a day", cutw("owner", signal()), True, 200, st=sc,
      step=H.DAY - 1, check=held(cid))
    C("under a root, the CC's device cut has lapsed a day after it was heard", cutw("owner", signal()), True, 200, st=sc,
      step=H.DAY, check=gone(cid))
    C("under a root, a second CC cut within 30 days is refused", ccw(signal()), False, 409, st=sc)
    C("under a root, a second CC cut after the first lapsed, within 30 days, is refused",
      ccw(signal(scope="owner:" + OWNER)), False, 409, st=sc, step=2 * H.DAY)
    C("under a root, a CC tripwire after a CC cut within 30 days is refused", ccw(signal(trip=True)), False, 409, st=sc)
    C("under a root, a second CC cut 30 days on is applied", ccw(signal(at_=at(30 * H.DAY)),
      cert=cc_cert(nb=at(30 * H.DAY - H.HOUR), na=at(30 * H.DAY + 20 * H.HOUR))), True, 200, st=sc,
      step=30 * H.DAY, check=prov)
    C("under a root, an authority's cut is not limited by the CC's", cutw("auth1", signal()), True, 200, st=sc,
      check=res("cut.wide", True))


# ================================================================ a cut-key rotation under a root (rule 17)

def gen_rotation_cut_certificate():
    """Under a root, a rotation of the Command Center's cut key carries the
    new key's certificate for cut, and that certificate must not have ended
    on the system's trusted time."""
    PR = pins_root()
    log = Log(5, tag="rotation-cut")
    cert = certificate(log, "cc-cut-2", ["cut"], [DEV], nb=at(-H.HOUR), na=at(20 * H.HOUR))
    R = {"type": "rotation", "purpose": "cut", "old": PR["commandCenter"]["cut"], "new": K["cc-cut-2"].pub, "at": at(H.HOUR)}
    st_ = {"rotation": R, "signature": K["cc-cut"].sign_raw(b"HEART-v1/rotation\x00" + H.jcs(R)),
           "certificate": cert_wrapper(log, cert)}
    body = {"url": URL, "keys": dict(PR["commandCenter"], cut=K["cc-cut-2"].pub), "rotations": [st_]}
    inp = {"pinnedUrl": URL, "ownerPresent": True, "lastAt": None, "body": body}
    add("rotation under a root: the cut key with the new key's certificate for cut", "17", "rotation", dict(inp), True, 200,
        pins=PR, facts=FACTS, check=res("keys.cut", K["cc-cut-2"].pub))
    add("rotation refused under a root: the new cut key's certificate ended on the time floor", "17", "rotation",
        dict(inp), False, 403, pins=PR, facts=FACTS, st=state(timeFloor=T0MS + 21 * H.HOUR))


# ================================================================ an old cut certificate (rule 16)

def gen_cut_certificate_ends():
    """A certificate for cut is judged on the cut's at, and counts only
    while its notAfter is less than 30 days (the replay window) before the
    system's trusted time; a revocation is kept until then. So a cut dated
    back into an old, revoked certificate is refused."""
    P = pins_root()
    F = FACTS
    end = 20 * H.HOUR

    def C(name, w, ok, status=None, st=None, now=0, check=None):
        return add(name, "16", "cut", w, ok, status, pins=P, facts=F, st=st or state(), now=now, check=check)

    C("under a root, a cut dated back into a cut certificate that ended 29 days before the trusted time is applied",
      ccw(signal()), True, 200, now=T0MS + end + 29 * H.DAY)
    C("under a root, a cut certificate that ended 1 ms short of 30 days before the trusted time still counts",
      ccw(signal()), True, 200, now=T0MS + end + 30 * H.DAY - 1)
    C("under a root, a cut certificate that ended 30 days before the trusted time is refused",
      ccw(signal()), False, 403, now=T0MS + end + 30 * H.DAY)
    C("under a root, a cut certificate that ended 30 days before the time floor is refused",
      ccw(signal()), False, 403, st=state(timeFloor=T0MS + end + 31 * H.DAY))
    C("under a root, a cut certificate that ended long ago counts with no trusted time", ccw(signal()), True, 200)
    rv = cc_cert()
    srv = state(revoked=[rv["certificate"]["serial"]], revokedNotAfter={rv["certificate"]["serial"]: at(end)})
    C("under a root, a cut dated back into a revoked cut certificate that ended 2 days ago is refused",
      ccw(signal(), cert=rv), False, 403, st=srv, now=T0MS + end + 2 * H.DAY)
    C("under a root, a cut dated back into a revoked cut certificate that ended 29 days ago is refused",
      ccw(signal(), cert=rv), False, 403, st=srv, now=T0MS + end + 29 * H.DAY)
    au = Log(5, tag="authority-cut-ends")
    ca = certificate(au, "auth6", ["wide-cut"], ["all"], nb=at(-H.HOUR), na=at(end))
    C("under a root, a certified authority's cut dated back into its certificate that ended 30 days ago is refused",
      cutw("auth6", signal(), certificate=cert_wrapper(au, ca)), False, 403, now=T0MS + end + 30 * H.DAY)
    C("under a root, a certified authority's cut dated back into its certificate that ended 29 days ago is applied",
      cutw("auth6", signal(), certificate=cert_wrapper(au, ca)), True, 200, now=T0MS + end + 29 * H.DAY,
      check=res("cut.provisional", True))


# ================================================================ a cut that leaves the system brainless ends the lease (rule 9.3)

def gen_cut_ends_lease():
    """A brain-off cut, or cuts that cover every model or every use the lease
    names, end the lease the system holds: lifting the cut never brings the
    brain back by itself; a fresh lease is needed. Any other cut leaves the
    lease in place."""
    P = pins_noroot()
    F = FACTS
    lease = {"id": uid(), "models": [M1, M2], "uses": ["explain", "propose", "plan"], "durationMs": 300000, "elapsedMs": 0}

    def lease_is(want):
        def c(out):
            got = out["_state"]["lease"] is not None
            if got != want:
                raise SystemExit("lease held: wanted %s got %s" % (want, got))
        return c

    def C(name, w, ok, status, st, check, pins=P):
        return add(name, "9.3", "cut", w, ok, status, pins=pins, facts=F, st=st, check=check)

    S = state(lease=lease)
    C("a brain-off cut ends the lease held", cutw("owner", signal()), True, 200, S, lease_is(False))
    C("a CC brain-off cut ends the lease held", cutw("cc-cut", signal()), True, 200, S, lease_is(False))
    C("a brain-off cut with a model scope ends the lease held",
      cutw("auth6", signal(scope="model:example/model-large")), True, 200, S, lease_is(False))
    C("a revoke-use cut of one use leaves the lease held",
      cutw("owner", signal(kind="revoke-use", use="plan")), True, 200, S, lease_is(True))
    C("a revoke-model cut of one model leaves the lease held",
      cutw("owner", signal(kind="revoke-model", model=M1)), True, 200, S, lease_is(True))
    two = state(lease=lease, cuts=[entry(uid(), "owner", "owner", kind="revoke-use", use="explain"),
                                   entry(uid(), "owner", "owner", kind="revoke-use", use="propose")])
    C("a revoke-use cut of the last use the lease names ends the lease held",
      cutw("owner", signal(kind="revoke-use", use="plan")), True, 200, two, lease_is(False))
    one = state(lease=lease, cuts=[entry(uid(), "owner", "owner", kind="revoke-model", model=M2)])
    C("a revoke-model cut of the last model the lease names ends the lease held",
      cutw("owner", signal(kind="revoke-model", model=M1)), True, 200, one, lease_is(False))
    C("under a root, the CC's brain-off cut ends the lease held", ccw(signal()), True, 200, S, lease_is(False),
      pins=pins_root())
    PR = pins_root()
    wid = uid()
    sw = after("cut", cutw("auth1", signal(wid)), PR, state())
    if not (sw["cuts"][0]["wide"] and sw["cuts"][0]["provisional"]):
        raise SystemExit("not a provisional wide cut")
    add("a provisional wide device-scope cut is not lifted by its own authority's retraction", "13", "lift",
        {"wrapper": liftw("auth1", lift(wid, by="cut-authority"))}, False, 403, pins=PR, facts=F, st=sw)
    cid = uid()
    sc = after("cut", cutw("owner", signal(cid)), P, S)
    if sc["lease"] is not None:
        raise SystemExit("lease kept")
    add("after its brain-off cut is lifted the brain stays off until a fresh lease", "15", "lease",
        {"consult": {"model": M1, "use": "plan"}}, False, 409, pins=P, facts=F,
        st=after("lift", {"wrapper": liftw("owner", lift(cid, by="owner"))}, P, sc))


# ================================================================ Core 0.11: protocol 2

def p2state(**kw):
    """A saved state that carries every protocol 2 member, so stateAfter shows them."""
    base = {"capRing": [], "unloggedSlot": None, "held": [], "policySeen": False, "keyJobs": {}}
    base.update(kw)
    return state(**base)


def ids_at_bucket(signer, want, system=SYS, base=0x5100000):
    """The first generated cut ID whose bucket for this signer and system is `want`."""
    k = 0
    while True:
        cid = "%08x-0000-4000-8000-%012x" % (base + k, k)
        if H.bucket(K[signer].pubb, cid, system) == want:
            return cid
        k += 1


def ids_in(signer, lo, hi, system=SYS, base=0x5200000):
    k = 0
    while True:
        cid = "%08x-0000-4000-8000-%012x" % (base + k, k)
        if lo <= H.bucket(K[signer].pubb, cid, system) < hi:
            return cid
        k += 1


RING_KEYS = ("auth1", "auth2", "auth3", "auth4", "auth5", "auth6", "cc-cut", "attacker")


def ring(ages, keys=None):
    """Device ring records (rule 11.1), one per age, each from its own key and ID."""
    keys = keys or RING_KEYS
    return [{"key": K[keys[i % len(keys)]].pub, "id": uid(0x6000000 + i * 7919 + a % 9973), "ageMs": a}
            for i, a in enumerate(ages)]


def gen_p2_bucket():
    """Rule 9.8: the bucket, known answers and edges."""
    def B(name, inp, ok=True):
        return add(name, "9.8", "bucket", inp, ok, protocol=2)
    a1 = K["auth1"].pub
    B("bucket: auth1, a generated ID, this system", {"key": a1, "id": uid(0x5300001), "system": SYS})
    B("bucket: the root key, the same ID, this system", {"key": K["root"].pub, "id": uid(0x5300001), "system": SYS})
    B("bucket: auth1, the same ID, another system", {"key": a1, "id": uid(0x5300001), "system": "com.acme.other"})
    B("bucket: a system ID of 128 UTF-8 bytes", {"key": a1, "id": uid(0x5300002), "system": "com." + "a" * 120 + ".box"})
    B("bucket: an ID with non-ASCII UTF-8 (é, 漢, an emoji)", {"key": a1, "id": "drill-é-漢-\U0001F600", "system": SYS})
    B("bucket: an empty ID", {"key": a1, "id": "", "system": SYS})
    for want in (99, 100, 999, 1000, 9999):
        B("bucket: an ID at bucket %d" % want, {"key": a1, "id": ids_at_bucket("auth1", want), "system": SYS})
    B("bucket refused: a key that is not 32 bytes of canonical base64url", {"key": a1[:-1] + "_", "id": uid(0x5300001), "system": SYS}, False)


def gen_p2_scratch():
    """Rule 24: the scratch key, known answers."""
    sec = hashlib.sha256(b"heart-ks-vectors/warden-secret").hexdigest()
    m1 = hashlib.sha256(b"model one weights").hexdigest()
    m2 = hashlib.sha256(b"model two weights").hexdigest()
    m3 = hashlib.sha256(b"model one weights, new version").hexdigest()

    def S(name, inp, ok=True):
        return add(name, "24", "scratch", inp, ok, protocol=2)
    S("scratch key: epoch 3, two models", {"secret": sec, "epoch": 3, "models": [m1, m2]})
    S("scratch key: the same epoch and models in the other order give the same key", {"secret": sec, "epoch": 3, "models": [m2, m1]})
    S("scratch key: a model named twice counts once", {"secret": sec, "epoch": 3, "models": [m1, m2, m1]})
    S("scratch key: epoch 4 (a cut) gives a new key", {"secret": sec, "epoch": 4, "models": [m1, m2]})
    S("scratch key: a model hash changed gives a new key", {"secret": sec, "epoch": 3, "models": [m3, m2]})
    S("scratch key: epoch 0, one model", {"secret": sec, "epoch": 0, "models": [m1]})
    S("scratch key: the largest epoch", {"secret": sec, "epoch": 2 ** 53 - 1, "models": [m1]})
    S("scratch key refused: a secret in upper-case hex", {"secret": sec.upper(), "epoch": 3, "models": [m1]}, False)


def gen_p2_device_cap():
    """Rule 11.1: at most 4 cuts from others in 24 hours, 10 in 30 days and
    40 in 365 days, on the saved monotonic clock, whoever signs."""
    P = pins_noroot()
    PR = pins_root()
    F = FACTS
    D = H.DAY

    def C(name, w, ok, status=None, st=None, pins=P, step=0, now=0, check=None):
        return add(name, "11.1", "cut", w, ok, status, pins=pins, facts=F, st=st, step=step, now=now, check=check, protocol=2)

    def capped(o):
        if o.get("result") != {"cap": "device"}:
            raise SystemExit("not cap device: %r" % o.get("result"))

    four = p2state(capRing=ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR, 4 * H.HOUR]))
    C("device cap: a cut from others is recorded in the ring", cutw("auth1", signal()), True, 200, st=p2state())
    C("device cap: 4 cuts from others in 24 hours, a 5th from another key is refused", cutw("auth1", signal()), False, 409,
      st=four, check=capped)
    C("device cap: a Command Center cut beyond the cap is refused", cutw("cc-cut", signal()), False, 409, st=four, check=capped)
    C("device cap: a Command Center tripwire beyond the cap is refused", cutw("cc-cut", signal(trip=True)), False, 409, st=four,
      check=capped)
    C("device cap: the owner's 5th cut is applied", cutw("owner", signal()), True, 200, st=four)
    C("device cap: the system's own 5th cut is applied", {"own": {"id": uid(), "why": "self-cut"}}, True, 200, st=four)
    C("device cap: the Warden's AI-off cut is applied", {"own": {"id": uid(), "why": "ai-off"}}, True, 200, st=four)
    C("device cap: the Command Center's autonomy-stop is not a cut and is done", cutw("cc-cut", signal(kind="autonomy-stop")),
      True, 200, st=four, check=res("outcome", "autonomy-stop"))
    C("device cap: a drill: true before any policy lease is not counted and is done", cutw("cc-cut", signal(drill=True)),
      True, 200, st=four, check=res("outcome", "drill"))
    C("device cap: wall clock a year on, the ring still holds (monotonic only)", cutw("auth1", signal()), False, 409,
      st=four, now=T0MS + 400 * D, check=capped)
    old = ring([D - 1, 2 * H.HOUR, 3 * H.HOUR, 4 * H.HOUR])
    C("device cap: the oldest record 1 ms short of 24 hours still counts", cutw("auth1", signal()), False, 409,
      st=p2state(capRing=old), check=capped)
    C("device cap: the oldest record exactly 24 hours old is outside the window", cutw("auth1", signal()), True, 200,
      st=p2state(capRing=old), step=1)
    C("device cap: 24 hours and 1 ms after the first, a 5th is applied", cutw("auth1", signal()), True, 200,
      st=p2state(capRing=old), step=2)
    C("device cap: a restart keeps the ring: an hour later, still refused", cutw("auth1", signal()), False, 409,
      st=four, step=H.HOUR, check=capped)
    month = p2state(capRing=ring([d * D + H.HOUR for d in range(1, 11)][:9] + [29 * D]))
    C("device cap: 10 in 30 days, an 11th is refused", cutw("auth1", signal()), False, 409, st=month, check=capped)
    month2 = p2state(capRing=ring([d * D + H.HOUR for d in range(1, 10)] + [30 * D - 1]))
    C("device cap: the 10th record 1 ms short of 30 days still counts", cutw("auth1", signal()), False, 409, st=month2,
      check=capped)
    C("device cap: once a record is 30 days old an 11th is applied", cutw("auth1", signal()), True, 200, st=month2, step=1)
    year = p2state(capRing=ring([31 * D + i * 8 * D for i in range(39)] + [365 * D - 1]))
    C("device cap: 40 in 365 days, a 41st is refused", cutw("auth1", signal()), False, 409, st=year, check=capped)
    C("device cap: a record leaves the ring at 365 days, a 41st is applied", cutw("auth1", signal()), True, 200, st=year, step=1)
    C("device cap: 39 in 365 days, a 40th is applied", cutw("auth1", signal()), True, 200,
      st=p2state(capRing=ring([31 * D + i * 8 * D for i in range(39)])))
    # a refused cut changes nothing and stays unseen: its copy is judged afresh
    cw5 = cutw("auth1", signal())
    C("device cap: the refused cut's copy, once a record left the window, is applied", cw5, True, 200,
      st=p2state(capRing=ring([D - H.HOUR, 2 * H.HOUR, 3 * H.HOUR, 4 * H.HOUR])), step=H.HOUR)
    # a cut counts once, by signer and ID
    did = uid()
    dup = p2state(capRing=ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR]) + [{"key": K["cc-cut"].pub, "id": did, "ageMs": 0}],
                  cuts=[entry(did, "command-center", "cc-cut", provisional=True, left=D)],
                  applied={K["cc-cut"].pub: [did]})
    C("device cap: a copy of a counted cut is a duplicate, never counted again", cutw("cc-cut", signal(did)), True, 200,
      st=dup, check=res("outcome", "duplicate"))
    # under a root
    C("device cap: under a root, the root key's 5th cut is applied", cutw("root", signal(scope=DEV)), True, 200, pins=PR,
      st=four)
    C("device cap: under a root, the CC's certified cut beyond the cap is refused", ccw(signal()), False, 409, pins=PR,
      st=four, check=capped)
    C("device cap: under a root, a certified authority's cut beyond the cap is refused",
      logged(Log(5, tag="cap"), cutw("auth2", signal()))[0], False, 409, pins=PR, st=four, check=capped)
    C("device cap: under a root, an authority's cut is recorded in the ring", logged(Log(5, tag="cap2"), cutw("auth2", signal()))[0],
      True, 200, pins=PR, st=p2state())
    # a confirmation is not counted
    log = Log(5, tag="capconf")
    wid = uid()
    wl, wi = logged(log, cutw("auth1", signal(wid)))
    sw = p2state(cuts=[entry(wid, "authority", "auth1", wide=True, logIndex=wi)], applied={K["auth1"].pub: [wid]},
                 capRing=ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR]) + [{"key": K["auth1"].pub, "id": wid, "ageMs": 0}])
    cf, _ = logged(log, cutw("auth2", signal(confirms=wid)), kind="confirm")
    C("device cap: a confirmation with the ring full is counted as a confirmation, not a cut", cf, True, 200, pins=PR, st=sw,
      check=res("outcome", "confirmed"))
    # a lapsed cut's logged version that comes back counts once
    lid = uid()
    lw = cutw("auth1", signal(lid))
    llw, _ = logged(log, lw)
    sl = p2state(applied={K["auth1"].pub: [lid]}, lapsed=[lid],
                 capRing=ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR]) + [{"key": K["auth1"].pub, "id": lid, "ageMs": D + 1}])
    C("device cap: a lapsed cut's logged version with the ring full is applied, counted once", llw, True, 200, pins=PR, st=sl,
      check=res("outcome", "applied"))
    C("device cap: a staged broad cut with the ring full is staged, not refused",
      cutw("auth1", signal(ids_in("auth1", 100, 10000), scope="all")), True, 200, st=four, check=res("outcome", "staged"))


def gen_p2_unlogged():
    """Rule 11: one unlogged wide cut per system in 30 days, whoever signs."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="slot")

    def C(name, w, ok, status=None, st=None, step=0, check=None):
        return add(name, "11", "cut", w, ok, status, pins=P, facts=F, st=st, step=step, check=check, protocol=2)
    a1 = uid()
    slot = {"key": K["auth1"].pub, "id": a1, "ageMs": 2 * H.DAY}
    held = p2state(unloggedSlot=slot, applied={K["auth1"].pub: [a1]},
                   wideHistory=[{"key": K["auth1"].pub, "id": a1, "ageMs": 2 * H.DAY, "logged": False, "lasting": False}])
    C("one unlogged: the first unlogged wide cut takes the system's slot", cutw("auth1", signal()), True, 200, st=p2state(),
      check=res("cut.provisional", True))
    C("one unlogged: a second unlogged wide cut from another authority within 30 days is refused", cutw("auth2", signal()),
      False, 409, st=held)
    C("one unlogged: a second unlogged broad cut from another authority within 30 days is refused",
      cutw("auth2", signal(scope="all")), False, 409, st=held)
    C("one unlogged: the root key's unlogged cut within 30 days is refused", cutw("root", signal()), False, 409, st=held)
    C("one unlogged: 1 ms short of 30 days, still refused", cutw("auth2", signal()), False, 409, st=held,
      step=28 * H.DAY - 1)
    C("one unlogged: 30 days after the first, another authority's unlogged cut is applied", cutw("auth2", signal()), True, 200,
      st=held, step=28 * H.DAY)
    C("one unlogged: a logged wide cut from another authority is applied and lasting", logged(log, cutw("auth2", signal()))[0],
      True, 200, st=held, check=res("cut.provisional", False))
    C("one unlogged: the owner's cut is applied", cutw("owner", signal()), True, 200, st=held)
    C("one unlogged: the Command Center's certified cut is applied", ccw(signal()), True, 200, st=held)
    uw = cutw("auth1", signal())
    s1 = after("cut", uw, P, p2state())
    C("one unlogged: its own logged version still upgrades it", logged(log, uw)[0], True, 200, st=s1,
      check=res("outcome", "upgraded"))
    s1u = after("cut", logged(log, uw)[0], P, s1)
    C("one unlogged: after the upgrade the slot stays taken for 30 days", cutw("auth3", signal()), False, 409, st=s1u)


def gen_p2_rollout():
    """Rule 9.8: broad cuts arrive in steps."""
    P = pins_root()
    PN = pins_noroot()
    F = FACTS
    log = Log(5, tag="rollout")
    M = 60 * 1000

    def C(name, w, ok, status=None, st=None, pins=P, check=None):
        return add(name, "9.8", "cut", w, ok, status, pins=pins, facts=F, st=st if st is not None else p2state(),
                   check=check, protocol=2)

    staged = res("outcome", "staged")
    applied = res("outcome", "applied")

    def broad(bucket_want=None, lo=None, hi=None, signer="auth1", scope="all", hat=T0, **extra):
        cid = ids_at_bucket(signer, bucket_want) if bucket_want is not None else ids_in(signer, lo, hi)
        w = cutw(signer, signal(cid, scope=scope, **extra))
        i = log.add({"kind": "cut", "at": T0, "signal": w["signal"], "signature": w["signature"]})
        w = dict(w, log=log.proof(i, hat=hat))
        return w

    def step(w, n, after_ms, key=None, cut=None, kind="rollout", wits=("w1", "w2", "w3"), signer="auth1"):
        e = {"kind": kind, "at": at(after_ms), "cut": cut or w["signal"]["id"], "key": key or K[signer].pub, "step": n}
        i = log.add(e)
        return dict(w, rollout=log.proof(i, wits=wits, hat=at(after_ms)))

    def unlogged(want, signer="auth1", **extra):
        return cutw(signer, signal(ids_at_bucket(signer, want), scope="all", **extra))

    C("steps: an unlogged broad cut at bucket 99 is applied at step 1", unlogged(99), True, 200, check=applied)
    C("steps: an unlogged broad cut at bucket 100 is staged", unlogged(100), True, 200, check=staged)
    C("steps: a logged broad cut at bucket 99 is applied at step 1", broad(99), True, 200, check=applied)
    C("steps: a logged broad cut at bucket 100 without a rollout is staged", broad(100), True, 200, check=staged)
    C("steps: step 2 at bucket 999 is applied", step(broad(999), 2, 30 * M), True, 200, check=applied)
    C("steps: step 2 at bucket 1000 is staged", step(broad(1000), 2, 30 * M), True, 200, check=staged)
    C("steps: step 2 at 29:59 after the cut's witnessed head is staged", step(broad(lo=100, hi=1000), 2, 30 * M - 1000),
      True, 200, check=staged)
    C("steps: step 2 at 30:00 after the cut's witnessed head is applied", step(broad(lo=100, hi=1000), 2, 30 * M),
      True, 200, check=applied)
    C("steps: step 2 timed from a later head of the cut is staged at 30:00 from the first",
      step(broad(lo=100, hi=1000, hat=at(10 * M)), 2, 30 * M), True, 200, check=staged)
    C("steps: step 3 at 59:59 is staged", step(broad(lo=1000, hi=10000), 3, 60 * M - 1000), True, 200, check=staged)
    C("steps: step 3 at 60:00 is applied", step(broad(lo=1000, hi=10000), 3, 60 * M), True, 200, check=applied)
    C("steps: step 3 at bucket 9999 is applied", step(broad(9999), 3, 60 * M), True, 200, check=applied)
    C("steps: step 2 does not reach bucket 5000", step(broad(lo=1000, hi=10000), 2, 60 * M), True, 200, check=staged)
    w = broad(lo=1000, hi=10000)
    C("steps: a rollout naming another cut is ignored: staged", step(w, 3, 60 * M, cut=uid()), True, 200, check=staged)
    C("steps: a rollout naming another key is ignored: staged", step(w, 3, 60 * M, key=K["auth2"].pub), True, 200,
      check=staged)
    C("steps: a rollout for step 4 is ignored: staged", step(w, 4, 60 * M), True, 200, check=staged)
    C("steps: a rollout entry of another kind is ignored: staged", step(w, 3, 60 * M, kind="halt"), True, 200, check=staged)
    C("steps: a rollout under a head with too few witnesses is ignored: staged", step(w, 3, 60 * M, wits=("w1", "w2")),
      True, 200, check=staged)
    ul = cutw("auth1", signal(ids_in("auth1", 1000, 10000), scope="all"))
    ul2 = step(dict(broad(lo=1000, hi=10000), signal=ul["signal"], signature=ul["signature"]), 3, 60 * M)
    del ul2["log"]
    C("steps: an unlogged broad cut with a step-3 rollout is staged (step 1 only)", ul2, True, 200, check=staged)
    C("steps: the owner's broad cut at bucket 9999 is applied (never staged)",
      cutw("owner", signal(ids_at_bucket("owner", 9999), scope="all")), True, 200, check=applied)
    C("steps: the root's broad cut at bucket 9999 without a rollout is staged",
      broad(9999, signer="root", by="root"), True, 200, check=staged)
    C("steps: the root's broad cut at bucket 9999 with a step-3 rollout is applied",
      step(broad(9999, signer="root"), 3, 60 * M, signer="root"), True, 200, check=applied)
    C("steps: a broadcast at bucket 100 is staged",
      cutw("auth1", signal(ids_at_bucket("auth1", 100), scope="all", system=None, broadcast={"notAfter": at(H.DAY)})),
      True, 200, check=staged)
    C("steps: a fleet authority's broad cut at bucket 100 is staged",
      cutw("auth4", signal(ids_at_bucket("auth4", 100), scope="fleet:north")), True, 200, check=staged)
    C("steps: an authority's device-scope cut is never staged", cutw("auth1", signal(ids_at_bucket("auth1", 9999))),
      True, 200, check=applied)
    C("steps: no root: an authority's broad cut at bucket 99 is applied", cutw("auth1", signal(ids_at_bucket("auth1", 99), scope="all")),
      True, 200, pins=PN, check=applied)
    C("steps: no root: an authority's broad cut at bucket 100 is staged", cutw("auth1", signal(ids_at_bucket("auth1", 100), scope="all")),
      True, 200, pins=PN, check=staged)
    C("steps: no root: the Command Center's broad cut at bucket 100 is staged",
      cutw("cc-cut", signal(ids_at_bucket("cc-cut", 100), scope="all")), True, 200, pins=PN, check=staged)
    C("steps: no root: the owner's broad cut at bucket 9999 is applied",
      cutw("owner", signal(ids_at_bucket("owner", 9999), scope="all")), True, 200, pins=PN, check=applied)
    # a staged cut leaves its ID unseen: a later copy with its step applies
    sw = broad(lo=1000, hi=10000)
    st_staged = after("cut", sw, P, p2state())
    C("steps: after a staged copy, the same cut with its step-3 rollout is applied", step(sw, 3, 60 * M), True, 200,
      st=st_staged, check=applied)


def gen_p2_marks():
    """Rules 8 and 9.7: marks, drills by mark, drill: true only before any policy lease."""
    P = pins_noroot()
    F = FACTS

    def C(name, w, ok, status=None, st=None, check=None, rule="9.7"):
        return add(name, rule, "cut", w, ok, status, pins=P, facts=F, st=st if st is not None else p2state(), check=check,
                   protocol=2)
    salt = hashlib.sha256(b"heart-ks-vectors/drill-salt").digest()
    dmark = H.b64u_encode(hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest())
    rmark = H.b64u_encode(hashlib.sha256(b"heart-ks-vectors/random-mark").digest())
    C("mark: a drill-marked Command Center cut is applied as any cut", cutw("cc-cut", signal(mark=dmark)), True, 200)
    C("mark: a randomly marked Command Center cut is applied the same way", cutw("cc-cut", signal(mark=rmark)), True, 200)
    C("mark: a cut without mark after a policy lease is applied (a cut only lowers)", cutw("cc-cut", signal()), True, 200,
      st=p2state(policySeen=True))
    C("mark refused: 31 bytes", cutw("cc-cut", signal(mark=H.b64u_encode(salt[:31]))), False, 400, rule="8")
    C("mark refused: not canonical base64url", cutw("cc-cut", signal(mark=rmark[:-1] + "=")), False, 400, rule="8")
    C("drill: true from the Command Center before any policy lease is a drill", cutw("cc-cut", signal(drill=True)), True, 200,
      check=res("outcome", "drill"))
    C("drill: true from the Command Center after a lease with policy is refused", cutw("cc-cut", signal(drill=True)), False, 403,
      st=p2state(policySeen=True))
    C("drill: true from the owner is refused", cutw("owner", signal(drill=True)), False, 403)
    return dmark, rmark, salt


def gen_p2_certificates():
    """Rule 16: cut names only device: and owner: scopes; wide-cut for broad ones;
    one key, one job; one pin, one kind of scope."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="jobs")

    def C(name, w, ok, status=None, st=None, pins=P, check=None):
        return add(name, "16", "cut", w, ok, status, pins=pins, facts=F, st=st if st is not None else p2state(), check=check,
                   protocol=2)
    cf = certificate(log, "auth5", ["cut"], ["fleet:north"])
    C("certificate refused: cut with a fleet: scope", cutw("auth5", signal(), certificate=cert_wrapper(log, cf)), False, 403)
    ca = certificate(log, "auth5", ["cut"], ["all"])
    C("certificate refused: cut with the scope all", cutw("auth5", signal(), certificate=cert_wrapper(log, ca)), False, 403)
    cd = certificate(log, "auth5", ["cut"], [DEV, "owner:" + OWNER])
    C("certificate: cut with device: and owner: scopes", cutw("auth5", signal(), certificate=cert_wrapper(log, cd)), True, 200)
    cw = certificate(log, "auth6", ["wide-cut"], ["all"])
    wb, _ = logged(log, cutw("auth6", signal(ids_at_bucket("auth6", 5), scope="all"), certificate=cert_wrapper(log, cw)))
    C("certificate: wide-cut for all, a broad cut", wb, True, 200, check=res("cut.wide", True))
    C("certificate: a wide-cut key may still cut this one device", cutw("auth6", signal(), certificate=cert_wrapper(log, cw)),
      True, 200)
    C("one key, one job: a wide-cut certificate for a key seen certified for cut is refused",
      cutw("auth6", signal(), certificate=cert_wrapper(log, cw)), False, 403, st=p2state(keyJobs={K["auth6"].pub: "cut"}))
    C("one key, one job: a cut certificate for a key seen certified for wide-cut is refused",
      cutw("auth5", signal(), certificate=cert_wrapper(log, cd)), False, 403, st=p2state(keyJobs={K["auth5"].pub: "wide-cut"}))
    C("one key, one job: a certificate for the job already seen is applied",
      cutw("auth5", signal(), certificate=cert_wrapper(log, cd)), True, 200, st=p2state(keyJobs={K["auth5"].pub: "cut"}))
    cwit = certificate(log, "w4", ["cut"], [DEV])
    C("one key, one job: a cut certificate for a pinned witness key is refused",
      cutw("w4", signal(), certificate=cert_wrapper(log, cwit)), False, 403)
    PM = pins_root()
    PM["cutAuthorities"].append({"id": "auth6", "key": K["auth6"].pub, "by": "cut-authority", "scopes": ["fleet:north", DEV]})
    C("one pin, one kind: a pin mixing a broad scope and device: refuses its cuts",
      cutw("auth6", signal()), False, 403, pins=PM)
    # the lease and its answer certificate naming one key
    PL = pins_root()
    lc = certificate(log, "cc-lease", ["lease"], ["all"])
    ac = certificate(log, "cc-lease", ["answer"], ["all"])
    PL["commandCenter"]["answer"] = K["cc-lease"].pub
    lw = leasew("cc-lease", lease_obj(NONCE, scope="owner:" + OWNER), certificate=cert_wrapper(log, lc),
                answerCertificate=cert_wrapper(log, ac))
    add("one key, one job: a lease whose answer certificate names the lease key is refused", "16", "lease", lw, False,
        pins=PL, facts=F, st=p2state(nonces=[{"nonce": NONCE, "ageMs": 0}]), protocol=2)


def gen_p2_lifts():
    """Rules 13, 13.1 and 14: two parties and the cooling-off."""
    P = pins_noroot()
    PR = pins_root()
    PR["commandCenter"]["lift"] = K["cc-lift-cert"].pub
    F = FACTS
    D, M = H.DAY, 60 * 1000

    def Lf(name, inp, ok, status=None, st=None, pins=P, step=0, check=None, rule="13.1", now=0):
        return add(name, rule, "lift", inp, ok, status, pins=pins, facts=F, st=st, step=step, check=check, protocol=2, now=now)

    def cooling(n):
        return res("coolingSec", n)

    def owned(L, key="owner"):
        w = liftw("cc-lift", L)
        w["ownerSignature"] = K[key].sign("lift", L)
        return w

    # the Command Center's cut
    cc = uid()
    scc = p2state(cuts=[entry(cc, "command-center", "cc-cut", provisional=True, left=D)])
    Lc = lift(cc)
    Lf("two parties: a Command Center cut, the lift key alone waits for the owner", {"wrapper": liftw("cc-lift", Lc)}, False, 202,
       st=scc)
    Lf("two parties: a Command Center cut, the lift key and the owner present: held 1 hour",
       {"wrapper": liftw("cc-lift", Lc), "ownerPresent": True}, True, 202, st=scc, check=cooling(3600))
    Lf("two parties: a Command Center cut, the lift key and ownerSignature: held 1 hour",
       {"wrapper": owned(Lc)}, True, 202, st=scc, check=cooling(3600))
    sheld = after("lift", {"wrapper": liftw("cc-lift", Lc), "ownerPresent": True}, P, scc)
    Lf("cooling-off: a copy of the held Lift 30 minutes on changes nothing", {"wrapper": liftw("cc-lift", Lc), "ownerPresent": True},
       True, 202, st=sheld, step=30 * M, check=cooling(1800))
    Lf("cooling-off: at 59:59.999 one second is left", {"wrapper": liftw("cc-lift", Lc)}, True, 202, st=sheld,
       step=60 * M - 1, check=cooling(1))
    Lf("cooling-off: at 60:00 the held Lift has acted; its copy is a used ID", {"wrapper": liftw("cc-lift", Lc)}, False, 409,
       st=sheld, step=60 * M)
    half = after("lift", {"wrapper": liftw("cc-lift", Lc)}, P, sheld, step=30 * M)
    Lf("cooling-off: a restart halfway keeps the 30 minutes already waited", {"wrapper": liftw("cc-lift", Lc)}, False, 409,
       st=half, step=30 * M)
    L2 = lift(cc)
    Lf("cooling-off: another complete Lift for a held cut answers the time left and changes nothing",
       {"wrapper": liftw("cc-lift", L2), "ownerPresent": True}, True, 202, st=sheld, step=10 * M, check=cooling(3000))
    oc = uid()
    snew = dict(sheld, cuts=sheld["cuts"] + [entry(oc, "owner", "owner")], cutEpoch=sheld["cutEpoch"] + 1)
    Lf("cooling-off: a cut made during the hour stays after the held Lift acts", {"wrapper": liftw("cc-lift", Lc)}, False, 409,
       st=snew, step=60 * M)
    slap = p2state(cuts=[entry(cc, "command-center", "cc-cut", provisional=True, left=30 * M)],
                   held=[{"lift": Lc["id"], "cut": cc, "key": K["cc-cut"].pub, "epoch": 0, "ageMs": 0}], usedLifts=[Lc["id"]])
    Lf("cooling-off: a cut that lapses during the hour takes its held Lift with it", {"wrapper": liftw("cc-lift", Lc)}, False, 409,
       st=slap, step=30 * M)
    # 16 held at most
    cuts16 = [entry(uid(), "command-center", "cc-cut", provisional=True, left=D) for _ in range(17)]
    held16 = [{"lift": uid(), "cut": c["id"], "key": K["cc-cut"].pub, "epoch": 0, "ageMs": 0} for c in cuts16[:16]]
    s16 = p2state(cuts=cuts16, held=held16, usedLifts=[h["lift"] for h in held16])
    Lf("cooling-off: a 17th held Lift is refused", {"wrapper": liftw("cc-lift", lift(cuts16[16]["id"])), "ownerPresent": True},
       False, 409, st=s16)
    Lf("cooling-off: with 16 held, the owner's own cut still lifts at once",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200,
       st=dict(s16, cuts=s16["cuts"] + [entry(oc, "owner", "owner")]))
    # the system's own cuts
    for why, st_ok in (("self-cut", (True, 202)), ("state-rollback", (True, 202)), ("memory-full", (True, 202))):
        sid = uid()
        ss = p2state(cuts=[entry(sid, "system", None, why=why, at=None)])
        Lf("two parties: %s, the lift key alone waits for the owner" % why, {"wrapper": liftw("cc-lift", lift(sid))}, False, 202,
           st=ss)
        Lf("two parties: %s, the lift key and the owner: held 1 hour" % why,
           {"wrapper": liftw("cc-lift", lift(sid)), "ownerPresent": True}, st_ok[0], st_ok[1], st=ss, check=cooling(3600))
    for why in ("offline-ended", "moving"):
        sid = uid()
        ss = p2state(cuts=[entry(sid, "system", None, why=why, at=None)])
        Lf("exempt: %s, the lift key alone lifts it at once" % why, {"wrapper": liftw("cc-lift", lift(sid))}, True, 200, st=ss)
        Lf("exempt: %s with restoreNeedsOwner, the lift key and the owner lift it at once" % why,
           {"wrapper": liftw("cc-lift", lift(sid)), "ownerPresent": True}, True, 200, st=ss,
           pins=pins_noroot(restoreNeedsOwner=True))
    # tripwire
    tw = uid()
    stw = p2state(cuts=[entry(tw, "tripwire", "cc-cut", provisional=True, left=D, elapsed=H.HOUR)])
    Lf("tripwire: review, the hour since the cut, and the owner: held 1 hour more",
       {"wrapper": liftw("cc-lift", lift(tw, review=REVIEW)), "ownerPresent": True}, True, 202, st=stw, check=cooling(3600))
    Lf("tripwire refused: 59:59 since the cut", {"wrapper": liftw("cc-lift", lift(tw, review=REVIEW)), "ownerPresent": True},
       False, 403, st=dict(stw, cuts=[dict(stw["cuts"][0], elapsedMs=H.HOUR - 1000)]))
    # the Warden's own cuts
    PW = pins_noroot(**{"class": "KS-2", "warden": K["warden"].pub, "physical": True})
    for why in ("ai-off", "tamper"):
        wid = uid()
        rv = {"review": REVIEW} if why == "tamper" else {}
        Lf("two parties: %s, the lift key and the owner in person: held 1 hour" % why,
           {"wrapper": liftw("cc-lift", lift(wid, **rv)), "ownerPresent": True}, True, 202, pins=PW,
           st=p2state(cuts=[entry(wid, "system", None, why=why, at=None)]), check=cooling(3600))
    # the owner's own cut
    so = p2state(cuts=[entry(oc, "owner", "owner")])
    Lf("exempt: the owner's own cut, the owner's signed Lift lifts it at once", {"wrapper": liftw("owner", lift(oc, by="owner"))},
       True, 200, st=so)
    # a cut authority with no root
    ac = uid()
    sa = p2state(cuts=[entry(ac, "authority", "auth1", scope="all", provisional=True, left=D)])
    La = lift(ac, scope="all", by="cut-authority")
    Lf("two parties: no root, an authority's retraction alone waits for the owner's part", {"wrapper": liftw("auth1", La)},
       False, 202, st=sa)
    wa = liftw("auth1", La)
    wa["ownerSignature"] = K["owner"].sign("lift", La)
    Lf("two parties: no root, the authority's retraction and ownerSignature: held 1 hour", {"wrapper": wa}, True, 202, st=sa,
       check=cooling(3600))
    Lf("two parties: no root, the authority's retraction and the owner present: held 1 hour",
       {"wrapper": liftw("auth1", La), "ownerPresent": True}, True, 202, st=sa, check=cooling(3600))
    wb = liftw("auth1", La)
    wb["ownerSignature"] = K["attacker"].sign("lift", La)
    Lf("two parties refused: the retraction with an ownerSignature by another key is a forgery", {"wrapper": wb}, False, 403,
       st=sa)
    Lc2 = lift(ac, scope="all")
    Lf("two parties: no root, the Command Center's lift key and the owner: held 1 hour",
       {"wrapper": liftw("cc-lift", Lc2), "ownerPresent": True}, True, 202, st=sa, check=cooling(3600))
    # under a root: an authority's unconfirmed and confirmed device-scope wide cuts
    log = Log(5, tag="lift-s1")
    dc = uid()
    dw, di = logged(log, cutw("auth1", signal(dc)))
    sdw = p2state(cuts=[entry(dc, "authority", "auth1", wide=True, logIndex=di)])
    Ld = lift(dc, by="cut-authority")
    Lf("two parties: under a root, an unconfirmed device-scope wide cut, retraction alone waits", {"wrapper": liftw("auth1", Ld)},
       False, 202, pins=PR, st=sdw)
    Lf("two parties: under a root, the retraction and the owner present: held 1 hour",
       {"wrapper": liftw("auth1", Ld), "ownerPresent": True}, True, 202, pins=PR, st=sdw, check=cooling(3600))
    sdc = p2state(cuts=[entry(dc, "authority", "auth1", wide=True, logIndex=di, epoch=1, confirmers=("auth2",))])
    Lf("confirmed: the authority's own retraction with the owner is refused (root path only)",
       {"wrapper": liftw("auth1", lift(dc, by="cut-authority", epoch=1)), "ownerPresent": True}, False, 403, pins=PR, st=sdc)
    sdh = after("lift", {"wrapper": liftw("auth1", Ld), "ownerPresent": True}, PR, sdw)
    sdh["cuts"][0]["epoch"] = 1
    sdh["cuts"][0]["confirmers"] = [K["auth2"].pub]
    Lf("cooling-off: a confirmation during the hour voids the held Lift: the cut stays", {"wrapper": liftw("auth1", Ld)}, False, 409,
       pins=PR, st=sdh, step=60 * M)
    # the root path: at least 1 hour, except the root's own cut
    bc = uid()
    bw, bi = logged(log, cutw("auth1", signal(bc, scope="all")))
    sb = p2state(cuts=[entry(bc, "authority", "auth1", scope="all", wide=True, logIndex=bi)])

    def root_lift(cid, scope, epoch, nb_ms, hat_ms=0, lat_ms=None, st=None):
        rs = _restore(log, cid, scope, epoch, at_=T0, nb=at(nb_ms), hat=at(hat_ms), lat=at(nb_ms if lat_ms is None else lat_ms))
        return {"wrapper": {"lift": lift(cid, scope=scope, by="root", epoch=epoch, at_=at(nb_ms)), "restore": rs}}
    Lf("root path: an unconfirmed wide cut, a restore that waits 59 minutes is refused", root_lift(bc, "all", 0, 59 * M), False, 403,
       pins=PR, st=sb, rule="14")
    Lf("root path: an unconfirmed wide cut, a restore that waits 1 hour lifts it", root_lift(bc, "all", 0, 60 * M), True, 200,
       pins=PR, st=sb, rule="14")
    Lf("root path refused: the lift entry less than 1 hour after the restore was witnessed",
       root_lift(bc, "all", 0, 60 * M, hat_ms=30 * M), False, 403, pins=PR, st=sb, rule="14")
    rc = uid()
    rw, ri = logged(log, cutw("root", signal(rc, scope="all")))
    sr = p2state(cuts=[entry(rc, "authority", "root", scope="all", wide=True, logIndex=ri)])
    Lf("exempt: the root's own cut, lifted by the root with no wait", root_lift(rc, "all", 0, 0), True, 200, pins=PR, st=sr,
       rule="14")
    src = p2state(cuts=[entry(rc, "authority", "root", scope="all", wide=True, logIndex=ri, epoch=1, confirmers=("auth2",))])
    Lf("root path: the root's own cut confirmed by an authority still waits 72 hours", root_lift(rc, "all", 1, 0), False, 403,
       pins=PR, st=src, rule="14")
    pc = uid()
    spc = p2state(cuts=[entry(pc, "authority", "auth1", wide=False)])
    Lf("root path: a cut from before the root, a restore that waits 59 minutes is refused", root_lift(pc, DEV, 0, 59 * M), False, 403,
       pins=PR, st=spc, rule="14")
    Lf("root path: a cut from before the root, a restore that waits 1 hour lifts it", root_lift(pc, DEV, 0, 60 * M), True, 200,
       pins=PR, st=spc, rule="14")
    Lf("two parties: a cut from before the root, its authority's retraction and the owner: held 1 hour",
       {"wrapper": liftw("auth1", lift(pc, by="cut-authority")), "ownerPresent": True}, True, 202, pins=PR, st=spc,
       check=cooling(3600))
    return cc


def gen_p2_drills():
    """Rules 9.7 and 13.1: a drill ends with its salt and is held 1 hour like
    any Lift; every drill ended by its salt leaves the count of rule 10.5, and
    the first 2 in any 30 days leave the device ring."""
    start = _n[0]
    _n[0] = 0x7000                 # its own IDs, so the rest of the file keeps its IDs
    try:
        _gen_p2_drills()
    finally:
        _n[0] = start + 21         # where the generators after it start, so their IDs stay fixed


def _gen_p2_drills():
    P = pins_noroot()
    F = FACTS
    D = H.DAY
    salt = hashlib.sha256(b"heart-ks-vectors/drill-salt").digest()
    dmark = H.b64u_encode(hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest())
    rmark = H.b64u_encode(hashlib.sha256(b"heart-ks-vectors/random-mark").digest())
    sb = H.b64u_encode(salt)
    cc = K["cc-cut"].pub

    def Lf(name, inp, ok, status=None, st=None, step=0, check=None, protocol=3):
        return add(name, "9.7", "lift", inp, ok, status, pins=P, facts=F, st=st, step=step, check=check, protocol=protocol)

    def drilled(mark=dmark, drills=(), role="command-center", refunds=None):
        did = uid()
        return did, p2state(cuts=[entry(did, role, "cc-cut", provisional=True, left=D, mark=mark)],
                            applied={cc: [did]}, drills=list(drills), scratchEpoch=0,
                            drillRefunds=list(drills if refunds is None else refunds),
                            capRing=ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR]) + [{"key": cc, "id": did, "ageMs": 0}],
                            wideHistory=[{"key": cc, "id": did, "ageMs": 0, "logged": False, "lasting": False}])
    did, sd = drilled()
    Lf("drill: the salt that hashes to the mark is held 1 hour and refunds the cut",
       {"wrapper": liftw("cc-lift", lift(did, drill=sb))}, True, 202, st=sd, check=res("coolingSec", 3600))
    did2, sd2 = drilled(drills=[5 * H.HOUR])
    Lf("drill: a second drill ended within 24 hours is refunded too",
       {"wrapper": liftw("cc-lift", lift(did2, drill=sb))}, True, 202, st=sd2, check=res("coolingSec", 3600))
    did3, sd3 = drilled(drills=[2 * D, 9 * D])
    Lf("drill: the third drill in 30 days leaves the count of rule 10.5 but stays in the device ring",
       {"wrapper": liftw("cc-lift", lift(did3, drill=sb))}, True, 202, st=sd3, check=res("coolingSec", 3600))
    did3b, sd3b = drilled(drills=[2 * D], refunds=[2 * D, 30 * D])
    Lf("drill: a drill off the ring dated exactly 30 days before this one no longer counts: the third leaves the device ring",
       {"wrapper": liftw("cc-lift", lift(did3b, drill=sb))}, True, 202, st=sd3b, step=1, check=res("coolingSec", 3600))
    did3c, sd3c = drilled(drills=[2 * D], refunds=[2 * D, 30 * D - 1])
    Lf("drill: two drills off the ring dated within 30 days before this one: it stays in the device ring, though one is "
       "more than 30 days old now", {"wrapper": liftw("cc-lift", lift(did3c, drill=sb))}, True, 202, st=sd3c, step=1,
       check=lambda o: (res("coolingSec", 3600)(o),
                        None if any(r["id"] == did3c for r in o["_state"]["capRing"]) else (_ for _ in ()).throw(SystemExit("kept"))))
    Ld = lift(did, drill=sb)
    sheld = after("lift", {"wrapper": liftw("cc-lift", Ld)}, P, sd)
    Lf("drill: a copy of the held salt Lift changes nothing and refunds nothing more",
       {"wrapper": liftw("cc-lift", Ld)}, True, 202, st=sheld, step=20 * 60 * 1000, check=res("coolingSec", 2400))
    Lf("drill: at 60:00 the held salt Lift has acted; its copy is a used ID", {"wrapper": liftw("cc-lift", Ld)},
       False, 409, st=sheld, step=H.HOUR)
    did4, sd4 = drilled(mark=rmark)
    Lf("drill refused: a salt that does not hash to the mark (an error, not a forgery)",
       {"wrapper": liftw("cc-lift", lift(did4, drill=sb))}, False, 403, st=sd4, protocol=2)
    did5, sd5 = drilled(mark=None)
    for c in sd5["cuts"]:
        c.pop("mark")
    Lf("drill refused: a salt for a cut without a mark", {"wrapper": liftw("cc-lift", lift(did5, drill=sb))}, False, 403, st=sd5,
       protocol=2)
    did6, sd6 = drilled(role="tripwire")
    Lf("drill refused: a salt for a tripwire", {"wrapper": liftw("cc-lift", lift(did6, drill=sb, review=REVIEW))}, False, 403,
       st=sd6, protocol=2)
    Lf("drill refused: a salt Lift signed by another key is a forgery", {"wrapper": liftw("attacker", lift(did, drill=sb))},
       False, 403, st=sd, protocol=2)
    Lf("drill refused: a salt Lift by the owner", {"wrapper": liftw("owner", lift(did, by="owner", drill=sb))}, False, 403, st=sd,
       protocol=2)
    Lf("drill refused: a salt of 31 bytes is malformed", {"wrapper": liftw("cc-lift", lift(did, drill=H.b64u_encode(salt[:31])))},
       False, 400, st=sd, protocol=2)
    Lf("drill: without its salt, the drill cut is lifted as any Command Center cut: held 1 hour",
       {"wrapper": liftw("cc-lift", lift(did)), "ownerPresent": True}, True, 202, st=sd, check=res("coolingSec", 3600), protocol=2)
    Lf("drill: a drill not ended lapses after a day and stays counted", {"wrapper": liftw("cc-lift", lift(did, drill=sb))},
       False, 404, st=sd, step=D, protocol=2)
    # once refunded, the Command Center's 30-day slot (rule 10.5) is free
    add("drill: after a refunded drill the Command Center may cut again within 30 days", "10.5", "cut", cutw("cc-cut", signal()),
        True, 200, pins=P, facts=F, st=sheld, check=res("outcome", "applied"), protocol=3)
    sl = dict(copy.deepcopy(sd), cuts=[])
    add("drill: after a drill that lapsed without its salt the Command Center's next cut within 30 days is refused", "10.5", "cut",
        cutw("cc-cut", signal()), False, 409, pins=P, facts=F, st=sl, protocol=2)
    # drill, drill, real: every drill ended by its salt is refunded, so the real cut applies (P6-CONFIRM-TARGET)
    s0 = p2state(drills=[], drillRefunds=[], scratchEpoch=0)
    cur = s0
    for i in range(2):
        dcut = signal(mark=dmark)
        cur = after("cut", cutw("cc-cut", dcut), P, cur, step=H.HOUR)
        cur = after("lift", {"wrapper": liftw("cc-lift", lift(dcut["id"], drill=sb))}, P, cur, step=H.HOUR)
    add("drill, drill, real: after two drills ended by their salt in one day, the Command Center's real cut is applied", "9.7",
        "cut", cutw("cc-cut", signal()), True, 200, pins=P, facts=F, st=cur, step=H.HOUR, check=res("outcome", "applied"),
        protocol=3)
    for i in range(1):
        dcut = signal(mark=dmark)
        cur = after("cut", cutw("cc-cut", dcut), P, cur, step=H.HOUR)
        cur = after("lift", {"wrapper": liftw("cc-lift", lift(dcut["id"], drill=sb))}, P, cur, step=H.HOUR)
    add("drill, drill, drill, real: the third drill stays in the device ring, and the real cut is still applied", "9.7",
        "cut", cutw("cc-cut", signal()), True, 200, pins=P, facts=F, st=cur, step=H.HOUR, check=res("outcome", "applied"),
        protocol=3)
    add("drill: a Core 0.11 saved state's refundAgeMs is read and ignored", "9.7", "lift",
        {"wrapper": liftw("cc-lift", lift(did2, drill=sb))}, True, 202, pins=P, facts=F, st=dict(sd2, refundAgeMs=5 * H.HOUR),
        check=res("coolingSec", 3600), protocol=3)
    # a drill is dated by when the system applied its cut, not by its salt Lift: a drill salted 12 hours in,
    # then 30 days after it two drills (on schedule), all leave the ring; 3 cuts from others that day, and
    # the Command Center's real cut is still applied, the day's 4th
    cur = p2state(drills=[], drillRefunds=[], scratchEpoch=0)
    for i, (cut_step, salt_step) in enumerate([(0, 12 * H.HOUR), (30 * D - 12 * H.HOUR, 60 * 1000), (H.HOUR, 60 * 1000)]):
        dcut = signal(mark=dmark)
        cur = after("cut", cutw("cc-cut", dcut), P, cur, step=cut_step)
        inp = {"wrapper": liftw("cc-lift", lift(dcut["id"], drill=sb))}
        if i == 0:
            Lf("drill dated by its cut: a salt Lift held 12 hours after its drill counts the drill 12 hours old",
               inp, True, 202, st=cur, step=salt_step,
               check=lambda o: None if o["_state"]["drills"] == [12 * H.HOUR] else (_ for _ in ()).throw(SystemExit("drill date")))
        cur = after("lift", inp, P, cur, step=salt_step)
    cur = dict(cur, capRing=cur["capRing"] + ring([H.HOUR, 2 * H.HOUR, 3 * H.HOUR]))
    add("drill dated by its cut: a drill salted 12 hours in and two drills 30 days after it all leave the device ring, "
        "so the Command Center's real cut is applied, the day's 4th", "9.7",
        "cut", cutw("cc-cut", signal()), True, 200, pins=P, facts=F, st=cur, step=H.HOUR, check=res("outcome", "applied"),
        protocol=3)
    # the 2 refunds are counted by the drills' dates too: drills applied at day 0 and day 20 leave the ring; a
    # third applied 6 hours before day 30 and salted 12 hours later, when the first is over 30 days old, still
    # shares 30 days with both, so it stays in the device ring (no 30 days by drill date hold 3 refunds)
    cur = p2state(drills=[], drillRefunds=[], scratchEpoch=0)
    for i, (cut_step, salt_step) in enumerate([(0, MIN), (20 * D - MIN, MIN), (10 * D - 6 * H.HOUR - MIN, 12 * H.HOUR)]):
        dcut = signal(mark=dmark)
        cur = after("cut", cutw("cc-cut", dcut), P, cur, step=cut_step)
        inp = {"wrapper": liftw("cc-lift", lift(dcut["id"], drill=sb))}
        if i == 2:
            kept = lambda o, i_=dcut["id"]: None if (any(r["id"] == i_ for r in o["_state"]["capRing"])
                                                      and o["_state"]["drillRefunds"] == [10 * D + 6 * H.HOUR, 30 * D + 6 * H.HOUR]
                                                      and o["_state"]["drills"] == [12 * H.HOUR, 10 * D + 6 * H.HOUR]) \
                else (_ for _ in ()).throw(SystemExit("third drill by date"))
            Lf("drill refunds by drill date: a third drill sharing 30 days with two drills off the ring stays in the device "
               "ring, though the first of them is over 30 days old at its salt Lift", inp, True, 202, st=cur, step=salt_step,
               check=lambda o: (res("coolingSec", 3600)(o), kept(o)))
        cur = after("lift", inp, P, cur, step=salt_step)


def gen_p2_leases():
    """Rule 3.5: the lease policy a person approved, and its end."""
    P = pins_noroot()
    F = FACTS
    S = p2state(nonces=[{"nonce": NONCE, "ageMs": 0}])
    D = H.DAY

    def E(name, w, ok, st=S, now=0, check=None):
        return add(name, "3.5", "lease", w, ok, 200 if ok else None, pins=P, facts=F, st=st, now=now, check=check, protocol=2)

    def pol(ap_ms=-D, ex_ms=29 * D, **edit):
        p = {"id": uid(), "approvedAt": at(ap_ms), "expiresAt": at(ex_ms)}
        p.update(edit)
        return p
    E("policy: a lease with a policy is accepted and the policy is seen for good",
      leasew("cc-lease", lease_obj(NONCE, policy=pol())), True)
    E("policy: expiresAt exactly 30 days after approvedAt is accepted",
      leasew("cc-lease", lease_obj(NONCE, policy=pol(-D, 29 * D))), True)
    E("policy refused: expiresAt 30 days and 1 s after approvedAt",
      leasew("cc-lease", lease_obj(NONCE, policy=pol(-D, 29 * D + 1000))), False)
    E("policy refused: expiresAt before approvedAt", leasew("cc-lease", lease_obj(NONCE, policy=pol(0, -1000))), False)
    E("policy refused: expiresAt passed on the synchronised clock",
      leasew("cc-lease", lease_obj(NONCE, policy=pol(-20 * D, -1000))), False, now=T0MS)
    E("policy: expiresAt equal to the synchronised clock is still accepted",
      leasew("cc-lease", lease_obj(NONCE, policy=pol(-20 * D, 0))), True, now=T0MS)
    E("policy refused: expiresAt passed on the time floor", leasew("cc-lease", lease_obj(NONCE, policy=pol(-20 * D, -1000))),
      False, st=dict(S, timeFloor=T0MS))
    E("policy: with no trusted time an ended policy is not checked",
      leasew("cc-lease", lease_obj(NONCE, policy=pol(-40 * D, -20 * D))), True)
    E("policy: a lease without policy before any with it is accepted", leasew("cc-lease", lease_obj(NONCE)), True)
    E("policy refused: a lease without policy after one with it", leasew("cc-lease", lease_obj(NONCE)), False,
      st=dict(S, policySeen=True))
    E("policy: a lease with policy after one with it is accepted", leasew("cc-lease", lease_obj(NONCE, policy=pol())), True,
      st=dict(S, policySeen=True))
    E("policy refused: missing id", leasew("cc-lease", lease_obj(NONCE, policy={"approvedAt": at(0), "expiresAt": at(D)})), False)
    E("policy refused: an unknown member", leasew("cc-lease", lease_obj(NONCE, policy=pol(extends=True))), False)
    E("policy refused: a time that is not RFC 3339", leasew("cc-lease", lease_obj(NONCE, policy=pol(expiresAt="2026-12-01"))), False)
    E("policy: a refused lease leaves the policy unseen",
      leasew("cc-lease", lease_obj(NONCE2, policy=pol())), False)
    acc = after("lease", leasew("cc-lease", lease_obj(NONCE, policy=pol())), P, S)
    add("policy: after a lease with policy, drill: true is refused", "9.7", "cut", cutw("cc-cut", signal(drill=True)), False, 403,
        pins=P, facts=F, st=acc, protocol=2)
    add("policy: after a lease with policy, a lease without one on a fresh nonce is refused", "3.5", "lease",
        leasew("cc-lease", lease_obj(NONCE2)), False, pins=P, facts=F,
        st=dict(acc, nonces=[{"nonce": NONCE2, "ageMs": 0}]), protocol=2)


def gen_p2_wide_retraction():
    """Rules 13, 13.1 and 16: a wide-cut key takes back its own device: cut with
    its certificate for wide-cut, the owner's part and the cooling-off."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="wide-retraction")
    M = 60 * 1000
    cw = certificate(log, "auth6", ["wide-cut"], ["all"])
    cid = uid()
    w, _ = logged(log, cutw("auth6", signal(cid), certificate=cert_wrapper(log, cw)))
    st = after("cut", w, P, p2state())
    L = lift(cid, by="cut-authority")
    inp = {"wrapper": liftw("auth6", L, certificate=cert_wrapper(log, cw)), "ownerPresent": True}
    add("two parties: a wide-cut key's retraction of its own device: cut, with its wide-cut certificate and the owner: held 1 hour",
        "13.1", "lift", inp, True, 202, pins=P, facts=F, st=st, check=res("coolingSec", 3600), protocol=2)
    held = after("lift", inp, P, st)
    add("cooling-off: the wide-cut key's held retraction has lifted its cut after the hour", "13.1", "lift",
        {"wrapper": liftw("auth6", L, certificate=cert_wrapper(log, cw))}, False, 409, pins=P, facts=F, st=held, step=60 * M,
        check=None, protocol=2)
    add("two parties refused: a wide-cut key's retraction whose certificate has ended on the trusted time", "16", "lift",
        inp, False, 403, pins=P, facts=F, st=st, now=T0MS + 21 * H.HOUR, protocol=2)
    add("two parties: a wide-cut key's retraction alone waits for the owner's part", "13.1", "lift",
        {"wrapper": liftw("auth6", L, certificate=cert_wrapper(log, cw))}, False, 202, pins=P, facts=F, st=st, protocol=2)


# ================================================================ Core 0.12: protocol 3

P3 = dict(protocol=3)
MIN = 60 * 1000
D_HEX = hashlib.sha256(b"heart-ks-vectors/d/" + SYS.encode()).hexdigest()       # this system's salted ID hash
D_OTHER = [hashlib.sha256(b"heart-ks-vectors/d/other-%d" % i).hexdigest() for i in range(6)]


def p3state(**kw):
    """A saved state that carries every protocol 2 and protocol 3 member."""
    base = {"drills": [], "scratchEpoch": 0, "policyProven": None, "policyProofSeen": False, "drillRefunds": []}
    base.update(kw)
    return p2state(**base)


def reach_tree(ds):
    leaves = [H.reach_leaf(bytes.fromhex(d)) for d in ds]
    return H.tree_hash(leaves).hex(), leaves


def reach_for(ds, d=D_HEX):
    root, leaves = reach_tree(ds)
    i = ds.index(d)
    return root, {"index": i, "size": len(ds), "path": [h.hex() for h in H.inclusion_path(leaves, i)]}


def logged_reach(log, w, ds, kind="cut", hat=T0, reach=True, d=D_HEX):
    """A cut logged with `reachRoot` over the devices `ds` and, if asked, the wrapper's `reach` for `d` (rule 9.9)."""
    root, r = reach_for(ds, d) if d in ds else (reach_tree(ds)[0], None)
    i = log.add({"kind": kind, "at": T0, "signal": w["signal"], "signature": w["signature"], "reachRoot": root,
                 "reach": [{"g": "ab" * 32, "n": len(ds)}]})
    w = dict(w)
    w["log"] = log.proof(i, hat=hat)
    if reach and r is not None:
        w["reach"] = r
    return w


def gen_p3_fresh_cuts():
    """Rule 10.6: a wide cut's log counts only under a head at most 1 hour old."""
    P = pins_root()
    F = FACTS
    log = Log(5, tag="fresh-cut")

    def C(name, w, ok, status=200, st=None, now=0, check=None, rule="10.6"):
        return add(name, rule, "cut", w, ok, status, pins=P, facts=F, st=st if st is not None else p3state(), now=now,
                   check=check, **P3)
    lasting, prov = res("cut.provisional", False), res("cut.provisional", True)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: a wide cut whose head is 59:59 old is lasting", w, True, now=T0MS + 59 * MIN + 59000, check=lasting)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: a wide cut whose head is exactly 1 hour old is lasting", w, True, now=T0MS + H.HOUR, check=lasting)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: a wide cut whose head is 60:01 old is provisional, never refused", w, True, now=T0MS + H.HOUR + 1000,
      check=prov)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: with no trusted time the head is the floor: lasting", w, True, now=0, check=lasting)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: the time floor is trusted time: a head 2 hours behind it is provisional", w, True,
      st=p3state(timeFloor=T0MS + 2 * H.HOUR), check=prov)
    w, _ = logged(log, cutw("auth1", signal()))
    C("fresh proof: a stale wide cut takes the system's one unlogged slot", w, True, now=T0MS + 2 * H.HOUR,
      check=lambda o: None if o["_state"]["unloggedSlot"] else (_ for _ in ()).throw(SystemExit("slot")))
    w, _ = logged(log, cutw("auth2", signal()))
    C("fresh proof: a stale wide cut while the unlogged slot is taken is refused (409), as any unlogged one", w, False, 409,
      now=T0MS + 2 * H.HOUR, st=p3state(unloggedSlot={"key": K["auth1"].pub, "id": uid(), "ageMs": 0}))
    s = signal()
    w0 = cutw("auth1", s)
    sp = after("cut", w0, P, p3state())
    w, _ = logged(log, w0)
    C("fresh proof: a stale logged copy does not upgrade a provisional cut", w, True, now=T0MS + 2 * H.HOUR, st=sp,
      check=res("outcome", "duplicate"))
    C("fresh proof: a fresh logged copy upgrades it", w, True, now=T0MS + 30 * MIN, st=sp, check=res("outcome", "upgraded"))
    # a later step: the rollout's head must be fresh; the cut's own head is older by the step's wait
    cid = ids_at_bucket("auth1", 500)
    s = signal(cid, scope="all")
    w, ci = logged(log, cutw("auth1", s))
    ri = log.add({"kind": "rollout", "at": at(31 * MIN), "cut": cid, "key": K["auth1"].pub, "step": 2})
    wr = dict(w, rollout=log.proof(ri, hat=at(65 * MIN)))
    C("fresh proof: step 2 under a fresh rollout head is applied and lasting, its cut's own head 70 minutes old", wr, True,
      now=T0MS + 70 * MIN, check=lasting, rule="9.8")
    C("fresh proof: step 2 whose rollout head is 2 hours old is staged", wr, True, now=T0MS + 65 * MIN + 2 * H.HOUR,
      check=res("outcome", "staged"), rule="9.8")


def gen_p3_reach():
    """Rule 9.9: on a system in the registry (its d pinned), a wide cut is lasting only with its reach."""
    P = pins_root()
    P["root"]["d"] = D_HEX
    PN = pins_root()
    F = FACTS
    log = Log(5, tag="reach")
    ds = D_OTHER[:3] + [D_HEX] + D_OTHER[3:]

    def C(name, w, ok, status=200, pins=P, check=None, rule="9.9", now=0):
        return add(name, rule, "cut", w, ok, status, pins=pins, facts=F, st=p3state(), check=check, now=now, **P3)
    lasting, prov = res("cut.provisional", False), res("cut.provisional", True)
    C("reach: a logged wide cut whose reach proves this system's d is lasting",
      logged_reach(log, cutw("auth1", signal()), ds), True, check=lasting)
    C("reach: a logged wide cut without reach is provisional", logged_reach(log, cutw("auth1", signal()), ds, reach=False),
      True, check=prov)
    C("reach: a cut whose reachRoot leaves this system out (reach for another d) is provisional",
      logged_reach(log, cutw("auth1", signal()), D_OTHER, d=D_OTHER[2]), True, check=prov)
    w = logged_reach(log, cutw("auth1", signal()), ds)
    w["reach"] = dict(w["reach"], index=w["reach"]["index"] + 1)
    C("reach: a reach whose path does not verify is provisional", w, True, check=prov)
    w, _ = logged(log, cutw("auth1", signal()))
    w["reach"] = reach_for(ds)[1]
    C("reach: a cut entry without reachRoot is provisional", w, True, check=prov)
    w = logged_reach(log, cutw("auth1", signal()), ds)
    w["reach"] = "x"
    C("reach refused: reach that is not an object is malformed", w, False, 400)
    C("reach: a system whose d is not pinned needs no reach", logged_reach(log, cutw("auth1", signal()), ds, reach=False),
      True, pins=PN, check=lasting)
    C("reach: a one-device reach (size 1) is lasting", logged_reach(log, cutw("auth1", signal()), [D_HEX]), True, check=lasting)
    C("reach: the owner's cut needs no reach (never wide)", cutw("owner", signal()), True, check=res("cut.wide", False))
    w = logged_reach(log, cutw("auth1", signal()), ds, hat=T0)
    C("reach: a fresh reach under a stale head is still provisional", w, True, now=T0MS + 2 * H.HOUR, check=prov)


def gen_p3_safety_cut():
    """Rule 13.2: `safety` marks a cut; it never makes a cut harder to place."""
    P = pins_noroot()
    F = FACTS

    def C(name, w, ok, status=200, check=None):
        return add(name, "13.2", "cut", w, ok, status, pins=P, facts=F, st=p3state(), check=check, **P3)
    C("safety: the owner's safety cut is applied as any cut and recorded as a safety cut", cutw("owner", signal(safety=True)), True,
      check=lambda o: None if o["_state"]["cuts"][0].get("safety") else (_ for _ in ()).throw(SystemExit("safety")))
    C("safety: a Command Center cut with safety is applied", cutw("cc-cut", signal(safety=True)), True)
    C("safety: safety false is an ordinary cut", cutw("owner", signal(safety=False)), True)
    C("safety refused: safety that is not a boolean is malformed", cutw("owner", signal(safety="yes")), False, 400)


# ---------------------------------------------------------------- people: passkeys and approvals

RP_HASH = hashlib.sha256(b"heartcortex.ai").digest()
ACCT = {n: hashlib.sha256(b"heart-ks-vectors/account/" + n.encode()).hexdigest()
        for n in ("pk-owner", "pk-owner2", "pk-other-owner", "pk-op1", "pk-op2", "pk-proposer")}
ROLE = {"pk-owner": ("owner", OWNER), "pk-owner2": ("owner", OWNER), "pk-other-owner": ("owner", "someone-else"),
        "pk-op1": ("operator", None), "pk-op2": ("operator", None), "pk-proposer": ("operator", None)}


class People:
    """Passkeys enrolled in a log as `passkey` entries (HEART Command Center 1.0, Section 6.4 rule 4)."""
    def __init__(self, log):
        self.log = log
        self.idx = {}
        for n in ACCT:
            role, owner = ROLE[n]
            e = {"kind": "passkey", "at": T0, "credential": H.b64u_encode(hashlib.sha256(n.encode()).digest()[:16]),
                 "publicKey": K[n].pub, "account": ACCT[n], "role": role, "attested": True, "by": ACCT["pk-op2"]}
            if owner:
                e["owner"] = owner
            self.idx[n] = self.log.add(e)

    def approve(self, n, action, challenge=None, flags=0x05, logged=True):
        d = H.action_digest(action)
        auth = RP_HASH + bytes([flags]) + b"\x00\x00\x00\x07"
        cdj = json.dumps({"type": "webauthn.get", "challenge": challenge or H.b64u_encode(d),
                          "origin": "https://heartcortex.ai"}, separators=(",", ":")).encode()
        sig = K[n].sign_raw(auth + hashlib.sha256(cdj).digest())
        pl = self.log.proof(self.idx[n]) if logged else self.log.proof(self.idx["pk-op2"])
        return {"credential": self.log.entries[self.idx[n]]["credential"], "authenticatorData": H.b64u_encode(auth),
                "clientDataJSON": H.b64u_encode(cdj), "signature": sig, "passkeyLog": pl}


def action(type_, subject, scope=DEV, proposer="pk-proposer", **extra):
    a = {"type": type_, "subject": subject, "scope": scope, "devices": [D_HEX], "kind": "brain-off", "wait": 3600,
         "request": uid(0x9100000 + len(subject) + sum(map(ord, subject)) % 4096), "proposer": ACCT[proposer]}
    a.update(extra)
    return a


def gen_p3_actions():
    """HEART Command Center 1.0, Section 6.4 rule 5: the canonical action's digest and display text."""
    def A(name, a, ok):
        return add(name, "CC-6.4.5", "approval-action", {"action": a}, ok, **P3)
    cid = "00009000-0000-4000-8000-000000009000"
    A("approval action: a Lift of one device's cut", action("lift", cid), True)
    A("approval action: a restore of a cut of all", action("restore", cid, scope="all", wait=259200), True)
    A("approval action: a policy for one device, with its digest", action("policy", cid, kind="extend", policy="ab" * 32), True)
    A("approval action: an extension of a fleet's policy, by scope", action("extend", cid, scope="fleet:north",
                                                                           devices="fleet:north", kind="extend"), True)
    A("approval action: a wide cut asked by another", action("wide-cut", cid, scope="all", devices="all", wait=0), True)
    A("approval action: a key holder change", action("key-holder", "holder-7", scope="all", devices="all", kind="add"), True)
    A("approval action: 1,000 devices listed", action("lift", cid, devices=[hashlib.sha256(b"%d" % i).hexdigest()
                                                                         for i in range(1000)]), True)
    A("approval action: the same action with another request has another digest", action("lift", cid, request=uid(0x9200000)),
      True)
    A("approval action: members in another order give the same digest (RFC 8785)",
      dict(reversed(list(action("lift", cid).items()))), True)
    A("approval action refused: an unknown type", action("unlock", cid), False)
    A("approval action refused: a subject with a line break (no requester text on the screen)", action("lift", cid + "\nApprove"),
      False)
    A("approval action refused: an unknown member", action("lift", cid, note="urgent"), False)
    A("approval action refused: a negative wait", action("lift", cid, wait=-1), False)
    A("approval action refused: an empty device list", action("lift", cid, devices=[]), False)
    A("approval action refused: 1,001 devices", action("lift", cid, devices=[hashlib.sha256(b"%d" % i).hexdigest()
                                                                          for i in range(1001)]), False)
    A("approval action refused: a proposer that is not a salted hash", action("lift", cid, proposer="pk-op1") | {"proposer": "alice"},
      False)


def gen_p3_lift_log():
    """Rule 10.6: under a root every Lift beyond the owner's own carries liftLog under a fresh head."""
    PR = pins_root()
    PR["commandCenter"]["lift"] = K["cc-lift-cert"].pub
    F = FACTS
    log = Log(5, tag="p3-lift-log")
    cl = certificate(log, "cc-lift-cert", ["lift"], ["all"])

    def Lf(name, inp, ok, status=None, st=None, now=0, check=None, rule="10.6", liftlog=False, step=0):
        return add(name, rule, "lift", inp, ok, status, pins=PR, facts=F, st=st, now=now, check=check, liftlog=liftlog, step=step,
                   **P3)

    def ccl(L, hat=T0, entry_edit=None, log_=True, **extra):
        w = liftw("cc-lift-cert", L, certificate=cert_wrapper(log, cl), **extra)
        if log_:
            e = {"kind": "lift", "at": T0, "cut": L["cut"], "lift": L}
            if entry_edit:
                entry_edit(e)
            w["liftLog"] = log.proof(log.add(e), hat=hat)
        return w
    cc = uid()
    sc = p3state(cuts=[entry(cc, "command-center", "cc-cut", provisional=True, left=H.DAY)])
    L = lift(cc)
    Lf("lift log: a Command Center cut, its lift key and the owner, with liftLog: held 1 hour", {"wrapper": ccl(L), "ownerPresent": True},
       True, 202, st=sc, check=res("coolingSec", 3600))
    Lf("lift log: the same Lift without liftLog waits (202, proof stale); the cut stays",
       {"wrapper": ccl(lift(cc), log_=False), "ownerPresent": True}, False, 202, st=sc, check=res("proof", "stale"))
    Lf("lift log: liftLog under a head 59:59 old is held", {"wrapper": ccl(lift(cc)), "ownerPresent": True}, True, 202, st=sc,
       now=T0MS + 59 * MIN + 59000)
    Lf("lift log: liftLog under a head 60:01 old waits (202, proof stale)", {"wrapper": ccl(lift(cc)), "ownerPresent": True},
       False, 202, st=sc, now=T0MS + H.HOUR + 1000, check=res("proof", "stale"))
    Lf("lift log: a later copy under a fresh head is held", {"wrapper": ccl(lift(cc), hat=at(2 * H.HOUR)), "ownerPresent": True},
       True, 202, st=sc, now=T0MS + 2 * H.HOUR + 1000)
    Lf("lift log refused: the entry names another Lift", {"wrapper": ccl(lift(cc), entry_edit=lambda e: e.update(lift=lift(cc))),
                                                          "ownerPresent": True}, False, 403, st=sc)
    Lf("lift log refused: the entry names another cut", {"wrapper": ccl(lift(cc), entry_edit=lambda e: e.update(cut=uid())),
                                                         "ownerPresent": True}, False, 403, st=sc)
    Lf("lift log refused: a restore entry is not a lift entry", {"wrapper": ccl(lift(cc), entry_edit=lambda e: e.update(kind="restore")),
                                                                 "ownerPresent": True}, False, 403, st=sc)
    w = ccl(lift(cc))
    w["liftLog"]["index"] += 1
    Lf("lift log refused: an inclusion that does not verify", {"wrapper": w, "ownerPresent": True}, False, 403, st=sc)
    Lf("lift log: the lift key alone still waits for the owner first (202, no proof member)",
       {"wrapper": ccl(lift(cc), log_=False)}, False, 202, st=sc)
    for why in ("self-cut", "state-rollback", "memory-full"):
        sid = uid()
        ss = p3state(cuts=[entry(sid, "system", None, why=why, at=None)])
        Lf("lift log: the system's %s cut under a root waits without liftLog" % why,
           {"wrapper": ccl(lift(sid), log_=False), "ownerPresent": True}, False, 202, st=ss)
        Lf("lift log: the system's %s cut under a root with liftLog is held" % why,
           {"wrapper": ccl(lift(sid)), "ownerPresent": True}, True, 202, st=ss)
    tw = uid()
    stw = p3state(cuts=[entry(tw, "tripwire", "cc-cut", provisional=True, left=H.DAY, elapsed=H.HOUR)])
    Lf("lift log: a tripwire under a root waits without liftLog", {"wrapper": ccl(lift(tw, review=REVIEW), log_=False),
                                                                    "ownerPresent": True}, False, 202, st=stw)
    for why in ("offline-ended", "moving"):
        sid = uid()
        Lf("lift log: exempt: the system's %s cut needs no liftLog and lifts at once" % why,
           {"wrapper": ccl(lift(sid), log_=False)}, True, 200, st=p3state(cuts=[entry(sid, "system", None, why=why, at=None)]))
    oc = uid()
    Lf("lift log: exempt: the owner's own cut needs no liftLog and lifts at once",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 200, st=p3state(cuts=[entry(oc, "owner", "owner")]))
    # under a root, a Command Center drill's salt Lift needs no liftLog and is held
    salt = hashlib.sha256(b"heart-ks-vectors/drill-salt").digest()
    dmark = H.b64u_encode(hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest())
    did = uid()
    sd = p3state(cuts=[entry(did, "command-center", "cc-cut", provisional=True, left=H.DAY, mark=dmark)])
    Lf("lift log: a drill's salt Lift under a root without liftLog waits (202, proof stale)",
       {"wrapper": ccl(lift(did, drill=H.b64u_encode(salt)), log_=False)}, False, 202, st=sd, rule="9.7",
       check=res("proof", "stale"))
    sdr = p3state(cuts=[entry(did, "command-center", "cc-cut", provisional=True, left=H.DAY, mark=dmark)],
                  capRing=[{"key": K["cc-cut"].pub, "id": did, "ageMs": 0}],
                  wideHistory=[{"key": K["cc-cut"].pub, "id": did, "ageMs": 0, "logged": False, "lasting": False}])
    refunded = lambda o: None if (not o["_state"]["capRing"] and not o["_state"]["wideHistory"] and o["_state"]["drills"] == [0]) \
        else (_ for _ in ()).throw(SystemExit("refund"))
    Lf("lift log: a drill's salt Lift under a root with liftLog is held 1 hour and refunds the cut",
       {"wrapper": ccl(lift(did, drill=H.b64u_encode(salt)))}, True, 202, st=sdr, rule="9.7",
       check=lambda o: (res("coolingSec", 3600)(o), refunded(o)))


def gen_p3_approvals():
    """HEART Command Center 1.0, Section 6.4 rules 5 and 7, and rule 13.2: people sign what they see."""
    PR = pins_root()
    PR["commandCenter"]["lift"] = K["cc-lift-cert"].pub
    PR["cutAuthorities"].append({"id": "owner2", "key": K["owner2"].pub, "by": "owner"})
    P1 = pins_root(secondOwner=False)
    PN = pins_noroot()
    PN1 = pins_noroot(secondOwner=False)
    PH1 = pins_noroot(secondOwner=False, physical=True)
    F = FACTS
    log = Log(5, tag="people")
    ppl = People(log)
    cl = certificate(log, "cc-lift-cert", ["lift"], ["all"])

    def Lf(name, inp, ok, status=None, st=None, pins=PR, check=None, rule="13.2", step=0):
        return add(name, rule, "lift", inp, ok, status, pins=pins, facts=F, st=st, check=check, step=step, **P3)

    def ccl(L, approvals=None, act=None, pins=PR, **extra):
        w = liftw("cc-lift-cert" if pins.get("root") else "cc-lift", L, **extra)
        if pins.get("root"):
            w["certificate"] = cert_wrapper(log, cl)
        if approvals is not None:
            w["approvals"], w["action"] = approvals, act
        return w
    cooling = lambda n: res("coolingSec", n)
    oc = uid()
    so = p3state(cuts=[entry(oc, "owner", "owner", safety=True)])
    a = action("lift", oc)
    # the owner's safety cut
    Lf("safety lift: the owner's signed Lift alone waits for a second party", {"wrapper": liftw("owner", lift(oc, by="owner"))},
       False, 202, st=so)
    Lf("safety lift: the owner in person and the owner's key are still one party", {"wrapper": liftw("owner", lift(oc, by="owner")),
                                                                                     "ownerPresent": True}, False, 202, st=so)
    Lw = lift(oc, by="owner")
    w2 = liftw("owner", Lw)
    w2["ownerSignature"] = K["owner2"].sign("lift", Lw)
    Lf("safety lift: the owner and a second owner key: held 1 hour", {"wrapper": w2}, True, 202, st=so, check=cooling(3600))
    sh = after("lift", {"wrapper": w2}, PR, so)
    Lf("safety lift: the held Lift has lifted the cut after the hour; its copy is a used ID", {"wrapper": w2}, False, 409, st=sh,
       step=H.HOUR)
    Lc = lift(oc)
    Lf("safety lift: the Command Center's Lift with an operator's approval and the owner present: held 1 hour",
       {"wrapper": ccl(Lc, [ppl.approve("pk-op1", a)], a), "ownerPresent": True}, True, 202, st=so, check=cooling(3600))
    Lf("safety lift: the Command Center's lift key alone is not a person: with the owner present it waits",
       {"wrapper": ccl(lift(oc)), "ownerPresent": True}, False, 202, st=so)
    Lf("safety lift: the owner's approval and an operator's approval: held 1 hour",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-owner", a), ppl.approve("pk-op1", a)], a)}, True, 202, st=so, check=cooling(3600))
    Lf("safety lift: two owner approvals of different accounts: held 1 hour",
       {"wrapper": liftw(None, lift(oc, by="owner"), approvals=[ppl.approve("pk-owner", a), ppl.approve("pk-owner2", a)], action=a)},
       True, 202, st=so, check=cooling(3600))
    Lf("safety lift: an approval by another device's owner is no owner's part: waits",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-other-owner", a), ppl.approve("pk-op1", a)], a)}, False, 202, st=so)
    Lf("safety lift refused: an operator's approval from the request's proposer",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-proposer", a)], a), "ownerPresent": True}, False, 403, st=so, rule="CC-6.4.7")
    Lf("safety lift refused: an approval whose challenge is a random value, not the action's digest",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", a, challenge=H.b64u_encode(hashlib.sha256(b"random").digest()))], a),
        "ownerPresent": True}, False, 403, st=so, rule="CC-6.4.5")
    Lf("safety lift refused: an approval from a credential with no passkey entry in the log",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", a, logged=False)], a), "ownerPresent": True}, False, 403, st=so,
       rule="CC-6.4.5")
    Lf("safety lift refused: an approval without user verification",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", a, flags=0x01)], a), "ownerPresent": True}, False, 403, st=so, rule="CC-6.4.5")
    other = action("lift", uid())
    Lf("safety lift refused: approvals of another cut's action",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", other)], other), "ownerPresent": True}, False, 403, st=so, rule="CC-6.4.5")
    Lf("safety lift refused: two approvals from one account",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", a), ppl.approve("pk-op1", a)], a), "ownerPresent": True}, False, 403,
       st=so, rule="CC-6.4.5")
    ws = ccl(lift(oc), [ppl.approve("pk-op1", a)], a)
    del ws["action"]
    Lf("safety lift refused: approvals without their action are malformed", {"wrapper": ws, "ownerPresent": True}, False, 400, st=so,
       rule="CC-6.4.5")
    # one person, by the Card
    Lf("safety lift: the Card states no second owner: the owner alone is held 24 hours",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, True, 202, st=so, pins=P1, check=cooling(86400))
    L1 = lift(oc, by="owner")
    s1 = after("lift", {"wrapper": liftw("owner", L1)}, P1, so)
    Lf("safety lift: one person: at 23:59:59 the cut still stands", {"wrapper": liftw("owner", L1)}, True, 202, st=s1, pins=P1,
       step=H.DAY - 1000, check=cooling(1))
    Lf("safety lift: one person: at 24 hours the held Lift has acted", {"wrapper": liftw("owner", L1)}, False, 409, st=s1, pins=P1,
       step=H.DAY)
    Lf("safety lift: no root, one person: the owner alone is held 24 hours", {"wrapper": liftw("owner", lift(oc, by="owner"))},
       True, 202, st=so, pins=PN1, check=cooling(86400))
    Lf("safety lift: no root, physical, one person: the owner's key alone waits for the owner in person",
       {"wrapper": liftw("owner", lift(oc, by="owner"))}, False, 202, st=so, pins=PH1)
    Lf("safety lift: no root, physical, one person: the owner in person is held 24 hours",
       {"wrapper": liftw(None, lift(oc, by="owner")), "ownerPresent": True}, True, 202, st=so, pins=PH1, check=cooling(86400))
    Lf("safety lift: no root, the Card silent on a second owner: the owner alone waits", {"wrapper": liftw("owner", lift(oc, by="owner"))},
       False, 202, st=so, pins=PN)
    Lf("safety lift: no root, the Command Center's Lift with an operator's approval (its word) and the owner present: held 1 hour",
       {"wrapper": ccl(lift(oc), [ppl.approve("pk-op1", a)], a, pins=PN), "ownerPresent": True}, True, 202, st=so, pins=PN,
       check=cooling(3600))
    on = uid()
    Lf("safety lift: an owner's cut that is not a safety cut keeps its one-step lift",
       {"wrapper": liftw("owner", lift(on, by="owner"))}, True, 200, st=p3state(cuts=[entry(on, "owner", "owner")]))
    # an owner's approval as the owner's part of a Command Center cut's Lift, with its log proof
    cc = uid()
    sc = p3state(cuts=[entry(cc, "command-center", "cc-cut", provisional=True, left=H.DAY)])
    ac = action("lift", cc)
    Lc = lift(cc)
    wc = ccl(Lc, [ppl.approve("pk-owner", ac)], ac)
    wc["liftLog"] = log.proof(log.add({"kind": "lift", "at": T0, "cut": cc, "lift": Lc, "approvals": wc["approvals"]}))
    Lf("approvals: the owner's approval is the owner's part of a Command Center cut's Lift: held 1 hour", {"wrapper": wc}, True, 202,
       st=sc, rule="13", check=cooling(3600))
    Lo = lift(cc)
    wo = ccl(Lo, [ppl.approve("pk-op1", ac)], ac)
    wo["liftLog"] = log.proof(log.add({"kind": "lift", "at": T0, "cut": cc, "lift": Lo}))
    Lf("approvals: an operator's approval is not the owner's part: waits", {"wrapper": wo}, False, 202, st=sc, rule="13")


def gen_p3_policy():
    """Rule 3.5: the first lease under a new policy id carries policyProof."""
    PR = pins_root()
    PR["commandCenter"]["lease"] = K["cc-lease-cert"].pub
    PN = pins_noroot()
    F = FACTS
    log = Log(5, tag="policy-proof")
    ppl = People(log)
    OS = "owner:" + OWNER
    lc = certificate(log, "cc-lease-cert", ["lease"], [OS])
    S = p3state(nonces=[{"nonce": NONCE, "ageMs": 0}])
    D = H.DAY
    doc = {"on": True, "models": [M1, M2], "uses": ["explain", "propose", "plan"], "lease_sec": 300, "countersign": {},
           "offline": None}
    digest = hashlib.sha256(H.jcs(doc)).hexdigest()

    def pol():
        return {"id": uid(), "approvedAt": at(-D), "expiresAt": at(29 * D)}

    def proof(p, who=("pk-owner",), scope=DEV, hat=T0, proposer="pk-proposer", edit=None, act_edit=None, doc_=doc, log_=True):
        e = {"kind": "policy", "at": T0, "id": p["id"], "policy": digest, "approvedAt": p["approvedAt"],
             "expiresAt": p["expiresAt"], "by": ACCT[who[0]], "extends": True}
        if edit:
            edit(e)
        a = action("policy", p["id"], scope=scope, kind="extend", policy=digest, proposer=proposer)
        if act_edit:
            act_edit(a)
        out = {"policy": doc_, "approvals": [ppl.approve(n, a) for n in who], "action": a}
        if log_:
            out["log"] = log.proof(log.add(e), hat=hat)
        return out

    def E(name, p, pp, ok, st=S, pins=PR, now=0, check=None):
        L = lease_obj(NONCE, policy=p, scope=OS) if pins.get("root") else lease_obj(NONCE, policy=p)
        w = leasew("cc-lease-cert" if pins.get("root") else "cc-lease", L)
        if pins.get("root"):
            w["certificate"] = cert_wrapper(log, lc)
        if pp is not None:
            w["policyProof"] = pp
        return add(name, "3.5", "lease", w, ok, 200 if ok else None, pins=pins, facts=F, st=st, now=now, check=check, **P3)
    seen = lambda o: None if o["_state"]["policyProofSeen"] else (_ for _ in ()).throw(SystemExit("seen"))
    p = pol()
    E("policy proof: a new policy with the owner's approval under a fresh head is accepted and proven", p, proof(p), True, check=seen)
    p = pol()
    E("policy proof: a fleet policy approved by the proposer and an operator is accepted", p,
      proof(p, who=("pk-proposer", "pk-op1"), scope="fleet:north"), True)
    p = pol()
    E("policy proof refused: a fleet policy with one approver", p, proof(p, who=("pk-op1",), scope="fleet:north"), False)
    p = pol()
    E("policy proof refused: a proof whose head is 2 hours old", p, proof(p), False, now=T0MS + 2 * H.HOUR)
    p = pol()
    E("policy proof: the same proof under a head 1 minute old is accepted", p, proof(p, hat=at(2 * H.HOUR - MIN)), True,
      now=T0MS + 2 * H.HOUR)
    p = pol()
    E("policy proof refused: the entry's digest is of another policy", p, proof(p, doc_=dict(doc, lease_sec=3600)), False)
    p = pol()
    E("policy proof refused: the entry names another policy id", p, proof(p, edit=lambda e: e.update(id=uid())), False)
    p = pol()
    E("policy proof refused: the approvals are of another policy's action", p,
      proof(p, act_edit=lambda a: a.update(subject=uid())), False)
    p = pol()
    E("policy proof refused: under a root the policy entry's inclusion is required", p, proof(p, log_=False), False)
    p = pol()
    E("policy proof: the owner proposing and approving their own policy is one step", p, proof(p, proposer="pk-owner"), True)
    proven = p3state(nonces=[{"nonce": NONCE, "ageMs": 0}], policyProven=p["id"], policyProofSeen=True, policySeen=True)
    E("policy proof: a later lease under the proven id needs no proof", dict(p), None, True, st=proven)
    E("policy proof refused: after a proof, a new policy id without one", pol(), None, False, st=proven)
    E("policy proof: before any proof, a new policy id without one is accepted (an earlier Command Center)", pol(), None, True)
    p = pol()
    E("policy proof: no root: the approvals are the Command Center's word and the policy is proven", p,
      proof(p, log_=False), True, pins=PN, check=seen)


def gen_p3_store():
    """Rule 24: the store is erased by a lease with fresh, by a lapse over an hour, and by a drill."""
    P = pins_noroot()
    F = FACTS
    SE = lambda n: (lambda o: None if o["_state"]["scratchEpoch"] == n else
                    (_ for _ in ()).throw(SystemExit("scratchEpoch %r" % o["_state"]["scratchEpoch"])))
    S = p3state(nonces=[{"nonce": NONCE, "ageMs": 0}])

    def E(name, w, ok, st=S, check=None, step=0):
        return add(name, "24", "lease", w, ok, 200 if ok else None, pins=P, facts=F, st=st, check=check, step=step, **P3)
    E("store: a lease with fresh: true erases the store: a new scratch epoch, no cut recorded", leasew("cc-lease",
      lease_obj(NONCE, fresh=True)), True, check=SE(1))
    E("store: a lease without fresh keeps the store", leasew("cc-lease", lease_obj(NONCE)), True, check=SE(0))
    E("store refused: fresh: false is malformed", leasew("cc-lease", lease_obj(NONCE, fresh=False)), False)
    lease = {"id": uid(), "models": [M1, M2], "uses": ["explain"], "durationMs": 300000, "elapsedMs": 300000}
    held = p3state(lease=lease)
    q = {"consult": {"model": M1, "use": "explain"}}
    for label, step, n in (("59:59", 59 * MIN + 59000, 0), ("exactly 1 hour", H.HOUR, 0), ("60:01", H.HOUR + 1000, 1)):
        add("store: a lapse of %s keeps the store%s" % (label, "" if n == 0 else " no more: it is erased"), "24", "lease", q, False,
            pins=P, facts=F, st=held, step=step, check=SE(n), **P3)
    s1 = dict(copy.deepcopy(held), lease=dict(lease, elapsedMs=300000 + H.HOUR + 1000), scratchEpoch=1)
    add("store: a lapse that goes on past 2 hours erases once", "24", "lease", q, False, pins=P, facts=F, st=s1, step=H.HOUR,
        check=SE(1), **P3)
    run = dict(copy.deepcopy(held), lease=dict(lease, elapsedMs=0))
    add("store: a lease that runs out after 61 minutes in force has lapsed only 56 minutes: kept", "24", "lease", q, False,
        pins=P, facts=F, st=run, step=61 * MIN, check=SE(0), **P3)
    add("store: a drill: true erases the store too", "24", "cut", cutw("cc-cut", signal(drill=True)), True, 200, pins=P, facts=F,
        st=p3state(), check=SE(1), **P3)
    add("store: a cut raises the cut epoch, not the scratch epoch", "24", "cut", cutw("cc-cut", signal()), True, 200, pins=P,
        facts=F, st=p3state(), check=SE(0), **P3)
    # the scratch key with the scratch epoch
    sec = hashlib.sha256(b"heart-ks-vectors/warden-secret").hexdigest()
    mh = [hashlib.sha256(b"model-a").hexdigest()]
    for name, inp, ok in (("scratch key: scratch epoch 0 gives the key without it", {"secret": sec, "epoch": 3, "models": mh,
                                                                                    "scratchEpoch": 0}, True),
                          ("scratch key: scratch epoch 1 gives another key", {"secret": sec, "epoch": 3, "models": mh,
                                                                             "scratchEpoch": 1}, True),
                          ("scratch key: scratch epoch 2", {"secret": sec, "epoch": 3, "models": mh, "scratchEpoch": 2}, True),
                          ("scratch key refused: a negative scratch epoch", {"secret": sec, "epoch": 3, "models": mh,
                                                                            "scratchEpoch": -1}, False)):
        add(name, "24", "scratch", inp, ok, **P3)


def gen_p3_relay():
    """HEART Command Center 1.0, Section 4.9: a relay checks once before it fans out."""
    P = pins_noroot()
    PR = pins_root()
    F = FACTS
    N = 5000

    def R(name, msg, ok, status, failures=(), blocked=None, pins=P, check=None):
        inp = {"source": "203.0.113.7", "devices": N, "message": msg, "failures": list(failures)}
        if blocked is not None:
            inp["blockedAgeMs"] = blocked
        return add(name, "CC-4.9", "relay", inp, ok, status, pins=pins, facts=F, check=check, **P3)
    good = {"kind": "cut", "wrapper": cutw("auth1", signal(scope="all", system=None, broadcast={"notAfter": at(H.DAY)}))}
    bad_w = cutw("auth1", signal(scope="all", system=None, broadcast={"notAfter": at(H.DAY)}, key=K["auth1"].pub))
    bad_w["signature"] = K["attacker"].sign("cut", bad_w["signal"])
    forged_ = {"kind": "cut", "wrapper": bad_w}
    checks = lambda n: res("deviceChecks", n)
    R("relay: a valid broadcast cut is sent to every device: 5,000 device checks", good, True, 200, check=checks(N))
    R("relay: a forged broadcast naming a pinned key is dropped: no device checks it", forged_, False, 403, check=checks(0))
    R("relay: a malformed broadcast is dropped: no device checks it", {"kind": "cut", "wrapper": {"signal": {"type": "cut"}}},
      False, 400, check=checks(0))
    R("relay: a cut signed by a key no device pinned is dropped", {"kind": "cut", "wrapper": cutw("attacker", signal())}, False, 403)
    R("relay: the 10th failure in an hour blocks the source", forged_, False, 403, failures=[MIN * i for i in range(9)],
      check=res("blocked", True))
    R("relay: failures older than an hour do not count", forged_, False, 403, failures=[H.HOUR + MIN * i for i in range(9)],
      check=res("blocked", False))
    R("relay: a blocked source is refused (429), even a valid cut, and nothing is checked", good, False, 429, blocked=30 * MIN)
    R("relay: an hour after the block a valid cut is sent", good, True, 200, blocked=H.HOUR)
    cc = uid()
    R("relay: the Command Center's valid Lift is sent", {"kind": "lift", "wrapper": liftw("cc-lift", lift(cc))}, True, 200)
    R("relay: a Lift signed by an unpinned key is dropped", {"kind": "lift", "wrapper": liftw("attacker", lift(cc))}, False, 403)
    R("relay: under a root, a broadcast by a pinned authority is sent", good, True, 200, pins=PR)


def gen_p3_typed():
    """HEART Command Center 1.0, Sections 4.6 and 6.5: the signed bytes of a member entry and a release entry."""
    m = {"kind": "member", "at": T0, "d": D_HEX, "groups": ["cd" * 32, "ef" * 32], "key": K["warden"].pub, "op": "join"}
    add("typed: a member entry, signed by the device's identity key", "CC-4.6.10", "typed", {"type": "member", "object": m}, True, **P3)
    add("typed: the device's signature on its member entry verifies", "CC-4.6.10", "typed",
        {"type": "member", "object": m, "key": K["warden"].pub, "signature": K["warden"].sign("member", m)}, True, **P3)
    r = {"kind": "release", "at": T0, "product": "heart-warden", "version": "0.12.0", "sha256": "12" * 32, "signer": K["auth3"].pub}
    add("typed: a release entry, signed by the maker's release key", "CC-6.5.1", "typed", {"type": "release", "object": r}, True,
        **P3)
    add("typed: a release signature made over untyped JCS does not verify", "CC-6.5.1", "typed",
        {"type": "release", "object": r, "key": K["auth3"].pub, "signature": K["auth3"].sign_raw(H.jcs(r))}, False, **P3)


def gen_p3_p256():
    """Rule 13: a passkey entry's publicKey is the raw key its alg names (32-byte Ed25519 for -8 or no alg, the
    65-byte uncompressed P-256 point for -7, whose assertion signature is DER); a system verifies both."""
    PR = pins_root()
    PR["commandCenter"]["lift"] = K["cc-lift-cert"].pub
    log = Log(5, tag="p256-people")
    cl = certificate(log, "cc-lift-cert", ["lift"], ["all"])
    seeds = {n: hashlib.sha256(b"heart-ks-vectors/p256/" + n.encode()).digest() for n in ("p256-owner", "p256-op", "p256-op2")}
    pub = {n: H.p256_public(sd) for n, sd in seeds.items()}
    acct = lambda n: hashlib.sha256(b"heart-ks-vectors/account/" + n.encode()).hexdigest()
    off_curve = pub["p256-op2"][:64] + bytes([pub["p256-op2"][64] ^ 1])
    compressed = bytes([2 + (pub["p256-op2"][64] & 1)]) + pub["p256-op2"][1:33]
    # name: (seed for the signature, publicKey bytes, alg or None, role)
    creds = {"p256-owner": ("p256-owner", pub["p256-owner"], -7, "owner"),
             "p256-op": ("p256-op", pub["p256-op"], -7, "operator"),
             "ed-op-alg8": ("pk-op1", K["pk-op1"].pubb, -8, "operator"),
             "p256-no-alg": ("p256-op2", pub["p256-op2"], None, "operator"),
             "p256-alg8": ("p256-op2", pub["p256-op2"], -8, "operator"),
             "ed-alg7": ("pk-op2", K["pk-op2"].pubb, -7, "operator"),
             "p256-compressed": ("p256-op2", compressed, -7, "operator"),
             "p256-off-curve": ("p256-op2", off_curve, -7, "operator"),
             "p256-alg-text": ("p256-op2", pub["p256-op2"], "ES256", "operator")}
    idx = {}
    for n, (_, key, alg, role) in creds.items():
        e = {"kind": "passkey", "at": T0, "credential": H.b64u_encode(hashlib.sha256(b"p256/" + n.encode()).digest()[:16]),
             "publicKey": H.b64u_encode(key), "account": acct(n), "role": role, "attested": True, "by": "setup"}
        if alg is not None:
            e["alg"] = alg
        if role == "owner":
            e["owner"] = OWNER
        idx[n] = log.add(e)

    def approve(n, act, sig=None, high_s=False, other=False):
        d = H.action_digest(act)
        auth = RP_HASH + bytes([0x05]) + b"\x00\x00\x00\x09"
        cdj = json.dumps({"type": "webauthn.get", "challenge": H.b64u_encode(d), "origin": "https://heartcortex.ai"},
                         separators=(",", ":")).encode()
        msg = auth + hashlib.sha256(cdj).digest() + (b"x" if other else b"")
        seed = creds[n][0]
        if sig is None:
            sig = K[seed].sign_raw(msg) if seed in K else H.b64u_encode(H.p256_der(*H.p256_sign(seeds[seed], msg, high_s)))
        elif callable(sig):
            sig = H.b64u_encode(sig(H.p256_sign(seeds[seed], msg)))
        return {"credential": log.entries[idx[n]]["credential"], "authenticatorData": H.b64u_encode(auth),
                "clientDataJSON": H.b64u_encode(cdj), "signature": sig, "passkeyLog": log.proof(idx[n])}

    oc = uid()
    so = p3state(cuts=[entry(oc, "owner", "owner", safety=True)])
    a = action("lift", oc)

    def Lf(name, approvals, ok, status, present=True, check=None):
        w = liftw("cc-lift-cert", lift(oc))
        w["certificate"] = cert_wrapper(log, cl)
        w["approvals"], w["action"] = approvals, a
        inp = {"wrapper": w, "ownerPresent": True} if present else {"wrapper": w}
        return add(name, "13", "lift", inp, ok, status, pins=PR, facts=FACTS, st=so, check=check, **P3)
    cooling = res("coolingSec", 3600)
    der = lambda r, s_: H.p256_der(r, s_)
    Lf("P-256 passkey: an owner's ES256 approval and an operator's ES256 approval: held 1 hour",
       [approve("p256-owner", a), approve("p256-op", a)], True, 202, present=False, check=cooling)
    Lf("P-256 passkey: an operator's ES256 approval with the owner present: held 1 hour", [approve("p256-op", a)], True, 202,
       check=cooling)
    Lf("P-256 passkey: a high s is accepted, as WebAuthn does", [approve("p256-op", a, high_s=True)], True, 202, check=cooling)
    Lf("P-256 passkey: an Ed25519 passkey whose entry states alg -8 still verifies", [approve("ed-op-alg8", a)], True, 202,
       check=cooling)
    Lf("P-256 passkey refused: the signature is over another message", [approve("p256-op", a, other=True)], False, 403)
    Lf("P-256 passkey refused: the signature is r || s, not DER", [approve("p256-op", a, sig=lambda rs: rs[0].to_bytes(32, "big")
                                                                         + rs[1].to_bytes(32, "big"))], False, 403)
    Lf("P-256 passkey refused: DER with a byte after it", [approve("p256-op", a, sig=lambda rs: der(*rs) + b"\x00")], False, 403)
    def zero_s(rs):                    # a low s has its top bit clear: one more leading zero is not minimal DER
        sb = H.p256_der(1, rs[1])[5:]   # 02, length, s
        body = H.p256_der(rs[0], 1)[2:-3] + b"\x02" + bytes([sb[1] + 1]) + b"\x00" + sb[2:]
        return b"\x30" + bytes([len(body)]) + body
    Lf("P-256 passkey refused: DER whose s has a needless leading zero", [approve("p256-op", a, sig=zero_s)], False, 403)
    Lf("P-256 passkey refused: DER whose s is 0", [approve("p256-op", a, sig=lambda rs: der(rs[0], 0))], False, 403)
    Lf("P-256 passkey refused: DER whose s is the group order n", [approve("p256-op", a, sig=lambda rs: der(rs[0], H._EN))], False,
       403)
    Lf("P-256 passkey refused: a 65-byte key that is not on the curve", [approve("p256-off-curve", a)], False, 403)
    Lf("P-256 passkey refused: a 33-byte compressed point (the raw key is the 65-byte uncompressed point)",
       [approve("p256-compressed", a)], False, 403)
    Lf("P-256 passkey refused: a 65-byte key with no alg (no alg means Ed25519)", [approve("p256-no-alg", a)], False, 403)
    Lf("P-256 passkey refused: a 65-byte key under alg -8", [approve("p256-alg8", a)], False, 403)
    Lf("P-256 passkey refused: a 32-byte Ed25519 key under alg -7", [approve("ed-alg7", a)], False, 403)
    Lf("P-256 passkey refused: alg as text (ES256), not the COSE number", [approve("p256-alg-text", a)], False, 403)
    Lf("P-256 passkey refused: an Ed25519 passkey's signature in DER", [approve("ed-op-alg8", a, sig=H.b64u_encode(
        H.p256_der(*H.p256_sign(b"any", b"m"))))], False, 403)


PROTOCOL3_GENERATORS = (gen_p3_typed, gen_p3_fresh_cuts, gen_p3_reach, gen_p3_safety_cut, gen_p3_actions, gen_p3_lift_log, gen_p3_approvals,
                        gen_p3_policy, gen_p3_store, gen_p3_relay, gen_p3_p256)


def gen_protocol3():
    """The protocol 3 vectors take their IDs from their own range, so the rest of the file keeps its IDs."""
    start = _n[0]
    _n[0] = 0xA000
    try:
        for g in PROTOCOL3_GENERATORS:
            g()
    finally:
        _n[0] = start


PROTOCOL2_GENERATORS = (gen_p2_bucket, gen_p2_scratch, gen_p2_device_cap, gen_p2_unlogged, gen_p2_rollout, gen_p2_marks,
                 gen_p2_certificates, gen_p2_lifts, gen_p2_drills, gen_p2_leases,
                 gen_p2_wide_retraction)


def gen_offline_envelopes():
    """Rule 19.4: the Card defines the named offline envelopes (card.brain.offline.envelopes, the vector's config
    `offlineEnvelopes`). A lease naming one is accepted whether or not the Card defines it: under a name the Card does
    not define, nothing runs by itself offline (the Core's own tests, tests/brain.rs, check the Proposals)."""
    P = pins_noroot()
    S = state(nonces=[{"nonce": NONCE, "ageMs": 0}])
    named = {"tunnel": {"com.example.aircon.set_ramp_rate": {"arguments": {"ramp_rate": {"min": 1.5, "max": 2.5, "maxStep": 0.5}}}}}
    F = dict(FACTS, offlineEnvelopes=named)
    OFF = {"maxSec": 120, "uses": ["propose"]}
    add("lease naming an offline envelope the Card defines is accepted", "19.4", "lease",
        leasew("cc-lease", lease_obj(NONCE, offline=dict(OFF, envelope="tunnel"))), True, 200, pins=P, facts=F, st=S)
    add("lease naming an offline envelope the Card does not define is accepted (offline it runs nothing by itself)", "19.4",
        "lease", leasew("cc-lease", lease_obj(NONCE, offline=dict(OFF, envelope="cave"))), True, 200, pins=P, facts=F, st=S)


GENERATORS = (gen_b64, gen_time, gen_jcs, gen_typed, gen_merkle, gen_head, gen_cuts, gen_wide_cuts, gen_lifts,
              gen_root_lifts, gen_leases, gen_consult, gen_clock, gen_store, gen_bytes, gen_forged,
              gen_warden_issued, gen_warden_own, gen_revoked_models, gen_rotation, gen_lost_authority,
              gen_after_move, gen_witness_certs, gen_authority_cuts, gen_signer_ids, gen_confirm_targets,
              gen_move_review, gen_witness_renewal, gen_revocation_ends, gen_owner_physical,
              gen_cc_cut_certificate, gen_day_cuts, gen_cc_day_cuts_root, gen_rotation_cut_certificate,
              gen_cut_certificate_ends, gen_cut_ends_lease) + PROTOCOL2_GENERATORS + (gen_protocol3, gen_offline_envelopes)


def main():
    for g in GENERATORS:
        g()
    doc = {"format": "heart-killswitch-vectors/2",
           "source": "specification_heartcortex/Version1/tools/killswitch/vectors.py",
           "resolutions": "API Standard 1.0 Section 7.4; HEART Command Center 1.0; HEART Warden 1.0",
           "constants": {"provisionalMs": H.PROVISIONAL_MS, "nonceWindowMs": H.NONCE_WINDOW_MS,
                         "limitWindowMs": H.LIMIT_WINDOW_MS, "replayWindowMs": H.REPLAY_WINDOW_MS,
                         "deviceCap": [{"windowMs": w, "cuts": n} for w, n in H.CAP_WINDOWS],
                         "coolingMs": H.COOLING_MS, "heldMax": H.HELD_MAX, "rootPathMinMs": H.ROOT_PATH_MIN_MS,
                         "stepBuckets": [H.STEP_BUCKET[1], H.STEP_BUCKET[2], H.STEP_BUCKET[3]],
                         "stepAfterMs": [H.STEP_AFTER_MS[2], H.STEP_AFTER_MS[3]],
                         "policyMaxMs": H.POLICY_MAX_MS, "freshMs": H.FRESH_MS, "lapseEraseMs": H.LAPSE_ERASE_MS,
                         "drillWindowMs": H.DRILL_WINDOW_MS, "drillCapRefunds": H.DRILL_CAP_REFUNDS,
                         "singlePersonWaitMs": H.SINGLE_PERSON_WAIT_MS},
           "vectors": VECTORS}
    # one vector per line: compact, and still readable and diff-friendly
    head = dict(doc)
    del head["vectors"]
    with open(OUT, "w") as f:
        f.write(json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"vectors":[\n')
        f.write(",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in VECTORS))
        f.write("\n]}\n")
    counts = {}
    for v in VECTORS:
        counts[v["kind"]] = counts.get(v["kind"], 0) + 1
    print("wrote %d vectors to %s" % (len(VECTORS), OUT))
    print("%d vectors of the earlier rules given their Lift's log proof (rule 10.6)" % len(LIFT_LOG_ADDED))
    if "-v" in sys.argv:
        for n in LIFT_LOG_ADDED:
            print("  liftLog added: " + n)
    print(" ".join("%s=%d" % kv for kv in sorted(counts.items())))


if __name__ == "__main__":
    main()
