# HEART-CORTEX Security Rules Explained 1.0

**Six specific attacks, and the rules that close the gaps they use**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Track:** Track 2: "In one minute", "How to read this", S3, S4, S5 and S6. Track 3 adds S1 and S2. Section 7 is background.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in the [API Standard](HEART-API-Standard-1.0.md), [Part 4](HEART-Part-4-Connections-1.0.md), [Part 5](HEART-Part-5-Privacy-1.0.md) and [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md); where this explanation and a rule differ, the explanation is wrong and is to be reported. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute

Six attacks need no bug in anyone's code, only a rule with a gap. HEART's rules close these gaps, and the **HEART-Rating** tool (`heart-rating/`) tests each one. The full list of threats is [Part 6, Section 10](HEART-Part-6-Human-Control-and-Safety-1.0.md); Section 10.1 there takes a capable AI as the adversary.

| # | Attack | Worst outcome without the rule | Rule that stops it |
|---|---|---|---|
| **S1** | An AI agent uses a person's login to approve | The AI approves its own risky actions | Approvals prove a person; AI agents are never people |
| **S2** | Power is gained through "standing orders" | A rule set up today switches machines on later with nobody asked | Changes to authority are destructive; deferred actions keep their author |
| **S3** | A login token is captured and reused | One bad device uses everyone's logins on every other device | Tokens name one system and are bound to their holder; the Gateway never forwards them |
| **S4** | An impostor pretends to be a device | It collects logins and commands meant for the real device | Every Connected and Full device has its own key and signs its Card (see HC 4.7.2(1), HC 4.7.2(5)); claiming is a key exchange |
| **S5** | MQTT commands are sent or replayed by anyone who may publish | A recorded command is played back at the worst moment | Every MQTT command is signed, fresh and checked like HTTP |
| **S6** | Receipts or hashed fields reveal private values | A reader guesses heart rates or email addresses from their hashes | Salted commitments and keyed hashes |

Attacks on what the AI sees and hears (text in view, spoofed sensors, cloned voices) are in [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md).

---

## How to read this

Each attack has one box: **the gap**, **the attack**, and **why the rule closes it**. **Rule** points to the exact rule; **Test** names the HEART-Rating tests (Part 9, Section 6.7).

---

## S1. An AI agent uses a person's login to approve

> **The gap.** If a login token were enough, an AI assistant holding its owner's token could approve its own risky suggestions.
> **The attack.** A homeowner connects an assistant to their smart home with their own login. A web page tells it to unlock a door, which waits for a person; the assistant approves with the owner's token.
> **Why the rule closes it.** An approval carries proof of presence (passkey, phone or device button) for the digest of exactly that action, so a token alone approves nothing. A token given to an agent is always `ai` and never approves.

**Rule:** Part 6, Sections 3.2 and 3.4; Part 4, Section 6.4. **Test:** `SEC-05-AGENT-NOT-HUMAN`, `SEC-07-PRESENCE-REQUIRED`.

---

## S2. Power is gained through "standing orders"

> **The gap.** A Playbook, schedule, higher autonomy ceiling, trusted peer, new model or maintenance window decides what may happen later without a person. If these were ordinary writes, an AI that may not start a motor could create an order that does.
> **The attack.** A facilities AI may add Playbooks, "because it only adds rules". Misled by a maintenance log, it adds: *"When the temperature exceeds 18 °C, open all fire dampers."*
> **Why the rule closes it.** Every change to authority is `destructive`, so a person adopts it with proof of presence; a schedule passes the gate again as its author; a Playbook runs only its adopted capability; what an AI creates stays `proposed`.

**Rule:** Part 6, Sections 4.1 and 4.2; OpenAPI `x-heart-risk`. **Test:** `SEC-06-AUTHORITY-CHANGE`.

---

## S3. A login token is captured and reused

> **The gap.** A token that names no system works everywhere; one not tied to its holder works for whoever copies it; a Gateway that forwarded tokens would hand them to any system that joined.
> **The attack.** A cheap smart plug in a building is hacked, joins the Gateway, and replays the facilities dashboard's token against the boiler controller.
> **Why the rule closes it.** Each token names one system (`aud`) and is bound to its holder's key (DPoP or mTLS), so a copy is useless. The Gateway gets a new token per system and signs its headers; on a Unix socket each side checks the other process.

**Rule:** Part 4, Sections 6, 9.3 (Gateway rules 1 to 3) and 9.4. **Test:** `SEC-01-HEADER-FORGERY`, `SEC-02-TOKEN-AUDIENCE`, `SEC-03-TOKEN-EXPIRED`, `SEC-04-TOKEN-BINDING`, `SEC-11-SOCKET-PEER`.

---

## S4. An impostor pretends to be a device

> **The gap.** TLS protects nothing if a client cannot tell whether `192.168.1.40` really is the boiler, and local devices have no public name, so makers switch checks off. An unsigned Card or a guessable claim code does the same.
> **The attack.** A computer plugged into a factory network serves a copy of a real machine's Card and waits for engineers' tokens.
> **Why the rule closes it.** Every Connected and Full device has its own key and signs its Card (see HC 4.7.2(1) and HC 4.7.2(5) for Basic); claiming is a key exchange (CPace), so the code is not sent over the network (see HC 4.7.2(3) for the local exception); certificates are checked against a known authority or the key recorded at claim, never trusted on first use outside the claim step (see HC 4.7.2(4)).

**Rule:** Part 4, Sections 7.2 and 7.3; Part 3, Section 14 rule 8 (claiming). **Test:** `SEC-08-SIGNED-CARD`, `P4-TLS-SERVER`, `P4-TLS-CLIENT`, `P4-CLAIM-PAKE`.

---

## S5. MQTT commands are sent or replayed by anyone who may publish

> **The gap.** A broker says only who may publish on a topic, not who sent a command, with what rights, or whether it is fresh.
> **The attack.** A monitoring service's broker credentials leak. An attacker records "start conveyor" and plays it back during a maintenance shutdown.
> **Why the rule closes it.** Every MQTT command carries a token for that device, is signed over its content, a unique ID and an expiry at most 60 seconds ahead, is checked as over HTTP, and is refused if expired or seen before. Commands are never retained on the broker, and a device too small to check signatures takes no MQTT commands: it is commanded through a Gateway.

**Rule:** Part 4, Section 11. **Test:** `SEC-10-MQTT-COMMANDS` (hands-on).

---

## S6. Receipts or hashed fields reveal private values

> **The gap.** A plain SHA-256 of short data can be guessed: hash every heart rate from 30 to 220 and see which matches a receipt. A plain hash of an email address can be looked up the same way.
> **Why the rule closes it.** A receipt holds a salted commitment, the salt going only to the recipient; the Valve's `hash` is keyed (HMAC-SHA-256) with a secret that never leaves the system.

**Rule:** Part 5 (API Standard 4.5). **Test:** `SEC-09-RECEIPT-COMMITMENT`.

---

## 7. Known limits

Lower risks the rules reduce but do not remove.

| Limit | Risk | What reduces it |
|---|---|---|
| Someone with full control of a device can rewrite its whole audit chain | Tampering on that device goes unnoticed | Audits sent off the device are signed with its identity key (HEART Command Center 1.0, Section 3 rule 9); keep copies off the device |
| Card and custom-command descriptions from other systems reach AI models | A malicious description could steer an AI ("tool poisoning") | Everything from other systems goes to a model as `untrusted` context (Part 6, Section 5.2) |
| The public Card shows the software version | Helps attackers find unpatched devices | Signed updates and the software policy (API Standard 13.2); keep devices updated |
| Anyone with the `heart.tend` scope can press Stop repeatedly | Nuisance: automatic action keeps stopping | Stop is logged with its caller, and every operation is rate-limited per client (API Standard 5) |
