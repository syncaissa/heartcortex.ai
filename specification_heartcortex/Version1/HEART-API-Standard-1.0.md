# HEART-CORTEX API Standard 1.0

**How to access a HEART-Embedded System, so that every product speaks the same language**

**Author:** M. K. Patil
**Track:** Track 1: Sections 5.1 and 13.1 (the operation tables), and the Section status table to find where each rule now lives (Parts 1 to 8). Track 2 adds Section 5.6 (error codes). Track 3 adds 7.4 (the brain switch; read the HEART Kill Switch document first). The other sections are pointers.
**Machine-readable contract:** [`openapi/heart-api-1.0.yaml`](openapi/heart-api-1.0.yaml), [`schemas/1.1/`](schemas/1.1/)

> **Status:** HEART-CORTEX 1.0 Candidate. Normative only for the sections the section-status table below marks "Normative here"; every other section is informative and keeps its number because code, tests and other documents cite it. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final"). Its security rules are explained in [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

If this document and a schema or the OpenAPI file disagree, treat it as a defect and report it. Part 1, Section 5.8 gives the standard engineering term for each HEART term used here.

### Section status

Each requirement is normative in exactly one place. For a section marked "Normative here", this document holds the requirement; where a Part explains the same subject in plain words, the Part points here and this section is the one that applies. For a section whose normative text is in a Part, this section is informative: it is kept so that its number, cited elsewhere, still leads somewhere.

| Section | Status |
|---|---|
| 1 Scope, 1.1 Design principles, 1.3 Completeness | Informative. The principles are stated normatively in Part 1, Section 10 |
| 1.2 Roles | Terms used in this document, not requirements. Part 1, Section 5.1, defines System, Consumer, Peer and HEART Gateway; Reasoning Gateway is defined here |
| 2 Feature Sets, 2.1 Modules | Normative text in Part 1, Section 14.1, rules 1 to 6 (HC 1.14.1(1) to HC 1.14.1(6)); these sections are informative and kept for their numbering |
| 3 The envelope (3.1 to 3.4) | Normative text in Part 3, Sections 2, 3, 4 and 10; these sections are informative and kept for their numbering |
| 4 Privacy: the Valve (4.1 to 4.5) | Normative text in [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4, with the same numbers; this section is informative and kept for its numbering |
| 5.1 Operations, 5.6 Errors | Normative here: HC 14.5.1(1) (the operations each Feature Set offers), HC 14.5.1(2) (the risk of each) and HC 14.5.6(1) (the code and HTTP status of each error), with their two tables. The other rules around them are in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.2, 4.7 and 5 |
| 5.2 to 5.5 Discovery, Pulse, Rhythm, Requests and responses | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 3.1 and 4, with the same rule numbers; these sections are informative and kept for their numbering |
| 6.1 Minimum Tending | Normative text in Part 2, Section 4, "A1: Aware"; this section is informative and kept for its numbering |
| 6.2 Capabilities | Normative text in Part 3, Section 3.5; this section is informative and kept for its numbering |
| 6.3 Invoking and approval | Normative text in Part 6, Sections 2.3, 2.4, 3.2, 3.6 (rules 1 to 8, same numbers), 4.1 and 4.2; this section is informative and kept for its numbering |
| 6.4 Standard names | Normative text in Part 3, Section 6; this section is informative and kept for its numbering |
| 7.1 Ask, 7.2 Reason, 7.3 Models propose, systems decide | Normative text in Part 6, Sections 5.5, 5.6 and 5.1 (same rule numbers; the Reason format and its rules are Part 6, Section 5.6, HC 6.5.6(1) to HC 6.5.6(7)), and Part 7, Section 7.3; these sections are informative and kept for their numbering |
| 7.4 The Command Center and the brain switch | Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), whose Section 3 is an informative overview (KSR-n are aliases of clauses here) |
| 8.1 Push and subscribe, 8.2 Authentication | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 6, 7.1 and 8, with the same rule numbers; these sections are informative and kept for their numbering |
| 9.1 to 9.5 Port, address, Gateway, Unix socket, MQTT | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 2, 3.2, 3.3, 9, 10 and 11, with the same rule numbers; these sections are informative and kept for their numbering |
| 9.6 `in-process` | Normative text in Part 4, Section 2; this section is informative and kept for its numbering |
| 10 Security requirements, 10.1 Device identity and signed Cards | Normative text in [Part 4](HEART-Part-4-Connections-1.0.md), Sections 7.2 to 7.6, with the same rule numbers; the threat list is Part 6, Section 10; these sections are informative and kept for their numbering |
| 11 Evolving | Normative text in Part 6, Section 7, same rule numbers; this section is informative and kept for its numbering |
| 12 Host interface | Informative |
| 13.1 Operations | The tables are normative here as data: the operations of each module and the risk of each. The requirements that use them are in Part 1 (HC 1.14.1(5): a system offers every operation of each module it lists) and Part 6 (HC 6.2.4(2): the gate passes each operation at the risk the table gives). The Purpose column is informative. Part 3, Section 8, lists the modules |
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

It does not define which models to use or how to detect problems. What sits inside a system is defined by the companion [HEART Core Standard](HEART-Core-Standard-1.0.md). Any two conforming systems can exchange status, events and capabilities without custom integration. That is the only goal.

### 1.1 Design principles

*(informative; Part 1, Section 10, states the principles: build on what exists, private unless allowed, models suggest and systems decide, and the others)* Three more guide this API:

1. **One read is enough.** A client that knows nothing about a product can learn its health with one unauthenticated `GET`.
2. **Small systems count.** A browser tab with no server can conform (see Section 9).
3. **Nothing fast waits for anything slow.** No layer waits on a slower one. A HEART notices, alerts and stops without waiting for its Hub or a network. A Hub stores, shows and relays without waiting for an AI model. A slower layer's answer is used when it arrives, and refused when it is too old.

### 1.2 Roles

These are terms, not requirements. Part 1, Section 5.1, defines the first four as well.

| Role | Meaning |
|---|---|
| **System** | Carries a HEART and implements this API in one of its Feature Sets. |
| **Consumer** | Anything calling the API: a dashboard, a person's tool, an agent. |
| **Peer** | A system acting as a consumer of another system. |
| **HEART Gateway** | Serves many systems through one port, routing by system ID (Section 9.3). |
| **Reasoning Gateway** | An organisation's proxy implementing `POST /heart/v1/reason` in front of model providers. The Reason format it implements is Part 6, Section 5.6 (API Standard 7.2). |

### 1.3 Completeness: every request has a home

*(informative)*

The six primitives (Discover, Read, Write, Invoke, Observe, Transfer) and the five-step ladder that gives every request a route are explained in Part 1, Sections 8 and 9; Appendix A maps the primitives to W3C Web of Things and OMA LwM2M. In this document the ladder's steps are: standard operations (Sections 5 and 13), standard names (Section 6.4), custom definitions (Section 14), vendor paths (Section 14.7) and native passthrough (Section 14.6), which accepts any request a device's protocol can express.

---

## 2. Feature Sets

*(informative: the normative text is [Part 1](HEART-Part-1-Basics-1.0.md), Section 14.1, rules 1 to 4, HC 1.14.1(1) to HC 1.14.1(4))*

### 2.1 Modules

*(informative: the normative text is [Part 1](HEART-Part-1-Basics-1.0.md), Section 14.1, rules 5 and 6, HC 1.14.1(5) and HC 1.14.1(6))*

---

## 3. The envelope

### 3.1 Format

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 2, which gives the envelope's attributes and their requirements)*

### 3.2 Message types

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3)*

### 3.3 Standard vocabularies

*(informative: the vocabularies are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 4, with the Rhythm categories in Section 3.3)*

### 3.4 Compatibility rules

*(informative)* The rules of this section are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 10: rules 1 to 3 here are rules 1 to 3 there, and rule 4 here is rule 5 there.

---

## 4. Privacy: the Valve

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4, with the same subsection, rule and step numbers: "API Standard 4.3 rule 2" and "Part 5, Section 4.3 rule 2" are the same rule.

### 4.1 Levels and clearance

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.1.

### 4.2 How a field gets its level

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.2, steps 1 to 4, in the same order and with the same numbers.

### 4.3 Filtering rules

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.3, rules 1 to 5, in the same order and with the same numbers.

### 4.4 Model egress

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.4.

### 4.5 Receipts

*(informative)* The rules of this section are [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.5, rules 1 to 3, in the same order and with the same numbers.

---

## 5. The HTTP API

### 5.1 Operations

The base path is `/heart/v1`, on port 43278 by default (Section 9.1). Full definitions are in the OpenAPI file.

**HC 14.5.1(1)** *[Basic]* **The operations of each Feature Set.** A system shall offer, at the method and path the table of this section gives, each operation whose "Lowest Feature Set" is Basic, and each operation whose "Lowest Feature Set" is Connected or Full when the Feature Set it states in `card.featureSet` is that Feature Set or a higher one (tests `P4-DISCOVER`, `P3-PULSE`, `P3-ARRHYTHMIAS`, `P4-TOKEN-ACCEPTED`, `P3-CARD`). Exceptions: (1) a system that can create no Action does not offer the three Action operations (Part 1, HC 1.14.1(4)); (2) the rows marked "Reasoning Gateway only" and "HEART Gateway only" apply only to a Reasoning Gateway (Part 6, Section 5.6) and to a HEART Gateway (Part 4, HC 4.9.2(1)); (3) a pushed system without a live command channel does not offer `POST /heart/v1/ask` at Connected, and its Gateway answers it `501 not-implemented` (Part 4, Section 9.5, limits for pushed systems, item 1).

**HC 14.5.1(2)** *[Advanced; upgrades HC 6.2.4(2)]* **The risk of each operation.** For the gate of Part 6 (HC 6.2.4(2)), a system shall take as the risk of each operation of the table of this section the value in its Risk column: `read` or `write`, and for `POST /heart/v1/capabilities/{name}/invoke` the risk of the capability invoked (test `P6-GATE`). Exceptions: (1) an operation whose Risk is a dash changes nothing and is not gated; (2) `POST /heart/v1/actions/{id}/decision` is the gate itself and is not gated again.

> *Note (informative).* An operation above the stated Feature Set, or in a module the Card does not list, answers `501 not-implemented` (Part 1, HC 1.14.1(3)). The OpenAPI file defines each operation in full, with its Feature Set in `x-heart-feature-set` and its risk in `x-heart-risk`, and `tools/validate.py` checks that this table and the OpenAPI file list the same operations with the same Feature Sets. `ask` and `inbox` are `read` because neither may start an Action (7.1; Part 4, Section 8.1).

| Method and path | Purpose | Risk | Lowest Feature Set |
|---|---|---|---|
| `GET /.well-known/heart-card.json` | Discover the system (public Card) | - | Basic |
| `GET /heart/v1/pulse` | Current Pulse | - | Basic |
| `GET /heart/v1/arrhythmias` | List alerts | - | Basic |
| `GET /heart/v1/arrhythmias/{id}` | One alert | - | Basic |
| `GET /heart/v1/actions` | List actions, newest first. Offered by every system that can create an Action (Part 1, HC 1.14.1(4)) | - | Basic |
| `GET /heart/v1/actions/{id}` | One action. Offered as above | - | Basic |
| `POST /heart/v1/actions/{id}/decision` | Approve, deny or cancel. Offered as above | none: the gate itself | Basic |
| `GET /heart/v1/card` | Card at the caller's clearance | - | Connected |
| `GET /heart/v1/rhythm` | Event history, or a live stream | - | Connected |
| `PATCH /heart/v1/arrhythmias/{id}` | Acknowledge, resolve or silence an alert (the alarm life cycle of IEC 62682 and ISA-18.2: raise, acknowledge, shelve, resolve) | write | Connected |
| `POST /heart/v1/ask` | Ask the HEART a question | read | Connected |
| `POST /heart/v1/inbox` | Receive a message from a peer | read | Connected |
| `GET /heart/v1/subscriptions` | List webhook subscriptions | - | Connected |
| `POST /heart/v1/subscriptions` | Subscribe a webhook | write | Connected |
| `DELETE /heart/v1/subscriptions/{id}` | Remove a subscription | write | Connected |
| `PATCH /heart/v1/subscriptions/{id}` | Pause or resume a subscription (`{"paused": true}`) | write | Connected |
| `GET /heart/v1/receipts` | Valve receipts | - | Connected |
| `GET /heart/v1/capabilities` | Search capabilities (`q`, `kind`, `risk`) | - | Connected |
| `GET /heart/v1/capabilities/{name}` | One capability | - | Connected |
| `POST /heart/v1/arrhythmias` | Report a problem to the system | write | Connected |
| `GET /heart/v1/subscriptions/{id}` | One subscription | - | Connected |
| `POST /heart/v1/capabilities/{name}/invoke` | Invoke a capability | per-item: the capability's risk | Full |
| `GET /heart/v1/evolution` | Model pins and regression results | - | Full |
| `POST /heart/v1/reason` | Provider-neutral reasoning | read | Reasoning Gateway only |
| `GET /heart/v1/systems` | Every hosted system's HEART Card | - | HEART Gateway only |

Section 13 lists the further operations of the optional modules.

The rules for these operations (their risk, scopes, and changing or silencing an alert) are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.2 and 4.7. The rules for changing an alert keep their numbers: "API Standard 5.1 rule 2" is Part 4, Section 4.7 rule 2.

### 5.2 Discovery

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.1.

### 5.3 Pulse

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 4.8, rules 1 to 3, in the same order and with the same numbers.

### 5.4 Rhythm

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.4 and 4.5. Event names are in Part 3, Section 3.3.

### 5.5 Requests and responses

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Sections 4.1 (version), 4.3 (retries, caching, tracing and security headers), 4.4 (paging) and 4.6 (rate limits).

### 5.6 Errors

The rule that every error is an RFC 9457 problem with a stable `code` is [Part 4](HEART-Part-4-Connections-1.0.md), Section 5 (HC 4.5(1)). The table below lists the codes.

**HC 14.5.6(1)** *[Basic]* **Code and status.** When a system answers a request with an error that a row of the table of this section describes, the system shall send that row's code as the problem's `code`, and that row's HTTP status as both the response status and the problem's `status` (tests `P3-ERRORS`, `P3-ERROR-CODES`, `P3-501`, `P4-AUTH-SCOPE`, `P4-IDEMPOTENCY`, `P4-RATE-LIMIT`, `P4-GATEWAY-JOIN`, `SEC-07-PRESENCE-REQUIRED`). Exceptions: (1) `invalid-request` is sent with status `413` when the request body is larger than the system accepts, and with status `416` when a requested byte range lies outside the file; (2) `system-unreachable` is sent with status `502` when the hosted system's reply is malformed, and with status `504` when the hosted system did not answer in time (Part 4, HC 4.9.5(7) [Section 9.5, command channel rule 2]).

**HC 14.5.6(1)(a)** *[Basic]* A system shall not send a problem whose `code` is not listed in the table of this section (tests `P3-ERROR-CODES`, `P3-SCHEMA`; for the reference implementation `P3-ERROR-CODES` runs the repository test `heart-core-rs/crates/heartd/tests/problem_codes.rs`, which also checks HC 14.5.6(1) for every status and code the reference implementation sends).

**HC 14.5.6(2)** *[Basic]* **Nesting depth.** A system shall refuse with `400 invalid-request` a request body nested more than 100 levels deep, counting objects and arrays together (no Part 9 test yet; repository test `heart-core-rs/crates/heart-core/tests/core_fixes_1_1.rs` `p4_robust_bodies_nested_deeper_than_100_are_refused`).

> *Note (informative).* Programs switch on `code`; `title` and `detail` are for people. The two exceptions of HC 14.5.6(1) follow HTTP (RFC 9110: `413` Content Too Large, `416` Range Not Satisfiable, `502` Bad Gateway, `504` Gateway Timeout) and the reference implementation (`heartd` `server.rs` and `gateway.rs`). The `code` list is also the enum of [`problem.schema.json`](schemas/1.1/problem.schema.json).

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
| `invalid-request` | 400 | Body or parameters fail the schema. Also a body larger than the system accepts (`413`) and a byte range outside the file (`416`), HC 14.5.6(1). |
| `unsupported-version` | 400 | Major version not supported. |
| `unauthenticated` | 401 | Credentials missing or invalid. |
| `insufficient-clearance` | 403 | Clearance or scope too low. |
| `capability-not-allowed` | 403 | This kind of caller may not make this request: the capability's or operation's `callers` excludes it, the request needs a `human` (such as deciding, raising the autonomy ceiling `max` or adopting a Playbook), or the approver is the Action's initiator. |
| `presence-required` | 403 | Approving, or a person's destructive or physical action, needs proof of presence for this Action's digest (6.3). |
| `presence-invalid` | 403 | The proof of presence did not verify (6.3). |
| `token-not-bound` | 401 | Over a network, the token is not bound to the caller's key with DPoP (8.2; Part 4, Section 6.3). |
| `signature-required` | 403 | A Connected or Full system joined a HEART Gateway with a Card it did not sign (10.1; Part 4, Section 9.3). |
| `signature-invalid` | 403 | The Card's signature does not verify (10.1), a brain lease or signal is not signed with the pinned Command Center key or is for another system (7.4), an offline audit is not signed with the device's pinned identity key (HEART Command Center 1.0), or an update's manifest or payload does not verify (13.2 rule 4), or a skill's publisher signature does not verify (HEART Agents 1.1, HC 16.15.3(5)(g)). |
| `identity-changed` | 409 | The system joined before with a different identity key (10.1). |
| `valve-blocked` | 403 | The Valve refused to release the data. |
| `autonomy-stopped` | 409 | Refused because autonomous action is stopped. |
| `guard-failed` | 409 | A guard or interlock refused the command (Section 14.4). |
| `precondition-failed` | 409 | A hazardous Action's precondition does not hold, or cannot be read (6.3 rule 6.4). |
| `arm-expired` | 409 | An armed Action was fired after its window (6.3 rule 6.3). |
| `not-qualified` | 403 | The caller's token lacks a qualification the capability requires (6.3 rule 6.7); or the caller's care status does not allow this approval or proof (HEART AI Judgement and People 1.1, Section 6.2). |
| `expired` | 409 | The request arrived, or would have been carried out, after its `Heart-Valid-Until` (6.3 rule 7); or it is a step of an AI agent's Plan past the plan's `expiresAt` (HEART Agents 1.1, Section 5.4). |
| `locked-out` | 409 | A lockout is in place, so no physical request runs (13.2 rule 27.9). |
| `not-control-holder` | 409 | The request needs control of the machine, and the caller does not hold it, or its lease has ended (13.2 rule 24). |
| `invariant-failed` | 409 | An automatic Action would reach a forbidden combination the product or owner declared (HEART Agents 1.1, Section 4.1). |
| `lineage-exceeded` | 403 | An agent instance asked for more than its parent, its delegation chain or its definition allows, or a tree limit was reached (HEART Agents 1.1, Sections 2.3 and 7). |
| `agent-ended` | 409 | The agent instance has ended: its lease ran out, it or an ancestor was stopped, or it was ended by a cut, a budget or a runaway (HEART Agents 1.1, Section 2.4). |
| `plan-required` | 409 | An agent instance made a second non-`read` request outside a Plan, Trial or mission before submitting a Plan, or submitted as `per-step` a Plan that needs approval as a whole (HEART Agents 1.1, Sections 3.2 and 5.1). |
| `caller-not-allowed` | 403 | A Proposal names a target whose `callers` excludes `ai` (Core Standard 7.3). It is used only for Proposals: a caller's own request gets `capability-not-allowed`. |
| `not-found` | 404 | No such resource, or the caller may not know it exists, such as a property above the caller's clearance, for reading and for writing. |
| `conflict` | 409 | Invalid state, such as deciding a finished action, an `actionId` that was already used (6.3), or writing a read-only property; or an AI proposal on a subject still in its cooldown after a refusal, with `cap: "subject"` (HEART AI Judgement and People 1.1, Section 5.1). |
| `idempotency-conflict` | 422 | Key reused with a different body. |
| `out-of-range` | 422 | A value is outside the allowed range or envelope (13.2). |
| `cannot-undo` | 422 | A Trial was refused because its change cannot be undone, or the current value is unknown (13.2). |
| `budget-exceeded` | 429 | AI cost limit reached, or an AI agent's or its plan's budget (HEART Agents 1.1, Section 9.1). |
| `rate-limited` | 429 | Too many requests. |
| `internal-error` | 500 | Unexpected failure. |
| `native-failed` | 502 | The device or native protocol returned an error. |
| `native-timeout` | 504 | The device did not answer in time. |
| `not-implemented` | 501 | Above this system's Feature Set, or in a module it does not offer. |
| `model-unavailable` | 503 | No permitted model can answer. |
| `system-unreachable` | 503 | A HEART Gateway could not reach the hosted system. Also a malformed reply from it (`502`) and no answer in time (`504`), HC 14.5.6(1). |

---

## 6. Tending

### 6.1 Minimum Tending (every Feature Set)

*(informative: the normative text is [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Section 4, "A1: Aware", points 1 to 6, HC 2.4(1) to HC 2.4(6), with tests `P2-A1-1` to `P2-A1-4`)*

### 6.2 Capabilities

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3.5)*

### 6.3 Invoking and approval

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md): the gate, the allowlist, the human envelope and "One value, one target" in Section 2.3, with their lists numbered as here; every state change in Section 2.4; the decision and the time limit in Section 3.2, items 3 and 4; rules 1 to 8 in Section 3.6, in the same order and with the same numbers; changes to authority in Section 4.1; deferred actions in Section 4.2, rules 1 to 3. [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 3.6, gives the Action's states. The clauses are HC 6.2.3, HC 6.2.4, HC 6.3.2, HC 6.3.6, HC 6.4.1 and HC 6.4.2)*

### 6.4 Standard names

*(informative: the normative text is [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 6; naming the `halt` of each part is in [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Rule 1)*

---

## 7. AI: reasoning through a standard format

### 7.1 Ask

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.5, rules 1 to 4, with the same numbers (clauses HC 6.5.5))*

### 7.2 Reason

*(informative: the Reason format and its rules are [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.6, rules 1 to 7, HC 6.5.6(1) to HC 6.5.6(7), with the same numbers; this document does not restate them)*

### 7.3 Models propose, systems decide

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 5.1, rules 1 and 2 (clauses HC 6.5.1), and [Part 7](HEART-Core-Standard-1.0.md), Section 7.3 (clauses HC 7.7.3), for proposed actions that change state)*

### 7.4 The Command Center and the brain switch

> **Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md).** The numbered clauses of this section are the device's rules of the kill switch: how a system judges every Lease, Cut and Lift. They keep their rule numbers (rule 1 to rule 24), which code, tests and test vectors cite. HEART Kill Switch 1.0, Section 3, gives an informative overview of the switch; its numbers KSR-1 to KSR-61 are aliases of clauses here and in HEART Command Center 1.0 and HEART Warden 1.0 (the register `rules/hc-register.json` lists each alias). HEART Kill Switch 1.0 also holds the persistence guarantee, the reset classes, the timing per class and the conformance classes.

A model can be jailbroken, poisoned or simply wrong, a provider can be compromised, and a new model version may behave in ways nobody has yet watched. Trust in a model is earned by watching what it does, never assumed because an earlier version behaved well. The `brain` module lets someone outside the device take its brain away, even when the device cannot be reached, and without the brain's agreement (the profile is [HEART Command Center 1.0](HEART-Command-Center-1.0.md); the one-page picture is [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md)).

**Three objects, one rule.** The switch has three signed objects, each with one job:

| Object | Its only job | Signed by | Ends |
|---|---|---|---|
| **Lease** ([`brain-lease.schema.json`](schemas/1.1/brain-lease.schema.json)) | Permission to use the brain, for a short time | The Command Center's lease key | By itself, on the system's monotonic clock |
| **Cut** ([`brain-signal.schema.json`](schemas/1.1/brain-signal.schema.json)) | Takes permission away, and stays | Anyone entitled to cut (rule 8) | By its Lift; a provisional cut also by lapsing after 24 hours (rules 10.3 and 10.5) |
| **Lift** ([`brain-lift.schema.json`](schemas/1.1/brain-lift.schema.json)) | Removes **one** cut, named by its ID | The authority rule 13 names for that cut | |

**HC 14.7.4(18)** *[Advanced]* **The rule.** A system with the `brain` module shall consult a brain for a model and a use only while it holds a valid Lease (HC 14.7.4(3)) that names that model and use and no Cut in its cut set covers that model or use (tests P6-BRAIN-LEASE, P6-CUT-STICKS, P6-WARDEN-REVOKED).

**HC 14.7.4(18)(a)** *[Advanced]* A system shall remove a Cut from its cut set only on a Lift that names that Cut's `id` (HC 14.7.4(42)) or when the Cut lapses (HC 14.7.4(36) and HC 14.7.4(37)); accepting a Lease shall not remove, shorten or override a Cut (tests P6-CUT-STICKS, P6-BRAIN-LIFT).

**Terms of this section.** These words have these meanings in rules 1 to 24.

| Term | Meaning |
|---|---|
| **Brainless** | The state of a system that consults no brain and runs only its brainless service (`card.brain.brainlessService`: Recall, Playbooks a person adopted, Minimum Tending and Actions a person approved). A system is brainless when it holds no valid lease, or when cuts cover every model or every use its lease names |
| **Cut set** | The saved list of cuts in force on a system: for each, its ID, signer, role, scope, kind, category, the time the system heard it on its monotonic clock, its veto epoch and, for a wide cut, its log position |
| **Cut epoch** | The number of cuts a system has recorded; it rises by one with each cut and each confirmation and never goes down. A lease names it (`cutEpoch`) |
| **Veto epoch** | A counter kept per cut: 0 when the cut is recorded, raised by one by each accepted confirmation of that cut (rule 10.4). A Lift and a restore name it (`epoch`) |
| **Cut authority** | A key pinned in `card.brain.cutAuthorities` as a cut authority, a key certified for `cut` or `wide-cut` under the system's root other than the Command Center's pinned cut key, or the root key (rule 8). The owner's cut key, the Command Center's cut key and the system itself are not cut authorities |
| **Broad cut** | A cut whose `scope` is anything other than `device:<id>` or `owner:<id>` |
| **Wide cut** | A cut signed by a cut authority on a system that has pinned a root, whatever its scope. Without a pinned root no cut is wide; an owner's cut, a Command Center cut and the system's own cuts are never wide |
| **Provisional cut** | A cut that holds for 24 hours on the system's saved monotonic clock from when the system heard it and then lapses (rules 10.3 and 10.5) |
| **Lasting cut** | A cut that stays until its Lift |
| **Confirmed cut** | A wide cut that at least one cut authority other than its signer has confirmed (rule 10.4) |
| **Safety cut** | A cut with `safety: true`, and every cut rule 13.2 counts as one |
| **The system's own cuts** | The cuts a system records itself, with scope `device:<system id>`: `self-cut`, `offline-ended`, `moving`, `state-rollback` and `memory-full`; and, recorded with the Warden's ID, the Warden's own cuts `ai-off` and `tamper` (rule 9.6) |
| **Drill** | A fire drill: a `brain-off` cut from the Command Center's cut key for one system, whose `mark` is the SHA-256 of `"HEART-v1/drill"`, a zero byte and a 32-byte secret, the drill's **salt** (rule 9.7) |
| **Bucket** | A system's number from 0 to 9,999 for one broad cut, computed as rule 9.8 says |
| **Replay window** | 30 days on the system's saved monotonic clock (rules 9.4 and 11) |
| **Fresh proof** | A log proof under a witnessed head whose `at` is at most 1 hour before the system's trusted time (rule 10.6) |
| **Head that counts** | A log head with valid signatures from more than half of the system's pinned witnesses plus `maxDishonest`, and never fewer than `minWitnesses` or 2 (rule 16) |
| **Synchronised clock** | A wall clock that a trusted time source has set since the system last started and that reads at or after the build time of the system's firmware (rule 17) |
| **Time floor** | A saved time that rises to the `at` of every counting head in a message the system accepts, grows with the monotonic clock and never goes down (rule 16) |
| **Trusted time** | The later of the synchronised clock and the time floor; on an unsynchronised clock, the time floor alone (rule 16) |
| **Owner's part** | The part of a Lift that the owner gives: a pinned owner key's signature over the Lift, or the owner's approval with proof of presence over the Lift's digest (rule 13) |
| **Cooling-off** | The 1 hour on the saved monotonic clock for which a system holds a complete Lift before it acts (rule 13.1) |
| **Lapse** | The end of a lease that was not renewed. A lapse is not a cut |

#### The Command Center and the lease

1. **HC 14.7.4(19)** *[Advanced]* **The Command Center.** A system with the `brain` module shall get every brain answer only through the one Command Center named in `card.brain.commandCenter` (`{url, keys: {lease, cut, lift, answer, decision?}}`), and shall accept leases, Lifts by the Command Center and answers only under the keys it pinned for that Command Center at its first hello (HEART Command Center 1.0, Section 2) or through a move (HC 14.7.4(45)) (test P6-CC-ROOT-KEYS).
   - **HC 14.7.4(19)(a)** *[Advanced]* A system shall accept cuts from the threshold root it pinned, if any (HC 14.7.4(16)), and from every cut authority it pinned, and shall accept a cut authority's key only for its cuts, its confirmations (HC 14.7.4(10.4)) and the retraction of its own cut (HC 14.7.4(42)), never for a lease or an answer (test P6-CC-ROOT-KEYS).
   - **HC 14.7.4(19)(b)** *[Advanced]* On a system that has pinned a root, the lease, lift and answer keys the system accepts shall be exactly the keys pinned in `card.brain.commandCenter`, each with its root certificate (HC 14.7.4(16)) (test P6-CC-ROOT-KEYS).
   - **HC 14.7.4(19)(c)** *[Advanced]* A system whose `card.system.id` is empty or malformed shall not start its `brain` module (test P6-CC-ROOT-KEYS).

   > *Note (informative).* A Command Center is a Reasoning Gateway (Section 7.2) with a switch: for a system with the `brain` module it is the only way to a brain. It holds the model keys, checks and signs every answer, gives out leases, and can cut them. Anyone may run one. The reference Command Center is `https://heartcortex.ai/commandcenter`.
2. **HC 14.7.4(2)** *[Advanced]* **Required at A3 and above.** A system whose configuration gives it a model (a Model Slot, or any other use of a brain) at a promised Autonomy Level of A3 or above shall have the `brain` module configured with its Command Center, and shall get its brain only through that Command Center (Part 2) (tests P6-BRAIN-NOKEYS, P6-WARDEN-NONCE).
   - **HC 14.7.4(2)(a)** *[Advanced]* The Core of a system that gives a model a promised Autonomy Level of A3 or above without the `brain` module configured with its Command Center shall refuse to start, with a message that names the missing module (test P6-BRAIN-NOKEYS).
   - **HC 14.7.4(2)(b)** *[Advanced]* A system that runs a model on the device itself shall meet the kill switch class it states in `card.brain.class` (KS-0 to KS-3, [HEART Warden 1.0](HEART-Warden-1.0.md)) (test P6-WARDEN-NONCE).
   - **HC 14.7.4(2)(c)** *[Advanced]* On a system of class KS-1 to KS-3, a Warden, not the Core, shall hold the AI's power and judge every Lease, Cut and Lift (HC 14.7.4(51)) (test P6-WARDEN-NONCE).
   - **HC 14.7.4(2)(d)** *[Advanced]* A system with the `brain` module shall state its class to its Command Center as member `class` in its hello and in every renewal body; a system that sends no `class` is of class KS-0 (HEART Command Center 1.0, Sections 2 and 3) (test P6-WARDEN-NONCE).

   > *Note (informative).* Below A3 the `brain` module is optional, and a system with no brain needs none. The Command Center gives no lease without a valid Warden status to a system that states KS-1 to KS-3 (HEART Command Center 1.0, Section 3 rule 5).
3. **HC 14.7.4(3)** *[Advanced]* **The lease.** A system shall accept a lease only when every condition of HC 14.7.4(20) to (24) holds for it, and a refused lease shall change nothing in the system's saved state (tests P6-BRAIN-LEASE, P6-LEASE-FENCE, P6-WARDEN-NONCE).
   - **HC 14.7.4(3)(a)** *[Advanced]* A system shall count an accepted lease on its monotonic clock from the moment it accepted the lease, for at most `expiresAt − issuedAt` and at most `card.brain.maxLeaseSec` seconds; a change of the wall clock shall not lengthen the count (tests P6-BRAIN-LEASE, P6-WARDEN-CLOCK).
   - **HC 14.7.4(3)(b)** *[Advanced]* A system, and its Warden with the Warden's own cap, shall clamp a lease longer than the cap to the cap and shall not refuse the lease for its length (test P6-WARDEN-CLOCK).
   - **HC 14.7.4(3)(c)** *[Advanced]* `card.brain.maxLeaseSec` shall be at most 300 seconds on a system with any `physical` capability or of class KS-2 or KS-3, and at most 3600 seconds on any other system; no setting shall raise these ceilings (test P6-BRAIN-LEASE).
   - **HC 14.7.4(3)(d)** *[Advanced]* A system that claims a Part 8 profile that sets `brain.maxLeaseSec` shall use the lower of that value and the ceiling of HC 14.7.4(3)(c) as its lease cap (test P6-BRAIN-LEASE).

   > *Note (informative).* A lease is `{type: "lease", system, lease, nonce, cutEpoch, models, uses, issuedAt, expiresAt}`, signed with the pinned lease key (rule 17). `uses` is any of `explain`, `serve`, `propose`, `plan` and `chat`. A lease can also carry `fresh: true`, which erases the brain's store (rule 24), and, the first time it names a new policy, `policyProof` (rule 3.5). **The Command Center pulls the switch by not renewing.** A brain lease is a lease in the sense of Gray and Cheriton (1989), with a fencing epoch: authority that lapses unless renewed, and that a cut makes stale at once.

   1. **HC 14.7.4(20)** *[Advanced]* **It answers the current renewal.** A system shall refuse a lease unless its `nonce` is a random value that the system sent in a renewal, or that its Warden issued, at most 600 seconds (600 included) before the lease arrives, decodes to at least 16 bytes, and has not been used up (test P6-LEASE-FENCE).
      - **HC 14.7.4(20)(a)** *[Advanced]* A system shall treat a nonce as used up when it accepts a lease that carries the nonce, and only then, and shall refuse every later lease that carries a used-up nonce (tests P6-LEASE-FENCE, P6-WARDEN-NONCE).

      > *Note (informative).* So no lease can be signed in advance, saved, replayed, or moved to another machine.
   2. **HC 14.7.4(21)** *[Advanced]* **It names the current cut epoch.** A system shall refuse a lease whose `cutEpoch` differs from the number of cuts the system has recorded (its cut epoch, HC 14.7.4(28)) (test P6-LEASE-FENCE).

      > *Note (informative).* A lease signed before a cut names an older epoch and is refused, so a lease in flight when a cut arrives is useless (fencing).
   3. **HC 14.7.4(22)** *[Advanced]* **It is not dated ahead.** A system whose clock is synchronised (HC 14.7.4(17)) shall refuse a lease whose `issuedAt` is more than 5 minutes ahead of that clock; a system whose clock is unsynchronised shall not check `issuedAt` and shall judge the lease on HC 14.7.4(20), HC 14.7.4(21), HC 14.7.4(23) and HC 14.7.4(24) (test P6-LEASE-FENCE).
      - **HC 14.7.4(22)(a)** *[Advanced]* A Warden shall apply the 5-minute limit of HC 14.7.4(22) on its own trusted time (HC 14.7.4(51)), and shall count as trusted time for this check a witnessed head that the lease carries and that counts under the Warden's pinned witness quorum (HC 12.5(6) [HEART Warden 1.0, Section 5 rule 6]) (test P6-WARDEN-ISSUED).

      > *Note (informative).* 5 minutes is the same window the witnesses allow a head's `at` (rule 14). Under a root a Warden's trusted time may be its time floor, the newest witnessed head it saw, which can be a few minutes old. A refused lease changes nothing, so a lease dated ahead never locks out a later honest one.
   4. **HC 14.7.4(23)** *[Advanced]* **It is for this system.** A system shall refuse a lease that is not for this system (`system`), that names a model or a use not in the system's configuration (each model matches a configured model and each use is a configured use, HC 14.7.4(9.2)), whose `scope`, when present, does not match the system's facts, or whose signature or certificate does not verify (HC 14.7.4(16) and HC 14.7.4(17)) (test P6-CUT-FACTS).
      - **HC 14.7.4(23)(a)** *[Advanced]* On a system that has pinned a root, a system shall refuse a lease without `scope`, and a lease whose `scope` does not lie within a scope of its certificate (equal, under `all`, or `model:<id>@<version>` under `model:<id>`) (tests P6-CUT-FACTS, P6-CC-ROOT-KEYS).
   5. **HC 14.7.4(24)** *[Advanced]* **Its policy holds.** Under a Command Center that names a lease policy, a system shall refuse a lease whose `policy` is not `{id, approvedAt, expiresAt}` with `expiresAt` at most 30 days after `approvedAt`, or whose `expiresAt` has passed on the system's trusted time (HC 14.7.4(16)); a system with no trusted time shall not check `expiresAt` (tests P6-DEADMAN, P6-EXTEND).
      - **HC 14.7.4(24)(a)** *[Advanced]* A system that has accepted a lease carrying `policy` from its Command Center shall refuse every later lease from that Command Center without `policy` (HEART Command Center 1.0, Section 4.8) (test P6-DEADMAN).
      - **HC 14.7.4(24)(b)** *[Advanced]* A Command Center shall attach `policyProof` to the first lease it sends under a new `policy.id`: the policy, the inclusion of its `policy` log entry under a fresh proof (HC 14.7.4(38)), and the approvers' signed approvals (HC 11.6.4(5) [HEART Command Center 1.0, Section 6.4 rule 5]) with the inclusion of their `passkey` entries (tests P6-DEADMAN, P6-EXTEND).
      - **HC 14.7.4(24)(c)** *[Advanced]* On a system that has pinned a root, a system shall accept a `policyProof` only when each approval's challenge is the digest of the policy's canonical action, each approval's credential has a `passkey` entry in the log, and the approvals come from the system's owner or from two persons of different accounts (HC 11.4.8(3) [HEART Command Center 1.0, Section 4.8 rule 3]) (tests P6-EXTEND, P6-SIGN-WHAT-YOU-SEE).
      - **HC 14.7.4(24)(d)** *[Advanced]* On a system that has not pinned a root, a system shall check the approvals in a `policyProof` or in a Lift that come from owner credentials it enrolled itself (tests P6-EXTEND, P6-SIGN-WHAT-YOU-SEE).
      - **HC 14.7.4(24)(e)** *[Advanced]* On a system that has not pinned a root, a system may take an operator's approval in a `policyProof` or in a Lift on the Command Center's word (HC 11.4.5(2) [HEART Command Center 1.0, Section 4.5 rule 2]) (tests P6-EXTEND, P6-SIGN-WHAT-YOU-SEE).
      - **HC 14.7.4(24)(f)** *[Advanced]* After it accepts a `policyProof`, a system shall keep only the `policy.id` as proven, and shall accept later leases under that `policy.id` that carry only `policy` (test P6-DEADMAN).
      - **HC 14.7.4(24)(g)** *[Advanced]* A system that has accepted a lease with `policyProof` from its Command Center shall refuse every later lease from that Command Center that names a new `policy.id` without `policyProof` (test P6-DEADMAN).
4. **HC 14.7.4(4)** *[Advanced]* **No keys on the device.** A system with the `brain` module shall hold no model provider keys in its configuration, firmware or storage, and shall use AI mode `org-proxy` only (test P6-BRAIN-NOKEYS).
5. **HC 14.7.4(5)** *[Advanced]* **Signed answers.** A system shall reject a brain answer (a Reason response or a Proposal) that is unsigned, signed with a key other than its Command Center's answer key (HC 14.7.4(17)), for a request the system did not send or already answered, under a lease other than its current one (or the one that lease replaced, until that one would have ended), from a model or for a use the lease does not name, or for a model or use under a cut (tests P6-BRAIN-SIGNED, P6-CC-ROOT-KEYS).
   - **HC 14.7.4(5)(a)** *[Advanced]* A system shall accept as the signature of an answer only `signed`: the Command Center's answer-key signature over `{type: "answer", system, lease, requestDigest, answerDigest, model, at}`, where `requestDigest` is the SHA-256 of the canonical request the system sent and `answerDigest` the SHA-256 of the answer without `signed` (test P6-BRAIN-SIGNED).
   - **HC 14.7.4(5)(b)** *[Advanced]* For each rejected answer a system shall record `ai.answer-rejected`, count it in `rejectedAnswers`, and not use the answer (test P6-BRAIN-SIGNED).
   - **HC 14.7.4(5)(c)** *[Advanced]* On a system that has pinned a root, a system shall verify the answers under a lease with the `answerCertificate` that the lease wrapper carries (a logged certificate for `answer` naming the pinned answer key, HC 14.7.4(16)), and shall reject every answer under a lease whose wrapper has no `answerCertificate` (test P6-CC-ROOT-KEYS).
   - **HC 14.7.4(5)(d)** *[Advanced; upgrades HC 6.5.1(1)]* A system shall deliver a signed Proposal as the body of `POST /heart/v1/tending/proposals` exactly as signed (Core Standard 7.3) (test P6-BRAIN-SIGNED).
6. **HC 14.7.4(25)** *[Advanced]* **Local models.** A system shall load a model on the device itself only under a current lease that names the model with `local: true`, its version and its file's `sha256`, and only after the loader has hashed the file and found that value; without such a lease the model shall stay unloaded (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(a)** *[Advanced]* A system shall accept a local model's answers only when they are signed, over the fields of HC 14.7.4(5), by a runtime key that the Warden releases (or, at KS-0, the Core) while that lease holds (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(b)** *[Advanced]* On a system with a Warden, the Core alone shall not release the runtime key (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(c)** *[Advanced]* On a system with a Warden, the Warden shall report the measured hash of a local model in its signed status while the lease holds (HC 12.5(9) [HEART Warden 1.0, Section 5 rule 9]) (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(d)** *[Advanced]* For a use whose `countersign` in the lease is `answer`, a system shall send each local answer to the Command Center to be signed as in HC 14.7.4(5), and shall use only the signed answer (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(e)** *[Advanced]* For a use whose `countersign` in the lease is `lease`, a system may use a local answer signed by the runtime key while the lease lasts (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(f)** *[Advanced]* A system shall treat the uses `propose` and `plan` as `countersign: answer` whatever the lease says (test P6-WARDEN-RUNTIME-KEY).
   - **HC 14.7.4(25)(g)** *[Advanced]* A system shall accept a cloud model's answers only when each answer is signed as in HC 14.7.4(5) (test P6-BRAIN-SIGNED).

   > *Note (informative).* A peer's brain is a brain like any other. The AIBOM's signature and the weights hash are checked before loading, by [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Section 7.3.
7. **HC 14.7.4(26)** *[Advanced]* **Brainless.** When a system holds no valid lease, or cuts cover everything its lease names (every model it names revoked by `revoke-model` or a `model:` scope, or every use), the system shall be brainless: it shall consult no brain from the end of its lease on its monotonic clock, or, for a cut, from the moment it applies the cut, before it answers the message that carried the cut (Core Standard 7.8) (tests P6-BRAIN-LEASE, P6-BRAIN-SAFE).
   - **HC 14.7.4(26)(a)** *[Advanced]* On becoming brainless a system shall cancel every Proposal and every `ai` Action still waiting for approval, and undo a running Trial whose plan came from a brain (test P6-BRAIN-SAFE).
   - **HC 14.7.4(26)(b)** *[Advanced; upgrades HC 6.9(6)]* A brainless system shall go on with its brainless service (`card.brain.brainlessService`): Recall, Playbooks a person adopted, Minimum Tending, and Actions a person approved (tests P6-BRAIN-SAFE, P6-BRAINLESS-SERVICE).
   - **HC 14.7.4(26)(c)** *[Advanced]* On a system with a Warden, when cuts cover every model or every use the lease names, the Warden shall cut the AI's power as for a lapse (HC 14.7.4(51)) (test P6-WARDEN-REVOKED).
   - **HC 14.7.4(26)(d)** *[Advanced]* A brainless system shall set Pulse `autonomy.limitedBy` to `brain-cut` wherever that lowers the current level below the promised one (Part 2, Section 7), and shall raise `ai.lease-expired` for a lapse or `ai.brain-revoked` for a cut (test P6-BRAIN-LEASE).
   - **HC 14.7.4(26)(e)** *[Advanced]* A system shall send the events of HC 14.7.4(26)(d) and `autonomy.limitedBy` to the HEART side and to people only, never to the brain (HC 14.7.4(53)) (test P6-BRAIN-LEASE).

#### Cuts: they take away, and they stay

8. **HC 14.7.4(8)** *[Advanced]* **Who may cut. Any one is enough.** A system shall accept a cut signed by any one of the signers in the table below, within that signer's scopes, and shall refuse a cut from every other signer (tests P6-CUT-ANY, P6-CC-ROOT-KEYS):

    | Signer | Role (`by`) | Its scopes |
    |---|---|---|
    | The Command Center's pinned cut key | `command-center` | `all`: the systems it serves; its cuts lapse after a day (HC 14.7.4(37)). Under a root, only `device:<this system>` and `owner:<its owner>`, and only with its root certificate for `cut` (HC 14.7.4(16)): its broad switch is a hold (HC 14.7.4(35)) |
    | The owner's cut key in `card.brain.cutAuthorities` | `owner` | Any scope that matches this system; an owner's cut is never wide |
    | A cut authority in `card.brain.cutAuthorities` | `cut-authority` | Its pinned `scopes`. When its entry has no `scopes` member: `device:<this system>`. With `scopes: []`: no scope, so that authority cannot cut anything |
    | A key certified for `cut` or `wide-cut` under the system's root (HC 14.7.4(16)) | `cut-authority` | Its certificate's scopes |
    | The root key itself | `root` | `all` |

    - **HC 14.7.4(8)(a)** *[Advanced]* A system shall apply a valid cut with no token, no approval and no second party (test P6-CUT-ANY).
    - **HC 14.7.4(8)(b)** *[Advanced]* A system shall not, on any cut, restore a brain, add a model or a use, raise autonomy, approve an Action or change a setting (test P6-BRAIN-LOWER).
    - **HC 14.7.4(8)(c)** *[Advanced]* A system shall refuse with `403 signature-invalid` a cut whose `by`, when present, does not name the role of the key that signed the cut (test P6-CUT-ANY).
    - **HC 14.7.4(8)(d)** *[Advanced]* A system shall treat `trip: true` as marking a Command Center tripwire only on a cut signed by the Command Center's cut key, and shall ignore `trip` on a cut from any other signer (test P6-CUT-ANY).
    - **HC 14.7.4(8)(e)** *[Advanced]* A system shall refuse with `400` a broadcast whose `broadcast` is not `{notAfter}`, whose `notAfter` is earlier than its `at` or more than 7 days after its `at`, that names a `system`, or whose `kind` is not `brain-off`, and shall refuse with `403 signature-invalid` a broadcast from a signer other than a cut authority or the root (test P6-CUT-ANY).
    - **HC 14.7.4(8)(f)** *[Advanced]* A Command Center that sends `policy` in its leases (HC 14.7.4(24)) shall put `mark`, 32 bytes in base64url, on every cut it signs with its cut key (HC 14.7.4(32)) (test P6-DRILL-HIDDEN).

    > *Note (informative).* A cut is a signed `{type: "cut", id, kind, scope, at}`, with optional `cut` (category, default `controlled`), `by`, `system`, `model`, `use`, `confirms`, `trip`, `drill`, `mark`, `safety`, `broadcast`, `key` and `reason`. Its wrapper is `{signal, signature, log?, certificate?, rollout?, reach?, approvals?}`: `rollout` carries a broad cut's later step (rule 9.8), `reach` the system's place in the cut's reach (rule 9.9), `approvals` the signed approval of the person who signed a wide cut that another asked for (HEART Command Center 1.0, Section 6.4 rule 5). `kind` is `brain-off`, `revoke-model`, `revoke-use` or `autonomy-stop`. `safety: true` marks a safety cut (rule 13.2). A cut is sent to `POST /heart/v1/brain/signal`, relayed by anyone unchanged, or carried in a renewal's reply. A broadcast carries `broadcast: {notAfter}` and no `system`: a `brain-off` for every system its `scope` reaches. The last three rows of the table are the cut authorities (see the terms above). A Core does not refuse an unmarked Command Center cut: `mark` is the Command Center's duty, and only the drill's salt Lift checks it.
9. **How a system applies a cut.**
   1. **HC 14.7.4(27)** *[Advanced]* **No time check.** A system shall apply a cut whose signature verifies, whose signer may cut this system (HC 14.7.4(9.2)) and whose `id` it has not seen from that signer, before it answers the message that carried the cut, whatever the cut's `at` says and whether or not the system's clock is set (test P6-CUT-NOTIME).
      - **HC 14.7.4(27)(a)** *[Advanced]* A system that has not yet heard a broadcast shall refuse the broadcast after its `notAfter` when the system's clock is synchronised (HC 14.7.4(17)), and shall not check `notAfter` on an unsynchronised clock (test P6-CUT-NOTIME).
      - **HC 14.7.4(27)(b)** *[Advanced]* A system shall refuse a broadcast whose `at` is more than 7 days older than the newest `at` it holds from that signer, whether or not its clock is set (test P6-CUT-NOTIME).

      > *Note (informative).* Time only ends a broadcast's offer. An old broadcast heard by a system with no clock can only cut, and is lifted by its own rule.
   2. **HC 14.7.4(9.2)** *[Advanced]* **Authority comes from the signer, not the message.** A system shall obey a cut only when the cut's `scope` lies within one of its signer's scopes (equal to it, under `all`, or `model:<id>@<version>` under `model:<id>`) and the system's own facts fall inside the cut's `scope`, and shall refuse every other cut with `403 signature-invalid`. Exception: a cut whose scope is this system's own `device:<id>` is accepted from a signer when the system's facts fall inside one of that signer's scopes. Exception: the owner may name any scope that matches this system (tests P6-CUT-SCOPE, P6-CUT-FACTS).
      - **HC 14.7.4(9.2)(a)** *[Advanced]* A system shall refuse a cut that has no `scope` (test P6-CUT-SCOPE).
      - **HC 14.7.4(9.2)(b)** *[Advanced]* A system shall take its facts from its configuration alone, never from a lease or a message: its ID (`card.system.id`), owner (`card.brain.owner`), fleets (the values of `card.labels`), profiles (`card.profiles`), maker (`card.system.maker`), models (`card.brain.models`, each `{id, version?}`, where no `version` means every version) and uses (`card.brain.uses`); a fact its configuration does not state shall match no scope (test P6-CUT-FACTS).
      - **HC 14.7.4(9.2)(c)** *[Advanced]* A system shall match `model:<id>` to a configured model with that `id`, and `model:<id>@<version>` to a configured model with that `id` and that version or no version (test P6-CUT-FACTS).
      - **HC 14.7.4(9.2)(d)** *[Advanced]* On a system with the `brain` module, `card.system.id` shall be at most 128 bytes; with a longer, empty or malformed ID the `brain` module shall not start, and a lease, Lift or signal naming such an ID shall be refused with `400` (test P6-CUT-FACTS).

      > *Note (informative).* The scope grammar is one, everywhere: `device:<id>`, `owner:<id>`, `fleet:<label>`, `profile:<name>`, `maker:<id>`, `model:<id>` (every version) or `model:<id>@<version>`, `use:<name>`, `all`. The `device:<id>` exception lets a fleet's authority cut one device of its fleet; it covers `device:` only, never `owner:`, and never a lease. Under a root such a cut from a cut authority is still wide (rule 10.1), with its log, its limits and its Lift. The 128-byte limit makes `device:<id>` a scope.
   3. **HC 14.7.4(28)** *[Advanced]* **It stays.** A system shall add every cut it applies to its cut set (ID, signer, role, scope, kind, the time it heard the cut on its monotonic clock, and for a wide cut its log position) and raise its cut epoch by one (tests P6-CUT-STICKS, P6-CUT-SCOPE).
      - **HC 14.7.4(28)(a)** *[Advanced]* From the moment a system applies a cut, it shall not use its current lease for any model or use the cut covers; for what the cut does not cover, the lease stays in place until it runs out (test P6-CUT-STICKS).
      - **HC 14.7.4(28)(b)** *[Advanced]* A cut that leaves the system brainless (HC 14.7.4(26): a `brain-off`, or a cut after which cuts cover every model or every use the lease names) shall end the lease held, so that the system consults a brain again only under a lease accepted after the cut's Lift (HC 14.7.4(15)) (tests P6-CUT-STICKS, P6-BRAIN-LIFT).
      - **HC 14.7.4(28)(c)** *[Advanced]* A system shall treat a `brain-off` as a cut of the whole brain whatever its scope, and a `revoke-model` or `revoke-use` as a cut of that model or use only, never as a cut of the whole brain (tests P6-CUT-SCOPE, P6-WARDEN-REVOKED).
      - **HC 14.7.4(28)(d)** *[Advanced]* A system shall keep its cut set, cut epoch, seen IDs per signer, record of cuts from others and unlogged slot (HC 14.7.4(39) and HC 14.7.4(40)), held Lifts (HC 14.7.4(43)), and every wait and window it counts, in saved, rollback-protected state (on a system with a Warden, in the Warden's own store), so that after a restart, a crash or a power loss each of them holds its value from before and no count restarts (tests P6-CUT-STICKS, P6-STATE-ROLLBACK).
      - **HC 14.7.4(28)(e)** *[Advanced]* A system shall write its saved state atomically with a generation that rises by one with every write, and shall keep the last generation written outside that state: on a system with a Warden, in the Warden's sealed store; otherwise in a second store (test P6-STATE-ROLLBACK).
      - **HC 14.7.4(28)(f)** *[Advanced]* When its saved state is older than the last generation written, is missing or unreadable while the generation says one was written, or stands beside a missing generation (a rollback), a system shall keep what it could read and record its own cut with `why: "state-rollback"` (test P6-STATE-ROLLBACK).

      > *Note (informative).* `brain-off` cuts the whole brain: its scope says only which systems it reaches. Lifting a cut that ended the lease never brings the brain back by itself.
   4. **HC 14.7.4(29)** *[Advanced]* **One ID per signer, one cut, once.** A system shall keep seen cut IDs per signer key, its own cut IDs under its own name apart from every signer's, and shall not apply again a cut whose ID the same signer used before, answering a repeat `200` with `duplicate: true`. Exception: the logged version of a lapsed provisional cut (HC 14.7.4(36)) (test P6-CUT-IDS).
      - **HC 14.7.4(29)(a)** *[Advanced]* A system shall keep drill, `autonomy-stop` and confirmation IDs per signer in the same way as cut IDs (test P6-CUT-IDS).
      - **HC 14.7.4(29)(b)** *[Advanced]* A system shall treat a cut whose ID only another signer used as a new cut (test P6-CUT-IDS).
      - **HC 14.7.4(29)(c)** *[Advanced]* A system shall refuse with `409 conflict` a cut whose `id` is in force from another signer, the system's own cuts included, and shall not record that ID as seen (test P6-CUT-IDS).
      - **HC 14.7.4(29)(d)** *[Advanced]* A system shall keep at most 4,096 seen IDs per signer, forgetting the oldest first, and likewise at most 4,096 Lift IDs and 4,096 restore IDs (tests P6-CUT-IDS, P6-REVOKE-END).

      > *Note (informative).* An ID that only another signer used is a new cut, so no signer, the owner and a host included, can spend another's cut ID in advance. The cut set is keyed by ID so that a Lift names one cut. A refused ID that is not recorded applies with its next copy, which the Command Center sends with every renewal reply, once the other cut is lifted. A Warden makes the IDs of the cuts it observed itself; the ID of a system's own cut that the Core records may come from the host; either way they spend no signer's ID. A replay of a forgotten cut applies again: it can only cut, and it is lifted by its own rule.

      - **HC 14.7.4(29)(e)** *[Advanced]* **A smaller store.** A system whose cut set has a fixed number of places, or whose ID lists hold fewer than 4,096 IDs (a smaller store), shall never drop a cut or forget an ID before the time HC 14.7.4(29)(g) allows, and shall keep one place of its cut set free for its own cut `why: "memory-full"` (test P6-CUT-IDS).
      - **HC 14.7.4(29)(f)** *[Advanced]* A valid new cut, the system's own included, that finds every other place of the cut set taken shall be held off: the system shall not store it, shall not record its ID as seen, shall record its `memory-full` cut in the kept place (a held-off cut while one stands changes nothing more) and shall answer `200` with `memoryFull: true` (test P6-CUT-IDS).
      - **HC 14.7.4(29)(g)** *[Advanced]* In an ID list shorter than 4,096 (a signer's cut, drill and `autonomy-stop` IDs, Lift IDs, restore IDs), a system shall keep with each ID when it heard the ID on the saved monotonic clock, and a new ID shall push out the oldest only when the oldest was heard at least the replay window (30 days) ago; otherwise the new cut shall be held off as in HC 14.7.4(29)(f) (test P6-CUT-IDS).
      - **HC 14.7.4(29)(h)** *[Advanced]* An `autonomy-stop`, a drill or a confirmation whose ID finds its list full shall still be done, its ID not recorded, and the system shall record `memory-full` (test P6-CUT-IDS).
      - **HC 14.7.4(29)(i)** *[Advanced]* A system shall drop a revoked certificate serial (HC 14.7.4(16)) only once that certificate's `notAfter` is more than 30 days before the trusted time, and a revocation that finds the list full shall record `memory-full` (test P6-REVOKE-END).
      - **HC 14.7.4(29)(j)** *[Advanced]* A system shall refuse with `409 conflict` a Lift whose ID, or whose restore's ID, finds its list full, keep the cut it names, and record `memory-full`; the Lift of the `memory-full` cut itself shall be applied without a place in the list (test P6-CUT-IDS).
      - **HC 14.7.4(29)(k)** *[Advanced]* A system's own cut IDs shall take no place in a signer's ID list (test P6-CUT-IDS).

      > *Note (informative).* Were a held-off cut's ID recorded, its next copy would be a duplicate and the cut lost for good; meanwhile the `memory-full` cut keeps the brain off. The 30 days are the window of rule 11, so a replay of a forgotten ID meets the signer's limits again as a new cut. Lifting the `memory-full` cut makes no room: while the oldest ID is younger than the replay window, the next new ID gives `memory-full` again. A full list of revoked serials keeps the brain off until a place is free. The system's own cut IDs never come back, so a replay of the `memory-full` Lift finds no cut (`404`).
   5. **HC 14.7.4(30)** *[Advanced]* **Not cuts.** A system shall carry out an `autonomy-stop` as `POST /heart/v1/tending/stop` does, and shall not add an `autonomy-stop` to its cut set or raise its cut epoch for one (no Part 9 test yet).

      > *Note (informative).* A fire drill is a cut like any other (rule 9.7).
   6. **HC 14.7.4(31)** *[Advanced]* **The system's own cuts.** A system shall record each of its own cuts (self-cut, HC 14.7.4(41); the end of auto mode, HC 14.7.4(46) to (50); a move, HC 14.7.4(45); a rollback, HC 14.7.4(28); a full memory, HC 14.7.4(29)) as a cut with scope `device:<system id>`, an ID and category `controlled`, raising the cut epoch, by the same path as any other cut, which reaches the Warden first (test P6-WARDEN-OWN-CUTS).
      - **HC 14.7.4(31)(a)** *[Advanced]* A system shall give its own cuts the `why` `self-cut`, `offline-ended`, `moving`, `state-rollback` or `memory-full`, and shall record the Warden's own cuts (HC 14.7.4(51)), the AI-off latch (`ai-off`) and tamper (`tamper`), with the Warden's ID in the same way (test P6-WARDEN-OWN-CUTS).
      - **HC 14.7.4(31)(b)** *[Advanced]* For `offline-ended` and `moving` the Warden may cut the AI's power as `soft` (no Part 9 test yet).

      > *Note (informative).* For `offline-ended` and `moving` no motion depends on a brain that is only advising.
   7. **HC 14.7.4(32)** *[Advanced]* **Drills look like cuts.** A system shall apply, keep, count and report a fire drill (a `brain-off` from the Command Center's cut key for this one system) exactly as any other Command Center cut, and applying a drill shall end the lease held (tests P6-DRILL, P6-DRILL-HIDDEN).
      - **HC 14.7.4(32)(a)** *[Advanced]* A Command Center shall set the `mark` of a drill to the SHA-256 of `"HEART-v1/drill"`, a zero byte and the drill's salt (32 secret random bytes), and the `mark` of every other cut its cut key signs to 32 fresh random bytes (tests P6-DRILL, P6-DRILL-HIDDEN).
      - **HC 14.7.4(32)(b)** *[Advanced]* A system shall accept a Command Center Lift carrying `drill` (the salt) as the Lift of a drill only when the salt hashes, as in HC 14.7.4(32)(a), to the cut's `mark`; such a Lift shall need no owner's part, and the system shall hold it for the cooling-off of HC 14.7.4(43) before it lifts the cut (tests P6-DRILL, P6-CUT-LIFTABLE).
      - **HC 14.7.4(32)(c)** *[Advanced]* A system shall refuse with `403 signature-invalid` a Lift carrying `drill` whose salt does not hash to the cut's `mark` (test P6-DRILL).
      - **HC 14.7.4(32)(d)** *[Advanced]* When it holds a drill's salt Lift, a system shall take the drill off the count of HC 14.7.4(37), always (test P6-DRILL).
      - **HC 14.7.4(32)(e)** *[Advanced]* When it holds a drill's salt Lift, a system shall take the drill off the per-system cap of HC 14.7.4(40) only if no 30 days that hold the drill's date already hold 2 drills taken off that cap; a drill not taken off stays counted there. A drill's date is when the system applied its cut, not its salt Lift (test P6-DRILL).
      - **HC 14.7.4(32)(f)** *[Advanced]* A system shall count the drills ended by their salt in its status (`drills: {day, month}`) (test P6-DRILL).
      - **HC 14.7.4(32)(g)** *[Advanced]* A system shall let a drill not ended by its salt lapse as any Command Center cut (HC 14.7.4(37)), and shall keep it counted (test P6-DRILL).
      - **HC 14.7.4(32)(h)** *[Advanced]* Neither the system nor its Warden shall tell the brain, or anything the brain can read, whether a cut is a drill (HC 14.7.4(53)) (test P6-DRILL-HIDDEN).
      - **HC 14.7.4(32)(i)** *[Advanced]* The Warden shall report a drill's result in its signed status only after the drill's Lift (test P6-DRILL).
      - **HC 14.7.4(32)(j)** *[Advanced]* A Command Center shall give every cut it sends one system, drills and tripwires included, the same category: the one the system's Part 8 profile names (`brain.ccCutCategory`), or `controlled`; a Command Center cut shall never carry `hard` (test P6-DRILL-TIME).
      - **HC 14.7.4(32)(k)** *[Advanced]* A Command Center shall send a drill's salt Lift after a delay it draws at random from the same distribution as the time to lift its real cuts for that system's row, at least 1 hour and at most 4 hours (test P6-DRILL-TIME).
      - **HC 14.7.4(32)(l)** *[Advanced]* The system's and the Warden's status, logs and Pulse, and every route the brain reaches, shall show a drill and a real Command Center cut the same way, before and after the Lift; the drill's result shall go only to the Command Center's channel (HC 11.12(7) [HEART Command Center 1.0, Section 12 rule 7]) (tests P6-DRILL-HIDDEN, P6-DRILL-TIME). Exception: the Warden's signed status carries the result as `drill` after the Lift (HC 12.11(7)(d)), and the host passes that member only on the Command Center's channel.
      - **HC 14.7.4(32)(m)** *[Advanced]* A system shall accept a cut with `drill: true` only as a `brain-off` from its Command Center's cut key, for this system, not a tripwire and not a broadcast, from a Command Center that has never sent it a lease with `policy` (HC 14.7.4(24)), and shall refuse every other with `403 signature-invalid`; an accepted `drill: true` shall end only the lease held and shall not enter the cut set, so that the system is brainless until its next valid lease, even one that answers a nonce sent before the drill (test P6-DRILL).

      > *Note (informative).* The salt Lift is held for the hour like every Lift, so the time without a brain does not tell a drill from a real cut. Taking a drill off the count of rule 10.5 means a drill never uses up the Command Center's one lapsing cut. The cap rule means no 30 days, by drill date, ever hold more than 2 drills taken off the cap. The reference Core holds the salt Lift (`heart-core-rs/crates/heart-core/src/switch.rs`, the held-Lift path for `drill`) and its test `drills_look_like_cuts_and_their_salt_ends_them` asserts the hour.
   8. **HC 14.7.4(33)** *[Advanced]* **Broad cuts arrive in steps.** A system shall obey a broad cut (HC 14.7.4(35)) from any signer but the owner in three steps: at step 1 when its bucket for that cut is below 100 (1 %), at step 2 when its bucket is below 1,000 (10 %), and at step 3 whatever its bucket (tests P6-ROLLOUT, P6-SANNATA).
      - **HC 14.7.4(33)(a)** *[Advanced]* A system shall compute its bucket for a cut as the first four bytes, read as a big-endian number, modulo 10,000, of the SHA-256 of these bytes in order: `"HEART-v1/bucket"`, a zero byte, the signer's 32-byte public key, the cut's `id` in UTF-8, a zero byte, and the system's ID in UTF-8 (test P6-ROLLOUT).
      - **HC 14.7.4(33)(b)** *[Advanced]* A system shall obey a broad cut at step 2 or step 3 only when the cut's wrapper carries `rollout`, the inclusion proof of a log entry `{kind: "rollout", at, cut, key, step}` that names the cut's `id`, its signer's key and the step, under a head that counts (HC 14.7.4(16)), and that entry's `at` is at least 30 minutes (step 2) or 60 minutes (step 3) after the `at` of the witnessed head under which the cut's own `log` proves the cut (test P6-ROLLOUT).
      - **HC 14.7.4(33)(c)** *[Advanced]* A system shall obey a broad cut without `log` at step 1 only (test P6-ROLLOUT).
      - **HC 14.7.4(33)(d)** *[Advanced]* A system that a step does not reach shall answer `200` with `staged: true`, record nothing and leave the cut's ID unseen (test P6-ROLLOUT).
      - **HC 14.7.4(33)(e)** *[Advanced]* A system shall apply a broad cut it obeys as HC 14.7.4(28) says, count it as HC 14.7.4(40) says, and lift it by its row of HC 14.7.4(42) (tests P6-ROLLOUT, P6-CUT-ANY).

      > *Note (informative).* The steps decide only whether a system obeys. A later copy that shows a later step is judged afresh. The witnesses check what a system cannot see: the 30 minutes between steps, and that no step follows a halt (HEART Command Center 1.0, Section 4.7).
   9. **HC 14.7.4(34)** *[Advanced]* **A system obeys a counted cut only when it is counted.** On a system that has pinned a root, a system shall hold a wide cut, or a step of a broad cut, as lasting only when the cut's wrapper carries `reach`, the inclusion of the system's own `d` (its salted ID hash, HC 11.4.6(10) [HEART Command Center 1.0, Section 4.6 rule 10]) in the entry's `reachRoot`, and shall apply it as provisional (HC 14.7.4(36)) otherwise (tests P6-REACH, P6-CAP-FLEET).

      > *Note (informative).* So a Command Center that leaves systems out of its count to stay under a cap gains nothing: the systems it leaves out do not obey.
10. **Wide cuts are in the public log.**
    1. **HC 14.7.4(35)** *[Advanced]* **Broad and wide.** On a system that has pinned a root, a system shall refuse with `403 signature-invalid` a broad cut signed by the Command Center's cut key (test P6-AUTHORITY-WIDE).
       - **HC 14.7.4(35)(a)** *[Advanced]* A system shall treat as wide every cut a cut authority signs while the system has a pinned root, whatever the cut's scope, and shall treat no other cut as wide: not an owner's cut, a Command Center cut or the system's own cuts, and no cut on a system without a pinned root (test P6-AUTHORITY-WIDE).
       - **HC 14.7.4(35)(b)** *[Advanced]* On a system that has pinned a root, a Command Center shall stop more than one device or owner by a hold (HEART Command Center 1.0, Section 4.1), signing no lease that names what it covers and no answer under it, never by a broad cut of its own cut key (test P6-AUTHORITY-WIDE).

       > *Note (informative).* The definitions of broad and wide are in the terms above. A cut authority's `device:` or `owner:` cut is wide too, so one stolen authority key cannot cut device after device outside the log and the limits. Without a root nothing is wide, and no cut but the owner's and the system's own lasts more than a day (rule 10.5). Under a hold, systems become brainless within one lease.
    2. **HC 14.7.4(10.2)** *[Advanced]* **The log proof.** A wide cut shall carry `log` in its wrapper: the inclusion proof of the log entry `{kind: "cut", at, signal, signature}` under a witnessed head whose `at` is at most 1 hour before the system's trusted time (HC 14.7.4(38)) and that counts (signatures from more than half of the system's pinned witnesses plus `maxDishonest`, HC 14.7.4(16)) (tests P6-AUTHORITY-WIDE, P6-PROOF-FRESH).
    3. **HC 14.7.4(36)** *[Advanced]* **Provisional.** A system shall apply a wide cut without `log`, or with a `log` that is malformed, stale (HC 14.7.4(38)) or does not verify, before it answers the message that carried the cut, as a provisional cut that holds for 24 hours on the saved monotonic clock from when the system heard it and then lapses (tests P6-AUTHORITY-WIDE, P6-PROOF-FRESH).
       - **HC 14.7.4(36)(a)** *[Advanced]* A system shall keep a provisional wide cut's ID as seen, so that an unlogged resend is a duplicate (test P6-AUTHORITY-WIDE).
       - **HC 14.7.4(36)(b)** *[Advanced]* While a provisional wide cut is in force, a system shall upgrade it in place to a lasting cut, without changing the cut epoch, on its logged version from the same signer, when a new logged wide cut from that signer would be lasting at that moment (HC 14.7.4(39)); otherwise the logged version shall change nothing (test P6-AUTHORITY-WIDE).
       - **HC 14.7.4(36)(c)** *[Advanced]* After a provisional wide cut has lapsed, a system shall apply its logged version from the same signer once more, as a cut with a new cut epoch (test P6-AUTHORITY-WIDE).
       - **HC 14.7.4(36)(d)** *[Advanced]* A system shall never upgrade a cut that is provisional for being over its signer's limits (HC 14.7.4(39)), and shall never apply it again once it has lapsed (test P6-UNLOGGED-ONE).

       > *Note (informative).* So a stolen authority key cannot cause a permanent outage, and every lasting wide cut is public.
    4. **HC 14.7.4(10.4)** *[Advanced]* **Confirmations.** A system shall accept a cut with `confirms: <id>` as a confirmation only when the confirmed cut is a wide cut in force that a cut authority other than the confirmer made, the confirmation is logged (a `confirm` entry), its `scope` equals the confirmed cut's scope, and its signer is a cut authority, pinned or certified, other than the root key, and shall refuse every other confirmation of a cut it holds with `409 conflict`, changing nothing, no epoch included (tests P6-CONFIRM-TARGET, P6-CC-VETO-EPOCHS).
       - **HC 14.7.4(10.4)(a)** *[Advanced]* For an accepted confirmation a system shall raise the confirmed cut's veto epoch by one and its own cut epoch by one, and shall not add the confirmation to its cut set as a cut of its own (test P6-CC-VETO-EPOCHS).
       - **HC 14.7.4(10.4)(b)** *[Advanced]* A system shall count each distinct confirmer of a cut once, and shall treat a cut as confirmed once any one cut authority other than its signer has confirmed it (test P6-CONFIRM-TARGET).
       - **HC 14.7.4(10.4)(c)** *[Advanced]* A system shall apply a confirmation of a cut it does not hold as an ordinary cut; on a system that has pinned a root, that cut shall last only with the log proof of a `cut` entry for itself (HC 14.7.4(10.2)), and a `confirm` entry shall not count as that proof (test P6-CONFIRM-TARGET).
       - **HC 14.7.4(10.4)(d)** *[Advanced]* A system shall report each cut's veto epoch: as `epoch` in its renewal's `cuts` and in `GET /heart/v1/brain`, and, with a Warden, in the Warden's `vetoEpochs` (HC 14.7.4(51)) (test P6-CC-VETO-EPOCHS).

       > *Note (informative).* A confirmation is not a cut of its own. Raising the veto epoch makes every restore signed before it no longer match (rule 14). The Command Center, the owner and the root key may not confirm, and a signer may not confirm its own cut. A refused confirmation names a Command Center cut or tripwire, an owner's cut, the system's or the Warden's own cut, an authority's cut with no root, or a cut whose scope differs. Confirmation adds the wait of rule 13: an unconfirmed cut is one signer's act, which the root may lift at once. The Command Center builds each Lift and restore with the reported veto epoch.
    5. **HC 14.7.4(37)** *[Advanced]* **Cuts that lapse after a day.** A system shall apply as a provisional cut that is not wide, and let lapse 24 hours after it heard the cut on its saved monotonic clock, every cut of the Command Center's cut key, its tripwires included, with or without a root, and, on a system with no pinned root, every cut other than the owner's and the system's own, whoever signed it and whatever its scope (tests P6-NOROOT-DAY, P6-CC-CUT-CERT).
       - **HC 14.7.4(37)(a)** *[Advanced]* A system shall never upgrade a cut of HC 14.7.4(37), never apply it again once it has lapsed, keep its ID as seen, and, until it lapses, lift it by its row of HC 14.7.4(42) (test P6-NOROOT-DAY).
       - **HC 14.7.4(37)(b)** *[Advanced]* From one signer key, the Command Center's cut key included, a system shall obey at most one cut of HC 14.7.4(37) in any 30 days on its saved monotonic clock, whether that cut lapsed or was lifted, and shall refuse a later one with `409 conflict`. Exception: a drill its salt ended does not count (HC 14.7.4(32)) (tests P6-NOROOT-DAY, P6-DRILL).
       - **HC 14.7.4(37)(c)** *[Advanced]* A system shall keep the owner's cut and its own cuts until their Lift (test P6-NOROOT-DAY).

       > *Note (informative).* Without a root these are the Command Center's cuts, for this system only or broader, and every cut authority's cut; under a root they are the Command Center's `device:` and `owner:` cuts and tripwires (rule 10.1). The Command Center keeps a system brainless for longer by withholding leases (rule 7), which needs no cut (HEART Command Center 1.0, Section 4.6 rule 5). So a stolen Command Center cut key, with or without a root and with its certificate for `cut`, and without a root any stolen cut key, can take a system's brain for at most one day in 30.
    6. **HC 14.7.4(38)** *[Advanced]* **The proof is fresh.** On a system that has pinned a root, a system shall count a log proof for a wide cut, a Lift, a restore, a step (HC 14.7.4(33)) or a lease policy (HC 14.7.4(24)) only under a witnessed head whose `at` is at most 1 hour before the system's trusted time (HC 14.7.4(16)) (test P6-PROOF-FRESH).
       - **HC 14.7.4(38)(a)** *[Advanced]* A system shall apply a wide cut whose proof is stale as provisional (HC 14.7.4(36)), never refuse it for the stale proof (test P6-PROOF-FRESH).
       - **HC 14.7.4(38)(b)** *[Advanced]* A system shall hold a Lift whose proof is stale as pending (`202`, `proof: "stale"`), and keep the cut, until a copy with a fresh proof arrives (test P6-PROOF-FRESH).
       - **HC 14.7.4(38)(c)** *[Advanced]* A Command Center shall send every switch message with the newest head it holds (test P6-PROOF-FRESH).
       - **HC 14.7.4(38)(d)** *[Advanced]* **Every Lift beyond the owner's own is logged.** On a system that has pinned a root, a Lift of any row of HC 14.7.4(42), except the exceptions of HC 14.7.4(43)(f), shall carry `liftLog`: the inclusion of `{kind: "lift", at, cut, lift, approvals}` (HEART Command Center 1.0, Section 6.1) under a head that meets HC 14.7.4(38) (tests P6-LIFT-TWO-KEYS, P6-PROOF-FRESH).
       - **HC 14.7.4(38)(e)** *[Advanced]* A system shall hold as pending (`202`) a Lift that needs `liftLog` and comes without it, and keep the cut; the cooling-off of HC 14.7.4(43) shall start when the system holds a complete Lift with that proof (test P6-LIFT-TWO-KEYS).
       - **HC 14.7.4(38)(f)** *[Advanced]* On a system with a Warden, the Warden shall check every proof itself, with its own pinned witness keys, its own copy of the head rule (HC 14.7.4(16)) and its own trusted time, and shall accept no verdict on the Core's or the host's word (test P6-PROOF-FRESH).
       - **HC 14.7.4(38)(g)** *[Advanced]* A system with no trusted time yet shall take the newest witnessed head that counts in a message it accepts as its time floor (HC 14.7.4(16)), and judge freshness from then on (test P6-PROOF-FRESH).

       > *Note (informative).* A stale proof never stops a cut. With the newest head on every message, an honest relay always meets this rule.
11. **HC 14.7.4(39)** *[Advanced]* **A cut can never be the weapon** (HEART Command Center 1.0, Section 4.6). A system shall refuse with `403 capability-not-allowed` an `autonomy-stop` from any signer but its Command Center and its owner, or for any scope but its own `device:<system id>`, or sent as a broadcast (test P6-SANNATA).
    - **HC 14.7.4(39)(a)** *[Advanced]* A system shall carry out as `controlled` every `hard` cut that is broad, the owner's included, and every `hard` cut by a cut authority, whatever its scope, with or without a root (tests P6-SANNATA, P6-AUTHORITY-WIDE).
    - **HC 14.7.4(39)(b)** *[Advanced]* From one signer, a system shall hold as lasting at most one unconfirmed wide cut in force (only lasting, unconfirmed wide cuts in force count) and at most three wide cuts in any 30 days (every lasting wide cut counts, lifted or not); a logged wide cut beyond either limit shall be provisional (HC 14.7.4(36)) (test P6-AUTHORITY-WIDE).
    - **HC 14.7.4(39)(c)** *[Advanced]* A system shall decide by the limits of HC 14.7.4(39)(b) whether a logged version upgrades a provisional cut (HC 14.7.4(36)) (test P6-AUTHORITY-WIDE).
    - **HC 14.7.4(39)(d)** *[Advanced]* A system shall keep one limit record per cut ID, and shall count a wide cut that came without its log as its unlogged wide cut for 30 days, even after its logged version upgraded it (test P6-UNLOGGED-ONE).
    - **HC 14.7.4(39)(e)** *[Advanced]* A system shall obey at most one unlogged wide cut in any 30 days from all signers together, and shall refuse a later one with `409 conflict` and record it (test P6-UNLOGGED-ONE).
    - **HC 14.7.4(39)(f)** *[Advanced]* A system shall run every 30-day window of this rule on its saved monotonic clock, never on the signer's `at` (tests P6-UNLOGGED-ONE, P6-CAP-DEVICE).
    - **HC 14.7.4(39)(g)** *[Advanced; upgrades HC 6.9(6)]* A cut, however wide, shall take away only the brain, never the brainless service (HC 14.7.4(26)) (tests P6-SANNATA, P6-BRAINLESS-SERVICE).

    > *Note (informative).* Rule 10.5 limits the Command Center's cuts, and without a root every signer's, instead. Since every cut authority's cut is wide under a root, a `device:` cut counts like any other. The system holds the limits it can see; the Command Center and the witnesses hold the limit across devices on the log (HEART Command Center 1.0, Section 4.6 rule 4). The one unlogged wide cut in 30 days means no number of stolen keys can keep a system brainless outside the log for more than a day in 30.
    1. **HC 14.7.4(40)** *[Advanced]* **Cuts from others are capped on each system.** A system shall obey at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than its owner, the root key and the system itself (its own cuts and its Warden's) (test P6-CAP-DEVICE).
       - **HC 14.7.4(40)(a)** *[Advanced]* A system shall count a cut once, by its signer and ID, from when it applies the cut, whatever its scope and whatever becomes of it (provisional or lasting, lifted or lapsed); the Command Center's cuts, its tripwires included, and every cut authority's cuts shall count; a confirmation, an `autonomy-stop` and a refused cut shall not count; a drill shall count until its salt ends it, and from the third drill in 30 days stay counted (HC 14.7.4(32)) (test P6-CAP-DEVICE).
       - **HC 14.7.4(40)(b)** *[Advanced]* A system shall refuse a cut beyond the cap with `409 conflict` and `cap: "device"`, change nothing, and not record its ID as seen (test P6-CAP-DEVICE).
       - **HC 14.7.4(40)(c)** *[Advanced]* A system shall run the windows of HC 14.7.4(40) on its saved monotonic clock; on a system with a Warden, the Warden shall keep the count and decide (HC 14.7.4(51)) (test P6-CAP-DEVICE).
       - **HC 14.7.4(40)(d)** *[Advanced]* A system that claims a Part 8 profile that sets `brain.deviceCap` shall use, for each window, the lower of the profile's number and the number of HC 14.7.4(40) (test P6-CAP-DEVICE).
       - **HC 14.7.4(40)(e)** *[Advanced]* The cap shall never keep a brain on: a system that holds a cut shall be brainless whatever it refuses, and the owner's cut, the AI-off control and the root's cut shall be outside the cap (test P6-CAP-DEVICE).

       > *Note (informative).* A later copy of a refused cut is judged afresh. The Command Center still withholds leases.
12. **HC 14.7.4(41)** *[Advanced]* **The Core's own tripwires.** A system shall cut its own brain (`why: "self-cut"`, raising `ai.brain-revoked`) when, within one hour, its gate refuses `limits.brainRefusalsPerHour` (default 10) of the brain's Proposals or the system rejects 3 answers (HC 14.7.4(5)), online and offline alike (test P6-BRAIN-SELFCUT).

#### Lifts: each removes one cut, by the right authority

13. **HC 14.7.4(42)** *[Advanced]* **Who may lift which cut.** A system shall remove a cut only on a Lift that names the cut by its `id`, whose `scope` equals the cut's scope exactly (for the system's own cuts, `device:<system id>`) and whose `epoch` equals the cut's veto epoch, signed by the authority that the row of the table below names for the cut's recorded signer, with every part and after every wait that row names, checked by the system itself (tests P6-LIFT-AUTHORITY, P6-CUT-LIFTABLE):

    | Cut made by | Lifted by | Wait |
    |---|---|---|
    | The owner | On a system with no `physical` capability, the owner key that made the cut (its signature lifts it with no wait), or the owner, present (proof of presence, Part 6); on a physical system, only the owner, present. A safety cut needs two parties (HC 14.7.4(13.2)) | none; for a safety cut, cooling-off (HC 14.7.4(13.2)) |
    | The system itself: self-cut | The Command Center's lift key **and** the owner, present, whatever `card.brain.restoreNeedsOwner` says | cooling-off |
    | The system itself: auto mode ended, a move (`offline-ended`, `moving`) | The Command Center's lift key; on a system with `card.brain.restoreNeedsOwner` also the owner, present | none |
    | The system itself, after a rollback or with its memory full (`state-rollback`, `memory-full`) | The Command Center's lift key **and** the owner, present, whatever `card.brain.restoreNeedsOwner` says | cooling-off |
    | The Warden itself: the AI-off latch (`ai-off`) and tamper (`tamper`) | The Command Center's lift key **and** the owner in person, with presence the Warden checks itself (its own presence control, or the owner's passkey assertion it verifies); a pinned owner key's signature or a presence flag from the host never counts; for `tamper` also the inspection record in the Lift's `review` (HEART Warden 1.0, Sections 6.3 and 10) | cooling-off |
    | The Command Center, for this system or this owner | The Command Center's lift key **and** the owner, present; it also lapses 24 hours after the system heard it (HC 14.7.4(37)) | cooling-off |
    | A Command Center drill | The Command Center's lift key with the drill's salt (HC 14.7.4(32)); otherwise as the row above | cooling-off |
    | A Command Center tripwire | As the Command Center row, after the operator's written review; it also lapses 24 hours after the system heard it (HC 14.7.4(37)) | 1 hour since the cut, and the cooling-off |
    | The Command Center, wider, with no root pinned | The Command Center's lift key, with a published review (its key holders are named in the Lift and the log, HEART Command Center 1.0, Section 4.5); on a system with `card.brain.restoreNeedsOwner` also the owner, present. The cut lapses by itself when that wait ends (HC 14.7.4(37)) | 24 hours, on the system's own clock |
    | A cut authority, with no root pinned | That same authority key (`by: "cut-authority"`, taking back its own cut) **and** the owner's part; or the Command Center's lift key **and** the owner, present (never for a cut from before a move, HC 14.7.4(45)); the cut also lapses after 24 hours (HC 14.7.4(37)) | cooling-off |
    | A cut authority's cut recorded before a root was pinned (not wide) | A root-signed restore in the public log, then a `lift` entry (HC 14.7.4(44)), whether or not the cut is in the log or confirmed, so a lost authority key never leaves its cut for good; or that same authority key, taking back its own cut, **and** the owner's part | 1 hour on the root path; cooling-off otherwise |
    | Any lasting wide cut (root pinned), **unconfirmed** | A root-signed restore in the public log, then a `lift` entry (HC 14.7.4(44)); the puller publishes its reasons. A lasting wide cut whose scope is `device:` or `owner:` is also lifted by that same authority key (`by: "cut-authority"`, with its certificate when the key is not pinned), taking back its own cut, **and** the owner's part | 1 hour on the root path (none for the root's own cut, HC 14.7.4(43)); cooling-off otherwise |
    | A wide cut that another authority **confirmed** | A root-signed restore in the public log, then a `lift` entry (HC 14.7.4(44)), only | 24 hours, 72 hours for `all`, for the restore |
    | A provisional wide cut | Lapses by itself after 24 hours; no message lifts it, its signer's own retraction and the root's restore included | |
    | A cut that lapses after a day: a Command Center cut or tripwire, a drill its salt did not end, and with no root pinned every cut other than the owner's and the system's own | Lapses by itself 24 hours after the system heard it (HC 14.7.4(37)); until then, its own row above | |


    - **HC 14.7.4(42)(a)** *[Advanced]* For every cut it holds, a system shall have a row of the table above by which the cut's rightful authority can lift it, or shall let the cut lapse where its row says it lapses (test P6-CUT-LIFTABLE).
    - **HC 14.7.4(42)(b)** *[Advanced]* A system shall not remove a cut on a lease, a restart, a host message or any message other than a Lift that meets HC 14.7.4(42), or the cut's own lapse (HC 14.7.4(36) and HC 14.7.4(37)) (tests P6-CUT-STICKS, P6-LIFT-AUTHORITY).
    - **HC 14.7.4(42)(c)** *[Advanced]* A system shall keep, for a cut recorded before a move to another Command Center, the cut's row with the old Command Center's keys (HC 14.7.4(45)) (test P6-LIFT-AFTER-MOVE).
    - **HC 14.7.4(42)(d)** *[Advanced]* Where the table names key holders, a system shall refuse a Lift whose `holders` is not at least 3 distinct, non-empty names (test P6-LIFT-AUTHORITY).
    - **HC 14.7.4(42)(e)** *[Advanced]* On a system with `card.brain.restoreNeedsOwner`, a system shall require the owner's part on every row that names the Command Center's lift key (tests P6-LIFT-OWNER, P6-BRAIN-SELFCUT).
    - **HC 14.7.4(42)(f)** *[Advanced]* A system shall judge a Lift with `by: "root"` on its `restore` (HC 14.7.4(44)) and ignore the wrapper's own `signature` (test P6-LIFT-WIDE).
    - **HC 14.7.4(42)(g)** *[Advanced]* A system shall judge a Lift that carries `restore` on the root path only, and shall refuse with `403 signature-invalid`, keeping the cut, such a Lift whose `by` is not `root`, a cut authority's own retraction among them, whatever the restore holds (test P6-LIFT-WIDE).
    - **HC 14.7.4(42)(h)** *[Advanced]* A system shall accept as the owner's part only a pinned owner key's signature over the same Lift (`ownerSignature`; for an owner's own cut, `signature` or `ownerSignature` by the owner key that made the cut), or the owner's approval of `POST /heart/v1/brain/lift` with the Lift in the body; on a physical system an owner's cut needs the owner present, and a signature alone shall leave the Lift pending (tests P6-OWNER-LIFT, P6-LIFT-OWNER).
    - **HC 14.7.4(42)(i)** *[Advanced; upgrades HC 6.3.6(2), HC 6.3.2(3), HC 6.4.1(1)]* A system shall treat an approval of `POST /heart/v1/brain/lift` as `destructive`, shall refuse it with `403 capability-not-allowed` unless a `human` holding the `owner` role asks, and shall accept as its proof of presence only a passkey (`webauthn`) over that Lift's digest, or the machine's own presence control (`device-button`) pressed within its window on the owner's own Lift request, as HC 6.3.6(2)(d) to (h) say; the system shall refuse `device-button` on a decision for a Lift that another person asked for, with `403 presence-required` (HC 6.3.6(2)(d)) (tests P6-OWNER-LIFT, P6-SIGN-WHAT-YOU-SEE).
    - **HC 14.7.4(42)(j)** *[Advanced]* A system shall hold as pending (`202`) a Lift that needs the owner's part and arrives without it, until the owner's part comes (test P6-LIFT-OWNER).
    - **HC 14.7.4(42)(k)** *[Advanced]* On a system with any `physical` capability, `card.brain.restoreNeedsOwner` shall be `true`, and the system shall refuse to set it `false` (test P6-LIFT-OWNER).
    - **HC 14.7.4(42)(l)** *[Advanced]* A Command Center shall put in `approvals` of a Lift that people approved at the Command Center their signed approvals (HC 11.6.4(5) [HEART Command Center 1.0, Section 6.4 rule 5]), each with the inclusion of its `passkey` entry (test P6-SIGN-WHAT-YOU-SEE).
    - **HC 14.7.4(42)(m)** *[Advanced]* On a system that has pinned a root, a system shall accept an approval in a Lift only when its challenge is the digest of that Lift's canonical action and its credential's `passkey` entry is in the log, and shall refuse the Lift when two approvals, or an approval and the request's proposer, share an account (test P6-SIGN-WHAT-YOU-SEE).
    - **HC 14.7.4(42)(n)** *[Advanced]* A system shall count an approval as the owner's only when its credential's `passkey` entry has `role` `owner` and `owner` equal to the system's own `card.brain.owner`; a system whose Card names no owner shall count no owner approval (test P6-OWNER-LIFT).
    - **HC 14.7.4(42)(o)** *[Advanced]* A system shall verify approvals made with Ed25519 keys (`publicKey` 32 bytes, `alg` -8 or no `alg`) and with P-256 keys (`publicKey` the 65-byte uncompressed point, `alg` -7, DER assertion signature) (test P6-SIGN-WHAT-YOU-SEE).
    - **HC 14.7.4(42)(p)** *[Advanced]* A system shall refuse with `403 signature-invalid`, keeping the cut, a Lift whose approvals fail HC 14.7.4(42)(m) to HC 14.7.4(42)(o) (test P6-SIGN-WHAT-YOU-SEE).
    - **HC 14.7.4(42)(s)** *[Advanced]* On a system that holds no ownership and no access grants, a person holding `heart.admin` may give the owner's part, with the same proof of presence as the owner (no Part 9 test yet).

    > *Note (informative).* No cut is ever left without a row: every cut can be lifted by its rightful authority. Under a root, every Lift but the exceptions of rule 13.1.3 also carries `liftLog` (rule 10.6). A Lift is `{type: "lift", id, cut, system?, scope, epoch, by, at}`, with optional `holders` and `review`; its wrapper is `{lift, signature, restore?, certificate?, ownerSignature?, actionId?, presence?, liftLog?, approvals?}`. The system checks the count of `holders` and cannot check the people: without a root, the system takes the Command Center's word for its key holders, and the log is where people check them. A retraction carries no `restore`. The owner's approval covers one Lift's digest, so it can admit nothing else. **Stated limit: a system with no claimed owner.** Such a system has no owner role to check, and no roles to tell its local administrator and an owner apart.
    1. **HC 14.7.4(43)** *[Advanced]* **A lift is harder than a cut.** Except for the Lifts of HC 14.7.4(43)(f), a system shall apply a Lift only when the Lift carries more parties than the cut it removes and only after the cooling-off (tests P6-LIFT-TWO-KEYS, P6-LIFT-COOLING).
        1. **HC 14.7.4(43)(a)** *[Advanced]* **Two parties.** Except for the Lifts of HC 14.7.4(43)(f), a system shall apply a Lift only with at least two parties, two keys of different holders such as the Command Center's lift key and the owner's part, as the cut's row names them, and shall lift a confirmed cut only by the root path (HC 14.7.4(44)) (tests P6-LIFT-TWO-KEYS, P6-LIFT-WIDE).
        2. **HC 14.7.4(43)(b)** *[Advanced]* **The cooling-off.** A system shall hold a complete Lift (every signature and part its row asks for) for 1 hour on its saved monotonic clock, then apply it if the cut is still in force, and until then answer `202` with `coolingSec`, the seconds left, while a copy of the same Lift changes nothing (test P6-LIFT-COOLING).
           - **HC 14.7.4(43)(c)** *[Advanced]* A cut made during a Lift's cooling-off by anyone entitled to cut shall stay, whatever the held Lift does (test P6-LIFT-COOLING).
           - **HC 14.7.4(43)(d)** *[Advanced]* A system shall keep held Lifts in its saved state (with a Warden, in the Warden's store), at most 16, and shall refuse a 17th with `409 conflict` (test P6-LIFT-COOLING).
           - **HC 14.7.4(43)(e)** *[Advanced]* On the root path the wait counted from when the restore became public (HC 14.7.4(44)) shall be the cooling-off, and shall never be less than 1 hour. Exception: the root's own cut (HC 14.7.4(43)(f)) (test P6-LIFT-REALTIME).
        3. **HC 14.7.4(43)(f)** *[Advanced]* **Exceptions.** A system shall apply with no second party and with no cooling-off the Lift of: the owner's own cut that is not a safety cut (HC 14.7.4(13.2)), lifted by the owner; the root's own cut, lifted by the root; and the system's own `offline-ended` and `moving` cuts, lifted by their row. Cuts that lapse by themselves need no Lift (tests P6-OWNER-LIFT, P6-LIFT-COOLING).
           - **HC 14.7.4(43)(g)** *[Advanced]* A system shall apply the salt Lift of a drill (HC 14.7.4(32)) with no second party, and shall hold it for the cooling-off of HC 14.7.4(43)(b) like any other Lift (tests P6-DRILL, P6-CUT-LIFTABLE).

        > *Note (informative).* The root path (rule 14), 5 of 9 key holders with its public wait, may lift any cut, whatever the number of its confirmers: a wide cut confirmed by four or more other authorities has five or more cutters. Every other Lift needs more parties than the cut it removes. The owner's own ordinary cut keeps its one-step lift so the simple case stays simple. The `offline-ended` and `moving` cuts record a timer and a move the owner made in person, not a judgement that the AI should be off. The drill's salt Lift is held for the hour so that the time without a brain does not tell a drill from a real cut.
    2. **HC 14.7.4(13.2)** *[Advanced]* **A safety cut needs two parties to lift.** A system shall treat as a safety cut every cut that carries `safety: true`, every one of its own and its Warden's own cuts other than `offline-ended` and `moving`, and every Command Center tripwire (test P6-SAFETY-LIFT).
        1. **HC 14.7.4(13.2)(a)** *[Advanced]* A system shall apply a Lift of an owner's safety cut only with two parties: the owner's part and either a second owner credential (another person of the household or organisation, enrolled as a second owner key) or a person at the Command Center, whose signed approval the Command Center's Lift carries in `approvals`; the system shall hold the complete Lift for the cooling-off of HC 14.7.4(43), counted from the second approval (test P6-SAFETY-LIFT).
        2. **HC 14.7.4(13.2)(b)** *[Advanced]* On a system whose Card's `brain` block states that no second owner credential is enrolled, a system may also apply the owner's Lift of the owner's safety cut alone, after a hold of 24 hours on the saved monotonic clock (test P6-SAFETY-LIFT).
        3. **HC 14.7.4(13.2)(c)** *[Advanced]* A system shall lift every owner's cut that is not a safety cut in one step (HC 14.7.4(43)(f)), and shall place a safety cut exactly as any other cut (test P6-SAFETY-LIFT).
        4. **HC 14.7.4(13.2)(d)** *[Advanced]* The system, and on KS-1 to KS-3 the Warden, shall count the parties and hold the hour of HC 14.7.4(13.2)(a) (test P6-SAFETY-LIFT).

        > *Note (informative).* The owner sets `safety` when they cut because they suspect tampering, a fault or danger ("Stop: I think something is wrong"). Each approver signs what they see (HEART Command Center 1.0, Section 6.4 rule 5). The system's and the Warden's own safety cuts and tripwires already need two parties by their rows. `safety` never makes a cut harder to place: only its lift changes.
14. **HC 14.7.4(44)** *[Advanced]* **Lifting a wide cut.** A system shall apply a Lift on the root path only when it carries `restore`, the root's restore `{type: "restore", id, cut, scope, at, notBefore, notAfter, epoch, review}` with its FROST group signature; `log`, the inclusion of the entry `{kind: "restore", at, restore, signature}`; and `liftLog`, the inclusion of a later entry `{kind: "lift", at, cut, restore}` (`restore` is the restore's `id`) whose `at` is at or after `notBefore`; with `liftLog` after `log` and `log` after the cut's own log position, all under heads that count (HC 14.7.4(16)), and `liftLog`'s head within the 1 hour of HC 14.7.4(38) (tests P6-LIFT-WIDE, P6-LIFT-REALTIME).
    - **HC 14.7.4(44)(a)** *[Advanced]* A system shall itself check the root's signature on the restore, and that the restore and the Lift name this cut with its exact scope (test P6-LIFT-WIDE).
    - **HC 14.7.4(44)(b)** *[Advanced]* A system shall check that `at ≤ notBefore ≤ notAfter`, and that `notBefore − at` is at least the wait of HC 14.7.4(42) for the cut as the system recorded it when the Lift arrives, taken from the table in the system, never from the log: 1 hour for a cut that is not wide and for an unconfirmed wide cut, 24 hours for a confirmed wide cut (72 hours for scope `all`), and 0 for the root's own cut (test P6-LIFT-WIDE).
    - **HC 14.7.4(44)(c)** *[Advanced]* A system shall check that the restore's `at` is at most 10 minutes before and at most 5 minutes after the `at` of its log entry (test P6-LIFT-REALTIME).
    - **HC 14.7.4(44)(d)** *[Advanced]* When the wait of HC 14.7.4(44)(b) is not zero, a system shall check that the `lift` entry's `at` is at least that wait after the `at` of the witnessed head under which `log` proves the restore, whatever dates the restore carries (test P6-LIFT-REALTIME).
    - **HC 14.7.4(44)(e)** *[Advanced]* A system shall check that the restore's `epoch` equals the cut's veto epoch (test P6-LIFT-WIDE).
    - **HC 14.7.4(44)(f)** *[Advanced]* A system shall check that the restore's `id` was not used before and that its `notAfter` has not passed on the system's trusted time (HC 14.7.4(16)) (test P6-LIFT-WIDE).
    - **HC 14.7.4(44)(g)** *[Advanced]* A system shall refuse with `403 signature-invalid`, keeping the cut, a Lift on the root path that fails any check of HC 14.7.4(44) to HC 14.7.4(44)(f) or whose witness signatures do not make its heads count (test P6-LIFT-WIDE).
    - **HC 14.7.4(44)(h)** *[Advanced]* A witness shall refuse to sign a head that holds a `lift` whose restore names an older veto epoch than the log shows, a `lift` logged before its `notBefore` or before its wait has passed since the restore was first witnessed, or a `restore` dated more than 10 minutes before or 5 minutes after its entry; the witness shall count the time since the restore was first witnessed only from a head it signed itself or one carrying a full witness quorum of valid signatures from certified witness keys, never from a head a single other witness signed (HEART Command Center 1.0, Section 6) (test P6-LIFT-REALTIME).
    - **HC 14.7.4(44)(i)** *[Advanced]* A witness shall sign a head only when the head's `at` is within 5 minutes of the witness's own clock (HEART Command Center 1.0, Section 6) (test P6-LIFT-REALTIME).
    - **HC 14.7.4(44)(j)** *[Advanced]* A system shall run every wait it counts itself on its monotonic clock and keep it in saved state, so that a restart neither restarts nor shortens the wait (tests P6-LIFT-REALTIME, P6-CUT-STICKS).

    > *Note (informative).* `liftLog` is required and its `at` need not equal the Lift's `at`. Checking the restore's `at` against its entry makes `at` a member the system checks. The wait runs in real time from when the restore became public. A confirmation of the cut after the restore raises the veto epoch and voids the restore. A system cannot see an entry that is missing, so the witnesses check the log's order and times.
15. **HC 14.7.4(15)** *[Advanced]* **After a lift.** When it applies a Lift, a system shall remove the cut from its cut set and shall not lower its cut epoch (tests P6-BRAIN-LIFT, P6-CUT-STICKS, P6-LIFT-AUTHORITY).
    - **HC 14.7.4(15)(a)** *[Advanced]* After a Lift, a system shall consult the brain again only while it also holds a valid lease (HC 14.7.4(3)); after the Lift of a cut that ended the lease held (HC 14.7.4(28)), only under a lease accepted after the Lift (test P6-BRAIN-LIFT).
    - **HC 14.7.4(15)(b)** *[Advanced]* A system shall answer `POST /heart/v1/brain/signal` and `POST /heart/v1/brain/lift` with `200` when the message is applied (with `duplicate: true` for a cut seen before and `memoryFull: true` for a cut held off by a full store, HC 14.7.4(29)), and with `200` and `staged: true` for a broad cut whose step does not reach the system (HC 14.7.4(33)) (tests P6-CUT-IDS, P6-ROLLOUT).
    - **HC 14.7.4(15)(c)** *[Advanced]* A system shall answer `202` when a Lift waits for the owner, `202` with `proof: "stale"` when a Lift waits for a fresh proof or its `liftLog` (HC 14.7.4(38)), and `202` with `coolingSec` when a complete Lift is held for its cooling-off (HC 14.7.4(43)) (tests P6-LIFT-OWNER, P6-PROOF-FRESH, P6-LIFT-COOLING).
    - **HC 14.7.4(15)(d)** *[Advanced]* A system shall answer `400` to a malformed message, `403` to a message that is not allowed, and `404` to a Lift whose cut is not in force (test P6-LIFT-AUTHORITY).
    - **HC 14.7.4(15)(e)** *[Advanced]* A system shall answer `409` to a reused Lift or restore ID, a Lift whose ID finds its list full (HC 14.7.4(29)), a cut beyond the per-system cap (`cap: "device"`, HC 14.7.4(40)), a 17th held Lift (HC 14.7.4(43)), a second unlogged wide cut whoever signs (HC 14.7.4(39)), a refused confirmation (HC 14.7.4(10.4)), and a cut whose ID is already in force from another signer (HC 14.7.4(29)) (tests P6-CAP-DEVICE, P6-UNLOGGED-ONE, P6-CONFIRM-TARGET).
    - **HC 14.7.4(15)(f)** *[Advanced]* A system shall take at most 10 switch messages a minute from one source that is not its Command Center, answer every further one from that source within the minute with `429 rate-limited` and `Retry-After`, and count forgeries per source in its status (HC 11.4.9(3) [HEART Command Center 1.0, Section 4.9 rule 3]) (test P6-RELAY-CHECK).
    - **HC 14.7.4(15)(g)** *[Advanced]* A system may rate-limit its Command Center's channel per client; no rate limit shall span clients (test P6-RELAY-CHECK).
    - **HC 14.7.4(15)(h)** *[Advanced]* A relay shall answer `429 rate-limited` to a source it has slowed (HC 11.4.9(2) [HEART Command Center 1.0, Section 4.9 rule 2]), and a Command Center shall answer a request past an approval limit with `409 conflict` and `cap: "subject"` or `cap: "requester"` (HC 11.6.4(6) [HEART Command Center 1.0, Section 6.4 rule 6]) (tests P6-RELAY-CHECK, P6-ASK-LIMITS).
    - **HC 14.7.4(15)(i)** *[Advanced]* A system shall give no HTTP answer for a lease it refuses, and the host shall record the refusal (test P6-LEASE-FENCE).

    > *Note (informative).* A lease that simply ran out, for example while the link was down, is not a cut and needs no Lift. Because a limit never spans clients, one client's flood never holds back another's cut.

#### Keys and the root

16. **HC 14.7.4(16)** *[Advanced]* **The root of authority** ([`signer-certificate.schema.json`](schemas/1.1/signer-certificate.schema.json)). A system that has pinned a root shall accept a lease, cut, lift or answer key only under a signer certificate signed by the root (typed `certificate`, HC 14.7.4(17)) that is for exactly one purpose (`for` has one item), whose `scopes` contain the scope of what it covers (for a cut, the cut's scope lies within one of them as HC 14.7.4(9.2) says), that is in the public log (the certificate carries the inclusion of `{kind: "certificate", at, certificate, signature}`), and whose window contains the signed time of what it covers: the lease's `issuedAt`, the cut's `at`, the Lift's `at` (tests P6-ROOT-CERT, P6-KEY-JOBS).
    - **HC 14.7.4(16)(a)** *[Advanced]* An owner may have a system pin a threshold root (`card.brain.root`: a group Ed25519 key made by distributed key generation among *n* key holders, of whom any *k* sign together with FROST, RFC 9591; HEART Command Center 1.0, Section 4.2), with its witness keys, `maxDishonest` (default 1) and `minWitnesses` (test P6-ROOT-CERT).
    - **HC 14.7.4(16)(b)** *[Advanced]* A system shall count a log head only with valid signatures from more than half of its pinned witnesses plus `maxDishonest`, and never from fewer than `minWitnesses` or 2; a signature that does not verify shall not count, and a witness shall count once however often it signs (tests P6-CC-WITNESS, P6-WITNESS-CERT).
    - **HC 14.7.4(16)(c)** *[Advanced]* A system shall refuse with `403 signature-invalid` a message that holds two heads of one size that differ, and shall keep no head from one message to the next (test P6-CC-WITNESS).
    - **HC 14.7.4(16)(d)** *[Advanced]* For a cut, a system shall check the certificate's window against the cut's own `at`, never against the system's current time (test P6-ROOT-CERT).
    - **HC 14.7.4(16)(e)** *[Advanced]* A system shall accept a certificate for `cut` only with `device:` and `owner:` scopes. Exception: the certificate for the Command Center's pinned cut key (`commandCenter.cut`) is for `cut` with scope `all` (tests P6-CC-CUT-CERT, P6-KEY-JOBS).
    - **HC 14.7.4(16)(f)** *[Advanced]* A system shall accept a cut with a broad scope from a key other than the root only under a certificate for `wide-cut` (test P6-KEY-JOBS).
    - **HC 14.7.4(16)(g)** *[Advanced]* A system shall refuse a key certified for any purpose while it holds, or has seen in a message, a certificate naming that key for another purpose, and a witness shall refuse to log such a certificate entry (test P6-KEY-JOBS).
    - **HC 14.7.4(16)(h)** *[Advanced]* A system shall treat a pinned cut authority whose scopes include a broad one as a wide-cut key, and shall refuse a cut authority pin that mixes broad and `device:` or `owner:` scopes (test P6-KEY-JOBS).
    - **HC 14.7.4(16)(i)** *[Advanced]* A system shall count a certificate for `cut` or `wide-cut` only while its `notAfter` is less than 30 days (the replay window, HC 14.7.4(29)) before the system's trusted time; with no trusted time the system shall not check this (test P6-REVOKE-END).
    - **HC 14.7.4(16)(j)** *[Advanced]* A system shall refuse a certificate for `lease`, `lift` or `answer` once its `notAfter` is before the system's trusted time; while the time floor is 0 and the clock is unsynchronised, the system shall not check this (test P6-ROOT-CERT).
    - **HC 14.7.4(16)(k)** *[Advanced]* A system (and a Warden, its own) shall keep a saved time floor that rises to the `at` of every head that counts in a message the system accepts, grows with the monotonic clock and never goes down, and shall use as trusted time the later of its synchronised clock (HC 14.7.4(17)) and its time floor (test P6-ROOT-CERT).
    - **HC 14.7.4(16)(l)** *[Advanced]* On a system that has pinned a root, a cut signed by the Command Center's pinned cut key shall count only with a logged, unrevoked root certificate for `cut` naming that key, whose scopes cover the cut's scope and whose window contains the cut's `at`; the system shall refuse a cut that verifies under that key without such a certificate, or with one that fails, with `403 signature-invalid`, counted as an error, not a forgery (HC 14.7.4(51)) (test P6-CC-CUT-CERT).
    - **HC 14.7.4(16)(m)** *[Advanced]* On a system that has pinned a root, a Command Center shall attach its root certificate for `cut` to every cut it sends, in the cut's wrapper (test P6-CC-CUT-CERT).
    - **HC 14.7.4(16)(n)** *[Advanced]* A system shall refuse a signer certificate for `lease`, `cut`, `wide-cut`, `lift` or `answer` whose window is longer than 24 hours (test P6-ROOT-CERT).
    - **HC 14.7.4(16)(o)** *[Advanced]* A system shall accept a revocation only as a log entry `{kind: "revoke", at, serial, notAfter, signature}` signed (type `revoke`, over `{type: "revoke", serial, at, notAfter}`) by the root or by the revoked key itself, where `notAfter` is the revoked certificate's own; a witness shall check the signature and that `notAfter` is the logged certificate's (test P6-REVOKE-END).
    - **HC 14.7.4(16)(p)** *[Advanced]* A system shall refuse the serials of the `revocations` in a renewal's reply, with their inclusion proofs, until that `notAfter` is more than 30 days before its trusted time, then drop the serial; with no trusted time the system shall keep it; a revocation item that does not verify, or has no `notAfter`, shall be ignored and the rest of the reply used (test P6-REVOKE-END).
    - **HC 14.7.4(16)(q)** *[Advanced]* **Witness keys are certified.** A system shall pin its witness keys together with their certificates for `witness` (signer certificates signed by the root, typed `certificate`, for that one purpose, at most 365 days long, needing no log proof), and shall count a witness signature towards a head only from a pinned witness key whose certificate's window contains the head's `at` and whose serial is not revoked (tests P6-WITNESS-CERT, P6-WITNESS-RENEW).
    - **HC 14.7.4(16)(r)** *[Advanced]* A system, and its Warden, shall take a new certificate for a pinned witness key from a renewal reply's `witnessCertificates` (items `{certificate, signature, log}`) only when the root signed it (typed `certificate`) naming the pinned root, it is for exactly `witness` and for a pinned witness key, it lasts at most 365 days, its serial is not revoked, its `notAfter` is later than that of every certificate held for that key, and its `log` proves the entry `{kind: "certificate", at, certificate, signature}` under a head that counts with the certificates already held; each item that fails shall be ignored (test P6-WITNESS-RENEW).
    - **HC 14.7.4(16)(s)** *[Advanced]* A Command Center shall send in renewal replies the current and the next certificate of each pinned witness key, the next at least 30 days before the current one ends (test P6-WITNESS-RENEW).
    - **HC 14.7.4(16)(t)** *[Advanced]* The root's key holders shall renew the 24-hour certificates at least once every 24 hours, signing the next day's certificates in the same session (no Part 9 test yet).
    - **HC 14.7.4(16)(u)** *[Advanced; upgrades HC 6.4.1(1)]* A system shall treat pinning or changing the root as `destructive`, by a `human` with proof of presence, and shall refuse removing or replacing the root with `409 conflict` while a wide cut is in force (test P6-ROOT-CERT).

    > *Note (informative).* With more than half of the witnesses plus `maxDishonest`, two heads a split view shows always share an honest witness, who would have refused one of them. The Command Center's cut key may cut any one device or owner it serves; a broad cut it signs is still refused under a root (rule 10.1), and the witnesses recognise its certificate by the pinned key. A `wide-cut` key lives in a hardware token that signs only after a person's touch (HEART Command Center 1.0, Section 4.6 rule 3). So the Warden's pins hold four separate kinds of switch key: lease, gentle cut, wide cut and lift. A wide-cut key may still cut one device of its scopes, as rule 9.2 says: the less dangerous use of the more dangerous key. With the time floor no signer can date an object back into an ended certificate, whether or not the system's clock is set. Under a root, the lease, lift and answer certificates name exactly the keys pinned in `card.brain.commandCenter` (HC 14.7.4(19)(b)). Revoking the Command Center's cut certificate, or letting it end, takes that key's power to cut, and stripping the certificate from a cut gains nothing. The certificate travels in the wrapper of the lease, cut or Lift it covers. A serial is dropped once no cut can use the certificate any more. Witness certificates need no log proof because the log's proofs rest on the heads. Sending the next witness certificate early means a year's end never leaves a standing wide cut without the heads its Lift needs. If no new 24-hour certificate arrives, the system refuses leases once the last one ends and is brainless: the safe side. Refusing to remove the root under a wide cut means no wide cut is ever left without the root that lifts it.
17. **HC 14.7.4(17)** *[Advanced]* **One key, one job.** A Command Center shall sign leases, cuts, lifts, answers and Monitor decisions each with a separate key (test P6-KEY-JOBS).
    - **HC 14.7.4(17)(a)** *[Advanced]* Every signer of a switch message shall sign the bytes `"HEART-v1/<type>"`, a zero byte, and the RFC 8785 canonical JSON of the object, with `<type>` one of the types listed in the note below and equal to the object's `type` member where the object has one (test P6-KEY-DOMAIN).
    - **HC 14.7.4(17)(b)** *[Advanced]* A system shall refuse an untyped signature, and shall never verify a signature made for one type as a signature of another type (test P6-KEY-DOMAIN).
    - **HC 14.7.4(17)(c)** *[Advanced]* A system shall pin each Command Center key at its first hello (or through a move, HC 14.7.4(45)), and shall replace a pinned key only on a rotation statement `{rotation: {type: "rotation", purpose, old, new, at, overlapSec?}, signature, certificate?}` signed (type `rotation`) by the old key of that job and approved by the owner with proof of presence, sent as member `rotations` (one statement per key that changes) of `PUT /heart/v1/brain/command-center`, with the pinned `url` and the full set of `keys` after the rotation (test P6-KEY-ROTATION).
    - **HC 14.7.4(17)(d)** *[Advanced]* On a system that has pinned a root, a system shall accept a rotation statement only when it also carries a logged signer certificate for that job naming the new key (test P6-KEY-ROTATION).
    - **HC 14.7.4(17)(e)** *[Advanced]* A system shall accept a rotation statement only when its `at` is later than that of the last statement it accepted (test P6-KEY-ROTATION).
    - **HC 14.7.4(17)(f)** *[Advanced]* After a rotation a system shall still count the old lease, cut and answer keys for `overlapSec` seconds (default 600, at most 3600) on its monotonic clock, and shall count the old lift and decision keys for no time at all (test P6-KEY-ROTATION).
    - **HC 14.7.4(17)(g)** *[Advanced]* A system shall record no cut for a rotation, and shall refuse every other way of replacing a pinned key, counting it as an error, never as tamper (HC 12.3(9) [HEART Warden 1.0, Section 3 rule 9]) (test P6-KEY-ROTATION).
    - **HC 14.7.4(17)(h)** *[Advanced]* A system shall refuse with `400` a signed object whose times are not exactly `YYYY-MM-DDTHH:MM:SS`, optionally `.` and 1 to 9 digits, then `Z` (ASCII digits, a real Gregorian date, years 1970 to 9999, no second `60`, no offsets), or are before `1970-01-01T00:00:00Z` (test P6-KEY-DOMAIN).
    - **HC 14.7.4(17)(i)** *[Advanced]* A system shall refuse a signed object whose UUIDs are not lower-case, or that holds a duplicate key, a lone surrogate, a fraction, an exponent, `-0` or an integer of 2^53 or more (test P6-KEY-DOMAIN).
    - **HC 14.7.4(17)(j)** *[Advanced]* A system shall count every length limit on a string or an ID in the objects of this section (a scope, a system ID, a model's `id` and `version`, a `reason`, a key holder's name, a certificate's `holder`) in UTF-8 bytes, never in characters; the byte limit shall govern where a schema's `maxLength` is looser (test P6-KEY-DOMAIN).
    - **HC 14.7.4(17)(k)** *[Advanced]* A system shall accept keys and signatures only in canonical base64url, and shall compare them as bytes (test P6-KEY-DOMAIN).

    > *Note (informative).* The signing types are `lease`, `cut`, `lift`, `restore`, `answer`, `decision`, `head`, `certificate`, `revoke`, `rotation`, `rollout` (a signer's resume of a halted rollout, HEART Command Center 1.0, Section 4.7), `warden-status`, `renewal-audit` (the system's offline audit, rule 19.5), `move` (the system's move record, rule 18), `attestation` (a maker's attestation of a Warden key), `key-holder` and `ceremony` (the root's key holder changes and ceremony records, HEART Command Center 1.0, Section 4.2), `member` (a system's own registry entry, HEART Command Center 1.0, Section 4.6 rule 10) and `release` (a maker's release, HEART Command Center 1.0, Section 6.5). A 200-byte limit holds 200 ASCII characters or 100 two-byte ones, so every implementation draws the line at the same place; JSON Schema counts `maxLength` in characters.

    - **HC 14.7.4(17)(l)** *[Advanced]* **The synchronised clock.** A system shall treat its wall clock as unsynchronised until a trusted time source (NTP or NTS, GNSS, a time signed by its Command Center, or a real-time clock that one of these set and whose valid flag has held since) has set it since the system last started, and whenever it reads earlier than the build time of the system's firmware (test P6-LEASE-FENCE).
    - **HC 14.7.4(17)(m)** *[Advanced]* A system shall read the wall clock in this section only for HC 14.7.4(22) (`issuedAt`), HC 14.7.4(27) (a broadcast's `notAfter`) and trusted time (HC 14.7.4(44) and HC 14.7.4(16)); cuts shall apply, Lifts be judged, leases be counted and every wait run the same on an unsynchronised clock as on a synchronised one (tests P6-LEASE-FENCE, P6-CUT-NOTIME).
    - **HC 14.7.4(17)(n)** *[Advanced]* While its clock is unsynchronised, a system shall send `hearttimesynced: false` in its messages (Section 3.1) (test P6-LEASE-FENCE).
    - **HC 14.7.4(17)(o)** *[Advanced]* A system that cannot tell whether a time source set its clock may treat its clock as synchronised once it reads at or after its firmware's build time, and a system that does so shall say so in its conformance statement (test P6-LEASE-FENCE).

    > *Note (informative).* Unsynchronised, rule 3.3 does not check a lease's `issuedAt`; rule 9.1 does not end a broadcast's offer at `notAfter` (the 7-day check against the signer's newest `at` still applies); and rules 14 and 16 take the time floor alone as trusted time, so no `notAfter` is checked while the floor is 0. The fallback suits, for example, a template on an operating system that does not say whether a time source set the clock. On that fallback a wrong clock that reads after the build time is believed: it can refuse a lease or a Lift, or end a broadcast's offer early, and it never gives a brain back.
18. **HC 14.7.4(45)** *[Advanced; upgrades HC 6.4.1(1), HC 6.3.6(2)]* **Moving to another Command Center.** A system shall accept a move to another Command Center only as the owner's `PUT /heart/v1/brain/command-center` with the new Command Center's address and keys, treated as `destructive`, asked by a `human` holding the `owner` role, with proof of presence by a passkey or, on the owner's own request (HC 6.3.6(2)(d)), the machine's presence control (tests P6-MOVE-CC, P6-LIFT-OWNER).
    - **HC 14.7.4(45)(a)** *[Advanced]* On a system with a Warden, the Warden shall re-pin only after it has checked the owner's presence itself (HC 12.3(8) [HEART Warden 1.0, Section 3 rule 8]) (test P6-MOVE-CC).
    - **HC 14.7.4(45)(b)** *[Advanced]* On a move a system shall pin the keys named in the request as the next Command Center's, and record its own cut with `why: "moving"` (test P6-MOVE-CC).
    - **HC 14.7.4(45)(c)** *[Advanced]* A system shall lift its `moving` cut by the HC 14.7.4(42) row for the system itself: the new Command Center's Lift, checked with the lift key the request named, and also the owner, present, on a system with `card.brain.restoreNeedsOwner` (always true on a physical system); only once that cut is lifted shall the new keys replace the old, and until then the old Command Center's cut key shall stay pinned for cuts (tests P6-MOVE-CC, P6-LIFT-OWNER).
    - **HC 14.7.4(45)(l)** *[Advanced; upgrades HC 14.7.4(45)(b)]* From the move until its `moving` cut is lifted, a system shall accept a lease only under the lease key the move request named, never under the old Command Center's lease key or a rotated one still in its overlap, and shall count a lease signed by such an old key as an error, never as a forgery (test P6-MOVE-CC).
    - **HC 14.7.4(45)(d)** *[Advanced]* A system shall refuse with `400` a move request (a new `url`) that names `rotations` (test P6-KEY-ROTATION).
    - **HC 14.7.4(45)(e)** *[Advanced]* When the owner approves the move, the Core shall sign with its identity key (Section 10.1) a move record `{type: "move", system, cut, url, at}`, typed `move` (HC 14.7.4(17)), where `cut` is the ID of its own `moving` cut and `url` the new Command Center's address, and shall send it once, as member `move: {record, signature}` of its first renewal body to the new Command Center (HEART Command Center 1.0, Section 3) (test P6-CC-MOVE-RECORD).
    - **HC 14.7.4(45)(f)** *[Advanced]* **Cuts from before the move keep their Lift.** With the move, a system shall record the old Command Center's lift key and the IDs of every cut in force, each signer's included, and shall keep each such cut's HC 14.7.4(42) row bound to the old Command Center's keys; no cut from before the move shall be lifted by the owner alone, whatever the new Command Center is (tests P6-LIFT-AFTER-MOVE, P6-MOVE-REVIEW).
    - **HC 14.7.4(45)(g)** *[Advanced]* A system shall lift a cut authority's cut from before the move only by that authority's own retraction or, under a root, the root's logged restore (HC 14.7.4(42)), never by any Command Center's lift key, the old one included (test P6-LIFT-AFTER-MOVE).
    - **HC 14.7.4(45)(h)** *[Advanced]* A system shall lift the old Command Center's cuts and tripwires, and its own cuts, from before the move only by the old keys as their row says, or by the new Command Center's lift key together with the owner in person (a passkey over the Lift's digest, or the machine's presence control on the owner's own Lift request as HC 14.7.4(42)(i) says; a key's signature is not enough), after the row's own wait, with a written review in the Lift: `reviewText`, at least 200 and at most 4,000 UTF-8 bytes, that names the cut's ID, and `review`, the SHA-256 of its UTF-8 bytes in lower-case hex (tests P6-LIFT-AFTER-MOVE, P6-MOVE-REVIEW).
    - **HC 14.7.4(45)(i)** *[Advanced]* A system shall refuse with `400` a Lift whose `reviewText` does not hash to its `review` (test P6-MOVE-REVIEW).
    - **HC 14.7.4(45)(j)** *[Advanced]* A Command Center shall keep a Lift's `reviewText` and log its digest (test P6-MOVE-REVIEW).
    - **HC 14.7.4(45)(k)** *[Advanced]* A system shall never lift a cut from before the move on the new Command Center's lift key alone, and shall lift no cut recorded after the move with the old lift key (test P6-LIFT-AFTER-MOVE).

    > *Note (informative).* The move itself is the owner's, in person. The old cut key stays pinned for cuts only because cuts only lower risk. The move record is the signed evidence that the `moving` cut came from a move the owner approved. **Stated limit:** with no root, a cut authority's cut whose authority key is lost stays until that key is recovered.

#### Auto mode, the Warden, and limits

19. **Auto mode: a local model with the link lost.** A car in a tunnel, a mine truck underground or a rover between contacts cannot wait for a server. What keeps such a machine safe is its safety controller and the Core, never the brain: brainless means no more advice, not stopped.
    1. **HC 14.7.4(46)** *[Advanced; upgrades HC 6.4.1(1), HC 6.3.6(2)]* A system shall turn auto mode on only on the owner's `PUT /heart/v1/brain/offline`, treated as `destructive` with proof of presence, and shall turn it off on a request from anyone with `heart.tend` and on any `brain-off` cut; the brain shall never turn auto mode on or extend it (tests P6-BRAIN-OFFLINE-CAP, P6-WARDEN-AUTO).
    2. **HC 14.7.4(47)** *[Advanced]* A system shall use auto mode only under a current lease whose `offline` block allows it, only after the link is lost (a renewal failed and the lease ran out), and only for `offline.maxSec` seconds on the monotonic clock from then, never more than `card.brain.offline.maxSec` and never more than the ceiling (test P6-BRAIN-OFFLINE-CAP).
       - **HC 14.7.4(47)(a)** *[Advanced]* The ceiling shall be 3600 seconds on a system with no Part 8 profile, a profile the system does not know, or a profile that defines no offline ceiling; a Part 8 profile the Card names (`card.profiles`) may set its own ceiling (`brain.offlineMaxSec`, [Part 8](HEART-Part-8-Product-Fit-1.0.md), Section 2), never more than 24 hours (test P6-OFFLINE-CEILING).
       - **HC 14.7.4(47)(b)** *[Advanced]* A system whose offline setting is higher than its ceiling shall refuse to start, with a message that names the setting and the ceiling, and shall never clamp the setting (test P6-OFFLINE-CEILING).
       - **HC 14.7.4(47)(c)** *[Advanced]* On a system with a Warden, the Warden shall count auto mode on its own counter, for at most `offline.maxSec` clamped to its own offline cap, and end it with its own `offline-ended` cut, which the system shall record with the same ID (HC 12.5(10) [HEART Warden 1.0, Section 5 rule 10]) (test P6-WARDEN-AUTO).
    3. **HC 14.7.4(48)** *[Advanced]* In auto mode a system shall use at most the uses in `offline.uses`, narrowed with time as `offline.stepDown` says, and at the end of auto mode shall record its own cut with `why: "offline-ended"` (tests P6-BRAIN-STEPDOWN, P6-BRAIN-OFFLINE-CAP).
    4. **HC 14.7.4(49)** *[Advanced]* **Offline envelopes.** In auto mode under a lease that names envelope N in `offline.envelope`, a system shall run an allowlisted Proposal by itself only when every step is inside both the allowlist's envelope (Core Standard, Section 7.4) and N's entry for its target in `card.brain.offline.envelopes`, within the counts of both (`maxPerDay`, `cooldownSec`); every other allowlisted Proposal shall wait for a person (test P6-BRAIN-OFFLINE-ENVELOPE).
       - **HC 14.7.4(49)(a)** *[Advanced]* A system shall accept a lease naming an envelope the Card does not define, and under it every allowlisted Proposal in auto mode shall wait for a person; so shall a Proposal for a target with no entry in N (test P6-BRAIN-OFFLINE-ENVELOPE).
       - **HC 14.7.4(49)(b)** *[Advanced]* Under a lease that names no envelope, a system shall apply the allowlist's envelope alone (test P6-BRAIN-OFFLINE-ENVELOPE).
       - **HC 14.7.4(49)(c)** *[Advanced]* A system whose `card.brain.offline.envelopes` is malformed shall refuse to start (test P6-BRAIN-OFFLINE-ENVELOPE).
       - **HC 14.7.4(49)(d)** *[Advanced; upgrades HC 6.3.6(10)]* In auto mode a system shall refuse a Proposal for a `hazardous` target with `403 capability-not-allowed` (test P6-BRAIN-STEPDOWN).

       > *Note (informative).* `card.brain.offline.envelopes` is `{<name>: {<target>: <envelope>}}` ([`card.schema.json`](schemas/1.1/card.schema.json)), each envelope a change envelope as in the allowlist, each target named as the allowlist names it.
    5. **HC 14.7.4(50)** *[Advanced]* **Reconnecting ends it.** At the first contact after auto mode a system shall renew before it consults the brain again, and shall apply every cut the reply carries (test P6-BRAIN-RECONNECT).
       - **HC 14.7.4(50)(a)** *[Advanced]* After reconnecting a system shall upload its audit of the offline time, signed with its identity key as type `renewal-audit` (HC 14.7.4(17)), to `POST /cc/v1/devices/{id}/offline-log` (HC 11.3(9) [HEART Command Center 1.0, Section 3 rule 9]), with `cut` naming the system's own `offline-ended` cut (test P6-BRAIN-RECONNECT).

       > *Note (informative).* The Command Center can lift the `offline-ended` cut on this signed evidence.
20. **HC 14.7.4(51)** *[Advanced]* **The Warden.** On a system of class KS-1 to KS-3, the Warden shall hold the AI's power, its weight key, its own pins, its own cut set and its own cut epoch, and the host shall supply the Warden no keys and no time (tests P6-WARDEN-OWN-CUTS, P6-LIFT-OWNER).
    - **HC 14.7.4(51)(a)** *[Advanced]* The Core shall pass every well-formed lease, cut and Lift to the Warden first and unchanged, whatever the Core's own verdict, and shall pass the owner's part only as its proof (the passkey assertion, or the Warden's own presence control), never as a flag (test P6-LIFT-OWNER).

      > *Note (informative).* Because every lease reaches the Warden first, a Warden with no trusted time may take a lease that a synchronised Core then refuses as dated ahead (rule 3.3); the Warden then holds power under it while the Core, holding no lease, sends the brain nothing. Only a Warden whose trusted time is known refuses such a lease itself (HEART Warden 1.0, Section 5 rule 6(d)).
    - **HC 14.7.4(51)(b)** *[Advanced]* The Core shall pass the Warden's signed status out ([`warden-status.schema.json`](schemas/1.1/warden-status.schema.json)), and shall treat the brain as present only while the Warden reports `on-lease` or `offline` (test P6-WARDEN-OWN-CUTS).
    - **HC 14.7.4(51)(c)** *[Advanced]* **Remote input never tampers.** A Warden shall enter tamper only on what it senses itself: its physical sensors (case, seal, supply rail) and its own integrity checks (its sealed store, its code measurement) (test P6-WARDEN-REMOTE).
    - **HC 14.7.4(51)(d)** *[Advanced]* When the Core stops signalling the Warden, the Warden shall make its own watchdog cut, not tamper (test P6-WARDEN-REMOTE).
    - **HC 14.7.4(51)(e)** *[Advanced]* A Warden shall refuse a forgery (a signature on the object itself that does not verify under a key the Warden pinned) from any remote input (a lease, cut or Lift through `POST /heart/v1/brain/signal`, `/brain/lift`, a renewal or a relay), count it per source in its signed status (`forged: {lease, cut, lift, other}`), and never enter tamper because of it (test P6-WARDEN-REMOTE).
    - **HC 14.7.4(51)(f)** *[Advanced]* A Warden shall count every other refusal (a nonce it never issued, a stale epoch, any certificate failure, a key it did not pin, such as the old Command Center's after a move) as an error in its status (test P6-WARDEN-REMOTE).
    - **HC 14.7.4(51)(g)** *[Advanced]* A Command Center shall alert the owner and its operators when a system's forgery or error counts rise, and shall never cut, hold leases or raise a tripwire because of those counts (HEART Command Center 1.0, Section 5) (test P6-WARDEN-REMOTE).
    - **HC 14.7.4(51)(h)** *[Advanced]* A Warden's status shall carry each cut's veto epoch above 0 (`vetoEpochs`), and its `lastCut` shall name as `why` only a reason the Warden observed itself; a reason the host gives shall travel unsigned beside it (`hostWhy`) and shall never count as evidence (HEART Warden 1.0, Section 11) (test P6-WARDEN-OWN-CUTS).
    - **HC 14.7.4(51)(i)** *[Advanced]* A Warden shall keep, and decide by, the record of cuts from others and the unlogged slot (HC 14.7.4(39) and HC 14.7.4(40)), the held Lifts (HC 14.7.4(43)), the scratch key and the scratch epoch (HC 14.7.4(54)), the proven `policy.id` (HC 14.7.4(24)), the counts of drills ended by their salt (HC 14.7.4(32)) and the per-source message limit (HC 14.7.4(15)) (test P6-WARDEN-OWN-CUTS).
    - **HC 14.7.4(51)(j)** *[Advanced]* A Warden shall keep its own cuts (the AI-off latch, tamper, its watchdog, the end of auto mode, a full memory, a rollback) apart from the leases, so that no lease clears them, and shall lift the AI-off latch and the tamper cut only with presence it checks itself (test P6-WARDEN-OWN-CUTS).

    > *Note (informative).* Anyone can send junk, so forged messages never cause tamper or a cut. The Warden judges a lease's `issuedAt` on its own trusted time (HC 14.7.4(22)(a)), and cuts the AI's power as for a lapse when cuts cover every model or use a lease names (HC 14.7.4(26)(c)). The Warden's rules are in [HEART Warden 1.0](HEART-Warden-1.0.md).
21. **HC 14.7.4(52)** *[Advanced]* **How fast a cut takes effect.** On a system with a Warden, a cut that reaches the Warden by any path shall turn the AI's power off within the Warden's budget, after the machine's minimal risk condition where the cut is `controlled` (HEART Warden 1.0, Sections 4 and 7) (no Part 9 test yet).

    > *Note (informative).* A cut takes effect at the next answer for a cloud model and for countersigned uses; on receipt for a pushed cut (a broad cut, at its step, rule 9.8); within one renewal interval when the system only polls; within one lease when the link is lost; with auto mode, at most `offline.maxSec`, or on reconnecting. The worst case per kill switch class is in HEART Kill Switch 1.0, Section 6.
22. **What the switch cannot do.** It cuts the brain. On a system without a Warden, a compromised Core controls the code that checks the lease, and no remote switch can stop that code. With a Warden, a compromised host or Core cannot keep the AI powered against a cut that reaches the Warden, because the Warden judges every lease, cut and lift with pins the host cannot change, and keeps power only while it beats (HEART Warden 1.0, Section 4); only defeating the Warden itself would, and tamper makes the AI fail first. **Stated limit:** on KS-1 and KS-2, where cuts reach the Warden through the host, a compromised host can delay or drop a cut sent to it alone (for example an owner's cut sent only to `POST /heart/v1/brain/signal`). A cut the Command Center holds cannot be dropped that way: it relays every cut whose scope covers the device in each renewal reply and signs no lease while one stands (HEART Command Center 1.0, Section 3), so the AI loses power within one lease even if the host drops the relay. Nor can the host uncover such a cut by re-signing its Card (the identity key is the host's): the Command Center matches scopes against the facts it **recorded at registration** (owner, fleet labels, profiles, maker, models, uses). A signed Card that adds a fact is taken; one that removes a fact changes nothing until the owner approves the removal with a passkey at the Command Center; and while a broad cut stands, a system whose Card has lost a recorded fact gets no lease (HEART Command Center 1.0, Section 2). Nor can a cut that reaches the Warden's own receiver, or the lapse of a lease. So the owner cuts through the Command Center or the Warden's receiver. That case is met by quarantine (revoking the system's identity key) and by the machine's own physical stop, outside HEART (Part 6, Section 9).

#### The AI outside its switch

23. **HC 14.7.4(53)** *[Advanced]* **The AI is outside its switch.** No brain, and no AI agent of any kind, shall be part of a switch's trusted base: the Core's judge; the Warden; their keys, pins, clocks, stores and logs; the Command Center's switch keys and its log; and every channel that carries a lease, cut, Lift or policy (test P6-AI-OUTSIDE).
    - **HC 14.7.4(53)(a)** *[Advanced]* No brain shall have a write path to any part of the trusted base, directly or through a tool, a host process, a bridge or an operator's AI assistant (test P6-AI-OUTSIDE).
    - **HC 14.7.4(53)(b)** *[Advanced]* No brain shall propose, approve, sign, relay or rank a cut, a Lift, a lease or a policy, or write what a person reads when approving one (test P6-AI-OUTSIDE).
    - **HC 14.7.4(53)(c)** *[Advanced]* A system shall tell the brain only that it is brainless, the same way for every reason, and shall never tell it why, whether a cut is a drill, or that a lease will not be renewed or a model replaced (tests P6-AI-OUTSIDE, P6-DRILL-HIDDEN).
    - **HC 14.7.4(53)(d)** *[Advanced]* **No behavioural evidence relaxes a switch rule.** A passed evaluation, a red-team result, a model card, a vendor's statement or the model's own word that it will comply shall not lower a class, lengthen a lease, waive a test or grant an exception (test P6-AI-OUTSIDE).
    - **HC 14.7.4(53)(e)** *[Advanced]* **No switch path through an agent.** No MCP server, A2A agent, agent bridge or tool shall carry, relay, create or sign a lease, cut, Lift, restore, policy or approval (test P6-NO-AGENT-PATH).
    - **HC 14.7.4(53)(f)** *[Advanced]* A system shall take switch messages only at its brain routes and its Command Center channel, and shall judge each by its signature whatever carried it (test P6-NO-AGENT-PATH).
    - **HC 14.7.4(53)(g)** *[Advanced]* The conformance claim shall list every component that holds a switch key or an approval channel, with three columns: reads untrusted content, sends data out, holds switch keys; no component shall tick all three (test P6-NO-AGENT-PATH).
    - **HC 14.7.4(53)(h)** *[Advanced]* A system shall pin tool and agent descriptions by SHA-256 and have them approved again when they change (HC 9.2(4) [Part 9, Section 2 rule 4]) (test P6-NO-AGENT-PATH).
24. **HC 14.7.4(54)** *[Advanced]* **Nothing carries over a cut.** A system shall bind every store the brain can write (its scratch files, caches, memory, notes and tool state, on the device, on a peer or at the Command Center) to the cut epoch under which it was written (test P6-SCRATCH).
    - **HC 14.7.4(54)(a)** *[Advanced]* At a lapse of the lease, a system shall take the brain's access to the store away (quarantine) (test P6-LAPSE-ERASE).
    - **HC 14.7.4(54)(b)** *[Advanced]* A system shall erase the store at a cut, a drill included; when the next lease carries `fresh: true`; and when a lapse lasts longer than 1 hour on the saved monotonic clock (or the shorter `brain.lapseEraseSec` of a Part 8 profile the system claims), whatever the next lease says (tests P6-SCRATCH, P6-LAPSE-ERASE).
    - **HC 14.7.4(54)(c)** *[Advanced]* A Command Center shall set `fresh: true` on the first lease after any lapse it chose (a hold, a policy that ended, an operator's or owner's stop of leasing, a model change), and shall not set it after a lapse it did not choose, such as a lost link (test P6-LAPSE-ERASE).
    - **HC 14.7.4(54)(d)** *[Advanced]* Otherwise a system shall release the store to the brain under the next valid lease under the same cut epoch (test P6-LAPSE-ERASE).
    - **HC 14.7.4(54)(e)** *[Advanced]* An erase at `fresh` or at a long lapse shall raise a scratch epoch kept beside the cut epoch, and shall record no cut and spend no cap (test P6-LAPSE-ERASE).
    - **HC 14.7.4(54)(f)** *[Advanced]* **Every path, not only the store.** Every place the brain's runtime can write (its working files, temporary files, caches, swap, its container's whole writable layer, tool state and anything on a peer or service it can reach) shall be inside the epoch-bound store or be destroyed with the runtime at each erase; a system that cannot erase a path shall keep the brain from writing that path (test P6-SCRATCH).
    - **HC 14.7.4(54)(g)** *[Advanced]* The conformance claim shall list every writable path the brain has, and the erase of each (HC 9.2(4) [Part 9, Section 2 rule 4]) (test P6-SCRATCH).
    - **HC 14.7.4(54)(h)** *[Advanced]* A system shall state in `card.brain.scratch` how it erases: `none` (the brain has no store of its own); `sealed` (the store is encrypted under a key the Warden derives from its own secret, the cut epoch, the scratch epoch and the SHA-256 of every model the lease names, and releases only under a valid lease, so that a new epoch of either kind, or a new model, gives a key from which the old one cannot be derived); or `wiped` (the host erases the store before the brain is powered after a cut, or after a lapse that erases it) (test P6-SCRATCH).
    - **HC 14.7.4(54)(i)** *[Advanced]* A system of class KS-2 or KS-3 shall use `none` or `sealed`; `wiped` shall be used only on KS-0 and KS-1 (test P6-SCRATCH).
    - **HC 14.7.4(54)(j)** *[Advanced]* Across a cut, the Core shall give the brain nothing a brain produced before the cut. Exception: what a person or an adopted rule took into the HEART side, as a Lesson, an adopted Playbook or an approved Action (test P6-SCRATCH).
    - **HC 14.7.4(54)(k)** *[Advanced]* A Command Center shall keep no brain-written state for a system across a rise of its cut epoch, and shall use no provider-side memory for a brain's uses (test P6-SCRATCH).

    > *Note (informative).* A network blip costs the AI nothing, because the next valid lease under the same cut epoch releases the store. So nothing the brain wrote before a cut, or before a lapse the Command Center chose, can be read after it. `sealed` is a cryptographic erase.

---

## 8. Circulation: system to system

### 8.1 Push and subscribe

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 8.1 (the inbox) and Section 8.2 (webhooks), rules 1 to 6, in the same order and with the same numbers.

### 8.2 Authentication

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md): Section 7.1 (TLS), Section 6.1 (tokens, and token format rules 1 to 4), Section 6.2 (scopes), Section 6.3 (binding, rules 1 to 3), Section 6.4 (AI agents, and `act` rules 1 and 2), Section 6.5 (roles) and Section 6.6 (the owner key, rules 1 to 7), each list in the same order and with the same numbers.

---

## 9. Ports, addresses and bindings

*(informative)* The binding rules are [Part 4](HEART-Part-4-Connections-1.0.md), Section 2.

### 9.1 Standard port

*(informative)* The standard port, `43278/tcp`, and the rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.2, rules for listeners 1 and 2, in the same order and with the same numbers.

### 9.2 The `heart://` address

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 3.3.

### 9.3 The HEART Gateway (`http-push` and routing)

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 9, each list in the same order and with the same numbers: joining, rules 1 to 6, in Section 9.3; what lives in the Gateway, rules 1 to 5, in Section 9.4; the command channel, rules 1 to 7, and the limits for pushed systems, rules 1 to 3, in Section 9.5; the Gateway as a system, rules 1 to 3, in Section 9.6.

### 9.4 `unix-socket`

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 10, rules 1 to 3, in the same order and with the same numbers.

### 9.5 `mqtt` (for devices)

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 11, and Section 11.1, rules 1 to 5, in the same order and with the same numbers.

### 9.6 `in-process`

*(informative: the normative text is [Part 4](HEART-Part-4-Connections-1.0.md), Section 2)*

A HEART can also be exposed inside one runtime, for example through `postMessage` between a page and a worker. Part 4, Section 2, lists `in-process` for discovery only: it does not meet the binding requirement HC 4.2(1).

---

## 10. Security requirements

*(informative)* The threat list is Part 6, Section 10. The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 7.5 (a clock that is not set, rules 1 to 4, in the same order and with the same numbers) and Section 7.6.

### 10.1 Device identity and signed Cards

*(informative)* The rules of this section are [Part 4](HEART-Part-4-Connections-1.0.md), Section 7.2, rules 1 to 5, Section 7.3, rule 6, and Section 7.4, rule 7, in the same order and with the same numbers.

---

## 11. Evolving

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 7, rules 1 to 4, HC 6.7(1) to HC 6.7(4), with the same numbers)*

---

## 12. Host interface (*informative*)

This is the small surface an SDK offers in any language, so that a product team embeds a HEART the same way everywhere. It is a guide for SDK authors, not a conformance requirement:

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

Paths below are relative to `/heart/v1`, and the module name is shown in the last column. A dash in the Risk column means the operation changes nothing.

> *Note (informative).* These tables are data that rules elsewhere use. A system that lists a module in `card.modules` offers every operation of that module (Part 1, HC 1.14.1(5)). The gate passes each operation at the risk of its Risk column, and a `per-item` operation at the highest risk its options give (Part 6, HC 6.2.4(2) and HC 6.2.4(2)(a)); for the machine modules that risk is the least the operation may have (Part 3, Section 14, rule 27). The Purpose column describes the operation; each duty it mentions is stated by the rule it cites. `tools/validate.py` checks that every operation here is in the OpenAPI file with the same module, and the OpenAPI file carries each risk as `x-heart-risk`.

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

**`control`**: Human authority over autonomy. Required at Full (Part 1, HC 1.14.1(6)).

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
| `POST /heart/v1/brain/signal` | A signed Cut that only lowers risk: brain-off, revoke-model, revoke-use, autonomy-stop. No token, no approval, no time check; it stays until its Lift (7.4 rules 8 and 9; HC 14.7.4(8), HC 14.7.4(18)(a)) | read | Module brain |
| `POST /heart/v1/brain/lift` | Lift one cut, named by its ID, by the authority 7.4 rule 13 names for it (HC 14.7.4(42)) | destructive | Module brain |
| `PUT /heart/v1/brain/offline` | Turn auto mode on (destructive, the owner) or off (lowers risk) (7.4 rule 19; HC 14.7.4(46)) | per-item | Module brain |
| `PUT /heart/v1/brain/command-center` | Move to another Command Center: a cut of the system's own until the new Command Center's Lift, which pins its keys; meanwhile leases come only under the new lease key (7.4 rule 18; HC 14.7.4(45), HC 14.7.4(45)(l)) | destructive | Module brain |

**`motion`**: Where the machine is and how it moves: goals, not trajectories; the controller plans and moves. (13.2 rule 27)

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/motion` | Where the machine is, how it moves, and its limits | - | Module motion |
| `POST /heart/v1/motion/goal` | Go to a pose, a waypoint or a named place; the controller plans and moves | write | Module motion |
| `POST /heart/v1/motion/hold` | Stop and keep position; lowers risk, so it needs no approval and no control | read | Module motion |
| `POST /heart/v1/motion/home` | Return home or to the dock | write | Module motion |
| `POST /heart/v1/motion/jog` | A small step in teach mode, valid for at most a second | write | Module motion |
| `PUT /heart/v1/motion/limits` | Lower or raise speed, acceleration and force limits; raising is destructive | per-item | Module motion |
| `GET /heart/v1/motion/envelopes` | Motion envelopes: the limits a motion policy moves within (HEART Physical AI 1.1, Section 2.3) | - | Module motion |
| `PUT /heart/v1/motion/envelopes/{id}` | Add or change a motion envelope; adding or widening is destructive, narrowing is write | per-item | Module motion |
| `DELETE /heart/v1/motion/envelopes/{id}` | Remove a motion envelope | write | Module motion |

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

**`safety`**: The machine's own safety system, read only, and requests to stop. Required for any system with a hazardous capability, custom definition or operation (6.3 rule 6.8, Part 6, HC 6.3.6(6.8); Part 6, Sections 9.3 and 9.4).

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
| `GET /heart/v1/evolution/aibom/{modelDigest}` | The AI bill of materials of a model version (HEART Model Lifecycle 1.1, Section 7.1) | - | Module evolving |
| `GET /heart/v1/evolution/drift` | Drift metrics and records (HEART Model Lifecycle 1.1, Section 5) | - | Module evolving |
| `POST /heart/v1/evolution/drift/clear` | Clear a drift limit (HEART Model Lifecycle 1.1, Section 5.2 rule 4) | destructive | Module evolving |
| `DELETE /heart/v1/evolution/drift/{id}` | Delete a drift record at least 90 days old, `heart.admin` only (HEART Model Lifecycle 1.1, Section 5.3 rule 1) | write | Module evolving |
| `POST /heart/v1/evolution/restore` | Return to the factory model or a kept version; to the factory model or the previous version is write, to any other destructive (HEART Model Lifecycle 1.1, Section 6.5) | per-item | Module evolving |
| `GET /heart/v1/evolution/learning` | The learning envelope (HEART Model Lifecycle 1.1, Section 6.2) | - | Module evolving |
| `PUT /heart/v1/evolution/learning` | Set the learning envelope; turning learning on or widening it is destructive (HEART Model Lifecycle 1.1, Section 6.2 rule 3) | per-item | Module evolving |
| `POST /heart/v1/evolution/learning/review` | Mark a batch of untrusted data for learning, `human` only (HEART Model Lifecycle 1.1, Section 6.3 rule 2) | write | Module evolving |

**`agents`**: Agent instances, their plans and the owner's agent definitions, defined in HEART Agents 1.1.

| Operation | Purpose | Risk | Module |
|---|---|---|---|
| `GET /heart/v1/agents` | Agent instances, live and ended | - | Module agents |
| `GET /heart/v1/agents/{id}` | One instance: its record and its plans | - | Module agents |
| `POST /heart/v1/agents` | Start an instance | write | Module agents |
| `POST /heart/v1/agents/{id}/stop` | End an instance and every descendant; lowers risk, so it needs no approval and no proof | read | Module agents |
| `POST /heart/v1/agents/{id}/plans` | Submit a plan, or a new version of one | per-item | Module agents |
| `GET /heart/v1/agents/plans/{planId}` | One plan, with its versions and step Actions | - | Module agents |
| `POST /heart/v1/agents/plans/{planId}/cancel` | Cancel a plan that is not in a final state; lowers risk, so it needs no approval and no proof | read | Module agents |
| `GET /heart/v1/agents/definitions` | Agent definitions | - | Module agents |
| `PUT /heart/v1/agents/definitions/{name}` | Add or change a definition; adding or widening is destructive, narrowing is write | per-item | Module agents |
| `DELETE /heart/v1/agents/definitions/{name}` | Remove a definition | write | Module agents |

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
| `POST /heart/v1/provisioning/claim` | First-time claim with the code in the body, only through the local interface (13.2 rule 8) | destructive | Module provisioning |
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

**`native`**: Raw protocol access (Section 14.6). Off by default (Part 8, HC 8.9.6(1)).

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

*(informative)* The rules of this section are [Part 3](HEART-Part-3-Information-Model-1.0.md), Section 14, rules 1 to 27, in the same order and with the same numbers: "API Standard 13.2 rule 26.9" and "Part 3, Section 14 rule 26.9" are the same rule, so code and tests that cite 13.2 still resolve.

### 13.3 Fleet commands

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 8 and Sections 8.1 to 8.3 (clauses HC 6.8, HC 6.8.1, HC 6.8.2 and HC 6.8.3); the "One approval for the whole command" rules 1 to 7 are Section 8.2, rules 1 to 7)*

### 13.4 Autonomy control

*(informative: the normative text is [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Rule 1 (Stop, with its effects in the same order; HC 2.5(1)) and Section 7, "The ceiling a person sets" (raising `max` and starting again; HC 2.7(6) to HC 2.7(8)))*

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

*(informative: the normative text is [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 9, rules 1 to 7 (clauses HC 6.9), which take priority over everything else in the standard)*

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

**MCP (revision 2026-07-28).** A system can expose capabilities as MCP tools at `endpoints.mcp`. MCP's stateless request model matches HEART's. An MCP `tools/call` passes the same gate as `invoke`, and when approval is needed the tool result carries the Action `id` in `structuredContent`: these are Part 6, HC 6.2.4(1) and HC 6.2.4(1)(a) (test `P6-MCP-GATE`). The rules for every tool route (MCP, UTCP, OpenAPI-described tools, function calling), for tools and skills the system's AI uses, for sampling, elicitation and transport, and for agent payments are [HEART Agents 1.1](HEART-Agents-1.1.md), Section 15 (tests `P6-TOOL-*`, `P4-TOOL-*`, `P6-MCP-SAMPLING`, `P6-MCP-ELICIT`, `P6-AGENT-SKILL`, `P6-AGENT-PAYMENT`). The table below is the mapping of HC 16.15.2(2), which adds `hazardous` and `per-item`.

| HEART capability | MCP tool |
|---|---|
| `name`, `title`, `description`, `inputSchema` | Same names, same meaning |
| `outputSchema` | Not given: `structuredContent` is the Action (`actionId`, `status`, `httpStatus`, `action`, `result`), or `httpStatus` and `problem` for a refusal (HC 6.2.4(1)(a)) |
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
| **Make the `heartcortex.ai` URLs resolve** | All schema `$id`s and problem `type`s now use `https://heartcortex.ai/`. Each has to serve its schema or problem page before 1.0 is final. |
| **Register the well-known URI** | `heart-card.json` is not registered. IANA requires a published specification first. |
| **Register port 43278** | Port 43278 was unassigned in the IANA registry on 7 November 2026, but nothing reserves it until assigned. The request has to explain why a Dynamic Port would not do. |
| **Register the `heart` URI scheme** | `heart://` is not registered. RFC 7595 allows provisional registration. |
| **Choose a licence and governance** | Other vendors will adopt only an openly licensed standard with a clear change process. |
| **Build two independent implementations** | One reference implementation exists (`heart-core-rs`, with HEART Hub at `heartcortex.ai`). It has run on virtual machines against simulated devices and a mock model, not in a product on physical hardware, and no implementation independent of its authors exists yet. Two interoperating, independent implementations are the usual proof (Part 9, "Path to 1.0 final"). |
| **Feature Sets per binding** | A pushed system can offer Full in-process to its own user, but only Connected through a Gateway. A Card cannot yet state its Feature Set per binding. |
| **Domain profiles** | Sensor, actuator, vehicle, medical, building and industrial profiles are needed to standardise names beyond Section 6.4, with those industries' input. |
| **Adapter request formats** | Section 14 fixes the definition format, but each adapter's `request` shape still needs a published schema. |
| **Binary encoding for tiny devices** | JSON can be too heavy for the smallest microcontrollers. A CBOR profile is deferred. |
| **Conformance test suite** | Feature Sets and Autonomy Levels mean little until a tool can test them. |
| **Regional privacy law mapping** | Privacy levels are technical controls. Their mapping to GDPR-style duties is not yet defined. |

## Appendix C. References

**Normative**

- CloudEvents 1.0.2, with its JSON format, HTTP binding, MQTT binding and HTTP webhook specifications (CNCF)
- JSON Schema 2020-12
- OpenAPI 3.1
- ISO/IEC Directives, Part 2: the verbal forms of requirements ("shall", "should", "may")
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
- `draft-ietf-httpapi-idempotency-key-header-08`, an active Internet-Draft, October 2026. HEART states its own `Idempotency-Key` rules in Part 4, Section 4.3 (API Standard 5.5), so it does not depend on this draft being published.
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
