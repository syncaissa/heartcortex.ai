# Example 2: Brainless, but still working; then the Lift

**What it shows.** The rest of the episode's timeline: *the kill switch cuts the AI, never the machine*. After the
Cut from Example 1, the Command Center gives the greenhouse no new Lease. Yet the greenhouse goes on with its main
job: the controller keeps watering on its schedule, and the HEART keeps noticing and reporting. That is
**Brainless**, a defined, safe state, not a crash. Then you try to give the brain back with a Lift signed by the
wrong key (what an AI might try), and it is refused. Your real **Lift** waits until you are present at the
greenhouse, and once you press its button the brain comes back, under a fresh Lease.

**Prerequisites.** Example 1 done, with the Command Center and the greenhouse still running, in the **same terminal**
(so `$EX`, `$H`, `$CC` and `$GH` are still set) and still in `/tmp/heart-e02`. If you are starting fresh, do
Example 1's steps 1 to 7 first.

## Steps

**1. The Command Center now gives no Lease.** The greenhouse still renews, and reports the cut it holds, so the
Command Center sends no Lease. Wait for the next renewals:

```sh
sleep 25; tail -n 3 cc.log
```

```
19:00:07 CC: lease 5c2a33b8 for 30 s, answering nonce 7Q2tpU… at cut epoch 0
19:00:27 CC: renewal at cut epoch 1 reports 1 cut(s): NO lease
19:00:32 CC: renewal at cut epoch 1 reports 1 cut(s): NO lease
```

**2. The greenhouse goes on working.** Every 15 seconds it logs one status line: the time in the greenhouse, the
temperature, each zone's soil moisture and minutes of watering a day, the tank, the pump and the HEART's status:

```sh
grep "· HEART" gh.log | tail -n 3
```

```
19:00:06 06:00 · 16.0 °C · soil z1 48.6%/30m z2 52.1%/30m z3 39.6%/30m · tank  88% · pump  32 °C · link up · mode observe · HEART healthy
19:00:21 06:15 · 15.8 °C · soil z1 48.9%/30m z2 52.8%/30m z3 40.7%/30m · tank  90% · pump  32 °C · link up · mode observe · HEART degraded
…
```

Run it again a little later, and new lines keep coming, with the watering schedule (`30m`) unchanged.

**3. Ask the Pulse and the alerts.**

```sh
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/pulse | grep -E '"status"|"limitedBy"'
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | grep '"code"'
```

```
  "status": "degraded",
   "limitedBy": "brain-cut"
    "code": "performance.overshoot",
    "code": "performance.overshoot",
    "code": "ai.brain-revoked",
```

`degraded` is not caused by the cut. This simulated greenhouse always starts with zones 1 and 2 too wet, and the
HEART notices it (`performance.overshoot`): it is still noticing and telling you, without a brain. The cut shows up
as `limitedBy: "brain-cut"`: the HEART's autonomy is held down because its brain is gone.

**4. A Lift signed with the wrong key is refused.** Make a second key in a folder `ai/`, as an AI with its own key
might, and sign a Lift of your cut with it:

```sh
mkdir -p ai && (cd ai && python3 "$EX/owner.py" new > /dev/null && cp ../last-cut.txt . \
  && python3 "$EX/owner.py" lift > ../forged-lift.json)
curl -s -X POST -d @forged-lift.json http://127.0.0.1:43278/heart/v1/brain/lift
```

```
{
 "type": "https://heartcortex.ai/problems/signature-invalid",
 "title": "signature invalid",
 "status": 403,
 "detail": "The Lift is not signed by the owner key that made the cut",
 "code": "signature-invalid"
}
```

**5. Your own Lift waits for you.** Sign a Lift with your real owner key and send it:

```sh
python3 "$EX/owner.py" lift > lift.json
curl -s -o /dev/null -w 'HTTP %{http_code}\n' -X POST -d @lift.json http://127.0.0.1:43278/heart/v1/brain/lift
sleep 1; tail -n 1 gh.log
```

```
HTTP 202
19:00:36 HEART: the Lift for cut 324caba7-f5bf-4221-a063-215e6f72d207 waits for the owner. To approve at the greenhouse: touch button.press
```

`202` means accepted, but not done yet. A greenhouse moves water, so it has a physical capability, and then even the
owner's key alone doesn't give the brain back: the owner must also be present at the greenhouse.

**6. Press the button at the greenhouse.** In the simulator, the button is a file in the folder it runs in:

```sh
touch button.press; sleep 8
grep -E "lifted|approved 1|has a brain" gh.log | tail -n 3; tail -n 1 cc.log
curl -s http://127.0.0.1:43278/heart/v1/brain | grep '"state"'
```

```
19:00:38 HEART: cut 324caba7-f5bf-4221-a063-215e6f72d207 lifted (owner, approved by the owner at the greenhouse). The brain comes back under a valid lease.
19:00:38 HEART: the owner approved 1 waiting Lift(s) at the greenhouse
19:00:42 HEART has a brain: lease for explain, propose, plan from the Command Center, 30 s, mock/greenhouse@1, answering nonce mfFBml… at cut epoch 1
19:00:42 CC: lease d44ec6c0 for 30 s, answering nonce mfFBml… at cut epoch 1
  "state": "leased"
```

## What to notice

- While Brainless, nothing about the greenhouse's main job changed: the same schedule, new status lines, new alerts.
  Only the brain is gone. The kill switch cuts the AI, never the machine.
- The Command Center stops renewing while a cut stands. Even with no Cut at all, a Command Center that simply stops
  renewing would leave the brain to run out within 30 seconds.
- The Lift alone doesn't bring the brain back. It only removes the Cut. The brain returns with the **next** Lease,
  four seconds later, and that Lease answers cut epoch 1: a Lease signed before the cut (epoch 0) could never count.
- Only the key that made the cut could lift it, and only with you present at the greenhouse.

## Try this too: stop renewing

The simplest stop of all needs no Cut: the Command Center just stops renewing. Stop it and wait for the lease to run
out:

```sh
kill $CC; sleep 35
grep -E "cannot be reached|BRAINLESS" gh.log | tail -n 2
curl -s http://127.0.0.1:43278/heart/v1/brain | grep -E '"state"|"why"'
```

```
19:03:35 HEART: the Command Center cannot be reached (URLError). The lease runs out by itself.
19:03:45 HEART is BRAINLESS (lease-expired): it consults no brain. Minimum Tending, the schedule, adopted Playbooks and what people approved carry on
  "state": "brainless",
  "why": "lease-expired"
```

The greenhouse counted the lease on its own clock and needed no message to notice. A lease that merely ran out is
not a cut, so no Lift is needed. Start the Command Center again (it keeps its keys in `cc-keys.json`), and the next
lease is taken without anyone:

```sh
python3 "$EX/mini_cc.py" > cc.log 2>&1 & CC=$!
sleep 8; tail -n 1 cc.log; grep "has a brain" gh.log | tail -n 1
```

```
19:04:00 CC: lease b143c68a for 30 s, answering nonce O3gAff… at cut epoch 1
19:04:00 HEART has a brain again: lease for explain, propose, plan from the Command Center, 30 s, mock/greenhouse@1, answering nonce O3gAff… at cut epoch 1
```

## Ports

As in Example 1: the Command Center on 8787 and the HEART API on 43278, each changed with `--port`. This example was
tested with other ports; the output is otherwise the same.

## Stop and clean up

```sh
kill $CC $GH
cd .. && rm -rf /tmp/heart-e02
```
