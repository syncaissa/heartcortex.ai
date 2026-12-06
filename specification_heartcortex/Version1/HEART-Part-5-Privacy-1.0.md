# HEART-CORTEX Part 5: Privacy (the Valve)

**What data may leave a HEART, and how it is proved**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md), Section 5.5, for the words used here.
**Track:** Track 1: all of it (the Valve, Sections 4.1 to 4.3). Track 2 adds receipts (Section 4.5). Track 3 adds model egress (Section 4.4).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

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

1. Every system, in every Feature Set, MUST meet Sections 4.1, 4.2 and 4.3.
2. A system that sends any data to a model provider MUST also meet Section 4.4.
3. A system at the Connected or Full Feature Set MUST also meet Section 4.5.
4. A system that offers module `privacy` MUST meet API Standard Section 13.2 rule 6. A system with a property marked `stream` MUST meet API Standard Section 13.2 rule 27.11 (test `P5-STREAM-PEOPLE`).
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

Every field has a privacy level. Every recipient has a **clearance**, which is the highest level it may receive. Model providers are recipients like any other. A recipient MUST receive no field above its clearance (tests `P5-FILTER`, `P5-NEVER`).

| Level | Who may receive it |
|---|---|
| `public` | Anyone, without authentication. |
| `internal` | Recipients in the owner's trust domain, or those granted `internal` clearance. |
| `private` | Named recipients granted `private` clearance for a stated purpose. Where it concerns a person, that person's consent is also needed. |
| `never-share` | Nobody. It never crosses the system boundary and never appears in a message. |

An unauthenticated caller has clearance `public`. No clearance reaches `never-share`, and the schema rejects it as a value of `heartprivacy`.

### 4.2 How a field gets its level

The Valve MUST resolve each field's level in this order (test `P5-UNCLASSIFIED`):

1. **Schema.** The `x-heart-privacy` annotation in the published schema.
2. **Inheritance.** A field with no annotation takes its parent's level.
3. **Card.** `valve.classifications` entries, written `<message>:<JSON Pointer>`, classify further fields. `<message>` is the message type without `heart.`, such as `rhythm:/data/fields/note`.
4. **Fail closed.** Any field that is still unclassified is `private`.

Steps 2 and 3 may raise a field's level. They MUST NOT lower it.

**`x-heart-privacy: dynamic`.** A schema may mark a field `dynamic` when its level differs per instance, such as a property's `value`. Its level is then the value of the sibling field `privacy` in the same object. If that sibling is missing or is not a privacy level, the field is `private` (fail closed). The sibling `privacy` field itself is classified normally.

### 4.3 Filtering rules

1. Filtering MUST happen inside the system, before data leaves it. This covers API responses, pushes, webhooks and model calls alike (tests `P5-FILTER`, `P5-NEVER`).
2. Fields above the recipient's clearance MUST be removed entirely, not nulled or blanked.
3. If anything was removed, the system MUST set `heartredacted: true` and recompute `heartprivacy`.
4. A required field MUST NOT be more sensitive than its parent. This keeps every filtered view schema-valid, and it means every message type has a useful public view.
5. `card.shares` gives each message type the lowest clearance that may read it: `public`, `internal` or `private` (never `never-share`). A caller below a stream's `card.shares` level gets `403 insufficient-clearance`. A caller at or above it gets the view its clearance allows.

So `"shares": { "pulse": "public" }` does not make the whole Pulse (health report) public. It means anyone may read the public view, which holds only `system`, `status`, `sequence` and `intervalSec`.

### 4.4 Model egress

`card.valve.llmCeiling` is the highest level that may reach any model provider. Its default is `internal`. A system MUST NOT send a model provider any field above it (test `P5-AI`). Systems SHOULD send summaries rather than raw data. A system MUST NOT raise the ceiling to `private` unless the affected person has agreed.

### 4.5 Receipts

In the Connected and Full Feature Sets, every transfer to a model provider, HEART Gateway or peer that includes non-public data MUST produce a **Valve receipt**, readable at `GET /heart/v1/receipts` (test `P5-RECEIPT`). A receipt records the recipient, purpose, highest level sent, byte count, a **salted commitment** to the exact payload and each transform applied. Receipts hold paths and commitments, never values. Blocked transfers MUST also produce one, with `blocked: true`.

**Salted commitments.** A plain hash of a short value can be reversed by guessing: anyone who can read the receipt could try every likely heart rate or temperature until one matches. So (test `SEC-09-RECEIPT-COMMITMENT`):

1. For each transfer the system MUST generate a fresh random salt of at least 32 bytes, and record `contentSha256` as SHA-256 over the salt followed by the exact payload, with `commitment: "sha256-salted"`.
2. The salt MUST be sent to the recipient with the payload (in the `Heart-Receipt-Salt` response or request header over HTTP, the `receiptSalt` field of the Reason request, or the `heartreceiptsalt` envelope attribute on webhooks, MQTT and Gateway pushes), base64url-encoded, and MUST NOT appear in the receipt.
3. A `hash` transform applied to a field MUST use HMAC-SHA-256 with a secret key held only by the system, never a plain hash.

Receipts make a privacy claim checkable: an auditor obtains the salt and payload from the recipient and recomputes the commitment, while a reader of the receipt alone learns nothing about the value.
