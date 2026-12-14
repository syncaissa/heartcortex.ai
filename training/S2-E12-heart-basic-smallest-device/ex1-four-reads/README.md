# Example 1: the four reads of HEART Basic, on your own HEART

**What it shows.** Episode 12 ([S2-E12: HEART Basic and the Smallest Device](../README.md)) says that HEART Basic has
seven operations, and that a product that only reports needs just the first four: read the public Card, read the
Pulse, list the alarms, and read one alarm. Every other operation answers `501 not-implemented`. Your own HEART from
Season 1 is exactly such a product. Here [`four-reads.py`](four-reads.py) asks it those four reads, plus one operation
Basic does not offer (the event log), and prints one line per request: a short name, the HTTP status, and the fields
that matter.

You also see the episode's "small design detail": the Pulse answers `200`, meaning OK, even while the product is
failing. The bad news is in the body.

| Short name | Request |
|---|---|
| `card` | `GET /.well-known/heart-card.json` |
| `pulse` | `GET /heart/v1/pulse` |
| `alarms` | `GET /heart/v1/arrhythmias` |
| `alarm/<id>` | `GET /heart/v1/arrhythmias/<id>` (only when there is an alarm) |
| `logs` | `GET /heart/v1/logs` (not a Basic operation) |

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free.
- A **fresh** my-heart. If you already have `~/my-heart` from earlier episodes, move it aside first:
  `mv ~/my-heart ~/my-heart-old`.

## Steps

**1. Make a fresh HEART.** From this folder:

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

**2. Run it, checking every 2 seconds.** In a first terminal. `HEART_PULSE_SEC=2` makes the HEART check its main
job every 2 seconds instead of every 30, so you don't wait.

```sh
cd ~/my-heart && HEART_PULSE_SEC=2 python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**3. Ask the four reads.** In a second terminal, from this example's folder:

```sh
python3 four-reads.py
```

```text
card        200  featureSet=basic modules=[] autonomy=1
  template=heart/embeddedstandard/python/v1.2611.6
pulse       200  status=healthy sequence=1
alarms      200  0 alarms
logs        501  code=not-implemented
```

**4. Break the main job, and ask again.** The template's demo check fails while a file named `fault.flag` exists in
the HEART's folder. Wait 3 seconds (one check) before asking.

```sh
touch ~/my-heart/fault.flag
sleep 3
python3 four-reads.py
```

```text
card        200  featureSet=basic modules=[] autonomy=1
  template=heart/embeddedstandard/python/v1.2611.6
pulse       200  status=failing sequence=3
alarms      200  1: system.main-function-lost escalated
alarm/<id>  200  system.main-function-lost critical escalated
logs        501  code=not-implemented
```

The first terminal shows the HEART noticing it by itself, with no network:

```text
HEART escalate: Main function lost
```

**5. See the 200 for yourself.** The raw Pulse, with its HTTP status at the end:

```sh
curl -s -w '\nHTTP %{http_code}\n' http://127.0.0.1:43278/heart/v1/pulse
```

```text
{"specversion": "1.0", … "type": "heart.pulse", … "data": {"system": {…}, "status": "failing", "sequence": 3, "intervalSec": 2}}
HTTP 200
```

And the answer to an operation the product does not offer:

```sh
curl -s -w '\nHTTP %{http_code}\n' http://127.0.0.1:43278/heart/v1/logs
```

```text
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
HTTP 501
```

**6. Fix the job.**

```sh
rm ~/my-heart/fault.flag
sleep 3
python3 four-reads.py
```

```text
…
pulse       200  status=healthy sequence=4
alarms      200  1: system.main-function-lost resolved
alarm/<id>  200  system.main-function-lost critical resolved
logs        501  code=not-implemented
```

> These outputs come from a real run. That run used a test port (and `HEART_URL=http://127.0.0.1:<port>` for
> `four-reads.py`); on the default you see 43278, as above. Your sequence numbers may differ by one or two.

## What to notice

- **Four fields carry the claim.** The Card says `featureSet=basic`, an empty `modules` list, `autonomy=1`, and the
  `template` it started from: "HEART Basic, A1".
- **The four reads are the whole product.** Card, Pulse, list of alarms, one alarm. Nothing in your HEART can be
  changed through HEART, so it needs none of the three Action operations.
- **The Pulse answers 200 while failing.** The status code says "I answered"; the body says "I am failing". A client
  can always read it.
- **501 has a stable code.** `not-implemented` is something a program can switch on, instead of guessing from a
  message.
- **One alarm per problem.** The alarm stays one alarm while the job stays broken, and becomes `resolved` when the
  job comes back.

## Stop and clean up

Press Ctrl+C in the first terminal (a `KeyboardInterrupt` traceback is normal). Keep `~/my-heart`: this example
changed nothing in it. If you moved an older one aside, you can put it back: `rm -rf ~/my-heart && mv ~/my-heart-old ~/my-heart`.
