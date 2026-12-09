# HEART-CORTEX Hub

**Watch the health of any device from a web page, for free, with open code**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Public site:** `https://heartcortex.ai` · **Code:** `heart-monitor/` (Apache-2.0)
**Track:** Track 1: "In one minute", Sections 2, 3 and 5 to 8 (not 7.1), if you report to a monitor site. Track 2 adds 7.1, 9 and 11. Sections 4 and 10 are for people running a site.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative for its words and protocol sections (1, 2, 3, 4 except 4.1, 5, 7, 8 and 10), a profile of [Part 4](HEART-Part-4-Connections-1.0.md) with the privacy rules of [Part 5](HEART-Part-5-Privacy-1.0.md). "In one minute" and Sections 4.1, 6, 9, 11 and 12, which describe how a site is operated and why, are informative. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

A product with a HEART already knows whether it is healthy. **HEART Hub** lets its owner see that from anywhere:

```
device ──(reports, outbound only)──► monitor site ──► https://heartcortex.ai/device/3f9c0a71b2d4e865
```

1. The device makes a random **device ID** (16 hex characters) and a **claim code** the first time it uses a monitor site, and shows the claim code to its owner: on a label, a screen, or the console.
2. The owner **registers** the device on the monitor site with the ID and the claim code. The claim code proves they hold the device.
3. From then on the device **reports** its Pulse and alerts. The owner sees them on the device's page, gets an email when the device goes silent, and can share the page if they want.

A small sensor may send a plain JSON **light report** instead of envelopes (Section 5.4), over HTTPS or through an MQTT bridge (Section 5.6), and may say how long it will sleep (Section 7).

Three rules make it safe:

1. **Nothing is shown until the owner registers it**, and a registered device's page is **private** until the owner shares it.
2. **Only public data is reported**: status, fault codes, and only the figures the owner turns on at the device (Section 5.3); never names or anything private.
3. **Anyone can run their own monitor site.** `heartcortex.ai` runs the same open code as everyone else.

---

## 1. Words

| Word | Meaning |
|---|---|
| **Monitor site** | A website that receives reports and shows device pages. `heartcortex.ai` is one. Anyone may run another. "The site" below is always a monitor site. |
| **Device** | A system that reports to a monitor site. |
| **Device ID** | 16 lower-case hex characters (64 random bits), such as `3f9c0a71b2d4e865`. Made on the device the first time it uses a monitor site. |
| **Claim code** | 20 characters (100 random bits) from the Crockford Base32 alphabet `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (no I, L, O or U, so nobody misreads them), written in four groups of five, such as `K7Q2M-9XMBA-3RTVW-HP6DZ`. Made on the device, and shown only to the person holding it. Its **normal form** is upper case with spaces and hyphens removed. |
| **Device key** | A secret the device makes and keeps (256 random bits). It signs nothing: it proves that a report comes from the same device that said hello. |
| **Hello** | The device's first request to a site (Section 3): `POST /v1/devices/{id}/hello`. |
| **Site key** (`siteKey`) | The site's Ed25519 public key (base64url, 32 bytes), sent in the answer to hello. It signs approval decisions (Section 7.1) and owner requests (Section 7.2). The matching private key is `SITE_SIGNING_KEY`. |
| **Full report**, **light report** | A report of Pulse and Arrhythmia envelopes (Section 5), and a plain JSON report with no `pulse` key (Section 5.4). |
| **Faster channel** | The short reporting interval of Section 5.5, while the owner is busy with a change for the device. |
| **Bridge** | A program that relays a device's hello and reports from an MQTT broker to a site over HTTPS, and the answers back (Section 5.6). |
| **Approval request**, **decision** | A device's request that its owner approve or deny one waiting Action, and the owner's answer, signed by the site (Section 7.1). |
| **Owner request** | A change to a setting the device offered, chosen by its owner on the site and signed by the site (Section 7.2). |
| **Forget** | The owner's deletion of everything the site holds about a device, except what hello gave it (Section 8). |
| **Pulse**, **Arrhythmia**, **Flatline** | The health report, the alarm and the liveness timeout of Part 3. Part 1, Section 5.8 gives the standard term for each HEART name. |
| **Owner** | The person who registered the device. They have an **account**: a random ID that never changes, opened by any of its 1 to 10 email addresses. The **primary** address is the one the site emails. |

## 2. Making the ID, claim code and key

**HC 13.2(1)** *[Advanced]* A device shall make its device ID, claim code and device key from a cryptographic random source, with the sizes of Section 1, the first time it uses a monitor site (not executable: inspection of the device's code). **HC 13.2(1)(a)** *[Advanced]* The device shall keep all three, unchanged, across restarts and power loss, and shall make new ones only after a `409 conflict` answer to its hello (HC 13.3(3)) (test `P4-HUB-DEVICE`).

**HC 13.2(2)** *[Advanced]* A device shall not derive its device ID, claim code or device key from a serial number, a MAC address or any other value that is public or printed on the device outside the claim code's own label (not executable: inspection of the device's code).

**HC 13.2(3)** *[Advanced]* A device shall not send its claim code over any network connection; it sends only `claimHash` (Section 3) (test `P4-HUB-DEVICE`).

> *Note (informative).* The device shows the claim code only to a person in front of it: printed on a label inside the packaging, on its screen, or on its console. Sites ignore case, spaces and hyphens when checking it (HC 13.4(1)).

## 3. Saying hello

Before its first report, the device introduces itself:

```http
POST /v1/devices/3f9c0a71b2d4e865/hello
Content-Type: application/json

{"claimHash": "<SHA-256 hex of 'heart-claim:' + the claim code in normal form>",
 "keyHash":   "<SHA-256 hex of the device key>",
 "template":  "heart/embeddedstandard/python/v1.2611"}
```

**HC 13.3(2)** *[Advanced]* A site shall answer a hello as this table says (test `P4-HUB-HELLO`):

| Case | Answer |
|---|---|
| A new ID, with `claimHash` and `keyHash` each 64 hex characters | `201 {"known": true, "siteKey"}`: the site now knows this ID |
| An ID the site knows, with the same two hashes | `200 {"known": true, "siteKey"}`. Saying hello again is harmless, and never counts against the limit below |
| An ID the site knows, with different hashes | `409 conflict` |
| More than 60 hellos for new IDs from one IP address within one hour | `429 rate-limited` |
| A body without both hashes, or with an `identityKey` that is not base64url of 32 bytes | `400 invalid-request` |

A site that offers neither approvals nor owner requests may leave `siteKey` out.

**HC 13.3(3)** *[Advanced]* A device that gets `409 conflict` to its hello shall make a new device ID, claim code and device key, and say hello again with them (test `P4-HUB-DEVICE`).

**HC 13.3(1)** *[Advanced]* A device may add `"identityKey"` to its hello: the Ed25519 public key of its identity key pair (base64url, 32 bytes). **HC 13.3(1)(a)** *[Advanced]* A site shall pin the `identityKey` of the first hello for an ID that names one, and shall ignore every other `identityKey` a later hello for that ID names (test `P4-HUB-HELLO`).

> *Note (informative).* A Command Center checks the device's offline audit with the pinned identity key ([HEART Command Center 1.0](HEART-Command-Center-1.0.md), Section 3). A hello to a Command Center may carry more members (`system`, `class`, `card`), which Command Center 1.0, Section 2 defines; apart from those and its template ID, hello carries no data about the device.

**HC 13.3(4)** *[Advanced; upgrades HC 6.3.6(2)(b)]* A device that may take approval decisions or owner requests from a site shall pin the site's `siteKey` at its first successful hello over HTTPS, and shall accept decisions and owner requests signed only by that key (tests `P6-REMOTE-SITE`, `P4-HUB-DEVICE`). **HC 13.3(4)(a)** *[Advanced]* The device shall not replace its pinned site key when a later hello names a different one (test `P6-MOVE-HUB`). Exception: a device with the `monitoring` module that its owner moved to another site (`PUT /heart/v1/monitoring`, HC 3.14(53) and (54) [API Standard 13.2 rule 23]) keeps its old pin until its first successful hello at the new site, and then pins the new site's key in its place.

## 4. Registering (the owner)

Registering links a device to one account. These rules bind every monitor site, because a device's ownership, and later its owner's cuts and approvals, rest on them (HEART Command Center 1.0, Section 2). How a person signs in to the site is the site's own choice (Section 4.1).

1. **HC 13.4(1)** *[Advanced]* **Only with the claim code.** A site shall not link a device to an account until a signed-in person enters the device ID and its claim code, and the SHA-256 of `heart-claim:` followed by the claim code in normal form (Section 1) equals the `claimHash` the device sent in hello (Section 3); it shall accept nothing else as proof (test `P4-HUB-CLAIM`).
2. **HC 13.4(2)** *[Advanced]* **Five tries an hour.** After five wrong claim codes for one device, the site shall refuse every claim code for that device for one hour, the right one included (test `P4-HUB-CLAIM`).
3. **HC 13.4(3)** *[Advanced]* **Nothing given away.** A site shall give a wrong claim code, and an attempt with any code on a device that already has an owner, the same answer, so that a stranger cannot learn whether a device exists or who holds it (test `P4-HUB-CLAIM`).
4. **HC 13.4(4)** *[Advanced]* **One owner.** A site shall link a registered device to exactly one account, and shall refuse to register it to another until that owner forgets it (Section 8); after a forget, the site shall register the device again only with its claim code (test `P4-HUB-CLAIM`).
5. **HC 13.4(5)** *[Advanced]* **Never sent by the site.** A site shall not store, show or send the claim code; it keeps only `claimHash` from hello (test `P4-HUB-CLAIM`).

**HC 13.4(6)** *[Advanced]* A QR code on the device's label may fill in the ID for the owner, for example `https://heartcortex.ai/register?id=3f9c0a71b2d4e865`.

### 4.1 Signing in *(informative)*

This is how heartcortex.ai signs people in. Another site may sign people in another way, as long as Section 4 holds.

There are no passwords. Proving you can read an inbox is the only way in.

1. The person enters an email address. The site emails a **6-digit code**. The same form signs in and makes a new account.
2. They type the code. The site checks it, finds the account the address belongs to (or makes one), and starts a session.

**Accounts, not addresses.** Every account has a random ID of 12 hex characters. Devices and sessions belong to that ID, never to an address. An account holds 1 to 10 verified addresses, and any of them can sign in. One is the **primary**: emails from the site go there, approval codes included. An address belongs to one account at a time. To change address: add the new one (a code goes to it, and the primary is told), make it primary (a code goes to the current primary, which is told of the change), remove the old one. The primary itself cannot be removed. Nothing else changes.

**One person, one account.** For a new account, `J.Smith+x@googlemail.com` counts as `jsmith@gmail.com`: Gmail ignores dots, and `+tags` reach the same inbox. If that form already has an account, the site says so with a masked hint (`j…@gmail.com`). Disposable-mail addresses cannot make accounts.

**All the limits** (per address and per network; on top of these the whole site accepts at most 60000 code requests and 120000 code tries in any 10 minutes, as a flood guard):

| Limit | Value |
|---|---|
| A code works | Once, for 10 minutes |
| Wrong tries per code | 15, then it is void |
| Between two codes to one address | 30 seconds |
| Codes per address | 5 an hour |
| Requests per address in 24 hours | 30, then the address is paused for 24 hours. One email tells its owner; later requests are refused silently. |
| Wrong codes per address | 15 a day (UTC), and 50 in 30 days. That allows about 600 guesses a year out of a million codes. |
| From one IP address, and from one network (/24 or /48) | 10 code requests in 10 minutes and 40 a day; 20 tries in 10 minutes and 80 a day; 5 added addresses an hour and 10 a day (also per account) |
| New accounts from one IP address | 3 a day |
| Human check | Cloudflare Turnstile on every code request from a browser |

Each wrong-code counter takes its place **before** the code is compared, and a right code is used up with a condition. So guesses sent all at once cannot get past the limits, and a code cannot be used twice. A right code gives its place back and clears the counters for that address and network.

**Sessions** last 30 days, in a cookie that scripts cannot read (`HttpOnly; Secure; SameSite=Lax`). The account page lists every browser that is signed in, and can sign out one or all the others. A sign-in from a new browser or country is emailed to the primary address.

## 5. Reporting (the device)

```http
POST /v1/devices/3f9c0a71b2d4e865/report
Authorization: Bearer <device key>
Content-Type: application/json

{"pulse":  <the device's public Pulse envelope>,
 "alerts": [<public Arrhythmia envelopes, newest first, at most 16>]}
```

This is the **full report**. A device may send the **light report** of Section 5.4 instead. The site tells them apart by the `pulse` key: a report without one is light.

**HC 13.5(5)** *[Advanced]* A site shall answer a report as the first two columns of this table say (test `P4-HUB-REPORT`):

| Case | Answer | What the device does |
|---|---|---|
| The device ID is unknown to the site | `404 not-found` | Say hello again |
| The `Authorization` key's SHA-256 is not the `keyHash` of hello | `401 unauthenticated` | Stop reporting, and tell the owner |
| The body is larger than 16384 bytes | `413` | Fix the report; never send it again unchanged |
| The report breaks HC 13.5(1)(a) or HC 13.5.4(1) | `400 invalid-request` | Fix the report; never send it again unchanged |
| The device has no owner yet | `202 {"claimed": false, "nextSec": 300}`, and the site stores nothing of the report | Report again after 300 seconds |
| Less than 10 seconds after the last stored report (2 seconds while the faster channel is open, Section 5.5) | `429` with `nextSec` | Wait `nextSec` seconds |
| Otherwise | `200 {"claimed": true, "nextSec"}`, and the site stores the report as HC 13.5(2) says. `nextSec` is the report's `intervalSec`, its `sleepSec` (Section 7), or 2 while the faster channel is open | Report again after `nextSec` seconds, or at once when something changes |

**HC 13.5(6)** *[Advanced]* A device shall act on each answer to its report as the last column of the table of HC 13.5(5) says (test `P4-HUB-DEVICE`).

**Rules for reports:**

1. **HC 13.5(1)** *[Advanced; upgrades HC 5.4.1(1)]* A device shall send to a site only envelopes that are valid messages of their type, filtered by the Valve (Part 5's data-egress filter) to `public` (test `P4-HUB-DEVICE`). **HC 13.5(1)(a)** *[Advanced]* A site shall refuse a whole full report with `400 invalid-request` unless all of these hold (test `P4-HUB-REPORT`):
   - each envelope is an object with `specversion` `"1.0"`, `type` `heart.pulse` or `heart.arrhythmia`, a string `id` (1 to 200 characters), `source` of the form `/heart/{systemId}` or `/heart/{systemId}/{instance}`, `time` in RFC 3339, `datacontenttype` `"application/json"`, `heartversion` `1.{minor}`, `heartprivacy` `"public"`, `hearttimesynced` absent or `false`, and an object `data`;
   - Pulse `status` is `healthy`, `degraded`, `failing` or `unknown`; `sequence` is a whole number 0 or more; `intervalSec` is a whole number from 1 to 86400; the Pulse's `sleepSec`, if present, is a whole number from 1 to 604800;
   - each alert has a UUID `id`, a fault `code` (Part 3 form, such as `system.main-function-lost`), a `severity` and `status` from the standard lists, an RFC 3339 `detectedAt`, and `resolvedAt` in RFC 3339 if present;
   - there are at most 16 alerts and at most 4 approval requests, each request with every field of the table of Section 7.1 within its limits;
   - `figures` and `settings`, if present, meet Section 5.3, and `results`, if present, Section 7.2 (at most 8);
   - the report's own `sleepSec`, if present, is a whole number from 1 to 604800 (Section 7).

   **HC 13.5(1)(b)** *[Advanced]* A site may also check every envelope against the official schemas, and refuse a report that fails them with `400 invalid-request`.
2. **HC 13.5(2)** *[Advanced]* A site shall keep from a report only these values, and shall drop every other value it holds, even a public one (test `P4-HUB-REPORT`): the Pulse's `status`, `sequence`, `intervalSec` and `sleepSec`, and whether it said `hearttimesynced: false`; for each alert its `id`, `code`, `severity`, `status`, `detectedAt` and `resolvedAt`; the report's own `sleepSec`; and the `figures`, `settings` and `results` of Sections 5.3 and 7.2.

   > *Note (informative).* The Pulse's `time` is not kept: the site judges every silence by when the report arrived, on its own clock (HC 4.4.8(1); API Standard 5.3), so a device whose clock is wrong or unset is shown correctly. A device that said its clock is not synced gets a note on its page.
3. **HC 13.5(3)** *[Advanced; upgrades HC 4.7.1(1)]* A device shall send its hello and reports over HTTPS, checking the site's certificate, or through an MQTT bridge (Section 5.6) (test `P4-TLS-CLIENT`).
4. **HC 13.5(4)** *[Advanced]* A device shall not carry out a request or command from a monitor site or a bridge (test `P4-HUB-DEVICE`). Exceptions: (1) a decision on an approval request the device itself sent, checked as HC 13.7.1(7) says; (2) an owner request for a setting the device itself offered, checked as HC 13.7.2(4) says; (3) a message of a Command Center ([HEART Command Center 1.0](HEART-Command-Center-1.0.md)), which may run on the same site, as Command Center 1.0 and API Standard 7.4 allow: brain leases, signed cuts that only lower risk, such as cutting a device's brain (HC 14.7.4(8) [API Standard 7.4 rule 8]), and Lifts, each of which removes one named cut and which the device checks itself against the who-may-lift table (HC 14.7.4(42) [API Standard 7.4 rule 13]).

   > *Note (informative).* Reporting is one-way. Nothing a monitor site or Command Center sends can make a device start an Action, approve an Action it did not ask about, or raise its autonomy.

### 5.3 Figures and settings the device chooses to share

**HC 13.5.3(1)** *[Advanced]* A device may add two lists to its report, `figures` and `settings`:

```json
"figures":  [{"name": "host.containers-running", "title": "Containers running", "value": 3}],
"settings": [{"name": "web.cpus", "title": "CPUs for web", "value": 1, "min": 0.5, "max": 4, "step": 0.5, "unit": "CPUs"}]
```

**HC 13.5.3(1)(a)** *[Advanced]* A device shall send `figures` and `settings` only after its maker or owner turned each list on at the device, and shall put in them only numbers and short words, never names, logs or personal data (test `P4-HUB-DEVICE`).

| List | At most | Each item | Shown |
|---|---|---|---|
| `figures` | 64 | `name` (lower-case letters, digits, `.` and `-`), `title` (at most 60 characters), a number `value`, optional `unit` (at most 12 characters) | On the device page, to whoever may see it |
| `settings` | 8 | As a figure, plus `min`, `max` and `step`: the range the device will accept from its owner (`min` at most `max`, `step` above 0). `name` is the name of the writable property the setting changes, and may also hold `_` (at most 64 characters) | To the owner only, with a form to change each one (Section 7.2) |

**HC 13.5.3(2)** *[Advanced]* A site shall show a device's `settings`, and the form to change them, only to the device's owner (test `P4-HUB-REQUEST`).

> *Note (informative).* The figures are data the owner chose to publish; the Valve rule of Section 8 holds for everything else. A figure is shown to everyone the page is shared with, so a device shares only what its owner would show. How long the site keeps them is HC 13.8(3).

### 5.4 The light report

A small device need not build envelopes. It may send a **light report**: plain JSON, with no `pulse` key. The site builds the rest.

```json
{"status":   "degraded",
 "alerts":   [{"code": "power.battery-low", "severity": "warning"}],
 "figures":  {"temperature": 21.5, "battery.volts": 3.71},
 "sleepSec": 900}
```

| Field | Needed | Content |
|---|---|---|
| `status` | Yes | `healthy`, `degraded`, `failing` or `unknown` |
| `alerts` | No | Every problem the device has now: at most 16, and at most one per fault code. Each has a fault `code` (Part 3 form) and a `severity` (`info`, `warning`, `error` or `critical`). It may also have an `id` (a UUID), a `status` (`open` or `resolved`) and a `detectedAt` (RFC 3339), and nothing else. Left out, it means no problems. |
| `figures` | No | An object of at most 64 names and numbers, such as `{"temperature": 21.5}`, each name as in Section 5.3 and each value a finite number. Or the list of Section 5.3. |
| `settings`, `results` | No | As in Sections 5.3 and 7.2 |
| `sleepSec` | No | How long the device will now be silent: a whole number of seconds from 1 to 604800 (Section 7) |

**Rules for light reports:**

1. **HC 13.5.4(1)** *[Advanced]* A site shall refuse a whole light report with `400 invalid-request` when it has a field the table above does not list, or a value the table does not allow (test `P4-HUB-LIGHT`).

   > *Note (informative).* The other rules of Section 5 still apply: the device key, 16384 bytes, and the gap between reports. Approval requests (Section 7.1) need the full report.
2. **HC 13.5.4(2)** *[Advanced]* A site shall keep from a light report the values it keeps from a full report (HC 13.5(2)), made like this (test `P4-HUB-LIGHT`):
   - `sequence` counts up by one with every light report the site stores for the device, from 0;
   - `intervalSec` is 30, and the site answers with `nextSec` 30 (or 2, or `sleepSec`, as in HC 13.5(5));
   - a figure sent as a name and a number gets that name as its `title`, and no unit.
3. **HC 13.5.4(3)** *[Advanced]* **The alert list is the whole truth.** A site shall match each alert of a light report to the device's open alerts by fault code, as follows (test `P4-HUB-LIGHT`):
   - An alert with the code of an open alert is the same alert. It keeps its `id` and `detectedAt`, and takes the new `severity`. If it brings a different `id`, the open one is resolved and a new one opens.
   - A new alert gets the `id` it brings. Without one, its `id` is the UUID made from the SHA-256 of `heart-light-alert:{deviceId}:{code}:{detectedAt}` (the first 128 bits, with the version and variant bits of a version 8 UUID). Its `detectedAt` is the one it brings, or else the time the report arrived. Its status is `open`.
   - An open alert whose code is missing from the list, or that comes with `status` `resolved`, is resolved. Its `resolvedAt` is the time the report arrived.
   - A `resolved` alert that matches no open alert is stored only if it brings an `id`. Otherwise it is ignored.

### 5.5 The faster channel

A device reports every 30 seconds or so. That is too slow when its owner has just changed a setting. So the site opens a **faster channel** for that device while its owner is busy with it.

**HC 13.5.5(5)** *[Advanced]* A site that offers approvals or owner requests shall answer a device's reports with `nextSec: 2`, and accept them 2 seconds apart instead of 10, while the faster channel is open for that device, and for at most 300 of that device's reports in any hour; the channel is open for 5 minutes after the owner asks for a code to approve a change (Section 7.1) or to change a setting (Section 7.2), for 2 minutes after the owner confirms a change, approves or denies one, and while a confirmed owner request waits for the device's answer (at most 10 minutes, Section 7.2) (test `P4-HUB-REPORT`).

> *Note (informative).* A request that only waits for its owner does not open the channel. 300 reports are 10 minutes at 2 seconds; after that the usual times apply.

**HC 13.5.5(4)** *[Advanced]* **The device decides.** A device should follow `nextSec`.

> *Note (informative).* A device that sleeps may stay awake for a while to follow `nextSec`, or keep its own times: then the change waits for its next report. So a confirmed change reaches a listening device within about 2 seconds, and its result is on the owner's page within about 4, plus the time on the network. Nothing else changes: the change is still signed by the site and checked by the device.

### 5.6 Over MQTT

A monitor site is a web service, not an MQTT broker. A device that already speaks MQTT may send its hello and reports through a broker. A **bridge** relays them to the site over HTTPS, and relays the answers back:

```
device ──MQTT──► broker ──► bridge ──HTTPS──► monitor site
       ◄─ reply ─ broker ◄─ bridge ◄─ answer ─┘
```

| Topic | Published by | Content |
|---|---|---|
| `heart/v1/hub/{deviceId}/hello` | The device | The hello body of Section 3 |
| `heart/v1/hub/{deviceId}/report` | The device | `{"key": <device key>, "report": <a light or full report>}` |
| `heart/v1/hub/{deviceId}/reply` | The bridge | `{"to": "hello" or "report", "status": <HTTP status>, "body": <the site's answer>}` |

1. **HC 13.5.6(3)** *[Advanced]* A device and a bridge shall publish every message of the topics above with QoS 1 and the retain flag off, as UTF-8 JSON, with the report itself at most 16384 bytes, over MQTT 3.1.1 or 5 (test `P4-HUB-MQTT`).
2. **HC 13.5.6(2)** *[Advanced]* The broker's access rules shall let only that device publish on its `hello` and `report` topics and read its `reply` topic, and only the bridge read `hello` and `report` and publish `reply` (test `P4-HUB-MQTT`).

   > *Note (informative).* The device key travels in each report, so the broker and the bridge can see it, as an HTTPS proxy could. A connection to the broker is traffic like any other: HC 4.7.1(1) requires TLS 1.2 or later (port 8883) unless it never leaves one machine.
3. **HC 13.5.6(4)** *[Advanced]* A bridge shall post each message to `/v1/devices/{deviceId}/hello` or `/report`, with the report's `key` as `Authorization: Bearer`, and shall publish the site's answer on the reply topic, status and body unchanged, or status `503` with body `null` when the site cannot be reached (test `P4-HUB-MQTT`). **HC 13.5.6(4)(a)** *[Advanced]* A bridge shall add nothing to a message, keep nothing after relaying it, and drop without relaying a message with a malformed topic, payload or key, or one larger than 16384 bytes (test `P4-HUB-MQTT`).

> *Note (informative).* QoS 1 may deliver a message twice. A repeated report is refused by the gap between reports, or stored again: both are harmless. Decisions and owner requests travel back only in the answer, signed by the site, and the device checks them exactly as over HTTPS (HC 13.7.1(7), HC 13.7.2(4)): a bridge cannot make one, and cannot change one without the device noticing. This is separate from the `mqtt` binding of API Standard 9.5, which carries a HEART's own envelopes on a broker. A bridge in one Python file, with no dependencies, is `iot-examples/heart_mqtt_bridge.py`.

## 6. The device page *(informative)*

`https://heartcortex.ai/device/3f9c0a71b2d4e865` shows:

- **Health**: Healthy, Degraded, Failing, or **Not heard from** (the Flatline)
- **Last heard from**, and how often it reports. A sleeping device shows **Asleep until** the time it gave (Section 7).
- **Open and past alerts**, each with its fault code explained in plain words (Part 3)
- The **template** the device started from

| Sharing | Who can see the page |
|---|---|
| **Private** (the default) | Only the owner. Everyone else gets "not found", so the page does not even say the device exists. |
| **Link** | The owner, and anyone with a secret link. Making a new link cancels the old one. |
| **Public** | Anyone who knows the device ID |

The rules for sharing and forgetting are in Section 8 (HC 13.8(2), HC 13.8(4)).

### 6.1 AI models and Ask AI (optional)

A site may let owners connect AI models with their own API keys (`/account/ai`): Claude or another provider, or the owner's own OpenAI-compatible server. The rules for the keys and for Ask AI are HC 13.8(7) and HC 13.8(8).

- **Keys are protected.** They are encrypted at rest, shown again only by their last four characters, never sent to a device, and used only for that owner's own devices: for their brains through a Command Center, and for Ask AI.
- **Ask AI answers the owner's questions.** On a device's page the owner may ask in plain words, such as "Does Docker need more CPU?". The model reads the device's data through read-only tools:
  - its status;
  - the figures it shared, with up to two days of their history;
  - the settings it offers, with their ranges;
  - its alerts;
  - the changes asked so far.
- **It only recommends.** It changes nothing: a change is still the owner's request of Section 7.2, which the device checks again.
- **The system prompt is open.** It names the commands and data the model may use; it is shown to the owner, who may change it.

## 7. Flatline and emails

**HC 13.7(1)** *[Advanced; upgrades HC 4.4.8(5)]* A site shall show a device as **Not heard from**, the Flatline (liveness timeout) of Part 3 (`system.flatline`), when no report has arrived for three times its `intervalSec`, and at least 90 seconds, counted on the site's own clock from when the last report arrived (test `P3-FLATLINE-RECEIPT`).

**HC 13.7(2)** *[Advanced]* A site shall email the owner's primary address once when a device becomes Flatline, and once when it reports again, each email holding only the device's name (or ID) and the link to its page (test `P4-HUB-PAGES`).

**A planned silence is not a Flatline.** A device that is about to sleep says so with `sleepSec` in its report: a whole number of seconds, from 1 to 604800 (7 days). In a full report it may be the report's own `sleepSec` or the Pulse's (API Standard 5.3).

**HC 13.7(3)** *[Advanced; upgrades HC 4.4.8(3)]* After a report with `sleepSec`, a site shall show the device as **Asleep until** `sleepSec` seconds after that report arrived, with its last health, and shall show it as Flatline only once a grace has also passed: the longer of its usual Flatline time (HC 13.7(1)) and a tenth of `sleepSec` (test `P3-FLATLINE-RECEIPT`). In a full report, the report's own `sleepSec` wins over the Pulse's; each report replaces the last one's `sleepSec`, and a report without it means the device is awake.

> *Note (informative).* A device that sleeps for an hour is "Not heard from" 66 minutes after its last report, and no "gone quiet" email is sent before then. Every time here is the site's own: when a report arrived. The device's clock is never used.

### 7.1 Approvals

A device's HEART sometimes has a change waiting for its owner's yes: for example, a fix a brain proposed (Core Standard, Section 7). If the owner allows it, the device can ask on the monitor site.

1. **HC 13.7.1(8)** *[Advanced]* **Off by default.** A site shall ignore, and store nothing of, the approval requests of a device until its owner turns approvals on for that device, on its page, and again after the owner turns them off (test `P4-HUB-APPROVAL`).
2. **HC 13.7.1(9)** *[Advanced]* **The device asks.** A device shall put at most 4 approval requests in one full report, each holding only the fields of this table, never the Proposal, readings or names (test `P4-HUB-DEVICE`):

   | Field | Content |
   |---|---|
   | `actionId` | The waiting Action's ID (a UUID) |
   | `digest` | The Action's digest (64 hex characters), as in API Standard 6.3 |
   | `title` | What changes, 1 to 120 characters, such as "Ramp rate" |
   | `change` | The change in plain words, 1 to 200 characters, such as "2.0 → 1.6 °C per minute" |
   | `physical` | `true` or `false`: whether it acts in the physical world |
   | `expiresAt` | When the request lapses (RFC 3339). The site lets the owner decide it for at most 7 days after it arrived, and deletes it, with its decision, when it lapses (HC 13.8(3)). |

3. **HC 13.7.1(10)** *[Advanced]* **The owner is told.** A site shall email the owner's primary address once for each new approval request, and shall accept at most 20 new approval requests per device in any 24 hours, ignoring the rest (test `P4-HUB-APPROVAL`).
4. **HC 13.7.1(11)** *[Advanced]* **Approving needs presence.** A site shall record an approval only after the signed-in owner presses Approve and then enters a code the site emailed to the owner's primary address for that request, bound to that device, that Action and its digest; it shall not accept that code for another request, or as a sign-in code (test `P4-HUB-APPROVAL`).
5. **HC 13.7.1(12)** *[Advanced]* **Denying needs no code.** A site may record a deny from the signed-in owner without a code.

   > *Note (informative).* Saying no is always safe, and doing nothing changes nothing.
6. **HC 13.7.1(6)** *[Advanced]* **The device gets the decision** in the answer to its next report: a site shall add `{"approvals": "on", "decisions": [{"actionId", "decision": "approve" | "deny", "digest", "at", "signature"}]}` for the decisions of the last 24 hours whose requests have not lapsed, where `at` is the time the site sends this answer and `signature` is the site's Ed25519 signature (base64url) over the RFC 8785 JSON of `{"actionId", "at", "decision", "digest"}`, made with the key it gave at hello (test `P4-HUB-APPROVAL`). **HC 13.7.1(6)(a)** *[Advanced]* A site without a signing key shall not offer approvals, and shall refuse to turn them on (test `P4-HUB-APPROVAL`).
7. **HC 13.7.1(7)** *[Advanced; upgrades HC 6.3.6(2)(b), HC 6.3.6(2)(c)]* **The device checks before it acts.** A device shall act on a decision (presence method `remote-site` of Part 6, Section 3.6) only if all of these hold, and otherwise ignore it (test `P6-REMOTE-SITE`):
   - the signature verifies with the site key the device pinned (HC 13.3(4));
   - `digest` equals the digest of the Action that is waiting, and `actionId` its ID;
   - `at` is at most 300 seconds old by the device's clock, and the device's clock is known to be set;
   - the Action is not `physical`, unless the owner turned on `remoteSitePhysical` on the device itself;
   - the device has not handled that decision before.

   The device's own gate, guards and limits still apply.

   > *Note (informative).* `remote-site` is weaker than a passkey (`webauthn`): it proves the owner could read their inbox, not that a person stood at the device, and it trusts the site. That is why it is off by default, and why physical changes need a second opt-in at the device. A device that does not know the time cannot accept decisions.

> *Note (informative).* **In the templates.** The Python template offers `ask_owner(title, change, apply)`; the ESP32 starter offers a waiting action to its owner, alongside the device's button, with `CONFIG_HEART_MONITOR_APPROVALS`. Both are off by default, both verify every decision as HC 13.7.1(7) says, and both offer physical changes only with a further setting (`MONITOR_APPROVALS_PHYSICAL`, `CONFIG_HEART_MONITOR_APPROVALS_PHYSICAL`). The ESP32 records an approval from the site as `presenceMethod: remote-site`, so its history shows it was approved from afar, and offers only actions on `public` or `internal` signals.

### 7.2 Owner requests: changing a setting from the site

The owner may change a setting that the device offered (Section 5.3), from the device's page. The site never invents a change and never sends one on its own: it relays one choice of the owner, signed.

1. **HC 13.7.2(1)** *[Advanced]* **Both sides opt in.** A site shall send an owner request only for a setting the device offered in its last report, with a value inside that setting's `min` to `max` and on its `step`, only while the owner has turned on "Let me change settings from this site" on the device's page, and only when the site has a signing key (test `P4-HUB-REQUEST`).
2. **HC 13.7.2(2)** *[Advanced]* **The owner confirms with a fresh emailed code.** A site shall send an owner request only after the signed-in owner enters a code the site emailed to the owner's primary address for that request, bound to the device, the setting and the value (test `P4-HUB-REQUEST`). **HC 13.7.2(2)(a)** *[Advanced]* A site shall refuse a value outside `min` to `max`, or off the `step`, before any code is sent (test `P4-HUB-REQUEST`).
3. **HC 13.7.2(3)** *[Advanced]* **The device gets it in the reply to its next report.** A site shall deliver a confirmed owner request in the answer to the device's next report as `"requests": [{"requestId", "device", "setting", "value", "at", "signature"}]`, where `value` is a string, `at` is the time the site sends it, and `signature` is the site's Ed25519 signature (base64url) over the RFC 8785 JSON of the other five fields; it shall send at most 4 requests in one answer, at most 30 requests per device in any 24 hours, and none more than 10 minutes after it was confirmed, when it expires (test `P4-HUB-REQUEST`).
4. **HC 13.7.2(4)** *[Advanced; upgrades HC 6.3.6(2)(b)]* **The device checks everything again.** A device shall apply an owner request only if all of these hold, and otherwise refuse it (test `P4-HUB-DEVICE`):
   - it is signed with the site key the device pinned at hello (HC 13.3(4));
   - it names this device;
   - `at` is at most 300 seconds old by the device's clock;
   - the device has not seen this `requestId` before;
   - the setting is one the device offers;
   - the value is inside the device's own range for it.

   **HC 13.7.2(4)(a)** *[Advanced; upgrades HC 6.2.3(7), HC 6.3.6(2)(c)]* A device shall apply an owner request as `PUT /heart/v1/properties/{setting}` with `{"value"}`, the value read as a number: a person's Action with presence `remote-site`, through its own gate and guards, gated, digested and allowlisted exactly as any other write of that property; for a `physical` setting only when the owner turned on `remoteSitePhysical` on the device itself (test `P4-HUB-DEVICE`).

   > *Note (informative).* The device may still refuse a request that passes every check, for example when its own gate or guards say no.
5. **HC 13.7.2(5)** *[Advanced]* **It says what happened.** A device shall report the outcome of each owner request it received in its next report, as `"results": [{"requestId", "status": "applied" | "refused", "detail"}]` (`detail` at most 200 characters) (test `P4-HUB-DEVICE`).

   > *Note (informative).* The page shows the result next to the request.

## 8. Privacy rules

**HC 13.8(1)** *[Advanced]* A device shall report nothing to any monitor site until its maker or owner turns reporting on at the device (test `P4-HUB-DEVICE`).

> *Note (informative).* Watching is the owner's choice. The templates default to `https://heartcortex.ai` with reporting off.

**HC 13.8(2)** *[Advanced]* A site shall show a device's page, and its data (`GET /device/{id}`, `GET /v1/devices/{id}`), only to its owner until the owner shares it: by a secret link, which a new link replaces, or publicly to anyone who knows the device ID; and shall answer anyone else exactly as for a device that does not exist (test `P4-HUB-PAGES`).

**HC 13.8(3)** *[Advanced]* A site shall keep a device's data no longer than this table says (test `P4-HUB-PAGES`):

| Data | Kept |
|---|---|
| What hello gave (the ID, the two hashes, the template) of a device that has no owner | 30 days after the hello, or after the forget |
| The latest report's values (HC 13.5(2)), the latest `figures` and `settings` | Until the next report replaces them, or the device is forgotten |
| The values of `figures` | Two days, for Ask AI (Section 6.1) |
| Alerts | 90 days after the report that last changed them |
| Approval requests and owner requests, with their decisions and results | Until they lapse: an approval request at its `expiresAt` (at most 7 days after it arrived, HC 13.7.1(9)), an owner request 10 minutes after it was confirmed (HC 13.7.2(3)). A decision does not end the record. |

> *Note (informative).* For the 30-a-day limit of HC 13.7.2(3) a site may keep, for 24 hours, the time of each confirmed owner request, and nothing else of it. A result that arrives after its request lapsed is ignored.

**HC 13.8(4)** *[Advanced]* A site shall let the owner forget a device at any time, and shall then delete its page, alerts, approval requests, owner requests, figures, settings, name and owner, keeping only what hello gave it (test `P4-HUB-PAGES`).

> *Note (informative).* After a forget the device can be registered again with its claim code (HC 13.4(4)).

**HC 13.8(5)** *[Advanced]* A site shall keep its signing key as a secret of the site, never in its database (not executable: inspection of the site's deployment).

**HC 13.8(6)** *[Advanced]* A site shall store device keys, sign-in codes and session tokens only as hashes (keyed by a server secret, for sign-in codes and session tokens), never in a form that can be used to report or sign in (test `P4-HUB-PAGES`).

**HC 13.8(7)** *[Advanced]* A site that lets owners connect AI models (Section 6.1) shall keep their API keys encrypted at rest, show them again only by their last four characters, never send them to a device, and use them only for that owner's own devices (test `P4-HUB-PAGES`).

**HC 13.8(8)** *[Advanced]* A site's Ask AI (Section 6.1) shall read a device's data only through read-only tools, and shall make no change to the device: a change is still the owner's request of Section 7.2 (test `P4-HUB-PAGES`).

> *Note (informative).* Why each rule is there:
>
> | Rule | Why |
> |---|---|
> | Reporting off until turned on (HC 13.8(1)) | Watching is the owner's choice |
> | Nothing stored until the owner registers the device (HC 13.5(5)) | An unregistered device leaves no trace beyond its hello |
> | Only public fields, only those listed (HC 13.5(1), HC 13.5(2)) | Health never needs the private data |
> | Figures are published data (HC 13.5.3(1)(a)) | A figure such as a room temperature can say when people are home |
> | Pages private by default (HC 13.8(2)) | Even "healthy at 3 a.m." can reveal when people are home |
> | Short retention (HC 13.8(3)) | Keep what helps; nothing more |
> | Forget at any time (HC 13.8(4)) | Their data, their choice |
> | Approval requests only when turned on, in plain words chosen by the device (HC 13.7.1(8), HC 13.7.1(9)) | The owner sees what they decide on; nothing else leaves the device |
> | Signing key outside the database (HC 13.8(5)) | A stolen database cannot forge approvals |
> | Keys, codes and tokens only as hashes (HC 13.8(6)) | A stolen database cannot be used to report or sign in |
> | AI keys encrypted, never sent to a device (HC 13.8(7)) | A key is the owner's, and a device or another owner never holds it |
> | Ask AI reads only, and only recommends (HC 13.8(8)) | A model's answer is never a command |

## 9. Running your own monitor site *(informative)*

The code in `heart-monitor/` is a single Cloudflare Worker file, with its data in two Amazon DynamoDB tables (`heartaispec-user` and `heartaispec-monitor` on `heartcortex.ai`). Anyone can run it under their own domain, change its look, or write a different site that follows this profile. A site that offers approvals also needs its own Ed25519 signing key, kept as a secret (`SITE_SIGNING_KEY`). Devices are pointed at a site by one setting, `monitor_url`, and a device with the `monitoring` module can be moved to another site through the API. Templates default to `https://heartcortex.ai`, with reporting **off** until the product maker turns it on.

## 10. All requests

| Request | Who | What |
|---|---|---|
| `POST /v1/devices/{id}/hello` | Device | Introduce itself (Section 3) |
| `POST /v1/devices/{id}/report` | Device, with its key | Report (Section 5) |
| `GET /login`, `POST /login` | Anyone | Ask for a sign-in code by email |
| `POST /login/verify` | Anyone with the code | Sign in |
| `POST /logout` | Owner | Sign out |
| `GET /account` | Owner | Email addresses and signed-in browsers |
| `POST /account/email/add`, `.../verify`, `.../primary`, `.../remove` | Owner | Manage addresses |
| `POST /account/sessions/signout` | Owner | Sign out one browser, or all the others |
| `GET /register`, `POST /register` | Owner | Register a device |
| `GET /devices` | Owner | My devices |
| `GET /device/{id}` | Owner, or as shared | The device page |
| `POST /device/{id}/share` | Owner | `private`, `link` or `public` |
| `POST /device/{id}/forget` | Owner | Delete everything about the device |
| `POST /device/{id}/approvals` | Owner | Turn approval requests on or off |
| `POST /device/{id}/approve`, `.../approve/verify` | Owner, with an emailed code | Approve one waiting change |
| `POST /device/{id}/deny` | Owner | Deny one waiting change |
| `POST /device/{id}/requests` | Owner | Turn changes from this site on or off (Section 7.2) |
| `POST /device/{id}/ask` | Owner | Ask the owner's own AI model about the device (Section 6.1) |
| `GET /account/ai`, `POST /account/ai/add`, `.../test`, `.../remove` | Owner | Connect AI models with the owner's own API keys (Section 6.1) |
| `POST /device/{id}/request`, `.../request/verify` | Owner, with an emailed code | Change one setting the device offered |
| `GET /v1/devices/{id}` | Owner, or as shared | The page's data as JSON, for apps and other sites |

The same sign-in is available as JSON, for programs and pages that use script: `POST /api/auth/start {email, turnstile}`, `POST /api/auth/verify {email, code}`, `POST /api/auth/signout`, `GET /api/me`, `GET /api/me/sessions`, `POST /api/me/sessions/signout {id | all_others}`, and `POST /api/me/emails/start | verify | primary | remove {email, code?}`.

> *Note (informative).* The device requests (hello and report) are the protocol of Sections 3 and 5. The other requests are how heartcortex.ai's open code offers Sections 4 to 8 to a person; another site may offer them in another way.

**HC 13.10(1)** *[Advanced]* A site shall refuse every form and every JSON request that changes anything, apart from the device requests, unless it comes from a page of the same site (test `P4-HUB-PAGES`).

**HC 13.10(2)** *[Advanced]* A site shall escape every text that comes from a device or a person before it shows it on a page, and its pages shall run no script except the human check on its sign-in pages (test `P4-HUB-PAGES`).

> *Note (informative).* On heartcortex.ai, forms are plain HTML, and the menu (a "hamburger" button at the top right) needs no script either. The JSON requests accept only JSON, and never from another site.

## 11. Threats *(informative)*

| Threat | Defence |
|---|---|
| Someone registers a device that is not theirs | They need the claim code, which only the person holding the device has. 100 random bits, and five tries an hour (HC 13.4(1), HC 13.4(2)). |
| Someone guesses device IDs to find pages | Pages are private unless shared. An unshared page and a missing one look the same (HC 13.8(2)). |
| Someone says hello first with a device's ID | IDs are random and made on the device, so nobody knows one before its first hello. A second hello with different hashes is refused (HC 13.2(1), HC 13.3(2)). |
| Someone sends false reports for a device | Reports need the device key. The site keeps only its hash (HC 13.5(5), HC 13.8(6)). |
| A device leaks private data in a report | The site refuses non-public envelopes, and keeps only the listed fields (HC 13.5(1)(a), HC 13.5(2)) |
| Someone guesses a sign-in code | 15 wrong codes a day and 50 in 30 days for each address, counted before comparing, so parallel guesses do not help. Per-network limits and a human check slow down bulk attempts (Section 4.1). |
| Someone uses the site to email strangers | A human check, 5 codes an hour per address, a 24-hour pause after 30 requests, and per-network limits (Section 4.1) |
| A stolen session cookie | Scripts cannot read it. The owner can see every signed-in browser and sign it out, and is emailed when a new browser or country signs in. A stolen session cannot move approval codes to another inbox: making an address primary needs a code sent to the current primary (Section 4.1). |
| Someone learns which addresses have accounts | Adding an address sends the code first and only then says it belongs to another account. Signing in does answer differently for a new address (a known gap, kept small by the human check and the limits). |
| A monitor site is hacked | It holds no device keys, no claim codes and no private data (HC 13.4(5), HC 13.8(6)). It can show false health. It can never start a change on a device (HC 13.5(4)). If the attacker also has the site's signing key, and its owner turned approvals on, they could approve a change the device itself asked about, matching its exact digest, before it expires; physical changes only where the owner also allowed that at the device. The device's own gate, guards and limits still apply (HC 13.7.1(7)). |
| Someone replays or changes a decision on the way | Each decision is signed by the pinned site key, covers the digest, and is refused after 300 seconds (HC 13.7.1(7)). |
| Someone approves a change with a stolen session | Approving needs a fresh code from the owner's primary inbox, bound to that change (HC 13.7.1(11)). |
| Text from a device is used to attack a page | Everything shown is escaped, and pages allow no scripts (HC 13.10(2)) |

## 12. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Passkey sign-in** | Email codes are only as safe as the inbox. Passkeys should be offered next. |
| **"Explain this alert"** | A button that asks a model through the site's Reasoning Gateway, within a budget |
| **Changing the site key** | A site that must replace `SITE_SIGNING_KEY` needs every device to pin again, which a device with the `monitoring` module does after `PUT /heart/v1/monitoring` with the same address and the new key. A statement signed by the old key, as in API Standard 10.1, would let every device follow by itself. |
| **Signed reports** | Devices with an identity key (API Standard 10.1) could sign reports, so a site could prove where they came from |
| **More templates** | Reporting is in the Python and ESP32 templates first |
| **Sharing with named people** | Families and teams need to share without making a page public |
