# Example 2: 501 or 404, a known room or no room at all

**What it shows.** Rule three of the Feature Sets: an operation above the system's Feature Set, or from a module it
does not list, answers **501** with the code `not-implemented`: "the standard defines this, and this product doesn't
offer it". A path the standard does not know answers **404** `not-found`: "there is no such thing". The template keeps
a list of the standard's paths to tell the two apart. Episode: [S2-E11, Three Feature Sets and Modules](../).

[`knock.py`](knock.py) asks a HEART for Basic, Connected, Full and module paths, and one misspelled path, and prints
each answer's status and code.

## Prerequisites

- Python 3.8 or newer and `curl`.
- The Basic HEART from Example 1 running on port 43278, in the same terminal. If it is not, do Example 1's steps 1
  and 2 first.

## Steps

**1. Knock on the doors.** From this folder:

```sh
python3 knock.py
```

```text
Basic      /heart/v1/pulse            200 ok
Basic      /heart/v1/arrhythmias      200 ok
Connected  /heart/v1/rhythm           501 not-implemented
Connected  /heart/v1/ask              501 not-implemented
Connected  /heart/v1/inbox            501 not-implemented
Connected  /heart/v1/subscriptions    501 not-implemented
Full       /heart/v1/capabilities     501 not-implemented
Full       /heart/v1/evolution        501 not-implemented
module     /heart/v1/properties       501 not-implemented
Actions    /heart/v1/actions          501 not-implemented
typo       /heart/v1/rhytm            404 not-found
```

**2. Read the two signs in full.** The event log, spelled right and spelled wrong:

```sh
curl -s http://127.0.0.1:43278/heart/v1/rhythm; echo
curl -s http://127.0.0.1:43278/heart/v1/rhytm; echo
```

```text
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
{"type": "https://heartcortex.ai/problems/not-found", "title": "not found", "status": 404, "detail": "No such operation", "code": "not-found"}
```

> Recorded on a test port (`python3 knock.py http://127.0.0.1:<port>`); with the default you see 43278. All other
> output is the same.

## What to notice

- **The Card already told you.** `featureSet` is `basic` and `modules` is empty (Example 1), so every Connected, Full
  and module path answers 501. A dashboard that gets 501 for the event log knows the product isn't Connected, and
  stops asking.
- **A typing mistake is not a missing feature.** `rhytm` is not a path of the standard, so it is 404. With only 404s,
  a client could not tell the two apart.
- **The Action operations answer 501 here too**, because this HEART has nothing that creates an Action. Example 3
  changes that.

## Stop and clean up

Leave the HEART running for Example 3, or stop it with `kill %1` (and `rm -rf ~/my-heart-e11`). Nothing was changed.
