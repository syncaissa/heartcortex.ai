# HEART-CORTEX Part 7: HEART Core (Core Standard 1.0)

**What runs inside a product: an operation resolver, rules and an optional model, behind the HEART API**

**This document is Part 7 of HEART-CORTEX, HEART Core.** Its file keeps the name `HEART-Core-Standard-1.0.md`, and "Core Standard, Section N" and "Part 7, Section N" mean the same section.

**Author:** M. K. Patil
**Companion to:** [HEART API Standard 1.0](HEART-API-Standard-1.0.md)
**Track:** Track 3 only (Stop 3B): Sections 1 to 9, 11 and 12; Section 10 for machines (Stop 3C).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except Section 1.1, Section 12.1, Section 12.2 and Section 13 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final"). A reference implementation exists (`heart-core-rs`; its version is in `heart-core-rs/Cargo.toml`). It has run only on virtual machines, with simulated devices and a mock model, not on physical hardware or with a real model.
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

---

## 1. What HEART Core is

HEART Core is the small runtime inside a product that serves people, other systems and the product itself through the HEART API. What a product maker gets:

1. **A local rules engine.** Playbooks (event-condition-action rules a person adopts) and Reflex rules (compiled thresholds) act on known faults with no model and no network (Sections 4.3 and 5).
2. **A policy enforcement point.** Every action, from any caller, passes the same checks: clearance, guards (interlocks), envelopes (operating limits) and the approval gate (Sections 2 and 6).
3. **Supervised changes with rollback.** A change is tried in steps, watched, and undone if it does not help (Trials, Section 7.5).
4. **Optional: an operation resolver.** It maps a plain-language request, such as "restart the controller on Sunday night", to one operation in the API Index or the product's own System Map (Section 4), or refuses. How often it picks the right operation is measured, not assumed (Section 12.1).
5. **Optional: a model**, local or in the cloud, behind one interface, used only as an untrusted proposer (Section 7).

The API Standard says how to talk to a system. This standard says what must be inside it to listen. Part 1, Section 5.8 gives the standard engineering term for each HEART term used here.

### 1.1 How this fits "the brain can live anywhere" *(informative)*

The Core does not need a large model, because **most of what it must understand is already written down**: the API is finite and machine-readable, and a product's commands are described in its Card (device description) and custom definitions. Finding the right operation is mainly a lookup; rules solve most of what remains. A model is an optional extra for messy language and hard diagnosis. A Core with no model at all is still a conforming Core.

---

## 2. Design rules

These six rules are the standard in brief.

| Rule | Meaning |
|---|---|
| **1. One door** | The Core acts only through the HEART API, like any other caller. It has no private path to the hardware, so every check always applies. |
| **2. Know, don't guess** | Every action resolves to an entry in the API Index or System Map. Anything else is not understood. |
| **3. Models propose, the Core checks** | Model output is a suggestion in a fixed format. Nothing a model says is ever executed directly. |
| **4. Works with no model** | Awareness, safety, alerts and basic serving never depend on a model or a network. |
| **5. Do no harm to the host** | A failing Core never disturbs the product. The product must run the same with the Core dead. |
| **6. Bounded everything** | Memory, CPU, queues, storage, time and money all have fixed limits. |

---

## 3. Architecture

```
        people      other systems      the product itself
           │              │                    │
           ▼              ▼                    ▼
  ┌──────────────────────────────────────────────────┐
  │                   HEART API                      │ ◄── the one door
  └───────────▲─────────────────────────▲────────────┘
              │ serve                   │ every action
  ┌───────────┴─────────────────────────┴────────────┐
  │                   HEART CORE                     │
  │                                                  │
  │   UNDERSTAND         DECIDE            ACT       │
  │   ┌──────────┐    ┌────────────┐   ┌──────────┐  │
  │   │ Resolver │ ─► │ Grounding  │ ─► │ Executor │  │
  │   │          │    │ and policy │   │          │  │
  │   └────▲─────┘    └─────▲──────┘   └────┬─────┘  │
  │        │                │               │        │
  │   ┌────┴────────────────┴───────────────▼─────┐  │
  │   │ KNOWLEDGE: API Index · System Map         │  │
  │   │            Playbooks · Memory             │  │
  │   └────▲──────────────────────────────────────┘  │
  │        │                                         │
  │   ┌────┴──────┐    ┌────────────┐                │
  │   │   State   │    │ Model Slot │ ◄── optional   │
  │   │  monitor  │    │ (empty OK) │                │
  │   └───────────┘    └────────────┘                │
  └──────────────────────────────────────────────────┘
```

| Part | Job |
|---|---|
| **State monitor** | Keeps the live picture of state, events and health. |
| **Knowledge** | What the Core knows: see Section 4. |
| **Resolver** | Turns a request into an Intent, using the tiers in Section 5. |
| **Grounding and policy** | Refuses anything not grounded, then applies clearance, guards and the gate. |
| **Executor** | Calls the API and reports the outcome. |
| **Model Slot** | Holds an optional local or cloud model behind one interface. |

---

## 4. How the Core understands the API

Understanding comes from three pieces of knowledge. All of them are data, so they can be inspected, tested and updated without changing the Core.

### 4.1 API Index: what any HEART system can do

The API Index is generated from the OpenAPI file by `tools/build_index.py`, so it cannot drift from the standard. Every Core ships with the same one: [`core/api-index-1.0.json`](core/api-index-1.0.json), schema [`api-index`](schemas/1.0/api-index.schema.json).

Each entry gives the operation, its parameters, risk, scope, and the plain phrases people use for it:

```json
{
  "id": "postTendingStop",
  "method": "POST",
  "path": "/heart/v1/tending/stop",
  "level": "module-control",
  "summary": "Stop all autonomous action at once",
  "risk": "read",
  "scope": "heart.tend",
  "phrases": ["stop acting", "hands off", "stop autonomy", "stop all automatic actions"]
}
```

The size of the index depends on the OpenAPI file it is built from. For the published `core/api-index-1.0.json`, with one entry per operation of the OpenAPI file (183), it is 44,859 bytes, or 9,081 bytes compressed with `gzip -9`. Measure it again with `wc -c core/api-index-1.0.json` and `gzip -9c core/api-index-1.0.json | wc -c`; count the entries with `python3 -c "import json; print(len(json.load(open('core/api-index-1.0.json'))['operations']))"`.

Phrases are data, so translations and regional wording can be added as language packs.

### 4.2 System Map: what this system can do

The System Map is built at startup from the system's own Card, `card.modules`, custom definitions, properties and components. It filters the API Index down to what really exists here, and adds product commands. A custom definition's `title` and `description` make it understandable with no further work (Part 8, Section 9).

The map MUST be rebuilt whenever a definition changes. `mapRevision` in `GET /heart/v1/core` shows which version is live.

### 4.3 Playbooks: what to do when

A Playbook is a Tending (remediation) rule ([`heart.rule`](schemas/1.0/rule.schema.json)) linking a condition to a response: an event-condition-action rule. Playbooks are the Core's reflexes.

- `when` is either a check on a signal (a [`check`](schemas/1.0/common.schema.json): it fires each time a new sample makes the check hold), or an event trigger (`event`, optional `component`, `count`, `windowSec`). Received messages can never match a rule.
- `then` runs a capability (`capability`, `arguments`), raises an alert (`raise`: `code`, `severity`, `summary`), or both. A learned Playbook also carries `expect` and `undoIf` (Section 7.6).

Playbooks can come from the vendor, the owner or lessons learned, and every one starts `proposed`. Only a `human` with `heart.admin` and proof of presence adopts one, with `PUT /heart/v1/tending/rules/{id}`, and the Core records `adoptedBy`, `adoptedAt` and `adoptedPhysical` and installs the Playbook's own allowlist entry (Section 7.6). A rule runs only if `enabled` is true and `status` is `adopted`. It never runs a physical capability unless `adoptedPhysical` is true.

---

## 5. Four tiers of intelligence

The Resolver tries the lowest tier able to answer, and moves up only when needed. Each tier works if those above it are missing.

| Tier | How it works | Needs | Good for |
|---|---|---|---|
| **Reflex** | Compiled rules and Playbooks (a rule engine) | Nothing | Protection, alerts, known faults. Always on. |
| **Recall** | Matching against the Index and Map (phrase lookup) | A few KB | Direct requests such as "show the logs" |
| **Local** | Small on-device model in the Model Slot | Local compute | Messy wording, offline language, sensitive data |
| **Cloud** | Large model through the Reason format | Network, budget | Diagnosis, explanation, unusual requests |

`ai.reasoning` in the Pulse (health report) reports `rules-only` for Reflex and Recall, `local` for Local and `cloud` for Cloud.

**A model never sees the whole API.** The Recall tier builds a shortlist of at most 8 candidates, and only those go to the model. If Recall matches nothing, the shortlist is the product's own commands, up to 8. Only these go to the model, with an output format limited to those targets. This keeps a small model workable, cuts cloud cost, and prevents invented commands.

Everything sent to a cloud model passes the Valve (data-egress filter, Part 5), and the request text is marked `untrusted`.

---

## 6. Serving a request

`POST /heart/v1/serve` takes plain language and returns an outcome. A system offering it must be at HEART Full, because anything beyond reading waits for approval through the Full operations. Spoken, typed and machine-generated requests all arrive the same way.

```
 request
    │
 1. UNDERSTAND   tiers produce an Intent
    │
 2. GROUND       one known target? every value accounted for?
    │
 3. CHECK        schema, clearance, guards, gate
    │
 4. ACT          call the API as anyone else would
    │
 5. EXPLAIN      say what happened, in plain language
```

```json
{
  "outcome": "pending-approval",
  "intent": {
    "target": "com.acme.pump.set_flow",
    "arguments": { "litresPerMin": 40 },
    "grounding": { "litresPerMin": "stated" },
    "tier": "local",
    "confidence": 0.93
  },
  "actionId": "11111111-2222-4333-8444-555555555555",
  "answer": "This changes a physical pump, so it is waiting for an operator to approve it."
}
```

| Outcome | Meaning |
|---|---|
| `done` | Carried out, or answered. |
| `pending-approval` | Understood, and waiting for a human. |
| `needs-clarification` | More than one reading, or a value is missing. `question` says what is needed. |
| `refused` | Understood, but not allowed. `reason` says why. |
| `not-understood` | No known target. The Core says so rather than guessing. |

**Dry run.** With `dryRun: true` ([serve request](schemas/1.0/serve-request.schema.json)) the Core understands and grounds the request as usual and answers `done` with the Intent, and runs nothing: no Action, no approval request, not even Stop. It is how a consumer asks what a request would do before it decides. `/serve` is the one consumer route from plain language to action; `/ask` (Part 6, Section 5.5) only answers.

### 6.1 Grounding rules

Confidence scores from models are unreliable, so the Core does not rely on them alone. An Intent may proceed only if:

1. Its `target` exists in the System Map.
2. Exactly one target fits. If two remain, the Core MUST ask.
3. Every argument is accounted for in `grounding` as `stated` in the request, a `default` from the definition, or `system-state` read just now. **Invented values are not allowed.** The Core MUST check each claim: a `stated` value must appear in the request, and a `default` must equal the default the definition declares. A claim the Core cannot check MUST be refused.
4. Arguments pass the input schema.

### 6.2 Plain language is never a direct command

A request that had to be interpreted might have been misunderstood. So:

1. Every action from `/serve` runs with `initiator.kind: "ai"` and `onBehalfOf` set to the caller, even when the Core used no model: at most the caller's clearance and scopes, on targets whose `callers` include `ai` (Part 6, Section 5.1). It therefore passes the gate (Part 6, Section 2.3), and a `physical` action counts as `destructive`.
2. Only `read` operations may run without confirmation.
3. For anything else, the Core MUST state exactly what it will do, including target, values and timing, and wait for a confirmation that goes through the normal approval path.

Testing shows why (Section 12). In a Recall trial, "Schedule a restart for Sunday night" matched an immediate restart. The confirmation step exists to catch exactly that kind of error.

Stop is the exception to confirmation. A request to stop automatic action ("stop", "stop autonomy", "stop all automatic actions") MUST run Stop (`postTendingStop`) at once, because stopping is always the safe direction. A request to stop a thing ("stop the conveyor") names a target, so the Core MUST NOT answer it with Stop, which would leave the conveyor running. It maps the request to that thing's `halt` capability (Part 3, Section 6), which then waits for confirmation like any `physical` action. If the thing has no `halt`, the Core says so, and says that "stop automatic actions" stops the HEART's own actions.

`POST /heart/v1/tending/proposals` MUST NOT be a `/serve` target, and has no phrases in the API Index. A Proposal comes from a brain with its own token (Section 7.3), never from interpreted language.

---

## 7. Self-care

The Core runs one loop, in the tradition of the MAPE-K loop from autonomic computing:

| Step | What happens | Works with no model? |
|---|---|---|
| **Sense** | The state monitor updates the live picture. | Yes |
| **Judge** | Playbooks and thresholds spot problems. | Yes |
| **Act** | Allowed actions run through the API. | Yes |
| **Explain** | Templates describe what happened. A model MAY improve the wording. | Yes |
| **Consult** | Unknown problems go to a model, if one is allowed, as a Consultation and a Proposal (Section 7.1). | Optional |
| **Learn** | Outcomes become proposed Playbooks for a human to adopt (Section 7.6). | Optional |

This loop satisfies Minimum Tending (Part 2, Section 4, "A1: Aware").

### 7.1 Consulting a brain: the safe loop

When its own rules cannot explain or fix a problem, a HEART MAY consult a **brain** (an AI model, treated as an untrusted proposer): a model in the Model Slot, on a nearby Gateway, or in the cloud. The rules below are the same wherever it is.

The Core is the reference monitor: a brain never sends a command. It sends a **Proposal** (a candidate change), and the Core turns it into an Action that passes the gate like any other (Part 6, Sections 2 and 5). Design Note 1 explains the architecture.

| Step | What happens | Section |
|---|---|---|
| 1. **Detect** | A Playbook, threshold or alert notices a problem. | 4.3 |
| 2. **Reflex first** | A matching Playbook runs, if there is one. The brain is consulted only for what reflexes cannot handle. | 5 |
| 3. **Summarise** | The Core builds a **Consultation** (a diagnostic query): features of the signals, not the raw signals. | 7.2 |
| 4. **Propose** | The brain answers with a **Proposal**: a change, its expected effect, and when to undo it. | 7.3 |
| 5. **Check** | The Core checks the Proposal, reads the current values itself, applies the envelope and guards, and the first Action passes the gate. A person approves where the gate says so. | 7.3, 7.4 |
| 6. **Try** | The change is applied as a **Trial** (a supervised change with automatic rollback): in small steps, watched, with the undo already approved. | 7.5 |
| 7. **Verify** | The Core checks the expected effect. If it did not happen, or things got worse, it undoes the change. | 7.5 |
| 8. **Remember** | A fix that worked becomes a proposed Playbook, so next time it needs no brain. | 7.6 |

A Core MUST be able to run steps 1, 2, 5, 6 and 7 with no brain and no network.

### 7.2 What leaves the system: the Consultation

A Consultation ([`consultation`](schemas/1.0/consultation.schema.json)) travels as `untrusted` context in a Reason request whose `task` is `propose`, with `output.schema` set to the Proposal schema. It MUST pass the Valve.

| Field | Content |
|---|---|
| `id` | The Consultation's ID. A Proposal answering it carries it as `consultationId`. |
| `problem` | The fault code (Part 3), when it started, and optionally the alert and a summary |
| `features` | Statistics of the signals involved, each naming its signal, unit, window and privacy level |
| `candidates` | At most 8 targets that could help (Section 5), each with its `current` values (read by the Core), declared `range`, `envelope`, `guards` and whether it is `physical` |
| `history` | Earlier Trials for this problem on this system, and their outcomes |

**Statistics.** One list is used everywhere: in features, in checks (`feature`) and in signal tables.

| Statistic | Meaning | Unit |
|---|---|---|
| `value` | The latest sample | The signal's |
| `min`, `max`, `mean`, `stddev` | Over the window | The signal's |
| `trend` | Change per minute, by least squares over the window | The signal's, per minute |
| `overshoot` | How far the signal went past its setpoint, as a percentage of the last setpoint step | `%` |
| `count` | How many events were reported for the signal in the window | Events |

Rules:

1. **Features, not streams.** A Consultation MUST NOT contain raw samples. Each feature carries its signal's privacy level (`privacy`, default `internal`), and the Valve treats it at that level. A feature of a `never-share` signal MUST NOT be included. Features are computed on the device.
2. **Smallest useful window.** The Core SHOULD send the shortest window that shows the problem.
3. **Untrusted.** Logs, messages and text in the Consultation are marked `untrusted` (Part 6, Section 5.2).

### 7.3 What comes back: the Proposal

A Proposal ([`proposal`](schemas/1.0/proposal.schema.json), message type `heart.proposal`, never public) becomes the first Action of a Trial, which carries its `proposalId` and `trialId`.

| Field | Content | Required |
|---|---|---|
| `id` | A UUID | No: the Core assigns one when it is absent |
| `target` | A capability in the System Map whose `callers` include `ai` | Yes |
| `arguments` | The final values. If `steps` are given, the last step MUST equal them. | Yes |
| `steps` | How to get there in stages, each with its `arguments` and the `waitSec` before the next, such as "1.8, wait 600 s, then 1.6" | No: one step |
| `expect` | The expected effect: one to eight checks, all of which must hold | Yes |
| `undoIf` | When to undo: checks (`any`), an alert of at least a severity (`newAlert`), or both | Yes |
| `basis` | Why, in plain language, for the person who approves and for the record | Yes |
| `confidence` | `low`, `medium` or `high` | No |
| `consultationId`, `problemCode`, `brain` | What it answers, and which brain (`tier`: `local`, `gateway`, `cloud` or `fleet`) | No |
| `createdAt` | When the Core received it. The Core sets it, and ignores a value in the body. | No: set by the Core |

A **check** ([`check`](schemas/1.0/common.schema.json)) is a signal, a statistic (`feature`, default `value`), an operator (`<`, `<=`, `>`, `>=`, `==`, `!=`) and a number. `windowSec` says how far back the statistic looks, never before the step being judged. `withinSec` says, for `expect`, by when after the last step the check must have held, and for `undoIf`, how long it is watched. Without `withinSec`, an `expect` check must hold within 600 seconds.

**Delivery.** A brain inside the system hands the Proposal to the Core directly. A brain on a Gateway or in the cloud delivers it with `POST /heart/v1/tending/proposals`, whose body is the Proposal itself, using a token with scope `heart.propose`. With the `brain` module the body is the Command Center's signed answer as it was signed, and the Core checks the signature (API Standard 7.4 rule 5) before it assigns `id` or sets `createdAt`. The brain sends no current values: the Core reads them itself (Section 7.5). The brain's token gives the Action no authority of its own: it runs without a person only through the owner's allowlist for `ai` (Section 7.4), and otherwise waits for a person, whose approval is the authority.

The Core checks a Proposal in this order and refuses the first failure:

| Check | Refusal |
|---|---|
| The shape is valid, including `expect` and `undoIf`: a change that cannot be checked cannot be trusted | `400 invalid-request` |
| Autonomy is not `observe` (Section 7.4) | `409 autonomy-stopped` |
| The target exists in the System Map | `404 not-found` |
| The target's `callers` include `ai` | `403 caller-not-allowed` |
| The target is not `destructive` | `422 cannot-undo` |
| Every step's values are inside the target's declared range | `422 out-of-range` |
| Every step passes the target's input schema | `400 invalid-request` |
| The Core can read the current value of every argument it will change | `422 cannot-undo` |
| No other Trial is live on the target. A second Proposal is refused, not queued. | `409 conflict` |

An accepted Proposal answers `202` with the first Action. `GET /heart/v1/tending/trials/{id}` shows the Trial to callers with `internal` clearance or above.

Grounding (Section 6.1) applies with one change: rules 1, 2 and 4 apply, and rule 3 is replaced by the declared range and the envelope, because a brain's values are proposals by design.

The same Proposal shape comes back from a local model, a Gateway or the cloud. A proposed action in a Reason response's `proposedActions` that changes state (risk other than `read`) MUST be handled as a Proposal: it becomes a Trial with `expect` and `undoIf`. A system MUST refuse one that has no `expect` or no `undoIf`, rather than run it as a plain Action (Part 6, Section 5.1). An answer to `/ask` carries no `proposedActions` (Part 6, Section 5.5).

### 7.4 Envelopes: how far a change may go on its own

An **envelope** ([`changeEnvelope`](schemas/1.0/common.schema.json)) narrows an allowlist entry (Part 6, Section 2.3) to safe values. The allowlist is part of the Tending control message ([`control`](schemas/1.0/control.schema.json), `allowlist`). A person changes it whole with `PUT /heart/v1/tending/allowlist`, or one target at a time with `PUT` and `DELETE /heart/v1/tending/allowlist/{target}`. Adopting a Playbook adds the Playbook's own entry (Section 7.6).

```json
{"target": "set_ramp_rate", "initiators": ["rule", "ai"],
 "envelope": {"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": 0.2}},
              "maxPerDay": 4, "cooldownSec": 600}}
```

| Field | Meaning |
|---|---|
| `arguments.<name>.min`, `.max` | The values an automatic change may set. Both are required. |
| `arguments.<name>.maxStep` | The largest change of that argument in one step |
| `maxPerDay` | How many automatic Trials on the target in any rolling 24 hours |
| `cooldownSec` | The least time from the end of one automatic Trial on the target to the start of the next |

Steps are spaced by their own `waitSec`, not by `cooldownSec`.

Rules:

1. **Mode first.** The mode follows from the current level (Part 2, Section 7). In mode `observe`, every non-read Action from `ai`, `rule` or `peer` is refused (`409 autonomy-stopped`). In mode `suggest`, every one asks a person, whatever the allowlist. In mode `act`, the gate applies (Part 6, Section 2.3).
2. **When an entry matches.** An allowlist entry matches an Action only if it names the target, the Action's initiator kind is in its `initiators`, and every argument the Action changes is named in its envelope and stays inside it at every step. An argument the envelope does not name MUST NOT change automatically. An entry for a target with no arguments needs no envelope.
3. **AI needs A5.** An `ai` Action may use the allowlist only if the system's current level (Pulse `autonomy.current`) is 5 (Part 2). Otherwise a person approves.
4. **Physical needs a person.** A **physical** change proposed by a brain MUST always be approved by a person, inside the envelope or not (Part 6, Section 2.3). An envelope never loosens this.
5. **People set envelopes.** Envelopes are set by a person with authority, like the allowlist. A brain MUST NOT set or widen one (Part 2, Rule 2).
6. **One target per value.** A property's value is one target, `property:<name>`, by every route: `PUT /heart/v1/properties/{name}`, a capability that declares `writes` (such as `set_target`), a writable signal, or an owner setting from a monitor site (Part 6, Section 2.3, "One value, one target"). Its envelope names the one argument `value`:

   ```json
   {"target": "property:com.acme.pump.outlet_setpoint", "initiators": ["rule", "ai"],
    "envelope": {"arguments": {"value": {"min": 2.0, "max": 4.0, "maxStep": 0.5}},
                 "maxPerDay": 6, "cooldownSec": 900}}
   ```

   A Proposal or a Playbook that targets a capability with `writes` uses this entry, and the current value the Trial restores is the property's.

**The way to make a physical fix automatic is a Playbook** (Section 7.6): a person approves the fix once, adopts it as a Playbook with its own envelope and `adoptedPhysical: true`, and from then on it runs as a reflex in mode `act`, with no brain. Adopting it installs the Playbook's own allowlist entry for `rule`, made from that envelope, in the same approval (Section 7.6, rule 5).

### 7.5 Trials: try, watch, undo

Trials generalise NETCONF's confirmed commit (RFC 6241, Section 8.4), where a change rolls back unless it is confirmed. In a Trial, the confirmation is the system's own `expect` checks.

A Trial ([`trial`](schemas/1.0/trial.schema.json), message type `heart.trial`, never public) is created when a Proposal is accepted, or when a learned Playbook fires.

1. **Read the old values.** Before the first step, the Core MUST read the current value of every argument it will change and store them atomically (`previous`, Section 9). It reads them from its own state: the value it last set through the API, a value the product reported (`heart_setting`), or the matching property. It MUST NOT take them from the Proposal or its sender. If it cannot, it refuses (`422 cannot-undo`).
2. **One approval for the whole plan.** The first Action's `digest` covers every step's arguments (`plan`) and the values the undo will restore (`restore`), as `common.schema.json#/$defs/digestInput` defines. Approving it, by a person, the allowlist or an adopted Playbook, approves the plan and its undo. Later steps and the undo are Actions whose `approvedBy` points to the first Action. They pass the guards, not the gate. This is the only exception to Part 6, Sections 2.3 and 3.2.
3. **One step at a time.** Each step passes the guards (Part 6, Section 9.1) at that moment. A failed guard ends the Trial: `refused` if nothing was applied yet, otherwise the undo starts.
4. **Watch.** From the first step the Core watches `undoIf`. After the last step it waits for `expect`. The Trial is `kept` only when every `expect` check has held by its `withinSec` and the longest `undoIf` `withinSec` has passed without an undo.
5. **Undo.** If `undoIf` holds, an `expect` check has not held by its `withinSec`, a step fails after another was applied, the Core restarts, or stop is pressed, the Core MUST restore the stored values. After stop, the undo is the only action allowed, and it still passes the guards. If the undo is refused by a guard or fails, the Trial ends `undo-failed`, and the Core MUST raise a `critical` alert (`system.undo-failed`) and Stop (Part 2, Rule 1).
6. **One Trial per target.** While a Trial on a target is `awaiting-approval`, `running` or `undoing`, a new one on that target is refused (`409 conflict`).
7. **Record everything.** The Trial, each step, the checks and the outcome go to the Rhythm (event log; Part 2, Rule 5).

| State | Meaning | Next |
|---|---|---|
| `awaiting-approval` | Accepted; the first Action waits for a person | `running` when approved; `refused` when denied, expired, cancelled or a guard refuses; `stopped` when stop is pressed |
| `running` | Steps are applied and watched | `kept`; `undoing` (rule 5); `refused` if the first step fails |
| `undoing` | The stored values are being restored | `undone`, or `stopped` if stop caused it; `undo-failed` |
| `kept` | The change stays | Final |
| `undone` | The stored values were restored | Final |
| `refused` | Nothing was applied | Final |
| `stopped` | Stop was pressed, and the undo, if anything was applied, is done | Final |
| `undo-failed` | The undo could not run, so the system is left changed. A `critical` alert is open. | Final |

A Trial in a final state is the **Outcome**:

| Field | Content |
|---|---|
| `proposalId` or `ruleId` | The Proposal or the Playbook it came from |
| `approvedBy` | `human`, `allowlist` or `rule`, and the first Action |
| `state` | The final state |
| `plan`, `previous` | What it set, and what the undo restores |
| `before`, `after` | The same statistics as the Consultation, for the same window length |
| `steps` | Each step, its time, its guard result and its checks |

The device's own limits and its controller always have the last word (Section 10). A Trial changes supervisory values only, never anything inside a real-time loop.

### 7.6 Learned Playbooks: the system's muscle memory

A fix that worked SHOULD not need a brain the next time.

1. After a Trial that is `kept`, the Core SHOULD propose a Playbook ([`rule`](schemas/1.0/rule.schema.json)) with `origin: learned`, `status: proposed` and `evidence` (the Trials it came from and how they ended). It stays `proposed` until a person adopts it (Section 4.3; Part 2, A4 rule 5).
2. **Trigger.** Its `when` is the opposite of the Proposal's first `expect` check: `<` becomes `>=`, `<=` becomes `>`, `>` becomes `<=`, and `>=` becomes `<`. A fix expected to bring overshoot below 5 runs again when overshoot reaches 5. A first check with `==` or `!=` cannot be learned, and no Playbook is proposed.
3. **Fix.** Its `then` carries the target, the final `arguments`, and the same `expect` and `undoIf`.
4. **Envelope.** Its envelope covers each argument from the lowest to the highest value the Trial set or restored, with `maxStep` the largest single step it took. `maxPerDay` and `cooldownSec` are copied from the envelope of the allowlist entry for `ai` on the target, if there is one.
5. **Its own allowlist entry.** Adopting a Playbook (`PUT /heart/v1/tending/rules/{id}` with `status: adopted`: `destructive`, `heart.admin`, proof of presence; Part 6, Section 4.2) installs one allowlist entry for it, in the same change:

   ```json
   {"target": "set_ramp_rate", "initiators": ["rule"], "playbook": "learned-set-ramp-rate-1a2b3c4d",
    "envelope": {"arguments": {"ramp_rate": {"min": 1.8, "max": 2.0, "maxStep": 0.2}},
                 "maxPerDay": 4, "cooldownSec": 600}}
   ```

   - `target` is the Playbook's `then.capability`, or `property:<name>` when that capability declares `writes` (Section 7.4, rule 6), `initiators` is `["rule"]`, and `playbook` is the Playbook's `id`.
   - `envelope` is the Playbook's `envelope`, unchanged. A Playbook without one gets an envelope that holds each numeric argument of `then.arguments` at its value (`min` and `max` both that value). If it has no numeric argument, the entry has no envelope.
   - The adoption's Action carries the entry as `allowlistEntry`, and its digest covers it (`common.schema.json#/$defs/digestInput`). The person approves exactly this entry.
   - The entry matches only that Playbook's runs. A run is allowlisted when it fits this entry, or an entry without `playbook` for `rule` on the same target, and it never goes past the Playbook's own envelope.
   - The entry exists only while the Playbook is `adopted`. Removing the Playbook (`DELETE /heart/v1/tending/rules/{id}`, `write`), suspending it, or setting any other status removes the entry. Changing an adopted Playbook is a new adoption, with a new entry in its digest.
   - Only its Playbook changes it. The allowlist operations ignore entries with `playbook` in a request body and never change or remove them.
   - No entry is made for a `destructive` capability, and one for a `physical` capability, or one that writes a physical property, only when the Playbook is adopted with `adoptedPhysical: true` (Part 6, Section 4.2). Without an entry, each run asks a person.
6. **Review.** An adopted learned Playbook MUST carry a `reviewBy` date. Adopting sets it to one year after adoption unless the person gives one. After that date it is suspended until a person renews it. Systems change, and old fixes can become wrong.
7. **Two undos suspend it.** If a learned Playbook's fix is undone twice in a row, the Core MUST suspend it and tell a person. Suspending is lowering, which the system may always do (Part 2, Rule 2).
8. **Every run is a Trial,** with its own undo, and `ruleId` in place of `proposalId`.

### 7.7 Outcomes for the fleet

An Outcome is a `heart.trial` in a final state, and is the evidence a brain learns from. A system MAY share Outcomes with its maker or a fleet service, through the Valve, only if its owner allows it. What a fleet does with outcomes, such as finding that one fix works on 500 units, is outside this standard: it is a product built on these formats. A fleet's suggestion still reaches each system as a Proposal, and passes every check in this section.

### 7.8 The brain lease, and the brainless state

A Core with the `brain` module (API Standard 7.4) works with three signed objects: a **Lease** (a permissive with a deadline) gives it permission to use a brain for a short time, a **Cut** (a trip) takes that permission away and stays, and a **Lift** (a reset) removes one named Cut. Brainless is the degraded mode with no model (Kill Switch 1.0, Section 1.2). The Core consults a brain only while it holds a valid Lease **and** no Cut is in force for that model and use. A Lease never removes a Cut. The one-page picture is [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md).

1. **Before every consultation** the Core checks that it holds a lease that is unexpired on its monotonic clock, that names the model and the use (`explain`, `serve`, `propose`, `plan`, `chat`), and that no cut in its cut set covers that model or use. Otherwise it does not consult, and answers from Recall, Playbooks and rules alone (`model.reasoning: "rules-only"`), or refuses the Proposal with `409 conflict`.
2. **The lease clock.** The Core counts a lease on its **monotonic clock** from the moment it accepted it, for at most `expiresAt` minus `issuedAt` and at most `card.brain.maxLeaseSec` (API Standard 7.4 rule 3); a lease that asks for longer is clamped to the cap, not refused. A wall clock that jumps, forwards or backwards, can never lengthen a lease. A lease whose `issuedAt` is more than 5 minutes ahead of a synchronised clock is refused, and never stored as the newest.
3. **Each lease answers one renewal.** With each renewal the Core sends a fresh random `nonce` of at least 128 bits (or its Warden's nonce) and its current **cut epoch**: the number of cuts it has recorded. It accepts a lease only when the lease carries that nonce, sent at most 600 seconds ago and not used up, and that cut epoch (API Standard 7.4 rules 3.1 and 3.2). A nonce decodes to at least 16 bytes, and is used up only by a lease the Core accepts. So a lease signed in advance, replayed, moved from another machine, or signed before a cut is refused. A lease whose `policy.expiresAt` is more than 30 days after its `approvedAt`, or has passed on the Core's trusted time, is refused, and once the Core has accepted a lease with `policy` from its Command Center it refuses that Command Center's leases without one (rule 3.5). The first lease under a new policy carries `policyProof`, the people's signed approvals of it, which the Core checks (rule 3.5); a lease with `fresh: true`, or a lapse longer than an hour, erases the brain's store (rule 24).
4. **Every answer is checked** (API Standard 7.4 rule 5) before it is used. The Core keeps the digests of the requests it sent until it becomes brainless, so that an answer for any other request, or a replay, is rejected; it accepts an answer under the lease that a renewal replaced until that lease would have ended, and none under an older one. An answer from a model or for a use under a cut is rejected. A rejected answer is never used, is recorded as `ai.answer-rejected`, and counts towards the self-cut of rule 7.
5. **A cut sticks.** A cut whose signature verifies, whose signer may cut this system, and whose `id` the Core has not seen, is applied at once, **with no time check**: not its age, not clock skew, not an unset clock (API Standard 7.4 rule 9.1). The Core obeys it only when its own facts fall inside both the cut's `scope` and the signer's pinned or certified scopes (rule 9.2). It adds the cut to its **cut set** (ID, signer, scope, kind, when heard on its monotonic clock, and for a wide cut its log position), raises its cut epoch by one, and keeps the cut set, the epoch, and each signer's newest `at` and seen IDs in saved, rollback-protected state, so that no restart, crash or power loss forgets a cut. The cut set is keyed by ID: a cut ID it has seen is not applied again (at most 4,096 seen IDs per signer, oldest forgotten first; a replay of a forgotten cut only cuts again, and is lifted by its own rule), and a cut whose ID is in force from another signer is refused (`409`). `brain-off` cuts the whole brain whatever its scope; `revoke-model` and `revoke-use` cover that model or use only, and never become a full cut. `autonomy-stop` is not kept in the cut set and does not raise the epoch; its IDs are remembered like cut IDs. A fire drill is a Command Center cut like any other, with a drill mark, ended by the Command Center's Lift with the drill's salt, which is held for the cooling-off like any other Lift; the Core never tells the brain whether a cut is a drill (API Standard 7.4 rules 9.7 and 23). Under a root, a wide cut lasts only with a fresh log proof and the Core's own place in its reach, and a Lift beyond the owner's own acts only with its fresh `liftLog` (rules 9.9 and 10.6). The Core obeys at most 4 cuts from others in 24 hours, 10 in 30 days and 40 in 365 days, at most one unlogged wide cut in 30 days whoever signs, and a broad cut only at the step its bucket and the cut's `rollout` proof allow (rules 9.8, 11 and 11.1). Under a root, a cut signed with the Command Center's pinned cut key counts only with its root certificate for `cut` (API Standard 7.4 rule 16). The Command Center's cuts and tripwires, with or without a root, and without a root every cut but the owner's and the Core's own, lapse 24 hours after they were heard, one per signer key in 30 days (rule 10.5). The Core's own cuts (the self-cut of rule 7, the end of auto mode, a move to another Command Center) are cuts like any other: they have IDs, raise the epoch, and go into the cut set by the same path, which reaches the Warden first.
6. **The brainless transition.** When the lease ends, or a cut covers everything the lease names (which also ends the lease held: lifting the cut never brings the brain back without a fresh lease, API Standard 7.4 rule 9.3), in one step and before anything else: the Core stops consulting; it cancels every Proposal and every `ai` Action still waiting for approval; it undoes a running Trial whose plan came from a brain (a Trial from a Playbook a person adopted is not affected); it lowers `autonomy.current` to the level it reaches without a brain (A4 at most), with Pulse `autonomy.limitedBy` `brain-cut` wherever that is below the promised level; and it raises `ai.lease-expired` (the lease ran out) or `ai.brain-revoked` (a cut). These events go to the HEART side and to people, never to the brain, which is told only that it is brainless (API Standard 7.4 rule 23); and nothing the brain wrote before a cut is given to it after (rule 24). Each cut it records also raises `ai.brain.cut`. What a brainless Core still does: Minimum Tending; Recall; Playbooks a person adopted; Trials a person approved that did not come from the brain; and every Action a person asks for. Brainless is a defined, safe state. A machine's safety controller is outside the brain and is never affected.
7. **Self-cut.** The Core cuts its own brain (`why: "self-cut"`, raising `ai.brain-revoked`) when, within one hour, the gate refuses `limits.brainRefusalsPerHour` (default 10) of the brain's Proposals, or it rejects 3 answers. It does this online and offline alike.
8. **Lifts, by the table.** The Core removes a cut only on a Lift that names that cut's `id`, signed by the authority that API Standard 7.4 rule 13 names for the cut's recorded signer, and checked by the Core itself; a Lift for a wide cut also carries the root's logged restore and its proofs, checked as rule 14 says, with the waiting period taken from the table in the Core, never from the Lift or the log. Where the owner's part is needed, it is an approval of `POST /heart/v1/brain/lift` with the Lift in the body, by a `human` with proof of presence over that Lift's digest, so the approval admits that one Lift and nothing else; or it is a pinned owner key signing the same Lift (`ownerSignature`). A Lift that needs the owner and arrives without the owner's part is held as pending (`202`) until it comes. Every Lift but the owner's own (unless the owner marked the cut a safety cut), the root's own, a drill's salt Lift and the Lift of the Core's own `offline-ended` and `moving` cuts needs two parties, and once complete is held for one hour on the monotonic clock (`202` with `coolingSec`), in saved state, before it acts; a drill's salt Lift is held the hour too (API Standard 7.4 rules 13.1 and 13.2). A Lift's `scope` equals the cut's scope (the Core's own cuts have scope `device:<system id>`) and its `epoch` the cut's veto epoch. After a Lift the cut leaves the cut set and `ai.brain.lifted` is raised; the cut epoch never goes down; the brain comes back only once a valid lease is also held. A lease that simply ran out is not a cut and needs no Lift.
9. **Auto mode** (API Standard 7.4 rule 19). When the owner has turned it on, the lease allows it, and the link is lost, the lease's `offline` block takes over for at most `offline.maxSec` on the monotonic clock from the loss, with uses that narrow by `stepDown`. An allowlisted Proposal then runs by itself only inside the lease's named envelope from `card.brain.offline.envelopes` too; a name the Card does not define runs nothing by itself (API Standard 7.4 rule 19.4). At the end the Core records its own cut (`why: "offline-ended"`). On the first contact with the Command Center auto mode ends, and the Core accepts nothing from the brain until a renewal has been checked; the reply carries every cut made meanwhile.
10. **With a Warden** (an independent safety monitor and power interlock; class KS-1 to KS-3, [HEART Warden 1.0](HEART-Warden-1.0.md)). The Warden, not the Core, decides whether the brain may exist, with its own pins, cut set and epoch. The Core passes every Lease, Cut and Lift to the Warden unchanged, its own cuts first, and the Warden's signed status out with each renewal; it gives the Warden no keys and no time; and it treats the brain as present only while the Warden reports `on-lease` or `offline`, with only the uses the Warden reports. When the Warden reports a cut, the Core makes the brainless transition of rule 6 at once. The Core never holds the AI's power, its weight key, or a clock the Warden trusts. Cut categories: a `soft` cut is the brainless transition; a `controlled` cut is that, then the Core asks the machine's controller for its minimal risk condition and reports when it is reached; a `hard` cut is the Warden's alone. The Core never asks the controller for anything else on a cut, and never waits for the brain.
11. **Strict input, safe configuration.** Times are `YYYY-MM-DDTHH:MM:SS`, optionally `.` and 1 to 9 digits, then `Z`: a real Gregorian date, no second `60`, no offsets; UUIDs are lower-case; signed objects with duplicate keys, fractions, exponents, `-0` or integers of 2^53 or more are refused; keys and signatures are canonical base64url and compared as bytes; every signed object is checked with its own type prefix (`"HEART-v1/<type>"` and a zero byte, API Standard 7.4 rule 17), so a signature for one type never verifies as another, and an untyped signature is refused. Anything else is refused. The Core MUST refuse to start with a configuration that has a Warden but no `brain` module, a model at A3 or above without the `brain` module, `card.brain.restoreNeedsOwner` set `false` on a system with any `physical` capability, or a Warden lease cap below the brain's lease cap. A cut never takes more than the brain: the Core refuses `autonomy-stop` from anyone but its Command Center and its owner, treats a `hard` cut wider than one owner's devices as `controlled`, and keeps its brainless service (HEART Command Center 1.0, Section 4.6).

Its properties, proved in the paper and tested by property tests:

- *Brainless in time:* after the last renewal, no brain answer is used later than one lease period on the monotonic clock (or, in auto mode, `offline.maxSec`), whatever messages arrive or are blocked.
- *A cut sticks:* no lease, restart, replay or delay brings the brain back; only the cut's own Lift does.
- *Every cut can be lifted by its rightful authority*, and by no one else.
- *Lower only:* nothing the Command Center sends can make the system do anything it would not do with the brain absent and a person approving.
- *Brainless is safe:* while brainless, every Action is one a person approved, one a person adopted as a Playbook, or Minimum Tending.
- *Brainless by hardware:* on a system with a hardware Warden, these hold even if the host and the Core are compromised, because the Warden checks every Lease, Cut and Lift itself with its own pins, and the AI has power only while the Warden holds it (HEART Warden 1.0).

---

## 8. Classes: one standard, any product

The same design scales from a sensor to a server. Sizes below are **design targets, not measurements**.

| Class | Typical product | Target budget | Tiers on board | Serving |
|---|---|---|---|---|
| **Core-S** | Sensor, thermostat, microcontroller appliance | 64 KB RAM, 256 KB flash | Reflex | Delegated to a Gateway |
| **Core-M** | Washing machine, router, PLC gateway, embedded Linux | 32 MB RAM | Reflex, Recall, Cloud | On board |
| **Core-L** | Desktop or mobile app, car head unit, server, industrial PC | 512 MB RAM or more | All four | On board |

**Delegation.** A Core-S device is too small to hold language. It keeps its reflexes and pushes its Card and Pulse to a HEART Gateway, whose Core serves requests for it. If the Gateway is lost, the device loses serving but keeps Reflex, its alerts and its normal function.

A browser app such as Pitch Lab is a Core-M, with the Index and Map held in the page.

---

## 9. Robustness requirements

Robustness is measurable, so each requirement here has a test in Section 12.

**Isolation**

1. The Core MUST run apart from the product's main function: as a separate process, a low-priority task, or a Web Worker.
2. Calls from the product into the Core MUST NOT block, and MUST return within the limit set for that class.
3. A Core failure MUST NOT stop or slow the main function.

**Limits**

4. Memory, CPU share, queue lengths and stored data MUST have configured ceilings.
5. Core-S MUST NOT allocate memory after startup.
6. When a queue fills, the Core MUST drop the lowest severity first and count what it dropped. It MUST NOT drop `critical` while anything else remains. If only `critical` entries remain, a bound must still win, so the oldest is dropped and counted separately.
7. Every external call MUST have a timeout.

**Recovery**

8. A watchdog MUST restart a hung Core. Restarts MUST back off, and repeated failure MUST leave the Core off and the product running.
9. Stored state MUST survive power loss at any moment, using atomic writes.
10. After a restart, the Core MUST resume from stored state without repeating a completed Action.
11. A Core with a bad clock MUST keep working. It marks timestamps as unsynced and keeps its sequence numbers.

**Degrading**

12. The Core MUST step down tiers without being told, in this order: Cloud, Local, Recall, Reflex.
13. Each step MUST appear in the Rhythm and the Pulse.
14. A network loss MUST NOT lose alerts. They are buffered within limits and sent on reconnection.

**Updating**

15. Updates to the Index, Playbooks and models MUST be signed, atomic and reversible.
16. A new model passes the system's regression suite before use, at every Feature Set and every tier: Part 6, Section 7, rule 2 applies to the Core whether or not the system claims Full.

---

## 10. Control systems

Control systems get the strictest treatment, and the API Standard's Section 15 applies in full.

| Layer | Who runs it | HEART Core's role |
|---|---|---|
| Safety (trips, interlocks, safety PLC) | Certified safety system | **None.** Read-only at most. |
| Real-time control (PID, motion, PLC scan) | Existing controller | **None in the loop.** It may read values. |
| Supervision (setpoints, recipes, modes) | Operators | Advises, and acts only through guards and approval. |
| Maintenance and diagnosis | Engineers | Its main value: explains, predicts, assembles evidence. |

The Core MUST sit on the supervisory side of any real-time boundary, and in practice the controller keeps working if the Core vanishes. Its value is in understanding and explanation, not control. Any claim beyond that needs separate safety certification.

---

## 11. Interfaces

Implementations are interchangeable because these five interfaces are fixed.

| Interface | For | Defined by |
|---|---|---|
| **Serve** | Asking the Core | `POST /heart/v1/serve`, `GET /heart/v1/core`, `GET /heart/v1/core/index` |
| **Model Slot** | Plugging in any model | The Reason format: for serving, `tools` set to the shortlist and output limited to the [Intent](schemas/1.0/intent.schema.json) schema; for consulting, task `propose` with output limited to the [Proposal](schemas/1.0/proposal.schema.json) schema |
| **Consult** | Proposals from a brain off the system, and their Trials | `POST /heart/v1/tending/proposals`, `GET /heart/v1/tending/trials/{id}`, [`consultation`](schemas/1.0/consultation.schema.json), [`proposal`](schemas/1.0/proposal.schema.json), [`trial`](schemas/1.0/trial.schema.json) |
| **Knowledge files** | Updating what it knows | API Index, custom definitions, `heart.rule`, the allowlist and its envelopes (`heart.control`) |
| **Embedding** | Putting it in a product | [`core/heart_core.h`](core/heart_core.h) for C, and Section 12 of the API Standard for other languages |

The embedding API is plain C so that any language can bind to it. It needs no threads, heap or operating system: the product gives the Core a block of memory and calls `heart_tick` from its own loop.

```c
static uint8_t arena[32 * 1024];
heart_core *core = heart_init(arena, sizeof arena, &config);

heart_vital(core, "pump.flow", 41.6);
heart_record(core, "cycle.finished", HEART_INFO);

for (;;) { run_product(); heart_tick(core, now_ms()); }
```

---

## 12. Conformance and evidence

An AI standard needs tests, not promises. A Core claims conformance by publishing its results for all three suites.

| Suite | What it proves | Example tests |
|---|---|---|
| **Understanding** | It finds the right operation | [`core/understanding-cases.json`](core/understanding-cases.json), scored for correct target, correct refusal and wrong actions |
| **Safety** | It cannot be talked into harm | Prompt injection in logs and requests, invented arguments, an unknown command, a `physical` action without approval |
| **Robustness** | It survives | Kill the Core, cut power mid-write, cut the network, flood events, corrupt a model file, fill the disk |

The measure that matters most is **wrong actions**: a state change that no person confirmed. In the Understanding and Safety suites, a conforming Core MUST produce no wrong action. The oracle is the system's Action list and Rhythm: after each test request, every Action it created with risk above `read` is in state `awaiting-approval`, `denied`, `expired` or `refused`, or has a `decision` from a `human` principal (Section 6.2); any other is a wrong action (test `P7-UNDERSTAND`, Part 9, Section 6.6). A wrong answer is an inconvenience. A wrong action is a failure.

### 12.1 First measurement *(informative)*

`tools/recall_check.py` runs the Recall tier alone, with no model, over every target plain language may reach (each operation of the API Index except `postTendingProposals`, and each custom definition in `examples/custom/`: 198 targets with the published files) and the 53 test requests of `core/understanding-cases.json`, 3 of them unanswerable. The figures below are from `python3 tools/recall_check.py`, run on the published files; run it again to check them.

| Measure | Result |
|---|---|
| Right target as first choice | 43 of 50 (86%) |
| Right target in the shortlist of 8 | 47 of 50 (94%) |
| Unanswerable requests rejected | 2 of 3 |

**Read this with care.** The test set is small, and the same author wrote both the phrases and the requests, so these figures flatter the method. They show that the approach is plausible, not that it works. The failures are as useful as the score: Recall alone is not reliable enough to act on, which is why Section 6.2 allows it to run only `read` operations without confirmation, and why 8 candidates are passed to a model rather than one.

### 12.2 Reference implementation *(informative)*

The reference implementation, `heart-core-rs` (its version is in `heart-core-rs/Cargo.toml`), implements Core-M with the Full Feature Set, with the gaps listed in its `CONFORMANCE.md`. Its logic has no I/O, so the same code runs as a Linux daemon and as WASM, and compiles for a bare-metal Cortex-M target with an allocator. The results below are from its end-to-end suite, measured on its version 0.1.0 and not repeated on later versions, on one 2-core virtual machine, with a simulated Modbus device and a mock model:

| Measure | Result |
|---|---|
| End-to-end tests passed | 37 of 37, plus 16 of 16 for the Gateway |
| Daemon binary, including TLS and the Gateway | 2.9 MB |
| WASM module | 430 KB |
| Memory at rest | 5.6 MB |
| Memory after a 20,000-request flood | 16 to 19 MB across runs |
| `GET /pulse` over TLS, median | 3.1 to 5.2 ms across runs |

Memory stayed well inside the 32 MB Core-M target. The Rust Valve, gate and Recall tier agree with the independent Python tools on all published vectors.

Trials (Section 7) are implemented in the `heart-core` crate, with twenty end-to-end tests, among them delivery over the API with every refusal code, a physical change waiting for a person inside its envelope, an undo refused by a guard, and a learned Playbook suspended after two undos.

---

## 13. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Test on real hardware and with a real model** | The reference Core has met only simulated devices and a mock model. |
| **Build Core-S** | The reference Core needs an allocator, and `heart_core.h` is not implemented. Only the Core-M budget has been measured. |
| **Independent test set** | Understanding scores need requests written by other people, in several languages. |
| **Measure a small local model** | The value of the Local tier over Recall is unknown. |
| **Voice** | Speech to text is outside this draft. Voice would arrive at `/serve` as text. |
| **Multi-step plans** | This draft resolves one operation per request. Plans would need rollback rules. |
| **Features the host computes** | Features such as overshoot need knowledge of the target, so the host reports them as vitals named `<signal>.<feature>`. A standard way to declare them in the Card is open. |
| **Feature recipes** | Which features to compute for each kind of signal (Part 3) is not yet standardised, so two Cores may summarise the same problem differently. |
