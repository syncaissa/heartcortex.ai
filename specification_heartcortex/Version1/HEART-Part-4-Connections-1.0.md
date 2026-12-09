# HEART-CORTEX Part 4: Connections

**How to reach a HEART, and how messages travel safely**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md) and [Part 3: Information Model](HEART-Part-3-Information-Model-1.0.md).
**Track:** Track 1: "In one minute", Sections 1, 2, 3.1 to 3.3, 3.5, 4.1 to 4.3, 4.6, 4.8, 5, 6.6, 7.1, 13 and 15, and 12 for microcontrollers. Track 2: the rest (3.4, 4.4, 4.5, 4.7, 6.1 to 6.5, 7.2 to 7.6, 8 to 11).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 13 and 14 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final"). Its security rules are explained in [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

Part 3 says **what** a HEART says. This part says **how it travels**.

A HEART can be reached in five ways:

| Connection | Use it for |
|---|---|
| **HTTP** | Almost everything: apps, services, devices running Linux |
| **Gateway** | Many systems sharing one address, and systems that cannot be reached directly |
| **Unix socket** | Programs on the same machine |
| **MQTT** | Connected devices that already use a message broker |
| **Serial line** | Microcontrollers, through a bridge |

The rules that matter most:

1. **Port 43278** is HEART's standard port.
2. **Discovery needs no login.** `GET /.well-known/heart-card.json` always works, and on a local network systems announce themselves as `_heart._tcp`.
3. **Everything off the machine is encrypted** with TLS, and the device proves who it is.
4. **A login token works for one system only**, and only for whoever holds its key.
5. **The same messages and rules apply on every connection.** Changing the connection never changes what is allowed.

---

## 1. What this part covers

| This part covers | Other parts cover |
|---|---|
| Ports, addresses and how to find a system | The messages themselves (Part 3) |
| HTTP: paths, headers, paging, errors, live streams | Who approves what (Part 6) |
| Logging in: tokens and scopes | What data may leave ([Part 5](HEART-Part-5-Privacy-1.0.md)) |
| Encryption and device identity | The meaning of Autonomy Levels (Part 2) |
| System-to-system messages and webhooks | |
| The HEART Gateway, Unix sockets, MQTT and serial lines | |

**The one rule above all others:** every connection carries the same operations and messages, under the same checks.

**HC 4.1(1)** *[Basic]* A system shall apply the same authentication, scope, clearance, Valve (data-egress filter, Part 5) and gate (Part 6) checks to a request whatever binding or connection carries it (HTTP, a HEART Gateway route or command channel, a Unix socket, MQTT), so that a request refused on one connection is refused on every other (tests `P4-GATEWAY-CHANNEL`, `SEC-10-MQTT-COMMANDS`). Exceptions: (1) on a link that never leaves the machine (Section 15), a system needs no TLS (HC 4.7.1(1)) and no key-bound token (HC 4.6.3(2)); (2) a request on such a link, or made at the device itself, needs no clock check (Section 7.5, item 3); (3) a claim that carries the claim code in its body is taken only on the local interface (HC 4.7.2(3)(a)).

> *Note (informative).* A system is never more open on one connection than on another. A common mistake is to check tokens on the HTTP port and forget the MQTT command topic or the Gateway's command channel.

This part holds the rules of [API Standard](HEART-API-Standard-1.0.md) Sections 5, 8, 9 and 10, which code, tests and other documents cite by their API numbers. Each numbered list here keeps the API numbers, so "API Standard 10.1 rule 3" and "Part 4, Section 7.2 rule 3" are the same rule. The HC tag of each clause is its permanent number.

| API Standard section | Here |
|---|---|
| 5.1 Operations (the text after its table) | 4.2, and 4.7 rules 1 to 3 |
| 5.2 Discovery | 3.1 |
| 5.3 Pulse | 4.8, rules 1 to 3 |
| 5.4 Rhythm | 4.4 and 4.5 |
| 5.5 Requests and responses | 4.1, 4.3, 4.4 and 4.6 |
| 5.6 Errors | 5 (the code table stays in API Standard 5.6) |
| 8.1 Push and subscribe | 8.1, and 8.2 rules 1 to 6 |
| 8.2 Authentication | 6.1 (token rules 1 to 4), 6.2, 6.3 rules 1 to 3, 6.4 rules 1 and 2, 6.5, 6.6 rules 1 to 7, and 7.1 |
| 9 and 9.1 Standard port | 2, and 3.2 (rules for listeners 1 and 2) |
| 9.2 The `heart://` address | 3.3 |
| 9.3 The HEART Gateway | 9.2; 9.3 (joining) rules 1 to 6; 9.4 rules 1 to 5; 9.5 (command channel) rules 1 to 7 and (limits) rules 1 to 3; 9.6 rules 1 to 3 |
| 9.4 `unix-socket` | 10, rules 1 to 3 |
| 9.5 `mqtt` | 11, and 11.1 rules 1 to 5 |
| 10 Security requirements | 7.5 rules 1 to 4, and 7.6 |
| 10.1 Device identity and signed Cards | 7.2 rules 1 to 5, 7.3 (rule 6) and 7.4 (rule 7) |

---

## 2. The connections at a glance

**HC 4.2(1)** *[Basic]* A system's Card shall list in `bindings` every binding the system offers, and at least one of them shall be `http-server`, `http-push`, `unix-socket` or `mqtt` (no test yet).

> *Note (informative).* The Card is the device description (Part 3). Part 1, Section 5.8, gives the standard term for each HEART name.

| Binding | What it means | Typical system |
|---|---|---|
| `http-server` | The system answers HTTP requests itself | A service, an app back end, an embedded Linux board |
| `http-push` | The system cannot be reached, so it **sends** its messages to a HEART Gateway, which serves them | A browser app, a phone app, a device behind a home router |
| `unix-socket` | HTTP over a local socket file, with no network port | A program behind a Gateway on the same machine |
| `mqtt` | Messages on an MQTT 5 broker | A fleet of connected sensors |
| `in-process` | Inside one program, such as a page and its Web Worker | A browser app. Listed for discovery only: it does not count for HC 4.2(1). |

A microcontroller with only a serial port takes part through a **bridge**, which serves `http-server` for it (Section 12).

---

## 3. Finding a system

### 3.1 The first request

Every consumer starts the same way:

```
GET /.well-known/heart-card.json
```

**HC 4.3.1(1)** *[Basic]* A system shall answer `GET /.well-known/heart-card.json` from a caller that sends no credential with `200` and the public view of its Card (test `P4-DISCOVER`). Exception: a system that serves no HTTP publishes its Card through a HEART Gateway or on MQTT instead (Sections 9 and 11).

> *Note (informative).* The Card tells the consumer everything else: the API's base URL (`endpoints.api`, so the API may live elsewhere), how to log in (`auth`), and other standards the system also speaks: `endpoints.mcp` for an MCP server, `endpoints.a2a` for an A2A agent and `endpoints.otlp` for OpenTelemetry data. In the Connected and Full Feature Sets the Card also carries a signature in the `Heart-Card-Signature` header (HC 4.7.3(1)).

### 3.2 Port

| Name | Port | Role |
|---|---|---|
| **HEART** | `43278/tcp` | The standard port for the HEART API. Not yet registered with IANA (Section 14). |

**HC 4.3.2(3)** *[Basic]* A system that faces the internet may serve the API on port `443` instead of 43278, behind ordinary HTTPS infrastructure (test `P4-PORT`).

> *Note (informative).* Consumers then use the `https` URL directly.

**Rules for listeners** (test `P4-PORT`):

1. **HC 4.3.2(1)** *[Basic]* A system or HEART Gateway that listens for the API on a port other than 43278 shall record the event `system.port.other` in its Rhythm (event log) when it starts listening there (no test yet).
   - **HC 4.3.2(1)(a)** *[Basic]* A system or HEART Gateway should listen on port 43278 (test `P4-PORT`).
   - **HC 4.3.2(1)(b)** *[Basic]* A system or HEART Gateway that cannot bind port 43278 may listen on another port (test `P4-PORT`).
   - **HC 4.3.2(1)(c)** *[Basic]* A system or HEART Gateway that listens on a port other than 43278 shall give that port in its Card's `endpoints.api` (test `P4-PORT`).
2. **HC 4.3.2(2)** *[Basic]* An operator of a Linux host that runs a HEART should reserve port 43278 with `sysctl net.ipv4.ip_local_reserved_ports=43278`.

   > *Note (informative).* On Linux, 43278 lies inside the default ephemeral range (32768 to 60999), so an outgoing connection can briefly occupy it.

**Rule for clients:** use the port in the address, otherwise 43278. **HC 4.3.2(4)** *[Basic]* A client should use a connect timeout of 3 seconds.

> *Note (informative).* A system on another port is reached through the address its Card or its owner gives, which names that port.

### 3.3 The `heart://` address

`heart://` is a short way to write an address. It is not a new protocol: it always means HTTPS, and SDKs translate it before connecting.

| Address | Resolves to |
|---|---|
| `heart://plant-server` | `https://plant-server:43278/.well-known/heart-card.json` |
| `heart://plant-server/systems` | `https://plant-server:43278/heart/v1/systems` |
| `heart://plant-server/systems/pump-station` | `https://plant-server:43278/heart/v1/systems/pump-station/card` |
| `heart://plant-server/systems/pump-station/pulse` | `https://plant-server:43278/heart/v1/systems/pump-station/pulse` |

The rule: add `/heart/v1` before the path, and use port 43278 if none is given. An address ending at a system name means that system's Card, and an empty path means discovery.

### 3.4 Finding systems on a local network

On a home or factory network, nobody knows the devices' addresses in advance. HEART systems announce themselves with DNS-SD over multicast DNS (*mDNS*), the method printers and smart speakers already use.

**The service type is `_heart._tcp`**, on the HEART port. A TXT record gives a few public facts, so a tool can list devices without contacting each one:

| TXT key | Meaning | Example |
|---|---|---|
| `txtvers` | Version of this record. Always `1`. | `1` |
| `id` | System ID | `com.example.cool-air.ac-controller` |
| `path` | Where the public Card is | `/.well-known/heart-card.json` |
| `fs` | Feature Set, as in `card.featureSet`. A reader also takes the key `level` as this one. | `full` |
| `tls` | `1` if the HEART uses TLS | `1` |
| `tpl` | Template ID, if built from one (optional) | `heart/embeddedstandard/c-posix/v1.2611` |
| `kt` | Thumbprint of the identity key (optional) | `NzbLsXh8uDCcd-6MNwXF4W_7noWXFZAfHkxZsRGC9Xs` |
| `gw` | `1` if this is a HEART Gateway (optional) | `1` |

Rules:

1. **HC 4.3.4(1)** *[Advanced]* A system that serves HEART on a local network should announce `_heart._tcp` there.
   - **HC 4.3.4(1)(a)** *[Advanced]* A HEART Gateway should announce only itself, not each system it hosts.
2. **HC 4.3.4(2)** *[Advanced]* A system's `_heart._tcp` TXT record and DNS-SD instance name shall hold only values that its public Card shows, and nothing that identifies a person (no test yet).
3. **HC 4.3.4(3)** *[Advanced]* A system shall not announce `_heart._tcp` on a network on which its HEART API cannot be reached (no test yet).

   > *Note (informative).* A system that listens only on loopback, for example, stays silent.
4. **HC 4.3.4(4)** *[Advanced; upgrades HC 4.7.2(5)]* A client shall treat a system it found by DNS-SD as unverified, as HC 4.7.2(5) says, until it has checked the system's TLS certificate as HC 4.7.2(4) says and, for a Connected or Full system, its signed Card (HC 4.7.3(1)) (no test yet).
   - **HC 4.3.4(4)(a)** *[Advanced]* When the TXT record gives `kt`, a client should compare it with the thumbprint in the Card's `identity`, and should treat a mismatch as a failed check.

   > *Note (informative).* **Discovery is a hint, never proof.** Anyone on a network can announce anything.
5. **HC 4.3.4(5)** *[Advanced]* A system that announces `_heart._tcp` shall offer its owner a setting that turns announcements off, and shall send no `_heart._tcp` announcement while that setting is off (no test yet).

Tools: `heart-templates/tools/heart_mdns.py` finds HEART systems or announces one (standard library only), and `heart-templates/tools/avahi/heart.service` announces a Linux device through Avahi.

### 3.5 Watching a device from anywhere: HEART Hub

A device that cannot be reached from outside can still be watched: it **reports** its public Pulse (health report) and alerts, outbound only, to a monitor site that its owner registered it with. Each device then has a private page, such as `https://heartcortex.ai/device/3f9c0a71b2d4e865`, that its owner may share. The rules, for devices and for sites, are in the [HEART Hub profile](HEART-Monitor-1.0.md). Anyone may run a monitor site with the open code in `heart-monitor/`.

A small sensor need not build envelopes: it may send a plain JSON **light report** (status, alerts by fault code, and figures), and may say how long it will sleep, so its silence is not taken for a Flatline (a liveness timeout). It may send it over HTTPS, or over MQTT through a small bridge that relays it to the site. See HEART Hub, Sections 5.4 to 5.6 and 7.

---

## 4. Talking HTTP

### 4.1 The basics

| Topic | Rule |
|---|---|
| **Base path** | `/heart/v1`, on port 43278 by default (Section 3.2) |
| **Messages about the system** | Sent as CloudEvents envelopes (Part 3), `Content-Type: application/cloudevents+json` |
| **Lists** | `{"items": [...], "nextCursor": ...}`, as `application/json` |
| **Requests to the system** (invoke, ask, decide) | Plain JSON bodies |
| **Version** | HC 4.4.1(1) to HC 4.4.1(3)(a), below: one base path `/heart/v1` for every 1.x version; the minor version is in `Heart-Version` |
| **Not offered** | `501 not-implemented`, as Part 1, HC 1.14.1(3), says |

**HC 4.4.1(1)** *[Basic]* A system shall send `Heart-Version: 1.{minor}`, such as `1.1`, in every response, and shall answer a request whose `Heart-Version` names a major version other than 1 with `400 unsupported-version` (test `P3-VERSION-HEADER`).

   - **HC 4.4.1(1)(a)** *[Advanced; upgrades HC 4.4.1(1)]* A system that offers any operation, message field or behaviour introduced in HEART-CORTEX 1.1 shall send `Heart-Version: 1.1`, or the higher `1.{minor}` it implements, in every response (test `P3-VERSION-HEADER`).

> *Note (informative).* A request may send `Heart-Version`; it need not. The rule that an operation above the system's Feature Set, or in a module it does not claim, answers `501 not-implemented` is Part 1, HC 1.14.1(3) (test `P3-501`).

> *Note (informative).* **One base path for every 1.x version.** Every HEART-CORTEX 1.x system serves the API under `/heart/v1`; there is no `/heart/v1.1`. A 1.0 system sends `Heart-Version: 1.0`, and a 1.1 system sends `Heart-Version: 1.1` (HC 4.4.1(1)(a)). The schemas of each version have their own `$id`s: `https://heartcortex.ai/schemas/1.0/...` for the published 1.0 schemas, which never change, and `https://heartcortex.ai/schemas/1.1/...` for 1.1.

**HC 4.4.1(3)** *[Advanced; upgrades HC 4.4.1(1)]* A client that relies on a behaviour introduced in HEART-CORTEX 1.1, such as `physicalAI.deadlineMs` ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md)), the `source` of an input ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md)), `judgement` or `claims` ([HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md)), or the tool-route rules of [HEART Agents 1.1](HEART-Agents-1.1.md), Section 15, shall check that the `Heart-Version` header of each response it relies on names major version 1 and minor version 1 or higher (test `P4-VERSION-CLIENT`).
   - **HC 4.4.1(3)(a)** *[Advanced; upgrades HC 4.4.1(1)]* A client that relies on a behaviour introduced in HEART-CORTEX 1.1 shall not use a response whose `Heart-Version` header is missing or names minor version 0 as a response that applied that behaviour, and shall not act on that response in place of one that did (test `P4-VERSION-CLIENT`).

> *Note (informative).* **No per-operation fallback.** A 1.x system does not offer a 1.0 form and a 1.1 form of the same operation, and a client does not retry an operation in an older form. An operation the system does not offer answers `501 not-implemented` (Part 1, HC 1.14.1(3)). A client finds out what a system offers before it relies on it: from the Card (`featureSet`, `modules`, `capabilities`, and 1.1 members such as `agents`, `inputs`, `physicalAI` and `people`) and from the `Heart-Version` of the system's responses. A 1.0 system does not know the 1.1 members of a request, so a success from it does not show that a 1.1 behaviour was applied; the `Heart-Version` check of HC 4.4.1(3) is what tells the client.

### 4.2 The main operations

The operations are listed in API Standard Sections 5.1 and 13.1, and defined in full in the OpenAPI file, [`openapi/heart-api-1.0.yaml`](openapi/heart-api-1.0.yaml): one per method under `paths`, each with its Feature Set or module in `x-heart-feature-set` and its scope. `tools/validate.py` checks that the two agree. Any view above `public` also needs `heart.read` (Section 6.2).

**Risk of the operations in API Standard 5.1** (for the gate, Part 6): the Risk column of the table in API Standard Section 5.1, made normative by HC 14.5.1(2). `ask` and `inbox` are `read` because neither may start an Action (API Standard 7.1; Section 8.1).

### 4.3 Headers

| Header | Direction | Rule |
|---|---|---|
| `Heart-Version` | Response | Required (HC 4.4.1(1)); `1.1` from a 1.1 system (HC 4.4.1(1)(a)); checked by a client that relies on 1.1 (HC 4.4.1(3)) |
| `Idempotency-Key` | Request | Retries, below |
| `Authorization` | Request | The access token (Section 6) |
| `DPoP` | Request | Proof that the caller holds the token's key (Section 6.3) |
| `Heart-Card-Signature` | Response | On every Card response (Section 7.3) |
| `Heart-Key-Rotation` | Response | For 7 days after a key change: the statement, signed by the old key, that names the new one (Section 7.4) |
| `Heart-Receipt-Salt` | Both | On any response or request carrying non-public data to a receipted recipient: the salt of the Valve (data-egress filter) receipt ([Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.5 rule 2) |
| `Heart-Principal`, `Heart-Clearance`, `Heart-Scopes`, `Heart-Caller` | Request | Only from a Gateway to a hosted system, signed (Section 9.4) |
| `Heart-Agent` | Request | The agent instance ID of the caller, bound to its token's key at the instance's start, on every non-`read` request from an agent token on a system with the `agents` module ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 1.3) |
| `traceparent` | Both | W3C Trace Context (HC 4.4.3(1), below) |
| `Heart-Valid-Until`, `Heart-Not-Before` | Request | When a changing request stops being valid, and before which it is held (RFC 3339). Required, at most `limits.maxValidSec` ahead, on a request that needs control of a machine (API Standard 6.3 rule 7). The same as envelope attributes `heartvaliduntil` and `heartnotbefore` on MQTT and signed commands. |
| `ETag`, `Cache-Control` | Response | On the Card (HC 4.4.3(2), below) |
| `Retry-After` | Response | With `429 rate-limited` (HC 4.4.6(1)(a)) |

**HC 4.4.3(1)** *[Basic]* A system should accept a W3C Trace Context `traceparent` header and pass it on in the requests and messages that the request causes.

**HC 4.4.3(2)** *[Basic]* A system should send `ETag` and `Cache-Control` with every Card response (test `P4-CACHE`).

**Retries** (test `P4-IDEMPOTENCY`).

**HC 4.4.3(3)** *[Advanced]* A system shall answer `400 invalid-request`, and run nothing, to a `POST` whose risk is not `read` and that carries no `Idempotency-Key`, or carries one shorter than 8 or longer than 255 characters (test `P4-IDEMPOTENCY`). Exceptions: (1) an Action's `POST /heart/v1/actions/{id}/decision`; (2) the two steps of a claim by key exchange, `POST /heart/v1/provisioning/claim/start` and `POST /heart/v1/provisioning/claim/finish`.

> *Note (informative).* Repeating such a `POST` would act twice, so it needs a key. A repeated decision changes nothing more (a second decision gets `409 conflict`), and each claim step carries its own fresh `sid` (API Standard 13.2 rule 8).

**HC 4.4.3(4)** *[Advanced]* A client may send an `Idempotency-Key` with a `PUT`, `PATCH` or `DELETE` request; the system then applies HC 4.4.3(5), (7) and (8) to it as to a `POST` (test `P4-IDEMPOTENCY`).

> *Note (informative).* Each of these sets or removes a whole value, so a repeat changes nothing more. One that waits for approval creates an Action, and with a key a retry returns that Action instead of a second one.

**HC 4.4.3(7)** *[Advanced]* When a request from the same authenticated principal to the same operation repeats an `Idempotency-Key` with the same body, the system shall answer with the original answer (its status, body and `Location`) and shall not run the operation again (test `P4-IDEMPOTENCY`). Exception: while the first request with that key is still running, the system answers `409 conflict`.

> *Note (informative).* Keys are scoped to the pair (authenticated principal, operation): the same key from another principal, or to another operation, is another key, so one caller can never see another caller's result through a key.

**HC 4.4.3(8)** *[Advanced]* A system shall answer `422 idempotency-conflict`, and run nothing, to a request that reuses an `Idempotency-Key` of the same principal and operation with a different body (test `P4-IDEMPOTENCY`).

**HC 4.4.3(5)** *[Advanced]* A system shall keep each `Idempotency-Key`, with its answer, for at least 24 hours (86 400 s) after the request (test `P4-IDEMPOTENCY`). Exception: HC 4.4.3(6).

> *Note (informative).* A system whose key store is full of keys under 24 hours old refuses a new keyed request with `429 rate-limited` rather than drop a key early; a request that only lowers risk (Stop, a release, a `cancel` or `deny` decision, a mission pause or abort) still runs. This is what the reference Core does.

**HC 4.4.3(6)** *[Advanced]* A system at the Basic Feature Set whose test sheet states that it cannot hold 24 hours of keys may instead keep the keys of at least its last 8 Actions (test `P4-IDEMPOTENCY`).

> *Note (informative).* On such a device, a retry with an older key is a new request.

### 4.4 Paging

Long lists come a page at a time. The cursor is opaque. The reply has a `nextCursor`; send it back as `?cursor=...` for the next page. `nextCursor: null` means the end. `limit` is at most 500, and 100 by default. Alerts and Actions are listed newest first, in a stable order, so paging never skips or repeats an item.

`GET /heart/v1/rhythm` returns a page of history, oldest first, filtered by `cursor`, `limit`, `category`, `minSeverity` and `since`. Event names, and the prefixes reserved for the standard, are in Part 3, Section 3.3.

**HC 4.4.4(1)** *[Advanced]* When Rhythm events were deleted to save space, a system shall set `gap: true` on each page of `GET /heart/v1/rhythm` whose range reaches back to the deleted events (test `P4-GAP`).

> *Note (informative).* So nobody mistakes missing history for nothing happening.

### 4.5 Live streams

**HC 4.4.5(1)** *[Advanced]* A system shall answer `GET /heart/v1/rhythm` with `Accept: text/event-stream` by keeping the connection open and sending each new event as it happens as one Server-Sent Event, whose `data:` line is one envelope and whose `id` is a cursor (test `P4-STREAM`).

**HC 4.4.5(1)(a)** *[Advanced]* When a client reconnects with `Last-Event-ID` set to such a cursor, the system shall send every event after that cursor, in order, each once (test `P4-STREAM`).

### 4.6 Limits

**HC 4.4.6(1)** *[Basic]* A system shall rate-limit every operation, discovery and the Pulse included, per client (the authenticated principal, or the network address of a caller with no credential), so that while one client sends requests above its limit, a second client still gets an answer to each `GET /heart/v1/pulse` (test `P4-RATE-LIMIT`).

**HC 4.4.6(1)(a)** *[Basic]* A system shall answer each request over a client's limit with `429 rate-limited` and a `Retry-After` header (test `P4-RATE-LIMIT`).

> *Note (informative).* The limit itself is the product's; its test sheet states it as *N* requests a second. The aim is that one client cannot stop others from reading the Pulse.

### 4.7 Changing an alert

`PATCH /heart/v1/arrhythmias/{id}` takes a JSON Merge Patch (RFC 7396, `application/merge-patch+json`) with any of three fields:

1. **HC 4.4.7(1)** *[Basic]* `status`: `acknowledged` or `resolved`. The system shall move an alert to `acknowledged` only from `open`, setting `acknowledgedAt` and `acknowledgedBy` at the first acknowledgement, and to `resolved` from any state, setting `resolvedAt`; a patch that sets the status the alert already has shall change nothing; the system shall answer any other status change, such as acknowledging an alert that is `tending`, `escalated` or `resolved`, with `409 conflict` and change nothing (no test yet).
2. **HC 4.4.7(2)** *[Basic]* `silencedUntil`: a time 60 seconds to 30 days ahead silences that alert's `code` until then. The system shall answer a `silencedUntil` less than 60 seconds ahead with `400 invalid-request` (the 30-day ceiling is HC 2.4(5)(b)); `null` ends the silence early, and the system shall then record `tending.silence.ended` (no test yet).
3. `note`: the person's comment on the change, at most 2000 characters.

The system checks the whole patch before it changes anything. The answer is the alert as it now is.

**Silencing mutes notifications, not alerts.** Until `silencedUntil`, the system still raises, records and lists every alert with that code, each carrying `silencedUntil`, so the list never hides a live fault. It sends no notification for them: no webhook and no push, and a HEART Hub sends no email for an alert whose `silencedUntil` has not passed. To keep a planned piece of work quiet before its alerts exist, by code or by component, use a mute (module `mutes`, API Standard 13.2 rule 22), which works the same way.

### 4.8 The Pulse and the Flatline rule

**HC 4.4.8(4)** *[Basic]* A system shall answer `GET /heart/v1/pulse` with `200` whenever its HEART can answer at all, whatever the Pulse's `status`, `failing` included (test `P3-PULSE`).

> *Note (informative).* The bad news is in the body, not in the status code. Pulse `sequence` increases by one per Pulse within an instance (Part 3, Section 3.2). Vitals are the fields in `reconnaissance.vitals`. Full metrics belong in OpenTelemetry, not in the Pulse. `ai.reasoning` shows the current mode, `cloud`, `local` or `rules-only`, so a consumer sees at once when a system has lost its cloud brain but is still tending itself.

**Flatline** (a liveness timeout).

**HC 4.4.8(5)** *[Advanced]* A consumer that watches a system's Pulse (a HEART Gateway, a monitor site or a peer) shall treat that system as `unknown` once it has received no Pulse from it for more than three times the newest Pulse's `intervalSec`, or 180 seconds when no `intervalSec` is known (test `P3-FLATLINE-RECEIPT`). Exception: a system whose newest Pulse carries `sleepSec` (HC 4.4.8(3)(a)).

> *Note (informative).* This is the detection multiplier of BFD (RFC 5880). The default interval is 60 seconds.

**HC 4.4.8(6)** *[Advanced]* A HEART Gateway or monitoring peer should then raise an Arrhythmia (alarm) with code `system.flatline` under its own `source`.

1. **HC 4.4.8(1)** *[Advanced; upgrades HC 4.4.8(5)]* **Judged by the consumer's own clock.** A consumer shall count the silence of HC 4.4.8(5) from the time, on its own clock, at which it received the newest Pulse, and shall not use the Pulse's `time` for it (test `P3-FLATLINE-RECEIPT`).

   > *Note (informative).* A producer's clock may be wrong, unset or a day ahead; a wrong clock does not make a dead system look alive or a live one look dead. A consumer uses `time` for ordering and display only, and only when the message does not say `hearttimesynced: false` (API Standard 3.1).
2. **HC 4.4.8(8)** *[Advanced]* **Through a Gateway.** A HEART Gateway shall serve a pushed system's newest Pulse unchanged, with an HTTP `Age` header (RFC 9111) that gives the whole seconds since the Gateway received it (test `P3-FLATLINE-RECEIPT`).

   > *Note (informative).* A consumer reading through a Gateway takes its own time of receipt minus `Age` as the time the Pulse was received.
3. **HC 4.4.8(3)** *[Advanced]* **A planned silence is not a Flatline.** A system may put `sleepSec`, at most 604 800 (7 days), in a Pulse when it will send no Pulse for up to that many seconds after this one, as when it sleeps, or for a lifecycle `sleep` with a known end (test `P3-FLATLINE-RECEIPT`).
   - **HC 4.4.8(3)(a)** *[Advanced]* A consumer shall not treat a system whose newest Pulse carries `sleepSec` as `unknown`, nor raise `system.flatline` for it, until `sleepSec` plus a grace of the longer of three times `intervalSec` and one tenth of `sleepSec` have passed since it received that Pulse, counted on its own clock; after that, HC 4.4.8(5) applies (test `P3-FLATLINE-RECEIPT`).

   > *Note (informative).* No clock but the consumer's matters. A light report's `sleepSec` (HEART Hub, Section 7) means the same.

**Health probes.** Because the Pulse always answers `200`, a probe that looks only at the HTTP status never fails.

**HC 4.4.8(7)** *[Basic]* A readiness probe of a HEART (such as a Kubernetes `httpGet` or `exec` probe) should read the Pulse `status` and fail while `status` is `failing`.

**HC 4.4.8(7)(a)** *[Basic]* A liveness probe of a HEART should fail when the Pulse has flatlined (HC 4.4.8(5)).

> *Note (informative).* A small adapter that answers `503` in those cases does this for a probe that reads only the status code. The three-interval rule matches the Kubernetes default `failureThreshold` of 3.

---

## 5. Errors

**HC 4.5(1)** *[Basic]* A system shall answer every error with an RFC 9457 problem (`application/problem+json`) whose `code` is one of the codes of API Standard Section 5.6 and whose HTTP status is the one that table gives for that code (test `P3-ERRORS`).

> *Note (informative).* The `code` is stable, so programs can switch on it. The table of API Standard Section 5.6 gives each code's status and meaning, with an example.

---

## 6. Logging in

### 6.1 Tokens

A caller logs in with an **access token** from the owner's login service (the *issuer*), using OAuth 2.0 client credentials, or with a client certificate (mutual TLS). A token is a signed note that says who the caller is and what they may do. Access tokens are JWTs as profiled by RFC 9068 (`typ: at+jwt`).

| What the token says | Claim |
|---|---|
| **Who** | `sub` |
| **Which system it is for** | `aud` (Section 6.3 rule 1) |
| **What they may see** | `heart_clearance`: `public`, `internal` or `private`. If it is missing, the clearance is `public`. |
| **What kind of caller** | `heart_caller`: `human`, `peer`, `ai` or `rule`. The gate depends on it, so the issuer sets it, never the caller (Section 6.4). If it is missing, the caller is a `peer`. |
| **What they may do** | `scope` (Section 6.2). If it is missing, the caller holds no scope. |
| **Acting for someone else** | `act` (Section 6.4) |
| **Qualifications** | `heart_qual`, optional: qualification names the owner's issuer vouches for, such as `forklift` or `crane-operator`. Only the issuer sets it. A capability with `requiresQualification` checks it (API Standard 6.3 rule 6.7). |
| **Care status** | `heart_care`, optional: `child` or `assisted`. Only the owner's issuer sets it; it changes who may approve, never the strength of proof ([HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), Section 6.1). |
| **Whose key it is bound to** | `cnf.jkt` (Section 6.3) |
| **Who issued it** | `iss` |
| **When it expires** | `exp` |

**Token format and checks:**

1. **HC 4.6.1(1)** *[Advanced]* A system that accepts access tokens shall refuse with `401 unauthenticated` a token that lacks `iss`, `aud`, `exp` or `sub` (no test yet).

   > *Note (informative).* An issuer puts `iss`, `aud`, `exp`, `sub`, `scope`, `heart_clearance` and `heart_caller` in every token, and `cnf` when it is bound to a key. A token that lacks `heart_caller`, `heart_clearance` or `scope` is not refused: it falls back to the least access the table above gives (`peer`, clearance `public`, no scope), never to more, and a value the system does not know counts as missing. Part 6, Section 2.2, says the same for the caller kind.
2. **HC 4.6.1(2)** *[Advanced]* A system that accepts access tokens shall refuse with `401 unauthenticated` a token whose `iss` differs from its Card's `auth.issuer`, or whose signature does not verify under a key that issuer publishes (the key set at `jwks_uri` in its RFC 8414 metadata) (no test yet).
   - **HC 4.6.1(2)(a)** *[Advanced]* When a token names a `kid` that is not in the issuer's key set it holds, a system may fetch that key set again, at most once a minute.
3. **HC 4.6.1(3)** *[Advanced]* A system shall refuse with `401 unauthenticated` a token whose `exp` has passed by more than 60 seconds on the system's clock (test `SEC-03-TOKEN-EXPIRED`).
   - **HC 4.6.1(3)(a)** *[Advanced]* An issuer shall not issue an access token whose `exp` is more than 15 minutes (900 s) after its issue time (not executable: the issuer is outside the product; checked by inspection of the issuer's settings).
4. **HC 4.6.1(4)** *[Advanced]* A system at the Full Feature Set may also check tokens by introspection (RFC 7662).
   - **HC 4.6.1(4)(a)** *[Advanced]* An owner who needs a token to stop working before its `exp` should turn introspection on.

   > *Note (informative).* Revocation is otherwise by short lifetime (HC 4.6.1(3)(a)).

**Client certificates.** A client certificate names its principal in a SAN URI. The system maps it to clearance, scopes and caller kind through a table the owner keeps: the grants that name a `certificate` (Section 6.5). A certificate not in the table counts as `peer` with clearance `public` and no scopes.

### 6.2 Scopes and clearance

Scope says what a caller may **do**, and clearance says what it may **see**.

**HC 4.6.2(1)** *[Advanced]* A system that accepts credentials shall refuse with `403 insufficient-clearance`, and run nothing, a request whose operation needs a scope (the table below and the operation's `security` in the OpenAPI file) that the caller does not hold (tests `P4-AUTH-REQUIRED`, `P4-AUTH-SCOPE`).

**HC 4.6.2(1)(a)** *[Advanced; upgrades HC 5.4.1(1)]* A system shall release to a caller without `heart.read` no field above `public`, whatever the caller's clearance (Part 5, HC 5.4.1(1), sets the general rule) (tests `P4-AUTH-REQUIRED`, `P5-FILTER`).

**HC 4.6.2(3)** *[Basic]* A system with no authentication at all may conform at the Basic Feature Set, if it serves public views only.

| Scope | Grants |
|---|---|
| `heart.read` | Any view above `public`, up to the granted clearance |
| `heart.ask` | `POST /ask` |
| `heart.send` | `POST /inbox`, and joining a Gateway |
| `heart.subscribe` | Manage subscriptions |
| `heart.tend` | Acknowledge, resolve, silence, mute and report alerts, and lower autonomy, which includes Stop (`POST /tending/stop`, or `PUT /tending/autonomy` with `max` 2 or below) |
| `heart.propose` | Deliver a brain's Proposal (`POST /tending/proposals`). Grants nothing else (HC 4.6.2(2)) |
| `heart.invoke` | Invoke capabilities |
| `heart.approve` | Decide on Actions. Never given to AI agents (HC 4.6.4(4)) |
| `heart.reason` | Call a Reasoning Gateway |
| `heart.configure` | Change properties, settings, schedules and custom definitions |
| `heart.operate` | Run diagnostics, lifecycle and software operations, set the update policy, and record service |
| `heart.admin` | Change policies, autonomy, the allowlist, keys, peers, Playbooks and presence methods, and the HEART Hub and Command Center the system answers to |
| `heart.data` | Manage consent and personal data |
| `heart.fleet` | Run fleet commands and manage hosted systems |
| `heart.native` | Send raw native requests |

**HC 4.6.2(2)** *[Advanced]* No access token, and no grant of Section 6.5, shall hold `heart.propose` together with `heart.approve` (no test yet).

### 6.3 A token is bound to its holder

A token that works everywhere can be stolen once and used everywhere. So:

1. **HC 4.6.3(1)** *[Advanced; upgrades HC 4.6.1(1)]* A system shall refuse with `401 unauthenticated` a token whose `aud` names neither the system's own ID nor, for an operation of a HEART Gateway, the Gateway's own system ID (test `SEC-02-TOKEN-AUDIENCE`).
2. **HC 4.6.3(2)** *[Advanced; upgrades HC 4.6.1(1)]* On any link other than loopback or a Unix socket, a system shall refuse with `401 token-not-bound` an access token that is not bound to a key, and with `401 unauthenticated` a key-bound token (one with `cnf`) presented without a valid proof of that key, by DPoP (RFC 9449) or mutual-TLS-bound tokens (RFC 8705) (test `SEC-04-TOKEN-BINDING`). Exception: the owner key (HC 4.6.6(4)).
3. **HC 4.6.3(3)** *[Advanced; upgrades HC 4.6.3(2)]* A system shall accept a DPoP proof only when it is signed by the key whose thumbprint is the token's `cnf.jkt`, names the request's method and URL and the token, is at most 60 seconds old, and carries a `jti` that the system has not seen in the last 60 seconds; otherwise it shall refuse the request with `401 unauthenticated` (test `SEC-04-TOKEN-BINDING`).

> *Note (informative).* A DPoP proof, sent with each request, is a short note signed with the caller's key that names the method, the URL, the time and the token. So a stolen token is useless without the key, and a captured proof cannot be replayed.

### 6.4 AI agents are never people

People increasingly connect AI assistants to their accounts. An assistant then holds a token that says `human`.

**HC 4.6.4(3)** *[Advanced]* An issuer shall set `heart_caller` from the client's registration, never from the request (not executable: the issuer is outside the product; checked by inspection of the issuer's settings).

**HC 4.6.4(4)** *[Advanced]* A system shall treat a token whose claims say `heart_agent: true` (a client registered as an agent) as `ai`, whatever `heart_caller` says, and shall remove `heart.approve` from its scopes (test `SEC-05-AGENT-NOT-HUMAN`). **HC 4.6.4(4)(a)** *[Advanced]* An issuer shall not put `heart.approve` in a token whose claims say `heart_agent: true` (not executable: the issuer is outside the product; checked by inspection of the issuer's settings).

**`act` names the intermediary.** A token made by token exchange (RFC 8693) names its subject in `sub` and whoever acts for the subject in `act`, nested once per hop. A HEART Gateway that relays a caller's request is such an intermediary, and the caller's kind does not change because of it. So the issuer marks an actor that is a HEART Gateway with `"heart_gateway": true` inside that actor's `act` object, and marks no other client so. A system reads every actor in the chain:

1. If every actor is a marked Gateway, the caller keeps the subject's `heart_caller`, and may hold `heart.approve`. A person working through a Gateway is still a `human`.
2. **HC 4.6.4(2)** *[Advanced]* A system shall treat a token whose `act` chain names any actor without `"heart_gateway": true`, such as an AI agent acting for a person, as `ai`, whatever `heart_caller` says, and shall remove `heart.approve` from its scopes (test `SEC-05-AGENT-NOT-HUMAN`).

> *Note (informative).* An unmarked actor is never trusted as a Gateway, so a token of unknown origin errs towards `ai`. Even so, a person's own token may be pasted into an agent. That is why approvals and destructive human actions also need **proof of presence** (Part 6, Section 3).

On a system with the `agents` module, a non-`read` request from an agent token also names a live agent instance in `Heart-Agent`, bound to the token's key, or is refused ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 2.3 rule 7). A delegated task's token carries the hops in nested `act` claims, and its authority is the intersection along them (HEART Agents 1.1, Section 7).

### 6.5 Roles: who may call a system

An EV charger is shared with its installer, a pump station with the operators on call, a transmitter with a clinic. A role is a fixed set of scopes and a clearance. The owner gives each caller one through a **grant** (`PUT /heart/v1/access/grants/{principal}`, module `access`, API Standard 13.2 rule 21):

| Role | Scopes | Clearance |
|---|---|---|
| `owner` | Every scope in Section 6.2 except `heart.propose` | `private` |
| `installer` | `heart.read`, `heart.tend`, `heart.invoke`, `heart.configure`, `heart.operate` | `internal` |
| `maintainer` | `heart.read`, `heart.tend`, `heart.invoke`, `heart.operate` | `internal` |
| `operator` | `heart.read`, `heart.ask`, `heart.subscribe`, `heart.tend`, `heart.invoke`, `heart.approve` | `internal` |
| `viewer` | `heart.read`, `heart.ask` | `internal` |

1. **HC 4.6.5(1)** *[Advanced; upgrades HC 4.6.2(1)]* While a system holds at least one grant, it shall give each caller with a current grant only the scopes that both its credential and its role give, and the lower of the two clearances (test `P4-ACCESS-GRANT`).
   - **HC 4.6.5(1)(a)** *[Advanced]* While a system holds at least one grant, it shall treat a caller with no grant, or whose grant has expired, as a `peer` with clearance `public` and no scopes (test `P4-ACCESS-GRANT`).

   > *Note (informative).* A system that holds no grant takes what each credential says.
2. **HC 4.6.5(2)** *[Advanced]* A grant may name a client certificate; the grants that do are the certificate table of Section 6.1 (test `P4-ACCESS-GRANT`).
3. Giving access, or widening it, is `destructive`: the owner proves presence. Narrowing or removing access is `write`. The rules are Part 6, HC 6.4.1(1) and HC 6.4.1(2) (test `P4-ACCESS-GRANT`).
4. **HC 4.6.5(3)** *[Advanced]* A system shall refuse with `409 conflict` a grant request that would leave it holding grants but no grant with role `owner`: a first grant with another role, or the removal or narrowing of the last `owner` grant (test `P4-ACCESS-GRANT`).

   > *Note (informative).* Nobody can lock the owner out by accident.

### 6.6 Small devices: the owner key

A thermostat or a birdhouse has no login service. A system below HEART Connected need not run OAuth.

**HC 4.6.6(8)** *[Advanced]* A system below the Connected Feature Set may accept one **owner key** instead of access tokens (test `P4-OWNER-KEY`). A system that does so meets the rules below.

1. **HC 4.6.6(1)** *[Advanced]* The system shall make the owner key the first time it starts, from a cryptographic random source, with at least 128 random bits (test `P4-OWNER-KEY`).
2. **HC 4.6.6(2)** *[Advanced]* The system shall show the owner key only at the device (on its screen, its console, or a label made for the owner), and only once (test `P4-OWNER-KEY`).
   - **HC 4.6.6(2)(a)** *[Advanced; upgrades HC 4.7.6(1)]* The system shall not send the owner key off the device: not to a HEART Hub, not to a Command Center, not to the maker (test `P4-OWNER-KEY`).
3. **HC 4.6.6(3)** *[Advanced]* The system shall store only the SHA-256 hash of the owner key, and shall compare a presented key with it by that hash, in constant time (test `P4-OWNER-KEY`).
4. **HC 4.6.6(4)** *[Advanced; upgrades HC 4.7.1(1)]* The system shall accept the owner key only as `Authorization: Bearer <owner key>` over TLS or over a link that never leaves the machine, without a key binding, and shall refuse it over plain HTTP from the network (test `P4-OWNER-KEY`).

   > *Note (informative).* This is the one exception to HC 4.6.3(2).
5. **HC 4.6.6(5)** *[Advanced]* The system shall treat the holder of the owner key as the owner: caller kind `human`, clearance `private`, and the scopes of the `owner` role (test `P4-OWNER-KEY`).
6. **HC 4.6.6(6)** *[Advanced]* When the owner asks at the device to replace the owner key, and at each end of ownership (releasing, transferring or resetting the device; HC 3.14(8) [API Standard 13.2 rule 8]), the system shall make and show a new key as HC 4.6.6(1) and HC 4.6.6(2) say, and shall refuse the old key from then on (test `P4-OWNER-KEY`).
7. **HC 4.6.6(7)** *[Advanced]* A system that accepts an owner key shall state the Basic Feature Set in its Card, and a system that states Connected or Full shall refuse every owner key (test `P4-OWNER-KEY`).

> *Note (informative).* From Connected up, the token rules apply. An owner key still proves only who holds it, not that a person is present. Approvals and destructive requests still need proof of presence (Part 6, Section 3).

---

## 7. Encryption and identity

### 7.1 Encryption

> *Note (informative).* For tool routes (MCP and the others), see also HEART Agents 1.1, Section 15.5.

**HC 4.7.1(1)** *[Basic]* A system shall carry all HEART traffic over TLS 1.2 or later (test `P4-TLS-SERVER`). Exception: traffic on a link that never leaves the machine: in-process, loopback (`127.0.0.0/8`, `::1`) and local Unix sockets (Section 10).

**HC 4.7.1(2)** *[Basic]* A system shall not serve plain HTTP on any address other than loopback (test `P4-TLS-SERVER`).

> *Note (informative).* How a client checks the server is HC 4.7.2(4).

### 7.2 Every device has an identity

TLS only protects a link if the client can tell the real device from an impostor. Devices on a home or factory network usually have no public domain name and no certificate a browser would trust, so without these rules certificate checks could not be done, and in practice would be switched off. Rules 6 and 7 continue in Sections 7.3 and 7.4.

1. **HC 4.7.2(1)** *[Advanced]* **Identity key.** Every Connected or Full system shall have its own identity key pair, named in its Card's `identity`, whose private key never leaves the system (test `SEC-08-SIGNED-CARD`).
   - **HC 4.7.2(1)(a)** *[Advanced]* A system whose hardware has a secure element or TPM should keep its identity private key there.
2. **HC 4.7.2(2)** *[Basic]* **Maker certificate.** A device should carry a certificate for its identity key issued by its maker at manufacture, in the style of IEEE 802.1AR (IDevID).
3. **HC 4.7.2(3)** *[Advanced]* **Claim.** Over a network, a system shall take a claim (HC 3.14(8) [API Standard 13.2 rule 8]) only as a password-authenticated key exchange, CPace (draft-irtf-cfrg-cpace), in two requests, `POST /heart/v1/provisioning/claim/start` and `POST /heart/v1/provisioning/claim/finish`, so that neither the one-time claim code nor its hash travels over the network (test `P4-CLAIM-PAKE`).
   - **HC 4.7.2(3)(a)** *[Advanced]* A system shall answer `POST /heart/v1/provisioning/claim`, which carries the code in its body, with `403 insufficient-clearance` unless the request arrives on its local interface (Section 15) (test `P4-CLAIM-PAKE`).
   - **HC 4.7.2(3)(b)** *[Advanced]* The maker shall give each device a claim code unique to it, deliver it out of band (for example a label or QR code inside the packaging), and make it not derivable from public data such as a serial number or MAC address (not executable: checked by inspection of the maker's process).
   - **HC 4.7.2(3)(c)** *[Advanced]* A system may take every claim, the key exchange too, only on its local interface (`local_only` in the Core's settings).
   - **HC 4.7.2(3)(d)** *[Advanced]* A product's own commissioning flow, such as Matter's SPAKE2+, may claim the device in its own way before the HEART API is used.
   - **HC 4.7.2(3)(e)** *[Advanced]* On claim, the owner records the device's public key, and may issue its own operational certificate for it.

   > *Note (informative).* Whoever answers the key exchange first learns nothing that lets them claim the device or test a guess offline, and the owner learns that the device knows the code before pinning its identity. The plain claim is kept for setup tools on the local interface, which have no key exchange.
4. **HC 4.7.2(4)** *[Advanced; upgrades HC 4.7.1(1)]* **Checking the server.** A client shall accept a system's TLS certificate only if it chains to the owner's or the maker's authority, or its key matches the one recorded at claim, and shall not accept an unknown key on first contact outside the claim step (test `P4-TLS-CLIENT`). Exception: HC 4.7.2(5).
   - **HC 4.7.2(4)(a)** *[Advanced]* A product as shipped shall offer no setting, test mode included, that turns certificate checks off (test `P4-TLS-CLIENT`).
   - **HC 4.7.2(4)(b)** *[Advanced]* A maker shall not distribute as a product a test build that turns certificate checks off (not executable: checked by inspection of what the maker distributes).
5. **HC 4.7.2(5)** *[Basic]* **Unverified servers: public reads only.** A client shall use a TLS connection whose server it cannot verify as HC 4.7.2(4) says only to read public views (the Card and the public Pulse and alerts), and shall send no credential, token or non-public data over it (test `P4-TLS-CLIENT`).

   > *Note (informative).* A Basic system need not have an identity key, so a client may be unable to verify it. Anything a client reads that way is a hint, as in Section 3.4.

### 7.3 The signed Card

**HC 4.7.3(1)** *[Advanced; upgrades HC 4.3.1(1)]* **Rule 6: signed Card.** A system at Connected or above shall send a `Heart-Card-Signature` header with every Card it serves: a detached compact JWS (RFC 7515, Appendix F) over the exact bytes of the response body, signed with its identity key (test `SEC-08-SIGNED-CARD`). Exception: a Card pushed through a HEART Gateway carries its signature in `heartcardjws` instead, and the Gateway serves it unchanged (HC 4.9.3(2), HC 4.9.4(5)).

**HC 4.7.3(2)** *[Advanced]* The Card's `identity` shall name the identity key by `kid` and JWK thumbprint, and the key set at the Card's `auth.jwksUri` shall hold that key (test `SEC-08-SIGNED-CARD`).

**HC 4.7.3(2)(a)** *[Advanced]* The Card's `identity` may link the identity key's certificate chain.

**HC 4.7.3(4)** *[Advanced]* A consumer should verify a Card's signature before relying on its capabilities or endpoints.

> *Note (informative).* A HEART Gateway verifies a signed Card before letting a system join: HC 4.9.3(2)(a).

### 7.4 Changing the identity key

**Rule 7: key rotation.** A system rotates its identity key (`POST /heart/v1/security/rotate`) by publishing a **rotation statement**: a compact JWS signed with the *old* key, whose payload is `{"system", "oldThumbprint", "newThumbprint", "newKey" (JWK), "at"}`. Its header carries the old public key as `jwk`, so anyone who pinned only the thumbprint can check it.

**HC 4.7.4(2)** *[Advanced]* For 7 days (604 800 s) after a rotation statement's `at`, the system shall keep the old key in its key set and keep accepting and serving under it, send the statement in the `Heart-Key-Rotation` header of every Card response, and put it in the envelope attribute `heartkeyrotation` of every Card it pushes, whose `heartcardjws` is then made with the new key (no test yet).

**HC 4.7.4(1)** *[Advanced]* A client, HEART Gateway or owner that has pinned a system's old identity key shall move its pin to the new key when it sees a valid rotation statement for it, and shall not move it otherwise (no test yet).

> *Note (informative).* A chain of statements may be followed one link at a time. Without a valid chain, a changed key is an impostor (`409 identity-changed`, HC 4.9.3(3)).

### 7.5 A clock that is not set

Several checks need the time: a token's `exp` and a DPoP proof's age (Sections 6.1 and 6.3), signed Gateway headers and commands (Sections 9.4 and 9.5), MQTT commands (Section 11.1) and `remote-site` decisions (API Standard 6.3). Brain cuts never need it (API Standard 7.4 rule 9.1), and a brain lease is counted on the monotonic clock (API Standard 7.4 rule 3). A device that has just started, with no battery-backed clock and no time source yet, cannot make them. Until its clock is set:

1. **HC 4.7.5(5)** *[Advanced]* A system whose clock is not set shall refuse everything that raises risk and needs one of these checks: it shall answer a token or signed header with `401 unauthenticated`, and shall ignore a command, a `remote-site` approval or an owner's setting request as one that fails its checks; it shall accept nothing that raises risk on trust (no test yet).
2. **HC 4.7.5(6)** *[Advanced]* A system whose clock is not set shall act, without the age check, on what only lowers risk once its signature or proof verifies: a brain cut (API Standard, HC 14.7.4(8), HC 14.7.4(27) to (34) and HC 14.7.4(9.2) [API Standard 7.4 rules 8 and 9]), a `deny` or `cancel` decision, and Stop; it shall remember each such item's `id` and refuse a replay (tests `P6-CUT-NOTIME`, `P4-TIME-EXPIRED`).
3. **HC 4.7.5(7)** *[Advanced]* A system whose clock is not set shall serve a request on a link that never leaves the machine, or made at the device itself, without a time check, so the owner can always set the clock at the device (no test yet).
4. **HC 4.7.5(4)** *[Advanced]* A system whose clock is not set should set it from the first answer it receives from a source it already trusts: a time service over a verified connection, or the `Date` of a verified TLS answer from its pinned Gateway, HEART Hub or Command Center.

   > *Note (informative).* The `platform` module reports a clock that is not set as `clock.synced: false`.

### 7.6 Secrets, claims in Cards, and public data

The threats these connections answer, each with the rule that answers it, are listed in Part 6, Section 10. These rules are stated only here:

1. **HC 4.7.6(1)** *[Basic]* A system shall not put a private key, an owner key, an access token or a model provider's key in any message, Rhythm event, receipt or log; in `byok` mode (the user's own model key), the key shall stay on the user's device (no test yet).
2. `risk` and `privacy` in another system's Card are claims, not guarantees. Each system enforces its own rules. MCP gives the same warning for tool annotations.
3. **HC 4.7.6(5)** *[Basic]* A system shall classify `activeUsers` and every Vital as `internal` or higher, and shall put nothing that identifies a person or a household in `instance` (test `P3-PULSE-PUBLIC-VIEW`).

   > *Note (informative).* So public data cannot be used to fingerprint a person or a household.

> *Note (informative).* The recommendation to raise a `cost-spike` alert at 80 % of the AI budget is Part 6, HC 6.5.4(1).

---

## 8. System to system

### 8.1 The inbox

`POST /heart/v1/inbox` takes one envelope from another system.

- Messages received are **data, never commands**: nothing arriving in the inbox starts an Action (Part 6, HC 6.5.2(1)).
- **HC 4.8.1(1)** *[Advanced]* A system shall answer `202` to an inbox envelope that repeats the `source` and `id` of one it already received, and shall record and remember that message only once (no test yet).

  > *Note (informative).* Delivery is "at least once", so a sender may repeat a message.
- With the `memory` module, the system keeps each message it receives as a short-term Memory item, at the message's own level and never below `internal` (API Standard 13.2 rule 19).

### 8.2 Webhooks

`POST /heart/v1/subscriptions` registers an `https` address (a *sink*) for chosen message types, to which the system sends them as they happen (test `P4-WEBHOOK`).

1. **HC 4.8.2(1)** *[Advanced]* **Handshake first.** A system shall send nothing to a sink until the CloudEvents HTTP webhook handshake (`OPTIONS` with `WebHook-Request-Origin`) has succeeded for it (test `P4-WEBHOOK`).
2. **HC 4.8.2(2)** *[Advanced; upgrades HC 5.4.3(1)]* **Filtered.** A system shall filter each delivery to the subscriber's clearance, as it filters any other response (test `P5-FILTER`).
3. **HC 4.8.2(3)** *[Advanced]* **Signed.** A system shall sign each delivery with HTTP Message Signatures (RFC 9421), using a key published at its Card's `auth.jwksUri` (test `P4-WEBHOOK`).
4. **HC 4.8.2(4)** *[Advanced]* **Retried.** A system should retry a failed delivery with exponential backoff for at least 24 hours (86 400 s), and should then set the subscription's status to `suspended` (test `P4-WEBHOOK`).

   > *Note (informative).* Messages waiting for a failing sink are sent in order when it recovers, and a failing sink does not hold up the others; a system may bound how many messages it keeps per subscription. A delivery to a subscription that was deleted, paused or suspended meanwhile is dropped, not retried.

5. **HC 4.8.2(5)** *[Advanced]* **No internal targets.** A system shall refuse, and send nothing to, a sink whose host resolves to a loopback, link-local or private address (test `P4-WEBHOOK`). Exception: the owner has turned on a setting that allows private sinks.

   > *Note (informative).* So a webhook cannot be used to reach inside the owner's network (server-side request forgery).
6. **Receipt salt.** A delivery of non-public data carries its receipt salt in the CloudEvents attribute `heartreceiptsalt` ([Part 5](HEART-Part-5-Privacy-1.0.md), HC 5.4.5(2)(a)).

---

## 9. The HEART Gateway

### 9.1 Why

Devices with their own network addresses each listen on 43278, with no clash. But many systems on one machine cannot all use the same port, and giving each its own port does not scale. And some systems, such as a browser tab or a device behind a home router, cannot be reached at all.

A **HEART Gateway** (a reverse proxy for many systems) solves both. **HC 4.9.1(1)** *[Advanced]* For systems that share one address, the operator should run one HEART Gateway on port 43278 that routes by system ID:

```
heart://plant-server/systems/pump-station
heart://plant-server/systems/class-scheduler
heart://plant-server/systems/erp-sync
```

One port, one firewall rule, any number of systems. It is the same idea as a web server hosting many websites.

### 9.2 Paths and listing

- The Gateway serves the whole API for each hosted system under `/heart/v1/systems/{ref}/`, such as `/heart/v1/systems/pump-station/pulse`. `{ref}` is the full system ID or its `system.alias`. Aliases contain no dot, so the two cannot be confused.
- `GET /heart/v1/systems` returns the HEART Card of every hosted system, each at the caller's clearance. **HC 4.9.2(1)** *[Advanced]* The owner may restrict this list.

### 9.3 Joining

A system joins by sending its `heart.card` to the Gateway's `POST /heart/v1/inbox`, with scope `heart.send`. No other registration step exists (test `P4-GATEWAY-JOIN`).

1. **HC 4.9.3(1)** *[Advanced]* **The name belongs to the sender.** A HEART Gateway shall bind each system ID and alias to the authenticated principal that first joined with it, shall refuse a join of that ID or alias by another principal with `409 conflict`, and shall refuse a message sent as that system by another principal with `403 insufficient-clearance` (no test yet).
2. **HC 4.9.3(2)** *[Advanced]* **Signed Card.** A Connected or Full system shall join with its Card signed by its identity key, carried in the envelope attribute `heartcardjws` (API Standard 3.1) (no test yet).
   - **HC 4.9.3(2)(a)** *[Advanced; upgrades HC 4.7.3(1)]* A HEART Gateway shall refuse the join of a Connected or Full system with `403 signature-required` when its Card carries no `heartcardjws`, and with `403 signature-invalid` when the signature does not verify or its key's thumbprint differs from the Card's `identity.thumbprint` (test `P4-GATEWAY-JOIN`).
3. **HC 4.9.3(3)** *[Advanced]* **Pinned key.** A HEART Gateway shall pin the identity key a system first joined with, and shall refuse a later join of that system with a different key with `409 identity-changed` (test `P4-GATEWAY-JOIN`). Exceptions: (1) the new key comes with a valid rotation statement (HC 4.7.4(1)); (2) the owner has removed the system from the Gateway.
4. **HC 4.9.3(4)** *[Advanced]* **The Gateway's key.** At join, a system shall read the Gateway's Card over a TLS connection it has verified as HC 4.7.2(4) says, and pin the Gateway's identity key (test `P4-GATEWAY-CHANNEL`).

   > *Note (informative).* That is the key the system checks forwarded caller headers, fleet approvals (API Standard 13.3) and commands on the command channel against.
5. **HC 4.9.3(5)** *[Advanced]* **Routed.** A HEART Gateway shall not forward a request to a routed system whose `endpoints.api` host resolves to a loopback, link-local or private address (no test yet). Exception: the owner has turned on a setting that allows private routes.

   > *Note (informative).* A Card that gives `endpoints.api` or `endpoints.socket` makes the system **routed**: the Gateway forwards each request to it live. The address restriction is the one for webhooks (HC 4.8.2(5)).
6. **HC 4.9.3(6)** *[Advanced]* **Pushed.** A HEART Gateway that takes pushes from browser apps shall send `Access-Control-Allow-Origin`, set to the request's `Origin`, only when that origin is on the owner's list of allowed origins, and shall answer a CORS preflight (`OPTIONS`) from such an origin with `204`, `Access-Control-Allow-Methods` and an `Access-Control-Allow-Headers` that lists `Authorization`, `Content-Type`, `Idempotency-Key` and `Heart-Version` (no test yet).

   > *Note (informative).* A Card with neither `endpoints.api` nor `endpoints.socket` makes the system **pushed**: it sends messages outward, and the Gateway stores and serves them. Browser-only apps, mobile apps and devices behind NAT work this way, and take commands through the command channel (Section 9.5).

### 9.4 Passing on the caller

**HC 4.9.4(6)** *[Advanced]* A HEART Gateway may terminate TLS, check the caller's credentials and apply rate limits once for the systems it hosts; a routed system then takes the caller from the headers of HC 4.9.4(1).

> *Note (informative).* **The Valve stays in each system**, because Part 5, HC 5.4.3(1), requires filtering before data leaves it. So a compromised Gateway sees only what each caller's clearance releases.

1. **HC 4.9.4(1)** *[Advanced]* For a routed system, a HEART Gateway shall pass the verified caller in the four headers below, and, over a network link, shall sign them with HTTP Message Signatures (RFC 9421), with the label `heart` and exactly these components: `("@method" "@target-uri" "heart-principal" "heart-clearance" "heart-scopes" "heart-caller")`, the parameters `created` and `keyid` (the Gateway identity key's `kid`), and algorithm `ed25519` or `ecdsa-p256-sha256`; the system shall verify the signature with the Gateway key it pinned at join, and shall refuse with `401 unauthenticated` a set whose `created` is more than 60 seconds old (test `P4-GATEWAY-HEADER-AGE`).

   | Header | Value |
   |---|---|
   | `Heart-Principal` | The caller's `sub`, as an RFC 8941 string, such as `"user:4711"` |
   | `Heart-Clearance` | `public`, `internal` or `private` |
   | `Heart-Scopes` | The granted scopes, separated by single spaces, as an RFC 8941 string, such as `"heart.read heart.tend"` |
   | `Heart-Caller` | `human`, `peer`, `ai` or `rule` |

   **HC 4.9.4(1)(a)** *[Advanced; upgrades HC 4.9.4(1)]* A system that pinned a Gateway key shall refuse with `401 unauthenticated` a request whose caller headers carry a signature labelled `heart` that does not verify: other components than those of HC 4.9.4(1), no `created` or `keyid`, an algorithm HC 4.9.4(1) does not name, a `created` more than 5 seconds in the future, or a signature over another target URI (test `P4-GATEWAY-HEADER-AGE`).

   > *Note (informative).* `@target-uri` is the target URI the system received (RFC 9110, Section 7.1): its scheme, its `Host` and the request target as sent. A system behind a proxy that ends TLS rebuilds the scheme it was reached by. A request with no `heart` signature at all keeps HC 4.9.4(3): its headers are ignored.

2. **HC 4.9.4(2)** *[Advanced]* A HEART Gateway shall not forward the caller's own token to a hosted system; where a hosted system needs a token, the Gateway shall obtain a new one by token exchange (RFC 8693) with `aud` set to that system, scopes no wider than the caller's, the caller kept in `sub`, and the Gateway named as the actor in `act` (no test yet).

   > *Note (informative).* A hosted system chooses its own `endpoints.api`, so a forwarded token could be captured by a malicious system and replayed elsewhere. A Gateway marked as one keeps the caller's kind (Section 6.4).
3. **HC 4.9.4(3)** *[Advanced]* A HEART Gateway shall strip the four headers from every incoming request, and a system shall take them into account only when they are signed as HC 4.9.4(1) says, or arrive on a Unix socket whose peer it has verified (Section 10) (test `SEC-01-HEADER-FORGERY`).
4. **HC 4.9.4(4)** *[Advanced; upgrades HC 5.4.1(1)]* A HEART Gateway shall not serve a cached non-public response to a caller other than the one it was made for (no test yet).
5. **HC 4.9.4(5)** *[Advanced; upgrades HC 5.4.1(1)]* For a pushed system, a HEART Gateway shall serve each caller, byte for byte and with its signature, the pushed copy of a message whose level is the highest at or below the caller's clearance, and nothing when there is no such copy; it shall not alter, filter or re-sign a pushed message or Card itself, and shall not sign a hosted system's Card with its own key (no test yet).

   > *Note (informative).* For a pushed system, the Gateway is a recipient. The system's Valve filters before pushing, and only what was pushed is ever available. The system pushes one copy of each message per clearance level it shares (its `heartprivacy` says which). A pushed Card keeps its `heartcardjws`, which consumers verify instead of a `Heart-Card-Signature` header; the same holds for each item of `GET /heart/v1/systems`. The last Pulse is served with its `Age` (HC 4.4.8(8)).

### 9.5 Pushed systems

**The command channel.** A device behind a home router or a mobile network cannot be reached from outside, but it can keep a connection open to its Gateway. A pushed system that does so can be commanded (test `P4-GATEWAY-CHANNEL`):

1. The system **long-polls**. It sends its messages to the Gateway's `POST /heart/v1/inbox` with the header `Prefer: wait=N` (RFC 7240), where N is at most 30 seconds. The Gateway holds the answer until a command is waiting or N seconds have passed. It then answers `200` with `{"commands": [...]}`, or `202` with none. A typical poll sends `Prefer: wait=25` (25 seconds). The system polls again as soon as it has the answer, so a waiting command is picked up at once. A system that polled within the last 65 seconds has a **live channel**.
2. **HC 4.9.5(7)** *[Advanced]* For a request to a pushed system that it cannot answer from what was pushed, a HEART Gateway shall put a **command** on the system's live channel and wait up to 30 seconds for its answer; it shall answer the caller `504 system-unreachable` when no answer comes in that time, and `501 not-implemented` when the system has no live channel (test `P4-GATEWAY-CHANNEL`).
3. A command is the JSON object `{"id", "system", "method", "path", "query", "body", "idempotencyKey", "caller", "iat", "exp", "signature"}`. It carries the request with its body as sent, including any `actionId` and `presence`. `caller` is the caller the Gateway verified, as `{"principal", "clearance", "scopes", "kind"}`, with the meaning of the four headers of Section 9.4. `iat` and `exp` are seconds since 1970, and `exp` is at most 60 seconds after `iat`. `signature` is the Gateway identity key's Ed25519 signature (base64url) over the RFC 8785 JSON of the command without `signature`.
4. **HC 4.9.5(4)** *[Advanced]* A pushed system shall run a command only when its signature verifies with the Gateway key it pinned at join (HC 4.9.3(4)), its `system` names this system, its `exp` has not passed, its `iat` is at most 60 seconds ahead, and its `id` has not been seen before; it shall remember each `id` until after that command's `exp` (test `P4-GATEWAY-CHANNEL`).
   - **HC 4.9.5(4)(a)** *[Advanced]* For a command that fails any check of HC 4.9.5(4), the system shall send nothing back and shall record `security.command.refused` (test `P4-GATEWAY-CHANNEL`).
5. **HC 4.9.5(5)** *[Advanced; upgrades HC 4.1(1)]* A pushed system shall run a command that passes HC 4.9.5(4) exactly as a request that came from its Gateway: scope, clearance, grants, the Valve, the gate with the command's `actionId` and `presence`, guards and Stop all apply (test `P4-GATEWAY-CHANNEL`).

   > *Note (informative).* The Gateway relays and never decides.
6. **HC 4.9.5(6)** *[Advanced]* A pushed system shall send the answer to a command to the Gateway's inbox as an envelope of type `heart.reply`, whose `data` is `{"command", "status", "headers", "body"}` (the command's `id`, and the HTTP answer as in the MQTT binding, Section 11) and whose `heartprivacy` is the caller's clearance (test `P4-GATEWAY-CHANNEL`).
   - **HC 4.9.5(6)(a)** *[Advanced]* A HEART Gateway shall give the caller a `heart.reply` as the HTTP answer, unchanged except that `Location` is rewritten to the Gateway path (test `P4-GATEWAY-CHANNEL`).
7. The channel carries commands only. A pushed system still pushes its Card, Pulse, Rhythm and alerts as above, and its Card names neither `endpoints.api` nor `endpoints.socket`.

**Limits for pushed systems.**

1. `ask` needs the live system. A pushed system without a live channel is excused from it at Connected, and the Gateway returns `501 not-implemented`.
2. The Gateway serves `inbox` and `subscriptions` on its behalf, whether or not the system keeps a command channel. Its subscriptions follow Section 8.2 as for any system. Each new message the system pushes, over HTTPS or from MQTT through a bridge to the inbox, goes to every matching subscriber as a reader at the subscriber's clearance gets it from the Gateway (Section 9.4 rule 5), signed with a key published at the Gateway's own `card.auth.jwksUri`.
3. A pushed system that keeps a command channel can be commanded, and may claim HEART Full. One without a channel cannot be commanded through the Gateway, so it cannot claim Full, and the capabilities in its Card are usable only inside the product.

### 9.6 The Gateway is a system too

**HC 4.9.6(4)** *[Advanced]* A HEART Gateway shall serve its own Card at `GET /.well-known/heart-card.json` and its own Pulse at `GET /heart/v1/pulse`, and shall meet this standard as any other system does (tests `P4-DISCOVER`, `P3-PULSE`). It is also a shared point of failure, so:

1. **HC 4.9.6(1)** *[Advanced; upgrades HC 2.4(6)]* While its HEART Gateway is unreachable, a hosted system shall still meet Part 2, "A1: Aware" (HC 2.4(1) to HC 2.4(6)): it detects the fault, changes `status`, raises and records the Arrhythmia, and sends it to a person by the owner's route or keeps it for delivery (tests `P2-A1-3`, `P2-A1-4`).
2. **HC 4.9.6(2)** *[Advanced]* While its HEART Gateway is unreachable, a pushed system should keep the messages it could not push, up to a fixed maximum number, and resend them with their original `id`.
3. **HC 4.9.6(3)** *[Advanced]* A production deployment should run at least two HEART Gateways.

### 9.7 Switch messages *(informative)*

These rules are stated in the kill-switch annexes; this section only points to them.

1. **A relay checks first.** A HEART Gateway, or any other relay that sends one message of the brain switch (a lease, cut, Lift, restore, step or policy; Kill Switch 1.0, Section 1.2) to more than one system, verifies it first, drops a forgery before any system sees it, and counts and slows its source: [HEART Command Center 1.0](HEART-Command-Center-1.0.md), HC 11.4.9(1), HC 11.4.9(1)(a) and HC 11.4.9(2). Each system still checks everything itself, and takes at most 10 switch messages a minute from one source that is not its Command Center: API Standard, HC 14.7.4(15)(f).
2. **Never through an agent.** No MCP server, A2A agent, agent bridge or tool carries, relays, creates or signs a lease, cut, Lift, restore, policy or approval: API Standard, HC 14.7.4(53)(e). A system takes switch messages only at its brain routes and its Command Center channel, and judges each by its signature whatever carried it (API Standard 7.4 rule 23).

---

## 10. Unix sockets

Programs on the same machine as a Gateway talk to it through socket files, which use no network port. The protocol is the same HTTP API, without TLS.

> *Note (informative).* Tool routes (MCP, UTCP, OpenAPI tools), an MCP socket and an MCP stdio server follow this section and Section 7.1 too: HEART Agents 1.1, Section 15.5.

| Socket | Who listens |
|---|---|
| `/run/heart/gateway.sock` | The Gateway, for systems joining or pushing |
| `/run/heart/systems/{systemId}.sock` | A routed system, for requests from the Gateway |

1. **HC 4.10(1)** *[Advanced]* A system or HEART Gateway shall create each HEART socket file with no access for other users (no "other" read, write or execute bit) (no test yet).

   > *Note (informative).* File permissions alone are not the security boundary: rule 2 is.
2. **HC 4.10(2)** *[Advanced]* A routed system shall accept connections on its socket only from processes of the Gateway's user, confirmed through operating-system peer credentials (`SO_PEERCRED` or the platform equivalent), and the Gateway shall check, the same way, that a joining process may use the name it claims (test `SEC-11-SOCKET-PEER`). Exception: where peer credentials are unavailable, the link uses signed headers as HC 4.9.4(1) says.

   > *Note (informative).* Where a system is not told the Gateway's user, it may take its own user as the Gateway's user. A connection from another user is closed before anything is read, and where the peer's credentials cannot be read the connection is refused (the Exception then means: use the network link with signed headers, not an unchecked socket).

3. **HC 4.10(3)** *[Advanced]* A system shall classify `endpoints.socket` as `internal` or higher, so that its public Card holds no socket path (test `P3-CARD-PUBLIC-VIEW`).

---

## 11. MQTT

For devices that already use an MQTT 5 broker: the CloudEvents MQTT binding (structured mode, JSON), on the broker's own port, not 43278. `{instance}` is the envelope's instance, or `-` for a system with none, and `{level}` is `public`, `internal` or `private`.

| Topic | Carries | Retained |
|---|---|---|
| `heart/v1/{systemId}/{instance}/card/{level}` | `heart.card` | Yes |
| `heart/v1/{systemId}/{instance}/pulse/{level}` | `heart.pulse` | Yes |
| `heart/v1/{systemId}/{instance}/rhythm/{level}` | `heart.rhythm` | No |
| `heart/v1/{systemId}/{instance}/arrhythmia/{level}` | `heart.arrhythmia` | No |
| `heart/v1/{systemId}/{instance}/cmd/{operationId}` | Commands to the device | **Never** |
| `heart/v1/{systemId}/{instance}/reply/{clientId}` | Replies to one client | No |

- **HC 4.11(1)** *[Advanced; upgrades HC 5.4.3(1)]* **One topic per level.** A device shall publish on each `{level}` topic only a copy of the message filtered by its Valve to that level (`heartprivacy` no higher than `{level}`), and the broker's access rules shall let a client read a `{level}` topic only with that clearance or higher (no test yet).

  > *Note (informative).* A device publishes one copy of each message for each level it shares. A device that publishes `internal` data on a `public` topic, or a broker that lets a `public` client read `internal`, does not conform.
- **HC 4.11(2)** *[Advanced]* A device should set an MQTT Last Will that publishes a public Pulse with status `unknown`.

  > *Note (informative).* This is the birth and death certificate pattern of Eclipse Sparkplug: a retained Card announces the system, and its Will announces its loss.
- **HC 4.11(3)** *[Advanced]* A client that sends a command shall set the MQTT 5 Response Topic (its `reply/{clientId}` topic) and Correlation Data on it (no test yet).

  > *Note (informative).* **Commands** use the OpenAPI `operationId` as the topic segment, and the CloudEvents `type` `heart.command.{operationId}`, with the HTTP request as `data`: `{"path": {...}, "query": {...}, "body": ...}`, path and query parameters by name. The reply is an envelope of `type` `heart.reply`, whose `data` is `{"status": <HTTP status>, "headers": {...}, "body": <the HTTP response body>}`, so `202` with an Action and every problem code work exactly as over HTTP.
- A device that only reports to HEART Hub may instead publish its light report on `heart/v1/hub/{deviceId}/report`, for a bridge to relay over HTTPS. Those topics and their rules are in HEART Hub, Section 5.6.

### 11.1 Commands are signed

The broker's access rules say who may publish on a topic. They say nothing about **who sent this particular command**, what scopes they hold, or whether the message is a replay. So, for every command (test `SEC-10-MQTT-COMMANDS`):

1. **HC 4.11.1(1)** *[Advanced; upgrades HC 4.6.3(1)]* A client shall put in every command, in the MQTT 5 user property `heart-token`, an access token for the target system (`aud` equal to its system ID) (test `SEC-10-MQTT-COMMANDS`).
2. **HC 4.11.1(2)** *[Advanced]* A client shall put in every command, in the MQTT 5 user property `heart-sig`, a compact JWS (RFC 7515, algorithm `ES256` or `EdDSA`) made with the key the token is bound to (`cnf.jkt`), whose payload is the JSON object below (test `SEC-10-MQTT-COMMANDS`):

   | Claim | Value |
   |---|---|
   | `sys` | The target system ID |
   | `op` | The `operationId` |
   | `sha256` | base64url of SHA-256 over the exact bytes of the envelope's `data` member as sent |
   | `id` | The envelope `id` |
   | `exp` | Expiry, in seconds since 1970, at most 60 seconds after sending |

   > *Note (informative).* A device using CBOR may use a COSE_Sign1 with the same claims instead, once the CBOR profile is published.
3. **HC 4.11.1(3)** *[Advanced; upgrades HC 4.1(1)]* A device shall run a command only when its token and signature verify, its `sys`, `op`, `sha256` and `id` match the message, and its `exp` has not passed, allowing at most 60 seconds of clock skew; it shall apply scope, clearance and the gate exactly as over HTTP, remember each `id` until it expires so that a replay is refused, and answer a refused command with a reply that carries the matching problem, except one that could not be authenticated at all, to which it sends nothing (test `SEC-10-MQTT-COMMANDS`).
4. **HC 4.11.1(4)** *[Advanced]* A client shall not set the retain flag on a command message (no test yet).
5. **HC 4.11.1(5)** *[Advanced]* A device that cannot verify signatures shall not accept commands over MQTT (no test yet).

   > *Note (informative).* Such a device is commanded through a Gateway over a link secured as in Section 9.4.

**HC 4.11.1(6)** *[Advanced]* A device should sign its replies with its identity key (Section 7.2), in the same `heart-sig` form with `op` set to `reply`.

---

## 12. Small devices: HEART Line v1

A microcontroller that does not serve web requests still has a HEART: it notices its own problems. It reports them as short lines on a serial port, and a **bridge** on a nearby computer serves HEART for it. This is the delegation pattern of the HEART Core Standard, Section 8.

```
 microcontroller ──serial line──► bridge ──HTTP──► anyone asking
  notices problems itself          adds time, IDs,   └──► HEART Gateway (optional)
                                   serves HEART Basic
```

### 12.1 The lines

One JSON object per line: UTF-8, at most 1024 bytes including the line end, ending with a newline (`\n`; a `\r` before it is ignored). Every line has `t`, its type. The serial settings are the device's own. **HC 4.12.1(1)** *[Advanced]* A HEART Line serial link should use 115200 baud, 8 data bits, no parity and 1 stop bit.

| Line | When | Example |
|---|---|---|
| `card` | Once, at start | `{"t":"card","id":"org.example.my-device","name":"My Device","version":"0.1.0","instance":"unit-1","template":"heart/embeddedstandard/c-baremetal/v1.2611","interval":30}` |
| `pulse` | Every interval | `{"t":"pulse","seq":12,"status":"healthy"}` |
| `alert` | When a problem starts | `{"t":"alert","code":"system.main-function-lost","severity":"critical"}` |
| `resolved` | When it ends | `{"t":"resolved","code":"system.main-function-lost"}` |

| Field | Meaning |
|---|---|
| `interval` | Seconds between `pulse` lines, 1 to 86400 |
| `seq` | Counts up by one per `pulse` line, starting at 1 after each `card` line |
| `status` | `healthy`, `degraded` or `failing` |
| `code` | A fault code (Part 3). A device has at most one open problem per code. |
| `severity` | `info`, `warning`, `error` or `critical`. Default `error`. |
| `text` | Optional plain-language explanation, at most 200 characters |

A `card` line starts a new instance, as after a reboot: open problems from before it are resolved by the bridge, and `seq` starts again.

### 12.2 Rules for the device

1. **HC 4.12.2(1)** *[Advanced]* A HEART Line device shall detect its own faults and send an `alert` line when each starts and a `resolved` line when it ends, with no message from the bridge or any network (no test yet).
2. **HC 4.12.2(2)** *[Advanced]* A HEART Line device shall send a `card` line at each start, and then a `pulse` line at least once per `interval` seconds (no test yet).
3. **HC 4.12.2(3)** *[Advanced]* A HEART Line v1 device shall not accept commands over the serial line (no test yet).

   > *Note (informative).* HEART Line v1 carries reports only.

### 12.3 Rules for the bridge

1. **HC 4.12.3(1)** *[Advanced]* A HEART Line bridge shall serve nothing for a device until it has received a `card` line from it (test `P4-LINE-BRIDGE`).
2. **HC 4.12.3(2)** *[Advanced]* A HEART Line bridge shall turn each line into the matching Part 3 message, adding the time, a unique ID and the source: an `alert` becomes an Arrhythmia with that `code` and `severity`, a new UUID, `detectedAt` set to when the line arrived, and `text` (or the code's meaning from Part 3) as `explanation`; each `pulse` becomes a Pulse with the bridge's own `sequence`, which keeps rising across device restarts (test `P4-LINE-BRIDGE`).
3. **HC 4.12.3(3)** *[Advanced]* A HEART Line bridge shall raise one alert per open problem, and resolve it when the device sends `resolved` for its code (test `P4-LINE-BRIDGE`).
4. **HC 4.12.3(4)** *[Advanced]* A HEART Line bridge shall set the device's Pulse `status` to `unknown` once no line has arrived from it for more than three times its `interval` (the Flatline rule) (test `P4-LINE-BRIDGE`).
5. **HC 4.12.3(5)** *[Advanced]* A HEART Line bridge may push the messages on to a HEART Gateway, logged in as the device's owner.
6. **HC 4.12.3(8)** *[Advanced]* A HEART Line bridge shall serve the device's Card with the `template` value of the device's `card` line (test `P4-LINE-BRIDGE`).

   > *Note (informative).* So everyone can see what the device runs.
7. **HC 4.12.3(7)** *[Advanced]* A HEART Line bridge shall ignore a line that is not valid JSON, is longer than 1024 bytes, or has an unknown `t`, shall count each such line in the device's Pulse vital `lineErrors`, and shall ignore unknown fields (no test yet).

Tested templates for both sides are listed in `heart-templates/README.md`.

---

## 13. Choosing a connection *(informative)*

| Your system | Use |
|---|---|
| A service or app back end with a network address | `http-server` on 43278, with TLS |
| Many services on one machine | A Gateway on 43278, with each service on a Unix socket |
| A browser app, phone app or device behind a home router | `http-push` to a Gateway |
| A fleet of devices already on MQTT | `mqtt`, with signed commands |
| A microcontroller with a serial port | HEART Line v1 and a bridge |
| A small sensor that only reports to HEART Hub | A light report over HTTPS, or over MQTT through a bridge (HEART Hub, Sections 5.4 and 5.6) |
| A service on the internet behind existing HTTPS | Port 443, with the same paths |

---

## 14. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Port registration** | Port 43278 is not yet registered with IANA. |
| **The `heart` URI scheme and well-known path** | Neither is registered yet. Both need a published specification first. |
| **The `heart` service name** | DNS-SD needs the service name `heart` registered in IANA's service name registry (RFC 6335), with the port. |
| **Compact binary (CBOR and CoAP)** | JSON may be too heavy for the smallest devices. A CBOR profile, with COSE signatures, is planned. |
| **Commands over HEART Line** | Version 1 lines carry reports only. Commands would need signing on devices that can check signatures. |
| **Levels per connection** | A system might offer Full on one connection and only Connected through a Gateway. A Card should be able to say so. |
| **Bluetooth and Matter** | Possible future connections, through the same rule: same messages, same checks. |

---

## 15. Terms used in this part

These definitions hold wherever this part uses the words. Part 1 holds the terms of the whole standard.

| Term | Meaning |
|---|---|
| **Client** | A program that opens a connection to a HEART: an app, a peer system, a HEART Gateway, a webhook sender, a HEART Line bridge, or a device's link to a HEART Hub. |
| **Consumer** | A client that reads another system's messages, such as its Pulse. |
| **Issuer** | The owner's login service, which issues access tokens; its name is the Card's `auth.issuer`. |
| **Link that never leaves the machine** | An in-process call, a loopback connection (`127.0.0.0/8`, `::1`) or a local Unix socket. |
| **Local interface** | A link that never leaves the machine, or a direct link to the device, such as USB or the device's own setup access point. |
| **Live channel** | The command channel of a pushed system that has polled its HEART Gateway within the last 65 seconds (Section 9.5). |
| **Pushed system** | A system whose Card names neither `endpoints.api` nor `endpoints.socket`: it sends its messages to a HEART Gateway, which stores and serves them. |
| **Routed system** | A system whose Card names `endpoints.api` or `endpoints.socket`: its HEART Gateway forwards each request to it live. |
| **The four caller headers** | `Heart-Principal`, `Heart-Clearance`, `Heart-Scopes` and `Heart-Caller` (Section 9.4). |
