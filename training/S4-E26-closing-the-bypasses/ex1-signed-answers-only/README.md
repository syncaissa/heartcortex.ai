# Example 1: only a signed answer counts

**What it shows.** The episode closes three routes around the kill switch. This example tries the second one, on
your own `my-heart`. Your HEART gets its brain only through a Command Center outside it, under a short Lease. The
Command Center signs every answer. Then a "model" answers without going through the Command Center, signed with a
key your HEART never pinned. Your HEART rejects that answer and never uses it, and raises `ai.answer-rejected`.
After three rejected answers in an hour, it cuts its own brain. That is the safety net from the episode
(API Standard 7.4 rule 12). Rule 12 also cuts the brain when the gate refuses too many proposals, but this
template has no proposals.

From Season 4, Episode 26, *Closing the Bypasses* (see [the episode README](../README.md)).

The Python template already does all of this when its brain switch is on (`HEART_BRAIN=1`). You set it with
environment variables for these runs only, so your `heart.py` stays as it is. The template holds no model
provider keys and has no code that calls a model. It can ask only the Command Center.

Your HEART needs a Command Center to talk to. [`cc.py`](cc.py) is a tiny local one, standard library only. It
pins five keys in your HEART at hello. It hands out 60-second Leases for the use `explain` and the model
`mock/my-heart@1`. It answers each "explain this alert" request with a fixed sentence, which plays the model, and
signs that answer. With `--answer forged`, it signs with a stranger's key instead. That is how an answer would
look if it came straight from a model or from a fake server. `cc.py` is a teaching aid, not the real Command
Center (that one is in `heart-monitor/`).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). One terminal.
- A **fresh** `my-heart` from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/),
  made in step 1. To keep the one you have, rename it first (`mv ~/my-heart ~/my-heart.keep`).
- Ports 43278 (your HEART) and 8787 (the Command Center) free.

## Steps

**1. Make a fresh `my-heart`.** Open the terminal in this folder
(`training/S4-E26-closing-the-bypasses/ex1-signed-answers-only`):

```sh
export EX="$(pwd)"
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

**2. Start the Command Center** in a scratch folder outside your HEART. Its private keys live there, never in
`~/my-heart`:

```sh
mkdir -p /tmp/heart-e26 && cd /tmp/heart-e26
python3 "$EX/cc.py" > cc.log 2>&1 & CC=$!
```

**3. Start your HEART with its brain switch on.** `HEART_MONITOR_URL` points at the local Command Center, so
nothing leaves your machine. `HEART_PULSE_SEC=5` checks the main job every 5 seconds instead of 30:

```sh
start_heart() {
  (cd ~/my-heart && HEART_BRAIN=1 HEART_BRAIN_MODELS=mock/my-heart@1 HEART_PULSE_SEC=5 \
    HEART_MONITOR_URL=http://127.0.0.1:8787 exec python3 heart.py) >> heart.log 2>&1 & HEART=$!
}
start_heart
sleep 5; cat cc.log; grep "HEART brain" heart.log
```

```text
22:09:42 CC: Command Center on http://127.0.0.1:8787 (leases of 60 s, answers good; Ctrl-C to stop)
22:09:42 CC: hello from device 6a752f99d17df4fe: it pins this Command Center's five keys
22:09:42 CC: lease 71ee0b1e for 60 s at cut epoch 0
HEART brain: leased until 2026-12-14T22:10:42Z
```

**4. Look at the brain as the owner.** Your HEART printed its owner key once, in `heart.log`:

```sh
H="Authorization: Bearer $(grep -o 'keep it safe): [^ ]*' heart.log | cut -d' ' -f4)"
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool
```

```text
{
    …
    "type": "heart.brain",
    …
    "heartprivacy": "internal",
    "data": {
        "state": "leased",
        "since": "2026-12-14T22:09:42Z",
        "lease": {
            "id": "71ee0b1e-0324-45a6-bea9-eb505d20844d",
            "models": [
                {
                    "id": "mock/my-heart",
                    "version": "1"
                }
            ],
            "uses": [
                "explain"
            ],
            "expiresAt": "2026-12-14T22:10:42Z"
        },
        "restoreNeedsOwner": true,
        "cutEpoch": 0,
        "cuts": [],
        "pendingLifts": [],
        "rejectedAnswers": 0,
        …
    }
}
```

**5. Break the main job.** The template's demo check fails while `fault.flag` exists. Your HEART raises
`system.main-function-lost`, asks the Command Center to explain it, and checks the signed answer:

```sh
touch ~/my-heart/fault.flag; sleep 8
tail -n 1 cc.log
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep '"explanation"'
```

```text
22:09:47 CC: answer to request c4c74c80…, signed with the answer key
                "explanation": "The product has stopped doing its main job. It needs attention.\nSuggested by an AI model: (mock model) The main job stopped while fault.flag exists. Remove the file and watch the next check."
```

The model's words are shown only as "Suggested by an AI model". Your HEART never acts on them.

**6. Try the bypass.** Restart the Command Center so that it signs answers with a key your HEART never pinned.
Then fix the job and break it again, so a new alert is raised and explained:

```sh
kill $CC
python3 "$EX/cc.py" --answer forged >> cc.log 2>&1 & CC=$!
rm ~/my-heart/fault.flag; sleep 6; touch ~/my-heart/fault.flag; sleep 8
tail -n 1 cc.log
grep "rejected" heart.log
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | grep -o '"code": "ai[^"]*"'
```

```text
22:10:02 CC: answer to request c4c74c80…, signed with a key the device never pinned (forged)
HEART brain: an answer was rejected and not used: the signature is not the Command Center's answer key's (typed "answer")
"code": "ai.answer-rejected"
```

**7. Two more forged answers.** About 30 seconds:

```sh
for i in 1 2; do rm ~/my-heart/fault.flag; sleep 6; touch ~/my-heart/fault.flag; sleep 8; done
grep "HEART brain" heart.log | tail -n 2
curl -s http://127.0.0.1:43278/heart/v1/brain | python3 -m json.tool | grep -A3 '"data"'
curl -s -H "$H" http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep -A3 '"autonomy"'
```

```text
HEART brain: an answer was rejected and not used: the signature is not the Command Center's answer key's (typed "answer")
HEART brain: brainless (self-cut)
    "data": {
        "state": "brainless",
        "why": "self-cut"
    }
        "autonomy": {
            "current": 1,
            "limitedBy": "brain-cut"
        }
```

> These outputs come from a real run. That run used test ports instead of 43278 and 8787, and other folders in
> place of `~/my-heart` and `/tmp/heart-e26`; everything else is the same. Your times, IDs and digests differ.

## What to notice

- **No keys on the device.** Any model provider keys would be in the Command Center. Of the Command Center's keys,
  your HEART holds only the five *public* ones, pinned at hello (in `~/my-heart/heart-monitor.json`).
- **The signature covers the whole answer.** It covers the system, the lease, the digest of the request, the
  digest of the answer, the model and the time. An answer signed by any other key is rejected and never used,
  even if its words are harmless. So are answers for another lease, for a request your HEART never sent, from
  a model the lease does not name, or changed after signing.
- **Rejected answers cut the brain.** After the third rejected answer in an hour, your HEART cut its own brain
  (`why: self-cut`), and the Pulse says `limitedBy: brain-cut`. The Command Center did not have to notice.
- **Brainless is not stopped.** The main job is still checked every 5 seconds and the alert is still raised. Only
  the AI's suggestion is missing.

## Stop and clean up

```sh
kill $HEART $CC
cd ~ && rm -rf /tmp/heart-e26 ~/my-heart
```

The self-cut is saved, so it would survive a restart. A cut like this is lifted only with the Command Center's
lift key and the owner, present. That is why the cleanup deletes this `my-heart`: Example 2 starts from a fresh
one. If you renamed your own, put it back with `mv ~/my-heart.keep ~/my-heart` when you have finished.
