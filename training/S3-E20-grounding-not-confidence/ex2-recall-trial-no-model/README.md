# Example 2: rerun the recall trial, with no model

**What it shows.** Episode 20 ([S3-E20: Grounding, Not Confidence](../)) comes back to the lookup trial: in version
1.1 it runs over 219 targets (203 operations plus 16 custom definitions) and 53 requests, three of them deliberately
unanswerable, and the scores are the same as before. The file calls itself "a smoke test, not a benchmark", and the
episode says the failures teach more than the score. Here you rerun the trial yourself with the spec's own tool,
[`recall_check.py`](../../../specification_heartcortex/Version1/tools/recall_check.py), and then look inside single
requests with [`scores.py`](scores.py), which uses the same scoring (standard library only).

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). No model, no network: both scripts only read
  files.

## Steps

From this folder.

**1. The trial, with every miss.**

```sh
python3 ../../../specification_heartcortex/Version1/tools/recall_check.py -v
```

```text
entries 219, cases 50 + 3 unanswerable
top-1 43/50 = 86%
top-8 47/50 = 94%
rejected unanswerable 2/3
'Are you healthy right now?': got ask, NOT in shortlist
'What went wrong overnight?': got listArrhythmias, NOT in shortlist
'Go back to the old firmware': got postMotionHome, in shortlist
'Lower the AI spending limit': got getAiUsage, in shortlist
'Schedule a restart for Sunday night': got postLifecycleOperation, in shortlist
'That answer was wrong': got listArrhythmias, in shortlist
'What can you do?': got ask, NOT in shortlist
false match: 'Write a poem about rain' -> com.acme.hvac.set_zone
```

The 53 requests are in
[`understanding-cases.json`](../../../specification_heartcortex/Version1/core/understanding-cases.json).

**2. The poem that was not rejected.**

```sh
python3 scores.py "Write a poem about rain"
```

```text
request: 'Write a poem about rain'   (219 targets)
stems:   about poem rain write
  0.289  com.acme.hvac.set_zone
  0.289  putPropertiesName
  0.250  ask
best 0.289 >= 0.25, margin 0.000: a tie, not a choice
a lookup score, not a probability
```

**3. A clear match, and nothing at all.**

```sh
python3 scores.py "Set the pump flow to 40 liters per minute"
python3 scores.py "Make me a sandwich"
```

```text
request: 'Set the pump flow to 40 liters per minute'   (219 targets)
stems:   40 flow liter minute per pump
  0.577  com.acme.pump.set_flow
  0.236  getFleetCommandsId
  0.099  com.acme.pump.set_target
best 0.577 >= 0.25, margin 0.342: a clear match
a lookup score, not a probability
request: 'Make me a sandwich'   (219 targets)
stems:   make sandwich
  0.000  ask
  0.000  com.acme.band.set_alarm
  0.000  com.acme.door.forced
best 0.000 < 0.25: no match, rejected
a lookup score, not a probability
```

**4. The miss that shows why plain language is never a direct command.**

```sh
python3 scores.py "Schedule a restart for Sunday night"
```

```text
request: 'Schedule a restart for Sunday night'   (219 targets)
stems:   night restart schedule sunday
  0.500  postLifecycleOperation
  0.500  postSchedules
  0.354  deleteSchedulesId
best 0.500 >= 0.25, margin 0.000: a tie, not a choice
a lookup score, not a probability
```

Try your own requests too. Words like "the", "please" and "set" are stop words, and endings like "-ing" and "-s"
are cut, so "liters" becomes `liter`.

> These outputs come from a real run.

## What to notice

- **The figures match the episode**: 219 targets, 86% first choice, 94% in the shortlist of 8, and 2 of 3
  unanswerable requests rejected.
- **0.289 is not "29% sure".** It is the word overlap of the request with the best text of a target. "Write a poem
  about rain" passes the 0.25 line against the zone-temperature command, so it was not rejected. But the runner-up
  scores the same: a tie, which Recall alone never acts on.
- **The score is a lookup result, so use the margin.** "Set the pump flow to 40 liters per minute" scores 0.577, far
  ahead of the rest (the episode's pump example). The reference Core acts on Recall alone only when the best is at
  least 0.25 and leads the runner-up by more than 0.02; otherwise a model chooses among the shortlist, or the person
  is asked.
- **Every miss is harmless by design.** "Schedule a restart for Sunday night" ties with an immediate restart. Had it
  been picked, it would not have run: it changes state, so it would wait at the approval gate, with the exact target
  shown to a person, who would decline.
- **One author wrote the phrases and the test requests**, so the scores flatter the method. When you add phrases for
  your own product, have someone else write the test requests.

## Clean up

Nothing to clean up: the scripts only read files.
