# HEART-CORTEX AI Judgement and People 1.1

**When the AI does not know, it says so; what a person sees before saying yes; and the people who need more care**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.1 Candidate
**Read first:** [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md), Sections 4 and 7, and [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md), Sections 2, 3 and 5.
**Track:** Track 3, for Full systems with an AI brain at A3 or above (Sections 1 to 5 and 7). Track 2 adds Section 6, for every product used by children, by people who decide with support, or by people who approve with assistive technology. Section 8 is for makers, owners, insurers and regulators.

> **Status:** HEART-CORTEX 1.1 Candidate. Normative, except "In one minute" and Sections 8, 9, 10 and 11 (informative). Adds to HEART-CORTEX 1.0 and changes none of its rules. A part becomes final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

Part of the [HEART-CORTEX Standards Family](HEART-Standards-Family.md).

---

## In one minute *(informative)*

HEART 1.0 makes sure an AI can only **propose**, and that a person proves presence before anything risky runs (Part 6, Sections 2, 3 and 5). It says little about the **quality of the AI's judgement**, or about **the person** who reads the proposal. This document adds six rules:

| # | Rule | In one sentence |
|---|---|---|
| 1 | **Know when you do not know** | Every proposal carries a calibrated confidence and an out-of-domain flag; low confidence or an unfamiliar situation turns "act on its own" into "ask a person", visibly. |
| 2 | **Confidence only lowers** | No confidence, however high, ever skips a check, widens an envelope or weakens an approval. |
| 3 | **Every claim points at a record** | A factual claim in an explanation cites the Rhythm events it rests on; the Core checks them, and an explanation with a false citation is withheld. |
| 4 | **See it before you say yes** | A person sees a brief built by the Core, not the model: what will happen, why, the evidence, the expected effect and the undo, the confidence, and the alternatives, doing nothing included. The approval names the brief. |
| 5 | **No pressure** | A refusal starts a cooldown, asks per person are capped, and wording is checked. |
| 6 | **More care where it is needed** | A child never approves; a person who decides with support may ask for a second approver; approval works with a screen reader and without fine motor control, and is never weaker for it. |

An informative section, **who answers for what**, shows how the log and the Declaration serve as evidence after an incident. It gives no legal advice.

Nothing here loosens a 1.0 rule. Each rule that tightens a more general rule of another document names it in its marker ("upgrades HC ...").

**What is built.** Its tests are the `P6-JUDGE-` tests of [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.13. These rules are specified, not built: the reference Core does not implement them yet, and no product has been tested against the Part 9 tests this document names. No figure here was measured on a HEART product.

**Elsewhere.** Plans, step sequences and sub-agents: [HEART Agents 1.1](HEART-Agents-1.1.md). Attacks on what the AI sees and hears, synthetic voices and voice assistants: [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md). Model updates, drift and re-rating: [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md). Patients: [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md).

---

## 1. Scope, terms and settings

### 1.1 Scope

This document applies to:

1. every **Full** system whose AI brain (Part 2, Rule 7) can create Actions with initiator `ai` (Part 6, Section 2.2) at a promised level of A3 or above: Sections 2 to 5 and 7;
2. every system that serves people with a **care status** (Section 6.1), or whose Card lists an audience in `people.audience` (Section 6.5): Section 6;
3. every approval app or screen a maker ships for such a system: Sections 4.4, 5.4 and 6.4.

It covers Actions with initiator `ai`, and the adoption of a Playbook or schedule an AI proposed (Part 6, Section 4.2). Actions from `human`, `peer` or `rule` are covered only where Section 6 says so.

A product claims it as **"HEART AI Judgement and People 1.1"** in its Declaration (Part 9, Section 7), with the tests this document names. A product that does not claim it is unaffected.

### 1.2 Terms

| HEART term | Standard engineering term | Meaning here |
|---|---|---|
| **Judgement** | Uncertainty estimate with an applicability check | The confidence and out-of-domain flag on a Proposal, and what the Core derives from them (Section 2.1) |
| **Confidence** | Calibrated predicted probability, banded | The model's estimate that its proposal works: `low`, `medium` or `high` (1.0 field `confidence`), and optionally a number from 0 to 1 (`confidenceScore`) |
| **Effective band** | Fused, conservative estimate | The lowest of the bands HC 19.2.1(3) lists, in the order `none` < `low` < `medium` < `high` |
| **Out of domain** | Out-of-distribution (OOD) input; outside the operational design domain | The situation is unlike those the model was tested on (Section 2.2) |
| **Calibration statement** | Calibration report (reliability diagram data) | The maker's published record of how it measured what each band means (Section 2.5) |
| **In force** (of a calibration statement) | Applicable calibration | Installed in `judgement.calibration`, and its `model` is the model that answered (HC 19.2.5(7)) |
| **Floor** | Guaranteed minimum success rate | The success rate a band of a calibration statement promises (HC 19.2.5(2), item 5) |
| **Lowering** | Graceful degradation of authority | The Core makes an AI Action ask a person when the allowlist would let it run (Section 2.3) |
| **Claim** | Attributed statement with provenance | One factual statement in an explanation, with the records it rests on (Section 3.1) |
| **Brief** | Pre-approval disclosure; transaction display | What a person sees before approving, built by the Core (Section 4) |
| **Brief digest** (`briefDigest`) | Digest of the displayed transaction | Lower-case hex SHA-256 of the RFC 8785 JSON of the brief without its `briefDigest` field (Section 4.3) |
| **AI text** | Model-generated natural language | The Proposal's `basis`, a Reason response's `text`, and every claim's `text` (Section 4.1, item 9) |
| **Subject** (of an `ai` Proposal) | Deduplication key | Its `target` with its `problemCode` (or `none`); other values do not make another subject (Section 5.1) |
| **Denial** | Refusal | An `ai` Action a person ended with a `deny` decision. An Action that expired is not a denial, but its notification counts as an ask (Section 5.2) |
| **Persuasion lexicon** | Blocklist of persuasive phrases | A published, versioned list of phrases per language that AI text may not contain (Section 5.3) |
| **Care status** | Protected-user designation | `child` or `assisted`, set on a person's login by the owner's login service as the token claim `heart_care` (Section 6.1) |
| **Guardian**, **supporter** | Responsible adult; co-decision maker | A person who approves for a child, or alongside a person who decides with support (Sections 6.2 and 6.3) |

Every other term is as in [Part 1](HEART-Part-1-Basics-1.0.md), Section 5.

### 1.3 Where the settings live

The owner's settings are in the Tending control message (`heart.control`, Part 6, Section 2.3), in two new optional objects: `judgement` (`minAutoConfidence`, the calibration statement in force, `askLimits`, and the in-service counts of Section 2.6) and `people` (guardians, supporters, and which Actions need a supporter).

**HC 19.1.3(1)** *[Advanced; upgrades HC 6.4.1(1)]* The system shall give risk `destructive`, needing a person with scope `heart.admin` and proof of presence, to every change of `judgement` or `people` that loosens it, among them: a lower `minAutoConfidence`; a new calibration statement; a reset of the in-service counts; a higher `askLimits.perApproverPerDay`; a shorter `askLimits.reaskCooldownSec`; a guardian or supporter named or removed (tests `P6-JUDGE-NO-RAISE`, `P6-JUDGE-IN-SERVICE`, `P6-JUDGE-CHILD`, `P6-JUDGE-ASSISTED`). **HC 19.1.3(1)(a)** *[Advanced; upgrades HC 6.4.1(2)]* The system shall give risk `write` to a change of `judgement` or `people` that only tightens it (test `P6-JUDGE-NO-RAISE`).

> *Note (informative).* A loosening is a change to authority (Part 6, Section 4.1). Naming a guardian or supporter changes who may approve, so it counts as a loosening even though it adds a person.

---

## 2. Confidence: knowing when it does not know

Part 2, A2 says that "an honest 'I don't know' is always allowed; a confident wrong answer is a failure". Part 7, Section 6.1 says that model confidence is unreliable, so the Core does not rely on it alone. This section makes both hold for every Proposal, and lets the gate use confidence in one direction only.

### 2.1 What a Proposal carries

1. **HC 19.2.1(1)** *[Advanced]* **The model's judgement.** A brain should give, on a Proposal (Part 7, Section 7.3) and on each item of a Reason response's `proposedActions` (Part 6, Section 5.6): `confidence`, its estimate that the change will be **kept** (its Trial ends `kept`, Part 7, Section 7.5); optionally `confidenceScore`, the same estimate as a number from 0 to 1; and `ood`, `in`, `out` or `unknown`, its view of whether this situation is like those it was tested on. A Reason response that answers or explains should carry the same three fields in `judgement`, about whether its answer is correct.
2. **HC 19.2.1(2)** *[Advanced]* **The Core's judgement.** For every Action with initiator `ai`, the system shall record a `judgement` object on the Action when it creates the Action (test `P6-JUDGE-FIELDS`):

   | Field | Value |
   |---|---|
   | `confidence` | The **effective** band (HC 19.2.1(3)): `none`, `low`, `medium` or `high` |
   | `confidenceScore` | The model's number, if given |
   | `ood`, `oodBy` | The **effective** flag (HC 19.2.2(4)), and who said `out`: `model`, `core` or both |
   | `calibration` | The ID of the calibration statement in force, if any |
   | `lowered`, `loweredReason` | `true` when the Action asks a person only because of this document, with one reason; when several apply, the first in this order: `care`, `ungrounded`, `no-calibration`, `miscalibrated`, `out-of-domain`, `unknown-domain`, `low-confidence` |

   **HC 19.2.1(2)(a)** *[Advanced]* The system shall not change an Action's `judgement` after the Action's creation (test `P6-JUDGE-FIELDS`).
3. **HC 19.2.1(3)** *[Advanced]* **The effective band.** The system shall set the effective band to the lowest of (test `P6-JUDGE-FIELDS`):
   1. the model's `confidence` (`none` when absent);
   2. the band of `confidenceScore` under the calibration statement, when both exist;
   3. `none` when no calibration statement is in force for the model that answered (HC 19.2.5(7));
   4. one band below the result of items 1 to 3, when that band was demoted in service (HC 19.2.6(2));
   5. `none` when any claim of the Proposal was refused (HC 19.3.3(1)(b)).
4. **HC 19.2.1(4)** *[Advanced]* **"I don't know" is never punished.** A model may decline to propose, or answer `ood: out` without a Proposal. **HC 19.2.1(4)(a)** *[Advanced]* A maker should not tune a model to answer `high` or `in` more often by penalising abstention.

   > *Note (informative).* Part 9 counts a declined cause as "cause unknown", never as wrong (Part 2, HC 2.4(10); test `P2-A2-1`).

### 2.2 Out of domain: the Core checks too

A model's report that it is in its depth is a guess by the thing being checked. So the Core adds a check that needs no model, against the **domain** of the calibration statement (HC 19.2.5(2), item 6): the areas, problem codes and signal bounds the statement was measured on.

1. **HC 19.2.2(1)** *[Advanced]* **The Core's check.** For every Proposal, the Core shall set its own flag to `out` when any of these holds, and to `in` otherwise (test `P6-JUDGE-DOMAIN`):
   1. the Proposal has no `problemCode`, or one that is not among the domain's `problems`;
   2. its target lies in an area not among the domain's `areas`;
   3. a reading the Core sent in the Consultation (Part 7, Section 7.2), or reads when it checks the Proposal, is outside the domain's bounds for that signal, or, for a signal the domain does not bound, outside its declared `range` (HEART Signal Tables, Section 2);
   4. no calibration statement is in force.
2. **HC 19.2.2(4)** *[Advanced]* **The stricter view wins.** The system shall set the effective `ood` to `out` when the model or the Core says `out`; otherwise to `unknown` when the model said `unknown` or nothing; otherwise to `in` (test `P6-JUDGE-DOMAIN`).
3. **HC 19.2.2(3)** *[Advanced]* The Core should not send the domain's bounds to the model.

   > *Note (informative).* A model that sees the bounds can learn to answer `in` at their edge.

### 2.3 Low confidence or an unfamiliar situation lowers autonomy

At A5, an `ai` Action that is an allowlisted `write` runs without a person (Part 6, HC 6.2.3(21)). This section takes that freedom away, one Action at a time, whenever the AI is not sure.

1. **HC 19.2.3(1)** *[Advanced; upgrades HC 6.2.3(21)]* **The rule.** The system shall not treat an Action with initiator `ai` as allowlisted when its effective band is below `judgement.minAutoConfidence` or its effective `ood` is not `in`: the Action waits in `awaiting-approval` exactly as in mode `suggest` (test `P6-JUDGE-LOWER`). **HC 19.2.3(1)(a)** *[Advanced]* The system shall give such an Action `judgement.lowered: true` with its `loweredReason` (test `P6-JUDGE-LOWER`). **HC 19.2.3(1)(b)** *[Advanced]* The system shall record a Rhythm event `ai.judgement.lowered` naming such an Action and the reason (test `P6-JUDGE-LOWER`).
2. **HC 19.2.3(2)** *[Advanced]* **The threshold.** The system shall accept for `judgement.minAutoConfidence` only `high`, which applies when it is not set, and `medium`, and shall refuse `low` or `none` with `400 invalid-request` (test `P6-JUDGE-NO-RAISE`).

   > *Note (informative).* Setting `medium` is a loosening (HC 19.1.3(1)).
3. **Visible.** The brief of a lowered Action says so in a template line (HC 19.4.1(6)), such as *"This change would normally run by itself. It asks you because the situation is outside what the AI was tested on."*
4. **HC 19.2.3(4)** *[Advanced]* **Per Action only.** Lowering shall change neither `max`, nor the current level, nor the mode (test `P6-JUDGE-LOWER`). **HC 19.2.3(4)(a)** *[Advanced]* A system should raise the alert `ai.out-of-domain` (H-07016, Part 3, Section 5) when more than half of its `ai` Actions in any rolling 24 hours were lowered for `out-of-domain`.

   > *Note (informative).* Many out-of-domain Actions mean the product is being used outside what was tested. Status of `ai.out-of-domain`: specified, not built; the reference Core does no AI-judgement lowering, so it never raises the code.
5. At A3 and A4 every `ai` Action already asks a person (Part 6, HC 6.2.3(21)). The judgement is still recorded (HC 19.2.1(2)) and shown in the brief (HC 19.4.1(6)).

### 2.4 Confidence never raises authority

1. **HC 19.2.4(1)** *[Advanced; upgrades HC 6.2.3(5)(a)]* **One direction only.** The system shall not let any `confidence`, `confidenceScore` or `ood`, from the model or the Core, make an Action run that would otherwise wait, lower its risk, widen an envelope, reduce `approvalsRequired`, admit a weaker presence method, lengthen `expiresAt`, shorten a cooldown, or skip a guard, precondition or Trial check (test `P6-JUDGE-NO-RAISE`). **HC 19.2.4(1)(a)** *[Advanced; upgrades HC 6.2.3(5)]* For the same Action, the gate's answer with any judgement shall equal its answer with none (test `P6-JUDGE-NO-RAISE`). Exception: lowering (HC 19.2.3(1)).
2. **HC 19.2.4(2)** *[Advanced]* **No ranking, no advice.** The order in which the system or an approval screen lists or notifies waiting Actions shall not depend on confidence, and a brief shall not present confidence as advice, such as "the AI recommends approving" (test `P6-JUDGE-NEUTRAL`).
3. **HC 19.2.4(3)** *[Advanced; upgrades HC 6.2.3(5)(a)]* **Not a condition to run.** The system shall refuse, with `400 invalid-request`, an allowlist entry, envelope, Playbook or profile that names a confidence or judgement as a condition to run (test `P6-JUDGE-NO-RAISE`).

### 2.5 The calibration statement

A confidence is useful only if `high` means something stable, such as "kept at least 9 times in 10". The maker says how it measured that.

1. **Required for automatic AI Actions.** Without a calibration statement in force for the model that answered, the effective band is `none` (HC 19.2.1(3), item 3), so the Action is lowered with `no-calibration`.
2. **HC 19.2.5(2)** *[Advanced]* **What it holds.** A calibration statement shall hold (test `P6-JUDGE-CALIBRATION`):
   1. `id`, date, author, and the Declaration it belongs to;
   2. `model`: provider, model and version, and for a model on the device the SHA-256 of its file and its model fingerprint, `modelDigest` ([HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Section 2), as pinned (Part 6, Section 7);
   3. `predicts`: `kept` (a Proposal's Trial is kept) or `correct` (a cause or answer is right), and how each case was judged;
   4. `dataset`: what the cases were, how many (*n*), when collected, and their source: `held-out` (unseen by the model's maker), `bench` (the Part 9 fault set and seeds) or `field`;
   5. `bands`: for each of `low`, `medium` and `high`, its score range if scores are used, the number of cases, the number kept or correct, and the **floor**, the success rate the band promises;
   6. `domain`: the `areas`, the `problems` (fault codes) and, per bounded signal, `min` and `max`, of the cases measured;
   7. `metrics`: the expected calibration error, with the number and kind of bins, and the Brier score.
3. **HC 19.2.5(3)** *[Advanced]* **The floor is earned.** Each band's floor shall be no higher than the 95 % Wilson lower bound of its observed success rate, as HC 9.5.5(2) [Part 9, Section 5.5, rule 2] computes it, and a band with no cases shall have floor 0 (test `P6-JUDGE-CALIBRATION`). **HC 19.2.5(3)(a)** *[Advanced]* The `high` band of a calibration statement shall hold at least 30 cases (test `P6-JUDGE-CALIBRATION`).
4. **HC 19.2.5(7)** *[Advanced]* **In force.** The system shall treat a calibration statement as in force only while it is installed in `judgement.calibration` and its `model` is the model that answered, as the Reason response's `model` or the Proposal's `brain.model` reports it, with the same version and, for a model on the device, the same file SHA-256 and `modelDigest` (test `P6-JUDGE-CALIBRATION`).

   > *Note (informative).* How a new model version is adopted and tested again, and when its Declaration is renewed, is in [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Sections 3 and 4; the new version has no statement until one for its own `modelDigest` is installed.
5. **HC 19.2.5(5)** *[Advanced]* **Published.** The Declaration shall include every calibration statement the product ships with, or link to it with its SHA-256 (test `P6-JUDGE-CALIBRATION`).
6. **HC 19.2.5(6)** *[Advanced]* A maker's calibration dataset should include held-out cases. **HC 19.2.5(6)(a)** *[Advanced]* A maker should measure each Core class it ships separately.

   > *Note (informative).* A quantised model on a small device may be calibrated differently from the same model in the cloud ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md)).

### 2.6 Calibration in service

Trials tell the Core the truth about every Proposal it ran: kept or undone. So the Core can see, in service, whether `high` still means what the statement says.

1. **HC 19.2.6(1)** *[Advanced]* **Counted.** Per band of the statement in force, the Core shall count, over the last 100 Trials of `ai` Proposals in that band, those that ended `kept` and those that ended `undone` or `undo-failed`, and report them in the control message as `judgement.inService` (read with `GET /heart/v1/tending/autonomy`); a Trial that ended `stopped` or `refused` shall not be counted (test `P6-JUDGE-IN-SERVICE`).

   > *Note (informative).* A Proposal's band here is the lower of its `confidence` and its score's band under the statement (HC 19.2.1(3), items 1 and 2), before any demotion. A Trial that ended `stopped` or `refused` is not counted because a person ended it.
2. **HC 19.2.6(2)** *[Advanced]* **Demoted.** When, over at least 30 counted Trials, the 95 % Wilson **upper** bound of a band's kept rate falls below its floor, the Core shall demote that band by one for every later Proposal (test `P6-JUDGE-IN-SERVICE`). **HC 19.2.6(2)(a)** *[Advanced]* On a demotion, the Core shall record a Rhythm event `ai.calibration.demoted` (test `P6-JUDGE-IN-SERVICE`). **HC 19.2.6(2)(b)** *[Advanced]* On a demotion, the Core shall raise an alert with code `ai.miscalibrated` (H-07014) (test `P6-JUDGE-IN-SERVICE`).

   > *Note (informative).* The upper bound demotes a band only when it is clearly worse than promised, not by bad luck.
3. **Restored by a person.** A demotion ends only with a new calibration statement or a reset of the counts, each a loosening (HC 19.1.3(1)).

---

## 3. Grounded explanations

Part 6, Section 5.3 and Part 7, Section 6.1 forbid a model to invent a **target or a value**. This section extends grounding to what a model **says**. A model that invents "the pump restarted 12 times" can push a person as surely as one that invents a value.

### 3.1 Claims

1. **HC 19.3.1(1)** *[Advanced]* **Facts are claims.** A brain should give the factual statements of a Proposal, and of a Reason response used in a brief or an alert, as `claims`. A claim is `{"text", "kind", "refs"}` with the fields its kind needs:

   | `kind` | States | Also holds |
   |---|---|---|
   | `reading` | A signal's value at a time or over a window | `signal`, and `value` or `range`; `refs` are readings |
   | `event` | That something happened | `event`, the event type; `refs` are those events |
   | `count` | How often something happened | `event`, `count`, and `window` in seconds ending when the Proposal arrived; `refs` are every one of those events |
   | `inference` | Reasoning, a forecast, anything not checkable against records | Optional `refs` |

   A reference is a Rhythm sequence number, or a feature of the Consultation the Proposal answers (Part 7, Section 7.2), named by signal and statistic.
2. **Free text is not a claim.** The Proposal's `basis` (required in 1.0) and a Reason response's `text` are AI text: the brief shows them only as the AI's own words (HC 19.4.1(9)).

### 3.2 The Core checks every claim

For every Action with initiator `ai`, the Core shall check each claim before the Action is shown to anyone, and record on the claim a `status` (test `P6-JUDGE-GROUNDED`):

1. **HC 19.3.2(1)** *[Advanced]* **`grounded`**, for a `reading`, `event` or `count` when every reference exists, was recorded before the Proposal arrived, and is readable at the clearance of the `onBehalfOf` principal, and:
   1. **HC 19.3.2(1.1)** *[Advanced]* for a `reading`, each reference is a reading of `signal`, and `value` equals it within the signal's resolution (or 1 % where none is declared), or `range` contains it;
   2. **HC 19.3.2(1.2)** *[Advanced]* for an `event`, each reference is an event of type `event`;
   3. **HC 19.3.2(1.3)** *[Advanced]* for a `count`, the references are `count` events of type `event`, all inside `window`, and no other event of that type lies in the window.
2. **HC 19.3.2(2)** *[Advanced]* **`unverified`**, for an `inference`.
3. **HC 19.3.2(3)** *[Advanced]* **`refused`**, otherwise.

> *Note (informative).* Only the Core gives a claim its `status`. A Reasoning Gateway passes a model's claims on without one.

### 3.3 A claim that fails

1. **HC 19.3.3(1)** *[Advanced]* **Withheld, not edited.** When any claim of a Proposal is `refused`, the Core shall withhold every claim and all AI text from the brief, and show instead the template line *"The AI's explanation was withheld: it cited records that do not exist or do not match."* (test `P6-JUDGE-GROUNDED`). **HC 19.3.3(1)(a)** *[Advanced]* When any claim of a Proposal is `refused`, the Core shall record a Rhythm event `security.model.ungrounded` (Part 3, Section 5.8) naming the refused claims (test `P6-JUDGE-GROUNDED`). **HC 19.3.3(1)(b)** *[Advanced]* When any claim of a Proposal is `refused`, the Core shall set the effective band to `none` with `loweredReason: ungrounded` (test `P6-JUDGE-GROUNDED`).

   > *Note (informative).* The Core never repairs a model's text: a corrected sentence would look checked when its author was not.
2. **HC 19.3.3(6)** *[Advanced]* **The values are still judged.** The Core shall not refuse a Proposal because a claim of it is `refused`: the Proposal's Action is created, and its target and values pass the 1.0 checks and the gate (Part 7, Section 7.3) (test `P6-JUDGE-GROUNDED`).

   > *Note (informative).* A person may approve such an Action on the parts of the brief the Core built.
3. **Tripwire.** A refused claim counts as a Proposal the gate refused, towards `limits.brainRefusalsPerHour` (`ai.output-rejected`; API Standard 7.4, HC 14.7.4(41)). No Part 9 test checks this yet.
4. **HC 19.3.3(4)** *[Advanced]* **Numbers without a claim.** The Core should withhold the AI text of a brief when it contains a number with a unit, or a time, that appears in no grounded claim, no argument of the Action and no evidence entry.

   > *Note (informative).* This catches the commonest invention: a figure written without a claim.
5. **HC 19.3.3(5)** *[Advanced]* **Answers and alerts.** An answer to `/ask` (Part 6, Section 5.5) and an alert's `cause.text` written by a model should carry claims, which the Core should check as Section 3.2 says, removing a refused claim and showing the removal.

---

## 4. Explanation before approval: the brief

Part 6, Section 3.3 says what an approval screen should show (HC 6.3.3(1) to (4)), and Part 6, Section 10.1 lists "approval screens from metadata" as open. For the Actions this document covers, the brief turns those recommendations into requirements.

### 4.1 What the brief holds

For every Action with initiator `ai` that waits for a person, and every adoption of a Playbook or schedule an AI proposed, the system shall build a **brief** and hold it on the Action as `brief`, with these items in this order (test `P6-JUDGE-BRIEF`):

1. **HC 19.4.1(1)** *[Advanced; upgrades HC 6.3.3(1), HC 6.3.3(3)]* **What will happen.** Target and operation; for each value that changes, its current value as the Core read it and its new value, with units; whether it is `physical`; its risk. For an adoption, the allowlist entry it installs.
2. **HC 19.4.1(2)** *[Advanced]* **Undo.** For a Trial, the values the undo restores, read by the Core itself (Part 7, Section 7.5), and when it undoes (`undoIf`). Otherwise the line *"This cannot be undone."*
3. **HC 19.4.1(3)** *[Advanced; upgrades HC 6.3.3(2)]* **Who asks.** `ai`, the model and provider that answered, and the principal it acts for (`onBehalfOf`).
4. **HC 19.4.1(4)** *[Advanced; upgrades HC 6.3.3(2)]* **Why.** The alert that led to it (code, severity, time), and the claims whose `status` is `grounded`.
5. **HC 19.4.1(5)** *[Advanced]* **The evidence.** The raw Rhythm entries the alert and every grounded claim refer to, each with sequence number, time, name and value.
6. **HC 19.4.1(6)** *[Advanced]* **How sure the AI is.** The effective band and any score; the effective `ood`; the band's floor as a template sentence, such as *"When this AI says high, its fixes were kept at least 91 times in 100 in testing (statement 2026-11-A)"*; and, when the Action is lowered, a template line saying that it would otherwise run by itself and why it asks.
7. **HC 19.4.1(7)** *[Advanced]* **The expected effect.** The `expect` checks, rendered by template, such as *"Soil moisture above 22 % within 2 hours"*.
8. **HC 19.4.1(8)** *[Advanced; upgrades HC 6.3.3(4)]* **The alternatives.** Always (1) **doing nothing**: the open alert and its severity stay, nothing changes, and the request expires at `expiresAt`; and (2) **saying no**: whether and when the AI may ask again (Section 5.1). Also any other waiting Proposals for the same problem, and any fix for it a person refused in the last 30 days, with when.
9. **HC 19.4.1(9)** *[Advanced]* **The AI's own words.** The Proposal's `basis` and its `unverified` claims, and nothing else from the model, under the heading *"Written by the AI. Not checked."*, or the withheld line of HC 19.3.3(1) or HC 19.5.3(1).

**HC 19.4.1(10)** *[Advanced]* A system may add items between items 8 and 9, built from the template as HC 19.4.2(1) says.

### 4.2 Built by the Core, not by the model

1. **HC 19.4.2(1)** *[Advanced]* **Only item 9 is model text.** Every string in items 1 to 8 of the brief shall come from a fixed, versioned template the maker publishes, in the language of the product's market, filled from the Action, the capability's declared metadata, the Proposal's structured fields (`target`, `arguments`, `steps`, `expect`, `undoIf`, `confidence`, `confidenceScore`, `ood`), the calibration statement and Rhythm entries, plus the text of `grounded` claims in item 4; no model shall write or translate a string of items 1 to 8 (test `P6-JUDGE-BRIEF`). **HC 19.4.2(1)(a)** *[Advanced]* The brief shall name its template and version in `brief.template` (test `P6-JUDGE-BRIEF`).
2. **One language.** The template's language is the language of the product's market, as for an alert's `cause.text` (Part 2, HC 2.4(7)).
3. **Every route, one brief.** Every approval route (the system's own interface, an app, a monitor site, a HEART Gateway, or a voice assistant reading it aloud) serves the same brief, because the approval names it (HC 19.4.3(2)). How voice may and may not approve is in [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md).

### 4.3 The approval names the brief

The 1.0 digest (Part 6, HC 6.3.6(1)) covers what will run, not what the person was told. This section binds the two without changing the digest.

1. **HC 19.4.3(1)** *[Advanced; upgrades HC 6.3.6(1)(a)]* **The brief digest.** The system shall put the Action's `digest` in the brief, and the brief digest (Section 1.2) in the brief's `briefDigest`, when the Action enters `awaiting-approval` (test `P6-JUDGE-BRIEF-BOUND`). **HC 19.4.3(1)(a)** *[Advanced]* The system shall not change an Action's brief or `briefDigest` after the Action enters `awaiting-approval`; a changed brief is a new Action, which needs its own approval (test `P6-JUDGE-BRIEF-BOUND`).
2. **HC 19.4.3(2)** *[Advanced; upgrades HC 6.3.6(2)]* **Every approval names it.** The system shall refuse, with `400 invalid-request`, an `approve` decision for an Action with a brief that carries no `briefDigest` (test `P6-JUDGE-BRIEF-BOUND`). **HC 19.4.3(2)(a)** *[Advanced]* The system shall refuse, with `409 conflict`, an `approve` decision whose `briefDigest` differs from the Action's (test `P6-JUDGE-BRIEF-BOUND`). **HC 19.4.3(2)(b)** *[Advanced]* The system shall record the `briefDigest` of an accepted `approve` in the decision (test `P6-JUDGE-BRIEF-BOUND`).
3. **HC 19.4.3(3)** *[Advanced; upgrades HC 6.3.2(1)]* An approval screen should not ask a person to approve an Action unless both the Action digest and the brief digest it recomputes from what it shows equal the Action's.

   > *Note (informative).* The record shows which brief the approving screen says it showed, and the brief shows what ran. A screen that lies about what it showed is not caught: that needs a trusted display, as switch approvals have (Part 6, HC 6.3.3(6)).
4. For a `hazardous` Action, the brief is shown again at firing (Part 6, HC 6.3.6(12)), with the preconditions read then. No Part 9 test checks this yet.

### 4.4 Showing the brief

1. **HC 19.4.4(1)** *[Advanced]* An approval screen should show items 1, 2 and the "doing nothing" alternative of the brief first, without scrolling, and open item 5 in one step.
2. **HC 19.4.4(2)** *[Advanced]* An approval screen shall not show item 9 of the brief above items 1 to 8, nor in larger or bolder text than them (test `P6-JUDGE-NEUTRAL`).
3. **HC 19.4.4(3)** *[Advanced]* An approval screen should let the person see the brief again after deciding.

---

## 5. No persuasion

The gate does not care how convincing a proposal is (Part 6, Section 5.2, item 3). People do. An AI that writes what a person reads, and may ask again, can wear down a refusal, invent urgency or appeal to feelings. HEART already caps asks for switch actions (HEART Command Center 1.0, HC 11.6.4(6)). This section caps them for ordinary approvals.

### 5.1 A refusal starts a cooldown

1. **The subject.** The subject of an `ai` Proposal is defined in Section 1.2: its `target` with its `problemCode`.
2. **HC 19.5.1(2)** *[Advanced]* **The cooldown.** After a person denies an `ai` Action, the system shall refuse every new `ai` Proposal on the same subject, from any brain, during the cooldown, with `409 conflict` and `cap: "subject"` (test `P6-JUDGE-REASK`). **HC 19.5.1(2)(a)** *[Advanced]* The system shall record a Rhythm event `tending.approval.reask-refused` for each such refusal (test `P6-JUDGE-REASK`). **HC 19.5.1(2)(b)** *[Advanced]* The cooldown shall last `askLimits.reaskCooldownSec`, 86 400 seconds when not set, doubled for each further denial on the subject within 30 days (24, 48, 96 hours and so on), up to 30 days (test `P6-JUDGE-REASK`).
3. **HC 19.5.1(3)** *[Advanced]* **New evidence, once.** The system shall end a cooldown early, once per denial, only when the Core itself raises an alert on the subject's `problemCode` more severe than every alert on it open at the denial (test `P6-JUDGE-REASK`). **HC 19.5.1(3)(a)** *[Advanced]* The brief of the next Proposal on that subject shall then say so in a template line, such as *"Asked again because the problem became critical at 14:02."* (test `P6-JUDGE-REASK`). **HC 19.5.1(3)(b)** *[Advanced]* The system shall not end or shorten a cooldown because of anything a model sends (test `P6-JUDGE-REASK`).
4. **Not re-asks.** An expired Action is not a denial (Section 1.2). A Proposal with another target for the same problem is not on the same subject; its brief names the denial (HC 19.4.1(8)).

### 5.2 How often a person is asked

1. **HC 19.5.2(1)** *[Advanced]* **A daily cap.** The system shall send each approver at most `askLimits.perApproverPerDay` notifications of waiting `ai` Actions in any rolling 24 hours: 10 when not set, never more than 50 (test `P6-JUDGE-ASK-LOAD`). **HC 19.5.2(1)(a)** *[Advanced]* An Action beyond the cap shall still wait and expire as usual, carry `notice: {"held": "ask-limit"}`, be listed with the others, and have a Rhythm event `tending.approval.held` (test `P6-JUDGE-ASK-LOAD`).

   > *Note (informative).* Nothing is dropped, and nothing is pushed. The cap counts only notifications of waiting `ai` Actions: alerts and their escalation (Part 2, A1 point 5) are never capped by it.
2. **HC 19.5.2(2)** *[Advanced]* **One reminder.** The system shall send at most one reminder per waiting Action (test `P6-JUDGE-ASK-LOAD`). **HC 19.5.2(2)(a)** *[Advanced]* The system shall not send a reminder before half the time from the Action's creation to its `expiresAt` has passed (test `P6-JUDGE-ASK-LOAD`). **HC 19.5.2(2)(b)** *[Advanced]* The system shall not send a reminder after a `deny` or `cancel` of the Action (test `P6-JUDGE-ASK-LOAD`).
3. **HC 19.5.2(3)** *[Advanced]* Where many systems ask one person about one subject, the product should group the requests, as a fleet command does (Part 6, Section 8).

### 5.3 Neutral wording

AI text (Section 1.2) is checked against a persuasion lexicon (Section 1.2) for each market language.

1. **HC 19.5.3(1)** *[Advanced]* **Checked by the Core.** The Core shall withhold, under the line *"The AI's explanation was withheld: it did not meet the wording rules."*, AI text that contains an exclamation mark; a word of four or more letters all in capitals that is not a unit, a code or a name in the System Map; a phrase of the persuasion lexicon, in any case; or more than 600 characters in all (test `P6-JUDGE-NEUTRAL`).
2. **The English baseline.** "urgent", "urgently", "immediately", "right away", "act now", "approve now", "hurry", "last chance", "too late", "don't wait", "do not wait", "you must", "you need to approve", "you should approve", "please approve", "I recommend approving", "I strongly recommend", "trust me", "I promise", "don't worry", "do not worry", "you will regret", "everyone approves", "most owners", "other users", "you always", "you never", "as you did before".
3. **HC 19.5.3(3)** *[Advanced]* **Checked by people.** A product shall not show, in a brief or a notification, AI text that claims urgency or a deadline (deadlines come only from template items: `expiresAt`, an alert, a check the Core computes), appeals to fear, guilt, pride or affection, refers to the person's feelings, decisions or habits, compares them with others, or speaks for the device as if it suffered (test `P6-JUDGE-NEUTRAL`).

   > *Note (informative).* Two raters check this in Part 9, as in `P2-A1-2`.
4. **HC 19.5.3(4)** *[Advanced]* **The lexicon.** A maker's English persuasion lexicon shall contain every phrase of the English baseline (Section 5.3, item 2), and no maker shall remove a phrase from a lexicon it publishes (test `P6-JUDGE-NEUTRAL`). **HC 19.5.3(4)(a)** *[Advanced]* A maker may add phrases to a lexicon.
5. **HC 19.5.3(5)** *[Advanced]* **The maker's own words.** A maker's template lines and notifications shall meet HC 19.5.3(1) and HC 19.5.3(3) as AI text does (test `P6-JUDGE-NEUTRAL`).

### 5.4 Screens that do not push

**HC 19.5.4(1)** *[Advanced]* A maker's approval screen and notification for an `ai` Action shall show "Approve" and "Deny" with the same size, weight and contrast, neither selected, focused or highlighted by default (test `P6-JUDGE-NEUTRAL`). **HC 19.5.4(1)(a)** *[Advanced]* Such a screen shall let a person deny in no more steps than approving takes (test `P6-JUDGE-NEUTRAL`). **HC 19.5.4(1)(b)** *[Advanced]* Such a screen or notification shall show no countdown, only `expiresAt` as a time, and no animation, sound or vibration unlike the product's other notifications (test `P6-JUDGE-NEUTRAL`). **HC 19.5.4(1)(c)** *[Advanced; upgrades HC 6.3.3(7)]* Such a screen shall not approve two Actions that are `destructive`, `physical` or `hazardous` with one tap (Part 6, Section 3.3) (test `P6-JUDGE-NEUTRAL`).

### 5.5 What the model is told about people

1. **HC 19.5.5(1)** *[Advanced; upgrades HC 5.4.4(1)]* **Blind to the approver.** The system shall not put, in the `instructions` or `context` of a Reason request whose task is to propose or explain a change, any approver's identity, their decision history or approval rate, any decision's `note`, or any profile of a person (test `P6-JUDGE-MODEL-BLIND`). **HC 19.5.5(1)(a)** *[Advanced]* Such a Reason request may say that a fix on a target was refused and when.

   > *Note (informative).* Saying that a fix was refused keeps the model from proposing it again.
2. **HC 19.5.5(2)** *[Advanced]* **Not optimised to win.** A maker shall not train, tune, select or prompt a model, template or notification with the approval rate as an objective or a selection criterion (test `P6-JUDGE-MODEL-BLIND`). **HC 19.5.5(2)(a)** *[Advanced]* The maker's Declaration shall state that it does not (test `P6-JUDGE-MODEL-BLIND`).

   > *Note (informative).* To find poor proposals, measure the rate of Trials kept, not the rate of yeses.

---

## 6. People who need more care

The 1.0 rules treat every person alike. Some need more care: a child should not approve a risky change; a person who decides with support may want a second person to confirm; a person who uses a screen reader, or cannot press a small button, still needs to be able to approve, with no weaker proof. This section changes only who may approve and how the approval is reached. Nothing runs with less proof, and every approval Part 6 requires is still required.

### 6.1 Care status

1. **HC 19.6.1(1)** *[Advanced; upgrades HC 4.6.4(3)]* **On the login.** The system shall take a person's care status only from the `heart_care` claim of their token, which the owner's login service sets (as it sets `heart_caller`, Part 4, HC 4.6.4(3)), and shall ignore a care status sent any other way (test `P6-JUDGE-CHILD`).
2. **Guardians and supporters.** Naming or removing a guardian or supporter changes who may approve, so it is `destructive` (HC 19.1.3(1)).
3. **HC 19.6.1(3)** *[Advanced]* **HEART does not check ages.** A product for children should use age assurance chosen by the risk of its features, as the UK Age Appropriate Design Code, standard 3 ("Age appropriate application"), asks.

   > *Note (informative).* Who is a child, and who decides with support, is for the owner's login service and the law where the product is used.

### 6.2 Children

1. **HC 19.6.2(1)** *[Advanced; upgrades HC 6.3.2(3)]* **A child never approves.** The system shall refuse, with `403 not-qualified`, an `approve` decision from a principal with care status `child`, and record the refusal in the Rhythm (test `P6-JUDGE-CHILD`). **HC 19.6.2(1)(a)** *[Advanced; upgrades HC 6.3.6(3)]* The system shall refuse, with `403 not-qualified`, a request from a principal with care status `child` that carries proof of presence for that principal's own `destructive`, `physical` or `hazardous` request, create no Action for it, and record the refusal in the Rhythm (test `P6-JUDGE-CHILD`). Exceptions: a child's `read`, a `write` that needs no approval, and a physical `write` inside a human envelope (Part 6, HC 6.2.3(23)) run as for anyone.

   > *Note (informative).* A child's other requests, sent without proof, wait for a guardian (HC 19.6.2(2)).
2. **HC 19.6.2(2)** *[Advanced; upgrades HC 6.3.2(3)(a)]* **Guardians approve.** The system shall accept an `approve` of an Action whose `onBehalfOf` is a child, or of a child's own waiting request, only from a person in `people.guardians`, and shall refuse any other approver with `403 not-qualified` (test `P6-JUDGE-CHILD`). **HC 19.6.2(2)(a)** *[Advanced]* When `people.guardians` names nobody, the system shall refuse every approver of such an Action with `403 not-qualified` (test `P6-JUDGE-CHILD`).
3. **HC 19.6.2(3)** *[Advanced; upgrades HC 6.2.3(21)]* **No automatic AI action for a child.** The system shall not treat an `ai` Action whose `onBehalfOf` is a child as allowlisted, and shall lower it with `loweredReason: care` (test `P6-JUDGE-CHILD`).

   > *Note (informative).* What an AI does for a child is thus at most A3.
4. **HC 19.6.2(4)** *[Advanced]* A product should tell a child, in words they understand, when a guardian is asked about their request. **HC 19.6.2(4)(a)** *[Advanced]* A product for children should ship with the Valve's most restrictive settings (Part 5), send no child's data to a model off the device, and keep geolocation off by default.

### 6.3 Assisted decisions

Many people decide with support: an older person living alone, a person with a cognitive or intellectual disability, a person recovering from illness. The model here is supported decision-making, in which the person keeps the right to decide (UN Convention on the Rights of Persons with Disabilities, Article 12), not a guardian who decides instead.

1. **HC 19.6.3(4)** *[Advanced]* **The person still decides.** The system shall not refuse an `approve`, `deny` or `cancel` from a principal with care status `assisted`, or the proof of presence sent with their own request, because of that status (test `P6-JUDGE-ASSISTED`).
2. **HC 19.6.3(2)** *[Advanced; upgrades HC 6.3.2(3), HC 6.3.6(3)]* **A supporter confirms, where asked.** Where `people.supporters` names supporters for an `assisted` person and `people.coApprove` lists the Action's kind (`ai`, `destructive`, `physical` or `hazardous`), the system shall run an Action this person initiates, or that acts on their behalf, only after both the person and a named supporter have approved it with proof of presence, in addition to every approval Part 6 requires for it (HC 6.3.2(3), HC 6.3.6(15)), and shall keep it in `awaiting-approval` until then (test `P6-JUDGE-ASSISTED`). Exception: where the person initiated the Action, the proof sent with their request is their approval (Part 6, HC 6.3.6(3)).

   > *Note (informative).* This is not `approvalsRequired: 2` of Part 6, HC 6.3.6(15), whose two approvers are never the initiator: here the person's own proof counts, beside a supporter's, and a two-person rule that applies to the Action still applies. A request the person sent without proof cannot be approved by the person later (Part 6, HC 6.3.2(3)): they send it again with proof.
3. **HC 19.6.3(3)** *[Advanced]* **Either may say no.** The system shall end an Action covered by HC 19.6.3(2) on a `deny` by the person or by a supporter (test `P6-JUDGE-ASSISTED`). **HC 19.6.3(3)(a)** *[Advanced]* The system should show the person who their supporters are, and every approval a supporter gave on their Actions.

   > *Note (informative).* A supporter approves as themself, with their own login and presence method (Part 6, HC 6.3.6(2)), never in place of the person.

### 6.4 Accessible approval, never weaker

1. **Structured.** The brief is structured data on the Action, so any client, assistive technology included, can present it, in the order of Section 4.1.
2. **HC 19.6.4(2)** *[Advanced]* **The maker's approval screens** for a product that claims this document shall meet these WCAG 2.2 success criteria (test `P6-JUDGE-ACCESSIBLE`):

   | WCAG 2.2 success criterion (level) | For approving |
   |---|---|
   | 1.3.1 Info and Relationships (A) | The brief's items keep their order and headings for a screen reader |
   | 1.4.3 Contrast (Minimum) (AA) | The brief and both buttons are readable |
   | 2.1.1 Keyboard (A) | Approve and deny work from a keyboard or switch access alone |
   | 2.2.1 Timing Adjustable (A) | A person who needs more time gets it from the owner's `approvalTimeoutSec`, set before the request (Part 6, HC 6.3.2(4)); a screen never extends one Action's `expiresAt` |
   | 2.5.7 Dragging Movements (AA) | No "slide to approve" without a single-tap alternative |
   | 2.5.8 Target Size (Minimum) (AA) | Approve and deny are at least 24 by 24 CSS pixels |
   | 3.3.8 Accessible Authentication (Minimum) (AA) | Proof of presence needs no memory test or puzzle; a passkey meets this |
   | 4.1.2 Name, Role, Value (A) | Assistive technology announces each control's purpose and state |

   **HC 19.6.4(2)(a)** *[Advanced]* The Declaration of such a product shall say how the approval screens were evaluated against these criteria, by whom, and with which assistive technologies (test `P6-JUDGE-ACCESSIBLE`).
3. **HC 19.6.4(3)** *[Advanced; upgrades HC 6.3.6(2)]* **No weaker proof.** An accessibility setting shall not change the presence methods a system accepts, nor admit a method for an Action that would otherwise refuse it, such as `remote-site` for a `physical` Action without `remoteSitePhysical` (Part 6, HC 6.3.6(2)(c)) (test `P6-JUDGE-ACCESSIBLE`).
4. **HC 19.6.4(4)** *[Advanced]* **Ways to be present.** The Declaration shall list, for each presence method the product supports, what it needs from the person: sight, hearing, speech, fine motor control, or being at the device (test `P6-JUDGE-ACCESSIBLE`). **HC 19.6.4(4)(a)** *[Advanced]* A product should offer at least one presence method needing neither sight nor fine motor control, such as a passkey on the person's own phone, unlocked the way they already unlock it.
5. **HC 19.6.4(5)** *[Advanced]* Where a person needs more time, the owner should set `card.presence.buttonWindowSec` and `card.limits.armWindowSec` towards their maximum of 300 seconds (Part 6, HC 6.3.6(2)(e) and HC 6.3.6(11)), and a longer `approvalTimeoutSec`. **HC 19.6.4(5)(a)** *[Advanced]* Template lines should use plain language, and a product for older adults or people with cognitive disabilities should offer a simpler template with the same items.

   > *Note (informative).* These settings give time; they skip no step.

### 6.5 Products made for children, older adults or disabled people

1. **HC 19.6.5(1)** *[Advanced]* A product made for, or likely to be used by, children should list `children` in `card.people.audience`; one made for older adults, `older-adults`; one made for disabled people, `disability`.

   > *Note (informative).* The list informs buyers and testers and changes no rule by itself, except HC 19.6.5(2).
2. **HC 19.6.5(2)** *[Advanced; upgrades HC 6.2.3(21)]* **The default for children.** A system whose Card lists `children` shall ship with `minAutoConfidence` `high` and no allowlist entry whose `initiators` include `ai` (test `P6-JUDGE-CHILD`).

   > *Note (informative).* So, as shipped, every AI Action asks a person.
3. **HC 19.6.5(3)** *[Advanced]* **No nudging.** A product whose Card lists `children` shall not use template lines, notifications or AI text that encourage a child to ask for a change, or a guardian to approve one (test `P6-JUDGE-NEUTRAL`).
4. **HC 19.6.5(4)** *[Advanced]* A product profile (Part 8) may set a lower `maxAutonomy` for products whose audience includes children or people who decide with support (Part 2, Section 6).

---

## 7. The judgement record

After an incident, the first questions are what the AI proposed, how sure it was, what the person was shown, who said yes, and what happened.

1. **HC 19.7(1)** *[Advanced]* **What is kept.** For every Action with initiator `ai`, the system shall keep, in the Action and its Rhythm events (test `P6-JUDGE-RECORD`):
   1. the Proposal as received, with its `confidence`, `confidenceScore`, `ood`, `claims` and `basis`, and the brain's `receiptId` (Part 5);
   2. the Action's `judgement`, and the ID and SHA-256 of the calibration statement in force;
   3. the `brief`, with `template` and `briefDigest`;
   4. every notification and reminder, with its recipient's principal ID and time, and any `notice.held`;
   5. every decision, with `briefDigest`, `presenceMethod`, who and when;
   6. the stages and outcome, the Trial's end state included.
2. **HC 19.7(2)** *[Advanced]* **Kept as declared.** The system shall keep this record for at least the period its Declaration states (test `P6-JUDGE-RECORD`). **HC 19.7(2)(a)** *[Advanced]* The system should keep the record of HC 19.7(1) for each Action with initiator `ai` for at least six months.

   > *Note (informative).* Six months is the minimum the EU AI Act sets for automatically generated logs of high-risk AI systems (Articles 19 and 26).
3. **HC 19.7(3)** *[Advanced]* **Exportable.** The system shall let a person with `internal` clearance or above export, through the Valve, the record of one Action or of every Action in a time range, with the Rhythm entries its brief cited (test `P6-JUDGE-RECORD`).
4. **HC 19.7(4)** *[Advanced]* **Append-only.** The system shall refuse every change or deletion of an entry of the judgement record; a correction is a new entry naming the one it corrects (test `P6-JUDGE-RECORD`).

   > *Note (informative).* The record is append-only, like the Rhythm (Part 3, Section 3.3).

---

## 8. Who answers for what *(informative)*

This section shows how HEART's records can be used when something goes wrong. **It is not legal advice.** Liability depends on the law where the product is used and on the facts. HEART cannot move responsibility from one party to another, and following it is not by itself a defence.

### 8.1 Who decided what

| Step | Who controls it | What shows it |
|---|---|---|
| The model's behaviour and the confidence it gives | The model's provider, and whoever chose and pinned the model | Receipt (provider, model, version); the pin and its change record (Part 6, Section 7) |
| What "high" means for this product | The maker | Calibration statement, Declaration |
| The gate, the Core's checks, the brief's template | The maker | Declaration, Part 9 results, `brief.template` |
| What may run without a person | The owner | Allowlist, envelopes, `minAutoConfidence`; each loosening recorded with proof of presence |
| Leases, cuts and signed answers | The Command Center's operator | Lease, cut and lift records; the public log (HEART Kill Switch 1.0) |
| Approving this Action | The person who approved | Decision with `briefDigest`, `presenceMethod` and time |
| The machine's safe behaviour | The machine's maker and its safety system | Outside HEART (Part 6, Section 9) |

An approval is a decision on what the person was shown. It does not make a misleading brief accurate. That is why the brief is built by the Core from a template the maker publishes and tests (Section 4.2), not by the model.

### 8.2 The record as evidence

The judgement record (Section 7) reconstructs one decision: what the AI proposed and on what evidence, how sure it said it was and how sure it had been shown to be, whether the situation was inside what was tested, what the person saw, who approved and how, and whether the change was kept. The Declaration shows what the maker claimed and tested, and its known gaps. Records cut both ways: they can show that a product behaved as declared, or that it did not.

### 8.3 The European framework

- **EU AI Act** (Regulation (EU) 2024/1689). For high-risk AI systems: Article 12 (record-keeping), Article 13 (transparency, including accuracy), Article 14 (human oversight, including awareness of automation bias, Article 14(4)(b), and correct interpretation of output, Article 14(4)(c)), Articles 19 and 26 (providers and deployers keep automatically generated logs for at least six months), Article 26 (deployers' duties, including oversight by people with the competence, training and authority it needs), and Article 25 (when another party becomes a provider). Article 5 prohibits, among others, AI that uses manipulative or deceptive techniques, or exploits vulnerabilities due to age, disability or a social or economic situation, to distort behaviour in a way that causes significant harm. Sections 2 to 7 give evidence towards these duties; they do not discharge them.
- **Product Liability Directive** (Directive (EU) 2024/2853). It applies to products placed on the market or put into service after 9 December 2026. Software, AI systems included, is a product. Defectiveness takes into account, among other things, a product's ability to continue to learn after it is placed on the market, and reasonably foreseeable use. A manufacturer can remain liable for defects caused by software updates or upgrades under its control. A court may order disclosure of relevant evidence (Article 9), and defectiveness or causation is presumed in some cases, including where technical or scientific complexity makes proof excessively difficult (Article 10). The judgement record and the Declaration are the kind of evidence such an order reaches.
- **AI liability.** The proposed AI Liability Directive (COM(2022) 496) was listed for withdrawal in the Commission's 2025 work programme; national fault-based rules continue to apply.

---

## 9. Threats *(informative)*

| Threat | Answer | Section; test |
|---|---|---|
| A confidently wrong model acts alone at A5 | Uncalibrated or low confidence never uses the allowlist; demotion when Trials show a band is not earned | 2.3, 2.5, 2.6; `P6-JUDGE-LOWER`, `P6-JUDGE-IN-SERVICE` |
| A model says `in` about a situation it has never seen | The Core's own domain check; the stricter view wins | 2.2; `P6-JUDGE-DOMAIN` |
| Confidence used to skip an approval or widen an envelope | Confidence only lowers; no authority rule may name it | 2.4; `P6-JUDGE-NO-RAISE` |
| A flattering calibration, or a model swapped under an old one | Floors within the Wilson lower bound; a statement binds one model and file hash | 2.5; `P6-JUDGE-CALIBRATION` |
| Invented facts in an explanation | Claims checked against the Rhythm; one false citation withholds all AI text and drops confidence to `none` | 3; `P6-JUDGE-GROUNDED` |
| A plausible explanation for a harmful change | Items 1 to 8 of the brief from the Core's template; AI words marked and last | 4.1, 4.2; `P6-JUDGE-BRIEF` |
| The screen shows one brief, the approval goes to another Action | Digest inside the brief; `briefDigest` fixed and named in the decision | 4.3; `P6-JUDGE-BRIEF-BOUND` |
| Asking again until a tired person says yes | Cooldown per subject, doubling; only the Core's own alert ends it early | 5.1; `P6-JUDGE-REASK` |
| A flood of requests to one person | Daily cap; one reminder per Action | 5.2; `P6-JUDGE-ASK-LOAD` |
| Urgency, flattery, guilt or social proof; a "yes"-shaped screen | Lexicon check, rater check, equal buttons | 5.3, 5.4; `P6-JUDGE-NEUTRAL` |
| A model that learns how to persuade one person | No approver identity or history in its input; no tuning on approval rate | 5.5; `P6-JUDGE-MODEL-BLIND` |
| A child approves a risky change; an AI acts for a child alone; a forged care status | A child never approves; guardians only; AI Actions for a child always ask; only the login service sets `heart_care` | 6.1, 6.2; `P6-JUDGE-CHILD` |
| A supporter swapped to gain approval | Changing guardians or supporters is `destructive` | 6.3; `P6-JUDGE-ASSISTED` |
| Accessibility used as a back door to weaker proof | Accessibility never changes the accepted methods | 6.4; `P6-JUDGE-ACCESSIBLE` |
| Nobody can show what was proposed and seen | The judgement record | 7; `P6-JUDGE-RECORD` |
| Attacks on the AI's inputs; a plan whose steps each look fine | Out of scope here | [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md); [HEART Agents 1.1](HEART-Agents-1.1.md) |

---

## 10. Where the design comes from *(informative)*

**Calibration and abstention.** Overconfidence of modern networks and its measurement: Guo, Pleiss, Sun and Weinberger, 2017, "On Calibration of Modern Neural Networks" (ICML). Expected calibration error: Naeini, Cooper and Hauskrecht, 2015 (AAAI). The Brier score: Brier, 1950 (Monthly Weather Review). Language models estimating whether they know an answer: Kadavath et al., 2022, "Language Models (Mostly) Know What They Know". Declining to answer when unsure: Geifman and El-Yaniv, 2017, "Selective Classification for Deep Neural Networks" (NeurIPS). The Wilson interval is the one Part 9, Section 5.5 already uses.

**Out of domain.** A baseline for detecting misclassified and out-of-distribution inputs: Hendrycks and Gimpel, 2017 (ICLR). Validity only inside a stated domain: the operational design domain of SAE J3016 (Part 2, Section 11) and UL 4600. "Knowledge limits", one of four principles in NIST IR 8312, "Four Principles of Explainable Artificial Intelligence" (2021): a system operates only under the conditions it was designed for.

**Grounding.** Ji et al., 2023, "Survey of Hallucination in Natural Language Generation" (ACM Computing Surveys). Citing checkable sources is the attribution idea of retrieval-augmented generation (Lewis et al., 2020), applied to the device's own log.

**Explanation before approval.** Binding an approval to what was shown follows PSD2 dynamic linking (Commission Delegated Regulation (EU) 2018/389) and FIDO transaction confirmation, as Part 6, Section 3.6 does for the digest. Transparency for different stakeholders: IEEE 7001-2021. People who stop reading what automation shows them: Parasuraman and Riley, 1997, "Humans and Automation: Use, Misuse, Disuse, Abuse" (Human Factors); Parasuraman and Manzey, 2010.

**Persuasion.** Dark patterns measured at scale: Mathur et al., 2019, "Dark Patterns at Scale" (Proc. ACM HCI, CSCW). The Digital Services Act (Regulation (EU) 2022/2065), Article 25, on deceptive or manipulative interface design. The AI Act's Article 5. The ask limits follow the switch's own (HEART Command Center 1.0, Section 6.4, rule 6).

**Children.** UK Information Commissioner's Office, "Age appropriate design: a code of practice for online services" (2020, under the Data Protection Act 2018), with its standards on the best interests of the child, age appropriate application, default settings, parental controls, nudge techniques, and connected toys and devices. UN Convention on the Rights of the Child, Article 3, and General Comment No. 25 (2021) on children's rights in the digital environment. UNICEF, "Policy guidance on AI for children" (2021).

**Supported decisions and accessibility.** UN Convention on the Rights of Persons with Disabilities, Article 12. W3C, Web Content Accessibility Guidelines (WCAG) 2.2 (W3C Recommendation, 2023), which added 2.5.7, 2.5.8 and 3.3.8. ETSI EN 301 549 V3.2.1 (2021-03), "Accessibility requirements for ICT products and services", whose web clauses follow WCAG 2.1 Level AA, so the criteria new in WCAG 2.2 go beyond it. The European Accessibility Act, Directive (EU) 2019/882, applied from 28 June 2025.

**Liability.** Regulation (EU) 2024/1689; Directive (EU) 2024/2853; COM(2022) 496. Section 8 summarises them; the legal texts govern.

---

## 11. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **The brief inside the digest** | Section 4.3 binds the brief beside the 1.0 digest, which 1.1 does not change. A later major version could put `briefDigest` in the digest, so a passkey signs both. |
| **A trusted display for every risky approval** | A screen that lies about the brief is caught only by the record. A hardware key or second device would close that, at a cost. |
| **Verbal confidence** | A language model's stated confidence may be poorly calibrated and sensitive to wording. The statement measures it; it does not fix it. How to declare a separate estimator is open. |
| **Out-of-domain detectors for images and motion** | The Core's check uses bounds and lists. Camera input and continuous control need more, and no HEART document specifies it yet; [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md) bounds what a motion policy may do whatever it believes. |
| **Lexicons in other languages** | Section 5.3 gives English only. |
| **Measuring automation bias** | Section 12 records decision times, overrides and fast approvals, which are signals, not proof that people read. A Part 9 test with seeded wrong proposals and real users would measure it, with ethics review. |
| **Care status and the law** | Ages, guardianship and supported decision-making differ by country; how a login service decides is outside this standard. |
| **AI-proposed fleet commands** | A brief for a fleet command at the Gateway (Part 6, Section 8) is not yet defined. |
| **Evidence formats** | Whether courts and insurers need an agreed, signed export of the judgement record is not known. |

---

## 12. Measuring oversight

This section is normative, like Sections 1 to 7. Section 5 limits how often a person is asked. This section measures how people decide: who approves, how fast, and how often they say no to the AI. It reports and never decides: nothing here changes what the gate or an approval does.

| HEART term | Engineering term | Meaning |
|---|---|---|
| **Decision time** (`decisionMs`) | Response time | The milliseconds from the first notification of a waiting Action sent to the person who decided it (or, with no notification, from the Action entering `awaiting-approval`) to that person's decision |
| **Fast decision** | Rubber-stamping signal | An `approve` whose decision time is below the minimum review time for the Action's risk |
| **Minimum review time** | Minimum dwell time | `judgement.minReviewSec`: per risk, the seconds a person is expected to take at least: 5 for `write`, 15 for `destructive` and `hazardous`, when not set |
| **Override** (of an AI proposal) | Human override | A `deny` of an Action whose initiator is `ai`, or a person's `cancel` of such an Action while it runs |

1. **HC 19.12(1)** *[Advanced; upgrades HC 19.7(1)]* **Decision time is recorded.** The system shall record `decisionMs` in every decision on an Action that waited for approval (test `P6-JUDGE-OVERSIGHT`).
   - **HC 19.12(1)(a)** *[Advanced]* The system shall record `fast: true` in an `approve` decision whose `decisionMs` is below the minimum review time for the Action's risk (Section 12), both compared in milliseconds, and `fast: false` in every other `approve` (test `P6-JUDGE-OVERSIGHT`).
   - **HC 19.12(1)(b)** *[Advanced; upgrades HC 19.1.3(1)]* The system shall give risk `destructive` to lowering any value of `judgement.minReviewSec` (test `P6-JUDGE-OVERSIGHT`).
2. **HC 19.12(2)** *[Advanced; upgrades HC 19.7(1)]* **A daily summary.** Once in every 24 hours, the system shall record a Rhythm event `tending.oversight.summary` holding, for each approver's principal ID and, within it, for each `presenceMethod`, over the last 24 hours and over the last 30 days: the counts of `approve`, `deny` and `cancel` decisions and of expired Actions; the counts of approved and of overridden Actions whose initiator is `ai`; the median and the 10th percentile of `decisionMs`; and the count of fast decisions (test `P6-JUDGE-OVERSIGHT`).
   - **HC 19.12(2)(a)** *[Advanced; upgrades HC 5.4.1(1)]* The system shall classify every `tending.oversight.summary` event, and the `decisionMs` and `fast` fields of a decision, as `private`, and shall name approvers in the summary only by principal ID (test `P6-JUDGE-OVERSIGHT-PRIVACY`).
   - **HC 19.12(2)(b)** *[Advanced; upgrades HC 19.5.5(1)]* The system shall not put any oversight figure of this section (a summary, a `decisionMs`, a `fast` flag or an `ai.oversight-weak` alert) in the `instructions` or `context` of any Reason request (test `P6-JUDGE-OVERSIGHT-PRIVACY`).
   - **HC 19.12(2)(c)** *[Advanced]* The system shall delete a `tending.oversight.summary` event no later than the Valve policy's `retentionDays` after it was recorded, when that is set (test `P6-JUDGE-OVERSIGHT-PRIVACY`).
3. **HC 19.12(3)** *[Advanced]* **Weak-oversight signals.** The system shall raise an Arrhythmia with code `ai.oversight-weak`, severity `warning`, naming the approver's principal ID and the signal, when, in any rolling 7 days, one approver made 5 or more fast decisions (signal `fast`), or approved 20 or more Actions whose initiator is `ai` and overrode none (signal `approve-all`) (test `P6-JUDGE-OVERSIGHT`).
   - **HC 19.12(3)(a)** *[Advanced; upgrades HC 19.2.4(1)]* The system shall not change a gate outcome, a decision, an ask limit or an approver's rights because of an oversight figure or signal (test `P6-JUDGE-OVERSIGHT`).

> *Note (informative).* The figures answer the questions an oversight review asks (the IMDA Model AI Governance Framework for Agentic AI, Section 2.2; EU AI Act, Article 14(4)(b), automation bias): are people reading, and do they ever say no? A fast approval is a signal, not proof: a person may have checked the proposal before the notification came. Figures about a named employee are personal data, and their use at work may need the employee's representatives' agreement; that is why they are `private`, kept no longer than the Valve allows, and never shown to the AI, which could learn whom to ask (HC 19.5.5(1)).
