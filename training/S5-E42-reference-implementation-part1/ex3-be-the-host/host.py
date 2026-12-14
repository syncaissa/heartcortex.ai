#!/usr/bin/env python3
"""Be the host: drive a Core with no I/O through the pump station's two effects, over real Modbus.

Usage:
  python3 host.py LITRES_PER_MIN [--fake-tank CM | --garbage]

It shows the shape of heart-core-rs, not its rules. Two halves, as in the Rust code:

  ToyCore   a stand-in for heart-core, in the sans-I/O style: it never opens a socket or reads a clock.
            Every call returns a Step: ("done", response) or ("effect", token, effect). It applies only the
            checks of the pump's own definition files (the schema's range and the interlock), answering
            with the real Core's codes for them (400 invalid-request, 409 guard-failed), and it takes the
            person's approval as already given. The real Core does far more (scope, clearance,
            the gate, proof of presence) and is written in Rust.
  drive()   the host's loop, as in heartd's runtime.rs: while the Core asks for an effect, perform it,
            then resume with the token. perform() speaks Modbus TCP as heartd's adapters.rs does.

It reads heart-core-rs/examples/pump-station/custom/set-flow.json and tank-level.json, and talks to the
pump simulator in the same folder (run it first: python3 .../simulator.py &).
--fake-tank answers the "read the tank" effect with a made-up level instead of asking the device, and
--garbage with something that is not a reading at all, as the Rust tests feed hostile device replies back
through Core::resume.
Standard library only. Set REPO if you run it from somewhere else. PUMP_PORT overrides the port in the
definitions (default 1502).
"""
import argparse, json, os, socket, struct, sys, time

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
CUSTOM = os.path.join(REPO, "heart-core-rs", "examples", "pump-station", "custom")


def load(name):
    path = os.path.join(CUSTOM, name)
    if not os.path.exists(path):
        sys.exit(f"{path} not found: set REPO to the repository root")
    return json.load(open(path))


class ToyCore:
    """No socket, no file, no clock: the host passes in requests, results and the time (now_ms)."""

    def __init__(self, set_flow, tank_level):
        self.set_flow, self.tank = set_flow, tank_level
        self.pending = {}   # token -> what to do when the host resumes
        self.next_token = 1

    def _effect(self, native, then):
        token, self.next_token = self.next_token, self.next_token + 1
        self.pending[token] = then
        return ("effect", token, {"Native": {"native": native}})

    def api(self, arguments, now_ms):
        # 1. The schema, from the definition: an integer from minimum to maximum.
        spec = self.set_flow["inputSchema"]["properties"]["litresPerMin"]
        value = arguments.get("litresPerMin")
        if not isinstance(value, int) or not spec["minimum"] <= value <= spec["maximum"]:
            return ("done", {"status": 400, "code": "invalid-request", "why": f"litresPerMin must be an integer from {spec['minimum']} to {spec['maximum']}"})
        # 2. (Here the real Core runs the gate: a person's physical write waits for a passkey. Taken as given.)
        # 3. The interlock needs a live value: ask the host to read the tank.
        return self._effect(self.tank["native"], lambda result, now: self._after_tank(value, result))

    def _after_tank(self, value, result):
        extract = self.tank["native"]["response"]["extract"]["value"]   # registers[0], scale 0.1
        lock = self.set_flow["guards"]["interlocks"][0]                 # tank level > 10
        try:
            level = float(result["registers"][0]) * extract["scale"]
        except (KeyError, IndexError, TypeError, ValueError):
            # As in the real Core: "A check that cannot be read counts as failed."
            return ("done", {"status": 409, "code": "guard-failed",
                             "why": f"Could not be checked: {lock['signal']} {lock['op']} {lock['value']}"})
        if not level > lock["value"]:
            return ("done", {"status": 409, "code": "guard-failed", "why": f"interlock: tank level {level:.1f} is not {lock['op']} {lock['value']}"})
        native = json.loads(json.dumps(self.set_flow["native"]))
        native["request"]["value"] = value                              # fills {{arguments.litresPerMin}}
        return self._effect(native, lambda result, now: ("done", {"status": 200, "action": "succeeded", "device": result}))

    def resume(self, token, result, now_ms):
        return self.pending.pop(token)(result, now_ms)


def modbus(native):
    """Modbus TCP functions 3 and 6, framed as heartd's adapters.rs frames them."""
    _, host, port, unit = native["target"].split(":")
    port = int(os.environ.get("PUMP_PORT", port))
    req = native["request"]
    register = req["register"] - 40001          # documents count from 40001
    word = req.get("count", 1) if req["function"] == 3 else req["value"]
    frame = bytes([0, 1, 0, 0, 0, 6, int(unit), req["function"]]) + struct.pack(">HH", register, word)
    with socket.create_connection((host, port), timeout=native.get("timeoutMs", 1000) / 1000) as s:
        s.sendall(frame)
        head = s.recv(8)
        body = s.recv(260)
    if head[7] & 0x80:
        raise RuntimeError(f"modbus exception {body[0]}")
    if req["function"] == 3:
        return {"registers": [struct.unpack(">H", body[1 + 2 * i:3 + 2 * i])[0] for i in range(body[0] // 2)]}
    return {"written": struct.unpack(">HH", body[:4])[1]}


def now_ms():
    return int(time.time() * 1000)   # the host owns the clock


def main():
    p = argparse.ArgumentParser(description="Drive a no-I/O Core through the pump's effects")
    p.add_argument("litres", type=int, help="the flow to set, in litres a minute")
    p.add_argument("--fake-tank", type=float, metavar="CM", help="answer the tank read with this level, without asking the device")
    p.add_argument("--garbage", action="store_true", help="answer the tank read with garbage, as a hostile device might")
    a = p.parse_args()
    core = ToyCore(load("set-flow.json"), load("tank-level.json"))

    def perform(effect):
        native = effect["Native"]["native"]
        r = native["request"]
        if r["function"] == 3 and a.garbage:
            result = {"oops": "not a register"}
            print(f"  host: GARBAGE answer (no device asked) -> {result}")
            return result
        if r["function"] == 3 and a.fake_tank is not None:
            result = {"registers": [round(a.fake_tank * 10)]}
            print(f"  host: FAKED the answer (no device asked) -> {result}")
            return result
        try:
            result = modbus(native)
        except OSError as e:
            sys.exit(f"  host: no pump answered at {native['target']} ({e}): start the simulator first (step 1)")
        print(f"  host: Modbus function {r['function']}, register {r['register']} -> {result}")
        return result

    # The host's loop (heartd's drive(), in Python): call the Core, perform effects outside it, resume.
    print(f"host -> core: set_flow litresPerMin={a.litres}")
    step = core.api({"litresPerMin": a.litres}, now_ms())
    while step[0] == "effect":
        _, token, effect = step
        r = effect["Native"]["native"]["request"]
        print(f"core -> host: Effect #{token}: Native, function {r['function']}, register {r['register']}"
              + (f", value {r['value']}" if "value" in r else ""))
        step = core.resume(token, perform(effect), now_ms())
    print(f"core -> host: Done {json.dumps(step[1])}")


if __name__ == "__main__":
    main()
