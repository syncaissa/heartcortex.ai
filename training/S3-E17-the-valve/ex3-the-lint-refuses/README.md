# Example 3: the alert a lint refuses

**What it shows.** From episode S3-E17, *The Valve: Privacy as Structure*: **Redaction Validity**. If every required
field has exactly its parent's level, and the required fields at the root are public, every filtered view is still a
valid message, at every clearance. The specification's validator checks this on every published schema. Here you run
the same check, then play the maker from the episode who makes an alert's `cause` required: the lint refuses it, and
you see why, by filtering a real alert down to `public` the way an anonymous dashboard would receive it. Then you try
the tempting fix.

[`lint.py`](lint.py) is check 3 of the specification's
[`tools/validate.py`](../../../specification_heartcortex/Version1/tools/validate.py) in the standard library only
(the full validator also needs `jsonschema` and `PyYAML`). It filters with Example 2's
[`valve.py`](../ex2-pulse-through-the-valve/valve.py).

## Prerequisites

- Python 3.8 or newer (Linux, macOS or WSL). No server, no port, nothing sent anywhere.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run everything from this folder.

**1. Lint the standard.** The eleven message schemas the validator checks:

```sh
python3 lint.py
```

```text
privacy lint: 11 message schemas of the standard
OK: every required field has its parent's level
```

**2. The standard alert's public view.** The example alert ([`arrhythmia.json`](../../../specification_heartcortex/Version1/examples/arrhythmia.json))
holds a `cause`, which is `internal`. Filter it to `public` and check it as a consumer would:

```sh
X=../../../specification_heartcortex/Version1/examples
python3 lint.py view arrhythmia $X/arrhythmia.json public
```

```text
public view of arrhythmia.json with the arrhythmia schema:
  kept:     /id, /code, /severity, /status, /detectedAt
  removed:  /component, /summary, /explanation, /evidence, /actions, /cause
  valid:    every required field is still there
```

**3. Be the maker.** Extend the alert so that every alert must say why: `cause` becomes required. Then lint it.

```sh
python3 lint.py require arrhythmia cause > my-alert.schema.json
python3 lint.py my-alert.schema.json
```

```text
privacy lint: my-alert.schema.json
FAIL my-alert/cause: required but internal, parent is public
```

**4. What the lint protects.** The same alert, filtered for the same anonymous dashboard, but checked against the
maker's schema:

```sh
python3 lint.py view my-alert.schema.json $X/arrhythmia.json public
python3 lint.py view my-alert.schema.json $X/arrhythmia.json internal
```

```text
public view of arrhythmia.json with the my-alert schema:
  kept:     /id, /code, /severity, /status, /detectedAt
  removed:  /component, /summary, /explanation, /evidence, /actions, /cause
  INVALID:  required but missing: /cause
  a consumer cannot tell this from a broken message, and throws it away
internal view of arrhythmia.json with the my-alert schema:
  kept:     /id, /code, /severity, /status, /detectedAt, /component, /summary, /explanation, /evidence, /actions, /cause
  removed:  nothing
  valid:    every required field is still there
```

**5. The tempting fix.** Make `cause` required *and* public. The lint is happy now:

```sh
python3 lint.py require arrhythmia cause public > tempting.schema.json
python3 lint.py tempting.schema.json
python3 lint.py view tempting.schema.json $X/arrhythmia.json public
```

```text
privacy lint: tempting.schema.json
OK: every required field has its parent's level
public view of arrhythmia.json with the tempting schema:
  kept:     /id, /code, /severity, /status, /detectedAt, /cause
  removed:  /component, /summary, /explanation, /evidence, /actions
  valid:    every required field is still there
```

## What to notice

- **The standard passes its own rule.** Every required field of every message type is public at the root, so every
  message type has a useful public view: who it is, and whether it is healthy.
- **The lint catches the mistake before any message is sent.** With `cause` required but internal, the public view
  is invalid (step 4): the anonymous dashboard that most needed "something is wrong" would throw the alert away.
  The owner's `internal` view is fine, which is why the mistake is easy to miss in testing.
- **Making `cause` public is the wrong fix.** The view is valid, but every anonymous caller now reads the diagnosis
  ("The primary AI provider returned 'overloaded'…"), and a diagnosis can name components, users or places.
- **The right fix is the standard's own schema**: `cause` stays optional (step 2). The schema then says what is
  true: a caller may or may not be cleared to see the cause.
- **The lint checks only schemas.** A level an owner sets in the Card is checked elsewhere: Part 5, HC 5.4.3(4)(a)
  has the system refuse a Card classification that raises a required field. Either way, classify only optional fields.

## Clean up

```sh
rm my-alert.schema.json tempting.schema.json
```
