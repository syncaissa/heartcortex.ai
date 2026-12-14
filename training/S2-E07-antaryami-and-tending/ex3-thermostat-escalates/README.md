# Example 3: the thermostat, from Card to escalation

**What it shows.** [S2-E07](../README.md) follows the book's thermostat: the boiler locks out, and after two minutes
of calling for heat with no flame, Antaryami sees the main job lost. Tending raises a critical alarm,
`system.main-function-lost`, with a plain explanation; the status becomes `failing`; and because the HEART can't
light a boiler and must not reset its lockout, it escalates to a person.

Here you run the repository's thermostat simulator
([`../../../thermostatSimulator/`](../../../thermostatSimulator/README.md)) with its staged boiler fault, sped up 10
times, and read what its HEART says: the Card, the Pulse, the alarm as anyone sees it and as the owner sees it, and
the Rhythm event the alarm gives as evidence. It is a simulation: no real thermostat, boiler or home is involved.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free (stop any HEART from Examples 1 and 2).

## Steps

Run every command from this folder, in one terminal.

**1. Start the thermostat** with only the boiler fault staged, at 10 times speed. `--no-monitor` keeps everything on
your machine. Its console goes to `sim.log`:

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --scenario boiler --speed 10 2> sim.log &
```

**2. Read its Card:** who it is.

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool
```

```text
{
    …
    "type": "heart.card",
    …
    "data": {
        "system": {
            "id": "org.heartaispec.demo.thermostat",
            "name": "Smart Thermostat Simulator (demo, controls no real heating)",
            "version": "1.0.1"
        },
        "featureSet": "basic",
        "bindings": [
            "http-server"
        ],
        …
        "pulse": {
            "intervalSec": 30
        },
        …
        "shares": {
            "pulse": "public",
            "arrhythmia": "public",
            …
            "rhythm": "private"
        },
        "autonomy": {
            "level": 3
        },
        …
    }
}
```

**3. Wait for the fault,** about 75 seconds after the start, then read the Pulse and the alarm at once (the
`until` line waits for you):

```sh
until grep -q "HEART critical" sim.log; do sleep 1; done; grep "HEART critical" sim.log
curl -s -w 'HTTP %{http_code}\n' http://127.0.0.1:43278/heart/v1/pulse
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool
```

```text
21:19:35 HEART critical system.main-function-lost: The boiler does not heat when the thermostat calls for heat. Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.
{
 …
 "type": "heart.pulse",
 …
 "heartprivacy": "public",
 "data": {
  …
  "status": "failing",
  "sequence": 75,
  "intervalSec": 30
 }
}HTTP 200
{
    "items": [
        {
            …
            "heartprivacy": "public",
            "data": {
                "id": "f03d8a46-2024-453c-993b-53820c0f136e",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
                "detectedAt": "2026-12-14T21:19:35Z"
            }
        }
    ]
}
```

**4. Read the alarm as the owner.** The staged fault ends after about 20 more seconds ("fixed by the installer").
The simulator printed an owner key at the start; take it from `sim.log`:

```sh
until grep -q "HEART resolved" sim.log; do sleep 1; done; grep "HEART resolved" sim.log
KEY=$(sed -n 's/.*owner key for private views: \([^)]*\)).*/\1/p' sim.log)
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool
```

```text
21:19:56 HEART resolved   system.main-function-lost: the boiler does not heat when the thermostat calls for heat
{
    "items": [
        {
            …
            "heartprivacy": "internal",
            "data": {
                "id": "f03d8a46-2024-453c-993b-53820c0f136e",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "resolved",
                "detectedAt": "2026-12-14T21:19:35Z",
                "summary": "The boiler does not heat when the thermostat calls for heat",
                "explanation": "Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.",
                "cause": {
                    "text": "No ignition or a boiler lockout",
                    "confidence": "medium"
                },
                "evidence": [
                    3
                ],
                "resolvedAt": "2026-12-14T21:19:56Z"
            }
        }
    ]
}
```

**5. Check the evidence** in the Rhythm, the event log. It is private, so it needs the owner key:

```sh
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:43278/heart/v1/rhythm | python3 -m json.tool
curl -s http://127.0.0.1:43278/heart/v1/rhythm
```

```text
{
    "items": [
        {
            …
            "type": "heart.rhythm",
            …
            "heartprivacy": "internal",
            "data": {
                "sequence": 3,
                "name": "state.readings",
                "category": "state",
                "summary": "The readings behind system.main-function-lost",
                "attributes": {
                    "roomTemperature": 18.09,
                    "target": 20.0,
                    "callForHeat": true,
                    "boilerFiring": false,
                    "boilerLockout": true,
                    …
                }
            }
        },
        {
            …
            "data": {
                "sequence": 2,
                "name": "window.closed",
                "category": "domain",
                "summary": "The window was closed"
            }
        },
        …
    ]
}
{
 "type": "https://heartcortex.ai/problems/unauthenticated",
 "title": "unauthenticated",
 "status": 401,
 "detail": "Actions and the Rhythm are private: send the owner key",
 "code": "unauthenticated"
}
```

> These outputs come from a real run. That run used a test port (`--port`), so the Card's `endpoints.api` showed
> that port; on the default you see 43278. Your IDs, times, key and readings differ.

## What to notice

- **The Card has the four required boxes:** `system`, `featureSet`, `bindings` and `pulse`. (This simulator promises
  autonomy level 3, because it also takes changes through the gate, which Season 3 covers; the book's guide claims
  level 1. The fault handling you see here is the same.)
- **Failing, and still HTTP 200.** The Pulse's body says `failing` while the critical alarm is open, as in Example 1.
- **Anyone sees the code; the owner sees the words.** The public alarm has the code, severity and status. The owner's
  view adds the plain explanation, a cause with a `confidence`, and `evidence`.
- **Escalate, never improvise.** The explanation ends "No fix HEART can make: it never resets a boiler." The alarm's
  status is `escalated`: it was handed to a person (here, the console line stands in for the owner's app and the
  wall unit's display).
- **Evidence can be audited.** `evidence: [3]` points to Rhythm event 3, `state.readings`: call for heat on, boiler
  not firing, lockout. Anyone with the owner key can check the HEART's reasoning against the record.
- **The event is not the fault.** `state.readings` is an event in the Rhythm; the alarm carries a proper fault code.
- **The alarm is resolved, not deleted.** The same `id` goes from `escalated` to `resolved`, with `resolvedAt`.

## Stop and clean up

```sh
kill %1
rm sim.log
```

Check with `jobs`: nothing should be listed. The simulator writes no other file with `--no-monitor`.
