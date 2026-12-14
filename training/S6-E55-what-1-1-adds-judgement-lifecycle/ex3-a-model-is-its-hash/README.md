# Example 3: a model is its hash

**What it shows.** The second half of Episode 55 ([S6-E55: What 1.1 Adds, Part 3](../)) starts with *a model is its
hash*. Two files both called "version three" can differ, and the same weights answer differently with another
quantization. So every model gets a fingerprint, `modelDigest`, over its weights and every runtime setting that
changes its answers. Change any of them and it is a new model, and every route to a new fingerprint is a pin change,
which a person decides. For a model at a provider, which the device can't hash, the pin is marked opaque.

The rule is HC 20.2(1) in
[HEART Model Lifecycle 1.1](../../../specification_heartcortex/Version1/HEART-Model-Lifecycle-1.1.md), Section 2:
`modelDigest` is the SHA-256 over the canonical JSON (RFC 8785) of `{"provider", "model", "version", "weights",
"runtime"}`. [`fingerprint.py`](fingerprint.py) computes it with **your own HEART's** `canonical()`, the RFC 8785
code the Python template uses for every digest and signature, imported from `heart.py` in your `my-heart` folder.

- [`model.json`](model.json) describes a model on the device: `my-model`, version `3`, its weights file
  [`weights.bin`](weights.bin) (a stand-in of one line, not a real model), and its runtime settings.
- [`provider.json`](provider.json) describes a model at a provider: there is no weights file to hash.

The standard lists what `runtime` holds (engine and version, quantization, tokenizer, adapters, sampling, output and
context length, a fixed prompt template) but not its field names: the key names in `model.json` are this example's own.

> **Specified, not built.** The reference Core has 1.0's pins and rollback, but no fingerprints yet.

## Prerequisites

- Python 3.8 or newer, and the repository cloned (see [the training README](../../README.md)).
- A `my-heart` folder from S1-E05. A fresh one is enough: from
  [`../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/`](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/),
  run `sh start.sh ~/my-heart`. Your HEART doesn't need to be running: the script only imports `canonical()` from it.

## Steps

From this folder. The script uses the `heart.py` in `~/my-heart`; add `--heart <folder>` if yours is elsewhere.

**1. The fingerprint of `my-model` version 3.**

```sh
python3 fingerprint.py model.json
```

```text
model     example my-model version 3
weights   91345236044f9bbc…
runtime   adapterSha256, contextLength, engine, maxOutputTokens, promptTemplateSha256, quantization, sampling, tokenizerSha256
left out  the owner's instructions
modelDigest ac410ac517c446cce03cc010c7040bc54980c0a50a8cd3bc5dcd4cb2af396092
```

Treat this as the pinned model. With `--set`, the script changes one setting and compares the result with
`model.json` as it is (a path such as `quantization.bits` means `runtime.quantization.bits`).

**2. Same weights, another quantization.** 4 bits instead of 8:

```sh
python3 fingerprint.py model.json --set quantization.bits=4
```

```text
…
modelDigest 9df7abf886569ae89050ff3a2ffb84b985f33b2e599822bc57c54f6645afc2c3
NOT the pin: a new model
  changing the pin is destructive: a person decides
```

A sampling setting does the same: `--set sampling.temperature=0.8` gives `7ed26b23…`, also not the pin.

**3. Another file, still called "version 3".** Keep the pinned digest, copy the model into your my-heart folder, and
change its weights file by one line:

```sh
PIN=$(python3 fingerprint.py model.json --digest-only)
cp model.json weights.bin ~/my-heart/
echo "one line more" >> ~/my-heart/weights.bin
python3 fingerprint.py ~/my-heart/model.json --pinned $PIN
```

```text
model     example my-model version 3
weights   f08d47da233062f4…
…
modelDigest 5d715879f2a9a97b63804072cffa1d103f2450e59385fc85bf9d90237ce458ec
NOT the pin: a new model
  changing the pin is destructive: a person decides
```

**4. What is not part of the model.** The owner's instructions change what is asked, not the model:

```sh
python3 fingerprint.py model.json --set "instructions=Answer in long sentences."
```

```text
…
modelDigest ac410ac517c446cce03cc010c7040bc54980c0a50a8cd3bc5dcd4cb2af396092
same as the pin: the same model
```

**5. A model at a provider.**

```sh
python3 fingerprint.py provider.json
```

```text
model     example-cloud big-model version 2026-11-01
weights   null, opaque: true (at a provider: not hashable)
runtime   maxOutputTokens, sampling
modelDigest 0fc4b634aa6c9ee147f60abd600fe16849b7744815b4cbd6ca296a224d3afed5
```

> These outputs come from a real run, from a fresh `my-heart`. The digests are the same on any machine, as long as
> `weights.bin` is byte for byte as in the repository (a Git setting that rewrites line endings would change it, and
> so the digests of steps 1, 2 and 4).

## What to notice

- **The version string proves nothing.** Steps 1 to 3 all say "my-model version 3", and each is a different model.
  The fingerprint changes; the name doesn't.
- **Every route is a pin change.** A new file, a new setting or something learned: whatever makes a purpose run with
  a different `modelDigest` is a change of its pin, risk `destructive`, so a person with proof of presence decides
  (HC 20.3.1(1)). The exceptions all lead back to something a person already approved: the previous pin, the factory
  model, or alternatives pinned in advance.
- **Only what changes the answers is in it.** The owner's instructions are left out (step 4), as HC 20.2(1) says.
- **A provider's model is opaque.** With `weights: null` the device can only pin the provider, model, version and its
  own settings, and it does not use an answer that reports a different model or version (HC 20.2(3), HC 20.2(3)(a)).
  New weights served under the same version string are caught only by drift monitoring.
- **The same canonical JSON as everything else.** The digest uses your HEART's `canonical()`, the code it already uses
  for Action digests and signatures; the standard's own `heart_switch.py` gives the same bytes.

## Clean up

```sh
rm ~/my-heart/model.json ~/my-heart/weights.bin
```

Keep `~/my-heart` itself for later episodes: this example didn't change `heart.py`.
