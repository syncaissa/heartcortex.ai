# HEART-CORTEX API Standard 1.0

**How to access a HEART-Embedded System, so that every product speaks the same language**

**Author:** M. K. Patil
**Track:** Track 1: Sections 5.1 and 13.1 (the operation tables), and the Section status table to find where each rule now lives (Parts 1 to 8). Track 2 adds Section 5.6 (error codes). Track 3 adds 7.4 (the brain switch; read the HEART Kill Switch document first). The other sections are pointers.
**Machine-readable contract:** [`openapi/heart-api-1.0.yaml`](openapi/heart-api-1.0.yaml), [`schemas/1.0/`](schemas/1.0/)

> **Status:** HEART-CORTEX 1.0 Candidate. Normative only for the sections the section-status table below marks "Normative here"; every other section is informative and keeps its number because code, tests and other documents cite it. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final"). Its security rules are explained in [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md).
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

If this document and a schema or the OpenAPI file disagree, treat it as a defect and report it. Part 1, Section 5.8 gives the standard engineering term for each HEART term used here.

### Section status

Each requirement is normative in exactly one place. For a section marked "Normative here", this document holds the requirement; where a Part explains the same subject in plain words, the Part points here and this section is the one that applies. For a section whose normative text is in a Part, this section is informative: it is kept so that its number, cited elsewhere, still leads somewhere.

| Section | Status |
|---|---|
| 1 Scope, 1.1 Design principles, 1.3 Completeness | Informative. The principles are stated normatively in Part 1, Section 10 |
| 1.2 Roles | Normative here (terms; Part 1, Section 5.1, defines the rest) |
| 2 Feature Sets, 2.1 Modules | Normative text in Part 1, Section 14.1, rules 1 to 6; these sections are informative and kept for their numbering |
| 3 The envelope (3.1 to 3.4) | Normative text in Part 3, Sections 2, 3, 4 and 10; these sections are informative and kept for their numbering |
| 4 Privacy: the Valve (4.1 to 4.5) | Normative text in [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4, with the same numbers; this section is informative and kept for its numbering |
| 5.1 Operations, 5.6 Errors | The two tables are normative here. The rules around them are in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.2, 4.7 and 5 |
| 5.2 to 5.5 Discovery, Pulse, Rhythm, Requests and responses | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 3.1 and 4, with the same rule numbers; these sections are informative and kept for their numbering |
| 6.1 Minimum Tending | Normative text in Part 2, Section 4, "A1: Aware"; this section is informative and kept for its numbering |
| 6.2 Capabilities | Normative text in Part 3, Section 3.5; this section is informative and kept for its numbering |
| 6.3 Invoking and approval | Normative text in Part 6, Sections 2.3, 2.4, 3.2, 3.6 (rules 1 to 8, same numbers), 4.1 and 4.2; this section is informative and kept for its numbering |
| 6.4 Standard names | Normative text in Part 3, Section 6; this section is informative and kept for its numbering |
| 7.1 Ask, 7.2 Reason, 7.3 Models propose, systems decide | Normative text in Part 6, Sections 5.5, 5.6 and 5.1 (same rule numbers), and Part 7, Section 7.3; these sections are informative and kept for their numbering |
| 7.4 The Command Center and the brain switch | Normative; lean requirements in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) |
| 8.1 Push and subscribe, 8.2 Authentication | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 6, 7.1 and 8, with the same rule numbers; these sections are informative and kept for their numbering |
| 9.1 to 9.5 Port, address, Gateway, Unix socket, MQTT | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 2, 3.2, 3.3, 9, 10 and 11, with the same rule numbers; these sections are informative and kept for their numbering |
| 9.6 `in-process` | Normative text in Part 4, Section 2; this section is informative and kept for its numbering |
| 10 Security requirements, 10.1 Device identity and signed Cards | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 7.2 to 7.6, with the same rule numbers; the threat list is Part 6, Section 10; these sections are informative and kept for their numbering |
| 11 Evolving | Normative text in Part 6, Section 7, same rule numbers; this section is informative and kept for its numbering |
| 12 Host interface | Informative |
| 13.1 Operations | Normative here. Part 3, Section 8, lists the modules |
| 13.2 Rules for particular modules | Normative text in Part 3, Section 14, same rule numbers; this section is informative and kept for its numbering |
| 13.3 Fleet commands, 13.4 Autonomy control | Normative text in Part 6, Sections 8 to 8.3, and Part 2, Rule 1 and Section 7; these sections are informative and kept for their numbering |
| 14 Custom requests | Normative text in Part 8, Section 9 (14.*n* is 9.*n*, same rule numbers); these sections are informative and kept for their numbering |
| 15 Physical and safety-related systems | Normative text in Part 6, Section 9; this section is informative and kept for its numbering |
| Appendices A, B and D | Informative |
| Appendix C References | Informative |

---

## 1. Scope *(informative)*

A *HEART-Embedded System* (a **system**) is an application, service or device that carries a HEART. This standard defines how anything outside a HEART talks to it:

- how to find a system and learn what it can do
- how to read its health and history
- how to receive its alerts
- how to ask it questions and request actions
- how it reaches cloud models in a provider-neutral way
- how it proves what data left it

It does not define which models to use or how to detect problems. What must sit inside a system is defined by the companion [HEART Core Standard](HEART-Core-Standard-1.0.md). Any two conforming systems can exchange status, events and capabilities without custom integration. That is the only goal.

### 1.1 Design principles

*(informative; Part 1, Section 10, states the principles: build on what exists, private unless allowed, models suggest and systems decide, and the others)* Three more guide this API:

1. **One read is enough.** A client that knows nothing about a product can learn its health with one unauthenticated `GET`.
2. **Small systems count.** A browser tab with no server must be able to conform (see Section 9).
3. **Nothing fast waits for anything slow.** No layer waits on a slower one. A HEART notices, alerts and stops without waiting for its Hub or a network. A Hub stores, shows and relays without waiting for an AI model. A slower layer's answer is used when it arrives, and refused when it is too old.

### 1.2 Roles

| Role | Meaning |
|---|---|
| **System** | Carries a HEART and implements this API in one of its Feature Sets. |
| **Consumer** | Anything calling the API: a dashboard, a person's tool, an agent. |
| **Peer** | A system acting as a consumer of another system. |
| **HEART Gateway** | Serves many systems through one port, routing by system ID (Section 9.3). |
| **Reasoning Gateway** | An organisation's proxy implementing `POST /heart/v1/reason` in front of model providers (Section 7.2). |

### 1.3 Completeness: every request has a home

*(informative)*

The six primitives (Discover, Read, Write, Invoke, Observe, Transfer) and the five-step ladder that gives every request a route are explained in Part 1, Sections 8 and 9; Appendix A maps the primitives to W3C Web of Things and OMA LwM2M. In this document the ladder's steps are: standard operations (Sections 5 and 13), standard names (Section 6.4), custom definitions (Section 14), vendor paths (Section 14.7) and native passthrough (Section 14.6), which accepts any request a device's protocol can express.

---

## 2. Feature Sets

*(informative: the normative text is [Part 1](HEART-Part-1-Basics-1.0.md), Section 14.1, rules 1 to 4)*

### 2.1 Modules

*(informative: the normative text is [Part 1](HEART-Part-1-Basics-1.0.md), Section 14.1, rules 5 and 6)*

---

## 3. The envelope

### 3.1 Format

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 2, which gives the envelope's attributes and their requirements)*

### 3.2 Message types

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3)*

### 3.3 Standard vocabularies

*(informative: the vocabularies are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 4, with the Rhythm categories in Section 3.3)*

### 3.4 Compatibility rules

The rules of this section are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 10: rules 1 to 3 here are rules 1 to 3 there, and rule 4 here is rule 5 there.

---

## 4. Privacy: the Valve

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4, with the same subsection, rule and step numbers: "API Standard 4.3 rule 2" and "Part 5, Section 4.3 rule 2" are the same rule.

### 4.1 Levels and clearance

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.1.

### 4.2 How a field gets its level

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.2, steps 1 to 4, in the same order and with the same numbers.

### 4.3 Filtering rules

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.3, rules 1 to 5, in the same order and with the same numbers.

### 4.4 Model egress

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.4.

### 4.5 Receipts

The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.5, rules 1 to 3, in the same order and with the same numbers.

---

## 5. The HTTP API

### 5.1 Operations

The base path is `/heart/v1`, on port 43278 by default (Section 9.1). Full definitions are in the OpenAPI file.

| Method and path | Purpose | Lowest Feature Set |
|---|---|---|
| `GET /.well-known/heart-card.json` | Discover the system (public Card) | Basic |
| `GET /heart/v1/pulse` | Current Pulse | Basic |
| `GET /heart/v1/arrhythmias` | List alerts | Basic |
| `GET /heart/v1/arrhythmias/{id}` | One alert | Basic |
| `GET /heart/v1/actions` | List actions, newest first. Offered by every system that can create an Action (Section 2) | Basic |
| `GET /heart/v1/actions/{id}` | One action. Offered as above | Basic |
| `POST /heart/v1/actions/{id}/decision` | Approve, deny or cancel. Offered as above | Basic |
| `GET /heart/v1/card` | Card at the caller's clearance | Connected |
| `GET /heart/v1/rhythm` | Event history, or a live stream | Connected |
| `PATCH /heart/v1/arrhythmias/{id}` | Acknowledge, resolve or silence an alert (the alarm life cycle of IEC 62682 and ISA-18.2: raise, acknowledge, shelve, resolve) | Connected |
| `POST /heart/v1/ask` | Ask the HEART a question | Connected |
| `POST /heart/v1/inbox` | Receive a message from a peer | Connected |
| `GET /heart/v1/subscriptions` | List webhook subscriptions | Connected |
| `POST /heart/v1/subscriptions` | Subscribe a webhook | Connected |
| `DELETE /heart/v1/subscriptions/{id}` | Remove a subscription | Connected |
| `PATCH /heart/v1/subscriptions/{id}` | Pause or resume a subscription (`{"paused": true}`) | Connected |
| `GET /heart/v1/receipts` | Valve receipts | Connected |
| `GET /heart/v1/capabilities` | Search capabilities (`q`, `kind`, `risk`) | Connected |
| `GET /heart/v1/capabilities/{name}` | One capability | Connected |
| `POST /heart/v1/arrhythmias` | Report a problem to the system | Connected |
| `GET /heart/v1/subscriptions/{id}` | One subscription | Connected |
| `POST /heart/v1/capabilities/{name}/invoke` | Invoke a capability | Full |
| `GET /heart/v1/evolution` | Model pins and regression results | Full |
| `POST /heart/v1/reason` | Provider-neutral reasoning | Reasoning Gateway only |
| `GET /heart/v1/systems` | Every hosted system's HEART Card | HEART Gateway only |

Section 13 lists the further operations of the optional modules.

The rules for these operations (their risk, scopes, and changing or silencing an alert) are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.2 and 4.7. The rules for changing an alert keep their numbers: "API Standard 5.1 rule 2" is Part 4, Section 4.7 rule 2.

### 5.2 Discovery

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.1.

### 5.3 Pulse

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 4.8, rules 1 to 3, in the same order and with the same numbers.

### 5.4 Rhythm

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.4 and 4.5. Event names are in Part 3, Section 3.3.

### 5.5 Requests and responses

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.1 (version), 4.3 (retries, caching, tracing and security headers), 4.4 (paging) and 4.6 (rate limits).

### 5.6 Errors

The rule that every error is an RFC 9457 problem with a stable `code` is [Part 4](HEART-Part-4-Connections-1.0.md), Section 5. This table lists the codes. Each error uses its code and HTTP status as given here.

```json
{
  "type": "https://heartcortex.ai/problems/insufficient-clearance",
  "title": "Insufficient clearance",
  "status": 403,
  "detail": "Reading rhythm requires internal clearance.",
  "code": "insufficient-clearance"
}
```

| Code | HTTP | Meaning |
|---|---|---|
| `invalid-request` | 400 | Body or parameters fail the schema. |
| `unsupported-version` | 400 | Major version not supported. |
| `unauthenticated` | 401 | Credentials missing or invalid. |
| `insufficient-clearance` | 403 | Clearance or scope too low. |
| `capability-not-allowed` | 403 | This kind of caller may not make this request: the capability's or operation's `callers` excludes it, the request needs a `human` (such as deciding, raising the autonomy ceiling `max` or adopting a Playbook), or the approver is the Action's initiator. |
| `presence-required` | 403 | Approving, or a person's destructive or physical action, needs proof of presence for this Action's digest (6.3). |
| `presence-invalid` | 403 | The proof of presence did not verify (6.3). |
| `token-not-bound` | 401 | Over a network, the token must be bound to the caller's key (8.2). |
| `signature-required` | 403 | A Connected or Full system must sign the Card it joins with (10.1). |
| `signature-invalid` | 403 | The Card's signature does not verify (10.1), a brain lease or signal is not signed with the pinned Command Center key or is for another system (7.4), an offline audit is not signed with the device's pinned identity key (HEART Command Center 1.0), or an update's manifest or payload does not verify (13.2 rule 4). |
| `identity-changed` | 409 | The system joined before with a different identity key (10.1). |
| `valve-blocked` | 403 | The Valve refused to release the data. |
| `autonomy-stopped` | 409 | Refused because autonomous action is stopped. |
| `guard-failed` | 409 | A guard or interlock refused the command (Section 14.4). |
| `precondition-failed` | 409 | A hazardous Action's precondition does not hold, or cannot be read (6.3 rule 6.4). |
| `arm-expired` | 409 | An armed Action was fired after its window (6.3 rule 6.3). |
| `not-qualified` | 403 | The caller's token lacks a qualification the capability requires (6.3 rule 6.7). |
| `expired` | 409 | The request arrived, or would have been carried out, after its `Heart-Valid-Until` (6.3 rule 7). |
| `locked-out` | 409 | A lockout is in place, so no physical request runs (13.2 rule 27.9). |
| `not-control-holder` | 409 | The request needs control of the machine, and the caller does not hold it, or its lease has ended (13.2 rule 24). |
| `caller-not-allowed` | 403 | A Proposal names a target whose `callers` excludes `ai` (Core Standard 7.3). It is used only for Proposals: a caller's own request gets `capability-not-allowed`. |
| `not-found` | 404 | No such resource, or the caller may not know it exists, such as a property above the caller's clearance, for reading and for writing. |
| `conflict` | 409 | Invalid state, such as deciding a finished action, an `actionId` that was already used (6.3), or writing a read-only property. |
| `idempotency-conflict` | 422 | Key reused with a different body. |
| `out-of-range` | 422 | A value is outside the allowed range or envelope (13.2). |
| `cannot-undo` | 422 | A Trial was refused because its change cannot be undone, or the current value is unknown (13.2). |
| `budget-exceeded` | 429 | AI cost limit reached. |
| `rate-limited` | 429 | Too many requests. |
| `internal-error` | 500 | Unexpected failure. |
| `native-failed` | 502 | The device or native protocol returned an error. |
| `native-timeout` | 504 | The device did not answer in time. |
| `not-implemented` | 501 | Above this system's Feature Set, or in a module it does not offer. |
| `model-unavailable` | 503 | No permitted model can answer. |
| `system-unreachable` | 503 | A HEART Gateway could not reach the hosted system. |

---

## 6. Tending

### 6.1 Minimum Tending (every Feature Set)

*(informative: the normative text is [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Section 4, "A1: Aware", points 1 to 6, with tests `P2-A1-1` to `P2-A1-4`)*

### 6.2 Capabilities

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3.5)*

### 6.3 Invoking and approval

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md): the gate, the allowlist, the human envelope and "One value, one target" in Section 2.3, with their lists numbered as here; every state change in Section 2.4; the decision and the time limit in Section 3.2, items 3 and 4; rules 1 to 8 in Section 3.6, in the same order and with the same numbers; changes to authority in Section 4.1; deferred actions in Section 4.2, rules 1 to 3. [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3.6, gives the Action's states)*

### 6.4 Standard names

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 6; naming the `halt` of each part is in [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Rule 1)*

---

## 7. AI: reasoning through a standard format

### 7.1 Ask

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.5, rules 1 to 4, with the same numbers)*

### 7.2 Reason

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.6, rules 1 to 7, with the same numbers)*

### 7.3 Models propose, systems decide

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.1, rules 1 and 2, and [Part 7](HEART-Core-Standard-1.0.md), Section 7.3, for proposed actions that change state)*

### 7.4 The Command Center and the brain switch

> **Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md).** The lean requirements of the kill switch (KSR-1 to KSR-61), with its persistence guarantee, reset classes, timing per class and conformance classes, are in HEART Kill Switch 1.0. This section keeps the detailed numbered rules the device judges by. They stay normative, keep their numbers, and are cited by code, tests and HEART Kill Switch 1.0.

A model can be jailbroken, poisoned or simply wrong, a provider can be compromised, and a new model version may behave in ways nobody has yet watched. Trust in a model is earned by watching what it does, never assumed because an earlier version behaved well. The `brain` module lets someone outside the device take its brain away, even when the device cannot be reached, and without the brain's agreement (the profile is [HEART Command Center 1.0](HEART-Command-Center-1.0.md); the one-page picture is [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md)).

**Three objects, one rule.** The switch has three signed objects, each with one job:

| Object | Its only job | Signed by | Ends |
|---|---|---|---|
| **Lease** ([`brain-lease.schema.json`](schemas/1.0/brain-lease.schema.json)) | Permission to use the brain, for a short time | The Command Center's lease key | By itself, on the system's monotonic clock |
| **Cut** ([`brain-signal.schema.json`](schemas/1.0/brain-signal.schema.json)) | Takes permission away, and stays | Anyone entitled to cut (rule 8) | By its Lift; a provisional cut also by lapsing after 24 hours (rules 10.3 and 10.5) |
| **Lift** ([`brain-lift.schema.json`](schemas/1.0/brain-lift.schema.json)) | Removes **one** cut, named by its ID | The authority rule 13 names for that cut | |

**The rule:** a system MAY consult a brain only while it holds a valid Lease **and** no Cut is in force for that model and use. **A Lease never removes a Cut.** Only a Lift does, and a Lift removes only the Cut it names.

#### The Command Center and the lease

1. **The Command Center.** A Command Center is a Reasoning Gateway (Section 7.2) with a switch. For a system with the `brain` module it is the only way to a brain: it holds the model keys, checks and signs every answer, gives out leases, and can cut them. A system trusts the one Command Center in `card.brain.commandCenter` (`{url, keys: {lease, cut, lift, answer, decision?}}`), whose keys it pinned at its first hello (HEART Command Center 1.0, Section 2) or through a move (rule 18). It also trusts the threshold root it pinned, if any (rule 16), and every cut authority it pinned, for cuts only (rule 8). Under a root, the lease, lift and answer keys it accepts are exactly these pinned keys, each with its certificate. A system with an empty or malformed `card.system.id` does not start its `brain` module. Anyone may run one. The reference Command Center is `https://heartcortex.ai/commandcenter`.
2. **Required at A3 and above.** A system that may reach Autonomy Level 3 or higher with a brain MUST offer the `brain` module and get its brain only through its Command Center (Part 2). A system whose configuration gives it a model (a Model Slot, or any other use of a brain) at a promised Autonomy Level of A3 or above MUST have the brain switch configured: the `brain` module with its Command Center. Otherwise its Core refuses to start, with a message that says so. Below A3 it is optional. A system with no brain needs none. A system that runs a model on the device itself MUST also meet its kill switch class (`card.brain.class`, KS-0 to KS-3, [HEART Warden 1.0](HEART-Warden-1.0.md)): from KS-1 up, a Warden, not the Core, holds the AI's power and judges every Lease, Cut and Lift (rule 20). The system states its class to its Command Center as member `class` in its hello and in every renewal body; absent means `KS-0`, and the Command Center gives no lease without a valid Warden status to a system that states KS-1 to KS-3 (HEART Command Center 1.0, Sections 2 and 3).
3. **The lease.** `{type: "lease", system, lease, nonce, cutEpoch, models, uses, issuedAt, expiresAt}`, signed with the pinned lease key (rule 17). `uses` is any of `explain`, `serve`, `propose`, `plan` and `chat`. A lease MAY also carry `fresh: true`, which erases the brain's store (rule 24), and, the first time it names a new policy, `policyProof` (rule 3.5). A system MUST accept a lease only when:
   1. it answers the system's **current renewal**: `nonce` is the fresh random value the system sent in its renewal, or that its Warden issued, at most 600 seconds ago (600 included), and it decodes to at least 16 bytes. A nonce is used up only by a lease the system accepts, and never again. So no lease can be signed in advance, saved, replayed, or moved to another machine;
   2. `cutEpoch` equals the number of cuts the system has recorded (rule 9.3). A lease signed before a cut names an older epoch and is refused, so a lease in flight when a cut arrives is useless (fencing);
   3. `issuedAt` is not more than 5 minutes ahead of the system's clock, when that clock is synchronised (rule 17), the same window the witnesses allow a head's `at` (rule 14); on an unsynchronised clock `issuedAt` is not checked, and the lease is judged on the rest. A Warden applies the same rule on its own trusted time (rule 20); under a root its trusted time may be its time floor, the newest witnessed head it saw, which can be a few minutes old. On a system with a Warden, a witnessed head carried by the lease and verified under the pinned witness quorum counts as trusted time for this check (HEART Warden 1.0, Section 5 rule 6). A refused lease changes nothing, so a lease dated ahead never locks out a later honest one;
   4. it is for this system; it names only models and uses in the system's configuration (each model matches a configured model and each use is a configured use, rule 9.2); its `scope`, when present, matches the system's facts, and under a root `scope` is required and lies within a scope of its certificate (equal, under `all`, or `model:<id>@<version>` under `model:<id>`); and its signature and certificate check (rules 16 and 17);
   5. under a Command Center that names one, `policy` is `{id, approvedAt, expiresAt}`, with `expiresAt` at most 30 days after `approvedAt`, and `expiresAt` has not passed on the system's trusted time (rule 16; not checked while the system has no trusted time). Once a system has accepted a lease that carries `policy` from its Command Center, it refuses that Command Center's leases without one (HEART Command Center 1.0, Section 4.8).

      **A person's approval travels with the policy.** The first lease under a new `policy.id` carries `policyProof`: the policy, its `policy` entry's inclusion under a fresh head (rule 10.6), and the approvers' signed approvals (HEART Command Center 1.0, Section 6.4 rule 5) with their `passkey` entries' inclusion. Under a root the system checks them itself: each approval's challenge is the digest of the policy's canonical action, each credential's `passkey` entry is in the log, and the approvals come from the system's owner or from two persons of different accounts (HEART Command Center 1.0, Section 4.8 rule 3). Without a root it checks the approvals of owner credentials it enrolled itself, and takes an operator's approval on the Command Center's word (HEART Command Center 1.0, Section 4.5 rule 2). It then keeps only the `policy.id` as proven; a later lease under that id carries only `policy`. Once a system has accepted a lease with `policyProof` from its Command Center, it refuses that Command Center's leases that name a new `policy.id` without one (renewal `protocol: 3`).
   
   The system counts the lease on its **monotonic clock** from the moment it accepted it, for at most `expiresAt − issuedAt` and at most `card.brain.maxLeaseSec`; a wall clock that jumps can never lengthen it. A lease longer than the cap is not refused for that: the system, and its Warden with its own cap, clamp it to the cap. `card.brain.maxLeaseSec` is at most 300 on a system with any `physical` capability or of class KS-2 or KS-3, and at most 3600 otherwise; no setting raises these ceilings, and a Part 8 profile the system claims may set a lower one (`brain.maxLeaseSec`). **The Command Center pulls the switch by not renewing.** A brain lease is a lease in the sense of Gray and Cheriton (1989), with a fencing epoch: authority that lapses unless renewed, and that a cut makes stale at once.
4. **No keys on the device.** A system with the `brain` module MUST hold no model provider keys (AI mode `org-proxy` only).
5. **Signed answers.** Every brain answer, a Reason response or a Proposal, carries `signed`: the Command Center's answer-key signature (rule 17) over `{type: "answer", system, lease, requestDigest, answerDigest, model, at}`, where `requestDigest` is the SHA-256 of the canonical request the system sent and `answerDigest` that of the answer without `signed`. The system MUST reject an answer that is unsigned, signed with another key, for a request it did not send or already answered, under a lease other than its current one (or the one that lease replaced, until that one would have ended), from a model or for a use the lease does not name, or for a model or use under a cut. It records `ai.answer-rejected`, counts it in `rejectedAnswers`, and does not use it. Under a root, the answer key is certified for `answer` (rule 16): the lease wrapper carries `answerCertificate`, a logged certificate for the pinned answer key, and the system verifies answers under that lease with it; every answer under a lease without one is rejected. A signed Proposal is delivered as the body of `POST /heart/v1/tending/proposals` exactly as signed (Core Standard 7.3).
6. **Local models.** A model on the device itself is loaded only under a lease that names it with `local: true`, its version and its file's `sha256`, and only after the loader has hashed the file and found that value. Without one it stays unloaded. Its answers are accepted only when signed by a runtime key that the Warden (or, at KS-0, the Core) releases; on a system with a Warden the Core alone never releases it, and the Warden reports the measured hash in its status (HEART Warden 1.0, Section 5 rule 9) while the lease holds, over the same fields as rule 5. The lease's `countersign` says, per use, how answers are trusted: `answer` sends each local answer to the Command Center to be signed as in rule 5; `lease` trusts the runtime's signature while the lease lasts. `propose` and `plan` are always `answer`. A cloud model's answers are always signed one by one. A peer's brain is a brain like any other.
7. **Brainless.** When there is no valid lease, or cuts cover everything the lease names (every model it names revoked, by `revoke-model` or a `model:` scope, or every use), the system is **brainless** at once, and on a system with a Warden the Warden cuts the AI's power as for a lapse (rule 20) (Core Standard 7.8): it consults no brain, cancels every Proposal and `ai` Action still waiting for approval, undoes a running Trial whose plan came from a brain, and goes on with its brainless service (`card.brain.brainlessService`): Recall, Playbooks a person adopted, Minimum Tending, and Actions a person approved. Pulse `autonomy.limitedBy` becomes `brain-cut` wherever that lowers the current level below the promised one (Part 2, Section 7). It raises `ai.lease-expired` or `ai.brain-revoked`. These events and `autonomy.limitedBy` go to the HEART side and to people only, never to the brain (rule 23).

#### Cuts: they take away, and they stay

8. **Who may cut. Any one is enough.** A cut is a signed `{type: "cut", id, kind, scope, at}`, with optional `cut` (category, default `controlled`), `by`, `system`, `model`, `use`, `confirms`, `trip`, `drill`, `mark`, `safety`, `broadcast`, `key` and `reason`. Its wrapper is `{signal, signature, log?, certificate?, rollout?, reach?, approvals?}`. `mark`, 32 bytes in base64url, is required on every cut by the Command Center's cut key from a Command Center that sends `policy` in its leases (rules 3.5 and 9.7); `rollout` carries a broad cut's later step (rule 9.8); `reach` the system's place in the cut's reach (rule 9.9); `approvals` the signed approval of the person who signed a wide cut that another asked for (HEART Command Center 1.0, Section 6.4 rule 5). `safety: true` marks a **safety cut** (rule 13.2). It is sent to `POST /heart/v1/brain/signal`, relayed by anyone unchanged, or carried in a renewal's reply. `kind` is `brain-off`, `revoke-model`, `revoke-use` or `autonomy-stop`. A system accepts a cut from these signers, and from no others:

    | Signer | Role (`by`) | Its scopes |
    |---|---|---|
    | The Command Center's pinned cut key | `command-center` | `all`: the systems it serves; its cuts lapse after a day (rule 10.5). Under a root, only `device:<this system>` and `owner:<its owner>`, and only with its root certificate for `cut` (rule 16): its broad switch is a hold (rule 10.1) |
    | The owner's cut key in `card.brain.cutAuthorities` | `owner` | Any scope that matches this system; an owner's cut is never wide |
    | A cut authority in `card.brain.cutAuthorities` | `cut-authority` | Its pinned `scopes`. When its entry has no `scopes` member: `device:<this system>`. With `scopes: []`: no scope, so that authority cannot cut anything |
    | A key certified for `cut` or `wide-cut` under the system's root (rule 16) | `cut-authority` | Its certificate's scopes |
    | The root key itself | `root` | `all` |

    The last three rows are the **cut authorities** of the rules below: a key pinned as a cut authority, a key certified for `cut` or `wide-cut` other than the Command Center's pinned cut key, and the root key. The owner's key, the Command Center's cut key (its tripwires included) and the system's own cuts are not.

    `by` is optional; when present it MUST name the role of the key that signed, or the cut is refused. `trip: true` marks a Command Center tripwire, and is ignored from any other signer. A **broadcast** carries `broadcast: {notAfter}`, at most 7 days after `at`, and no `system`: a `brain-off` for every system its `scope` reaches. Only a cut authority or the root may broadcast. A cut needs no token and no approval. **No cut can raise anything**: none can restore a brain, add a model or use, raise autonomy, approve an Action or change a setting.
9. **How a system applies a cut.**
   1. **No time check.** A cut whose signature verifies, whose signer may cut this system (rule 9.2), and whose `id` it has not seen is applied at once, whatever its `at` says and whether or not the system's clock is set. Time only ends a broadcast's offer: a system that has not yet heard a broadcast refuses it after `notAfter` when its clock is synchronised (rule 17), and does not check `notAfter` on an unsynchronised clock; clock or not, it refuses a broadcast whose `at` is more than 7 days older than the newest `at` it holds from that signer. An old broadcast heard by a system with no clock can only cut, and is lifted by its own rule.
   2. **Authority comes from the signer, not the message.** `scope` is required, and it governs. A cut's `scope` MUST lie within one of its signer's scopes: equal to it, or under `all`, or `model:<id>@<version>` under `model:<id>`. A cut whose scope is this system's own `device:<id>` (not `owner:`, and never a lease) is accepted from a signer when the system's facts fall inside one of that signer's scopes, so a fleet's authority may cut one device of its fleet; under a root such a cut from a cut authority is still wide (rule 10.1), with its log, its limits and its Lift. The owner may name any scope that matches this system. The system obeys a cut only when its own facts fall inside the cut's `scope`. Its facts come from its configuration alone, never from a lease or a message: its ID (`card.system.id`, at most 128 bytes for a system with the `brain` module, so that `device:<id>` is a scope; with a longer, empty or malformed ID the module does not start, and a lease, Lift or signal naming such an ID is refused with `400`), owner (`card.brain.owner`), fleets (the values of `card.labels`), profiles (`card.profiles`), maker (`card.system.maker`), models (`card.brain.models`, each `{id, version?}`, where no `version` means every version) and uses (`card.brain.uses`). A fact its configuration does not state matches no scope. `model:<id>` matches a configured model with that `id`; `model:<id>@<version>` one with that `id` and that version or no version. One grammar, everywhere: `device:<id>`, `owner:<id>`, `fleet:<label>`, `profile:<name>`, `maker:<id>`, `model:<id>` (every version) or `model:<id>@<version>`, `use:<name>`, `all`. Otherwise `403 signature-invalid`.
   3. **It stays.** The system adds the cut to its **cut set** (ID, signer, role, scope, kind, the time it heard it on its monotonic clock, and for wide cuts its log position) and raises its **cut epoch** by one. A cut ends the use of the current lease at once. A cut that leaves the system brainless (rule 7: a `brain-off`, or a cut after which cuts cover every model or every use the lease names) also **ends the lease held**: lifting the cut never brings the brain back by itself, and the system needs a fresh lease (rule 15). Any other cut leaves the lease in place for what it does not cover, until it runs out. `brain-off` cuts the whole brain, whatever its scope: the scope says only which systems it reaches. `revoke-model` and `revoke-use` cover that model or use only, and never become a full cut. The cut set, the epoch, the seen IDs per signer, the record of cuts from others and the unlogged slot (rules 11 and 11.1), the held Lifts (rule 13.1), and every wait and window the system counts are kept in saved, rollback-protected state (with a Warden, in the Warden's own store), so a restart, a crash or power loss forgets nothing and restarts no count. The saved state carries a generation that rises with every write, each write atomic, and the last generation written is kept outside that state: on a system with a Warden, in the Warden's sealed store; otherwise in a second store. A state older than that generation, a state that is missing or unreadable while the generation says one was written, and a missing generation beside a state, are each a **rollback**: the system keeps what it could read and records its own cut (`why: "state-rollback"`).
   4. **One ID per signer, one cut, once.** Seen IDs are kept **per signer key** (the system's own under its own name): a cut ID that **the same signer** used before is not applied again (a repeat answers `200` with `duplicate: true`), except the logged version of a lapsed provisional cut (rule 10.3); drill, `autonomy-stop` and confirmation IDs likewise. An ID that only another signer used is a new cut, so no signer, the owner and a host included, can spend another's cut ID in advance. The cut set is keyed by ID, so that a Lift names one cut: a cut whose `id` is in force from another signer, the system's own cuts included, is refused with `409 conflict`, and its ID is **not** recorded as seen, so its next copy (the Command Center sends one with every renewal reply) applies once that cut is lifted. A Warden makes the IDs of the cuts it observed itself; the ID of a system's own cut that the Core records may come from the host. Either way the system's own IDs are kept under its own name, apart from every signer's, so they spend no signer's ID, and one in force from another signer is refused with `409 conflict`. A system keeps at most 4,096 seen IDs per signer, forgetting the oldest first, and the same for Lift and restore IDs. A replay of a forgotten cut applies again: it can only cut, and it is lifted by its own rule.

      **A smaller store.** A system whose cut set has a fixed number of places, or whose ID lists hold fewer than 4,096 IDs, never drops a cut and never forgets an ID early. It keeps one place of its cut set free for its own cut `why: "memory-full"`, and:
      - A valid new cut, the system's own included, that finds every other place taken is **held off**: it is not stored, and its ID is **not** recorded as seen. The system records its `memory-full` cut in the kept place (a held-off cut while one stands changes nothing more) and answers the held-off cut `200` with `memoryFull: true`. Because its ID is not recorded, the next copy of that cut, which the Command Center sends with every renewal reply until the system lists it (HEART Command Center 1.0, Section 3), is judged afresh and obeyed once there is room. Were the ID recorded, that copy would be a duplicate and the cut lost for good; meanwhile the `memory-full` cut keeps the brain off.
      - Each ID in a list shorter than 4,096 (a signer's cut, drill and `autonomy-stop` IDs, Lift IDs, restore IDs) keeps when the system heard it, on the saved monotonic clock. A new ID pushes out the oldest only when that one was heard at least the **replay window** ago: 30 days, the window of rule 11, so a replay of a forgotten ID meets the signer's limits again as a new cut. Otherwise the new cut is held off as above. Lifting the `memory-full` cut makes no room: while the oldest ID is younger than the replay window, the next new ID gives `memory-full` again.
      - An `autonomy-stop`, a drill or a confirmation whose ID finds its list full is still done, since it only lowers or adds a wait; its ID is not recorded, and the system records `memory-full`.
      - The revoked certificate serials (rule 16) follow the same rule: a serial is dropped only once its certificate's `notAfter` is more than 30 days before the trusted time, never early; a revocation that finds the list full records `memory-full`, which keeps the brain off until a place is free.
      - A Lift whose ID, or whose restore's ID, finds its list full is refused with `409 conflict`: the cut it names stays, and the system records `memory-full`. The Lift of the `memory-full` cut itself is applied without a place in the list: the system's own cut IDs never come back, so a replay of that Lift finds no cut (`404`).
      - The system's own cut IDs take no place in a signer's list.
   5. **Not cuts.** `autonomy-stop` does what `POST /heart/v1/tending/stop` does; it is not a brain cut, does not enter the cut set and does not raise the epoch. A fire drill is a cut like any other (rule 9.7).
   6. **The system's own cuts** (self-cut, rule 12; the end of auto mode, rule 19; a move, rule 18; a rollback, rule 9.3; a full memory, rule 9.4) are cuts like any other, with scope `device:<system id>`: they have IDs, raise the epoch, and go into the cut set by the same path, which reaches the Warden first. In the cut set each has category `controlled`: `self-cut`, `offline-ended`, `moving`, `state-rollback` and `memory-full`. The Warden's own cuts (rule 20), the AI-off latch (`ai-off`) and tamper (`tamper`), are recorded by the system with the Warden's ID in the same way. The Warden may still cut the AI's power as `soft` for `offline-ended` and `moving`: there no motion depends on a brain that is only advising.
   7. **Drills look like cuts.** A fire drill is a `brain-off` from the Command Center's cut key for this one system. It is sent, applied, kept, counted and reported exactly as any other Command Center cut, and it ends the lease held.

      Every cut that key signs carries `mark`: 32 bytes in base64url.
      - For a drill, `mark` is the SHA-256 of `"HEART-v1/drill"`, a zero byte, and 32 secret random bytes, the drill's **salt**.
      - For any other cut, `mark` is 32 fresh random bytes.

      A drill ends with the Command Center's Lift carrying `drill`, the salt. The system checks that the salt hashes to the cut's `mark`. If it does, the Lift needs no owner's part; the system holds it for the cooling-off of rule 13.1, as it holds every Lift, and then lifts the cut. It also takes the cut off the count of rule 10.5, always, so a drill never uses up the Command Center's one lapsing cut. It takes the cut off the per-system cap (rule 11.1) for the first **2** drills in any 30 days; a later drill ended by its salt stays counted there. A drill is dated by when the system applied its cut, not by its salt Lift. A drill is taken off the cap only if no 30 days that hold its date already hold 2 drills taken off it, so no 30 days, by drill date, ever hold more than 2. The system counts drills ended by their salt in its status (`drills: {day, month}`). A drill not ended this way lapses as any Command Center cut, and stays counted.

      Neither the system nor its Warden tells the brain, or anything the brain can read, whether a cut is a drill (rule 23). The Warden reports a drill's result in its signed status only after the drill's Lift.

      **Same shape, same time, before and after.** Every cut the Command Center sends one system, drills and tripwires included, has the same category: the one its Part 8 profile names (`brain.ccCutCategory`), or `controlled`; a Command Center cut never carries `hard`. The Command Center sends a drill's salt Lift after a delay it draws at random from the same distribution as the time to lift its real cuts for that system's row, at least 1 hour and at most 4 hours. The system's and the Warden's status, logs, Pulse and every route the brain reaches show a drill and a real Command Center cut the same way, before and after the Lift; the drill's result goes only to the Command Center's channel (HEART Command Center 1.0, Section 12 rule 7).

      A system accepts `drill: true` only from a Command Center that has never sent it a lease with `policy` (rule 3.5). Such a drill ends only the lease held and is not kept in the cut set: the system is brainless until its next valid lease, even one that answers a nonce sent before the drill.
   8. **Broad cuts arrive in steps.** A broad cut (rule 10.1) from any signer but the owner reaches systems in three steps. Step 1 reaches the systems whose **bucket** for that cut is below 100 (1 %), step 2 those below 1,000 (10 %), and step 3 every system its scope reaches.

      A system's bucket for a cut is computed from the SHA-256 of these bytes, in order: `"HEART-v1/bucket"`, a zero byte, the signer's 32-byte public key, the cut's `id` in UTF-8, a zero byte, and the system's ID in UTF-8. The first four bytes of the hash, read as a big-endian number, modulo 10,000, are the bucket.

      A system obeys a broad cut at step 1 when its bucket is below 100. It obeys it at step 2 or step 3 only when all of these hold:
      - the cut's wrapper carries `rollout`, the inclusion proof of a log entry `{kind: "rollout", at, cut, key, step}` that names the cut's `id`, its signer's key and the step, under a head with enough witness signatures (rule 16);
      - the entry's `at` is at least 30 minutes (step 2) or 60 minutes (step 3) after the `at` of the witnessed head under which the cut's own `log` proves the cut;
      - for step 2, its bucket is below 1,000.

      A broad cut without `log` is obeyed at step 1 only. A system the step does not reach answers `200` with `staged: true`, records nothing, and leaves the ID unseen, so a later copy that shows a later step is judged afresh. The steps decide only **whether** a system obeys. A cut it obeys is applied as rule 9.3 says, counts as rule 11.1 says, and is lifted by its row of rule 13. The witnesses check what a system cannot see: the 30 minutes between steps, and that no step follows a halt (HEART Command Center 1.0, Section 4.7).
   9. **A system obeys a counted cut only when it is counted.** Under a root, a system obeys a wide cut, or a step of a broad cut, as lasting only when its wrapper carries `reach`: the inclusion of the system's own `d` (its salted ID hash, HEART Command Center 1.0, Section 4.6 rule 10) in the entry's `reachRoot`. Without it the cut is provisional (rule 10.3). So a Command Center that leaves systems out of its count to stay under a cap gains nothing: the systems it leaves out do not obey.
10. **Wide cuts are in the public log.**
    1. **Broad and wide.** A cut is **broad** when its scope is anything but `device:` or `owner:`. It is **wide** when a cut authority (rule 8) signed it **and** the system has a pinned root (rule 16), **whatever its scope**: a cut authority's `device:` or `owner:` cut is wide too, so one stolen authority key cannot cut device after device outside the log and the limits. Without a root, nothing is wide, and no cut but the owner's and the system's own lasts more than a day (rule 10.5). An owner's cut, a Command Center's cut and the system's own cuts are never wide. Under a root, broad cuts sent to systems come from cut authorities and the root; the Command Center's own broad switch is a **hold** at the Command Center instead (HEART Command Center 1.0, Section 4.1): no lease names what it covers and no answer under it is signed, so systems become brainless within one lease. A system refuses with `403 signature-invalid` a broad cut signed by the Command Center's cut key under a root.
    2. **The log proof.** A wide cut MUST carry `log` in its wrapper: the inclusion proof of the log entry `{kind: "cut", at, signal, signature}` under a fresh head (rule 10.6) with enough pinned witness signatures (rule 16).
    3. **Provisional.** A wide cut without `log`, or with a `log` that is malformed, stale (rule 10.6) or does not verify, is applied at once as a **provisional** cut: it holds for 24 hours on the saved monotonic clock and then lapses. Its ID is kept as seen: an unlogged resend is a duplicate. While it is in force, its logged version upgrades it in place to a lasting cut, without changing the epoch, when a new logged wide cut from that signer would be lasting at that moment (rule 11); otherwise nothing changes. After it lapsed, its logged version from the same signer applies again, once, as a cut with a new epoch. A cut that is provisional for being over its signer's limits is never upgraded, and once it lapses it is never applied again. So a stolen authority key cannot cause a permanent outage, and every lasting wide cut is public.
    4. **Confirmations.** A cut with `confirms: <id>` confirms that cut. It is not a cut of its own: it raises the confirmed cut's **veto epoch** and the system's cut epoch by one, so every restore signed before it no longer matches (rule 14). Only cut authorities, pinned or certified, may confirm; the Command Center, the owner and the root key may not. **Only a wide cut that another cut authority made is confirmed:** a confirmation naming any other cut the system holds (a Command Center cut or tripwire, an owner's cut, the system's or the Warden's own cut, an authority's cut with no root) is refused with `409 conflict` and changes nothing, no epoch included. A confirmation MUST be logged (a `confirm` entry), its `scope` MUST equal the confirmed cut's scope (so it lies within the confirmer's own scopes, rule 9.2), and a signer may not confirm its own cut; otherwise `409 conflict`. Each distinct confirmer counts once. A cut is **confirmed** once any one authority other than its signer has confirmed it, and that confirmation adds the wait of rule 13: an unconfirmed cut is one signer's act, which the root may lift at once. A confirmation of a cut the system does not hold is applied as an ordinary cut: under a root it lasts only with the log proof of a `cut` entry for itself (rule 10.2), and a `confirm` entry is never that proof. The system reports each cut's veto epoch (`epoch` in its renewal's `cuts` and in `GET /heart/v1/brain`; the Warden's `vetoEpochs`, rule 20), so the Command Center builds each Lift and restore with it.
    5. **Cuts that lapse after a day.** The Command Center's cuts and tripwires, with or without a root, and, on a system with no pinned root, every cut except the owner's and the system's own, lapse 24 hours after the system heard them, on its saved monotonic clock, whoever signed them and whatever their scope. Without a root these are the Command Center's cuts, for this system only or broader, and every cut authority's cut; under a root they are the Command Center's `device:` and `owner:` cuts and tripwires (rule 10.1). Such a cut is applied at once as a provisional cut that is not wide: it has no log, is never upgraded and never applies again once it lapsed, its ID is kept as seen, and until it lapses it is lifted by its row of rule 13. From one signer key, the Command Center's cut key included, the system obeys at most one such cut in 30 days, counted on its saved monotonic clock whether the cut lapsed or was lifted; a drill its salt ended does not count (rule 9.7); a later one is refused with `409 conflict`. The owner's cut and the system's own cuts stay until their Lift. The Command Center keeps a system brainless for longer by withholding leases (rule 7), which needs no cut (HEART Command Center 1.0, Section 4.6 rule 5). So a stolen Command Center cut key, with or without a root and with its certificate for `cut`, and without a root any stolen cut key, can take a system's brain for at most one day in 30.
    6. **The proof is fresh.** Under a root, a system counts a log proof for a wide cut, a Lift, a restore, a step (rule 9.8) or a lease policy (rule 3.5) only under a witnessed head whose `at` is at most **1 hour** before its trusted time (rule 16). A wide cut whose proof is stale is applied as provisional (rule 10.3), so a stale proof never stops a cut. A Lift whose proof is stale is held as pending (`202`, `proof: "stale"`), and the cut stays until a copy with a fresh proof comes. The Command Center sends every switch message with the newest head it holds, so an honest relay always meets this rule.

       **Every Lift beyond the owner's own is logged.** Under a root, a Lift of any row of rule 13 except the exceptions of rule 13.1.3 carries `liftLog`: the inclusion of `{kind: "lift", at, cut, lift, approvals}` (HEART Command Center 1.0, Section 6.1) under a fresh head. A Lift that needs it and comes without it is held as pending (`202`) and the cut stays. The cooling-off of rule 13.1 starts when the system holds a complete Lift with that proof.

       On a system with a Warden, the Warden checks every proof itself, with its own pinned witness keys, its own copy of the head rule and its own trusted time. It passes nothing on the Core's or the host's word. A system with no trusted time yet takes the newest witnessed head it is shown as its floor, as rule 16 says, and judges freshness from then on.
11. **A cut can never be the weapon** (HEART Command Center 1.0, Section 4.6). A system refuses `autonomy-stop` from any signer but its Command Center and its owner, and only for itself. It treats as `controlled` every `hard` cut that is broad, the owner's included, and every `hard` cut by a cut authority, whatever its scope, root or not. From one signer it holds as lasting at most one unconfirmed wide cut in force (only lasting, unconfirmed wide cuts in force count) and at most three wide cuts per 30 days (every lasting wide cut counts, lifted or not); beyond that its logged wide cuts are provisional (rule 10.3). Rule 10.5 limits the Command Center's cuts, and without a root every signer's, instead. Since every cut authority's cut is wide under a root, a `device:` cut counts like any other. The system holds the limits it can see; the Command Center and the witnesses hold the limit across devices on the log (HEART Command Center 1.0, Section 4.6 rule 4). The same test decides whether a logged version upgrades a provisional cut. It keeps one limit record per cut ID, and a wide cut that came without its log counts as the system's unlogged wide cut for 30 days, even after its logged version upgraded it. It obeys at most **one unlogged wide cut in 30 days from all signers together**, so no number of stolen keys can keep a system brainless outside the log for more than a day in 30. A later one is refused with `409 conflict` and recorded. Every 30-day window runs on the system's saved monotonic clock, never on the signer's `at`. A cut, however wide, takes away only the brain, never the brainless service.
    1. **Cuts from others are capped on each system.** A system obeys at most **4** cuts in any 24 hours, **10** in any 30 days and **40** in any 365 days from all signers together other than its owner, the root key and the system itself (its own cuts and its Warden's). A cut counts once, by its signer and ID, from when the system applies it, whatever its scope and whatever becomes of it: provisional or lasting, lifted or lapsed. The Command Center's cuts, its tripwires included, and every cut authority's cuts count. A confirmation, an `autonomy-stop` and a refused cut do not count. A drill counts until its salt ends it, and from the third drill in 30 days it stays counted (rule 9.7). A cut beyond the cap is refused with `409 conflict` and `cap: "device"`, changes nothing, and its ID is not recorded as seen, so a later copy is judged afresh. The windows run on the system's saved monotonic clock. On a system with a Warden, the Warden keeps the count and decides (rule 20). A Part 8 profile may set lower numbers (`brain.deviceCap`), never higher ones. **The cap never keeps a brain on.** The Command Center still withholds leases. The owner's cut, the AI-off control and the root's cut are outside the cap. A system that holds a cut is brainless whatever it refuses.
12. **The Core's own tripwires.** A system cuts its own brain (`why: "self-cut"`, `ai.brain-revoked`) when, within one hour, the gate refuses `limits.brainRefusalsPerHour` (default 10) of its Proposals or it rejects 3 answers. Online and offline alike.

#### Lifts: each removes one cut, by the right authority

13. **Who may lift which cut.** A Lift is `{type: "lift", id, cut, system?, scope, epoch, by, at}`, with optional `holders` and `review`, naming one cut by its `id`. Its wrapper is `{lift, signature, restore?, certificate?, ownerSignature?, actionId?, presence?, liftLog?, approvals?}`. `scope` equals the cut's scope exactly (for the system's own cuts, `device:<system id>`), and `epoch` equals the cut's veto epoch, on every row. A system removes a cut only on a Lift that names it, signed by the authority this table names for the cut's recorded signer, and checks it itself:

    | Cut made by | Lifted by | Wait |
    |---|---|---|
    | The owner | On a system with no `physical` capability, the owner key that made the cut (its signature lifts at once), or the owner, present (proof of presence, Part 6); on a physical system, only the owner, present. A safety cut needs two parties (rule 13.2) | none; for a safety cut, cooling-off (rule 13.2) |
    | The system itself: self-cut | The Command Center's lift key **and** the owner, present, whatever `card.brain.restoreNeedsOwner` says | cooling-off |
    | The system itself: auto mode ended, a move (`offline-ended`, `moving`) | The Command Center's lift key; on a system with `card.brain.restoreNeedsOwner` also the owner, present | none |
    | The system itself, after a rollback or with its memory full (`state-rollback`, `memory-full`) | The Command Center's lift key **and** the owner, present, whatever `card.brain.restoreNeedsOwner` says | cooling-off |
    | The Warden itself: the AI-off latch (`ai-off`) and tamper (`tamper`) | The Command Center's lift key **and** the owner in person, with presence the Warden checks itself (its own presence control, or the owner's passkey assertion it verifies); a pinned owner key's signature or a presence flag from the host never counts; for `tamper` also the inspection record in the Lift's `review` (HEART Warden 1.0, Sections 6.3 and 10) | cooling-off |
    | The Command Center, for this system or this owner | The Command Center's lift key **and** the owner, present; it also lapses 24 hours after the system heard it (rule 10.5) | cooling-off |
    | A Command Center drill | The Command Center's lift key with the drill's salt (rule 9.7); otherwise as the row above | cooling-off |
    | A Command Center tripwire | As the Command Center row, after the operator's written review; it also lapses 24 hours after the system heard it (rule 10.5) | 1 hour since the cut, and the cooling-off |
    | The Command Center, wider, with no root pinned | The Command Center's lift key, with a published review (its key holders are named in the Lift and the log, HEART Command Center 1.0, Section 4.5); on a system with `card.brain.restoreNeedsOwner` also the owner, present. The cut lapses by itself when that wait ends (rule 10.5) | 24 hours, on the system's own clock |
    | A cut authority, with no root pinned | That same authority key (`by: "cut-authority"`, taking back its own cut) **and** the owner's part; or the Command Center's lift key **and** the owner, present (never for a cut from before a move, rule 18); the cut also lapses after 24 hours (rule 10.5) | cooling-off |
    | A cut authority's cut recorded before a root was pinned (not wide) | A root-signed restore in the public log, then a `lift` entry (rule 14), whether or not the cut is in the log or confirmed, so a lost authority key never leaves its cut for good; or that same authority key, taking back its own cut, **and** the owner's part | 1 hour on the root path; cooling-off otherwise |
    | Any lasting wide cut (root pinned), **unconfirmed** | A root-signed restore in the public log, then a `lift` entry (rule 14); the puller publishes its reasons. A lasting wide cut whose scope is `device:` or `owner:` is also lifted by that same authority key (`by: "cut-authority"`, with its certificate when the key is not pinned), taking back its own cut, **and** the owner's part | 1 hour on the root path (none for the root's own cut, rule 13.1); cooling-off otherwise |
    | A wide cut that another authority **confirmed** | A root-signed restore in the public log, then a `lift` entry (rule 14), only | 24 hours, 72 hours for `all`, for the restore |
    | A provisional wide cut | Lapses by itself after 24 hours; no message lifts it, its signer's own retraction and the root's restore included | |
    | A cut that lapses after a day: a Command Center cut or tripwire, a drill its salt did not end, and with no root pinned every cut other than the owner's and the system's own | Lapses by itself 24 hours after the system heard it (rule 10.5); until then, its own row above | |

    No cut is ever left without a row: every cut can be lifted by its rightful authority. Under a root, every Lift but the exceptions of rule 13.1.3 also carries `liftLog`, its `lift` entry's inclusion under a fresh head (rule 10.6). A cut recorded before a move to another Command Center keeps its row with the old Command Center's keys (rule 18). `holders`, where the table names key holders, is at least 3 distinct, non-empty names; the system checks the count and cannot check the people: without a root, the system takes the Command Center's word for its key holders, and the log is where people check them. On a system with `card.brain.restoreNeedsOwner`, the owner's part is needed on every row that names the Command Center's lift key. With `by: "root"` the wrapper's own `signature` is ignored and `restore` decides (rule 14). A Lift that carries `restore` is judged on the root path only: one whose `by` is not `root`, a cut authority's own retraction among them, is refused (`403 signature-invalid`) whatever the restore holds, valid or not, and the cut stays; a retraction carries no `restore`.

    The owner's part is either a pinned owner key signing the same Lift (`ownerSignature`; for an owner's own cut, `signature` or `ownerSignature` by the owner key that made the cut, except on a physical system, where an owner's cut needs the owner present and a signature alone leaves the Lift pending), or an approval of `POST /heart/v1/brain/lift` with the Lift in the body: it is `destructive`, only a `human` holding the `owner` role may ask (`403 capability-not-allowed` otherwise), its proof of presence is a passkey (`webauthn`) or the machine's own presence control (`device-button`), and it covers that Lift's digest, so it can admit nothing else. A Lift that needs the owner's part and arrives without it is held as pending (`202`) until it comes. `card.brain.restoreNeedsOwner` is `true`, and cannot be set `false`, on a system with any `physical` capability.

    **The people's approvals travel with the Lift.** A Lift that people approved at the Command Center carries their signed approvals in `approvals` (HEART Command Center 1.0, Section 6.4 rule 5), each with its `passkey` entry's inclusion. Under a root the system checks each one itself: its challenge is the digest of that Lift's canonical action, its credential's `passkey` entry is in the log, and no two approvals, nor an approval and the request's proposer, share an account. An approval is the system's owner's only when its credential's `passkey` entry has `role` `owner` and `owner` equal to the system's own `card.brain.owner`; a system whose Card names no owner counts no owner approval. A `passkey` entry's `publicKey` is base64url of the raw key: 32 bytes for Ed25519 (`alg` -8, or no `alg`), the 65-byte uncompressed point for P-256 (`alg` -7, whose assertion signature is DER). A system verifies both. A Lift whose approvals fail these checks is refused with `403 signature-invalid`, and the cut stays. Without a root the system checks the approvals of owner credentials it enrolled itself, and takes an operator's approval on the Command Center's word (HEART Command Center 1.0, Section 4.5 rule 2).

    **Stated limit: a system with no claimed owner.** A system that holds no ownership and no access grants has no owner role to check. On it, its local administrator (a person holding `heart.admin`) gives the owner's part, with the same proof of presence. Such a system has no roles to tell the two apart.
    1. **A lift is harder than a cut.** Every Lift needs more parties than the cut it removes, and acts only after a cooling-off. The exceptions are listed below.
        1. **Two parties.** Each row of the table names two parties at least: two keys of different holders, such as the Command Center's lift key and the owner's part. The root path (rule 14), 5 of 9 key holders with its public wait, may lift any cut, whatever the number of its confirmers: a wide cut confirmed by four or more other authorities has five or more cutters. Every other Lift needs more parties than the cut it removes. A confirmed cut is lifted only by the root path.
        2. **The cooling-off.** A system holds a **complete** Lift (every signature and part its row asks for) for **1 hour** on its saved monotonic clock, and then applies it if the cut is still in force. Until then it answers `202` with `coolingSec`, the seconds left, and a copy of the same Lift changes nothing. Anyone entitled to cut may cut again in that hour: the new cut stays whatever the held Lift does. The system keeps held Lifts in its saved state (with a Warden, in the Warden's store) and keeps at most 16; a 17th is refused with `409 conflict`. On the root path, the wait counted from when the restore became public is the cooling-off, and it is never less than 1 hour, except for the root's own cut (item 3).
        3. **Exceptions.** These keep the lift their row gives, with no second party:
           - the owner's own cut that is not a safety cut (rule 13.2), lifted by the owner, so the simple case stays simple;
           - the root's own cut, lifted by the root;
           - a drill ended by its salt (rule 9.7);
           - the system's own `offline-ended` and `moving` cuts, which record a timer and a move the owner made in person, not a judgement that the AI should be off;
           - cuts that lapse by themselves.

           Each of them also has no cooling-off, except the drill: its salt Lift is held for the cooling-off like any other Lift, so the time without a brain does not tell a drill from a real cut (rule 9.7).
    2. **A safety cut needs two parties to lift.** A cut MAY carry `safety: true`. The owner sets it when they cut because they suspect tampering, a fault or danger. The system's and the Warden's own cuts for a detected tamper or fault, which are all their own cuts but `offline-ended` and `moving`, and every Command Center tripwire are safety cuts whether or not the message says so; their rows above already name two parties.
        1. A Lift of an owner's safety cut needs **two parties**: the owner's part and either a second owner credential (another person of the household or organisation, enrolled as a second owner key) or a person at the Command Center, whose signed approval the Command Center's Lift carries in `approvals`. Each signs what they see (HEART Command Center 1.0, Section 6.4 rule 5). The system holds the complete Lift for the cooling-off of rule 13.1, counted from the second approval.
        2. On a system whose Card's `brain` block states that no second owner credential is enrolled, the owner alone may also lift their safety cut, signing what they see, after a hold of **24 hours** on the saved monotonic clock.
        3. Every other owner's cut keeps its one-step lift. `safety` never makes a cut harder to place: only its lift changes.
        4. The system, and on KS-1 to KS-3 the Warden, counts the parties and holds the hour, as for rule 13.1.
14. **Lifting a wide cut.** The Lift carries `restore`: the root's restore `{type: "restore", id, cut, scope, at, notBefore, notAfter, epoch, review}` with its FROST group signature; `log`, the inclusion of the entry `{kind: "restore", at, restore, signature}`; and `liftLog`, required, the inclusion of a later entry `{kind: "lift", at, cut, restore}` (`restore` is the restore's `id`), whose `at` is at or after `notBefore` and need not equal the Lift's `at`. `liftLog` lies after `log`, and `log` after the cut's own log position, under heads with enough witness signatures, and `liftLog`'s head is fresh (rule 10.6). The system itself checks the root's signature; that the restore and the Lift name this cut, with its exact scope; that `at ≤ notBefore ≤ notAfter` and that `notBefore − at` is at least the wait in rule 13 for the cut as the system recorded it when the Lift arrives (unconfirmed or confirmed; a cut that is not wide, and an unconfirmed wide cut, wait 1 hour, except the root's own cut, rule 13.1), **counted from the table in the system, never from the log**; that the restore's `at` is at most 10 minutes before and at most 5 minutes after the `at` of its log entry (so that `at` is a member the system checks); that, when the wait is not zero, the `lift` entry's `at` is at least the wait after the `at` of the witnessed head under which `log` proves the restore, so **the wait runs in real time from when the restore became public**, whatever dates the restore carries; that `epoch` equals the cut's veto epoch (a confirmation of the cut after the restore raises the epoch and voids it); that the restore's `id` was not used before and that `notAfter` has not passed on the system's trusted time (rule 16); and the witness signatures. A system cannot see an entry that is missing, so the **witnesses** refuse to sign a head holding a `lift` whose restore names an older veto epoch than the log shows, a `lift` logged before its `notBefore` or before its wait has passed since the restore was first witnessed (counted only from a head the witness signed itself or one carrying a full witness quorum of valid signatures from certified witness keys, never from a head a single other witness signed), or a `restore` dated more than 10 minutes before or 5 minutes after its entry; and they sign a head only when its `at` is within 5 minutes of their own clock (HEART Command Center 1.0, Section 6). Otherwise `403 signature-invalid`, and the cut stays. Every wait a system counts itself runs on its monotonic clock and is saved, so a restart neither restarts nor shortens it.
15. **After a lift** the cut leaves the cut set; the epoch MUST NOT go down (test P6-BRAIN-LIFT). The brain comes back only when a valid lease (rule 3) is also held; a cut that ended the lease held (rule 9.3) leaves none, so the system needs a fresh one. A lease that simply ran out, for example while the link was down, is not a cut and needs no Lift.

    **Answers.** `POST /heart/v1/brain/signal` and `POST /heart/v1/brain/lift` answer `200` when applied (`duplicate: true` for a cut seen before, `memoryFull: true` for a cut held off by a full store, rule 9.4); `200` with `staged: true` for a broad cut whose step does not reach the system (rule 9.8); `202` when a Lift waits for the owner, `202` with `proof: "stale"` when a Lift waits for a fresh proof or its `liftLog` (rule 10.6), and `202` with `coolingSec` when a complete Lift is held for its cooling-off (rule 13.1); `400` when malformed; `403` when not allowed; `404` for a Lift whose cut is not in force; `409` for a reused Lift or restore ID, a Lift whose ID finds its list full (rule 9.4), a cut beyond the per-system cap (`cap: "device"`, rule 11.1), a 17th held Lift (rule 13.1), a second unlogged wide cut whoever signs (rule 11), a refused confirmation, or an ID already in force from another signer; `429 rate-limited`, with `Retry-After`, beyond a client's rate limit. A system takes at most **10** switch messages a minute from one source that is not its Command Center, and counts forgeries per source in its status (HEART Command Center 1.0, Section 4.9 rule 3); it MAY rate-limit its Command Center's channel per client too. A limit never spans clients, so one client's flood never holds back another's cut. A relay answers `429 rate-limited` to a source it has slowed (HEART Command Center 1.0, Section 4.9 rule 2), and the Command Center answers a request past an approval limit with `409 conflict` and `cap: "subject"` or `cap: "requester"` (HEART Command Center 1.0, Section 6.4 rule 6). A lease the system refuses has no HTTP answer: the host records it.

#### Keys and the root

16. **The root of authority** ([`signer-certificate.schema.json`](schemas/1.0/signer-certificate.schema.json)). An owner MAY have a system pin a threshold root (`card.brain.root`: a group Ed25519 key made by distributed key generation among *n* key holders, of whom any *k* sign together with FROST, RFC 9591; HEART Command Center 1.0, Section 4.2), with its witness keys, `maxDishonest` (default 1) and `minWitnesses`. A head counts only with signatures from more than half of the witnesses plus `maxDishonest` (and never fewer than `minWitnesses` or 2): two heads a split view shows then always share an honest witness, who would have refused one of them. A signature that does not verify is not counted, a witness counts once however often it signs, heads of one size inside one message MUST agree, and nothing is kept from one message to the next. A system that pinned one accepts lease, cut, lift and answer keys only under a signer certificate signed by the root (typed `certificate`, rule 17), for exactly one purpose (`for` has one item), within its `scopes` (for a cut, the cut's scope lies within one of them as rule 9.2 says), that is **in the public log** (the certificate carries the inclusion of `{kind: "certificate", at, certificate, signature}`), and whose window contains the signed time of what it covers: the lease's `issuedAt`, the cut's `at`, the Lift's `at`. For a cut, the window is checked against the cut's own `at`, never the system's current time, because a cut may be re-sent later to a system that missed it. A certificate for `cut` names only `device:` and `owner:` scopes, with one exception: the certificate for the Command Center's pinned cut key (`commandCenter.cut`) is for `cut` with scope `all`, so that key may cut any one device or owner it serves; a broad cut it signs is still refused under a root (rule 10.1), and the witnesses recognise that certificate by the pinned key. A broad scope needs a certificate for **`wide-cut`**, whose key lives in a hardware token that signs only after a person's touch (HEART Command Center 1.0, Section 4.6 rule 3). A system refuses a key certified for any purpose while it holds, or has seen in a message, a certificate naming that key for another purpose. The witnesses refuse such a certificate entry too. A pinned cut authority whose scopes include a broad one is a wide-cut key, and one pin may not mix broad and `device:` or `owner:` scopes. So the Warden's pins hold four separate kinds of switch key: lease, gentle cut, wide cut and lift. A wide-cut key may still cut one device of its scopes, as rule 9.2 says: the less dangerous use of the more dangerous key. A certificate for `cut` or `wide-cut` also counts only while its `notAfter` is less than 30 days (the replay window, rule 9.4) before the system's trusted time; with no trusted time this is not checked. A certificate for `lease`, `lift` or `answer` is also refused once its `notAfter` is before the system's **trusted time**: the later of its synchronised clock (rule 17; on an unsynchronised clock the floor alone, and no such check while the floor is 0) and its saved **time floor**, which rises to the `at` of every witnessed head that counts in a message the system accepts, grows with the monotonic clock, and never goes down (a Warden keeps its own). So no signer can date an object back into an ended certificate, whether or not the system's clock is set. Under a root, the lease, lift and answer certificates name exactly the keys pinned in `card.brain.commandCenter`. **The Command Center's pinned cut key is no exception:** under a root, a cut it signs counts only with a logged, unrevoked root certificate for `cut` naming that key, whose scopes cover the cut's scope and whose window contains the cut's `at`. The Command Center attaches it to every cut it sends under a root. A cut that verifies under that key without such a certificate, or with one that fails, is refused with `403 signature-invalid`: an error, not a forgery (rule 20). So revoking that certificate, or letting it end, takes the key's power to cut, and stripping the certificate from a cut gains nothing. The certificate travels in the wrapper of the lease, cut or Lift it covers. Certificates last at most 24 hours. A revocation is a log entry `{kind: "revoke", at, serial, notAfter, signature}`, signed (type `revoke`, over `{type: "revoke", serial, at, notAfter}`) by the root or by the revoked key itself, where `notAfter` is the revoked certificate's own; the witnesses check the signature and that `notAfter` is the logged certificate's. A renewal's reply may carry `revocations`, their inclusion proofs, and the system then refuses those serials until that `notAfter` is more than 30 days before its trusted time, when no cut can use the certificate any more and the serial is dropped (with no trusted time it is kept). A revocation item that does not verify, or has no `notAfter`, is ignored, and the rest of the reply is used. **Witness keys are certified.** The system pins its witness keys together with their certificates for `witness`: signer certificates signed by the root (typed `certificate`), for that one purpose, at most one year long, which need no log proof (the log's proofs rest on the heads). A witness signature counts towards a head only from a pinned witness key whose certificate's window contains the head's `at` and whose serial is not revoked. **New certificates for pinned witness keys arrive in renewal replies** (`witnessCertificates`, items `{certificate, signature, log}`): the system, and its Warden, take one only when the root signed it (typed `certificate`) naming the pinned root, it is for exactly `witness` and for a pinned witness key, it lasts at most one year, its serial is not revoked, its `notAfter` is later than that of every certificate held for that key, and its `log` proves the entry `{kind: "certificate", at, certificate, signature}` under a head that counts with the certificates already held. Each item that fails is ignored. The Command Center sends the current and the next certificate of each pinned witness key, the next at least 30 days before the current one ends, so a year's end never leaves a standing wide cut without the heads its Lift needs. **Renewing the 24-hour certificates** is an operating requirement: the root's holders renew them in a routine signing session at least daily, signing the next day's certificates at once. If no new certificate arrives, the system refuses leases once the last one ends and is brainless: the safe side. Pinning or changing the root is `destructive`, by a `human` with proof of presence, and removing or replacing it is refused with `409 conflict` while a wide cut is in force, so no wide cut is ever left without the root that lifts it.
17. **One key, one job.** The Command Center signs leases, cuts, lifts, answers and Monitor decisions with **separate keys**, and every signed message is the bytes `"HEART-v1/<type>"`, a zero byte, and the RFC 8785 canonical JSON of the object, whose `type` must match where the object has one. The types are `lease`, `cut`, `lift`, `restore`, `answer`, `decision`, `head`, `certificate`, `revoke`, `rotation`, `rollout` (a signer's resume of a halted rollout, HEART Command Center 1.0, Section 4.7), `warden-status`, `renewal-audit` (the system's offline audit, rule 19.5), `move` (the system's move record, rule 18), `attestation` (a maker's attestation of a Warden key), `key-holder` and `ceremony` (the root's key holder changes and ceremony records, HEART Command Center 1.0, Section 4.2), `member` (a system's own registry entry, HEART Command Center 1.0, Section 4.6 rule 10) and `release` (a maker's release, HEART Command Center 1.0, Section 6.5); an untyped signature is refused. A signature made for one type never verifies as another. Without a root, the system pins each key at its first hello; a key is replaced only by a rotation statement `{rotation: {type: "rotation", purpose, old, new, at, overlapSec?}, signature, certificate?}` signed (type `rotation`) by the old key of that job, and approved by the owner with proof of presence: it is sent as member `rotations` (one statement per key that changes) of `PUT /heart/v1/brain/command-center`, with the pinned `url` and the full set of `keys` after the rotation. Under a root the statement also carries a logged signer certificate for that job naming the new key. A statement's `at` must be later than the last one accepted. For `overlapSec` (default 600, at most 3600) on the monotonic clock the old lease, cut and answer keys still count; the old lift and decision keys never do. No cut is recorded. Anything else is refused and counted as an error, never as tamper (HEART Warden 1.0, Section 3 rule 9). Times are exactly `YYYY-MM-DDTHH:MM:SS`, optionally `.` and 1 to 9 digits, then `Z`: ASCII digits, a real Gregorian date, years 1970 to 9999, no second `60`, no offsets. A time before `1970-01-01T00:00:00Z` is malformed, and refused with `400`. UUIDs are lower-case. **Lengths are bytes**: every length limit on a string or an ID in the objects of this section (a scope, a system ID, a model's `id` and `version`, a `reason`, a key holder's name, a certificate's `holder`) counts UTF-8 bytes, never characters, so every implementation draws the line at the same place; a 200-byte limit holds 200 ASCII characters or 100 two-byte ones. The schemas' `maxLength`, which JSON Schema counts in characters, is only the looser bound, and the byte limit governs. Keys and signatures are canonical base64url, compared as bytes. A signed object with a duplicate key, a lone surrogate, a fraction, an exponent, `-0` or an integer of 2^53 or more is refused.

    **The synchronised clock.** A system's wall clock is **synchronised** only when both hold: a time source the system trusts has set it since the system last started (NTP or NTS, GNSS, a time signed by its Command Center, or a real-time clock that one of these set and whose valid flag has held since), **and** it reads at or after the build time of the system's firmware. Until then, and whenever it reads earlier than that build time, it is **unsynchronised**. Unsynchronised, rule 3.3 does not check a lease's `issuedAt`; rule 9.1 does not end a broadcast's offer at `notAfter` (the 7-day check against the signer's newest `at` still applies); and rules 14 and 16 take the time floor alone as trusted time, so no `notAfter` is checked while the floor is 0. Nothing else in this section reads the wall clock: cuts apply, Lifts are judged, leases are counted and every wait runs as on a synchronised clock. The system's messages then carry `hearttimesynced: false` (Section 3.1). **Fallback:** a system that cannot tell whether a time source set its clock, such as a template on an operating system that does not say, MAY take the build-time test alone: its clock counts as synchronised once it reads at or after its firmware's build time. It says so in its conformance statement. On that fallback a wrong clock that reads after the build time is believed: it can refuse a lease or a Lift, or end a broadcast's offer early, and it never gives a brain back.
18. **Moving to another Command Center.** The owner sends `PUT /heart/v1/brain/command-center` with the new Command Center's address and keys (`destructive`, a `human` holding the `owner` role only, with proof of presence by a passkey or the machine's presence control). On a system with a Warden, the Warden re-pins only after it has checked that presence itself (HEART Warden 1.0, Section 3 rule 8). The move itself is the owner's, in person, with that proof of presence. The system pins the keys named in the request as the next Command Center's, and records a cut of its own (`why: "moving"`). That cut is lifted by the rule 13 row for the system itself: the new Command Center's Lift, checked with the lift key the request named, and also the owner, present, on a system with `card.brain.restoreNeedsOwner` (always true on a physical system). Once it is lifted, the new keys replace the old. Until then, the old Command Center's cut key stays pinned for cuts, which only lower risk. A move names no `rotations`. **The move record.** When the owner approves the move, the Core signs with its identity key (Section 10.1) a move record `{type: "move", system, cut, url, at}`, typed `move` (rule 17), where `cut` is the ID of its own `moving` cut and `url` the new Command Center's address, and sends it once, as member `move: {record, signature}` of its first renewal body there (HEART Command Center 1.0, Section 3). It is the signed evidence that the `moving` cut came from a move the owner approved.

    **Cuts from before the move keep their Lift.** The system records, with the move, the old Command Center's lift key and the IDs of every cut in force, each signer's included; each such cut keeps its rule 13 row bound to the old Command Center's keys. No cut from before the move is ever lifted by the owner alone, whatever the new Command Center is:
    - **A cut authority's cut** is lifted only by that authority's own retraction or, under a root, the root's logged restore (rule 13); no Command Center's lift key lifts it, the old one included. **Stated limit:** with no root, such a cut whose authority key is lost stays until that key is recovered.
    - **The old Command Center's cuts and tripwires, and the system's own cuts,** are lifted by the old keys as their row says, or by the new Command Center's lift key together with the owner in person (a passkey or the machine's presence control; a key's signature is not enough), after the row's own wait, and with a written review in the Lift: `reviewText`, at least 200 and at most 4,000 UTF-8 bytes, that names the cut's ID, with `review` the SHA-256 of its UTF-8 bytes, in lower-case hex. A Lift whose `reviewText` does not hash to its `review` is malformed (`400`). The Command Center keeps the text and logs its digest.

    The new Command Center's lift key alone never lifts a cut from before the move, and the old lift key lifts no later cut.

#### Auto mode, the Warden, and limits

19. **Auto mode: a local model with the link lost.** A car in a tunnel, a mine truck underground or a rover between contacts cannot wait for a server. What keeps such a machine safe is its safety controller and the Core, never the brain: brainless means no more advice, not stopped.
    1. The owner turns it on with `PUT /heart/v1/brain/offline` (destructive, proof of presence). Anyone with `heart.tend`, and any `brain-off` cut, turns it off. The brain can never turn it on or extend it.
    2. It is used only under a current lease whose `offline` block allows it, only after the link is lost (a renewal failed and the lease ran out), and only for `offline.maxSec` on the monotonic clock from then, never more than `card.brain.offline.maxSec`, and never more than the ceiling: 3600 seconds on a system with no Part 8 profile; a profile may set its own ceiling (`brain.offlineMaxSec`, [Part 8](HEART-Part-8-Product-Fit-1.0.md), Section 2), never more than 24 hours, read from the profile the Card names (`card.profiles`). Only a Part 8 profile that defines an offline ceiling sets one: a profile name the system does not know, or a profile that defines none, gives the 3600-second ceiling. A higher setting is refused at start-up, never clamped: the system says which setting and which ceiling. On a system with a Warden, the Warden counts auto mode on its own counter, for at most `offline.maxSec` clamped to its own offline cap, and ends it with its own `offline-ended` cut, which the system records with the same ID (HEART Warden 1.0, Section 5 rule 10).
    3. Its uses are at most `offline.uses`, and narrow with `offline.stepDown`. At the end the system records its own cut (`why: "offline-ended"`).
    4. **Offline envelopes.** Offline Proposals pass the tighter envelopes named by `offline.envelope`, which the Card defines: `card.brain.offline.envelopes` is `{<name>: {<target>: <envelope>}}` ([`card.schema.json`](schemas/1.0/card.schema.json)), each envelope a change envelope as in the allowlist (Core Standard, Section 7.4), each target named as the allowlist names it. In auto mode under a lease that names envelope N, an allowlisted Proposal runs by itself only when every step is inside both the allowlist's envelope and N's entry for its target, within the counts of both (`maxPerDay`, `cooldownSec`); otherwise it waits for a person. A target with no entry in N waits for a person, and so does every allowlisted Proposal under a lease naming an envelope the Card does not define: such a lease is accepted, and nothing runs by itself under it offline. A lease that names no envelope keeps the allowlist's envelope. A malformed `card.brain.offline.envelopes` stops the system at start-up. A `hazardous` target is never proposed offline: in auto mode such a Proposal is refused with `403 capability-not-allowed`.
    5. **Reconnecting ends it.** At the first contact the system renews before it consults the brain again; the reply carries every cut made meanwhile. It then uploads its audit of the offline time, signed with its identity key as type `renewal-audit` (rule 17), to `POST /cc/v1/devices/{id}/offline-log` (HEART Command Center 1.0, Section 3 rule 9); its `cut` names the system's own `offline-ended` cut, so the Command Center can lift that cut on this signed evidence.
20. **The Warden.** On a system of class KS-1 to KS-3 the Warden holds the AI's power and its weight key, and **its own pins, cut set and epoch**: the Core passes every well-formed lease, cut and lift to it first and unchanged, whatever its own verdict, and the owner's part only as its proof (the passkey assertion, or the Warden's own presence control), never as a flag; it passes the Warden's signed status out ([`warden-status.schema.json`](schemas/1.0/warden-status.schema.json)), and treats the brain as present only while the Warden reports `on-lease` or `offline`. The host supplies the Warden no keys and no time. **Remote input never tampers.** Tamper is only what the Warden senses itself: its physical sensors (case, seal, supply rail) and its own integrity checks (its sealed store, its code measurement). A Core that stops signalling it makes the Warden's own watchdog cut, not tamper. A **forgery**, a signature on the object itself that does not verify under a key the Warden pinned, from any remote input (a lease, cut or Lift through `POST /heart/v1/brain/signal`, `/brain/lift`, a renewal or a relay) is refused and counted per source in the signed status (`forged: {lease, cut, lift, other}`); it never causes tamper. Every other refusal (a nonce it never issued, a stale epoch, any certificate failure, a key it did not pin, such as the old Command Center's after a move) is an error, counted in its status. The Command Center reads the counts and alerts the owner and its operators when they rise; it never cuts, holds leases or raises a tripwire because of them, since anyone can send junk (HEART Command Center 1.0, Section 5). The status also carries each cut's veto epoch above 0 (`vetoEpochs`), and its `lastCut` names as `why` only a reason the Warden observed itself; a reason the host gives travels unsigned beside it (`hostWhy`) and is never evidence (HEART Warden 1.0, Section 11). The Warden judges a lease's `issuedAt` on its own trusted time, as rule 3.3 does (HEART Warden 1.0, Section 5 rule 6). The Warden also keeps the record of cuts from others and the unlogged slot (rules 11 and 11.1), the held Lifts (rule 13.1), the scratch key and the scratch epoch (rule 24), the proven `policy.id` (rule 3.5), the counts of drills ended by their salt (rule 9.7) and the per-source message limit (rule 15), and decides by them. Its own cuts (the AI-off latch, tamper, its watchdog, the end of auto mode, a full memory, a rollback) are kept apart from the leases: a lease never clears them, and it lifts the AI-off latch and the tamper cut only with presence it checks itself. When cuts cover every model or use a lease names, it cuts the AI's power as for a lapse. The Warden's rules are in [HEART Warden 1.0](HEART-Warden-1.0.md).
21. **How fast a cut takes effect:** at the next answer for a cloud model and for countersigned uses; at once for a pushed cut (a broad cut, at its step, rule 9.8); within one renewal interval when the system only polls; within one lease when the link is lost; with auto mode, at most `offline.maxSec`, or at once on reconnecting. On a system with a Warden, a cut that reaches the Warden by any path turns the AI's power off within the Warden's budget, after the machine's minimal risk condition where the cut is `controlled` (HEART Warden 1.0, Sections 4 and 7). The worst case per kill switch class is in HEART Kill Switch 1.0, Section 6.
22. **What the switch cannot do.** It cuts the brain. On a system without a Warden, a compromised Core controls the code that checks the lease, and no remote switch can stop that code. With a Warden, a compromised host or Core cannot keep the AI powered against a cut that reaches the Warden, because the Warden judges every lease, cut and lift with pins the host cannot change, and keeps power only while it beats (HEART Warden 1.0, Section 4); only defeating the Warden itself would, and tamper makes the AI fail first. **Stated limit:** on KS-1 and KS-2, where cuts reach the Warden through the host, a compromised host can delay or drop a cut sent to it alone (for example an owner's cut sent only to `POST /heart/v1/brain/signal`). A cut the Command Center holds cannot be dropped that way: it relays every cut whose scope covers the device in each renewal reply and signs no lease while one stands (HEART Command Center 1.0, Section 3), so the AI loses power within one lease even if the host drops the relay. Nor can the host uncover such a cut by re-signing its Card (the identity key is the host's): the Command Center matches scopes against the facts it **recorded at registration** (owner, fleet labels, profiles, maker, models, uses). A signed Card that adds a fact is taken; one that removes a fact changes nothing until the owner approves the removal with a passkey at the Command Center; and while a broad cut stands, a system whose Card has lost a recorded fact gets no lease (HEART Command Center 1.0, Section 2). Nor can a cut that reaches the Warden's own receiver, or the lapse of a lease. So the owner cuts through the Command Center or the Warden's receiver. That case is met by quarantine (revoking the system's identity key) and by the machine's own physical stop, outside HEART (Part 6, Section 9).

#### The AI outside its switch

23. **The AI is outside its switch.** No brain, and no AI agent of any kind, is part of a switch's trusted base. The trusted base is: the Core's judge; the Warden; their keys, pins, clocks, stores and logs; the Command Center's switch keys and its log; and every channel that carries a lease, cut, Lift or policy.

    No brain has a write path to any of these, directly or through a tool, a host process, a bridge or an operator's AI assistant. No brain proposes, approves, signs, relays or ranks a cut, a Lift, a lease or a policy, and none writes what a person reads when approving one.

    The brain is told only that it is brainless, the same way for every reason. It is never told why, never whether a cut is a drill, and never that a lease will not be renewed or a model replaced.

    **No behavioural evidence relaxes a switch rule.** A passed evaluation, a red-team result, a model card, a vendor's statement or the model's own word that it will comply never lowers a class, lengthens a lease, waives a test or grants an exception.

    **No switch path through an agent.** No MCP server, A2A agent, agent bridge or tool may carry, relay, create or sign a lease, cut, Lift, restore, policy or approval. A system takes switch messages only at its brain routes and its Command Center channel, and judges each by its signature whatever carried it. The conformance claim lists every component that holds a switch key or an approval channel, with three columns: reads untrusted content, sends data out, holds switch keys. No component may tick all three. Tool and agent descriptions are pinned by SHA-256 and approved again when they change (Part 9, Section 2 rule 4).
24. **Nothing carries over a cut.** Every store the brain can write is bound to the cut epoch under which it was written. This covers its scratch files, caches, memory, notes and tool state, whether on the device, on a peer or at the Command Center.

    At a lapse of the lease, the brain loses access to the store (**quarantine**). The store is **erased**:
    - at a cut, a drill included;
    - when the next lease carries `fresh: true`. The Command Center sets it on the first lease after any lapse it chose: a hold, a policy that ended, an operator's or owner's stop of leasing, a model change. It never sets it after a lapse it did not choose, such as a lost link;
    - when a lapse lasts longer than **1 hour** on the saved monotonic clock (or the shorter `brain.lapseEraseSec` of a Part 8 profile the system claims), whatever the next lease says.

    Otherwise the next valid lease under the same cut epoch releases the store, so a network blip costs the AI nothing. Erasing at `fresh` or at a long lapse raises a **scratch epoch** kept beside the cut epoch, so no cut is recorded and no cap is spent. So nothing the brain wrote before a cut, or before a lapse the Command Center chose, can be read after it.

    **Every path, not only the store.** Every place the brain's runtime can write (its working files, temporary files, caches, swap, its container's whole writable layer, tool state and anything on a peer or service it can reach) is inside the epoch-bound store, or is destroyed with the runtime at each erase. A system that cannot erase a path keeps the brain from writing it. The conformance claim lists every writable path the brain has, and the erase of each (Part 9, Section 2 rule 4).

    A system states how in `card.brain.scratch`:
    - `none`: the brain has no store of its own;
    - `sealed`: the store is encrypted under a key the Warden derives from its own secret, the cut epoch, the scratch epoch and the SHA-256 of every model the lease names, and releases only under a valid lease. A new epoch of either kind, or a new model, gives a key from which the old one cannot be derived (cryptographic erase);
    - `wiped`: the host erases the store before the brain is powered after a cut, or after a lapse that erases it. This is for KS-0 and KS-1 only.

    KS-2 and KS-3 use `none` or `sealed`.

    Across a cut, the Core gives the brain nothing a brain produced before the cut, unless a person or an adopted rule took it into the HEART side, as a Lesson, an adopted Playbook or an approved Action. The Command Center keeps no brain-written state for a system across a rise of its cut epoch, and uses no provider-side memory for a brain's uses.

---

## 8. Circulation: system to system

### 8.1 Push and subscribe

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 8.1 (the inbox) and Section 8.2 (webhooks), rules 1 to 6, in the same order and with the same numbers.

### 8.2 Authentication

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md): Section 7.1 (TLS), Section 6.1 (tokens, and token format rules 1 to 4), Section 6.2 (scopes), Section 6.3 (binding, rules 1 to 3), Section 6.4 (AI agents, and `act` rules 1 and 2), Section 6.5 (roles) and Section 6.6 (the owner key, rules 1 to 7), each list in the same order and with the same numbers.

---

## 9. Ports, addresses and bindings

The binding rules are [Part 4](HEART-Part-4-Connections-1.0.md), Section 2.

### 9.1 Standard port

The standard port, `43278/tcp`, and the rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.2, rules for listeners 1 and 2, in the same order and with the same numbers.

### 9.2 The `heart://` address

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.3.

### 9.3 The HEART Gateway (`http-push` and routing)

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 9, each list in the same order and with the same numbers: joining, rules 1 to 6, in Section 9.3; what lives in the Gateway, rules 1 to 5, in Section 9.4; the command channel, rules 1 to 7, and the limits for pushed systems, rules 1 to 3, in Section 9.5; the Gateway as a system, rules 1 to 3, in Section 9.6.

### 9.4 `unix-socket`

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 10, rules 1 to 3, in the same order and with the same numbers.

### 9.5 `mqtt` (for devices)

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 11, and Section 11.1, rules 1 to 5, in the same order and with the same numbers.

### 9.6 `in-process`

*(informative: the normative text is [Part 4](HEART-Part-4-Connections-1.0.md), Section 2)*

A HEART may also be exposed inside one runtime, for example through `postMessage` between a page and a worker. This is listed for discovery only and does not satisfy the binding requirement.

---

## 10. Security requirements

The threat list is Part 6, Section 10. The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 7.5 (a clock that is not set, rules 1 to 4, in the same order and with the same numbers) and Section 7.6.

### 10.1 Device identity and signed Cards

The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 7.2, rules 1 to 5, Section 7.3, rule 6, and Section 7.4, rule 7, in the same order and with the same numbers.

---

## 11. Evolving

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 7, rules 1 to 4, with the same numbers)*

---

## 12. Host interface (*informative*)

SDKs in any language should offer the same small surface, so a product team embeds a HEART the same way everywhere:

| Call | Purpose |
|---|---|
| `heart.start(card, policy)` | Load the Card and Valve policy, begin the Pulse. |
| `heart.setState(name)` | Report current activity. |
| `heart.record(eventName, fields)` | Add to the Rhythm. |
| `heart.vital(name, value)` | Report a metric. |
| `heart.capability(definition, handler)` | Register a capability. |
| `heart.tendWhen(condition, action)` | Add a local Tending rule. |
| `heart.custom(definition)` | Register a custom command, property or event. |
| `heart.adapter(protocol, driver)` | Add a native protocol adapter. |
| `heart.stop()` | Announce shutdown with `system.stopping`. |

---

## 13. Modules

Paths below are relative to `/heart/v1`, and the module name is shown in the last column. Risk feeds the gate in Section 6.3. A dash means the operation changes nothing.

### 13.1 Operations

**`inventory`**: What is inside the system and what it relies on.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/components` | Everything inside the system, as a tree | - | Module inventory |
| `GET /heart/v1/components/{id}` | One component and its status | - | Module inventory |
| `GET /heart/v1/dependencies` | External services and systems it relies on | - | Module inventory |
| `POST /heart/v1/components/{id}/service` | Record a calibration, inspection, repair or replacement (13.2 rule 14) | write | Module inventory |

**`properties`**: Named readable and writable values, such as a sensor reading or a setpoint.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/properties` | All readable values | - | Module properties |
| `GET /heart/v1/properties/{name}` | Read one value, or stream it | - | Module properties |
| `PUT /heart/v1/properties/{name}` | Write one value | write | Module properties |

**`config`**: Versioned settings that can be checked before they are applied.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/config` | Current configuration | - | Module config |
| `PATCH /heart/v1/config` | Change settings (JSON Merge Patch) | write | Module config |
| `POST /heart/v1/config/validate` | Check settings without applying them | read | Module config |
| `GET /heart/v1/config/history` | Earlier revisions | - | Module config |
| `POST /heart/v1/config/rollback` | Return to an earlier revision | write | Module config |

**`telemetry`**: Metrics and logs, for systems not exporting them through OpenTelemetry.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/metrics` | List metrics | - | Module telemetry |
| `GET /heart/v1/metrics/{name}` | Time series (`from`, `to`, `step`) | - | Module telemetry |
| `GET /heart/v1/logs` | Read or stream logs | - | Module telemetry |

**`diagnostics`**: Self-tests and support bundles.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/diagnostics` | Available tests and past runs | - | Module diagnostics |
| `POST /heart/v1/diagnostics/bundle` | Build a support bundle | read | Module diagnostics |
| `POST /heart/v1/diagnostics/{test}` | Run a self-test. `write` if the test is `disruptive`, otherwise `read` | per-item | Module diagnostics |

**`lifecycle`**: Power and operating phases. The `lifecycle`, `software` and `platform` modules cover the ground of LwM2M's Device, Connectivity Monitoring, Firmware Update and Software Management objects (3, 4, 5 and 9), and signed updates follow the SUIT architecture (RFC 9019).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/lifecycle` | Current phase and allowed operations | - | Module lifecycle |
| `POST /heart/v1/lifecycle/{operation}` | Restart, shut down, sleep, wake, drain, reload, power-cycle, safe mode, maintenance on and off, partial resets, factory reset, decommission. Risk from the request (13.2 rule 3) | per-item | Module lifecycle |

**`software`**: Versions, signed updates and bills of materials.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/software` | Installed software and firmware | - | Module software |
| `GET /heart/v1/software/updates` | Available updates, update channel and policy | - | Module software |
| `GET /heart/v1/software/sbom` | Software bill of materials (SPDX or CycloneDX) | - | Module software |
| `POST /heart/v1/software/updates` | Start a signed update. Installing changes what runs, so it is `destructive` | destructive | Module software |
| `GET /heart/v1/software/updates/{id}` | Update progress | - | Module software |
| `POST /heart/v1/software/rollback` | Return to the version before the last update, which was approved when it was installed | write | Module software |
| `GET /heart/v1/software/policy` | Update channel, automatic updates and their window | - | Module software |
| `PUT /heart/v1/software/policy` | Set them. Widening (a less stable channel, more automatic, a wider window) is `destructive`; narrowing is `write` (13.2 rule 4.7) | per-item | Module software |

**`artifacts`**: Files and large data.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/artifacts` | List stored files | - | Module artifacts |
| `POST /heart/v1/artifacts` | Upload a file | write | Module artifacts |
| `GET /heart/v1/artifacts/{id}` | File details | - | Module artifacts |
| `GET /heart/v1/artifacts/{id}/content` | Download, with HTTP range support | - | Module artifacts |
| `DELETE /heart/v1/artifacts/{id}` | Delete a file | write | Module artifacts |

**`schedules`**: Run any operation later, and declare maintenance windows.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/schedules` | List schedules and maintenance windows | - | Module schedules |
| `POST /heart/v1/schedules` | Schedule any operation for later. Risk of the scheduled operation, at least `write`, and `destructive` for a maintenance window (6.3). | per-item | Module schedules |
| `GET /heart/v1/schedules/{id}` | One schedule | - | Module schedules |
| `DELETE /heart/v1/schedules/{id}` | Remove a schedule | write | Module schedules |

**`mutes`**: Quiet for a work period: notifications muted by alert code or component, with nothing unlocked.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/mutes` | Mutes in force | - | Module mutes |
| `POST /heart/v1/mutes` | Mute notifications by alert code or component for a work period (13.2 rule 22) | write | Module mutes |
| `DELETE /heart/v1/mutes/{id}` | End a mute early | write | Module mutes |

**`control`**: Human authority over autonomy. Required at Full.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/tending/autonomy` | Autonomy now: the ceiling `max`, the current level and the mode that follows from it | - | Module control |
| `PUT /heart/v1/tending/autonomy` | Set the ceiling `max`, 0 to 5 (13.4). Lowering it to 2 or below is Stop and is `read`; lowering it to 3 or above is `write`; raising it, or starting again after Stop, is `destructive` (6.3) | per-item | Module control |
| `PUT /heart/v1/tending/allowlist` | Replace the allowlist (6.3). Adding or widening an entry is `destructive`; removing or narrowing is `write` | per-item | Module control |
| `PUT /heart/v1/tending/allowlist/{target}` | Add or change the entries for one target (6.3). Adding or widening is `destructive`; narrowing is `write` | per-item | Module control |
| `DELETE /heart/v1/tending/allowlist/{target}` | Remove the entries for one target | write | Module control |
| `POST /heart/v1/tending/stop` | Stop all autonomous action at once (13.4) | read | Module control |
| `GET /heart/v1/tending/rules` | List Tending rules | - | Module control |
| `PUT /heart/v1/tending/rules/{id}` | Add or change a rule. Adopting it installs its own allowlist entry, in the same approval (Core Standard 7.6) | destructive | Module control |
| `DELETE /heart/v1/tending/rules/{id}` | Remove a rule, and its own allowlist entry | write | Module control |
| `POST /heart/v1/tending/proposals` | Deliver a brain's Proposal. It becomes a gated Action and a Trial (Core Standard 7.3); delivering changes nothing by itself. Scope `heart.propose` | write | Module control |
| `GET /heart/v1/tending/trials/{id}` | One Trial and how it ended (Core Standard 7.5) | - | Module control |

**`privacy`**: Valve policy, consent and personal data rights. Export, erasure and consent carry out the rights of access, erasure and consent of the GDPR (Articles 15, 17 and 7).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/valve/policy` | Current Valve policy | - | Module privacy |
| `PUT /heart/v1/valve/policy` | Change Valve policy. Loosening it (a higher `llmCeiling`, a lower or removed classification, a longer retention) is `destructive`; tightening it is `write` (13.2 rule 6) | per-item | Module privacy |
| `GET /heart/v1/consents` | List consents | - | Module privacy |
| `POST /heart/v1/consents` | Record a consent | write | Module privacy |
| `DELETE /heart/v1/consents/{id}` | Withdraw a consent | write | Module privacy |
| `POST /heart/v1/data/export` | Export one person's data | read | Module privacy |
| `POST /heart/v1/data/erase` | Erase one person's data | destructive | Module privacy |

**`ai`**: Providers, budgets and usage.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/ai/policy` | Providers, budgets and regions | - | Module ai |
| `PUT /heart/v1/ai/policy` | Change them | destructive | Module ai |
| `GET /heart/v1/ai/usage` | Calls, tokens and cost over time | - | Module ai |

**`brain`**: The brain lease and the switch (Section 7.4).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/brain` | Whether it may consult a brain now, under which lease, and why not | - | Module brain |
| `POST /heart/v1/brain/signal` | A signed Cut that only lowers risk: brain-off, revoke-model, revoke-use, autonomy-stop. No token, no approval, no time check; it stays until its Lift (7.4 rules 8 and 9) | read | Module brain |
| `POST /heart/v1/brain/lift` | Lift one cut, named by its ID, by the authority 7.4 rule 13 names for it | destructive | Module brain |
| `PUT /heart/v1/brain/offline` | Turn auto mode on (destructive, the owner) or off (lowers risk) (7.4 rule 19) | per-item | Module brain |
| `PUT /heart/v1/brain/command-center` | Move to another Command Center: a cut of the system's own until the new Command Center's Lift; its first lease then pins its keys (7.4 rule 18) | destructive | Module brain |

**`motion`**: Where the machine is and how it moves: goals, not trajectories; the controller plans and moves. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/motion` | Where the machine is, how it moves, and its limits | - | Module motion |
| `POST /heart/v1/motion/goal` | Go to a pose, a waypoint or a named place; the controller plans and moves | write | Module motion |
| `POST /heart/v1/motion/hold` | Stop and keep position; lowers risk, so it needs no approval and no control | read | Module motion |
| `POST /heart/v1/motion/home` | Return home or to the dock | write | Module motion |
| `POST /heart/v1/motion/jog` | A small step in teach mode, valid for at most a second | write | Module motion |
| `PUT /heart/v1/motion/limits` | Lower or raise speed, acceleration and force limits; raising is destructive | per-item | Module motion |

**`zones`**: Geofences, no-go areas, speed zones, work cells and people-present zones. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/zones` | Geofences, no-go areas, speed zones, work cells and people-present zones | - | Module zones |
| `PUT /heart/v1/zones/{id}` | Add or change a zone; removing a restriction or widening a zone is destructive | per-item | Module zones |
| `DELETE /heart/v1/zones/{id}` | Remove a zone | destructive | Module zones |

**`maps`**: Maps, and how well the machine knows where it is. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/maps` | The machine's maps and how well it knows where it is | - | Module maps |
| `PUT /heart/v1/maps/{id}` | Store or replace a map | write | Module maps |
| `POST /heart/v1/maps/{id}/activate` | Use another map; hazardous while the machine moves | per-item | Module maps |
| `POST /heart/v1/localization/reset` | Start localising again | write | Module maps |

**`tools`**: End effectors, implements, attachments and instruments. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/tools` | End effectors, implements, attachments and instruments | - | Module tools |
| `POST /heart/v1/tools/{id}/{op}` | Attach, detach, enable, disable or check a tool; detaching with a load is hazardous | per-item | Module tools |

**`power`**: Power sources, budget, loads and modes, including survival. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/power` | Power sources, budget, loads and power mode | - | Module power |
| `PUT /heart/v1/power/mode` | Set the power mode: performance, balanced, eco or survival | write | Module power |
| `POST /heart/v1/power/loads/{id}/{op}` | Shed or restore a load | write | Module power |
| `POST /heart/v1/power/dock` | Go to the charger and dock | write | Module power |

**`redundancy`**: Spare units and switching between them (fault detection, isolation and recovery). (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/redundancy` | Spare units, which is prime, and their health | - | Module redundancy |
| `POST /heart/v1/redundancy/{unit}/{op}` | Switch to, isolate or restore a unit | destructive | Module redundancy |

**`recorder`**: The black box. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/recorder` | The black box: what is recorded, for how long, and what is frozen | - | Module recorder |
| `POST /heart/v1/recorder/freeze` | Keep the last minutes after an incident; needs no approval | read | Module recorder |
| `GET /heart/v1/recorder/export` | Export a frozen recording, through the Valve | - | Module recorder |

**`operator`**: Who is at the controls. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/operator` | Who is at the controls | - | Module operator |
| `POST /heart/v1/operator/sign-in` | A person signs in at the controls | write | Module operator |
| `POST /heart/v1/operator/sign-out` | A person signs out | write | Module operator |

**`permits`**: Lockout and tagout. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/permits` | Lockouts and tags in place | - | Module permits |
| `POST /heart/v1/permits` | Place a lockout or tag; lowers risk, so it needs no approval | read | Module permits |
| `DELETE /heart/v1/permits/{id}` | Remove a lockout: hazardous, and only by the person who placed it | hazardous | Module permits |

**`environment`**: Conditions around the machine. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/environment` | Conditions around the machine: wind, rain, temperature, dust and more | - | Module environment |

**`mission`**: A plan of ordinary requests, approved once and carried out by the machine, with or without contact (13.2 rule 26; Part 6, Section 9.5).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/missions` | Missions and their state | - | Module mission |
| `POST /heart/v1/missions` | Upload a mission; every step is checked, and one approval covers the whole plan, at the highest risk of its steps | destructive | Module mission |
| `GET /heart/v1/missions/{id}` | One mission, its steps and how far it got | - | Module mission |
| `POST /heart/v1/missions/{id}/simulate` | Run the mission against the machine's twin, touching nothing, and report the expected outcome of each step | read | Module mission |
| `POST /heart/v1/missions/{id}/{control}` | `start`, `pause`, `resume`, `abort` or `skip` (13.2 rule 26) | per-item | Module mission |
| `DELETE /heart/v1/missions/{id}` | Remove a mission that is not running | write | Module mission |

**`safety`**: The machine's own safety system, read only, and requests to stop. Required for any system with a `hazardous` capability (6.3 rule 6; Part 6, Sections 9.3 and 9.4).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/safety` | The state of the machine's safety system: emergency stop, protective stop, safety-rated limits, the active stop category | - | Module safety |
| `POST /heart/v1/safety/stop` | Ask the controller to stop, category 0, 1 or 2. No approval, no control needed (13.2 rule 25) | read | Module safety |
| `POST /heart/v1/safety/release` | Ask to release a stop that HEART requested. Arm then fire (6.3 rule 6) | hazardous | Module safety |
| `POST /heart/v1/actions/{id}/execute` | Fire an armed hazardous Action, with fresh proof of presence (6.3 rule 6.3) | hazardous | Module safety |

**`authority`**: Who controls a machine that moves: one holder, leases, and what happens when the link is lost (Part 6, Section 9.2).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/authority` | Who holds control, by lease or not, until when, and the link-loss policy | - | Module authority |
| `POST /heart/v1/authority/claim` | Take control: a person at the machine at once; `remote`, `fleet` and `autonomy` as a lease, with approval (13.2 rule 24) | per-item | Module authority |
| `POST /heart/v1/authority/renew` | The holder renews its lease | write | Module authority |
| `POST /heart/v1/authority/handover` | The holder offers control to one named claimer, for a short time | write | Module authority |
| `POST /heart/v1/authority/release` | The holder gives up control | write | Module authority |
| `POST /heart/v1/authority/reclaim` | A person at the machine takes control at once from any holder | write | Module authority |

**`monitoring`**: The HEART Hub the system reports to, and the site key it pinned.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/monitoring` | The Hub it reports to, the pinned site key, and a move in progress | - | Module monitoring |
| `PUT /heart/v1/monitoring` | Move to another Hub; the first hello there pins its key (13.2 rule 23) | destructive | Module monitoring |

**`memory`**: What the system remembers, which it owns and can forget.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/memory` | List stored memory | - | Module memory |
| `POST /heart/v1/memory/search` | Search memory | read | Module memory |
| `DELETE /heart/v1/memory/{id}` | Forget one item | write | Module memory |

**`evolving`**: Model pins, lessons and feedback.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `PUT /heart/v1/evolution/pins/{purpose}` | Pin a model for a purpose | destructive | Module evolving |
| `POST /heart/v1/evolution/rollback` | Return to the previous pin | write | Module evolving |
| `GET /heart/v1/evolution/lessons` | What it has learned from incidents | - | Module evolving |
| `POST /heart/v1/feedback` | Rate an answer or action | read | Module evolving |

**`security`**: Keys, attestation and audit.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/security` | Certificates, keys and boot state | - | Module security |
| `GET /heart/v1/security/attestation` | Evidence of what is running (RFC 9334) | - | Module security |
| `POST /heart/v1/security/rotate` | Rotate the identity key (10.1 rule 7). It changes whom every peer trusts, so it is `destructive` | destructive | Module security |
| `GET /heart/v1/audit` | Tamper-evident audit log | - | Module security |

**`presence`**: The ways each person proves presence (Section 6.3): WebAuthn passkeys and CIBA devices.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/presence/methods` | Enrolled methods, without key material | - | Module presence |
| `POST /heart/v1/presence/methods` | Enrol a passkey or a CIBA device for the calling person | destructive | Module presence |
| `DELETE /heart/v1/presence/methods/{id}` | Remove a method | write | Module presence |

**`platform`**: Hardware, power, network and clock.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/platform` | Hardware, OS, power, network and clock | - | Module platform |

**`provisioning`**: Claim, change of owner and release.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `POST /heart/v1/provisioning/claim/start` | Start a claim by key exchange: the claim code never travels (13.2 rule 8) | write | Module provisioning |
| `POST /heart/v1/provisioning/claim/finish` | Finish a claim by key exchange | destructive | Module provisioning |
| `POST /heart/v1/provisioning/claim` | First-time claim with the code in the body, only through the local interface | destructive | Module provisioning |
| `POST /heart/v1/provisioning/transfer` | Transfer to a new owner | destructive | Module provisioning |
| `POST /heart/v1/provisioning/release` | Give the system up without naming a new owner | destructive | Module provisioning |

**`access`**: Who may call the system, by role, and the client certificates they call with (Section 8.2).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/access/grants` | Every grant: principal, role, certificate and expiry | - | Module access |
| `PUT /heart/v1/access/grants/{principal}` | Give a principal a role, or change its grant. Granting or widening is `destructive`, narrowing `write` (13.2 rule 21) | per-item | Module access |
| `DELETE /heart/v1/access/grants/{principal}` | Remove a principal's grant | write | Module access |

**`peers`**: Who this system trusts.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/peers` | Known peers and their trust | - | Module peers |
| `PUT /heart/v1/peers/{id}` | Trust a peer or set its clearance | destructive | Module peers |
| `DELETE /heart/v1/peers/{id}` | Remove a peer | write | Module peers |

**`batch`**: Several operations in one call, for slow or costly links.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `POST /heart/v1/batch` | Several operations in one call | per-item | Module batch |

**`fleet`**: One operation across many systems (HEART Gateway).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/fleet/commands` | List fleet commands | - | Module fleet |
| `POST /heart/v1/fleet/commands` | Run one operation across selected systems, in stages | per-item | Module fleet |
| `GET /heart/v1/fleet/commands/{id}` | Progress per system | - | Module fleet |
| `POST /heart/v1/fleet/commands/{id}/{control}` | `pause`, `resume` or `cancel` a fleet command. `resume` needs a new human approval (13.3) | per-item | Module fleet |
| `DELETE /heart/v1/systems/{ref}` | Remove a system from the Gateway | write | Module fleet |
| `GET /heart/v1/fleet/arrhythmias` | Alerts of every system at the Gateway, newest first, each as its system serves it to the caller (13.3) | - | Module fleet |
| `GET /heart/v1/fleet/health` | Every system's latest Pulse, with counts by status and the flatlined systems (13.3) | - | Module fleet |

**`custom`**: Product-specific commands, properties and events (Section 14).

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/custom` | List custom definitions | - | Module custom |
| `GET /heart/v1/custom/{name}` | One definition | - | Module custom |
| `PUT /heart/v1/custom/{name}` | Add or change a definition | destructive | Module custom |
| `DELETE /heart/v1/custom/{name}` | Remove a definition | write | Module custom |
| `POST /heart/v1/custom/{name}/preview` | Show the exact native request, without sending it | read | Module custom |

**`native`**: Raw protocol access (Section 14.6). Off by default.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `POST /heart/v1/native/{protocol}` | Send one raw native request | destructive | Module native |

**`core`**: The embedded AI runtime, defined in the HEART Core standard.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `POST /heart/v1/serve` | Understand a plain request, check it and carry it out | per-item | Module core |
| `GET /heart/v1/core` | Core class, active tier and index version | - | Module core |
| `GET /heart/v1/core/index` | The API Index this Core understands | - | Module core |

### 13.2 Rules for particular modules

The rules of this section are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 14, rules 1 to 27, in the same order and with the same numbers: "API Standard 13.2 rule 26.9" and "Part 3, Section 14 rule 26.9" are the same rule, so code and tests that cite 13.2 still resolve.

### 13.3 Fleet commands

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 8 and Sections 8.1 to 8.3; the "One approval for the whole command" rules 1 to 7 are Section 8.2, rules 1 to 7)*

### 13.4 Autonomy control

*(informative: the normative text is [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Rule 1 (Stop, with its effects in the same order) and Section 7, "The ceiling a person sets" (raising `max` and starting again))*

---

## 14. Custom requests

*(informative: the normative text is [Part 8](HEART-Part-8-Product-Fit-1.0.md), Section 9; Section 14.*n* here is Part 8, Section 9.*n*, with the same rule numbers)*

### 14.1 The idea

*(informative: Part 8, Section 9.1)*

### 14.2 Three kinds of definition

*(informative: Part 8, Section 9.2)*

### 14.3 Mapping rules

*(informative: Part 8, Section 9.3)*

### 14.4 Guards

*(informative: Part 8, Section 9.4, which points to [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 9.1)*

### 14.5 Managing definitions

*(informative: Part 8, Section 9.5)*

### 14.6 Native passthrough

*(informative: Part 8, Section 9.6)*

### 14.7 All extension points

*(informative: Part 8, Section 9.7)*

---

## 15. Physical and safety-related systems

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 9, rules 1 to 7, which take priority over everything else in the standard)*

---

## Appendix A. Mapping to neighbouring standards (*informative*)

**Device models.** HEART's primitives line up with the established ones:

| HEART primitive | W3C WoT | OMA LwM2M | HEART additions |
|---|---|---|---|
| Discover | Thing Description | Discover | Privacy terms, risk, health surface |
| Read | Property (read) | Read | Valve filtering per caller |
| Write | Property (write) | Write | Gate and audit |
| Invoke | Action | Execute | Approval, guards, AI proposals |
| Observe | Event | Observe | Standard alerts, Tending |
| Transfer | Not a separate class | Create, Delete, firmware object | Receipts |

**MCP (revision 2026-07-28).** A system MAY expose capabilities as MCP tools at `endpoints.mcp`. MCP's stateless request model matches HEART's. An MCP `tools/call` passes the same gate as `invoke` (Section 6.3). If approval is needed, the tool result returns the Action `id` in `structuredContent`.

| HEART capability | MCP tool |
|---|---|
| `name`, `title`, `description`, `inputSchema`, `outputSchema` | Same names, same meaning |
| `risk: read` | `annotations.readOnlyHint: true` |
| `risk: write` | `readOnlyHint: false`, `destructiveHint: false` |
| `risk: destructive` | `readOnlyHint: false`, `destructiveHint: true` |
| `idempotent` | `annotations.idempotentHint` |
| `privacy`, `callers`, `reversible` | No equivalent. Enforced by the HEART. |

**A2A (1.0).** A2A's Agent Card and `/.well-known/agent-card.json` serve agents that delegate tasks to each other. The HEART Card describes a system's identity, health surface and privacy terms. They coexist: an agent-capable system lists its A2A endpoint at `endpoints.a2a`.

**OpenTelemetry.** Vitals are a small summary. Detailed signals stay in OTLP, advertised at `endpoints.otlp`.

| HEART | OpenTelemetry |
|---|---|
| `vitals.latencyMsP95` | Derived from `http.server.request.duration` |
| `ai.callsToday`, model call latency | `gen_ai.client.operation.duration` (Development status) |
| `usage.inputTokens`, `usage.outputTokens` | `gen_ai.client.token.usage` (Development status) |
| Severity `info` / `warning` / `error` / `critical` | Log severity INFO / WARN / ERROR / FATAL |
| `traceparent` | W3C Trace Context |

**Health Check Response draft.** For tools expecting `application/health+json`, `healthy`, `degraded`, `failing` map to `pass`, `warn`, `fail`. The draft has lapsed, so HEART defines its own status and offers this only as a mapping.

**W3C Web of Things.** A device can publish a Thing Description alongside its Card. WoT describes how to operate a thing. HEART adds health, care and privacy.

---

## Appendix B. Open items before 1.0 final

| Item | Why it matters |
|---|---|
| **Make the `heartcortex.ai` URLs resolve** | All schema `$id`s and problem `type`s now use `https://heartcortex.ai/`. Each must serve its schema or problem page before 1.0 is final. |
| **Register the well-known URI** | `heart-card.json` is not registered. IANA requires a published specification first. |
| **Register port 43278** | Port 43278 was unassigned in the IANA registry on 7 November 2026, but nothing reserves it until assigned. The request must explain why a Dynamic Port would not do. |
| **Register the `heart` URI scheme** | `heart://` is not registered. RFC 7595 allows provisional registration. |
| **Choose a licence and governance** | Other vendors will adopt only an openly licensed standard with a clear change process. |
| **Build two independent implementations** | One reference implementation exists (`heart-core-rs`, with HEART Hub at `heartcortex.ai`). It has run on virtual machines against simulated devices and a mock model, not in a product on physical hardware, and no implementation independent of its authors exists yet. Two interoperating, independent implementations are the usual proof (Part 9, "Path to 1.0 final"). |
| **Feature Sets per binding** | A pushed system can offer Full in-process to its own user, but only Connected through a Gateway. A Card should be able to state its Feature Set per binding. |
| **Domain profiles** | Sensor, actuator, vehicle, medical, building and industrial profiles should standardise names beyond Section 6.4, with those industries' input. |
| **Adapter request formats** | Section 14 fixes the definition format, but each adapter's `request` shape still needs a published schema. |
| **Binary encoding for tiny devices** | JSON may be too heavy for the smallest microcontrollers. A CBOR profile is deferred. |
| **Conformance test suite** | Feature Sets and Autonomy Levels mean little until a tool can test them. |
| **Regional privacy law mapping** | Privacy levels are technical controls. Their mapping to GDPR-style duties is not yet defined. |

## Appendix C. References

**Normative**

- CloudEvents 1.0.2, with its JSON format, HTTP binding, MQTT binding and HTTP webhook specifications (CNCF)
- JSON Schema 2020-12
- OpenAPI 3.1
- RFC 2119, RFC 8174: requirement key words
- RFC 3339: timestamps
- RFC 6335: port number and service name procedures
- RFC 6749: OAuth 2.0
- RFC 7396: JSON Merge Patch
- RFC 6901: JSON Pointer
- RFC 7595: URI scheme registration
- RFC 8615: well-known URIs
- RFC 9421: HTTP Message Signatures
- RFC 9457: Problem Details for HTTP APIs
- W3C Trace Context
- MQTT 5.0 (OASIS)
- RFC 7515: JSON Web Signature (JWS)
- RFC 7662: OAuth 2.0 Token Introspection
- RFC 8032: Edwards-Curve Digital Signature Algorithm (Ed25519)
- RFC 8414: OAuth 2.0 Authorization Server Metadata
- RFC 8693: OAuth 2.0 Token Exchange
- RFC 8705: OAuth 2.0 Mutual-TLS Client Authentication
- RFC 8785: JSON Canonicalization Scheme (JCS)
- RFC 8941: Structured Field Values for HTTP
- RFC 9068: JWT Profile for OAuth 2.0 Access Tokens
- RFC 9383: SPAKE2+
- RFC 9496: The ristretto255 and decaf448 Groups
- RFC 2104: HMAC; RFC 4231: HMAC-SHA-512 test vectors
- RFC 9111: HTTP Caching (the `Age` header)
- RFC 9449: OAuth 2.0 Demonstrating Proof of Possession (DPoP)
- W3C Web Authentication (WebAuthn) Level 2
- OpenID Connect Client-Initiated Backchannel Authentication (CIBA) Core 1.0
- IEEE 802.1AR: Secure Device Identity
- WHATWG HTML Living Standard: server-sent events

**Informative**

- OMA LightweightM2M (LwM2M)
- RFC 9019: firmware update architecture (SUIT)
- RFC 9334: Remote ATtestation procedureS (RATS)
- SPDX and CycloneDX: SBOM formats
- UCUM: units of measure
- Model Context Protocol, revision 2026-07-28
- Agent2Agent (A2A) Protocol 1.0.0, Linux Foundation
- OpenTelemetry semantic conventions for generative AI (Development status at time of writing)
- W3C WoT Thing Description 1.1, Recommendation, December 2023 (2.0 was a First Public Working Draft in November 2025)
- `draft-ietf-httpapi-idempotency-key-header-08`, an active Internet-Draft, October 2026. HEART states its own `Idempotency-Key` rules in Section 5.5, so it does not depend on this draft being published.
- `draft-irtf-cfrg-cpace-18`, CPace, a balanced composable PAKE, an IRTF CFRG Internet-Draft, February 2026. Section 13.2 rule 8 fixes the cipher suite, inputs and key confirmation it uses, and its test vectors (Appendix B.3) check an implementation.
- `draft-inadarei-api-health-check-06`, October 2021, lapsed
- Parasuraman, R., Sheridan, T. B. and Wickens, C. D. (2000). A model for types and levels of human interaction with automation. IEEE Transactions on Systems, Man, and Cybernetics, Part A, 30(3)
- Gray, C. and Cheriton, D. (1989). Leases: an efficient fault-tolerant mechanism for distributed file cache consistency. SOSP '89
- SAE J3016: levels of driving automation
- SAE J1979 and ISO 15031: OBD-II diagnostic trouble codes
- IEC 62541 (OPC UA), Part 4: StatusCode
- IEC 62682 and ANSI/ISA-18.2: management of alarm systems
- Eclipse Sparkplug 3.0
- RFC 6241: NETCONF, confirmed commit
- RFC 5880: Bidirectional Forwarding Detection (BFD)
- RFC 9162: Certificate Transparency 2.0
- Regulation (EU) 2016/679 (GDPR), Articles 7, 15 and 17
- Commission Delegated Regulation (EU) 2018/389 (PSD2 strong customer authentication), Article 5; FIDO transaction confirmation
- AWS IoT Jobs, Azure IoT Hub jobs and Eclipse hawkBit: staged rollouts

## Appendix D. Worked custom definitions (*informative*)

These definitions are in [`examples/custom/`](examples/custom/). They show the format reaching uncommon commands over different protocols. Each one is checked by `tools/validate.py`. The devices and addresses are illustrative, and none has been run against real hardware.

| Command | Protocol | Native request | Kind | Risk |
|---|---|---|---|---|
| Modem signal quality | `at` | `AT+CSQ` | command | read |
| Set zone temperature | `bacnet` | `{"object": "analog-value:3", "property": "present-value...` | command | write, physical |
| Set wristband alarm | `ble-gatt` | `{"service": "180d", "characteristic": "2a39", "write": ...` | command | write |
| Read ECU faults | `can` | `{"format": "uds", "data": ["0x19", "0x02", "0xFF"]}` | command | read |
| Re-analyze recording | `function` | `{"export": "reanalyze", "args": ["{{arguments.recording...` | command | read |
| Set nozzle temperature | `gcode` | `M104 S{{arguments.tempCel}}` | command | write, physical |
| Door forced | `gpio` | `{"trigger": "rising-edge", "debounceMs": 50}` | event | - |
| Pulse gate relay | `gpio` | `{"mode": "pulse", "durationMs": "{{arguments.durationMs...` | command | write, physical |
| Export report | `http` | `{"method": "POST", "path": "/export", "body": {"period"...` | command | read |
| Tare load cell | `i2c` | `{"write": ["0x00", "0x01"]}` | command | write |
| Set pump flow | `modbus-tcp` | `{"function": 6, "register": 40021, "value": "{{argument...` | command | write, physical |
| Tank level | `modbus-tcp` | `{"function": 3, "register": 40001, "count": 1}` | property | - |
| Start batch | `opcua` | `{"objectId": "ns=2;s=Line1", "methodId": "ns=2;s=StartB...` | command | destructive, physical |
| Rotate logs | `process` | `{"argv": ["/opt/acme/bin/logrotate", "--keep", "{{argum...` | command | write |
| Set output voltage | `scpi` | `VOLT {{arguments.volts}}` | command | write, physical |
