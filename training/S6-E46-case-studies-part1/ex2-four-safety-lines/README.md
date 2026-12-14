# Example 2: four lines of a definition file, and what each one stops

**What it shows.** In the episode ([S6-E46: Case Studies, Part 1](../)), four lines of the AC controller's
`set-setpoint.json` carry the safety of a physical command: the input schema (16 to 30), `physical: true`, the guards
(10 seconds, 30 an hour) and the callers (people and AI, not other systems). [`four-lines.py`](four-lines.py) reads
the real file,
[`heart-core-rs/examples/ac-controller/custom/set-setpoint.json`](../../../heart-core-rs/examples/ac-controller/custom/set-setpoint.json),
prints those four lines, and puts requests through them: 22, a repeat too soon, 35, an extra argument, an AI, a peer,
and changes every 10 seconds until the hourly limit.

`four-lines.py` is a small model of the checks the reference Core makes when a command is invoked, in the same order
as `invoke` in [`api.rs`](../../../heart-core-rs/crates/heart-core/src/api.rs) (callers, then the input schema, then
the guards, then the gate of [`gate.rs`](../../../heart-core-rs/crates/heart-core/src/gate.rs)), with the same problem
codes and messages. It is **not** `heartd`: no Modbus, no tokens, no Actions, and every request that passes is taken
to be approved at once, so that the guards have something to count. The unit is taken to be in `suggest` mode, as the
AC guide ([`guides/AC-Temperature-Controller.md`](../../../guides/AC-Temperature-Controller.md), Step 7) starts it.
The real end-to-end test, [`conformance/case_ac_controller.py`](../../../heart-core-rs/conformance/case_ac_controller.py),
needs a built `heartd`.

## Prerequisites

- Python 3.8 or newer. No server is started, no port is used, and no Rust toolchain is needed.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run every command from this folder.

**1. The setpoint command's four lines, and the episode's requests.**

```sh
python3 four-lines.py
```

```text
com.example.hvac.set_setpoint  (heart-core-rs/examples/ac-controller/custom/set-setpoint.json)
1 inputSchema  celsius: integer, 16 to 30, nothing else
2 physical     true
3 guards       minIntervalSec 10, maxPerHour 30
4 callers      human, ai

    0 s  human {"celsius": 22}
        waits for proof of presence (a passkey); then runs
    5 s  human {"celsius": 23}
        409 guard-failed: Repeated too soon
   20 s  human {"celsius": 35}
        400 invalid-request: arguments/celsius: above maximum
   30 s  human {"celsius": 22, "fan": "high"}
        400 invalid-request: arguments/fan: not allowed
   40 s  ai    {"celsius": 21}
        waits for a person's approval (physical, from an AI); then runs
   60 s  peer  {"celsius": 21}
        403 capability-not-allowed: This caller kind may not use this capability
  100 s to 370 s: 28 more changes, 10 s apart, each waits for proof of presence (a passkey); then runs
        runs in the last hour: 30
  400 s  human {"celsius": 24}
        409 guard-failed: Hourly limit reached
```

**2. Another of the unit's commands: turn off.** Your own requests are `KIND@SECOND:ARGUMENTS`, with `KIND` one of
`human`, `ai` or `peer`.

```sh
python3 four-lines.py ../../../heart-core-rs/examples/ac-controller/custom/turn-off.json \
  'human@0:{}' 'human@10:{}' 'ai@40:{}' 'peer@50:{}' 'human@60:{"fan": "on"}'
```

```text
com.example.hvac.turn_off  (../../../heart-core-rs/examples/ac-controller/custom/turn-off.json)
1 inputSchema  no arguments at all
2 physical     true
3 guards       minIntervalSec 30
4 callers      human, ai

    0 s  human {}
        waits for proof of presence (a passkey); then runs
   10 s  human {}
        409 guard-failed: Repeated too soon
   40 s  ai    {}
        waits for a person's approval (physical, from an AI); then runs
   50 s  peer  {}
        403 capability-not-allowed: This caller kind may not use this capability
   60 s  human {"fan": "on"}
        400 invalid-request: arguments/fan: not allowed
```

**3. Your homework, checked.** Write your set-mode definition (modes cool, fan and dry, register 40022) as
`my-set-mode.json` in this folder. A quick start is a copy of the setpoint command to edit:

```sh
cp ../../../heart-core-rs/examples/ac-controller/custom/set-setpoint.json my-set-mode.json
```

Change its name, title, description, input schema, risk, physical flag, guards, callers and register, then put your
own requests through it, for example:

```sh
python3 four-lines.py my-set-mode.json 'human@0:{"mode": 1}' 'peer@60:{"mode": 1}'
```

**4. Then compare with the guide's own.** (It gives away one answer, so do step 3 first.)

```sh
python3 four-lines.py ../../../heart-core-rs/examples/ac-controller/custom/set-mode.json \
  'human@0:{"mode": 1}' 'ai@40:{"mode": 3}' 'human@50:{"mode": 5}' 'peer@60:{"mode": 1}'
```

```text
com.example.hvac.set_mode  (../../../heart-core-rs/examples/ac-controller/custom/set-mode.json)
1 inputSchema  mode: integer, one of 0, 1, 2, 3, nothing else
2 physical     true
3 guards       minIntervalSec 30
4 callers      human, ai

    0 s  human {"mode": 1}
        waits for proof of presence (a passkey); then runs
   40 s  ai    {"mode": 3}
        waits for a person's approval (physical, from an AI); then runs
   50 s  human {"mode": 5}
        400 invalid-request: arguments/mode: not an allowed value
   60 s  peer  {"mode": 1}
        403 capability-not-allowed: This caller kind may not use this capability
```

The guide's own command also has `0` for off (`"description"`: "0 off, 1 cool, 2 fan, 3 dry"), and no hourly limit.

## What to notice

- **35 never gets near the board.** It stops at the input schema, line 1, with `arguments/celsius: above maximum`.
  So does an argument nobody defined (`"fan": "high"`), because of `"additionalProperties": false`.
- **Line 2 decides who must say yes.** A person's own physical change waits for proof of presence, such as a passkey.
  The same change from an AI is treated as destructive, the one line of `gate.rs`, and waits for a person.
- **Line 3 protects the compressor.** A repeat after 5 seconds is refused, and so is the 31st change in an hour,
  whoever asks.
- **Line 4 keeps other systems out.** A peer, such as a building management system, is refused before anything else
  is looked at: `403 capability-not-allowed`.
- **No model, no prompt, no good intentions.** Every answer above comes from reading four lines of a JSON file.

## Clean up

```sh
rm -f my-set-mode.json
```

Nothing else was written. This example does not touch your `my-heart` folder.
