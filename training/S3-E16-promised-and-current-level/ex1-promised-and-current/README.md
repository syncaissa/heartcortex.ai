# Example 1: one number in the Card, another in the Pulse

**What it shows.** [S3-E16, Promised Level, Current Level](../README.md) keeps two numbers apart. The **promised**
level is stated once, in the Card (`autonomy.level`). The **current** level is what the system can do right now, and
it is reported in the Pulse (`autonomy.current`), with `limitedBy` saying why whenever it is below the promise. The
**mode** is never set: it follows from the current level (0 to 2 observe, 3 suggest, 4 and 5 act).

Here you read all of them from the online shop simulator, the same shop as the episode's night story. It promises
A4, its owner adopted three Playbooks, and at A4 the mode is `act`: when a worker hangs, the restart Playbook runs on
its own. [`levels.py`](levels.py) prints the numbers side by side.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` to the simulator and use that port below.

## Steps

Run everything from this folder.

**1. Start the shop.** The `stuck` scenario hangs worker 3 after one simulated minute; `--speed 5` makes that about
12 real seconds. `--no-monitor` keeps everything on your machine.

```sh
python3 ../../../onlineShopSimulator/onlineShopSimulator.py --no-monitor --scenario stuck --speed 5 > shop.log 2>&1 &
sleep 2
KEY=$(grep -o 'private views: [^)]*' shop.log | cut -d' ' -f3)
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
```

`KEY` is the owner key the simulator printed: it opens the internal views.

**2. The promise, in the public Card.**

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | grep -A2 '"autonomy"'
```

```text
  "autonomy": {
   "level": 4
  },
```

**3. The current level is not public.** Anyone may read the Pulse, but `autonomy` is an internal field:

```sh
curl -s $API/pulse | grep -c autonomy
```

```text
0
```

The owner's Pulse has it:

```sh
curl -s -H "$H" $API/pulse | python3 -m json.tool | grep -A3 '"autonomy"'
```

```text
        "autonomy": {
            "max": 4,
            "current": 4
        }
```

No `limitedBy`: the current level is not below the promise.

**4. Both levels, the ceiling and the mode, side by side.**

```sh
KEY=$KEY python3 levels.py
```

```text
promised  (Card autonomy.level)     A4
ceiling   (max, set by a person)    A4
current   (Pulse autonomy.current)  A4
limitedBy                           -
mode      (follows from current)    act
lowest of ceiling and promise       A4  (current matches)
```

**5. At A4 the mode is act: the Playbook runs on its own.** Wait about 20 seconds after step 1, then:

```sh
grep -E "hangs|HEART (tending|fixed)" shop.log
```

```text
21:24:39 shop: worker 3 hangs (staged: a request that never finishes)
21:24:46 HEART tending  software.crashed: A web worker has stopped answering. Worker 3 has not answered for 35 s. Its requests time out. Playbook restart-stuck-worker will act.
21:24:46 HEART fixed    software.crashed: Playbook restart-stuck-worker ran restartWorker({"worker": 3}): {"worker": 3, "was": "stuck", "now": "ok"}
```

The record of what it did, and who did it:

```sh
curl -s -H "$H" $API/actions | python3 -m json.tool | grep -E '"(capability|status|risk|kind|id)"' | tail -n 5
```

```text
                "capability": "restartWorker",
                "status": "succeeded",
                "risk": "write",
                    "kind": "rule",
                    "id": "restart-stuck-worker"
```

> These outputs come from a real run. That run used a test port; on the default you see 43278, as above. Your times
> and IDs differ.

## What to notice

- **Two numbers, two places.** The promise is public and stated once (the Card). The current level is internal and
  live (the owner's Pulse): it is what the system can do *now*.
- **The funnel.** The current level is the lowest of the ceiling a person set (`max`), the promise, and what the
  system can deliver now. Here all three are 4, so it is A4 and `limitedBy` is left out.
- **Nobody set the mode.** `act` follows from A4. That is why the Playbook ran without asking: a `write` from a
  `rule`, on its own allowlist entry, inside its envelope.
- **A4, not A5.** What acts here are the owner's adopted rules. An AI's write runs on its own only at level 5:
  [Example 3](../ex3-look-it-up/) finds that one line in the reference Core's gate.

## Stop and clean up

```sh
kill %1
rm -f shop.log
```

Example 2 starts a fresh shop of its own.
