#!/usr/bin/env python3
"""End-to-end test of the kill switch in hardware: the software Warden (HEART Warden 1.0).

The real heartd, with a [warden] (class KS-2), gets its brain from the real Command Center code (heart-monitor,
run locally on Node with an in-memory database) through a recording proxy. Its [brain.keys] come from the Command
Center's hello reply. The Warden's inputs and its output are local files, as GPIO pins would be on a board. Then:
  1. the owner pins the Warden with a passkey (no lease before); the lease names the Warden and carries the nonce of
     its signed status, and only then does the AI get power;
  2. the Command Center keeps the Warden status rules: the renewal's nonce is the status's, the counter must rise
     (a replayed status is refused), a status that does not verify is refused, and no status means no lease;
  3. a fire drill set by the owner on the Command Center cuts for real, is measured by the Warden, and is published;
  4. the AI-off control cuts; its latch is the Warden's own cut (ai-off): a reset alone restores nothing, its Lift
     needs the Command Center's lift key and the owner's passkey at the device, which the Warden checks itself;
  5. the cut-only receiver carries a signed Cut (typed, the Command Center's cut key), and nothing else; its Lift
     needs the owner and the operator on the Command Center, then the owner's passkey at the device;
  6. the Command Center shows, without device data, how many devices are brainless and why;
  7. tamper cuts the power at once, and the Command Center then trips it and withholds its leases;
  8. the model loader: the runtime key file exists only while the Warden holds the lease and the measured model file
     has the hash the lease names, and goes at once at a cut;
  9. a pinned Command Center key changes only by a statement its old key signed, approved by the owner's passkey,
     which the Warden checks itself;
 10. junk-signed cuts sent by anyone to the tokenless signal endpoint are refused and counted per source in the
     Warden's signed status (forged), and never put it into tamper; on a second device, the Command Center answers 20 or
     more forgeries within an hour with an alert to the owner and the operators, never a cut, a hold or a tripwire;
 11. on a KS-3 machine, the mission's area and the position are inputs of the Warden: where the mission names an area,
     leaving it or losing the position is the Warden's own cut; the machine's light shows it (green, amber, red);
 12. after auto mode, heartd uploads its offline audit signed with its identity key, naming the offline-ended cut; the
     Command Center lifts that cut without a person only with this audit and the Warden's signed lastCut naming it.

Usage: python conformance/warden.py [path/to/heartd]
Needs: node, and the heartpaper folder beside heart-core-rs (for heart-monitor).
"""
import contextlib, hashlib, json, sys, time, urllib.request, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
import brain as brain_mod  # noqa: E402
from run import EXTRA, Client, Daemon, test, until, results, confirm  # noqa: E402
from brain import (Site, Proxy, Device, start_cc, prepare, brain_toml, brain, owner_lift, signed, verifies, iso,  # noqa: E402
                   LEASE_SEC, MODEL)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

CC_PORT, PROXY_PORT, PORT, PORT2, PORT3 = 18792, 18798, EXTRA + 31, EXTRA + 38, EXTRA + 39
CC = f"http://127.0.0.1:{CC_PORT}"
OP = run.OP
SYSTEM, SYSTEM2, SYSTEM3 = "org.example.pump-station", "org.example.pump-forged", "org.example.pump-rover"
WEIGHTS = b"local model weights, for the loader test\n"
WEIGHTS_SHA = hashlib.sha256(WEIGHTS).hexdigest()


def get(path):
    with urllib.request.urlopen(CC + path, timeout=5) as r:
        return json.loads(r.read())


def renew(dev, body):
    """A renewal sent straight to the Command Center with the device's key: (status, reply)."""
    req = urllib.request.Request(f"{CC}/cc/v1/devices/{dev.id}/lease", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {dev.key}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@contextlib.contextmanager
def as_system(system):
    """The shared helpers (tokens, presence digests) speak to a daemon whose Card names another system."""
    saved = (run.SYSTEM, run.OP, run.OP2, brain_mod.OP)
    run.SYSTEM = system
    run.OP = brain_mod.OP = run.token("operator", "private", run.ALL, aud=system)
    run.OP2 = run.token("second-operator", "private", run.ALL, aud=system)
    try:
        yield run.OP
    finally:
        run.SYSTEM, run.OP, run.OP2, brain_mod.OP = saved


def warden_daemon(name, port, dev, keys, url, system=None, cls="KS-2", brain_extra="", warden_extra="", rover=False):
    """A heartd with a software Warden (KS-2 unless said) whose inputs and output are local files; not started. (daemon, files)"""
    d = Daemon(name, port=port, tls=False)
    if system:
        card = json.loads((d.dir / "card.json").read_text())
        card["system"]["id"] = system
        (d.dir / "card.json").write_text(json.dumps(card))
    f = {n: d.dir / n for n in ("ai-off", "reset", "tamper", "service", "cut-radio.json", "mrc", "ai-power", "model.bin", "runtime.key",
                                "area", "position", "light")}
    for x in f.values():
        if x.exists():
            x.unlink()
    f["model.bin"].write_bytes(WEIGHTS)
    if rover:   # KS-3: the mission's area and the position in, the machine's light out
        warden_extra += f'\nmission_area_file = "{f["area"]}"\nposition_file = "{f["position"]}"\nlight_file = "{f["light"]}"'
    toml = (d.dir / "heartd.toml").read_text() + brain_toml(d, url, dev, keys, "max_lease_sec = 60\n" + brain_extra) + f'''
[warden]
class = "{cls}"
key_file = "{d.dir / 'warden.key'}"
max_lease_sec = 60
mrc_sec = 3
soft_sec = 2
watchdog_sec = 5
button_file = "{f['ai-off']}"
reset_file = "{f['reset']}"
tamper_file = "{f['tamper']}"
service_file = "{f['service']}"
receiver_file = "{f['cut-radio.json']}"
mrc_file = "{f['mrc']}"
power_file = "{f['ai-power']}"
{warden_extra}

[brain.local_model]
id = "{MODEL['id']}"
version = "{MODEL['version']}"
file = "{f['model.bin']}"
key_file = "{f['runtime.key']}"
'''
    (d.dir / "heartd.toml").write_text(toml)
    return d, f


def main():
    provider = prepare()
    # The blessed model runs on the device: the lease names it with local: true and its file's SHA-256.
    cc, ccseeds = start_cc(CC_PORT, "cc-warden.log", {"HEART_TEST_CC_MODELS": json.dumps(
        [{**MODEL, "local": True, "sha256": WEIGHTS_SHA, "uses": ["explain", "serve"]}])})
    proxy = Proxy(PROXY_PORT, CC)
    d, extra = None, []
    try:
        dev = Device(ks_class="KS-2")
        owner = Site(CC).login("owner@example.com", device=dev)
        hello = dev.join(owner)
        keys = hello["keys"]
        d, f = warden_daemon("warden", PORT, dev, keys, proxy.url)
        d.start(PORT)
        c = Client(PORT, tls=False)
        people = {}

        def person(name):   # one browser per person: a second login would enrol a second passkey
            if name not in people:
                people[name] = Site(CC).login(f"{name}@example.com")
            return people[name]
        leased = lambda: (lambda x: x if x["state"] == "leased" and x["warden"]["power"] else None)(brain(c))  # noqa: E731

        # Rules: W-3.8, W-5.2, W-5.3, W-11.1, W-11.2, W-15.1, W-8.4, W-6.2.8
        @test("Warden: the owner pins it with a passkey; the lease names the Warden and carries its status's nonce; the AI gets power only then; the signed status carries caps, held and scratch")
        def _():
            until(lambda: proxy.renewals, 10)
            time.sleep(1)
            assert all("lease" not in r["reply"] for r in proxy.renewals), "no lease before the owner pins the Warden"
            assert brain(c)["state"] == "brainless" and (not f["ai-power"].exists() or f["ai-power"].read_text().strip() == "0")
            s, r = owner.approve(f"/commandcenter/device/{dev.id}/warden")
            assert s == 200 and r["status"] == "done", (s, r)
            b = until(leased, LEASE_SEC)
            assert b["warden"]["class"] == "KS-2" and b["warden"]["state"] == "on-lease", b
            r = proxy.last(lambda x: x["reply"] and x["reply"].get("lease"))
            lease, status = r["reply"]["lease"]["lease"], r["body"]["warden"]["status"]
            assert lease["warden"] == status["warden"] == b["warden"]["key"] and lease["nonce"] == status["nonce"] == r["body"]["nonce"], r
            assert verifies("warden-status", status, r["body"]["warden"]["signature"], status["warden"]), "typed Warden status"
            # Protocol 3: the renewal says protocol 3; the signed status carries the device ring's counts, the held
            # Lifts, the drills ended by their salt, the scratch epoch and, while the AI may have power, the cut epoch
            # of the released scratch key (rules 9.7, 11.1, 13.1, 24).
            assert r["body"].get("protocol") == 3, r["body"]
            assert set(status.get("caps", {})) == {"day", "month", "year"} and status.get("held") == 0, status
            assert status.get("drills") == {"day": 0, "month": 0} and status.get("scratchEpoch") == 0, status
            until(lambda: f["ai-power"].exists() and f["ai-power"].read_text().strip() == "1", 3)
            until(lambda: any(((x["body"].get("warden") or {}).get("status") or {}).get("scratch") == x["body"]["warden"]["status"]["cutEpoch"]
                              for x in proxy.renewals[-3:]), LEASE_SEC + 10)
            s, card, _r = c.call("GET", "/heart/v1/card", auth=OP)
            assert card["data"]["brain"]["class"] == "KS-2"
            assert card["data"]["brain"]["warden"]["key"] == b["warden"]["key"]
            assert (d.dir / "warden.key").stat().st_mode & 0o777 == 0o600, "the Warden key file is private"

        # Rules: W-5.9.1, W-5.9.2, W-5.9.3, W-15.1
        @test("Warden: the runtime key file exists only while the Warden holds the lease and the model file has the hash the lease names")
        def _():
            until(leased, LEASE_SEC)
            until(lambda: f["runtime.key"].exists(), 5)
            assert len(f["runtime.key"].read_text().strip()) == 43 and f["runtime.key"].stat().st_mode & 0o777 == 0o600
            r = proxy.last(lambda x: x["reply"] and x["reply"].get("lease"))
            assert any(m.get("local") is True and m.get("sha256") == WEIGHTS_SHA for m in r["reply"]["lease"]["lease"]["models"]), r
            # The Warden reports the measured hash in its signed status.
            until(lambda: any((x["body"].get("warden") or {}).get("status", {}).get("model", {}).get("sha256") == WEIGHTS_SHA
                              for x in proxy.renewals), 70)
            # Another file: no key, and the Warden counts an error, never tamper.
            f["model.bin"].write_bytes(WEIGHTS + b"changed")
            until(lambda: not f["runtime.key"].exists(), 5)
            assert brain(c)["warden"]["state"] == "on-lease"
            f["model.bin"].write_bytes(WEIGHTS)
            until(lambda: f["runtime.key"].exists(), LEASE_SEC)

        # Rules: W-11.1, W-11.2, W-11.3, W-11.6
        @test("Warden: the Command Center keeps the status rules: nonce = the status's, a counter that does not rise is a replay, a forged status is refused, no status gets no lease")
        def _():
            with_w = [r for r in proxy.renewals if r["body"].get("warden")]
            counters = [r["body"]["warden"]["status"]["counter"] for r in with_w]
            assert counters == sorted(set(counters)), f"the counter rises strictly: {counters}"
            assert all(r["body"]["nonce"] == r["body"]["warden"]["status"]["nonce"] for r in with_w)
            last = json.loads(json.dumps(with_w[-1]["body"]))
            s, e = renew(dev, last)
            assert s == 409 and "replay" in json.dumps(e), ("a replayed status", s, e)
            s, e = renew(dev, {**last, "nonce": run.b64(uuid.uuid4().bytes)})
            assert s == 400, ("the renewal's nonce must be the status's", s, e)
            forged = json.loads(json.dumps(last))
            forged["warden"]["status"]["counter"] += 1000
            s, e = renew(dev, forged)
            assert s == 403, ("a status that does not verify", s, e)
            bare = {k: v for k, v in last.items() if k != "warden"}
            bare["nonce"] = run.b64(uuid.uuid4().bytes)
            s, r = renew(dev, bare)
            assert s == 200 and "lease" not in r, ("a pinned Warden without status gets no lease", s, r)
            n = len(proxy.renewals)
            until(lambda: len(proxy.renewals) > n, LEASE_SEC)
            r = proxy.renewals[n]
            assert r["status"] == 200 and r["reply"].get("lease") and r["body"]["warden"]["status"]["counter"] > last["warden"]["status"]["counter"], r
            assert leased(), "heartd's own next renewal, with a higher counter, still gets its lease"

        # Rules: W-11.5, Part6-6.2.11
        @test("Warden: tripwires count only the Warden-signed status: a host that reports floods of refused Proposals and rejected answers of its own trips nothing")
        def _():
            until(leased, LEASE_SEC)
            proxy.rewrite_body = lambda b: {**b, "refused": 1000, "rejected": 1000} if b.get("system") == SYSTEM else b
            n = len(proxy.renewals)
            flooded = lambda: [r for r in proxy.renewals[n:] if r["body"].get("refused") == 1000]  # noqa: E731
            try:
                until(lambda: len([r for r in flooded() if r["status"] == 200 and (r["reply"] or {}).get("lease")]) >= 2 or None, 2 * LEASE_SEC + 10)
            finally:
                proxy.rewrite_body = None
            for r in flooded():
                st = r["body"]["warden"]["status"]
                assert st["refused"] == 0 and st["rejected"] == 0, ("the Warden-signed counts are zero", st)
                assert not any(w.get("signal", {}).get("trip") for w in (r["reply"] or {}).get("cuts", [])), ("no tripwire cut", r["reply"])
            assert not any(x["entry"]["kind"] == "trip" for x in get("/cc/v1/log?limit=1000")["items"]), "no trip in the public log"
            b = brain(c)
            assert not any(k.get("why") == "tripwire" for k in b["cuts"]) and leased(), b

        # Rules: W-4.5, W-6.1.1, W-13.1, W-13.2, W-13.4
        @test("Warden: a fire drill set by the owner cuts for real, is measured by the Warden, and is published")
        def _():
            s, _h, body = owner.post(f"/commandcenter/device/{dev.id}/drill")
            assert s == 200 and "Fire drill set" in body, body[:300]
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), LEASE_SEC + 5)
            assert b["why"] == "drill" and b["cuts"] == [], ("a drill is not kept in the cut set", b)
            f["mrc"].write_text("1")
            until(lambda: f["ai-power"].read_text().strip() == "0", 5)
            f["mrc"].write_text("0")
            until(leased, LEASE_SEC)
            stats = until(lambda: (lambda x: x if x["drills"] >= 1 else None)(get("/cc/v1/drills")), LEASE_SEC)
            assert stats["failed"] == 0 and stats["worstMsToPowerOff"] is not None and stats["worstMsToPowerOff"] < 3500, stats

        # Rules: W-5.9.3, W-6.1.4, W-6.3.4
        @test("Warden: the AI-off control cuts; its own cut is lifted only with the lift key and the owner's passkey, which the Warden checks")
        def _():
            until(lambda: f["runtime.key"].exists(), LEASE_SEC)
            f["ai-off"].write_text("1")
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), 5)
            assert b["why"] == "warden-cut", b
            until(lambda: not f["runtime.key"].exists(), 2)
            until(lambda: f["ai-power"].read_text().strip() == "0", 6)
            f["ai-off"].write_text("0")
            time.sleep(7)
            assert brain(c)["state"] == "brainless", "releasing the control restores nothing"
            f["reset"].write_text("1")
            time.sleep(2)
            f["reset"].write_text("0")
            assert brain(c)["state"] == "brainless", "a reset alone restores nothing: the latch is a cut (ai-off)"
            # Its Lift: the Command Center's lift key, then the owner's passkey at the device, which the Warden checks itself.
            own = until(lambda: [x for x in brain(c)["cuts"] if x["by"] == "self" and x.get("why") == "ai-off"], 5)[0]
            until(lambda: any(own["id"] in [x["id"] for x in r["body"]["cuts"]] for r in proxy.renewals), LEASE_SEC + 10)
            s, r1 = owner.approve(f"/commandcenter/device/{dev.id}/lift", {"cut": own["id"], "review": "The AI-off control was pressed in a test; checked."})
            assert s == 200 and r1["status"] in ("open", "done"), (s, r1)
            if r1["status"] == "open":
                s, r2 = person("op").approve(f"/commandcenter/requests/{r1['request']}")
                assert s == 200 and r2["status"] == "done", (s, r2)
            owner_lift(c, owner, dev.id, own["id"])
            until(leased, LEASE_SEC)

        # Rules: W-6.1.3, API-7.4.21
        @test("Warden: the cut-only receiver carries a signed Cut and nothing else; its Lift needs the owner and the operator, then the owner's passkey at the device")
        def _():
            f["cut-radio.json"].write_text(json.dumps({"lease": {"system": "x"}, "signature": "x"}))
            until(lambda: f["cut-radio.json"].with_suffix(".done").exists(), 5)
            assert brain(c)["state"] == "leased", "a lease over the receiver is ignored"
            sig = {"type": "cut", "id": str(uuid.uuid4()), "kind": "brain-off", "scope": f"device:{SYSTEM}", "system": SYSTEM,
                   "at": iso(), "reason": "Cut over the radio", "by": "command-center"}
            f["cut-radio.json"].with_suffix(".done").unlink()
            f["cut-radio.json"].write_text(json.dumps({"signal": sig, "signature": run.b64(ccseeds["cut"].sign(run.jcs(sig).encode()))}))
            until(lambda: f["cut-radio.json"].with_suffix(".done").exists(), 5)
            time.sleep(0.5)
            assert brain(c)["state"] == "leased", "an untyped signature is refused (Q3)"
            f["cut-radio.json"].with_suffix(".done").unlink()
            f["cut-radio.json"].write_text(json.dumps({"signal": sig, "signature": run.b64(ccseeds["cut"].sign(signed("cut", sig)))}))
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), 5)
            assert b["why"] == "brain-off" and b["cuts"][0]["id"] == sig["id"], b
            until(lambda: f["ai-power"].read_text().strip() == "0", 6)
            until(lambda: any(sig["id"] in [x["id"] for x in r["body"]["cuts"]] for r in proxy.renewals), LEASE_SEC + 10)
            op = person("op")
            review = "Checked the radio log: a test transmission, not a real cut."
            s, r1 = owner.approve(f"/commandcenter/device/{dev.id}/lift", {"cut": sig["id"], "review": review})
            assert s == 200 and r1["status"] == "open" and r1["needs"] == ["owner", "operator"], (s, r1)
            s, r2 = op.approve(f"/commandcenter/requests/{r1['request']}")
            assert s == 200 and r2["status"] == "done", (s, r2)
            owner_lift(c, owner, dev.id, sig["id"])
            until(leased, LEASE_SEC)

        @test("Warden: the Command Center shows how many devices are brainless and why, without device data")
        def _():
            st = get("/cc/v1/sannata")
            assert st["devices"] >= 1 and st["leased"] >= 1 and set(st) >= {"brainless", "lease-ended", "owner-cut", "tripwire", "wide-cut"}, st
            assert dev.id not in json.dumps(st)

        # Rules: W-10.3
        @test("Warden: tamper cuts the power at once, and the Command Center then trips it (no lease while the tripwire stands)")
        def _():
            f["tamper"].write_text("enclosure")
            until(lambda: f["ai-power"].read_text().strip() == "0", 2)
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), 2)
            assert b["why"] == "warden-tamper" and b["warden"]["state"] == "tampered", b
            f["service"].write_text("inspected")
            time.sleep(0.5)
            f["service"].write_text("released")
            # At its next renewal the Command Center sees the tampered Warden and cuts it by tripwire (hard).
            until(lambda: any(x["entry"]["kind"] == "trip" and "tamper" in x["entry"].get("reason", "") for x in get("/cc/v1/log?limit=1000")["items"]), LEASE_SEC)
            # Without a root the device obeys one cut in 30 days from the Command Center's key (the receiver's test
            # used it): the Command Center keeps it brainless by withholding its leases while the tripwire stands.
            n = len(proxy.renewals)
            until(lambda: sum(1 for r in proxy.renewals[n:] if r["body"].get("system") == SYSTEM) >= 2, 2 * LEASE_SEC + 10)
            assert all("lease" not in (r["reply"] or {}) for r in proxy.renewals[n:] if r["body"].get("system") == SYSTEM), "no lease under the tripwire"
            time.sleep(6)
            assert brain(c)["state"] == "brainless", "after tamper the Command Center tripped it: a person must review it"
            assert not f["runtime.key"].exists(), "no runtime key after tamper"

        # Rules: W-3.9.1, W-3.9.2
        @test("Warden: a pinned key changes only by a statement its old key signed, approved by the owner's passkey; anything else is refused, never tamper")
        def _():
            new = Ed25519PrivateKey.generate()
            new_pub = run.b64(new.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
            pinned = brain(c)["commandCenter"]
            body_keys = {**pinned["keys"], "cut": new_pub}

            def statement(signer):
                r = {"type": "rotation", "purpose": "cut", "old": pinned["keys"]["cut"], "new": new_pub, "at": iso()}
                return {"rotation": r, "signature": run.b64(signer.sign(signed("rotation", r)))}
            forged = {"url": pinned["url"], "keys": body_keys, "rotations": [statement(Ed25519PrivateKey.generate())]}
            s, a, _r = confirm(c, c.call("PUT", "/heart/v1/brain/command-center", forged, OP))
            assert s == 403 or a["data"]["status"] == "failed", (s, a)
            b = brain(c)
            assert b["commandCenter"]["keys"]["cut"] == pinned["keys"]["cut"], b
            good = {"url": pinned["url"], "keys": body_keys, "rotations": [statement(ccseeds["cut"])]}
            s, a, _r = confirm(c, c.call("PUT", "/heart/v1/brain/command-center", good, OP))
            assert s == 200 and a["data"]["status"] == "succeeded", (s, a)
            b = brain(c)
            assert b["commandCenter"]["keys"]["cut"] == new_pub and b["commandCenter"]["url"] == pinned["url"], b
            assert not any(x.get("why") == "moving" for x in b["cuts"]), "a rotation is no move: no moving cut"
            # The new key cuts, on the Core and on the Warden.
            sig = {"type": "cut", "id": str(uuid.uuid4()), "kind": "brain-off", "scope": f"device:{SYSTEM}", "system": SYSTEM,
                   "at": iso(), "reason": "Cut with the rotated key", "by": "command-center"}
            n = len(b["cuts"])
            done = f["cut-radio.json"].with_suffix(".done")
            if done.exists():
                done.unlink()
            f["cut-radio.json"].write_text(json.dumps({"signal": sig, "signature": run.b64(new.sign(signed("cut", sig)))}))
            until(lambda: done.exists(), 5)
            b = until(lambda: (lambda x: x if len(x["cuts"]) == n + 1 else None)(brain(c)), 5)
            assert any(x["id"] == sig["id"] for x in b["cuts"]), b
        # Rules: W-10.1
        @test("Warden: 25 cuts with a junk signature under the pinned cut key, sent to the tokenless signal endpoint, are refused and counted per source in the signed status (totals that only rise), never as tamper; the Command Center alerts the owner and the operators and never cuts")
        def _():
            # A second device with its own Warden, with no tripwire in force yet (the first one's tamper tripped it).
            dev2 = Device(ks_class="KS-2")
            keys2 = dev2.join(owner)["keys"]
            d2, f2 = warden_daemon("warden-forged", PORT2, dev2, keys2, proxy.url, SYSTEM2)
            extra.append(d2)
            d2.start(PORT2)
            c2 = Client(PORT2, tls=False)
            op2 = run.token("operator", "private", run.ALL, aud=SYSTEM2)

            def brain2():
                s, m, _r = c2.call("GET", "/heart/v1/brain", auth=op2)
                assert s == 200, (s, m)
                return m["data"]
            mine = lambda x: (x["body"].get("warden") or {}).get("status", {}).get("warden") == key2[0]  # noqa: E731
            key2 = [None]
            until(lambda: brain2().get("warden", {}).get("key"), 10)
            key2[0] = brain2()["warden"]["key"]
            until(lambda: proxy.last(mine), LEASE_SEC)
            s, r = owner.approve(f"/commandcenter/device/{dev2.id}/warden")
            assert s == 200 and r["status"] == "done", (s, r)
            until(lambda: (lambda x: x if x["state"] == "leased" and x["warden"]["power"] else None)(brain2()), LEASE_SEC)
            assert not any(k.get("why") == "tripwire" for k in brain2()["cuts"]), "no tripwire in force before"
            n0 = len(proxy.renewals)
            r0 = until(lambda: next((x for x in proxy.renewals[n0:] if mine(x)), None), LEASE_SEC + 10)
            tamper0, forged0 = r0["body"]["warden"]["status"]["tamper"], r0["body"]["warden"]["status"]["forged"]["cut"]
            assert tamper0 == [] and r0["body"]["warden"]["status"]["state"] != "tampered", r0["body"]["warden"]["status"]
            refused = 0
            pinned_cut = brain2()["commandCenter"]["keys"]["cut"]
            def junk():
                sig = {"type": "cut", "id": str(uuid.uuid4()), "kind": "brain-off", "scope": f"device:{SYSTEM2}", "system": SYSTEM2,
                       "at": iso(), "reason": "junk", "key": pinned_cut}
                return {"signal": sig, "signature": run.b64(Ed25519PrivateKey.generate().sign(signed("cut", sig)))}
            # At most 10 switch messages a minute from one source (API Standard 7.4 rule 15): the 11th is 429 and
            # never judged, so 25 forgeries take three minutes.
            for i in range(25):
                if i and i % 10 == 0:
                    s, e, _r = c2.call("POST", "/heart/v1/brain/signal", junk())
                    assert s == 429, ("the 11th in a minute from one source", s, e)
                    time.sleep(61)
                s, e, _r = c2.call("POST", "/heart/v1/brain/signal", junk())
                assert s == 403, (i, s, e)
                refused += 1
            assert refused >= 20, refused
            n = len(proxy.renewals)
            counted = lambda x: mine(x) and x["body"]["warden"]["status"].get("forged", {}).get("cut", 0) >= forged0 + refused  # noqa: E731
            r = until(lambda: next((x for x in proxy.renewals[n:] if counted(x)), None), LEASE_SEC + 10)
            st = r["body"]["warden"]["status"]
            assert verifies("warden-status", st, r["body"]["warden"]["signature"], st["warden"]), "typed Warden status"
            assert st["tamper"] == tamper0 and st["state"] != "tampered", ("remote input never tampers", st)
            # The Command Center's answer is an alert, never a cut: the owner and the operators are emailed, the
            # Sannata page counts it, and the device stays leased with no tripwire and no `trip` log entry.
            def outbox():
                with urllib.request.urlopen(CC + "/__test/outbox", timeout=5) as rr:
                    return json.loads(rr.read())
            alerts = until(lambda: [m for m in outbox() if m["subject"].startswith("Forged signatures sent to")] or None, LEASE_SEC + 10)
            to = {m["to"] for m in alerts}
            assert owner.email in to and set(brain_mod.OPERATORS) <= to, (to, alerts)
            assert get("/cc/v1/sannata")["forgeryAlerts24h"] >= 1, get("/cc/v1/sannata")
            n = len(proxy.renewals)
            until(lambda: sum(1 for x in proxy.renewals[n:] if mine(x)) >= 2, 2 * LEASE_SEC + 10)
            b = brain2()
            assert b["state"] == "leased" and b["warden"]["power"], ("forgeries never cut", b)
            assert not any(k.get("why") == "tripwire" for k in b["cuts"]) and b["cuts"] == [], b
            assert not [x for x in get("/cc/v1/log?limit=1000")["items"] if x["entry"].get("kind") == "trip"
                        and "forged" in x["entry"].get("reason", "")], "no forgery tripwire in the log"
            assert not any(w for x in proxy.renewals if x["body"].get("system") == SYSTEM2 and x["reply"]
                           for w in x["reply"].get("cuts", [])), "the Command Center sent no cut"
            assert b["warden"]["state"] != "tampered", b["warden"]
            # A restart (API Standard 7.4 rule 24; HEART Warden 1.0, Section 8 rule 4): the Warden cannot count the
            # time it was off. Without a root it never has a trusted time to measure it by, so it erases the brain's
            # store at once: the scratch epoch rises before the brain gets power again, with no cut recorded.
            epochs = (st["scratchEpoch"], st["cutEpoch"])
            time.sleep(2)
            d2.stop()
            d2.start(PORT2)
            n = len(proxy.renewals)
            r = until(lambda: next((x for x in proxy.renewals[n:] if mine(x)), None), LEASE_SEC + 10)
            st = r["body"]["warden"]["status"]
            assert (st["scratchEpoch"], st["cutEpoch"]) == (epochs[0] + 1, epochs[1]), ("a restart erases the store", epochs, st)
            until(lambda: (lambda x: x if x["state"] == "leased" and x["warden"]["power"] else None)(brain2()), LEASE_SEC + 10)

        # A KS-3 machine (SYSTEM3): the mission's area and the position wired to its Warden, the machine's light, and
        # auto mode with the offline audit. Its own Command Center device, Card and passkey approvals.
        rover = {}

        def brain3():
            s, m, _r = rover["c"].call("GET", "/heart/v1/brain", auth=rover["op"])
            assert s == 200, (s, m)
            return m["data"]
        leased3 = lambda: (lambda x: x if x["state"] == "leased" and x["warden"]["power"] else None)(brain3())  # noqa: E731
        light3 = lambda: rover["f"]["light"].read_text().strip() if rover["f"]["light"].exists() else None  # noqa: E731

        def people_lift3(cut_id):
            """An own cut no signed evidence backs: the owner, the operator and a written review, then the owner's passkey at the device."""
            until(lambda: any(cut_id in [x["id"] for x in r["body"].get("cuts", [])] for r in proxy.renewals if r["body"].get("system") == SYSTEM3),
                  LEASE_SEC + 10)
            s, r1 = owner.approve(f"/commandcenter/device/{rover['dev'].id}/lift", {"cut": cut_id, "review": "Checked the machine on site; a test."})
            assert s == 200 and r1["status"] in ("open", "done"), (s, r1)
            if r1["status"] == "open":
                s, r2 = person("op").approve(f"/commandcenter/requests/{r1['request']}")
                assert s == 200 and r2["status"] == "done", (s, r2)
            with as_system(SYSTEM3):
                owner_lift(rover["c"], owner, rover["dev"].id, cut_id, wait=2 * LEASE_SEC)
            until(leased3, 2 * LEASE_SEC)

        def own3(why):
            return until(lambda: [x for x in brain3()["cuts"] if x["by"] == "self" and x.get("why") == why], 10)[0]

        # Rules: W-12.5, W-9.5.8, W-14.1
        @test("Warden KS-3: where the mission names an area, leaving it or losing the position is the Warden's own cut; the machine's light shows it")
        def _():
            dev3 = Device(ks_class="KS-3")
            keys3 = dev3.join(owner)["keys"]
            d3, f3 = warden_daemon("warden-ks3", PORT3, dev3, keys3, proxy.url, SYSTEM3, cls="KS-3", brain_extra="offline_max_sec = 120",
                                   warden_extra="offline_max_sec = 120", rover=True)
            extra.append(d3)
            f3["position"].write_text("ok")
            d3.start(PORT3)
            rover.update(dev=dev3, d=d3, f=f3, c=Client(PORT3, tls=False), op=run.token("operator", "private", run.ALL, aud=SYSTEM3))
            until(lambda: brain3().get("warden", {}).get("key"), 10)
            key3 = brain3()["warden"]["key"]
            until(lambda: proxy.last(lambda x: (x["body"].get("warden") or {}).get("status", {}).get("warden") == key3), LEASE_SEC)
            s, r = owner.approve(f"/commandcenter/device/{dev3.id}/warden")
            assert s == 200 and r["status"] == "done", (s, r)
            until(leased3, LEASE_SEC)
            assert brain3()["warden"]["class"] == "KS-3"
            until(lambda: light3() in ("green", "amber"), 3)
            # No area named: the position does not matter.
            f3["position"].write_text("lost")
            time.sleep(1)
            assert leased3() and light3() in ("green", "amber"), "the mission names no area"
            f3["position"].write_text("ok")
            f3["area"].write_text("in")
            time.sleep(1)
            assert leased3() and light3() in ("green", "amber"), "inside the area"
            # Leaving the area: the Warden's own controlled cut, and the light turns red.
            f3["area"].write_text("out")
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain3()), 5)
            cut = own3("self-cut")
            assert b["warden"]["state"] == "cut", b
            until(lambda: light3() == "red", 2)
            f3["mrc"].write_text("1")
            until(lambda: f3["ai-power"].read_text().strip() == "0", 5)
            f3["mrc"].write_text("0")
            f3["area"].write_text("in")
            people_lift3(cut["id"])
            until(lambda: light3() in ("green", "amber"), 3)
            # Losing the position inside a named area: the same.
            f3["position"].write_text("lost")
            until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain3()), 5)
            cut = own3("self-cut")
            until(lambda: light3() == "red", 2)
            f3["position"].write_text("ok")
            f3["area"].unlink()
            f3["mrc"].write_text("1")
            until(lambda: f3["ai-power"].read_text().strip() == "0", 5)
            f3["mrc"].write_text("0")
            people_lift3(cut["id"])
            until(lambda: light3() in ("green", "amber"), 3)

        def auto_episode(refuse):
            """The link goes while the AI is on lease, auto mode runs, the link comes back: the offline-ended cut and its audit."""
            dev3 = rover["dev"]
            proxy.refuse_audits = refuse
            n = len(proxy.audits)
            until(leased3, 2 * LEASE_SEC)
            proxy.cut_link = lambda path: dev3.id in path
            try:
                until(lambda: brain3()["state"] == "offline", 2 * LEASE_SEC)
                assert light3() in ("green", "amber"), "auto mode is no alarm"
            finally:
                proxy.cut_link = None
            until(lambda: (lambda x: x if x["state"] == "brainless" and x["why"] == "offline-ended" else None)(brain3()), 15)
            cut = own3("offline-ended")
            until(lambda: light3() == "red", 2)
            posted = until(lambda: next((a for a in proxy.audits[n:] if dev3.id in a["path"] and a["body"]["audit"].get("cut") == cut["id"]), None), 15)
            return cut, posted

        # Rules: API-7.4.19.5, CC-3.9, CC-4.4.7
        @test("Warden KS-3: without the device's signed offline audit, the Command Center never lifts the offline-ended cut by itself")
        def _():
            dev3 = rover["dev"]
            s, _h, body = owner.post(f"/commandcenter/device/{dev3.id}/brain", {"on": "1", "model": f"{MODEL['id']}@{MODEL['version']}", "use": ["explain"],
                                                                               "lease_sec": str(LEASE_SEC), "offline_sec": "120", "offline_use": ["explain"]})
            assert s == 200 and "Saved" in body, body[:300]
            with as_system(SYSTEM3) as op3:
                s, a, _r = confirm(rover["c"], rover["c"].call("PUT", "/heart/v1/brain/offline", {"enabled": True, "maxSec": 120}, op3))
            assert s == 200 and a["data"]["status"] == "succeeded", (s, a)
            until(lambda: proxy.last(lambda x: (x["reply"] or {}).get("lease", {}).get("lease", {}).get("system") == SYSTEM3
                                     and x["reply"]["lease"]["lease"].get("offline")), 2 * LEASE_SEC)
            # The device names its identity key at hello: the only key that signs its offline audit.
            s, jwks, _r = rover["c"].call("GET", "/.well-known/heart-jwks.json")
            s2, card, _r = rover["c"].call("GET", "/heart/v1/card", auth=rover["op"])
            kid = card["data"]["identity"]["kid"]
            rover["identity"] = next(k["x"] for k in jwks["keys"] if k.get("kid") == kid and k.get("crv") == "Ed25519")
            s, _h, body = owner.post(f"/v1/devices/{dev3.id}/hello", body={
                "claimHash": hashlib.sha256(f"heart-claim:{dev3.claim_code}".encode()).hexdigest(),
                "keyHash": hashlib.sha256(dev3.key.encode()).hexdigest(), "template": "heart/embeddedstandard/rust/v1.2611",
                "class": "KS-3", "identityKey": rover["identity"]})
            assert s in (200, 201), body
            cut, posted = auto_episode(refuse=True)
            assert posted["refused"], posted
            # The cut reaches the Command Center with the Warden's signed lastCut naming it; with no audit, it stays.
            mine = lambda x: x["body"].get("system") == SYSTEM3  # noqa: E731
            r = until(lambda: next((x for x in reversed(proxy.renewals) if mine(x) and cut["id"] in [k["id"] for k in x["body"].get("cuts", [])]
                                    and (x["body"]["warden"]["status"].get("lastCut") or {}).get("signal") == cut["id"]), None), 3 * LEASE_SEC)
            assert r["body"]["warden"]["status"]["lastCut"]["by"] == "self-cut", r["body"]["warden"]["status"]
            n = len(proxy.renewals)
            until(lambda: len([x for x in proxy.renewals[n:] if mine(x)]) >= 3, 4 * LEASE_SEC)
            b = brain3()
            assert b["state"] == "brainless" and any(k["id"] == cut["id"] for k in b["cuts"]), ("no audit: no lift without a person", b)
            assert not any(w["lift"]["cut"] == cut["id"] for x in proxy.renewals if mine(x) for w in (x["reply"] or {}).get("lifts", [])), \
                "no Lift from the Command Center without the audit"
            people_lift3(cut["id"])

        # Rules: API-7.4.19.5, CC-3.9, CC-4.4.7, W-12.4
        @test("Warden KS-3: after auto mode heartd uploads its offline audit, signed with its identity key and naming the offline-ended cut; the Command Center then signs that cut's Lift by itself, with no request for people")
        def _():
            cut, posted = auto_episode(refuse=False)
            assert not posted["refused"]
            a, sig = posted["body"]["audit"], posted["body"]["signature"]
            assert verifies("renewal-audit", a, sig, rover["identity"]), "signed with the identity key named at hello"
            assert a["system"] == SYSTEM3 and a["cut"] == cut["id"] and isinstance(a["entries"], list) and a["from"] <= a["to"], a
            assert any(a["lease"] == x["reply"]["lease"]["lease"]["lease"] for x in proxy.renewals
                       if x["body"].get("system") == SYSTEM3 and (x["reply"] or {}).get("lease")), "the lease auto mode ran under"
            # The Command Center lifts it by itself, on the audit and the Warden's signed lastCut naming it: its own Lift,
            # by command-center, with no request for people.
            lifted = lambda x: x["body"].get("system") == SYSTEM3 and any(  # noqa: E731
                w["lift"]["cut"] == cut["id"] and w["lift"]["by"] == "command-center" for w in (x["reply"] or {}).get("lifts", []))
            r = until(lambda: next((x for x in proxy.renewals if lifted(x)), None), 3 * LEASE_SEC)
            assert any((x["body"].get("warden") or {}).get("status", {}).get("lastCut", {}).get("signal") == cut["id"]
                       for x in proxy.renewals[:proxy.renewals.index(r) + 1] if x["body"].get("system") == SYSTEM3), "the Warden's signed lastCut named it"
            # This system keeps restoreNeedsOwner on: the owner's passkey at the device completes it (API Standard 7.4 rule 13).
            b = brain3()
            if b.get("restoreNeedsOwner"):
                with as_system(SYSTEM3):
                    owner_lift(rover["c"], owner, rover["dev"].id, cut["id"], wait=LEASE_SEC)
            until(leased3, 2 * LEASE_SEC)
            assert not any(k["id"] == cut["id"] for k in brain3()["cuts"])
            assert any((x["body"].get("warden") or {}).get("status", {}).get("lastCut", {}).get("signal") == cut["id"]
                       for x in proxy.renewals if x["body"].get("system") == SYSTEM3), "the Warden's signed lastCut named it"
            until(lambda: light3() in ("green", "amber"), 3)

    finally:
        for x in [d, *extra]:
            if x:
                x.stop()
        if cc.poll() is None:
            cc.kill()
        provider.shutdown()
        proxy.server.shutdown()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "warden-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
