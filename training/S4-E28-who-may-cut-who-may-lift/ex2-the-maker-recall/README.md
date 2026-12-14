# Example 2: a maker recalls a model

**What it shows.** The book's own example from the episode. A greenhouse controller is configured with two models,
`example/model-large` version `2026-10-01` and `example/robot-small` version `3.1`, owner `acme-farms` and profile
`greenhouse`. Its owner pinned the model's maker as a **cut authority** with the scope `model:example/robot-small`.
A device obeys a cut only when **two things are true**:

1. **the signer may cut that scope**: the cut's scope lies inside one of the signer's own scopes, and
2. **the device is inside the scope**, judged by its own facts, from its configuration alone.

[`recall.py`](recall.py) sends the maker's cuts to the repository's own device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py) (the second
implementation of the kill switch checks, with its 1,296 test vectors). Nothing in the script decides: the judge
does, by API Standard 7.4 rule 9.2.

Episode: [S4-E28, Any One Can Stop; Many Must Agree to Go](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network.
- The repository cloned (see [the training README](../../README.md)). `recall.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. Run it.** From this folder (`training/S4-E28-who-may-cut-who-may-lift/ex2-the-maker-recall`):

```sh
python3 recall.py
```

```text
THE GREENHOUSE: models model-large and robot-small 3.1; the maker may cut model:example/robot-small
lease for both models             accepted
  (its bucket for the recall: 18, below 100: step 1 reaches it)
1. recall model:…robot-small@3.1  applied, cut epoch 1
  ask model-large to explain?     yes
  ask robot-small to explain?     no: under cut
2. brain-off owner:acme-farms     REFUSED (403): signature-invalid: cut scope not within the signer's scopes
   brain-off all                  REFUSED (403): signature-invalid: cut scope not within the signer's scopes
(with no public log, the same recall reaches 10 of 1,000 greenhouses: step 1 only)

A PUMP whose configuration states no models; it pinned the same maker, with the same scope
recall model:…robot-small@3.1     REFUSED (403): signature-invalid: system outside the cut's scope
brain-off model:…robot-small      REFUSED (403): signature-invalid: system outside the cut's scope
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same.

**2. Read the two refusals side by side.** Both are `403 signature-invalid`, but for the two different
conditions. Find each check in the judge's `apply_cut`:

```sh
grep -n '"signature-invalid: system outside\|"signature-invalid: cut scope not' \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```text
1981:        deny("signature-invalid: system outside the cut's scope")
1989:            deny("signature-invalid: cut scope not within the signer's scopes")
```

## What to notice

- **Step 1 of the book: the device obeys, and only that model goes.** `model:example/robot-small@3.1` lies inside
  the maker's `model:example/robot-small` (a model's scope covers each of its versions), and the greenhouse's
  configuration names that model and version. It is a `revoke-model`, so `model-large` still explains under the same
  lease; `robot-small` is refused.
- **Step 2: the device is inside, the scope isn't the maker's.** The greenhouse is owned by `acme-farms`, so
  condition 2 holds, but `owner:acme-farms` is not inside the maker's scope: refused. So is `all`.
- **No facts, no match.** The pump pinned the same maker, but its configuration states no models, so no `model:`
  cut reaches it, even a `brain-off`. This is the second rejected design from the episode: if a device stating no
  models matched every model scope, the maker could stop a pump that never had its model.
- **Broad cuts arrive in steps.** A `model:` scope is *broad* (it is neither `device:` nor `owner:`), and a broad
  cut from anyone but the owner reaches devices in three steps: 1 %, then 10 %, then all, by a bucket each device
  computes from the signer's key, the cut's ID and its own ID (HC 14.7.4(33)). Without a public log, which needs a
  root (next episode), only step 1 exists. This greenhouse, `greenhouse-162`, is in step 1; the others answer
  "staged" and record nothing. The episode doesn't cover this rule: it is in API Standard 7.4 rule 9.8.
- **What the device can't see.** The book's steps 3 and 4 (a compromised host dropping the model from its Card; no
  rollback to a recalled version) are checked by the Command Center and the model lifecycle, not by this judge.

## Clean up

Nothing to clean: the script starts nothing and writes no files.
