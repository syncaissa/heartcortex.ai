# Example 3: be the host, through the pump station's effects

**What it shows.** In the episode ([S5-E42: The Reference Implementation in Rust, Part 1](../)), the Core has no
I/O: every call returns a `Step`, either `Done` or an `Effect` with a token, and the host performs the effect and
resumes. Then we follow one request: a person sets a pump's flow to 40. The Core hands back *read the interlock*,
then *write 40*, and the daemon sends it as Modbus function 6 to register 40021.

Here **you are the host**. [`host.py`](host.py) has the two halves of the Rust design, in Python:

- `ToyCore`, a **stand-in** for `heart-core` in the same sans-I/O style: no socket, no file, no clock. It applies
  only the checks in the pump's own definition files,
  [`set-flow.json`](../../../heart-core-rs/examples/pump-station/custom/set-flow.json) (an integer from 0 to 120,
  and the interlock "tank level > 10") and
  [`tank-level.json`](../../../heart-core-rs/examples/pump-station/custom/tank-level.json), and answers with the
  real Core's codes for them. It takes the person's passkey approval as already given. The real Core does far more
  (scope, clearance, the gate, proof of presence).
- `drive()`, the host's loop, as in heartd's `runtime.rs`, with a Modbus TCP client framed as heartd's
  `adapters.rs` frames it.

The device is the repository's own pump simulator,
[`simulator.py`](../../../heart-core-rs/examples/pump-station/simulator.py), on port 1502.

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. Nothing to install.
- The repository cloned (see [the training README](../../README.md)). No Rust toolchain is needed.
- Port 1502 free on 127.0.0.1. (Our test ran the simulator on another port, with `PUMP_PORT` set to it for
  `host.py`; all other output was the same.)

## Steps

Run every command from this folder, in one terminal.

**1. Start the simulated pump.**

```sh
python3 ../../../heart-core-rs/examples/pump-station/simulator.py &
```

```text
Pump simulator on 127.0.0.1:1502
```

**2. Set the flow to 40.**

```sh
python3 host.py 40
```

```text
host -> core: set_flow litresPerMin=40
core -> host: Effect #1: Native, function 3, register 40001
  host: Modbus function 3, register 40001 -> {'registers': [1824]}
core -> host: Effect #2: Native, function 6, register 40021, value 40
  host: Modbus function 6, register 40021 -> {'written': 40}
core -> host: Done {"status": 200, "action": "succeeded", "device": {"written": 40}}
```

Register 40001 holds the tank level in tenths of a centimetre: 182.4 cm, above 10, so the Core hands back the write.

**3. Ask for 150.**

```sh
python3 host.py 150
```

```text
host -> core: set_flow litresPerMin=150
core -> host: Done {"status": 400, "code": "invalid-request", "why": "litresPerMin must be an integer from 0 to 120"}
```

**4. Answer the effect yourself, as a test does.** `--fake-tank 8` answers *read the tank* with 8 cm without asking
the device; `--garbage` answers with something that is not a reading at all.

```sh
python3 host.py 40 --fake-tank 8
python3 host.py 40 --garbage
```

```text
host -> core: set_flow litresPerMin=40
core -> host: Effect #1: Native, function 3, register 40001
  host: FAKED the answer (no device asked) -> {'registers': [80]}
core -> host: Done {"status": 409, "code": "guard-failed", "why": "interlock: tank level 8.0 is not > 10"}
host -> core: set_flow litresPerMin=40
core -> host: Effect #1: Native, function 3, register 40001
  host: GARBAGE answer (no device asked) -> {'oops': 'not a register'}
core -> host: Done {"status": 409, "code": "guard-failed", "why": "Could not be checked: com.acme.tank.level > 10"}
```

## What to notice

- **The Core decided; the host only performed.** The range, the interlock and the order of the two Modbus requests
  all came from the Core's side. The host never chose a register or a value: it carried out what it was handed and
  resumed with the token.
- **150 never reached the device** (step 3): it was refused at the schema, before any effect was handed out.
- **The write waits for the read.** Only after the interlock's live value came back did the Core hand out *write
  40*. With a low tank (step 4) there is no second effect at all.
- **A test can answer an effect with anything, even garbage**, and the Core must stay safe. The real Core does the
  same: "A check that cannot be read counts as failed" (`api.rs`), with `409 guard-failed`. This is how the Rust
  tests feed hostile device and model replies back through `Core::resume`.
- **The clock is an argument.** `api()` and `resume()` take `now_ms` from the host; the Core never reads a clock.
- **A stand-in, not the Core.** `ToyCore` follows the shape of `heart-core` and the pump's real definitions, but it
  skips the gate and the approval. In the real flow the first answer is `202`, waiting, until the person approves
  with a passkey.

## Clean up

Stop the simulator (it is job 1 in this terminal):

```sh
kill %1
```

`host.py` writes no files.
