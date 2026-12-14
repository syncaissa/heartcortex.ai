# Example 3: refused before any model is asked

**What it shows.** Two of the episode's seven rules ([S6-E52](../README.md)) end a call before a model is asked.
**Rule 2, the privacy ceiling:** the public HEART API's ceiling is `internal`, so one `private` item and the whole
call is refused with `403 valve-blocked`. Not trimmed: refused, because a silent drop would hide the Valve's failure
from the device. **Rule 4, budgets:** a call that would go over the daily budget is refused with
`429 budget-exceeded` before the model is called, not after. And when that happens, the HEART steps down: the alarm
still stands; only the plain-words explanation is missing.

You use the stand-in gateway of [Example 2](../ex2-one-door-stand-in-gateway/) (no AI behind it), with a budget of
only two calls a day so you reach it quickly. Its log shows every time its model is called, so you can see that a
refused call never reaches it.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or delete it first), and ports 43278 and 8787 free.

## Steps

Run every command from this folder.

**1. A fresh HEART with an alarm** (as in Example 1):

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
(cd ~/my-heart && HEART_PULSE_SEC=2 exec python3 heart.py) &
sleep 1; touch ~/my-heart/fault.flag; sleep 5
```

```text
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
HEART escalate: Main function lost
```

**2. The stand-in gateway, with two calls a day:**

```sh
python3 ../ex2-one-door-stand-in-gateway/gateway.py --per-day 2 > gateway.log &
sleep 1; cat gateway.log
AUTH="Authorization: Bearer $(grep -o 'hck_[A-Za-z0-9_-]*' gateway.log)"
API=http://127.0.0.1:8787/heart/v1/reason
```

```text
stand-in Reasoning Gateway on http://127.0.0.1:8787/heart/v1/reason (no AI; ceiling internal; 2 calls a day, 30 a minute)
device key, shown once: hck_b1XkGcBNf6cj8GzUnEPjwT6YaY0O8oFbhV_kxG26jC4
```

**3. A request with one private item**, the kind of thing a thermostat's Valve should have kept home: the occupancy.
The request is a valid Reason request (the format allows `private`), but the gateway's ceiling is `internal`:

```sh
python3 ../ex1-reason-request-from-your-heart/ask.py \
  --add occupancy private "home 07:00-08:30, away 08:30-18:00" > private.json
curl -s -w '\nHTTP %{http_code}\n' -H "$AUTH" -d @private.json $API
tail -n 1 gateway.log
```

```text
…
  context: pulse            untrusted public
  context: alarm            untrusted public
  context: occupancy        untrusted private
a valid Reason request
{"type": "https://heartcortex.ai/problems/valve-blocked", "title": "Private data may not leave", "status": 403, "detail": "This gateway's ceiling is internal: remove private context items, or summarise them first.", "code": "valve-blocked"}
HTTP 403
refused 403 valve-blocked: no model called
```

**4. Without the private item, three calls** on a budget of two:

```sh
python3 ../ex1-reason-request-from-your-heart/ask.py > request.json 2>/dev/null
for i in 1 2 3; do
  curl -s -H "$AUTH" -d @request.json $API |
    python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["status"], d.get("code") or d["model"]["model"])'
done
tail -n 3 gateway.log
```

```text
completed no-ai
completed no-ai
429 budget-exceeded
model called (1 of 2 today): task explain, 2 item(s): pulse, alarm
model called (2 of 2 today): task explain, 2 item(s): pulse, alarm
refused 429 budget-exceeded: no model called
```

**5. The product goes on working.** No cloud tier today, but the HEART still has its alarm and its Pulse:

```sh
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -c 'import json, sys
for a in json.load(sys.stdin)["items"]: print(a["data"]["code"], a["data"]["severity"], a["data"]["status"])'
```

```text
system.main-function-lost critical escalated
```

> These outputs come from a real run. That run used test ports for the HEART and the gateway, so its addresses
> showed those ports; on the defaults you see 43278 and 8787, as above. Your keys and IDs differ.

## What to notice

- **The whole call is refused, not trimmed.** The Pulse and the alarm were public, yet the answer is a 403 and the
  log says no model was called: no model has seen anything. The device should log it as a privacy event and never
  resend: its own Valve let the occupancy through.
- **The ceiling is a second check, behind the Valve.** The request was a valid Reason request; the format allows
  `private`. It is the gateway's ceiling, `internal` on the public HEART API, that refuses it.
- **The budget is checked before the call, not after.** The third call never reached the model, and a refused call
  does not count toward the day.
- **`429 budget-exceeded` means "no cloud tier today"**, not "wait": that one is `429 rate-limited`, at more than 30
  calls a minute on one key. The alarm still reaches the owner with its standard fault code; only the plain-words
  explanation is missing.

## Stop and clean up

```sh
kill %2; kill %1
rm -f private.json request.json gateway.log
rm -rf ~/my-heart
```
