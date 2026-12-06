#!/usr/bin/env python3
"""Runs the kill-switch test vectors against the ESP32 Full starter's C judge (main/heart_core.c), on a computer.
Template: heart/embeddedstandard/test-full/v1.2611
SPDX-License-Identifier: Apache-2.0

The vectors are specification_heartcortex/Version1/tools/killswitch/vectors.json (format heart-killswitch-vectors/2;
README.md there gives the format). Each vector becomes a job for host/vectors.c, which includes the core itself: the job
builds the device's configuration from the vector's `config` exactly as the README maps it (system ID, owner, label
values as fleets, profiles, maker, models as id@version or id, uses), pins the Command Center's keys and the owner's
key from `pins`, loads the saved state from `state`, moves the monotonic clock by `monoStepMs`, and hands the input to
the core's production entry points (brain_cut, brain_lift, brain_lease, brain_consult, brain_rotate for `rotation`
vectors, and the strict parsers). Refusals are counted as the routes count them (brain_refused), and the forgery counts
per source are written back where the vector's state carries `forged`. The
core derives its own facts; nothing is injected. The runner compares `ok`, `status`, `result` and `forgery` with
`expect`, and the core's saved state, written in the vectors' canonical form, with `stateAfter`.

The template pins no root and no cut authority other than the owner's key, takes no certificates, keeps no Merkle log,
has no Warden and never moves to another Command Center. A vector that needs any of these cannot be run against it: it is counted as not applicable, with its
reason, and listed with --list. Nothing is skipped silently: every vector is either run or counted under a reason.

Mapping of what the core does not keep in the vectors' form:
  usedNonces  the core removes a nonce from its pending list when a lease uses it, so it never takes it again; the
              runner carries the state's usedNonces over and adds the nonce of an accepted lease.
  nonces      the core takes no nonce older than 600 s; the runner writes only the live ones.
  lapsed, usedRestores, revoked, timeFloor   root-only state: always empty here.
  wideHistory the core keeps one limit record for the Command Center's cut keys (no root, API Standard 7.4 rule
              10.5: one cut in 30 days, its cuts provisional for a day); it is written as that key's wideHistory item.

A vector with `clock` {wall, set, build} is run with that wall clock, whether a time source set it since boot, and that
build time: the core itself decides whether the clock is synchronised (API Standard 7.4 rule 17). A vector with
`capacity` {cuts, ids, memoryFullId} runs against a judge built with that store (BRAIN_CUTS, HEART_BRAIN_SEEN_MAX and
HEART_BRAIN_LIFT_MAX), whose next own cut takes memoryFullId; its state carries idAgeMs both ways.

Usage: python3 tools/run_vectors_esp32.py [--no-asan] [--list] [--verbose] [--only SUBSTRING]
"""
import collections, json, os, pathlib, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
T = ROOT / "templates" / "esp32-full"
KS = ROOT.parent / "specification_heartcortex" / "Version1" / "tools" / "killswitch"
sys.path.insert(0, str(KS))
import heart_switch as hs  # noqa: E402  (the reference: only its key check, ID-run expansion and canonical form are used)

ENCODINGS = ("b64", "time", "jcs", "typed")


def verifies(key, typ, obj, sig):
    try:
        return hs.verify_typed(key, typ, obj, sig)
    except Exception:  # noqa: BLE001
        return False



# The rules this judge follows: 1 for Core 0.10.1. A vector with a higher `protocol` (2: the Core 0.11 rules) is
# counted as not applicable, with its reason; raise this when the judge is rebuilt on those rules.
JUDGE_PROTOCOL = 1

def not_applicable(v):
    """Why the template cannot run this vector, or None."""
    kind = v["kind"]
    if v.get("protocol", 1) > JUDGE_PROTOCOL:
        return "judged by the Core 0.11 rules (protocol 2; this template's judge follows protocol %d)" % JUDGE_PROTOCOL
    if kind in ("bucket", "scratch"):
        return "a Core 0.11 known answer (bucket or scratch key; this template's judge follows protocol %d)" % JUDGE_PROTOCOL
    if kind in ("merkle", "head"):
        return "Merkle log and witnessed heads: the template keeps no log and pins no root"
    if kind in ENCODINGS:
        return None
    p = v.get("pins") or {}
    inp = v.get("input") or {}
    st = hs.expand_runs(v.get("state")) or {}
    if p.get("root"):
        return "a root is pinned: the template pins no root"
    if p.get("formerCommandCenters"):
        return "a former Command Center: the template does not move to another Command Center"
    if p.get("warden") or p.get("class", "KS-0") != "KS-0":
        return "a Warden or a kill switch class above KS-0: the template has no Warden"
    owners = [a for a in p.get("cutAuthorities", []) if a.get("by") == "owner"]
    authorities = [a["key"] for a in p.get("cutAuthorities", []) if a.get("by") != "owner"]
    if len(owners) > 1:
        return "more than one owner key: the template pins one"
    cc_cut = (p.get("commandCenter") or {}).get("cut")
    known = {k for k in (cc_cut, owners[0]["key"] if owners else None, "") if k is not None}
    if any(c.get("role") == "authority" for c in st.get("cuts", [])):
        return "the state holds a cut authority's cut: the template pins no cut authority but the owner"
    if set(st.get("applied", {})) - known or set(st.get("newestAt", {})) - known:
        return "the state holds IDs of a signer the template cannot pin"
    for member in ("lapsed", "usedRestores", "revoked"):
        if st.get(member):
            return f"the state holds {member}: root-only state"
    limits = st.get("wideHistory") or []
    if any(x.get("logged") or x.get("lasting") for x in limits):
        return "the state holds wideHistory of wide cuts: root-only state"
    if any(x.get("key") != cc_cut for x in limits) or len(limits) > 1:
        return "the state holds limit records of a signer other than the Command Center's cut key, or more than one"
    if any(c.get("wide") or c.get("limitProvisional") or c.get("confirmers") or c.get("logIndex") is not None
           for c in st.get("cuts", [])):
        return "the state holds a wide, confirmed or logged cut: root-only state"
    if st.get("timeFloor"):
        return "the state holds a time floor: certificates only, which need a root"
    if len(st.get("nonces", [])) > 8:
        return "more pending nonces than the template keeps (8)"
    cap = v.get("capacity")
    if len(st.get("cuts", [])) > (cap["cuts"] if cap else 12) - (0 if any(c.get("why") == "memory-full" for c in st.get("cuts", [])) else 1):
        return "more cuts than the template's cut set holds (all but one place, and its own memory-full)"
    if set(st.get("usedNonces", [])) & {n["nonce"] for n in st.get("nonces", [])}:
        return "a nonce both pending and used: the template removes a nonce once a lease uses it"
    if kind == "cut" and isinstance(inp.get("signal"), dict):
        s = inp["signal"]
        if s.get("key") in authorities or any(verifies(a, "cut", s, inp.get("signature", "")) for a in authorities):
            return "the input is a cut authority's: the template pins no cut authority but the owner"
    if kind == "lease" and "revocations" in inp:
        return "certificate revocations: the template takes no certificates"
    cfg = v.get("config") or {}
    for k in ("fleets", "profiles", "uses"):
        if any("," in x for x in cfg.get(k) or []):
            return "a configured value holds a comma"
    if any("," in m["id"] or "@" in m["id"] or "," in (m.get("version") or "") for m in cfg.get("models") or []):
        return "a configured model holds a comma or @"
    return None


def job(v):
    """The lines that run one vector."""
    kind = v["kind"]
    inp = v.get("input")
    out = []
    if kind in ENCODINGS:
        return [f"KIND {kind}", "INPUT " + json.dumps(inp), "RUN"]
    p = v.get("pins") or {}
    cfg = v.get("config") or {}
    if "system" in cfg:
        out.append("CFG system " + cfg["system"])
    for name, member in (("owner", "owner"), ("maker", "maker")):
        if cfg.get(member) is not None:
            out.append(f"CFG {name} {cfg[member]}")
    for name, member in (("labels", "fleets"), ("profiles", "profiles"), ("uses", "uses")):
        if cfg.get(member) is not None:
            out.append(f"CFG {name} " + ",".join(cfg[member]))
    if cfg.get("models") is not None:
        out.append("CFG models " + ",".join(m["id"] + ("@" + m["version"] if m.get("version") is not None else "") for m in cfg["models"]))
    physical = bool(p.get("physical"))
    out.append(f"CFG physical {int(physical)}")
    # restoreNeedsOwner false is refused at start with a physical signal: such a device is configured with it true
    out.append(f"CFG restore_without_owner {int(not p.get('restoreNeedsOwner') and not physical)}")
    out.append(f"CFG maxlease {p.get('maxLeaseSec', 300)}")
    for j, key in (p.get("commandCenter") or {}).items():
        out.append(f"PIN {j} {key}")
    for a in p.get("cutAuthorities", []):
        if a.get("by") == "owner":
            out.append(f"PIN owner {a['key']}")
    if v.get("clock") is not None:
        c = v["clock"]
        if not all(type(c.get(k)) is int for k in ("wall", "build")) or type(c.get("set")) is not bool:
            return None
        out.append(f"CLOCK {c['wall']} {int(c['set'])} {c['build']}")
    else:
        out.append(f"NOW {v.get('now', 0)}")
    if v.get("capacity"):
        out.append(f"NEXTID {v['capacity']['memoryFullId']}")
    out.append("START")
    st = hs.expand_runs(v.get("state")) or {}
    cc_cut = (p.get("commandCenter") or {}).get("cut")
    owner = next((a["key"] for a in p.get("cutAuthorities", []) if a.get("by") == "owner"), None)
    signer = {cc_cut: "cc", owner: "owner", "": "system"}
    out.append(f"EPOCH {st.get('cutEpoch', 0)}")
    for c in st.get("cuts", []):
        out.append("CUT " + json.dumps(c))
    ages = st.get("idAgeMs") or {}
    for key, ids in st.get("applied", {}).items():
        out += [f"APPLIED {signer[key]} {i} {ages.get(i, 0)}" for i in ids]
    for key, at in st.get("newestAt", {}).items():
        out.append(f"NEWEST {signer[key]} {at}")
    out += [f"LIFTID {i} {ages.get(i, 0)}" for i in st.get("usedLifts", [])]
    out += [f"LIMIT {x['id']} {x.get('ageMs', 0)}" for x in st.get("wideHistory", [])]
    out += [f"NONCE {n['nonce']} {n.get('ageMs', 0)}" for n in st.get("nonces", [])]
    if st.get("lease"):
        out.append("LEASE " + json.dumps(st["lease"]))
    if "forged" in st:
        f = st["forged"]
        out.append(f"FORGED {f['lease']} {f['cut']} {f['lift']} {f['other']}")
    out.append(f"STEP {v.get('monoStepMs', 0)}")
    if kind == "cut" and isinstance(inp, dict) and "own" in inp:
        out += ["KIND own", "INPUT " + json.dumps(inp["own"])]
    elif kind == "lease" and isinstance(inp, dict) and "consult" in inp:
        out += ["KIND consult", "INPUT " + json.dumps(inp["consult"])]
    else:
        out += [f"KIND {kind}", "INPUT " + json.dumps(inp)]
    out.append("RUN")
    return out


def state_after(v, got):
    """The core's saved state in the vectors' canonical form, with the mapping in the module notes."""
    st = dict(got["state"])
    before = hs.expand_runs(v.get("state")) or {}
    used = list(before.get("usedNonces", []))
    inp = v.get("input") or {}
    if v["kind"] == "lease" and got.get("ok") and isinstance(inp.get("lease"), dict):
        used.append(inp["lease"]["nonce"])
    st.update(lapsed=[], usedRestores=list(before.get("usedRestores", [])), usedNonces=used,
              revoked=list(before.get("revoked", [])), timeFloor=before.get("timeFloor", 0) or 0)
    if not v.get("capacity"):
        st.pop("idAgeMs", None)                           # written only for a store smaller than the standard's
    return hs.canonical_state(st)


def compare(v, got):
    """The differences between what the core did and the vector, as text; empty if it passes."""
    exp, diffs = v["expect"], []
    if got.get("ok") != exp["ok"]:
        diffs.append(f"ok {got.get('ok')} != {exp['ok']}")
    for k in ("status", "result", "forgery"):
        if k in exp and got.get(k) != exp[k]:
            diffs.append(f"{k} {json.dumps(got.get(k))[:300]} != {json.dumps(exp[k])[:300]}")
    if "stateAfter" in v:
        want = hs.canonical_state(hs.expand_runs(v["stateAfter"]))
        if "state" not in got:
            diffs.append("no state written")
        else:
            have = state_after(v, got)
            for k in want:
                if have.get(k) != want[k]:
                    diffs.append(f"stateAfter.{k} {json.dumps(have.get(k))[:400]} != {json.dumps(want[k])[:400]}")
    if got.get("error"):
        diffs.append(got["error"])
    return diffs


def build(d, asan, cap=None):
    """The judge, with the standard's store, or with cap = (cuts, ids): a smaller one."""
    exe = d / ("vectors" if cap is None else f"vectors-{cap[0]}-{cap[1]}")
    cmd = ["cc", "-O1", "-std=c99", "-Wall", "-Wextra", "-Werror", f"-I{T / 'main'}", "-o", str(exe),
           str(T / "host" / "vectors.c"), str(T / "main" / "heart_ed25519.c"), "-lm"]
    if cap is not None:
        cmd[1:1] = [f"-DBRAIN_CUTS={cap[0]}", f"-DHEART_BRAIN_SEEN_MAX={cap[1]}", f"-DHEART_BRAIN_LIFT_MAX={cap[1]}"]
    if asan:
        cmd[1:1] = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g"]
    subprocess.run(cmd, check=True)
    return exe


def store(v):
    c = v.get("capacity")
    return None if not c else (c["cuts"], c["ids"])


def main():
    asan = "--no-asan" not in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    data = json.loads((KS / "vectors.json").read_text())
    assert data["format"] == "heart-killswitch-vectors/2", data["format"]
    vectors = [v for v in data["vectors"] if not only or only in v["name"]]
    d = pathlib.Path(tempfile.mkdtemp(prefix="heart-vectors-esp32-"))
    try:
        na, run = collections.defaultdict(list), []
        groups = collections.defaultdict(list)            # store -> the vectors run on a judge built with it
        for v in vectors:
            why = not_applicable(v)
            if why:
                na[why].append(v)
            else:
                run.append(v)
                groups[store(v)].append(v)
        answers = {}
        for cap, vs in groups.items():
            exe = build(d, asan, cap)
            lines = []
            for v in vs:
                lines += job(v) or [f"KIND {v['kind']}", "INPUT null", "RUN"]
            proc = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True)
            if proc.returncode or "runtime error" in proc.stderr or "AddressSanitizer" in proc.stderr:
                print(proc.stderr[-3000:])
                print("FAIL  the C judge stopped or reported a memory error")
                return 1
            outs = proc.stdout.split("\n")[:-1]           # not splitlines: U+2028 is text here
            if len(outs) != len(vs):
                print(f"FAIL  {len(outs)} answers for {len(vs)} vectors")
                return 1
            answers.update({id(v): line for v, line in zip(vs, outs)})
        per_kind = collections.Counter()
        failed = []
        for v in run:
            diffs = compare(v, json.loads(answers[id(v)]))
            per_kind[(v["kind"], not diffs)] += 1
            if diffs:
                failed.append((v, diffs))
        kinds = sorted({k for k, _ in per_kind})
        print(f"vectors.json: {len(data['vectors'])} vectors" + (f" ({len(vectors)} selected)" if only else ""))
        print(f"run against the C judge: {len(run)}; passed {len(run) - len(failed)}, failed {len(failed)}"
              f"{' (built with AddressSanitizer and UBSan)' if asan else ''}")
        for k in kinds:
            print(f"  {k:6} passed {per_kind[(k, True)]:4}  failed {per_kind[(k, False)]}")
        print(f"not applicable to the template: {sum(len(x) for x in na.values())}")
        for why, vs in sorted(na.items(), key=lambda x: -len(x[1])):
            counts = collections.Counter(v["kind"] for v in vs)
            print(f"  {len(vs):4}  {why}  ({', '.join(f'{k} {n}' for k, n in sorted(counts.items()))})")
            if "--list" in sys.argv:
                for v in vs:
                    print(f"          {v['kind']:5} {v['name']}")
        for v, diffs in failed[:60]:
            print(f"FAIL  [{v['kind']}] {v['name']}")
            for x in diffs[:4]:
                print("        " + x)
            if "--verbose" in sys.argv:
                print("        note: " + str(v.get("note", "")))
        assert len(run) + sum(len(x) for x in na.values()) == len(vectors), "every vector is run or counted"
        return 1 if failed else 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
