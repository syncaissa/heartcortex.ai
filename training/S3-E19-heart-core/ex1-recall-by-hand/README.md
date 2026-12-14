# Example 1: Recall by hand, then by script

**What it shows.** In [S3-E19](../README.md), the HEART Core understands a request with no model at all: the
**Recall tier** turns the request and every text of every entry into a set of word stems (lowercase, drop stop
words like "the" and "please", strip endings like "ing" and "ed"), and scores the overlap:

```text
score = shared stems / (√ request stems × √ entry stems)
```

The reference Core then uses three numbers: below a **threshold of 0.25** a score is no match; the best must beat
the runner-up by a **margin of 0.02**; and at most **8** candidates would go to a model.

[`recall.py`](recall.py) prints that arithmetic for any request, step by step. It ranks the standard's API Index
(and the standard's example custom definitions) with the standard's own no-model ranking,
[`recall_check.py`](../../../specification_heartcortex/Version1/tools/recall_check.py), which uses the same stop
list, endings and score as the reference Core in
[`heart-core-rs`](../../../heart-core-rs/crates/heart-core/src/recall.rs). It is a look at the arithmetic, not a
HEART Core: it never calls anything.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). No HEART needs to be running.

## Steps

Run every command from this folder. These are the episode's four requests, in order.

**1. "Reboot the controller": a clear match.**

```sh
python3 recall.py "Reboot the controller"
```

```text
request  "Reboot the controller" -> {controller, reboot}
  stop words dropped: the
best     postLifecycleOperation, text "reboot" -> {reboot}
  shared {reboot}: 1 / (√2 × √1) = 0.71
runner-up postSafetyStop: 0.27
threshold 0.25 passed, margin 0.44 > 0.02: -> postLifecycleOperation
```

**2. "How full is the tank?": a product's own words.**

```sh
python3 recall.py "How full is the tank?"
```

```text
request  "How full is the tank?" -> {full, tank}
  stop words dropped: how, is, the
best     com.acme.tank.level, text "Tank level" -> {level, tank}
  shared {tank}: 1 / (√2 × √2) = 0.50
runner-up ask: 0.00
threshold 0.25 passed, margin 0.50 > 0.02: -> com.acme.tank.level
```

`com.acme.tank.level` is not a standard operation: it is the standard's example custom property,
[`modbus-tcp-tank-level.json`](../../../specification_heartcortex/Version1/examples/custom/modbus-tcp-tank-level.json),
with the title "Tank level" and the description "Water level in the main tank."

**3. "Schedule a restart for Sunday night": a tie.**

```sh
python3 recall.py "Schedule a restart for Sunday night"
```

```text
request  "Schedule a restart for Sunday night" -> {night, restart, schedule, sunday}
  stop words dropped: a, for
best     postLifecycleOperation, text "restart" -> {restart}
  shared {restart}: 1 / (√4 × √1) = 0.50
runner-up postSchedules: 0.50
margin 0.00: a tie between postLifecycleOperation, postSchedules
-> no answer by Recall: a model chooses from the shortlist, or the person is asked
```

**4. "It is too hot in here": nothing in common.**

```sh
python3 recall.py "It is too hot in here"
```

```text
request  "It is too hot in here" -> {here, hot, too}
  stop words dropped: it, is, in
every score is 0: no entry shares a single stem
-> not understood (with no model, the HEART does not guess)
```

**5. Endings, too.** Try a request with endings to strip:

```sh
python3 recall.py "Restarting the pumps"
```

```text
request  "Restarting the pumps" -> {pump, restart}
  stop words dropped: the
  endings stripped: restarting->restart, pumps->pump
best     postLifecycleOperation, text "restart" -> {restart}
  shared {restart}: 1 / (√2 × √1) = 0.71
runner-up com.acme.pump.set_flow: 0.50
threshold 0.25 passed, margin 0.21 > 0.02: -> postLifecycleOperation
```

**6. Check your homework.** Work out the score of "power down the unit" against the phrase "power down" with a
pencil first, then run `python3 recall.py "power down the unit"` to check it.

## What to notice

- **It is arithmetic you can do with a pencil.** The numbers are the episode's: 0.71 for "Reboot the controller",
  with a runner-up at 0.27; exactly one half for "How full is the tank?".
- **A product's own words are enough.** The tank-level property is understood from its title alone, with no model
  and no training: just the words the maker already wrote. The best text of an entry counts: its description,
  "Water level in the main tank", scores only about 0.35.
- **A tie is not an answer.** The restart and the schedule score the same, so the margin rule fails. The reference
  Core then asks a model to choose between the shortlisted targets, or, with no model, asks the person.
  (The standard's ranking lists ties in name order, which is why a script that "just takes the first" picks the
  immediate restart.)
- **No shared stem, no guess.** "It is too hot in here" scores zero everywhere, so it is not understood.
- **The whole tier is data plus a few lines of code.** Run
  `python3 ../../../specification_heartcortex/Version1/tools/recall_check.py` to see how often it picks the right
  target on the standard's starter set of requests (top-1 86%, top-8 94% in this release).

## Clean up

Nothing to clean up: the script only reads the repository.
