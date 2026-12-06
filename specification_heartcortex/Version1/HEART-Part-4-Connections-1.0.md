# HEART-CORTEX Part 4: Connections

**How to reach a HEART, and how messages travel safely**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md) and [Part 3: Information Model](HEART-Part-3-Information-Model-1.0.md).
**Track:** Track 1: "In one minute", Sections 1, 2, 3.1 to 3.3, 3.5, 4.1 to 4.3, 4.6, 4.8, 5, 6.6, 7.1 and 13, and 12 for microcontrollers. Track 2: the rest (3.4, 4.4, 4.5, 4.7, 6.1 to 6.5, 7.2 to 7.6, 8 to 11).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 13 and 14 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final"). Its security rules are explained in [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md).
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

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
| HTTP: paths, headers, paging, errors, live streams | Who must approve what (Part 6) |
| Logging in: tokens and scopes | What data may leave ([Part 5](HEART-Part-5-Privacy-1.0.md)) |
| Encryption and device identity | The meaning of Autonomy Levels (Part 2) |
| System-to-system messages and webhooks | |
| The HEART Gateway, Unix sockets, MQTT and serial lines | |

**The one rule above all others:** every connection carries the same operations and messages, under the same checks. A system MUST NOT be more open on one connection than on another.

This part holds the rules of [API Standard](HEART-API-Standard-1.0.md) Sections 5, 8, 9 and 10, which code, tests and other documents cite by their API numbers. Each numbered list here keeps the API numbers, so "API Standard 10.1 rule 3" and "Part 4, Section 7.2 rule 3" are the same rule:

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

A system MUST offer at least one of `http-server`, `http-push`, `unix-socket` or `mqtt`, and list them in its Card's `bindings` (the Card is the device description, Part 3; Part 1, Section 5.8 gives the standard term for each HEART name).

| Binding | What it means | Typical system |
|---|---|---|
| `http-server` | The system answers HTTP requests itself | A service, an app back end, an embedded Linux board |
| `http-push` | The system cannot be reached, so it **sends** its messages to a HEART Gateway, which serves them | A browser app, a phone app, a device behind a home router |
| `unix-socket` | HTTP over a local socket file, with no network port | A program behind a Gateway on the same machine |
| `mqtt` | Messages on an MQTT 5 broker | A fleet of connected sensors |
| `in-process` | Inside one program, such as a page and its Web Worker | A browser app. Listed for discovery only: it does not meet the requirement above. |

A microcontroller with only a serial port takes part through a **bridge**, which serves `http-server` for it (Section 12).

---

## 3. Finding a system

### 3.1 The first request

Every consumer starts the same way:

```
GET /.well-known/heart-card.json
```

This MUST work **without logging in**, and MUST return the public view of the Card (test `P4-DISCOVER`). The Card then tells the consumer everything else: the API's base URL (`endpoints.api`, so the API may live elsewhere), how to log in (`auth`), and other standards the system also speaks: `endpoints.mcp` for an MCP server, `endpoints.a2a` for an A2A agent and `endpoints.otlp` for OpenTelemetry data. A system that cannot serve HTTP publishes its Card through a HEART Gateway or MQTT instead.

The Card MUST come with a signature, in the `Heart-Card-Signature` header (Section 7.3), in the Connected and Full Feature Sets.

### 3.2 Port

| Name | Port | Role |
|---|---|---|
| **HEART** | `43278/tcp` | The standard port for the HEART API. Not yet registered with IANA (Section 14). |

Systems that face the internet MAY serve the API on port `443` instead, behind ordinary HTTPS infrastructure. Consumers then use the `https` URL directly.

**Rules for listeners** (test `P4-PORT`):

1. A system or Gateway SHOULD listen on 43278. If it cannot bind that port, it MAY listen on another port. It MUST then give the real port in its Card's `endpoints.api`, and record `system.port.other` in the Rhythm (event log).
2. On Linux, 43278 lies inside the default ephemeral range (32768 to 60999), so an outgoing connection can briefly occupy it. Operators SHOULD reserve it with `sysctl net.ipv4.ip_local_reserved_ports=43278`.

**Rule for clients:** use the port in the address, otherwise 43278. A connect timeout of 3 seconds is RECOMMENDED. A system on another port is reached through the address its Card or its owner gives, which names that port.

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

1. A system that serves HEART on a local network SHOULD announce `_heart._tcp`. A Gateway announces itself, not each system it hosts.
2. The TXT record MUST contain **only** what the public Card already shows. It MUST NOT identify a person, and the instance name MUST NOT either.
3. A system MUST NOT announce a HEART that is not reachable on that network. For example, one that listens only on loopback must stay silent.
4. **Discovery is a hint, never proof.** Anyone on a network can announce anything. A client MUST still check the system's certificate and signed Card (Section 7) before trusting what it found. If `kt` is given, it SHOULD match the Card's identity, and a mismatch is a warning sign.
5. The system MUST offer its owner a setting that turns announcements off. With it off, the system sends no `_heart._tcp` announcement.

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
| **Version** | Every response MUST carry `Heart-Version: 1.{minor}`, such as `1.0`. A request MAY send it. A request for an unsupported major version gets `400 unsupported-version` (test `P3-VERSION-HEADER`). |
| **Not offered** | An operation above the system's Feature Set, or in a module it does not claim, MUST answer `501 not-implemented` (test `P3-501`) |

### 4.2 The main operations

The operations are listed in API Standard Sections 5.1 and 13.1, and defined in full in the OpenAPI file, [`openapi/heart-api-1.0.yaml`](openapi/heart-api-1.0.yaml): one per method under `paths`, each with its Feature Set or module in `x-heart-feature-set` and its scope. `tools/validate.py` checks that the two agree. Any view above `public` also needs `heart.read` (Section 6.2).

**Risk of the operations in API Standard 5.1** (for the gate, Part 6): `PATCH /arrhythmias/{id}`, `POST /arrhythmias` and `POST` or `DELETE /subscriptions` are `write`. `ask` and `inbox` are `read`, because neither may start an Action (API Standard 7.1; Section 8.1). `invoke` has the risk of the capability. `decision` is the gate itself and is not gated again. `reason` is `read`. Every other operation in that table changes nothing.

### 4.3 Headers

| Header | Direction | Rule |
|---|---|---|
| `Heart-Version` | Response | Required (Section 4.1) |
| `Idempotency-Key` | Request | Retries, below |
| `Authorization` | Request | The access token (Section 6) |
| `DPoP` | Request | Proof that the caller holds the token's key (Section 6.3) |
| `Heart-Card-Signature` | Response | On every Card response (Section 7.3) |
| `Heart-Key-Rotation` | Response | For 7 days after a key change: the statement, signed by the old key, that names the new one (Section 7.4) |
| `Heart-Receipt-Salt` | Both | On any response or request carrying non-public data to a receipted recipient: the salt of the Valve (data-egress filter) receipt ([Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.5 rule 2) |
| `Heart-Principal`, `Heart-Clearance`, `Heart-Scopes`, `Heart-Caller` | Request | Only from a Gateway to a hosted system, signed (Section 9.4) |
| `traceparent` | Both | W3C Trace Context. Systems SHOULD accept and pass it on. |
| `Heart-Valid-Until`, `Heart-Not-Before` | Request | When a changing request stops being valid, and before which it is held (RFC 3339). Required, at most `limits.maxValidSec` ahead, on a request that needs control of a machine (API Standard 6.3 rule 7). The same as envelope attributes `heartvaliduntil` and `heartnotbefore` on MQTT and signed commands. |
| `ETag`, `Cache-Control` | Response | The Card SHOULD carry them (test `P4-CACHE`) |
| `Retry-After` | Response | With `429 rate-limited` |

**Retries** (test `P4-IDEMPOTENCY`). Every `POST` whose risk is not `read` MUST carry an `Idempotency-Key` (8 to 255 characters), because repeating it would act twice. A missing key returns `400 invalid-request`. Two are exempt: an Action's `decision`, because a repeat changes nothing more (a second decision gets `409 conflict`), and the two steps of a claim by key exchange, because each carries its own fresh `sid` (API Standard 13.2 rule 8). A `PUT`, `PATCH` or `DELETE` MAY carry one, under the same rules. Each sets or removes a whole value, so a repeat changes nothing more; one that waits for approval creates an Action, and with a key a retry returns that Action instead of a second one. Keys are scoped to the pair (authenticated principal, operation), so one caller can never see another caller's result through a key. Repeating a key with the same body returns the original result and never runs the operation twice. The system MUST keep keys for at least 24 hours. A Basic device with too little memory for that MAY instead keep the keys of at least its last 8 Actions; a retry with an older key is then a new request. Reusing a key with a different body returns `422 idempotency-conflict`.

### 4.4 Paging

Long lists come a page at a time. The cursor is opaque. The reply has a `nextCursor`; send it back as `?cursor=...` for the next page. `nextCursor: null` means the end. `limit` is at most 500, and 100 by default. Alerts and Actions are listed newest first, in a stable order, so paging never skips or repeats an item.

`GET /heart/v1/rhythm` returns a page of history, oldest first, filtered by `cursor`, `limit`, `category`, `minSeverity` and `since`. If history was deleted to save space, the page MUST say `gap: true`, so nobody mistakes missing history for nothing happening (test `P4-GAP`). Event names, and the prefixes reserved for the standard, are in Part 3, Section 3.3.

### 4.5 Live streams

`GET /heart/v1/rhythm` with `Accept: text/event-stream` keeps the connection open and sends each new event as it happens (Server-Sent Events). Each `data:` line is one envelope, and each SSE `id` is a resumable cursor. After a disconnect, reconnect with `Last-Event-ID` and the stream continues where it stopped, with nothing lost (test `P4-STREAM`).

### 4.6 Limits

Every operation, discovery and the Pulse included, MUST be rate-limited per client, so that one client cannot stop others from reading the Pulse (test `P4-RATE-LIMIT`). Too many requests get `429 rate-limited` with `Retry-After`.

### 4.7 Changing an alert

`PATCH /heart/v1/arrhythmias/{id}` takes a JSON Merge Patch (RFC 7396, `application/merge-patch+json`) with any of three fields:

1. `status`: `acknowledged` or `resolved`. `acknowledged` is reached only from `open`, and the first acknowledgement sets `acknowledgedAt` and `acknowledgedBy`. `resolved` is reached from any state and sets `resolvedAt`. Setting the status an alert already has changes nothing. Any other change, such as acknowledging an alert that is `tending`, `escalated` or `resolved`, answers `409 conflict` and changes nothing.
2. `silencedUntil`: a time 60 seconds to 30 days ahead silences that alert's `code` until then. A time outside that range answers `400 invalid-request`. `null` ends the silence early, and the system records `tending.silence.ended`.
3. `note`: the person's comment on the change, at most 2000 characters.

The system checks the whole patch before it changes anything. The answer is the alert as it now is.

**Silencing mutes notifications, not alerts.** Until `silencedUntil`, the system still raises, records and lists every alert with that code, each carrying `silencedUntil`, so the list never hides a live fault. It sends no notification for them: no webhook and no push, and a HEART Hub sends no email for an alert whose `silencedUntil` has not passed. To keep a planned piece of work quiet before its alerts exist, by code or by component, use a mute (module `mutes`, API Standard 13.2 rule 22), which works the same way.

### 4.8 The Pulse and the Flatline rule

`GET /heart/v1/pulse` MUST return `200` whenever the HEART can respond, *even when the system is failing* (test `P3-PULSE`). The bad news is in the body, not in the status code. Pulse `sequence` increases by one per Pulse within an instance. Vitals are the fields in `reconnaissance.vitals`. Full metrics belong in OpenTelemetry, not in the Pulse. `ai.reasoning` shows the current mode, `cloud`, `local` or `rules-only`, so a consumer sees at once when a system has lost its cloud brain but is still tending itself.

**Flatline** (a liveness timeout). A consumer MUST treat a system as `unknown` when it has received no Pulse for three times `intervalSec`, the same rule as the detection multiplier of BFD (RFC 5880) (test `P3-FLATLINE-RECEIPT`). The default interval is 60 seconds. A HEART Gateway or monitoring peer SHOULD then raise an Arrhythmia (alarm) with code `system.flatline` under its own `source`.

1. **Judged by the consumer's own clock.** The time that counts is when the consumer received the newest Pulse, on its own clock, never the Pulse's `time`. A producer's clock may be wrong, unset or a day ahead, and a wrong clock MUST NOT make a dead system look alive or a live one look dead (test `P3-FLATLINE-RECEIPT`). A consumer uses `time` for ordering and display only, and only when the message does not say `hearttimesynced: false` (API Standard 3.1).
2. **Through a Gateway.** A Gateway serves a pushed system's last Pulse unchanged, with the HTTP `Age` header (RFC 9111): the seconds since the Gateway received it. A consumer reading through a Gateway takes its own time of receipt minus `Age`.
3. **A planned silence is not a Flatline.** A Pulse MAY carry `sleepSec`: the system may send no Pulse for up to that many seconds after this one, as when it sleeps, or for a lifecycle `sleep` with a known end. It is counted from when the consumer received the Pulse, so no clock but the consumer's matters, and it is at most 604800 (7 days). The system is asleep, not `unknown`, until `sleepSec` and a grace have passed: three times `intervalSec`, or a tenth of `sleepSec`, whichever is longer. A light report's `sleepSec` (HEART Hub, Section 7) means the same.

**Health probes.** Because the Pulse always answers `200`, a probe that looks only at the HTTP status never fails. A liveness or readiness probe, such as a Kubernetes `httpGet` or `exec` probe, SHOULD read the Pulse `status` instead: readiness fails while `status` is `failing`, and liveness fails when the Pulse has flatlined. A small adapter that answers `503` in those cases does this for a probe that reads only the status code. The three-interval rule matches the Kubernetes default `failureThreshold` of 3.

---

## 5. Errors

Every error MUST use RFC 9457 `application/problem+json`, with a stable `code` that programs can switch on (test `P3-ERRORS`). The codes, their HTTP statuses and their meanings, with an example, are the table of API Standard Section 5.6.

---

## 6. Logging in

### 6.1 Tokens

A caller logs in with an **access token** from the owner's login service, using OAuth 2.0 client credentials, or with a client certificate (mutual TLS). A token is a signed note that says who the caller is and what they may do. Access tokens are JWTs as profiled by RFC 9068 (`typ: at+jwt`).

| What the token says | Claim |
|---|---|
| **Who** | `sub` |
| **Which system it is for** | `aud` (Section 6.3 rule 1) |
| **What they may see** | `heart_clearance`: `public`, `internal` or `private` |
| **What kind of caller** | `heart_caller`: `human`, `peer`, `ai` or `rule`. The gate depends on it, so the issuer sets it, never the caller (Section 6.4). If it is missing, the caller is a `peer`. |
| **What they may do** | `scope` (Section 6.2) |
| **Acting for someone else** | `act` (Section 6.4) |
| **Qualifications** | `heart_qual`, optional: qualification names the owner's issuer vouches for, such as `forklift` or `crane-operator`. Only the issuer sets it. A capability with `requiresQualification` checks it (API Standard 6.3 rule 6.7). |
| **Whose key it is bound to** | `cnf.jkt` (Section 6.3) |
| **Who issued it** | `iss` |
| **When it expires** | `exp` |

**Token format and checks:**

1. A token MUST carry `iss`, `aud`, `exp`, `sub`, `scope`, `heart_clearance` and `heart_caller`, and `cnf` when it is bound to a key. A system MUST reject a token missing any of them with `401 unauthenticated`.
2. A system MUST accept tokens only from the issuer named in `card.auth.issuer` (`iss` equal to it), and MUST verify the signature with that issuer's published keys (`jwks_uri` from its RFC 8414 metadata), re-fetching them at most once a minute when a token names an unknown `kid`.
3. A system MUST reject a token whose `exp` has passed, allowing at most 60 seconds of clock skew (test `SEC-03-TOKEN-EXPIRED`). Issuers MUST NOT issue tokens that live longer than 15 minutes.
4. Revocation is by short lifetime. At Full, a system MAY also check tokens by introspection (RFC 7662), and an owner who needs immediate revocation SHOULD turn that on.

**Client certificates.** A client certificate names its principal in a SAN URI. The system maps it to clearance, scopes and caller kind through a table the owner keeps: the grants that name a `certificate` (Section 6.5). A certificate not in the table counts as `peer` with clearance `public` and no scopes.

### 6.2 Scopes and clearance

Scope says what a caller may **do**, and clearance says what it may **see**. A system MUST check both on every request (tests `P4-AUTH-REQUIRED`, `P4-AUTH-SCOPE`). A caller without `heart.read` gets the public view, whatever its clearance. A system with no authentication at all may conform at Basic, serving public views only.

| Scope | Grants |
|---|---|
| `heart.read` | Any view above `public`, up to the granted clearance |
| `heart.ask` | `POST /ask` |
| `heart.send` | `POST /inbox`, and joining a Gateway |
| `heart.subscribe` | Manage subscriptions |
| `heart.tend` | Acknowledge, resolve, silence, mute and report alerts, and lower autonomy, which includes Stop (`POST /tending/stop`, or `PUT /tending/autonomy` with `max` 2 or below) |
| `heart.propose` | Deliver a brain's Proposal (`POST /tending/proposals`). Grants nothing else, and MUST NOT be combined with `heart.approve` |
| `heart.invoke` | Invoke capabilities |
| `heart.approve` | Decide on Actions. Never given to AI agents (Section 6.4) |
| `heart.reason` | Call a Reasoning Gateway |
| `heart.configure` | Change properties, settings, schedules and custom definitions |
| `heart.operate` | Run diagnostics, lifecycle and software operations, set the update policy, and record service |
| `heart.admin` | Change policies, autonomy, the allowlist, keys, peers, Playbooks and presence methods, and the HEART Hub and Command Center the system answers to |
| `heart.data` | Manage consent and personal data |
| `heart.fleet` | Run fleet commands and manage hosted systems |
| `heart.native` | Send raw native requests |

### 6.3 A token is bound to its holder

A token that works everywhere can be stolen once and used everywhere. So:

1. Every access token MUST carry an `aud` claim naming the system ID it is for, or the Gateway's own system ID for Gateway operations. A system MUST reject a token whose `aud` does not name it (test `SEC-02-TOKEN-AUDIENCE`).
2. Outside a loopback or Unix-socket link, tokens MUST be sender-constrained: bound to a key the caller holds, using DPoP (RFC 9449) or mutual-TLS-bound tokens (RFC 8705). An unbound token from the network gets `401 token-not-bound`. A system MUST reject a bound token presented without proof of the key (test `SEC-04-TOKEN-BINDING`).
3. A DPoP proof, sent with each request, is a short note signed with the caller's key that names the method, the URL, the time and the token. It MUST be checked as RFC 9449 says: its key matches `cnf.jkt`, it is at most 60 seconds old, and its `jti` has not been seen within that time (test `SEC-04-TOKEN-BINDING`).

So a stolen token is useless without the key, and a captured proof cannot be replayed.

### 6.4 AI agents are never people

People increasingly connect AI assistants to their accounts. An assistant then holds a token that says `human`. So an issuer MUST set `heart_caller` from the registered client, never from the request. A token issued to a client registered as an agent (`heart_agent: true`) MUST be treated as `ai` whatever `heart_caller` says, and MUST NOT carry `heart.approve` (test `SEC-05-AGENT-NOT-HUMAN`).

**`act` names the intermediary.** A token made by token exchange (RFC 8693) names its subject in `sub` and whoever acts for the subject in `act`, nested once per hop. A HEART Gateway that relays a caller's request is such an intermediary, and the caller's kind does not change because of it. So the issuer marks an actor that is a HEART Gateway with `"heart_gateway": true` inside that actor's `act` object, and marks no other client so. A system reads every actor in the chain:

1. If every actor is a marked Gateway, the caller keeps the subject's `heart_caller`, and may hold `heart.approve`. A person working through a Gateway is still a `human`.
2. If any actor is not a marked Gateway, such as an AI agent acting for a person, the caller MUST be treated as `ai` whatever `heart_caller` says, and `heart.approve` is removed (test `SEC-05-AGENT-NOT-HUMAN`).

An unmarked actor is never trusted as a Gateway, so a token of unknown origin errs towards `ai`. Even so, a person's own token may be pasted into an agent. That is why approvals and destructive human actions also need **proof of presence** (Part 6, Section 3).

### 6.5 Roles: who may call a system

An EV charger is shared with its installer, a pump station with the operators on call, a transmitter with a clinic. A role is a fixed set of scopes and a clearance. The owner gives each caller one through a **grant** (`PUT /heart/v1/access/grants/{principal}`, module `access`, API Standard 13.2 rule 21):

| Role | Scopes | Clearance |
|---|---|---|
| `owner` | Every scope in Section 6.2 except `heart.propose` | `private` |
| `installer` | `heart.read`, `heart.tend`, `heart.invoke`, `heart.configure`, `heart.operate` | `internal` |
| `maintainer` | `heart.read`, `heart.tend`, `heart.invoke`, `heart.operate` | `internal` |
| `operator` | `heart.read`, `heart.ask`, `heart.subscribe`, `heart.tend`, `heart.invoke`, `heart.approve` | `internal` |
| `viewer` | `heart.read`, `heart.ask` | `internal` |

1. While a system holds any grant, every caller is held to its own: its scopes are those its credential gives and its role allows, and its clearance is the lower of the two. A caller with no grant, or whose grant has expired, counts as a `peer` with clearance `public` and no scopes. A system that holds no grant takes what each credential says (test `P4-ACCESS-GRANT`).
2. A grant may name a client certificate. The grants are then the certificate table of Section 6.1.
3. Giving access, or widening it, is `destructive`: the owner proves presence (Part 6, Section 4.1). Narrowing or removing access is `write`.
4. The first grant gives the `owner` role, and the last owner grant cannot be removed. Nobody can lock the owner out by accident.

### 6.6 Small devices: the owner key

A thermostat or a birdhouse has no login service. A system below HEART Connected need not run OAuth. It MAY instead use one **owner key** (test `P4-OWNER-KEY`):

1. The system makes the owner key the first time it starts, from a cryptographic random source, with at least 128 random bits.
2. It shows the key once, and only at the device: on its screen, its console, or a label made for the owner. It MUST NOT send it anywhere: not to a HEART Hub, not to a Command Center, not to the maker.
3. It keeps only a hash of the key (SHA-256), and compares a presented key by that hash, in constant time.
4. A caller sends the key as `Authorization: Bearer <owner key>`, over TLS or a link that never leaves one machine. The key is accepted without a key binding: this is the one exception to Section 6.3 rule 2.
5. The key's holder is the owner: caller kind `human`, clearance `private`, and the scopes of the `owner` role.
6. The owner can replace the key at the device, as it was shown. The system makes a new key, shows it once, and the old key stops working at once. An end of ownership (releasing, transferring or resetting the device; API Standard 13.2 rule 8) replaces it the same way.
7. A system with an owner key MUST NOT claim HEART Connected or above. From Connected up, the token rules apply, and the owner key is never accepted.

An owner key still proves only who holds it, not that a person is present. Approvals and destructive requests still need proof of presence (Part 6, Section 3).

---

## 7. Encryption and identity

### 7.1 Encryption

All traffic MUST use TLS 1.2 or later, except traffic that never leaves one machine: in-process, loopback (`127.0.0.0/8`, `::1`) and local Unix sockets (Section 10). A system MUST refuse to serve plain HTTP on any other address (test `P4-TLS-SERVER`). How a client checks the server is Section 7.2 rule 4.

### 7.2 Every device has an identity

TLS only protects a link if the client can tell the real device from an impostor. Devices on a home or factory network usually have no public domain name and no certificate a browser would trust, so without these rules certificate checks could not be done, and in practice would be switched off. Rules 6 and 7 continue in Sections 7.3 and 7.4.

1. **Identity key.** Every Connected or Full system MUST have its own key pair. The private key MUST never leave the system, and SHOULD be kept in a secure element or TPM where the hardware has one.
2. **Maker certificate.** A device SHOULD carry a certificate for that key issued by its maker at manufacture, in the style of IEEE 802.1AR (IDevID).
3. **Claim.** The one-time claim code (API Standard 13.2 rule 8) MUST be unique to each device, delivered out of band (for example a label or QR code inside the packaging), and MUST NOT be derivable from public data such as a serial number or MAC address. The code MUST NOT travel over a network. Over a network, a claim is a password-authenticated key exchange: CPace (draft-irtf-cfrg-cpace), in two requests, `POST /heart/v1/provisioning/claim/start` and `/claim/finish`. Whoever answers first learns nothing that lets them claim the device or test a guess offline, and the owner learns that the device knows the code before pinning its identity. `POST /heart/v1/provisioning/claim`, which sends the code in its body, is accepted only through the system's local interface: a link that never leaves the machine (loopback, the Unix socket), or a direct link to the device such as USB or its own setup access point. From anywhere else it is refused with `403 insufficient-clearance`. It is kept for setup tools on such a link, which have no key exchange. A product's own commissioning flow MAY claim in its own way first, such as Matter's SPAKE2+, before the HEART API is used. A system MAY hold every claim, the key exchange too, to its local interface (`local_only` in the Core's settings). On claim, the owner records the device's public key, and MAY issue its own operational certificate for it (test `P4-CLAIM-PAKE`).
4. **Checking the server.** A client MUST accept a system's TLS certificate only if it chains to the owner's or the maker's authority, or its key matches the one recorded at claim (test `P4-TLS-CLIENT`). Accepting an unknown key on first contact ("trust on first use") is not allowed outside the claim step. Products as shipped MUST NOT offer any setting, test mode included, that turns certificate checks off. Test builds that do so MUST NOT be distributed as products.
5. **Unverified servers: public reads only.** A Basic system need not have an identity key, so a client may be unable to verify it. A client MAY use a TLS connection it cannot verify only to read public views (the Card and the public Pulse and alerts), and MUST NOT send any credential, token or non-public data over it. Anything it reads that way is a hint, as in Section 3.4.

### 7.3 The signed Card

**Rule 6: signed Card.** A system at Connected or above MUST send a `Heart-Card-Signature` header with every Card it serves: a detached compact JWS (RFC 7515, Appendix F) over the exact bytes of the response body, signed with its identity key (test `SEC-08-SIGNED-CARD`). The Card's `identity` names the key (`kid` and JWK thumbprint) and MAY link the certificate chain; the key is published in the key set at `auth.jwksUri`. A Card pushed through a Gateway is signed by `heartcardjws` instead, and the Gateway serves it unchanged (Section 9.4 rule 5). A Gateway MUST verify a signed Card before letting a system join (Section 9.3). Consumers SHOULD verify it before relying on capabilities or endpoints.

### 7.4 Changing the identity key

**Rule 7: key rotation.** A system rotates its identity key (`POST /heart/v1/security/rotate`) by publishing a **rotation statement**: a compact JWS signed with the *old* key, whose payload is `{"system", "oldThumbprint", "newThumbprint", "newKey" (JWK), "at"}`. Its header carries the old public key as `jwk`, so anyone who pinned only the thumbprint can check it. For 7 days it sends the statement in the `Heart-Key-Rotation` header of every Card response, and in the envelope attribute `heartkeyrotation` of every Card it pushes (whose `heartcardjws` is then made with the new key). A client, Gateway or owner that has pinned the old key MUST move its pin to the new key when it sees a valid statement, and only then. The system MUST keep accepting and serving under the old key for 7 days after `at`, so peers can follow: the old key stays in its key set, and the statement vouches for the new one. A chain of statements may be followed one link at a time. Without a valid chain, a changed key is an impostor (`409 identity-changed`).

### 7.5 A clock that is not set

Several checks need the time: a token's `exp` and a DPoP proof's age (Sections 6.1 and 6.3), signed Gateway headers and commands (Sections 9.4 and 9.5), MQTT commands (Section 11.1) and `remote-site` decisions (API Standard 6.3). Brain cuts never need it (API Standard 7.4 rule 9.1), and a brain lease is counted on the monotonic clock (API Standard 7.4 rule 3). A device that has just started, with no battery-backed clock and no time source yet, cannot make them. Until its clock is set:

1. It refuses everything that raises risk and needs one of these checks. A token or signed header gets `401 unauthenticated`. A command, a `remote-site` approval or an owner's setting request is ignored, as one that fails its checks. Nothing that raises risk is accepted on trust.
2. It acts on what only lowers risk once its signature or proof verifies, without the age check: a brain cut (API Standard 7.4 rules 8 and 9), a `deny` or `cancel` decision, and Stop. It remembers each such item's `id`, so a replay is refused.
3. A request on a link that never leaves the machine, or made at the device itself, needs no time check and is served as usual. So the owner can always set the clock at the device.
4. It SHOULD set its clock from a source it already trusts as soon as it can: a time service over a verified connection, or the `Date` of a verified TLS answer from its pinned Gateway, HEART Hub or Command Center. The `platform` module reports a clock that is not set as `clock.synced: false`.

### 7.6 Secrets, claims in Cards, and public data

The threats these connections answer, each with the rule that answers it, are listed in Part 6, Section 10. These rules are stated only here:

1. Keys and tokens MUST NOT appear in any message, Rhythm event, receipt or log. In `byok` mode (the user's own model key), keys stay on the user's device.
2. `risk` and `privacy` in another system's Card are claims, not guarantees. Each system enforces its own rules. MCP gives the same warning for tool annotations.
3. `instance` carries no identity, and `activeUsers` and all Vitals are `internal`, so public data cannot be used to fingerprint a person or a household.
4. A system with an AI budget SHOULD raise a `cost-spike` Arrhythmia (`ai.cost-spike`) at 80% of its daily budget.

---

## 8. System to system

### 8.1 The inbox

`POST /heart/v1/inbox` takes one envelope from another system.

- Messages received are **data, never commands**. Nothing arriving in the inbox may start an Action directly.
- Delivery is "at least once". The receiver MUST treat a repeated `source` and `id` as a duplicate, and still answer `202`.
- With the `memory` module, the system keeps each message it receives as a short-term Memory item, at the message's own level and never below `internal` (API Standard 13.2 rule 19).

### 8.2 Webhooks

`POST /heart/v1/subscriptions` registers an `https` address (a *sink*) for chosen message types, to which the system sends them as they happen (test `P4-WEBHOOK`).

1. **Handshake first.** The system MUST validate the sink using the CloudEvents HTTP webhook handshake (`OPTIONS` with `WebHook-Request-Origin`) before sending anything.
2. **Filtered.** Deliveries MUST be filtered to the subscriber's clearance, like any other response.
3. **Signed.** Deliveries MUST be signed with HTTP Message Signatures (RFC 9421), using a key published at `card.auth.jwksUri`.
4. **Retried.** Failed deliveries SHOULD be retried with exponential backoff for at least 24 hours, after which the subscription moves to `suspended`.
5. **No internal targets.** The system MUST refuse sinks that resolve to loopback, link-local or private addresses unless the owner allows them, so a webhook cannot be used to reach inside the owner's network.
6. **Receipt salt.** A delivery of non-public data carries its receipt salt in the CloudEvents attribute `heartreceiptsalt` ([Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.5 rule 2).

---

## 9. The HEART Gateway

### 9.1 Why

Devices with their own network addresses each listen on 43278, with no clash. But many systems on one machine cannot all use the same port, and giving each its own port does not scale. And some systems, such as a browser tab or a device behind a home router, cannot be reached at all.

A **HEART Gateway** (a reverse proxy for many systems) solves both. For systems that share one address, the RECOMMENDED deployment is one Gateway on port 43278, routing by system ID:

```
heart://plant-server/systems/pump-station
heart://plant-server/systems/class-scheduler
heart://plant-server/systems/erp-sync
```

One port, one firewall rule, any number of systems. It is the same idea as a web server hosting many websites.

### 9.2 Paths and listing

- The Gateway serves the whole API for each hosted system under `/heart/v1/systems/{ref}/`, such as `/heart/v1/systems/pump-station/pulse`. `{ref}` is the full system ID or its `system.alias`. Aliases contain no dot, so the two cannot be confused.
- `GET /heart/v1/systems` returns the HEART Card of every hosted system, each at the caller's clearance. The owner MAY restrict this list.

### 9.3 Joining

A system joins by sending its `heart.card` to the Gateway's `POST /heart/v1/inbox`. No other registration step exists (test `P4-GATEWAY-JOIN`).

1. **The name belongs to the sender.** The Gateway MUST tie each `systemId` and alias to the authenticated sender, so that no system can claim another's name or take over its route. Joining needs scope `heart.send`.
2. **Signed Card.** A Connected or Full system MUST join with its Card signed by its identity key, carried in the envelope attribute `heartcardjws` (API Standard 3.1). The Gateway MUST verify the signature, check that the key's thumbprint matches the Card's `identity.thumbprint`, and refuse anything else with `403 signature-required` or `403 signature-invalid`.
3. **Pinned key.** The Gateway pins the key a system first joined with. A later join with a different key MUST be refused with `409 identity-changed`, unless the new key comes with a valid rotation statement (Section 7.4) or the owner has removed the system.
4. **The Gateway's key.** At join, the system MUST read the Gateway's Card over a verified TLS connection (Section 7.2 rule 4) and pin the Gateway's identity key. That is the key it checks forwarded caller headers, fleet approvals (API Standard 13.3) and commands on the command channel against.
5. **Routed.** A Card that gives `endpoints.api` or `endpoints.socket` makes the system **routed**: the Gateway forwards each request to it live. The Gateway MUST apply the same address restrictions as for webhooks (Section 8.2 rule 5).
6. **Pushed.** A Card with neither makes the system **pushed**: it sends messages outward, and the Gateway stores and serves them. Browser-only apps, mobile apps and devices behind NAT work this way, and take commands through the command channel (Section 9.5). A Gateway that accepts pushes from browsers MUST send suitable CORS headers.

### 9.4 Passing on the caller

TLS, authentication and rate limits MAY be handled once, at the Gateway. **The Valve stays in each system**, because [Part 5](HEART-Part-5-Privacy-1.0.md), Section 4.3 rule 1, requires filtering before data leaves it. So a compromised Gateway sees only what each caller's clearance releases.

1. For a routed system, the Gateway passes the verified caller in four headers, and the system's Valve filters the response:

   | Header | Value |
   |---|---|
   | `Heart-Principal` | The caller's `sub`, as an RFC 8941 string, such as `"user:4711"` |
   | `Heart-Clearance` | `public`, `internal` or `private` |
   | `Heart-Scopes` | The granted scopes, separated by single spaces, as an RFC 8941 string, such as `"heart.read heart.tend"` |
   | `Heart-Caller` | `human`, `peer`, `ai` or `rule` |

   Over a network link, the Gateway MUST sign them with HTTP Message Signatures (RFC 9421), with the label `heart` and exactly these components: `("@method" "@target-uri" "heart-principal" "heart-clearance" "heart-scopes" "heart-caller")`, the parameters `created` and `keyid` (the Gateway identity key's `kid`), and algorithm `ed25519` or `ecdsa-p256-sha256`. The system MUST verify the signature with the Gateway key it pinned at join, and refuse one whose `created` is more than 60 seconds old, with `401 unauthenticated` (test `P4-GATEWAY-HEADER-AGE`).
2. The Gateway MUST NOT forward the caller's own token to a hosted system. A hosted system chooses its own `endpoints.api`, so a forwarded token could be captured by a malicious system and replayed elsewhere. Where a system needs a token, the Gateway MUST obtain a new one by token exchange (RFC 8693) with `aud` set to that system, scopes no wider than the caller's, the caller kept in `sub`, and the Gateway named as the actor in `act` (a Gateway marked as one keeps the caller's kind, Section 6.4).
3. The Gateway MUST strip the four headers from all incoming requests. A system MUST trust them only when signed as above, or on a Unix socket whose peer it has verified (Section 10) (test `SEC-01-HEADER-FORGERY`).
4. A Gateway MUST NOT serve a cached non-public response to a different caller.
5. For a pushed system, the Gateway is a recipient. The system's Valve filters before pushing, and only what was pushed is ever available. The system pushes one copy of each message per clearance level it shares (its `heartprivacy` says which). The Gateway MUST NOT alter or filter messages itself: it serves each caller the copy with the highest level at or below the caller's clearance, byte for byte, with its signature, and nothing if there is none. It MUST serve the last Pulse unchanged, with the `Age` header, so that consumers can apply the Flatline rule (Section 4.8 rule 2). A pushed Card keeps its `heartcardjws`, which consumers verify instead of a `Heart-Card-Signature` header; the same holds for each item of `GET /heart/v1/systems`. The Gateway MUST NOT sign a hosted system's Card with its own key.

### 9.5 Pushed systems

**The command channel.** A device behind a home router or a mobile network cannot be reached from outside, but it can keep a connection open to its Gateway. A pushed system that does so can be commanded (test `P4-GATEWAY-CHANNEL`):

1. The system **long-polls**. It sends its messages to the Gateway's `POST /heart/v1/inbox` with the header `Prefer: wait=N` (RFC 7240), where N is at most 30 seconds. The Gateway holds the answer until a command is waiting or N seconds have passed. It then answers `200` with `{"commands": [...]}`, or `202` with none. A typical poll sends `Prefer: wait=25` (25 seconds). The system polls again as soon as it has the answer, so a waiting command is picked up at once. A system that polled within the last 65 seconds has a **live channel**.
2. A caller sends a request to the system at its Gateway path, as to a routed system. For a request the Gateway cannot answer from what was pushed, the Gateway makes a **command**, puts it on the channel, and waits up to 30 seconds for the answer. If none comes, it answers `504 system-unreachable`. Without a live channel it answers `501 not-implemented`.
3. A command is the JSON object `{"id", "system", "method", "path", "query", "body", "idempotencyKey", "caller", "iat", "exp", "signature"}`. It carries the request with its body as sent, including any `actionId` and `presence`. `caller` is the caller the Gateway verified, as `{"principal", "clearance", "scopes", "kind"}`, with the meaning of the four headers of Section 9.4. `iat` and `exp` are seconds since 1970, and `exp` is at most 60 seconds after `iat`. `signature` is the Gateway identity key's Ed25519 signature (base64url) over the RFC 8785 JSON of the command without `signature`.
4. The system MUST verify the signature with the Gateway key it pinned at join (Section 9.3 rule 4), check that `system` names it, refuse a command whose `exp` has passed or whose `iat` is more than 60 seconds ahead, and remember each `id` until after its `exp`, so that a replay is refused. It sends nothing back for a command that fails any of these checks, and records `security.command.refused`.
5. The system runs a command that passes exactly as a request that came from its Gateway: scope, clearance, grants, the Valve, the gate with the command's `actionId` and `presence`, guards and Stop all apply. The Gateway relays and never decides.
6. The system sends the answer to the inbox as an envelope of type `heart.reply`, whose `data` is `{"command", "status", "headers", "body"}`: the command's `id`, and the HTTP answer as in the MQTT binding (Section 11). Its `heartprivacy` is the caller's clearance. The Gateway gives it to the caller as the HTTP answer, unchanged, with `Location` rewritten to the Gateway path.
7. The channel carries commands only. A pushed system still pushes its Card, Pulse, Rhythm and alerts as above, and its Card names neither `endpoints.api` nor `endpoints.socket`.

**Limits for pushed systems.**

1. `ask` needs the live system. A pushed system without a live channel is excused from it at Connected, and the Gateway returns `501 not-implemented`.
2. The Gateway serves `inbox` and `subscriptions` on its behalf, whether or not the system keeps a command channel. Its subscriptions follow Section 8.2 as for any system. Each new message the system pushes, over HTTPS or from MQTT through a bridge to the inbox, goes to every matching subscriber as a reader at the subscriber's clearance gets it from the Gateway (Section 9.4 rule 5), signed with a key published at the Gateway's own `card.auth.jwksUri`.
3. A pushed system that keeps a command channel can be commanded, and may claim HEART Full. One without a channel cannot be commanded through the Gateway, so it cannot claim Full, and the capabilities in its Card are usable only inside the product.

### 9.6 The Gateway is a system too

A Gateway MUST have its own Card and Pulse, and conforms to this standard like any other system. It is also a shared point of failure, so:

1. Hosted systems MUST keep Tending (self-monitoring) locally when the Gateway is down: each still meets Part 2, "A1: Aware". It detects the fault, changes `status`, raises and records the Arrhythmia, and tells a person by the owner's route or queues the message (tests `P2-A1-3`, `P2-A1-4`).
2. Pushed systems SHOULD buffer messages, within a bounded limit, while the Gateway is unreachable, and resend them with their original `id`.
3. Production deployments SHOULD run more than one Gateway.

### 9.7 Switch messages

1. **A relay checks first.** A HEART Gateway, or any other relay that sends one message of the brain switch (a lease, cut, Lift, restore, step or policy; Kill Switch 1.0, Section 1.2) to more than one system, verifies it first, drops a forgery before any system sees it, and counts and slows its source ([HEART Command Center 1.0](HEART-Command-Center-1.0.md), Section 4.9). Each system still checks everything itself, and takes at most 10 switch messages a minute from one source that is not its Command Center (API Standard 7.4 rule 15).
2. **Never through an agent.** No MCP server, A2A agent, agent bridge or tool may carry, relay, create or sign a lease, cut, Lift, restore, policy or approval. A system takes switch messages only at its brain routes and its Command Center channel, and judges each by its signature whatever carried it (API Standard 7.4 rule 23).

---

## 10. Unix sockets

Programs on the same machine as a Gateway talk to it through socket files, which use no network port. The protocol is the same HTTP API, without TLS.

| Socket | Who listens |
|---|---|
| `/run/heart/gateway.sock` | The Gateway, for systems joining or pushing |
| `/run/heart/systems/{systemId}.sock` | A routed system, for requests from the Gateway |

1. Sockets MUST NOT be world-accessible. File permissions alone are not the security boundary: rule 2 is.
2. Both sides MUST confirm the connecting process through operating-system peer credentials (`SO_PEERCRED` or the platform equivalent). A system's socket MUST accept connections only from the Gateway's user, and the Gateway MUST check that a joining process may use the name it claims (test `SEC-11-SOCKET-PEER`). Where peer credentials are unavailable, the link MUST use signed headers as in Section 9.4.
3. `endpoints.socket` is `internal`, so socket paths never appear in a public Card.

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

- **One topic per level.** A device publishes one copy of each message for each level it shares, each filtered by its Valve to that level (`heartprivacy` no higher than `{level}`). The broker's access rules MUST let a client read a `{level}` topic only with that clearance or higher. A device that publishes `internal` data on a `public` topic, or a broker that lets a `public` client read `internal`, does not conform.
- A device SHOULD set an MQTT Last Will that publishes a public Pulse with status `unknown`. This is the birth and death certificate pattern of Eclipse Sparkplug: a retained Card announces the system, and its Will announces its loss.
- **Commands** use the OpenAPI `operationId` as the topic segment, and the CloudEvents `type` `heart.command.{operationId}`, with the HTTP request as `data`: `{"path": {...}, "query": {...}, "body": ...}`, path and query parameters by name. The command MUST set the MQTT 5 Response Topic (the client's `reply/{clientId}` topic) and Correlation Data. The reply is an envelope of `type` `heart.reply`, whose `data` is `{"status": <HTTP status>, "headers": {...}, "body": <the HTTP response body>}`, so `202` with an Action and every problem code work exactly as over HTTP.
- A device that only reports to HEART Hub may instead publish its light report on `heart/v1/hub/{deviceId}/report`, for a bridge to relay over HTTPS. Those topics and their rules are in HEART Hub, Section 5.6.

### 11.1 Commands must be signed

The broker's access rules say who may publish on a topic. They say nothing about **who sent this particular command**, what scopes they hold, or whether the message is a replay. So, for every command (test `SEC-10-MQTT-COMMANDS`):

1. The command MUST carry an access token for the target system (`aud` equal to its system ID), in the MQTT 5 user property `heart-token`.
2. The command MUST carry, in the MQTT 5 user property `heart-sig`, a compact JWS (RFC 7515, algorithm `ES256` or `EdDSA`) made with the key the token is bound to (`cnf.jkt`), whose payload is the JSON object:

   | Claim | Value |
   |---|---|
   | `sys` | The target system ID |
   | `op` | The `operationId` |
   | `sha256` | base64url of SHA-256 over the exact bytes of the envelope's `data` member as sent |
   | `id` | The envelope `id` |
   | `exp` | Expiry, in seconds since 1970, at most 60 seconds after sending |

   A device using CBOR MAY use a COSE_Sign1 with the same claims instead, once the CBOR profile is published.
3. The device MUST verify the token and signature, check that `sys`, `op`, `sha256` and `id` match the message, allow at most 60 seconds of clock skew, apply scope, clearance and the gate exactly as over HTTP, refuse expired commands, and remember each `id` until it expires so that a replay is refused. A refused command gets a reply with the matching problem, unless it could not be authenticated at all, in which case the device sends nothing.
4. Command messages MUST NOT be retained.
5. A device too small to verify signatures MUST NOT accept commands over MQTT. It is commanded through a Gateway over a link secured as in Section 9.4.

Replies SHOULD be signed by the device's identity key (Section 7.2), in the same `heart-sig` form with `op` set to `reply`.

---

## 12. Small devices: HEART Line v1

A microcontroller that does not serve web requests still has a HEART: it notices its own problems. It reports them as short lines on a serial port, and a **bridge** on a nearby computer serves HEART for it. This is the delegation pattern of the HEART Core Standard, Section 8.

```
 microcontroller ──serial line──► bridge ──HTTP──► anyone asking
  notices problems itself          adds time, IDs,   └──► HEART Gateway (optional)
                                   serves HEART Basic
```

### 12.1 The lines

One JSON object per line: UTF-8, at most 1024 bytes including the line end, ending with a newline (`\n`; a `\r` before it is ignored). The serial settings are the device's own; 115200 baud, 8 data bits, no parity, 1 stop bit is RECOMMENDED. Every line has `t`, its type.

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

1. The device MUST notice problems and send `alert` and `resolved` itself, so it keeps working with no network.
2. It MUST send a `card` line at start, and a `pulse` line at least once per `interval`.
3. It MUST NOT accept commands over the serial line in version 1.0. HEART Line v1 carries reports only.

### 12.3 Rules for the bridge

1. The bridge MUST serve nothing for a device until it has received a `card` line.
2. It MUST turn each line into the matching Part 3 message, adding the time, a unique ID and the source. An `alert` becomes an Arrhythmia with that `code` and `severity`, a new UUID, `detectedAt` set to when the line arrived, and `text` (or the code's meaning from Part 3) as `explanation`. Each `pulse` becomes a Pulse with the bridge's own `sequence`, which keeps rising across device restarts.
3. It MUST raise an alert only once per open problem, and resolve it on `resolved`.
4. If no line arrives for three intervals, the device's status MUST become `unknown` (the Flatline rule).
5. It MAY push the messages on to a HEART Gateway, logged in as the device's owner.
6. The Card it serves keeps the device's `template` value, so everyone can see what the device runs.
7. A line that is not valid JSON, is too long, or has an unknown `t` MUST be ignored and counted, never guessed at. Unknown fields are ignored.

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
