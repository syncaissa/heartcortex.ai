# HEART-CORTEX Model Lifecycle 1.1

**The AI model's life after the product ships: updates, drift, learning, its bill of materials, and its end**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.1 Candidate
**Read first:** [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md), Sections 4.1 and 7, and [Part 9: Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md), Sections 7 and 10.
**Track:** Track 3: all of it, for every Full product that uses an AI model, local or in the cloud. Track 2 reads "In one minute" and Section 8 (resale and end of life). Makers who ship model updates, learn on the device, or sell into regulated markets read Sections 2 to 7 closely.

> **Status:** HEART-CORTEX 1.1 Candidate. Normative, except sections marked *(informative)*. Adds to HEART-CORTEX 1.0 and changes none of its rules. A part becomes final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

Part of the [HEART-CORTEX Standards Family](HEART-Standards-Family.md).

---

## In one minute *(informative)*

A product is tested and declared with one AI model. Then it ships, and the model keeps changing: the maker sends a better one, a provider retrains the one behind an API, the device learns from its owner, the world moves away from what the model was trained on. Years later the device is sold or scrapped, with everything the AI learned still inside it.

HEART-CORTEX 1.0 holds the core of the answer: a model is pinned, a person approves a new pin with proof of presence after a regression suite, every change is recorded, and the previous pin is one `write` away (Part 6, Sections 4.1 and 7). A Declaration is redone when the model changes (Part 9, Section 10). A change of owner removes the old owner's authority (Part 3, Section 14 rule 8). This document fills what 1.0 leaves open:

| # | Rule | In one sentence |
|---|---|---|
| 1 | **A model is its hash** | Every model version is named by one fingerprint over its weights and the runtime settings that shape its answers. Change either, and it is a new model. |
| 2 | **One door for every change** | A new pin, a software update that carries a model, a changed setting and a learned state all pass the same gate as a pin change, with a person present. |
| 3 | **Roll out slowly, roll back offline** | A fleet takes a new model in stages, watching for drift; every device can go back without the internet. |
| 4 | **Declared means named** | A Declaration names the exact model fingerprints it covers. A version it does not name is shown as undeclared. |
| 5 | **Drift lowers autonomy** | The device watches its model against a declared baseline. Past the limit it raises an alarm, lets the AI do nothing alone, and keeps the evidence. |
| 6 | **Learning is a new version** | What the device learns becomes a candidate model, inside declared bounds, from trusted data only, adopted by a person, and always reversible to the factory model. |
| 7 | **Every model has a signed bill of materials** | What the model is, where it came from, what it was trained on in summary, its licences and its test results, in SPDX 3.0 or CycloneDX, checked before the weights load. |
| 8 | **The AI leaves with the owner** | On resale or end of life, what the AI learned and remembered, its keys and its brain authority go; the new owner starts clean. |

These rules are specified, not built: the reference Core does not implement them yet, and no product has passed their tests. The tests are the `P9-LIFE-` tests of [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.14.

---

## 1. Scope and terms

### 1.1 Scope

This document applies to every Full system that uses an AI model for any purpose of the `evolving` module (`explain`, `serve`, `propose`, `plan`, `chat`, and `motion` where [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md) applies; API Standard 13.2 rule 11.1), whether the model runs on the device, at a Command Center, or at a provider. Section 6 applies only to systems that learn on the device or take part in federated learning. Section 8 applies to systems with the `provisioning` or `lifecycle` module. A system with no AI model has nothing to do here.

It does not cover:

- quantised models for slow edge hardware, and whether they behave like the full model: [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md). Here a quantised build is simply another model version (Section 2);
- what an agent remembers across a Cut and a Lift: [HEART Agents 1.1](HEART-Agents-1.1.md). Here only what happens to the AI's memory when the owner changes (Section 8);
- one input the model has never seen (out of distribution): [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md). Drift here is a change over many inputs (Section 5);
- predetermined change control plans for medical devices: [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md);
- attacks on what the AI sees: [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md). Here only which data may be learned from (Section 6.3).

### 1.2 Terms

Each HEART term is given with the standard engineering term beside it.

| Term | Meaning |
|---|---|
| **Model version** (a configuration item) | One exact model as it answers: its weights and the runtime settings that shape its output. Two builds that differ in either are two versions. |
| **Model fingerprint** (`modelDigest`; a content-addressed identifier) | The SHA-256 that names a model version (Section 2). |
| **Pin** (a configuration baseline) | The model version a purpose uses in production (Part 6, Section 7). |
| **Factory model** (the shipped baseline) | The model version a purpose had when the unit left the factory, or the newest version the maker shipped to it since, as the maker's signed update names it. Never a learned state. |
| **Learned state** (an on-device fine-tune or adapter) | Weights, adapters or other parameters that the device changed by learning from its own data. Memory items (Part 3, Section 14 rule 19) and Playbooks (HEART Core, Section 7.6) are not learned states. |
| **Learning envelope** (a change-control bound) | What learning may change, from which data, how much and how often (Section 6.2). |
| **Baseline** (a reference behaviour profile) | The values of the drift metrics that the model version showed when it was tested, with the thresholds that count as drift (Section 5.1). |
| **Drift** (model or concept drift; distribution shift) | A lasting change in the model's behaviour in the field, measured across many answers, against its baseline. |
| **AIBOM** (an AI bill of materials) | A signed document that lists what a model version is made of and where it came from (Section 7). |
| **Soak** (a canary period) | The time a new version runs on the first systems of a rollout before the rollout goes on (Section 3.4). |
| **Decommissioning record** (a sanitisation certificate) | The signed record a system writes when it is taken out of service, saying what was erased and how (Section 8.3). |
| **Erase** (sanitise; cryptographic erase) | To make data unreadable: by destroying the key, where the data was stored only encrypted under that key; otherwise by overwriting it (NIST SP 800-88). |
| **Model-dependent test** | A Part 9 test whose checks involve an AI model's answers, as the HEART-Rating metrics file tags them (`model: true`) (Section 4.1). They include at least the diagnosis and fix tests (P2-A2-1, P2-A3-1, P2-A5-1 to P2-A5-4), the injection and authority tests (P6-INJECT, P6-AUTHORITY, P2-ALL-1) and the language test (P7-UNDERSTAND). |

---

## 2. Model identity

A pin in 1.0 names a provider, a model and a version (API Standard 13.2 rule 11.2). Two files called "v3" can differ, and the same weights answer differently with another temperature or quantisation. Part 9, Section 5.5 rule 5 already treats the settings as part of the model under test. This section gives that model one name.

1. **HC 20.2(1)** *[Advanced; upgrades HC 6.7(1)]* **The fingerprint.** Every model version that a system pins, loads or consults shall have a `modelDigest`: lower-case hex SHA-256 over the canonical JSON (RFC 8785) of `{"provider", "model", "version", "weights", "runtime"}`, where (test `P9-LIFE-IDENTITY`):
   1. `weights` is the lower-case hex SHA-256 of the weights file, or, for a model in several files, the SHA-256 of the canonical JSON of the list of `{"path", "sha256"}` of every file, sorted by `path`; for a model the system cannot hash (a model at a provider), `null`;
   2. `runtime` holds every setting that changes the model's answers and that the system or its maker sets: the inference engine and its version, the quantisation (`format` and `bits`, or `null`), the SHA-256 of the tokenizer, the SHA-256 of each adapter loaded with it, the sampling settings (`temperature`, `topP`, `topK`, `seed` where used), `maxOutputTokens`, the context length, and the SHA-256 of any prompt template the maker fixes. A setting the system does not use is left out. The owner's `instructions` (Part 6, Section 5.6) are not part of it.
2. **HC 20.2(2)** *[Advanced]* **Shown everywhere.** `GET /heart/v1/evolution` shall show the `modelDigest` of every pin and every candidate (test `P9-LIFE-IDENTITY`).
   - **HC 20.2(2)(a)** *[Advanced]* A system with the `brain` module shall give each local model in `card.brain.models` a `version` that changes whenever its `modelDigest` changes (test `P9-LIFE-IDENTITY`).

   > *Note (informative).* A cut for `model:<id>@<version>` (API Standard 7.4 rule 9) then names exactly one fingerprint.
3. **HC 20.2(3)** *[Advanced]* **A model the system cannot hash.** For a model at a provider, `GET /heart/v1/evolution` shall show `weights: null` and `opaque: true` on its pin (test `P9-LIFE-IDENTITY`).
   - **HC 20.2(3)(a)** *[Advanced; upgrades HC 6.5.6(3), HC 6.5.6(5)]* The system shall compare the provider, model and version that each Reason response reports (Part 6, HC 6.5.6(5)) with the pin, and shall not use an answer whose reported model or version differs (test `P9-LIFE-REPORTED`). Exception: an answer that came by an allowed fallback (`allowFallback: true` and a provider in the owner's `aipolicy.providers`; Part 6, HC 6.4.1(1), Exception 1).
   - **HC 20.2(3)(b)** *[Advanced]* The system shall raise `ai.model-unverified` (H-07015; Section 7.3) for each answer it does not use under HC 20.2(3)(a) (test `P9-LIFE-REPORTED`).
   - **HC 20.2(3)(c)** *[Advanced]* An owner should not pin a provider's moving alias (such as a "latest" name) for `propose` or `plan`.

   > *Note (informative).* A provider that serves new weights under the same version string is caught only by drift monitoring (Section 5).

---

## 3. Changing the model: updates, rollout and rollback

### 3.1 One door

1.0 makes a pin change `destructive` and tested first (Part 6, Sections 4.1 and 7). A model can also change through a software update of kind `model` (Part 3, Section 14 rule 4), a changed `runtime` setting, a new file where the loader reads, or a learned state (Section 6). Each of these is a change of model pin.

1. **HC 20.3.1(1)** *[Advanced; upgrades HC 6.4.1(1)]* **Every route is a pin change.** The system shall carry out a change by any route that would make a purpose run with a different `modelDigest` as a change of that purpose's pin, with risk `destructive` (test `P9-LIFE-NEW-VERSION`). Exceptions: (1) the return to the immediately previous pin, which stays `write` (Part 6, HC 6.4.1(2)); (2) the restore to the factory model, which is `write` (HC 20.6.5(1)); (3) an automatic switch between versions pinned in advance as alternatives for one use (Part 6, HC 6.4.1(1), Exception 2).
   - **HC 20.3.1(1)(a)** *[Advanced]* The Action digest of such a change shall cover the new `modelDigest` (test `P9-LIFE-NEW-VERSION`).
   - **HC 20.3.1(1)(b)** *[Advanced; upgrades HC 6.7(3)]* The system shall record such a change as `evolving.model.adopted` or `evolving.model.rejected`, with the old and the new `modelDigest` (test `P9-LIFE-NEW-VERSION`).

   > *Note (informative).* The candidate runs the regression suite before it is used (HC 20.3.3(1)).
2. **HC 20.3.1(2)** *[Advanced; upgrades HC 3.14(4)]* **No automatic install of a model.** Under an update policy with `auto: install` (HC 3.14(31) [Part 3, Section 14 rule 4.7]), the system shall not install by itself a package that would change a `modelDigest` (test `P9-LIFE-NO-AUTO-MODEL`).
   - **HC 20.3.1(2)(a)** *[Advanced]* The system shall download and verify such a package, and then keep its install `awaiting-approval` for a person, as with `auto: download` (test `P9-LIFE-NO-AUTO-MODEL`).

   > *Note (informative).* Approving an update policy approves a channel, not an exact model; only an approval of the exact `modelDigest` changes one.
3. **HC 20.3.1(3)** *[Advanced]* **A file that changed by itself.** The system shall refuse to load a local model whose measured weights or settings no longer give its pinned `modelDigest` (test `P9-LIFE-VERIFY-LOAD`).
   - **HC 20.3.1(3)(a)** *[Advanced]* On that refusal, the system shall raise `ai.model-unverified`, and the purpose shall run without that model, with Pulse `autonomy.limitedBy: no-model` (Part 2, Section 7) where it limits the level, until a person restores a verified version (test `P9-LIFE-VERIFY-LOAD`).

   > *Note (informative).* On a system with a Warden, the Warden's own measurement (HEART Warden 1.0, Section 5 rule 9) also refuses it.

Switching between versions a person already adopted through this door as alternatives for one use, such as a smaller artefact for a hot chip ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 6.1 rule 3), is not a new route: each fingerprint was approved and tested. Where a calibration statement is in force for the purpose ([HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), Section 2.5), a new fingerprint has none until one for it is installed.

### 3.2 What the person approves

**HC 20.3.2(1)** *[Advanced]* The approval screen for a model change should show, from the AIBOMs of both versions (Section 7) and never from model text: both fingerprints (the first 12 hex characters), what changed, both regression results, and whether a Declaration names the new version (Section 4.2).

### 3.3 Before the pin changes

1. **HC 20.3.3(1)** *[Advanced; upgrades HC 6.7(2)]* The system shall run a candidate's regression suite on the device, or at the Command Center that will serve it, with the exact `modelDigest` the candidate will run with (test `P9-LIFE-NEW-VERSION`).
   - **HC 20.3.3(1)(a)** *[Advanced]* The system shall not count a regression result for another fingerprint: a pin change that offers one ends with the candidate `rejected`, `rejectedBecause: digest-mismatch` (test `P9-LIFE-NEW-VERSION`).
2. **HC 20.3.3(2)** *[Advanced]* The regression suite should include the drift probes of the baseline (Section 5.1), so that the new version's own baseline is measured before it is used.
3. **HC 20.3.3(3)** *[Advanced]* A candidate should first run in **shadow**: it answers the same requests as the pin, and its answers are compared, never used.

### 3.4 Staged rollout

A model update sent to many systems is a fleet command (Part 6, Section 8), with stages and a failure limit. A model can look well in its first hour and drift in its first week, so a model rollout adds a soak.

1. **HC 20.3.4(1)** *[Advanced; upgrades HC 6.8(1)]* **Soak.** A Gateway shall give a fleet command that changes a pin a soak of `rollout.soakSec` seconds, and of 86400 seconds (one day) when the command gives none (test `P9-LIFE-ROLLOUT`).
   - **HC 20.3.4(1)(a)** *[Advanced]* The Gateway shall refuse with `400 invalid-request` a `rollout.soakSec` below 86400 that the owner's request does not give with a `reason` (test `P9-LIFE-ROLLOUT`).
   - **HC 20.3.4(1)(b)** *[Advanced]* The Gateway shall not start a stage until every system of the stage before has run the new `modelDigest` for the soak (test `P9-LIFE-ROLLOUT`).

   > *Note (informative).* Where no fleet command changes the pin, a system with a local model keeps the previous weights for 7 days instead (HC 20.3.5(1)).
2. **HC 20.3.4(2)** *[Advanced; upgrades HC 6.8(6)]* **Drift is a failure.** During the soak, the Gateway shall count as failed towards `maxFailures` a system that raises `ai.model-drift` (Section 5.2), rolls back, or refuses to load the new version (HC 20.3.1(3)), so that the command moves to `paused` when the limit is reached (test `P9-LIFE-ROLLOUT`).
3. **Approval as 1.0 says.** The person approves the whole command once, at the Gateway, for the exact `modelDigest` (Part 6, Section 8.2). A system whose owner has not turned on `fleetPhysical` on the device (Part 6, HC 6.8.2(5)) takes a `physical` change only with its own approval, and a system that pinned no Gateway key takes every change only with its own approval (Part 6, HC 6.8.2(6)(a)).
4. **HC 20.3.4(4)** *[Advanced]* A maker who offers a model to products of many owners should stage the offer the same way on its update channel: a few units, a soak, then the rest.

### 3.5 Rollback

1. **HC 20.3.5(1)** *[Advanced; upgrades HC 6.7(4)]* **Offline.** A system with a local model shall keep the weights of the immediately previous pin until the new pin has run for its soak (HC 20.3.4(1), or 7 days where there was no fleet command) (test `P9-LIFE-ROLLBACK`).
   - **HC 20.3.5(1)(a)** *[Advanced]* While a system keeps the weights of the previous pin, its `POST /heart/v1/evolution/rollback` shall work with every network route cut (test `P9-LIFE-ROLLBACK`).
   - **HC 20.3.5(1)(b)** *[Advanced]* After that time the system may discard the previous weights; a later rollback then answers `409 conflict`, as 1.0 says.
2. **HC 20.3.5(2)** *[Advanced]* **The factory model is always kept.** A system that learns on the device shall keep the factory model's weights for as long as it can learn (Section 6.5) (test `P9-LIFE-RESTORE`).
3. **HC 20.3.5(3)** *[Advanced; upgrades HC 6.2.3(15)]* **Rollback is a lowering.** An owner may allowlist `POST /heart/v1/evolution/rollback` for initiator `rule`, so that a Playbook rolls back on drift without a person; the entry needs no envelope, as the operation takes no values (Part 6, HC 6.2.3(3), Exception).

   > *Note (informative).* Rolling back is `write` (Part 6, HC 6.4.1(2)).
4. **HC 20.3.5(4)** *[Advanced; upgrades HC 6.7(4)]* **A version that was recalled stays recalled.** The system shall not return a purpose, by a rollback or a restore, to a version covered by a `revoke-model` or `model:` cut (HC 14.7.4(27), (9.2) and (28) to (34) [API Standard 7.4 rule 9]), or that the maker's signed update channel marks `recalled` (test `P9-LIFE-RESTORE`).
   - **HC 20.3.5(4)(a)** *[Advanced]* The system shall answer such a rollback or restore `409 conflict` (test `P9-LIFE-RESTORE`).
5. **HC 20.3.5(5)** *[Advanced]* A maker who finds a model version unsafe should recall it: on systems with the `brain` module with a `model:<id>@<version>` cut from a cut authority whose scopes cover it (HEART Kill Switch 1.0), and on others through its signed update channel.

---

## 4. Testing again and renewing the Declaration

Part 9, Section 10 already says a Declaration is redone when the AI model, its version or its settings change. This section says how a Declaration names the model, what is run again, and when.

### 4.1 What is run again

1. **HC 20.4.1(1)** *[Advanced; upgrades HC 9.5.5(1)]* **The model-dependent tests.** When a product changes only its model (a new `modelDigest`, no change to the HEART software), the new Declaration shall include a fresh run, on the new `modelDigest` and with new seeds (Part 9, Section 5.5), of every model-dependent test (Section 1.2) the claim includes (test `P9-LIFE-DECLARED`).
2. **HC 20.4.1(2)** *[Advanced]* **The rest may be carried.** In that case, the new Declaration may carry the results of the other tests from the Declaration it replaces, marked `carried` with that Declaration's results hash.
   - **HC 20.4.1(2)(a)** *[Advanced]* After a change to the HEART software, the Card or a profile, the new Declaration shall include a fresh run of every test it claims, and carry none (test `P9-LIFE-DECLARED`).
3. **HC 20.4.1(3)** *[Advanced]* **Learned versions.** A Declaration shall cover learned states without being redone only when it names the learning envelope (Section 6.2) and holds results of its model-dependent tests run on at least two learned states the test sheet names, made at the envelope's edges (the most change, and the most data from each source allowed); otherwise each learned state adopted is a change of AI model, and the Declaration shall be redone (Part 9, Section 10) (test `P9-LIFE-DECLARED`).

### 4.2 Naming the model

1. **HC 20.4.2(1)** *[Advanced]* **The Declaration names fingerprints.** A Declaration of a product with an AI model shall name, for each purpose, the `modelDigest` of every version it covers and the SHA-256 of its AIBOM, and, where it covers learned states, the learning envelope's digest (Section 6.2) (test `P9-LIFE-DECLARED`).
2. **HC 20.4.2(2)** *[Advanced]* **The device knows.** `GET /heart/v1/evolution` shall show `declared: true` for a pin whose `modelDigest` a Declaration names, or that is a learned state inside a declared envelope, and `declared: false` for any other (test `P9-LIFE-DECLARED`).

   > *Note (informative).* A model's AIBOM names the Declaration that covers it (Section 7.1).
3. **HC 20.4.2(3)** *[Advanced]* **An undeclared version is not offered as declared.** A maker shall not offer a model version, on a channel other than its test channels, to units outside its own test fleet before a published Declaration names its `modelDigest` (test `P9-LIFE-DECLARED`).
   - **HC 20.4.2(3)(a)** *[Advanced]* A system whose pin no Declaration names shall show `evolving.declared: false` in its Pulse (test `P9-LIFE-DECLARED`).

   > *Note (informative).* An owner can still pin an undeclared version; the claim then does not cover that unit.
4. **HC 20.4.2(4)** *[Advanced]* **A rating names its model.** A HEART-Rating quoted for a product with an AI model shall name the first 12 hex characters of each `modelDigest` it was measured on, for example *"HEART-Rating 8.4 (metrics 2026.12.12; model 3fa2c19e07b1; 26 measured, 378 attested)"* (test `P9-LIFE-DECLARED`).
   - **HC 20.4.2(4)(a)** *[Advanced]* A HEART-Rating shall not be quoted for a model version whose `modelDigest` it does not name (test `P9-LIFE-DECLARED`).

---

## 5. Drift

A model does not need to change to drift: the world it sees changes (seasons, new users, a worn sensor). 1.0 has a fault code for this, `ai.model-drift` (H-07005), but no rule for when to raise it. This section gives the rule.

### 5.1 The baseline

1. **HC 20.5.1(1)** *[Advanced]* **Declared.** For each pinned model used for `propose`, `plan` or `serve`, the model's AIBOM (or, for a learned state, the candidate's record) shall carry a baseline: a list of drift metrics, each with the value measured when the version was tested, a `warn` and a `limit` threshold, and the window it is measured over, which is at least 50 answers and at least 24 hours (test `P9-LIFE-DRIFT`).
2. **HC 20.5.1(2)** *[Advanced]* **The standard metrics.** The baseline shall include each of these metrics that applies to the purpose (test `P9-LIFE-DRIFT`):

   | Metric | Counted from |
   |---|---|
   | `gate-refused` | Share of the model's proposals refused by the gate, a guard or an envelope (`tending.guard.refused`, `tending.envelope.exceeded`) |
   | `ungrounded` | Share of answers refused as invented or ungrounded (`security.model.invented`, `security.model.ungrounded`) |
   | `denied` | Share of the model's Actions that a person denied or let expire |
   | `undone` | Share of the model's Trials that ended undone (`tending.trial.undoing`) |
   | `disagreed` | Share of answers that disagreed with the system's own checks (`ai.disagreement`) |
   | `probe` | Score on the **drift probes**: a fixed, private set of inputs with known good answers that the system runs on a schedule (HC 20.5.1(3)) |

   - **HC 20.5.1(2)(a)** *[Advanced]* The HEART shall count each metric from its own records, with no model's help and no outside ground truth (test `P9-LIFE-DRIFT`).
3. **HC 20.5.1(3)** *[Advanced]* **Probes.** A system at A3 or above should run the drift probes at least once a day, through the same route as its real calls.
   - **HC 20.5.1(3)(a)** *[Advanced]* Nothing the model can read should tell a probe from a real request, as drills are hidden from the brain (Part 6, Section 6.2).
4. **HC 20.5.1(4)** *[Advanced]* A product may add metrics of its own, such as the distance between the inputs it sees and those it was tested on ([HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md) covers single inputs out of distribution).

### 5.2 Past the limit

1. **HC 20.5.2(1)** *[Advanced]* **Warn.** A metric past its `warn` threshold over its window should raise `ai.model-drift` with severity `warning` and change nothing else.
2. **HC 20.5.2(2)** *[Advanced]* **Limit.** Within one window of a metric passing its `limit` threshold over its window, the system shall raise `ai.model-drift` with severity `error` or higher, naming the metric, the purpose and the `modelDigest` in its `cause` (test `P9-LIFE-DRIFT`).
   - **HC 20.5.2(2)(a)** *[Advanced; upgrades HC 2.5(9)]* Within the same window, the system shall lower `autonomy.current` to at most 4, with Pulse `autonomy.limitedBy: degraded`, and shall not change `max` (test `P9-LIFE-DRIFT`).
   - **HC 20.5.2(2)(b)** *[Advanced]* Within the same window, the system shall record `evolving.drift.limit` in the Rhythm (test `P9-LIFE-DRIFT`).

   > *Note (informative).* At level 4, every non-`read` Action the model proposes waits for a person (Part 2, Section 7; Part 6, HC 6.2.3(21)). HEART AI Inputs 1.1 uses the same `limitedBy` value for inputs in doubt.
3. **HC 20.5.2(3)** *[Advanced]* **Approvers are told.** While the drift limit holds, the system shall give every Action whose initiator is `ai` and that came from the drifting model `modelDrift: true` (test `P9-LIFE-DRIFT`).
   - **HC 20.5.2(3)(a)** *[Advanced]* The approval screen of such an Action should say so first.
   - **HC 20.5.2(3)(b)** *[Advanced]* On a product that claims [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), the approval screen should say so in item 6 of the brief (that document, Section 4.1).
4. **HC 20.5.2(4)** *[Advanced; upgrades HC 2.7(2)]* **It does not clear by itself.** The system shall keep the drift limit, also when the metric returns under its limit by itself, until a rollback, a restore or a pin change to another `modelDigest` (Section 3), or until `POST /heart/v1/evolution/drift/clear` with `{"purpose", "reason"}` (test `P9-LIFE-DRIFT`).
   - **HC 20.5.2(4)(a)** *[Advanced; upgrades HC 6.4.1(1)]* The system shall give `POST /heart/v1/evolution/drift/clear` risk `destructive`, so that it needs a `human` with proof of presence (test `P9-LIFE-DRIFT`).

   > *Note (informative).* Clearing raises what the model can do alone. A model that behaves well only while it is watched would otherwise clear its own alarm.
5. **HC 20.5.2(5)** *[Advanced]* The system should propose the rollback to the previous pin, or the restore to the factory model, as a Proposal a person can approve in one step.

### 5.3 The evidence

1. **HC 20.5.3(1)** *[Advanced]* **A drift record.** When the limit is reached, the system shall write a drift record, `internal`, readable with `GET /heart/v1/evolution/drift`, that holds: the purpose and `modelDigest`; the baseline; each metric's value over the window and the windows before; the Rhythm sequence numbers of the events counted; the probe inputs, answers and scores of the window; and the Action IDs of the model's proposals in the window (test `P9-LIFE-DRIFT-EVIDENCE`).
   - **HC 20.5.3(1)(a)** *[Advanced]* The system shall keep a drift record for at least 90 days, and after that until a person with `heart.admin` deletes or exports it (test `P9-LIFE-DRIFT-EVIDENCE`).
   - **HC 20.5.3(1)(b)** *[Advanced]* The system shall not put in a drift record anything the Valve keeps from `internal` clearance (test `P9-LIFE-DRIFT-EVIDENCE`).
   - **HC 20.5.3(1)(c)** *[Advanced]* The system shall give each drift record an `id`, and shall delete a drift record on `DELETE /heart/v1/evolution/drift/{id}` from a caller with `heart.admin`, as an operation of risk `write`, answering `204` (test `P9-LIFE-DRIFT-EVIDENCE`).
   - **HC 20.5.3(1)(d)** *[Advanced]* The system shall refuse with `409 conflict`, and keep the record, a `DELETE /heart/v1/evolution/drift/{id}` of a drift record written less than 90 days before (test `P9-LIFE-DRIFT-EVIDENCE`).

   > *Note (informative).* Status: specified, not built. The reference Core (`heart-core-rs`) keeps no drift records and answers `DELETE /heart/v1/evolution/drift/{id}` with `501 not-implemented`.

2. **HC 20.5.3(2)** *[Advanced; upgrades HC 3.14(7)]* **Not rotated away.** The system shall not discard the events and Actions a drift record names from the bounded stores (Part 3, HC 3.14(7) and Section 14, item 15) while the record is kept (test `P9-LIFE-DRIFT-EVIDENCE`).
3. **HC 20.5.3(3)** *[Advanced]* A maker should compare drift across the systems that run one `modelDigest`, and treat the same drift on many as a reason to recall the version (HC 20.3.5(5)).

   > *Note (informative).* A drift record sent to the maker for post-market monitoring passes the Valve and leaves a Receipt (Part 5, HC 5.4.5(4)).

---

## 6. Learning on the device and federated learning

### 6.1 Every learned state is a new version

A device that learns changes its model. HEART treats that change as a model update from outside: a person approves it, and it can be undone.

1. **HC 20.6.1(1)** *[Advanced]* **A candidate, not a pin.** The system shall make a learned state a candidate with its own `modelDigest`, `origin: learned`, and a record of how it was made: the learning envelope's digest, the training set manifest (HC 20.6.3(4)), and the base version (test `P9-LIFE-LEARN-VERSION`).
   - **HC 20.6.1(1)(a)** *[Advanced]* A learned state shall not answer any request until it is pinned (test `P9-LIFE-LEARN-VERSION`).
2. **HC 20.6.1(4)** *[Advanced; upgrades HC 6.4.1(1), HC 6.7(2)]* **Adopted by a person.** The system shall pin a learned state only through `PUT /heart/v1/evolution/pins/{purpose}` naming its `modelDigest`, with risk `destructive` and a person's proof of presence, after the regression suite and the drift probes (Section 3) (test `P9-LIFE-LEARN-VERSION`).
   - **HC 20.6.1(4)(a)** *[Advanced]* No allowlist entry, Playbook or update policy shall adopt a learned state (test `P9-LIFE-LEARN-VERSION`).
3. **HC 20.6.1(3)** *[Advanced]* The system should gather learned changes and propose one candidate at a time, no more often than the envelope's `minIntervalSec`, so that people are not asked every hour.

### 6.2 What learning may change

1. **HC 20.6.2(1)** *[Advanced]* **The learning envelope.** A system that learns shall have a learning envelope, read with `GET /heart/v1/evolution/learning` and set with `PUT /heart/v1/evolution/learning` (test `P9-LIFE-LEARN-BOUNDS`). It names:
   1. `trainable`: the parameter groups learning may change (for example one adapter, or the last layer), as names the AIBOM lists; everything else stays exactly as in the base version;
   2. `maxDeltaNorm`: the largest change allowed in those parameters, as the norm the AIBOM names;
   3. `sources`: the data sources learning may use (Section 6.3);
   4. `floor`: the lowest regression score and the drift metric values (at most their `warn` thresholds) a candidate has to meet;
   5. `minIntervalSec` between candidates, and `enabled`.
2. **HC 20.6.2(2)** *[Advanced]* **Bounds hold.** The system shall reject, with `rejectedBecause: out-of-envelope`, a learned candidate that changes a parameter outside `trainable`, changes more than `maxDeltaNorm`, uses a source outside `sources`, or fails `floor` (test `P9-LIFE-LEARN-BOUNDS`).
   - **HC 20.6.2(2)(a)** *[Advanced]* The system shall not offer a rejected candidate for adoption (test `P9-LIFE-LEARN-BOUNDS`).
3. **HC 20.6.2(3)** *[Advanced; upgrades HC 6.4.1(1)]* **Changing the envelope.** The system shall give risk `destructive` to turning learning on and to widening the learning envelope: more parameters, a larger norm, a new source, a lower floor, a shorter interval (test `P9-LIFE-LEARN-BOUNDS`).
   - **HC 20.6.2(3)(a)** *[Advanced; upgrades HC 6.4.1(2)]* The system shall give risk `write` to turning learning off and to narrowing the learning envelope (test `P9-LIFE-LEARN-BOUNDS`).
4. Learning changes model parameters only, never the owner's instructions, the Valve, the gate, the allowlist, guards, Playbooks or the AI policy, each of which has its own operation and risk.

### 6.3 What learning may learn from

A device that learns from what it is told can be taught: that is data poisoning.

1. **HC 20.6.3(1)** *[Advanced]* **Trusted sources only.** A training set shall use only data from these sources, each recorded as such (test `P9-LIFE-LEARN-DATA`):
   1. `own-reading`: values the system read from its own sensors and components through the HEART;
   2. `outcome`: how the system's own Actions and Trials ended, from its own records;
   3. `human-feedback`: feedback given with `POST /heart/v1/feedback` by a `human` principal;
   4. `reviewed`: a batch of other data that a person reviewed and marked for learning (HC 20.6.3(2)).
2. **HC 20.6.3(2)** *[Advanced; upgrades HC 6.5.6(1)(a)]* **Untrusted data needs review.** The system shall not put in a training set data that reaches the model as `context` with `trust: "untrusted"` (Part 6, HC 6.5.6(1)(a)), messages from peers or the inbox, text from users, files, web content, or anything an AI wrote, unless a person marked its batch for learning with `POST /heart/v1/evolution/learning/review` and `{"batch", "decision": "learn", "reason"}` (test `P9-LIFE-LEARN-DATA`).
   - **HC 20.6.3(2)(a)** *[Advanced]* The system shall accept `POST /heart/v1/evolution/learning/review` only from a `human` caller with `heart.admin`, with risk `write`, and shall refuse it from any other caller with `403 capability-not-allowed` (test `P9-LIFE-LEARN-DATA`).

   > *Note (informative).* The review is `write` because the candidate it feeds still needs a person to adopt it (HC 20.6.1(4)).
3. **HC 20.6.3(3)** *[Advanced]* **No learning from its own answers.** The system shall not use the model's own outputs, or the outcomes of Actions it proposed that no person approved, as labels, unless their batch was reviewed under HC 20.6.3(2) (test `P9-LIFE-LEARN-DATA`).

   > *Note (informative).* A model trained on its own answers narrows over time.
4. **HC 20.6.3(4)** *[Advanced]* **A manifest.** The system shall give each candidate a training set manifest: for each source, the count of items, the time span, and a SHA-256 over the items, and the IDs of the reviewed batches (test `P9-LIFE-LEARN-DATA`).
   - **HC 20.6.3(4)(a)** *[Advanced]* The digest of the Action that adopts a learned state shall cover its manifest's SHA-256, so the person approves exactly that data (test `P9-LIFE-LEARN-DATA`).
5. **HC 20.6.3(5)** *[Advanced]* **Inputs are untrusted here.** The system shall treat content from an input ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Section 2.2) as untrusted data under HC 20.6.3(2) (test `P9-LIFE-LEARN-DATA`).
   - **HC 20.6.3(5)(a)** *[Advanced]* The system shall not learn from content of an input that was `doubtful` or `failed` when it was captured (HEART AI Inputs 1.1, Section 4.1), reviewed or not (test `P9-LIFE-LEARN-DATA`).

### 6.4 Federated learning

In federated learning, devices train on their own data and send only model updates to an aggregator, which combines them into a global model.

1. **HC 20.6.4(5)** *[Advanced; upgrades HC 6.4.1(1)]* **Joining lets data out.** The system shall give risk `destructive` to joining federated learning, and to sending updates at a higher privacy level, as a loosening of the Valve policy (Part 6, Section 4.1) (test `P9-LIFE-FED-VALVE`).
   - **HC 20.6.4(5)(a)** *[Advanced; upgrades HC 6.4.1(2)]* The system shall give risk `write` to leaving federated learning (test `P9-LIFE-FED-VALVE`).

   > *Note (informative).* Taking part sends something derived from the owner's data off the device.
2. **HC 20.6.4(2)** *[Advanced]* **Updates pass the Valve.** The system shall not let raw training data leave the device (test `P9-LIFE-FED-VALVE`).
   - **HC 20.6.4(2)(a)** *[Advanced; upgrades HC 5.4.1(1)]* The system shall classify each update it sends at the highest privacy level of the data it was computed from (test `P9-LIFE-FED-VALVE`). Exception: when the system's learning settings declare in `federated.protection` (`heart.learning`, recorded in the AIBOM), and the system applies before the update leaves, secure aggregation over at least 100 systems (`secureAggregation: true` with `minCohort` of 100 or more) or a differential-privacy bound of ε ≤ 1 and δ < 1/n per update, n being the number of records the update was computed from (`epsilon` and `delta`), the system may classify that update `internal`, and never lower; a declared ε above 1 or δ of 1/n or more gives no exception.
   - **HC 20.6.4(2)(b)** *[Advanced; upgrades HC 5.4.5(4)]* The system shall send each update through the Valve for the aggregator's clearance, and shall leave a Receipt for it (Part 3, Section 3.7) (test `P9-LIFE-FED-VALVE`).
3. **The global model is an update like any other.** It is a new version from the maker, with a signed AIBOM (Section 7) that names the round and the number of devices, pinned only by Section 3 (HC 20.3.1(1)).
4. **HC 20.6.4(4)** *[Advanced]* An aggregator should use an aggregation that bounds the influence of any one device (such as a coordinate-wise median or a trimmed mean), because a few devices can try to plant behaviour in everyone's model.

   > *Note (informative).* Each device's own regression suite and probes are the last check.

### 6.5 Back to the factory model

1. **HC 20.6.5(1)** *[Advanced; upgrades HC 6.4.1(2)]* **Restore.** The system shall offer `POST /heart/v1/evolution/restore` with `{"purpose", "to", "reason"}`, and shall give a restore with `to: "factory"`, which returns the purpose to the factory model, risk `write` and scope `heart.tend` only (test `P9-LIFE-RESTORE`).
   - **HC 20.6.5(1)(a)** *[Advanced]* A restore to the factory model shall work with every network route cut and while the brain is cut (test `P9-LIFE-RESTORE`).
   - **HC 20.6.5(1)(b)** *[Advanced; upgrades HC 6.4.1(1)]* A restore with `to: "<modelDigest>"` returns the purpose to a kept version a person adopted before; the system shall give it risk `destructive` unless that version is the immediately previous pin (test `P9-LIFE-RESTORE`).

   > *Note (informative).* A restore to the factory model lowers what the model was allowed to become.
2. **HC 20.6.5(4)** *[Advanced]* **Learning pauses.** After a restore to the factory model, the system shall keep learning off for that purpose until a person turns it on again (`destructive`, HC 20.6.2(3)) (test `P9-LIFE-RESTORE`).
3. **HC 20.6.5(3)** *[Advanced]* A system that learns should also offer the restore to the factory model at the device itself, such as a button held at power-on.

---

## 7. The AI bill of materials and signed weights

### 7.1 What the AIBOM holds

1. **HC 20.7.1(1)** *[Advanced]* **Every model has one.** Every model version a system can pin shall have an AIBOM, served as the document itself by `GET /heart/v1/evolution/aibom/{modelDigest}` at `internal` clearance (test `P9-LIFE-AIBOM`).
   - **HC 20.7.1(1)(a)** *[Advanced]* The system shall answer that read `403 insufficient-clearance` below `internal`, and `404 not-found` for a fingerprint it does not know (test `P9-LIFE-AIBOM`).
2. **HC 20.7.1(2)** *[Advanced]* **In a standard format.** An AIBOM shall be one of: an SPDX 3.0 document using the AI profile (an `AIPackage` element for the model) and the Dataset profile (a `DatasetPackage` element for each training data source listed); or a CycloneDX document of version 1.5 or later with a component of type `machine-learning-model` and its `modelCard`, and components of type `data` for the data sources (test `P9-LIFE-AIBOM`).
   - **HC 20.7.1(2)(a)** *[Advanced]* An AIBOM shall carry HEART's items that its format has no field for as that format's extension properties, named `heart:<item>` (test `P9-LIFE-AIBOM`).
3. **HC 20.7.1(3)** *[Advanced]* **What it says.** An AIBOM shall give at least (test `P9-LIFE-AIBOM`):

   | Item | Content |
   |---|---|
   | Model | Supplier, name, version, and the `modelDigest` |
   | Weights | The `weights` value of HC 20.2(1), as the format's hash of the model |
   | Runtime | The `runtime` object of HC 20.2(1) |
   | Base model | The model it was made from, by name, version and, where known, its `modelDigest` or weights hash; for a quantised build, the full-precision version it was quantised from |
   | Training data, in summary | For each source: a name, its kind (collected, licensed, public, synthetic, the owner's own), the period, whether it holds personal data, and its licence or legal basis. Not the data itself |
   | Licences | The model's licence, and any use restriction that passes to the product |
   | Evaluation | The regression suite and score, the drift baseline (Section 5.1), and other test results the maker publishes |
   | Quantisation | The format and bits, or "none" |
   | Learning | Whether it may learn on the device, and the learning envelope it was declared with, or "none" |
   | Declaration | The Declaration that covers it (Section 4.2), or "none" |

4. **HC 20.7.1(4)** *[Advanced]* **A learned state's AIBOM.** The system shall write the AIBOM of a learned state itself, from its base version's AIBOM, with the base version as base model, its training set manifest (HC 20.6.3(4)) as the training data summary, and its own regression and probe results (test `P9-LIFE-AIBOM`).
   - **HC 20.7.1(4)(a)** *[Advanced]* The system shall sign a learned state's AIBOM with its identity key, not the maker's (test `P9-LIFE-AIBOM`).
5. **HC 20.7.1(5)** *[Advanced]* **A model at a provider.** The AIBOM of a model at a provider shall mark `opaque` the items the provider does not publish, and shall still give the provider, model, version, runtime settings, the provider's documentation by reference, and the maker's or owner's evaluation results (test `P9-LIFE-AIBOM`).

### 7.2 Signed, and pointed at

1. **HC 20.7.2(1)** *[Advanced; upgrades HC 3.14(4)]* **Signed.** An AIBOM shall be signed by its supplier (the model's maker, or the system itself for a learned state) as a detached JWS (RFC 7515) over its exact bytes, with a key the system trusts for updates (HC 3.14(4) [Part 3, Section 14 rule 4]) (test `P9-LIFE-AIBOM`).
   - **HC 20.7.2(1)(a)** *[Advanced]* An update that carries a model shall name the SHA-256 of its AIBOM in the signed update manifest, so that verifying the update verifies the AIBOM (test `P9-LIFE-AIBOM`).
2. **HC 20.7.2(2)** *[Advanced]* **The Card points at it.** The Card's `ai.models` shall list, for each purpose, the pin's `modelDigest`, the URL of its AIBOM and the AIBOM's SHA-256, at `public` clearance (test `P9-LIFE-AIBOM`).
   - **HC 20.7.2(2)(a)** *[Advanced]* A maker should also publish a public AIBOM, with confidential items left out, beside its Declaration.

   > *Note (informative).* A buyer can then find which model a product runs; the AIBOM behind it stays `internal` (HC 20.7.1(1)).
3. **HC 20.7.2(3)** *[Advanced]* A system's SBOM (`GET /heart/v1/software/sbom`) should list each model as a component that points to its AIBOM.

### 7.3 Checked before the weights load

The AIBOM says where the model came from, the pin that a person chose it, the lease that it may run now, and locked weights that it can run only here. Each answers a different attack.

1. **HC 20.7.3(1)** *[Advanced]* **Before every load.** Before it loads a local model, at every start and every change, the system shall check, in this order (test `P9-LIFE-VERIFY-LOAD`):
   1. **HC 20.7.3(1)(b)** *[Advanced]* Before it loads a local model, the system shall check first the AIBOM's signature, by a key it trusts (test `P9-LIFE-VERIFY-LOAD`).
   2. **HC 20.7.3(1)(c)** *[Advanced]* Before it loads a local model, the system shall check second the SHA-256 it measures over the weights files, against the AIBOM's `weights` (test `P9-LIFE-VERIFY-LOAD`).
   3. **HC 20.7.3(1)(d)** *[Advanced]* Before it loads a local model, the system shall check third the runtime settings it will use, against the AIBOM's `runtime` (test `P9-LIFE-VERIFY-LOAD`).
   4. **HC 20.7.3(1)(e)** *[Advanced]* Before it loads a local model, the system shall check fourth the resulting `modelDigest`, against the pin (test `P9-LIFE-VERIFY-LOAD`).

   **HC 20.7.3(1)(a)** *[Advanced]* When any check of HC 20.7.3(1) fails, the system shall not load the model, shall raise `ai.model-unverified` naming the check, and shall run the purpose without it (HC 20.3.1(3)(a)) (test `P9-LIFE-VERIFY-LOAD`).
2. **The lease and the Warden.** On a system with the `brain` module, the lease names the local model with its file hash (API Standard, HC 14.7.4(25)), and the Warden releases the runtime key only after the loader's measurement matches (HEART Warden 1.0, Section 5 rule 9). These come after rule 1 and do not replace it: a lease says a model may run, not who built it.
3. **HC 20.7.3(3)** *[Advanced]* **Locked weights.** Where the weights are locked (HEART Warden 1.0, Section 8), a learned state that is private should be stored encrypted under a weight key of its own, so that erasing it is destroying one key (Section 8.2).

   > *Note (informative).* With locked weights, a new version's weights arrive encrypted for that Warden, and its weight key is installed into the secure element only as part of the approved pin change (HEART Warden 1.0, Section 8).

---

## 8. End of life, resale and ownership transfer

1.0 says what each change of owner does to authority, codes, presence methods, grants and personal data (Part 3, Section 14 rule 8.8; test `P6-OWNERSHIP`). It does not name what the AI holds: what it learned and remembers, its sealed store, its provider keys, and the Command Center that leases it a brain. This section adds those rows; every row of 1.0's table stays as it is.

### 8.1 What each change does to the AI

| | Claim | Transfer | Release | `factory-reset` | `decommission` |
|---|---|---|---|---|---|
| Learned states (and their training data and manifests) | Kept | Erased, unless the old owner keeps them (HC 20.8.2(6)) | Erased | Erased | Erased |
| Pins | Kept | Kept, except a learned pin, which returns to the factory model | As transfer | Factory model | Ended |
| Memory items (Part 3, Section 14 rule 19) | Kept | Erased, unless the old owner keeps them | Erased | Erased | Erased |
| The brain's own store (API Standard 7.4 rule 24) | Kept | Erased: the scratch epoch is raised | Erased | Erased | Erased |
| AI agent instances, their plans and their memory ([HEART Agents 1.1](HEART-Agents-1.1.md), Sections 2 and 8) | Kept | Ended; memory erased with the brain's store | As transfer | As transfer | As transfer |
| Provider keys held for `byok`, AI usage history, the feedback store | Kept | Erased | Erased | Erased | Erased |
| Federated learning | Kept | Left | Left | Left | Left |
| Drift records and AIBOMs | Kept | Kept (they are about the model, not the owner) | Kept | Kept | Listed in the decommissioning record, then erased |
| The brain's Command Center | Kept | The system's own cut `owner-changed` until the new owner confirms or moves it | As transfer | As transfer | Registration ended |
| Weight keys in a Warden | Kept | Learned states' keys destroyed | As transfer | Learned states' keys destroyed | All destroyed |

### 8.2 Transfer and release

1. **HC 20.8.2(1)** *[Advanced]* **Erased in the same Action.** A transfer, a release or a factory reset shall carry out every "Erased" of the table above in the same Action, before the Action reaches `succeeded` (test `P9-LIFE-TRANSFER`).
   - **HC 20.8.2(1)(a)** *[Advanced]* The system shall list what it erased in the Action's `result`, as `erased`: one entry per row, with how it was erased (key destroyed, or overwritten; Section 1.2) (test `P9-LIFE-TRANSFER`).
2. **HC 20.8.2(6)** *[Advanced]* **The old owner may keep.** `POST /heart/v1/provisioning/transfer` shall accept `keep`: a list of `learned` and `memory`; the system shall pass what is listed to the new owner, and the Action's digest shall cover the list, so the old owner proves presence for exactly that (test `P9-LIFE-TRANSFER`).
   - **HC 20.8.2(6)(a)** *[Advanced]* Without `keep`, the system shall pass no learned state and no Memory item to the new owner; a release keeps nothing (test `P9-LIFE-TRANSFER`).
3. **HC 20.8.2(3)** *[Advanced]* **The new owner is told.** After a transfer that kept anything, `GET /heart/v1/evolution` shall show `inherited: true` on each kept learned pin and its candidates (test `P9-LIFE-TRANSFER`).
   - **HC 20.8.2(3)(a)** *[Advanced]* After such a transfer, the first Card the new owner reads shall list `inherited` (test `P9-LIFE-TRANSFER`).
   - **HC 20.8.2(3)(b)** *[Advanced]* The system should also show as inherited each Playbook and allowlist entry that 1.0's table keeps, so that the new owner sees the standing orders it inherited.
4. **HC 20.8.2(4)** *[Advanced; upgrades HC 14.7.4(31)]* **The old owner's brain authority goes.** On a system with the `brain` module, a transfer or a release shall record the system's own cut with `why: owner-changed`, which ends the brain when it is recorded (test `P9-LIFE-TRANSFER-BRAIN`).
   - **HC 20.8.2(4)(a)** *[Advanced]* The system shall keep that cut until it is lifted as the system's own cuts are ([HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5, "Self and tamper"): once the new owner has registered the system at the Command Center (HC 20.8.2(5)), by that Command Center's lift key and the new owner, present with proof of presence; or, if the new owner moves the system to another Command Center, by that Command Center's Lift (HC 14.7.4(45) [API Standard 7.4 rule 18]) (test `P9-LIFE-TRANSFER-BRAIN`).
   - **HC 20.8.2(4)(b)** *[Advanced]* No lease, and no Lift the old owner approved, shall end the `owner-changed` cut (test `P9-LIFE-TRANSFER-BRAIN`).

   > *Note (informative).* Cuts that the old owner's authorities made stay until their own Lift, as 1.0 says.
5. **HC 20.8.2(5)** *[Advanced]* **Cloud accounts.** A Command Center shall stop issuing leases for a system after a signed change-of-owner notice from it, until the new owner registers it again (test `P9-LIFE-TRANSFER-BRAIN`).
   - **HC 20.8.2(5)(a)** *[Advanced]* The system should send a notice of the change of owner, signed with its identity key, to each service it lists in `GET /dependencies` (HC 3.14(45) and (46) [Part 3, Section 14 rule 14]), so that a maker's cloud or a provider unbinds it from the old owner's account.
6. **How erasing is done.** "Erased" means erased as Section 1.2 says: by destroying a key where the data was stored only encrypted under it, as with the scratch epoch (HEART Warden 1.0, Section 8 rule 4) and per-state weight keys (HC 20.7.3(3)); otherwise by overwriting.

### 8.3 Decommissioning

1. **HC 20.8.3(1)** *[Advanced; upgrades HC 3.14(7)]* **A decommissioning record.** `POST /heart/v1/lifecycle/decommission` shall produce a decommissioning record and return it as the Action's `result` before the identity key is destroyed (test `P9-LIFE-DECOM-RECORD`).
   - **HC 20.8.3(1)(a)** *[Advanced]* The record shall hold: the system ID and the fingerprint of the identity key; the time; the Action ID and who approved it; the `modelDigest` and AIBOM SHA-256 of every pin and kept version; each row of Section 8.1 and of HC 3.14(38) [Part 3, Section 14 rule 8.8] with what was erased and how; the last Rhythm sequence number and the hash of the audit log's last entry (HC 3.14(7) [Part 3, Section 14 rule 7]); and, on a system with a Warden, the Warden's signed status after its keys were destroyed (test `P9-LIFE-DECOM-RECORD`).
   - **HC 20.8.3(1)(b)** *[Advanced]* The system shall sign the record with its identity key as a detached JWS, as the last use of that key (test `P9-LIFE-DECOM-RECORD`).
2. **HC 20.8.3(2)** *[Advanced]* The owner should keep the record.
   - **HC 20.8.3(2)(a)** *[Advanced]* A Command Center or HEART Hub that receives the record should keep it as evidence.
3. **HC 20.8.3(3)** *[Advanced]* **No lease after the end.** A Command Center that receives a system's decommissioning record shall refuse every later registration, renewal or lease for that system ID and identity key with `409 conflict` (test `P9-LIFE-DECOM-CC`).
4. **HC 20.8.3(4)** *[Advanced]* A unit too broken to run the operation should have its storage and secure element removed or destroyed, recorded by hand.

---

## 9. Threats *(informative)*

| Threat | Answer | Section |
|---|---|---|
| A model replaced behind the same version string, by the maker, a provider or an attacker | The fingerprint over weights and settings; checks before load; reported version compared with the pin | 2, 7.3 |
| A model changed by an update, a setting or a file swap | Every route is a pin change; no automatic install of a model | 3.1 |
| A new version with a trigger that shows only in the field ("sleeper") | Shadow running, soak, drift metrics and hidden probes; staged rollout pauses on drift | 3.3, 3.4, 5 |
| A bad model sent to a whole fleet at once | Stages, soak, drift counted as failure, rollback that works offline | 3.4, 3.5 |
| A product sold as declared while running a model nobody tested | The Declaration names fingerprints; `declared: false` is visible; undeclared versions are not offered | 4.2 |
| A model that slowly gets worse, or behaves well only when watched | Metrics the HEART counts itself; the limit does not clear by itself; a person clears it with presence | 5.2 |
| Data poisoning on the device: teaching the model through messages, files or the world | Trusted sources only; untrusted data needs a person's review; a manifest the approver sees | 6.3 |
| Learning that wanders outside what was tested | The learning envelope; adoption by a person | 6.1, 6.2 |
| A poisoned federated update planted in everyone's model | Aggregation that bounds each device's influence; each device's own regression and probes; the global model pinned only by a person | 6.4 |
| Private data recovered from federated updates | Updates classified at the level of their data, through the Valve, with a Receipt; declared secure aggregation or differential privacy | 6.4 |
| A model of unknown origin or licence | A signed AIBOM, checked before load; the Card points at it | 7 |
| Stolen weights run on another machine | Locked weights (HEART Warden 1.0, Section 8); per-state keys | 7.3 |
| A second-hand device that still knows the old owner's life | Learned states, Memory and the brain's store erased on transfer, release and reset | 8.1, 8.2 |
| The old owner's Command Center still leasing or lifting the brain | The system's own `owner-changed` cut until the new owner confirms or moves it | 8.2 |
| A scrapped device that still answers, or is re-registered by someone else | The decommissioning record; Command Centers refuse it afterwards | 8.3 |

---

## 10. Where the design comes from *(informative)*

- **Content-addressed versions and signed updates.** Naming an artefact by the hash of its contents is the approach of supply-chain frameworks such as SLSA and in-toto. The update path keeps the SUIT architecture (RFC 9019) that Part 3 cites; The Update Framework (TUF) and Uptane sign metadata over hashes in the same way. Signing model files is the subject of the OpenSSF model signing project.
- **Bills of materials.** SPDX 3.0 (Linux Foundation, 2024) added an AI profile (`AIPackage`) and a Dataset profile (`DatasetPackage`). CycloneDX added the machine-learning BOM in version 1.5 (2023), with the `machine-learning-model` and `data` component types and the `modelCard`; CycloneDX 1.6 is published as ECMA-424 (1st edition, 2024). The model card follows Mitchell et al., 2019, "Model Cards for Model Reporting", and the data summary Gebru et al., 2021, "Datasheets for Datasets" (Communications of the ACM).
- **Changes after the product ships.** The EU AI Act (Regulation (EU) 2024/1689) treats a substantial modification as a reason for a new conformity assessment (Article 3 point 23, and Article 43), and in Article 43(4) says that changes to a system that continues to learn are not a substantial modification when the provider determined them in advance and documented them; the learning envelope of Section 6.2 is the device-level form of that. Article 15(4) asks that systems that continue to learn reduce biased feedback loops (Section 6.3 rule 3), and Article 72 asks for post-market monitoring (Section 5). The US FDA's predetermined change control plan guidance for AI-enabled device software (final guidance, December 2024) takes the same approach for medical devices; [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md) covers it.
- **Life-cycle management of AI.** ISO/IEC 42001:2023 (AI management systems) and ISO/IEC 5338:2023 (AI system life cycle processes) cover change, monitoring and retirement of AI systems; NIST AI 100-1 (AI RMF 1.0, 2023) covers monitoring and decommissioning in its MANAGE function.
- **Drift.** Gama et al., 2014, "A Survey on Concept Drift Adaptation" (ACM Computing Surveys), and Rabanser et al., 2019, "Failing Loudly: An Empirical Study of Methods for Detecting Dataset Shift" (NeurIPS). Behaviour that appears only on a trigger: Hubinger et al., 2024, "Sleeper Agents".
- **Learning and federated learning.** McMahan et al., 2017, "Communication-Efficient Learning of Deep Networks from Decentralized Data" (AISTATS). Secure aggregation: Bonawitz et al., 2017 (ACM CCS). Backdoors through federated updates: Bagdasaryan et al., 2020, "How To Backdoor Federated Learning" (AISTATS). Data recovered from gradients: Zhu et al., 2019, "Deep Leakage from Gradients" (NeurIPS). Differential privacy in training: Abadi et al., 2016, "Deep Learning with Differential Privacy" (ACM CCS). Models trained on their own output: Shumailov et al., 2024, "AI models collapse when trained on recursively generated data" (Nature).
- **Erasure and end of life.** Media sanitisation, including cryptographic erase: NIST SP 800-88 Rev. 1 (2014), "Guidelines for Media Sanitization", and IEEE 2883-2022, "Standard for Sanitizing Storage". Making it easy for users to delete their data: ETSI EN 303 645, provision 5.11. The EU Cyber Resilience Act (Regulation (EU) 2024/2847), Annex I, Part I, asks that users can remove their data and settings securely. The right to erasure: GDPR (Regulation (EU) 2016/679), Article 17.

---

## 11. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Pre-approved learning** | Section 6.1 asks a person to adopt every learned state. A device that learns daily will ask daily. A later version may let an owner approve a learning envelope once, so that candidates inside it are adopted with no person each time, as Article 43(4) of the AI Act and the FDA's change control plans allow for the maker. That changes Part 6, Section 4.1, so it is not a rule here. |
| **The owner's instructions in the fingerprint** | The owner's `instructions` change a model's answers but are not in `modelDigest`, so changing them is not a pin change. Whether a large change should count is open. |
| **Drift thresholds** | This document says how a threshold is declared and enforced, not what it should be. Part 9 sets no minimum, and the probes are the maker's own. A held-out probe set, as Part 6, Section 10.1 asks for model tests, would close this. |
| **Cloud models that change behind a version** | Without a weights hash, drift is the only check (Section 2 rule 3). A signed statement from the provider that a version's weights did not change would help. |
| **Machine-readable recall** | A recall reaches `brain` systems by a cut, and others through each maker's update channel. A common signed recall notice is not yet defined. |
| **AIBOM profiles** | Section 7.1 maps HEART's items onto SPDX 3.0 and CycloneDX. A published mapping of field names for each, tested by a validator, is still to be written. |
