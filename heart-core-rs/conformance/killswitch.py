#!/usr/bin/env python3
"""End-to-end test of the brain switch under hostile conditions (API Standard 7.4; HEART Warden 1.0).

The real heartd gets its brain from a small Command Center written here from the wire contract alone (it signs
leases, cuts and lifts with five separate keys and the "HEART-v1/<type>\\0" prefix). Then:
  1. a lease echoes the renewal's fresh nonce and cut epoch, and the brain is leased (P6-LEASE-FENCE);
  2. a lease for an old epoch, or with a nonce the device never sent, is refused (P6-LEASE-FENCE);
  3. cuts dated a year ago (the Command Center's) and a year ahead (a cut authority's) are both obeyed: no clock
     decides a cut (P6-CUT-NOTIME);
  4. a cut sticks: fresh leases keep coming and change nothing; a restart forgets nothing (P6-CUT-STICKS);
  5. the Command Center's lift of its own cut waits for the owner, who approves it with a passkey; the
     owner's own cut is lifted only by the owner's key (P6-LIFT-AUTHORITY);
  6. an old saved state put back after a cut, or a deleted state, keeps the brain cut (state-rollback), and the
     Command Center's lift key alone waits for the owner (P6-STATE-ROLLBACK);
  7. with a software Warden: the power file beats only while the AI may have power, and the gate opens within
     300 ms in each of five failures, each repeated (P6-WARDEN-HEARTBEAT): heartd frozen (SIGSTOP); heartd killed
     (SIGKILL); heartd's main loop hung (one of the Warden's input files, the controller's MRC input, is swapped
     for a named pipe with no writer: reading it blocks the loop, which holds the Core's lock, until the test
     writes to it); a failed write of the Warden's sealed store (its directory made read-only, as a full or
     failed disk would; heartd then cuts hard, writes "0" and keeps the Warden's own cut until its Lift); and an
     unwritable power output (the power file made read-only: the beat stops changing, so the gate opens, the
     machine's light turns red and the brain's status shows the alarm, until the Warden's own cut is lifted).
     The worst case of each is recorded in the results;
  8. the AI-off control latches across a restart of heartd, in the Warden's sealed store (P6-WARDEN-MEMORY);
  9. a complete Lift waits an hour on heartd's monotonic clock (202 with coolingSec; the renewal shows
     it), one party alone never lifts; a drill is the Command Center's marked cut, kept and shown as any other, and
     its salt Lift is held the same hour as a real cut's; a lease policy ends at most 30 days after its approval, and
     once one was seen a lease without it is refused, and so is drill: true (P6-LIFT-COOLING, P6-LIFT-TWO-KEYS,
     P6-DRILL-HIDDEN, P6-DRILL-TIME, P6-DEADMAN).

heartd's clocks are moved ahead with libfaketime (Daemon.stepped), so an hour takes a moment.

Usage: python conformance/killswitch.py [path/to/heartd] [--trials N]
  --trials N   trials of each heartbeat failure (default 10; the paper run uses 100)
"""
import hashlib, http.server, json, os, shutil, signal, stat, sys, threading, time, uuid
TRIALS = 10
if "--trials" in sys.argv:
    i = sys.argv.index("--trials")
    TRIALS = int(sys.argv[i + 1])
    del sys.argv[i:i + 2]
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, Client, Daemon, test, until, valid, results, confirm  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

CC_PORT, PORT, PORT_W = EXTRA + 40, EXTRA + 41, EXTRA + 42
CC = f"http://127.0.0.1:{CC_PORT}"
# The operator's token lasts as long as a 100-trial run with heartd's clocks moved ahead (run.OP lasts an hour).
OP = run.OP = run.token("operator", "private", run.ALL, exp=90 * 86400)
run.OP2 = run.token("second-operator", "private", run.ALL, exp=90 * 86400)
HOUR = 3600
DEVICE = "pump-7"
MODEL = {"id": "test-model", "version": "1.0"}


def keypair():
    k = Ed25519PrivateKey.generate()
    return k, run.b64(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def signed(kind, obj):
    return b"HEART-v1/" + kind.encode() + b"\0" + run.jcs(obj).encode()


def stamp(offset_sec=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + offset_sec))


class FakeCC:
    """A Command Center per the wire contract: separate keys, typed signatures, nonce and epoch echo."""

    def __init__(self):
        self.k = {job: keypair() for job in ("lease", "cut", "lift", "answer", "decision")}
        # A cut authority pinned on the device (not one of the Command Center's keys).
        self.auth = keypair()
        self.plan = {"lease": True, "cuts": [], "lifts": [], "epoch": None, "nonce": None, "policy": None}
        self.renewals = []
        self.issued = []
        self.system = None

    def keys(self):
        return {job: pub for job, (_k, pub) in self.k.items()}

    def sign(self, job, kind, obj):
        return run.b64(self.k[job][0].sign(signed(kind, obj)))

    def lease(self, renewal):
        lease = {"type": "lease", "system": renewal["system"], "lease": str(uuid.uuid4()),
                 "nonce": self.plan["nonce"] or renewal["nonce"],
                 "cutEpoch": renewal["cutEpoch"] if self.plan["epoch"] is None else self.plan["epoch"],
                 "models": [MODEL], "uses": ["explain"], "issuedAt": stamp(), "expiresAt": stamp(30)}
        if self.plan["policy"]:
            lease["policy"] = self.plan["policy"]
        self.issued.append((lease["lease"], bool(self.plan["policy"])))
        if renewal.get("warden"):
            lease["warden"] = renewal["warden"]["status"]["warden"]
        return {"lease": lease, "signature": self.sign("lease", "lease", lease)}

    def cut(self, at_offset=0, key="cut", scope=None, kind="brain-off", owner_key=None, **extra):
        s = {"type": "cut", "id": str(uuid.uuid4()), "kind": kind, "scope": scope or f"device:{self.system}",
             "system": self.system, "at": stamp(at_offset), "reason": "test", **extra}
        if key == "authority":
            owner_key = self.auth[0]
        sig = run.b64(owner_key.sign(signed("cut", s))) if owner_key else self.sign(key, "cut", s)
        return {"signal": s, "signature": sig}

    def lift(self, cut_id, scope, by="command-center", owner_key=None, **extra):
        l = {"type": "lift", "id": str(uuid.uuid4()), "cut": cut_id, "scope": scope, "epoch": 0, "by": by, "at": stamp(), **extra}
        sig = run.b64(owner_key.sign(signed("lift", l))) if owner_key else self.sign("lift", "lift", l)
        return {"lift": l, "signature": sig}

    def handler(cc):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path.endswith("/lease"):
                    cc.renewals.append(body)
                    reply = {"cuts": cc.plan["cuts"], "lifts": cc.plan["lifts"]}
                    cc.plan["cuts"], cc.plan["lifts"] = [], []
                    if cc.plan["lease"]:
                        reply["lease"] = cc.lease(body)
                    data = json.dumps(reply).encode()
                    self.send_response(200)
                else:
                    data = b'{"title":"not here"}'
                    self.send_response(404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        return H


def configure(d, cc, owner_pub, warden=False):
    card = json.loads((d.dir / "card.json").read_text())
    cc.system = card["system"]["id"]
    card.setdefault("brain", {})["cutAuthorities"] = [{"id": "owner", "key": owner_pub, "by": "owner"},
                                                      {"id": "independent", "key": cc.auth[1], "by": "cut-authority", "scopes": ["all"]}]
    (d.dir / "card.json").write_text(json.dumps(card))
    (d.dir / "device.key").write_text("device-key-for-tests")
    toml = (d.dir / "heartd.toml").read_text() + f'''
[brain]
command_center = "{CC}"
device_id = "{DEVICE}"
device_key_file = "{d.dir / 'device.key'}"
allow_loopback_http = true
max_lease_sec = 30
models = [{{id = "{MODEL['id']}"}}]
uses = ["explain"]
[brain.keys]
''' + "".join(f'{job} = "{pub}"\n' for job, pub in cc.keys().items())
    if warden:
        toml += f'''
[warden]
class = "KS-2"
key_file = "{d.dir / 'warden.key'}"
max_lease_sec = 60
watchdog_sec = 5
button_file = "{d.dir / 'ai-off'}"
power_file = "{d.dir / 'ai-power'}"
mrc_file = "{d.dir / 'mrc'}"
light_file = "{d.dir / 'light'}"
store_file = "{d.dir / 'wstore' / 'warden.store'}"
'''
        (d.dir / "wstore").mkdir(exist_ok=True)
        (d.dir / "mrc").write_text("0")
    (d.dir / "heartd.toml").write_text(toml)


def brain(c):
    s, m, _r = c.call("GET", "/heart/v1/brain", auth=OP)
    assert s == 200, (s, m)
    valid("brain", m["data"])
    return m["data"]


def main():
    import subprocess
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(run.TMP / "key.pem"),
                    "-out", str(run.TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    cc = FakeCC()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", CC_PORT), cc.handler())
    threading.Thread(target=server.serve_forever, daemon=True).start()
    owner_key, owner_pub = keypair()
    d = Daemon("killswitch", port=PORT, tls=False)
    configure(d, cc, owner_pub)
    d.stepped().start(PORT)
    c = Client(PORT, tls=False)
    w = None
    try:
        @test("Kill switch: a lease echoes the renewal's fresh nonce and cut epoch, and the brain is leased (P6-LEASE-FENCE)")
        def _():
            until(lambda: brain(c)["state"] == "leased", 15)
            r = cc.renewals[-1]
            assert r["type"] == "renewal" and len(r["nonce"]) >= 22 and r["cutEpoch"] == 0 and r["cuts"] == [], r
            assert len({x["nonce"] for x in cc.renewals}) == len(cc.renewals), "every renewal has a new nonce"

        @test("Kill switch: a lease for another cut epoch, or with a nonce the device never sent, is refused (P6-LEASE-FENCE)")
        def _():
            n = len(cc.renewals)
            cc.plan["epoch"] = 7
            until(lambda: len(cc.renewals) >= n + 2, 30)
            cc.plan["epoch"], cc.plan["nonce"] = None, "AAAAAAAAAAAAAAAAAAAAAA"
            until(lambda: len(cc.renewals) >= n + 4, 30)
            cc.plan["nonce"] = None
            log = (d.dir / "log.txt").read_text(errors="replace")
            assert "earlier cut epoch" in log and "nonce" in log, log[-1500:]

        @test("Kill switch: cuts dated a year ago and a year ahead are both obeyed: no clock decides a cut (P6-CUT-NOTIME)")
        def _():
            # Without a root each signer has one cut per 30 days: the Command Center's, a cut authority's.
            for offset, key in ((-365 * 86400, "cut"), (365 * 86400, "authority")):
                cut = cc.cut(at_offset=offset, key=key)
                s, m, _r = c.call("POST", "/heart/v1/brain/signal", cut)
                assert s == 200, (offset, s, m)
                assert brain(c)["state"] == "brainless"
            ids = {x["id"] for x in brain(c)["cuts"]}
            assert len(ids) == 2 and brain(c)["cutEpoch"] == 2, brain(c)
            s, m, _r = c.call("POST", "/heart/v1/brain/signal", cut)
            assert s == 200 and brain(c)["cutEpoch"] == 2, "a repeat changes nothing"
            CUTS["notime"] = list(ids)

        # Rules: Part6-6.2.2
        @test("Kill switch: a cut sticks: fresh leases keep coming and change nothing; a restart forgets nothing (P6-CUT-STICKS)")
        def _():
            n = len(cc.renewals)
            until(lambda: len(cc.renewals) >= n + 2, 60)   # two renewals take about 27 s on an idle machine
            b = brain(c)
            assert b["state"] == "brainless" and b["why"] == "brain-off", b
            assert {x["id"] for x in cc.renewals[-1]["cuts"]} == set(CUTS["notime"]), "the renewal tells the Command Center"
            shutil.copy(d.dir / "state.json", d.dir / "state-old.json")
            d.stop()
            d.start(PORT)
            until(lambda: brain(c)["cutEpoch"] == 2, 15)
            time.sleep(6)
            assert brain(c)["state"] == "brainless", "still cut after a restart, with leases arriving"

        @test("Kill switch: the Command Center's lift waits for the owner, who approves it with a passkey; the owner's own cut needs the owner's key (P6-LIFT-AUTHORITY)")
        def _():
            scope = f"device:{cc.system}"
            first, second = CUTS["notime"]
            lift = cc.lift(first, scope)
            s, a, _r = c.call("POST", "/heart/v1/brain/lift", lift, OP)
            s, m, _r = confirm(c, (s, a, _r))
            assert s == 200 and m["data"]["result"] == {"coolingSec": 3600}, (s, m)
            # Complete, it waits out its hour on the device's monotonic clock (rule 13.1).
            assert first in {x["id"] for x in brain(c)["cuts"]}, "held for its cooling-off"
            d.skip(HOUR)
            until(lambda: first not in {x["id"] for x in brain(c)["cuts"]}, 10)
            # A lift signed with the cut key (another job) is refused.
            bad = cc.lift(second, scope)
            bad["signature"] = cc.sign("cut", "lift", bad["lift"])
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", bad, OP)
            assert s == 403, (s, e)
            s, a, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(second, scope), OP)
            assert confirm(c, (s, a, _r))[0] == 200
            d.skip(HOUR)
            until(lambda: second not in {x["id"] for x in brain(c)["cuts"]}, 10)
            # The owner's own cut: on this physical system lifted by the owner in person (the owner's key signs
            # the Lift, and the owner approves it with a passkey); the Command Center cannot.
            cut = cc.cut(owner_key=owner_key)
            assert c.call("POST", "/heart/v1/brain/signal", cut)[0] == 200
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(cut["signal"]["id"], scope), OP)
            assert s in (202, 403), ("the Command Center may not lift the owner's cut alone", s, e)
            if s == 202:
                c.call("POST", f"/heart/v1/actions/{e['data']['id']}/decision", {"decision": "cancel"}, OP)
            s, a, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(cut["signal"]["id"], scope, by="owner", owner_key=owner_key), OP)
            assert s == 202, ("a physical system: the owner's key alone waits for the owner in person", s, a)
            s, m, _r = confirm(c, (s, a, _r))
            assert s == 200 and brain(c)["cuts"] == [], (s, m)
            until(lambda: brain(c)["state"] == "leased", 30)

        @test("Kill switch: an old saved state put back, or a deleted state, keeps the brain cut; the lift key alone waits for the owner (P6-STATE-ROLLBACK)")
        def _():
            # The owner's cut (the Command Center already used its one cut in 30 days).
            assert c.call("POST", "/heart/v1/brain/signal", cc.cut(owner_key=owner_key))[0] == 200
            until(lambda: (d.dir / "state.gen").exists(), 10)
            time.sleep(1.5)
            d.stop()
            shutil.copy(d.dir / "state-old.json", d.dir / "state.json")
            d.start(PORT)
            until(lambda: brain(c)["state"] == "brainless", 15)
            b = brain(c)
            rolled = [x for x in b["cuts"] if x["by"] == "self" and x.get("why") == "state-rollback"]
            assert rolled, b
            time.sleep(6)
            assert brain(c)["state"] == "brainless", "leases keep coming; the rollback cut stays"
            # The cuts it may stand for are unknown: the Command Center's lift key alone waits for the owner.
            s, a, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(rolled[0]["id"], f"device:{cc.system}"), OP)
            assert s == 202, (s, a)
            c.call("POST", f"/heart/v1/actions/{a['data']['id']}/decision", {"decision": "cancel"}, OP)
            # A deleted state, with its generation kept, is a rollback too, never a fresh device.
            d.stop()
            (d.dir / "state.json").unlink()
            d.start(PORT)
            until(lambda: brain(c)["state"] == "brainless", 15)
            b = brain(c)
            assert [x for x in b["cuts"] if x.get("why") == "state-rollback"], b

        # Rules: Part6-6.2.4, W-4.1, W-4.4, W-4.5
        @test("Kill switch: the Warden's heartbeat beats only while the AI may have power, and the gate opens within 300 ms when heartd is frozen, killed, hung, or cannot write its store or its power output; an unwritable output turns the light red and the status shows the alarm (P6-WARDEN-HEARTBEAT)")
        def _():
            nonlocal w
            w = Daemon("killswitch-warden", port=PORT_W, tls=False)
            configure(w, cc, owner_pub, warden=True)
            w.stepped().start(PORT_W)
            cw = Client(PORT_W, tls=False)
            until(lambda: brain(cw)["state"] == "leased", 20)
            power, mrc, store_dir, light = w.dir / "ai-power", w.dir / "mrc", w.dir / "wstore", w.dir / "light"
            seen = {"v": None, "t": time.monotonic()}

            def gate():   # the gate: closed only while the value keeps changing, never on "0"
                try:
                    v = power.read_text()
                except OSError:
                    v = ""
                if v != seen["v"]:
                    seen["v"], seen["t"] = v, time.monotonic()
                return v.strip() not in ("", "0") and time.monotonic() - seen["t"] < 0.25
            until(lambda: gate(), 5)
            for _ in range(10):
                assert gate() or (time.sleep(0.05) or gate()), "beats while leased"
                time.sleep(0.05)

            def opens():   # how long the gate takes to open, from now
                t0 = time.monotonic()
                while gate() and time.monotonic() - t0 < 3:
                    time.sleep(0.005)
                return time.monotonic() - t0

            def ready():
                until(lambda: brain(cw)["state"] == "leased" and gate(), 30)
                until(lambda: light.read_text().strip() == "green" and brain(cw)["warden"]["light"] == "green", 5)

            def unblock():   # a writer for the pipe the loop waits on; then a plain file again
                fd = os.open(mrc, os.O_WRONLY)
                mrc.unlink()
                mrc.write_text("0")
                os.write(fd, b"0\n")
                os.close(fd)

            def lift_own_cut():   # the Warden's own cut: the Command Center's lift key and the owner's passkey
                own = until(lambda: [x for x in brain(cw)["cuts"] if x["by"] == "self"], 5)
                for x in own:
                    s, m, _r = confirm(cw, cw.call("POST", "/heart/v1/brain/lift", cc.lift(x["id"], x["scope"]), OP))
                    assert s == 200, (s, m)
                # Held an hour on the Core's and the Warden's monotonic clocks (rule 13.1).
                w.skip(HOUR)
                until(lambda: not [x for x in brain(cw)["cuts"] if x["by"] == "self"], 10)

            modes = {}
            for mode in ("SIGSTOP", "SIGKILL", "hang", "store-write", "power-write"):
                times = []
                for _trial in range(TRIALS):
                    ready()
                    if mode == "SIGSTOP":
                        w.proc.send_signal(signal.SIGSTOP)
                        times.append(opens())
                        w.proc.send_signal(signal.SIGCONT)
                        time.sleep(0.3)
                    elif mode == "SIGKILL":
                        w.proc.send_signal(signal.SIGKILL)
                        times.append(opens())
                        w.proc.wait()
                        w.start(PORT_W)
                    elif mode == "hang":
                        mrc.unlink()
                        os.mkfifo(mrc)
                        times.append(opens())
                        assert w.proc.poll() is None, "hung, not dead"
                        unblock()
                        time.sleep(0.3)
                    elif mode == "power-write":
                        power.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
                        try:
                            times.append(opens())
                            until(lambda: light.read_text().strip() == "red", 5)
                            b = brain(cw)
                            assert b["state"] == "brainless" and b["warden"]["light"] == "red" and not b["warden"]["power"], b
                        finally:
                            power.chmod(0o644)
                        time.sleep(0.3)
                        # (a read may land between the truncate and the write of a beat: read again)
                        until(lambda: power.read_text().strip() == "0", 2)
                        assert not brain(cw)["warden"]["power"], "the Warden's own cut stays"
                        assert light.read_text().strip() == "red"
                        lift_own_cut()
                    else:
                        store_dir.chmod(stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
                        times.append(opens())
                        try:
                            until(lambda: power.read_text().strip() == "0", 2)   # the next beat writes it
                        finally:
                            store_dir.chmod(0o755)
                        time.sleep(0.3)
                        until(lambda: power.read_text().strip() == "0", 2)
                        assert brain(cw)["state"] == "brainless" and not brain(cw)["warden"]["power"], "the Warden's own cut stays"
                        lift_own_cut()
                times.sort()
                modes[mode] = {"trials": len(times), "median": round(times[len(times) // 2] * 1000), "max": round(times[-1] * 1000)}
            ready()
            RESULT["heartbeat"] = modes
            RESULT["gate_open_ms"] = modes["SIGSTOP"]
            # The gate here opens after 250 ms without a new beat, or at once on "0"; the budget is 300 ms.
            worst = {m: v["max"] for m, v in modes.items()}
            assert max(worst.values()) <= 300, f"the gate opened too late: {worst} ms"

        # Rules: Part6-6.2.4, W-6.1.4, W-10.1
        @test("Kill switch: the AI-off control latches across a restart, in the Warden's sealed store (P6-WARDEN-MEMORY)")
        def _():
            cw = Client(PORT_W, tls=False)
            (w.dir / "ai-off").write_text("1")
            until(lambda: brain(cw)["state"] == "brainless", 10)
            (w.dir / "ai-off").write_text("0")
            until(lambda: (w.dir / "wstore" / "warden.store").exists(), 10)
            time.sleep(0.5)
            w.stop()
            w.start(PORT_W)
            time.sleep(8)
            b = brain(cw)
            assert b["state"] == "brainless" and b["warden"]["state"] != "on-lease", b
            assert (w.dir / "ai-power").read_text().strip() == "0"
            # A tampered store is tamper: the AI stays without power.
            w.stop()
            store = json.loads((w.dir / "wstore" / "warden.store").read_text())
            store["store"]["button"] = False
            (w.dir / "wstore" / "warden.store").write_text(json.dumps(store))
            w.start(PORT_W)
            until(lambda: brain(cw)["warden"]["state"] == "tampered", 15)

        # Rules: API-7.4.9.7, API-7.4.13.1, API-7.4.3.5, API-7.4.15
        @test("Kill switch: a drill is the Command Center's marked cut, kept and shown as any other, and its salt Lift is held an hour like any Lift; a lease policy ends at most 30 days after its approval, and once one was seen a lease without it, and drill: true, are refused (P6-DRILL-HIDDEN, P6-DRILL-TIME, P6-DEADMAN)")
        def _():
            scope = f"device:{cc.system}"
            d.skip(31 * 86400)   # the Command Center's one cut in 30 days comes back (rule 10.5)
            mine = lambda: [r for r in cc.renewals if "warden" not in r]   # noqa: E731  (the Warden daemon renews too)
            renewal = until(lambda: mine() and mine()[-1], 40)
            assert renewal.get("protocol") == 3 and set(renewal["caps"]) == {"day", "month", "year"}, renewal
            salt = os.urandom(32)
            mark = run.b64(hashlib.sha256(b"HEART-v1/drill\0" + salt).digest())
            drill = cc.cut(mark=mark)
            assert c.call("POST", "/heart/v1/brain/signal", drill)[0] == 200
            held = {x["id"]: x for x in brain(c)["cuts"]}
            x = held[drill["signal"]["id"]]
            assert x["by"] == "command-center" and "drill" not in json.dumps(x) and "mark" not in x, x
            # A wrong salt is refused; the drill's own needs no owner, and is held the hour of every Lift (rule
            # 13.1), so the time without a brain tells a drill from a real cut nothing (rule 9.7).
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(drill["signal"]["id"], scope, drill=run.b64(os.urandom(32))), OP)
            assert s == 403, (s, e)
            s, m, _r = c.call("POST", "/heart/v1/brain/lift", cc.lift(drill["signal"]["id"], scope, drill=run.b64(salt)), OP)
            assert s == 202 and m["coolingSec"] == 3600, (s, m)
            assert drill["signal"]["id"] in {x["id"] for x in brain(c)["cuts"]}, "held, not lifted"
            d.skip(HOUR)
            until(lambda: drill["signal"]["id"] not in {x["id"] for x in brain(c)["cuts"]}, 30)
            # A lease policy: approved a day ago on the device's clock, ending in 29 days. The device holds cuts, so
            # the lease is taken but not used; its saved state shows that a policy was seen (rule 3.5).
            def saved():
                try:
                    return json.loads((d.dir / "state.json").read_text())["brain"]["cuts"]
                except (OSError, ValueError, KeyError):
                    return {}
            cc.plan["policy"] = {"id": str(uuid.uuid4()), "approvedAt": stamp(d.skipped - 86400), "expiresAt": stamp(d.skipped + 29 * 86400)}
            until(lambda: saved().get("policy_seen") is True, 60)
            # From now on drill: true is refused, and so is a lease without policy.
            s, e, _r = c.call("POST", "/heart/v1/brain/signal", cc.cut(drill=True))
            assert s == 403, (s, e)
            log = d.dir / "log.txt"
            cc.plan["policy"] = None
            until(lambda: "A lease without policy, after one with it" in log.read_text(errors="replace"), 60)
            # A policy that ends more than 30 days after its approval: refused too.
            cc.plan["policy"] = {"id": str(uuid.uuid4()), "approvedAt": stamp(d.skipped - 86400), "expiresAt": stamp(d.skipped + 30 * 86400)}
            until(lambda: "not within 30 days after its approvedAt" in log.read_text(errors="replace"), 60)
            cc.plan["policy"] = None
    finally:
        d.stop()
        if w:
            w.stop()
        server.shutdown()
    passed = sum(r["passed"] for r in results)
    out = {"passed": passed, "total": len(results), "tests": results, "measured": RESULT}
    (run.ROOT / "conformance" / "killswitch-results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


CUTS, RESULT = {}, {}

if __name__ == "__main__":
    main()
