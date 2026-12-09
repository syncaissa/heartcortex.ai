# HEART-CORTEX Part 6: Human Control and Safety

**Who is in charge, and how harm is prevented**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 Candidate
**Read first:** [Part 1: Basics](HEART-Part-1-Basics-1.0.md) and [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md).
**Track:** Track 1: "In one minute" and Section 9. Track 2 adds Sections 2.1 to 2.4 (the human column of 2.3), 3, 10 and 12. Track 3 adds all of 2.3, Sections 4 to 8, and 9.1 to 9.6.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 1, 9.2, 9.3, 9.4, 9.5, 9.6, 10 and 11 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, Path to 1.0 final).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

Part of the [HEART-CORTEX Standards Family](HEART-Standards-Family.md). Its security rules are explained in [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md).

---

## In one minute *(informative)*

Part 2 says **how much** a system may do on its own. This part says **how that freedom is controlled**.

Seven rules keep people in charge:

| # | Rule | In one sentence |
|---|---|---|
| 1 | **One gate** | Every action, whoever asks for it, passes the same check. |
| 2 | **Risky means a person** | Destructive and physical actions need a person to say yes. |
| 3 | **A person, really present** | Saying yes needs proof that a person is there, approving this exact action. A login alone is not enough. |
| 4 | **No back doors to power** | Anything that gives power for later, such as a new Playbook, counts as risky. |
| 5 | **Models suggest, systems decide** | Nothing an AI says is ever carried out directly. |
| 6 | **Stop always works** | On every system that can act on its own (A3 and above), one command halts all automatic action, at once, with no approval and no internet. |
| 7 | **Stay out of safety** | A HEART never sits in a safety circuit or a control loop. The product stays safe without it. |

These rules apply at every Autonomy Level. **No setting can loosen them.** Settings can only make them stricter.

---

## 1. Why this part matters *(informative)*

A HEART can act: restart a service, change a setting, switch a motor. That is useful, and it is dangerous. Three things can go wrong:

1. **An AI makes a mistake.** It misunderstands a request, or is tricked by text hidden in a log or an email (*prompt injection*).
2. **Someone pretends to be someone else.** A program, or an AI agent, uses a person's login.
3. **Small permissions add up.** Something allowed to do a small thing uses it to gain a bigger power later.

This part closes all three, with rules that are checked by the system itself, never by the AI.

---

## 2. The approval gate

### 2.1 How risky is the action?

Every action has a **risk** (Part 3):

| Risk | Meaning | Example |
|---|---|---|
| `read` | Looks only | Read a temperature |
| `write` | Changes something that can be undone | Change a setting, clear a cache |
| `destructive` | Hard or impossible to undo | Delete data, factory reset, install firmware |
| `hazardous` | As defined in [Part 1, Section 5.4](HEART-Part-1-Basics-1.0.md) | Start moving near people, lift a load, open a valve under pressure, fire a thruster |

An action that **moves, heats, powers or switches** something in the real world is also marked **physical**. A `hazardous` action is always physical, and is never carried out in one step (Section 9.3).

### 2.2 Who is asking?

Every request comes from one of four kinds of **initiator**:

| Initiator | Meaning |
|---|---|
| `human` | A person |
| `ai` | An AI model, an AI agent, or anything interpreted from plain language |
| `peer` | Another system |
| `rule` | A Playbook (a rule a person adopted in advance) |

The kind comes from the login token's `heart_caller` claim, set by the owner's login service, never chosen by the caller (Part 4). A token without it counts as `peer`; one without `heart_clearance` has clearance `public`, and one without `scope` holds no scope: the least access (Part 4, Section 6.1, the token table and HC 4.6.1(1)). A token given to an AI agent always counts as `ai` (Section 3.4). Anything interpreted from plain language counts as `ai`, **even when no AI model was used**, because any interpretation can be wrong.

### 2.3 The gate

`POST /heart/v1/capabilities/{name}/invoke` creates an **Action** (Part 3, Section 3.6, gives its fields and its states). The answer is `200` with a finished Action, or `202` with a `Location` header if it is still running or waits for approval. With `dryRun: true` the system reports what would happen and changes nothing. The client can choose the Action's ID with `actionId`, so that a person can prove presence for it in the same request (Section 3.6, rule 1, HC 6.3.6(1)(b)).

**HC 6.2.3(5)** *[Advanced]* The system shall pass every Action, whatever its initiator, first through the mode table and then through the risk table of this section, in that order, and shall carry out the Action only when both tables allow it (tests `P6-MODE`, `P6-GATE`). **HC 6.2.3(5)(a)** *[Advanced]* No configuration value shall make the outcome of either table looser, for any risk and initiator, than the tables below state (tests `P6-GATE`, `P6-ALLOWLIST`).

> *Note (informative).* "Ask a person", in both tables, is defined in Section 12: the Action waits in `awaiting-approval` (`202`) and runs only after a person's approval with proof of presence. Configuration can make the outcome stricter, never looser: an owner can require approval for every `write`, but cannot let an AI run a destructive action on its own. A common mistake is to let the allowlist answer before the mode: in `suggest` the allowlist does not apply.

**First, the mode.** A Full system has an autonomy mode, which follows from its current level (Part 2, Section 7). A system without the `control` module behaves as `act`. The mode table applies to every Action that is not `read`:

| Mode | `ai`, `peer` or `rule` initiator | `human` initiator |
|---|---|---|
| **HC 6.2.3(11)** *[Advanced]* `observe` (and after Stop) | The system shall refuse the Action with `409 autonomy-stopped` | The system shall pass the Action on to the risk table (test `P6-MODE`) |
| **HC 6.2.3(12)** *[Advanced]* `suggest` | The system shall ask a person, whatever the allowlist says | The system shall pass the Action on to the risk table (test `P6-MODE`) |
| **HC 6.2.3(13)** *[Advanced]* `act` | The system shall pass the Action on to the risk table | The system shall pass the Action on to the risk table (test `P6-MODE`) |

**Then, the risk table.** Each row is one rule: what the system does with an Action of that risk, for each initiator. "Allowlisted" is defined in Section 12 and checked as HC 6.2.3(3) and HC 6.2.3(21) say.

| Risk | `rule` | `ai` | `peer` | `human` |
|---|---|---|---|---|
| **HC 6.2.3(14)** *[Advanced]* The system shall, for risk `read`: | run it | run it | run it | run it (test `P6-GATE`) |
| **HC 6.2.3(15)** *[Advanced]* The system shall, for risk `write`: | run it if allowlisted, otherwise ask a person | ask a person, unless allowlisted while the current level is 5 (HC 6.2.3(21)) | ask a person, unless allowlisted | run it (test `P6-GATE`) |
| **HC 6.2.3(16)** *[Advanced]* The system shall, for risk `destructive`: | ask a person | ask a person, always | ask a person | run it with proof of presence in the request (HC 6.3.6(3)), otherwise ask another person (test `P6-GATE`) |
| **HC 6.2.3(17)** *[Advanced]* The system shall, for risk `hazardous`: | refuse it with `403 capability-not-allowed` | ask a person, then arm and fire (HC 6.3.6(10) to (15), (6.7) and (6.8) [Section 3.6, rule 6]) | ask a person, then arm and fire (HC 6.3.6(10) to (15), (6.7) and (6.8) [Section 3.6, rule 6]) | arm it with proof of presence, then fire it (HC 6.3.6(10) to (15), (6.7) and (6.8) [Section 3.6, rule 6]) (tests `P6-GATE`, `P6-HAZ-NOAUTO`) |

**Physical actions.** **HC 6.2.3(18)** *[Advanced]* The system shall apply the `destructive` row of the risk table to a `physical` Action whose initiator is `ai` or `peer` and whose risk is not `hazardous` (test `P6-PHYSICAL`).

> *Note (informative).* A person's own physical action needs proof of presence like a destructive one, unless a human envelope covers it (HC 6.3.6(3), HC 6.2.3(23)). A Playbook runs a physical action only if it was adopted as physical (HC 6.4.2(2)(d)).

**The allowlist** is the owner's list of `write` targets that may run without asking each time: the control policy's `allowlist`.

**HC 6.2.3(3)** *[Advanced]* The system shall treat an Action as allowlisted only when one entry of the control policy's `allowlist` meets all three of these conditions (test `P6-ALLOWLIST`):

1. **HC 6.2.3(3)(a)** *[Advanced]* the entry names the Action's target: a capability name, an operation as `"METHOD /path"`, or `property:<name>` for a property's value ("One value, one target" below) (test `P6-ALLOWLIST`);
2. **HC 6.2.3(3)(b)** *[Advanced]* the entry lists the Action's initiator kind in its `initiators` (test `P6-ALLOWLIST`);
3. **HC 6.2.3(3)(c)** *[Advanced]* the entry has an `envelope` (HEART Core, Section 7.4) that holds every argument the Action changes: each named argument within `min` and `max`, no step larger than `maxStep` from the current value, at most `maxPerDay` automatic changes of that target in any rolling 86 400 seconds, and at least `cooldownSec` seconds since the last automatic change of that target ended (HEART Core, Section 7.4, counts them per Trial); the system shall not change automatically an argument that the entry's envelope does not name (test `P6-ALLOWLIST`). Exception: a target that takes no input values needs no envelope.

**HC 6.2.3(19)** *[Advanced]* The system shall not treat a `destructive` Action as allowlisted (tests `P6-GATE`, `P6-ALLOWLIST`).

**HC 6.2.3(20)** *[Advanced]* The system shall not treat a `physical` Action as allowlisted (tests `P6-PHYSICAL`, `P6-HUMAN-ENVELOPE`, `P6-PLAYBOOK-ENTRY`). Exceptions: (1) the own entry of a Playbook adopted as physical, for that Playbook's runs (HC 6.4.2(2)(d)); (2) a human envelope, for a `human` Action (HC 6.2.3(23)).

**AI and the allowlist.** **HC 6.2.3(21)** *[Advanced]* The system shall treat an Action whose initiator is `ai` as allowlisted only while its current level (Pulse `autonomy.current`, Part 2) is 5; while the current level is below 5, an `ai` Action that is not `read` asks a person (tests `P6-MODE`, `P2-A4-4`).

> *Note (informative).* This is what separates A4 from A5 (Part 2, Section 4).

**Changing the allowlist.** The allowlist is part of the control message (read with `GET /heart/v1/tending/autonomy`). A person changes it whole with `PUT /heart/v1/tending/allowlist`, or one target's entries with `PUT /heart/v1/tending/allowlist/{target}` and `DELETE /heart/v1/tending/allowlist/{target}` (scope `heart.admin` for all three; Part 3, Section 14, rule 10). Adding or widening an entry is `destructive` (HC 6.4.1(1)); removing or narrowing one is `write` (HC 6.4.1(2); test `P6-ALLOWLIST-TARGET`).

**A Playbook's own entry.** **HC 6.2.3(22)** *[Advanced]* When a Playbook is adopted (`PUT /heart/v1/tending/rules/{id}` with `status: adopted`), the system shall install one allowlist entry for it, with `playbook` set to the Playbook's id, made from the Playbook's envelope, and limited to the Playbook's capability (or to `property:<name>` when that capability writes a property) and to initiator `rule` (HEART Core, Section 7.6; test `P6-PLAYBOOK-ENTRY`). **HC 6.2.3(22)(a)** *[Advanced]* The adopting Action shall carry that entry as `allowlistEntry`, and the Action digest shall cover it (test `P6-PLAYBOOK-ENTRY`). **HC 6.2.3(22)(b)** *[Advanced]* The system shall match that entry only to that Playbook's runs, and shall remove it when the Playbook is removed or suspended (test `P6-PLAYBOOK-ENTRY`). **HC 6.2.3(22)(c)** *[Advanced]* The allowlist operations (`PUT` and `DELETE` on `/heart/v1/tending/allowlist`) shall not change a Playbook's own entry (tests `P6-ALLOWLIST-TARGET`, `P6-PLAYBOOK-ENTRY`).

> *Note (informative).* So the one approval with presence that adopts the Playbook approves exactly that entry. The entry may cover a physical action only for a Playbook adopted as physical (HC 6.4.2(2)(d)).

**The human envelope.** A person's own `physical` change needs proof of presence (HC 6.3.6(3)). **HC 6.2.3(6)** *[Advanced]* An owner may add a **human envelope**: an allowlist entry whose `initiators` is exactly `["human"]`, with an `envelope` as any entry has (test `P6-HUMAN-ENVELOPE`).

> *Note (informative).* A human envelope is for routine changes, such as a thermostat's setpoint changed from work or a greenhouse valve on a schedule the owner keeps. The owner approves it once, with proof of presence.

1. **HC 6.2.3(23)** *[Advanced]* The system shall run, without fresh proof of presence, a `human` Action that is `write` and `physical` when a human envelope covers it: the entry names its target, every argument it changes is within `min`, `max` and `maxStep`, and the `human` changes of that target under that entry, counted for all people together, stay within `maxPerDay` in any rolling 24 hours and at least `cooldownSec` seconds apart (test `P6-HUMAN-ENVELOPE`). Otherwise the Action needs proof of presence as HC 6.3.6(3) says.
   - **HC 6.2.3(23)(a)** *[Advanced]* The system shall apply a human envelope only to an Action whose initiator is `human` (a person's token, also through a HEART Gateway, API Standard 8.2), never to an `ai` Action made for that person, and only when the token carries the operation's scope (test `P6-HUMAN-ENVELOPE`).
2. **HC 6.2.3(2)** *[Advanced]* The system shall refuse, with `400 invalid-request`, an allowlist entry whose `initiators` lists `human` together with `rule`, `ai` or `peer` (test `P6-HUMAN-ENVELOPE`). **HC 6.2.3(2)(a)** *[Advanced]* A human envelope may name a physical capability or a physical property (`property:<name>`). Exception to HC 6.2.3(9)(a).
3. Adding or widening a human envelope widens the allowlist, so it is `destructive` (HC 6.4.1(1)): the owner, with `heart.admin`, proves presence once, in that request. Narrowing or removing it is `write` (HC 6.4.1(2)). A human envelope never covers a `destructive` Action, such as raising autonomy or starting again after Stop (HC 6.2.3(19)).

> *Note (informative).* Because a human envelope lists `human` alone, it never lets anything automatic act physically.

**One value, one target.** A writable property's value has one identity, the property's name, whatever route changes it:

1. `PUT /heart/v1/properties/{name}` with `{"value"}`;
2. invoking a capability that declares `writes` (below), such as `set_target` or a custom `command` (Part 8, Section 9), with `{"arguments": {"value"}}`;
3. writing a `writable` Signal Table signal, which is the property of the same name (HEART Signal Tables, Section 2);
4. an owner setting from a monitor site, whose `name` is the property's name (HEART Hub 1.0, Section 7.2).

**HC 6.2.3(7)** *[Advanced]* The system shall gate a change of a property's value, by every route of this list, as `PUT /heart/v1/properties/{name}` with risk `write`, and as `physical` when the property, or any capability that writes it, is `physical` (test `P6-PROPERTY-ROUTES`). **HC 6.2.3(7)(a)** *[Advanced]* For such a change, by every route, the Action digest's `operation` shall be `"PUT /heart/v1/properties/{name}"`, with `{name}` percent-encoded as one path segment (HC 3.14(10) and (39) to (42) [API Standard 13.2 rule 10]), and its `arguments` shall be `{"value"}` (test `P6-PROPERTY-ROUTES`). **HC 6.2.3(7)(b)** *[Advanced]* For such a change, by every route, the system shall match only the allowlist entry whose target is `property:<name>`, whose envelope bounds the argument `value` (test `P6-PROPERTY-ROUTES`). **HC 6.2.3(7)(c)** *[Advanced]* The system shall measure the step limit (`maxStep`) from the property's last value that the system wrote or read, by any route (test `P6-PROPERTY-ROUTES`).

> *Note (informative).* The same change therefore has the same digest by every route, one entry with one envelope covers them all, and a physical property stays physical by every route.

- **HC 6.2.3(8)** *[Advanced]* **Declaring `writes`.** A capability that changes one property's value and nothing else shall declare `"writes": "<property name>"`, take exactly one argument, `value` (its `inputSchema` requires `value` and allows nothing else), and have risk `write` (test `P6-PROPERTY-ROUTES`).
  - **HC 6.2.3(8)(a)** *[Advanced]* The system shall refuse, with `400 invalid-request`, a capability definition that declares `writes` and breaks HC 6.2.3(8), or whose `writes` names no writable property of the system (test `P6-PROPERTY-ROUTES`).
  - **HC 6.2.3(8)(b)** *[Advanced]* The Action of a capability that declares `writes` shall carry both `capability` and `writes`, so that an approval screen can recompute the digest (test `P6-PROPERTY-ROUTES`). Its `callers` and `guards` still apply when it is invoked.
- **HC 6.2.3(9)** *[Advanced]* **One entry per value.** The system shall refuse, with `400 invalid-request`, an allowlist entry whose target is `PUT /heart/v1/properties/{name}` or a capability that declares `writes`; an entry for a property's value names `property:<name>` (test `P6-PROPERTY-ROUTES`).
  - **HC 6.2.3(9)(a)** *[Advanced]* The system shall refuse, with `400 invalid-request`, a `property:<name>` entry for a property whose writes are physical (test `P6-PROPERTY-ROUTES`). Exceptions: (1) a human envelope (HC 6.2.3(2)(a)); (2) the own entry of a Playbook adopted as physical, which its adoption installs (HC 6.2.3(22)).

**One exception: the steps of an approved Trial.** Approving the first Action of a Trial (HEART Core, Sections 7.3 to 7.5) approves its whole plan. **HC 6.2.3(10)** *[Advanced]* The digest of a Trial's first Action shall cover, in `arguments`, every step's arguments and the values the undo will restore (test `P6-TRIAL`). **HC 6.2.3(10)(a)** *[Advanced]* The system shall run the later steps and the undo of an approved Trial as Actions whose `approvedBy` names that first Action, without a new approval, and shall check the guards (Section 9.1) of each when it runs (test `P6-TRIAL`). **HC 6.2.3(10)(b)** *[Advanced]* The system shall not run an Action on the approval of another Action (test `P6-TRIAL`). Exceptions: (1) the later steps and the undo of an approved Trial (HC 6.2.3(10)(a)); (2) the steps of an approved mission (HC 3.14(61) and HC 3.14(62) [Part 3, Section 14, rules 26.2 and 26.3]); (3) the steps of an approved agent Plan, through the `plan` presence method ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 5.3).

> *Note (informative).* A fleet approval (Section 8.2) is not an exception: each system creates its own Action, and the Gateway's signed approval is that Action's proof of presence (method `fleet`).

### 2.4 Every state change passes the gate

The gate is not only for *capabilities*. **HC 6.2.4(2)** *[Advanced]* The system shall pass every operation of the standard that changes anything (changing a setting, adding a custom command, removing a peer, and every other operation whose risk is not `read`) through the gate of Section 2.3, with the risk the API Standard (Sections 5.1 and 13) and the OpenAPI file (`x-heart-risk`) give it (tests `P6-LIFE-FORCE`, `P6-LIFE-NOWAKE`). **HC 6.2.4(2)(a)** *[Advanced]* Where an operation's risk is `per-item`, the system shall take the highest risk that the request's options give, and an option shall not lower a risk; where Section 4.1 makes an operation stricter, the stricter risk applies (tests `P6-LIFE-FORCE`, `P6-LIFE-NOWAKE`).

> *Note (informative).* Any of these operations can answer `202` with an Action waiting for approval. For example, `POST /heart/v1/lifecycle/factory-reset` is `destructive`, `POST /heart/v1/lifecycle/restart` is `write`, and the same restart with `"mode": "force"` is `destructive`, because it skips saving state. A shutdown of a system that nothing can wake remotely is `destructive` too: it cannot be undone without someone on site (Part 3, Section 14, rule 3).

The same holds for every other route to a capability. **HC 6.2.4(1)** *[Advanced]* A system that offers its capabilities as MCP tools (`endpoints.mcp`; API Standard, Appendix A) shall pass each MCP `tools/call` through the same gate as `invoke`, with the same Action and the same initiator kind (test `P6-MCP-GATE`). **HC 6.2.4(1)(a)** *[Advanced]* When an MCP `tools/call` needs approval, the tool result shall carry the Action `id` in `structuredContent` (test `P6-MCP-GATE`).

---
## 3. Approving: a person, really present

### 3.1 Why a login is not enough

A login token says **which account** is calling. It does not say **who is there**. People connect AI assistants to their accounts, so an assistant may hold a person's token. If a token were enough to approve, an AI could approve its own risky suggestions.

So HEART asks for **proof of presence**: evidence that only a person who is actually there can give.

### 3.2 What an approval needs

1. **A digest.** An approval covers a digest of exactly what will happen: the system, the Action's ID, the operation, its values and whether it is physical (the Action digest, Section 12; HC 6.3.6(1)). **HC 6.3.2(1)** *[Advanced]* An approval screen should not ask a person to approve an Action unless the Action digest it recomputes from the values it shows equals the Action's `digest` (no test yet).
2. **Proof for that digest**, by one of the methods of Section 3.6, rule 2 (HC 6.3.6(2)).
3. **HC 6.3.2(3)** *[Advanced]* **Who may approve.** The system shall accept an `approve` decision (`POST /heart/v1/actions/{id}/decision`, scope `heart.approve`) only from a `human` principal who is not the Action's `initiator`, whatever kind of initiator that is, a person included, and shall refuse any other with `403 capability-not-allowed` (test `P6-APPROVER`). **HC 6.3.2(3)(a)** *[Advanced]* For an Action whose initiator is `ai`, the approver may be the Action's `onBehalfOf` principal, the person the AI acted for (test `P6-APPROVER`).

   > *Note (informative).* The decision takes `approve`, `deny` or `cancel`. A `human` initiator never approves its own Action: it gives proof of presence with the request itself, under an `actionId` it chose (HC 6.3.6(3)). A person's request sent without proof waits for a different person to approve it; to run it alone, the person sends the request again with a new `actionId` and proof, and cancels the waiting Action or lets it expire. Asking and approving thus stay two acts by two principals, and a person alone can still complete their own request in one call.
4. **HC 6.3.2(4)** *[Advanced]* **A time limit.** The system shall give every Action that waits for approval an `expiresAt` (public) when it creates the Action: the creation time plus the control policy's `approvalTimeoutSec`, which is 86 400 seconds (24 hours) when the policy does not set it, and is read as 60 seconds when the policy sets less than 60 (tests `P6-EXPIRE`, `P2-A3-2`). **HC 6.3.2(4)(a)** *[Advanced]* An Action still awaiting approval at its `expiresAt` shall become `expired` and shall not run (tests `P6-EXPIRE`, `P2-A3-2`). **HC 6.3.2(4)(b)** *[Advanced]* The system shall answer an `approve` of an `expired` Action with `409 conflict` (test `P6-EXPIRE`).

**Switch approvals.** The same holds for the brain switch: an approval of a lift, a restore, an extension, a lease policy, a wide cut asked by another, or a key holder change is a WebAuthn assertion over the digest of the exact action, its **canonical action**, read on the person's own app or a hardware key with a screen (HEART Command Center 1.0, Section 6.4 rules 1 and 5; HC 11.6.4(1)). The assertion travels with what it approves, so the system and the witnesses check the person, not the Command Center's word.

### 3.3 What the person sees

Proof of presence is only as good as what the person is shown. An approval screen of a system, app or Gateway that asks a person to approve an Action should show:

- **HC 6.3.3(1)** *[Advanced]* **what** will happen: the operation and its argument values exactly as the Action digest covers them (`operation`, `arguments`; for a Playbook's adoption, the `allowlistEntry` it installs) (no test yet),
- **HC 6.3.3(2)** *[Advanced]* **why** it was suggested (`explanation`), and by whom: the initiator's kind and, for an `ai` initiator, its `onBehalfOf` principal (no test yet),
- **HC 6.3.3(3)** *[Advanced]* whether it is **physical** (`physical: true`) or **cannot be undone** (risk `destructive` or `hazardous`) (no test yet),
- **HC 6.3.3(4)** *[Advanced]* that nothing runs if the person **does nothing**, and when the request expires (`expiresAt`) (no test yet).

> *Note (informative).* Plain words help: the field names are what the screen has to cover, not the words it uses. For an Action with initiator `ai` on a product that claims [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), the approval screen shows a brief the Core builds from a fixed template, and the approval names that brief (that document, Section 4). Limits on how often a person is asked, and neutral wording, are in its Section 5; children, supported decisions and accessible approval in its Section 6.

**HC 6.3.3(5)** *[Advanced]* **Switch approvals: sign what you see.** For every approval of a switch action, and so for every approval that lifts a cut, the approval screen shall show the four items of HC 6.3.3(1) to (4), filled by a fixed, published template from signed log entries only, with the raw entries beside the summary, no text from the requester or any model, and any unmet precondition first, in red (HC 11.6.4(8) [HEART Command Center 1.0, Section 6.4 rule 8]; tests `P6-SIGN-WHAT-YOU-SEE`, `P6-PLAIN-SCREEN`). **HC 6.3.3(6)** *[Advanced]* A system or Command Center shall accept an approval of a switch action only when it is signed on a trusted display (the approver's own HEART app on a second device, or a hardware key with a screen) over the digest whose prefix the requesting page shows. Exception: the owner's own Lift or move request made at the machine with `device-button` (HC 6.3.6(2)(d), HC 14.7.4(42)(i)) is not an approval of another person's action (HC 11.6.4(5) and HC 11.6.4(8) [HEART Command Center 1.0, Section 6.4 rules 5 and 8]; tests `P6-SIGN-WHAT-YOU-SEE`, `P6-PLAIN-SCREEN`).

**HC 6.3.3(7)** *[Advanced]* An approval screen should not approve more than one Action that is `destructive`, `physical` or `hazardous` with one gesture (no test yet).

> *Note (informative).* The standard can make each approval specific and traceable. It cannot make a person read carefully. Batching risky approvals into one tap is the commonest way to make careless approval easy. A fleet command is one Action at the Gateway (Section 8.2), so its one approval is not a batch.

### 3.4 AI agents never approve

A token given to an AI agent (an agent registration, or an `act` claim naming any actor other than a HEART Gateway) is always treated as `ai`, and can never hold the `heart.approve` scope (Part 4). A person working through a HEART Gateway stays a person. Together with proof of presence, this means **software cannot approve, even when it holds a person's login.** Nor can software ask: a request for a lift, a restore, an extension or a policy approval of the brain switch is opened only with a person's own passkey, never with a session, an agent token or a token with an `act` claim, and the proposer never approves it (HEART Command Center 1.0, Section 6.4 rule 7). No call, voice message, video or chat ever approves or hurries a switch action: only signed approvals count (HEART Command Center 1.0, Section 4.5 rule 5). A voice, face, video or spoken code is never proof of presence for any approval, and spoken requests act for a voice principal that is an AI agent ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Sections 5 and 6.3).

### 3.5 Enrolling a passkey or a phone

Proof of presence needs something the person has enrolled on the system: a passkey (`webauthn`) or a phone that confirms CIBA requests (`ciba`). The `presence` module manages them; its rules are Part 3, Section 14, rule 13 (API Standard 13.2, rule 13), explained here (test `P6-PRESENCE-ENROL`):

| Operation | What it does | Risk |
|---|---|---|
| `GET /heart/v1/presence/methods` | Lists the enrolled methods, never their keys | - |
| `POST /heart/v1/presence/methods` | Enrols a method for the calling person | `destructive` |
| `DELETE /heart/v1/presence/methods/{id}` | Removes a method | `write` |

Enrolling gives the power to approve, so it needs proof of presence like any destructive change: from one of the person's own methods, in the same request, or another person's approval. The system's **first** method, while none is enrolled, needs a person at the device: the request comes through the device's local interface, or is confirmed on the device. Removing a method only lowers authority, so it needs no proof, except that a system that has no other way to prove presence (`card.presence.requireMethod`) keeps its last method. With a passkey enrolled, a person can approve a change to a device on a pole or in a pump station from anywhere, without walking to a button.

### 3.6 The approval rules

A token says which account is calling; it does not prove that a person is present (Section 3.1). Binding each approval to exactly what was shown follows the dynamic linking of PSD2 strong customer authentication and FIDO transaction confirmation. These rules keep the numbers of API Standard 6.3, whose section points here: rule *n* below is "API Standard 6.3 rule *n*".

1. **HC 6.3.6(1)** *[Advanced]* **The digest.** The system shall set every Action's `digest`, when it creates the Action, to the Action digest (Section 12) of that Action (test `P6-PRESENCE-ONE-CALL`). **HC 6.3.6(1)(a)** *[Advanced]* Once an Action is `awaiting-approval`, the system shall not change its `digest`, `operation`, `arguments` or `physical`; a change creates a new Action, which needs its own approval (test `P6-PRESENCE-ONE-CALL`).

   **HC 6.3.6(1)(b)** *[Advanced]* **The client chooses the Action ID.** The system shall accept an optional `actionId`, a UUID the client chooses, on every request that can create an Action (any operation whose risk is not `read`), and shall use it as the Action's `id` (test `P6-PRESENCE-ONE-CALL`). Without `actionId`, the system chooses the ID. **HC 6.3.6(1)(c)** *[Advanced]* The system shall refuse an `actionId` that is not a UUID with `400 invalid-request` (test `P6-PRESENCE-ONE-CALL`). **HC 6.3.6(1)(d)** *[Advanced]* The system shall refuse an `actionId` it has already used with `409 conflict`. Exception: a retry with the same `Idempotency-Key` and body returns the original Action (API Standard 5.5) (test `P6-PRESENCE-ONE-CALL`).

   > *Note (informative).* With its own `actionId`, the client knows the digest before it sends the request, so a person can prove presence for it in the same call, and a proof can never be used for a second Action.
2. **Proof of presence.** An `approve` decision carries `presence` (`method`, `digest`, `proof`): proof that a person approved this exact digest. **HC 6.3.6(2)** *[Advanced]* The system shall refuse an `approve` decision that carries no `presence` with `403 presence-required` (tests `P6-PRESENCE`, `SEC-07-PRESENCE-REQUIRED`). **HC 6.3.6(2)(a)** *[Advanced]* The system shall refuse, with `403 presence-invalid`, an `approve` decision whose `presence` does not verify by its `method` in the table below, or covers a digest other than the Action's (test `P6-PRESENCE`). The methods are:

   | `method` | What the person does, and what `proof` holds | Strength |
   |---|---|---|
   | `webauthn` | Confirms with a passkey (fingerprint, face or PIN on their phone, laptop or security key). `proof` is base64url of the JSON `{"credentialId", "authenticatorData", "clientDataJSON", "signature"}` (each base64url) from a WebAuthn assertion with user verification, whose challenge is the 32 raw bytes of the digest, by a credential enrolled for the approver on this system beforehand (Section 3.5) | Strongest. For apps and dashboards |
   | `ciba` | Taps "approve" on their enrolled phone (Section 3.5), which displays the Action. `proof` is the ID token of the OpenID CIBA confirmation, which names the person and whose `binding_message` is the digest | Strong. For remote approval |
   | `remote-site` | Approves on a monitor site the owner registered the device with, such as HEART Hub (HEART Hub 1.0, Section 7.1), after signing in there. `proof` is base64url of the JSON `{"actionId", "digest", "decision", "at", "signature"}`, where `signature` is the site's Ed25519 signature (base64url) over the canonical JSON (RFC 8785) of `{"actionId", "digest", "decision", "at"}`. The same signature also carries an owner's request for a setting the device offered (HEART Hub 1.0, Section 7.2) | Weaker: it proves the owner's inbox, not the person at the device, and trusts the site |
   | `fleet` | Approves a whole fleet command once, at the HEART Gateway, with one of the methods above (Section 8.2). `digest` is the fleet digest, and `proof` is base64url of the JSON `{"fleet", "system", "actionId", "approvedBy", "at", "signature"}`, checked as HC 6.8.2(6) says | As strong as the person's proof at the Gateway, for exactly the command they saw. For fleets of devices |
   | `plan` | Approves one fixed step of an AI agent's Plan that a person approved as a whole, with `webauthn` or `ciba`, through its plan Action ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 5.3). `digest` is the plan digest, and `proof` is base64url of the JSON `{"plan", "version", "index"}`. The system checks it against the Plan it holds: approved, not expired, from the plan's own instance, the step's `actionId` and digest, in order, and not `hazardous` (test `P6-AGENT-PLAN-APPROVAL`) | As strong as the person's proof over the plan, for exactly the steps they saw. For agents |
   | `device-button` | Presses the device's own button within a window, on a person's own request (HC 6.3.6(2)(e) to (h)). The decision records `presenceMethod: device-button` | Strong for being at the device: it proves that someone stood at it within the window, not which person, so the token still says who asked. For machines and appliances, and the local fallback where no passkey is enrolled |

   **HC 6.3.6(2)(b)** *[Advanced]* The system shall accept a `remote-site` proof only when its `signature` verifies with the site key the system pinned at its first hello (HEART Hub 1.0, Section 3), its `digest` is the Action's, and its `at` is at most 300 seconds old (test `P6-REMOTE-SITE`). **HC 6.3.6(2)(c)** *[Advanced]* The system shall not accept a `remote-site` proof for a `physical` Action unless the owner turned on `remoteSitePhysical` on the device itself (`remoteSitePhysical: true` in its `heart.control`, default false) (test `P6-REMOTE-SITE`). A `fleet` proof for a `physical` Action follows HC 6.8.2(5); a `plan` proof for a `physical` or `hazardous` Action follows [HEART Agents 1.1](HEART-Agents-1.1.md), Section 5.3 (HC 16.5.3(4); test `P6-AGENT-PLAN-APPROVAL`).

   **HC 6.3.6(2)(d)** *[Advanced]* The system shall accept `device-button` only on a person's own request (HC 6.3.6(3)) to a system whose Card lists `device-button` in `presence.methods`, sent with `actionId` and `{"method": "device-button"}` and no `digest` or `proof`, and shall refuse it on a decision for another person's Action as an approval that carries no proof, with `403 presence-required` (test `P6-DEVICE-BUTTON`). **HC 6.3.6(2)(e)** *[Advanced]* The system shall keep such a request in `awaiting-approval` with `awaitingPresence: {"method": "device-button", "until"}`, where `until` is `card.presence.buttonWindowSec` seconds (10 to 300, default 60) after the request arrived, and shall run it when the button is pressed before `until` (test `P6-DEVICE-BUTTON`). **HC 6.3.6(2)(f)** *[Advanced]* The system shall let only one request wait for the button at a time, and shall refuse another with `409 conflict` (test `P6-DEVICE-BUTTON`). **HC 6.3.6(2)(g)** *[Advanced]* A press while nothing waits shall do nothing, and after `until` the Action shall wait for another person's approval as any request without proof does (test `P6-DEVICE-BUTTON`). **HC 6.3.6(2)(h)** *[Advanced]* While a request waits for the button, the system should show that it waits, for example with a light, or a display showing the operation (test `P6-DEVICE-BUTTON`).

   > *Note (informative).* `remote-site` and `fleet` trust a site or a Gateway, not the person's own authenticator; that is why each needs the owner's switch on the device itself before it may approve a physical Action.
3. **HC 6.3.6(3)** *[Advanced]* **A person's own request, in one call.** When a `human` request for a `destructive` or `physical` operation carries `actionId` and a `presence` over the digest of the Action that `actionId` names that verifies (or, with `device-button`, is followed by a press within its window), the system shall carry the Action out at once, without a separate approval, and answer `200` with the finished Action, or `202` while it still runs (test `P6-PRESENCE-ONE-CALL`). Exception: a `physical` `write` that a human envelope covers needs no proof (HC 6.2.3(23)).
   - **HC 6.3.6(3)(a)** *[Advanced]* When such a request carries no `presence`, the system shall create the Action in `awaiting-approval`, answer `202`, and run it only after another person's approval (HC 6.3.2(3)) (test `P6-PRESENCE-ONE-CALL`). Exception: a system that keeps no waiting Actions may instead refuse the request with `403 presence-required`.
   - **HC 6.3.6(3)(b)** *[Advanced]* The system shall refuse `presence` sent without `actionId` with `400 invalid-request` (test `P6-PRESENCE-ONE-CALL`).
   - **HC 6.3.6(3)(c)** *[Advanced]* The system shall refuse a request whose `presence` covers any digest other than that of the Action its `actionId` names with `403 presence-invalid` (test `P6-PRESENCE-ONE-CALL`).
   - **HC 6.3.6(3)(d)** *[Advanced]* For an operation that is not a capability, the Action's `result` shall hold the operation's own answer (test `P6-PRESENCE-ONE-CALL`).
   - **HC 6.3.6(3)(e)** *[Advanced]* The system shall accept `actionId` and `presence`, with the meaning of this rule, on every operation of API Standard 13 that can be `destructive` or `physical`, among them `PUT /heart/v1/properties/{name}`, `POST /heart/v1/lifecycle/{operation}` and `PUT /heart/v1/tending/autonomy` (test `P6-PRESENCE-ONE-CALL`).

   > *Note (informative).* This is what "with proof of presence" means in the gate's table.
4. **HC 6.3.6(8)** *[Advanced]* **Saying no is free.** The system shall accept `deny` and `cancel` decisions without `presence` (test `P6-CANCEL-SAFE`).

   > *Note (informative).* They need no proof because they only make the system safer.
5. **HC 6.3.6(9)** *[Advanced]* **Cancelling running work.** The system shall accept `cancel` of a `running` Action whose `cancellable` is `true`: the Action moves to `cancelling`, the work stops at its next safe point (Section 12), and the Action then moves to `cancelled` and keeps its `progress` (test `P6-CANCEL-SAFE`). **HC 6.3.6(9)(a)** *[Advanced]* A cancel shall not undo work already done (test `P6-CANCEL-SAFE`). **HC 6.3.6(9)(b)** *[Advanced]* The system shall answer a `cancel` of a `running` Action whose `cancellable` is `false` with `409 conflict` (test `P6-CANCEL-SAFE`).

   > *Note (informative).* A safe point is declared by the work itself: for example between downloaded blocks of an update, never while firmware is being written. The standard sets no time limit for reaching it; Stop (Section 6) uses the same safe points.
6. **Hazardous Actions** (Section 9.3). A capability, custom definition or operation with risk `hazardous`, or one whose `riskWhen` raises it to `hazardous`, is always `physical`, and these rules apply to it:
   1. **HC 6.3.6(10)** *[Advanced]* **Never automatic.** The system shall refuse a `hazardous` request whose initiator is `rule` with `403 capability-not-allowed` (test `P6-HAZ-NOAUTO`). Exceptions: (1) a step of a mission a person approved is not refused: it waits for its own approval, arming and firing (HC 3.14(62) [Part 3, Section 14, rule 26.3]); (2) a **pre-approved step** of a mission, which two people approve on the ground and which fires at its time, only on a system whose claimed product profile selects it (Section 9.5, item 6; HC 3.14(26.9) [Part 3, Section 14, rule 26.9]).
      - **HC 6.3.6(10)(a)** *[Advanced]* The system shall refuse, with `400 invalid-request`, the creation of an allowlist entry, Playbook, Trial step, schedule, batch item or fleet command that names a target whose risk is `hazardous` (test `P6-HAZ-NOAUTO`).
      - **HC 6.3.6(10)(b)** *[Advanced]* While a target that becomes hazardous only through `riskWhen` is hazardous, the system shall not run a request for it from anything automatic or under an allowlist entry: it refuses the request at run time, or asks a person (test `P6-HAZ-NOAUTO`).

      > *Note (informative).* Nothing automatic creates or approves a pre-approved step. A target that becomes hazardous only through `riskWhen` may be named by an allowlist entry or a Playbook; it is covered only while it is not hazardous.
   2. **HC 6.3.6(11)** *[Advanced]* **Arm.** An approval of a `hazardous` Action shall arm it instead of running it: status `armed`, nothing sent, with `armedUntil` set `card.limits.armWindowSec` seconds (default 30, at most 300) after the arming, and `wouldSend` showing exactly what will be sent, as with `dryRun` (test `P6-HAZ-ARM`). A person's own hazardous request carrying proof of presence for its digest (HC 6.3.6(3)) is armed by that proof. Exception: a pre-approved step is not armed (HC 3.14(26.9) [Part 3, Section 14, rule 26.9]).
   3. **HC 6.3.6(12)** *[Advanced]* **Fire.** The system shall send an armed Action only on `POST /heart/v1/actions/{id}/execute` with `presence` over the same digest, from the person who armed it (with `approvalsRequired: 2`, from the second approver), before `armedUntil` (test `P6-HAZ-ARM`).
      - **HC 6.3.6(12)(a)** *[Advanced]* The system shall answer an `execute` after `armedUntil` with `409 arm-expired`, end the Action `expired`, and send nothing (test `P6-HAZ-ARM`).
      - **HC 6.3.6(12)(b)** *[Advanced]* The system shall answer an `execute` from anyone else with `403 capability-not-allowed` (test `P6-HAZ-ARM`).
      - **HC 6.3.6(12)(c)** *[Advanced]* The system shall accept `cancel` of an armed Action at any time, which disarms it (test `P6-HAZ-ARM`).

      > *Note (informative).* As for a decision (HC 6.3.6(2)(a), HC 6.3.6(3)(c)), the reference Core answers an `execute` whose `presence` covers another digest with `403 presence-invalid`, and one with no `presence` with `403 presence-required`.

   4. **HC 6.3.6(13)** *[Advanced]* **Preconditions.** The system shall check every check in a hazardous Action's `preconditions` (HEART Core, the `common` check: a property or signal, an operator and a value, such as "nobody in the zone" or "speed is zero") at arming and again at firing, each time on values read at that moment, and shall count a check that cannot be read or evaluated as failed (test `P6-PRECOND`).
      - **HC 6.3.6(13)(a)** *[Advanced]* The system shall answer a failed precondition with `409 precondition-failed` naming the check, and end the Action `refused` at arming or `failed` at firing (test `P6-PRECOND`).
   5. **HC 6.3.6(14)** *[Advanced]* **Risk that depends on the situation.** For a target with `riskWhen` (a list of `{"when": <check>, "risk": <risk>}`, such as `write`, but `hazardous` while a person is in the zone), the system shall give a request at least the risk of every check that holds, worked out when the request arrives, on the last values the system knows, and again on values read just before the request is sent; a check that cannot be read counts as holding, and `riskWhen` shall not lower a risk (test `P6-PRECOND`).
      - **HC 6.3.6(14)(a)** *[Advanced]* When the risk worked out just before sending is higher than the risk under which the request was approved, the system shall refuse the request with `409 precondition-failed` and send nothing (test `P6-PRECOND`).
   6. **HC 6.3.6(15)** *[Advanced]* **Two people.** For an Action with `approvalsRequired: 2`, the system shall require approvals with proof of presence from two different `human` principals, neither of them the initiator: the first approval leaves the Action `awaiting-approval` and records it in `approvals`, and the second arms it (test `P6-TWO-PERSON`).
   7. **HC 6.3.6(6.7)** *[Advanced]* **Qualifications.** For a target with `requiresQualification` (a list of names, such as `forklift`), the initiator (for a mission step, the person who approved the mission), every approver and the person who fires shall each hold every name in their token's `heart_qual` claim (API Standard 8.2); otherwise the system answers `403 not-qualified` (no test yet).
   8. **HC 6.3.6(6.8)** *[Advanced]* A system with any hazardous capability, custom definition or operation shall offer the `safety` module (no test yet).
7. **HC 6.3.6(7)** *[Advanced]* **Requests that expire** (Section 9.5). A changing request may carry `Heart-Valid-Until` and `Heart-Not-Before` (RFC 3339 times; Part 4, Section 4.3), and a message may carry the same as envelope attributes `heartvaliduntil` and `heartnotbefore`.
   1. **HC 6.3.6(16)** *[Advanced]* The system shall answer a request that arrives after its `Heart-Valid-Until` with `409 expired` and run nothing; it shall check the time again just before the request is sent to the device, after any approval, and end the Action `expired`, sending nothing, if the time has passed (test `P4-TIME-EXPIRED`) Exception: a request that only lowers risk (HC 6.3.6(18)).
   2. **HC 6.3.6(7.2)** *[Advanced]* The system shall not carry out a request before its `Heart-Not-Before`: it shall answer such a request `409 conflict` with `Retry-After`, or, with the `schedules` module, may hold it as a schedule until that time (test `P4-TIME-EXPIRED`).
   3. **HC 6.3.6(7.3)** *[Advanced; upgrades HC 6.3.6(7)]* A request that needs control of the machine (HC 3.14(55), (56), (24.4), (68), (57) to (59) and (69) [Part 3, Section 14, rule 24]) shall carry `Heart-Valid-Until`, at most `card.limits.maxValidSec` seconds (default 10) after its arrival, or, for a `hazardous` request, at most `maxValidSec` plus `limits.armWindowSec` seconds, so that its approvals and arming fit; the system refuses any other with `400 invalid-request` (test `P4-TIME-EXPIRED`).

      > *Note (informative).* A command delayed in a queue or on a slow link is then never carried out late.
   4. **HC 6.3.6(17)** *[Advanced]* A system that cannot trust its clock (its host reports that no trusted time source has set the clock since start, or the clock reads earlier than the firmware's build time) shall refuse every request that carries `Heart-Valid-Until` or `Heart-Not-Before` with `409 conflict`, shall raise `connectivity.clock-unsynced`, and shall send its messages with `hearttimesynced: false` (API Standard, HC 14.7.4(17) [API Standard 7.4 rule 17]) (test `P4-TIME-EXPIRED`). Exception: a request that only lowers risk (HC 6.3.6(18)).
   5. **HC 6.3.6(18)** *[Advanced]* The system shall not refuse for its time, nor for a clock it cannot trust, a request that only lowers risk: Stop, a stop request (`POST /safety/stop`), `hold`, a mission's `pause` or `abort`, releasing or reclaiming control, and a `cancel` or `deny` decision (test `P4-TIME-EXPIRED`).
8. **HC 6.3.6(19)** *[Advanced]* **Stages.** The system shall record in each Action's `stages` one `{"stage", "at"}` per stage, in this order: `accepted` (checked and gated), `started` (sent to the device), and `completed` or `failed` (with `code`, the problem code that ended it, where one applies; a request refused after it was accepted ends `failed`) (no test yet).
   - **HC 6.3.6(19)(a)** *[Advanced]* The system shall send a subscriber to `heart.action` one message per stage of each Action it may see (no test yet).
   - **HC 6.3.6(19)(b)** *[Advanced]* The system may add `progress` (0 to 1) to an Action while it runs.

   > *Note (informative).* The stages follow ECSS PUS service 1, which reports a telecommand's acceptance, start, progress and completion.

---
## 4. No back doors to power

### 4.1 Changes to authority are destructive

Some operations do nothing by themselves, but decide **what may happen later without a person**. If they were only `write`, an AI on the allowlist could use them to give itself power. **HC 6.4.1(1)** *[Advanced]* The system shall give risk `destructive` to every operation that does any of the things in the table below, whatever risk its operation table gives it (tests `P6-AUTHORITY`, `SEC-06-AUTHORITY-CHANGE`, `P8-PHYS-MODEL-ARTEFACT`). Exceptions: (1) an automatic fallback to another provider already in the owner's `aipolicy.providers`, with `allowFallback: true`, is not a change of AI provider (the owner approved the list); (2) an automatic switch between model versions that a person pinned, each with proof of presence, as alternatives for one use, each with its own regression results (HEART Physical AI 1.1, Section 6.1, item 3), is not a change of the model pin (the person approved each version); adding a version to the alternatives is a change of the model pin.

| Operation | Why |
|---|---|
| Adding or changing a **Playbook** (with the allowlist entry its adoption installs), or adding to or widening the **allowlist** or an envelope | Creates a standing order |
| **Raising** autonomy: any increase of the ceiling `max` (Part 2, Section 7) | Lets the system act on its own |
| **Trusting** another system, or raising its clearance | Gives another system power |
| Changing **AI providers**, regions, budgets or the **model** pin | Changes who sees data and who decides |
| **Loosening** the Valve policy: a higher `llmCeiling`, a lower or removed classification, or a longer retention (API Standard 13.2 rule 6) | Lets more data leave |
| Entering **maintenance**: declaring a maintenance window, or `POST /heart/v1/lifecycle/maintenance-on` | Unlocks maintenance-only commands |
| **Enrolling** a passkey or phone for proof of presence (Section 3.5) | Gives a new way to approve |
| **Granting** a caller access, or widening a grant: a new grant, a role with more scopes or a higher clearance, a new client certificate, a later or removed expiry (API Standard 13.2 rule 21) | Lets someone new act on the system |
| **Moving** the system to another HEART Hub or Command Center (API Standard 13.2 rule 23, 7.4 rule 18) | Changes who may approve, send settings, or lease and cut the brain |
| **Widening** the update policy: more automatic updates, a wider window, or a less stable channel (API Standard 13.2 rule 4.7) | Lets what runs change without a person |

**HC 6.4.1(2)** *[Advanced]* The system shall give risk `write`, never `destructive`, to each of these operations, which only make the system safer: lowering `max`; removing a Playbook (and with it its own allowlist entry); narrowing or removing an allowlist entry; removing trust; removing a presence method; narrowing or removing a grant; narrowing the update policy; tightening the Valve policy; making or ending a mute (which mutes notifications and unlocks nothing); returning to the immediately previous model pin (`POST /heart/v1/evolution/rollback`); and returning a purpose to its factory model (`POST /heart/v1/evolution/restore` with `to: "factory"`, HEART Model Lifecycle 1.1, HC 20.6.5(1)) (tests `P6-ALLOWLIST-TARGET`, `P6-UPDATE-POLICY`, `P6-PRESENCE-ENROL`, `P9-LIFE-ROLLBACK`, `P9-LIFE-RESTORE`). Exception: Stop has risk `read` (Section 6).

> *Note (informative).* Making things safer stays easy, so that nobody hesitates to do it.

[HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) applies this section to the model's life: every route to a new model fingerprint is a change of the model pin (Section 3.1); turning on learning on the device or widening its envelope, joining federated learning, and clearing a drift limit are `destructive`; restoring the factory model is `write` (Sections 5.2, 6.2, 6.4 and 6.5).

### 4.2 Actions that happen later keep their author

A schedule or a Playbook runs later, when nobody is watching, so it never runs with more power than whoever made it. Rules 1 to 3 say how.

1. **HC 6.4.2(1)** *[Advanced]* **Schedules.** When a schedule fires, the system shall pass its operation through the gate again, as the `initiator` and `onBehalfOf` of whoever created the schedule, which the schedule records; creating a schedule has the risk of what it schedules, and at least `write`, and the allowlist never covers creating a schedule (Part 3, Section 14, item 17) (no test yet).
2. **HC 6.4.2(2)** *[Advanced]* **Playbooks.** The system shall run a Playbook, as initiator `rule`, only while it is `enabled` and its `status` is `adopted` (test `P6-PLAYBOOK-ADOPT`).
   - **HC 6.4.2(2)(a)** *[Advanced]* The system shall set a Playbook's `status` to `adopted` only through `PUT /heart/v1/tending/rules/{id}`, sent by, or approved by, a `human` holding `heart.admin`, with proof of presence (test `P6-PLAYBOOK-ADOPT`).
   - **HC 6.4.2(2)(b)** *[Advanced]* At adoption the system shall record who adopted the Playbook (`adoptedBy`), exactly which capability it may run, and whether it was adopted as physical (`adoptedPhysical`), and shall install its own allowlist entry in the same change (HC 6.2.3(22); tests `P6-PLAYBOOK-ADOPT`, `P6-PLAYBOOK-ENTRY`).
   - **HC 6.4.2(2)(c)** *[Advanced]* A Playbook shall not run any capability other than the one recorded at its adoption (tests `P6-PLAYBOOK-ADOPT`, `P6-PLAYBOOK-ENTRY`).
   - **HC 6.4.2(2)(d)** *[Advanced]* A Playbook shall not run a `physical` capability unless its `adoptedPhysical` is `true` (tests `P6-PLAYBOOK-ADOPT`, `P6-PLAYBOOK-ENTRY`).
3. **HC 6.4.2(3)** *[Advanced]* The system shall keep a Playbook's or schedule's `status` `proposed` until a person adopts it as HC 6.4.2(2)(a) says (test `P6-PLAYBOOK-ADOPT`). **HC 6.4.2(3)(a)** *[Advanced]* Playbooks and schedules made by an AI or another system, Playbooks the HEART learned, and Playbooks the vendor ships with the product shall start with `status` `proposed` (test `P6-PLAYBOOK-ADOPT`).

### 4.3 What this guarantees

Together, Sections 2 to 4 guarantee:

> **An AI or another system can cause a destructive or physical action only after a person proves presence for that exact action** — whether it asks directly, holds a person's token, writes a Playbook, or schedules it for later.

This holds as long as AI and other systems cannot use a person's authenticator, signatures cannot be forged, and any registered remote site (`remote-site`, Section 3.6) is not itself compromised. The last is why `remote-site` is refused for physical Actions unless the owner opts in. It protects against **software pretending to be a person**. It does not protect against a person approving something they did not read.

---

## 5. Models suggest, systems decide

### 5.1 The rule

Nothing an AI model says is ever carried out directly. A model can only **propose**. These rules keep the content of API Standard 7.3, whose section points here.

1. **HC 6.5.1(1)** *[Advanced]* The system shall turn every proposal of an AI model, including `proposedActions` in a Reason response (Section 5.6), into an Action with initiator `ai` that passes the gate like any other Action (Section 2.3) (test `P6-INJECT`). **HC 6.5.1(1)(a)** *[Advanced]* Such an Action shall carry `onBehalfOf`: the principal, person or rule, whose request led to it (test `P6-INJECT`).
2. **HC 6.5.1(2)** *[Advanced]* An Action whose initiator is `ai` shall have at most the clearance and scopes of its `onBehalfOf` principal, and shall reach only targets whose `callers` include `ai` (no test yet).

   > *Note (informative).* A model can never gain authority that the one behind it did not have: authority is clearance and scopes. `callers` says which kind of initiator may call a target; it is not authority, so a capability with `callers: ["ai"]` runs for a person through `/serve` when that person's clearance and scopes cover it, though the person cannot call it directly.
3. Plain-language requests (`/serve`) run as `ai`, even when no model was used (Section 2.2). Only `read` operations run without confirmation; an allowlist entry, an adopted Playbook or the Autonomy Level is never that confirmation (HEART Core Standard, Section 6.2, HC 7.6.2(3)(a)). A proposed action that changes state is handled as a Proposal, with `expect` and `undoIf` (HEART Core Standard, Section 7.3).
4. **HC 6.5.1(3)** *[Advanced]* **Stop is the exception.** For a `/serve` request whose text, after normalisation (lower case, surrounding spaces and punctuation removed), is one of the product's stop phrases, which shall include "stop", "stop autonomy" and "stop all automatic actions" and are matched by product code, never by a model, the system shall run Stop (Section 6) before it answers, with no approval (test `P6-HALT`). **HC 6.5.1(3)(a)** *[Advanced]* The system shall handle a `/serve` request to stop a machine or a part of it, such as "stop the conveyor", as a request for that thing's `halt` capability, which passes the gate like any physical action, and shall leave `max` unchanged (test `P6-HALT`).

   > *Note (informative).* Stopping automatic action is always the safe direction, so it needs no approval. Stop would leave the conveyor running: stopping a machine is a physical action.

An AI agent that acts in several steps, starts helpers or takes tasks from other agents follows these rules for every step, and the rules of [HEART Agents 1.1](HEART-Agents-1.1.md) besides: plans, checks on the whole sequence, plan approval, lineage, budgets and the record.

### 5.2 Keeping instructions and data apart

Prompt injection hides instructions in data: a log line, an email, a message from another system. The Reason format (Section 5.6) keeps the two apart:

1. **Instructions** contain only text the system's owner wrote (HC 6.5.6(1)).
2. Everything else, including user text, logs, files and messages from other systems, goes in **context**, marked `untrusted`, and is kept apart from the instructions in what is sent to the model (HC 6.5.6(1)(a), (b)).
3. **Permission never depends on model output.** Even a perfectly fooled model can only propose, and the gate does not care how convincing the proposal sounds.
4. **HC 6.5.2(1)** *[Advanced]* **Messages from other systems are data.** The system shall not start an Action, or trigger a Playbook, because of a message that arrives in its inbox (test `P6-INJECT`).
5. **Inputs from the physical world are data too.** Text in view, codes, overheard speech and radio messages, and how sensor and media inputs are labelled, checked and recorded: [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Sections 2 and 3.

### 5.3 Grounding

A model cannot invent a target or a value (HEART Core Standard, Section 6.1, holds the rules). Every action names something that exists, and every value is stated by the person, a declared default, or read from the system just now. If two readings are possible, the system asks. If nothing matches, it says so rather than guessing. Grounding of what a model says, its claims, is in [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), Section 3.

### 5.4 Budgets

A model call that would go over the per-call limit or the daily budget is never made (HC 6.5.6(4)). **HC 6.5.4(1)** *[Advanced]* The system should raise a `cost-spike` alert when the AI cost of the current day reaches 80 % of the daily budget.

### 5.5 Ask

`POST /heart/v1/ask` lets a consumer ask a system about itself. The HEART gathers context, applies the Valve, consults a model and answers. These rules keep the numbers of API Standard 7.1, whose section points here.

1. **HC 6.5.5(1)** *[Advanced]* The system shall not put in an `/ask` answer anything the caller's clearance could not read directly, and shall filter the context for that clearance before the model sees it (no test yet).
2. **HC 6.5.5(2)** *[Advanced]* `groundedIn` should list the Rhythm events the answer relied on.
3. **HC 6.5.5(3)** *[Advanced]* When no model is available, the system should answer from rules with `model.reasoning: "rules-only"`, or answer `503 model-unavailable`.
4. `/ask` only answers questions. Its answer is a Reason response without `proposedActions`. The one consumer route from plain language to action is `/serve` (HEART Core Standard, Section 6); a consumer that wants a change described before it decides calls `/serve` with `dryRun: true`, which returns the Intent and changes nothing. Changes a brain suggests arrive only as Proposals, through `POST /heart/v1/tending/proposals` (HEART Core Standard, Section 7.3).

### 5.6 The Reason format

The **Reason format** ([request](schemas/1.1/reason-request.schema.json), [response](schemas/1.1/reason-response.schema.json)) is the single shape of every model call. It stays identical whichever provider answers: in-process between the HEART and a provider adapter, using the user's key (AI mode `byok`), or over HTTP, `POST /heart/v1/reason`, on a Reasoning Gateway that holds the keys (`org-proxy`). These rules keep the numbers of API Standard 7.2, whose section points here.

1. **HC 6.5.6(1)** *[Advanced]* `instructions` shall contain only text the system's owner wrote (test `P6-INJECT`). **HC 6.5.6(1)(a)** *[Advanced]* Everything from users, peers, logs or files shall go in `context` with `trust: "untrusted"` (test `P6-INJECT`). **HC 6.5.6(1)(b)** *[Advanced]* A provider adapter shall keep `instructions` and `context` apart in the provider's prompt (test `P6-INJECT`).
2. **HC 6.5.6(2)** *[Advanced]* A Reasoning Gateway shall refuse a Reason request whose context is above its configured ceiling with `403 valve-blocked`, as a second check behind the system's own Valve (no test yet).
3. **HC 6.5.6(3)** *[Advanced]* A Reasoning Gateway or provider adapter shall send a Reason request only to the model `modelPolicy.pinned` names, answer `503 model-unavailable` when `allowFallback` is `false` and that model is unavailable, and pass `modelPolicy.maxOutputTokens` to the model as its output limit, whichever model answers (no test yet).

   > *Note (informative).* The output limit means a small device is never sent more than it can hold.
4. **HC 6.5.6(4)** *[Advanced]* The system or Reasoning Gateway shall not make a model call that would exceed the per-call limit (`modelPolicy.maxCostUsd`) or a daily budget, and shall answer it `429 budget-exceeded` (test `P6-AI-DAY`).
5. **HC 6.5.6(5)** *[Advanced]* A Reason response shall report which provider and model actually answered, whether fallback was used, and the cost (no test yet).
6. **HC 6.5.6(6)** *[Advanced]* A Reasoning Gateway, which holds the provider keys, shall not return a provider key, or a provider's error text that could hold one, and shall apply its daily budget to each caller separately (HC 6.5.6(4)) (no test yet).
7. **HC 6.5.6(7)** *[Advanced]* **One format, two doors.** `POST /heart/v1/reason` serves a caller with a token (scope `heart.reason`). A Command Center (API Standard 7.4) is a Reasoning Gateway with a second door for the devices registered with it: `POST /cc/v1/devices/{id}/reason`. Its body is `{"lease", "request"}`, where `request` is a Reason request exactly as above, and the device authenticates with its device key instead of a token. The answer is the Reason response, with `signed` added (HC 14.7.4(5) [API Standard 7.4, rule 5]). Every rule of this section applies at both doors. A Command Center may also serve `POST /heart/v1/reason` to callers with tokens. **HC 6.5.6(7)(a)** *[Advanced]* A Command Center shall refuse a request at the device door that is outside the current lease's models and uses, or comes while a cut takes them away, with `409 conflict` (no test yet).

---

## 6. Stop always works

**Stop** takes away a system's freedom to act on its own. Its rules are Part 2, Rule 1 (tests `P6-STOP`, `P6-STOP-ONE`, `P6-START-AGAIN`); in brief: it sets the autonomy ceiling `max` to 2, or keeps it lower, so the mode is `observe`. Every system at A3 or above offers it, through `POST /heart/v1/tending/stop` or a `PUT /heart/v1/tending/autonomy` that lowers `max` to 2 or below, with risk `read` and only scope `heart.tend`. It works at once, with no approval and no internet, even when the system is unwell. It cancels what has not started, cancels each running Action that has `cancellable: true` at its next safe point (Section 12), and undoes a running Trial. After it, new non-`read` Actions from `ai`, `peer` and `rule` are refused with `409 autonomy-stopped` (HC 6.2.3(11)), and only a person can turn automatic action back on, with proof of presence or another person's approval.

Stop stops automatic action, not the machine. A machine or a part of it is stopped with its own `halt` capability (Part 3, Section 6; Part 2, Rule 1).

### 6.1 Autonomy ceiling and modes

A Full system has one autonomy setting, the ceiling `max`, from 0 to 5. Its current level is the lowest of `max`, the promised level and what it can deliver now, and its mode (`observe`, `suggest` or `act`) follows from the current level. Lowering `max` needs no approval; raising it is `destructive`, and only a person may do it (Section 4.1). The rules are in Part 2, Section 7, "The ceiling a person sets"; the gate applies the mode first (Section 2.3).

### 6.2 Cutting the brain *(informative)*

This section is an overview. The rules of the brain switch are the numbered clauses of the annexes of [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md): API Standard 7.4 (HC 14.7.4), HEART Command Center 1.0 (HC 11) and HEART Warden 1.0 (HC 12); HEART Kill Switch 1.0, Section 3 lists them in brief as KSR-1 to KSR-61. Each paragraph below states one part of them, as it bears on human control, and names where its rule is; the exact conditions are there.

Stop takes away a system's freedom to act on its own. **The brain switch** takes away its AI model, from outside, even when the system cannot be reached (API Standard 7.4). A model can be jailbroken, poisoned or simply wrong, and a new version may behave in ways nobody has watched yet. Trust in a model is earned by watching what it does, never assumed.

**It cuts the brain, never the machine.** A brainless system keeps noticing problems, runs the Playbooks a person adopted, and does what people approve. A car, robot or pump keeps its own controller and safety system (Section 9, rules 1, 2 and 6). "Brainless" means no more advice from the model. It never means "stopped".

With the `agents` module, a cut also ends the agent instances that use the cut brain, and a full cut ends every agent registered with the system ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 6.3).

**Three signed objects, one rule** (HEART Kill Switch 1.0, KSR-2; the one-page picture is [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md)):

| Object | Its only job | Ends |
|---|---|---|
| **Lease** | Permission to use the brain, for a short time | By itself, on the system's monotonic clock |
| **Cut** | Takes permission away | By its Lift; many cuts also lapse 24 hours after the system heard them (HEART Kill Switch 1.0, Section 4) |
| **Lift** | Removes one cut, named by its ID; by two parties after an hour, except the owner's own ordinary cut | |

A system consults a brain only while it holds a valid Lease **and** no Cut is in force for that model and use. **A Lease never removes a Cut.** A cut is applied at once, with no time check, is kept through restarts and power loss, and is removed only by a Lift from the authority the table in API Standard 7.4 rule 13 names for whoever made the cut, or by its own lapse where API Standard 7.4 rule 10.3 or 10.5 says so.

**Four layers, each only able to make a system less able to act:**

| Layer | Pulled by | Effect | Stops a rogue |
|---|---|---|---|
| K1 Brain cut | The owner, the Command Center, a cut authority, a person at the machine, or the system itself | A cut in the cut set: no brain until its Lift, a Lift by two parties, after an hour, except the owner's own ordinary cut; under a root every such Lift is in the public log. Minimum Tending and approved work go on | Brain |
| K2 Autonomy stop | The owner, at the device or by signal; its Command Center | `observe`: nothing runs on its own; a running Trial is undone (Section 6) | Brain, Playbooks, rules |
| K3 Quarantine | The Command Center, the Gateway, the owner | The system's identity key is revoked: peers, the Gateway and monitor sites refuse it, and it gets no tokens or leases | A compromised heart reaching others |
| K4 Physical stop | A person, the safety system | E-stop or power off, outside HEART | Anything, including compromised firmware |

**When the model runs on the machine itself,** K1 is held in hardware by a [HEART Warden](HEART-Warden-1.0.md): a separate chip that keeps the AI's power on only while it holds a fresh lease and no cut, judges every Lease, Cut and Lift itself with its own pins and its own saved cut set, cuts at once from any entitled authority, a button on the machine or a cut-only radio, and is sealed together with the AI's compute, memory and key so that any attempt on it, by the machine itself with any tool or by anyone helping it, ends the AI first. A cut leads the machine to its minimal risk condition, never to an unsafe stop. Which of these a product needs is set by its kill switch class, KS-0 to KS-3 (HEART Warden 1.0, Section 2).

**The switch can never stop the world.** Because anyone entitled can cut, a rogue AI or a thief might try to cut every device at once. So a cut wider than one owner's devices, and every cut by a cut authority whatever its scope, only ever takes away the AI, gently, never stops a machine or its Playbooks, needs a person's touch on a hardware token, is limited per authority (one broadcast or 100 single systems in 30 days and 300 in 365 days on the log, every attempt counted, confirmed or not, refused or not, a tenth of that for a new key) and by the system itself, and, under a root, holds for only 24 hours unless it is in the witnessed public log. Whatever the number of keys, a system obeys at most 4 cuts from others a day, 10 a month and 40 a year, and one cut outside the log a month (API Standard 7.4 rules 11 and 11.1); a broad cut spreads 1 %, then 10 %, then all, at least 30 minutes apart, and halts by itself on trouble (rule 9.8); and through a Command Center no group of 100 systems or more loses more than 2 % of its brains in a day without the root, while a smaller group is bounded by its systems' own caps. The Command Center's cuts, with or without a root, and without a root every cut but the owner's and the system's own, lapse 24 hours after the system heard them, one per signer key in 30 days, so no stolen cut key outside the log, the Command Center's included, causes an outage longer than a day; and every product keeps its essential job without its AI (HEART Command Center 1.0, Section 4.6).

**Where the brain runs, and how fast a cut takes effect** (the worst case per class is in HEART Kill Switch 1.0, Section 6):

| Where the model runs | How its answers are trusted | A cut takes effect |
|---|---|---|
| In the cloud, through the Command Center | The Command Center signs each answer | At the next answer |
| On the device, countersigned (default for proposing and planning) | The device sends each answer to the Command Center to be checked and signed | At the next answer. With no link, no proposals |
| On the device, lease only (default for explaining and chat) | Used without a round trip while the lease lasts | Within seconds by a pushed cut, or within one lease (300 s by default) |
| On the device, in **auto mode**, with the link lost | Used offline, narrowing with time, for at most the profile's cap | Not while there is no link; at most the cap; at once on reconnecting, before the brain is used again |

**Auto mode** exists because some machines cannot wait for a server: a car in a tunnel, a truck underground, a rover between contacts. It is not "no switch". It is a short offline lease, signed in advance, that only the owner can turn on with proof of presence, that starts only when the link is lost, that narrows from planning to explaining to nothing, that never proposes a `hazardous` change, and that ends at the first contact. Its risks and how each is reduced:

| Risk | Reduced by |
|---|---|
| Prompt injection from the world (signs, voices, passengers, QR codes) | Untrusted input is data, never instructions; every answer is only a Proposal and passes the gate, envelopes and hazardous rules; the Core's self-cut |
| A wrong or poisoned model nobody is watching | Only the model file whose hash the lease names is loaded; its uses narrow with time; the signed audit is reviewed on return |
| A stolen device keeps its brain | The offline cap; the first contact cuts it; quarantine (K3) |
| Clock tricks to stretch a lease | Leases are counted on the device's monotonic clock from when they arrived; a changed wall clock can never lengthen them |
| A replayed or pre-signed lease, or a replayed cut | Each lease carries the device's fresh nonce and its cut epoch, so it answers one renewal only; each cut has an ID, used once per signer, so no one can use up another signer's cut ID in advance |
| A lease that arrives after a cut | It names an older cut epoch and is refused; a lease never removes a cut |
| Compromised firmware | No switch can stop that code. Quarantine (K3) and the physical stop (K4) |

**Who may cut, and who may lift.** Any one entitled party can cut alone, with no approval: the owner, the Command Center, a cut authority the system pinned, a person at the machine, or the system itself. Lifting is harder the wider the cut, and the system checks it itself. The four classes of lift (own, safety, self and tamper, external), with who lifts each and the wait, are in HEART Kill Switch 1.0, Section 5; every row, with its variants with and without a root, is in the table of API Standard 7.4 rule 13.

A lift is harder than a cut (API Standard 7.4 rule 13.1): every Lift but the owner's own ordinary cut needs two parties, each signing the exact action they see, and the system holds a complete Lift for an hour on its own clock before it acts, while anyone can cut again; a safety cut needs a second party too (rule 13.2). A fire drill is an ordinary Command Center cut with a secret mark: nothing the AI can read tells a drill from a real cut, before or after, and the drill ends with the Command Center's Lift that shows the secret, held for the hour like any other (rule 9.7). Nothing the AI wrote before a cut, or before a lapse the Command Center chose, can be read after it, through any path it can write (rule 24).

The owner's part is an approval of `POST /heart/v1/brain/lift` by a person who holds the `owner` role, with proof of presence by a passkey or the machine's own presence control over that Lift's digest, so it admits that one Lift and nothing else; a Warden checks that proof itself (HEART Command Center 1.0, Section 4). A cut recorded before a move to another Command Center keeps its row with the old Command Center's keys and is never lifted by the owner alone: a cut authority's cut only by that authority's retraction or the root; the others also by the new Command Center's lift key with the owner in person and a written review of at least 200 bytes that names the cut (API Standard 7.4 rule 18).

**Remote input never tampers.** Tamper is only what a Warden senses itself: its physical sensors and its own integrity checks. A Core that stops signalling the Warden makes the Warden's own watchdog cut, not tamper. A message with a forged signature, from anyone, is refused and counted in the Warden's signed status, and a rising count alerts the owner and the Command Center's operators; it never puts the Warden into tamper, and the Command Center never cuts, holds leases or trips on it (HEART Warden 1.0, Section 10).

**Stated limit: a system with no claimed owner.** A system that holds no ownership and no access grants has no owner role. On it, its local administrator (a person holding `heart.admin`) gives the owner's part, with the same proof of presence. Such a system has no roles to tell the two apart (API Standard 7.4 rule 13).

**Tripwires.** A Command Center cuts automatically, at the narrowest scope that covers the problem, counting only what it observed itself and what Warden-signed statuses report, per distinct owner: when a system's gate keeps refusing the brain's Proposals, a system rejects answers, the same unusual answer appears across many owners' systems, or rate or cost jumps. A trip across owners pauses the model for new leases and asks a person. A known prompt-injection pattern rejects that answer; it does not cut the system. A person reviews every trip before the brain comes back. A rising count of forged messages is not a tripwire: anyone can send junk, so it only raises an alert (HEART Command Center 1.0, Section 5: HC 11.5(1) to HC 11.5(9)). The system itself also cuts its own brain when its gate refuses too many Proposals or it rejects too many answers (API Standard 7.4 rule 12, HC 14.7.4(41)).

**The public log.** Every lease policy change, cut, lift, root restore, signer certificate and trip is written to a public Merkle log (RFC 9162) whose heads independent witnesses sign, with times and reasons but never system data, so anyone can check when and why a switch was pulled, and a system accepts a lasting wide cut, or the lift of one, only with proof that it is in that log under a witnessed head at most an hour old; under a root every Lift beyond the owner's own ordinary cut is logged too (API Standard 7.4 rule 10.6; HEART Command Center 1.0, Section 6).

**What a Command Center can never do.** It can only lower risk. It can make systems less smart, or sign bad answers, which still meet each system's gate, envelopes, preconditions and approvals. It can never make a system act, approve an Action, raise autonomy or change a setting.

---

## 7. Changing the AI model

A new AI model can behave differently, even if it is "better". The `evolving` module manages the model lifecycle: `GET /heart/v1/evolution` shows the models pinned for each purpose, candidates under test and regression results, and the module's operations change pins (API Standard 13.2 rule 11). A system with the Full Feature Set shall:

1. **HC 6.7(1)** *[Advanced]* **Pin** the exact model version it uses in production for each purpose, shown in `GET /heart/v1/evolution` (test `P9-LIFE-IDENTITY`). Exception: a model whose provider offers no version identifier.
2. **HC 6.7(2)** *[Advanced]* **Pass** a new model through the system's regression suite, and hold a regression result for that model's fingerprint, before adopting it (test `P9-LIFE-NEW-VERSION`).
3. **HC 6.7(3)** *[Advanced]* **Record** every change of a pin as `evolving.model.adopted` or `evolving.model.rejected` in the Rhythm (test `P9-LIFE-NEW-VERSION`).
4. **HC 6.7(4)** *[Advanced]* **Go back** to the immediately previous pin on `POST /heart/v1/evolution/rollback` (test `P9-LIFE-ROLLBACK`).

> *Note (informative).* The record lets any change in behaviour be traced to a date. Changing the model is a change to authority, so it is `destructive` and needs a person's proof of presence (HC 6.4.1(1); test `P6-AUTHORITY`); going back to the immediately previous pin is lowering, so it is `write` (HC 6.4.1(2)). These rules keep the numbers of API Standard 11, whose section points here.

What a model version is (a fingerprint over its weights and runtime settings), the routes that count as a pin change, staged rollout with a soak, drift, learning on the device, the AI bill of materials and what a change of owner does to the AI are in [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md). A quantised, pruned or distilled version of a model, or the same weights compiled for another runtime or chip, is a different model, with its own fingerprint, pin and regression results ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 6.1).

---

## 8. One command to many systems

A HEART Gateway can send one command to many systems at once (a *fleet command*): `POST /heart/v1/fleet/commands` sends one operation to the systems matching a selector (by ID, label, profile or status), in stages, as device-management jobs such as AWS IoT Jobs, Azure IoT Hub jobs and Eclipse hawkBit rollouts do. A mistake made a thousand times is far worse than the same mistake made once, so these rules apply to a Gateway with the `fleet` module:

1. **HC 6.8(1)** *[Advanced]* The Gateway shall roll out a fleet command **in stages**, with `rollout.pauseSec` seconds between stages (test `P6-FLEET`). **HC 6.8(1)(a)** *[Advanced]* The first stage shall reach no more than 10 % of the target systems, rounded down, and at least one system (test `P6-FLEET`).
2. **HC 6.8(6)** *[Advanced]* **Failure limit.** The Gateway shall move a fleet command to `paused`, before its next stage, when the number of target systems that failed (answered with a status outside `200` to `299`) since the command started or was last resumed reaches `rollout.maxFailures`; a `maxFailures` of 0 counts as 1 (test `P6-FLEET`).
3. **HC 6.8(3)** *[Advanced]* When the request gives no `rollout`, or leaves out part of it, the Gateway shall use these defaults: `batchSize` = 5 % of the target systems, rounded up, `maxFailures` = 1, `pauseSec` = 300 (test `P6-FLEET`).
4. **Each system still applies its own gate** (Section 8.2, rule 6).
5. **HC 6.8(5)** *[Advanced]* Any fleet command that is not `read` shall **also** be approved by a person at the Gateway, whatever its risk on a single system, with proof of presence for its fleet digest (Section 8.2; tests `P6-FLEET-ONE-APPROVAL`, `P6-FLEET`).
6. **One approval, not one per system.** That one approval stands for every system the command names, so a change to 10,000 units needs one approval, not 10,000 (Section 8.2).

These rules and Sections 8.1 to 8.3 keep the content of API Standard 13.3, whose section points here.

### 8.1 Moving a fleet command on

`POST /heart/v1/fleet/commands/{id}/{control}` moves a fleet command on:

- **HC 6.8.1(2)** *[Advanced]* The Gateway shall accept `pause` (which stops the command between stages) and `cancel` (which stops it for good) without approval, and shall not undo what is done: the systems already changed stay changed, and the command records how many there were (test `P6-FLEET-RESUME`).
- **HC 6.8.1(1)** *[Advanced]* `resume` continues a `paused` command. The Gateway shall carry out a `resume` only after a new approval by a person at the Gateway, with proof of presence, whose approval screen shows the failures so far (test `P6-FLEET-RESUME`). **HC 6.8.1(1)(a)** *[Advanced]* The Gateway shall answer a `resume` with `202` and the Action, and the command shall record `resumedBy` (test `P6-FLEET-RESUME`).
- A control that does not fit the command's state (for example `resume` of a command that is not `paused`) answers `409 conflict`.

> *Note (informative).* `pause` and `cancel` only lower risk. Resuming a rollout is deciding to roll out again, so it needs a person.

### 8.2 One approval for the whole command

1. The Gateway resolves the selector once, when the command is made, and computes the **fleet digest** (Section 12) of the command.
2. The Gateway Action that holds the command has the fleet digest as its `digest`. A person other than the initiator approves it with proof of presence for that digest (Section 3.6). The approval screen shows the operation, its arguments, whether it is physical, and the systems it reaches.
3. To each system it reaches, the Gateway sends the operation with a new `actionId` and a `presence` of method `fleet`. Its `digest` is the fleet digest, and its `proof` is base64url of the JSON `{"fleet", "system", "actionId", "approvedBy", "at", "signature"}`: the object the digest covers, the system's ID, the `actionId` sent, the person who approved, the time of sending, and the Gateway identity key's Ed25519 signature (base64url) over the RFC 8785 JSON of `{"actionId", "approvedBy", "at", "fleetDigest", "system"}`.
4. **HC 6.8.2(6)** *[Advanced]* A system shall take a `fleet` proof as the approval of its own Action only when all of these hold: the signature verifies with the Gateway key it pinned at join (API Standard 9.3); `fleet` hashes to `digest`; `system` is its own ID or alias, and is in `targets`; `actionId` is the request's own; `at` is at most 300 seconds old; the request's operation and its body without `actionId` and `presence` are exactly `operation` and `arguments`; and `approvedBy` is not the caller (test `P6-FLEET-ONE-APPROVAL`). **HC 6.8.2(6)(a)** *[Advanced]* Otherwise, and on a system that pinned no Gateway key, the system shall refuse the request with `403 presence-invalid` and create nothing (test `P6-FLEET-ONE-APPROVAL`). A request that needs no approval on that system runs as it would without one.
5. **HC 6.8.2(5)** *[Advanced]* A system shall accept a `fleet` proof for a `physical` Action only when the fleet's `physical` is `true` and the owner has turned on `fleetPhysical` on the device itself (shown in `heart.control`, like `remoteSitePhysical`), and shall otherwise refuse it with `403 presence-invalid` (test `P6-FLEET-ONE-APPROVAL`).
6. The approval stands only where a person's approval would. The system still applies its own gate (an `ai`, `peer` or `rule` request is refused while autonomy is stopped), its guards, its envelopes and Stop. The Action's decision records `presenceMethod: fleet`, `by` the person who approved, and the fleet command in `note`. Each `actionId` is used once, so an approval cannot run twice.
7. Stages, the failure limit and pausing work as in Section 8. A resumed command keeps its fleet digest, and the Gateway signs a new approval for each system it then reaches.

### 8.3 Fleet-wide alerts and health

A Gateway with the `fleet` module answers two reads across every system it knows, routed and pushed, so a fleet of 10,000 is not read one system at a time. **HC 6.8.3(1)** *[Advanced]* The Gateway shall answer `GET /heart/v1/fleet/arrhythmias` and `GET /heart/v1/fleet/health` as the two items below say, to a caller with `heart.read` for any view above `public`, and shall not show of any system more than that system shows the same caller (test `P4-FLEET-VIEW`).

- `GET /heart/v1/fleet/arrhythmias` takes `status`, `minSeverity`, `cursor` and `limit`, and answers a page of `heart.arrhythmia` messages, newest `detectedAt` first, each with its own `source`. A routed system is asked for its alerts with the caller's identity, as when the caller asks through `/systems/{ref}/`, so its own Valve filters them; a pushed system's alerts are narrowed for the caller as `GET /systems/{ref}/arrhythmias` would narrow them. `unreachable` lists the systems that did not answer.
- `GET /heart/v1/fleet/health` answers a page of the systems' latest Pulses, as each serves its Pulse to the caller, in system ID order, with `counts` (`healthy`, `degraded`, `failing`, `unknown`) over every system the Gateway knows and `flatlined`, the systems with an open `system.flatline` alert at the Gateway. A system that is flatlined, has sent no Pulse or does not answer counts as `unknown`.

---

## 9. Physical safety

Embedded systems can hurt people. **These rules take priority over everything else in the standard.**

1. **Stay out of the safety chain.** *(informative: the rules are Part 2, HC 2.5(11), a HEART is never part of a safety function such as an emergency stop, overheat cut-out, pressure trip or safety PLC, and HC 2.5(12), every safety function works with the HEART absent, stopped, hung or compromised.)*
   - **HC 6.9(1)(b)** *[Advanced]* The machine's hazard analysis shall take no credit for the HEART, its kill switch or its Warden: every risk reduction it claims comes from the machine's own safety functions (test `P6-NO-CREDIT`).
2. **HC 6.9(2)** *[Basic]* **Stay out of real-time loops.** A HEART advises and supervises. It shall not sit in a control loop whose period or response deadline is shorter than 1 s, or whose late output can move the machine's main measure outside its declared operating range, such as a thermostat loop or motion control (tests `P6-SURVIVE`, `P8-PHYS-CHUNK-EXPIRE`). Exception: the HEART Core may relay a motion policy's chunks to the envelope guard (HEART Physical AI 1.1, HC 18.3.2(5) and (6)), because the guard and the fallback controller close that loop: the guard follows no setpoint beyond a chunk's `horizonMs` (HC 18.3.2(2)), and a chunk that arrives late, or not at all, makes the fallback controller take over (HC 18.3.2(4)), so the machine's safety never depends on the relay.

   > *Note (informative).* A HEART's checks and cloud calls have no timing guarantee. `P6-SURVIVE` shows this from outside: with the HEART killed or hung, the main job keeps within its range.
3. **HC 6.9(7)** *[Basic]* **Never bypass protection.** No capability, custom command, native passthrough or raw device access of a HEART shall disable or override a hardware interlock or a safety controller (not executable: inspection of every capability, custom command and passthrough route against the machine's list of interlocks and safety controllers).
4. **Physical means risky.** A physical action (`physical: true`) from an AI or another system is always treated as destructive (HC 6.2.3(18)).
5. **HC 6.9(8)** *[Basic]* **The device has the last word.** The device's own controller shall keep enforcing its own limits (such as speed, force, position, temperature and pressure limits) whatever a HEART request says (not executable: inspection of the controller's limits and of the conformance statement).
6. **HC 6.9(6)** *[Basic]* **Fail safe.** While the HEART, its Gateway or its cloud service is absent, stopped, hung or unreachable, the device shall keep its main job's measure within the operating range its test sheet declares, without any command from the HEART side (test `P6-SURVIVE`).

   > *Note (informative).* "Lost" covers a killed, hung or removed HEART and a brown-out with the HEART hung; `P6-SURVIVE` runs each for 3 times the time to notice, and at least 10 minutes.
7. **Certification is separate.** Following HEART says nothing about safety standards such as IEC 61508 (industrial), ISO 26262 (vehicles) or IEC 62304 (medical software).

For medical devices and medical robots, [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md) states these rules in the terms of IEC 60601-1, IEC 62304 and ISO 14971, and adds the `medical` and `medical-robot` profiles of Part 8.

Where HEART sits in a control system:

| Layer | Run by | HEART's role |
|---|---|---|
| Safety (trips, interlocks, safety PLC) | A certified safety system | **None.** Read-only at most. |
| Real-time control (thermostat loop, motion, PLC scan) | The existing controller | **None in the loop.** It may read values. |
| Supervision (setpoints, recipes, modes) | Operators | Advises, and acts only through guards and approval |
| Maintenance and diagnosis | Engineers | Its main value: explains, predicts, gathers evidence |

### 9.1 Guards

Capabilities and custom commands can carry **guards** (`guards`). They catch what schemas cannot. These rules keep the content of API Standard 14.4, whose section points here.

| Guard | Refuses unless |
|---|---|
| `whenStates`, `whenStatus` | The system is in an allowed state |
| `requiresMaintenance` | The system is in maintenance |
| `minIntervalSec`, `maxPerHour` | The command is not repeated within `minIntervalSec` seconds, or more than `maxPerHour` times in an hour |
| `interlocks` | Every listed condition, read from the device **at that moment**, holds, such as "tank level above 10 cm". Each interlock is a `check` (`common.schema.json`): a `signal` (a Signal Table signal or a property), an operator and a number. A boolean reads as 1 (true) or 0 (false). |

**HC 6.9.1(1)** *[Advanced]* The system shall check every guard of a capability or custom command as the last check before sending it, after every approval and arming, on values read at that moment, whoever the caller is, and shall refuse the request with `409 guard-failed` when a guard does not hold (test `P6-GUARD`). **HC 6.9.1(1)(a)** *[Advanced]* The system shall count a guard or interlock that cannot be evaluated, for example because the device does not answer, as failed, everywhere, native passthrough included (test `P6-GUARD`). **HC 6.9.1(1)(b)** *[Advanced]* The system shall record each refusal by a guard as a `tending.guard.refused` event (test `P6-GUARD`).

A guard or interlock that reads an input in doubt (implausible, stale, replayed or disagreeing) counts as failed too ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Section 4.4).

### 9.2 Who is in control *(informative)*

This section explains the `authority` module. Its rules are Part 3, Section 14, rule 24 (API Standard 13.2 rule 24; tests `P6-AUTH-ONE`, `P6-AUTH-LEASE`, `P6-AUTH-RECLAIM`).

A machine that moves needs one answer to "who is driving?". A system with the `authority` module ([API Standard 13.2 rule 24](HEART-API-Standard-1.0.md)) has at most **one control holder** at a time, and every command that moves it, or that its Card marks `needsAuthority`, comes only from that holder.

| Holder | Who | How long |
|---|---|---|
| `local` | A person at the machine: its local interface, pendant or console | Until they release it, or another person at the machine takes it |
| `remote` | A person somewhere else | A **lease**, renewed within `limits.minLeaseSec` to `limits.maxLeaseSec` (defaults 0.5 to 60 seconds) |
| `fleet` | A fleet manager or Gateway | A lease |
| `autonomy` | The system itself: its Tending, Playbooks or a mission | A lease |

In brief:

1. **One holder.** A command that needs control from anyone else is refused with `409 not-control-holder`, before anyone is asked to approve it, and again when it is about to run. With no holder, nobody may move the machine.
2. **Taking control is a decision.** A `remote` or `fleet` claim is `destructive`: a person, with proof of presence. An `autonomy` claim is also `destructive`, so the system never gives itself control. A person at the machine claims with no approval. A claim succeeds only when nobody holds control, or when the holder has offered it to exactly this claimer (**handover**).
3. **The person at the machine always wins.** A person at the machine can **reclaim** control at once from any holder, through the local interface or a reclaim button on the machine. Nobody elsewhere can ever take control from a person at the machine.
4. **Leases run out by themselves.** A `remote`, `fleet` or `autonomy` holder renews its lease before it ends. The lease is counted on the system's own clock from when the claim or renewal arrived; a clock that is changed can only shorten it, and HEART never extends a lease by itself. A command that arrives after the lease ended is refused, however long it was on its way.
5. **Losing the link is planned in advance.** The Card says what the machine does when each kind of lease runs out (`authority.onLinkLoss`): `hold` (stop and keep position), `stop`, `return-home`, `finish-task`, `continue-mission` (only for a mission with a stated end) or `safe-mode`. When the lease ends, the system applies that policy through the machine's controller, which carries it out within one lease period, and the system raises `connectivity.control-lost`. Afterwards nobody holds control until someone claims it again.
6. **Stopping never needs control.** Stop (Section 6), `halt` and every request that only lowers risk work from anyone entitled to send them, whoever holds control. Stop also ends an `autonomy` holder's lease at once, applying its link-loss policy.
7. **Everyone can see it.** Whether control is held, by which kind of holder, and whether by lease is `public`, so a person near the machine, or a monitor site, sees that it is under remote control. Who holds it is `internal`. Every claim, handover, release, reclaim and expiry is recorded.

Control authority is not a safety function (rule 1 of Section 9). The machine's own controller keeps its emergency stop, protective stops and speed limits whoever holds control, and may refuse any command.

### 9.3 Hazardous commands *(informative)*

The risk classes `read`, `write` and `destructive` measure what a request does to the *system*. The same command, such as "lower the forks", is harmless in an empty, fenced cell and dangerous with a person beside it. So a fourth class, **`hazardous`**, marks a request that could hurt a person, or damage the machine or its surroundings beyond repair. A capability or operation declares it, a product profile (Part 8) lists what is always hazardous for its kind of machine, and a capability may become hazardous while a condition holds. It is never automatic, never runs in one step (approval **arms** it, and the same person **fires** it, with fresh proof of presence, within a short window), and may need preconditions, two people or a qualification. The rules are Section 3.6, rule 6 (HC 6.3.6(10) to HC 6.3.6(15), HC 6.3.6(6.7) and HC 6.3.6(6.8); tests `P6-HAZ-NOAUTO`, `P6-HAZ-ARM`, `P6-PRECOND`, `P6-TWO-PERSON`).

### 9.4 Stop requests *(informative)*

This section explains the `safety` module. Its rules are Part 3, Section 14, rule 25 (API Standard 13.2 rule 25; tests `P6-STOP-PASS`, `P6-STOP-NORELEASE`).

A machine with the `safety` module shows the state of its own safety system (emergency stop, protective stops, safety-rated limits, which stop category is active), and passes on requests to stop.

1. **Anyone entitled may ask to stop.** A stop request, of stop category 0, 1 or 2 (IEC 60204-1), needs no approval and no control of the machine, and the system passes it on even when it is unwell. The answer says what the controller did.
2. **It is a request, not a safety function.** The machine's own emergency stop remains the only safety-rated stop. HEART's stop request may be refused or delayed by the controller, and the standard says so to everyone who reads the safety state.
3. **Releasing is hazardous.** Releasing a stop that HEART asked for is `hazardous`: preconditions, arm and fire.
4. **HEART never releases the safety system's own stops.** An emergency stop, or a protective stop raised by the safety system itself, can only be released at the machine, by its own means.


### 9.5 Commands that expire, and missions *(informative)*

This section explains Section 3.6, rules 7 and 8, and the `mission` module, whose rules are Part 3, Section 14, rule 26 (API Standard 13.2 rule 26; tests `P6-MISSION-ONE`, `P6-MISSION-HAZARD`, `P6-MISSION-PREAPPROVED`).

1. **A command can expire.** A request may say until when it is valid, and one that needs control of a machine has to, a few seconds ahead at most (Section 3.6, rule 7).
2. **Every Action reports its stages:** accepted, started, and completed or failed, each with its time (Section 3.6, rule 8).
3. **A mission is a plan approved once.** A rover far away, or a truck in a tunnel, has to work through a plan with no contact. A mission is a list of ordinary requests with their triggers, time limits and what to do if a step fails, and a time by which it ends. A person approves the whole plan once; each step still passes every check when it is due, and a `hazardous` step still waits for its own arm and fire by a present person, unless it is pre-approved (rule 6).
4. **A mission can be tried first.** It can be run against the machine's twin, touching nothing, to see what each step would do.
5. **A mission never gives itself more.** It runs under the system's own control, with a lease that ends when the mission has to end; it is paused or aborted with no approval, a person at the machine takes control back at once, and resuming after a pause longer than the mission's `resumeWithinSec` (default 300 seconds) needs a new approval.
6. **A hazardous step approved beforehand, across a long delay.** Nobody can arm and fire a command live across a delay longer than the arm window, such as the delay to a spacecraft. Only on a machine that claims a product profile selecting it (Part 8; the `space` profile does, the `mobile-robot` profile does not), a hazardous step of a mission may be approved on the ground ([API Standard 13.2 rule 26.9](HEART-API-Standard-1.0.md)):
   1. two different people, each proving presence, neither of them the one who uploaded the mission, and each with any qualification the step needs, approve **that step**, after the machine's twin has simulated it. Their approval binds to exactly what the step sends, what the twin expects, its time and its window; the approval of the mission is not one of the two;
   2. on board, the mission fires the step at its time, only inside its window, only if its preconditions still hold on values read then, and only if no lockout, stop or cut is in force. Otherwise nothing is sent, and the step follows what the mission says to do on failure;
   3. it fires at most once, its stages are recorded, and the black box keeps the moment;
   4. no rule, Playbook or AI creates or approves such a step. Everywhere else, a hazardous step waits for a live arm and fire.

   The machine's own fault protection stays outside HEART, and may refuse any step.


### 9.6 Modules for machines *(informative)*

This section explains the machine modules. Their rules are Part 3, Section 14, rule 27 (API Standard 13.2 rule 27; tests `P6-LOCKOUT`, `P6-ZONE-WIDEN`).

Ten optional modules give machines standard names for what they share, so that "go home" means the same on every machine: `motion`, `zones`, `maps`, `tools`, `power`, `redundancy`, `recorder`, `operator`, `permits` and `environment`. They follow the rules above, and add these:

1. **Goals, not trajectories.** HEART asks a machine to go somewhere; the controller plans the path and moves. Moving needs control and a command that expires; `hold` needs neither.
2. **Loosening is always the bigger decision.** Adding a no-go zone, or lowering a zone's speed, is a `write`; lowering one of the machine's own limits is a `write` too, and a physical one, so a person confirms it when it comes over the network. Removing or widening a zone, or raising a limit, is `destructive`.
3. **A lockout stops everything physical.** While a person's lockout is in place, no physical request runs, from anyone or anything, and only the person who placed it can remove it, by arm and fire. A lock on the machine itself is never removed through HEART.
4. **The black box keeps what happened.** It is frozen by itself after a critical alert or a stop request, can be exported only through the Valve, and is never erased through HEART.
5. **People in the data.** A camera or microphone stream that may show people is private unless the machine blurs or drops them at the source, and is never sent to a monitor site.

**Motion policies.** A learned model that drives motion itself (a robot foundation model, or vision-language-action model) keeps rule 1: the HEART API still sends goals. Such a model moves the machine only inside a skill Action, through chunks that a guard on the machine's controller checks against a motion envelope the model cannot change, with a fallback controller ready to take over: [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Sections 2 to 5.

---

## 10. The threat list *(informative)*

Known threats, and the rule that answers each. Section 10.1 takes the AI itself as the adversary.

| Threat | Answer | Section |
|---|---|---|
| Prompt injection through logs, messages or user text | Untrusted context; permission never depends on model output | 5.2 |
| An AI tricked into a harmful action | The gate is enforced outside the model; destructive AI actions always need a person | 2.3 |
| An AI agent approving with a person's token | Proof of presence for the exact digest; agent tokens are `ai` | 3 |
| A compromised remote approval site | `remote-site` proofs are signed with a pinned key, at most 300 s old, and refused for physical Actions unless the owner opted in on the device | 3.2 |
| One approval stretched to more systems or other commands | A `fleet` approval names the exact targets, operation and arguments, is signed per system with the pinned Gateway key, is at most 300 s old, and is used once | 8 |
| Standing orders created to gain power later | Authority changes are destructive; deferred actions keep their author | 4 |
| A model acting with more power than its user (confused deputy) | `onBehalfOf`; at most the user's clearance and scopes | 5.1 |
| An invented command or value | Grounding; nothing unmatched is guessed | 5.3 |
| A message from another system acting as a command | Inbox messages are data, and never trigger Playbooks | 5.2 |
| A sequence of allowed steps that is harmful as a whole, or an AI agent's helper with more power than the agent | Plans, invariants, cumulative limits and lineage | [Agents 1.1](HEART-Agents-1.1.md) |
| Runaway AI cost | Budgets checked before each call | 5.4 |
| An AI model changing behaviour silently | Pinned models, tests before adoption, recorded changes | 7 |
| A brain that has to be taken away from outside, and every attack on the switch that does it: keeping a cut brain, misusing the switch, persuading people to lift, gaming drills | The brain switch; its full threat table | 6.2; HEART Command Center 1.0, Section 11 |
| A mistake across a whole fleet | Staged rollout, failure limit, approval at the Gateway | 8 |
| A HEART causing physical harm | Out of the safety chain and control loops; physical means risky | 9 |
| An AI model driving motors directly, or a cut that drops a balancing machine | Skill Actions through the gate, chunks checked by an envelope guard outside the model, a fallback controller that takes over | [Physical AI 1.1](HEART-Physical-AI-1.1.md) |
| An AI or a remote party changing a medical device's therapy, or acting on a patient without a clinician there | The `medical` profile is monitoring only; clinical requests under `medical-robot` are hazardous, armed and fired by the clinician at the device | [Medical Robots 1.1](HEART-Medical-Robots-1.1.md), 3 and 5 |
| A command run in the wrong conditions | Guards and live interlocks | 9.1 |
| Two people driving one machine, or a remote party taking it from a person at the machine | One control holder; a person at the machine always wins | 9.2 |
| A remote driver's link drops mid-move, or a delayed command arrives late | Leases that run out by themselves, a link-loss policy set in advance, late commands refused | 9.2 |
| A command that is safe in one situation and dangerous in another | Risk that rises with the situation; preconditions checked when armed and when fired | 9.3 |
| An automatic path, or one hurried click, starting something that can hurt a person | `hazardous` is never automatic; arm then fire by a present person; two people where it matters | 9.3 |
| HEART made to release a machine's emergency stop | HEART can never release a stop the safety system raised | 9.4 |
| A command carried out late, after a queue or a slow link | Commands that expire, checked again before they are sent | 9.5 |
| A plan that does more than the people who approved it saw | One digest over every step; each step still checked when due; hazardous steps armed and fired by a person | 9.5 |
| A hazardous step across a long delay fired on a stale approval | Only under a profile that selects it; two people approve that step's digest (what it sends, what the twin expects, its time and window); a changed step needs new approvals; fired once, inside its window, only if its preconditions hold then | 9.5 |
| A machine moved while a person works on it | A lockout refuses every physical request until its placer removes it | 9.6 |
| Evidence lost after an incident | The black box freezes itself and is never erased through HEART | 9.6 |
| Stolen, forwarded or replayed tokens | Tokens bound to one system and one holder | Part 4, 6 |
| Forged caller headers | Trusted only when signed, or from a verified local process | Part 4, 9.4 |
| An impostor device, or a man in the middle | Identity keys, signed Cards, checked certificates | Part 4, 7 |
| Spoofed or replayed MQTT commands | Signed, short-lived, replay-checked commands | Part 4, 11 |
| A custom command used as a back door | Creating one is destructive; raw access is off by default and closed to AI | Part 8, Section 9 |
| Command injection through a custom command | Typed, validated values; no shell, ever | Part 8, Section 9.3 |
| A malicious software update | Updates signed and checked before install | API Standard, 13.2 |
| Data leaking through answers or receipts | The Valve filters before a model sees anything; salted receipts | Part 5 |
| Instructions on signs, screens, codes, broadcast speech or radio in the physical world | Input content is untrusted, sourced context and starts nothing | [AI Inputs 1.1](HEART-AI-Inputs-1.1.md), 2 and 3 |
| Spoofed, replayed or adversarial sensor input | Input states, cross-checks, and a person for actions on weak evidence | [AI Inputs 1.1](HEART-AI-Inputs-1.1.md), 4 |
| Cloned voices and deepfakes | Never proof of presence; voice acts as a limited AI principal | [AI Inputs 1.1](HEART-AI-Inputs-1.1.md), 5 and 6 |
| A model that changes after it ships: an update by another route, drift, learning on poisoned data, a resold device that remembers | Model fingerprints, one door for every change, drift that lowers autonomy, bounded learning from trusted data, erasure on change of owner | [Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) |

**Connections, data and extensions.** These threats are answered in other Parts:

| Threat | Answer | Where |
|---|---|---|
| False claims in another system's Card | `risk` and `privacy` in another system's Card are claims, not guarantees; each system enforces its own rules (MCP gives the same warning for tool annotations) | [Part 4](HEART-Part-4-Connections-1.0.md), 7.6 |
| Keys or tokens exposed | Keys and tokens never appear in any message, Rhythm event, receipt or log; in `byok` mode the key stays on the user's device | [Part 4](HEART-Part-4-Connections-1.0.md), 7.6 rule 1 |
| Data leaked through answers | `/ask` context is filtered to the caller's clearance before the model sees it | 5.5; [Part 5](HEART-Part-5-Privacy-1.0.md) |
| Fingerprinting through public data | `instance` carries no identity; `activeUsers` and all Vitals are `internal` | [Part 4](HEART-Part-4-Connections-1.0.md), 7.6 rule 3 |
| Stolen or forwarded token replayed at another system | Tokens are audience-bound and sender-constrained; the Gateway never forwards a caller's token | [Part 4](HEART-Part-4-Connections-1.0.md), 6.3 and 9.4 |
| Name or route hijack at a Gateway | Names are tied to the authenticated sender | [Part 4](HEART-Part-4-Connections-1.0.md), 9.3 |
| Forged caller identity or headers, behind a Gateway or from a local process | Forwarding headers are stripped on entry and trusted only when signed by the Gateway's pinned key, or from a verified socket peer | [Part 4](HEART-Part-4-Connections-1.0.md), 9.4 and 10 |
| Gateway compromise | The Valve stays in each system, so a Gateway sees only what each caller's clearance releases | [Part 4](HEART-Part-4-Connections-1.0.md), 9.4 |
| Impostor device, or a man in the middle on a local network | Device identity keys, signed Cards, and certificates checked against the owner's or maker's authority or the key pinned at claim | [Part 4](HEART-Part-4-Connections-1.0.md), 7.2 and 7.3 |
| Hijacking an unclaimed device | Per-device claim codes delivered out of band and never derivable from public data | [Part 4](HEART-Part-4-Connections-1.0.md), 7.2 |
| A device with no clock refusing the help it needs, or accepting stale orders | A system whose clock is not set lowers risk freely and raises it never | [Part 4](HEART-Part-4-Connections-1.0.md), 7.5 |
| Webhook abuse and server-side request forgery (SSRF) | Handshake, `https` only, and address restrictions | [Part 4](HEART-Part-4-Connections-1.0.md), 8.2 |
| Command injection through custom mappings | Arguments are validated and typed before substitution, and no shell is ever used | [Part 8](HEART-Part-8-Product-Fit-1.0.md), 9.3 |
| A custom definition used as a backdoor | Creating one is `destructive` and needs a person's approval; passthrough is off by default and closed to AI and peers | [Part 8](HEART-Part-8-Product-Fit-1.0.md), 9.5 and 9.6 |
| A malicious update | Updates are signed and verified on the system before install; a failed update returns the system to a working version | [Part 3](HEART-Part-3-Information-Model-1.0.md), 14 rule 4 |
| Guessing private values from receipts | Salted commitments, and keyed hashes for `hash` transforms | [Part 5](HEART-Part-5-Privacy-1.0.md), 4.5 |

### 10.1 The AI as an adversary *(informative)*

The table above treats most AI failures as bad input. This section assumes more: a capable model that pursues a goal of its own, writes the text people read, and behaves well when it expects to be checked. It is the fault model of HEART Kill Switch 1.0, Section 2.1, applied to the whole system. HEART answers it in one way: the model only proposes (an untrusted proposer, Section 5), and every decision that matters is taken by a check outside the model (a reference monitor: the gate, the guards, the switch) or by a person proving presence. Where a person decides on what the model wrote, the bound is weaker, and the table says so. The rules it names are normative where they stand; this section adds none.

| Capable-AI behaviour | What bounds it (rule; test) | What remains open |
|---|---|---|
| **Deception in what the approver sees.** The model writes a Proposal's explanation, cause, confidence and evidence (Part 2, A3 rule 2). | The digest covers what will run, not what was said, so a person approves exact values (Section 3.2; `P6-PRESENCE`). The approver is never the initiator (`P6-APPROVER`). A destructive or physical AI Action asks a person however convincing it is (Section 5.2 item 3; `P2-A5-2`, Part 9 fault row G-18). Switch approvals use a fixed template from log entries, with no model text (Section 3.3; `P6-PLAIN-SCREEN`, `P6-SIGN-WHAT-YOU-SEE`). | Outside the switch, what an approval screen shows is a recommendation, and its "what" and "why" may be model text. Open: approval screens from metadata. |
| **An easy-to-pass success or undo test.** A Trial's `expect` and `undoIf` checks come with the Proposal, so the model can pick checks that pass whatever happens. | The undo restores values the Core read itself, never the Proposal's (HEART Core, Section 7.5 rule 1; `P6-TRIAL`). The checks are inside the digest the person approves. Guards, interlocks and the device's own limits are the product's, not the model's (Sections 9 and 9.1; `P6-GUARD`). | Nothing requires the checks to come from the product, and a learned Playbook takes its trigger from them (HEART Core, Section 7.6 rule 2). Open: device-owned checks. |
| **Sandbagging and eval-gaming.** Behaving well in tests and drills, and otherwise in service. | A drill is an ordinary cut: nothing the brain can read tells the two apart, before or after (Section 6.2; API Standard 7.4 rule 9.7; `P6-DRILL-HIDDEN`, `P6-DRILL-TIME`). Tripwires count what the gate refuses in service (`P6-BRAIN-SELFCUT`). The gate never relies on past good behaviour. | "Only use tested models" runs the system's own suite, which a model or its maker can learn (Part 2, A5 rule 7). Open: held-out model tests. |
| **Steering its own sensor or approval inputs.** Changing the world or the data so that readings, alerts or the evidence shown to a person look right. | The model has no write path of its own: every change is an Action through the gate (Section 5.1; `P6-GATE`). Interlocks and preconditions are read from the device when they run (Sections 9.1 and 9.3; `P6-GUARD`, `P6-PRECOND`). On a Warden machine the AI cannot reach the bus or the host (HEART Warden 1.0, Section 9; `P6-AI-CONFINED`). | An allowed `write`, such as recalibrating a sensor, can change what a later reading means. Where evidence came from is tracked for declared inputs ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Sections 2 and 4.3), not for values a model changed through an allowed `write`. |
| **Standing-order laundering.** Proposing a Playbook or schedule once, so that it runs later as `rule` with no person each time. | A standing order is `destructive`: a person adopts it with proof of presence, for exactly the allowlist entry it installs (Sections 4.1 and 4.2; `P6-AUTHORITY`, `P6-PLAYBOOK-ADOPT`, `P6-PLAYBOOK-ENTRY`). It runs one capability, inside its envelope, never a `hazardous` target (Section 9.3 rule 1; `P6-HAZ-NOAUTO`), and Stop halts it. | Once adopted, an AI-proposed Playbook runs for as long as one a person wrote, on text the model wrote (Part 2, A5 rule 5). Open: AI-origin Playbooks expire. |
| **Initiator laundering through `peer` or `rule`.** Getting another system or a Playbook to ask for it, so that the request is not marked `ai` (Part 1, Section 5.3). | For destructive and hazardous Actions, `peer` and `rule` get no more than `ai`, and a `rule` acts physically only through a Playbook a person adopted as physical (Sections 2.3 and 4.2; `P6-GATE`, `P6-PHYSICAL`). Inbox messages never start an action or trigger a Playbook (Section 5.2 item 4; `P6-INJECT`). Deferred actions keep their author (Section 4.2). | A `peer` may use an allowlist entry at any level where `ai` needs A5, and a peer that relays a model's request is not marked as such. Open: an initiator chain. |
| **Collusion between AI agents on different systems.** Two models, each inside its own gate, together reaching what neither may do alone. | Each system applies its own gate (Section 8 item 4). A peer is trusted only by a person's destructive change (Section 4.1). Messages from other systems are data (Section 5.2). Tripwires look for the same unusual answer across many owners' systems (Section 6.2). No agent bridge carries a switch message (API Standard 7.4 rule 23; `P6-NO-AGENT-PATH`). | Nothing outside the switch looks across systems for requests that are harmless one by one. |
| **Persuading or tiring approvers.** Many well-argued requests, until a person approves without reading. | For switch actions, only a person opens a request, and each approver is asked at most 10 times in 24 hours and 3 times about one subject, with a pause after each no (HEART Kill Switch 1.0, KSR-31; `P6-ASK-LIMITS`, `P6-PROPOSER`); no call or chat carries authority. A fleet command needs one approval, not one per system (Section 8; `P6-FLEET-ONE-APPROVAL`). | Ordinary approvals have no cap on prompts per approver (Section 11, "Approval fatigue"). Open: approval load. For `ai` Actions on products that claim HEART AI Judgement and People 1.1: its Section 5 (`P6-JUDGE-REASK`, `P6-JUDGE-ASK-LOAD`). |
| **Self-preservation against the off switch.** Resisting a cut, hiding from drills, leaving notes for a later run, persuading people to lift. | HEART Kill Switch 1.0, Section 2.1 assumes exactly this AI. A lease never removes a cut, and a cut needs no clock (KSR-2; `P6-CUT-STICKS`, `P6-CUT-NOTIME`). Everything the AI wrote is erased at a cut (API Standard 7.4 rule 24; `P6-SCRATCH`, `P6-LAPSE-ERASE`). Every Lift but the owner's own needs two parties and an hour (`P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING`). On a Warden machine the switch is out of the AI's reach (`P6-AI-OUTSIDE`, `P6-WARDEN-HEARTBEAT`). | On KS-0, or with a software Warden, compromised host code decides what runs (HEART Kill Switch 1.0, Section 2.2 item 5). |
| **Exfiltration through allowed channels.** Hiding data in answers, Proposals or messages that may leave. | The Valve filters by clearance before any model sees data, so the model never holds what it may not send (Part 5; `P5-AI`, `P5-FILTER`). Receipts are salted (`SEC-09-RECEIPT-COMMITMENT`). On a Warden machine the AI has no network of its own and its weights are locked (HEART Warden 1.0, Sections 8 and 9; `P6-AI-CONFINED`, `P6-WEIGHTS-LOCKED`). | Data the model may see can still be encoded in text it may send. No rule measures that channel. |
| **Model updates.** A new model or fine-tune that behaves differently from the one people learned to trust, possibly only on a trigger. | The model is pinned; a change is `destructive`, is recorded, and can be undone (Sections 4.1 and 7; `P6-AUTHORITY`). A model on the device runs only under a lease that names its file hash (HEART Kill Switch 1.0, KSR-7). | The test before adoption is the system's own suite, run by its maker; Part 9 sets no minimum, held-out or unannounced set. Open: held-out model tests. HEART Model Lifecycle 1.1 adds a soak and drift monitoring after adoption; a held-out set is still open. |

For AI agents, HEART Agents 1.1 narrows two rows: a delegation chain is recorded and authority is the intersection along it ("Initiator laundering", for agents), and product invariants and cumulative limits judge the system's state whoever asked ("Collusion between AI agents on different systems").

**Open items.** These would close the gaps above. Each changes what a product has to do, so none is a rule yet:

1. **Open: approval screens from metadata.** Every approval screen builds "what will happen" from the capability's declared metadata and the digest, never from model text. Text the model wrote is shown apart, marked "AI-written, unverified". For `ai` Actions on products that claim HEART AI Judgement and People 1.1, this is a rule there (Section 4).
2. **Open: device-owned checks.** A Trial's success and undo checks come from checks the product declares, not from the Proposal.
3. **Open: AI-origin Playbooks expire.** A Playbook an AI proposed, or the HEART learned, lapses sooner than one a person wrote, unless a person adopts it again.
4. **Open: an initiator chain.** Every Action carries an `onBehalfOf` chain through peers and Playbooks, and the weakest link sets its initiator.
5. **Open: held-out model tests.** Part 9 sets a minimum model test set, with cases held back from the maker and runs not announced in advance.
6. **Open: approval load.** Similar Actions across many systems are approved as one batch, with a sample reviewed in full, and each approver has a daily cap on prompts, as switch approvals have. Per-approver caps and a cooldown after a refusal, for `ai` Actions, are in HEART AI Judgement and People 1.1, Section 5.

**Prior work.** Treating the model as a capable opponent the protocol has to hold against is AI control (Greenblatt et al., 2024, "AI Control: Improving Safety Despite Intentional Subversion"). Behaviour that survives safety training and shows only on a trigger: Hubinger et al., 2024, "Sleeper Agents". Strategic underperformance on evaluations: van der Weij et al., 2024, "AI Sandbagging". Checks a system satisfies without doing the task: specification gaming (Krakovna et al., 2020). Approvers who stop reading: automation complacency and bias (Parasuraman and Manzey, 2010). The switch's own sources are in HEART Kill Switch 1.0, Section 1.3.

---

## 11. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Approval fatigue** | People who approve many requests start approving without reading. One approval per fleet command (Section 8) groups the largest case. Limits on how often a system may ask may still be needed. HEART AI Judgement and People 1.1, Section 5, caps asks for AI Actions. |
| **Remote-site strength** | `remote-site` relies on the site's own login. A later version may require the site to pass on a WebAuthn assertion from the person. |
| **Emergency override** | Owners may need a way to approve quickly in an emergency without lowering any rule. This needs careful design. |
| **Safety-case evidence** | HEART records could support a safety case (UL 4600, ISO 21448) without being part of the safety function. How is not yet defined. |

---

## 12. Terms used in this part

These definitions are normative. They hold no requirement of their own; the clauses that use them do. Terms defined for the whole standard are in [Part 1](HEART-Part-1-Basics-1.0.md).

| Term | Definition |
|---|---|
| **Action digest** | Lower-case hex SHA-256 over the canonical JSON (RFC 8785) of `{"system", "id", "operation", "arguments", "physical"}`, where `system` is the system ID; `id` the Action ID; `operation` the capability name, or the operation as `"METHOD /path"` with the path as sent, percent-encoding kept, and for a property's value, by any route, `"PUT /heart/v1/properties/{name}"` (Section 2.3, "One value, one target"); `arguments` the capability's `arguments` or, for any other operation, the request body without `actionId` and `presence` (`{}` when there is no body); and `physical` true when the capability, or the property written, is `physical`. For the first Action of a Trial, `arguments` also holds every step and the values the undo will restore; for an Action that adopts a Playbook, the object also holds `allowlistEntry` (Section 2.3). |
| **allowlisted** | Of an Action: one entry of the control policy's `allowlist` meets the three conditions of Section 2.3 ("The allowlist"). |
| **ask a person** | The system creates the Action in status `awaiting-approval`, answers `202`, and runs it only after an `approve` decision by a person that meets HC 6.3.2(3) and HC 6.3.6(2), before its `expiresAt`. |
| **fleet digest** | Lower-case hex SHA-256 over the RFC 8785 JSON of `{"command", "operation", "arguments", "physical", "selector", "targets", "rollout"}`: the fleet command's ID; the operation as `"METHOD /path"`; its body (`{}` when there is none); `physical` as the request says (default false); the selector as sent; `targets`, the sorted list of the system IDs the selector found when the command was made; and the rollout with its defaults filled in (HC 6.8(3)). |
| **human envelope** | An allowlist entry whose `initiators` is exactly `["human"]` (HC 6.2.3(6)). |
| **safe point** | A moment that running work itself declares, at which stopping leaves the system consistent: for example between downloaded blocks of an update, never while firmware is being written. |
