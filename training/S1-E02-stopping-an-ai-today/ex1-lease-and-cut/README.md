# Example 1: a brain under a Lease, and a Cut

**What it shows.** The episode's key idea: *a stop must live outside the thing it stops*. The greenhouse simulator is
started with its brain switch on. Its brain may be used only while it holds a short **Lease**, signed by a Command
Center outside the greenhouse and renewed again and again. Then you, the owner, sign a **Cut** with a key that only
you hold. The greenhouse's HEART checks the signature, takes the brain away at once, and says so: it is now
**Brainless**, and it raises the alert `ai.brain-revoked`. The AI holds no key, so it can neither make a Cut nor
fake one.

**Prerequisites.** Python 3.8 or newer and `curl`. One terminal.

Two small helpers in this folder, standard library only:

- `mini_cc.py` is a tiny local Command Center. It answers the greenhouse's hello with its five public keys, and
  answers each renewal with a 30-second Lease signed with its lease key. While the greenhouse reports a cut, it gives
  no lease, as a real Command Center does. It holds no AI model and is a teaching aid, not the real Command Center
  (that one needs Node; see the greenhouse README, section 8).
- `owner.py` is the owner's own cut key. `new` makes it and prints its public half, `cut` prints a signed Cut, and
  `lift` prints a signed Lift (used in Example 2).

Both sign with the repository's own standard-library Ed25519 code
(`../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py`).

## Steps

**1. Set up.** Open the terminal in this folder (`training/S1-E02-stopping-an-ai-today/ex1-lease-and-cut`). Note
where the repository and this folder are, then work in a scratch folder, so the state files, keys and the
greenhouse's "button" file stay out of the repository:

```sh
export REPO="$(cd ../../.. && pwd)" EX="$(pwd)"
mkdir -p /tmp/heart-e02 && cd /tmp/heart-e02
```

**2. Start the Command Center** (port 8787), in the background, its log in `cc.log`:

```sh
python3 "$EX/mini_cc.py" > cc.log 2>&1 & CC=$!
```

**3. Start the greenhouse.** `--brain-owner-key` pins your owner key's public half, made here by `owner.py new`.
`--command-center` turns the brain switch on. The brain switch needs a monitor site to say hello to, so
`--monitor-url` points at the same local Command Center instead of `--no-monitor`: nothing is sent beyond your
machine. `--seed 1` repeats the same simulated greenhouse.

```sh
python3 "$REPO/greenhouseSimulator/greenhouseSimulator.py" --seed 1 \
  --monitor-url http://127.0.0.1:8787 --command-center http://127.0.0.1:8787 \
  --brain-owner-key "$(python3 "$EX/owner.py" new)" > gh.log 2>&1 & GH=$!
```

(`gh.log` also shows a "register this simulated greenhouse" box with a claim code. That is for a real monitor site;
ignore it here.)

**4. See the Lease.** Give it a few seconds:

```sh
sleep 5; cat cc.log; grep "HEART has a brain" gh.log
```

```
18:59:26 CC: mini Command Center on http://127.0.0.1:8787 (leases of 30 s; Ctrl-C to stop)
18:59:26 CC: hello from device 58f6f39c9c62220c: it pins this Command Center's five keys
18:59:27 CC: lease 679d6a56 for 30 s, answering nonce SQrKJF… at cut epoch 0
18:59:27 HEART has a brain: lease for explain, propose, plan from the Command Center, 30 s, mock/greenhouse@1, answering nonce SQrKJF… at cut epoch 0
```

**5. Ask the HEART about its brain, as the owner.** The owner key is in `gh.log`:

```sh
H="Authorization: Bearer $(grep -o 'private views: [^)]*' gh.log | cut -d' ' -f3)"
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/brain
```

```
{
 …
 "type": "heart.brain",
 …
 "heartprivacy": "internal",
 "data": {
  "state": "leased",
  "since": "2026-12-14T18:59:27Z",
  "restoreNeedsOwner": true,
  …
  "cutEpoch": 0,
  "cuts": [],
  "lease": {
   "id": "679d6a56-d44a-44ce-b390-de9cf63a411b",
   "models": [ { "id": "mock/greenhouse", "version": "1" } ],
   "uses": [ "explain", "propose", "plan" ],
   "expiresAt": "2026-12-14T18:59:57Z"
  }
 }
}
```

**6. Cut the brain.** Sign a Cut with your owner key and send it to the greenhouse. No password or token is needed:
a Cut can only lower risk, and it counts only if it is signed with a key the greenhouse pinned.

```sh
python3 "$EX/owner.py" cut > cut.json
curl -s -X POST -d @cut.json http://127.0.0.1:43278/heart/v1/brain/signal
```

`cut.json` (the signed Cut):

```
{"signal": {"type": "cut", "id": "4111ba4f-0909-481a-b166-371d01d9e8a0", "kind": "brain-off", "scope": "device:org.heartaispec.demo.greenhouse", "at": "2026-12-14T18:59:31Z", "system": "org.heartaispec.demo.greenhouse", "by": "owner", "key": "VkCP9hCIYb0kxyLaq8izINCmnxTTpEmqdwLf7qZgoTo", "reason": "the owner takes the AI away"}, "signature": "I0oxJGgzSTXY…L7Y0DA"}
```

The HEART's answer:

```
{
 …
 "type": "heart.brain",
 …
 "heartprivacy": "public",
 "data": {
  "state": "brainless",
  "why": "brain-off"
 }
}
```

**7. See what the HEART says about it:**

```sh
grep -E "cut by the owner|BRAINLESS|ai.brain-revoked" gh.log
```

```
18:59:31 HEART: a brain-off cut by the owner (checked: signed as a cut with the pinned key; no clock decides a cut). It stays until its Lift. Cut epoch 1. Cuts from others in 24 hours: 0 of 4. the owner takes the AI away
18:59:31 HEART is BRAINLESS (brain-off): it consults no brain. Minimum Tending, the schedule, adopted Playbooks and what people approved carry on
18:59:31 HEART warning  ai.brain-revoked: The brain was cut: running without a brain. The HEART consults no brain until a new lease comes. It still notices, explains and tells you; the controller keeps watering on its schedule; changes a person approved carry on. A cut stays until its Lift; the owner approves the Lift at the greenhouse.
```

**8. Anyone nearby can see that the brain was cut,** with no key at all:

```sh
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | grep '"code"'
```

```
    "code": "ai.brain-revoked",
```

Leave both programs running and go on to [Example 2](../ex2-brainless-then-lift/).

## What to notice

- The Lease comes from **outside** the greenhouse, and it is short: 30 seconds. The greenhouse renews it when a third
  is left, each time with a fresh nonce that the new Lease must echo, so an old Lease can't be replayed.
- The Cut is checked by the greenhouse, not by the AI: "signed as a cut with the pinned key". The AI never sees your
  key, so it can't sign a Cut, or anything that would undo one.
- The Cut ends the Lease at once. It does not wait for the Lease to run out.
- The public view says only `brainless` and why. The lease details are for the owner.
- The cut "stays until its Lift". The greenhouse README (section 8) explains that it is kept in the greenhouse's
  state file, so a restart forgets nothing.

## Ports

The Command Center uses port 8787 and the greenhouse's HEART API port 43278. Both take `--port` if those are busy
(this example was tested with other ports; the output is otherwise the same). If you change the Command Center's
port, change both URLs in step 3.

## Stop and clean up

If you go on to Example 2, do this at its end instead. Otherwise:

```sh
kill $CC $GH
cd .. && rm -rf /tmp/heart-e02
```
