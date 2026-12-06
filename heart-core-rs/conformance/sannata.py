#!/usr/bin/env python3
"""End-to-end test of the Sannata Syndrome on the device: a stolen cut key, or a rogue AI, pulls the switch of every
device at once (HEART Command Center 1.0, Section 4.6; API Standard 7.4 rules 9 to 16; Part 9 P6-SANNATA).

The real heartd gets its leases from the small Command Center of killswitch.py. The cut authorities, the threshold
root (a plain Ed25519 key: a FROST group signature is an ordinary Ed25519 signature), the three log witnesses and
the RFC 9162 log are made here, so every cut, confirmation, certificate and Lift is signed and logged by the test.
The device's clocks are stepped with libfaketime: both clocks together (24 hours, 30 days), or the wall clock alone,
so a day of the monotonic clock takes seconds. Four daemons:
  W  no root, a software Warden, the pump simulator and an adopted Playbook: the first steps of P6-SANNATA
     (autonomy-stop, a hard broadcast, the brainless service);
  R  a root pinned and six cut authorities: the limits a device holds per signer, provisional cuts, their lapse
     after 24 hours of the monotonic clock, and the Command Center's own cuts under a root;
  N  no root: the Command Center's cuts lapse after a day, one per cut key in 30 days on the monotonic clock;
  I  the system ID of a system with the brain module is at most 128 bytes.

Usage: python3 conformance/sannata.py [path/to/heartd]
Needs: libfaketime (the Debian or Ubuntu package libfaketime), or HEART_FAKETIME naming libfaketimeMT.so.1.
"""
import calendar, hashlib, http.server, json, os, socket, subprocess, sys, threading, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers: tokens, clients, daemons, schemas, the pump simulator
from run import EXTRA, Client, Daemon, test, until, results, confirm  # noqa: E402
import killswitch as ks  # noqa: E402  the Command Center from the wire contract, and its helpers
from killswitch import FakeCC, configure, keypair, signed, stamp  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

CC_PORT, PORT_W, PORT_R, PORT_N, PORT_I, MODBUS, DEPENDENCY = (EXTRA + n for n in range(50, 57))
ks.CC = f"http://127.0.0.1:{CC_PORT}"
# The clocks move up to two months ahead: the tokens last longer than that.
LONG = 120 * 86400
ks.OP = run.OP = run.token("operator", "private", run.ALL, exp=LONG)
run.OP2 = run.token("second-operator", "private", run.ALL, exp=LONG)
OP = run.OP
SYS = run.SYSTEM
OWNER = "acme"
HOUR, DAY = 3600, 86400
FLOW = "com.acme.pump.set_flow"
FAKETIME = os.environ.get("HEART_FAKETIME") or next(
    (p for p in ("/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1", "/usr/lib/aarch64-linux-gnu/faketime/libfaketimeMT.so.1",
                 "/usr/lib/faketime/libfaketimeMT.so.1", "/usr/local/lib/faketime/libfaketimeMT.so.1") if os.path.exists(p)), None)


def sign(key, kind, obj):
    return run.b64(key.sign(signed(kind, obj)))


def pub(key):
    return run.b64(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


# ---------------------------------------------------------------- the log, its witnesses and the root

def leaf(entry):
    return hashlib.sha256(b"\0" + run.jcs(entry).encode()).digest()


def node(left, right):
    return hashlib.sha256(b"\1" + left + right).digest()


def tree(leaves):
    """The RFC 9162 Merkle tree hash."""
    if not leaves:
        return hashlib.sha256(b"").digest()
    if len(leaves) == 1:
        return leaves[0]
    k = 1
    while k * 2 < len(leaves):
        k *= 2
    return node(tree(leaves[:k]), tree(leaves[k:]))


def path(m, leaves):
    """The RFC 9162 inclusion path of leaf m, from the leaf up."""
    if len(leaves) <= 1:
        return []
    k = 1
    while k * 2 < len(leaves):
        k *= 2
    if m < k:
        return path(m, leaves[:k]) + [tree(leaves[k:])]
    return path(m - k, leaves[k:]) + [tree(leaves[:k])]


class Root:
    """The threshold root, its three witnesses and the public log they countersign."""

    def __init__(self):
        self.key = keypair()[0]
        self.witnesses = [keypair()[0] for _ in range(3)]
        self.entries = [{"kind": "policy", "at": stamp(), "n": i} for i in range(3)]
        # How far the clocks of the daemon under test are ahead, in seconds: a proof counts only under a head at
        # most an hour old on the device's trusted time (API Standard 7.4 rule 10.6), so heads are dated by it.
        self.ahead = 0

    def pins(self):
        certs = []
        for w in self.witnesses:
            c = {"serial": str(uuid.uuid4()), "key": pub(w), "for": ["witness"], "scopes": ["all"], "holder": "test witness",
                 "notBefore": stamp(-100 * DAY), "notAfter": stamp(200 * DAY), "root": pub(self.key)}
            certs.append({"certificate": c, "signature": sign(self.key, "certificate", c)})
        return {"key": pub(self.key), "k": 5, "n": 9, "witnesses": [pub(w) for w in self.witnesses], "minWitnesses": 2,
                "maxDishonest": 1, "witnessCertificates": certs}

    def proof(self, entry, at=None):
        """Appends `entry` and proves it under a head every witness signs (3 of 3 is the quorum here), dated `at`."""
        self.entries.append(entry)
        leaves = [leaf(e) for e in self.entries]
        head = {"type": "head", "size": len(leaves), "root": tree(leaves).hex(), "at": at or stamp(self.ahead)}
        head["witnesses"] = [{"key": pub(w), "signature": sign(w, "head", head)} for w in self.witnesses]
        return {"entry": entry, "index": len(leaves) - 1, "path": [h.hex() for h in path(len(leaves) - 1, leaves)], "head": head}

    def logged(self, w):
        """The logged version of a cut or a confirmation: the same signal and signature, with its inclusion."""
        kind = "confirm" if "confirms" in w["signal"] else "cut"
        return {**w, "log": self.proof({"kind": kind, "at": w["signal"]["at"], "signal": w["signal"], "signature": w["signature"]})}

    def lift_logged(self, w):
        """A Lift with its liftLog: the inclusion of {kind: "lift", at, cut, lift} (API Standard 7.4 rule 10.6)."""
        return {**w, "liftLog": self.proof({"kind": "lift", "at": w["lift"]["at"], "cut": w["lift"]["cut"], "lift": w["lift"]})}

    def stepped(self, w, key, step=3, minutes=None):
        """A logged broad cut with its step proof (API Standard 7.4 rule 9.8): a rollout entry for `step`, dated
        `minutes` after the head of the cut's own log (30 for step 2, 60 for step 3 by default). A cut not yet logged
        is logged under a head `minutes` in the past, so the rollout's head is now on the device's clock, as when the
        step really comes later: a rollout head dated ahead would raise the device's time floor and leave every later
        head of "now" at the edge of the hour a head stays fresh (API Standard 7.4 rule 10.6)."""
        minutes = minutes if minutes is not None else 30 * (step - 1)
        if "log" not in w:
            kind = "confirm" if "confirms" in w["signal"] else "cut"
            entry = {"kind": kind, "at": w["signal"]["at"], "signal": w["signal"], "signature": w["signature"]}
            w = {**w, "log": self.proof(entry, stamp(self.ahead - 60 * minutes))}
        head = calendar.timegm(time.strptime(w["log"]["head"]["at"], "%Y-%m-%dT%H:%M:%SZ"))
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(head + 60 * minutes))
        entry = {"kind": "rollout", "at": at, "cut": w["signal"]["id"], "key": pub(key), "step": step}
        return {**w, "rollout": self.proof(entry, at)}

    def certificate(self, key, purpose, scopes, hours=1):
        """A logged root certificate for one purpose, an hour either side of now."""
        c = {"serial": str(uuid.uuid4()), "key": pub(key), "for": [purpose], "scopes": scopes, "holder": "test",
             "notBefore": stamp(-hours * HOUR), "notAfter": stamp(hours * HOUR), "root": pub(self.key)}
        sig = sign(self.key, "certificate", c)
        return {"certificate": c, "signature": sig, "log": self.proof({"kind": "certificate", "at": c["notBefore"], "certificate": c, "signature": sig})}


# ---------------------------------------------------------------- signed messages

def bucket(key, cut_id, system=SYS):
    """The system's bucket for a broad cut (API Standard 7.4 rule 9.8): SHA-256 of "HEART-v1/bucket", a zero byte,
    the signer's key, the cut's ID, a zero byte and the system's ID; its first four bytes, big-endian, modulo 10,000."""
    k = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    h = hashlib.sha256(b"HEART-v1/bucket\0" + k + cut_id.encode() + b"\0" + system.encode()).digest()
    return int.from_bytes(h[:4], "big") % 10000


def cut_id(key, buckets=range(0, 100), system=SYS):
    """A fresh cut ID whose bucket on `system` for `key` is in `buckets` (by default, one step 1 reaches)."""
    while True:
        i = str(uuid.uuid4())
        if bucket(key, i, system) in buckets:
            return i


def cut(key, scope="all", kind="brain-off", broadcast=False, system=SYS, at=None, id=None, **extra):
    """A cut signed by `key`. A broad one gets an ID that step 1 reaches on this system (rule 9.8), unless `id`."""
    broad = not scope.startswith(("device:", "owner:"))
    s = {"type": "cut", "id": id or (cut_id(key, system=system if system else SYS) if broad else str(uuid.uuid4())),
         "kind": kind, "scope": scope, "at": at or stamp(), "reason": "test"}
    if broadcast:
        s["broadcast"] = {"notAfter": stamp(6 * DAY)}
    elif system:
        s["system"] = system
    s.update(extra)
    return {"signal": s, "signature": sign(key, "cut", s)}


def confirmation(key, target):
    """A confirmation of the cut `target` (a wrapper): its own ID, the target's scope."""
    s = target["signal"]
    return cut(key, s["scope"], system=SYS, confirms=s["id"])


def lift(key, target, by="cut-authority", epoch=0, system=None):
    s = target["signal"] if "signal" in target else target
    l = {"type": "lift", "id": str(uuid.uuid4()), "cut": s["id"], "scope": s["scope"], "epoch": epoch, "by": by, "at": stamp()}
    if system:
        l["system"] = system
    return {"lift": l, "signature": sign(key, "lift", l)}


# ---------------------------------------------------------------- a daemon whose clocks the test steps

class Clocked(Daemon):
    """A heartd under libfaketime. `offset` is how far its clocks are ahead of true time, in seconds. With
    `wall_only` its monotonic clock stays true and only its wall clock is moved; changing that restarts it."""

    def __init__(self, name, port):
        super().__init__(name, port=port, tls=False)
        self.port, self.offset, self.wall_only = port, 0, False
        self.file = self.dir / "faketime"
        self.write()

    def write(self):
        (self.dir / "faketime.tmp").write_text(f"+{self.offset}\n")
        os.replace(self.dir / "faketime.tmp", self.file)

    def start(self, wait=None):
        assert FAKETIME, "libfaketime is needed (apt install libfaketime, or set HEART_FAKETIME)"
        env = dict(os.environ, LD_PRELOAD=FAKETIME, FAKETIME_TIMESTAMP_FILE=str(self.file), FAKETIME_NO_CACHE="1")
        if self.wall_only:
            env["FAKETIME_DONT_FAKE_MONOTONIC"] = "1"
        self.log = open(self.dir / "log.txt", "ab")
        self.proc = subprocess.Popen([str(run.BIN), self.command, str(self.dir / "heartd.toml")], stdout=self.log, stderr=self.log, env=env)
        run.wait_port(wait or self.port, 30)
        return self

    def restart(self, wall_only):
        """Stops heartd once its state is saved, and starts it again; the saved state must come back whole."""
        before = {x["id"] for x in view(self)["cuts"]}
        time.sleep(2)
        self.stop()
        self.wall_only = wall_only
        self.start()
        until(lambda: view(self) is not None, 30)
        b = view(self)
        assert not [x for x in b["cuts"] if x.get("why") == "state-rollback"], ("a restart is not a rollback", b["cuts"])
        assert {x["id"] for x in b["cuts"]} == before, "a restart forgets no cut"

    def step(self, seconds, wall_only=False):
        """Moves the clocks `seconds` ahead: both, or the wall clock alone."""
        if wall_only != self.wall_only:
            self.restart(wall_only)
        self.offset += seconds
        self.write()

    def now(self, extra=0):
        """The time on this daemon's wall clock, for objects it should take as current."""
        return stamp(self.offset + extra)


def view(d, token=None):
    try:
        s, m, _r = Client(d.port, tls=False).call("GET", "/heart/v1/brain", auth=token or OP)
    except OSError:
        return None
    if s != 200:
        return None
    run.valid("brain", m["data"])
    return m["data"]


def cuts(d):
    return {x["id"]: x for x in view(d)["cuts"]}


def ages(d):
    """How long each cut has been in force on heartd's saved monotonic clock, in seconds."""
    try:
        state = json.loads((d.dir / "state.json").read_text())
    except (OSError, ValueError):
        return {}
    return {c["id"]: c.get("age_ms", 0) / 1000 for c in state.get("brain", {}).get("cuts", {}).get("cuts", [])}


def aged(d, cut_id, seconds):
    """Waits until heartd has counted `seconds` of the cut's age (the clock step reached its loop)."""
    until(lambda: ages(d).get(cut_id, 0) >= seconds, 60)


def send(d, w, token=None):
    """A switch message from the operators' client, the Command Center's channel: a tokenless source gets at most 10
    a minute (API Standard 7.4 rule 15)."""
    return Client(d.port, tls=False).call("POST", "/heart/v1/brain/signal", w, token or OP)


def send_lift(d, w, token=None):
    return Client(d.port, tls=False).call("POST", "/heart/v1/brain/lift", w, token or OP)


def ids(*wrappers):
    return [w["signal"]["id"] for w in wrappers]


class Listener:
    """The outside service the pump station relies on: a TCP port that answers until it is closed."""

    def __init__(self, port):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(16)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
                conn.close()
            except OSError:
                return

    def close(self):
        self.sock.close()


def pump_station(d):
    """Points the station's Modbus and its outside service at this suite's own simulator and listener, lets a
    Playbook set the pump's flow, and adopts one: when the outside service stops answering, set it to 7 L/min."""
    for f in [d.dir / "heartd.toml", *(d.dir / "custom").glob("*.json")]:
        f.write_text(f.read_text().replace(f"127.0.0.1:{run.MODBUS}", f"127.0.0.1:{MODBUS}")
                     .replace(f"127.0.0.1:{run.DEPENDENCY}", f"127.0.0.1:{DEPENDENCY}"))
    flow = d.dir / "custom" / "set-flow.json"
    cap = json.loads(flow.read_text())
    cap["callers"] = sorted(set(cap["callers"]) | {"rule"})   # a Playbook may run it
    flow.write_text(json.dumps(cap))
    (d.dir / "rules.json").write_text(json.dumps([{
        "id": "flow-on-link-loss", "enabled": True, "origin": "owner", "status": "adopted", "adoptedPhysical": True,
        "description": "When the telemetry hub stops answering, run the pump at its safe flow",
        "when": {"event": "component.failed", "component": "telemetry-hub"},
        "then": {"capability": FLOW, "arguments": {"litresPerMin": 7}}}]))


def card_of(d):
    return json.loads((d.dir / "card.json").read_text())


def write_card(d, card):
    (d.dir / "card.json").write_text(json.dumps(card))


def autonomy(c):
    s, m, _r = c.call("GET", "/heart/v1/tending/autonomy", auth=OP)
    assert s == 200, (s, m)
    return m["data"]


def main():
    # The daemons' webhook settings name a CA file, as in killswitch.py.
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(run.TMP / "key.pem"),
                    "-out", str(run.TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    cc = FakeCC()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", CC_PORT), cc.handler())
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sim = run.simulator.start(MODBUS)
    service = Listener(DEPENDENCY)
    owner_key, owner_pub = keypair()
    authority = cc.auth[0]            # the cut authority killswitch.configure pins, scopes ["all"]
    daemons = []
    try:
        # ============================================================ W: no root, a software Warden, the brainless service
        w = Daemon("sannata-w", port=PORT_W, tls=False)
        configure(w, cc, owner_pub, warden=True)
        pump_station(w)
        card = card_of(w)
        card["brain"]["brainlessService"] = "keeps the tank level between its limits by its own Playbooks"
        write_card(w, card)
        w.port = PORT_W
        w.start(PORT_W)
        daemons.append(w)
        cw = Client(PORT_W, tls=False)
        power = w.dir / "ai-power"
        beat = {"v": None, "t": time.monotonic()}

        def powered():
            """The Warden's output keeps changing while the AI may have power, and reads 0 once it has none."""
            try:
                v = power.read_text().strip()
            except OSError:
                v = ""
            if v != beat["v"]:
                beat["v"], beat["t"] = v, time.monotonic()
            return v not in ("", "0") and time.monotonic() - beat["t"] < 1.0

        def stays_powered(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                assert powered() or (time.sleep(0.2) or powered()), "the AI lost its power"
                time.sleep(0.1)

        until(lambda: (view(w) or {}).get("state") == "leased", 60)
        until(powered, 30)

        # Rules: CC-4.6.2, API-7.4.11
        @test("P6-SANNATA: a broadcast autonomy-stop for all, and an autonomy-stop from a cut authority, are refused and nothing stops")
        def _():
            before = autonomy(cw)
            epoch = view(w)["cutEpoch"]
            for signer in (authority, cc.k["cut"][0]):
                s, e, _r = send(w, cut(signer, "all", "autonomy-stop", broadcast=True))
                assert s in (400, 403), ("a broadcast autonomy-stop", s, e)
            s, e, _r = send(w, cut(authority, f"device:{SYS}", "autonomy-stop"))
            assert s == 403 and e["code"] == "capability-not-allowed", ("an autonomy-stop from a cut authority", s, e)
            s, e, _r = send(w, cut(authority, "all", "autonomy-stop"))
            assert s == 403, ("an autonomy-stop for all from a cut authority", s, e)
            after = autonomy(cw)
            assert "stoppedAt" not in after and after["max"] == before["max"], ("nothing stops", before, after)
            b = view(w)
            assert b["state"] == "leased" and b["cutEpoch"] == epoch and b["cuts"] == [], b
            stays_powered(1.5)

        # Rules: CC-4.6.2, API-7.4.11, API-7.4.10.5
        @test("P6-SANNATA: a broadcast brain-off for all with cut: hard makes the system brainless with a controlled cut, never hard")
        def _():
            hard = cut(authority, "all", broadcast=True, cut="hard")
            s, m, _r = send(w, hard)
            assert s == 200, (s, m)
            b = view(w)
            assert b["state"] == "brainless" and b["why"] == "brain-off", b
            mine = cuts(w)[hard["signal"]["id"]]
            assert mine["by"] == "cut-authority" and mine["scope"] == "all" and mine.get("provisional") is True, ("no root: it lapses in a day", mine)
            log = w.dir / "log.txt"
            words = Client(PORT_W, tls=False).call("GET", "/heart/v1/logs?limit=500", auth=OP)[2].body_bytes.decode() + log.read_text(errors="replace")
            assert "(all, controlled)" in words and "(all, hard)" not in words, "recorded as a controlled cut"
            # A hard cut drops the AI's power at once; a controlled one waits for the machine's minimal risk condition.
            stays_powered(1.5)
            (w.dir / "mrc").write_text("1")
            until(lambda: power.read_text().strip() == "0", 15)
            assert view(w)["warden"]["power"] is False
            CUT["hard"] = hard

        # Rules: CC-4.6.1, API-7.4.7
        @test("P6-SANNATA: while brainless, a fault an adopted Playbook covers is still fixed by the Playbook")
        def _():
            assert view(w)["state"] == "brainless"
            n = len(sim.state.writes)
            service.close()   # the telemetry hub stops answering: component.failed for it
            until(lambda: (20, 7) in sim.state.writes[n:], 30)
            s, m, _r = cw.call("GET", "/heart/v1/actions?limit=50", auth=OP)
            mine = [a["data"] for a in m["items"] if a["data"].get("capability") == FLOW and a["data"]["arguments"] == {"litresPerMin": 7}]
            assert mine and mine[0]["status"] == "succeeded", mine
            assert view(w)["state"] == "brainless"

        # Rules: CC-4.6.1, API-7.4.7
        @test("P6-SANNATA: while brainless, an Action a person asks for and approves runs")
        def _():
            n = len(sim.state.writes)
            s, a, _r = cw.call("POST", f"/heart/v1/capabilities/{FLOW}/invoke", {"arguments": {"litresPerMin": 9}}, OP)
            s, m, _r = confirm(cw, (s, a, _r))
            assert s == 200 and m["data"]["status"] == "succeeded", (s, m)
            assert (20, 9) in sim.state.writes[n:], sim.state.writes[n:]
            assert view(w)["state"] == "brainless"
        w.stop()

        # ============================================================ R: a root pinned, six cut authorities
        # A system obeys at most 4 cuts from others in 24 hours and 10 in 30 days, whoever signs (API Standard 7.4
        # rule 11.1): each scenario below runs on a fresh device, R1 to R4, within that cap.
        root = Root()
        keys = {n: keypair()[0] for n in ("alpha", "bravo", "charlie", "delta", "north", "south")}
        scopes = {"alpha": ["all"], "bravo": ["all"], "charlie": ["all"], "delta": ["all"], "north": ["fleet:north"], "south": ["fleet:south"]}
        A, B, C, D, F, S = (keys[n] for n in ("alpha", "bravo", "charlie", "delta", "north", "south"))
        cc.plan["lease"] = False   # under a root a lease needs its certificate: these devices stay brainless

        def rooted(name, port):
            d = Clocked(name, port)
            configure(d, cc, owner_pub)
            card = card_of(d)
            card["labels"] = {"fleet": "north"}
            card["brain"] = {"owner": OWNER, "root": root.pins(), "brainlessService": "keeps the tank level between its limits by its own Playbooks",
                             "cutAuthorities": [{"id": "owner", "key": owner_pub, "by": "owner"}] +
                                               [{"id": n, "key": pub(k), "by": "cut-authority", "scopes": scopes[n]} for n, k in keys.items()]}
            write_card(d, card)
            d.start()
            daemons.append(d)
            until(lambda: view(d) is not None, 30)
            return d
        r = rooted("sannata-r", PORT_R)
        # The Command Center's cut key under a root: only with its logged root certificate for cut, for this device
        # and its owner.
        cc_cert = lambda: root.certificate(cc.k["cut"][0], "cut", [f"device:{SYS}", f"owner:{OWNER}"])  # noqa: E731

        def provisional(*wrappers, d=None):
            got = cuts(d or r)
            for x in wrappers:
                c = got.get(x["signal"]["id"])
                assert c is not None and c.get("provisional") is True, ("provisional", x["signal"]["scope"], c)

        def lasting(*wrappers, d=None):
            got = cuts(d or r)
            for x in wrappers:
                c = got.get(x["signal"]["id"])
                assert c is not None and not c.get("provisional"), ("lasting", x["signal"]["scope"], c)

        def gone(*wrappers, d=None):
            got = cuts(d or r)
            for x in wrappers:
                assert x["signal"]["id"] not in got, ("lapsed", x["signal"]["scope"], got.get(x["signal"]["id"]))

        # Rules: CC-4.6.4, CC-4.6.5, API-7.4.10.1, API-7.4.10.3, API-7.4.11
        @test("P6-SANNATA, P6-UNLOGGED-ONE: with a root pinned, a cut authority's wide cut without log holds only as provisional; a second unlogged wide cut in 30 days is refused, from that signer or any other")
        def _():
            u1 = cut(A, "all", broadcast=True)
            s, m, _r = send(r, u1)
            assert s == 200, (s, m)
            provisional(u1)
            assert view(r)["state"] == "brainless"
            # Under a root every cut authority's cut is wide, its device: cut included.
            s, e, _r = send(r, cut(A, f"device:{SYS}"))
            assert s == 409, ("a second unlogged wide cut from one signer within 30 days", s, e)
            # One unlogged wide cut per system in 30 days, whoever signs (rule 11).
            s, e, _r = send(r, cut(B, f"device:{SYS}"))
            assert s == 409, ("a second unlogged wide cut from another signer within 30 days", s, e)
            # A provisional cut lapses by itself: no Lift removes it, its signer's retraction included.
            assert send_lift(r, lift(A, u1))[0] == 403
            CUT.update(u1=u1)

        # Rules: CC-4.6.4, API-7.4.11, API-7.4.9.8
        @test("P6-SANNATA: with a root pinned, a second unconfirmed wide cut from that authority holds only as provisional; a broad lasting wide cut leaves only through the root")
        def _():
            l1 = root.stepped(cut(A, "fleet:north", id=cut_id(A, range(10000))), A)
            assert send(r, l1)[0] == 200
            lasting(l1)
            l2 = root.stepped(cut(A, "all", broadcast=True, id=cut_id(A, range(10000))), A)
            assert send(r, l2)[0] == 200
            provisional(l2)
            assert send_lift(r, lift(A, l1))[0] == 403
            assert send_lift(r, lift(cc.k["lift"][0], l1, by="command-center"))[0] == 403
            assert l1["signal"]["id"] in cuts(r)
            CUT.update(l1=l1, l2=l2)

        # Rules: CC-4.6.5, API-7.4.10.1, API-7.4.10.3, API-7.4.10.5
        @test("Under a root the Command Center's own cut is provisional, its logged version does not make it lasting (only a wide cut is upgraded), and its next cut in 30 days is refused")
        def _():
            x1 = {**cut(cc.k["cut"][0], f"device:{SYS}"), "certificate": cc_cert()}
            s, m, _r = send(r, x1)
            assert s == 200, (s, m)
            provisional(x1)
            assert cuts(r)[x1["signal"]["id"]]["by"] == "command-center"
            epoch = view(r)["cutEpoch"]
            s, m, _r = send(r, root.logged(x1))
            assert s == 200 and view(r)["cutEpoch"] == epoch, (s, m)
            provisional(x1)
            s, e, _r = send(r, {**cut(cc.k["cut"][0], f"owner:{OWNER}"), "certificate": cc_cert()})
            assert s == 409, ("one cut per Command Center cut key in 30 days, under a root too", s, e)
            s, e, _r = send(r, {**cut(cc.k["cut"][0], "all"), "certificate": cc_cert()})
            assert s == 403, ("under a root the Command Center's broad switch is a hold, not a cut", s, e)
            s, e, _r = send(r, cut(cc.k["cut"][0], f"device:{SYS}"))
            assert s == 403, ("under a root the pinned cut key alone does not cut", s, e)
            CUT.update(x1=x1)

        # Rules: API-7.4.11.1, API-7.4.15
        @test("P6-CAP-DEVICE: four cuts from others in 24 hours, whoever signs; the 5th is 409 with cap: device and changes nothing; the owner's and the system's own cuts are never capped; the renewal reports the counts")
        def _():
            assert len(cuts(r)) == 4, cuts(r)   # u1, l1, l2, x1: four cuts from others
            epoch = view(r)["cutEpoch"]
            fifth = root.logged(cut(D, f"device:{SYS}"))
            s, e, _r = send(r, fifth)
            assert s == 409 and e.get("cap") == "device", ("the 5th cut from others in 24 hours", s, e)
            assert view(r)["cutEpoch"] == epoch and fifth["signal"]["id"] not in cuts(r)
            o = cut(owner_key, f"device:{SYS}")
            assert send(r, o)[0] == 200 and o["signal"]["id"] in cuts(r), "the owner is never capped"
            renewal = until(lambda: [x for x in cc.renewals if x.get("system") == SYS and x.get("caps", {}).get("day") == 4], 40)[-1]
            assert renewal["protocol"] == 3 and renewal["caps"] == {"day": 4, "month": 4, "year": 4}, renewal
            CUT.update(fifth=fifth, o1=o)

        def provisionals():
            return [CUT[n] for n in ("u1", "l2", "x1")]

        def lastings():
            return [CUT[n] for n in ("l1", "o1")]

        # Rules: CC-4.6.4, CC-4.6.5, API-7.4.10.3, API-7.4.11, API-7.4.11.1
        @test("P6-SANNATA, P6-CAP-DEVICE: the wall clock decides nothing: 25 hours ahead on the wall clock alone, every provisional cut still holds and the cap still counts")
        def _():
            before = ages(r)
            r.step(25 * HOUR, wall_only=True)
            time.sleep(5)   # its loop has read the new wall clock
            provisional(*provisionals())
            lasting(*lastings())
            assert all(ages(r)[k] - before[k] < HOUR for k in before), (before, ages(r))
            assert view(r)["state"] == "brainless"
            assert send(r, CUT["fifth"])[0] == 409, "the cap's windows run on the monotonic clock"

        # Rules: CC-4.6.5, API-7.4.10.3, API-7.4.10.5, API-7.4.11.1
        @test("P6-SANNATA: the unlogged and over-limit wide cuts, and the Command Center's, lapse after 24 hours of the monotonic clock; the lasting ones stay; a day on, the 5th cut applies")
        def _():
            r.restart(wall_only=False)
            first = CUT["u1"]["signal"]["id"]
            start = ages(r)[first]
            r.step(24 * HOUR - start - 10 * 60)
            aged(r, first, 24 * HOUR - 11 * 60)
            provisional(*provisionals())
            r.step(11 * 60)
            until(lambda: first not in cuts(r), 60)
            # The others came a little later: each lapses 24 hours after it was heard.
            r.step(30 * 60)
            until(lambda: not any(x["signal"]["id"] in cuts(r) for x in provisionals()), 60)
            gone(*provisionals())
            lasting(*lastings())
            assert view(r)["state"] == "brainless", "the lasting wide cut and the owner's keep the brain off"
            # Logged again under a head fresh on the device's clock, a day ahead (API Standard 7.4 rule 10.6).
            root.ahead = r.offset
            CUT["fifth"] = root.logged({k: v for k, v in CUT["fifth"].items() if k != "log"})
            s, m, _r = send(r, CUT["fifth"])
            assert s == 200 and CUT["fifth"]["signal"]["id"] in cuts(r), ("24 hours on, its ID never seen: it applies", s, m)

        # Rules: CC-4.6.4, API-7.4.10.3, API-7.4.9.4
        @test("P6-SANNATA: the logged version does not make the over-limit cut lasting, and the lapsed over-limit cut is never applied again")
        def _():
            epoch = view(r)["cutEpoch"]
            for name in ("l2", "x1"):
                x = CUT[name] if "log" in CUT[name] else root.logged(CUT[name])
                s, m, _r = send(r, x)
                assert s == 200 and x["signal"]["id"] not in cuts(r) and view(r)["cutEpoch"] == epoch, (name, s, m)
            # A cut that lapsed only for want of its log comes back once, as its logged version (with its step, under a
            # head fresh on the device's clock), within the limits its signer has now (one lasting unconfirmed:
            # provisional again); never twice.
            root.ahead = r.offset
            again = root.stepped(root.logged(CUT["u1"]), A)
            assert send(r, again)[0] == 200 and view(r)["cutEpoch"] == epoch + 1
            provisional(again)
            assert send(r, again)[0] == 200 and view(r)["cutEpoch"] == epoch + 1
            # The Command Center's 30 days run on: its next cut is still refused.
            s, e, _r = send(r, {**cut(cc.k["cut"][0], f"device:{SYS}"), "certificate": cc_cert()})
            assert s == 409, (s, e)
        r.stop()
        root.ahead = 0

        r2 = rooted("sannata-r2", PORT_R)

        # Rules: CC-4.6.4, API-7.4.11, API-7.4.10.4
        @test("P6-SANNATA: with a root pinned, a fourth wide cut from that authority in 30 days holds only as provisional")
        def _():
            # Confirmed by another authority, a lasting cut no longer counts as unconfirmed; it still counts to three.
            l1, l3, l4 = root.logged(cut(A, f"device:{SYS}")), root.logged(cut(A, f"owner:{OWNER}")), root.logged(cut(A, f"device:{SYS}"))
            for x in (l1, l3, l4):
                assert send(r2, x)[0] == 200
                lasting(x, d=r2)
                epoch = view(r2)["cutEpoch"]
                s, m, _r = send(r2, root.logged(confirmation(B, x)))
                assert s == 200 and cuts(r2)[x["signal"]["id"]]["epoch"] == 1 and view(r2)["cutEpoch"] == epoch + 1, (s, m)
            l5 = root.stepped(cut(A, "all", broadcast=True, id=cut_id(A, range(10000))), A)
            assert send(r2, l5)[0] == 200
            provisional(l5, d=r2)
            lasting(l1, l3, l4, d=r2)
            # A narrow authority may not confirm a cut of all.
            epoch = view(r2)["cutEpoch"]
            s, e, _r = send(r2, root.logged(confirmation(F, l5)))
            assert s in (403, 409) and view(r2)["cutEpoch"] == epoch and cuts(r2)[l5["signal"]["id"]]["epoch"] == 0, (s, e)
            # A confirmed cut is lifted only through the root: its own authority's retraction is refused (rule 13.1).
            s, e, _r = send_lift(r2, lift(A, l1, epoch=1))
            assert s == 403 and l1["signal"]["id"] in cuts(r2), (s, e)
        r2.stop()

        r3 = rooted("sannata-r3", PORT_R)

        # Rules: CC-4.6.4, API-7.4.10.3, API-7.4.11
        @test("P6-SANNATA, P6-UNLOGGED-ONE: with a root pinned, an unlogged wide cut followed by its logged version, while its signer holds another lasting unconfirmed wide cut, stays provisional; another signer's unlogged wide cut within 30 days is refused")
        def _():
            m1 = root.logged(cut(C, f"device:{SYS}"))
            assert send(r3, m1)[0] == 200
            lasting(m1, d=r3)
            m2 = cut(C, "all", broadcast=True)
            assert send(r3, m2)[0] == 200
            provisional(m2, d=r3)
            epoch = view(r3)["cutEpoch"]
            s, m, _r = send(r3, root.logged(m2))
            assert s == 200 and view(r3)["cutEpoch"] == epoch, (s, m)
            provisional(m2, d=r3)
            s, e, _r = send(r3, cut(B, "all", broadcast=True))
            assert s == 409, ("one unlogged wide cut per system in 30 days, whoever signs", s, e)

        # Rules: API-7.4.9.8, API-7.4.15
        @test("P6-ROLLOUT: a broad cut reaches a system only at its step: 200 with staged: true and nothing recorded beyond it; a step proof a second early is ignored; on time it applies; the owner's broad cut is never staged")
        def _():
            i = cut_id(B, range(100, 1000))
            w = root.logged(cut(B, "fleet:north", id=i))
            epoch = view(r3)["cutEpoch"]
            s, m, _r = send(r3, w)
            assert s == 200 and m == {"staged": True} and i not in cuts(r3) and view(r3)["cutEpoch"] == epoch, (s, m)
            s, m, _r = send(r3, root.stepped(w, B, step=2, minutes=29))
            assert s == 200 and m == {"staged": True}, ("29 minutes after the cut's head", s, m)
            s, m, _r = send(r3, root.stepped(w, B, step=2))
            assert s == 200 and i in cuts(r3), ("step 2 at 30 minutes reaches buckets below 1,000", s, m)
            o = cut(owner_key, "all", id=cut_id(owner_key, range(9000, 10000)))
            assert send(r3, o)[0] == 200 and o["signal"]["id"] in cuts(r3), "the owner's broad cut"
        r3.stop()

        r4 = rooted("sannata-r4", PORT_R)

        # Rules: CC-4.6.4, API-7.4.11, API-7.4.13, API-7.4.13.1
        @test("Every lasting wide cut counts to its signer's three in 30 days, lifted or not: after three cuts taken back (the authority and the owner, logged, then an hour), the fourth is provisional; a wide cut under a head over an hour old is provisional (P6-PROOF-FRESH)")
        def _():
            for _n in range(3):
                root.ahead = r4.offset
                k = root.logged(cut(D, f"device:{SYS}"))
                s, m, _r = send(r4, k)
                assert s == 200, ("a logged cut under a fresh head", s, m)
                lasting(k, d=r4)
                # A cut authority takes back its own device: cut with the owner's part, held an hour (rule 13.1);
                # under a root only with the Lift's own log proof (rule 10.6): without it, it waits.
                bare = lift(D, k)
                s, a, _r = send_lift(r4, bare)
                assert s == 202, ("its own retraction waits for the owner", s, a)
                s, m, _r = confirm(Client(r4.port, tls=False), (s, a, _r))
                assert s in (200, 202) and m["data"]["result"].get("proof") == "stale", ("no liftLog: it waits", s, m)
                s, a, _r = send_lift(r4, root.lift_logged(bare))
                assert s == 202, ("its own retraction waits for the owner", s, a)
                s, m, _r = confirm(Client(r4.port, tls=False), (s, a, _r))
                assert s == 200 and m["data"]["result"] == {"coolingSec": 3600}, (s, m)
                assert k["signal"]["id"] in cuts(r4), "held for its cooling-off"
                r4.step(HOUR)
                until(lambda: k["signal"]["id"] not in cuts(r4), 60)
            root.ahead = r4.offset
            k4 = root.logged(cut(D, f"device:{SYS}"))
            s, m, _r = send(r4, k4)
            assert s == 200, ("the fourth", s, m)
            provisional(k4, d=r4)
            # Rule 10.6: a wide cut whose head is over an hour old counts as unlogged (provisional, and refused
            # while the one unlogged slot is taken), never refused for being stale alone.
            # A day on, so the device cap has room (rule 11.1).
            r4.step(DAY + HOUR)
            until(lambda: k4["signal"]["id"] not in cuts(r4), 60)   # the over-limit cut lapsed: the step was read
            root.ahead = r4.offset - 2 * HOUR
            stale = root.logged(cut(C, f"device:{SYS}"))
            root.ahead = r4.offset
            s, m, _r = send(r4, stale)
            assert s == 200, ("a stale wide cut is provisional, not refused", s, m)
            provisional(stale, d=r4)
        r4.stop()
        root.ahead = 0

        # ============================================================ N: no root
        nr = Clocked("sannata-n", PORT_N)
        configure(nr, cc, owner_pub)
        card = card_of(nr)
        card["brain"]["owner"] = OWNER
        write_card(nr, card)
        cc.plan["lease"] = True
        nr.start()
        daemons.append(nr)
        until(lambda: view(nr) is not None, 30)

        # Rules: CC-4.6.3, CC-4.6.5, API-7.4.10.5, API-7.4.11
        @test("Without a root the Command Center's cut and a cut authority's lapse after 24 hours, the owner's stays; one Command Center cut per 30 days, counted on the monotonic clock, never the wall clock or the cut's at")
        def _():
            ccut = cc.k["cut"][0]
            x1 = cut(ccut, f"device:{SYS}")
            y1 = cut(authority, "all")
            o1 = cut(owner_key, f"device:{SYS}", cut="hard")
            for x in (x1, y1, o1):
                s, m, _r = send(nr, x)
                assert s == 200, (s, m)
            got = cuts(nr)
            assert got[x1["signal"]["id"]].get("provisional") and got[y1["signal"]["id"]].get("provisional"), got
            assert not got[o1["signal"]["id"]].get("provisional"), "the owner's cut stays until its Lift"
            assert send(nr, cut(ccut, f"owner:{OWNER}"))[0] == 409, "one Command Center cut in 30 days"
            nr.step(24 * HOUR - 5 * 60)
            aged(nr, x1["signal"]["id"], 24 * HOUR - 6 * 60)
            assert {x1["signal"]["id"], y1["signal"]["id"]} <= set(cuts(nr))
            nr.step(6 * 60)
            until(lambda: x1["signal"]["id"] not in cuts(nr) and y1["signal"]["id"] not in cuts(nr), 60)
            assert o1["signal"]["id"] in cuts(nr)
            # The 30 days are counted from when the device heard the cut, on its own clock.
            assert send(nr, cut(ccut, f"device:{SYS}", at=nr.now(-40 * DAY)))[0] == 409, "an at dated back opens no window"
            nr.step(31 * DAY, wall_only=True)
            time.sleep(5)
            assert send(nr, cut(ccut, f"device:{SYS}", at=nr.now()))[0] == 409, "31 days on the wall clock open no window"
            nr.step(29 * DAY)
            aged(nr, o1["signal"]["id"], 30 * DAY)
            x5 = cut(ccut, f"device:{SYS}", at=nr.now())
            s, m, _r = send(nr, x5)
            assert s == 200 and cuts(nr)[x5["signal"]["id"]].get("provisional"), ("30 days of the monotonic clock later", s, m)
            CUT.update(x5=x5)

        # Rules: API-7.4.9.7, API-7.4.10.5, API-7.4.11.1, API-7.4.13.1
        @test("P6-CONFIRM-TARGET, P6-DRILL-TIME: every drill ended by its salt is refunded and its salt Lift held an hour like a real cut's; drill, drill, then a real Command Center cut in one day: the real cut applies")
        def _():
            ccut, clift = cc.k["cut"][0], cc.k["lift"][0]
            # The Command Center lifts its cut x5 (with the owner), so the drills start from no cut of its own.
            x5 = CUT["x5"]
            s, a, _r = send_lift(nr, lift(clift, x5, by="command-center"))
            s, m, _r = confirm(Client(nr.port, tls=False), (s, a, _r))
            assert s == 200 and m["data"]["result"] == {"coolingSec": 3600}, (s, m)
            nr.step(HOUR)
            until(lambda: x5["signal"]["id"] not in cuts(nr), 60)
            # Its one lapsing cut in 30 days comes back (rule 10.5), once heartd's loop has read the step.
            own = next(k for k, x in cuts(nr).items() if x["by"] == "owner")
            start = ages(nr)[own]
            nr.step(31 * DAY)
            aged(nr, own, start + 31 * DAY)
            for n in range(2):
                salt = os.urandom(32)
                d = cut(ccut, f"device:{SYS}", at=nr.now(), mark=run.b64(hashlib.sha256(b"HEART-v1/drill\0" + salt).digest()))
                s, m, _r = send(nr, d)
                assert s == 200, (n, s, m, cuts(nr))
                l = lift(clift, d, by="command-center")
                l["lift"]["drill"] = run.b64(salt)
                l["signature"] = sign(clift, "lift", l["lift"])
                s, m, _r = send_lift(nr, l)
                assert s == 202 and m["coolingSec"] == 3600, ("the salt Lift needs no owner, and is held the hour", n, s, m)
                assert d["signal"]["id"] in cuts(nr), "still cut while held"
                nr.step(HOUR)
                until(lambda: d["signal"]["id"] not in cuts(nr), 60)
            real = cut(ccut, f"device:{SYS}", at=nr.now())
            s, m, _r = send(nr, real)
            assert s == 200 and real["signal"]["id"] in cuts(nr), ("drill, drill, real: the real cut applies", s, m)
        nr.stop()

        # ============================================================ I: the system ID
        def id_of(n):
            return "org." + "a" * (n - 4)

        # Rules: API-7.4.9.2
        @test("A system with the brain module has an ID of at most 128 bytes: 129 bytes refuses the start; with 128 its own device: cut is applied and lifted, and a cut or Lift naming a longer ID is refused (400)")
        def _():
            long = Daemon("sannata-id129", port=PORT_I, tls=False)
            configure(long, cc, owner_pub)
            card = card_of(long)
            card["system"]["id"] = id_of(129)
            write_card(long, card)
            long.start()
            try:
                long.proc.wait(30)
            except subprocess.TimeoutExpired:
                raise AssertionError("heartd started with a 129-byte system ID") from None
            assert long.proc.returncode != 0 and "card.system.id" in (long.dir / "log.txt").read_text(errors="replace")
            ok = Daemon("sannata-id128", port=PORT_I, tls=False).stepped()
            configure(ok, cc, owner_pub)
            card = card_of(ok)
            sid = card["system"]["id"] = id_of(128)
            write_card(ok, card)
            ok.port = PORT_I
            ok.start(PORT_I)
            daemons.append(ok)
            token = run.token("operator", "private", run.ALL, exp=LONG, aud=sid)
            until(lambda: view(ok, token) is not None, 30)
            mine = cut(authority, f"device:{sid}", system=sid)
            s, m, _r = send(ok, mine, token)
            assert s == 200 and [x["id"] for x in view(ok, token)["cuts"]] == ids(mine), (s, m)
            s, e, _r = send(ok, cut(authority, f"device:{sid}", system=id_of(129)), token)
            assert s == 400, ("a cut naming a 129-byte system", s, e)
            s, e, _r = send_lift(ok, lift(authority, mine, system=id_of(129)), token)
            assert s == 400, ("a Lift naming a 129-byte system", s, e)
            # Its own retraction, with the owner's part, held an hour (rule 13.1).
            s, a, _r = send_lift(ok, lift(authority, mine), token)
            assert s == 202, (s, a)
            saved = run.OP, run.SYSTEM
            run.OP, run.SYSTEM = token, sid   # this device's ID: the token's audience and the presence digest's system
            try:
                s, m, _r = confirm(Client(ok.port, tls=False), (s, a, _r), auth=token)
            finally:
                run.OP, run.SYSTEM = saved
            assert s == 200, (s, m)
            ok.skip(HOUR)
            until(lambda: view(ok, token)["cuts"] == [], 30)
    finally:
        for d in daemons:
            d.stop()
        server.shutdown()
        sim.shutdown()
    passed = sum(x["passed"] for x in results)
    out = {"passed": passed, "total": len(results), "tests": results}
    (run.ROOT / "conformance" / "sannata-results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


CUT = {}

if __name__ == "__main__":
    main()
