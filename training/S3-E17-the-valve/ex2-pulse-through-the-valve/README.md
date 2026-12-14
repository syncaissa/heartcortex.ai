# Example 2: a Pulse through the Valve, then your own

**What it shows.** From episode S3-E17, *The Valve: Privacy as Structure*: how every field gets exactly one level,
in four fixed steps (schema, inheritance, the Card, fail closed), and what the Valve then keeps for each clearance.
[`valve.py`](valve.py) is a small reference Valve over the standard's own published schemas
([`../../../specification_heartcortex/Version1/schemas/1.1/`](../../../specification_heartcortex/Version1/schemas/1.1/)).
It follows Part 5, Section 4 and the Valve inside the specification's validator, `tools/validate.py`. You run it on
the standard's example Pulse, check that its public view is exactly the standard's own public example, and then run
your own HEART's Pulse through it, before and after a field is added "under deadline".

## Prerequisites

- Python 3.8 or newer and `curl` (Linux, macOS or WSL). `valve.py` uses only the standard library.
- The repository cloned (see [the training README](../../README.md)).
- For steps 7 and 8: port 43278 free.

## Steps

Run steps 1 to 6 from this folder.

**1. Step one, the schema.** Each top-level field of the example Pulse, its level, and where the level came from:

```sh
X=../../../specification_heartcortex/Version1/examples
python3 valve.py levels $X/pulse-internal.json
```

```text
  /system          public    schema
  /status          public    schema
  /sequence        public    schema
  /intervalSec     public    schema
  /reconnaissance  internal  schema
  /ai              internal  schema
  /tending         internal  schema
  /evolving        internal  schema
  /autonomy        internal  schema
```

**2. Step two, inheritance.** Look inside `reconnaissance`: nothing there is annotated, so all of it inherits.

```sh
python3 valve.py levels $X/pulse-internal.json /reconnaissance
```

```text
  /reconnaissance/state        internal  inherits
  /reconnaissance/activeUsers  internal  inherits
  /reconnaissance/lastEvent    internal  inherits
  /reconnaissance/vitals       internal  inherits
```

**3. Step three, the Card.** The owner finds the vitals revealing and raises them to `private` with a Card
classification (`valve.classifications`, written `<message>:<JSON Pointer>`). A second entry tries to *lower* `ai`:

```sh
python3 valve.py levels $X/pulse-internal.json /reconnaissance \
  --raise pulse:/reconnaissance/vitals=private --raise pulse:/ai=public
```

```text
  /reconnaissance/state        internal  inherits
  /reconnaissance/activeUsers  internal  inherits
  /reconnaissance/lastEvent    internal  inherits
  /reconnaissance/vitals       private   card
  card /ai=public ignored: a Card may raise a level, never lower it (internal stays)
```

**4. Step four, fail closed.** Add a field the schema has never heard of, as a developer might, and read the levels
and two views:

```sh
sed 's/"status": "healthy",/"status": "healthy", "secretField": "x",/' $X/pulse-internal.json > leak.json
python3 valve.py levels leak.json | head -n 3
python3 valve.py internal leak.json
python3 valve.py private leak.json
```

```text
  /system          public    schema
  /status          public    schema
  /secretField     private   fail closed
heart.pulse from leak.json, as a recipient with clearance internal receives it:
  kept:     /system, /status, /sequence, /intervalSec, /reconnaissance, /ai, /tending, /evolving, /autonomy
  removed:  /secretField (private)
  envelope: heartprivacy internal -> internal, heartredacted true
  note:     the message is labelled internal, but it holds private data
heart.pulse from leak.json, as a recipient with clearance private receives it:
  kept:     /system, /status, /secretField, /sequence, /intervalSec, /reconnaissance, /ai, /tending, /evolving, /autonomy
  removed:  nothing
  envelope: heartprivacy internal -> private, heartredacted not set
  note:     the message is labelled internal, but it holds private data
```

**5. The public view.** Filter the owner's Pulse down to `public`, and compare it with the standard's own public
example, [`pulse-public.json`](../../../specification_heartcortex/Version1/examples/pulse-public.json):

```sh
python3 valve.py public $X/pulse-internal.json --compare $X/pulse-public.json
```

```text
heart.pulse from pulse-internal.json, as a recipient with clearance public receives it:
  kept:     /system, /status, /sequence, /intervalSec
  removed:  /reconnaissance (internal), /ai (internal), /tending (internal), /evolving (internal), /autonomy (internal)
  envelope: heartprivacy internal -> public, heartredacted true
  same as pulse-public.json: yes
```

Add `--json` to see the filtered message itself.

**6. A dynamic field.** A property's `value` is marked `dynamic`: its level is its sibling `privacy` field. Then
give the sibling a value that is not a level:

```sh
python3 valve.py levels $X/property.json | tail -n 1
sed 's/"privacy": "internal"/"privacy": "secret"/' $X/property.json | python3 valve.py levels - | tail -n 1
```

```text
  /value     internal  dynamic: its sibling privacy says internal
  /value     private   dynamic, no valid sibling privacy: fail closed
```

**7. Your own HEART's Pulse.** Make a fresh HEART with Season 1's `start.sh` (if you already have `~/my-heart`, it
leaves it as it is, and that is fine too), start it, and run its Pulse through the Valve:

```sh
V=$PWD/valve.py
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
cd ~/my-heart
python3 heart.py 2> heart.log &
sleep 2
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 $V public -
```

```text
…
heart.pulse from stdin, as a recipient with clearance public receives it:
  kept:     /system, /status, /sequence, /intervalSec
  removed:  nothing
  envelope: heartprivacy public -> public, heartredacted not set
```

**8. A field added under deadline.** Stop the HEART, add a `signedInUser` to its Pulse (one `sed`, with a backup),
start it again, and look:

```sh
kill %1
sed -i.bak 's/"intervalSec": PULSE_SEC}$/"intervalSec": PULSE_SEC, "signedInUser": "sam"}/' heart.py
python3 heart.py 2> heart.log &
sleep 2
curl -s http://127.0.0.1:43278/heart/v1/pulse | grep -o '"signedInUser": "[a-z]*"'
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 $V public -
```

```text
"signedInUser": "sam"
heart.pulse from stdin, as a recipient with clearance public receives it:
  kept:     /system, /status, /sequence, /intervalSec
  removed:  /signedInUser (private)
  envelope: heartprivacy public -> public, heartredacted true
  note:     the message is labelled public, but it holds private data
```

> Recorded on a test port (44170); with the default you see 43278. `start.sh` prints its usual lines where this
> shows `…`. All other output is as shown.

## What to notice

- **Every field has exactly one level**, and the tool says which step gave it: the schema, inheritance, the Card,
  or fail closed. Nothing is left without one.
- **Levels only go up.** The Card raised the vitals, but could not make `ai` public: the highest of schema, parent
  and Card wins (HC 5.4.2(5)). So an object marked private always hides everything inside it.
- **An unknown field is private.** `secretField` stays inside for everyone below `private`, until someone classifies
  it. The developer did not publish it by accident.
- **The public view is computed, not hand-written**: filtering the owner's Pulse gives exactly the standard's
  `pulse-public.json`, four required fields, `heartredacted: true` and `heartprivacy: public`.
- **Your HEART's Pulse passes as it is**: it sends only the four public fields. But the Python template builds its
  views by hand, so a field you add is sent to anyone (step 8). The Valve fails it closed and says the label is
  wrong. Once your HEART sends more than the template does, filter every message on its way out, as rule one asks.

## Stop and clean up

```sh
kill %1
mv heart.py.bak heart.py
cd -
rm leak.json
```

The `mv` puts back your `heart.py` as it was before step 8. Keep `~/my-heart` for later episodes.
