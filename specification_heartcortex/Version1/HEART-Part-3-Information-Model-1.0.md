# HEART-CORTEX Part 3: Information Model

**What a HEART tells you, and in what shape**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md), for the words used here.
**Track:** Track 1: "In one minute", Sections 2, 3.1, 3.2, 3.4, 4, 5.1 to 5.4, 5.6, 5.7, 7 and 9. Track 2 adds 3.3, 3.7, 5.8, 8, 10, 11 and 14 rules 1 to 9. Track 3 adds 3.5, 3.6, 6 and the rest of Section 14. Sections 5.5, 12 and 13 are reference.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 1, 5.5 and 13 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

Every HEART says things about itself using **seven main messages**, each with its own `type`. The Card also lists **Capabilities**: what you can ask the system to do.

| Message | In one sentence |
|---|---|
| **Card** | Who I am, and what I can do (my Capabilities). |
| **Pulse** | How I am right now. |
| **Rhythm** | What has happened, in order. |
| **Arrhythmia** | Something is wrong. Here is what, and why. |
| **Action** | Something I am doing, or did, and who allowed it. |
| **Receipt** | Proof of what data I sent, and to whom. |
| **Evolution** | Which AI model I use, and how new ones tested. |

Every message travels in the **same envelope**, and uses the **same shared word lists**. For example, health is always one of `healthy`, `degraded`, `failing` or `unknown`.

Problems are named with **fault codes** from one shared list, such as `storage.full` or `sensors.drift`. A fault code means the same thing on every product, the way OBD-II code P0300 means "engine misfire" on every car. Outside messages it is written `HEART storage.full`, and each standard code also has a short number, such as `H-04002`.

This part describes **what** is said. It does not say how messages travel (that is Part 4), so the same information can be carried by HTTP, MQTT or, later, industrial standards such as OPC UA.

---

## 1. What an "information model" is *(informative)*

An **information model** says which messages exist (Card, Pulse, Arrhythmia and so on), which fields each has and which are required, and what each field may hold. It does **not** say how messages are delivered; that is Part 4. So a tiny sensor and a cloud server send the same messages over completely different transports.

### Where the exact definitions live

This part explains the model in words. The exact, machine-checkable definitions are the JSON Schema files in [`schemas/1.0/`](schemas/1.0/), with one example of each message in [`examples/`](examples/). If this part and a schema disagree, that is a mistake in the standard, and should be reported.

---

## 2. The envelope

Every message a HEART sends about itself goes inside the same **envelope**. Like the outside of a parcel, the envelope says who it is from, what is inside and when it was sent. The message itself sits inside, in `data`.

The envelope is a **CloudEvents 1.0** event in structured JSON mode, served as `application/cloudevents+json`, so existing CloudEvents tools route HEART messages unchanged. Schema: [`envelope.schema.json`](schemas/1.0/envelope.schema.json).

```json
{
  "specversion": "1.0",
  "id": "c7f3a9e2-1b44-4d0e-9a51-2f6c8e1d7b90",
  "source": "/heart/com.example.cool-air.ac-controller/unit-12",
  "type": "heart.pulse",
  "time": "2026-11-08T10:00:00Z",
  "datacontenttype": "application/json",
  "heartversion": "1.0",
  "heartprivacy": "public",
  "data": {
    "system": { "id": "com.example.cool-air.ac-controller", "name": "CoolAir AC Controller", "version": "0.1.0" },
    "status": "healthy",
    "sequence": 90,
    "intervalSec": 60
  }
}
```

| Box | What it holds |
|---|---|
| `id` | Unique within `source` (a UUID is RECOMMENDED). A retry of a message keeps the same `id`, so duplicates can be spotted. |
| `source` | Which system sent it: `/heart/{systemId}` or `/heart/{systemId}/{instance}` (Section 9). |
| `type` | Which message is inside, such as `heart.pulse` (Section 3). |
| `time` | When it was produced, on the sender's clock, as an RFC 3339 timestamp (UTC RECOMMENDED). It is a label: a consumer MUST NOT judge freshness by it, only by when a message arrives (Section 3.2; API Standard 5.3). |
| `datacontenttype` | Always `application/json` in this version. |
| `heartversion` | Which version of HEART it follows: `1.{minor}`, such as `1.0`. |
| `heartprivacy` | The most private level of any box present, after filtering. |
| `heartredacted` | `true` if the Valve removed anything for this receiver. Omitted otherwise. |
| `hearttimesynced` | `false` when the sender's clock is not known to be synced (its time source has not confirmed it, or it was never set), so `time` is only a label. Omitted otherwise. A Core sets it from what its host reports about the clock (module `platform`). A Gateway MUST pass it on unchanged. |
| `heartreceiptsalt` | The salt of this transfer's Valve receipt (API Standard 4.5), base64url. Present only on a message carrying non-public data over a transport with no `Heart-Receipt-Salt` header: webhooks, MQTT, pushes to a Gateway. |
| `heartcardjws` | On a `heart.card` pushed to a Gateway (API Standard 9.3): an attached compact JWS (RFC 7515) of the exact `data` bytes, signed by the identity key, with the public key in the `jwk` header. |
| `heartkeyrotation` | On a `heart.card` pushed in the 7 days after a key rotation: the rotation statement (API Standard 10.1 rule 7). |
| `heartclaimconfirm` | On the `heart.card` that answers `POST /heart/v1/provisioning/claim/finish`: the system's key-confirmation tag, base64url (Section 14 rule 8.3). |
| `traceparent` | OPTIONAL W3C Trace Context value (the CloudEvents distributed tracing extension). |
| `data` | The message itself. |

`specversion` (`1.0`) and the boxes from `id` to `heartprivacy`, and `data`, are required. The others are present only as their row says.

Requests sent *to* a system, such as "invoke this capability", are not statements about the system, so over HTTP they are plain JSON bodies without the envelope. On message transports they travel in one (API Standard 9.5; Part 4).

---

## 3. The seven main messages

This section is the normative description of the seven core message types. Part 1, Section 5.8 gives the standard engineering term for each HEART name.

| Message | `type` | Answers | Schema |
|---|---|---|---|
| **Card** | `heart.card` | Who are you, and what can you do? | [`card`](schemas/1.0/card.schema.json) |
| **Pulse** | `heart.pulse` | How are you right now? | [`pulse`](schemas/1.0/pulse.schema.json) |
| **Rhythm event** | `heart.rhythm` | What happened? | [`rhythm`](schemas/1.0/rhythm.schema.json) |
| **Arrhythmia** | `heart.arrhythmia` | What is wrong, and why? | [`arrhythmia`](schemas/1.0/arrhythmia.schema.json) |
| **Action** | `heart.action` | What are you doing, and who allowed it? | [`action`](schemas/1.0/action.schema.json) |
| **Receipt** | `heart.receipt` | What data did you send, and to whom? | [`receipt`](schemas/1.0/receipt.schema.json) |
| **Evolution** | `heart.evolution` | Which AI model is pinned, and how did new ones test? | [`evolution`](schemas/1.0/evolution.schema.json) |

A **Capability** (Section 3.5) has no `type` of its own: it is a part of the Card, in `capabilities`. Evolution is part of the Full Feature Set ("AI model tracking", Section 7) and is described in Section 3.8.

There are also smaller messages for optional modules (Section 8): one message type per module resource, such as `heart.component`, `heart.property` and `heart.audit`, each with its schema in [`schemas/1.0/`](schemas/1.0/). The prefix `heart.` is reserved for the standard. A product MAY add its own message types, named with its own reversed domain name, such as `com.coolair.service-report` (Section 9).

In the tables below, a **bold** box name means the box is required.

### 3.1 Card: who I am

The Card is the system's device description (like a W3C WoT Thing Description). A consumer reads it first, and usually only once.

```json
{
  "system": { "id": "com.example.cool-air.ac-controller", "name": "CoolAir AC Controller",
              "version": "0.1.0", "owner": "Example Climate Ltd" },
  "featureSet": "full",
  "bindings": ["http-server", "unix-socket"],
  "pulse": { "intervalSec": 30 },
  "modules": ["control", "properties", "custom", "core"],
  "profiles": ["hvac"],
  "autonomy": { "level": 2, "higher": [ { "level": 4, "areas": ["connectivity", "storage"] } ] },
  "capabilities": [ { "name": "calibrate", "risk": "write", "...": "see Section 3.5" } ]
}
```

| Box | What it holds |
|---|---|
| **`system`** | `id` (unique name, Section 9), `name` (for people), `version`, and optionally `instance`, `alias` and `owner`. |
| **`featureSet`** | The system's Feature Set: `basic`, `connected` or `full` (Section 7). A reader that finds only `level` reads it as `featureSet`. |
| **`bindings`** | How the system can be reached, such as `http-server` or `mqtt` (Part 4). |
| **`pulse`** | `intervalSec`: how often a Pulse is sent. |
| `endpoints` | Addresses: the HEART API, a Gateway, and other standards the system also speaks (MCP, A2A, OpenTelemetry). |
| `modules` | Optional modules the system has (Section 8). |
| `profiles` | Product profiles it follows, such as `hvac` (Part 8). |
| `autonomy` | Its promised Autonomy Level and scope (Part 2). |
| `capabilities` | What it can be asked to do (Section 3.5). |
| `events` | Product-specific Rhythm events it may send. |
| `shares` | Who may read each kind of message: keys are message types without `heart.`, such as `pulse`, and values are `public`, `internal` or `private` ([Part 5](HEART-Part-5-Privacy-1.0.md); API Standard 4.3 rule 5). |
| `valve` | Privacy settings, including the most private level that may ever reach an AI model, and `classifications` that raise the level of further boxes, each written `<message>:<JSON Pointer>`, such as `rhythm:/attributes/recordingPath` ([Part 5](HEART-Part-5-Privacy-1.0.md); API Standard 4.2 and 4.4). |
| `ai` | Which ways of thinking it uses, and what it does offline. |
| `core` | Its HEART Core size class and ways of thinking ([Part 7](HEART-Core-Standard-1.0.md), Section 8). |
| `auth` | Where to log in (Part 4). |
| `identity` | The system's identity key, which signs the Card (Part 4). |
| `heartVersion` | Version of the HEART implementation it runs. |
| `template` | The HEART template it was built from, if any. |
| `limits` | Size limits, for small devices. |
| `labels` | Owner's tags, used to pick groups of systems. |
| `ext` | The product's own extra information (Section 10). |

The Card is shown **filtered**. An anonymous caller sees only the public parts. A capability is shown only to callers allowed to use it.

### 3.2 Pulse: how I am

The Pulse is the health report (a heartbeat message), sent at a regular interval or read on demand. Its first job is to say "I'm alive". Its second is to say how the system is.

| Box | Who can see it | What it holds |
|---|---|---|
| **`system`** | Anyone | Which system |
| **`status`** | Anyone | `healthy`, `degraded`, `failing` or `unknown` (Section 4) |
| **`sequence`** | Anyone | A counter that goes up by one with each Pulse, so a missed one can be spotted |
| **`intervalSec`** | Anyone | Seconds until the next Pulse |
| **`sleepSec`** | Anyone | A planned silence: no Pulse may come for up to this many seconds, as when it sleeps. Present only then |
| `reconnaissance` | Owner's side | Current `state`, the last event, and the **Vitals**: uptime, error rate, response time, CPU and memory use |
| `ai` | Owner's side | How it is thinking right now (`rules-only`, `local` or `cloud`), which model, and today's calls and cost against the budget |
| `tending` | Owner's side | How many problems are open, the last action taken, and `mutedUntil` while a mute is in force (Section 14 rule 22) |
| `autonomy` | Owner's side | `current`: its Autonomy Level right now (0 to 5), and `limitedBy`: why it is lower than promised, if it is: `stopped`, `no-model`, `no-network`, `budget`, `degraded` or `brain-cut` (Part 2). Always present at Full. |
| `evolving` | Owner's side | HEART version, and when its AI model last changed |

So anyone can learn whether a system is healthy, and only the owner's side learns the details.

**Vitals (health metrics) are a summary.** Detailed measurements belong in a monitoring standard such as OpenTelemetry, not in the Pulse.

**Flatline** (loss of heartbeat, a liveness timeout): a consumer that has heard no Pulse for three intervals, counted on its own clock from when the newest Pulse arrived, treats the system as `unknown`. The rules, including sleeping systems and Gateways, are [Part 4, Section 4.8](HEART-Part-4-Connections-1.0.md).

### 3.3 Rhythm: what happened

The Rhythm is the system's event log: a list of events, oldest first. Each event is one thing that happened.

| Box | What it holds |
|---|---|
| **`sequence`** | Its position in the history. Always increases. |
| **`name`** | What happened, as lower-case words (letters, digits, `-` or `_`) joined by dots, such as `component.restarted` |
| **`category`** | Which family the event belongs to (below) |
| `severity` | How important it is: `info`, `warning`, `error` or `critical` |
| `component` | Which part of the system it concerns |
| `summary` | A short sentence for people |
| `attributes` | Details. Private by default. |

| Category | Covers |
|---|---|
| `system` | Start, stop, version changes |
| `state` | Changes of state or status |
| `component` | A part starting, stopping or failing |
| `ai` | Calls to AI models |
| `tending` | Problems noticed and actions taken |
| `evolving` | AI models adopted or rejected |
| `valve` | Data released or blocked |
| `circulation` | Messages to and from other systems (system-to-system messaging) |
| `security` | Logins, permissions, suspicious activity |
| `domain` | The product's own events, such as `wash.finished` |

The event names starting with `system.`, `state.`, `component.`, `ai.`, `tending.`, `evolving.`, `valve.`, `circulation.` and `security.` are reserved for the standard. Product events use any other name and the category `domain`.

The standard **event types** (the values of `name` reserved for the standard) are listed in Section 5.8. An event type says that something happened. It is not a fault code.

If old history has been deleted to save space, the page of history that reaches the deleted part MUST carry `gap: true` (Part 4, Section 4.4), so nobody mistakes a gap for "nothing happened".

### 3.4 Arrhythmia: something is wrong

An Arrhythmia is an alarm, in the sense of ISA-18.2 and IEC 62682. It is the most important message, because it carries the system's own view of what is wrong.

It answers three questions:

1. **What is wrong?** The fault `code`, for example `actuators.short-cycling`.
2. **Why?** The `cause`, with its own fault code where known, for example `sensors.drift`.
3. **What is being done?** Its `status`, and any `actions`.

```json
{
  "id": "5b1e0c9a-7d2f-4b8e-9c31-0a6f2e4d8b17",
  "code": "actuators.short-cycling",
  "severity": "warning",
  "status": "open",
  "detectedAt": "2026-11-08T09:58:00Z",
  "component": "compressor",
  "summary": "Compressor short cycling",
  "explanation": "The compressor is starting and stopping too often (12 times in the last hour). Cooling may be weak. Your installer has been told.",
  "cause": {
    "code": "sensors.drift",
    "component": "room-sensor",
    "text": "The room sensor reads 3 °C higher than the return-air sensor.",
    "confidence": "medium"
  },
  "evidence": [4012, 4013, 4019]
}
```

| Box | What it holds |
|---|---|
| **`id`** | A unique ID for this alert |
| **`code`** | What is wrong: a standard fault code, a profile code or a product code, written bare (Sections 5.3 and 5.6). Never an event type. |
| **`severity`** | `info`, `warning`, `error` or `critical` |
| **`status`** | Where the alert is in its life (below) |
| **`detectedAt`** | When it was first noticed |
| `resolvedAt` | When it was fixed |
| `component` | Which part has the problem |
| `summary` | A few words for a list of alerts |
| `explanation` | Plain language: what happened and what it means for the user. Required for Autonomy Level A1 (Part 2). |
| `cause` | Why it happened: a fault `code` if one fits, the `component`, a plain-language `text`, and a `confidence` of `low`, `medium` or `high`. Required for A2. If the cause is not known, `text` says so and `code` is left out. |
| `evidence` | The Rhythm events that led to this alert, so a person can check |
| `actions` | Actions taken or proposed for it |
| `escalation` | When and why a person was told |
| `acknowledgedAt`, `acknowledgedBy` | When, and by whom, a person first acknowledged it |
| `silencedUntil` | Until this time, the alert and repeats of its code are raised and listed but not notified (API Standard 5.1). Set by a silence or by a mute (Section 14 rule 22) |

**What is seen, and why.** One problem often causes another. In the example, the compressor problem (`code`) is caused by a sensor problem (`cause.code`). Both come from the same list of fault codes. This is how a HEART tells you not only "something is wrong", but "this is the real reason".

An alert moves through these states:

```
open ──► acknowledged ──► tending ──► resolved
  │            │             │           ▲
  │            ▼             │           │
  └──────► escalated ◄───────┘           │
               └─────────────────────────┘
```

Any state may also move straight to `resolved` when the problem goes away by itself. A person acknowledges, resolves or silences an alert with `PATCH /arrhythmias/{id}` (API Standard 5.1); `acknowledged` is reached only from `open`. An escalated alert is resolved by the person it was handed to, or by the HEART once the problem is gone.

| Status | Meaning |
|---|---|
| `open` | Noticed. Nobody has responded yet. |
| `acknowledged` | A person has seen it. |
| `tending` | The HEART is working on it. |
| `escalated` | Handed to a person: **Escalate** in [Part 1, Section 5.3](HEART-Part-1-Basics-1.0.md). |
| `resolved` | Fixed. |

### 3.5 Capability: what you can ask me to do

A capability is something the system can be asked to do. Its boxes are a **superset of an MCP tool**, so any capability can also be offered to AI assistants as an MCP tool without changes.

```json
{
  "name": "calibrate",
  "title": "Calibrate a sensor",
  "description": "Recalibrates one temperature sensor against the reference sensor. Takes about 2 minutes.",
  "inputSchema": { "type": "object", "required": ["sensor"], "properties": { "sensor": { "type": "string" } } },
  "risk": "write",
  "physical": false,
  "reversible": true,
  "idempotent": true,
  "privacy": "internal",
  "callers": ["human", "rule", "ai"],
  "kind": "standard"
}
```

| Box | What it holds |
|---|---|
| **`name`** | A short name of up to 128 letters, digits, `_`, `.` or `-`. Use a standard name where one exists (Section 6). |
| `title` | A short title for people |
| **`description`** | What it does, for people and for AI models deciding what to call |
| **`inputSchema`** | The shape of what goes in (JSON Schema). Use `{"type": "object"}` with no properties when it takes nothing. |
| `outputSchema` | The shape of what comes out (JSON Schema) |
| **`risk`** | `read`, `write`, `destructive` or `hazardous` (Part 1, Section 5.4) |
| `physical` | `true` if it moves, heats, powers or switches something in the real world |
| `reversible` | Whether it can be undone |
| `idempotent` | Whether doing it twice has the same effect as doing it once |
| **`privacy`** | How private its results are: `public`, `internal` or `private`. A caller MUST have at least this clearance to see or invoke it. |
| `callers` | Who may start it: `human`, `peer`, `ai`, `rule`. The default is `human` only. |
| `kind` | `standard` (a standard name), `product` (the product's own, the default) or `custom` (from a custom definition, Part 8) |
| `guards` | Checks made just before it runs: `whenStates`, `whenStatus`, `requiresMaintenance`, `minIntervalSec`, `maxPerHour` and `interlocks` (API Standard 14.4). Each interlock is a check: a `signal` (a Signal Table signal or a property of this system), an operator and a number, read from the device at that moment. A boolean reads as 1 or 0. An interlock that cannot be read counts as failed. |

### 3.6 Action: what I am doing

When anyone asks for a capability, the system creates an **Action**. The Action records the whole story: who asked, who approved, what happened.

| Box | What it holds |
|---|---|
| **`id`** | A unique ID (a UUID). The client may choose it, as `actionId` in its request, so it can compute the `digest` in advance (API Standard 6.3). |
| **`capability`** or **`operation`** | What is being done: a capability name, or for any other API operation `operation` written `"METHOD /path"`, such as `"PUT /heart/v1/tending/autonomy"`. Exactly one of the two. |
| **`status`** | Where it is in its life (below) |
| **`risk`** | `read`, `write`, `destructive` or `hazardous`: the risk the gate applied, which may be higher than the capability's own (API Standard 6.3) |
| **`createdAt`** | When it was requested |
| `expiresAt` | When it expires if still awaiting approval |
| `digest` | SHA-256 fingerprint of what is being approved: system, `id`, capability or operation, arguments and `physical` (API Standard 6.3). It cannot change once approval is asked for. |
| `arguments` | The inputs. Private. |
| `initiator` | Who started it: `kind` is `human`, `peer`, `ai` or `rule` (a Playbook). For an AI, `onBehalfOf` says whose authority it is using. |
| `decision` | Approve, deny or cancel, when, by whom, and how presence was proved (`webauthn`, `ciba`, `device-button`, `remote-site` or `fleet`; Part 6, Section 3) |
| `approvedBy` | For a later step or the undo of a Trial: the first Action of that Trial, whose approval covered the whole plan (Core Standard) |
| `arrhythmiaId` | The alert it is fixing, if any |
| `explanation` | Plain language: what it does and why |
| `physical` | Whether it affects the real world |
| `dryRun` | `true` if it only reports what *would* happen |
| `progress`, `result`, `error` | How it is going, and how it ended |
| `cancellable` | Whether a cancel can still take effect |
| `nextReachableAt` | For shutdown, sleep and restarts: when the system expects to answer again |

```
awaiting-approval ──► approved ──► running ──► succeeded
        │                │            │     └─► failed
        ├──► denied      │            └──► cancelling ──► cancelled
        ├──► expired     └──► refused
        └──► cancelled
```

`denied`: a person said no. `refused`: the system said no (a guard, a precondition or the autonomy mode). `cancelling`: a cancel takes effect at the next safe point; see API Standard 6.3, rule 5.

A `hazardous` Action is **`armed`** instead of `approved` (Part 6, Section 3.6 rule 6): approval, or a person's own request with proof of presence, arms it until `armedUntil`; firing it in time with fresh proof makes it `running`; after the window it ends `expired`, and `cancel` ends it `cancelled`. A pre-approved mission step is not armed (Section 14 rule 26.9).

An Action that needs no approval starts at `running`. The rules for who must approve what are in Part 6.

### 3.7 Receipt: what data I sent

In the Connected and Full Feature Sets, whenever non-public data leaves the system, to an AI provider, a Gateway or another system, the HEART writes a **Receipt** (a data-egress audit record), and also when such a transfer is blocked. It records who received the data, why, how private it was, how many bytes were sent, and a **salted commitment** to exactly what was sent: SHA-256 over a fresh random salt followed by the payload. The salt goes to the recipient, never into the Receipt, so nobody can guess short values back from it. A Receipt never contains the data itself.

The normative rules for Receipts are in [Part 5](HEART-Part-5-Privacy-1.0.md), which points to API Standard Section 4.5.

### 3.8 Evolution: which model I trust

In the Full Feature Set, `GET /heart/v1/evolution` answers an **Evolution** message (a model registry entry: `heart.evolution`, schema [`evolution`](schemas/1.0/evolution.schema.json)): the AI model pinned for each purpose (`pins`), the candidates under test (`candidates`) and their regression results. The rules for changing a model are in Part 6, Section 7, and API Standard Section 11.

---

## 4. Shared word lists

Many boxes accept only words from a fixed list. That is what lets a program understand any HEART without guessing.

| List | Words |
|---|---|
| **Status** | `healthy`, `degraded`, `failing`, `unknown` |
| **Severity** | `info`, `warning`, `error`, `critical` |
| **Risk** | `read`, `write`, `destructive`, `hazardous` |
| **Privacy level** | `public`, `internal`, `private`, `never-share` |
| **Confidence** | `low` (a guess worth checking), `medium` (likely), `high` (well supported by the evidence given) |
| **Initiator** | `human`, `peer`, `ai`, `rule` |
| **Arrhythmia status** | `open`, `acknowledged`, `tending`, `escalated`, `resolved` |
| **Action status** | `awaiting-approval`, `approved`, `armed`, `running`, `cancelling`, `succeeded`, `failed`, `denied`, `refused`, `cancelled`, `expired` |
| **Component kind** | `service`, `process`, `sensor`, `actuator`, `board`, `module`, `library`, `store`, `network`, `other` |
| **Rhythm category** | Section 3.3 |
| **Area** | Section 5.2 |
| **Units** | UCUM codes, the standard list of units of measure, such as `Cel` for degrees Celsius |

The four statuses mean exactly this:

| Status | Meaning | Air-conditioner example |
|---|---|---|
| `healthy` | Working normally | Cooling as expected |
| `degraded` | Working, but less well | Cooling, but weakly |
| `failing` | Cannot do its main job | Not cooling at all |
| `unknown` | Cannot tell yet | Just switched on, or no Pulse for a while |

---

## 5. Fault codes

### 5.1 Why fault codes

A message like *"error 0x3F"* means nothing outside one company. A message like *"something is wrong"* means nothing to a program. A **fault code** fixes both. It is a short, readable name for one specific problem, with **one fixed meaning on every product**.

A building dashboard watching 500 different devices can then count every `storage.full` across all of them, without knowing any of the brands.

HEART fault codes are **words, not numbers**. `sensors.drift` is easier to read and remember than `S0402`, and still easy for programs. For a small screen, a blinking light or a phone call, each standard code also has a short fixed number, its **H-number**, such as `H-08005` for `sensors.drift` (Section 5.7). The name stays the main form.

### 5.2 How a code is built

A fault code has two parts, separated by a dot:

```
     sensors . drift
     ───┬───   ──┬──
      area    problem
```

The **area** is where the problem is. The areas are the same as in Part 2, plus `system` for the whole system:

| Area | Number | Covers |
|---|---|---|
| `system` | 01 | The whole system |
| `power` | 02 | Supply, battery, charging |
| `connectivity` | 03 | Network and links to other systems |
| `storage` | 04 | Disk, memory cards, databases |
| `performance` | 05 | Speed, load, heat |
| `software` | 06 | Crashes, versions, updates, settings |
| `ai` | 07 | AI providers, models, budgets |
| `sensors` | 08 | Readings and calibration |
| `actuators` | 09 | Motors, valves, heaters, compressors |
| `data` | 10 | Data quality, sync, backups |
| `security` | 11 | Logins, certificates, tampering |

The **number** is the first part of the H-number of every code in that area (Section 5.7). A new area takes the next free number, 12 to 99.

The **problem** is one or more lower-case words joined by hyphens, such as `nearly-full`.

### 5.3 Three kinds of code

| Kind | Looks like | Who defines it | Example |
|---|---|---|---|
| **Standard** | `area.problem` | This standard (Section 5.4) | `storage.full` |
| **Profile** | `profile.problem` | A product profile (Part 8) | `hvac.refrigerant-low` |
| **Product** | reversed domain name, then the problem | The product's maker | `com.coolair.filter-clogged` |

Rules:

1. When the meaning given for a standard code in Section 5.4 describes the fault, a system MUST use that code, not a code of its own.
2. If none fits, it SHOULD use a **profile** code, and only then a **product** code.
3. Product codes MUST start with a domain the maker owns, so two makers never clash.
4. A product code SHOULD be described in the Card's `events`, with a sentence saying what it means.
5. Only standard codes have an H-number (Section 5.7). Profile and product codes have none: they are always written by name.

### 5.4 The standard fault codes

This is the starting list. It will grow through the registry process (Section 11). Each code has its H-number beside it (Section 5.7). These codes are all faults: things that are wrong. Things that simply happen, such as a start or a restart, are event types (Section 5.8).

A page for each code, with its likely causes, how to fix or prevent it, and what a HEART does by itself, is at `https://heartcortex.ai/faults/<code>`, such as [`/faults/storage.full`](https://heartcortex.ai/faults/storage.full). The same facts are in one machine-readable file, [`fault-codes/1.0/fault-codes.json`](fault-codes/1.0/fault-codes.json), checked against the tables below by `tools/validate.py`.

**`system`: the whole system**

| Code | H-number | Meaning |
|---|---|---|
| `system.main-function-lost` | H-01001 | The system cannot do its main job. Every HEART MUST be able to detect this (Part 2, A1). |
| `system.main-function-degraded` | H-01002 | The main job works, but less well than normal. |
| `system.flatline` | H-01003 | No Pulse for three intervals. Raised by whoever is watching, not by the system itself. |
| `system.unexpected-restart` | H-01004 | The system restarted without being asked to. |
| `system.heart-unwell` | H-01005 | The HEART itself has a problem. The product may be fine. |
| `system.undo-failed` | H-01006 | A change the HEART made could not be undone, so the system is left changed (HEART Core, Section 7.5). A person must look. |
| `system.mission-failed` | H-01007 | A mission ended without finishing: a step failed, its time ran out, or it was aborted (API Standard 13.2 rule 26). |
| `system.zone-breach` | H-01008 | The machine is somewhere its zones do not allow (API Standard 13.2 rule 27.2). |
| `system.redundancy-switched` | H-01009 | A unit failed and the machine switched to its backup, so it now runs without a spare (API Standard 13.2 rule 27.6). |

**`power`**

| Code | H-number | Meaning |
|---|---|---|
| `power.supply-lost` | H-02001 | Main power is gone. Running on battery or backup, if any. |
| `power.supply-unstable` | H-02002 | Voltage or supply is outside the normal range. |
| `power.battery-low` | H-02003 | The battery needs charging soon. |
| `power.battery-failing` | H-02004 | The battery no longer holds charge as it should. |
| `power.budget-exceeded` | H-02005 | The machine draws more power than its budget allows. |
| `power.survival` | H-02006 | The machine entered survival mode to keep its essential functions alive. |

**`connectivity`**

| Code | H-number | Meaning |
|---|---|---|
| `connectivity.link-lost` | H-03001 | A network link is down. |
| `connectivity.link-unstable` | H-03002 | A link keeps dropping or is very slow. |
| `connectivity.dependency-unreachable` | H-03003 | An outside service or system it relies on cannot be reached. |
| `connectivity.clock-unsynced` | H-03004 | The clock cannot be checked against a time source. |
| `connectivity.control-lost` | H-03005 | A control lease ran out without a renewal, so the machine applied its link-loss policy (Part 6, Section 9.2). |

**`storage`**

| Code | H-number | Meaning |
|---|---|---|
| `storage.nearly-full` | H-04001 | Storage is almost full (the system states the threshold). |
| `storage.full` | H-04002 | Storage is full. Writing new data fails. |
| `storage.write-failed` | H-04003 | Data could not be written, for a reason other than being full. |
| `storage.wearing-out` | H-04004 | Storage hardware is near the end of its life. |
| `storage.corrupted` | H-04005 | Stored data or the file system is damaged. |

**`performance`**

| Code | H-number | Meaning |
|---|---|---|
| `performance.slow` | H-05001 | Responses take much longer than normal. |
| `performance.overloaded` | H-05002 | More work is arriving than can be handled. |
| `performance.backlog` | H-05003 | A queue of waiting work keeps growing. |
| `performance.memory-exhausted` | H-05004 | Memory is (nearly) used up. |
| `performance.too-hot` | H-05005 | The device is overheating and may slow itself down. |
| `performance.overshoot` | H-05006 | A controlled value goes past its target by more than the system's stated limit, such as a room getting colder than its setpoint. |

**`software`**

| Code | H-number | Meaning |
|---|---|---|
| `software.error-spike` | H-06001 | Errors are happening far more often than normal. |
| `software.crashed` | H-06002 | A program or component crashed. |
| `software.crash-loop` | H-06003 | A component keeps crashing and restarting. |
| `software.update-failed` | H-06004 | An update did not install. |
| `software.config-invalid` | H-06005 | Settings are wrong or contradict each other. |
| `software.version-mismatch` | H-06006 | Parts that must work together have incompatible versions. |

**`ai`**

| Code | H-number | Meaning |
|---|---|---|
| `ai.provider-unavailable` | H-07001 | The AI model or provider cannot be reached. |
| `ai.cost-spike` | H-07002 | AI spending is rising much faster than normal. |
| `ai.budget-near-limit` | H-07003 | AI spending has reached 80% of the budget. |
| `ai.budget-exceeded` | H-07004 | The AI budget is used up. AI calls are stopped. |
| `ai.model-drift` | H-07005 | The AI model's answers have changed in quality or behaviour. |
| `ai.output-rejected` | H-07006 | AI suggestions keep failing the HEART's checks. |
| `ai.lease-expired` | H-07007 | The brain lease ran out without a renewal, so the system is brainless (API Standard 7.4). |
| `ai.brain-revoked` | H-07008 | The brain was cut: by the Command Center, the owner, a cut authority, or the system itself. It stays cut until that cut's own Lift. |
| `ai.answer-rejected` | H-07009 | A brain answer was refused: unsigned, wrongly signed, for another request, outside the lease, or under a cut. |
| `ai.disagreement` | H-07010 | The brain's answer disagreed with the system's own checks on something safety-relevant. |

**`sensors`**

| Code | H-number | Meaning |
|---|---|---|
| `sensors.no-reading` | H-08001 | A sensor gives no value. |
| `sensors.out-of-range` | H-08002 | A reading is outside what is physically possible. |
| `sensors.stuck` | H-08003 | A reading has not changed when it should have. |
| `sensors.noisy` | H-08004 | Readings jump around far more than normal. |
| `sensors.drift` | H-08005 | A sensor has slowly moved away from the true value. |
| `sensors.disagree` | H-08006 | Two sensors that should agree do not. |
| `sensors.calibration-overdue` | H-08007 | A part is past the date by which it had to be calibrated again (`calibrationDueAt`). |
| `sensors.localization-lost` | H-08008 | The machine no longer knows reliably where it is. |

**`actuators`**

| Code | H-number | Meaning |
|---|---|---|
| `actuators.not-responding` | H-09001 | A motor, valve or similar part does not react to commands. |
| `actuators.position-mismatch` | H-09002 | It ended up somewhere other than where it was told to go. |
| `actuators.stalled` | H-09003 | It is blocked or cannot move. |
| `actuators.short-cycling` | H-09004 | It switches on and off far too often. |
| `actuators.overcurrent` | H-09005 | It is drawing more current than it should. |
| `actuators.motion-blocked` | H-09006 | The machine cannot reach its goal because its way is blocked. |

**`data`**

| Code | H-number | Meaning |
|---|---|---|
| `data.invalid` | H-10001 | Data fails its checks. |
| `data.missing` | H-10002 | Expected data has not arrived. |
| `data.out-of-sync` | H-10003 | Two copies of the same data disagree. |
| `data.backup-failed` | H-10004 | A backup did not complete. |
| `data.integrity-failed` | H-10005 | Data has been changed or damaged when it should not have been. |

**`security`**

| Code | H-number | Meaning |
|---|---|---|
| `security.login-failures` | H-11001 | Many failed login attempts. |
| `security.unexpected-access` | H-11002 | Access from an unknown place, or at an unusual time. |
| `security.certificate-expiring` | H-11003 | A security certificate expires soon. |
| `security.certificate-expired` | H-11004 | A security certificate has expired. |
| `security.tamper-detected` | H-11005 | Someone may have opened or altered the device or its software. |
| `security.policy-violation` | H-11006 | Something broke the owner's rules, such as data that should not have left. |
| `security.anomaly` | H-11007 | Unusual activity that may be an attack. |

### 5.5 Broad alert types (informative)

Many monitoring tools sort alerts into a few broad types. An implementation that exchanges alerts with such a tool MAY use this table to map between those types and fault codes. An alert itself carries only its `code`.

| Broad type | Fault code |
|---|---|
| `error-spike` | `software.error-spike` |
| `latency-spike` | `performance.slow` |
| `resource-exhaustion` | `performance.memory-exhausted` or `storage.full` |
| `cost-spike` | `ai.cost-spike` |
| `dependency-failure` | `connectivity.dependency-unreachable` |
| `model-unavailable` | `ai.provider-unavailable` |
| `model-drift` | `ai.model-drift` |
| `security-anomaly` | `security.anomaly` |
| `policy-violation` | `security.policy-violation` |
| `data-integrity` | `data.integrity-failed` |
| `flatline` | `system.flatline` |

### 5.6 Writing a code outside messages

Inside a message, a code is written bare:

```json
"code": "storage.full"
```

Outside messages, in logs, tickets, documents, screens and searches, it is written with **`HEART`** and a space in front: **`HEART storage.full`**. The word tells a reader, or a search engine, which list the code comes from. The same holds for profile and product codes, such as `HEART hvac.refrigerant-low`.

A program reading a message MUST NOT expect the prefix. A program writing a message MUST NOT add it.

### 5.7 H-numbers

Each standard fault code has a short number for places where a name does not fit: a two-digit display, a blinking light, a code read out over the phone. It is written **`H-AACCC`**:

| Part | Meaning | Example |
|---|---|---|
| `H-` | A HEART fault code | |
| `AA` | The area's number (Section 5.2) | `04`: `storage` |
| `CCC` | The code's place in its area, from `001` | `002`: `full` |

So `H-04002` is `storage.full`, and `H-01001` is `system.main-function-lost`.

Rules:

1. An H-number is **fixed for ever**. It is never changed, never reused, and never given to another code, even if its code is deprecated.
2. A new code takes the **next free number** in its area. A new area takes the next free area number.
3. Only **standard** codes have H-numbers. Profile codes, product codes and event types have none.
4. The **name is the main form**. Messages carry the name, never the H-number. A screen, label or manual MAY show the H-number beside the name, or alone where the name does not fit.
5. A person can look up any H-number at `https://heartcortex.ai/system-code/H-AACCC`, such as `/system-code/H-04002`. A part of a number, such as `H-04`, lists every code that starts with it.

### 5.8 Event types: not fault codes

An **event type** names something that happened: the system started, a part was restarted, a message arrived. It is the `name` of a Rhythm event (Section 3.3). It is not a fault, and MUST NOT be used as an alert's `code` or `cause.code`.

Event types look like fault codes, `area.name`, but they are a separate list. They have no H-number. When an event shows that something is wrong, the HEART raises an alert with a fault code. For example, a `component.failed` event three times in 30 seconds may raise `connectivity.dependency-unreachable`, and a restart nobody asked for raises `system.unexpected-restart` beside the `system.started` event.

These standard event types are defined so far. Each has the category of its prefix (Section 3.3).

| Event type | Meaning |
|---|---|
| `system.started` | The system started. |
| `system.restarted` | The HEART resumed after a restart, from saved state. |
| `system.stopping` | The system is shutting down on purpose. |
| `system.port.other` | The standard port could not be bound, so the system runs on another port, given in its Card's `endpoints.api`. |
| `system.custom.changed` | A custom definition was added, changed or removed. |
| `system.lifecycle.started`, `system.lifecycle.done`, `system.lifecycle.failed`, `system.lifecycle.cancelled` | A lifecycle operation, such as a restart, started, finished, failed or was cancelled (Section 14 rule 3). |
| `system.lifecycle.maintenance-window` | A maintenance window began (module `schedules`). |
| `system.lifecycle.maintenance-ended` | Maintenance ended by itself at `maintenanceUntil`. |
| `system.monitoring.changed` | The system pinned the key of the HEART Hub it was moved to, at its first hello there (Section 14 rule 23). |
| `system.authority.claimed`, `system.authority.handed-over`, `system.authority.released`, `system.authority.reclaimed`, `system.authority.lease-expired` | Control of a machine was taken, handed over, given up, taken back by a person at the machine, or lost when a lease ran out (Section 14 rule 24). |
| `system.permit.placed`, `system.permit.removed`, `system.recorder.frozen`, `system.zone.changed` | A lockout or tag was placed or removed, the black box was frozen, or a zone was added, changed or removed (Section 14 rule 27). |
| `tending.mission.started`, `tending.mission.step`, `tending.mission.paused`, `tending.mission.resumed`, `tending.mission.aborted`, `tending.mission.completed` | A mission started, carried out a step, was paused, resumed, aborted, or finished (Section 14 rule 26). |
| `system.safety.stop-requested`, `system.safety.released` | A stop was asked of the machine's controller, or a stop HEART had asked for was released (Section 14 rule 25). |
| `tending.action.armed`, `tending.action.arm-expired` | A hazardous Action was approved and armed, or its window ended before it was fired (API Standard 6.3 rule 6). |
| `system.update.policy-changed` | The update channel, automatic updates or their window changed (Section 14 rule 4.7). |
| `ai.brain.cut` | A cut was recorded in the system's cut set: its ID, signer, scope and kind, from any source, the system's own included (API Standard 7.4 rule 9). |
| `ai.brain.lifted` | A Lift removed one named cut from the cut set (API Standard 7.4 rules 13 to 15). The brain comes back only with a valid lease. |
| `ai.brain.provisional-lapsed` | A provisional wide cut, never logged, lapsed after 24 hours (API Standard 7.4 rule 10). |
| `ai.brain.command-center-changed` | The first lease from the Command Center the system was moved to pinned its key (API Standard 7.4 rule 18). |
| `component.failed` | A component failed or stopped answering. |
| `component.recovered` | A failed component works again. |
| `component.restarted` | A component was restarted. |
| `component.serviced` | A calibration, inspection, repair or replacement of a component was recorded (Section 14 rule 14). |
| `ai.call.failed` | A call to an AI model failed. |
| `ai.tier.changed` | The way of thinking in use changed, such as from `cloud` to `local`. |
| `tending.autonomy.changed` | A person changed the autonomy ceiling `max`. |
| `tending.silence.ended` | A silence on an alert's code was ended early. |
| `tending.mute.started`, `tending.mute.ended` | A mute began, or ended by itself or early (Section 14 rule 22). |
| `tending.stopped` | Stop was pressed: all autonomous action stopped. |
| `tending.action.failed` | An Action ended `failed`. |
| `tending.guard.refused` | A guard or interlock refused a command. |
| `tending.rule.proposed`, `tending.rule.suspended`, `tending.rule.failed`, `tending.rule.refused` | A Playbook was proposed, suspended, failed when run, or was refused by the gate. |
| `tending.proposal.received` | A brain's Proposal arrived. |
| `tending.trial.started`, `tending.trial.undoing`, `tending.trial.kept`, `tending.undo-failed` | A Trial started, began its undo, was kept, or could not be undone. |
| `tending.envelope.exceeded` | An automatic change would have gone outside its envelope, and was refused. |
| `circulation.received` | A message from another system arrived. |
| `circulation.gateway.joined`, `circulation.gateway.unreachable` | The system joined its Gateway, or cannot reach it. |
| `circulation.system.joined`, `circulation.system.left` | At a Gateway: a system joined or left. |
| `security.model.invented`, `security.model.ungrounded` | A model's answer named something that does not exist, or was not grounded in the system's own data, and was refused. |

More event types are added through the registry (Section 11).

---

## 6. Standard action names

If a product offers one of these actions, it SHOULD use the name given here. Then one command, such as "restart that", works across a whole building or fleet of different products.

| Area | Names |
|---|---|
| **Tending** | `retry_operation`, `restart_component`, `switch_provider`, `clear_cache`, `throttle`, `rollback` |
| **Devices** | `identify`, `calibrate`, `zero`, `self_test`, `sync_time`, `reset_counters` |
| **Actuators** | `start`, `halt`, `pause`, `resume`, `home`, `set_target` |
| **Data** | `flush_buffer`, `compact_storage`, `export_data` |
| **Connectivity** | `reconnect`, `rescan`, `switch_network` |

`halt` stops a machine or one of its parts. It is not the HEART's Stop, which stops only automatic action and leaves the machine as it is (Part 6, Section 6).

Product profiles (Part 8) add names for their own kind of product.

---

## 7. Feature Sets: how much a system must say

A **Feature Set** says how much of the information model a system offers. There are three. Each includes everything in the one before it.

| Feature Set | What it adds | Suits |
|---|---|---|
| **Basic** | Card, Pulse, Arrhythmias, the Valve (data-egress filter) | Every product, including small sensors |
| **Connected** | Rhythm history, questions in plain language, messages from other systems, subscriptions, Receipts, the full Card | Most apps and connected devices |
| **Full** | Capabilities and Actions with approval, the stop control, AI model tracking, AI reasoning in the standard format | Systems that fix themselves or act on request |

The **full Card** means the Card served at the caller's clearance (`GET /heart/v1/card`), and not only its public view (Part 4).

A system states its Feature Set in its Card. If something is asked for that is above its Feature Set, it MUST answer "not implemented" (Part 4 says how).

Every Feature Set, even Basic, MUST also meet Autonomy Level A1 (Part 2). A system that only reports, without noticing problems and telling someone, is not a HEART.

**Feature Sets and Autonomy Levels are different scales.** The Feature Set says *how much you can ask*. The Autonomy Level says *how much it does on its own*. See [Part 1](HEART-Part-1-Basics-1.0.md), Section 5.6.

---

## 8. Modules: optional extras

Feature Sets stay small, so a tiny sensor can take part. Everything else is an optional **module**. A system lists its modules in the Card's `modules`. It MUST offer all of a module, or none of it.

| Module | Adds | Typical user |
|---|---|---|
| `inventory` | A tree of the system's parts, and what it relies on | Most systems |
| `properties` | Named values to read or set, such as a temperature or a setpoint | Devices |
| `config` | Versioned settings that can be checked before use, and rolled back | Most systems |
| `telemetry` | Metrics and logs, for systems that do not use OpenTelemetry | Small devices |
| `diagnostics` | Self-tests and support bundles | Devices, appliances |
| `lifecycle` | Power and operating phases, such as sleep or maintenance | Devices |
| `software` | Versions, signed updates and lists of included software | Most systems |
| `artifacts` | Files and large data | Apps, printers, cameras |
| `schedules` | Do something later, and maintenance windows | Most systems |
| `mutes` | Quiet for a work period: no notifications for chosen alert codes or parts, with nothing unlocked | Devices that are serviced or tested in place |
| `control` | The stop button and Playbook rules. Required for Full. | Systems that act |
| `privacy` | Valve settings, consent and personal data requests | Systems with personal data |
| `ai` | AI providers, budgets and usage | Systems using AI |
| `brain` | The brain lease and the switch: a Command Center can cut the AI model, and it is cut by itself when the lease runs out (API Standard 7.4). Required at A3 and above with a brain | Systems using AI to act |
| `memory` | What the system remembers, and forgetting it on request | Systems using AI |
| `evolving` | AI model versions, lessons and feedback | Systems using AI |
| `security` | Keys, proof of identity, and audit records | Most systems |
| `platform` | Hardware, power, network and clock | Devices |
| `power` | Power sources, budget, loads and power modes, including survival (Section 14 rule 27) | Machines and devices on batteries or limited power |
| `presence` | The ways each person proves presence: passkeys and CIBA devices (Part 6, Section 3.5) | Systems where people approve |
| `access` | Who may call the system, by role, and the client certificates they call with (Part 4, Section 6.5) | Systems with several kinds of caller |
| `provisioning` | First setup, and changing owner | Devices |
| `motion` | Where a machine is and how it moves; goals, not trajectories (Section 14 rule 27) | Machines |
| `zones` | Geofences, no-go areas, speed zones and people-present zones (Section 14 rule 27) | Machines |
| `maps` | Maps and localisation (Section 14 rule 27) | Machines |
| `tools` | End effectors, implements and attachments (Section 14 rule 27) | Machines |
| `redundancy` | Spare units and switching between them (Section 14 rule 27) | Machines |
| `recorder` | The black box, frozen after an incident (Section 14 rule 27) | Machines |
| `operator` | Who is at the controls (Section 14 rule 27) | Machines |
| `permits` | Lockout and tagout: while a lockout is in place, nothing physical runs (Section 14 rule 27) | Machines |
| `environment` | Wind, rain, temperature and other conditions (Section 14 rule 27) | Machines |
| `mission` | A plan of requests approved once and carried out by the machine, with or without contact (Part 6, Section 9.5) | Machines that work through plans: robots, rovers, mining trucks |
| `safety` | The machine's own safety system, read only, and requests to stop; firing armed hazardous Actions (Part 6, Sections 9.3 and 9.4) | Machines with hazardous commands |
| `authority` | Who controls a machine that moves: one holder, leases that run out, and what the machine does when the link is lost (Part 6, Section 9.2) | Robots, vehicles and other machines that move |
| `monitoring` | Which HEART Hub it reports to, and moving it to another one | Devices that report to a HEART Hub |
| `peers` | Which other systems it trusts | Systems that talk to each other |
| `batch` | Several requests in one go, for slow links | Small or remote devices |
| `fleet` | One command to many systems | Gateways |
| `custom` | The product's own commands (Part 8) | Most devices |
| `native` | Direct access to the device's own protocol. Off by default. | Engineers only |
| `core` | The built-in HEART Core ([Part 7](HEART-Core-Standard-1.0.md)). Requires the Full Feature Set (API Standard 2.1) | Systems with a Core |

Two of the most useful module messages:

- **Component** (`inventory`): one part of the system, with an `id`, a `kind` (Section 4), its own `status`, and optionally its `parent`, `version`, maker and what it depends on, and its calibration and service record: `calibratedAt`, `calibrationDueAt`, `calibratedBy`, `servicedAt`, `serviceDueAt` and the newest records in `service`.
- **Property** (`properties`): one value, with its `name`, `value`, `unit` (UCUM), whether it is `writable`, a `quality` of `good`, `uncertain` or `bad` (the three severities of OPC UA's StatusCode), the `time` it was measured, and its `privacy` level. The `value` takes the level given in `privacy`; this is the only box whose level is set per message (its schema marks it `dynamic`).

---

## 9. Naming rules

Names are how systems find each other and avoid clashes. These rules keep them unique and readable.

| What | Rule | Example |
|---|---|---|
| **System ID** | A reversed domain name the owner controls, then the product name | `com.example.cool-air.ac-controller` |
| **Instance** | Which copy of the system. MUST NOT reveal who the user or owner is. | `unit-12`, `browser-7f2c` |
| **Standard message types** | Start with `heart.` (reserved) | `heart.pulse` |
| **Product message types and fault codes** | Start with the maker's reversed domain name | `com.coolair.service-report` |
| **Capability names** | Up to 128 letters, digits, `_`, `.` or `-` (the same as MCP tool names) | `calibrate` |
| **Event types** | Dotted lower-case words (Section 5.8) | `wash.finished` |
| **Fault codes** | Section 5 | `sensors.drift` |

Using a reversed domain name works the way Java packages and Android apps do. Only the owner of `coolair.com` can create names starting `com.coolair`, so names never clash.

---

## 10. Rules for change

Products will mix HEART versions for years. These rules make sure old and new keep understanding each other.

1. **Ignore what you don't know.** A consumer MUST ignore boxes it does not recognise. It MUST NOT fail.
2. **Missing means "not available to you".** A missing box never means zero, false or empty. It may have been filtered out for privacy.
3. **Versions 1.x only add.** A minor version may add boxes, words and codes. It MUST NOT remove anything or change what something means. Removing or changing needs version 2.0 and a new path (`/heart/v2`).
4. **Codes are forever.** A fault code, its H-number, an action name or an event type, once published, never changes meaning and is never reused. It can only be marked *deprecated* (no longer recommended).
5. **Extras go in `ext`.** A product's own extra boxes go inside `ext` (in a message, `data.ext`), under the maker's reversed domain name, so they never clash with future standard boxes. They are private unless the Card says otherwise.

```json
"ext": { "com.coolair": { "filterHours": 412 } }
```

---

## 11. Registries: the shared lists

A **registry** is an official, shared list that everyone uses, such as the list of country codes or of internet port numbers. HEART keeps these registries:

| Registry | Holds | Section |
|---|---|---|
| **Fault codes** | Standard fault codes and their H-numbers | 5.4, 5.7 |
| **Action names** | Standard capability names | 6 |
| **Areas** | The areas used by fault codes and Autonomy Levels | 5.2 |
| **Profiles** | Product profiles, and their prefixes for fault codes and names | Part 8 |
| **Event types** | Standard Rhythm event types | 5.8 |
| **Message types** | `heart.` message types | 3 |
| **Modules** | Module names | 8 |

### How to add an entry

Anyone may propose an entry. A proposal gives:

1. the **name**,
2. **one sentence** saying exactly what it means,
3. **an example** from a real product,
4. why no **existing** entry fits.

An entry is accepted when it is clear, does not overlap an existing entry, and is likely to be useful to more than one maker. Until HEART has a neutral home (see the [Standards Family](HEART-Standards-Family.md)), the editor of this standard keeps the registries in this repository.

---

## 12. Carrying the model in other standards

The model in this part is the **meaning**. Part 4 defines the main ways to carry it: HTTP and JSON, MQTT, local sockets and in-process use.

Other carriers can be added later without changing the model, as long as they follow one rule:

> **Same boxes, same meanings, same privacy.** Any carrier MUST keep every box with the meaning given here, and MUST apply the Valve's filtering ([Part 5](HEART-Part-5-Privacy-1.0.md); API Standard 4.3) before anything leaves the system.

Planned carriers:

| Carrier | Why |
|---|---|
| **CBOR** (compact binary JSON) | For very small devices that cannot afford text messages |
| **OPC UA** | So factory machines can offer HEART inside the standard factories already use |
| **Asset Administration Shell** | So a HEART can be one section ("submodel") of a factory digital twin |
| **OMA LwM2M** | For small managed IoT devices |

Each needs work with the group that owns that standard.

---

## 13. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Is the starting fault-code list right?** | It should be checked against real fault logs from several kinds of product before 1.0 final. |
| **Thresholds** | Codes such as `storage.nearly-full` and `performance.slow` depend on limits each product sets. Profiles may set defaults. |
| **Mapping to existing code systems** | NAMUR NE 107 (industrial device status), OBD-II and similar code lists could map to HEART codes, so existing devices can join easily. |
| **Translations** | Codes stay in English. The meaning sentences and explanations need agreed translations. |
| **CBOR profile** | Needed before the smallest microcontrollers can take part. |

---

## 14. Rules for particular modules

These rules add to each module's operations in the API Standard, Section 13.1. They keep the numbers they have in the API Standard, Section 13.2, so "API Standard 13.2 rule 26.9" and "Part 3, Section 14 rule 26.9" are the same rule. In this section, "rule N" is a rule of this section, a section number on its own (6.3, Section 7.4) is a section of the API Standard, and "this part" is Part 3.

1. **`properties`.** `/properties/{name}` with `Accept: text/event-stream` streams changes. `PUT /properties/{name}` takes `{"value"}`, and every other route to a property's value is gated as it (6.3, "One value, one target").
2. **`config`.** `config` holds settings that are not property values. A key that is also the name of a property is written as the property, with `PUT /properties/{name}` (6.3): `PATCH` answers a patch that names one with `400 invalid-request`, and `POST /config/validate` lists it as an error. `PATCH` uses JSON Merge Patch (RFC 7396). Every change creates a new `revision`, which `rollback` can return to. The system checks the whole result before it applies any of it: an unknown setting or a value of the wrong type answers `400 invalid-request`, and a value outside its range `422 out-of-range`. `POST /config/validate` takes the same patch, changes nothing, and answers `200` with `{"valid", "revision", "errors"}`. `POST /config/rollback` takes `{"revision"}` and applies that revision's values as a new revision; a revision the system no longer keeps answers `404 not-found`. `GET /config/history` lists revisions newest first, with `gap: true` once older ones have been discarded. Each setting may have its own privacy level, which its value in `values` takes. A `never-share` setting is never returned, and cannot be changed through the API (`403 insufficient-clearance`).
3. **`lifecycle`.** The body follows `lifecycle-request.schema.json`; unknown fields answer `400 invalid-request`. The operation is one of the standard names below or a vendor name starting with `x-`. Any other name answers `404 not-found`, and a standard name the system does not list in `card.lifecycle.operations` answers `501 not-implemented`.

   | Operation | Meaning | Risk |
   |---|---|---|
   | `restart` | Restart. `mode`: `graceful` (default) or `force`. `target`: `system` (default), `heart` or `component:<id>` | `write`; with `mode: force`, `destructive` |
   | `shutdown` | Power down | `write`; `destructive` if `card.lifecycle.wakeSources` is `["none"]` or only `local` |
   | `sleep`, `wake` | Low power (`depth`: `light`, `deep` or `hibernate`; `wakeAt` or `durationSec`), and back | `write` |
   | `drain` | Stop taking new work and finish what is running (`drainSec`) | `write` |
   | `reload` | Apply settings without restarting | `write` |
   | `power-cycle` | Remove and restore power | `destructive` |
   | `safe-mode` | Restart with only the essentials, in a known-good configuration | `write` |
   | `maintenance-on` | Enter maintenance, which unlocks `requiresMaintenance` guards. `durationSec` is required, at most `card.limits.maxMaintenanceSec` (default 86400) | `destructive` |
   | `maintenance-off` | Leave maintenance | `write` |
   | `reset-config`, `reset-network`, `clear-data` | Partial resets that keep the system's identity and owner | `destructive` |
   | `factory-reset`, `decommission` | Return to the state it left the factory in; take out of service for good | `destructive` |

   Further rules:
   1. The risk is the highest of the rules that match. An option can only raise it, never lower it. A vendor operation is `destructive` unless its definition says otherwise.
   2. The answer is an Action. The Actions of `shutdown`, `sleep`, `restart` and `power-cycle` MUST carry `nextReachableAt`: when the system expects to answer again, or `null` with `nextReachableNote` saying why.
   3. `wake` is offered only if one of `card.lifecycle.wakeSources` can reach a sleeping system. A system in deep sleep cannot answer HTTP.
   4. A graceful restart that passes `timeoutSec` fails, and its Action says why. It MUST NOT turn into a force restart by itself.
   5. A `restart` of target `heart` or `system` first undoes a running Trial (Core Standard 7.5).
   6. Maintenance ends by itself at `maintenanceUntil` (shown by `GET /lifecycle`), and the system records the event `system.lifecycle.maintenance-ended`. A lifecycle Action records `system.lifecycle.started`, then `system.lifecycle.done`, `system.lifecycle.failed` or `system.lifecycle.cancelled` (Section 5.8 of this part).
   7. **Maintenance unlocks guards, and nothing else.** Maintenance is the `destructive` state in which `requiresMaintenance` guards pass. It does not change alerting: the system detects, raises, lists and notifies alerts as at any other time. Nor does it change the mode, the allowlist or the gate. Work that should only be quiet, such as tests that cause faults on purpose, takes a mute (rule 22), which is `write` and unlocks nothing; work that needs both enters maintenance and makes a mute. A system that expects to be silent during maintenance says so as a planned silence (Section 5.3), so that a consumer does not report a Flatline.
   8. `delaySec` above 0 is carried out as a schedule (module `schedules`), where it can be seen and removed. The request passes the gate when it is made, which creates the schedule, and its run passes the gate again (rule 17). A system without that module refuses `delaySec` above 0 with `400 invalid-request`.
   9. The operation is carried out by the product; the HEART checks it, gates it and records it. A Core reports the operation to its host, which performs it.
4. **`software`.** Updates MUST be signed, and the system MUST verify the signature before installing. A failed update MUST return the system to a working version. A system offering updates SHOULD also offer an SBOM. An update's Action is `cancellable` while it is queued, downloading or verifying, and never while installing (rule 5 of Section 6.3).
   1. `GET /software` lists the installed `packages` as a `heart.software` message. `GET /software/sbom` answers the SBOM document itself (SPDX or CycloneDX JSON). It is `internal`: a caller below that clearance gets `403 insufficient-clearance`, and a system without one answers `404 not-found`.
   2. `GET /software/updates` adds `available`: each update offered, with `signed` true only if its manifest is signed by a key the system trusts. It also shows `channel`, `channels` and `updatePolicy`, as `GET /software/policy` does (rule 7).
   3. `POST /software/updates` takes `{"version", "package", "sha256", "reason"}`; only `version` is required. Installing changes what runs, so it is `destructive` (Part 2). The answer is the Action, whose `result` is the `heart.update`, which `GET /software/updates/{id}` also shows. A version that is not offered answers `404 not-found`. One already installed, an update already running, or a `sha256` other than the manifest's answers `409 conflict`.
   4. The system verifies the manifest's signature, then downloads the payload and checks its size and SHA-256 against the manifest, and only then installs it, as in SUIT (RFC 9019). An update that fails either check answers `403 signature-invalid`, is recorded as `security.update.refused`, and installs nothing.
   5. An install that fails returns the system to the version it had, and the update ends `rolled-back`.
   6. `POST /software/rollback` returns to the version that ran before the last update. That version was approved when it was installed, so this is `write`, like returning to the previous model pin. With no earlier version kept, or while an update runs, it answers `409 conflict`.
   7. **The update policy.** `GET /software/policy` answers a `heart.software` with `channel`, `channels` (the channels the system offers, the most stable first) and `updatePolicy`: `auto` (`none`: only on request; `download`: fetch and verify, then wait for a person; `install`: install by itself inside the window), `window` (local `HH:MM-HH:MM`; an end before the start runs past midnight; missing means any time) and `timezone` (`UTC`, or a fixed offset such as `-08:00`, as in rule 18.1). `PUT /software/policy` takes `{"channel", "auto", "window", "timezone", "reason"}` and sets the whole policy; only `auto` is required, and a missing `channel` keeps the current one. A channel not in `channels`, or a `window` or `timezone` in another form, answers `422 out-of-range`. The change takes its risk from the current policy: raising `auto`, a window that adds any minute of the day (in UTC, so a new `timezone` counts), or a channel later in `channels` lets more change without a person, so it is `destructive`. Any other change is `write`. No allowlist covers either. Only updates for the policy's channel are offered, and an automatic install is still verified as in rule 4 and recorded as an update whose initiator is the policy.
5. **`diagnostics`.** A test with `disruptive: true` is `write`. Other tests are `read`. Support bundles pass through the Valve like any other data. A running disruptive test SHOULD be `cancellable`, and stopping it MUST leave the system as it was before the test.
   1. `GET /diagnostics` lists each test the system offers, with `status: available`, then past runs, newest first.
   2. A disruptive test answers with its Action, whose `result` is the run. Any other test answers with the run itself (`heart.diagnostic`). A test that is already running answers `409 conflict`.
   3. `POST /diagnostics/bundle` takes an optional body `{"since", "until", "include", "maxBytes"}` and answers with a `heart.diagnostic` of test `bundle`. Its `bundle` holds the sections asked for, filtered for the caller's clearance, and is never larger than `maxBytes` or the system's own limit. It never holds secrets or `never-share` data.
6. **`privacy`.** `/data/export` and `/data/erase` cover one identified person and need proof of authority. Erasing MUST reach Memory.
   1. `GET /valve/policy` answers a `heart.policy`: `llmCeiling` and `classifications`, as in the Card's `valve` (Section 4), and `retentionDays`, the longest Memory keeps an item. `PUT /valve/policy` replaces all three. A field left out takes its default: `internal`, no classifications, and kept until forgotten. The change takes its risk from the current policy: a higher `llmCeiling`, a lower or removed classification, or a longer retention lets more data leave or stay, so it is `destructive`. Any other change is `write`. The new policy applies to the next message the Valve filters.
   2. `llmCeiling: private` needs the agreement of the people concerned (4.4). `PUT /valve/policy` refuses it with `409 conflict` unless a granted consent names `model-provider` as its recipient. While no such consent is granted, private data does not reach a model, whatever the policy says.
   3. `POST /consents` records a person's consent: `{"purpose", "recipient", "subject", "expiresAt"}`. `recipient` is a kind of recipient (`model-provider`, `subscriber`, `peer`, `gateway`) or one recipient's name. `subject` is the person, by default the caller. Recording a consent for someone else needs `heart.admin`. The answer is the `heart.consent`, with `status: granted`.
   4. `DELETE /consents/{id}` withdraws a consent and answers `204`. The subject may withdraw it, or a caller with `heart.admin`; to anyone else it answers `404 not-found`. The record stays, with `status: withdrawn`. Withdrawal takes effect at once: the next transfer it covered is filtered as if it had never been granted. A consent past its `expiresAt` is `expired`.
   5. `POST /data/export` and `POST /data/erase` take `{"subject", "authority", "reason"}`. The subject may ask for their own data, or a person with `heart.admin` acting for them, who states in `authority` what they act under. Anyone else gets `403 insufficient-clearance`.
   6. An export answers a `heart.export` with what the system holds about the subject: Memory items, consents, Actions they started or decided, feedback they gave, receipts of transfers made for them, Rhythm and log entries that name them, and records of earlier erasures. Each part is filtered for the caller's clearance, and the whole is bounded in size (`truncated`). With the `artifacts` module, the package is stored as an artifact of kind `export` that expires, and `artifactId` names it.
   7. Erasing is `destructive`. It removes the subject's Memory items, consents, feedback, links to receipts and export artifacts, and replaces the subject's identifier in Actions, Rhythm and logs with `[erased]`. It keeps only a record that the erasure happened: when, who asked, what was removed (counts), and a keyed digest of the subject, never the identifier. This record is the Action's `result`, is recorded as `valve.data.erased`, and appears in a later export for the same subject.
7. **`security`.** Each audit entry carries the hash of the entry before it, so tampering is detectable. Every native request and denied action MUST be logged.
   1. `GET /security` answers a `heart.security`: the identity key and its version, the last rotation, the owner's authority, and how many presence methods and update keys the system holds. It never returns private keys or secrets.
   2. `GET /security/attestation` takes a `nonce` (8 to 128 characters) and answers a `heart.security` whose `attestation` is a compact JWS signed by the identity key. Its payload holds the `nonce`, the system, the time, and what is running: software versions and digests, the configuration revision and the policy revisions. It needs `internal` clearance.
   3. `POST /security/rotate` takes `{"key", "reason"}`, where `key` is `identity`, and rotates the identity key as Section 10.1 rule 7 says. While the last rotation's 7 days still run, it answers `409 conflict`, so a peer that follows one statement at a time is never cut off.
   4. `GET /audit` lists entries oldest first, filtered by `category` and `outcome`, with `gap: true` once older entries have been discarded. Request bodies are never logged; a native request is logged with the SHA-256 of its content.
8. **`provisioning`.** Claiming uses a one-time code supplied with the device. A device MUST refuse a second claim until it is released or reset.
   1. The claim code is the proof: it shows that the claimant holds what came in the box. So a claim with the right code runs at once and creates no Action. A wrong code answers `401 unauthenticated`. After 5 wrong codes the system refuses every claim for an hour with `429 rate-limited`. The code is compared in constant time.
   2. A claim records `ownerKey` and `issuer` as the owner's authority. From then on the system accepts only tokens that this authority signs. The system then replaces the claim code with a new one, shown only at the device. The answer is the public Card, whose `identity` the owner pins.
   3. **Claiming by key exchange.** Over a network the claim is CPace with the cipher suite CPace-RISTR255-SHA512 (ristretto255 and SHA-512, draft-irtf-cfrg-cpace, initiator-responder), with its explicit key confirmation (Section 9.4 of the draft, HMAC-SHA512). The owner's client is the initiator A, the system the responder B. The inputs are:

      | Input | Value |
      |---|---|
      | `PRS` | The 32 raw bytes of SHA-256 over the claim code as UTF-8. The system keeps only this digest, never the code |
      | `CI` | The ASCII bytes `heart/v1/provisioning/claim` |
      | `sid` | 16 to 32 random bytes the client chooses, sent base64url as `sid` |
      | `ADa` | The canonical JSON (RFC 8785) of `{"ownerKey", "issuer"}` as sent in the start (`issuer` left out when not sent) |
      | `ADb` | The canonical JSON of `{"system", "identity"}` as the start answers them (`identity` left out when the system has no identity key) |

      1. `POST /heart/v1/provisioning/claim/start` takes `{"sid", "share", "ownerKey", "issuer"?}`, where `share` is the client's share `Ya`, base64url. The system computes its share `Yb` and the session key `ISK`, and answers `200` with `{"sid", "share", "system", "identity", "expiresAt"}`, where `share` is `Yb`. Nothing is claimed yet, and no answer depends on whether the code was right, so the start tells an attacker nothing. A share that is not a valid ristretto255 element, or a product equal to the identity element, answers `400 invalid-request`. A `sid` already in use answers `409 conflict`. The system keeps at most 4 started claims, each for 120 seconds.
      2. `POST /heart/v1/provisioning/claim/finish` takes `{"sid", "confirm"}`, where `confirm` is the tag `Ta = HMAC-SHA512(mac_key, lv_cat(Ya, ADa))` and `mac_key = SHA-512("CPaceMac" || sid || ISK)`, base64url. The system compares it in constant time. A wrong tag is a wrong code (rule 1: `401`, counted toward the limit), and ends that started claim. A `sid` that was never started, was used or has lapsed answers `409 conflict`. A right tag claims the system as rule 2 says. The answer is the public Card with the CloudEvents attribute `heartclaimconfirm`: the system's tag `Tb = HMAC-SHA512(mac_key, lv_cat(Yb, ADb))`, base64url.
      3. The client MUST check `heartclaimconfirm` before it pins `identity`. A match proves that the device it spoke to knows the code, and that `system` and `identity` came from it unchanged. A mismatch means someone else answered. The client then treats the claim as failed and asks for a reset at the device.
      4. Neither step needs an `Idempotency-Key`: each carries its own fresh `sid`. With one, a retry returns the first answer.
   4. **The claim with the code in the body**, `POST /heart/v1/provisioning/claim` with `{"claimToken", "ownerKey", "issuer"?}`, is accepted only through the local interface (Section 10.1 rule 3), and answers `403 insufficient-clearance` from anywhere else.
   5. A transfer needs the current owner's proof of presence (6.3), sent with the request. It records the new owner's authority, and the old owner's tokens stop working at once.
   6. `POST /provisioning/release` gives the system up without naming anyone, for a sale, a lease return or a device sent back. It takes `{"reason"}` with the owner's `actionId` and `presence`, like a transfer, and without them answers `400 invalid-request`. A system with no owner answers `409 conflict`. The answer is the Action, whose `result` is the public Card. Afterwards the system can be claimed again with its new claim code.
   7. A decommissioned system cannot be claimed again (`409 conflict`).
   8. Each change of ownership has exactly these effects:

      | | Claim | Transfer | Release | `factory-reset` | `decommission` |
      |---|---|---|---|---|---|
      | Identity key | Kept | Kept | Kept | Kept, so the maker's certificate stays valid | Destroyed |
      | Owner's authority (owner key or issuer) | Recorded | Replaced: the old credentials stop at once | Removed | Removed | Removed |
      | Claim code | Replaced | Replaced | Replaced | Replaced | Removed: nothing can claim the system |
      | Presence methods, grants, subscriptions, consents, schedules | Kept | Removed | Removed | Removed | Removed |
      | Actions waiting for approval | Kept | Cancelled | Cancelled | Cancelled | Cancelled |
      | Peers, configuration, Playbooks, allowlist | Kept | Kept | Kept | Back to the factory's | Back to the factory's |
      | HEART Hub registration | Kept | Renewed | Renewed | Renewed | Ended |
      | Personal data | Kept | Kept until erased (rule 6) | Kept until erased (rule 6) | Erased | Erased |

      - **Replaced** claim code: the system makes a new one from a cryptographic random source and shows it only at the device (a screen, the console, or a file only its administrator can read). It never sends it anywhere. A claim code is never valid twice.
      - **Owner key**: on a system with the Basic credential profile (Section 8.2), "Replaced" and "Removed" both mean a new owner key, shown only at the device.
      - **Renewed** Hub registration: the device makes a new device ID, Hub claim code and device key (HEART Hub 1.0, Section 2), says hello again, and forgets the site key it pinned. The old owner's Hub page receives nothing more from it, and the new owner registers it with the new claim code. **Ended**: the device stops reporting.
      - **Erased** personal data: everything rule 6 would erase for each person, the Actions included. What the system records about itself stays.
9. **`batch`.** Each item passes every check as if sent alone. At most 100 items, or `limits.maxBatch` if lower. Items are independent. `stopOnError` stops the rest, and nothing is rolled back.
   1. The answer is `200` with `{"results", "stopped"}`: for each item run, in order, its `id`, and the `status` and `body` it would have had alone. `stopped` is true when `stopOnError` left items out.
   2. A batch cannot hold `POST /batch`. The batch's `Idempotency-Key` covers its items: an item that needs a key uses the batch's key followed by `.` and its position, counted from 0.
   3. A `presence` in an item proves only the Action its own `actionId` names.
10. **`control`.** `PUT /tending/autonomy`, `PUT /tending/allowlist` and `PUT /tending/allowlist/{target}` take their risk from the change, compared with the current value: any raise or widening makes the whole request `destructive`. No allowlist entry covers the allowlist operations. `PUT /tending/allowlist` sets every entry without `playbook`; its body is `{"allowlist", "reason"}`. `PUT /tending/allowlist/{target}` sets the entries without `playbook` for that one target to the single entry in its body, `{"initiators", "envelope", "reason"}` (`target` comes from the path), and keeps every other entry. `DELETE /tending/allowlist/{target}` removes the entries without `playbook` for that target, and answers `404 not-found` when there are none. **The `{target}` path segment** is the entry's `target` percent-encoded as one segment (RFC 3986, Section 2.1): every byte of its UTF-8 form outside the unreserved characters (`A-Z a-z 0-9 - . _ ~`) is written `%XX`, so `set_ramp_rate` stays as it is, `property:com.acme.pump.outlet_setpoint` becomes `property%3Acom.acme.pump.outlet_setpoint`, and `POST /heart/v1/lifecycle/restart` becomes `POST%20%2Fheart%2Fv1%2Flifecycle%2Frestart`. The system decodes the segment once, after splitting the path at `/`, and `+` stays a plus sign. Entries with `playbook` belong to their Playbook (Core Standard 7.6): the allowlist operations ignore them in a body and never change or remove them. An entry for a capability that is `destructive` or `physical` answers `400 invalid-request`, as do two entries for the same target and initiator, and an entry for a property's value under any target but `property:<name>` (6.3). The answer to all three is the `heart.control`, whose `allowlist` the system keeps across restarts. `PUT /tending/rules/{id}` with `status: adopted` installs the Playbook's own entry, and any other status, a later suspension or `DELETE /tending/rules/{id}` removes it (Core Standard 7.6). `PUT /tending/autonomy` takes `{"max", "reason", "actionId", "presence"}` and answers with the `heart.control`. Lowering `max` needs only scope `heart.tend`, and with `max` 2 or below it is Stop (13.4). Raising `max`, and starting again after Stop (13.4), also need `heart.admin`, and only a `human` may do them; any other caller gets `403 capability-not-allowed`. `POST /tending/proposals` (the body is the Proposal itself; `id` is optional and the Core assigns a UUID when it is absent; the Core sets `createdAt` on receipt and ignores a value in the body; the Core reads the current values itself) answers `202` with the Action, or `400 invalid-request`, `403 caller-not-allowed` (the target's `callers` lacks `ai`), `404 not-found`, `409 conflict` (a Trial is already running on the target; it is refused, not queued), `409 autonomy-stopped`, `422 out-of-range` or `422 cannot-undo` (a destructive target, or a current value it cannot read). It MUST NOT be reachable through `/serve`.

   **Below Full, a small `control` module.** A Basic or Connected system that can be stopped but does not propose or run Playbooks MAY offer `control` with only `GET` and `PUT /tending/autonomy` and `POST /tending/stop`, so that it can be stopped and started again and nothing more. Its `PUT /tending/autonomy` accepts only a `max` of 2 or below, or the promised level, and answers any other value with `400 invalid-request`. With a `max` of 2 or below it follows the rule of 13.4: a lower `max`, or the same `max` while running, is Stop; a higher `max`, or the same `max` while stopped, starts the system again, which is `destructive` and waits for a person. So a system whose promised level is 2 or below can always be started again. Its other `control` operations answer `501 not-implemented`. At Full, `control` is complete.
11. **`evolving`.** `POST /evolution/rollback` returns only to the immediately previous pin, which lowers risk, so it is `write`. Any other pin change is `destructive`.
    1. `GET /evolution` lists the pin for each purpose (`explain`, `serve`, `propose`, `plan`, `chat`) with the regression result it passed, the candidates tested, and how many lessons exist.
    2. `PUT /evolution/pins/{purpose}` takes `{"provider", "model", "version", "reason"}`. The model becomes a candidate and runs the system's regression suite first. Only if it passes is it pinned, and the system records `evolving.model.adopted`. If it fails, nothing changes: the candidate is `rejected`, the system records `evolving.model.rejected`, and the Action fails. A system with no regression suite, or a provider the AI policy does not allow, answers `409 conflict`. The Action is `cancellable` while the suite runs, and Stop cancels it.
    3. `POST /evolution/rollback` takes an optional `{"purpose"}`, by default the purpose changed last. It returns that purpose to the pin it had before its last change, without a new test, and records `evolving.model.adopted`. With no previous pin kept, it answers `409 conflict`. Afterwards that purpose has no previous pin.
    4. `GET /evolution/lessons` lists the Playbooks learned from Trials that worked (Core Standard 7.6), each a `heart.lesson`: `proposed` until a person adopts the Playbook, `adopted` after, and `rejected` once it is suspended.
    5. `POST /feedback` takes `{"about", "id", "rating", "comment"}`: a rating from 1 to 5 of an `action`, an `answer` (the `receiptId` of an answer from `/ask`), a `trial` or a `lesson`. It changes nothing but the feedback store, which is bounded, and answers `204`. An unknown `id` answers `404 not-found`.
12. **`brain`.** Section 7.4. `GET /brain` shows `state` and `why` publicly, so a person nearby or a monitor site can see that a brain was cut; the lease, the Command Center and auto mode are `internal`. `POST /brain/signal` answers `200` with the new brain view. `POST /brain/lift` answers `200` with the new brain view when the Lift removes its cut, `403 signature-invalid` when the Lift does not name a cut in force or is not signed by the authority Section 7.4 rule 13 names for it (the cut then stays), and `409 conflict` when that cut needs no owner's part. `PUT /brain/offline` needs scope `heart.tend` to turn auto mode off and also `heart.admin` to turn it on (`403 insufficient-clearance` otherwise). With `enabled: true` it is `destructive`, refused with `422 out-of-range` above `card.brain.offline.maxSec` and with `409 conflict` on a system that has no auto mode (no `card.brain.offline`, or `maxSec` 0), and with `enabled: false` is `read`. `PUT /brain/command-center` follows Section 7.4 rule 18.
13. **`presence`.** The ways a person proves presence ([`presence-method.schema.json`](schemas/1.0/presence-method.schema.json)). All three operations need scope `heart.admin` and a `human` caller.
    1. `POST /presence/methods` enrols a method for the calling person, never for anyone else. For `webauthn` the body gives the credential's `credentialId`, `alg` (`ES256` or `EdDSA`) and `publicKey`, from a registration whose relying party is `card.presence.rpId`. For `ciba` it gives the `loginHint` the system's CIBA provider uses to reach the person's device. The system SHOULD check the WebAuthn attestation where it can. A method the system does not verify (not in `card.presence.methods`) answers `501 not-implemented`, and a `credentialId` already enrolled answers `409 conflict`. The answer is `201` with the method.
    2. Enrolling grants the power to approve, so it is `destructive` and passes the gate (6.3). A person who already has a method proves presence with it, in the same request. A person who has none waits for another person's approval. **The first method of a system**, while none is enrolled, is proved by presence at the device instead: the request arrives through the system's local interface (a Unix socket or loopback, Section 9.4), or is confirmed on the device itself where the device offers that. Over a network it waits. A system MAY also enrol the first method during the claim (module `provisioning`).
    3. `DELETE /presence/methods/{id}` removes a method, the caller's own or another person's. Removing only lowers authority, so it is `write` and needs no proof. If `card.presence.requireMethod` is true, the system's last method cannot be removed (`409 conflict`): such a system has no other way for a person to prove presence, and would be left with nobody able to approve. A method set in the system's own configuration is listed with `source: "config"`, and is removed there, not here (`409 conflict`).
    4. `GET /presence/methods` lists the methods (`id`, `principal`, `method`, `label`, `credentialId`, `alg`, `loginHint`, `source`, `createdAt`, `lastUsedAt`). It never returns key material.
    5. A transfer to a new owner (module `provisioning`) removes every method.
14. **`inventory`.** `GET /components` lists the system's parts as `heart.component` messages, each parent before its children. `GET /dependencies` lists the outside services and systems it relies on in the same way, each with its own `status`.
    1. **Calibration and service.** A component's calibration and service boxes (Section 8 of this part) come from the system's own records or from service records. `POST /components/{id}/service` records one: `{"kind", "at", "nextDueAt", "part", "serial", "note"}`, where `kind` is `calibrated`, `inspected`, `repaired` or `replaced`, `at` (default now) is not in the future, and `nextDueAt` is after `at`. It is `write`. The record keeps who made it, and the component keeps the newest 20 in `service`. `calibrated` sets `calibratedAt`, `calibratedBy` and `calibrationDueAt` (`nextDueAt`, or none); the others set `servicedAt` and `serviceDueAt`. The answer is the `heart.component`. An unknown component answers `404 not-found`. The system records `component.serviced`.
    2. Once a component's `calibrationDueAt` has passed, the system raises `sensors.calibration-overdue` for it (Section 5.4 of this part). A calibration with a later due date, or none, resolves it.
15. **`telemetry`.** `GET /metrics` lists each metric without its `points`. `GET /metrics/{name}` adds the points kept between `from` and `to`; with `step`, each point is the mean of one step (for a `counter`, its last value). `GET /logs` lists entries oldest first, filtered by `since`, `until`, `minSeverity` and `component`, and with `Accept: text/event-stream` streams new entries as the Rhythm does (5.4). Log entries never hold secrets or `never-share` data. Metric points and log entries are kept in bounded stores, and the oldest go first.
16. **`artifacts`.** Files the system keeps, each a `heart.artifact`.
    1. `POST /artifacts` takes `{"kind", "content", "privacy", "mediaType", "sha256", "expiresAt"}`, with the file base64-encoded in `content`. `privacy` is the level of the file's content, by default `internal`. It is at most the caller's clearance and never `never-share`, because such data never leaves the system. A `sha256` that does not match answers `400 invalid-request`. The store is bounded in files and bytes; a store that is full answers `409 conflict`. The answer is `201` with the artifact, or the Action that stores it.
    2. A caller below an artifact's `privacy` cannot see that it exists: it is not listed, and `GET` or `DELETE` of it answers `404 not-found`.
    3. `GET /artifacts/{id}/content` answers the bytes with the artifact's `mediaType` as `Content-Type` and its `sha256` as `ETag`. It accepts one byte range (`Range: bytes=a-b`) and then answers `206`. The system checks the stored bytes against `sha256` before it sends them.
    4. An artifact past its `expiresAt` is deleted. `DELETE /artifacts/{id}` answers `204`.
17. **`schedules`.** A schedule runs one operation later, at one time (`at`) or repeatedly (`cron`), or declares a maintenance window. It keeps its author, and passes the gate again each time it fires (Section 6.3).
    1. `POST /schedules` takes a `heart.schedule` without `id` and `status`: `kind`, `at` or `cron` (exactly one), `timezone`, `durationSec` for a maintenance window, `operation` for kind `operation`, and `enabled`. The system checks the operation before anyone approves the schedule: an unknown operation answers `404 not-found`, a scope the caller does not hold `403 insufficient-clearance`, a `cron` that fires more often than the system allows `422 out-of-range`, and one that never fires `400 invalid-request`. `actionId` and `presence` cannot be scheduled. Nor can an operation that needs a person or a signature at the time it runs, or would make another schedule: `POST /schedules`, a decision on an Action, enrolling a presence method, a brain signal, a Proposal and `/serve` answer `400 invalid-request`. A system holds a bounded number of schedules; when it holds its most, it answers `409 conflict`.
    2. The answer is `201` with the schedule, or the Action that creates it. A schedule a person created is `adopted`. One made by `ai`, `peer` or `rule` is `proposed` while its Action waits, and is listed with that status; the approval adopts it, and `adoptedBy` names the person.
    3. Each time a schedule fires, the system creates a new Action for its operation, with the author as `initiator` and `scheduleId` naming the schedule, and passes it through the gate as that author at that moment. A run can therefore never do more than its author could do then. A `destructive` run waits for a person's approval, because nobody can prove presence for it when it fires. While autonomy is stopped (`observe`), no schedule starts a non-`read` operation, whoever made it. Each run is recorded in `runs`, with its Action.
    4. A maintenance window puts the system in maintenance for `durationSec` each time it opens, as `lifecycle/maintenance-on` would. Declaring it is the `destructive` step, so opening it needs no further proof; while autonomy is stopped, a window made by `ai`, `peer` or `rule` does not open.
    5. A run that comes later than the system allows, because it was not running at the time, is recorded as `missed` and is not carried out. `DELETE /schedules/{id}` removes a schedule, or withdraws a proposed one, and answers `204`.
18. **`ai`.** The AI policy says how the system may use models (Section 7).
    1. `GET /ai/policy` answers a `heart.aipolicy`: the `modes`, `providers` and `regions` allowed (an empty or missing list allows any), the `uses` allowed (`explain`, `serve`, `propose`, `plan`, `chat`; missing allows all), `dailyBudgetUsd`, `monthlyBudgetUsd`, `maxCallUsd`, `allowFallback`, `currency` and `timezone`. **Money** is in `currency`, an ISO 4217 code (default `USD`): the policy's amounts, and the AI costs the system reports (Pulse `ai.costUsdToday` and `ai.budgetUsdToday`, `GET /ai/usage`), whatever the field names say. **Days and months** are counted in `timezone` (default `UTC`), so a budget day starts at local midnight. `timezone` is an IANA name such as `Europe/Berlin`, `UTC`, or a fixed offset from UTC such as `-08:00`. Every system MUST accept `UTC` and fixed offsets. A system without a time-zone database MAY accept only those, and answers any other name with `400 invalid-request`.
    2. `PUT /ai/policy` replaces the policy. A field left out takes its default: `org-proxy`, any provider, region and use, no budget, and fallback allowed. Any change to it is `destructive` (6.3). A system with the `brain` module holds no provider keys, so its only mode is `org-proxy`; any other answers `409 conflict`.
    3. The policy applies to the next model call. A use or provider it does not allow is answered from rules, as with no model (7.1 rule 3). A call that would pass the daily or monthly budget is not made (`429 budget-exceeded`).
    4. `GET /ai/usage` lists one `heart.usage` for each day with model calls, newest first: `calls`, `inputTokens`, `outputTokens`, `costUsd` and that day's `budgetUsd`. The history is bounded.
19. **`memory`.** What the system remembers, each item a `heart.memory` with its own `privacy`, which its `summary` takes. The system writes Memory itself: each message received at `/inbox`, as a short-term item, and how each Trial ended, as a long-term item. An item is kept until it expires or is forgotten; when Memory is full, the oldest short-term items go first. With `retentionDays` in the Valve policy, no item is kept longer.
    1. `GET /memory` lists items newest first. A caller below an item's `privacy` cannot see that it exists: it is not listed or found, and `DELETE` of it answers `404 not-found`.
    2. `POST /memory/search` takes `{"query", "scope", "limit"}` and answers the items whose summary or origin hold every word of `query`, those with the most matches first, at most `limit` (at most 100).
    3. `DELETE /memory/{id}` forgets one item and answers `204`.
20. **`peers`.** A peer is named by the principal it calls with. `PUT /peers/{id}` takes `{"trust", "clearance", "types", "reason"}` and answers the `heart.peer`. A `blocked` peer is refused everything with `403 insufficient-clearance`. A listed peer's clearance is at most its `clearance` (default `internal`), and `public` while it is `pending`, whatever its token says. With `types`, the inbox takes from it only those message types. A peer's messages stay data, and never start an Action (8.1). `DELETE /peers/{id}` answers `204`. The list is bounded; when it is full, a new peer answers `409 conflict`.
21. **`access`.** Who may call the system ([`grant.schema.json`](schemas/1.0/grant.schema.json)). All three operations need scope `heart.admin` and a `human` caller. The roles, and how a grant holds a caller, are in Section 8.2.
    1. `PUT /access/grants/{principal}` takes `{"role", "callerKind", "certificate", "expiresAt", "reason"}`, of which only `role` is required. `principal` is the `sub` of the principal's tokens. `callerKind` is the kind a certificate of this grant counts as: `human` (the default), `peer` or `ai`. An owner is always `human`, and an `ai` grant never holds `heart.approve`. `certificate` is `{"sanUri"}`, the URI in the client certificate's subjectAltName, and no two grants name the same certificate (`409 conflict`). The answer is the `heart.grant`, with `201` when it is new.
    2. The change takes its risk from the grant it replaces. A new grant, a role with a scope or a clearance the old one lacked, a more powerful caller kind (`peer` or `ai` to `human`), a new certificate, or a later or removed `expiresAt` widens authority, so it is `destructive` (6.3): the person proves presence with the request, or another person approves it. Any other change is `write`. No allowlist covers either.
    3. Nobody can be locked out. A system's first grant MUST give the `owner` role, and its last `owner` grant can be neither narrowed nor removed (`409 conflict`). That grant goes only with ownership itself (rule 8).
    4. `DELETE /access/grants/{principal}` answers `204`. It only lowers authority, so it is `write`.
    5. `GET /access/grants` lists the grants, each filtered for the caller's clearance. A system keeps a bounded number of grants; a new one beyond that answers `409 conflict`.
22. **`mutes`.** Quiet for a work period ([`mute.schema.json`](schemas/1.0/mute.schema.json)). A mute changes only notifications, exactly as a silence does (Section 5.1): the system still detects, raises, records and lists every alert it matches, each carrying `silencedUntil`, and the Hub and consumers still show them. It unlocks no guard and changes no mode, allowlist or gate, so it is `write`, with scope `heart.tend`.
    1. `POST /mutes` takes `{"codes", "components", "until", "reason"}`, with at least one of `codes` and `components`, each at most 20 entries. An entry of `codes` matches a code equal to it, or one that starts with it followed by a dot, so `sensors` matches `sensors.no-reading`. An alert matches when it matches `codes` (if given) and its `component` is in `components` (if given). `until` is 60 seconds to 30 days ahead; another time answers `400 invalid-request`. The answer is `201` with the `heart.mute`.
    2. **A critical alert is muted only by name.** An alert of severity `critical` is muted only by an entry of `codes` equal to its code, so a mute on an area or a component never hides `system.main-function-lost` or another critical fault by accident.
    3. An alert raised while a mute matches it carries `silencedUntil` set to the latest end of the mutes and silences that match it, and is not notified until then. Making a mute marks the open alerts it matches the same way.
    4. A mute ends by itself at `until`, and the system records `tending.mute.ended`. `DELETE /mutes/{id}` ends it early and answers `204`; alerts it matched are notified again from then on. `GET /mutes` lists the mutes in force, newest first.
    5. While a mute is in force, Pulse `tending.mutedUntil` gives the latest `until`, so a consumer or HEART Hub sends no alarm for the alerts it covers. A mute that names `system.flatline` asks the watcher not to report a Flatline until it ends.
    6. A system holds a bounded number of mutes (at least 16); when it holds its most, it answers `409 conflict`.
23. **`monitoring`.** The HEART Hub the system reports to ([`monitoring.schema.json`](schemas/1.0/monitoring.schema.json); HEART Hub 1.0). A site may approve changes and send setting requests that its pinned key signs, so the operations here change who has that power.
    1. `GET /monitoring` answers a `heart.monitoring`: `url`, the `siteKey` pinned at the first hello there and `pinnedAt`, and `next` while a move is in progress. All of it is `internal`.
    2. `PUT /monitoring` takes `{"url", "siteKey", "reason"}`: the new Hub's address (`https`) and, optionally, the key it must give at hello. It is `destructive`, needs `heart.admin`, and only a `human` may ask (`403 capability-not-allowed` otherwise); the person proves presence with the request or another person approves. A `url` the system already reports to with that key pinned answers `409 conflict`. The answer is the `heart.monitoring` with `next`.
    3. **The old pin stays until the new one is made.** The system goes on reporting with its old pin in force, and says hello at `next.url`. At the first successful hello there over HTTPS it pins the key the site gives, forgets the old site and its key, and records `system.monitoring.changed`. A site that gives a key other than `next.siteKey` is not pinned: the system records `security.monitoring.key-refused` and keeps its old pin. A second `PUT` before then overwrites `next`.
    4. A transfer, a release or a factory reset renews the Hub registration as in rule 8.8, and keeps `url`.
24. **`authority`.** One control holder for a machine (Part 6, Section 9.2; [`authority.schema.json`](schemas/1.0/authority.schema.json), [`authority-request.schema.json`](schemas/1.0/authority-request.schema.json)). The Card's `authority` says which holder kinds the system accepts (`kinds`, of `local`, `remote`, `fleet`, `autonomy`) and the link-loss policy for each leased kind (`onLinkLoss`, default `hold`); `limits.minLeaseSec` and `limits.maxLeaseSec` bound a lease (defaults 0.5 and 60 seconds).
    1. **What needs control.** Invoking a capability or custom definition with `needsAuthority: true`, and writing a property that such a capability writes, needs control; so does every operation a later module marks `x-heart-authority: required`. Such a request from anyone but the holder answers `409 not-control-holder`. It is checked first, before the gate asks anyone to approve, and again just before the request is carried out, so a request approved under one holder never runs under another, or after its holder's lease ended.
    2. **Who is the holder.** A `local` holder is any `human` caller on the system's local interface (the person at the machine). A `remote`, `fleet` or `autonomy` holder is the principal that claimed, with the same initiator kind, while its lease lasts.
    3. **Claim.** `POST /authority/claim` with `{"kind", "leaseSec", "reason"}`. `kind` must be in `card.authority.kinds`, and match the caller: `local` only from a `human` on the local interface (risk `write`, which a person runs at once); `remote` only from a `human` elsewhere; `fleet` only from a `peer` (the Gateway or fleet manager); `autonomy` from `rule` or `ai`. `remote`, `fleet` and `autonomy` claims are `destructive`, so a person approves with proof of presence (6.3). `leaseSec` is required for them, a number within the limits (`422 out-of-range` otherwise). A claim while someone else holds control answers `409 conflict`, unless the holder offered control to this caller and the offer is still open. The answer is a `heart.authority` with the new `lease` ID.
    4. **Renew.** `POST /authority/renew` with `{"lease"}`, from the holder, ends the lease `leaseSec` after the renewal arrived. It needs no approval. A renewal after the lease ended answers `409 conflict`: control is gone, and the holder claims again. Renewals MAY also come over MQTT or a WebSocket (Part 4), with the same checks. Renew, handover, release and reclaim need no `Idempotency-Key`: a repeat changes nothing more, except that a repeated renewal counts its lease again from when it arrived.
    5. **Handover.** `POST /authority/handover` with `{"lease", "to": {"kind", "principal"}, "withinSec"}`, from the holder, offers control to exactly that claimer for `withinSec` (default 30, at most 300). The holder keeps control until the claim succeeds; the claim then ends the old holder's lease at once, without its link-loss policy.
    6. **Release.** `POST /authority/release` with `{"lease"}` (none for `local`), from the holder. Nobody holds control afterwards.
    7. **Reclaim.** `POST /authority/reclaim`, accepted only from a `human` on the local interface, or a reclaim button on the machine (the host tells the Core). It takes control as `local` at once from any holder, needs no approval, and does not apply the old holder's link-loss policy: the person at the machine is now in charge. From anywhere else it answers `403 capability-not-allowed`.
    8. **Expiry.** When a lease ends without renewal, the system applies `card.authority.onLinkLoss` for that kind at once, through its controller, raises `connectivity.control-lost`, and records `system.authority.lease-expired`. `continue-mission` applies only while a mission with a stated end is running; otherwise it is `hold`. A lease is counted on the system's own clock from when the claim or renewal arrived: if the clock goes back, the lease ends.
    9. **Stop.** Stop (Part 6, Section 6), `halt` and other requests that only lower risk never need control. Stop ends an `autonomy` lease at once and applies its link-loss policy, as when a lease runs out (rule 24.8).
    10. `GET /authority` answers a `heart.authority`. `state` and the holder's `kind` and `leased` are `public`; the holder's principal, lease and times, the offer and the policy are `internal`. Claims, handovers, releases, reclaims and expiries are recorded as the `system.authority.*` events of Section 5.8 of this part.
25. **`safety`.** The machine's own safety system and requests to stop (Part 6, Section 9.4; [`safety.schema.json`](schemas/1.0/safety.schema.json), [`safety-stop-request.schema.json`](schemas/1.0/safety-stop-request.schema.json)).
    1. `GET /safety` answers a `heart.safety`: `stopped` (`public`: is the machine stopped by anything?), and, `internal`, `estop` (pressed or not), `protectiveStop` (with its `source`), `limits` (safety-rated speed or zone limits in force), `category` (the stop category in force), `heartStop` (a stop HEART asked for and its state), and `note`: "HEART's stop request is not a safety function". The values come from the machine; HEART only reports them.
    2. `POST /safety/stop` with `{"category": 0, 1 or 2, "reason"}` (default 1) needs scope `heart.operate`, no approval, no control of the machine (rule 24), and no `Idempotency-Key`. It MUST be passed on even when the system is `degraded` or `failing`, and while the gate would refuse other requests (stopped autonomy, a brain cut, maintenance). The answer is the `heart.safety` after the controller answered, with `heartStop.state` `requested`, `stopped` or `refused` and the controller's reason. It records `system.safety.stop-requested`.
    3. `POST /safety/release` releases only a stop HEART requested (`heartStop`). It is `hazardous` (6.3 rule 6). While an emergency stop or a protective stop from the safety system is in force it answers `409 conflict`: those are released at the machine, by its own means, never through HEART.
26. **`mission`.** A mission ([`mission.schema.json`](schemas/1.0/mission.schema.json)) is a plan of ordinary requests that the machine carries out by itself, so that it can work through a plan with little or no contact (Part 6, Section 9.5).
    1. **Steps.** Each step is a capability invocation `{"id", "capability", "arguments"}`, or a request to a machine module `{"id", "operation", "body"}`: `operation` is `"METHOD /path"`, with the path as sent, of a changing operation of rule 27 that the system offers (Section 13.1), and `body` is its request body. A step MAY add `preconditions` (checks, written as in 6.3 rule 6.4), read just before it is sent, as well as those of its target. Each step has a trigger: `at` (a time), `after` (a step id; the default is the step before) or `when` (a check, as preconditions are written), and `validForSec` (it is not started later than that after it became due), `timeoutSec`, and `onFailure`: `abort` (the default), `skip`, `hold`, `branch:<step id>` or `safe-mode`. After a branch the mission goes on with the steps after the target, in list order; it has finished when it reaches the end of the list. A mission has `endsBy`: when it is reached the mission aborts. A **timeline** is a mission whose steps all have `at` triggers (ECSS PUS service 11).
    2. **One approval.** `POST /missions` checks every step (the capability or operation exists, its arguments or body are valid, the caller may use it) and creates one `destructive` Action whose digest covers every step; the mission's `risk` shows the highest risk of its steps. A person approves the whole plan once, with proof of presence. A mission with a step that no allowlist, Playbook or Trial could reach still needs that approval: approving it is approving each step.
    3. **Each step still passes its checks.** When a step becomes due, its guards, interlocks, preconditions, `riskWhen` and control of the machine are checked as for any request; the gate is not asked again, except for a `hazardous` step, which waits, armed or not, for its own approval, arming and firing by a present person (6.3 rule 6), and the mission waits for it. The one exception is a pre-approved step (rule 26.9).
    4. **Control.** A system with the `authority` module runs a mission as the `autonomy` holder: starting it claims `autonomy` control with a lease that ends at `endsBy`, which the system never extends and which `limits.maxLeaseSec` does not bound. If someone else holds control, `start` answers `409 conflict`. A reclaim at the machine pauses the mission.
    5. **Controls.** Stop (Part 6, Section 6) and a reclaim at the machine pause a running mission. A pause stops the mission before its next step; a step already sent finishes. While automatic action is stopped, `start` and `resume` answer `409 autonomy-stopped`. `POST /missions/{id}/start` needs the mission's approval to be granted, and, if the mission says `simulateFirst`, a simulation since its last change. `pause` and `abort` need no approval and stop it before its next step. `skip` skips the current step (`write`). `resume` after a pause longer than the mission's `resumeWithinSec` (default 300) is `destructive` and needs a new approval.
    6. **No contact needed.** A running mission keeps going when the link to its operators is lost, if its `authority.onLinkLoss` for `autonomy` is `continue-mission`; it reports what happened when contact returns. Its progress is saved, so it continues after a restart of the HEART from the step it was on, or ends by its `onFailure` if that step's time ran out meanwhile.
    7. **Simulation.** `POST /missions/{id}/simulate` asks the host to run the steps against the machine's twin and returns the expected result of each step, touching nothing (`read`).
    8. A mission that ends without finishing raises `system.mission-failed`. Its events are the `tending.mission.*` events of Section 5.8 of this part.
    9. **Pre-approved hazardous steps.** Arm and fire need a person in contact within `armWindowSec` (6.3 rule 6). A machine across a delay longer than that, such as a spacecraft, cannot be armed and fired live. For such a machine, and only on a system that claims a standard product profile whose `missions.hazardousSteps` is `preapproved` (Part 8, Section 2), two people MAY approve one `hazardous` step of a mission on the ground, and the machine fires it at its time. Every other rule of this standard still applies to it.
        1. **What it is.** The step says `"preapproved": true` and has an `at` trigger and `validForSec`, at most `limits.maxValidSec`. Its **window** runs from `at` to `at` plus `validForSec`. An upload answers `400 invalid-request` when a `preapproved` step is not `hazardous`, has no `at` or no `validForSec`, or is sent to a system whose claimed profiles do not select `preapproved`. Only a `human` uploads a mission with a pre-approved step: any other initiator gets `403 capability-not-allowed`. A hazardous step without `preapproved` waits as rule 26.3 says.
        2. **Its own Action and digest.** A simulation of the mission (rule 26.7) gives each pre-approved step its own Action, the **step Action** (the step's `actionId`). Because the simulation creates what two people then approve, only a `human` simulates a mission that has a pre-approved step; any other caller gets `403 capability-not-allowed`. The step Action is `awaiting-approval`, with `missionId`, `step` (the step's id), `wouldSend` (exactly what the system will send for the step, as an armed Action shows it, 6.3 rule 6.2) and `expected` (the twin's expected result). Its initiator is the person who uploaded the mission. Its digest is worked out as for any Action (6.3 rule 1), with the step's capability and arguments, or its operation and body, as `operation` and `arguments`, and also covers `step`: `{"mission", "id", "at", "validForSec", "preconditions", "wouldSend", "expected"}` (`common.schema.json#/$defs/digestInput`). So an approval binds to exactly what the twin showed, at exactly that time and window.
        3. **A changed step needs new approvals.** A later simulation that gives a step another `wouldSend` or `expected` ends its step Action `cancelled`, with the approvals it had, and gives the step a new one. A proof for the old digest then answers `409 conflict` (the old Action) or `403 presence-invalid` (the new one). A step Action that has fired is kept.
        4. **Two people approve the step.** `POST /heart/v1/actions/{id}/decision` on the step Action, as for any Action, by two different `human` principals, neither of them its initiator. Each proves presence over its digest with `webauthn` or `ciba` (6.3 rule 2); `remote-site`, `fleet` and `device-button` answer `403 presence-invalid`. Each holds every qualification the target requires (6.3 rule 6.7; `403 not-qualified`). The same person twice answers `403 capability-not-allowed`, and so does the initiator. The approval of the mission itself (rule 26.2) is not one of the two. The first approval is recorded in `approvals`; the second leaves the step Action `approved`, not armed: it waits for its window. `deny` or `cancel` ends it, and the step then fails when it is due, with `409 conflict`.
        5. **It fires on board, at its time, at most once.** When the step is due, the mission fires its step Action, and nobody is asked again, only if all of these hold at that moment: the step Action is `approved`; the window is open; no lockout is in place (`409 locked-out`, rule 27.9); the machine is not stopped by its safety system or by a stop request (`heart.safety` `stopped`), and no cut of the brain (Section 7.4) is in force (`409 autonomy-stopped`); and every precondition of its target and of the step holds, on values read at that moment (`409 precondition-failed`; a check that cannot be read fails); and what the system would send now is exactly the approved `wouldSend`, so a step whose capability definition, arguments or body changed after its approvals does not fire (`409 conflict`). Its guards, interlocks, `riskWhen` and control of the machine are checked as for any step (rule 26.3). These checks are made once: while they are under way, and once the step Action has fired, the step is never fired again, and a reading that comes back after the step's `timeoutSec` sends nothing; the step Action then ends `failed`. A step that is due and not yet `approved` waits for its approvals while its window is open. When it does not fire, nothing is sent, its step Action ends `failed`, or `expired` once the window has closed (`409 expired`), with the problem code, and the step follows its `onFailure`. Stop cancels the step Action, as it cancels every Action that waits (Part 6, Section 6). A pause or a reclaim stops the mission before the step (rule 26.5), and after a resume the step fires only inside its window. Aborting the mission cancels every step Action that has not fired. A step Action moves from `approved` to `running` once and never back, also across a restart (rule 26.6), so it fires at most once.
        6. **Stages and record.** The step Action records its stages (6.3 rule 8): `accepted` when it is checked at its time, `started` when it is sent, and `completed` or `failed`. The system records each firing, and each pre-approved step that did not fire, as `tending.mission.step` with the step's digest. A system with the `recorder` module also freezes the black box then (rule 27.7), so the record of a hazardous command sent with nobody in contact is kept.
        7. **Never automatic otherwise.** No rule, Playbook, AI or peer uploads, simulates or approves a pre-approved step, so none creates one. Outside a profile that selects `preapproved`, every hazardous step keeps needing its live approval, arming and firing (rule 26.3). The machine's own fault protection stays outside HEART, as Part 6, Section 9 says: a pre-approved step is a request to the machine's controller, which may refuse it.
27. **Machine modules** (`motion`, `zones`, `maps`, `tools`, `power`, `redundancy`, `recorder`, `operator`, `permits`, `environment`; Part 6, Section 9.6). Each answers its `GET` with its message ([`motion.schema.json`](schemas/1.0/motion.schema.json) and the others of the same names), whose values come from the machine. Every changing operation is a request to the machine's controller, which carries it out and may refuse it; every one that changes the machine's motion, tools, power or units is `physical`. The risk in Section 13.1 is the least each may have: `riskWhen` and a product profile (Part 8) can raise it, never lower it.
    1. **`motion`.** Goals, not trajectories: the controller plans and moves. `POST /motion/goal` takes `{"place"}`, `{"pose"}` or `{"waypoints"}` and `maxSpeed`; `POST /motion/home` and `POST /motion/jog` (`{"axis", "step"}`) move too. All three need control of the machine (rule 24) and `Heart-Valid-Until` (6.3 rule 7); for `jog` at most 1 second ahead. `POST /motion/hold` lowers risk: it needs no approval and no control, and is passed on whatever else is happening. `PUT /motion/limits` lowering any limit is `write`; raising any is `destructive`.
    2. **`zones`.** `PUT /zones/{id}` with a zone ([`zones.schema.json`](schemas/1.0/zones.schema.json)): adding a `no-go` or `speed` zone, or lowering a zone's `maxSpeed`, is `write`; changing a zone's shape or kind, raising its `maxSpeed`, or making it inactive is `destructive`, as is `DELETE /zones/{id}`. A zone the machine's own sensing keeps (`source: machine`, such as people present) cannot be changed or removed through HEART. Leaving the allowed area raises `system.zone-breach`.
    3. **`maps`.** `POST /maps/{id}/activate` is `write` while the machine stands still and `hazardous` while it moves (`motion.state` other than `idle`, `holding` or `stopped`). Losing localisation raises `sensors.localization-lost`.
    4. **`tools`.** `POST /tools/{id}/{op}` with `op` one of `attach`, `detach`, `enable`, `disable`, `check`. `detach` of a tool holding a load is `hazardous`.
    5. **`power`.** `PUT /power/mode` (`performance`, `balanced`, `eco`, `survival`), shedding and restoring loads, and `POST /power/dock` (which needs control and `Heart-Valid-Until`) are `write`. Drawing more than the budget raises `power.budget-exceeded`; entering survival mode raises `power.survival`.
    6. **`redundancy`.** `POST /redundancy/{unit}/{op}` with `switch-to`, `isolate` or `restore` is `destructive`. Switching over automatically stays in the controller; HEART reports it as `system.redundancy-switched`.
    7. **`recorder`.** The black box keeps the last `retentionSec` of what the machine did, tamper-evident like the audit log and kept through power loss. `POST /recorder/freeze` keeps a stretch of it and needs no approval; the system freezes it by itself on a `critical` Arrhythmia, on a stop request (rule 25), and when a pre-approved step fires or does not fire (rule 26.9). `GET /recorder/export` passes the Valve and answers the machine's own record of a frozen stretch; it is not the personal-data export of module `privacy`, and what it shows of people follows rule 27.11. Nothing in this module erases a recording.
    8. **`operator`.** Sign-in and sign-out at the controls are `write`. A sign-in counts only on the local interface, where it is a person at the machine (rule 24.2); over the network it answers `403 capability-not-allowed`. Everything about a person is `private`.
    9. **`permits`.** `POST /permits` places a lockout or tag; it lowers risk and needs no approval. While any lockout is in place, every `physical` request answers `409 locked-out`, before anyone is asked to approve it and again before it is sent, from anyone, missions and Playbooks included. `POST /safety/release` counts as physical here. Requests that lower risk still pass (`POST /motion/hold`, `POST /safety/stop`), and so does the removal of the lockout itself. A link-loss policy that would move the machine (`return-home`, `finish-task`, `continue-mission`) becomes `hold` while a lockout is in place. `DELETE /permits/{id}` is `hazardous`, and only the person who placed it may remove it (`403 capability-not-allowed` otherwise). A lock on the machine itself (`kind: physical`) is reported by the machine and can never be removed through HEART.
    10. **`environment`.** Readings such as wind, rain, temperature, dust or radiation, usable in preconditions and `riskWhen` by name (`environment.<name>`).
    11. **Streams.** A property that is a camera, lidar or microphone stream is marked `stream: true`. A stream that may show people (`mayShowPeople: true`) is `private` unless the machine removes or blurs people at the source (`redaction: on-device`), and a stream is never sent to a monitor site.
