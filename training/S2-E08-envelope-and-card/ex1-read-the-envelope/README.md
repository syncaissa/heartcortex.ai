# Example 1: read the envelope

**What it shows.** From episode S2-E08, *One Envelope and the Card*: every statement a HEART makes about itself
travels in the same envelope, a CloudEvent. Like the outside of a parcel, it says who it is from (`source`), what is
inside (`type`), when it was sent (`time`) and how private it is (`heartprivacy`); the message itself sits in `data`.
Every client starts the same way, with one request that needs no login: `GET /.well-known/heart-card.json`.

[`envelope.py`](envelope.py) prints the outside of a message and checks it. It does not carry its own rules: it
reads the nine required attributes, the `source` pattern and the 57 standard message types from the standard's own
schemas ([`envelope.schema.json`](../../../specification_heartcortex/Version1/schemas/1.1/envelope.schema.json) and
[`common.schema.json`](../../../specification_heartcortex/Version1/schemas/1.1/common.schema.json)).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free.

## Steps

Run everything from this folder.

**1. Make a fresh HEART, or use the one you have.** If you have no `~/my-heart` yet (from
[S1-E05](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)), make one:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
```

(Your own home folder is printed where this shows `~`.)

**2. Start it in the background.** It writes its messages to `heart.log` in your my-heart folder.

```sh
(cd ~/my-heart && exec python3 heart.py > heart.log 2>&1) &
sleep 2
cat ~/my-heart/heart.log
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**3. The first request: the Card, with no login.**

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 envelope.py
```

```text
what:      heart.card (standard)
from:      /heart/org.example.my-heart/laptop-1
when:      2026-12-14T21:11:01Z (the sender's clock: a label only)
privacy:   public
redacted?  no
data:      system, featureSet, bindings, endpoints, pulse, modules, shares, autonomy, template
envelope:  9 of 9 required attributes: OK
```

**4. The Pulse travels in the same envelope.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 envelope.py
```

```text
what:      heart.pulse (standard)
from:      /heart/org.example.my-heart/laptop-1
…
privacy:   public
redacted?  no
data:      system, status, sequence, intervalSec
envelope:  9 of 9 required attributes: OK
```

**5. Break it on purpose.** Remove `heartprivacy` before the check:

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 envelope.py --without heartprivacy
```

```text
…
privacy:   ?
…
envelope:  8 of 9 required attributes: NOT OK
           - missing: heartprivacy
```

**6. The 57 standard message types.**

```sh
python3 envelope.py --types
```

```text
57 standard message types, all starting with heart.:
heart.card heart.pulse heart.rhythm heart.arrhythmia heart.action
heart.receipt heart.evolution heart.component heart.property heart.config
…
heart.agent heart.drift heart.learning heart.decommission
```

> These outputs come from a real run on a test port; with the default you see 43278 in the `listening` line, as
> above. Your `time` values differ.

## What to notice

- **One envelope for every message.** The Card and the Pulse have the same nine attributes outside; only `type` and
  `data` change.
- **`source` is `/heart/<system id>/<instance>`**: your reversed-domain `SYSTEM_ID` and an instance name that must
  never name the user or owner.
- **The first request needs no login**, and it gets the public view: `heartprivacy` says `public`.
- **The time is the sender's clock**, a label only. Freshness is judged by when a message arrives.
- **The rules are the standard's own.** `envelope.py` reads them from the schema files, so a missing attribute fails
  for the same reason it would fail the standard's validator.
- **A product's own types** use its own reversed domain (for example `com.coolair.service-report`) and never the
  reserved `heart.` prefix; `envelope.py` accepts those too.

## Stop and clean up

Leave your HEART running for Examples 2 and 3; Example 3 stops it. To stop it now: `kill %1` (check with `jobs`).
Keep `~/my-heart` for later episodes.
