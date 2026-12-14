# Example 1: confidence only lowers

**What it shows.** Episode 55 ([S6-E55: What 1.1 Adds, Part 3](../)) starts with a rule that fits in three words:
*confidence only lowers*. A brain gives each Proposal a band (`low`, `medium` or `high`) and a view of whether the
situation is like what it was tested on (`ood`: `in`, `out` or `unknown`). The Core never takes those at face value.
It computes its own **effective band**, always the lowest of several things, and runs its own out-of-domain check,
which needs no model. At A5 an allowlisted AI write may run without a person; when the effective band is below the
owner's `minAutoConfidence` (`high` by default), or the effective `ood` is not `in`, the Action waits for a person,
marked `lowered`, with one reason. And the other direction is closed: no confidence ever makes an Action run that
would otherwise wait.

[`band.py`](band.py) works through those rules for one Proposal, in Python with the standard library only. It reads
the standard's own example calibration statement,
[`calibration-statement.json`](../../../specification_heartcortex/Version1/examples/calibration-statement.json)
(model `acme-llm-7b`, version `2026.11`, measured on the problems `sensors.no-reading` and
`actuators.not-responding`). The rules are in
[HEART AI Judgement and People 1.1](../../../specification_heartcortex/Version1/HEART-AI-Judgement-and-People-1.1.md),
Sections 2.1 to 2.4 (HC 19.2.1 to HC 19.2.4).

> **Specified, not built.** The reference Core does no judgement lowering yet: what is true today is that its gate
> never reads a confidence at all. `band.py` is a teaching copy of the text of the rules, not of running code.

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, nothing is
  sent anywhere, and no model is used: the script only reads one file.

## Steps

From this folder. In each step you play the model: `--model` is the band it gives, `--ood` its own view.

**1. Sure, familiar, calibrated: it runs.**

```sh
python3 band.py --model high --ood in
```

```text
Proposal: an allowlisted AI write at A5, minAutoConfidence high
  model's band          high
  calibration in force  acme-cal-2026-11 (acme-llm-7b 2026.11)
  demoted in service    no
  claims                all grounded
  effective band        high
  ood: model in, Core in (sensors.no-reading is in the domain) -> in
Gate: runs without a person
```

**2. Less sure: it waits.**

```sh
python3 band.py --model medium --ood in
```

```text
…
  effective band        medium
  ood: model in, Core in (sensors.no-reading is in the domain) -> in
Gate: waits for a person (judgement.lowered: true, loweredReason: low-confidence)
```

**3. The model says "familiar territory", the Core disagrees.** `--code` is the Proposal's `problemCode`. `sensors.stuck` is a standard fault code, but the
calibration statement was never measured on it.

```sh
python3 band.py --model high --ood in --code sensors.stuck
```

```text
…
  effective band        high
  ood: model in, Core out (sensors.stuck is not in the domain) -> out
Gate: waits for a person (judgement.lowered: true, loweredReason: out-of-domain)
```

A model that gives no `ood` at all counts as `unknown`, which also waits (`python3 band.py --model high` ends with
`loweredReason: unknown-domain`).

**4. Another version answered.** A statement is in force only for the exact model it measured.

```sh
python3 band.py --model high --ood in --answered-by acme-llm-7b@2026.12
```

```text
…
  calibration in force  none for acme-llm-7b@2026.12
…
  effective band        none
  ood: model in, Core out (no statement in force) -> out
Gate: waits for a person (judgement.lowered: true, loweredReason: no-calibration)
```

**5. One claim was refused, or the band was demoted in service.**

```sh
python3 band.py --model high --ood in --claim-refused
python3 band.py --model high --ood in --demoted high
```

```text
…
  claims                one refused: all AI text withheld, security.model.ungrounded
  effective band        none
…
Gate: waits for a person (judgement.lowered: true, loweredReason: ungrounded)
…
  demoted in service    high -> medium
…
  effective band        medium
…
Gate: waits for a person (judgement.lowered: true, loweredReason: miscalibrated)
```

**6. The closed direction.** A write that is not on the allowlist waits, whatever the band.

```sh
python3 band.py --model high --ood in --not-allowlisted
```

```text
Proposal: an AI write that is NOT on the allowlist, at A5
  model's band          high
Gate: waits for a person (not allowlisted; the judgement is not read)
```

**7. The owner's threshold.** `medium` is the lowest the owner may choose; `low` is refused.

```sh
python3 band.py --model medium --ood in --min medium
python3 band.py --model high --ood in --min low
```

```text
Proposal: an allowlisted AI write at A5, minAutoConfidence medium
…
Gate: runs without a person
minAutoConfidence 'low': refused, 400 invalid-request (only high or medium)
```

> These outputs come from a real run (with `REPO` set to the repository root, as on a staging copy). Lines shown as
> "…" are the same as in step 1.

## What to notice

- **Every input can only pull the band down.** The effective band is the lowest of the model's band, `none` with no
  statement in force, one band lower after a demotion, and `none` after a refused claim (HC 19.2.1(3)). Nothing in the
  script, or in the standard, adds to a band.
- **The Core's own check needs no model.** In step 3 the model said `in`; the Core said `out` because the problem was
  never measured, and the stricter view won (HC 19.2.2(1), HC 19.2.2(4)).
- **Lowering is per Action.** The Action waits exactly as in mode `suggest`, with `judgement.lowered: true` and one
  `loweredReason`, the first of `care`, `ungrounded`, `no-calibration`, `miscalibrated`, `out-of-domain`,
  `unknown-domain`, `low-confidence` that applies (HC 19.2.1(2), HC 19.2.3(1)). The level and mode don't change.
- **High confidence buys nothing in the other direction** (step 6): for the same Action, the gate's answer with any
  judgement equals its answer with none, except for lowering (HC 19.2.4(1)(a)).

## Clean up

Nothing to clean up: the script wrote nothing and started nothing. Your `my-heart` folder is not used here.
