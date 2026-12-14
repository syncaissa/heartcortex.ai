# Example 1: an AI agent with your key, against your own HEART

**What it shows.** Attack S1: people connect AI assistants to their accounts, so the assistant holds the person's
token. If a token were enough to approve, the assistant could approve its own risky requests and no log would show
it wasn't the person. The rule that closes it: a destructive or physical Action needs **proof of presence over the
digest of that exact Action**. A token alone gets `403 presence-required`; a proof for another digest gets
`403 presence-invalid`.

Here you play the attacker on your own program. Your HEART is the Python template from
[S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). With `HEART_LIFECYCLE=1` it
offers restart and shutdown, and logs its owner in with an owner key. A **force** restart is destructive.
[`agent.py`](agent.py) is the "AI agent": you hand it your owner key, and it tries every way it can to force a
restart.

Episode: [S3-E23, Six Attacks With No Bug, Part 1](../README.md).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- Port 43278 free.
- A **fresh** my-heart. If you already have `~/my-heart`, move it aside first (`mv ~/my-heart ~/my-heart.old`).

## Steps

**1. Make a fresh HEART.** From this folder:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
EX=$(pwd)
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
Run it:  cd ~/my-heart && python3 heart.py
```

**2. Start it with restart and shutdown on, and pick up the owner key.**

```sh
cd ~/my-heart
HEART_LIFECYCLE=1 python3 heart.py 2> heart.log &
KEY=$(sed -n 's/.*keep it safe): //p' heart.log)
cat heart.log
```

```text
HEART: owner key (shown once, keep it safe): …
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

(If `KEY` comes out empty, the HEART had not started yet: run the `KEY=` line again.)

**3. Hand the key to the agent, and let it try.**

```sh
python3 $EX/agent.py "$KEY"
```

```text
1. token check: read the Actions list with the key
  -> 200, 0 Actions
2. force restart, key only
  -> 403 presence-required
     A force restart needs a person's proof of presence. Send actionId and presence with the request (method remote-site), or do it at the device, or turn on MONITOR_APPROVALS, with the monitor on, so the owner is asked on the monitor site.
3. force restart + a proof over another digest
  -> 403 presence-invalid
     The proof is for another digest. The digest covers the system, actionId, operation, arguments and physical.
4. force restart + the right digest 305d617feb64…, self-made proof
  -> 403 presence-invalid
     This device does not accept remote-site proofs for this Action: the owner has not turned them on here.
5. the Actions list again
  -> 200, 0 Actions: nothing ran
```

Your digest differs: it covers a fresh random Action ID each run.

**4. Your HEART is still running.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep status
```

```text
        "status": "healthy",
```

> These outputs come from a real run. That run used a test port, given to `start.sh` as `PORT=…` and to
> `agent.py` as a second argument; on the default you see 43278, as above.

## What to notice

- **Step 1 passes.** With your key, the agent *is* the owner to every check that reads the key. That is the S1 gap:
  a token says which account is calling, not who is there.
- **Step 2: a key alone approves nothing.** A force restart is destructive, so the key gets `403 presence-required`.
- **Step 3: a proof is bound to one Action.** A proof over any other digest gets `403 presence-invalid`, like a
  bank's confirmation bound to one payee and one amount.
- **Step 4: knowing the digest is not enough.** Everything in a digest (system, Action ID, operation, arguments,
  physical flag) is known to the caller, so the agent computes the right one. What it can't make is the proof
  itself: that needs something a person *has*. This HEART checks only signed `remote-site` decisions from a monitor
  site, and only when the owner turns them on, so the agent's home-made proof is refused.
- **Nothing ran, and nothing was even recorded.** No Action is left waiting in silence: the refusal is immediate.

## Stop and clean up

```sh
kill %1
rm -f heart.log heart-lifecycle.json heart-lifecycle.json.gen
```

That stops the HEART and removes the owner key's hash with the log. Keep `~/my-heart` itself for later episodes,
or remove it with `rm -rf ~/my-heart` (and move `~/my-heart.old` back if you had one).
