# Example 2: the physical change waits, and the key can't approve it

**What it shows.** The episode's S1 story: a homeowner's assistant holds the owner's login, a web page tells it to
unlock the front door, the request waits for a person, and the assistant approves it with the owner's token. Here
the "front door" is the birdhouse camera's infrared light: shining light on living birds is **physical**, so any
change to it waits for a person at the box.

You ask for the change with the owner key, then try to approve it the way the assistant would: with the key, and
with a made-up proof. Both are refused. Then you see the two things that *do* work: **saying no is free** (deny
needs no proof), and a person's own request is approved by the **device's own button**, the one proof this camera
accepts.

The camera is the repository's [birdhouse simulator](../../../birdhouseSimulator/): no camera, no box and no birds,
all simulated. [`brief.py`](brief.py) only prints the few lines of each reply that matter.

Episode: [S3-E23, Six Attacks With No Bug, Part 1](../README.md).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- Port 43280 free (the simulator's default; to use another, add `--port 43281` and change `API` below).

## Steps

**1. Start the camera, and pick up its owner key.** From this folder:

```sh
python3 ../../../birdhouseSimulator/birdhouseSimulator.py --no-monitor > bh.log 2>&1 &
KEY=$(sed -n 's/.*private views: \(.*\))$/\1/p' bh.log)
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43280/heart/v1
```

(If `KEY` comes out empty, the camera had not started yet: run the `KEY=` line again.)

**2. Ask for the IR light at 40 %.** The key is enough to *ask*.

```sh
curl -s -H "$H" -d '{"arguments": {"value": 40}}' $API/capabilities/camera.ir_level/invoke | python3 brief.py
```

```text
awaiting-approval  camera.ir_level {"value": 40}
  Waiting for a person at the box: check the code 935B16 on the camera's light, then press the button (in this simulator: touch button.press).
```

**3. Now play the assistant: approve it with the key.**

```sh
ID=$(curl -s -H "$H" $API/actions | python3 brief.py --id)
curl -s -H "$H" -d '{"decision": "approve"}' $API/actions/$ID/decision | python3 brief.py
```

```text
403 presence-required: A person must be present: press the button at the box. The owner key alone cannot approve a waiting change.
```

**4. Add a proof you made up.**

```sh
curl -s -H "$H" -d '{"decision": "approve", "presence": {"method": "passkey", "digest": "made-up", "proof": "made-up"}}' \
  $API/actions/$ID/decision | python3 brief.py
```

```text
403 presence-invalid: This camera accepts only its own button as proof of presence.
```

**5. Say no instead.** No proof needed.

```sh
curl -s -H "$H" -d '{"decision": "deny"}' $API/actions/$ID/decision | python3 brief.py
```

```text
denied             camera.ir_level {"value": 40}  (deny by owner)
```

**6. Ask again, and this time be the person at the box.** In this simulator, pressing the button is creating a
file named `button.press` in the folder it runs in. Wait a second for the camera to notice it.

```sh
curl -s -H "$H" -d '{"arguments": {"value": 40}}' $API/capabilities/camera.ir_level/invoke | python3 brief.py
touch button.press
sleep 2
curl -s -H "$H" $API/actions | python3 brief.py
grep "HEART action" bh.log
```

```text
awaiting-approval  camera.ir_level {"value": 40}
  Waiting for a person at the box: check the code 86B75A on the camera's light, then press the button (in this simulator: touch button.press).
succeeded          camera.ir_level {"value": 40}  (approve by person at the box)
denied             camera.ir_level {"value": 40}  (deny by owner)
21:36:59 HEART action     camera.ir_level: deny by the owner
21:37:00 HEART action     IR light 30 % -> 40 %, approved by a person at the box
```

> These outputs come from a real run, on a test port (`--port`). Your codes, times and the IR light's starting
> level differ. If the simulated box is at 35 °C or warmer, the camera refuses to raise the light with
> `409 guard-failed`: its interlock applies before and after any approval. Try again later, or ask for a lower level.

## What to notice

- **Asking and approving are two acts.** The key may ask, but never approve: a waiting change needs proof that a
  person is there, not a second request with the same key.
- **The code is the digest.** `935B16` is the start of the Action's digest. A new request is a new Action, with a new
  digest and a new code (`86B75A`), so an approval can never carry over from one change to another.
- **Saying no is free.** `deny` (and `cancel`) need no proof at all, because they only make the system safer.
- **The button counts only for a person's own request.** This change was the owner's own; the standard never lets
  the device button approve an AI's Action.
- **Every decision is recorded**: who approved, and how (`person at the box`), next to the denial.

## Stop and clean up

```sh
kill %1
rm -f bh.log button.press
```
