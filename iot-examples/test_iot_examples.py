#!/usr/bin/env python3
"""Tests of the IoT examples. SPDX-License-Identifier: Apache-2.0

1. The MQTT bridge's packets, and its relay logic, over a socket pair that plays the broker (always).
2. micropython_sensor.py, run by CPython with stand-ins for machine, network and urequests, against a local copy of
   HEART Hub (heart-monitor/test/serve.mjs): hello, registration through the web pages, light reports, an alert
   opened and resolved, and sleeping (needs node; build the Worker first: node heart-monitor/tools/build-worker.mjs).
3. With HEART_MQTT_TEST_BROKER=host:port: the bridge relays a real device's hello and report through that broker.

Usage: python3 iot-examples/test_iot_examples.py
"""
import json, os, pathlib, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import heart_mqtt_bridge as bridge  # noqa: E402

DEVICE = "3f9c0a71b2d4e865"


class Packets(unittest.TestCase):
    def test_remaining_length(self):
        self.assertEqual(bridge.remaining_length(321), bytes([0xC1, 0x02]))           # the example in MQTT 3.1.1, 2.2.3
        self.assertEqual(bridge.remaining_length(2097151), bytes([0xFF, 0xFF, 0x7F]))
        for n in (0, 127, 128, 16383, 16384, 17000):
            a, b = socket.socketpair()
            a.sendall(bridge.packet(bridge.PUBLISH, 0, b"x" * n))
            self.assertEqual(len(bridge.Mqtt(b).read(timeout=2)[2]), n)
            a.close(), b.close()

    def test_connect_subscribe_publish(self):
        c = bridge.connect_packet("bridge-1", "user", "pw", 60)
        self.assertEqual(c[0], 0x10)
        self.assertIn(b"\x00\x04MQTT\x04\xc2\x00\x3c", c, "protocol MQTT, level 4, clean session, user and password, keepalive 60")
        s = bridge.subscribe_packet(5, ["a/+/b"], 1)
        self.assertEqual(s[0], 0x82)
        p = bridge.publish_packet("t/1", b"{}", qos=1, pid=9)
        self.assertEqual(p[0], 0x32, "QoS 1, not retained")
        self.assertEqual(bridge.parse_publish(p[0] & 0x0F, p[2:]), ("t/1", 1, 9, b"{}"))


class Relay(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def post(self, status=200, answer=b'{"claimed":true,"nextSec":30,"approvals":"off"}'):
        def f(url, body, headers):
            self.calls.append((url, body, headers))
            return status, answer
        return f

    def test_report_is_relayed_with_its_key_and_the_answer_comes_back(self):
        report = {"status": "degraded", "alerts": [{"code": "power.battery-low", "severity": "warning"}], "figures": {"temperature": 21.5}}
        out = bridge.relay("https://hub.test", f"heart/v1/hub/{DEVICE}/report", json.dumps({"key": "k" * 64, "report": report}).encode(), self.post())
        url, body, headers = self.calls[0]
        self.assertEqual(url, f"https://hub.test/v1/devices/{DEVICE}/report")
        self.assertEqual(headers["Authorization"], "Bearer " + "k" * 64)
        self.assertEqual(json.loads(body), report, "the report, unchanged and without the key")
        self.assertNotIn(b"kkkk", body)
        self.assertEqual(out[0], f"heart/v1/hub/{DEVICE}/reply")
        self.assertEqual(json.loads(out[1]), {"to": "report", "status": 200, "body": {"claimed": True, "nextSec": 30, "approvals": "off"}})

    def test_hello_is_relayed_as_it_came(self):
        hello = b'{"claimHash":"' + b"a" * 64 + b'","keyHash":"' + b"b" * 64 + b'"}'
        out = bridge.relay("https://hub.test", f"heart/v1/hub/{DEVICE}/hello", hello, self.post(201, b'{"known":true}'))
        self.assertEqual(self.calls[0][1], hello)
        self.assertNotIn("Authorization", self.calls[0][2])
        self.assertEqual(json.loads(out[1])["status"], 201)

    def test_errors_from_the_hub_pass_through(self):
        out = bridge.relay("https://hub.test", f"heart/v1/hub/{DEVICE}/report", b'{"key":"x","report":{"status":"on fire"}}',
                           self.post(400, b'{"code":"invalid-request","detail":"status must be healthy, degraded, failing or unknown"}'))
        self.assertEqual(json.loads(out[1])["status"], 400)

    def test_unreachable_hub_is_a_503(self):
        def down(url, body, headers):
            raise OSError("connection refused")
        out = bridge.relay("https://hub.test", f"heart/v1/hub/{DEVICE}/report", b'{"key":"x","report":{"status":"healthy"}}', down)
        self.assertEqual(json.loads(out[1]), {"to": "report", "status": 503, "body": None})

    def test_dropped_without_a_call(self):
        bad = [
            ("heart/v1/hub/XYZ/report", b'{"key":"x","report":{}}'),                      # not a device ID
            (f"heart/v1/hub/{DEVICE}/cmd", b"{}"),                                         # not hello or report
            (f"heart/v1/hub/{DEVICE}/reply", b"{}"),                                       # its own replies
            (f"heart/v1/hub/{DEVICE}/report", b"not json"),
            (f"heart/v1/hub/{DEVICE}/report", b'{"report":{"status":"healthy"}}'),       # no key
            (f"heart/v1/hub/{DEVICE}/report", b'{"key":"' + b"k" * 201 + b'","report":{}}'),
            (f"heart/v1/hub/{DEVICE}/report", b'{"key":"x"}'),                              # no report
            (f"heart/v1/hub/{DEVICE}/report", b"[1]"),
            (f"heart/v1/hub/{DEVICE}/hello", b"x" * (bridge.MAX_PAYLOAD + 1)),           # too large
        ]
        for topic, payload in bad:
            self.assertIsNone(bridge.relay("https://hub.test", topic, payload, self.post()), topic)
        self.assertEqual(self.calls, [])


class Session(unittest.TestCase):
    """The bridge against a socket pair whose other end plays the broker, byte for byte."""

    def test_connect_subscribe_relay_reply_and_ack(self):
        mine, broker_end = socket.socketpair()
        broker = bridge.Mqtt(broker_end)
        calls, stop = [], threading.Event()

        def post(url, body, headers):
            calls.append((url, body, headers))
            return 200, b'{"claimed":true,"nextSec":2,"requests":[]}'
        t = threading.Thread(target=bridge.session, args=(bridge.Mqtt(mine), "https://hub.test", "bridge-1", "u", "p", stop.is_set, post))
        t.start()
        try:
            kind, flags, body = broker.read(timeout=5)
            self.assertEqual(kind, bridge.CONNECT)
            self.assertTrue(body.startswith(b"\x00\x04MQTT\x04"))
            broker.send(bridge.packet(bridge.CONNACK, 0, b"\x00\x00"))
            kind, flags, body = broker.read(timeout=5)
            self.assertEqual((kind, flags), (bridge.SUBSCRIBE, 2))
            pid = struct.unpack("!H", body[:2])[0]
            self.assertEqual(body[2:], b"".join(bridge.utf8(t) + b"\x01" for t in bridge.SUBSCRIPTIONS), "both topics, QoS 1")
            broker.send(bridge.packet(bridge.SUBACK, 0, struct.pack("!H", pid) + b"\x01\x01"))
            msg = json.dumps({"key": "secret-key", "report": {"status": "healthy", "sleepSec": 600}}).encode()
            broker.send(bridge.publish_packet(f"heart/v1/hub/{DEVICE}/report", msg, qos=1, pid=7))
            kind, flags, body = broker.read(timeout=5)
            self.assertEqual(kind, bridge.PUBLISH)
            self.assertEqual(flags, 0x02, "the reply: QoS 1, never retained")
            topic, qos, _, payload = bridge.parse_publish(flags, body)
            self.assertEqual(topic, f"heart/v1/hub/{DEVICE}/reply")
            self.assertEqual(json.loads(payload)["body"]["nextSec"], 2)
            kind, flags, body = broker.read(timeout=5)
            self.assertEqual((kind, body), (bridge.PUBACK, struct.pack("!H", 7)), "acknowledged once relayed")
            self.assertEqual(calls[0][0], f"https://hub.test/v1/devices/{DEVICE}/report")
            self.assertEqual(calls[0][2]["Authorization"], "Bearer secret-key")
            broker.send(bridge.publish_packet(f"heart/v1/hub/{DEVICE}/report", b"junk", qos=0))
            broker.send(bridge.publish_packet(f"heart/v1/hub/{DEVICE}/report", msg, qos=0))
            kind, flags, body = broker.read(timeout=5)
            self.assertEqual(kind, bridge.PUBLISH, "junk is dropped; the next message is relayed")
            self.assertEqual(len(calls), 2)
        finally:
            stop.set()
            t.join(5)
            mine.close(), broker_end.close()


# ---------------------------------------------------------------- against a local HEART Hub

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class LocalHub:
    def __init__(self):
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.proc = subprocess.Popen(["node", str(ROOT / "heart-monitor/test/serve.mjs"), str(self.port)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.proc.stderr.readline()                     # "monitor test site on ..."
        threading.Thread(target=self.proc.stderr.read, daemon=True).start()   # keep reading, so it never blocks
        self.opener = urllib.request.build_opener(NoRedirect)

    def http(self, method, path, form=None, cookie=None, body=None, headers=None):
        data = urllib.parse.urlencode(form).encode() if form is not None else body
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers or {})
        if form is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
            req.add_header("Origin", self.url)
        if cookie:
            req.add_header("Cookie", cookie)
        try:
            with self.opener.open(req, timeout=10) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()

    def login(self, email):
        self.http("POST", "/login", {"email": email})
        mail = [m for m in json.loads(self.http("GET", "/__test/outbox")[2]) if m["to"] == email][-1]
        code = re.search(r"^ {4}(\d{6})$", mail["body"], re.M).group(1)
        s, h, _ = self.http("POST", "/login/verify", {"email": email, "code": code})
        assert s == 303, s
        return h["set-cookie"].split(";")[0]

    def register(self, cookie, device, claim):
        s, h, text = self.http("POST", "/register", {"id": device, "code": claim, "name": "Sensor"}, cookie)
        assert s == 303, (s, text[:300])

    def advance(self, sec):
        self.http("POST", f"/__test/advance?sec={sec}")

    def close(self):
        self.proc.terminate()
        self.proc.wait(5)


SHIMS = {
    # Stand-ins for MicroPython's modules, so the example runs unchanged on CPython against the local Hub.
    "urequests.py": '''import json, os, urllib.error, urllib.request
class Response:
    def __init__(self, status, body): self.status_code, self._body = status, body
    def json(self): return json.loads(self._body or b"null")
    def close(self): pass
def post(url, json=None, headers=None):
    url = url.replace("https://heartcortex.ai", os.environ["HEART_TEST_HUB"])
    import json as j
    req = urllib.request.Request(url, data=j.dumps(json).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return Response(r.status, r.read())
    except urllib.error.HTTPError as e: return Response(e.code, e.read())
''',
    "machine.py": '''import os, sys
class Pin:
    def __init__(self, n): pass
class ADC:
    def __init__(self, pin): pass
    def read_u16(self): return int(float(os.environ.get("HEART_TEST_VOLTS", "1.5")) / 3.3 * 65535)
def deepsleep(ms):
    print("deepsleep", ms, flush=True); sys.exit(0)
''',
    "network.py": '''STA_IF = 0
class WLAN:
    def __init__(self, i): pass
    def active(self, on): pass
    def connect(self, ssid, password): pass
    def isconnected(self): return True
''',
}


@unittest.skipUnless(shutil.which("node") and (ROOT / "heart-monitor/worker/worker.js").exists(), "needs node and a built Worker")
class MicroPythonExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hub = LocalHub()
        cls.work = pathlib.Path(tempfile.mkdtemp(prefix="heart-iot-"))
        for name, code in SHIMS.items():
            (cls.work / name).write_text(code)
        try:
            cls.cookie = cls.hub.login("iot-owner@example.com")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.hub.close()
        shutil.rmtree(cls.work, ignore_errors=True)

    def boot(self, volts="1.5"):
        """One wake-up of the board: it reports once and goes into deep sleep."""
        env = dict(os.environ, HEART_TEST_HUB=self.hub.url, HEART_TEST_VOLTS=volts, PYTHONPATH=str(self.work))
        r = subprocess.run([sys.executable, str(HERE / "micropython_sensor.py")], cwd=self.work, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("deepsleep 300000", r.stdout)
        return r.stdout

    def device(self):
        return json.loads(self.hub.http("GET", f"/v1/devices/{self.id}", cookie=self.cookie)[2])

    def test_hello_register_report_alert_and_sleep(self):
        out = self.boot()
        m = re.search(r"register this device at \S+/register\?id=([0-9a-f]{16}) with claim code ([0-9A-Z]{5}(?:-[0-9A-Z]{5}){3})", out)
        self.assertTrue(m, out)
        self.id, claim = m.group(1), m.group(2)
        me = json.loads((self.work / "heart.json").read_text())
        self.assertEqual(me["id"], self.id)
        self.assertTrue(me["known"])
        self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", me["key"]), "256 random bits")
        self.hub.register(self.cookie, self.id, claim)
        self.hub.advance(11)
        self.assertIn(self.id, self.boot(), "the same identity after a restart")
        d = self.device()
        self.assertEqual(d["status"], "healthy")
        self.assertEqual(d["intervalSec"], 30)
        self.assertRegex(d["asleepUntil"], r"Z$", "it said it sleeps")
        page = self.hub.http("GET", f"/device/{self.id}", cookie=self.cookie)[2]
        self.assertIn("sensor.volts", page)
        self.assertIn("Asleep until", page)
        self.hub.advance(11)
        self.boot(volts="0")                              # the sensor reads nothing: the device's HEART notices
        d = self.device()
        self.assertEqual(d["status"], "degraded")
        self.assertEqual([(a["code"], a["status"]) for a in d["alerts"]], [("sensors.out-of-range", "open")])
        self.hub.advance(11)
        self.boot(volts="0")
        self.assertEqual(len(self.device()["alerts"]), 1, "the same alert, not a second one")
        self.hub.advance(11)
        self.boot()
        d = self.device()
        self.assertEqual(d["status"], "healthy")
        self.assertEqual(d["alerts"][0]["status"], "resolved", "gone from the list: resolved")
        self.hub.advance(300 + 60)                        # past its sleep, inside the grace (90 s)
        self.assertNotEqual(self.device()["status"], "flatline")
        self.hub.advance(40)
        self.assertEqual(self.device()["status"], "flatline")


@unittest.skipUnless(os.environ.get("HEART_MQTT_TEST_BROKER") and shutil.which("node") and (ROOT / "heart-monitor/worker/worker.js").exists(),
                     "set HEART_MQTT_TEST_BROKER=host:port to test against a real broker")
class ThroughABroker(unittest.TestCase):
    def test_hello_and_report_through_mqtt(self):
        import hashlib, secrets
        host, port = os.environ["HEART_MQTT_TEST_BROKER"].rsplit(":", 1)
        hub = LocalHub()
        stop = threading.Event()
        t = threading.Thread(target=bridge.run, args=(f"mqtt://{host}:{port}", hub.url, "bridge-test", stop.is_set), daemon=True)
        t.start()
        try:
            time.sleep(0.5)
            device_id, key = secrets.token_hex(8), secrets.token_hex(32)
            claim = "".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(20))
            sha = lambda s: hashlib.sha256(s.encode()).hexdigest()  # noqa: E731
            dev = bridge.Mqtt(socket.create_connection((host, int(port))))
            self.addCleanup(dev.sock.close)
            dev.connect("device-" + device_id)
            dev.subscribe([f"heart/v1/hub/{device_id}/reply"], qos=1)

            def ask(kind, payload):
                dev.publish(f"heart/v1/hub/{device_id}/{kind}", json.dumps(payload).encode(), qos=1)
                end = time.time() + 10
                while time.time() < end:
                    p = dev.read(timeout=1)
                    if p and p[0] == bridge.PUBLISH:
                        topic, qos, pid, body = bridge.parse_publish(p[1], p[2])
                        if qos:
                            dev.ack(pid)
                        return json.loads(body)
                raise AssertionError("no reply")
            r = ask("hello", {"claimHash": sha("heart-claim:" + claim), "keyHash": sha(key), "template": "test/mqtt"})
            self.assertEqual((r["to"], r["status"]), ("hello", 201))
            r = ask("report", {"key": key, "report": {"status": "healthy", "figures": {"temperature": 19.5}}})
            self.assertEqual((r["status"], r["body"]), (202, {"claimed": False, "nextSec": 300}))
            cookie = hub.login("mqtt-owner@example.com")
            hub.register(cookie, device_id, claim)
            r = ask("report", {"key": key, "report": {"status": "degraded", "alerts": [{"code": "power.battery-low", "severity": "warning"}], "figures": {"temperature": 19.5}}})
            self.assertEqual((r["status"], r["body"]["claimed"], r["body"]["nextSec"]), (200, True, 30))
            self.assertEqual(ask("report", {"key": "wrong", "report": {"status": "healthy"}})["status"], 401)
            d = json.loads(hub.http("GET", f"/v1/devices/{device_id}", cookie=cookie)[2])
            self.assertEqual(d["status"], "degraded")
            self.assertEqual(d["alerts"][0]["code"], "power.battery-low")
            print(f"\n  relayed through the MQTT broker at {host}:{port}", file=sys.stderr)
        finally:
            stop.set()
            t.join(5)
            hub.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
