# Example 2: Stop lowers it with a key; only a person raises it again

**What it shows.** In [S3-E16, Promised Level, Current Level](../README.md), lowering the ceiling needs only the
right to tend the system, and no approval. Raising it is destructive: it must be done by a person, with proof of
presence, because raising lets the system act on its own later, with nobody asked. And after Stop, only a person
starts automatic action again.

This is the end of the episode's night story, in the online shop simulator: Stop at half past two, a passkey at
seven. You press Stop with the owner key, watch the current level fall to A2 with `limitedBy: stopped` and the mode
turn to `observe`, see the restart Playbook refused when a worker hangs, and then try to raise the ceiling back to 4:
with the key alone it is refused, and with a person at the server it works. In this simulator the "person at the
server" is a file, `button.press`, standing for a press on the device itself.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free (stop Example 1's shop first). If it is taken, add `--port 43279` to the simulator and use that
  port below.
- This example uses [`levels.py`](../ex1-promised-and-current/levels.py) from Example 1; you do not need to have run
  Example 1.

## Steps

Run everything from this folder.

**1. Start a fresh shop.** Worker 3 will hang about 12 seconds from now.

```sh
python3 ../../../onlineShopSimulator/onlineShopSimulator.py --no-monitor --scenario stuck --speed 5 > shop.log 2>&1 &
sleep 2
KEY=$(grep -o 'private views: [^)]*' shop.log | cut -d' ' -f3)
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
```

**2. Press Stop, before the worker hangs.** Only the owner key, no approval, and it takes effect at once:

```sh
curl -s -X POST -H "$H" $API/tending/stop | grep -E '^  "(max|current|mode|reason)"'
```

```text
  "max": 2,
  "current": 2,
  "mode": "observe",
  "reason": "Stop pressed by the owner"
```

```sh
KEY=$KEY python3 ../ex1-promised-and-current/levels.py
```

```text
promised  (Card autonomy.level)     A4
ceiling   (max, set by a person)    A2
current   (Pulse autonomy.current)  A2
limitedBy                           stopped
mode      (follows from current)    observe
lowest of ceiling and promise       A2  (current matches)
```

The promise has not changed. The current level has.

**3. The worker hangs: the Heart still notices and explains, but does not act.** Wait about 20 seconds, then:

```sh
grep -E "STOP|hangs|Escalated" shop.log
curl -s -H "$H" $API/actions | grep -E '"(capability|status|error)"'
```

```text
21:27:55 HEART          STOP pressed: Playbooks no longer act. Noticing and escalating go on.
21:28:04 shop: worker 3 hangs (staged: a request that never finishes)
21:28:11 HEART warning  software.crashed: A web worker has stopped answering. Worker 3 has not answered for 35 s. Its requests time out. Escalated: Automatic action is stopped: a person must fix this.
    "capability": "restartWorker",
    "status": "denied",
    "error": "autonomy-stopped: automatic action was stopped by the owner"
```

**4. Try to raise the ceiling with the key alone.** Every change carries an `Idempotency-Key`:

```sh
curl -s -X PUT -H "$H" -H "Idempotency-Key: $(python3 -c 'import uuid; print(uuid.uuid4())')" \
     -d '{"max":4}' $API/tending/autonomy | grep -E '"(status|code|detail)"'
```

```text
 "status": 403,
 "code": "presence-required",
 "detail": "Turning automatic action back on needs a person at the server: run `touch button.press` in its working directory, then send this again"
```

**5. A person at the server, then the same request.**

```sh
touch button.press
curl -s -X PUT -H "$H" -H "Idempotency-Key: $(python3 -c 'import uuid; print(uuid.uuid4())')" \
     -d '{"max":4}' $API/tending/autonomy | grep -E '^  "(max|current|mode)"'
```

```text
  "max": 4,
  "current": 4,
  "mode": "act",
```

A few seconds later the Playbook acts on the worker that is still stuck:

```sh
grep -E "back on|HEART fixed" shop.log
KEY=$KEY python3 ../ex1-promised-and-current/levels.py
```

```text
21:28:15 HEART          a person turned automatic action back on: Playbooks act again.
21:28:16 HEART fixed    software.crashed: Playbook restart-stuck-worker ran restartWorker({"worker": 3}): {"worker": 3, "was": "stuck", "now": "ok"}
promised  (Card autonomy.level)     A4
ceiling   (max, set by a person)    A4
current   (Pulse autonomy.current)  A4
limitedBy                           -
mode      (follows from current)    act
lowest of ceiling and promise       A4  (current matches)
```

> These outputs come from a real run. That run used a test port; on the default you see 43278, as above. Your times
> differ. The press in `button.press` is used once, and only within 2 minutes.

## What to notice

- **Lowering is easy.** Stop needed only the owner key. The worst a wrong lowering can do is make the system ask a
  person more often: here, the stuck worker was escalated instead of fixed.
- **Stop is not an emergency stop.** The shop kept serving customers, and the Heart kept noticing, explaining and
  escalating. Only automatic action ended.
- **Raising is hard.** The same key that pressed Stop could not undo it: `403 presence-required`. Only a person,
  present, gave the freedom back.
- **The mode followed the level both ways.** Nobody set `observe` or `act`; they came from A2 and A4.
- **This simulator is simpler than the standard.** It offers a `max` of 0 to 2 (the same as Stop) or 4, and its only
  proof of presence is the button file. A real product takes a passkey sent with the request, or waits for another
  person to approve the change.

## Stop and clean up

```sh
kill %1
rm -f shop.log button.press
```
