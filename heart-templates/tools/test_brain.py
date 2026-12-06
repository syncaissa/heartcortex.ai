#!/usr/bin/env python3
"""Tests the brain switch (the kill switch: Lease, Cut, Lift; API Standard 7.4, decision D36) in the Python template, and
in both the Python and ESP32 Full templates against a real Command Center (heart-monitor/test/serve.mjs) on this machine.
Template: heart/embeddedstandard/test-full/v1.2611
SPDX-License-Identifier: Apache-2.0

  1. Unit checks of templates/python/heart.py, in this process: RFC 8785, typed signatures and the five keys, leases
     fenced by nonce and cut epoch, cuts with no clock check, facts from the configuration, who may lift (key holders,
     the owner present), the saved cut set (restart, rollback, a full table), strict time, keys and JSON, answers, the
     self-cut, the owner's part of a lift (presence at the device, Actions, Idempotency-Key), and the shared vectors
     (run_vectors_python.py).
  2. The Python template as a program, against a fake Command Center that follows API Standard 7.4 (fake_cc.py):
     a lease used to explain an alert, a forged answer rejected, fenced leases refused, expiry with the link blocked,
     cuts that stick across restarts while leases keep coming, Lifts that wait for the owner, strict JSON and the
     per-client rate limit on the brain POSTs.
  3. Both templates against the real Command Center of heart-monitor, with a fake model provider: the owner turns the
     brain on, an alert is explained with a signed answer, the owner cuts it, lifts the cut on the site with a passkey,
     and approves the Lift at the device. Skipped with --no-site, or when node is not installed.
The ESP32 core's own brain checks are in test_full_starter.py.

Usage: python3 tools/test_brain.py [--no-site] [--asan]
Needs: cryptography and jsonschema; node for part 3.
"""
import contextlib, hashlib, http.client, http.server, importlib.util, io, json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile
import secrets, threading, time, urllib.error, urllib.parse, urllib.request, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "tools"))
from fake_cc import FakeCC, jcs, digest, b64u, iso, renewal_problem  # noqa: E402
from passkey import Passkey, attestation_roots, setup_code  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402
from test_templates import valid, wait_port, PORT  # noqa: E402

SYSTEM = "org.example.my-product"
results = []



def shown_owner_key(work):
    """The owner key, as the device shows it once (its standard error). Only its hash is kept (API Standard 8.2)."""
    log = work / "stderr.log"
    found = re.findall(r"owner key \(shown once[^)]*\): (\S+)", log.read_text()) if log.exists() else []
    return found[0] if found else None

def test(name):
    def wrap(fn):
        try:
            fn()
            results.append((name, True))
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            results.append((name, False))
            print(f"FAIL  {name}: {e!r}")
    return wrap


def until(check, seconds=15, what="condition"):
    end = time.time() + seconds
    while time.time() < end:
        v = check()
        if v:
            return v
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {what}")


# ---------------------------------------------------------------- 1. unit checks, in this process

def load_heart():
    sys.dont_write_bytecode = True       # leave no cache in templates/python
    spec = importlib.util.spec_from_file_location("heart_py", ROOT / "templates" / "python" / "heart.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def unit():
    h = load_heart()
    # Every save goes to a temporary folder, never to the project (h.LIFECYCLE_FILE is relative by default).
    h.LIFECYCLE_FILE = str(pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-unit-")) / "heart-lifecycle.json")
    cc = FakeCC(SYSTEM)
    owner_key = Ed25519PrivateKey.generate()
    owner_pub = b64u(owner_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    h.mon["ident"] = {"id": "0123456789abcdef", "key": "k", "siteKey": cc.pub["decision"], "ccKeys": dict(cc.pub)}
    h.BRAIN_OWNER_CUT_KEY = owner_pub
    h.BRAIN_MODELS, h.BRAIN_USES = "fake/model@1", "explain"     # the configuration: the facts every lease and cut meets
    h.state["alerts"] = []

    old_pub = lambda k: b64u(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))  # noqa: E731
    monitor_url = h.MONITOR_URL

    def fresh():
        h.brain.update(lease=None, why=None, since=None, requests=[], rejected=0, rejections=[], rejected_since_renewal=0,
                       next_renew=0.0, renew_now=False, nonces=[], pending=[], last_state="brainless", cuts=[], epoch=0,
                       seen={}, newest_at={}, used_lifts=[], used_nonces=[], clock_ms=0, counter=0, last_refusal=None,
                       last_rotation=0, rotated=[], rotations=[], day_limits=[])

    @contextlib.contextmanager
    def frozen():
        """The device's monotonic clock stands still, so a wait is checked to the millisecond."""
        real, t = h.mono_ms, h.mono_ms()
        h.mono_ms = lambda: t
        try:
            yield
        finally:
            h.mono_ms = real

    def month_on():
        """30 days on, on the saved monotonic clock: the Command Center's cut key may cut once more (no root, rule 10.5)."""
        h.brain["clock_ms"] += h.LIMIT_WINDOW_MS

    def renew(**kw):
        """One renewal as brain_loop sends it, answered by the fake Command Center with a lease (or `kw`)."""
        body = h.brain_renewal()
        assert renewal_problem(body) is None, renewal_problem(body)
        return body, cc.make_lease(body, **kw)

    def leased(**kw):
        body, w = renew(**kw)
        out = h.brain_lease(w)
        assert out is None, out
        return w

    @test("unit: RFC 8785 matches an independent implementation, for nested objects, arrays, numbers and text")
    def _():
        cases = [{"b": [1, 2.5, {"z": None, "a": True}], "a": "x"}, [0.1, 1e21, 1e-7, 123456789012345680000.0, -0.0, 5e-324,
                 1.7976931348623157e308, 100, 2 ** 60, 0.000001, 1e-6 / 3], {"€": 1, "\U0001F600": 2, "ﬁ": 3, "a\u0000": "\n\"\\"},
                 {"text": "°C — ✓ \U0001F600 \u0007  "}]
        for c in cases:
            assert h.canonical(c) == jcs(c).encode(), (h.canonical(c), jcs(c))
        assert h.canonical([1e21, 1e20, 0.1, 1.5e-7, -2.5]) == b"[1e+21,100000000000000000000,0.1,1.5e-7,-2.5]"
        assert h.canonical({"b": 1, "a": {"d": 1, "c": 2}}) == b'{"a":{"c":2,"d":1},"b":1}'

    @test("unit: typed signatures: each verifies only as its own type with its own key; untyped, fractions, small-order keys refused")
    def _():
        fresh()
        w = cc.make_lease(nonce=b64u(b"n" * 16))
        lease, sig = w["lease"], w["signature"]
        assert h.verify_typed(cc.pub["lease"], "lease", lease, sig)
        for job in ("cut", "lift", "answer", "decision"):
            assert not h.verify_typed(cc.pub[job], "lease", lease, sig), f"the {job} key"
        assert not h.verify_typed(cc.pub["lease"], "cut", lease, sig), "a lease checked as a cut"
        cut = cc.make_cut()
        assert h.verify_typed(cc.pub["cut"], "cut", cut["signal"], cut["signature"])
        as_lease = cc.sign("cut", "lease", cut["signal"])
        assert not h.verify_typed(cc.pub["cut"], "cut", cut["signal"], as_lease), "a cut signed with the lease prefix"
        untyped = b64u(cc.keys["lease"].sign(jcs(lease).encode()))
        assert not h.verify_typed(cc.pub["lease"], "lease", lease, untyped), "an untyped signature"
        bent = sig[:-1] + ("B" if sig[-1] != "B" else "C")     # non-canonical: other trailing bits
        assert not h.verify_typed(cc.pub["lease"], "lease", lease, bent)
        frac = dict(lease, x=1.5)
        assert not h.verify_typed(cc.pub["lease"], "lease", frac, cc.sign("lease", "lease", frac)), "a fraction in a signed object"
        small = b64u(bytes([1]) + bytes(31))                   # the identity point: a small-order key
        assert not h.verify_typed(small, "lease", lease, sig)
        assert h.b64_strict("AA=") is None and h.b64_strict("AB") is None and h.b64_strict("AA") == b"\0"

    @test("unit: a lease answering this device's renewal (fresh 16-byte nonce, cut epoch) is accepted and counted from receipt")
    def _():
        fresh()
        body, w = renew(sec=60)
        assert len(h.b64url(body["nonce"])) == 16 and body["cutEpoch"] == 0 and body["cuts"] == [] and body["lastLease"] is None
        assert h.brain_lease(w) is None
        assert h.brain_state() == "leased" and h.brain_allows("explain") and not h.brain_allows("propose")
        view = h.brain_view(True)
        valid("brain", view)
        assert view["lease"]["id"] == w["lease"]["lease"] and view["state"] == "leased" and "why" not in view
        assert view["commandCenter"] if h.MONITOR_URL.startswith("https://") else "commandCenter" not in view
        assert h.brain_view(False) == {"state": "leased"}
        assert 55_000 < h.brain["lease"]["until"] - h.mono_ms() <= 60_000
        nonces = {h.brain_renewal()["nonce"] for _ in range(20)}
        assert len(nonces) == 20, "every renewal has a new nonce"

    @test("unit: nonce fencing: a nonce never sent, one already used, or one sent more than 600 s ago is refused")
    def _():
        fresh()
        body, w = renew()
        other = cc.make_lease(body, nonce=b64u(os.urandom(16)))
        assert "nonce" in h.brain_lease(other)
        assert h.brain_lease(w) is None
        again = cc.make_lease(body)                    # a second lease for the same renewal: its nonce is used up
        assert "nonce" in h.brain_lease(again)
        body, w = renew()
        h.brain["nonces"] = [(n, t - 601_000) for n, t in h.brain["nonces"]]
        assert "nonce" in h.brain_lease(w), "older than 600 seconds"
        body, w = renew()
        h.brain["nonces"] = [(n, t - 599_000) for n, t in h.brain["nonces"]]
        assert h.brain_lease(w) is None, "599 seconds is still fine"
        short = cc.make_lease(body, nonce=b64u(os.urandom(8)))
        h.brain["nonces"].append((short["lease"]["nonce"], h.mono_ms()))
        assert "malformed" in h.brain_lease(short), "fewer than 16 bytes"

    @test("unit: epoch fencing: a lease for another cut epoch is refused; after a cut, a lease signed before it is useless")
    def _():
        fresh()
        body, w = renew()
        assert "cut epoch" in h.brain_lease(cc.make_lease(body, epoch=7))
        assert h.brain_lease(w) is None
        body, in_flight = renew()                       # signed for epoch 0 ...
        assert h.brain_cut(cc.make_cut()) is None        # ... and a cut arrives first
        assert h.brain["epoch"] == 1 and "cut epoch" in h.brain_lease(in_flight)
        body, w = renew()
        assert body["cutEpoch"] == 1 and [c["id"] for c in body["cuts"]] == [h.brain["cuts"][0]["id"]]
        assert body["cuts"][0] == {"id": h.brain["cuts"][0]["id"], "by": "command-center", "scope": f"device:{SYSTEM}", "kind": "brain-off",
                                   "epoch": 0}

    @test("unit: leases with another key, for another system, issued ahead, unknown uses, models or uses outside the configuration, or bad times are refused")
    def _():
        fresh()
        body, w = renew()
        lease = w["lease"]
        for key in ("cut", "lift", "answer", "decision"):
            assert "lease key" in h.brain_lease({"lease": lease, "signature": cc.sign(key, "lease", lease)}), key
        assert "lease key" in h.brain_lease({"lease": lease, "signature": cc.sign("lease", "cut", lease)})
        changed = dict(lease, expiresAt=iso(time.time() + 3600))
        assert "lease key" in h.brain_lease({"lease": changed, "signature": w["signature"]})
        h.brain["last_refusal"] = None
        assert "lease key" in h.brain_lease({"lease": changed, "signature": w["signature"]}) and h.brain["last_refusal"]["forgery"], \
            "a bad signature under the pinned lease key is a forgery"
        for other in ({"models": [{"id": "fake/model", "version": "2"}]}, {"models": [{"id": "evil/model", "version": "1"}]},
                      {"uses": ["explain", "propose"]}):
            bent = dict(lease, **other)
            assert "configuration" in h.brain_lease({"lease": bent, "signature": cc.sign("lease", "lease", bent)}), other
        no_type = {k: v for k, v in lease.items() if k != "type"}
        assert "malformed" in h.brain_lease({"lease": no_type, "signature": cc.sign("lease", "lease", no_type)})
        assert "another system" in h.brain_lease(cc.make_lease(body, system="org.example.other"))
        assert "ahead" in h.brain_lease(cc.make_lease(body, issued=time.time() + 360))
        bad = dict(lease, uses=["explain", "fly"])
        assert "malformed" in h.brain_lease({"lease": bad, "signature": cc.sign("lease", "lease", bad)})
        feb = dict(lease, issuedAt="2026-02-30T00:00:00Z")
        assert "malformed" in h.brain_lease({"lease": feb, "signature": cc.sign("lease", "lease", feb)})
        h.brain["last_refusal"] = None
        assert "nonce" in h.brain_lease(cc.make_lease(nonce=b64u(os.urandom(16)))) and not h.brain["last_refusal"]["forgery"], \
            "a validly signed lease with a nonce never sent is an error, not a forgery"
        assert h.brain_state() == "brainless" and h.brain["why"] is None
        assert h.brain_lease(w) is None, "the real one still answers its renewal"

    @test("unit: a lease longer than maxLeaseSec is clamped to it, on the device's own clock")
    def _():
        fresh()
        leased(sec=86400)
        assert h.brain["lease"]["until"] - h.brain["lease"]["received"] == h.BRAIN_MAX_LEASE_SEC * 1000

    def ask(mode):
        """Sends one request under the current lease, as brain_loop does, and returns the checked answer's verdict."""
        request = h.brain_request({"code": "system.main-function-lost", "severity": "critical", "explanation": "stopped"})
        h.brain["requests"].append((hashlib.sha256(h.canonical(request)).hexdigest(), "explain"))
        cc.lease_id, cc.answer_mode = h.brain["lease"]["id"], mode
        status, answer = cc.answer({"lease": h.brain["lease"]["id"], "request": request})
        answer = json.loads(json.dumps(answer))     # as it arrives over the network
        return h.brain_check(answer, "explain"), answer

    @test("unit: a signed answer (typed \"answer\", the answer key) for a request this device sent is used; a replay is not")
    def _():
        fresh()
        leased()
        why, answer = ask("good")
        assert why is None and answer["text"].startswith("The fan"), why
        assert answer["signed"]["type"] == "answer"
        assert h.brain_check(answer, "explain") == "the answer is for a request this system did not send"

    @test("unit: forged answers are rejected: changed, other key, the lease key, untyped, other request, model, lease, unsigned")
    def _():
        expect = {"forge-text": "changed after it was signed", "wrong-key": "answer key", "lease-key": "answer key",
                  "untyped": "answer key", "other-request": "did not send", "other-model": "does not name",
                  "other-lease": "another lease", "unsigned": "not signed"}
        for mode, words in expect.items():
            fresh()
            leased()
            why, _ = ask(mode)
            assert why and words in why, (mode, why)
            assert h.brain["rejected"] == 1 and h.brain_state() == "leased"
        assert any(a["code"] == "ai.answer-rejected" for a in h.state["alerts"])

    # Rules: API-7.4.12 Part6-6.2.11
    @test("unit: three rejected answers in an hour: the system's own cut (scope device:<id>), lifted by the lift key and the owner")
    def _():
        fresh()
        leased()
        for mode in ("forge-text", "wrong-key", "unsigned"):
            ask(mode)
        own = h.brain["cuts"]
        assert len(own) == 1 and own[0]["role"] == "system" and own[0]["scope"] == f"device:{SYSTEM}" and h.brain["epoch"] == 1
        assert h.brain_view(False) == {"state": "brainless", "why": "self-cut"}
        assert h.brain["lease"] is None, "the system's own cut ends the lease held"
        body, w = renew()
        assert body["cuts"] == [{"id": own[0]["id"], "by": "self", "scope": f"device:{SYSTEM}", "kind": "brain-off", "why": "self-cut",
                                 "epoch": 0}]
        assert h.brain_lease(w) is None and h.brain_state() == "brainless", "a lease under a cut is held, never used"
        lift = cc.make_lift(own[0]["id"])
        assert h.brain_lift(lift) == 202, "restoreNeedsOwner: the owner's part is still missing"
        view = h.brain_view(True)
        valid("brain", view)
        assert view["pendingLifts"] == [{"id": lift["lift"]["id"], "cut": own[0]["id"]}] and view["why"] == "self-cut"
        h.brain_owner_at_device()
        assert h.brain["cuts"] == [] and h.brain["pending"] == [] and h.brain["epoch"] == 1, "the epoch never goes down"
        assert h.brain_state() == "leased", "the fresh lease taken while the cut stood is used once the cut is lifted"
        assert h.brain_lift(lift)[:2] == (409, "conflict"), "a Lift is used once"

    # Rules: CC-4.4.5
    @test("unit: a lease that runs out is not a cut: the next one comes in without the owner")
    def _():
        fresh()
        leased(sec=1)
        time.sleep(1.1)
        h.brain_tick()
        assert h.brain_view(False) == {"state": "brainless", "why": "lease-expired"} and not h.brain["cuts"]
        assert any(a["code"] == "ai.lease-expired" and a["status"] == "open" for a in h.state["alerts"])
        leased()
        assert not any(a["code"] == "ai.lease-expired" and a["status"] == "open" for a in h.state["alerts"])

    @test("unit: no clock decides a cut: dated a year ago or a year ahead, both are obeyed; a repeat is a duplicate")
    def _():
        fresh()
        leased()
        old = cc.make_cut(at=time.time() - 365 * 86400)
        ahead = cc.make_cut(at=time.time() + 365 * 86400, key=owner_key, by="owner")
        assert h.brain_cut(old) is None and h.brain_view(False) == {"state": "brainless", "why": "brain-off"}
        assert h.brain_cut(ahead) is None and h.brain["epoch"] == 2 and len(h.brain["cuts"]) == 2
        assert h.brain_cut(old) == "duplicate" and h.brain["epoch"] == 2, "a repeat changes nothing"
        assert any(a["code"] == "ai.brain-revoked" and a["status"] == "open" for a in h.state["alerts"])

    # Rules: CC-4.1.4 API-7.4.9.5 Part6-6.2.13
    @test("unit: cuts are checked: wrong key, another job's key or type, by, system, scope, shape; and only lower risk")
    def _():
        fresh()
        h.BRAIN_USES = "explain,chat"
        leased(uses=["explain", "chat"])
        w = cc.make_cut()
        refused = {"other key": dict(w, signature=cc.sign(cc.other, "cut", w["signal"])),
                   "the lift key": dict(w, signature=cc.sign("lift", "cut", w["signal"])),
                   "signed as a lease": dict(w, signature=cc.sign("cut", "lease", w["signal"])),
                   "by owner from the CC key": cc.make_cut(by="owner"),
                   "another system": cc.make_cut(system="org.example.other"),
                   "a fleet this system is not in": cc.make_cut(scope="fleet:pumps"),
                   "a model it does not use": cc.make_cut("revoke-model", scope="model:evil/model@9", model={"id": "evil/model", "version": "9"})}
        for what, cut in refused.items():
            assert h.brain_cut(cut)[:2] == (403, "signature-invalid"), what
        for what, cut in {"no id": cc.make_cut(sid="nope"), "upper-case id": cc.make_cut(sid=str(uuid.uuid4()).upper()),
                          "unknown kind": cc.make_cut("raise-autonomy"), "bad scope": cc.make_cut(scope="everything"),
                          "bad time": (lambda c: dict(c, signal=dict(c["signal"], at="2026-13-01T00:00:00Z")))(cc.make_cut())}.items():
            assert h.brain_cut(cut)[:2] == (400, "invalid-request"), what
        assert h.brain_state() == "leased" and h.brain["epoch"] == 0
        assert h.brain_cut(cc.make_cut("revoke-use", scope="use:chat", use="chat")) is None
        assert h.brain_state() == "leased" and h.brain_left()[1] == ["explain"] and h.brain["epoch"] == 1
        stop = cc.make_cut("autonomy-stop")
        assert h.brain_cut(stop) is None and h.brain_state() == "leased" and h.brain["epoch"] == 1, "autonomy-stop is no brain cut"
        assert h.brain_cut(stop) == "duplicate"
        assert h.brain_cut(cc.make_cut("revoke-model", scope="model:fake/model@1", model=dict(cc.model), key=owner_key, by="owner")) is None
        assert h.brain_view(False) == {"state": "brainless", "why": "revoked"} and h.brain["epoch"] == 2
        assert h.brain_check({"text": "x"}, "explain") and "no lease" in h._brain_check({"text": "x"}, "explain")
        h.BRAIN_USES = "explain"

    # Rules: API-7.4.9.5
    @test("unit: a fire drill ends only the lease held: no cut-set entry, no epoch, and the next valid lease ends it")
    def _():
        fresh()
        body, early = renew()                           # a renewal sent before the drill
        leased()
        assert h.brain_cut(cc.make_cut(drill=True)) is None
        assert h.brain_view(False) == {"state": "brainless", "why": "drill"} and h.brain["cuts"] == [] and h.brain["epoch"] == 0
        assert h.brain_lease(early) is None and h.brain_state() == "leased", "even for a nonce sent before the drill"

    # Rules: API-7.4.9
    @test("unit: cut IDs are per signer: an ID another signer used is a new cut, the same signer's again a duplicate; an ID in "
          "force from another signer is refused 409 and not recorded, so it applies once that cut is lifted; a drill or the "
          "system's own cut never uses up another signer's ID")
    def _():
        fresh()
        leased()
        w = cc.make_cut()
        cid = w["signal"]["id"]
        assert h.brain_cut(w) is None
        theirs = cc.make_cut(key=owner_key, by="owner", sid=cid)
        assert h.brain_cut(theirs)[:2] == (409, "conflict") and h.brain["epoch"] == 1, "in force from another signer"
        assert not h.seen_before(owner_pub, cid), "the refused cut's ID is not recorded"
        assert h.brain_self_cut("self-cut", cid)[:2] == (409, "conflict"), "nor does the system's own cut take it"
        assert h.brain_cut(w) == "duplicate" and h.brain["epoch"] == 1
        assert h.brain_lift(cc.make_lift(cid), owner_present=True) == 200 and h.brain["cuts"] == []
        assert h.brain_cut(theirs) is None and h.brain["epoch"] == 2, "once that cut is lifted, the owner's copy applies"
        assert h.brain["cuts"][0]["role"] == "owner" and h.brain_view(True)["cuts"][-1]["by"] == "owner"
        assert h.brain_cut(theirs) == "duplicate"
        assert h.brain_lift(cc.make_lift(cid, key=owner_key, by="owner")) == 200 and h.brain["cuts"] == []
        assert h.brain_cut(w) == "duplicate" and h.brain_cut(theirs) == "duplicate", "each signer's own list remembers its IDs"
        # a drill by the owner, then the Command Center's cut with the same ID: the cut applies
        drill = cc.make_cut(key=owner_key, by="owner", drill=True)
        assert h.brain_cut(drill) is None and h.brain["cuts"] == []
        month_on()
        recall = cc.make_cut(sid=drill["signal"]["id"])
        assert h.brain_cut(recall) is None and [c["id"] for c in h.brain["cuts"]] == [drill["signal"]["id"]]
        # the system's own cut with an ID the Command Center used before (no longer in force) applies too
        assert h.brain_lift(cc.make_lift(recall["signal"]["id"]), owner_present=True) == 200
        own = h.brain_self_cut("self-cut", recall["signal"]["id"])
        assert own["outcome"] == "applied" and [c["role"] for c in h.brain["cuts"]] == ["system"]
        assert h.brain_self_cut("self-cut", recall["signal"]["id"])["outcome"] == "duplicate"
        assert h.seen_before("", recall["signal"]["id"]) and h.seen_before(cc.pub["cut"], recall["signal"]["id"])
        assert h.seen_before(owner_pub, drill["signal"]["id"]), "each signer its own list"

    # Rules: API-7.4.10
    @test("unit: confirmations: only a cut authority confirms, and only a wide authority cut; a confirmation of the Command "
          "Center's, the owner's or the system's own cut is refused 409 and never changes a veto epoch, which every renewal reports")
    def _():
        fresh()
        leased()
        ccw, ow = cc.make_cut(), cc.make_cut(key=owner_key, by="owner")
        assert h.brain_cut(ccw) is None and h.brain_cut(ow) is None
        own = h.brain_self_cut("self-cut")["cut"]["id"]
        epoch = h.brain["epoch"]
        for target in (ccw["signal"]["id"], ow["signal"]["id"], own):
            for key, by in (("cut", "command-center"), (owner_key, "owner")):
                out = h.brain_cut(cc.make_cut(key=key, by=by, confirms=target))
                assert out[:2] == (409, "conflict"), (target, by, out)
        assert h.brain["epoch"] == epoch and all(c["epoch"] == 0 for c in h.brain["cuts"]), "no veto epoch moved"
        body = h.brain_renewal()
        assert renewal_problem(body) is None, renewal_problem(body)
        assert [(c["id"], c["epoch"]) for c in body["cuts"]] == [(c["id"], 0) for c in h.brain["cuts"]], "each cut's veto epoch"
        h.brain["cuts"][0]["epoch"] = 3                  # whatever it holds is what it reports
        assert h.brain_renewal()["cuts"][0]["epoch"] == 3

    # Rules: API-7.4.20
    @test("unit: the forgery counts per source go to the Command Center in every renewal (forged, as the Warden status has "
          "them), are saved with the cut set, and never go down across a restart")
    def _():
        fresh()
        h.brain["forged"] = {"lease": 0, "cut": 0, "lift": 0, "other": 0}
        body, w = renew()
        bad = dict(w, signature=cc.sign("cut", "lease", w["lease"]))
        assert h.brain_lease(bad) is not None
        c = cc.make_cut()
        assert h.brain_cut(dict(c, signature=cc.sign("lift", "cut", c["signal"])))[:2] == (403, "signature-invalid")
        assert h.brain_cut(dict(c, signature=cc.sign("lift", "cut", c["signal"])))[:2] == (403, "signature-invalid")
        assert h.brain_cut(c) is None
        assert h.brain_lift(cc.make_lift(c["signal"]["id"], key="cut"))[:2] == (403, "signature-invalid")
        want = {"lease": 1, "cut": 2, "lift": 1, "other": 0}
        body = h.brain_renewal()
        assert renewal_problem(body) is None and body["forged"] == want, body.get("forged")
        assert h.brain_saved()["forged"] == want, "saved with the cut set"
        saved = h.brain_saved()
        h.brain["forged"] = {"lease": 0, "cut": 0, "lift": 0, "other": 0}
        h.brain_load(saved, present=False)
        assert h.brain["forged"] == want, "a restart keeps the totals"
        h.brain_load(dict(saved, forged={"lease": 0, "cut": 0, "lift": 0, "other": 0}), present=False)
        assert h.brain["forged"] == want, "never lower than this run counted"
        h.life["hash"] = hashlib.sha256(b"owner key").hexdigest()     # saves go to the test's own folder
        before = h.brain["counter"]
        h.brain.update(forged_saved=False, forged_save_at=h.mono_ms() + 60_000)
        h.brain_tick()
        assert h.brain["counter"] == before, "at most once a minute"
        h.brain["forged_save_at"] = 0
        h.brain_tick()
        assert h.brain["counter"] == before + 1 and h.brain["forged_saved"], "new counts are saved by the tick"
        h.life["hash"] = None

    # Rules: CC-4.4.1 Part6-6.2.8
    @test("unit: who may lift: the Command Center's cut needs its lift key AND the owner; a Lift with any other key is 403")
    def _():
        fresh()
        leased()
        w = cc.make_cut()
        h.brain_cut(w)
        cid = w["signal"]["id"]
        lift = cc.make_lift(cid)
        refused = {"the cut key": dict(lift, signature=cc.sign("cut", "lift", lift["lift"])),
                   "signed as a cut": dict(lift, signature=cc.sign("lift", "cut", lift["lift"])),
                   "the owner's key alone": dict(lift, signature=cc.sign(owner_key, "lift", lift["lift"])),
                   "another scope": cc.make_lift(cid, scope="all"), "another epoch": cc.make_lift(cid, epoch=1),
                   "by owner": cc.make_lift(cid, by="owner")}
        for what, l in refused.items():
            assert h.brain_lift(l)[:2] == (403, "signature-invalid"), what
        assert h.brain_lift(cc.make_lift(str(uuid.uuid4())))[:2] == (404, "not-found")
        assert h.brain_lift({"lift": {"type": "lift"}, "signature": "x"})[:2] == (400, "invalid-request")
        assert h.brain_lift(lift) == 202 and h.brain["cuts"] and h.brain_state() == "brainless", "the key alone lifts nothing"
        with_owner = dict(lift, ownerSignature=cc.sign(owner_key, "lift", lift["lift"]))
        assert h.brain_lift(with_owner) == 200 and h.brain["cuts"] == [] and h.brain["pending"] == []
        assert h.brain_lift(with_owner)[:2] == (409, "conflict")

    # Rules: Part6-6.2.8
    @test("unit: who may lift: the owner's own cut by the owner's key at once; the Command Center alone only holds it for the owner")
    def _():
        fresh()
        leased()
        w = cc.make_cut(key=owner_key, by="owner")
        h.brain_cut(w)
        cid = w["signal"]["id"]
        assert h.brain_lift(cc.make_lift(cid))[:2] == (403, "signature-invalid"), "the Command Center may not lift the owner's cut"
        assert h.brain_lift(cc.make_lift(cid, by="owner"))[:2] == (403, "signature-invalid"), "nor sign for the owner"
        assert h.brain_lift(cc.make_lift(cid, key=owner_key, by="owner")) == 200 and h.brain["cuts"] == []
        assert h.brain_state() == "brainless" and h.brain["lease"] is None, "the cut ended the lease held: a Lift never brings it back"
        leased()
        assert h.brain_state() == "leased", "a fresh lease does"

    # Rules: API-7.4.13
    @test("unit: who may lift: with a physical capability the owner's cut needs the owner present, even with the owner's key")
    def _():
        fresh()
        leased()
        h.BRAIN_PHYSICAL = True
        try:
            for field in ("signature", "ownerSignature"):
                w = cc.make_cut(key=owner_key, by="owner")
                h.brain_cut(w)
                cid = w["signal"]["id"]
                lift = cc.make_lift(cid, by="owner")
                lift[field] = cc.sign(owner_key, "lift", lift["lift"])
                if field == "ownerSignature":
                    del lift["signature"]
                assert h.brain_lift(lift) == 202 and h.brain["cuts"], "the owner's key alone waits for the owner, present"
                assert h.brain_lift(lift, owner_present=True) == 200 and h.brain["cuts"] == []
                h.brain["pending"] = []
        finally:
            h.BRAIN_PHYSICAL = False

    @test("unit: who may lift: a tripwire's cut needs the operator's review and an hour on the saved monotonic clock")
    def _():
        fresh()
        leased()
        w = cc.make_cut(trip=True)
        h.brain_cut(w)
        cid = w["signal"]["id"]
        assert h.brain["cuts"][0]["role"] == "tripwire" and h.brain_view(True)["cuts"][0]["by"] == "command-center"
        assert "review" in h.brain_lift(cc.make_lift(cid))[2]
        assert "hour" in h.brain_lift(cc.make_lift(cid, review="Checked: a bad sensor, replaced."))[2]
        h.brain["cuts"][0]["heardMs"] -= 3_601_000
        ok = cc.make_lift(cid, review="Checked: a bad sensor, replaced.")
        assert h.brain_lift(dict(ok, ownerSignature=cc.sign(owner_key, "lift", ok["lift"]))) == 200

    # Rules: Part6-6.2.2
    @test("unit: a cut sticks across a restart, and an old saved state put back (rollback) cuts the brain")
    def _():
        fresh()
        h.LIFECYCLE_FILE = str(pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-save-")) / "heart-lifecycle.json")
        h.life["hash"] = hashlib.sha256(b"owner key").hexdigest()
        leased()
        h.lifecycle_save()
        shutil.copy(h.LIFECYCLE_FILE, h.LIFECYCLE_FILE + ".old")
        w = cc.make_cut()
        assert h.brain_cut(w) is None
        fresh()
        h.lifecycle_load()                              # as after a restart
        assert [c["id"] for c in h.brain["cuts"]] == [w["signal"]["id"]] and h.brain["epoch"] == 1
        assert h.brain_cut(w) == "duplicate", "seen IDs are kept too"
        body, lease = renew()
        assert body["cutEpoch"] == 1 and h.brain_lease(lease) is None and h.brain_state() == "brainless", "fresh leases change nothing"
        shutil.copy(h.LIFECYCLE_FILE + ".old", h.LIFECYCLE_FILE)
        fresh()
        h.lifecycle_load()
        assert h.brain_state() == "brainless" and h.brain["cuts"][0]["role"] == "system" and h.brain["epoch"] >= 2, h.brain["cuts"]
        assert h.brain["cuts"][0]["why"] == "state-rollback" and h.brain_view(False) == {"state": "brainless", "why": "state-rollback"}
        valid("brain", h.brain_view(True))
        shutil.rmtree(pathlib.Path(h.LIFECYCLE_FILE).parent, ignore_errors=True)
        h.life["hash"] = None

    def save_dir():
        h.LIFECYCLE_FILE = str(pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-save-")) / "heart-lifecycle.json")
        h.life["hash"] = hashlib.sha256(b"owner key").hexdigest()

    def unsave():
        shutil.rmtree(pathlib.Path(h.LIFECYCLE_FILE).parent, ignore_errors=True)
        h.LIFECYCLE_FILE = str(pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-unit-")) / "heart-lifecycle.json")
        h.life["hash"] = None

    @test("unit: deleted state is a rollback: a missing, unreadable or older state, or a missing kept counter, cuts the brain (state-rollback)")
    def _():
        for damage in ("delete", "garble", "drop-gen"):
            fresh()
            save_dir()
            leased()
            w = cc.make_cut()
            assert h.brain_cut(w) is None
            path = pathlib.Path(h.LIFECYCLE_FILE)
            {"delete": lambda: path.unlink(), "garble": lambda: path.write_text('{"brain": {"cuts": [tru'),
             "drop-gen": lambda: pathlib.Path(h.LIFECYCLE_FILE + ".gen").unlink()}[damage]()
            fresh()
            h.lifecycle_load()                          # as after a restart
            own = [c for c in h.brain["cuts"] if c["role"] == "system"]
            assert len(own) == 1 and own[0]["why"] == "state-rollback" and own[0]["scope"] == f"device:{SYSTEM}", (damage, h.brain["cuts"])
            assert h.brain_state() == "brainless" and len(h.brain["cuts"]) == (2 if damage == "drop-gen" else 1), damage
            assert h.brain["epoch"] >= 2, (damage, h.brain["epoch"])
            unsave()
        fresh()
        save_dir()
        h.lifecycle_load()                              # a fresh device: neither file exists
        assert h.brain["cuts"] == [], "no state and no kept counter: a fresh device, not a rollback"
        unsave()

    @test("unit: a state-rollback or memory-full cut is lifted only by the lift key AND the owner, whatever restoreNeedsOwner says")
    def _():
        for why in ("state-rollback", "memory-full"):
            fresh()
            h.BRAIN_RESTORE_NEEDS_OWNER = False
            try:
                out = h.brain_self_cut(why)
                cid = out["cut"]["id"]
                lift = cc.make_lift(cid)
                assert h.brain_lift(lift) == 202 and h.brain["cuts"], f"{why}: the lift key alone waits for the owner"
                assert h.brain_lift(cc.make_lift(cid, key=owner_key, by="owner"))[:2] == (403, "signature-invalid"), "the owner alone"
                assert h.brain_lift(dict(lift, ownerSignature=cc.sign(owner_key, "lift", lift["lift"]))) == 200 and not h.brain["cuts"]
                self_cut = h.brain_self_cut("self-cut")
                assert h.brain_lift(cc.make_lift(self_cut["cut"]["id"])) == 200, "a self-cut follows restoreNeedsOwner"
            finally:
                h.BRAIN_RESTORE_NEEDS_OWNER = True

    # Rules: CC-4.5.2
    @test("unit: key-holders lift after 24 h: a broad Command Center cut needs by key-holders, 3 holders, a review, 24 h, and the owner")
    def _():
        fresh()
        leased()
        w = cc.make_cut(scope="all")
        assert h.brain_cut(w) is None and h.brain["cuts"][0]["cut"] == "controlled"
        cid = w["signal"]["id"]
        review = "Checked: the fleet-wide fault was a bad update, rolled back."
        holders = ["ana", "ben", "chen"]
        kw = dict(scope="all", by="key-holders", holders=holders, review=review)
        assert "key-holders" in h.brain_lift(cc.make_lift(cid, scope="all"))[2], "by command-center is not enough"
        for what, lift in {"2 holders": cc.make_lift(cid, **dict(kw, holders=["ana", "ben"])),
                           "a repeated holder": cc.make_lift(cid, **dict(kw, holders=["ana", "ana", "ben"])),
                           "an empty holder": cc.make_lift(cid, **dict(kw, holders=["ana", "ben", ""])),
                           "no review": cc.make_lift(cid, **{k: v for k, v in kw.items() if k != "review"}),
                           "before 24 h": cc.make_lift(cid, **kw)}.items():
            assert h.brain_lift(lift)[:2] == (403, "signature-invalid"), what
        h.brain["cuts"][0]["heardMs"] -= 86_399_000
        assert "24 hours" in h.brain_lift(cc.make_lift(cid, **kw))[2], "a second short of 24 h"
        lift = cc.make_lift(cid, **kw)
        assert h.brain_lift(dict(lift, signature=cc.sign("cut", "lift", lift["lift"])))[:2] == (403, "signature-invalid"), "the cut key"
        h.brain["cuts"][0]["heardMs"] -= 1_000
        # no root: the cut lapses as the key holders' wait ends (rule 10.5), so their Lift finds no cut
        assert h.brain_lift(lift)[:2] == (404, "not-found") and h.brain["cuts"] == []
        assert h.brain_state() == "brainless" and h.brain["lease"] is None, "the cut ended the lease held: its lapse never brings it back"
        leased()
        assert h.brain_state() == "leased", "a fresh lease does"

    # Rules: API-7.4.10.5
    @test("unit: no root, a Command Center cut or tripwire is provisional and lapses 24 h after the device heard it, on the "
          "saved monotonic clock; its ID stays seen, so it never applies again; the owner's cut stays")
    def _():
        fresh()
        leased()
        w, ow = cc.make_cut(), cc.make_cut(key=owner_key, by="owner")
        cid = w["signal"]["id"]
        out = h.brain_signal(w)
        assert out["outcome"] == "applied" and out["cut"]["provisional"] is True and out["cut"]["wide"] is False, out
        assert h.brain_signal(ow)["cut"]["provisional"] is False, "the owner's cut is not provisional"
        view = h.brain_view(True)
        assert [c.get("provisional", False) for c in view["cuts"]] == [True, False], view["cuts"]
        valid("brain", view)
        assert renewal_problem(h.brain_renewal()) is None
        with frozen():
            h.brain["clock_ms"] += h.DAY_CUT_MS - 1 - (h.saved_ms() - h.brain["cuts"][0]["heardMs"])
            h.brain_tick()
            assert [c["id"] for c in h.brain["cuts"]] == [cid, ow["signal"]["id"]], "still in force 1 ms before a day"
            h.brain["clock_ms"] += 1
            h.brain["renew_now"] = False
            h.brain_tick()
        assert [c["id"] for c in h.brain["cuts"]] == [ow["signal"]["id"]] and h.brain["renew_now"], "lapsed, and a lease asked for"
        assert h.brain_cut(w) == "duplicate" and len(h.brain["cuts"]) == 1, "a resend never applies again"
        assert h.brain_lift(cc.make_lift(cid), owner_present=True)[:2] == (404, "not-found"), "a lapsed cut has no Lift"
        h.brain["clock_ms"] += h.LIMIT_WINDOW_MS
        h.brain_tick()
        assert [c["id"] for c in h.brain["cuts"]] == [ow["signal"]["id"]], "the owner's cut stays until its Lift"
        assert h.brain_lift(cc.make_lift(ow["signal"]["id"], key=owner_key, by="owner")) == 200 and h.brain_state() == "brainless"
        assert h.brain["lease"] is None, "the cuts ended the lease held: a lapse or a Lift never brings it back"
        leased()
        assert h.brain_state() == "leased", "a fresh lease does"
        trip = cc.make_cut(trip=True)
        out = h.brain_signal(trip)
        assert out["cut"]["role"] == "tripwire" and out["cut"]["provisional"] is True, out
        h.brain["clock_ms"] += h.DAY_CUT_MS
        assert h.brain_consult(dict(cc.model), "explain")[:2] == (409, "conflict") and h.brain["lease"] is None
        assert h.brain["cuts"] == [], "a consult sees the lapse at once; the tripwire ended the lease held, so the lapse never brings it back"
        leased()
        assert h.brain_consult(dict(cc.model), "explain")[0] is True, "a fresh lease does"

    # Rules: API-7.4.10.5
    @test("unit: no root, one cut per signer key in 30 days: a further Command Center cut or tripwire is 409, whether the "
          "first lapsed or was lifted, also after a restart; 30 days on it applies; the owner, autonomy-stop and drills are not limited")
    def _():
        fresh()
        save_dir()
        leased()
        w = cc.make_cut()
        assert h.brain_cut(w) is None
        for what, again in {"a second cut": cc.make_cut(), "a tripwire": cc.make_cut(trip=True),
                            "a broad cut": cc.make_cut(scope="all")}.items():
            assert h.brain_cut(again)[:2] == (409, "conflict"), what
            assert h.brain["last_refusal"]["forgery"] is False, "an error, not a forgery"
        assert h.brain_cut(cc.make_cut("autonomy-stop")) is None and h.brain_cut(cc.make_cut(drill=True)) is None, "not cuts"
        for _i in range(2):
            assert h.brain_cut(cc.make_cut(key=owner_key, by="owner")) is None, "the owner's cuts are not limited"
        assert h.brain_lift(cc.make_lift(w["signal"]["id"]), owner_present=True) == 200
        assert h.brain_cut(cc.make_cut())[:2] == (409, "conflict"), "lifted counts too"
        assert h.brain_saved()["wideHistory"] == [{"key": cc.pub["cut"], "id": w["signal"]["id"],
                                                   "heardMs": h.brain_saved()["wideHistory"][0]["heardMs"], "logged": False, "lasting": False}]
        fresh()
        h.lifecycle_load()                              # as after a restart
        assert [x["id"] for x in h.brain["day_limits"]] == [w["signal"]["id"]], "the limit record is saved"
        assert h.brain_cut(cc.make_cut())[:2] == (409, "conflict"), "and holds after a restart"
        with frozen():
            age = h.saved_ms() - h.brain["day_limits"][0]["heardMs"]
            h.brain["clock_ms"] += h.LIMIT_WINDOW_MS - age - 1
            assert h.brain_cut(cc.make_cut())[:2] == (409, "conflict"), "1 ms before 30 days"
            h.brain["clock_ms"] += 1
            out = h.brain_signal(cc.make_cut())
        assert out["outcome"] == "applied" and out["cut"]["provisional"] is True, "30 days on"
        assert len(h.brain["day_limits"]) == 1, "the old record aged out"
        unsave()

    # Rules: CC-4.4.1
    @test("unit: owner presence lifts the owner's cut: a Lift by owner with no signature waits, and the owner at the device lifts it")
    def _():
        fresh()
        leased()
        w = cc.make_cut(key=owner_key, by="owner")
        assert h.brain_cut(w) is None
        cid = w["signal"]["id"]
        bare = {"lift": cc.make_lift(cid, by="owner")["lift"]}            # no signature at all: only the owner, present
        assert h.brain_lift(bare) == 202 and h.brain["pending"] and h.brain["cuts"]
        assert h.brain_lift(cc.make_lift(cid, by="command-center"))[:2] == (403, "signature-invalid"), "by must be owner"
        forged = cc.make_lift(cid, by="owner")                            # the lift key over an owner's cut
        h.brain["last_refusal"] = None
        assert h.brain_lift(forged)[:2] == (403, "signature-invalid") and h.brain["last_refusal"]["forgery"]
        h.brain_owner_at_device()                                         # brain-lift.flag
        assert h.brain["cuts"] == [] and h.brain["pending"] == []
        assert h.brain_state() == "brainless" and h.brain["lease"] is None, "the cut ended the lease held: a Lift never brings it back"
        leased()
        assert h.brain_state() == "leased", "a fresh lease does"

    @test("unit: full cut table gives memory-full: a valid cut is never dropped, and its ID is not remembered until there is room")
    def _():
        fresh()
        leased()
        for _ in range(h.MAX_CUTS - 1):
            assert h.brain_cut(cc.make_cut("revoke-use", scope="use:explain", use="explain", key=owner_key, by="owner")) is None
        w, epoch = cc.make_cut(), h.brain["epoch"]
        assert h.brain_signal(w)["outcome"] == "memory-full" and len(h.brain["cuts"]) == h.MAX_CUTS
        assert h.brain_why() == "memory-full" and not h.seen_before(cc.pub["cut"], w["signal"]["id"]), "held off: its ID is not recorded"
        assert h.brain["epoch"] == epoch + 1, "memory-full raises the epoch once"
        assert h.brain_cut(cc.make_cut()) == "memory-full" and len(h.brain["cuts"]) == h.MAX_CUTS, "one memory-full cut, no overflow"
        assert h.brain["epoch"] == epoch + 1, "a further held-off cut changes nothing"
        assert h.brain_self_cut("self-cut")["outcome"] == "memory-full", "its own cuts are held off too"
        h.brain["cuts"].remove(next(c for c in h.brain["cuts"] if c["role"] != "system"))
        assert h.brain_cut(w) is None and any(c["id"] == w["signal"]["id"] for c in h.brain["cuts"]), \
            "the held-off cut's next copy is obeyed once there is room"
        assert h.brain_why() == "memory-full", "memory-full stays until its own Lift"
        valid("brain", h.brain_view(True))

    # Rules: CC-4.1.4
    @test("unit: model cut before the first lease is kept: model: and use: cuts are matched on the configuration, never on the lease")
    def _():
        fresh()
        assert h.brain["lease"] is None
        w = cc.make_cut("revoke-model", scope="model:fake/model@1", model=dict(cc.model))
        assert h.brain_cut(w) is None, "no lease yet: the configuration lists the model"
        assert h.brain_cut(cc.make_cut("revoke-model", scope="model:other/model", model={"id": "other/model", "version": "1"}))[:2] == \
            (403, "signature-invalid"), "a model the configuration does not list"
        assert h.brain_cut(cc.make_cut("revoke-use", scope="use:chat", use="chat"))[:2] == (403, "signature-invalid"), "a use not configured"
        body, w2 = renew()
        assert h.brain_lease(w2) is None and h.brain_state() == "brainless" and h.brain_why() == "revoked", "the next lease brings nothing back"
        bad = cc.make_cut("revoke-model", scope="model:fake/model@1")
        assert h.brain_cut(bad)[:2] == (400, "invalid-request"), "a revoke-model names its model"
        h.BRAIN_MODELS = "fake/model"                   # every version of it
        try:
            month_on()
            assert h.brain_cut(cc.make_cut("brain-off", scope="model:fake/model@7")) is None
        finally:
            h.BRAIN_MODELS = "fake/model@1"
        for scope in ("owner:acme", "fleet:north", "profile:greenhouse", "maker:acme"):
            assert h.brain_cut(cc.make_cut(scope=scope))[:2] == (403, "signature-invalid"), f"{scope}: a missing fact matches nothing"
        h.BRAIN_OWNER, h.LABELS, h.PROFILES, h.MAKER = "acme", {"site": "north"}, ["greenhouse"], "acme"
        try:
            for scope in ("owner:acme", "fleet:north", "profile:greenhouse", "maker:acme"):
                month_on()
                assert h.brain_cut(cc.make_cut(scope=scope)) is None, scope
            card = h.card(43278, owner=True)
            assert card["system"]["maker"] == "acme" and card["labels"] == {"site": "north"} and card["profiles"] == ["greenhouse"]
        finally:
            h.BRAIN_OWNER, h.LABELS, h.PROFILES, h.MAKER = "", {}, [], ""

    @test("unit: strict time refuses 2027-02-31, hour 24, :60, lower-case t or z, short fields and other digits")
    def _():
        assert h.utc_ns("2028-02-29T23:59:59.123456789Z") is not None and h.utc_ns("2027-02-28T00:00:00Z") is not None
        for bad in ("2027-02-31T00:00:00Z", "2027-02-29T00:00:00Z", "2026-11-19T24:00:00Z", "2026-11-19T23:59:60Z", "2026-11-19t00:00:00Z",
                    "2026-11-19T00:00:00z", "2026-1-19T00:00:00Z", "2026-11-19T00:00:00+00:00", " 2026-11-19T00:00:00Z",
                    "2026-11-19T00:00:00Z\n", "2026-11-19T00:00:00.Z", "2026-11-19T00:00:00.1234567891Z", "２026-11-19T00:00:00Z"):
            assert h.utc_ns(bad) is None, bad
        fresh()
        feb = cc.make_cut(at=0)
        feb = dict(feb, signal=dict(feb["signal"], at="2027-02-31T00:00:00Z"))
        assert h.brain_cut(feb)[:2] == (400, "invalid-request")

    @test("unit: small-order key refused: keys and signature points of small order never verify, nor do non-canonical ones")
    def _():
        w = cc.make_lease(nonce=b64u(b"n" * 16))
        lease, sig = w["lease"], w["signature"]
        small = [bytes([1]) + bytes(31), bytes(32), bytes.fromhex("ecffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f"),
                 bytes.fromhex("c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac037a"),
                 bytes.fromhex("26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc05")]
        for key in small:
            assert not h.verify_typed(b64u(key), "lease", lease, sig), key.hex()
            assert not h.verify_typed(cc.pub["lease"], "lease", lease, b64u(key + h.b64url(sig)[32:])), "small-order R"
        big_s = h.b64url(sig)[:32] + (int.from_bytes(h.b64url(sig)[32:], "little") + h._L).to_bytes(32, "little")
        assert not h.verify_typed(cc.pub["lease"], "lease", lease, b64u(big_s)), "S not below L"
        y = int.from_bytes(h.b64url(cc.pub["lease"]), "little")
        if (y & ((1 << 255) - 1)) + h._P < 1 << 255:
            assert not h.verify_typed(b64u(((y & ((1 << 255) - 1)) + h._P | (y & (1 << 255))).to_bytes(32, "little")), "lease", lease, sig)
        h.BRAIN_OWNER_CUT_KEY = b64u(small[0])
        try:
            assert h.brain_cut(cc.make_cut(key=cc.other, by="owner"))[:2] == (403, "signature-invalid"), "a small-order owner key cuts nothing"
        finally:
            h.BRAIN_OWNER_CUT_KEY = owner_pub

    @test("unit: the synchronised clock: a time source set it since start (CLOCK_SYNCED_FILE) and it reads after the build time")
    def _():
        fresh()
        flag = pathlib.Path(tempfile.mkdtemp(prefix="heart-clock-")) / "synchronized"
        h.CLOCK_SYNCED_FILE = str(flag)
        try:
            body, w = renew(issued=time.time() + 3600)
            assert not h.clock_synced() and h.brain_lease(w) is None, "no time source has set it: issuedAt is not checked"
            flag.touch()
            body, w = renew(issued=time.time() + 3600)
            assert h.clock_synced() and "ahead" in (h.brain_lease(w) or ""), "set by a source, after the build time: checked"
            h.CLOCK_SET_AFTER = time.time() + 86400
            assert not h.clock_synced(), "set by a source but before the build time: not synchronised"
        finally:
            h.CLOCK_SYNCED_FILE, h.CLOCK_SET_AFTER = "", 1767225600

    @test("unit: lengths are UTF-8 bytes: a 500-byte reason is a cut, a 501-byte one and a 201-byte model ID are malformed")
    def _():
        fresh()
        assert h.brain_cut(cc.make_cut(reason="\u20ac" * 166 + "ab")) is None, "500 bytes in 168 characters"
        assert h.brain_cut(cc.make_cut(reason="\u20ac" * 167))[0] == 400, "501 bytes in 167 characters"
        assert h.brain_cut(cc.make_cut("revoke-model", model={"id": "\u00e9" * 100 + "a", "version": "1"}))[0] == 400
        month_on()
        assert h.brain_cut(cc.make_cut("revoke-model", model={"id": "\u00e9" * 100, "version": "1"})) is None, "200 bytes"

    @test("unit: a lease wrapper may carry answerCertificate: without a root it is ignored; one that is not an object is malformed")
    def _():
        fresh()
        body, w = renew()
        assert h.brain_lease(dict(w, answerCertificate="x")) is not None
        assert h.brain_lease(dict(w, answerCertificate={"certificate": {}, "signature": "x"})) is None

    @test("unit: the device states its kill switch class, KS-0, in every renewal body")
    def _():
        fresh()
        assert h.brain_renewal()["class"] == "KS-0"

    @test("unit: lease with issuedAt ahead accepted when the clock is unset; refused 5 min 1 s ahead of a set clock, accepted 4 min 59 s ahead")
    def _():
        fresh()
        body, w = renew(issued=time.time() + 3600)
        assert "ahead" in h.brain_lease(w), "a set clock: an hour ahead is refused"
        h.CLOCK_SET_AFTER = time.time() + 10 * 365 * 86400     # the clock reads earlier than the template's release: not set
        try:
            assert not h.clock_synced()
            assert h.brain_lease(cc.make_lease(body, issued=time.time() + 3600)) is None and h.brain_state() == "leased"
            assert h.brain["lease"]["until"] - h.brain["lease"]["received"] == 300_000, "counted on the monotonic clock all the same"
        finally:
            h.CLOCK_SET_AFTER = 1767225600
        now_s = int(time.time())           # issuedAt is written in whole seconds: at least 5 min 1 s ahead, at most 4 min 59 s
        body, w = renew(issued=now_s + 302)
        assert "ahead" in h.brain_lease(w), "5 min 1 s ahead of a set clock is refused"
        body, w = renew(issued=now_s + 299)
        assert h.brain_lease(w) is None, "4 min 59 s ahead of a set clock is fine"

    @test("unit: strict JSON for signed objects: duplicate keys, fractions, exponents, -0, 2^53 and lone surrogates are refused")
    def _():
        assert h.parse_json(b'{"a": [1, -1, 9007199254740991]}') == {"a": [1, -1, 2 ** 53 - 1]}
        for bad in (b'{"a": 1, "a": 2}', b'{"a": 1.5}', b'{"a": 1e3}', b'{"a": -0}', b'{"a": 9007199254740992}', b'{"a": "\\ud800"}',
                    b'{"a": NaN}', b'{"a": Infinity}'):
            try:
                h.parse_json(bad)
            except ValueError:
                continue
            raise AssertionError(bad)
        assert h.parse_json(b'{"a": 1.5, "b": 1e21}', floats=True) == {"a": 1.5, "b": 1e21}

    @test("unit: forgeries from remote input are refused and counted, never more: 25 junk-signature cuts naming the pinned key "
          "leave no cut, no lock and no other effect; a lease and a real cut still work")
    def _():
        fresh()
        leased()
        before = dict(h.brain["refusals"])
        for _i in range(25):
            w = cc.make_cut()
            w["signature"] = b64u(os.urandom(64))
            assert h.brain_cut(w)[:2] == (403, "signature-invalid")
            assert h.brain["last_refusal"]["forgery"] is True
        assert h.brain["refusals"]["forgeries"] == before["forgeries"] + 25 and h.brain["refusals"]["errors"] == before["errors"]
        assert h.brain["cuts"] == [] and h.brain["epoch"] == 0 and h.brain_state() == "leased", "a forgery changes nothing"
        leased()
        assert h.brain_cut(cc.make_cut()) is None and h.brain_state() == "brainless", "a real cut still works"

    @test("unit: key rotation (API Standard 7.4 rule 17): a statement signed by the old key, with the owner present, pins the "
          "new keys; the old lease, cut and answer keys count only during the overlap; the old lift key never again")
    def _():
        fresh()
        h.mon["ident"]["ccKeys"] = dict(cc.pub)
        h.mon["ident"]["siteKey"] = cc.pub["decision"]
        h.MONITOR_URL = cc.url
        body, old = cc.rotation(["lease", "cut", "lift", "answer", "decision"], overlap=900)
        errors = h.brain["refusals"]["errors"]
        assert h.brain_rotate(body)[:2] == (403, "presence-required"), "the owner, present, approves a rotation"
        assert h.cc_keys()["lease"] == old_pub(old["lease"]) and h.brain["refusals"]["errors"] == errors + 1
        assert h.brain_rotate(body, owner_present=True) == 200
        assert h.cc_keys() == cc.pub and h.mon["ident"]["siteKey"] == cc.pub["decision"], "every key, and the site key"
        assert h.brain["last_rotation"] == h.utc_ns(body["rotations"][0]["rotation"]["at"])
        assert h.brain_saved()["lastRotation"] == h.brain["last_rotation"], "the newest statement's time is saved"
        t = h.mono_ms()
        assert sorted(j for j, _k, until in h.brain["rotated"] if 899_000 <= until - t <= 900_000) == ["answer", "cut", "lease"]
        body2, w = renew()
        assert h.brain_lease(cc.make_lease(body2, key=old["lease"])) is None, "the old lease key counts during the overlap"
        assert h.brain_lease(cc.make_lease(renew()[0])) is None, "and so does the new one"
        c = cc.make_cut(key=old["cut"], by="command-center")
        assert h.brain_cut(c) is None and h.brain["cuts"][0]["signer"] == old_pub(old["cut"])
        lift = cc.make_lift(c["signal"]["id"], key=old["lift"])
        assert h.brain_lift(lift, owner_present=True)[:2] == (403, "signature-invalid"), "the old lift key never counts again"
        assert h.brain["last_refusal"]["forgery"] is True
        assert h.brain_lift(cc.make_lift(c["signal"]["id"]), owner_present=True) == 200, "the new lift key lifts it"
        h.brain["rotated"] = [(j, k, h.mono_ms() - 1) for j, k, _u in h.brain["rotated"]]    # the overlap has ended
        assert h.brain_lease(cc.make_lease(renew()[0], key=old["lease"])) is not None
        assert h.brain_cut(cc.make_cut(key=old["cut"]))[:2] == (403, "signature-invalid") and h.brain["cuts"] == []
        assert h.brain_rotate(body, owner_present=True)[0] in (403, 409) and h.cc_keys() == cc.pub, "never played again"
        body["keys"] = dict(body["keys"], lease=old_pub(old["lease"]))
        assert h.brain_rotate(body, owner_present=True)[:2] == (403, "signature-invalid"), "never played again"
        h.MONITOR_URL = monitor_url

    @test("unit: a rotation is refused, as an error and never a forgery, for another signer, an old or repeated statement, a key "
          "that changes without a statement, a new key the owner did not approve, a certificate, overlapSec above 3600, "
          "another url, and no rotations at all (a move: not offered)")
    def _():
        fresh()
        h.mon["ident"]["ccKeys"] = dict(cc.pub)
        h.MONITOR_URL = cc.url
        pinned = dict(cc.pub)

        def refused_as(body, status, code="signature-invalid"):
            forgeries = h.brain["refusals"]["forgeries"]
            out = h.brain_rotate(body, owner_present=True)
            assert out[:2] == (status, code), (out, body)
            assert h.brain["refusals"]["forgeries"] == forgeries, "never counted as a forgery"
            assert h.cc_keys() == pinned, "nothing changes"
        refused_as(cc.rotation(["lease"], signer=cc.other, adopt=False)[0], 403)
        refused_as(cc.rotation(["lease"], signer="cut", adopt=False)[0], 403)
        refused_as(cc.rotation(["cut"], certificate={"certificate": {}, "signature": "x"}, adopt=False)[0], 403)
        refused_as(cc.rotation(["cut"], overlap=3601, adopt=False)[0], 400, "invalid-request")
        b, _o = cc.rotation(["cut"], adopt=False)
        refused_as(dict(b, url="https://elsewhere.example"), 403)
        refused_as(dict(b, keys={k: v for k, v in b["keys"].items() if k != "decision"}), 400, "invalid-request")
        refused_as({k: v for k, v in b.items() if k != "rotations"}, 501, "not-implemented")
        refused_as(dict(b, keys=dict(b["keys"], lift=cc.other_pub)), 403)                     # lift changes, no statement
        refused_as(dict(b, keys=dict(b["keys"], cut=cc.other_pub)), 403)                      # not the approved new key
        refused_as(dict(b, rotations=b["rotations"] * 2), 403)                                # one statement per key
        refused_as(dict(b, keys=dict(pinned)), 409, "conflict")                               # nothing changes
        st = b["rotations"][0]["rotation"]
        refused_as(dict(b, rotations=[dict(b["rotations"][0], rotation=dict(st, type="lease"))]), 400, "invalid-request")
        refused_as(dict(b, rotations=[dict(b["rotations"][0], rotation=dict(st, overlapSec=-1))]), 400, "invalid-request")
        h.brain["last_rotation"] = h.utc_ns(st["at"])
        refused_as(b, 403)                                                                     # not newer than the last
        h.brain["last_rotation"] = 0
        assert h.brain_rotate(b, owner_present=True) == 200 and h.cc_keys()["cut"] == b["keys"]["cut"]
        assert [j for j, _k, u in h.brain["rotated"]] == ["cut"] and \
            599_000 <= h.brain["rotated"][0][2] - h.mono_ms() <= 600_000, "the default overlap is 600 s"
        b, _o = cc.rotation(["lift"], overlap=3600, at=time.time() + 5, adopt=False)
        b["keys"]["cut"] = h.cc_keys()["cut"]
        assert h.brain_rotate(b, owner_present=True) == 200 and h.brain["rotated"][-1][0] == "cut", \
            "the old lift key has no overlap, whatever the statement says"
        h.mon["ident"]["ccKeys"] = dict(cc.pub)                                               # the fake kept its keys
        h.brain.update(rotated=[], last_rotation=0)
        h.MONITOR_URL = monitor_url

    @test("unit: the shared kill-switch vectors (format 2): every vector this template can be configured for passes, with forgery and stateAfter")
    def _():
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "run_vectors_python.py")], capture_output=True, text=True)
        assert out.returncode == 0, out.stdout[-3000:] + out.stderr[-2000:]
        m = re.search(r"passed (\d+):", out.stdout)
        assert m and int(m.group(1)) >= 350, out.stdout[-1500:]

    # ------------------------------------------------ Actions, one-call presence, approvals off, Idempotency-Key
    h.LIFECYCLE_FILE = str(pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-unit-")) / "heart-lifecycle.json")
    lift_op = "POST /heart/v1/brain/lift"

    def site_proof(action_id, dg, decision="approve", at=None, key="decision"):
        """A remote-site proof: the monitor site's decision for this Action, typed "decision" (API Standard 6.3)."""
        d = {"actionId": action_id, "digest": dg, "decision": decision, "at": iso(at if at is not None else time.time())}
        return {"method": "remote-site", "digest": dg, "proof": b64u(json.dumps(dict(d, signature=cc.sign(key, "decision", d))).encode())}

    def lift_digest(action_id, wrapper):
        return digest({"system": SYSTEM, "id": action_id, "operation": lift_op, "arguments": wrapper, "physical": False})

    def cut():
        """A Command Center cut in force, and its Lift signed with the lift key: it still needs the owner's part."""
        fresh()
        w = cc.make_cut()
        assert h.brain_cut(w) is None
        h.MONITOR_APPROVALS, h.mon["on"], h.mon["approvals"] = True, True, "on"
        return cc.make_lift(w["signal"]["id"])

    @test("unit: the owner's part of a Lift is the owner present at the device: a remote-site decision never gives it; brain-lift.flag does")
    def _():
        lift = cut()
        aid = str(uuid.uuid4())
        dg = lift_digest(aid, lift)
        for body, status, code in (({**lift, "presence": site_proof(aid, dg)}, 400, "invalid-request"),
                                   ({**lift, "actionId": "nope", "presence": site_proof(aid, dg)}, 400, "invalid-request"),
                                   ({**lift, "actionId": aid, "presence": {"method": "remote-site"}}, 400, "invalid-request"),
                                   ({**lift, "actionId": aid, "colour": "red"}, 400, "invalid-request"),
                                   ({**lift, "actionId": aid, "presence": site_proof(aid, dg)}, 403, "presence-invalid"),
                                   ({**lift, "actionId": aid, "presence": dict(site_proof(aid, dg), method="webauthn")}, 403, "presence-invalid")):
            out = h.brain_lift_post(body)
            assert out[:2] == (status, code), (body.get("colour"), out)
        assert "brain-lift.flag" in h.brain_lift_post({**lift, "actionId": aid, "presence": site_proof(aid, dg)})[2]
        assert h.brain["cuts"] and aid not in h.state["actions"], "a refused proof changes nothing"
        status, a, _ = h.brain_lift_post({**lift, "actionId": aid})
        assert status == 202 and a["id"] == aid and a["status"] == "awaiting-approval" and a["digest"] == dg, (status, a)
        assert a["risk"] == "destructive" and h.brain["pending"] and aid not in h.state["asks"], "held at the device, not asked on the site"
        valid("action", a)
        d = {"actionId": aid, "digest": dg, "decision": "approve", "at": iso(time.time())}
        h.monitor_decisions({"decisions": [dict(d, signature=cc.sign("decision", "decision", d))]}, cc.pub["decision"])
        assert h.brain["cuts"] and h.state["actions"][aid]["status"] == "awaiting-approval", "the site's approval is no owner's part"
        h.brain_owner_at_device()                       # brain-lift.flag: the owner, present at the device
        a = h.state["actions"][aid]
        assert h.brain["cuts"] == [] and h.brain["epoch"] == 1 and a["status"] == "succeeded", a
        assert a["decision"]["presenceMethod"] == "device-button"
        valid("action", a)
        assert h.brain_lift_post({**lift, "actionId": aid})[:2] == (409, "conflict"), "an actionId already used"
        assert h.brain_lift_post(lift)[:2] == (409, "conflict"), "a Lift already used"

    @test("unit: with approvals off at the HEART Hub, a force restart is refused at once, saying how to go on; a Lift is held at the device")
    def _():
        lift = cut()
        h.mon["approvals"] = "off"
        for out in (h.lifecycle_post("restart", {"mode": "force"}), h.lifecycle_post("shutdown", {})):
            assert out[:2] == (403, "presence-required") and "Hub page" in out[2] and "presence" in out[2], out
        status, a, _ = h.brain_lift_post(lift)
        assert status == 202 and a["status"] == "awaiting-approval" and h.brain["pending"], "held for the owner at the device"
        h.MONITOR_APPROVALS, h.mon["on"] = True, False
        assert h.lifecycle_post("shutdown", {})[:2] == (403, "presence-required"), "no monitor: nobody to ask"
        h.mon["on"] = True
        assert h.lifecycle_post("restart", {"timeoutSec": 5})[0] == 202, "a graceful restart needs nobody's approval"
        h.mon["approvals"] = "on"
        status, a, start = h.lifecycle_post("restart", {"mode": "force"})
        assert status == 202 and a["status"] == "awaiting-approval" and start is None and a["expiresAt"], (status, a)
        assert h.state["asks"][a["id"]]["status"] == "waiting"

    @test("unit: decisions: deny and cancel need no proof; approve needs a proof and is never the asker's own; finished is 409")
    def _():
        cut()
        waiting = [h.lifecycle_post("restart", {"mode": "force"})[1] for _ in range(3)]
        one, two, three = (a["id"] for a in waiting)
        assert h.action_decide(one, {"decision": "approve"})[:2] == (403, "presence-required")
        bad = site_proof(one, waiting[0]["digest"], key=cc.other)
        assert h.action_decide(one, {"decision": "approve", "presence": bad})[:2] == (403, "presence-invalid")
        good = site_proof(one, waiting[0]["digest"])
        out = h.action_decide(one, {"decision": "approve", "presence": good})
        assert out[:2] == (403, "capability-not-allowed") and "monitor site" in out[2], out
        assert h.state["actions"][one]["status"] == "awaiting-approval"
        for body in ({"decision": "maybe"}, {"decision": "deny", "x": 1}, [], {"decision": "deny", "note": 5}):
            assert h.action_decide(one, body)[:2] == (400, "invalid-request"), body
        assert h.action_decide(str(uuid.uuid4()), {"decision": "deny"})[:2] == (404, "not-found")
        status, a = h.action_decide(one, {"decision": "deny", "note": "not now"})
        assert status == 200 and a["status"] == "denied" and a["decision"]["decision"] == "deny", a
        valid("action", a)
        assert h.state["asks"][one]["status"] == "denied", "no longer offered on the monitor site"
        status, a = h.action_decide(two, {"decision": "cancel"})
        assert status == 200 and a["status"] == "cancelled"
        for aid in (one, two):
            for decision in ("approve", "deny", "cancel"):
                assert h.action_decide(aid, {"decision": decision, "presence": good})[:2] == (409, "conflict"), (aid, decision)
        h.state["asks"][two]["apply"]()          # a late approval from the site
        assert h.state["actions"][two]["status"] == "cancelled", "a cancelled Action never runs"
        body, _ = h.monitor_report()
        assert {one, two}.isdisjoint(x["actionId"] for x in body.get("approvals", []))
        h.state["actions"][three]["expiresAt"] = iso(time.time() - 1)
        assert h.action_decide(three, {"decision": "deny"})[:2] == (409, "conflict")
        assert h.state["actions"][three]["status"] == "expired"
        status, page = h.actions_page("limit=2")
        ids = [i["data"]["id"] for i in page["items"]]
        assert status == 200 and len(ids) == 2 and page["nextCursor"], page
        valid("page", page)
        status, rest = h.actions_page(f"limit=500&cursor={page['nextCursor']}")
        assert rest["nextCursor"] is None and not set(ids) & {i["data"]["id"] for i in rest["items"]}
        assert h.actions_page("status=denied")[1]["items"][0]["data"]["id"] == one

    @test("unit: Idempotency-Key: the same key and body return the first answer and run nothing, also after a restart")
    def _():
        lift = cut()
        h.life["hash"] = hashlib.sha256(b"owner key").hexdigest()     # keys are scoped to the owner key
        ran = []

        def run(body):
            ran.append(body)
            return h.brain_lift_post(body)
        first = h.idempotent(lift_op, "key-0001", lift, run)
        assert first[0] == 202 and first[1]["status"] == "awaiting-approval", first
        again = h.idempotent(lift_op, "key-0001", lift, run)
        assert again[0] == 202 and again[1]["id"] == first[1]["id"] and len(ran) == 1, again
        assert h.idempotent(lift_op, "key-0001", {**lift, "actionId": str(uuid.uuid4())}, run)[:2] == (422, "idempotency-conflict")
        assert h.idempotent("POST /heart/v1/lifecycle/restart", "key-0001", {}, lambda b: (409, "conflict", "x"))[0] == 409, \
            "keys are scoped to the operation"
        aid = str(uuid.uuid4())
        proof = {**lift, "actionId": aid, "presence": site_proof(aid, lift_digest(aid, lift))}
        refused = h.idempotent(lift_op, "key-0002", proof, run)
        assert refused[:2] == (403, "presence-invalid") and h.idempotent(lift_op, "key-0002", proof, run) == refused
        assert len(ran) == 2
        h.life["keys"].clear()
        h.state["actions"].clear()
        h.lifecycle_load()                       # as after a restart: keys and their Actions come back from the file
        again = h.idempotent(lift_op, "key-0001", lift, run)
        assert again[0] == 202 and again[1]["id"] == first[1]["id"] and len(ran) == 2, again

    @test("unit: PUT /heart/v1/brain/offline: off answers the brain view, on is a conflict (no auto mode), malformed is 400")
    def _():
        status, view = h.brain_offline_put({"enabled": False})
        assert status == 200 and view["offline"] == {"enabled": False}, view
        valid("brain", view)
        assert h.brain_offline_put({"enabled": False, "maxSec": 60})[0] == 200
        out = h.brain_offline_put({"enabled": True, "maxSec": 60})
        assert out[:2] == (409, "conflict") and "no auto mode" in out[2], out
        for body in ({}, None, [], {"enabled": "no"}, {"enabled": False, "x": 1}, {"enabled": False, "maxSec": -1},
                     {"enabled": False, "maxSec": True}, {"enabled": True, "presence": site_proof(str(uuid.uuid4()), "0" * 64)}):
            assert h.brain_offline_put(body)[:2] == (400, "invalid-request"), body

    h.MONITOR_APPROVALS = False
    shutil.rmtree(pathlib.Path(h.LIFECYCLE_FILE).parent, ignore_errors=True)
    cc.close()



# ---------------------------------------------------------------- 2. the Python template as a program, with a fake CC

def program():
    cc = FakeCC(SYSTEM, lease_sec=300)
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-py-"))
    shutil.copy(ROOT / "templates" / "python" / "heart.py", work / "heart.py")

    @test("python: a model at Autonomy Level A3 without the brain switch (BRAIN through MONITOR) does not start")
    def _():
        base = {k: v for k, v in os.environ.items() if not k.startswith("HEART_")}
        out = subprocess.run([sys.executable, "heart.py"], cwd=work, capture_output=True, text=True, timeout=20,
                             env=dict(base, HEART_AUTONOMY_LEVEL="3", HEART_BRAIN_MODELS="fake/model@1"))
        assert out.returncode != 0 and "needs the brain switch" in out.stderr, (out.returncode, out.stderr[-500:])
        out = subprocess.run([sys.executable, "heart.py"], cwd=work, capture_output=True, text=True, timeout=20,
                             env=dict(base, HEART_AUTONOMY_LEVEL="3", HEART_BRAIN="1", HEART_BRAIN_MODELS="fake/model@1"))
        assert out.returncode != 0 and "needs the brain switch" in out.stderr, "BRAIN without MONITOR is no brain switch"
    @test("python: a physical product whose own cuts could be lifted without the owner gets no brain switch, so its A3 model does not start")
    def _():
        base = {k: v for k, v in os.environ.items() if not k.startswith("HEART_")}
        d = pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-physical-"))
        try:
            text = (work / "heart.py").read_text()
            for a, b in (("BRAIN_PHYSICAL = False", "BRAIN_PHYSICAL = True"), ("BRAIN_RESTORE_NEEDS_OWNER = True", "BRAIN_RESTORE_NEEDS_OWNER = False")):
                assert a in text, a
                text = text.replace(a, b, 1)
            (d / "heart.py").write_text(text)
            out = subprocess.run([sys.executable, "heart.py"], cwd=d, capture_output=True, text=True, timeout=20,
                                 env=dict(base, HEART_AUTONOMY_LEVEL="3", HEART_BRAIN="1", HEART_BRAIN_MODELS="fake/model@1",
                                          HEART_MONITOR_URL="http://127.0.0.1:9"))
            assert out.returncode != 0 and "BRAIN_RESTORE_NEEDS_OWNER cannot be False" in out.stderr \
                and "needs the brain switch" in out.stderr, (out.returncode, out.stderr[-500:])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    # Rules: CC-3.10
    @test("python: an empty or malformed SYSTEM_ID turns the brain off, so an A3 model does not start")
    def _():
        base = {k: v for k, v in os.environ.items() if not k.startswith("HEART_")}
        d = pathlib.Path(tempfile.mkdtemp(prefix="heart-brain-system-"))
        try:
            for bad in ('""', '"Not.A.System"'):
                text = (work / "heart.py").read_text()
                a = 'SYSTEM_ID = "org.example.my-product"'
                assert a in text, a
                (d / "heart.py").write_text(text.replace(a, f"SYSTEM_ID = {bad}", 1))
                out = subprocess.run([sys.executable, "heart.py"], cwd=d, capture_output=True, text=True, timeout=20,
                                     env=dict(base, HEART_AUTONOMY_LEVEL="3", HEART_BRAIN="1", HEART_BRAIN_MODELS="fake/model@1",
                                              HEART_MONITOR_URL="http://127.0.0.1:9"))
                assert out.returncode != 0 and "HEART brain: off. SYSTEM_ID" in out.stderr \
                    and "needs the brain switch" in out.stderr, (bad, out.returncode, out.stderr[-500:])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    owner_key = Ed25519PrivateKey.generate()            # the owner's own cut key, pinned by the device
    env = dict(os.environ, HEART_MONITOR_URL=cc.url, HEART_BRAIN="1", HEART_MONITOR_MAX_WAIT_SEC="1", HEART_PULSE_SEC="1",
               HEART_BRAIN_MODELS="fake/model@1", HEART_BRAIN_USES="explain",
               HEART_BRAIN_OWNER_CUT_KEY=b64u(owner_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)))
    env.pop("HEART_MONITOR_APPROVALS", None)
    log = open(work / "stderr.log", "w")
    proc = subprocess.Popen([sys.executable, "heart.py"], cwd=work, env=env, stderr=log, start_new_session=True)

    def call(method, path, body=None, key=None, idem=True):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {}),
                                              **({"Idempotency-Key": str(uuid.uuid4())} if idem and method == "POST" else {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def restart():
        nonlocal proc
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        proc = subprocess.Popen([sys.executable, "heart.py"], cwd=work, env=env, stderr=log, start_new_session=True)
        wait_port()

    try:
        wait_port()
        key = until(lambda: shown_owner_key(work))
        brain = lambda k=None: call("GET", "/heart/v1/brain", key=k)[1]["data"]  # noqa: E731

        def explanation():
            items = call("GET", "/heart/v1/arrhythmias", key=key)[1]["items"]
            return next((i["data"].get("explanation", "") for i in items
                         if i["data"]["code"] == "system.main-function-lost" and i["data"]["status"] != "resolved"), None)

        @test("python: pins the five keys at hello, renews as the standard says, and shows the lease at GET /heart/v1/brain")
        def _():
            until(lambda: brain()["state"] == "leased", what="a lease")
            s, body = call("GET", "/heart/v1/brain")
            valid("envelope", body); valid("brain", body["data"])
            assert body["data"] == {"state": "leased"} and body["heartprivacy"] == "public", body
            mine = brain(key)
            valid("brain", mine)
            assert mine["lease"]["id"] in cc.leases and mine["lease"]["uses"] == ["explain"] and mine["restoreNeedsOwner"] is True
            assert mine["cutEpoch"] == 0 and mine["cuts"] == [] and mine["pendingLifts"] == []
            pinned = json.loads((work / "heart-monitor.json").read_text())
            assert pinned["ccKeys"] == cc.pub and pinned["siteKey"] == cc.pub["decision"] and cc.key_gets == 0, pinned
            card = call("GET", "/.well-known/heart-card.json", key=key)[1]["data"]
            valid("card", card)
            assert "brain" in card["modules"] and "brain" not in card, "brain block only with an https Command Center"
            pulse = call("GET", "/heart/v1/pulse", key=key)[1]["data"]
            valid("pulse", pulse)
            assert pulse["autonomy"] == {"current": 1}, pulse
            until(lambda: len(cc.renewals) >= 2, what="a second renewal")
            r = cc.renewals[-1]
            assert renewal_problem(r) is None and r["system"] == SYSTEM and r["cutEpoch"] == 0 and r["cuts"] == [], r
            assert r["maxLeaseSec"] == 300 and r["refused"] == 0, "the device's card.brain.maxLeaseSec"
            assert len({x["nonce"] for x in cc.renewals}) == len(cc.renewals), "a new nonce in every renewal"
            assert cc.hellos and all(x.get("class") == "KS-0" for x in cc.hellos + cc.renewals), "class KS-0 in every hello and renewal"
            assert not cc.errors, cc.errors

        @test("python: the lease is used to explain an alert, and the signed answer is shown as a suggestion")
        def _():
            n = len(cc.reasons)
            (work / "fault.flag").write_text("x")
            text = until(lambda: (explanation() or "") if "Suggested by an AI model" in (explanation() or "") else None,
                         what="the explanation")
            assert 'Suggested by an AI model: The fan may have stalled: check the "fan" fuse.' in text, text
            sent = cc.reasons[n]
            assert sent["lease"] in cc.leases and sent["request"]["task"] == "explain"
            valid("reason-request", sent["request"])
            anon = call("GET", "/heart/v1/arrhythmias")[1]["items"]
            assert all("explanation" not in i["data"] for i in anon), "explanations are for the owner only"
            assert brain(key)["rejectedAnswers"] == 0

        def new_alert():
            (work / "fault.flag").unlink()
            until(lambda: explanation() is None, what="the alert to resolve")
            n = len(cc.reasons)
            (work / "fault.flag").write_text("x")
            until(lambda: len(cc.reasons) > n, what="a request")
            time.sleep(0.8)

        @test("python: a forged answer is rejected, counted, and never shown")
        def _():
            cc.answer_mode = "forge-text"
            new_alert()
            assert until(lambda: brain(key)["rejectedAnswers"] == 1, 5)
            assert "Suggested" not in (explanation() or "") and "every valve" not in (explanation() or "")
            codes = [i["data"]["code"] for i in call("GET", "/heart/v1/arrhythmias")[1]["items"]]
            assert "ai.answer-rejected" in codes and brain()["state"] == "leased"
            cc.answer_mode = "good"

        @test("python: leases for another cut epoch, or with a nonce it never sent, are refused and logged (fencing)")
        def _():
            cc.lease_sec = 3
            until(lambda: brain(key).get("lease", {}).get("expiresAt", "9") < time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 10)),
                  what="a short lease")
            cc.plan["epoch"] = 7
            n = len(cc.renewals)
            until(lambda: len(cc.renewals) >= n + 2, 15, "renewals")
            cc.plan["epoch"], cc.plan["nonce"] = None, b64u(os.urandom(16))
            until(lambda: brain()["state"] == "brainless", 10, "the short lease to run out, the others refused")
            assert brain()["why"] in ("lease-expired", "invalid-lease"), brain()
            text = (work / "stderr.log").read_text()
            assert "another cut epoch" in text and "nonce" in text, text[-1500:]
            cc.plan["nonce"], cc.lease_sec = None, 300
            until(lambda: brain()["state"] == "leased", what="a lease that answers its renewal")

        # Rules: CC-4.6.8 CC-4.4.5 Part6-6.2.1
        @test("python: with the link blocked the lease runs out on the device's clock: brainless, no requests")
        def _():
            cc.lease_sec = 3
            until(lambda: brain(key).get("lease", {}).get("expiresAt", "9") < time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 10)),
                  what="a short lease")
            cc.lease_mode, cc.answer_mode = "down", "down"
            view = until(lambda: (lambda b: b if b["state"] == "brainless" else None)(brain()), 8, "brainless")
            assert view == {"state": "brainless", "why": "lease-expired"}, view
            pulse = call("GET", "/heart/v1/pulse", key=key)[1]["data"]
            assert pulse["autonomy"] == {"current": 1, "limitedBy": "brain-cut"}
            n = len(cc.reasons)
            (work / "fault.flag").unlink()
            until(lambda: explanation() is None, what="the alert to resolve")
            (work / "fault.flag").write_text("x")
            until(lambda: explanation() is not None, what="a new alert")
            time.sleep(1.5)
            assert len(cc.reasons) == n, "a brainless device asked a brain"
            codes = [i["data"]["code"] for i in call("GET", "/heart/v1/arrhythmias")[1]["items"] if i["data"]["status"] != "resolved"]
            assert "ai.lease-expired" in codes and "system.main-function-lost" in codes, codes
            cc.lease_sec, cc.lease_mode, cc.answer_mode = 300, "lease", "good"
            until(lambda: brain()["state"] == "leased", what="the brain back: a lease that ran out is not a cut")
            until(lambda: "Suggested by an AI model" in (explanation() or ""), what="the waiting alert explained")

        cuts = {}

        @test("python: signed cuts dated a year ago and a year ahead both cut at once; forged and cross-type ones are refused")
        def _():
            for bad in (cc.make_cut(key=cc.other), cc.make_cut(as_type="lease"), cc.make_cut(key="lift")):
                s, out = call("POST", "/heart/v1/brain/signal", bad)
                assert s == 403 and out["code"] == "signature-invalid", (s, out)
                valid("problem", out)
            assert brain()["state"] == "leased"
            old = cc.make_cut(at=time.time() - 365 * 86400)
            s, out = call("POST", "/heart/v1/brain/signal", old)
            assert s == 200 and out["data"] == {"state": "brainless", "why": "brain-off"}, (s, out)
            valid("envelope", out); valid("brain", out["data"])
            assert call("POST", "/heart/v1/brain/signal", cc.make_cut())[0] == 409, "no root: one Command Center cut in 30 days"
            ahead = cc.make_cut(at=time.time() + 365 * 86400, key=owner_key, by="owner")   # the owner's: not limited
            assert call("POST", "/heart/v1/brain/signal", ahead)[0] == 200
            assert call("POST", "/heart/v1/brain/signal", old) == (200, {"duplicate": True})
            mine = brain(key)
            valid("brain", mine)
            assert mine["cutEpoch"] == 2 and {c["id"] for c in mine["cuts"]} == {old["signal"]["id"], ahead["signal"]["id"]}, mine
            cuts["old"], cuts["ahead"] = old, ahead

        @test("python: a cut sticks: fresh leases keep coming and change nothing; the renewal reports it; a restart forgets nothing")
        def _():
            cc.plan["under_cut"] = True
            n = len(cc.renewals)
            until(lambda: len(cc.renewals) >= n + 3, 15, "renewals under the cut")
            b = brain(key)
            assert b["state"] == "brainless" and b.get("lease", {}).get("id") in cc.leases, "a lease is held, and changes nothing"
            r = cc.renewals[-1]
            assert r["cutEpoch"] == 2 and {c["id"] for c in r["cuts"]} == {cuts["old"]["signal"]["id"], cuts["ahead"]["signal"]["id"]}, r
            forged = r["forged"]
            assert forged["cut"] >= 1, "the cut signed as a lease under the pinned cut key is counted, and reported"
            restart()
            n = len(cc.renewals)
            until(lambda: len(cc.renewals) > n + 2, what="renewals after the restart")
            assert brain() == {"state": "brainless", "why": "brain-off"} and brain(key)["cutEpoch"] == 2, brain(key)
            assert cc.renewals[-1]["forged"] == forged, "the forgery totals survive a restart"
            cc.plan["under_cut"] = False

        @test("python: a Lift with the lift key waits for the owner (202, pendingLifts); a wrong key is 403; brain-lift.flag approves")
        def _():
            old, ahead = cuts["old"]["signal"]["id"], cuts["ahead"]["signal"]["id"]
            s, out = call("POST", "/heart/v1/brain/lift", cc.make_lift(old, key="cut"))
            assert s == 403 and out["code"] == "signature-invalid", (s, out)
            s, out = call("POST", "/heart/v1/brain/lift", cc.make_lift(str(uuid.uuid4())))
            assert s == 404, (s, out)
            first = cc.make_lift(old)
            s, out = call("POST", "/heart/v1/brain/lift", first)
            assert s == 202 and out["data"]["state"] == "brainless", (s, out)
            assert brain(key)["pendingLifts"] == [{"id": first["lift"]["id"], "cut": old}], brain(key)
            s, out = call("POST", "/heart/v1/brain/lift", first, key)
            assert s == 202 and out["data"]["status"] == "awaiting-approval", (s, out)
            assert len(brain(key)["pendingLifts"]) == 1, "the same Lift is held once"
            assert call("POST", "/heart/v1/brain/restore", {}, key)[0] == 501, "restore is gone: a Lift names one cut"
            second = cc.make_lift(ahead, by="owner")       # the owner's cut: an unsigned Lift by the owner waits for the owner
            del second["signature"]
            assert call("POST", "/heart/v1/brain/lift", second)[0] == 202
            until(lambda: len(brain(key)["pendingLifts"]) == 2, what="the owner's Lift held for the owner")
            time.sleep(1)
            assert brain()["state"] == "brainless", "nothing comes back before the owner"
            assert all(r["cutEpoch"] == 2 for r in cc.renewals[-2:]), cc.renewals[-1]
            (work / "brain-lift.flag").write_text("")
            until(lambda: brain()["state"] == "leased", what="the brain back")
            mine = brain(key)
            assert mine["cuts"] == [] and mine["pendingLifts"] == [] and mine["cutEpoch"] == 2, mine
            until(lambda: cc.renewals[-1]["cuts"] == [], what="a renewal that holds no cut")
            assert cc.renewals[-1]["cutEpoch"] == 2, cc.renewals[-1]
            assert call("POST", "/heart/v1/brain/lift", first)[0] == 409, "a Lift is used once"
            assert call("POST", "/heart/v1/brain/lift", cc.make_lift(old))[0] == 404, "the cut is no longer in force"

        @test("python: key rotation: PUT /heart/v1/brain/command-center with rotations waits for the owner (202), brain-lift.flag "
              "pins the new keys, leases signed with them are taken, a restart keeps them; a refused rotation changes nothing")
        def _():
            until(lambda: brain()["state"] == "leased", what="a lease")
            before = dict(cc.pub)
            body, _old = cc.rotation(["lease", "cut", "lift"])       # the fake Command Center signs with the new keys now
            assert call("PUT", "/heart/v1/brain/command-center", body)[0] == 401, "the owner only"
            st = body["rotations"][0]
            bad = dict(body, rotations=[dict(st, signature=cc.sign(cc.other, "rotation", st["rotation"]))] + body["rotations"][1:])
            s, out = call("PUT", "/heart/v1/brain/command-center", bad, key)
            assert (s, out["code"]) == (403, "signature-invalid"), (s, out)
            s, out = call("PUT", "/heart/v1/brain/command-center", {k: v for k, v in body.items() if k != "rotations"}, key)
            assert (s, out["code"]) == (501, "not-implemented"), (s, out)
            s, out = call("PUT", "/heart/v1/brain/command-center", body, key)
            assert s == 202 and out["data"]["status"] == "awaiting-approval", (s, out)
            valid("envelope", out); valid("action", out["data"])
            aid = out["data"]["id"]
            assert json.loads((work / "heart-monitor.json").read_text())["ccKeys"] == before, "nothing changes before the owner"
            (work / "brain-lift.flag").write_text("")
            until(lambda: call("GET", f"/heart/v1/actions/{aid}", key=key)[1]["data"]["status"] == "succeeded", what="the rotation")
            assert json.loads((work / "heart-monitor.json").read_text())["ccKeys"] == cc.pub, "the new keys are pinned"
            n = len(cc.leases)
            until(lambda: brain(key).get("lease", {}).get("id") in cc.leases[n:], what="a lease signed with the new lease key")
            assert call("PUT", "/heart/v1/brain/command-center", body, key)[0] in (403, 409), "a statement is used once"
            restart()
            n = len(cc.leases)
            until(lambda: brain(key).get("lease", {}).get("id") in cc.leases[n:], what="a lease with the new key after a restart")

        @test("python: the Action operations are served, and PUT /heart/v1/brain/offline answers as a device with no auto mode")
        def _():
            s, page = call("GET", "/heart/v1/actions", key=key)
            assert s == 200 and page["nextCursor"] is None, (s, page)
            valid("page", page)
            assert call("GET", "/heart/v1/actions")[0] == 401
            s, out = call("POST", f"/heart/v1/actions/{uuid.uuid4()}/decision", {"decision": "deny"}, key, idem=False)
            assert (s, out["code"]) == (404, "not-found"), (s, out)
            s, out = call("PUT", "/heart/v1/brain/offline", {"enabled": False}, key)
            assert s == 200 and out["data"]["offline"] == {"enabled": False} and out["heartprivacy"] == "internal", (s, out)
            valid("envelope", out); valid("brain", out["data"])
            s, out = call("PUT", "/heart/v1/brain/offline", {"enabled": True}, key)
            assert (s, out["code"]) == (409, "conflict") and out["detail"] == "This device has no auto mode", (s, out)
            s, out = call("PUT", "/heart/v1/brain/offline", {"enabled": "yes"}, key)
            assert (s, out["code"]) == (400, "invalid-request"), (s, out)
            assert call("PUT", "/heart/v1/brain/offline", {"enabled": False})[0] == 401
            assert call("POST", "/heart/v1/lifecycle/restart", {}, key)[0] == 501, "lifecycle is off here"

        @test("python: a brain-off in a renewal reply cuts it too; no lease comes while it stands, and its Lift needs the owner")
        def _():
            cc.lease_mode = "off"
            until(lambda: brain() == {"state": "brainless", "why": "brain-off"}, what="brain-off")
            n = len(cc.leases)
            time.sleep(2.5)
            assert len(cc.leases) == n and brain()["state"] == "brainless"
            assert call("GET", "/heart/v1/pulse", key=key)[1]["data"]["autonomy"]["limitedBy"] == "brain-cut"
            assert sum(r["rejected"] for r in cc.renewals) == 1, "each rejection is reported once"
            cid = brain(key)["cuts"][0]["id"]
            cc.plan["lifts"] = [cc.make_lift(cid)]
            until(lambda: brain(key)["pendingLifts"], what="the Lift held")
            restart()
            assert brain(key)["cutEpoch"] == 3 and brain()["state"] == "brainless", "a pending Lift lifts nothing, even after a restart"

        @test("python: brain POSTs read signed JSON strictly, and one client past its limit gets 429 rate-limited, never another client")
        def _():
            def raw(path, data, source="127.0.0.1"):
                conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5, source_address=(source, 0))
                conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
                r = conn.getresponse()
                out = (r.status, r.getheader("Retry-After"), json.loads(r.read() or b"{}"))
                conn.close()
                return out
            w = cc.make_cut()
            for text in (json.dumps(w).encode()[:-1] + b', "signature": "x"}',
                         json.dumps(w).replace('"reason": "test"', '"reason": "test", "n": -0').encode(),
                         json.dumps(w).replace('"reason": "test"', '"reason": "test", "n": 1.5').encode()):
                s, _, out = raw("/heart/v1/brain/signal", text)
                assert s == 400 and out["code"] == "invalid-request", (s, out, text[-60:])
            answers = [raw("/heart/v1/brain/signal", b"{}") for _ in range(40)]
            limited = [a for a in answers if a[0] == 429]
            assert answers[0][0] == 400 and limited, [a[0] for a in answers]
            assert all(a[0] == 429 for a in answers[answers.index(limited[0]):]), "limited until the minute passes"
            s, retry, out = limited[0]
            assert out["code"] == "rate-limited" and 1 <= int(retry) <= 61, (out, retry)
            assert raw("/heart/v1/brain/lift", b"{}")[0] == 429, "signal and lift share the client's limit"
            assert raw("/heart/v1/brain/signal", b"{}", source="127.0.0.2")[0] == 400, "another client is not limited"

        assert proc.poll() is None, "the HEART stopped"
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        log.close()
        if any(not ok for _n, ok in results):
            print((work / "stderr.log").read_text()[-2000:])
        cc.close()
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- 3. both templates, against the real Command Center

SITE_PORT = 8791
SITE = f"http://127.0.0.1:{SITE_PORT}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def site(method, path, form=None, cookie=None):
    data = urllib.parse.urlencode(form, doseq=True).encode() if form is not None else None
    req = urllib.request.Request(SITE + path, data=data, method=method)
    if form is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        req.add_header("Origin", SITE)
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()


def code_for(email, after=0):
    mails = [m for m in json.loads(site("GET", "/__test/outbox")[2]) if m["to"] == email][after:]
    return re.search(r"^ {4}(\d{6})$", mails[-1]["body"], re.M).group(1)


class Provider(http.server.BaseHTTPRequestHandler):
    """The upstream Reasoning Gateway the Command Center asks: it holds the model keys (here, none)."""
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Provider.seen.append(body)
        out = json.dumps({"id": str(uuid.uuid4()), "status": "completed", "text": "The motor may have stalled. Check its fuse.",
                          "model": {"reasoning": "cloud", "provider": "command-center", "model": "fake/model"},
                          "usage": {"inputTokens": 40, "outputTokens": 12, "costUsd": 0.00021}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def against_site(asan):
    if not shutil.which("node"):
        print("SKIP  the real Command Center: node is not installed")
        return
    provider = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    subprocess.run(["node", str(REPO / "heart-monitor" / "tools" / "build-worker.mjs")], check=True, stdout=subprocess.DEVNULL)
    os.environ.setdefault("HEART_TEST_CC_SETUP_CODE", secrets.token_urlsafe(18))   # the first operator's, at least 16
    operator, holder = "brain-operator@example.com", "brain-holder@example.com"
    env = dict(os.environ, HEART_TEST_CC="1", HEART_TEST_CC_MODELS=json.dumps([{"id": "fake/model", "version": "1", "uses": ["explain"]}]),
               HEART_TEST_CC_PROVIDER=f"http://127.0.0.1:{provider.server_address[1]}",
               HEART_TEST_CC_OPERATORS=operator, HEART_TEST_CC_HOLDERS=holder,
               HEART_TEST_CC_ATTESTATION_ROOTS=attestation_roots())   # operators' hardware keys chain to it
    srv = subprocess.Popen(["node", str(REPO / "heart-monitor" / "test" / "serve.mjs"), str(SITE_PORT)], env=env, stderr=subprocess.DEVNULL)
    try:
        until(_up, 15, "the site")

        def login(email):
            site("POST", "/login", {"email": email})
            s, h, _ = site("POST", "/login/verify", {"email": email, "code": code_for(email)})
            assert s == 303, s
            return h["set-cookie"].split(";")[0]

        # Rules: CC-6.4.4.2 CC-6.4.4.3
        @test("Command Center: the first operator enrols with the setup code, a key holder with the operator's invite, once")
        def _():
            op, kh = Passkey(SITE), Passkey(SITE)
            op_cookie, kh_cookie = login(operator), login(holder)
            assert op.post("/commandcenter/passkeys/options", {"setupCode": "wrong-" + "x" * 16}, op_cookie)[0] == 403
            op.enroll(op_cookie, setup_code=setup_code())
            code = op.invite(op_cookie, holder)
            kh.enroll(kh_cookie, invite=code)
            again = Passkey(SITE).post("/commandcenter/passkeys/options", {"invite": code}, kh_cookie)
            assert again[0] == 403, again
        email = "brain-owner@example.com"
        cookie = login(email)
        pk = Passkey(SITE)        # every lift on the Command Center is approved with a passkey, enrolled at the first device
        one_template("python", [], [sys.executable, "heart.py"], cookie, email, pk)
        sanitize = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g"] if asan else []
        cc = ["cc", *sanitize, "-O1" if asan else "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror", "-Imain", "-o", "heart",
              "host/port_linux.c", "main/heart_core.c", "main/heart_ed25519.c", "-lm"]
        one_template("esp32-full", [cc], ["./heart"], cookie, email, pk)
    finally:
        srv.kill()
        srv.wait()
        provider.shutdown()


def _up():
    try:
        return site("GET", "/")[0] == 200
    except OSError:
        return False


def one_template(name, build, cmd, cookie, email, pk):
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"heart-cc-{name}-"))
    shutil.copytree(ROOT / "templates" / name, work, dirs_exist_ok=True)
    for step in build:
        subprocess.run(step, cwd=work, check=True)
    key = "k" * 43
    env = dict(os.environ, HEART_MONITOR_URL=SITE, HEART_MONITOR_MAX_WAIT_SEC="1", HEART_PULSE_SEC="1", HEART_BRAIN="1",
               HEART_OWNER_KEY=key, HEART_APPROVE_SEC="30", HEART_BRAIN_MODELS="fake/model@1", HEART_BRAIN_USES="explain")
    for k in ("HEART_MONITOR_APPROVALS", "HEART_LIFECYCLE", "HEART_GATEWAY_PORT", "HEART_BRAIN_OWNER"):
        env.pop(k, None)
    log = open(work / "stderr.log", "w")
    proc = subprocess.Popen(cmd, cwd=work, env=env, stderr=log, start_new_session=True)

    def device(method, path, body=None, auth=True):
        if name == "python" and auth:
            auth_key = shown_owner_key(work)
        else:
            auth_key = key
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {auth_key}"} if auth else {}),
                                              **({"Idempotency-Key": str(uuid.uuid4())} if method == "POST" else {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    brain = lambda: device("GET", "/heart/v1/brain", auth=False)[1]["data"]  # noqa: E731
    mine = lambda: device("GET", "/heart/v1/brain")[1]["data"]  # noqa: E731
    try:
        m = until(lambda: re.search(r"register this device at \S+/register\?id=([0-9a-f]{16}) with claim code ([0-9A-Z-]{23})",
                                    (work / "stderr.log").read_text()), 20, "the claim code")
        dev, claim = m.group(1), m.group(2)
        held = {}

        @test(f"{name} + Command Center: registered, the owner turns the brain on, and the device gets a lease for its renewal")
        def _():
            wait_port()
            time.sleep(2)
            s, h, body = site("POST", "/register", {"id": dev, "code": claim.lower(), "name": f"{name} brain"}, cookie)
            assert s == 303, (s, body[:300])
            if not getattr(pk, "enrolled", False):    # the first passkey: with the claim code shown on the device
                pk.enroll(cookie, dev, claim)
            assert brain() == {"state": "brainless", "why": "no-lease"}
            s, _, body = site("POST", f"/commandcenter/device/{dev}/brain",
                              {"on": "1", "model": "fake/model@1", "use": "explain", "lease_sec": "30"}, cookie)
            assert s == 200 and "Saved" in body, (s, body[:300])
            until(lambda: brain()["state"] == "leased", 20, "a lease")
            view = mine()
            valid("brain", view)
            assert view["lease"]["models"] == [{"id": "fake/model", "version": "1"}] and view["lease"]["uses"] == ["explain"], view
            assert view["cutEpoch"] == 0 and view["cuts"] == [], view
            if name == "python":
                keys = json.loads(site("GET", "/cc/v1/keys")[2])
                assert json.loads((work / "heart-monitor.json").read_text())["ccKeys"] == keys, "the five keys pinned at hello"

        @test(f"{name} + Command Center: an alert is explained by a cloud model, with the answer signed for this request")
        def _():
            n = len(Provider.seen)
            (work / "fault.flag").write_text("x")

            def explained():
                items = device("GET", "/heart/v1/arrhythmias")[1]["items"]
                return next((i["data"]["explanation"] for i in items if "Suggested by an AI model" in i["data"].get("explanation", "")), None)
            text = until(explained, 20, "the explanation")
            assert "Suggested by an AI model: The motor may have stalled. Check its fuse." in text, text
            assert len(Provider.seen) > n and Provider.seen[n]["task"] == "explain"
            assert mine()["rejectedAnswers"] == 0

        # Rules: CC-4.1.1 CC-4.1.2
        @test(f"{name} + Command Center: the owner cuts the brain; the device keeps the cut (typed, cut key) and is brainless")
        def _():
            s, _, body = site("POST", f"/commandcenter/device/{dev}/cut", {}, cookie)
            assert s == 200, s
            view = until(lambda: (lambda b: b if b["state"] == "brainless" else None)(brain()), 25, "the cut")
            assert view == {"state": "brainless", "why": "brain-off"}, view
            own = mine()
            valid("brain", own)
            assert own["cutEpoch"] == 1 and len(own["cuts"]) == 1 and own["cuts"][0]["by"] == "command-center", own
            assert own["cuts"][0]["scope"].startswith("device:"), own
            held["cut"] = own["cuts"][0]["id"]
            pulse = device("GET", "/heart/v1/pulse")[1]["data"]
            if name == "esp32-full":    # promises A1; brainless it can still reach A4, so the cut lowers nothing
                assert "limitedBy" not in pulse["autonomy"] and pulse["autonomy"]["current"] == 1, pulse
            else:
                assert pulse["autonomy"]["limitedBy"] == "brain-cut", pulse
            time.sleep(3)
            assert brain()["state"] == "brainless", "no lease comes while the cut stands"

        # Rules: CC-4.4.1 CC-4.4.5
        @test(f"{name} + Command Center: the owner lifts the cut on the site with a passkey; the Lift still waits for the owner at the device")
        def _():
            s, out = pk.approve(cookie, f"/commandcenter/device/{dev}/lift", {"cut": held["cut"]})
            assert s == 200 and out["status"] == "done", (s, out)
            until(lambda: mine()["pendingLifts"], 20, "the Lift from the renewal, held for the owner")
            assert brain() == {"state": "brainless", "why": "brain-off"}, "the Command Center's lift key alone lifts nothing"
            lifts = json.loads(site("GET", f"/commandcenter/device/{dev}/lifts", cookie=cookie)[2])["lifts"]
            wrapper = next(w for w in lifts if w["lift"]["cut"] == held["cut"])
            assert wrapper["lift"]["type"] == "lift" and wrapper["lift"]["by"] == "command-center" and wrapper["lift"]["epoch"] == 0
            s, out = device("POST", "/heart/v1/brain/lift", wrapper)
            assert s == 202 and out["data"]["risk"] == "destructive" and out["data"]["status"] == "awaiting-approval", (s, out)
            valid("action", out["data"])
            time.sleep(0.5)
            assert brain()["state"] == "brainless", "the key alone must not lift"
            # The owner's part: the owner present at the device (its own presence control), never a decision from the site.
            (work / ("brain-lift.flag" if name == "python" else "button.press")).write_text("")
            until(lambda: brain()["state"] == "leased", 25, "the brain back")
            view = mine()
            assert view["cuts"] == [] and view["pendingLifts"] == [] and view["cutEpoch"] == 1, view
        assert proc.poll() is None, "the HEART stopped"
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        log.close()
        errors = (work / "stderr.log").read_text()
        if "AddressSanitizer" in errors or "runtime error" in errors or any(not ok for _n, ok in results):
            print(errors[-2500:])
        if "AddressSanitizer" in errors or "runtime error" in errors:
            results.append((f"{name}: no memory errors", False))
        shutil.rmtree(work, ignore_errors=True)


def main():
    with contextlib.redirect_stderr(io.StringIO()):     # the template's own messages, in this process
        unit()
    program()
    if "--no-site" not in sys.argv:
        against_site("--asan" in sys.argv)
    passed = sum(ok for _n, ok in results)
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
