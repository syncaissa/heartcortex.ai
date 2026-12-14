# Example 3: look it up yourself: the real receipt and the rules behind it

**What it shows.** [S3-E18](../README.md) quotes three things you can find in this repository: the standard's
published receipt (a singing-practice app, Pitch Lab, asked a model to explain intonation drift), the one line in
the reference Core that gives a model the **lower** of two limits, and the rules for salted commitments. Here you
read them yourself.

[`fields.py`](fields.py) prints the published receipt,
[`examples/receipt.json`](../../../specification_heartcortex/Version1/examples/receipt.json), field by field, with
each field's privacy level from the
[receipt schema](../../../specification_heartcortex/Version1/schemas/1.1/receipt.schema.json). Standard library
only. The other steps use `grep`.

## Prerequisites

- Python 3.8 or newer and `grep`.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, and nothing
  is sent anywhere.

## Steps

From this folder.

**1. The published receipt, field by field.**

```sh
python3 fields.py
```

```text
heart.receipt from /heart/com.syncaissa.pitch-lab/browser-7f2c
  id               public    e93a6d10-4c5…
  recipient        public    kind model-provider, name (internal)
  highestLevelSent public    "internal"
  purpose          internal  "ask: explain intonation drift"
  bytesSent        internal  1840
  contentSha256    internal  9f86d081884c…
  commitment       internal  "sha256-salted"
  transforms       internal  recordingPath: drop, pitchFrames: summarize
  blocked          public    false
```

**2. Two limits, the lower wins.** When a caller asks through `/ask`, the reference Core filters what the model sees
to the caller's clearance or the model ceiling, whichever is lower:

```sh
grep -n -B2 "caller.clearance.min" ../../../heart-core-rs/crates/heart-core/src/serve.rs
```

```text
74-    fn model_clearance(&self, caller: &Caller, use_: &str) -> Level {
75-        let provider = self.pin_for(use_).map_or(String::new(), |p| text(&p, "provider"));
76:        caller.clearance.min(self.model_ceiling(&provider))
```

**3. The rules for salted commitments**, in Part 5 (Privacy), Section 4.5:

```sh
grep -n -o "HC 5.4.5([123])\*\* .*" ../../../specification_heartcortex/Version1/HEART-Part-5-Privacy-1.0.md
```

```text
124:HC 5.4.5(1)** *[Advanced; upgrades HC 5.4.5(4)]* For each transfer the system shall generate a fresh random salt of at least 32 bytes, and record in the receipt `contentSha256` as SHA-256 over the salt followed by the exact payload, with `commitment: "sha256-salted"` (test `SEC-09-RECEIPT-COMMITMENT`).
125:HC 5.4.5(2)** *[Advanced; upgrades HC 5.4.5(4)]* The system shall not put the salt in the receipt (no test yet).
127:HC 5.4.5(3)** *[Advanced; upgrades HC 5.4.5(4)]* A `hash` transform applied to a field shall use HMAC-SHA-256 with a secret key held only by the system, never a plain hash (no test yet).
```

**4. The salt goes in first.** The reference Core hashes the salt, then the payload:

```sh
grep -n -A1 "hash.update(salt)" ../../../heart-core-rs/crates/heart-core/src/core_impl.rs
```

```text
1904:        hash.update(salt);
1905-        hash.update(payload);
```

**5. The model ceiling and its consent rule.**

```sh
grep -n -o "HC 5.4.4(3)\*\* .*" ../../../specification_heartcortex/Version1/HEART-Part-5-Privacy-1.0.md
```

```text
108:HC 5.4.4(3)** *[Advanced; upgrades HC 5.4.4(1)]* A system shall send a model provider no field above `internal` while no consent for the purpose `model-provider` is granted (module `privacy`, HC 3.14(6) [Part 3, Section 14, rule 6]), whatever `llmCeiling` says, and shall refuse with `409 conflict` a request that sets `llmCeiling` to `private` while no such consent is granted (test `P5-AI`).
```

## What to notice

- **A receipt is a message with its own levels.** Its `id`, recipient kind, `highestLevelSent` and `blocked` are
  public: anyone may see *that* a transfer happened and how private it was. The recipient's name, the purpose, the
  size and the commitment are `internal`.
- **Paths, never values.** The transforms name `recordingPath` (dropped) and `pitchFrames` (summarized), not what
  was in them.
- **"The minimum of the two" really is one line** of the reference Core, so asking a model can never be a way
  around the Valve.
- **The salt rule is written as a "shall"**, with the test that checks it (`SEC-09-RECEIPT-COMMITMENT`), and the
  standard says plainly where there is no test yet.

## Clean up

Nothing to clean up: these commands only read files.
