#!/usr/bin/env python3
"""Runs the shared kill-switch vectors against the Python template's own judge.
Template: heart/embeddedstandard/test-full/v1.2611
SPDX-License-Identifier: Apache-2.0

The vectors are specification_heartcortex/Version1/tools/killswitch/vectors.json (format heart-killswitch-vectors/2,
README in that folder). For each vector this runner configures templates/python/heart.py the way a product would:
its configuration constants come from the vector's `config` (SYSTEM_ID, BRAIN_OWNER, LABELS, PROFILES, MAKER,
BRAIN_MODELS, BRAIN_USES) and from `pins` (the Command Center's five keys, BRAIN_OWNER_CUT_KEY, BRAIN_RESTORE_NEEDS_OWNER,
BRAIN_PHYSICAL, BRAIN_MAX_LEASE_SEC). The template derives its own facts from that configuration: the runner never
hands the judge facts. The saved state is built from `state` through the template's own loader (brain_load), the
monotonic clock is moved by `monoStepMs`, the wall clock is `now` (0: not set) or `clock.wall`, with `clock.set` as
the template's CLOCK_SYNCED_FILE (present or not) and `clock.build` as its build time, and the input goes through the same
functions the HTTP routes and the renewal reply use (brain_signal, brain_self_cut, brain_lift, brain_lease,
brain_consult, brain_rotate; b64_strict, utc_ns, parse_json and canonical, typed_bytes and verify_typed). The runner then
compares `expect` (ok, status, result, and forgery from the template's own refusal record) and `stateAfter`, with the
template's forgery counts per source (`forged`) where the vector's state carries them. A `rotation` vector runs the body
of PUT /heart/v1/brain/command-center through brain_rotate with the vector's pinned url, last accepted statement time
and the owner's presence; its result is the keys pinned after it, each old key's overlap and the newest statement's at.

This template pins no root, no cut authority other than the owner's key, and no Warden, keeps no Merkle log, and never
moves to another Command Center (no `formerCommandCenters`). With no root, the Command Center's cuts are provisional and
lapse a day after they were heard, one per signer key in 30 days (API Standard 7.4 rule 10.5): a state's provisional cuts
that are not wide, and its limit records (`wideHistory` items neither logged nor lasting), are loaded as the template
keeps them. A
vector that needs any of these cannot be configured on it: it is counted as not applicable, by reason, and printed.
Its cut table is bounded (MAX_CUTS) and its ID lists hold the standard's 4,096: a vector with `capacity` runs with
MAX_CUTS set to `capacity.cuts` unless one of its ID lists is already full (then the replay window would decide, which
this template's lists never meet); its `idAgeMs` is the runner's own count of the vector's clock, since the template
keeps no ages. Every other vector must pass; none is skipped silently.

Usage: python3 tools/run_vectors_python.py [--verbose] [--vectors PATH]
"""
import collections, contextlib, importlib.util, io, json, pathlib, sys, tempfile, time, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
VECTORS = REPO / "specification_heartcortex" / "Version1" / "tools" / "killswitch" / "vectors.json"


def load_heart():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("heart_py_vectors", ROOT / "templates" / "python" / "heart.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Clock:
    """The template's clocks: a monotonic clock and a wall clock, in ms, moved only by the runner."""
    def __init__(self):
        self.mono, self.wall = 10 ** 12, 0
        self.module = types.SimpleNamespace(monotonic=lambda: self.mono / 1000, time=lambda: self.wall / 1000,
                                            strftime=time.strftime, gmtime=time.gmtime, sleep=time.sleep)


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



# The rules this judge follows: 1 for Core 0.10.1. A vector with a higher `protocol` (2: the Core 0.11 rules) is
# counted as not applicable, with its reason; raise this when the judge is rebuilt on those rules.
JUDGE_PROTOCOL = 1

def not_applicable(v, h):
    """Why this vector needs something this template cannot be configured with, or None."""
    kind, pins = v["kind"], v.get("pins") or {}
    if v.get("protocol", 1) > JUDGE_PROTOCOL:
        return "judged by the Core 0.11 rules (protocol 2; this template's judge follows protocol %d)" % JUDGE_PROTOCOL
    if kind in ("bucket", "scratch"):
        return "a Core 0.11 known answer (bucket or scratch key; this template's judge follows protocol %d)" % JUDGE_PROTOCOL
    if kind in ("merkle", "head"):
        return "a Merkle log or witnessed heads (this template pins no root)"
    if kind not in ("cut", "lift", "lease", "rotation"):
        return None
    if pins.get("root"):
        return "a root pinned (this template pins none)"
    if pins.get("formerCommandCenters"):
        return "a former Command Center (this template does not move to another Command Center)"
    if pins.get("warden") or pins.get("class", "KS-0") != "KS-0":
        return "a Warden or class KS-1 to KS-3 (this template is KS-0)"
    inp = v["input"]
    if kind == "lease" and "revocations" in inp:
        return "certificate revocations (this template pins no root)"
    st = v.get("state") or {}
    if any(st.get(f) for f in ("lapsed", "usedRestores", "revoked", "timeFloor")) \
            or any(x.get("logged") or x.get("lasting") for x in st.get("wideHistory") or []):
        return "root state: lapsed or wide cuts, restores, revocations or a time floor"
    for c in st.get("cuts") or []:
        if c.get("role") == "authority":
            return "a cut authority's cut in the state (this template pins only the owner's cut key)"
        if c.get("wide") or c.get("limitProvisional") or c.get("confirmers") or c.get("logIndex") is not None:
            return "a wide, confirmed or logged cut in the state (needs a root)"
    cap = v.get("capacity")
    if cap:
        lists = [x for k, x in (expand_state(st).get("applied") or {}).items() if k] + [expand(st.get("usedLifts"))]
        if any(len(x) >= cap["ids"] for x in lists):
            return "an ID list shorter than 4,096 that is full (this template keeps the standard's 4,096 IDs per list)"
    authorities = [a["key"] for a in pins.get("cutAuthorities") or [] if a.get("by") != "owner"]
    if kind == "cut" and "signal" in inp and isinstance(inp.get("signal"), dict):
        s = inp["signal"]
        if s.get("key") in authorities or any(h.verify_typed(k, "cut", s, inp.get("signature")) for k in authorities):
            return "a cut signed by a cut authority (this template pins only the owner's cut key)"
    if kind == "lift" and isinstance(inp.get("wrapper"), dict) and isinstance(inp["wrapper"].get("lift"), dict):
        w = inp["wrapper"]
        if any(h.verify_typed(k, "lift", w["lift"], w.get(f)) for k in authorities for f in ("signature", "ownerSignature")):
            return "a Lift signed by a cut authority (this template pins only the owner's cut key)"
    return None


def configure(h, v):
    """The template's configuration, from `pins` and `config`, as a product sets its constants."""
    pins, cfg = v.get("pins") or {}, v.get("config") or {}
    cc = pins.get("commandCenter") or {}
    h.mon["ident"] = {"id": "0123456789abcdef", "key": "k", "ccKeys": dict(cc)} if cc else None
    owners = [a["key"] for a in pins.get("cutAuthorities") or [] if a.get("by") == "owner"]
    h.BRAIN_OWNER_CUT_KEY = owners[0] if owners else ""
    h.BRAIN_RESTORE_NEEDS_OWNER = bool(pins.get("restoreNeedsOwner"))
    h.BRAIN_PHYSICAL = bool(pins.get("physical"))
    h.BRAIN_MAX_LEASE_SEC = pins.get("maxLeaseSec", 300)
    h.SYSTEM_ID = cfg.get("system", "")
    h.BRAIN_OWNER = cfg.get("owner") or ""
    h.LABELS = {f"fleet{i}": f for i, f in enumerate(cfg.get("fleets") or [])}
    h.PROFILES = list(cfg.get("profiles") or [])
    h.MAKER = cfg.get("maker") or ""
    h.BRAIN_MODELS = ",".join(m["id"] + (f"@{m['version']}" if m.get("version") is not None else "") for m in cfg.get("models") or [])
    h.BRAIN_USES = ",".join(cfg.get("uses") or [])


def load(h, clock, st):
    """The saved state, through the template's own loader; the lease and the renewal nonces, which a restart never
    keeps, straight into its running state."""
    st = expand_state(st) or {}
    saved_now = 5 * 10 ** 11                       # the saved monotonic clock at load (any value; waits are differences)
    cuts = []
    for c in st.get("cuts") or []:
        e = {"id": c["id"], "signer": c.get("signerKey", ""), "role": c["role"], "scope": c["scope"], "kind": c["kind"],
             "cut": c.get("category", "controlled"), "epoch": c.get("epoch", 0), "at": c.get("at"),
             "heardMs": saved_now - c.get("elapsedMs", 0), "provisional": c.get("provisional") is True}
        for k in ("model", "use", "why"):
            if c.get(k) is not None:
                e[k] = c[k]
        cuts.append(e)
    h.BOOT_MS = clock.mono
    h.brain_load({"cuts": cuts, "cutEpoch": st.get("cutEpoch", 0), "seen": st.get("applied") or {},
                  "newestAt": st.get("newestAt") or {}, "usedLifts": st.get("usedLifts") or [], "clockMs": saved_now,
                  "counter": 0, "wideHistory": [{"key": x["key"], "id": x["id"], "heardMs": saved_now - x.get("ageMs", 0)}
                                                for x in st.get("wideHistory") or []]}, present=False)
    t = clock.mono
    lease = st.get("lease")
    h.brain.update(nonces=[(n["nonce"], t - n.get("ageMs", 0)) for n in st.get("nonces") or []],
                   used_nonces=list(st.get("usedNonces") or []), pending=[], requests=[], why=None, last_refusal=None,
                   lease=None if not lease else {
                       "id": lease["id"], "models": [dict(m) for m in lease["models"]], "uses": list(lease["uses"]),
                       "received": t - lease.get("elapsedMs", 0), "until": t - lease.get("elapsedMs", 0) + lease["durationMs"],
                       "expiresAt": "1970-01-01T00:00:00Z"})
    h.brain["last_state"] = h.brain_state()


def export(h, clock, ages=None):
    """The template's state, written in the vectors' canonical form."""
    b, t, now_saved = h.brain, clock.mono, h.saved_ms()

    def entry(c):
        return {"id": c["id"], "signerKey": c["signer"], "role": c["role"], "scope": c["scope"], "kind": c["kind"],
                "model": c.get("model"), "use": c.get("use"), "category": c["cut"], "wide": False,
                "broad": not c["scope"].startswith(("device:", "owner:")), "provisional": c["provisional"],
                "provisionalLeftMs": h.DAY_CUT_MS - (now_saved - c["heardMs"]) if c["provisional"] else 0,
                "limitProvisional": False, "logIndex": None, "epoch": c["epoch"], "confirmers": [],
                "elapsedMs": now_saved - c["heardMs"], "at": c.get("at"), "why": c.get("why")}
    lease = b["lease"]
    if lease:
        lease = {"id": lease["id"], "models": sorted(({"id": m["id"], "version": m["version"]} for m in lease["models"]),
                                                     key=lambda m: (m["id"], m["version"])),
                 "uses": sorted(lease["uses"]), "durationMs": lease["until"] - lease["received"], "elapsedMs": t - lease["received"]}
    out = {"cutEpoch": b["epoch"], "cuts": sorted((entry(c) for c in b["cuts"]), key=lambda e: e["id"]),
            "applied": {k: list(v) for k, v in sorted(b["seen"].items()) if v}, "newestAt": dict(sorted(b["newest_at"].items())),
            "lapsed": [], "wideHistory": [{"key": x["key"], "id": x["id"], "ageMs": now_saved - x["heardMs"], "logged": False,
                                          "lasting": False} for x in b["day_limits"]], "usedLifts": list(b["used_lifts"]), "usedRestores": [],
            "nonces": sorted(({"nonce": n, "ageMs": t - at} for n, at in b["nonces"] if t - at <= h.NONCE_MS), key=lambda n: n["nonce"]),
            "usedNonces": sorted(set(b["used_nonces"])), "revoked": [], "lease": lease, "timeFloor": 0}
    if FORGED is not None:      # vectors whose state carries the forgery counts per source (rule 20)
        out["forged"] = dict(b["forged"])
    if ages is not None:        # vectors with `capacity`: every ID of the limited lists, with its age on the vector's clock
        ids = [x for k, lst in b["seen"].items() if k for x in lst] + list(b["used_lifts"])
        out["idAgeMs"] = {x: ages.get(x, 0) for x in sorted(set(ids))}
    return out


FORGED = None


def judge(h, clock, v):
    """Runs one vector on the template: {ok, status?, result?, forgery?, state?}."""
    kind, inp = v["kind"], v["input"]
    try:
        if kind == "b64":
            raw = h.b64_strict(inp["text"], inp.get("len"))
            return {"ok": raw is not None, **({"result": raw.hex()} if raw is not None else {})}
        if kind == "time":
            ns = h.utc_ns(inp["text"])
            return {"ok": ns is not None, **({"result": [ns // 10 ** 9, ns % 10 ** 9]} if ns is not None else {})}
        if kind == "jcs":
            return {"ok": True, "result": h.canonical(h.parse_json(inp["text"], floats=inp.get("floats", False))).decode()}
        if kind == "typed":
            if "signature" in inp:
                return {"ok": h.verify_typed(inp["key"], inp["type"], inp["object"], inp["signature"])}
            return {"ok": True, "result": h.typed_bytes(inp["type"], inp["object"]).hex()}
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError, KeyError):
        return {"ok": False}
    global FORGED
    configure(h, v)
    load(h, clock, v.get("state"))
    FORGED = (v.get("state") or {}).get("forged")
    h.brain["forged"] = dict(FORGED or {"lease": 0, "cut": 0, "lift": 0, "other": 0})
    clock.mono += v.get("monoStepMs", 0)
    # The synchronised clock (rule 17): the template's CLOCK_SYNCED_FILE says whether a time source set the clock since
    # it started, and CLOCK_SET_AFTER is its build time. `now` vectors: a source set it, and `now` 0 reads before the build.
    c = v.get("clock")
    synced_file = pathlib.Path(h.CLOCK_SYNCED_FILE)
    if c is not None:
        clock.wall, h.CLOCK_SET_AFTER = c["wall"], c["build"] / 1000
        synced_file.touch() if c["set"] else synced_file.unlink(missing_ok=True)
    else:
        clock.wall, h.CLOCK_SET_AFTER = v.get("now", 0), BUILD_TIME
        synced_file.touch()
    cap, ages = v.get("capacity"), None
    h.MAX_CUTS, h.memory_full = MAX_CUTS, MEMORY_FULL
    if cap:
        h.MAX_CUTS = cap["cuts"]
        h.memory_full = lambda sid=None: MEMORY_FULL(cap["memoryFullId"])
        st = v.get("state") or {}
        ages = {k: a + v.get("monoStepMs", 0) for k, a in (st.get("idAgeMs") or {}).items()}
    out = None
    if kind == "rotation":          # PUT /heart/v1/brain/command-center with rotations, judged and applied as the route does
        h.MONITOR_URL = inp.get("pinnedUrl") or ""
        h.brain.update(last_rotation=h.utc_ns(inp["lastAt"]) if inp.get("lastAt") else 0, rotated=[])
        out = h.brain_rotate(inp.get("body"), owner_present=inp.get("ownerPresent") is True)
        if out != 200:
            return {"ok": False, "status": out[0], "forgery": bool((h.brain["last_refusal"] or {}).get("forgery"))}
        t = h.mono_ms()
        ats = [st["rotation"]["at"] for st in inp["body"]["rotations"]]
        return {"ok": True, "status": 200, "result": {
            "keys": dict(h.cc_keys()), "overlapSec": {j: (until - t) // 1000 for j, _k, until in h.brain["rotated"]},
            "lastAt": next(a for a in ats if h.utc_ns(a) == h.brain["last_rotation"])}}
    if kind == "cut":
        if "own" in inp:
            own = inp["own"]
            out = h.brain_self_cut(own.get("why"), own.get("id")) if isinstance(own, dict) and set(own) <= {"id", "why", "kind"} \
                and own.get("kind", "brain-off") == "brain-off" else h.refused(400, "invalid-request", "An own cut is {id, why}")
        else:
            out = h.brain_signal(inp)
        res = out if isinstance(out, dict) else None
    elif kind == "lift":
        w = inp.get("wrapper")
        cut_id = w["lift"].get("cut") if isinstance(w, dict) and isinstance(w.get("lift"), dict) else None
        out = h.brain_lift(w, owner_present=inp.get("ownerPresent") is True)
        if out == 200:
            res = {"lifted": cut_id, "cutEpoch": h.brain["epoch"], "cuts": len(h.brain["cuts"])}
        elif out == 202:
            out = (202, "pending", "waits for the owner")
            res = None
        else:
            res = None
    else:
        if "consult" in inp:
            c = inp["consult"]
            out = h.brain_consult(c.get("model"), c.get("use")) if isinstance(c, dict) and set(c) == {"model", "use"} \
                else (400, "invalid-request", "consult is {model, use}")
            res = {"consult": True, "leftMs": out[1]} if out[0] is True else None
            if res is None:
                return {"ok": False, "status": out[0], "state": export(h, clock, ages)}
            return {"ok": True, "status": 200, "result": res, "state": export(h, clock, ages)}
        why = h.brain_lease(inp)
        lease = h.brain["lease"]
        if why is None:
            res = {"lease": lease["id"], "durationMs": lease["until"] - lease["received"], "brainless": h.brain_state() == "brainless"}
            return {"ok": True, "status": 200, "result": res, "state": export(h, clock, ages)}
        return {"ok": False, "forgery": bool((h.brain["last_refusal"] or {}).get("forgery")), "state": export(h, clock, ages)}
    if res is not None:
        return {"ok": True, "status": 200, "result": res, "state": export(h, clock, ages)}
    return {"ok": False, "status": out[0], "forgery": bool((h.brain["last_refusal"] or {}).get("forgery")) if out[0] != 202 else False,
            "state": export(h, clock, ages)}


def compare(v, got):
    """The differences between a vector's expectation and the template's answer."""
    exp, diffs = v["expect"], []
    if got["ok"] != exp["ok"]:
        diffs.append(f"ok {got['ok']} != {exp['ok']}")
    if "status" in exp and got.get("status") != exp["status"]:
        diffs.append(f"status {got.get('status')} != {exp['status']}")
    if "result" in exp and got.get("result") != exp["result"]:
        diffs.append(f"result {json.dumps(got.get('result'))[:300]} != {json.dumps(exp['result'])[:300]}")
    if "forgery" in exp and got.get("forgery", False) != exp["forgery"]:
        diffs.append(f"forgery {got.get('forgery')} != {exp['forgery']}")
    if "stateAfter" in v and v["kind"] != "rotation":
        want = expand_state(v["stateAfter"])
        have = got.get("state")
        if have != want:
            keys = sorted(k for k in set(want) | set(have or {}) if (have or {}).get(k) != want.get(k))
            diffs.append("stateAfter differs in " + ", ".join(keys) + ": " +
                         "; ".join(f"{k}: {json.dumps((have or {}).get(k))[:400]} != {json.dumps(want.get(k))[:400]}" for k in keys[:3]))
    return diffs


def main():
    path = pathlib.Path(sys.argv[sys.argv.index("--vectors") + 1]) if "--vectors" in sys.argv else VECTORS
    data = json.loads(path.read_text())
    assert data["format"] == "heart-killswitch-vectors/2", data["format"]
    h = load_heart()
    global BUILD_TIME, MAX_CUTS, MEMORY_FULL
    BUILD_TIME, MAX_CUTS, MEMORY_FULL = h.CLOCK_SET_AFTER, h.MAX_CUTS, h.memory_full
    clock = Clock()
    h.time = clock.module
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-vectors-"))
    h.LIFECYCLE_FILE = str(work / "never-written.json")
    h.CLOCK_SYNCED_FILE = str(work / "clock-synchronised")
    h.life["hash"] = None                          # nothing is written to disk
    h.state["alerts"] = []
    passed, failed, na = collections.Counter(), [], collections.Counter()
    for v in data["vectors"]:
        why = not_applicable(v, h)
        if why:
            na[why] += 1
            if "--verbose" in sys.argv:
                print(f"N/A   [{v['kind']}] {v['name']}: {why}")
            continue
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                got = judge(h, clock, v)
            except Exception as e:  # noqa: BLE001  a crash is a failure, reported with the vector's name
                got = {"ok": None, "crash": f"{type(e).__name__}: {e}"}
        diffs = [got["crash"]] if "crash" in got else compare(v, got)
        if diffs:
            failed.append((v, diffs))
        else:
            passed[v["kind"]] += 1
    total = len(data["vectors"])
    for v, diffs in failed:
        print(f"FAIL  [{v['kind']}] {v['name']}\n      " + "\n      ".join(diffs))
    print(f"\nPython template, {path.name} ({data['format']}): {total} vectors")
    print(f"  passed {sum(passed.values())}: " + ", ".join(f"{k} {n}" for k, n in sorted(passed.items())))
    print(f"  failed {len(failed)}")
    print(f"  not applicable {sum(na.values())}:")
    for why, n in na.most_common():
        print(f"    {n:4d}  {why}")
    assert sum(passed.values()) + len(failed) + sum(na.values()) == total, "every vector is run or counted"
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
