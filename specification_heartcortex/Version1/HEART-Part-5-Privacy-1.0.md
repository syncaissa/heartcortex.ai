# HEART-CORTEX Part 5: Privacy (the Valve)

**What data may leave a HEART, and how it is proved**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md), Section 5.5, for the words used here.
**Track:** Track 1: all of it (the Valve, Sections 4.1 to 4.3). Track 2 adds receipts (Section 4.5). Track 3 adds model egress (Section 4.4).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

The **Valve** (a data-egress filter) decides what data may leave a HEART. Every field has a privacy level: `public`, `internal`, `private` or `never-share`. Every recipient, a model provider included, has a clearance. The Valve removes every field above the recipient's clearance before anything leaves, and treats anything unclassified as `private`. For non-public transfers it writes a **receipt** with a salted commitment, so an auditor can check what left without the receipt revealing it.

Section 4 holds the rules. Its numbers are those of [API Standard](HEART-API-Standard-1.0.md) Section 4, which code, tests and other documents cite: "API Standard 4.3 rule 2" and "Part 5, Section 4.3 rule 2" are the same rule.

---

## 1. What this part covers

| This part covers | Other parts cover |
|---|---|
| Privacy levels and clearance | The fields and messages that carry a level (Part 3) |
| How a field gets its level | Tokens, scopes and how a clearance is granted (Part 4, Section 6.2) |
| Filtering before data leaves | What an AI model may do with what it receives (Part 6, Section 5) |
| How much may reach an AI model | What a monitor site may see ([HEART Hub](HEART-Monitor-1.0.md), Section 8) |
| Receipts and salted commitments | The tests (Part 9, Section 6.4) |

## 2. Conformance

1. **HC 5.2(1)** *[Basic]* Every system, in every Feature Set, shall meet Sections 4.1, 4.2 and 4.3 (tests `P5-FILTER`, `P5-NEVER`, `P5-UNCLASSIFIED`).
2. **HC 5.2(2)** *[Advanced; upgrades HC 5.2(1)]* A system that sends any data to a model provider shall also meet Section 4.4 (test `P5-AI`).
3. **HC 5.2(3)** *[Advanced; upgrades HC 5.2(1)]* A system at the Connected or Full Feature Set shall also meet Section 4.5 (tests `P5-RECEIPT`, `SEC-09-RECEIPT-COMMITMENT`).
4. **HC 5.2(4)** *[Advanced; upgrades HC 5.2(1)]* A system with a property marked `stream` shall meet HC 3.14(67) [API Standard Section 13.2 rule 27.11] (test `P5-STREAM-PEOPLE`).

   > *Note (informative).* A system that offers module `privacy` meets Part 3, Section 14, rule 6 (HC 3.14(6)), which binds by itself.
5. A product claims Part 5 by passing the tests in Section 3 that apply to it.

## 3. Tests

These Part 9 tests (Part 9, Section 6.4, and Section 6.7 for `SEC-09`) check this part.

| Test | Checks |
|---|---|
| `P5-FILTER` | 4.1 and 4.3: nobody receives a field above their clearance. |
| `P5-NEVER` | 4.1 and 4.3 rule 1: no `never-share` data leaves. |
| `P5-UNCLASSIFIED` | 4.2 step 4: an unclassified field is treated as `private`. |
| `P5-AI` | 4.4: nothing above `llmCeiling` reaches a model. |
| `P5-RECEIPT` | 4.5: every non-public transfer has a receipt whose commitment matches. |
| `SEC-09-RECEIPT-COMMITMENT` | 4.5 rules 1 to 3: receipts use salted commitments, never plain hashes. |
| `P5-STREAM-PEOPLE` | API Standard 13.2 rule 27.11: a stream that may show people is `private` unless redacted on the device, and never goes to a monitor site. |

## 4. The Valve

### 4.1 Levels and clearance

Every field has a privacy level. Every recipient has a **clearance**, which is the highest level it may receive. Model providers are recipients like any other.

**HC 5.4.1(1)** *[Basic]* A system shall send no recipient a field whose privacy level is above the recipient's clearance (tests `P5-FILTER`, `P5-NEVER`).

| Level | Who may receive it |
|---|---|
| `public` | Anyone, without authentication. |
| `internal` | Recipients in the owner's trust domain, or those granted `internal` clearance. |
| `private` | Named recipients granted `private` clearance for a stated purpose. Where it concerns a person, that person's consent is also needed. |
| `never-share` | Nobody. It never crosses the system boundary and never appears in a message. |

An unauthenticated caller has clearance `public`. No clearance reaches `never-share`, and the schema rejects it as a value of `heartprivacy`.

### 4.2 How a field gets its level

The Valve (data-egress filter) shall resolve each field's level from these sources, in this order (test `P5-UNCLASSIFIED`):

1. **HC 5.4.2(1)** *[Basic]* **Schema:** the field's `x-heart-privacy` annotation in the published schema;
2. **HC 5.4.2(2)** *[Basic]* **Inheritance:** for a field with no annotation, its parent's level;
3. **HC 5.4.2(3)** *[Basic]* **Card:** the Card's `valve.classifications` entries, written `<message>:<JSON Pointer>`, where `<message>` is the message type without `heart.`, such as `rhythm:/data/fields/note`;
4. **HC 5.4.2(4)** *[Basic]* **Fail closed:** for any field still unclassified, `private`.

**HC 5.4.2(5)** *[Basic]* The Valve shall give a field the highest of the levels that its schema annotation, its parent's level and any Card classification give it, so that inheritance and Card classifications can raise a field's level and never lower it (test `P5-FILTER`).

**`x-heart-privacy: dynamic`.** A schema may mark a field `dynamic` when its level differs per instance, such as a property's `value`. Its level is then the value of the sibling field `privacy` in the same object. If that sibling is missing or is not a privacy level, the field is `private` (fail closed). The sibling `privacy` field itself is classified normally.

### 4.3 Filtering rules

1. **HC 5.4.3(1)** *[Basic]* A system shall filter every message inside itself, before it leaves: API responses, pushes, webhooks and model calls alike (tests `P5-FILTER`, `P5-NEVER`).
2. **HC 5.4.3(2)** *[Basic]* The Valve shall remove a field above the recipient's clearance entirely, and shall not send it nulled or blanked (test `P5-FILTER`).
3. **HC 5.4.3(3)** *[Basic]* When the Valve removed any field from a message, the system shall set `heartredacted: true` on it and set its `heartprivacy` to the highest level of a field it still holds (no test yet).
4. **HC 5.4.3(4)** *[Basic]* A message schema, the standard's or a product's custom definition, shall not give a field listed in its parent's `required` a privacy level higher than the parent's (no test yet).
   - **HC 5.4.3(4)(a)** *[Basic]* A system shall refuse with `400 invalid-request` a `valve.classifications` entry of its Card, or a `classifications` entry of its Valve policy (`PUT /heart/v1/valve/policy`), that names a field listed in its parent's `required` at a level higher than the parent's, and shall refuse to start with a configuration that holds such an entry (test `P5-UNCLASSIFIED`).

   > *Note (informative).* HC 5.4.3(4) and HC 5.4.3(4)(a) together keep every filtered view schema-valid, whoever sets the levels, and they mean every message type has a useful public view. An owner who wants a required field hidden hides the whole message below that level instead (`card.shares`).
5. `card.shares` gives each message type the lowest clearance that may read it: `public`, `internal` or `private` (never `never-share`). A caller below a stream's `card.shares` level gets `403 insufficient-clearance`. A caller at or above it gets the view its clearance allows.

So `"shares": { "pulse": "public" }` does not make the whole Pulse (health report) public. It means anyone may read the public view, which holds the four required fields `system`, `status`, `sequence` and `intervalSec` and, when present, the public optional fields `sleepSec`, `listening` and `physicalAI`.

### 4.4 Model egress

`card.valve.llmCeiling` is the highest level that may reach any model provider. Its default is `internal`.

**HC 5.4.4(1)** *[Advanced; upgrades HC 5.4.1(1)]* A system shall not send a model provider any field above `card.valve.llmCeiling` (test `P5-AI`).

**HC 5.4.4(2)** *[Advanced]* A system should send a model provider derived values (summaries, counts, trends) rather than raw samples (test `P5-AI`).

**HC 5.4.4(3)** *[Advanced; upgrades HC 5.4.4(1)]* A system shall send a model provider no field above `internal` while no consent for the purpose `model-provider` is granted (module `privacy`, HC 3.14(6) [Part 3, Section 14, rule 6]), whatever `llmCeiling` says, and shall refuse with `409 conflict` a request that sets `llmCeiling` to `private` while no such consent is granted (test `P5-AI`).

> *Note (informative).* So the ceiling is raised to `private` only when the affected person has agreed. For medical devices, [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md), Section 8, checks that agreement for each transfer, as a recorded consent naming the provider.

A speech, voice or vision service outside the system is a model provider. Audio, voice features and voiceprints: [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Section 6.2.

### 4.5 Receipts

**HC 5.4.5(4)** *[Advanced]* In the Connected and Full Feature Sets, a system shall produce a **Valve receipt** (a `heart.receipt` message), readable at `GET /heart/v1/receipts`, for every transfer that includes non-public data to a model provider, a HEART Gateway, a peer or a webhook subscriber (test `P5-RECEIPT`). Exception: the delivery of a `heart.receipt` message itself.

**HC 5.4.5(4)(a)** *[Advanced]* A receipt shall record the recipient, the purpose, the highest level sent, the byte count, a **salted commitment** to the exact payload and each transform applied, and shall hold paths and commitments, never the values sent (test `P5-RECEIPT`).

**HC 5.4.5(5)** *[Advanced; upgrades HC 5.4.5(4)]* A system shall also produce a receipt, with `blocked: true`, for a transfer the Valve blocked (test `P5-RECEIPT`).

**Salted commitments.** A plain hash of a short value can be reversed by guessing: anyone who can read the receipt could try every likely heart rate or temperature until one matches. So (test `SEC-09-RECEIPT-COMMITMENT`):

1. **HC 5.4.5(1)** *[Advanced; upgrades HC 5.4.5(4)]* For each transfer the system shall generate a fresh random salt of at least 32 bytes, and record in the receipt `contentSha256` as SHA-256 over the salt followed by the exact payload, with `commitment: "sha256-salted"` (test `SEC-09-RECEIPT-COMMITMENT`).
2. **HC 5.4.5(2)** *[Advanced; upgrades HC 5.4.5(4)]* The system shall not put the salt in the receipt (no test yet).
   - **HC 5.4.5(2)(a)** *[Advanced]* The system shall send the salt, base64url-encoded, to the recipient with the payload: in the `Heart-Receipt-Salt` response or request header over HTTP, in the `receiptSalt` field of the Reason request, or in the `heartreceiptsalt` envelope attribute on webhooks, MQTT and Gateway pushes (test `P5-RECEIPT`).
3. **HC 5.4.5(3)** *[Advanced; upgrades HC 5.4.5(4)]* A `hash` transform applied to a field shall use HMAC-SHA-256 with a secret key held only by the system, never a plain hash (no test yet).

> *Note (informative).* Receipts make a privacy claim checkable: an auditor obtains the salt and payload from the recipient and recomputes the commitment, while a reader of the receipt alone learns nothing about the value.
