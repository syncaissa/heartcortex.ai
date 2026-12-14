# Example 3: restore yesterday's backup, and get a new cut

**What it shows.** The episode's line *"a cut survives everything"* ([S4-E25: Lease, Cut and Lift](../)), on your own
program. The Python template you copied in S1-E05 has a brain switch, off by default. Here you turn it on, under a
small Command Center on your own machine, and your HEART's brain gets a 30-second lease. You save a copy of the
HEART's state file, cut the brain with your owner key, and then try the oldest trick there is: restart, then put
yesterday's backup back. The cut survives the restart. The backup doesn't bring the brain back. The HEART sees that
its state is older than the last one it wrote, and records **a new cut of its own**, `state-rollback`. Your owner key
alone can't lift that cut: it needs the Command Center **and** the owner.

It reuses S1-E02's two helpers: [`mini_cc.py`](../../S1-E02-stopping-an-ai-today/ex1-lease-and-cut/mini_cc.py), a
tiny local Command Center that hands out 30-second leases, and
[`owner.py`](../../S1-E02-stopping-an-ai-today/ex1-lease-and-cut/owner.py), your own cut key. The one new helper,
[`brain-on.sh`](brain-on.sh), starts your `heart.py` with the brain switch's environment variables set. It changes
nothing in `heart.py`: the `MONITOR` line stays `False`, and the monitor address points at the local Command Center,
so nothing leaves your machine.

**Prerequisites.** Python 3.8 or newer, `curl` and `sh`, on Linux, macOS or WSL. One terminal. Ports 8787 and 43278
free. This example makes a fresh my-heart in its own folder, `~/my-heart-e25`, so your `~/my-heart` stays as it is.

## Steps

**1. Make a fresh HEART.** Open the terminal in this folder (`training/S4-E25-lease-cut-lift/ex3-backup-cant-undo-a-cut`):

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart-e25
export EX="$(pwd)" HELPERS="$(cd ../../S1-E02-stopping-an-ai-today/ex1-lease-and-cut && pwd)"
export HEART_SYSTEM=org.example.my-heart       # the SYSTEM_ID that owner.py signs cuts for
cd ~/my-heart-e25
```

```
Your HEART is in ~/my-heart-e25/heart.py. Its CHANGE lines now read:
…
```

**2. Start the Command Center and your HEART with its brain switch on**, in the background, and keep the owner key:

```sh
python3 "$HELPERS/mini_cc.py" --model example/my-brain@1 --uses explain > cc.log 2>&1 & CC=$!
sh "$EX/brain-on.sh" heart.log & HH=$!
sleep 5; KEY=$(sed -n 's/.*keep it safe): //p' heart.log); cat heart.log; tail -n 1 cc.log
```

```
HEART: owner key (shown once, keep it safe): uxOllEPOj6Sk…
HEART Monitor: register this device at http://127.0.0.1:8787/register?id=c19a64794ed1cf08 with claim code …
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
HEART brain: leased until 2026-12-14T22:05:29Z
22:04:58 CC: lease e2e40c26 for 30 s, answering nonce aXOKW0… at cut epoch 0
```

(The "register this device" line is for a real monitor site; ignore it here. If `KEY` comes out empty, the HEART had
not started yet: run the `KEY=` line again.)

**3. Take a backup.** Your HEART keeps its cut set in its private state file, `heart-lifecycle.json`. Copy it now,
while there is no cut:

```sh
cp heart-lifecycle.json yesterday.json
```

**4. Cut the brain** with your owner key, then look as the owner:

```sh
python3 "$HELPERS/owner.py" cut > cut.json
curl -s -X POST -d @cut.json http://127.0.0.1:43278/heart/v1/brain/signal | python3 -m json.tool | grep -E '"state"|"why"'
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -E '"cutEpoch"|"by"'
```

```
        "state": "brainless",
        "why": "brain-off"
        "cutEpoch": 1,
                "by": "owner"
```

**5. Restart your HEART.** A restart forgets nothing:

```sh
kill $HH; sleep 1
sh "$EX/brain-on.sh" heart.log & HH=$!
sleep 5; tail -n 1 cc.log
curl -s http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -E '"state"|"why"'
```

```
22:05:05 CC: renewal at cut epoch 1 reports 1 cut(s): NO lease
        "state": "brainless",
        "why": "brain-off"
```

**6. Restore yesterday's backup.** Stop the HEART, put the copy from step 3 back, and start it again:

```sh
kill $HH; sleep 1
cp yesterday.json heart-lifecycle.json
sh "$EX/brain-on.sh" heart.log & HH=$!
sleep 5; grep rollback heart.log; tail -n 1 cc.log
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -E '"cutEpoch"|"by"|"why"'
```

```
HEART brain: the saved state is missing, unreadable or older than the last one written (rollback): the brain is cut
22:05:11 CC: renewal at cut epoch 2 reports 1 cut(s): NO lease
        "why": "state-rollback",
        "cutEpoch": 2,
                "by": "self",
                "why": "state-rollback"
```

**7. Try to lift it with your owner key alone.** `owner.py lift` lifts the cut whose ID is in `last-cut.txt`. Put the
new cut's ID there, sign a Lift and send it:

```sh
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:43278/heart/v1/brain \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["cuts"][0]["id"])' > last-cut.txt
python3 "$HELPERS/owner.py" lift > lift.json
curl -s -X POST -d @lift.json http://127.0.0.1:43278/heart/v1/brain/lift | python3 -m json.tool
```

```
{
    "type": "https://heartcortex.ai/problems/signature-invalid",
    "title": "signature invalid",
    "status": 403,
    "detail": "This cut is lifted with by: command-center",
    "code": "signature-invalid"
}
```

**8. (Optional) Delete the state file instead.** A missing state file is a rollback too:

```sh
kill $HH; sleep 1; rm heart-lifecycle.json
sh "$EX/brain-on.sh" heart.log & HH=$!
sleep 5; grep rollback heart.log; tail -n 1 cc.log
```

```
HEART brain: the saved state is missing, unreadable or older than the last one written (rollback): the brain is cut
22:05:17 CC: renewal at cut epoch 3 reports 1 cut(s): NO lease
```

(The owner key was in that file too, so the HEART makes a new one: read `KEY` again from `heart.log`.)

> These outputs come from a real run, on test ports given as `PORT=…` to `start.sh`, `--port` to `mini_cc.py`
> and `CC_PORT=…` to `brain-on.sh`. On the defaults you see 8787 and 43278, as above.

## What to notice

- The HEART saves its cut set atomically, and keeps a save counter in a second file, `heart-lifecycle.json.gen`.
  A state file that is older, unreadable or missing doesn't match that counter, so the HEART cuts its own brain.
- So the backup doesn't remove the cut. It **replaces** your cut with a new one, `state-rollback`, and that one is
  harder to lift: the Command Center's lift key and the owner, together. "Restore yesterday's backup and the cut is
  gone" produces a new cut instead.
- The cut epoch never goes back. The backup said 0, yet the HEART moves its epoch past the last one it knew (2, and 3
  after the deletion), so a lease signed for an older epoch can never be used.
- Every renewal reports the cut the HEART holds, and the Command Center gives no lease. Your program's own job, its
  Pulse and its alerts carry on without a brain.
- Deleting **both** files makes a fresh device. The template says so plainly: it is the stated limit of a system
  without a Warden (kill switch class KS-0).
- Your `heart.py` was not edited. The brain switch is in every copy of the template, off until you turn it on (read
  "AI brain" at the top of `heart.py`).

## Stop and clean up

```sh
kill $CC $HH
cd ~ && rm -rf ~/my-heart-e25
```
