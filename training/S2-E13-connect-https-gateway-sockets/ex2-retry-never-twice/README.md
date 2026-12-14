# Example 2: a retry that never acts twice

From episode S2-E13, *Five Ways to Connect, Part 1*.

**What it shows.** Every request that changes something carries an **Idempotency-Key**, a unique string of 8 to
255 characters. If the network drops and the client sends the same request again with the same key, the system
returns the original result and never runs the operation twice. Reuse the key with a different body, and it is
refused with `422`. Keys are kept for 24 hours.

Your template has one operation that changes something you can see: a restart. Turn it on with
`HEART_LIFECYCLE=1`, and your HEART makes an owner key and offers `POST /heart/v1/lifecycle/restart`. Each restart
prints the `listening` line again, so you can count them. [`retry.py`](retry.py) sends that restart with the key you
give, as a client retrying after a timeout would.

## Prerequisites

- Python 3.8 or newer and `curl`.
- Your `my-heart` folder from S1-E05. To start fresh, from this folder:

  ```sh
  rm -rf ~/my-heart
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

## Steps

**1. Run your HEART with restart turned on,** keeping a copy of what it prints. In a first terminal:

```sh
cd ~/my-heart
HEART_LIFECYCLE=1 python3 heart.py 2>&1 | tee heart.log
```

```text
HEART: owner key (shown once, keep it safe): …
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Pick up the owner key.** In a second terminal, from this folder:

```sh
export HEART_OWNER_KEY=$(sed -n 's/.*keep it safe): //p' ~/my-heart/heart.log)
```

**3. Restart, once.**

```sh
python3 retry.py restart-0001
grep -c listening ~/my-heart/heart.log
```

```text
202  Action 12ebf439…  status running
2
```

Two `listening` lines: the start, and one restart.

**4. Retry with the same key,** as if the first answer had been lost:

```sh
python3 retry.py restart-0001
grep -c listening ~/my-heart/heart.log
```

```text
202  Action 12ebf439…  status succeeded
2
```

**5. Reuse the key with another body, then send a key that is too short.**

```sh
python3 retry.py restart-0001 '{"timeoutSec": 5}'
python3 retry.py short
```

```text
422  idempotency-conflict: This Idempotency-Key was used with another body
400  invalid-request: This request changes something: send an Idempotency-Key header of 8 to 255 characters, and the same key on any retry
```

**6. A new key is a new request.**

```sh
python3 retry.py restart-0002
grep -c listening ~/my-heart/heart.log
```

```text
202  Action e6902335…  status running
3
```

> These outputs come from a real run. That run used a test port (`HEART_URL=http://127.0.0.1:<port>` in front of
> `retry.py`), so its `listening` lines showed that port; on the default you see 43278, as above. Your owner key and
> Action IDs differ.

## What to notice

- **The retry ran nothing.** It got the *same* Action ID back, now `succeeded`, and the count of `listening` lines
  stayed at 2. Think of a command to open a valve, retried after a timeout: it opens once.
- **The key is tied to the body.** The same key with a different body is refused (`422 idempotency-conflict`), so a
  client bug cannot slip a different request in under an old key.
- **No key, or a bad one, is refused before anything runs** (`400`), and every error is a problem document.
- **The keys survive the restart.** Step 4 was answered by the program *after* it restarted: the key was saved in
  `heart-lifecycle.json`, and is kept for 24 hours.

## Stop and clean up

Press Ctrl+C in the first terminal. Then put `~/my-heart` back as it was:

```sh
rm ~/my-heart/heart.log ~/my-heart/heart-lifecycle.json ~/my-heart/heart-lifecycle.json.gen
unset HEART_OWNER_KEY
```

The owner key goes with `heart-lifecycle.json`: the next run with `HEART_LIFECYCLE=1` makes a new one.
