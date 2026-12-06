#!/usr/bin/env python3
"""End-to-end test of who holds the kill switch (HEART Command Center 1.0, Sections 4 to 6; API
Standard 7.4 rules 15 to 22).

The real heartd gets its brain from the real Command Center code (heart-monitor on Node), through a recording proxy.
The Command Center has a root of authority: a FROST key shared 5 of 9 (RFC 9591, heart-monitor/tools/frost.py),
whose signature is an ordinary Ed25519 signature over the typed bytes of frost.signed_bytes; each root signature
below is made by another set of 5 holders. Three stateful witnesses (heart-monitor/tools/witness.mjs, each with its
own state file) countersign the log; a head counts with more than (3 + maxDishonest 1) / 2 of them, so all three.
Five cut authorities are pinned on the Command Center and on the device. Then:
  1. root certificates: one purpose each, at most 24 hours, signed as certificates, logged; anything else refused;
  2. the device accepts a lease only with a certificate in a head the witness quorum signed (2 of 3 is not enough);
  3. any one cut authority cuts alone: its wide cut reaches the device only with its log inclusion, and the device
     checks that authority's own signature;
  4. the limits per authority hold at the Command Center: one unconfirmed wide cut at a time; a stranger cannot cut;
  5. a wrongful, unconfirmed cut is lifted by a root restore after an hour (API Standard 7.4 rule 14: the device's
     own wait for every cut but the root's own); its authority is suspended; the device takes the brain back only with
     the restore and its lift entry in the witnessed log;
  6. a revoked certificate is refused: the renewal reply carries the revocation, and the device refuses a lease
     under the revoked certificate even when it is signed with the right key;
  7. at the device: a wide cut whose log head lacks the witness quorum (or has a bad witness signature) is only
     provisional; its logged version upgrades it in place, epoch unchanged; a second unlogged wide cut is refused;
  8. two stages: one confirmation by another authority adds the wait (72 h for `all`); a confirmation during the
     wait vetoes the restore (epoch); the witnesses refuse an early lift; after the wait the root lifts it.

Usage: python conformance/governance.py [path/to/heartd]
"""
import hashlib, json, re, subprocess, sys, time, uuid, urllib.request
sys.argv = sys.argv[:2]
import run  # noqa: E402
from run import EXTRA, TMP, Client, Daemon, test, until, results  # noqa: E402
from brain import (Site, Proxy, Device, start_cc, prepare, brain_toml, brain, signed, verifies, pub_of,  # noqa: E402
                   MONITOR, MODEL, LEASE_SEC, JOBS)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat  # noqa: E402
import importlib.util as _iu  # noqa: E402
_spec = _iu.spec_from_file_location("frost", str(MONITOR / "tools" / "frost.py"))
frost = _iu.module_from_spec(_spec)
_spec.loader.exec_module(frost)

CC_PORT, PROXY_PORT, PORT = 18794, 18799, EXTRA + 32
CC = f"http://127.0.0.1:{CC_PORT}"
OP = run.OP
SYSTEM = "org.example.pump-station"
WITNESS = MONITOR / "tools" / "witness.mjs"


class Root:
    """The root of authority: 9 shares, any 5 of which sign together (a new set each time)."""

    def __init__(self):
        self.key, self.shares, _ = frost.deal(5, 9)
        self.turn = 0

    def public(self):
        return run.b64(self.key)

    def sign_bytes(self, msg):
        sets = ([1, 2, 3, 4, 5], [5, 6, 7, 8, 9], [1, 3, 5, 7, 9], [2, 4, 6, 8, 9])
        who = sets[self.turn % len(sets)]
        self.turn += 1
        return run.b64(frost.ceremony({i: self.shares[i] for i in who}, self.key, msg))

    def sign(self, obj):
        """A restore: frost.signed_bytes gives "HEART-v1/restore", a zero byte, RFC 8785 JSON."""
        return self.sign_bytes(frost.signed_bytes(obj))


def cc_now():
    with urllib.request.urlopen(CC + "/__test/clock", timeout=5) as r:
        return time.time() + json.loads(r.read())["offsetSec"]


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def http_json(method, path, body=None):
    req = urllib.request.Request(CC + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    provider = prepare()
    root = Root()
    witnesses = [Ed25519PrivateKey.generate() for _ in range(3)]
    auth = {n: Ed25519PrivateKey.generate() for n in ("alpha", "beta", "gamma", "delta", "epsilon")}
    # The root's 9 key holders (HEART Command Center 1.0, Section 4.2 rule 2; Section 4.5 rule 1): three organisations,
    # two jurisdictions, no organisation with more than 3. Without them the Command Center uses no root.
    holders = [{"organisation": org, "jurisdiction": land, "account": f"root-holder{i + 1}@example.org"}
               for i, (org, land) in enumerate([("Org A", "CH")] * 3 + [("Org B", "DE")] * 3 + [("Org C", "DE")] * 3)]
    cc_root = {"key": root.public(), "k": 5, "n": 9, "witnesses": [pub_of(w) for w in witnesses], "minWitnesses": 2, "maxDishonest": 1,
               "holders": holders}
    authorities = [{"id": n, "key": pub_of(k), "scopes": ["all"]} for n, k in auth.items()]
    cc, ccseeds = start_cc(CC_PORT, "cc-governance.log", {"HEART_TEST_CC_ROOT": json.dumps(cc_root),
                                                          "HEART_TEST_CC_CUT_AUTHORITIES": json.dumps(authorities)})
    keys = {j: pub_of(k) for j, k in ccseeds.items()}
    proxy = Proxy(PROXY_PORT, CC)
    wcfg = []
    for i, w in enumerate(witnesses):
        kf, cf = TMP / f"witness{i}.key", TMP / f"witness{i}.json"
        kf.write_text(run.b64(w.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())))
        cf.write_text(json.dumps({"commandCenter": CC, "key": str(kf), "state": str(TMP / f"witness{i}.state"),
                                  "pins": {"root": root.public(), "authorities": authorities, "commandCenter": {"cut": keys["cut"]}}}))
        wcfg.append(cf)
    d = None

    def witness(i):
        """One stateful witness: `node witness.mjs sign <config>`; with the test clock moved, the same step on that clock."""
        with urllib.request.urlopen(CC + "/__test/clock", timeout=5) as r:
            offset = json.loads(r.read())["offsetSec"]
        if offset == 0:
            return subprocess.run(["node", str(WITNESS), "sign", str(wcfg[i])], capture_output=True, text=True)
        script = f"""
            import {{ readFileSync }} from "node:fs";
            import {{ witnessOnce, loadState, saveState }} from {json.dumps(str(WITNESS))};
            const cfg = JSON.parse(readFileSync({json.dumps(str(wcfg[i]))}, "utf8"));
            const out = await witnessOnce({{ url: cfg.commandCenter, seed: readFileSync(cfg.key, "utf8").trim(), state: loadState(cfg.state),
              pins: cfg.pins, now: Date.now() + {offset * 1000} }});
            if (out.problems.length) {{ console.error("Refused to countersign:\\n  " + out.problems.join("\\n  ")); process.exit(1); }}
            saveState(cfg.state, out.state);
            console.log(`Countersigned the head at size ${{out.signed.head.size}}`);"""
        return subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)

    def witness_all(n=3):
        for i in range(n):
            r = witness(i)
            # The Command Center's per-address limits (30 POSTs and 300 GETs a minute, fixed one-minute windows) answer
            # 429, on the signature's POST or on any GET the witness makes first: wait out the window and try again.
            for _ in range(2):
                if not re.search(r": 429\b", r.stderr + r.stdout):
                    break
                time.sleep(61)
                r = witness(i)
            assert r.returncode == 0 and "Countersigned" in r.stdout, r.stderr + r.stdout

    def certificate(purpose, key=None, hours=23, signer=None, for_list=None, prefix="certificate"):
        now = cc_now()
        c = {"serial": str(uuid.uuid4()), "key": key or keys[purpose], "for": for_list or [purpose], "scopes": ["all"],
             "holder": "test Command Center", "notBefore": iso(now - 60), "notAfter": iso(now - 60 + hours * 3600), "root": root.public()}
        msg = signed(prefix, c) if prefix else run.jcs(c).encode()   # certificates have no type member: typed bytes by hand
        sig = run.b64(signer.sign(msg)) if signer else root.sign_bytes(msg)
        return {"certificate": c, "signature": sig}

    def reaching_id(key, system=SYSTEM):
        """A cut ID whose bucket on this device is below 100: step 1 of a broad cut reaches it (API Standard 7.4
        rule 9.8). The Command Center here writes no rollout steps, so a device obeys a broad cut at step 1 only."""
        k = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        while True:
            i = str(uuid.uuid4())
            h = hashlib.sha256(b"HEART-v1/bucket\0" + k + i.encode() + b"\0" + system.encode()).digest()
            if int.from_bytes(h[:4], "big") % 10000 < 100:
                return i

    def wide_cut(name, reason, scope="all", confirms=None, key=None):
        now = cc_now()
        s = {"type": "cut", "id": reaching_id(key or auth[name]), "kind": "brain-off", "scope": scope, "at": iso(now), "by": "cut-authority",
             "key": pub_of(key or auth[name]), "reason": reason, "broadcast": {"notAfter": iso(now + 6 * 86400)}}
        if confirms:
            s["confirms"] = confirms
        return {"signal": s, "signature": run.b64((key or auth[name]).sign(signed("cut", s)))}

    def restore(cut, epoch, wait_h, scope="all", review="Wrongful cut: the model was fine; reviewed and published."):
        now = cc_now()
        r = {"type": "restore", "id": str(uuid.uuid4()), "cut": cut, "scope": scope, "at": iso(now), "notBefore": iso(now + wait_h * 3600),
             "notAfter": iso(now + wait_h * 3600 + 2 * 86400), "epoch": epoch, "review": sha(review)}
        return {"restore": r, "signature": root.sign(r)}

    def cut_ids(c):
        return {x["id"]: x for x in brain(c)["cuts"]}

    try:
        dev = Device()
        owner = Site(CC).login("owner@example.com", device=dev)
        hello = dev.join(owner)
        assert hello["keys"] == keys, "the hello reply gives the five keys"
        d = Daemon("governance", port=PORT, tls=False)
        card = json.loads((d.dir / "card.json").read_text())
        # The root's certificates for its witnesses travel with the root pin (API Standard 7.4 rule 16). The device pins
        # the root's key, not its key holders: they are the Command Center's setting.
        wcerts = [certificate("witness", key=pub_of(w), hours=364 * 24) for w in witnesses]
        card["brain"] = {"root": {**{k: v for k, v in cc_root.items() if k != "holders"}, "witnessCertificates": wcerts}, "cutAuthorities": [{**a, "by": "cut-authority"} for a in authorities],
                         "brainlessService": "keeps the tank level between its limits by its own rules"}
        (d.dir / "card.json").write_text(json.dumps(card))
        (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + brain_toml(d, proxy.url, dev, keys))
        state = {"witness_certs": wcerts}

        # Rules: CC-4.2.7, CC-6.1.3
        @test("Root: certificates are for one job, at most 24 hours (a witness's a year), signed by the root as certificates, and logged; anything else is refused")
        def _():
            for bad, why in ((certificate("lease", signer=Ed25519PrivateKey.generate()), "not the root"),
                             (certificate("lease", hours=25), "longer than 24 hours"),
                             (certificate("lease", for_list=["lease", "cut"]), "two jobs"),
                             (certificate("lease", prefix=None), "an untyped signature"),
                             (certificate("lease", prefix="restore"), "signed as a restore")):
                s, b = http_json("POST", "/cc/v1/root/certificate", bad)
                assert s == 403, (why, s, b)
            state["serials"] = {}
            for p in JOBS:
                s, b = http_json("POST", "/cc/v1/root/certificate", certificate(p))
                assert s == 201, (p, s, b)
                state["serials"][p] = b["serial"]
            # Under a root, a witness signs heads only with a root certificate for the job witness (at most a year).
            assert http_json("POST", "/cc/v1/root/certificate", certificate("witness", key=pub_of(witnesses[0]), hours=366 * 24))[0] == 403, "longer than a year"
            for wc in state["witness_certs"]:
                s, b = http_json("POST", "/cc/v1/root/certificate", wc)
                assert s == 201, ("witness", s, b)
            s, r = http_json("GET", "/cc/v1/root")
            assert r["root"]["key"] == root.public() and r["quorum"] == 3 and len(r["certificates"]) == 8 and len(r["authorities"]) == 5, r
            assert [(h["organisation"], h["jurisdiction"]) for h in r["holders"]] == [(h["organisation"], h["jurisdiction"]) for h in holders], r["holders"]
            assert "refused" not in r and "@" not in json.dumps(r["holders"]), "the root names its 9 holders; their accounts are not published"
            assert sorted(r["witnesses"]) == sorted(pub_of(w) for w in witnesses), r["witnesses"]
            s, log = http_json("GET", "/cc/v1/log?limit=1000")
            assert sum(x["entry"]["kind"] == "certificate" for x in log["items"]) == 8, "every certificate is in the log"

        d.start(PORT)
        c = Client(PORT, tls=False)
        leased = lambda: brain(c)["state"] == "leased"  # noqa: E731

        # Rules: CC-3.2, CC-6.2.7
        @test("Root: the device accepts a lease only with a certificate in a head the witness quorum signed (all 3 of 3; 2 are not enough)")
        def _():
            until(lambda: len(proxy.renewals) >= 2, 15)
            assert all("lease" not in r["reply"] for r in proxy.renewals), "no lease before a witnessed head holds the certificate"
            witness_all(2)
            n = len(proxy.renewals)
            until(lambda: len(proxy.renewals) >= n + 2, 15)
            assert brain(c)["state"] == "brainless" and "lease" not in proxy.renewals[-1]["reply"], "two witnesses are not a quorum"
            witness_all()
            until(leased, 20)
            w = proxy.last(lambda x: x["reply"] and x["reply"].get("lease"))["reply"]["lease"]
            assert w["certificate"]["certificate"]["for"] == ["lease"] and w["lease"]["scope"] == "all", w
            assert len(w["certificate"]["log"]["head"]["witnesses"]) == 3
            assert verifies("lease", w["lease"], w["signature"], keys["lease"])
            s, card2, _r = c.call("GET", "/heart/v1/card", auth=OP)
            assert card2["data"]["brain"]["root"]["key"] == root.public(), "the device pinned the root"
            state["lease_wrapper"] = w

        # Rules: API-7.4.10.2, Part6-6.2.8, Part6-6.2.12, CC-4.3.1
        @test("Any one cut authority cuts alone: its wide cut reaches the device only with its log inclusion, and the device checks that authority's own signature")
        def _():
            stranger = Ed25519PrivateKey.generate()
            s, m, _r = c.call("POST", "/heart/v1/brain/signal", wide_cut("alpha", "Stranger", key=stranger))
            assert s == 403, ("a key no one pinned", s, m)
            forged = wide_cut("alpha", "Forged")
            forged["signal"]["reason"] = "Changed after signing"
            assert c.call("POST", "/heart/v1/brain/signal", forged)[0] == 403
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("alpha", "Model misbehaving everywhere (test)"))
            assert s == 202 and b["stage"] == "unconfirmed", (s, b)
            state["first"] = b["cut"]
            n = len(proxy.renewals)
            until(lambda: len(proxy.renewals) >= n + 1, LEASE_SEC)
            assert all(not x["reply"]["cuts"] for x in proxy.renewals[n:]), "not sent before a witnessed head holds it"
            witness_all()
            bb = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), LEASE_SEC)
            assert bb["why"] == "brain-off", bb
            cut = cut_ids(c)[state["first"]]
            assert cut["by"] == "cut-authority" and cut["scope"] == "all" and not cut.get("provisional"), cut
            w = proxy.last(lambda x: x["reply"] and x["reply"].get("cuts"))["reply"]["cuts"][0]
            assert w["log"]["entry"]["kind"] == "cut" and w["log"]["entry"]["signal"]["id"] == state["first"], w

        # Rules: CC-4.3.3, CC-4.6.4
        @test("Limits: an authority with an unconfirmed wide cut in force cannot pull another, and a stranger cannot cut")
        def _():
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("alpha", "Second", scope="use:explain"))
            assert s == 409, (s, b)
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("alpha", "Stranger", key=Ed25519PrivateKey.generate()))
            assert s == 403, (s, b)
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("alpha", "Confirm self", confirms=state["first"]))
            assert s == 409, ("the puller cannot confirm its own cut", s, b)

        # Rules: Part6-6.2.12, CC-4.3.3, CC-4.4.2, CC-4.6.6
        @test("A wrongful unconfirmed cut is lifted by a root restore after an hour, its puller suspended, and the device takes the brain back only with the witnessed restore and lift entries")
        def _():
            bad = restore(state["first"], 0, 1)
            bad["signature"] = run.b64(Ed25519PrivateKey.generate().sign(frost.signed_bytes(bad["restore"])))
            assert http_json("POST", "/cc/v1/restore", bad)[0] == 403, "a restore not signed by the root"
            untyped = restore(state["first"], 0, 1)
            untyped["signature"] = root.sign_bytes(run.jcs(untyped["restore"]).encode())
            assert http_json("POST", "/cc/v1/restore", untyped)[0] == 403, "an untyped root signature"
            s, b = http_json("POST", "/cc/v1/restore", restore(state["first"], 0, 1))
            assert s == 202 and b["status"] == "restore-logged", (s, b)
            time.sleep(6)
            assert brain(c)["state"] == "brainless", "no Lift until the witnesses countersign the restore and its lift entry"
            witness_all()
            # An hour later (the Command Center's test clock) the lift entry is logged, and the witnesses countersign.
            # The Command Center's clock stays an hour on; the device's moves with it first, so its leases are not
            # dated ahead and the heads it is shown stay fresh on its trusted time (API Standard 7.4 rule 10.6).
            urllib.request.urlopen(urllib.request.Request(CC + "/__test/advance?sec=3700", method="POST"), timeout=5)
            d.skip(3700)
            http_json("GET", "/cc/v1/log/head")
            witness_all()
            until(lambda: state["first"] not in cut_ids(c), LEASE_SEC)
            # The lift logged, the puller's wide scopes are suspended.
            s, rr = http_json("GET", "/cc/v1/root")
            assert [a for a in rr["authorities"] if a["id"] == "alpha"][0]["suspended"] is True, rr["authorities"]
            assert http_json("POST", "/cc/v1/cut", wide_cut("alpha", "Again"))[0] == 403, "a suspended authority cannot cut widely"
            L = proxy.last(lambda x: x["reply"] and x["reply"].get("lifts"))["reply"]["lifts"][0]
            assert L["lift"]["by"] == "root" and L["restore"]["liftLog"]["entry"]["kind"] == "lift", L
            assert L["restore"]["liftLog"]["index"] > L["restore"]["log"]["index"]
            until(leased, LEASE_SEC)

        @test("A revoked certificate is refused: the renewal reply carries the revocation, and the device refuses a lease under it even when signed with the lease key")
        def _():
            op = Site(CC).login("op@example.com")
            serial = state["serials"]["lease"]
            s, r = op.approve(f"/commandcenter/certificates/{serial}/revoke")
            assert s == 200 and r["status"] == "done", (s, r)
            witness_all()
            old = state["lease_wrapper"]

            def inject(body, reply):   # the lease the Command Center would have sent, under the revoked certificate
                if not reply.get("revocations"):
                    return reply
                lease = {**old["lease"], "lease": str(uuid.uuid4()), "nonce": body["nonce"], "cutEpoch": body["cutEpoch"],
                         "issuedAt": iso(time.time() - 1), "expiresAt": iso(time.time() + LEASE_SEC)}
                return {**reply, "lease": {**old, "lease": lease, "signature": run.b64(ccseeds["lease"].sign(signed("lease", lease)))}}
            proxy.rewrite = inject
            try:
                got = until(lambda: proxy.last(lambda x: x["reply"] and x["reply"].get("revocations")), LEASE_SEC + 5)
                assert any(x["entry"]["serial"] == serial for x in got["reply"]["revocations"]), got["reply"]["revocations"]
                until(lambda: brain(c)["state"] == "brainless", LEASE_SEC + 10)
                log = (d.dir / "log.txt").read_text(errors="replace")
                assert "revoked" in log, log[-1500:]
            finally:
                proxy.rewrite = None
            s, b = http_json("POST", "/cc/v1/root/certificate", certificate("lease"))
            assert s == 201, (s, b)
            witness_all()
            until(leased, LEASE_SEC)

        # Rules: API-7.4.10.2, API-7.4.10.3, Part6-6.2.12, CC-4.6.4, CC-4.6.5, CC-6.2.7
        @test("At the device: a wide cut whose head lacks the witness quorum, or has a bad witness signature, is provisional; its logged version upgrades it in place; a second unlogged wide cut is refused")
        def _():
            proxy.block = True
            try:
                w = wide_cut("delta", "Seen in the field (test)")
                s, b = http_json("POST", "/cc/v1/cut", w)
                assert s == 202, (s, b)
                witness_all()
                s, head = http_json("GET", "/cc/v1/log/head")
                head = {k: head[k] for k in ("type", "size", "root", "at", "witnesses")}
                s, proof = http_json("GET", f"/cc/v1/log/proof?index={b['index']}&size={head['size']}")
                log = {"entry": proof["entry"], "index": b["index"], "path": proof["path"], "head": head}
                short = {**w, "log": {**log, "head": {**head, "witnesses": head["witnesses"][:2]}}}
                s, m, _r = c.call("POST", "/heart/v1/brain/signal", short)
                assert s == 200, (s, m)
                cut = cut_ids(c)[w["signal"]["id"]]
                assert cut.get("provisional") is True, ("2 of 3 witnesses: provisional, it lapses in 24 h", cut)
                epoch = brain(c)["cutEpoch"]
                spoiled = json.loads(json.dumps(log))
                spoiled["head"]["witnesses"][2]["signature"] = run.b64(Ed25519PrivateKey.generate().sign(b"x"))
                s, m, _r = c.call("POST", "/heart/v1/brain/signal", {**w, "log": spoiled})
                assert s == 200 and cut_ids(c)[w["signal"]["id"]].get("provisional") is True, "a bad witness signature does not count"
                again = wide_cut("delta", "Another, unlogged")
                s, m, _r = c.call("POST", "/heart/v1/brain/signal", again)
                assert s == 409, ("a second unlogged wide cut from one signer, while its first is unlogged", s, m)
                s, m, _r = c.call("POST", "/heart/v1/brain/signal", {**w, "log": log})
                assert s == 200, (s, m)
                assert not cut_ids(c)[w["signal"]["id"]].get("provisional") and brain(c)["cutEpoch"] == epoch, "upgraded in place, epoch unchanged"
                state["delta"] = w["signal"]["id"]
            finally:
                proxy.block = False
            # The root's restore waits an hour, on the Command Center's clock and the device's (rule 14).
            s, b = http_json("POST", "/cc/v1/restore", restore(state["delta"], 0, 1))
            assert s == 202, (s, b)
            witness_all()
            urllib.request.urlopen(urllib.request.Request(CC + "/__test/advance?sec=3700", method="POST"), timeout=5)
            d.skip(3700)
            http_json("GET", "/cc/v1/log/head")
            witness_all()
            until(lambda: state["delta"] not in cut_ids(c), LEASE_SEC)
            until(leased, LEASE_SEC)

        # Rules: CC-4.3.2, CC-4.3.3, CC-4.3.5, CC-4.4.4, CC-4.4.5, CC-6.2.3
        @test("Two stages: one other authority's confirmation adds the wait (72 h for all); a veto during the wait voids the restore; the witnesses refuse an early lift; after the wait the root lifts it")
        def _():
            e0 = brain(c)["cutEpoch"]
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("beta", "Coordinated attack seen (test)"))
            assert s == 202, (s, b)
            cut = b["cut"]
            assert http_json("POST", "/cc/v1/cut", wide_cut("beta", "Confirm self", confirms=cut))[0] == 409, "the puller cannot confirm itself"
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("gamma", "Confirmed", confirms=cut))
            assert s == 200 and b["stage"] == "confirmed" and b["epoch"] == 1, ("one confirmation is enough (D6)", s, b)
            assert http_json("POST", "/cc/v1/cut", wide_cut("gamma", "Again", confirms=cut))[0] == 409, "one confirmation per authority"
            witness_all()
            until(lambda: cut in cut_ids(c), LEASE_SEC)
            assert http_json("POST", "/cc/v1/restore", restore(cut, 0, 72))[0] == 409, "a restore for the epoch before the confirmation"
            r = restore(cut, 1, 72)
            r["restore"].pop("review")
            r["signature"] = root.sign(r["restore"])
            assert http_json("POST", "/cc/v1/restore", r)[0] == 400, "a review is needed"
            for hours in (1, 24):
                assert http_json("POST", "/cc/v1/restore", restore(cut, 1, hours))[0] == 409, f"a wait of {hours} h is too short for all"
            R = restore(cut, 1, 72)
            assert http_json("POST", "/cc/v1/restore", R)[0] == 202
            s, b = http_json("POST", "/cc/v1/cut", wide_cut("epsilon", "Veto", confirms=cut))
            assert b["epoch"] == 2, ("a confirmation during the wait raises the epoch", s, b)
            assert http_json("POST", "/cc/v1/restore", R)[0] == 409, "the restore replayed after the veto"
            R2 = restore(cut, 2, 72, review="The attack was contained; reviewed and published.")
            assert http_json("POST", "/cc/v1/restore", R2)[0] == 202
            witness_all()
            time.sleep(6)
            assert brain(c)["state"] == "brainless" and cut in cut_ids(c), "waiting: no Lift"
            # The reference witness refuses a log that lifts the cut before its restore's notBefore.
            check = subprocess.run(["node", "--input-type=module", "-e", f"""
                import {{ review, newLedger }} from {json.dumps(str(WITNESS))};
                const items = (await (await fetch('{CC}/cc/v1/log?limit=1000')).json()).items;
                const entries = items.map((x) => x.entry);
                const pins = JSON.parse({json.dumps(json.dumps({"root": root.public(), "authorities": authorities, "commandCenter": {"cut": keys["cut"]}}))});
                const early = {{ kind: 'lift', at: entries[entries.length - 1].at, cut: '{cut}', restore: '{R2["restore"]["id"]}' }};
                console.log(JSON.stringify(review(newLedger(), [...entries, early], 0, pins, Date.now()).problems));"""], capture_output=True, text=True)
            assert "notBefore" in check.stdout, check.stdout + check.stderr
            # 72 hours later (the Command Center's test clock) the lift entry is logged, and the witnesses countersign.
            urllib.request.urlopen(urllib.request.Request(CC + "/__test/advance?sec=259300", method="POST"), timeout=5)
            http_json("GET", "/cc/v1/log/head")
            s, log = http_json("GET", "/cc/v1/log?limit=1000")
            assert any(x["entry"]["kind"] == "lift" and x["entry"].get("restore") == R2["restore"]["id"] for x in log["items"])
            witness_all()
            until(lambda: cut not in cut_ids(c), LEASE_SEC + 10)
            L = proxy.last(lambda x: x["reply"] and any(l["lift"]["cut"] == cut for l in x["reply"].get("lifts", [])))
            L = next(l for l in L["reply"]["lifts"] if l["lift"]["cut"] == cut)
            assert L["lift"]["epoch"] == 2 and L["restore"]["restore"]["epoch"] == 2, L["lift"]
            assert brain(c)["cutEpoch"] == e0 + 3, ("the cut and each confirmation raised the device's cut epoch", e0, brain(c)["cutEpoch"])
            # The witnessed heads of that Lift are dated 72 hours ahead (the Command Center's test clock), and they raised
            # the device's time floor (API Standard 7.4 rule 16). With the test clock set back, the Command Center
            # offers leases under certificates that end before that floor: the device refuses them, whatever its wall
            # clock says, so nobody can date an object back into an ended certificate.
            urllib.request.urlopen(urllib.request.Request(CC + "/__test/advance?sec=-259300", method="POST"), timeout=5)
            n = len(proxy.renewals)
            until(lambda: any(r["reply"] and r["reply"].get("lease") for r in proxy.renewals[n:]), LEASE_SEC + 10)
            time.sleep(1)
            assert brain(c)["state"] != "leased", "a lease under a certificate that ended before the time floor"
            s, ev, _r = c.call("GET", "/heart/v1/rhythm?limit=500", auth=run.OP)
            assert any("A lease was refused" in json.dumps(e) for e in ev["items"]), "the refusal is recorded"
    finally:
        if d:
            d.stop()
        if cc.poll() is None:
            cc.kill()
        provider.shutdown()
        proxy.server.shutdown()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "governance-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
