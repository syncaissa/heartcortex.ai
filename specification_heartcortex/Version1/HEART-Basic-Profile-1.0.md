# HEART Basic on One Page

**The smallest HEART: what a thermostat, a sensor or a pump controller serves**

**Track:** Track 1: all of it.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. It is a summary; the rules are in Parts 1 to 9 and the normative sections of the [API Standard](HEART-API-Standard-1.0.md), cited below. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

## What it is for

HEART Basic is for a product that notices when it stops doing its job and tells a person, with nothing changing it through HEART: a thermostat, a sensor, a pump controller beside its PLC. It is Feature Set `basic` at Autonomy Level A1; everything else is an optional module or a higher Feature Set.

## The operations

The OpenAPI file (`openapi/heart-api-1.0.yaml`) marks 7 of its 183 operations `x-heart-feature-set: basic`. A product that only reports needs the first four. The three Action operations are needed only when a module can create an Action; otherwise they, like every other operation and every operation of an unlisted module, answer `501 not-implemented` (API Standard, Sections 2 and 2.1).

| Operation | operationId | Needed when |
|---|---|---|
| `GET /.well-known/heart-card.json` | `discoverCard` | Always: the public Card |
| `GET /heart/v1/pulse` | `getPulse` | Always: the health report, `200` even when failing |
| `GET /heart/v1/arrhythmias` | `listArrhythmias` | Always: open and recent alarms |
| `GET /heart/v1/arrhythmias/{id}` | `getArrhythmia` | Always: one alarm |
| `GET /heart/v1/actions` | `listActions` | A module can create an Action |
| `GET /heart/v1/actions/{id}` | `getAction` | A module can create an Action |
| `POST /heart/v1/actions/{id}/decision` | `decideAction` | A module can create an Action |

## Messages, fault codes and health

- **Messages:** three of Part 3's seven: the **Card** (`featureSet: basic`, `autonomy.level: 1`), the **Pulse** (`status` of `healthy`, `degraded`, `failing` or `unknown`, a rising `sequence`, `intervalSec`, 60 seconds by default) and the **Arrhythmia** (`code`, `severity`, `status`, `detectedAt`, and a plain-language `explanation`). Errors use the problem format of Part 4, Section 5; every response carries `Heart-Version`.
- **Fault codes:** every Arrhythmia carries a code from Part 3, Section 5.4, a profile code or a reverse-DNS product code. Every HEART can detect `system.main-function-lost`.
- **Minimum Tending** (Part 2, "A1: Aware"): notice when the main job stops or degrades (see HC 2.4(1) to HC 2.4(6)), change the status, raise an alarm, explain it, and tell a person by the owner's route; all of it without internet or a cloud model, queuing the message until the network returns.
- **Flatline (lost heartbeat):** a watcher that has received no Pulse for three intervals treats the product as `unknown`, counting on its own clock, and a Gateway or monitor should raise `system.flatline` (see HC 4.4.8(5), HC 4.4.8(6)). A Pulse with `sleepSec` (up to 7 days) announces a planned silence.
- **The Valve:** every field has a privacy level; a caller without a login sees only `public` fields, and nothing `never-share` ever leaves (API Standard, Sections 4.1 to 4.3).
- **Safety:** HEART stays out of safety functions and control loops, and the product works normally with the HEART killed (Part 6, Section 9; test `P6-SURVIVE`).
- **Optional:** every module; HEART Hub reporting; HEART Line; an owner key; an identity key.

## Identity, security and transport

- TLS 1.2 or later on every network address; plain HTTP only within one machine (Part 4, Section 7.1).
- No login is required: a Basic product may serve public views only (API Standard, Section 8.2). It may instead use one **owner key**, made on the device, shown once at the device, kept only as a hash, and sent over TLS or within one machine (Part 4, Section 6.6).
- A Basic product need not have an identity key. A client that cannot verify the server reads only public views and sends no credential over that connection (Part 4, Section 7.2, rule 5).
- **Known open item:** read together, the last two points leave a Basic product with no identity key that the client has pinned able to take its owner key only within one machine, not across a LAN. A fix (an identity key pinned at claim, required at Basic) is proposed as a change; until it is decided, Part 4, Sections 6.6 and 7.2, apply as written.

**Transport today:** an HTTPS server, on port 43278 or the port its Card names (see HC 4.3.2(1)) (Part 4, Sections 3 to 5); the MQTT binding (Part 4, Section 11); HEART Line v1, one JSON line per event on a serial port with a bridge that serves HEART (Part 4, Section 12); and the [HEART Hub](HEART-Monitor-1.0.md) light report over HTTPS, or over MQTT through a bridge (HEART Hub, Sections 5.4 to 5.6). **Not yet:** CoAP, and a CBOR encoding with COSE signatures, are planned open items (Part 3, Section 13; Part 4, Section 14), with no date set.

## Resource numbers

Not yet measured on a microcontroller. The `c-baremetal` HEART Line template uses no heap, no stdio and no floating point, and a HEART Line line is at most 1024 bytes by rule (Part 4, Section 12.1), but no flash or RAM figure for a Basic build exists. The measured footprints of the reference Core are for a HEART Full runtime on Linux and do not describe a Basic device.

## Why not Matter, OPC UA or LwM2M?

**Matter** gives smart-home devices a shared model of device types and clusters, secure commissioning (PASE, on SPAKE2+), device attestation, multi-admin fabrics over Wi-Fi, Thread and Ethernet, and diagnostics clusters. A product may commission the Matter way first and then serve HEART (API Standard, Section 10.1, rule 3), and `matter` is a standard adapter name for custom commands (API Standard, Section 14). No HEART-to-Matter mapping is published yet (Part 1, Section 11.2).

**OPC UA** (IEC 62541) gives factory machines rich information models, companion specifications, certificate-based security, PubSub, and Alarms and Conditions, which HEART's alarms resemble. A HEART custom definition can call an OPC UA method today ([`examples/custom/opcua-plc-start_batch.json`](examples/custom/opcua-plc-start_batch.json)), and carrying Part 3 inside OPC UA as a companion specification is planned (Part 3, Section 12).

**LwM2M** (OMA SpecWorks) gives constrained devices CoAP transport, DTLS or OSCORE security, bootstrap, firmware update and queue mode for sleepy devices. HEART's primitives map onto its Discover, Read, Write, Execute and Observe (API Standard, Appendix A), and LwM2M is a planned carrier for Part 3 (Part 3, Section 12).

**What HEART adds** to each: the Autonomy Levels for AI; standard fault codes with Minimum Tending that works offline; an approval gate that needs a present person, never an AI; the Valve with Receipts; and the kill switch for an AI model. HEART is designed to sit beside these standards: a Card can point to them (Part 1, Section 11.2), and the mappings above are the bridges that exist today.

## Tests

The Part 9 tests for *HEART Basic · A1* are listed in [Track 1](HEART-Track-1.md), Section 6.
