# HEART for IoT: a sensor that reports its health to HEART Hub with the light report.
# MicroPython on an ESP32, or any board with Wi-Fi and urequests. SPDX-License-Identifier: Apache-2.0
# The rules: specification_heartcortex/Version1/HEART-Monitor-1.0.md, Sections 2 and 3 (hello), 5.4 (the light report) and 7 (sleeping).
import binascii, hashlib, json, os, time
import machine, network, urequests

WIFI, PASSWORD = "my-network", "my-password"
HUB = "https://heartcortex.ai"
EVERY = 300          # seconds between reports
DEEP_SLEEP = True    # sleep between reports, and say so (sleepSec), so the Hub does not count the silence
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # claim codes use Crockford Base32


def sha(text):
    return binascii.hexlify(hashlib.sha256(text.encode()).digest()).decode()


def post(path, body, key=None):
    try:
        r = urequests.post(HUB + path, json=body, headers={"Authorization": "Bearer " + key} if key else {})
    except OSError:
        return 0, {}                               # no network: try again later
    answer = (r.status_code, r.json() if r.status_code < 500 else {})
    r.close()
    return answer


def save(me):
    with open("heart.json", "w") as f:
        json.dump(me, f)


def identity():
    # The device ID, claim code and key: made once from the random source, kept, and never sent (Section 2).
    try:
        with open("heart.json") as f:
            me = json.load(f)
    except (OSError, ValueError):
        me = None
    forget = False
    while not me or forget or not me["known"]:
        if not me or forget:
            me = {"id": binascii.hexlify(os.urandom(8)).decode(), "claim": "".join(ALPHABET[b & 31] for b in os.urandom(20)),
                  "key": binascii.hexlify(os.urandom(32)).decode(), "known": False}
            save(me)
            forget = False
        status, _ = post("/v1/devices/%s/hello" % me["id"], {"claimHash": sha("heart-claim:" + me["claim"]),   # only hashes leave
                         "keyHash": sha(me["key"]), "template": "heart/iot-examples/micropython/v1.2611"})  # (Section 3)
        forget = status == 409                     # the ID is taken: make new ones
        me["known"] = status in (200, 201)
        save(me)
        if status not in (200, 201, 409):
            time.sleep(60)
    claim = "-".join(me["claim"][i:i + 5] for i in range(0, 20, 5))
    print("HEART: register this device at %s/register?id=%s with claim code %s" % (HUB, me["id"], claim))
    return me


def read_volts():                                  # your sensor here: this reads pin 34
    return machine.ADC(machine.Pin(34)).read_u16() * 3.3 / 65535


wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(WIFI, PASSWORD)
while not wlan.isconnected():
    time.sleep(0.5)
me = identity()
while True:
    volts = read_volts()
    ok = 0.05 < volts < 3.25                       # the HEART's own check: is the sensor reading anything sensible?
    report = {"status": "healthy" if ok else "degraded", "figures": {"sensor.volts": round(volts, 3)},
              "alerts": [] if ok else [{"code": "sensors.out-of-range", "severity": "warning"}]}
    if DEEP_SLEEP:
        report["sleepSec"] = EVERY
    status, answer = post("/v1/devices/%s/report" % me["id"], report, me["key"])
    if status == 404:                              # the Hub forgot this ID: say hello again
        me["known"] = False
        save(me)
        me = identity()
    if DEEP_SLEEP:
        machine.deepsleep(EVERY * 1000)            # the board restarts from the top after this
    time.sleep(answer.get("nextSec", EVERY) if status in (200, 202, 429) else EVERY)
