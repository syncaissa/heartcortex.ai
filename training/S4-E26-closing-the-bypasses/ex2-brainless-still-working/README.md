# Example 2: brainless, and still working

**What it shows.** The episode's key idea: *the switch cuts the brain, never the machine.* You give your own
`my-heart` a brain under a Lease, and then you cut it with your own owner key. Your HEART goes brainless at once
and its Pulse says `limitedBy: brain-cut`, but it goes on checking its main job and raising alerts. Then you try the
two tricks from the episode's pump station. Restarting doesn't bring the brain back. Restoring an older state file
doesn't either: the missing state counts as a new cut, `state-rollback`, which is harder to lift than the one you
removed.

From Season 4, Episode 26, *Closing the Bypasses* (see [the episode README](../README.md)).

Two helpers, standard library only:

- [`../ex1-signed-answers-only/cc.py`](../ex1-signed-answers-only/cc.py) is the tiny local Command Center from
  Example 1. It hands out 60-second Leases, and gives no lease while your HEART reports a cut.
- [`owner.py`](owner.py) is the owner's own cut key, kept outside the device. `new` makes it and prints its public
  half, which your HEART pins at start (`HEART_BRAIN_OWNER_CUT_KEY`). `cut` prints a signed brain-off Cut, and
  `lift` prints a signed Lift (used in Example 3).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). One terminal.
- A **fresh** `my-heart` from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/),
  made in step 1. To keep the one you have, rename it first (`mv ~/my-heart ~/my-heart.keep`).
- Ports 43278 (your HEART) and 8787 (the Command Center) free.

## Steps

**1. Make a fresh `my-heart`, start the Command Center and make your owner key.** From this folder
(`training/S4-E26-closing-the-bypasses/ex2-brainless-still-working`). The scratch folder stands for the world
outside the device: the Command Center's keys and your owner key live there:

```sh
export EX="$(pwd)"
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
mkdir -p /tmp/heart-e26 && cd /tmp/heart-e26
python3 "$EX/../ex1-signed-answers-only/cc.py" > cc.log 2>&1 & CC=$!
OWNER="$(python3 "$EX/owner.py" new)"
```

**2. Start your HEART with its brain switch on, pinning your owner key:**

```sh
start_heart() {
  (cd ~/my-heart && HEART_BRAIN=1 HEART_BRAIN_MODELS=mock/my-heart@1 HEART_PULSE_SEC=5 \
    HEART_BRAIN_OWNER_CUT_KEY="$OWNER" HEART_MONITOR_URL=http://127.0.0.1:8787 \
    exec python3 heart.py) >> heart.log 2>&1 & HEART=$!
}
start_heart
sleep 5; tail -n 1 cc.log; grep "HEART brain" heart.log
H="Authorization: Bearer $(grep -o 'keep it safe): [^ ]*' heart.log | cut -d' ' -f4)"
cp ~/my-heart/heart-lifecycle.json state-before-cut.json
```

```text
22:11:18 CC: lease 0fd4efe1 for 60 s at cut epoch 0
HEART brain: leased until 2026-12-14T22:12:18Z
```

The last line keeps a copy of your HEART's saved state from before the cut, for step 6.

**3. Cut the brain.** No password or token: a Cut only lowers risk, and it counts only if it is signed with a key
your HEART pinned.

```sh
python3 "$EX/owner.py" cut > cut.json
curl -s -X POST -d @cut.json http://127.0.0.1:43278/heart/v1/brain/signal | python3 -m json.tool | grep -A3 '"data"'
grep "HEART brain" heart.log | tail -n 2
```

```text
    "data": {
        "state": "brainless",
        "why": "brain-off"
    }
HEART brain: cut brain-off (device:org.example.my-heart) by the owner. the owner takes the AI away
HEART brain: brainless (brain-off)
```

**4. The product keeps working.** Break the main job and ask as the owner:

```sh
touch ~/my-heart/fault.flag; sleep 8
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"code"|"explanation"'
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep -E -A3 '"status"|"autonomy"'
```

```text
                "code": "system.main-function-lost",
                "explanation": "The product has stopped doing its main job. It needs attention."
                "code": "ai.brain-revoked",
        "status": "failing",
        "sequence": 3,
        "intervalSec": 5,
        "autonomy": {
            "current": 1,
            "limitedBy": "brain-cut"
        }
```

**5. Restart it.** Stop your HEART and start it again:

```sh
kill $HEART; sleep 1; start_heart; sleep 3
curl -s http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -A3 '"data"'
tail -n 1 cc.log
```

```text
    "data": {
        "state": "brainless",
        "why": "brain-off"
    }
22:11:32 CC: renewal at cut epoch 1 reports 1 cut(s): NO lease
```

**6. Restore the old state file.** Stop it, put back the copy from before the cut, and start it again:

```sh
kill $HEART; sleep 1
cp state-before-cut.json ~/my-heart/heart-lifecycle.json
start_heart; sleep 3
grep "rollback" heart.log
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -A10 '"cutEpoch"'
```

```text
HEART brain: the saved state is missing, unreadable or older than the last one written (rollback): the brain is cut
        "cutEpoch": 2,
        "cuts": [
            {
                "id": "5654c5f9-2128-405b-9a72-836064ddc62f",
                "kind": "brain-off",
                "scope": "device:org.example.my-heart",
                "by": "self",
                "why": "state-rollback"
            }
        ],
        "pendingLifts": [],
```

> These outputs come from a real run. That run used test ports instead of 43278 and 8787, and other folders in
> place of `~/my-heart` and `/tmp/heart-e26`; everything else is the same. Your times and IDs differ.

## What to notice

- **The cut bites at once.** It was applied when it arrived, with no clock check, and it did not wait for the
  60-second Lease to run out.
- **Brainless is a defined, safe state.** The main job is still checked, the alert is still raised with its
  plain-words explanation, and `ai.brain-revoked` says the brain was cut. Only the AI's suggestion is missing. The owner's Pulse says
  `limitedBy: brain-cut`. Anyone can read `GET /heart/v1/brain` to see that the brain was cut and why, with no key.
- **A restart forgets nothing.** The cut is saved in `heart-lifecycle.json`, and the next renewal tells the
  Command Center about it, so no lease comes.
- **Restoring an older state doesn't help the AI.** The old file has no record of your cut, so your cut is gone
  from the list. But a separate save counter (`heart-lifecycle.json.gen`) shows that
  the restored state is older than the last one written. Your HEART can't know which cuts were lost, so it cuts
  its own brain (`why: state-rollback`) and moves the cut epoch past both. Your owner key alone can't lift this
  cut: it needs the Command Center's lift key and the owner, present.
- **The limit, stated plainly.** Deleting both files makes a fresh device. A HEART without a Warden can't stop
  someone with full access to its disk from doing that. That is what the hardware Warden of later episodes is for.

## Stop and clean up

```sh
kill $HEART $CC
cd ~ && rm -rf /tmp/heart-e26 ~/my-heart
```

Example 3 starts from a fresh `my-heart` again. If you renamed your own, put it back with
`mv ~/my-heart.keep ~/my-heart` when you have finished.
