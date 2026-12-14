#!/usr/bin/env python3
"""A signed MQTT command and a replay of it, without a broker (S2-E14, Example 2). Standard library only.

  python3 command.py send > cmd.json             the client: build "start conveyor" with its five heart-sig claims
  python3 command.py device cmd.json [--later S] the device: check the claims (S: pretend S seconds have passed)
  python3 command.py tamper cmd.json > bad.json  an attacker: change the command's data, keep the claims

The rules are Part 4, Section 11.1 (HC 4.11.1(1) to (3)) of the HEART specification. A command carries two MQTT 5
user properties: heart-token (an access token for the target system) and heart-sig (a compact JWS over five claims:
sys, op, sha256, id, exp). The device runs it only when the token and signature verify, sys, op, sha256 and id match
the message, and exp has not passed (allowing at most 60 seconds of clock skew); it remembers each id until it expires.

What this script leaves out, on purpose: it makes no token and no signature (ES256 and EdDSA are not in Python's
standard library), so it checks only the claims. The signature is what stops an attacker from simply writing new
claims; here you see why a perfect copy of a real, correctly signed command still gets refused.
"""
import base64, hashlib, json, os, sys, time, uuid

SYSTEM = "org.example.conveyor-line"   # the device that receives the command
INSTANCE = "line-1"
OP = "invokeCapability"                # the OpenAPI operationId: POST /heart/v1/capabilities/{name}/invoke
SKEW = 60                              # at most 60 seconds of clock skew are allowed
SEEN = "seen-ids.json"                 # the device's memory of command ids, each kept until it expires


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def payload_with(data_text, envelope_id):
    """The CloudEvents envelope as sent. data goes last, so the device can find its exact bytes."""
    head = json.dumps({"specversion": "1.0", "id": envelope_id, "source": "/clients/monitoring-service",
                       "type": f"heart.command.{OP}", "datacontenttype": "application/json"})
    return head[:-1] + ', "data": ' + data_text + "}"


def data_bytes(payload):
    """The exact bytes of the envelope's data member, as sent (not re-serialised)."""
    return payload.split(', "data": ', 1)[1][:-1].encode()


def send():
    # The HTTP request as data: path and query parameters by name, and the body (Part 4, Section 11).
    data_text = json.dumps({"path": {"name": "start-conveyor"}, "query": {}, "body": {"arguments": {}}})
    envelope_id = str(uuid.uuid4())
    claims = {"sys": SYSTEM, "op": OP,
              "sha256": b64url(hashlib.sha256(data_text.encode()).digest()),
              "id": envelope_id,
              "exp": int(time.time()) + 60}          # at most 60 seconds after sending
    message = {"topic": f"heart/v1/{SYSTEM}/{INSTANCE}/cmd/{OP}",
               "retain": False,                       # a command is never retained on the broker
               "userProperties": {"heart-token": "(an access token for the target system: not made here)",
                                  "heart-sig": {"claims": claims,
                                                "signature": "(JWS, ES256 or EdDSA, with the token's key: not made here)"}},
               "payload": payload_with(data_text, envelope_id)}
    print("heart-sig claims:", " ".join(claims), "(exp = send + 60 s)", file=sys.stderr)
    print(json.dumps(message, indent=2))


def tamper(path):
    """What an attacker with broker credentials could do: change the data. The claims stay as they were."""
    message = json.load(open(path))
    message["payload"] = message["payload"].replace('"start-conveyor"', '"stop-conveyor"')
    print("data changed to stop-conveyor; the heart-sig claims are unchanged", file=sys.stderr)
    print(json.dumps(message, indent=2))


def device(path, later):
    now = time.time() + later
    message = json.load(open(path))
    claims = message["userProperties"]["heart-sig"]["claims"]
    envelope = json.loads(message["payload"])
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) else {}
    seen = {i: exp for i, exp in seen.items() if now <= exp + SKEW}   # forget ids once they have expired

    def refuse(why):          # a refused command changes nothing on the device
        print("REFUSED ", why)

    # (A real device first verifies heart-token and the heart-sig signature. See the note at the top.)
    if claims["sys"] != SYSTEM:
        return refuse(f"sys is {claims['sys']}, not this system")
    if claims["op"] != message["topic"].rsplit("/", 1)[1] or envelope["type"] != f"heart.command.{claims['op']}":
        return refuse("op does not match the topic and type")
    if claims["sha256"] != b64url(hashlib.sha256(data_bytes(message["payload"])).digest()):
        return refuse("sha256 does not match the bytes of data")
    if claims["id"] != envelope["id"]:
        return refuse("id does not match the envelope id")
    if now > claims["exp"] + SKEW:
        return refuse(f"expired: exp passed {now - claims['exp']:.0f} s ago, more than {SKEW} s of skew")
    if claims["id"] in seen:
        return refuse("id already seen: a replay")
    seen[claims["id"]] = claims["exp"]
    json.dump(seen, open(SEEN, "w"))
    print("RUN     ", envelope["data"]["path"]["name"], "on", SYSTEM, "(then scope, clearance and the gate, as over HTTP)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["send"]:
        send()
    elif a[:1] == ["tamper"] and len(a) == 2:
        tamper(a[1])
    elif a[:1] == ["device"] and len(a) in (2, 4):
        device(a[1], float(a[3]) if len(a) == 4 and a[2] == "--later" else 0.0)
    else:
        sys.exit(__doc__)
