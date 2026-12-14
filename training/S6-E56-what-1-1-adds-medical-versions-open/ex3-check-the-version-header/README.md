# Example 3: check Heart-Version before you rely on 1.1

**What it shows.** In the episode ([S6-E56: What 1.1 Adds, Part 4](../)), every 1.x version answers on one base
path, `/heart/v1`, and every response carries a `Heart-Version` header. A client doesn't choose a version, it
discovers it, and an operation a device doesn't offer answers `501`: there is no fallback per operation. 1.1 gives
clients one new duty (Part 4, HC 4.4.1(3)): a 1.0 server ignores fields it doesn't know, so a client that relies
on a 1.1 behaviour, like a deadline, checks that the answer says `1.1` or later, and doesn't use it otherwise.

Your `my-heart` program from S1-E05 is a 1.0 device. You read its header, ask it for an operation it doesn't
offer, and run [`rely.py`](rely.py), a small client that makes the decision from the header.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `PORT=43279` in front of `sh start.sh` and use that port below.

## Steps

**1. A fresh `my-heart`, running.** From this folder (skip `start.sh` if you already have `~/my-heart`):

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
Run it:  cd ~/my-heart && python3 heart.py
```

In a second terminal, run it, and leave it running:

```sh
cd ~/my-heart && python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Back in the first terminal, in this folder:

```sh
API=http://127.0.0.1:43278/heart/v1
```

**2. Which version answers?** Every response says so, the Card's too:

```sh
curl -s -D - -o /dev/null $API/pulse | grep -i '^Heart-Version'
curl -s -D - -o /dev/null http://127.0.0.1:43278/.well-known/heart-card.json | grep -i '^Heart-Version'
```

```text
Heart-Version: 1.0
Heart-Version: 1.0
```

**3. An operation it doesn't offer.** `reason` is a real HEART operation, but this device doesn't offer it:

```sh
curl -s -X POST -d '{}' $API/reason; echo
```

```text
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
```

**4. The client's check.** First on your HEART, then for some typical header values:

```sh
python3 rely.py $API/pulse
python3 rely.py --table
```

```text
HTTP 200 from http://127.0.0.1:43278/heart/v1/pulse
1.0     DO NOT RELY  a 1.0 server ignores 1.1 fields: apply your own rule
missing DO NOT RELY  no header, so no 1.1 behaviour to rely on
1.0     DO NOT RELY  a 1.0 server ignores 1.1 fields: apply your own rule
1.1     RELY         1.1 or later: you may rely on it
1.2     RELY         1.1 or later: you may rely on it
2.0     DO NOT RELY  major 2 is not /heart/v1, which serves 1.x
```

> These outputs come from a real run on a test port (`PORT=44560`, so `listening` and the URL showed 44560); on
> the default you see 43278, as above.

## What to notice

- **One path, the version in a header.** There is no `/heart/v1.1`: a 1.0 device and a 1.1 device both answer on
  `/heart/v1`, and only the header tells them apart.
- **Not offered is `501`**, not a retry in an older form. A client finds out what a device offers from its Card and
  its header before relying on it.
- **A success is not proof.** A 1.0 system doesn't know the 1.1 members of a request, so a success from it doesn't
  show that a 1.1 behaviour was applied (Part 4, Section 4.1). Only `Heart-Version: 1.1` or later says the field was
  read, which is why `rely.py` decides from the header alone. In the book's greenhouse example, the app gets a late answer that says `1.0`, so it doesn't use it: it
  had stopped waiting at its own 60-second deadline, applied its own rule, and records the server's version so the
  owner can upgrade it.
- **Only the major is checked**: any `1.x` is this API; `2.0` is not.

## Stop and clean up

Press Ctrl+C in the second terminal, where `heart.py` runs (Python prints a `KeyboardInterrupt` traceback: that is
normal). **Keep `~/my-heart`**: later episodes build on it. `rely.py` writes no files.
