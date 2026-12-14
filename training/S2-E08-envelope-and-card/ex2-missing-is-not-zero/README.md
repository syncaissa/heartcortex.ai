# Example 2: a missing value is not zero

**What it shows.** From episode S2-E08, *One Envelope and the Card*, rule two of the five rules for change:
*missing means "not available to you"*. A missing box never means zero, false or empty. The Valve removes the fields
a caller may not see, so the same Pulse reaches the owner with its health numbers and reaches anyone else without
them, and the envelope says `heartredacted: true`. A client that fills in a default would tell its user that a
system with three open problems has none.

You use the standard's own pair of example Pulses, the owner's view
([`pulse-internal.json`](../../../specification_heartcortex/Version1/examples/pulse-internal.json)) and the public
view of the same message ([`pulse-public.json`](../../../specification_heartcortex/Version1/examples/pulse-public.json)),
and your own HEART's live Pulse. [`open-issues.py`](open-issues.py) reads each with two readers: a naive one that
turns a missing count into 0, and a HEART one that follows rule two.

## Prerequisites

- Example 1 done, and your HEART still running on port 43278.

## Steps

Run everything from this folder.

**1. Make the two copies.** The owner's example says `openIssues: 0`; make it a system with three open problems,
as in the episode. The public copy is the standard's, unchanged.

```sh
X=../../../specification_heartcortex/Version1/examples
sed 's/"openIssues": 0/"openIssues": 3/' $X/pulse-internal.json > owner.json
cp $X/pulse-public.json anonymous.json
```

**2. Compare the outside of the two envelopes** with Example 1's helper.

```sh
python3 ../ex1-read-the-envelope/envelope.py owner.json
python3 ../ex1-read-the-envelope/envelope.py anonymous.json
```

```text
what:      heart.pulse (standard)
from:      /heart/com.syncaissa.pitch-lab/browser-7f2c
when:      2026-11-07T18:40:00Z (the sender's clock: a label only)
privacy:   internal
redacted?  no
data:      system, status, sequence, intervalSec, reconnaissance, ai, tending, evolving, autonomy
envelope:  9 of 9 required attributes: OK
what:      heart.pulse (standard)
from:      /heart/com.syncaissa.pitch-lab/browser-7f2c
when:      2026-11-07T18:40:00Z (the sender's clock: a label only)
privacy:   public
redacted?  yes, the Valve removed something
data:      system, status, sequence, intervalSec
envelope:  9 of 9 required attributes: OK
```

**3. Ask both readers how many issues are open.**

```sh
python3 open-issues.py owner.json anonymous.json
```

```text
owner.json  (heartprivacy: internal)
  naive reader: 3
  HEART reader: 3
anonymous.json  (heartprivacy: public)
  naive reader: 0
  HEART reader: not available to you (heartredacted: true, the Valve removed fields)
```

**4. Ask your own HEART.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 open-issues.py
```

```text
stdin  (heartprivacy: public)
  naive reader: 0
  HEART reader: not available to you (not in this view)
```

> Recorded on a test port; all output is otherwise as shown.

## What to notice

- **Same message, same `id`, two views.** The public copy keeps `system`, `status`, `sequence` and `intervalSec`;
  the Valve took `reconnaissance`, `ai`, `tending`, `evolving` and `autonomy` out, and the envelope says so.
- **The naive reader is wrong for anyone but the owner.** It reports 0 open issues for a system with 3. Rule two
  forbids that reading; `heartredacted` makes the removal visible.
- **Your own HEART's Pulse has no `tending` box at all**: the Python template's Basic Pulse does not send one. The
  HEART reader still says "not available", which is the only safe thing to say.
- **The cost:** a client must handle absence explicitly. That is the price of one message shape serving every
  clearance.

## Stop and clean up

```sh
rm owner.json anonymous.json
```

Leave your HEART running for Example 3.
