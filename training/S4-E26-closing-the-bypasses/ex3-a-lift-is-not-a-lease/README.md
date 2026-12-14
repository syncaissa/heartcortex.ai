# Example 3: a Lift never restarts the brain

**What it shows.** The episode's state diagram has no arrow from a Lift straight back to "running". Here you see why
on your own `my-heart`. You cut its brain and take the Command Center away, as if the link were lost. Then you lift
the cut with your owner key. The cut is gone, but your HEART stays brainless: a Lift removes a cut, it does not give
a lease. Only when the Command Center is back does a **fresh** Lease arrive, under the new cut epoch, and only then
does the brain return.

From Season 4, Episode 26, *Closing the Bypasses* (see [the episode README](../README.md)).

It uses the helpers of the two earlier examples:
[`../ex1-signed-answers-only/cc.py`](../ex1-signed-answers-only/cc.py), the tiny local Command Center, and
[`../ex2-brainless-still-working/owner.py`](../ex2-brainless-still-working/owner.py), your owner key.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). One terminal.
- A **fresh** `my-heart` from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/),
  made in step 1. To keep the one you have, rename it first (`mv ~/my-heart ~/my-heart.keep`).
- Ports 43278 (your HEART) and 8787 (the Command Center) free.

## Steps

**1. Set up as in Example 2.** From this folder (`training/S4-E26-closing-the-bypasses/ex3-a-lift-is-not-a-lease`):

```sh
export EX="$(pwd)"
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
mkdir -p /tmp/heart-e26 && cd /tmp/heart-e26
python3 "$EX/../ex1-signed-answers-only/cc.py" > cc.log 2>&1 & CC=$!
OWNER="$(python3 "$EX/../ex2-brainless-still-working/owner.py" new)"
(cd ~/my-heart && HEART_BRAIN=1 HEART_BRAIN_MODELS=mock/my-heart@1 HEART_BRAIN_OWNER_CUT_KEY="$OWNER" \
  HEART_MONITOR_URL=http://127.0.0.1:8787 exec python3 heart.py) > heart.log 2>&1 & HEART=$!
sleep 5; tail -n 1 cc.log; grep "HEART brain" heart.log
H="Authorization: Bearer $(grep -o 'keep it safe): [^ ]*' heart.log | cut -d' ' -f4)"
```

```text
22:12:12 CC: lease 5fec89f6 for 60 s at cut epoch 0
HEART brain: leased until 2026-12-14T22:13:12Z
```

**2. Cut the brain, then lose the link.** Stopping the Command Center stands for a lost link:

```sh
python3 "$EX/../ex2-brainless-still-working/owner.py" cut > cut.json
curl -s -X POST -d @cut.json http://127.0.0.1:43278/heart/v1/brain/signal | python3 -m json.tool | grep -A3 '"data"'
kill $CC
```

```text
    "data": {
        "state": "brainless",
        "why": "brain-off"
    }
```

**3. Lift the cut.** Your owner key signs a Lift of the cut it made:

```sh
python3 "$EX/../ex2-brainless-still-working/owner.py" lift > lift.json
curl -s -X POST -d @lift.json http://127.0.0.1:43278/heart/v1/brain/lift | python3 -m json.tool | grep -A3 '"data"'
grep "lifted" heart.log
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -E '"state"|"cutEpoch"|"cuts"'
```

```text
    "data": {
        "state": "brainless",
        "why": "brain-off"
    }
HEART brain: the cut a55e3f1f-fbf6-4fc3-a3c6-c0354acd2c65 was lifted
        "state": "brainless",
        "cutEpoch": 1,
        "cuts": [],
```

The cut is lifted and the cut list is empty, but the state is still `brainless`. (`why` still names the cut that
ended its last Lease.)

**4. Bring the link back.** Start the Command Center again and wait for your HEART's next renewal (up to a minute):

```sh
python3 "$EX/../ex1-signed-answers-only/cc.py" >> cc.log 2>&1 & CC=$!
until grep -q "at cut epoch 1" cc.log; do sleep 2; done; sleep 1
grep "at cut epoch" cc.log
grep "HEART brain" heart.log | tail -n 1
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -E '"state"|"cutEpoch"'
```

```text
22:12:12 CC: lease 5fec89f6 for 60 s at cut epoch 0
22:12:52 CC: lease 04690e02 for 60 s at cut epoch 1
22:12:53 CC: lease 4df0fa43 for 60 s at cut epoch 1
HEART brain: leased until 2026-12-14T22:13:52Z
        "state": "leased",
        "cutEpoch": 1,
```

Your HEART may renew twice in a row here, as in this run: each renewal gets its own fresh Lease.

> These outputs come from a real run. That run used test ports instead of 43278 and 8787, and other folders in
> place of `~/my-heart` and `/tmp/heart-e26`; everything else is the same. Your times and IDs differ.

## What to notice

- **A Lift is not a Lease.** The Lift removed the cut at once, but the cut had already ended the old Lease, so
  there was nothing to go back to. With no Command Center to renew from, your HEART stayed brainless.
- **Only a fresh Lease brings the brain back.** The first Lease was given at cut epoch 0. The new one answers a
  renewal at cut epoch 1, and a lease from before the cut could never count again: each renewal carries a fresh
  nonce and the current cut epoch, and the Lease must echo both.
- **No hour's wait here, and why.** In the episode, most Lifts are held for an hour and need two parties. The
  owner's own ordinary cut, lifted with the same owner key, is one of the standard's exceptions, so it lifts at
  once. A cut your HEART makes itself, such as the self-cut of Example 1 or the `state-rollback` of Example 2,
  needs the Command Center's lift key and the owner, present.

## Stop and clean up

```sh
kill $HEART $CC
cd ~ && rm -rf /tmp/heart-e26 ~/my-heart
```

If you renamed your own `my-heart`, put it back with `mv ~/my-heart.keep ~/my-heart`.
