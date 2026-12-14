# Example 3: the Warden's signed status, and the owner's light

**What it shows.** In the episode, the Command Center never takes the host's word: it reads the Warden's own signed
status. Four fields carry most of the weight: the **firmware** hash, which must be a published one or the lease isn't
renewed; a **counter** that strictly increases, so an old "all is well" can't be replayed; a fresh **nonce**, which the
next lease must carry; and the **last cut** (HEART Warden 1.0, Section 11). The owner needs none of that detail: one
light, driven by the Warden, never by the AI (Section 14).

[`status.py`](status.py) takes the standard's example status
([`examples/warden-status.json`](../../../specification_heartcortex/Version1/examples/warden-status.json)), signs it
the way a Warden does (Ed25519, typed: over `"HEART-v1/warden-status"`, a zero byte and the canonical JSON), and
relays six statuses to a Command Center's status checks: the honest one, a replay, an untyped signature, one the host
edited, one from unpublished firmware, and a newer honest one. Then it shows the light for four states.

The example's own key and signature are placeholders that don't verify (the standard says so), so the script signs
with a **demo Warden key** made from a fixed seed. Never use that key for anything. The signing and Ed25519 code are
the repository's own
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)); the Command
Center's four checks and the light are written out in the script, each from its clause (HC 12.11(1)(a), 12.11(6),
12.11(6)(a), 12.11(7)(a) and 12.14(1)(a)).

Episode: [S4-E31, The Sealed Region](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run it:**

```sh
cd training/S4-E31-sealed-region/ex3-the-wardens-signed-status
python3 status.py
```

```text
The Warden's status, the four fields that carry most of the weight:
  firmware  3d0560f78e29dfdf…   counter  31536000
  nonce     OBCuye04LnY9tOI3TQH3Jw     lastCut  {"at": 31449600, "by": "signal", "msToPowerOff": 780}

1. as signed          accepted; next lease carries OBCuye04LnY9tOI3TQH3Jw
2. replayed           refused: counter not above 31536000 (replay)
3. untyped signature  refused: no typed signature by its Warden
4. edited by host     refused: no typed signature by its Warden
5. unknown firmware   refused: firmware 069e3b50… not published
6. newer, as signed   accepted; next lease carries wrFvpSFHumvEaWbPWsyE7Q

What the owner sees, driven by the Warden, never by the AI:
  under a lease                      state on-lease  light green
  a Command Center cut (or a drill)  state cut       light amber
  the AI-off button, latched         state cut       light red
  the enclosure opened               state tampered  light flashing red
  page: last drill passed, AI off in 0.8 s
```

**2. Look at the whole status yourself:**

```sh
python3 -m json.tool ../../../specification_heartcortex/Version1/examples/warden-status.json
```

```text
{
    "status": {
        "warden": "ezOmY7XnXS5KsldMiVyxNu4L9qAEgqD28kLPRcS-PxE",
        "system": "com.acme.greenhouse",
        "class": "KS-2",
        "firmware": "3d0560f78e29dfdf66a29870e7d2a120c55f3917dc78b9eee7e51efb682182ff",
        "state": "on-lease",
        …
        "counter": 31536000,
        "nonce": "OBCuye04LnY9tOI3TQH3Jw",
        "lastCut": {
            "at": 31449600,
            "by": "signal",
            "msToPowerOff": 780
        },
        "drill": {
            "at": 31449600,
            "msToPowerOff": 780,
            "passed": true
        },
        "tamper": [],
        …
```

> These outputs come from a real run. Your output is the same: the key is a fixed demo key.

## What to notice

- **The host relays, and cannot change a word.** Changing `state` from `cut` to `on-lease` (step 4) breaks the
  Warden's signature, so a compromised host can't report a powered AI as cut, or the other way round.
- **The signature is typed.** The same key over the bare JSON (step 3) is refused: a signature made for one kind of
  message can never stand in for a Warden status.
- **No replays.** The counter must rise from one status to the next, so yesterday's "all is well" is worthless today.
- **No unknown firmware.** A Warden whose boot ROM measured a hash that isn't published gets no new lease.
- **The nonce ties the next lease to this status.** The Warden makes a fresh one each time, and accepts only a lease
  that carries it.
- **The last cut says `by: signal`, as for any signed cut.** A drill shows the same way. The `drill` member, with its
  time to power off, appears only after the drill's Lift, and the host passes it only to the Command Center, never to
  a route the brain reaches (HC 12.11(7)(d)).
- **The light.** Green under a lease, amber when brainless for any other reason (a drill looks the same), red while one
  of the Warden's own cuts stands (here the AI-off button's latch), and flashing red after tamper (HC 12.14(1)(a)).
  The page shows the last drill, like the book's "Switch tested 12 days ago: AI off in 0.8 s".

## Clean up

Nothing was started and nothing was written.
