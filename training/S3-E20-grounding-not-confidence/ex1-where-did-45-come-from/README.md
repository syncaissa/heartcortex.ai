# Example 1: where did 45 come from?

**What it shows.** Episode 20 ([S3-E20: Grounding, Not Confidence](../)) asks one question of every value a model
hands the HEART Core: *where did this number come from?* Someone says "a bit more flow please", and a model answers
"set the flow to 45 litres a minute", very sure. The Core doesn't look at how sure the model is. It checks the
claimed source of each value: `stated` must really appear in the request, `default` must equal the definition's
declared default, and anything it can't check is refused.

[`ground.py`](ground.py) runs those steps in the order the reference Core runs them
([`serve.rs`](../../../heart-core-rs/crates/heart-core/src/serve.rs), `act_on_intent()` and `grounded()`), in
Python with the standard library only:

1. the **shortlist**: Recall, with no model, over the standard's
   [API Index](../../../specification_heartcortex/Version1/core/api-index-1.0.json) and its 16 worked
   [custom definitions](../../../specification_heartcortex/Version1/examples/custom/), scored by the spec's own
   [`recall_check.py`](../../../specification_heartcortex/Version1/tools/recall_check.py);
2. a target outside the shortlist: `security.model.invented`, and "not understood";
3. **grounding** of every argument: `security.model.ungrounded`, and a question;
4. the target's **input schema**.

You play the model: you type the Intent it returns. The script stops after the schema, and says so. The real Core
then checks clearance, scopes, callers and guards, and anything that is not a read waits at the approval gate.

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, and nothing
  is sent anywhere: the script only reads files.

## Steps

From this folder. The episode's slide saves typing with a shell variable; this does the same as steps 1 and 2:

```sh
INTENT='{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 45}, "grounding": {"litresPerMin": "stated"}}'
python3 ground.py "a bit more flow please" "$INTENT"
python3 ground.py "set the pump flow to 45 litres a minute" "$INTENT"
```

**1. The episode's case: 45, "stated", but never said.**

```sh
python3 ground.py "a bit more flow please" \
  '{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 45}, "grounding": {"litresPerMin": "stated"}}'
```

```text
request:   'a bit more flow please'
shortlist: 2 targets, best com.acme.pump.set_flow 0.408, getEnvironment 0.204
intent:    com.acme.pump.set_flow {"litresPerMin": 45} grounding {"litresPerMin": "stated"}
outcome:   needs-clarification
question:  What value do you want for litresPerMin?
Rhythm:    security.model.ungrounded (warning)
```

**2. The same Intent, when the person really said 45.**

```sh
python3 ground.py "set the pump flow to 45 litres a minute" \
  '{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 45}, "grounding": {"litresPerMin": "stated"}}'
```

```text
request:   'set the pump flow to 45 litres a minute'
shortlist: 2 targets, best com.acme.pump.set_flow 0.632, com.acme.pump.set_target 0.108
intent:    com.acme.pump.set_flow {"litresPerMin": 45} grounding {"litresPerMin": "stated"}
grounding: every value has a source the Core checked
schema:    arguments pass the definition's inputSchema
next:      clearance, scopes, callers, guards, then the gate (not modelled here)
```

**3. The model changes its story: "system-state".**

```sh
python3 ground.py "a bit more flow please" \
  '{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 45}, "grounding": {"litresPerMin": "system-state"}}'
```

```text
…
outcome:   needs-clarification
question:  What value do you want for litresPerMin?
Rhythm:    security.model.ungrounded (warning)
```

**4. The model invents a target, and then a value out of range.**

```sh
python3 ground.py "a bit more flow please" \
  '{"target": "com.acme.pump.boost", "arguments": {}, "grounding": {}}'
python3 ground.py "set the pump flow to 150" \
  '{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 150}, "grounding": {"litresPerMin": "stated"}}'
```

```text
…
intent:    com.acme.pump.boost {} grounding {}
outcome:   not-understood (I do not know how to do that on this system.)
Rhythm:    security.model.invented (warning): A model named a target outside the shortlist
…
intent:    com.acme.pump.set_flow {"litresPerMin": 150} grounding {"litresPerMin": "stated"}
grounding: every value has a source the Core checked
outcome:   refused (arguments/litresPerMin: above maximum); nothing is sent
```

> These outputs come from a real run.

## What to notice

- **No confidence anywhere.** The Intent has no score, and adding one would change nothing: the check is about the
  source of 45, not about how sure the model was.
- **"Stated" is a claim, and the Core checks it.** 45 is not among the numbers in "a bit more flow please", so the
  Core asks. In step 2 the same Intent goes on, because 45 is in the request.
- **The reference Core is stricter than the standard.** The standard allows `system-state` (a value read just now),
  but the reference Core can't check that claim at this point, so it refuses it (step 3).
- **Every refusal leaves a trace.** `security.model.ungrounded` and `security.model.invented` go into the Rhythm, so
  a model that keeps inventing values or targets is visible.
- **Grounded is not the same as allowed.** 150 was really said, but the definition's schema allows 0 to 120, so
  nothing reaches register 20 (step 4).
- **The person sees a question, never a guess.** That is the homework of the episode: trace it yourself in
  [`serve.rs`](../../../heart-core-rs/crates/heart-core/src/serve.rs).

## Clean up

Nothing to clean up: the script only reads files.
