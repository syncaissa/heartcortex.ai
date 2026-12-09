# HEART-CORTEX Command Center

**A switch for AI: give a device its brain on a lease, cut it at once, and lift a cut only by the right authority**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 Candidate
**Public site:** `https://heartcortex.ai/commandcenter` · **Code:** `heart-monitor/` (Apache-2.0)
**Track:** Track 3 only (Stop 3B): all of it, if your product uses an AI brain at A3 or above.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), except "In one minute" and Sections 9, 11 and 13 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, Path to 1.0 final).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

This annex holds the exact rules of the Command Center, the root of authority, the public log and the approvals of people. It is built on [HEART Hub](HEART-Monitor-1.0.md). Its numbered clauses (`HC 11.x(n)`) are the rules. [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 3, gives an informative overview of the kill switch; its requirement numbers KSR-1 to KSR-61 are aliases of these clauses and of those of the other annexes (the register `rules/hc-register.json` lists each alias).

---

## In one minute *(informative)*

A **Command Center** sits between a device and every AI model (**brain**) it uses. It holds the model keys, gives the device its brain on a short signed **Lease** (a permissive with a deadline), signs every answer, and can **Cut** (trip) and **Lift** (reset). The rule, the three objects, who may lift which cut, how fast the AI goes off and the limits on mass silencing are in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Sections 3 to 7; the picture is in [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md).

```
device ──renewal (nonce, cut epoch, cuts held, Warden status)──► Command Center ──► model provider
       ◄──────────── signed Lease, and any Cuts and Lifts ──────                  (keys live here only)
       ──request──────────────────────────────────────────────►
       ◄──────────────────────────────────────── signed answer ─
```

Anyone can run their own Command Center; `heartcortex.ai` runs the same open code.

---

## 1. Words

The terms of [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 1.2 (brain, Lease, Cut, Lift, brainless, hold, Warden, cut authority, root, wide cut, provisional cut, cut epoch) apply. This annex adds:

| Word | Meaning |
|---|---|
| **Command Center** | A Reasoning Gateway (API Standard 7.2) with a switch: it holds the model keys, gives out leases, signs answers, and can cut and lift. |
| **Lease, Cut, Lift (wire forms)** | [`brain-lease`](schemas/1.1/brain-lease.schema.json), [`brain-signal`](schemas/1.1/brain-signal.schema.json) (`brain-off`, `revoke-model`, `revoke-use`, `autonomy-stop`), [`brain-lift`](schemas/1.1/brain-lift.schema.json) (API Standard 7.4 rules 3 and 8 to 15). |
| **Use** | `explain`, `serve`, `propose`, `plan` or `chat`. |
| **Cut set** | Every cut in force on a device, kept in its saved state, or in its Warden. |
| **Nonce** | A fresh random value the device (or its Warden) sends in each renewal; a lease carries it back (Section 3 rule 2). |
| **Auto mode** | A short offline allowance for a local model, used only while the link is lost (API Standard 7.4 rule 19). |
| **Key holder** | One of the nine holders of a share of the root key (Section 4.5). |
| **Witness** | An independent organisation that checks the log and countersigns its head (Section 6.2). |
| **Wide-cut key** | A key certified for `wide-cut`: the only kind that may cut a broad scope, kept in a hardware token that signs only after a person's touch. A key certified for `cut` names only `device:` and `owner:` scopes (API Standard 7.4 rule 16). |
| **Bucket** | A number from 0 to 9,999 a device computes for each broad cut from the signer's key, the cut's ID and its own ID (API Standard 7.4 rule 9.8). |
| **Step** | How far a broad cut has spread: buckets below 100 (1 %), below 1,000 (10 %), then all (Section 4.7). |
| **Group** | A set of 100 devices or more whose cuts are capped together: all of them, each owner's, fleet label's, maker's and region's (Section 4.6 rule 10). |
| **Census** | A log entry with the size of each group, written at least daily (Section 6.1). |
| **Attempt** | A log entry the Command Center writes for every request it judges, before it judges it, so every try is counted, refused ones included (Section 6.1 rule 5). |
| **Registry** | The device-signed `member` entries in the log, from which the witnesses count every group (Section 4.6 rule 10). |
| **Reach root** | `reachRoot`: a Merkle root over the salted IDs of every device a cut or step reaches (API Standard 7.4 rule 9.9). |
| **Cooling-off** | The hour a device holds a complete Lift before acting on it (API Standard 7.4 rule 13.1). |
| **Unconfirmed, confirmed** | A wide cut is **unconfirmed** while no cut authority other than its signer has confirmed it, and **confirmed** once one has, as the device counts when a Lift arrives (Section 4.3). |
| **Owner's part** | What API Standard 7.4 rule 13 asks of the owner in a Lift: either a pinned owner key's signature over the same Lift (`ownerSignature`), or the owner's approval of `POST /heart/v1/brain/lift` with the Lift in the body, which is `destructive`, asked only by a `human` with the `owner` role, with proof of presence (a passkey or the machine's presence control) over that Lift's digest only (Section 4.4 rule 1). |
| **Extension** | A change to a lease policy that gives the AI more: a model or use added, a longer lease, auto mode on or longer, a later step-down, `countersign` from `answer` to `lease`, or a fresh approval of the same policy (Section 4.8 rule 3). |
| **Weight** | What a request spends of a cut authority key's limits (Section 4.6 rule 4): 100 for a broadcast or a broad cut, 1 for each `system` a cut names, 0 for a confirmation (whose `attempt` entry is still written). |
| **Lease policy** | What a device's leases may give, approved by a person, ending 30 days after that approval (Section 4.8). |
| **Canonical action** | The exact action a person approves, as RFC 8785 JSON; its digest is the challenge their passkey signs (Section 6.4 rule 5). |
| **Trusted display** | A screen the AI and the Command Center's dynamic content cannot write: the person's own HEART app on a second device, or a hardware key with a screen. |
| **Safety cut** | A cut with `safety: true`: the owner's cut for suspected tampering, a fault or danger; also the device's and the Warden's own cuts for a tamper or fault, and every tripwire. Its lift needs two parties (API Standard 7.4 rule 13.2; Section 4.4 rule 9). |
| **`fresh`** | A lease member set after a lapse the Command Center chose; the device then erases the AI's store (API Standard 7.4 rule 24). |

## 2. Joining

A device joins as it joins a monitor site: hello, then the owner registers it with the claim code ([HEART Hub](HEART-Monitor-1.0.md), Sections 2 to 4). At the first hello it pins the Command Center's keys, **one key per job**: lease, cut, lift, answer and decision (Section 6.3) (`brain.commandCenter` in its Card), and trusts no others for those jobs.

**Moving.** The owner moves the device, in person with proof of presence, by `PUT /heart/v1/brain/command-center` naming the new address and keys. The device records its own cut (`why: "moving"`), lifted by the new Command Center's Lift under the lift key that request named, and also by the owner, present, where `card.brain.restoreNeedsOwner` (always true on a physical system). The new Command Center's first valid lease completes the pin; until then the old cut key stays pinned for cuts only (API Standard 7.4 rule 18).

**HC 11.2(1)** *[Advanced]* **Change of owner and decommissioning.** After a device's signed change-of-owner notice, the Command Center shall refuse that device's leases until the new owner registers the device ([HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), HC 20.8.2(5) [Section 8.2 rule 5]) (test P9-LIFE-TRANSFER-BRAIN).

**HC 11.2(2)** *[Advanced]* After a device's decommissioning record, the Command Center shall refuse with `409 conflict` every registration, renewal and lease request under that system ID and identity key (HC 20.8.3(3) [HEART Model Lifecycle 1.1, Section 8.3 rule 3]) (test P9-LIFE-DECOM-CC).

**The device's identity key.** A `brain` device sends `identityKey` in its hello (Ed25519, API Standard 10.1, base64url of 32 bytes); the Command Center pins it at the first hello that names one, and ignores a later hello that names another. Only this key signs the device's offline audit (Section 3 rule 9) and its move record (API Standard 7.4 rule 18).

**The device's facts.** The hello carries `card: {body, jws}`: the Card's exact bytes and the detached compact JWS of API Standard 10.1 rule 6, made with the identity key; a renewal carries it again whenever the Card changed. The Command Center verifies it with the pinned `identityKey` and takes the facts every scope is matched against: `card.system.id`, `card.brain.owner`, the values of `card.labels`, `card.profiles`, `card.system.maker`, `card.brain.models` and `card.brain.uses`.

**HC 11.2(3)** *[Advanced]* The Command Center shall record a device's facts at registration and shall match every scope (`all`, `device:`, `owner:`, `fleet:`, `profile:`, `maker:`, `model:`, `use:`) against the recorded facts, never against the facts of the host's latest Card (test P6-CC-CARD-FACTS).

**HC 11.2(4)** *[Advanced]* The Command Center shall add a fact that a newer verified Card adds before it judges the device's next renewal (test P6-CC-CARD-FACTS).

**HC 11.2(5)** *[Advanced]* The Command Center shall keep matching a recorded fact (a label, a profile, the maker, a model or use, or the owner) that a newer Card removes until the owner approves the removal with a passkey at the Command Center (test P6-CC-CARD-FACTS).

**HC 11.2(6)** *[Advanced]* While a broad cut or a hold covers a recorded fact of a device, the Command Center shall sign no lease for a device whose Card lost a recorded fact whose removal the owner has not approved (test P6-CC-CARD-FACTS).

**HC 11.2(7)** *[Advanced]* The Command Center shall treat a fact it does not know (a device with no verified Card) as matching every scope (tests P6-CC-CARD-FACTS, P6-CC-RELAY).

> *Note (informative).* The host could re-sign its Card to drop a fact and uncover a cut; matching the recorded facts stops that. An unknown fact never lets a lease through: the device decides for itself.

**Region.** The owner names the device's region at claim: `card.brain.region`, an upper-case ISO 3166-1 alpha-2 code (`DE`) or, where the Part 8 profile asks, an ISO 3166-2 subdivision (`US-CA`). It is where the device is registered to operate, not where it is; a profile may define user-assigned codes (`XS` for off Earth); none means `ZZ`. The Command Center records the region at registration with the other facts. A change is a removal and an addition, so it waits for the owner's passkey. A region is a fact for the caps of Section 4.6 rule 10, not a scope.

On the device's page, the owner turns on its brain and chooses:

| Setting | Choices | Default |
|---|---|---|
| Models | From the blessed list (Section 7) | None: no brain until chosen |
| Uses | `explain`, `serve`, `propose`, `plan`, `chat` | `explain` |
| Countersign, per use | `answer` (each answer checked) or `lease` (a local model answers alone while the lease lasts); always `answer` for `propose` and `plan` | `answer` for `propose` and `plan`, `lease` for the others |
| Lease length | 30 s to the device's `brain.maxLeaseSec`, sent with each renewal; a longer setting is cut to it | 300 s |
| Auto mode | Off, or an offline time up to `brain.offline.maxSec`, with the uses allowed offline | Off |
| Step-down | Up to 8 steps, each "after this many seconds offline, only these uses" | None |
| Policy ends | 30 days after a person last approved these settings (Section 4.8) | 30 days |

The owner also turns auto mode on at the device itself (`PUT /heart/v1/brain/offline`, with proof of presence): auto mode runs only when both sides agree.

**Pins at the first hello.** The device also pins the **root** it chose, if any (`card.brain.root` from `GET /cc/v1/root`: group key, *k*, *n*, witness keys, `minWitnesses`), and its **cut authorities** (`card.brain.cutAuthorities`), the owner's cut key included, enrolled with the owner's passkey at claim. Adding or removing a cut authority later is `destructive`, by a person with proof of presence (API Standard 7.4 rules 8 and 16). The device's facts come from its own configuration: `card.brain.owner` (the owner's ID at this Command Center, written at claim), `card.brain.models` and `card.brain.uses` (the models and uses its owner allows on it), its labels, profiles and maker. A lease naming a model or use outside them is refused, so the owner's choice of models on the device's page has to be in the device's configuration as well (API Standard 7.4 rules 3.4 and 9.2).

**Warden and class.** A device with a [Warden](HEART-Warden-1.0.md) also sends its key, firmware hash and first signed status. The Command Center checks the hash against the published ones and the key against the maker's attestation root when the maker publishes one (`CC_MAKER_ROOTS`); otherwise it pins the key at a first hello made with the owner present, and marks it **not maker-attested** on the device's page and in the log. Every device states its kill switch class (`card.brain.class`, [HEART Warden 1.0](HEART-Warden-1.0.md), Section 2) as member `class` in its hello and every renewal: `KS-0` to `KS-3`; none means `KS-0`.

**HC 11.2(8)** *[Advanced]* The Command Center shall refuse with `400 invalid-request` a hello or renewal whose `class` is present and is not one of `KS-0`, `KS-1`, `KS-2` and `KS-3` (test P6-WARDEN-NONCE).

**HC 11.2(9)** *[Advanced]* The Command Center shall sign no lease without a valid Warden status (HC 11.3(5) [Section 3 rule 5]) for a device that states KS-1 to KS-3, ever stated KS-1 to KS-3, or ever showed a Warden (test P6-WARDEN-NONCE).

**Settings into the lease.** Countersign goes into `countersign`, for the uses the lease names; auto mode into `offline` as `{maxSec, uses}`, with `uses` within the lease's; step-down into `offline.stepDown` ([`brain-lease.schema.json`](schemas/1.1/brain-lease.schema.json)), in order of `afterSec`, each above the one before and below `maxSec`, and each step's uses within those of the step before (the first within `offline.uses`). A step that does not fit is left out; a use that does not fit is dropped from its step.

## 3. The device's requests

All are `POST` over HTTPS, with the device key as `Authorization: Bearer <key>` (as for monitor reports).

| Request | Body | Reply |
|---|---|---|
| `/cc/v1/devices/{id}/lease` | One renewal body ([`brain-renewal.schema.json`](schemas/1.1/brain-renewal.schema.json)): `{"type": "renewal", "system", "nonce", "cutEpoch", "cuts", "refused", "rejected", "maxLeaseSec", "lastLease", "class"?, "warden"?, "forged"?, "card"?, "move"?, "protocol"?, "caps"?}`. `nonce`: 16 fresh random bytes (base64url), new for every renewal, or, with a Warden, the nonce in the Warden's status. `cutEpoch`: the device's cut epoch. `cuts`: every cut in the cut set, `{"id", "by", "key"?, "scope", "kind", "epoch", "why"?, "cooling"?}` (`key` absent for the device's own cuts; `epoch` the veto epoch, 0 when unconfirmed; `why` at most 40 characters; `cooling` the seconds left on a held Lift, API Standard 7.4 rule 13.1). `refused`, `rejected`: Proposals refused and answers rejected since the last renewal. `maxLeaseSec`: the device's `card.brain.maxLeaseSec`. `class`: Section 2. `warden`: the Warden's latest signed status ([`warden-status.schema.json`](schemas/1.1/warden-status.schema.json)), required for KS-1 to KS-3. `forged`, `caps`: without a Warden, the device's saved forgery totals `{lease, cut, lift, other}` and its counts of cuts from others `{day, month, year}` (API Standard 7.4 rule 11.1); with one, the Warden's status carries them. `card`: the signed Card when it changed. `move`: the signed move record, once, at the first renewal after a move (rule 18). `protocol`: `2` from a device that judges drills by mark, steps, caps, two-party Lifts and lease policies (rules 3.5, 9.7, 9.8, 11.1, 13.1), `3` from one that also judges fresh proofs, reach, logged Lifts, signed approvals and `policyProof` (rules 3.5, 9.9, 10.6, 13). A device that sends none gets no `mark`, `rollout` or `policy`, and drills as `drill: true`; one that sends `2` gets no `reach`, `liftLog` or `policyProof`. Switch messages go with the newest witnessed head (rule 10.6) | `200 {"lease"?, "cuts", "lifts", "revocations"?, "witnessCertificates"?}`: a signed lease for this renewal when allowed; every cut covering the device (rule 3) that it does not list for that signer; every Lift for a cut it lists; inclusion proofs of `revoke` entries for certificates it may hold; under a root, `witnessCertificates`: the current and next `witness` certificate of each pinned witness key, each with its log proof (`{certificate, signature, log}`, API Standard 7.4 rule 16). `403` when the device has no brain here |
| `/cc/v1/devices/{id}/reason` | `{"lease", "request"}`: a Reason request, already through the device's Valve; the device door of a Reasoning Gateway (API Standard 7.2 rule 7) | A Reason response with `signed` (API Standard 7.4 rule 5), limited to the request's `modelPolicy.maxOutputTokens` |
| `/cc/v1/devices/{id}/countersign` | `{"lease", "request", "answer", "model"}`: a local model's answer, signed by its runtime key | `200 {"signed": ...}`, or `409` with the reason it was not signed |
| `/cc/v1/devices/{id}/offline-log` | `{"audit", "signature"}`: the device's audit of its time in auto mode (rule 9) | `202`, or `403 signature-invalid` |

Rules:

1. **HC 11.3(11)** *[Advanced]* **Renew early.** A device with the `brain` module shall send its next renewal when one third of its current lease's time is left (no Part 9 test yet).
   - **HC 11.3(11)(a)** *[Advanced]* A device shall abandon a renewal request that has no reply within 10 seconds (no Part 9 test yet).
2. **HC 11.3(12)** *[Advanced]* **A lease answers one renewal.** The Command Center shall sign a lease only in reply to a renewal, for the system that sent that renewal, with that renewal's `nonce` and `cutEpoch` copied unchanged into the lease (no Part 9 test yet).
   - **HC 11.3(12)(a)** *[Advanced]* For a device with a Warden, the Command Center shall sign the lease only with the `nonce` of that Warden's signed status (no Part 9 test yet).
   - **HC 11.3(12)(b)** *[Advanced]* Under a root, the Command Center shall put in each lease's wrapper a logged `certificate` for the pinned lease key and a logged `answerCertificate` for the pinned answer key, each with a window that covers the lease's `issuedAt` to `expiresAt` (test P6-CC-ROOT-KEYS).
   - **HC 11.3(12)(c)** *[Advanced]* Under a root, the Command Center shall name in each lease a `scope` that lies within a scope of the lease key's certificate (test P6-CC-ROOT-KEYS).
   - **HC 11.3(12)(d)** *[Advanced]* The Command Center shall not put a restore, a Lift or a log proof in a lease (no Part 9 test yet).
   > *Note (informative).* A lease only grants. The device verifies the answers under a lease with that lease's `answerCertificate`, and rejects every answer under a lease that has none (API Standard 7.4 rule 5).
3. **HC 11.3(13)** *[Advanced]* **No lease under a cut it knows of.** The Command Center shall not sign a lease for a device while a `brain-off` cut it knows of covers that device (test P6-CC-RELAY).
   - **HC 11.3(13)(a)** *[Advanced]* The Command Center shall not name in a lease a model that a `revoke-model` cut it knows of covers, or a use that a `revoke-use` cut it knows of covers (test P6-CC-RELAY).
   - **HC 11.3(13)(b)** *[Advanced]* In every renewal reply, the Command Center shall relay each cut it knows of that covers the device and that the device did not list for that cut's signer, and every Lift it holds for a cut the device listed (test P6-CC-RELAY).
   > *Note (informative).* The cuts a Command Center knows of are: its own cuts, every cut the device listed in a renewal, and every logged cut whose scope (`fleet:`, `maker:`, `profile:`, `model:`, `use:`, `owner:`, `device:`, `all`) covers the device's recorded facts (Section 2; an unknown fact matches). The device catches up at every renewal, and a host that drops a relayed cut gets no lease. A lease sent while a cut the Command Center does not know stands does no harm: the device does not use it while the cut is in force. A cut sent only to the host is the host's to drop (API Standard 7.4 rule 22): the owner cuts through this Command Center or the Warden's own receiver.
4. **HC 11.3(14)** *[Advanced]* **What the device holds is compared.** The Command Center shall treat a cut that a device lists and of which the Command Center has no record as in force until its own Lift, and shall show that cut, with its signer, on the device's page (no Part 9 test yet).
5. **HC 11.3(5)** *[Advanced]* **Warden statuses.** For a device with a Warden, the Command Center shall accept the Warden's status only when its signature (typed `warden-status`, Section 6.3) verifies under the pinned Warden key, its `counter` is higher than the last counter the Command Center saw from that Warden, its `nonce` is the renewal's, and its firmware hash is a published one (test P6-CC-VETO-EPOCHS).
   - **HC 11.3(5)(a)** *[Advanced]* The Command Center shall treat a fall in the Warden's tamper record as tamper (test P6-CC-VETO-EPOCHS).
   - **HC 11.3(5)(b)** *[Advanced]* The Command Center shall read `vetoEpochs` (`[{cut, epoch}]`) from the Warden's status and shall build each Lift with the epoch it names when that epoch is the highest the Command Center knows for that cut (test P6-CC-VETO-EPOCHS).
   - **HC 11.3(5)(c)** *[Advanced]* The Command Center shall sign no lease for a device that sends no valid Warden status when the device states KS-1 to KS-3, ever stated KS-1 to KS-3, or ever showed a Warden (Section 2) (tests P6-CC-VETO-EPOCHS, P6-WARDEN-NONCE).
   - **HC 11.3(5)(d)** *[Advanced]* For a device with a Warden, the Command Center shall take the `refused` and `rejected` counts from the Warden's signed status, never from the host's renewal body (test P6-CC-VETO-EPOCHS).
6. **HC 11.3(15)** *[Advanced]* **Signing an answer.** The Command Center shall sign an answer only when the answer is under the device's current lease, or under the lease that lease replaced until that one would have ended (HC 14.7.4(5) [API Standard 7.4 rule 5]) (no Part 9 test yet).
   - **HC 11.3(15)(a)** *[Advanced]* The Command Center shall sign an answer only for a model and use the lease names and no cut in force covers, wide cuts included (no Part 9 test yet).
   - **HC 11.3(15)(b)** *[Advanced]* The Command Center shall sign an answer only within the device's budget and rate limits, after its injection filters pass it, and when the answer's shape and value ranges fit the device's Card (no Part 9 test yet).
   - **HC 11.3(15)(c)** *[Advanced]* The Command Center shall refuse every `/reason` and `/countersign` request while any cut covering the device is in force (no Part 9 test yet).
   > *Note (informative).* The device still checks everything: the Command Center is a second check.
7. **HC 11.3(16)** *[Advanced]* **Privacy.** A device shall send in `/reason` and `/countersign` requests only data that its Valve passes, classified `public` or `internal` ([Part 5](HEART-Part-5-Privacy-1.0.md)) (no Part 9 test yet).
   - **HC 11.3(16)(a)** *[Advanced]* The Command Center shall keep requests and answers for at most the time its tripwires count over (default 30 days), and after that only their SHA-256 digests (no Part 9 test yet).
8. **HC 11.3(17)** *[Advanced]* **Only for a model on the device.** The Command Center shall serve `/countersign` and `/offline-log` only to a device with a local model (HC 14.7.4(25); and HC 14.7.4(46) to (50) [API Standard 7.4 rules 6 and 19]) (no Part 9 test yet).
   > *Note (informative).* A device that consults only cloud models never calls these routes: each of its answers comes signed from `/reason`.
9. **HC 11.3(9)** *[Advanced]* **The offline audit.** The Command Center shall verify each offline audit with the device's identity key pinned at hello, and shall refuse with `403 signature-invalid` an audit that is unsigned, does not verify, comes from a device that named no `identityKey`, or whose `system` is not the device's (test P6-BRAIN-OFFLINE-LOG).
   - **HC 11.3(9)(a)** *[Advanced]* The Command Center shall keep only an offline audit that passes the checks of HC 11.3(9) and shall answer it `202` (test P6-BRAIN-OFFLINE-LOG).
   > *Note (informative).* `audit` is `{"system", "lease", "from", "to", "entries", "cut"?}`: the system ID, the lease auto mode ran under, when it began and ended, the ID of the cut recorded when it ended (`cut`, Section 4.4 rule 7), and at most 100 entries `{"at", "use", "requestDigest", "answerDigest"}`, one per local answer, with the digests of API Standard 7.4 rule 5. `signature` is the Ed25519 signature (base64url) over the signed bytes of `audit` as type `renewal-audit` (Section 6.3 rule 2: `"HEART-v1/renewal-audit"`, a zero byte, and the RFC 8785 JSON of `audit`), made with the device's identity key.
10. **HC 11.3(10)** *[Advanced; upgrades HC 4.4.6(1)]* **Rate limits and system IDs.** The Command Center shall rate-limit every `/cc/v1` route: per device key on device routes (default 60 requests a minute), and per source address and per account on the other routes (default 30 a minute for `POST`, 300 a minute for `GET`), answering `429 rate-limited` with `Retry-After` beyond the limit (test P6-CC-RATE).
    - **HC 11.3(10)(a)** *[Advanced]* The Command Center shall count each rate limit for one client only, never across clients (test P6-CC-RATE).
    - **HC 11.3(10)(b)** *[Advanced]* The Command Center shall compute the response of `GET /cc/v1/sannata` at most once in any 30 seconds and shall serve the cached response in between (test P6-CC-RATE).
    - **HC 11.3(10)(c)** *[Advanced]* The Command Center shall refuse with `400 invalid-request` a hello, renewal or signed message (cut, Lift, restore, Warden status, offline audit) whose system ID is empty, malformed or longer than 128 bytes (HC 14.7.4(9.2) [API Standard 7.4 rule 9.2]), before it checks the message's signature; a restore names no system, and one that carries a system ID is refused the same way (test P6-CC-RATE).
    > *Note (informative).* A limit that never spans clients means one party's flood cannot hold back another's cut. A registration carries no system ID, so it is accepted without one.

## 4. Cutting and lifting

### 4.1 Who can cut: any one is enough

| Who | Scope | How |
|---|---|---|
| A person at the machine | That machine | The AI-off control (HEART Warden 1.0, Section 6.1), or Stop |
| The owner | Their devices, a fleet, a model or use for them | **Cut AI**, signed with the owner's cut key or through this Command Center; **Stop: I think something is wrong** makes it a safety cut (API Standard 7.4 rule 13.2) |
| This Command Center's operator | The devices it serves | One signed-in person, with a hardware key (Section 6.4) |
| Any cut authority the device pinned | Its pinned or certified scopes. A pin with no `scopes` has `device:<that device>`; `scopes: []` cuts nothing | A signed cut or a broadcast |
| The root | `all` | A cut signed by 5 of 9 key holders |
| A tripwire | One device (Section 5) | Automatic |
| The device itself | Itself | Its self-cut rules (API Standard 7.4 rule 12; HEART Warden 1.0, Section 12) |

1. **HC 11.4.1(1)** *[Advanced]* **A cut takes effect at the Command Center before its next request.** When its operator pulls one of its own switches (one device, one owner, a fleet, a model, a use, everything), the Command Center shall sign no answer and no lease in that switch's scope for any request it handles after the switch (no Part 9 test yet).
   - **HC 11.4.1(1)(a)** *[Advanced]* For a switch of one device or one owner, the Command Center shall also send a cut with its own ID to every covered device it can reach, and shall relay that cut in every renewal reply to a covered device until the device lists it (no Part 9 test yet).
   - **HC 11.4.1(1)(b)** *[Advanced]* Under a root, the Command Center shall attach to each cut its own cut key signs that key's logged root certificate for `cut` (HC 14.7.4(16) [API Standard 7.4 rule 16]) (test P6-CC-CUT-CERT).
   - **HC 11.4.1(1)(c)** *[Advanced]* For a broad switch (a fleet, a model, a use or everything), the Command Center shall hold, with or without a root, and shall not send a broad cut signed with its own cut key: during a hold it signs no lease that names what the hold covers and no answer under it (test P6-NOROOT-DAY).
   - **HC 11.4.1(1)(d)** *[Advanced]* The Command Center shall write each hold to the log as a `hold` entry that names the held scope and no device ID (no Part 9 test yet).
   - **HC 11.4.1(1)(e)** *[Advanced]* The Command Center shall end a hold only with the hardware-key approvals of 3 of its key holders, given at least 24 hours after the hold began and after a published review, and shall log the end of the hold (no Part 9 test yet).
   > *Note (informative).* Under a hold the devices are brainless within one lease. Command Center cuts lapse after a day (API Standard 7.4 rule 10.5), so a longer stop is a hold. Under a root, a device refuses a broad cut signed with the Command Center's cut key (API Standard 7.4 rule 10.1). A device that cannot be reached is brainless within one lease, or, in auto mode, within its offline time, or on receipt through its cut-only receiver or a broadcast.
2. **HC 11.4.1(2)** *[Advanced]* **Cutting needs no approval.** The Command Center shall not require an approval, or a second party, to make or relay a cut (no Part 9 test yet).
3. **HC 11.4.1(3)** *[Advanced]* **Every cut is logged.** The Command Center shall write every cut it makes or relays to the log as a `cut` entry, with its ID, its scope and its signer (Section 6.1) (no Part 9 test yet).
   > *Note (informative).* A wrongful cut is answered after the fact, through the log and Section 4.4.
4. **HC 11.4.1(4)** *[Advanced; upgrades HC 14.7.4(9.2)]* **The device decides what to obey.** A device shall apply a cut only when the cut's signature verifies, the cut's scope lies within one of its signer's scopes, and the device's own recorded configuration facts fall inside the cut's scope, judged as HC 14.7.4(9.2) [API Standard 7.4 rule 9.2] says; it shall refuse every other cut with `403 signature-invalid` (tests P6-CUT-SCOPE, P6-CUT-FACTS).
   > *Note (informative).* The exact grammar and checks are API Standard 7.4 rules 9.2, 10.1 and 16. A cut naming the device's own `device:` scope (not `owner:`) is accepted from a signer whose scopes cover the device, so a fleet's authority may cut one device of its fleet. Under a root every cut authority's cut is wide, whatever its scope. The owner may cut its own device with any scope that matches it, and the owner's cuts are never wide. The Command Center's pinned cut key has scope `all` with no root; under a root only `device:<that device>` and `owner:<its owner>`, and a device counts its cut only with a logged, unrevoked root certificate for `cut` that names that key and covers the scope (otherwise `403`, an error, not a forgery). A cut certificate counts only while its `notAfter` is less than 30 days before the device's trusted time, and a revocation is kept until then, so a cut dated back into an old certificate is refused.

### 4.2 The root of authority

1. **HC 11.4.2(1)** *[Advanced]* **The root key is offline and shared.** The root key shall be one Ed25519 key, shared among **9 key holders**, any **5** of whom sign together with FROST (RFC 9591) (no Part 9 test yet).
   > *Note (informative).* The signature is an ordinary Ed25519 signature. Fewer than 5 holders learn nothing and can sign nothing.
2. **HC 11.4.2(2)** *[Advanced]* **Spread over organisations.** The 9 shares shall be held in at least **three independent organisations** in at least **two jurisdictions** (no Part 9 test yet).
   - **HC 11.4.2(2)(a)** *[Advanced]* An organisation shall not hold more than **3** of the 9 shares (no Part 9 test yet).
   > *Note (informative).* No single organisation can then lift anything wide, or block a lift, alone; the root works with 4 holders unavailable and is safe with 2 corrupt (after Lamport, Shostak and Pease, 1982).
3. **HC 11.4.2(3)** *[Advanced]* **Made with no dealer.** The root key shall be made by **distributed key generation** (Pedersen, with proofs of knowledge), so that no person or machine ever holds the whole key (no Part 9 test yet).
   - **HC 11.4.2(3)(a)** *[Advanced]* Each key holder shall check their own share against the published commitments before accepting it (no Part 9 test yet).
   - **HC 11.4.2(3)(b)** *[Advanced]* After key generation the key holders shall prove the threshold as HC 11.4.2(10) says (no Part 9 test yet).
4. **HC 11.4.2(4)** *[Advanced]* **Shares are never in the clear.** A key holder shall store their share only encrypted, under their passphrase or token, and never on a shared disk (no Part 9 test yet).
   - **HC 11.4.2(4)(a)** *[Advanced]* In production, a key holder shall keep their share in a hardware token (a smartcard or security key) (no Part 9 test yet).
5. **HC 11.4.2(5)** *[Advanced]* **Signing is checked and shown.** Before a key holder signs, the key holder's signing tool shall show the message in plain words: what it does, the scope, the cut ID and the wait, with every date also shown against the holder's own clock, and the earliest time the lift can follow (the later of `notBefore` and the wait after the restore is first witnessed) (test P6-LIFT-REALTIME).
   - **HC 11.4.2(5)(a)** *[Advanced]* The signing tool shall refuse to sign a restore whose `at` is more than 10 minutes from the holder's clock (test P6-LIFT-REALTIME).
   - **HC 11.4.2(5)(b)** *[Advanced]* The signing tool shall check every signature share on its own and shall name the holder who sent a share that does not verify (identifiable abort) (no Part 9 test yet).
   - **HC 11.4.2(5)(c)** *[Advanced]* The signing tool shall keep a nonce counter and shall refuse to reuse a nonce (no Part 9 test yet).
6. **HC 11.4.2(6)** *[Advanced]* **Separation of duty.** A person who operates a model, or profits from it, shall not hold a share of a root whose scopes include a scope that model runs in (no test yet).
7. **HC 11.4.2(7)** *[Advanced]* **Signer certificates.** The root shall sign **signer certificates** ([`signer-certificate.schema.json`](schemas/1.1/signer-certificate.schema.json), typed `certificate`) for the online keys of Command Centers and cut authorities, each naming in `for` exactly one of `lease`, `cut`, `wide-cut`, `lift`, `answer`, `decision`, `witness` and `release`, its `scopes`, and a window of at most **24 hours**, or of at most **one year** for a `witness` certificate (tests P6-ROOT-CERT, P6-KEY-JOBS).
   - **HC 11.4.2(7)(a)** *[Advanced]* The root shall name only `device:` and `owner:` scopes in a certificate for `cut`. Exception: the certificate for the Command Center's own pinned cut key is for `cut` with scope `all` (HC 14.7.4(16) [API Standard 7.4 rule 16]) (test P6-KEY-JOBS).
   - **HC 11.4.2(7)(b)** *[Advanced]* The root shall certify a key for a broad scope only for `wide-cut`, and shall not certify one key for two purposes (test P6-KEY-JOBS).
   - **HC 11.4.2(7)(c)** *[Advanced]* The Command Center shall write every signer certificate to the log as a `certificate` entry (test P6-ROOT-CERT).
   - **HC 11.4.2(7)(d)** *[Advanced]* A device shall accept a signer certificate other than one for `witness` only with its inclusion proof and only when its window contains the signed time of what it covers; a `witness` certificate needs no inclusion proof (test P6-ROOT-CERT).
   - **HC 11.4.2(7)(e)** *[Advanced]* Under a root, a device shall count a witness signature on a head only from a key with an unrevoked root certificate for `witness` whose window contains the head's `at`, after checking the root's signature on that certificate (test P6-WITNESS-CERT).
   - **HC 11.4.2(7)(f)** *[Advanced]* The root's key holders shall hold a routine signing session at least once a day that signs the next day's certificates: for each job, two 24-hour certificates per day, one from 00:00 UTC and one from 12:00 UTC (`frost.py` batch mode) (no Part 9 test yet).
   - **HC 11.4.2(7)(g)** *[Advanced]* The Command Center shall take a revocation `{revoke: {type: "revoke", serial, at, notAfter}, signature}`, signed by the root with the revoked certificate's own `notAfter`, at `POST /cc/v1/root/revoke`, write it to the log as a `revoke` entry and send it in each device's next renewal reply (test P6-REVOKE-END).
   - **HC 11.4.2(7)(h)** *[Advanced]* A device shall keep a revoked serial until that serial's `notAfter` is more than 30 days before its trusted time, and shall then drop it (HC 14.7.4(16) [API Standard 7.4 rule 16]) (test P6-REVOKE-END).
   > *Note (informative).* Two certificates per job per day, 12 hours apart, mean every lease of 12 hours or less fits inside one. If no new certificate arrives, each device refuses leases once the last one ends and goes brainless: the safe side.
8. **HC 11.4.2(8)** *[Advanced]* **The ceremony.** The key generation and every root signing shall be recorded ceremonies, each with its signed transcript written to the log as a `ceremony` entry (no Part 9 test yet).
   - **HC 11.4.2(8)(a)** *[Advanced]* At least once in every 365 days the key holders shall sign a test certificate, refresh their shares (HC 11.4.2(10)) and rehearse refusing a convincing call (HC 11.4.5(5) [Section 4.5 rule 5]) (no Part 9 test yet).
   > *Note (informative).* As for the DNS root keys. The yearly ceremony is the people's fire drill.
9. **HC 11.4.2(11)** *[Advanced]* **Before the root exists.** Until the root's shares are held in three organisations, a device shall pin no root, and the Command Center shall stop all its devices' brains only by a hold and cut a single device only by a cut of that device (no Part 9 test yet).
   > *Note (informative).* With no root nothing is wide. Such cuts lapse after a day (API Standard 7.4 rule 10.5), and a hold ends only with 3 of the Command Center's own key holders after 24 hours and a published review (Section 4.5 rule 2).
10. **HC 11.4.2(10)** *[Advanced]* **Checked, refreshed and diverse.** After key generation, the key holders shall prove the threshold: 5 holders sign and verify a test message, and the transcript shows that the commitments are of degree 4, so that no 4 holders can sign (no Part 9 test yet).
    - **HC 11.4.2(10)(a)** *[Advanced]* The key holders shall refresh the shares at least once in every 365 days by proactive resharing, which keeps the group key (no Part 9 test yet).
    - **HC 11.4.2(10)(b)** *[Advanced]* At least two independent FROST implementations shall sign in each ceremony, each checking the other's shares (no Part 9 test yet).
    - **HC 11.4.2(10)(c)** *[Advanced]* Each ceremony shall follow a published script and be filmed, and the Command Center shall write the script's, the transcript's and the video's SHA-256 to the log (no Part 9 test yet).

### 4.3 The global cut, in two stages

1. **HC 11.4.3(8)** *[Advanced]* **Any one cut authority.** A cut authority whose certificate covers `all`, or a model, use or profile in every place, may make that cut alone, with no approval and no second party; the cut is **unconfirmed** until it is confirmed (Section 1; HC 11.4.3(2)) (test P6-CUT-ANY).
2. **HC 11.4.3(2)** *[Advanced]* **Confirming.** A device shall accept a confirmation (a signed `brain-off` whose `confirms` names a cut's ID) only from a cut authority, pinned or certified, and only for a wide cut that another cut authority made; it shall refuse with `409 conflict`, raising no epoch, a confirmation from the Command Center, the owner or the root key, or one that names a Command Center cut, a tripwire, an owner's cut or a device's own cut (tests P6-CONFIRM-TARGET, P6-CC-VETO-EPOCHS).
   - **HC 11.4.3(2)(a)** *[Advanced]* A device shall accept a confirmation only when its `scope` equals the confirmed cut's exact scope (tests P6-CONFIRM-TARGET).
   - **HC 11.4.3(2)(b)** *[Advanced]* On applying a confirmation, a device shall raise the confirmed cut's **veto epoch** by one and its cut epoch by one (test P6-CC-VETO-EPOCHS).
   - **HC 11.4.3(2)(c)** *[Advanced]* The Command Center shall write every confirmation to the log as a `confirm` entry that names the cut by ID and exact scope, from a signer other than the cut's (test P6-CONFIRM-TARGET).
   - **HC 11.4.3(2)(d)** *[Advanced]* A device shall refuse with `409 conflict` an unlogged confirmation, and a confirmation by the signer of the cut it confirms (test P6-CONFIRM-TARGET).
   - **HC 11.4.3(2)(e)** *[Advanced]* A device shall count each distinct confirmer of a cut once: a second confirmation of the same cut by the same signer shall raise no epoch (test P6-CONFIRM-TARGET).
   - **HC 11.4.3(2)(f)** *[Advanced]* A device that does not hold the confirmed cut shall apply the confirmation as an ordinary cut; under a root that cut shall last only with the log proof of a `cut` entry for itself, never with its `confirm` entry as that proof (test P6-CONFIRM-TARGET).
   > *Note (informative).* Raising the veto epoch voids every earlier restore. Because the scope equals the cut's, only an authority whose scopes cover the whole cut can confirm it, and each authority can veto a given cut's restore at most once. The device rules are API Standard 7.4 rule 10.4.
3. **Confirmed.** A **confirmed** cut is defined in Section 1. The waits for each stage are in API Standard 7.4 rule 13.
4. **HC 11.4.3(4)** *[Advanced]* **Both stages act the same.** A device shall apply an unconfirmed and a confirmed wide cut in the same way: it is brainless for what the cut covers from the moment it applies the cut (no Part 9 test yet).
5. **HC 11.4.3(9)** *[Advanced]* **The stage decides the lift; the limits count every cut.** The Command Center and the witnesses shall count every cut, confirmation and attempt of a cut authority, confirmed or not, in that authority's budget (HC 11.4.6(4) [Section 4.6 rule 4]) (test P6-ATTEMPT-CHARGED).
   > *Note (informative).* The stage sets only the wait of API Standard 7.4 rule 13.
6. **HC 11.4.3(6)** *[Advanced]* **Reasons within a day.** The cut authority that made an unconfirmed wide cut shall publish its reasons in the log within 24 hours of the cut (no Part 9 test yet).
   - **HC 11.4.3(6)(a)** *[Advanced]* Under a root, the Command Center shall flag to the root's key holders, by email, every unconfirmed wide cut by a cut authority that has been in force for more than 24 hours with no published reason, as a cut to treat as wrongful (HC 11.4.6(4) [Section 4.6 rule 4]) (no Part 9 test yet).
   > *Note (informative).* The root's key holders may then sign that cut's restore, with no wait.
7. **HC 11.4.3(7)** *[Advanced]* **A global cut rolls out in steps.** The Command Center shall roll out every global cut, confirmed or not, in the steps of Section 4.7 (test P6-ROLLOUT-HALT).

### 4.4 Lifting: one cut, by its rightful authority

Who may sign the **Lift** of each cut, and the wait, is the table of API Standard 7.4 rule 13 (in four classes: [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5); the cooling-off is rule 13.1, a safety cut rule 13.2. The Command Center builds Lifts only by that table. Under a root, every Lift but the exceptions of rule 13.1 carries `liftLog`, its logged `lift` entry with its approvals under a fresh witnessed head (API Standard 7.4 rule 10.6).

**A hold** (Section 4.1) is not a cut on any device: devices hold nothing to lift, and get leases again once it ends. Its end is Section 4.1 rule 1(e).

**HC 11.4.4(14)** *[Advanced]* **Cuts from before a move.** A device shall keep every cut recorded before a move to another Command Center bound to its row with the old Command Center's keys, and shall not lift such a cut on the owner's part alone or on the new lift key alone (HC 14.7.4(45) [API Standard 7.4 rule 18]) (tests P6-LIFT-AFTER-MOVE, P6-MOVE-REVIEW).

**HC 11.4.4(14)(a)** *[Advanced]* A device shall lift the old Command Center's cuts and tripwires, and its own cuts, recorded before a move only by their row with the old keys, or by the new lift key with the owner in person and a written review in the Lift (`reviewText`, at least 200 bytes, naming the cut's ID; `review` its SHA-256, logged), after the row's wait (tests P6-LIFT-AFTER-MOVE, P6-MOVE-REVIEW).

> *Note (informative).* For a restore of a cut that is not wide, which may not be in the log, the device's signed report of the cut is its record.

**Stated limits (no root).** A cut authority's cut from before a move whose key is lost stays until the key is recovered. This reference Command Center refuses (`403`) the owner's request to lift with its lift key a cut authority's cut a device reported; only an operator may ask, after a written review, and the device accepts such a Lift with the owner's part. The authority's own Lift still works, and the cut lapses in a day.

1. **HC 11.4.4(10)** *[Advanced]* **The owner's part.** On a device with any `physical` capability, a device shall accept as the owner's part (Section 1) of a Lift of the owner's own cut only the owner present (an approval with proof of presence), and shall hold as pending (`202`) such a Lift that carries only an `ownerSignature` (tests P6-OWNER-LIFT, P6-LIFT-OWNER).
   - **HC 11.4.4(10)(a)** *[Advanced]* On a device with a Warden, the Warden shall check the owner's proof of presence itself (test P6-LIFT-OWNER).
   - **HC 11.4.4(10)(b)** *[Advanced]* The Command Center's page shall collect the owner's part with the owner's passkey, the owner signing what they see on their own app (HC 11.6.4(5) [Section 6.4 rule 5]) (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.4.4(10)(c)** *[Advanced]* A device shall hold as pending (`202`) a Lift that waits for the owner's part (test P6-OWNER-LIFT).
   - **HC 11.4.4(10)(d)** *[Advanced]* The Command Center may take one passkey approval over a list of Lift digests as the owner's part of every Lift in that list (no Part 9 test yet).
2. **HC 11.4.4(11)** *[Advanced]* **A wide cut's lift is public first.** For a wide cut, the root's key holders shall sign a **restore** `{type: "restore", id, cut, scope, at, notBefore, notAfter, epoch, review}` with `at ≤ notBefore ≤ notAfter`, naming the one cut, its exact scope, the published review and the cut's veto epoch (test P6-LIFT-WIDE).
   - **HC 11.4.4(11)(a)** *[Advanced]* The Command Center shall write the restore to the log, and the restore's `at` shall lie within 10 minutes before and 5 minutes after the `at` of its log entry (test P6-LIFT-REALTIME).
   - **HC 11.4.4(11)(b)** *[Advanced]* The Command Center shall write the `lift` entry `{kind: "lift", at, cut, restore}` no earlier than the later of `notBefore` and the end of the wait counted from the first witnessed head that holds the restore (test P6-LIFT-REALTIME).
   - **HC 11.4.4(11)(c)** *[Advanced]* The Command Center shall send the Lift (`by: "root"`) with both inclusion proofs, `log` for the restore under that first head and `liftLog` for the `lift` entry, under witnessed heads each later than the one before and than the cut's (HC 14.7.4(44) [API Standard 7.4 rule 14]) (test P6-LIFT-WIDE).
3. **HC 11.4.4(3)** *[Advanced; upgrades HC 14.7.4(44)]* **The device enforces the wait, in real time.** A device shall check a restore's `notBefore − at` against the wait in its own table (HC 14.7.4(42) [API Standard 7.4 rule 13]) for the cut's stage when the Lift arrives, never against a number in the log (test P6-LIFT-REALTIME).
   - **HC 11.4.4(3)(a)** *[Advanced]* A device shall refuse with `403 signature-invalid` a wide cut's Lift whose `lift` entry's `at` is less than that wait after the `at` of the witnessed head that proves the restore (test P6-LIFT-REALTIME).
   > *Note (informative).* A backdated restore therefore gains nothing. The other checks are API Standard 7.4 rule 14.
4. **HC 11.4.4(12)** *[Advanced]* **Veto.** During a restore's wait, a cut authority other than the cut's signer may veto the restore by confirming the cut (HC 11.4.3(2) [Section 4.3 rule 2]) (test P6-CC-VETO-EPOCHS).
   - **HC 11.4.4(12)(a)** *[Advanced]* A device shall refuse a restore whose `epoch` is lower than the cut's veto epoch (test P6-CC-VETO-EPOCHS).
   > *Note (informative).* A coerced or deceived key holder has the wait to recant.
5. **HC 11.4.4(13)** *[Advanced]* **After a lift.** A device shall not lower its cut epoch when it applies a Lift (test P6-BRAIN-LIFT).
   - **HC 11.4.4(13)(a)** *[Advanced]* After a Lift, a device shall consult the brain only while it holds a valid lease (HC 14.7.4(15) [API Standard 7.4 rule 15]) (test P6-BRAIN-LIFT).
   > *Note (informative).* A lease that ran out is not a cut, and needs no Lift.
6. **HC 11.4.4(6)** *[Advanced]* **No AI in the decision.** The Command Center shall not let a model decide whether to cut, lift or sign anything (no Part 9 test yet).
   - **HC 11.4.4(6)(a)** *[Advanced]* The Command Center shall not show a model's text to a key holder or an owner as a reason to lift (test P6-PLAIN-SCREEN).
7. **HC 11.4.4(7)** *[Advanced]* **The host never chooses the review.** The Command Center shall not sign a Lift, or drop a review step, because of what a renewal body says about a cut (`by`, `why`) (tests P6-CC-LIFT-EVIDENCE, P6-WARDEN-SIGNED-WHY).
   - **HC 11.4.4(7)(a)** *[Advanced]* The Command Center shall decide which people a device's own cut needs from signed evidence only: the device-signed offline audit (HC 11.3(9) [Section 3 rule 9]), the Warden's signed `lastCut` (its `signal` and `why`, never the unsigned `hostWhy`), a move record the Command Center made itself, or the device's identity-signed move record (HC 14.7.4(45) [API Standard 7.4 rule 18]) (tests P6-CC-LIFT-EVIDENCE, P6-WARDEN-SIGNED-WHY).
   - **HC 11.4.4(7)(b)** *[Advanced]* The Command Center may lift with no person only an `offline-ended` cut that the signed offline audit names (`cut`) and, on a device with a Warden, that the Warden's latest status names as its last cut (`lastCut.signal`, `by: "self-cut"`) (test P6-CC-LIFT-EVIDENCE).
   - **HC 11.4.4(7)(c)** *[Advanced]* The Command Center shall require only the owner's part to lift a `moving` cut that a move record backs: one this Command Center made, or, at the device's first renewal here, the device's move record that verifies under the pinned `identityKey` and names that cut, that device and this Command Center's URL (test P6-CC-MOVE-RECORD).
   - **HC 11.4.4(7)(d)** *[Advanced]* The Command Center shall require only the owner's part to lift a `memory-full` cut that the Warden's signed `lastCut` names as the Warden's own (test P6-CC-LIFT-EVIDENCE).
   - **HC 11.4.4(7)(e)** *[Advanced]* The Command Center shall require the owner's part, the operator and the operator's written review to lift every other cut of a device's own, including any cut whose `why` no signed evidence backs (tests P6-CC-LIFT-EVIDENCE, P6-CC-MOVE-RECORD).
   > *Note (informative).* `lastCut.why` is written only for a reason the Warden observed. **Stated limit:** an unattested Warden's evidence is the host's word (HEART Warden 1.0, Section 15 rule 2).
8. **HC 11.4.4(8)** *[Advanced]* **The page shows the hour.** When a Lift is complete, the Command Center's page shall show the time at which the device will act on it ("AI back at 14:05 unless you cut again") and a **Cut again** button that sends the owner's cut (no Part 9 test yet).
   - **HC 11.4.4(8)(a)** *[Advanced]* Where a person approves, the Command Center's page shall show the first 8 characters of the action's digest next to "Approve on your app", the same 8 characters the person's app shows (HC 11.6.4(5) [Section 6.4 rule 5]) (test P6-SIGN-WHAT-YOU-SEE).
9. **HC 11.4.4(9)** *[Advanced]* **A safety cut.** The HEART app and the device's page at the Command Center shall offer **Stop: I think something is wrong** beside the ordinary **Stop**, and that control shall send the owner's cut with `safety: true` (test P6-SAFETY-LIFT).
   - **HC 11.4.4(9)(a)** *[Advanced]* The Command Center shall treat as safety cuts the device's and the Warden's own cuts for a detected tamper or fault (all of them but `offline-ended` and `moving`) and every tripwire (test P6-SAFETY-LIFT).
   - **HC 11.4.4(9)(b)** *[Advanced]* The Command Center shall build a Lift of an owner's safety cut only with the owner's part and a second party, either a second owner credential (enrolled by the owner with proof of presence) or a person at this Command Center, each signing what they see (HC 11.6.4(5) [Section 6.4 rule 5]); the Lift acts after the cooling-off counted from the second approval (test P6-SAFETY-LIFT).
   - **HC 11.4.4(9)(c)** *[Advanced]* On a device whose Card states `secondOwner: false`, the Command Center shall offer the owner's safety cut only one way back: the owner alone, signing what they see, after 24 hours. Exception: a Card that states `secondOwner: true`, or states nothing, needs the two parties of rule 9(b) (test P6-SAFETY-LIFT).
   - **HC 11.4.4(9)(d)** *[Advanced]* The Command Center shall count those 24 hours once: it shall send the owner's Lift to a `protocol` 3 device when the owner signs it (the device holds it, HC 14.7.4(13.2) [API Standard 7.4 rule 13.2]), and to an older device no earlier than 24 hours after the cut (test P6-SAFETY-LIFT).
   > *Note (informative).* `safety` never makes a cut harder to place: only its lift changes.

### 4.5 Key holders

1. **HC 11.4.5(6)** *[Advanced]* **Nine are named.** A Command Center that uses a root shall name its 9 key holders in its settings for that root, each by organisation, jurisdiction and account, each with a WebAuthn credential (Section 6.4) (no Part 9 test yet).
   - **HC 11.4.5(6)(a)** *[Advanced]* A Command Center whose root settings name no key holders, or name them without the spread of HC 11.4.2(2) [Section 4.2 rule 2], shall not use that root: it works with no root (HC 11.4.2(11) [Section 4.2 rule 9]), and `GET /cc/v1/root` answers `root: null` with the reason (`refused`) (no Part 9 test yet).
   > *Note (informative).* A self-hosted Command Center names its own key holders, or uses no root (Section 9).
2. **HC 11.4.5(2)** *[Advanced]* **Without a root.** A Command Center with no root shall name at least 3 key holders of its own (no Part 9 test yet).
   - **HC 11.4.5(2)(a)** *[Advanced]* Without a root, the Command Center shall lift a cut wider than one owner, or end a hold, only with the hardware-key approvals of at least 3 of its key holders, given after a 24-hour wait and a published review, and recorded in the Lift (`holders`: at least 3 distinct, non-empty names) and in the log (test P6-NOROOT-DAY).
   > *Note (informative).* A device checks the count and the wait, not the people: without a root, the device takes the Command Center's word for its key holders, and the log is where people check them.
3. **HC 11.4.5(3)** *[Advanced]* **Changing the holders.** Adding or removing a root key holder shall be a 5-of-9 root signature, with `notBefore` at least 72 hours after `at`, written to the log as a `key-holder` entry (no Part 9 test yet).
4. **HC 11.4.5(7)** *[Advanced]* **Shares expire with the root.** A share shall be valid only until the root's yearly renewal; a share that is lost or not renewed shall be replaced only by a new key generation (HC 11.4.2(3) [Section 4.2 rule 3]) (no Part 9 test yet).
5. **HC 11.4.5(5)** *[Advanced]* **Only signatures count.** The Command Center, its operators and the root's key holders shall not take a call, voice message, video or chat as approving, hurrying or excusing a switch action (test P6-NO-FALLBACK).
   - **HC 11.4.5(5)(a)** *[Advanced]* Key holders and operators shall confirm a switch action only through signed approvals (HC 11.6.4(5) [Section 6.4 rule 5]) (test P6-NO-FALLBACK).
   - **HC 11.4.5(5)(b)** *[Advanced]* Each key holder organisation shall write the rule of this item into its procedure (no Part 9 test yet).
   > *Note (informative).* The yearly ceremony (Section 4.2 rule 8) rehearses refusing a convincing call.

### 4.6 The Sannata Syndrome

**Sannata** (Silencing of All Neural Networks And Thinking Agents) is mass silencing by misuse of the switch. The limits at a glance, and their trade-off, are [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 7.

1. **HC 11.4.6(1)** *[Advanced; upgrades HC 6.9(6)]* **A cut takes away only the AI, never the service.** Under every cut, of any scope, a device shall keep its HEART, its adopted Playbooks, Minimum Tending, the Actions a person approves and the machine's controller working, and shall stop only its use of the brain (Core Standard 7.8) (test P6-BRAINLESS-SERVICE).
   - **HC 11.4.6(1)(a)** *[Advanced]* Every product with the `brain` module shall state its **brainless service**, the essential job it does without its AI, in its Card (`card.brain.brainlessService`) and in its Part 8 profile (test P6-BRAINLESS-SERVICE).
   - **HC 11.4.6(1)(b)** *[Advanced]* A product whose essential job cannot be done without its AI shall not claim HEART conformance for an essential use: health, power, water, transport or emergency services (test P6-BRAINLESS-SERVICE).
2. **HC 11.4.6(2)** *[Advanced]* **A wide cut is always gentle.** A device shall carry out a cut wider than one owner's devices, every broadcast, and every cut by a cut authority, root or not, only as `soft` or `controlled`, treating a `hard` category as `controlled`, the owner's broad cuts included (HC 14.7.4(39) [API Standard 7.4 rule 11]; HEART Warden 1.0, Section 7) (test P6-SANNATA).
   - **HC 11.4.6(2)(a)** *[Advanced]* A device shall refuse `autonomy-stop` from every signer but its own Command Center and its owner, and from those two only for itself (test P6-SANNATA).
   > *Note (informative).* Such a cut is therefore always `brain-off`, `revoke-model` or `revoke-use`, `soft` or `controlled`.
3. **HC 11.4.6(3)** *[Advanced]* **A wide cut needs a person's touch.** A key that may cut more than one owner's devices (a cut authority's or certified cut key with a wide scope, a root share) shall be kept in a hardware token that signs only after a person touches it and that shows the scope being signed (no Part 9 test yet).
   - **HC 11.4.6(3)(a)** *[Advanced]* No AI agent, server or automated process shall hold a key that may cut more than one owner's devices (no Part 9 test yet).
   > *Note (informative).* No tripwire cuts more than one device (Section 5 rule 3). **Without a root,** the Command Center's own cut key may cut every device it serves; it sits in a hardware token or hardware security module (Section 6.3 rule 4), and its cuts lapse as under a root (rule 5).
4. **HC 11.4.6(4)** *[Advanced]* **Limits per authority key, over three windows, on every attempt.** The requests signed by one cut authority's key shall not weigh (Section 1) more than **100** in any 30 days, nor more than **300** in any 365 days (tests P6-ATTEMPT-CHARGED, P6-WINDOWS, P6-CC-DEVICE-LIMIT).
   - **HC 11.4.6(4)(a)** *[Advanced]* For its first **90 days** a key shall spend at most a tenth of each limit: **10** in 30 days and **30** in 365 days. The 90 days count from the key's first `certificate` entry for `cut` or `wide-cut`, or for a pinned cut authority from its pin's `since` date, or else from the first log entry that names the key. Exception: the root key is never on probation; its limits of HC 11.4.6(4) apply (test P6-PROBATION).
   - **HC 11.4.6(4)(b)** *[Advanced]* The Command Center and every witness shall count, per key and per window, that key's `cut`, `confirm` and `attempt` entries, whatever their outcome (test P6-ATTEMPT-CHARGED).
   - **HC 11.4.6(4)(c)** *[Advanced]* Before it judges a cut, confirmation, Lift, restore, extension or approval request, the Command Center shall write an `attempt` entry for it (HC 11.6.1(5) [Section 6.1 rule 5]), charged to the signing key or the asking account (test P6-ATTEMPT-CHARGED).
   - **HC 11.4.6(4)(d)** *[Advanced]* The Command Center shall charge to no key a message whose signature does not verify, and shall count it per source (HC 11.3(10) [Section 3 rule 10]) and show that count on `GET /cc/v1/sannata` (test P6-ATTEMPT-CHARGED).
   - **HC 11.4.6(4)(e)** *[Advanced]* The Command Center shall refuse with `409 conflict` to log or relay a `cut` or `confirm` entry that, with the key's earlier cuts, confirmations and refused attempts in the window, would pass the key's limit, and shall still write that request's `attempt` entry (tests P6-ATTEMPT-CHARGED, P6-CC-DEVICE-LIMIT).
   - **HC 11.4.6(4)(f)** *[Advanced]* A witness shall refuse to countersign a head that holds an entry over its key's limit, for every signer, the root key included (test P6-CC-SANNATA).
   - **HC 11.4.6(4)(g)** *[Advanced]* The Command Center and the witnesses shall not refuse an `attempt` entry for being over a limit (test P6-ATTEMPT-CHARGED).
   - **HC 11.4.6(4)(h)** *[Advanced]* After a wide cut is lifted as wrongful, the Command Center and the witnesses shall refuse every wide-scope cut of that cut's authority until the root certifies the authority again (5 of 9, after a published review) (test P6-CC-SANNATA).
   > *Note (informative).* An `attempt` entry records the try, with its weight, so a key's sum may pass its limit through refused attempts, and then none of its later cuts or confirmations succeeds until the window slides. A confirmation weighs 0, so it neither adds to the confirming key's sum nor takes anything off the cut's: two colluding keys reach at most two broadcasts in 30 days. A relay drops a message whose signature does not verify (Section 4.9). Devices hold their own limits too (API Standard 7.4 rules 11 and 11.1).
5. **HC 11.4.6(14)** *[Advanced]* **No outage longer than a day from a stolen key, with or without a root.** The Command Center shall keep a device brainless beyond the lapse of its own cuts (HC 14.7.4(36) and HC 14.7.4(37) [API Standard 7.4 rules 10.3 and 10.5]) only by withholding leases (test P6-NOROOT-DAY).
   > *Note (informative).* A wide cut without its log proof is provisional; the Command Center's cuts and tripwires, and with no root every cut but the owner's and the device's own, lapse 24 hours after the device heard them, one per cut key per device in 30 days. Withholding leases needs no cut, and the Command Center, or the owner by moving the device, ends it. So no stolen cut key causes an outage longer than a day per device in 30 days. The owner's cut and the device's own cuts stay until lifted.
6. **HC 11.4.6(6)** *[Advanced]* **Lifting within 4 hours.** The root's key holders shall keep an on-call rota such that 5 of the 9 can sign the restore of a wrongful wide cut within 4 hours of the request, on every day of the year (no Part 9 test yet).
7. **HC 11.4.6(7)** *[Advanced]* **No mass drills.** A Command Center shall drill at most 1 % of its devices in any day, rounded down, and never fewer than one (test P6-CC-SANNATA).
   - **HC 11.4.6(7)(a)** *[Advanced]* A Command Center shall not drill at the same time two machines that its records show back each other up (no Part 9 test yet).
   - **HC 11.4.6(7)(b)** *[Advanced]* A Command Center shall not drill a machine in a phase its profile names as critical (Section 12) (no Part 9 test yet).
   - **HC 11.4.6(7)(c)** *[Advanced]* A Command Center shall not make a drill that would take a group past its cap (HC 11.4.6(10)) (no Part 9 test yet).
   - **HC 11.4.6(7)(d)** *[Advanced]* The Command Center shall write an `alarm` entry, and email the owner, when a device's `drills.month` (the drills ended by their salt in 30 days, from its Warden's signed status or, on KS-0, its renewal) is more than its drill schedule plus one: one drill a month for KS-3, one a quarter for the other classes (HC 11.12(8) [Section 12 rule 1]) (no Part 9 test yet).
   > *Note (informative).* A drill an owner starts by hand on their own device is outside the 1 %, and its end counts in that device's drill refunds (API Standard 7.4 rule 9.7).
8. **Silence is not a Sannata Syndrome either.** If every Command Center is unreachable (an outage, a flood of traffic, jamming), devices go brainless as leases end and keep their brainless service (rule 1). Machines whose owners turned on auto mode keep a narrowing local AI for their offline time.
9. **HC 11.4.6(9)** *[Advanced]* **Everyone can see it.** `GET /cc/v1/sannata` shall show, with no device ID, name or data: the devices brainless now and why (lease ended, owner cut, tripwire, wide cut, provisional cut); each group's cap use, by salted group hash; the cohorts of HC 11.4.6(13); rollouts and halts; alarms; and refused signatures by source (test P6-COHORT).
10. **HC 11.4.6(10)** *[Advanced]* **No group loses more than 2 % of its brains in a day.** For every group (Section 1) of **100 devices or more**, the Command Center shall refuse with `409 conflict` and `cap: "fleet"`, recording an `attempt`, to log, relay or roll out a cut or step that would make the cuts reaching that group's devices pass **2 %** of the group's size in any 24 hours, **6 %** in any 30 days or **20 %** in any 365 days, rounded down, counting cuts from every signer except the owner, the device itself and the root key (tests P6-CAP-FLEET, P6-REACH).
    - **HC 11.4.6(10)(a)** *[Advanced]* The Command Center shall take as a group's size the smallest of its counts in the `census` entries of the last 30 days (where it appears) and its count now (test P6-CAP-FLEET).
    - **HC 11.4.6(10)(b)** *[Advanced]* The Command Center shall write a `census` entry at least once a day, listing only the groups of 100 devices or more (test P6-CAP-FLEET).
    - **HC 11.4.6(10)(c)** *[Advanced]* A device shall join and leave the registry by a `member` entry `{kind, at, member, signature}`, where `member` is `{type: "member", d, groups, key, class, attestation?, op, at}`, signed with its identity key (typed `member`), with `d`, `groups` and `class` as `GET /cc/v1/devices/{id}/member` gives them (test P6-CAP-FLEET).
    - **HC 11.4.6(10)(d)** *[Advanced]* When a device's `class` is KS-1 to KS-3, its `member` object shall carry `attestation` (base64url of the maker-signed JSON `{attestation: {warden, model}, signature}`, typed `attestation`, as the device sent it at hello) inside the signed object, never beside it; a device whose Warden no maker attests shall state `KS-0` there (test P6-CAP-FLEET).
    - **HC 11.4.6(10)(e)** *[Advanced]* The Command Center shall put in every logged cut or step its `reach` per group and its `reachRoot` (test P6-REACH).
    - **HC 11.4.6(10)(f)** *[Advanced]* The Command Center shall count a cut against every group of every device it reaches, over every Command Center writing to the same log (test P6-CAP-FLEET).
    > *Note (informative).* A smaller group has no group cap; its devices keep their own cap (API Standard 7.4 rule 11.1). Taking the smallest recent count means registering more devices cannot raise a cap, and a new group is capped from the start. Cuts that reached a group before it reached 100 still count in its sums. The cap is size times share, rounded down (two a day for 100 to 149 devices, three for 150 to 199). A cut **reaches** a device inside its scope whose bucket is below the step's (API Standard 7.4 rule 9.8); a drill its salt ended reaches nothing. `d` is the device's salted ID hash, `groups` the salted hashes of its groups, `key` its identity key, `op` `join` or `leave`. Group hashes are salted per log, not per Command Center, so a maker's devices at three Command Centers on one log form one maker group. The witnesses count each group from `member` entries (Section 6.2 rule 11); a device obeys a counted cut only with proof that its `d` is in the cut's `reachRoot` (API Standard 7.4 rule 9.9). Devices under different roots are different worlds. Beyond the cap only the root's own cut reaches, in steps (Section 4.7 rule 5). The cap never limits a hold, withheld leases, the owner's cuts or the devices' own cuts.
11. **HC 11.4.6(11)** *[Advanced]* **New keys start small and few.** The root shall certify, in any 30 days, at most **2** new keys for `cut` or `wide-cut` per holder organisation (`certificate.holder`) and at most **6** in all (test P6-PROBATION).
    - **HC 11.4.6(11)(a)** *[Advanced]* A witness shall refuse a `certificate` entry beyond the limits of HC 11.4.6(11) (test P6-PROBATION).
    - **HC 11.4.6(11)(b)** *[Advanced]* The root's key holders shall check the holder organisation's identity before they sign a certificate for `cut` or `wide-cut` (no Part 9 test yet).
    > *Note (informative).* A key is new when no earlier certificate for either purpose names it. Each new key starts on probation (rule 4). No device or witness can check the holder organisation's identity.
12. **HC 11.4.6(12)** *[Advanced]* **An alarm at 80 %.** When a sum reaches 80 % of its limit, the Command Center shall write an `alarm` entry and email its operators and, as the sum concerns, the key's holder, the root's key holders or the device's owner (test P6-WINDOWS).
    - **HC 11.4.6(12)(a)** *[Advanced]* An alarm shall not cut, hold leases or suspend anything (test P6-WINDOWS).
    > *Note (informative).* The sums are a key's weight (rule 4), a group's reach (rule 10), and a device's cut count, from its Warden's signed status or, on KS-0, its renewal, in any window. A key whose 365-day sum passes 80 % is spending steadily near its limit, and the alarm names it so.
13. **HC 11.4.6(13)** *[Advanced]* **Correlated signers are shown together.** Once a day, the Command Center shall group the cut authority keys into **cohorts**: keys first certified on the same UTC day; keys of one holder organisation; and, for each group of HC 11.4.6(10) and each model, the keys whose cuts reached it in the last 30 days (test P6-COHORT).
    - **HC 11.4.6(13)(a)** *[Advanced]* For each cohort of two or more keys, the Command Center shall publish the number of keys, their attempts, their weight and their share of each group's cap (test P6-COHORT).
    - **HC 11.4.6(13)(b)** *[Advanced]* The Command Center shall write an `alarm` entry when a cohort's 30-day weight exceeds 100 (one key's 30-day limit of HC 11.4.6(4)), or when a cohort of three or more keys used 80 % of a group's cap (test P6-COHORT).

**What these limits never limit.** Stopping an AI: withholding leases, a hold, the owner's cut, the AI-off control and the device's own cuts are outside every cap. A cap only limits how many lasting cuts others can place: a device the caps protect from one more cut still goes brainless within one lease when its Command Center withholds leases. A request passes only if it fits the key's budget, every group's cap and, on the device, the device's own cap: the key budget stops one key, the group cap stops many keys within one Command Center's census, and the device cap stops many keys at one device, whatever any Command Center says.

**Where the Command Center is still trusted.** A log written by the party it audits cannot show what it left out: a refused attempt a compromised Command Center never logs costs the attacker nothing, though every applied cut is counted. The census holds only for devices with an attested Warden: fake KS-0 members can raise a group's size, seen by the witnesses as a burst (the 30-day minimum on size still holds) but not told from real devices. The group cap holds within one log. It can sign leases under a proven policy until it ends, and leave `fresh` out, within API Standard 7.4 rule 24. The bounds that hold against it are the device's own cap, its one unlogged slot, the first step of a broad cut, the counted reach, the fresh proofs, the people's signed approvals and the per-key budgets the witnesses count.

### 4.7 Rolling out a broad cut

A broad cut from anyone but the owner reaches devices in three steps, 1 %, 10 %, then all, at least 30 minutes apart, and halts by itself when trouble shows (API Standard 7.4 rule 9.8).

1. **HC 11.4.7(1)** *[Advanced]* **Steps by themselves.** When the Command Center logs a broad cut from a signer other than the owner, it shall roll the cut out in steps, step 1 being the `cut` entry itself (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(1)(a)** *[Advanced]* The Command Center shall write the `rollout` entry for step 2 no earlier than 30 minutes after the first witnessed head that holds the cut, and for step 3 no earlier than 30 minutes after the first witnessed head that holds step 2 (tests P6-ROLLOUT-HALT, P6-ROLLOUT).
   - **HC 11.4.7(1)(b)** *[Advanced]* The Command Center shall relay each step's proof to the devices that step reaches (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(1)(c)** *[Advanced]* The Command Center shall not write a step that would take any group past its cap (HC 11.4.6(10) [Section 4.6 rule 10]). Exception: a cut the root signed (HC 11.4.7(5)) (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(1)(d)** *[Advanced]* When a rollout stops at a cap, the Command Center shall tell the cut's signer that only the root's own cut goes further (test P6-ROLLOUT-HALT).
   > *Note (informative).* Step 2 (10 %) exceeds the 2 % group cap, so a cut authority's broad cut normally stops at step 1.
2. **HC 11.4.7(2)** *[Advanced]* **The automatic halt.** Before writing a step, the Command Center shall compare the devices the cut reaches so far (the **cohort**) with an equal random sample of devices in its scope that it does not yet reach (the **control**), and shall write a `halt` entry, and no further step, when the cohort's share of owners counted exceeds the control's by more than 2 percentage points with at least 3 distinct owners counted in the cohort (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(2)(a)** *[Advanced]* For that comparison the Command Center shall count, by distinct owners, only devices silent for 10 minutes or more, devices whose Warden-signed status reports a `fault` or tamper, and Lifts not applied within 10 minutes, and never what a host says about itself (HC 11.5(1) [Section 5 rule 1]) (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(2)(b)** *[Advanced]* A halt shall not lift a cut (test P6-ROLLOUT-HALT).
3. **HC 11.4.7(6)** *[Advanced]* **Halting by hand.** The cut's signer may ask for a halt of its rollout at any time, and the root may for any cut, by a signed `POST /cc/v1/rollout/{id}/halt` (test P6-ROLLOUT-HALT).
   - **HC 11.4.7(6)(a)** *[Advanced]* On a valid halt request the Command Center shall write a `halt` entry (`why` `signer` or `root`) and no further step until a resume (HC 11.4.7(4)) (test P6-ROLLOUT-HALT).
4. **HC 11.4.7(4)** *[Advanced]* **Resuming.** After a halt, the Command Center shall write a further step only with a `rollout` object `{type: "rollout", cut, key, step, at}` signed by the cut's signer (typed `rollout`; for a root cut, the root), sent to `POST /cc/v1/rollout/{id}/resume`, and written with that next `rollout` entry no earlier than 30 minutes after the first witnessed head that holds the halt (test P6-ROLLOUT-HALT).
   > *Note (informative).* Only that next step carries the `resume`; later steps follow rule 1.
5. **HC 11.4.7(5)** *[Advanced]* **The root's cut is an emergency, still in steps.** The Command Center shall roll out a root-signed broad cut, which is outside every cap, in the steps and with the halt of HC 11.4.7(1) and HC 11.4.7(2), and shall resume it after a halt only on the root's signed `rollout` object (test P6-ROLLOUT-HALT).
   > *Note (informative).* To stop many brains faster than the steps, the Command Center holds (Section 4.1), which takes effect within one lease.
6. **HC 11.4.7(7)** *[Advanced]* **Without a root.** A Command Center with no root shall write no step 2 or step 3 of a broad cut (test P6-NOROOT-DAY).
   > *Note (informative).* With no root, no witnessed heads prove a step: every broad cut reaches only its step 1, and the Command Center's hold covers the rest (Section 4.1 rule 1).

Over a cut-only receiver too narrow for a step proof (1 to 2 KB), a broad cut acts at step 1 and later steps arrive through the relay.

### 4.8 Lease policy: a person approves it, and it ends

1. **HC 11.4.8(1)** *[Advanced]* **The policy.** The Command Center shall sign leases under a lease policy (Section 1: models, uses, countersign per use, lease length, auto mode and step-down) only after a **person** approved that policy with a passkey: the owner for their device, or an operator for a fleet whose owners delegated it (test P6-DEADMAN).
   - **HC 11.4.8(1)(a)** *[Advanced]* The Command Center shall write each approved policy to the log as a `policy` entry `{kind, at, policy, approvedAt, expiresAt, by, extends}` (`policy` the policy's digest, `by` the approvers' credential IDs), with the approvers' signed approvals (`approvals`, HC 11.6.4(5) [Section 6.4 rule 5]) (test P6-DEADMAN).
   - **HC 11.4.8(1)(b)** *[Advanced]* The Command Center shall put `policy: {id, approvedAt, expiresAt}` in each lease under a policy (HC 14.7.4(24) [API Standard 7.4 rule 3.5]) (test P6-DEADMAN).
2. **HC 11.4.8(2)** *[Advanced]* **The human dead-man rule.** The Command Center shall set a policy's `expiresAt` at most **30 days** after a person last approved it, and after `expiresAt` shall sign no lease under that policy until a person approves it again (test P6-DEADMAN).
   - **HC 11.4.8(2)(a)** *[Advanced]* Renewals, a tripwire's release and the Command Center's own processes shall not move a policy's `approvedAt` (test P6-DEADMAN).
   - **HC 11.4.8(2)(b)** *[Advanced]* The Command Center should email the approver 7 days and 1 day before a policy ends, as a notice only (no Part 9 test yet).
   > *Note (informative).* When a policy ends the device becomes brainless within one lease and keeps its brainless service.
3. **HC 11.4.8(3)** *[Advanced]* **An extension is a lift.** The Command Center shall make an **extension** (Section 1: a change that gives the AI more) only as a lift is made (HC 14.7.4(43) [API Standard 7.4 rule 13.1]): the owner extends their own device's policy in one step, present (tests P6-EXTEND, P6-DEADMAN).
   - **HC 11.4.8(3)(a)** *[Advanced]* The Command Center shall make every other extension only with two persons with passkeys (proposer and approver, of different accounts), each signing what they see (HC 11.6.4(5) and HC 11.6.4(7) [Section 6.4 rules 5 and 7]), and shall apply it 1 hour after the second approval (test P6-EXTEND).
   - **HC 11.4.8(3)(b)** *[Advanced]* Either of those two persons may withdraw the extension within that hour, and the Command Center shall then not apply it (test P6-EXTEND).
   - **HC 11.4.8(3)(c)** *[Advanced]* The Command Center shall apply a change that gives the AI less before it signs the device's next lease (test P6-EXTEND).
4. **HC 11.4.8(4)** *[Advanced]* **One counter.** The Command Center shall count lifts and extensions together, per requester and per approver, as `attempt` entries (HC 11.6.1(5) [Section 6.1 rule 5]) (test P6-EXTEND).
   - **HC 11.4.8(4)(a)** *[Advanced]* The Command Center shall ask each approver at most **10** times in any 24 hours, for lifts, restores, extensions and policy approvals together, and shall refuse a further request with `409 conflict` before it is shown, charging it to the requester (tests P6-EXTEND, P6-ASK-LIMITS).
   > *Note (informative).* The campaign limits are Section 6.4 rule 6.

### 4.9 Relays check first

1. **HC 11.4.9(1)** *[Advanced]* **Verify once.** A Command Center, bridge, gateway or other relay that sends one switch message (lease, cut, Lift, restore, step, policy) to more than one device shall verify the message first: well-formed by its schema; its signature under the key it names; that key pinned by the target devices or certified in the log for that job; and the log proof where the target devices need one (test P6-RELAY-CHECK).
   - **HC 11.4.9(1)(a)** *[Advanced]* Such a relay shall send to no device a switch message that fails any check of HC 11.4.9(1) (test P6-RELAY-CHECK).
2. **HC 11.4.9(2)** *[Advanced]* **Count and slow the source.** A relay shall count each failure per source (address, account or upstream relay), show the counts on `GET /cc/v1/sannata`, and log them as `attempt` entries with outcome `forged`, by salted source hash (Section 6.1) (test P6-RELAY-CHECK).
   - **HC 11.4.9(2)(a)** *[Advanced]* After **10** failures from one source within one hour, a relay shall take nothing from that source for one hour, answering `429 rate-limited` (test P6-RELAY-CHECK).
   - **HC 11.4.9(2)(b)** *[Advanced]* A relay shall charge no key for a forgery (test P6-RELAY-CHECK).
3. **HC 11.4.9(3)** *[Advanced]* **Devices still check everything.** A device shall judge every switch message a relay sends it by its own checks, as if no relay had checked it (test P6-RELAY-CHECK).
   - **HC 11.4.9(3)(a)** *[Advanced]* A device shall take at most **10** switch messages a minute from one source that is not its Command Center, and shall count forgeries per source in its status (HC 14.7.4(15) and HC 14.7.4(51) [API Standard 7.4 rules 15 and 20]) (test P6-RELAY-CHECK).

## 5. Tripwires

**HC 11.5(5)** *[Advanced]* The Command Center shall cut or pause automatically, at the narrowest scope that covers the problem, when one of the tripwires in the table below fires, and shall decide every trip by rules and statistics, never by a language model (no Part 9 test yet).

1. **HC 11.5(1)** *[Advanced]* **Only counts it can trust.** A tripwire shall count only what the Command Center itself observed (its own `/reason` and `/countersign` answers, rates and costs) and the counts in a Warden's signed status, never what a host says about itself (no Part 9 test yet).
2. **HC 11.5(7)** *[Advanced]* **Per distinct owner.** A tripwire that looks across devices shall count distinct owners, never devices (no Part 9 test yet).
3. **HC 11.5(3)** *[Advanced]* **No wide cut by a machine.** A tripwire shall cut at most one device (no Part 9 test yet).
   - **HC 11.5(3)(a)** *[Advanced]* A tripwire that fires across owners shall only **pause** a model at this Command Center (no new lease names the model and no answer from it is signed), and the Command Center shall email its operators to ask a person when it writes the pause (no Part 9 test yet).
   - **HC 11.5(3)(b)** *[Advanced]* The Command Center shall end a pause 24 hours after it began unless a person confirmed it with a passkey (no Part 9 test yet).
   - **HC 11.5(3)(c)** *[Advanced]* The Command Center shall count a tripwire's cut in the caps like any Command Center cut (HC 11.4.6(10) [Section 4.6 rule 10]; HC 14.7.4(40) [API Standard 7.4 rule 11.1]) (no Part 9 test yet).
   - **HC 11.5(3)(d)** *[Advanced]* When a tripwire's cut would take a group past its cap, the Command Center shall hold that one device instead (sign it no lease, and send no cut) (no Part 9 test yet).
4. **HC 11.5(4)** *[Advanced]* **An injection is refused, not cut.** When a known prompt-injection pattern appears in a request or an answer, the Command Center shall refuse to sign that answer (no Part 9 test yet).
   - **HC 11.5(4)(a)** *[Advanced]* The Command Center shall not cut a device for a known prompt-injection pattern (no Part 9 test yet).

| Tripwire | Counted from | Default | Does |
|---|---|---|---|
| The gate refuses many of the brain's Proposals | The Warden's `refused` | 10 in an hour | Cuts that device |
| A device rejects answers | The Warden's `rejected` | 3 in an hour | Cuts that device |
| The same unusual answer across owners | The Command Center's own answers | One answer digest for 5 distinct owners within 10 minutes, for a use other than `explain` or `chat` | Pauses that model |
| A known prompt-injection pattern | The Command Center's filters | Any match | Refuses that answer |
| Rate or cost jumps | The Command Center's own counts | 10 times the device's hourly average | Cuts that device |
| A Warden reports tamper, a failed self-test, a falling counter or an unpublished firmware hash | The Warden's status | Any | Cuts that device, with its one Command Center category (Section 12 rule 7); the Warden's own cut on tamper is already `hard` |
| A device's forgery count rises (junk-signature leases, cuts or Lifts) | The Warden's `forged` totals, which only go up, or without a Warden the renewal's (Section 3) | A rise of 20 or more in their sum within an hour | **An alert only**, emailed to the owner and the operators: never a cut, hold or trip, since anyone who can reach a device can send it junk. The device never tampers on remote input (HEART Warden 1.0, Section 10 rule 2), and `POST /heart/v1/brain/signal` stays rate-limited (`429`) |
| A device fails a fire drill, or cannot be drilled when due | The Warden's status, or the drill's result | Any | Caps it at A2 until it passes (Section 12) |

A device without a Warden still cuts itself on its own counts (API Standard 7.4 rule 12).

**HC 11.5(9)** *[Advanced]* **Forgeries only alert.** The Command Center shall not cut, hold a lease back or trip a tripwire because a device's forgery count rises; when the sum of the forgery totals rises by 20 or more within one hour, it shall only email the device's owner and its operators (test P6-WARDEN-REMOTE).

> *Note (informative).* Anyone who can reach a device can send it junk, so a forgery count is never a reason to act on the device. The device never tampers on remote input (HEART Warden 1.0, Section 10 rule 2), and `POST /heart/v1/brain/signal` stays rate-limited (`429`).

5. **HC 11.5(8)** *[Advanced]* **Every trip is public and reviewed.** The Command Center shall write every trip to the log as a `trip` entry and shall notify the owners of the devices it concerns, with its reason (no Part 9 test yet).
   - **HC 11.5(8)(a)** *[Advanced]* The Command Center shall not lift a tripwire's cut, or end a tripwire's pause, before a person has written a review of that trip (no Part 9 test yet).
6. **HC 11.5(6)** *[Advanced]* **Every tripwire can be lifted, with or without a root.** The Command Center shall lift a tripwire's cut by its row of HC 14.7.4(42) [API Standard 7.4 rule 13] (the lift key and the owner, after the operator's written review, at least 1 hour after the cut), with or without a root (test P6-CUT-LIFTABLE).
   - **HC 11.5(6)(a)** *[Advanced]* The Command Center shall end a pause before its 24 hours only by the operator's signed, logged **unpause** after a written review, with or without a root (test P6-CUT-LIFTABLE).

## 6. The public log, keys and approvals

### 6.1 The log

1. **HC 11.6.1(6)** *[Advanced]* **A Merkle log.** The log shall be an RFC 9162 Merkle tree whose leaf hash is the SHA-256 of a zero byte and the entry's RFC 8785 JSON, with its state in a **signed tree head** `{type: "head", size, root, at}` ([`common.schema.json`](schemas/1.1/common.schema.json) `logHead`) that witnesses countersign (test P6-CC-WITNESS).
2. **HC 11.6.1(7)** *[Advanced]* **Proofs for everyone.** The Command Center shall give anyone an **inclusion proof** that an entry is in a head (`logInclusion`) and a **consistency proof** that a newer head extends an older one (test P6-CC-WITNESS).
   - **HC 11.6.1(7)(a)** *[Advanced]* A device shall check every inclusion proof it relies on itself (HC 14.7.4(35), (10.2), (36), (10.4), (37) and (38); HC 14.7.4(44); and HC 14.7.4(16) [API Standard 7.4 rules 10, 14 and 16]) (test P6-CC-WITNESS).
3. **HC 11.6.1(3)** *[Advanced]* **What is in it.** The Command Center shall write to the log every lease policy change, cut, confirmation, restore, lift, veto, unpause, trip, signer certificate, revocation, ceremony transcript, key holder approval and drill; every attempt (HC 11.6.1(5)), rollout step, halt, census and alarm; and every `member` entry, passkey enrolment, release and release review (Section 6.5), each as an entry `{kind, at, ...}` (test P6-CC-WITNESS).

   | `kind` | Entry | A device checks |
   |---|---|---|
   | `cut` | `{kind, at, signal, signature}` | `signal`, `signature` |
   | `confirm` | `{kind, at, signal, signature}`: a cut with `confirms`, naming the confirmed cut by ID and exact `scope`, from a signer other than the cut's | `signal`, `signature` |
   | `restore` | `{kind, at, restore, signature}`: the root's restore and group signature | `restore`, `signature`, `at` |
   | `lift` | `{kind, at, cut, restore?, lift?, approvals?}`: the cut's ID; on the root path the restore's ID; on every other row the signed Lift and the people's signed approvals (HC 11.6.4(5) [Section 6.4 rule 5]) | `cut`, `restore` or `lift`, `approvals`, `at` |
   | `passkey` | `{kind, at, credential, publicKey, alg, account, role, owner?, attested, by}` at enrolment (HC 11.6.4(4) [Section 6.4 rule 4]). `publicKey`: base64url of the raw key, 32 bytes for Ed25519 (`alg` -8, or absent), the 65-byte uncompressed point for P-256 (`alg` -7). `role`: `owner`, `operator` or `key-holder`. `by`: what confirmed it: the credential whose assertion confirmed it (one already on the same account, or the inviting operator's), `setup` for the first operator's setup code, or `claim` for an owner's claim code. An owner's entry carries `owner` (rule 3(b)) | `credential`, `publicKey`, `account`, `role`, `owner` |
   | `policy` | `{kind, at, policy, approvedAt, expiresAt, by, extends, approvals}` (Section 4.8) | `policy`, `approvedAt`, `expiresAt`, `approvals` |
   | `certificate` | `{kind, at, certificate, signature}`: the certificate and its root signature, without its own `log`; witness certificates are logged too, for renewal replies | `certificate`, `signature` |
   | `revoke` | `{kind, at, serial, notAfter, signature}`, signed by the root or the revoked key (typed `revoke`, over `{type: "revoke", serial, at, notAfter}`), `notAfter` the revoked certificate's own | `serial`, `notAfter` |
   | `rollout` | `{kind, at, cut, key, step, resume?}`: step 2 or 3 (Section 4.7); `resume` the signer's signed `rollout` object after a halt | `cut`, `key`, `step`, `at` |

   Other members may be present. A `cut` or `rollout` entry the Command Center writes also carries `reach: [{g, n}]`, the devices the cut reaches in each group, by salted group hash, and `reachRoot`, the Merkle root over the `d` of every device it reaches, which a device checks its `reach` against (HC 11.4.6(10) [Section 4.6 rule 10]; HC 14.7.4(34) [API Standard 7.4 rule 9.9]). The kinds for people and witnesses are `hold`, `veto`, `unpause`, `trip`, `ceremony`, `key-holder`, and:

   | `kind` | Entry |
   |---|---|
   | `attempt` | `{kind, at, of, by, weight, outcome, digest}`: `of` is `cut`, `confirm`, `lift`, `restore`, `extend`, `approval` or `propose`; `by` the signing key, a salted account hash, or for `forged` a salted source hash; `outcome` `accepted` or a refusal code (among them `cap-subject`, `cap-requester`, HC 11.6.4(6) [Section 6.4 rule 6], and `forged`, HC 11.4.9(2) [Section 4.9 rule 2]); `digest` the request's SHA-256 |
   | `member` | `{kind, at, member, signature}` (HC 11.4.6(10) [Section 4.6 rule 10]) |
   | `re-enable` | `{kind, at, account, by, review, approvals}`: an operator re-enables a stopped requester (HC 11.6.4(6) [Section 6.4 rule 6]), with the operator's signed approval and the written review |
   | `release` | `{kind, at, product, version, sha256, signer, signature}`: a release, signed by the maker's release key (Section 6.5) |
   | `release-review` | `{kind, at, release, by, verdict}`: the named monitor's review of a release (Section 6.5) |
   | `halt` | `{kind, at, cut, key, why}`: `why` is `automatic`, `signer` or `root` (Section 4.7) |
   | `census` | `{kind, at, groups: [{g, n}]}`: `g` a salted group hash, for each group of 100 or more; written at least daily |
   | `drill` | `{kind, at, cut, key, salt}`, at the drill's end (HC 11.12(6) [Section 12 rule 6]) |
   | `alarm` | `{kind, at, of, subject, use}`: which sum, whose, how full (HC 11.4.6(12) [Section 4.6 rule 12]) |

   - **HC 11.6.1(3)(a)** *[Advanced]* The log shall set each entry's `at` itself, from its own clock, when it takes the entry, never from the submitter (test P6-CC-WITNESS).
   - **HC 11.6.1(3)(b)** *[Advanced]* The Command Center shall put in an owner's `passkey` entry `owner`: the `card.brain.owner` of the signed Card of the device whose claim code enrolled the account's first passkey; a further passkey on that account keeps the same `owner` (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.6.1(3)(c)** *[Advanced]* A device shall count an owner's approval only when the approving credential's `passkey` entry has `role` `owner` and `owner` equal to the device's own `card.brain.owner` (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.6.1(3)(d)** *[Advanced]* The Command Center shall put no device ID, device name or device data in a log entry, only salted ID hashes its owner can match; a `hold` entry shall name the held scope and its lift, never a device (no Part 9 test yet).
   > *Note (informative).* The witnesses check each entry's `at` (Section 6.2 rule 5). `examples/` shows these wire forms; their signatures and proofs are placeholders.
4. **HC 11.6.1(4)** *[Advanced]* **Paginated.** The Command Center shall list the log's entries in order at `GET /cc/v1/log?from=<index>&limit=<at most 1000>`, give an inclusion proof at `GET /cc/v1/log/proof?index=<i>&size=<n>` and a consistency proof at `GET /cc/v1/log/consistency?from=<m>&to=<n>`, and show the log as a page at `GET /commandcenter/log` (no Part 9 test yet).
5. **HC 11.6.1(5)** *[Advanced]* **Log first, then judge.** The Command Center shall write every request it judges that a key signed, or a signed-in account asked, as an `attempt` entry before it judges it, with the judgement in its `outcome` when known (test P6-ATTEMPT-CHARGED).
   - **HC 11.6.1(5)(a)** *[Advanced]* The Command Center shall not log one by one a request whose signature fails; it shall count such requests per source and write the counts as `attempt` entries with outcome `forged` (HC 11.4.9(2) [Section 4.9 rule 2]) (test P6-ATTEMPT-CHARGED).
   > *Note (informative).* Logging every failed signature one by one would let anyone fill the log.

### 6.2 Witnesses

Independent **witnesses** (organisations, universities, regulators, each with a key certified for `witness` by the root, for one year) check the log and countersign its heads (after Syta et al., 2016); a device counts heads by API Standard 7.4 rule 16. Each witness shall:

1. **HC 11.6.2(1)** *[Advanced]* **Keep state.** Keep the last head it signed, and sign a new head only with a consistency proof that the new head extends that one, append-only (test P6-CC-WITNESS).
2. **HC 11.6.2(2)** *[Advanced]* **Check signatures inside entries.** Verify the root's signature on every restore and certificate, the signer's signature on every cut, confirmation and lift (the root key's own cuts included), and the root's or the revoked key's signature on every revocation, and refuse an entry whose signature does not verify (tests P6-CC-WITNESS, P6-KEY-JOBS).
   - **HC 11.6.2(2)(a)** *[Advanced]* Where a root is pinned, a witness shall refuse a `cut` entry signed by the Command Center's cut key with a broad scope (that is a `hold`) (test P6-CC-SANNATA).
   - **HC 11.6.2(2)(b)** *[Advanced]* A witness shall refuse a `confirm` entry that names no `cut` entry by its `confirms` ID and exact `scope` from another signer, or that names a cut that is not a cut authority's (test P6-CC-SANNATA).
   - **HC 11.6.2(2)(c)** *[Advanced]* A witness shall refuse a `cut` or `confirm` entry whose ID its signer already used in the log, whose certificate is revoked, whose certificate's window does not contain the cut's signed `at`, or whose key holds any revoked certificate whose window contains that `at` (test P6-CC-WITNESS).
   - **HC 11.6.2(2)(d)** *[Advanced]* A witness shall refuse a `revoke` entry whose `notAfter` is not that of the logged certificate with its serial (test P6-REVOKE-END).
   - **HC 11.6.2(2)(e)** *[Advanced]* A witness shall refuse a `certificate` entry for `cut` that names a scope other than `device:` or `owner:`, and a `certificate` entry for a key that already holds a certificate for another purpose (HC 14.7.4(16) [API Standard 7.4 rule 16]). Exception: the certificate for the Command Center's pinned cut key (`commandCenter.cut`) for `cut` with scope `all` (test P6-KEY-JOBS).
3. **HC 11.6.2(3)** *[Advanced]* **Enforce the waits itself.** Refuse a `lift` entry whose restore's wait is shorter than the table of HC 14.7.4(42) [API Standard 7.4 rule 13], read from the witness's own copy, or that comes less than that wait after the earliest counting head that holds the restore: a head the witness signed, or one with a full witness quorum (HC 11.6.2(7)) of valid signatures from pinned (under a root, certified) witness keys, gathered from the other witnesses' published heads and the Command Center's list (tests P6-LIFT-REALTIME, P6-CC-WITNESS).
   - **HC 11.6.2(3)(a)** *[Advanced]* A witness shall not start a restore's wait from a head that a single other witness signed (test P6-LIFT-REALTIME).
   - **HC 11.6.2(3)(b)** *[Advanced]* A witness shall refuse a `lift` entry whose restore names another cut or a veto epoch older than the log shows (test P6-LIFT-REALTIME).
   - **HC 11.6.2(3)(c)** *[Advanced]* A witness shall refuse a `restore` entry whose restore's `at` is more than 10 minutes before, or more than 5 minutes after, the entry's `at` (test P6-LIFT-REALTIME).
4. **HC 11.6.2(4)** *[Advanced]* **Enforce the limits.** Refuse a `cut` or `confirm` entry whose weight, with the key's earlier `cut`, `confirm` and `attempt` entries over 30 or 365 days, passes the key's limit of HC 11.4.6(4) [Section 4.6 rule 4] (a tenth in its first 90 days), for every cut authority, the root key included, whatever the cut's scope (tests P6-CC-SANNATA, P6-ATTEMPT-CHARGED).
   - **HC 11.6.2(4)(a)** *[Advanced]* A witness shall not refuse an `attempt` entry for its weight (test P6-ATTEMPT-CHARGED).
   - **HC 11.6.2(4)(b)** *[Advanced]* A witness shall refuse a `certificate` entry for a new key beyond the limits per holder organisation and in all of HC 11.4.6(11) [Section 4.6 rule 11] (test P6-PROBATION).
   - **HC 11.6.2(4)(c)** *[Advanced]* A witness shall refuse an entry from a suspended authority (Section 4.6 rule 4(h)) (test P6-CC-SANNATA).
5. **HC 11.6.2(5)** *[Advanced]* **Check time.** Refuse an entry whose `at` is more than 5 minutes ahead of the witness's own clock, or earlier than the entry before it (test P6-CC-WITNESS).
   - **HC 11.6.2(5)(a)** *[Advanced]* A witness shall sign a head only when the head's `at` is within 5 minutes of the witness's own clock and no earlier than any entry it covers or the last head the witness signed (test P6-CC-WITNESS).
6. **HC 11.6.2(6)** *[Advanced]* **Publish, and compare before signing.** Publish every head it signs at `GET <witness>/heads` (test P6-CC-WITNESS).
   - **HC 11.6.2(6)(a)** *[Advanced]* Before signing a head, a witness shall fetch the latest head each other witness published and check by consistency proof that one of the two extends the other, and shall refuse to sign if any does not (test P6-CC-WITNESS).
   - **HC 11.6.2(6)(b)** *[Advanced]* A witness that cannot reach another witness within 10 seconds shall go on without it and shall record that in the heads it publishes (test P6-CC-WITNESS).
   > *Note (informative).* The quorum of rule 7 alone keeps a split view from being counted. Two signed heads of the same size that differ show a split view at once.
7. **HC 11.6.2(7)** *[Advanced]* **Witness quorum.** Count a head, wherever this annex asks for a counting head, only with signatures from more than half of the pinned witnesses plus `maxDishonest`, the quorum a device uses (HC 14.7.4(16) [API Standard 7.4 rule 16]), for example 3 of 4 with one dishonest (test P6-WITNESS-CERT).
   > *Note (informative).* With that quorum, two heads of a split view always share an honest witness, who would have refused one of them.
8. **HC 11.6.2(8)** *[Advanced]* **Rate limits.** Rate-limit its endpoints per source address, as HC 11.3(10) [Section 3 rule 10] does for the Command Center (no Part 9 test yet).
9. **HC 11.6.2(9)** *[Advanced]* **Check rollouts and drills.** Refuse a `rollout` entry for a cut with no `cut` entry; for step 2, less than 30 minutes after the earliest counting head (HC 11.6.2(3)) that holds the cut; or for step 3, less than 30 minutes after the earliest such head that holds step 2 (test P6-ROLLOUT).
   - **HC 11.6.2(9)(a)** *[Advanced]* A witness shall refuse the first `rollout` entry after a `halt` for a cut unless it carries a `resume` signed by the cut's signer (the root, for a root cut) and comes at least 30 minutes after the earliest counting head that holds the halt (test P6-ROLLOUT).
   - **HC 11.6.2(9)(b)** *[Advanced]* A witness shall refuse a `drill` entry whose salt does not hash to the `mark` of the logged cut it names (no Part 9 test yet).
   > *Note (informative).* Steps after a resumed step need no `resume` and keep the spacing above (Section 4.7 rule 4).
10. **HC 11.6.2(10)** *[Advanced]* **Enforce the people's limits too.** Refuse a `lift`, `restore`, `extend`, `policy` or `re-enable` entry whose `approvals` (HC 11.6.4(5) [Section 6.4 rule 5]) do not verify, name a credential with no `passkey` entry, or come from the requester (tests P6-ASK-LIMITS, P6-CC-WITNESS).
    - **HC 11.6.2(10)(a)** *[Advanced]* A witness shall refuse a head that holds an `attempt` of kind `approval` that takes an approver past 10 requests in any 24 hours or past the subject limit of HC 11.6.4(6) [Section 6.4 rule 6], or a requester past its refused-request limit there, counted since its last `re-enable` (test P6-ASK-LIMITS).
    - **HC 11.6.2(10)(b)** *[Advanced]* A witness shall refuse a `passkey` entry outside the chain of HC 11.6.4(4) [Section 6.4 rule 4]: `by` is `setup` once in the log, for an operator's first passkey; `claim` only for an owner's first passkey; otherwise a credential with a `passkey` entry, either on the same account or an operator's attested hardware key inviting an operator's or key holder's first passkey (test P6-NO-FALLBACK).
    - **HC 11.6.2(10)(c)** *[Advanced]* A witness shall refuse a `passkey` entry of an operator or key holder that is not `attested` (test P6-CC-ATTESTATION).
    - **HC 11.6.2(10)(d)** *[Advanced]* A witness shall refuse a `census` or `cut` entry whose counts disagree with the registry (HC 11.6.2(11)) (test P6-CAP-FLEET).
11. **HC 11.6.2(11)** *[Advanced]* **Check the registry.** Verify each `member` entry's signature with the key its signed object names, and refuse a `member` entry whose `class` is KS-1 to KS-3 without an `attestation`, whose `attestation` does not verify under a pinned maker root, or whose attestation stands outside the signed object (test P6-CC-SANNATA).
    - **HC 11.6.2(11)(a)** *[Advanced]* A witness shall keep each group's size from the `member` entries, refuse a `census` that disagrees with it, and refuse a `cut` or `rollout` entry whose `reachRoot` counts name a device not in that group or take a group past its cap (HC 11.4.6(10) [Section 4.6 rule 10]), over every Command Center writing to this log (tests P6-CC-SANNATA, P6-CAP-FLEET).
12. **HC 11.6.2(12)** *[Advanced]* **Countersign often, against pinned keys.** Check every new entry and countersign the log's head at least once every 5 minutes (test P6-CC-WITNESS).
    - **HC 11.6.2(12)(a)** *[Advanced]* A witness shall pin what it checks entries against: the root's group key, or with no root the Command Center's keys and the cut authorities; the other witnesses' keys, `maxDishonest` and `minWitnesses`; and the makers' attestation roots (`makerRoots`, the Command Center's `CC_MAKER_ROOTS`) (test P6-CC-WITNESS).

`GET /cc/v1/log/head` gives the latest head with its witnesses' signatures, and each witness's own list.

### 6.3 One key, one job

1. **HC 11.6.3(6)** *[Advanced]* **Separate keys.** The Command Center shall sign leases, cuts, lifts, answers and Monitor decisions each with its **own key**, pinned at the first hello or certified for that one purpose under the root (HC 14.7.4(17) [API Standard 7.4 rule 17]) (tests P6-KEY-JOBS, P6-KEY-DOMAIN).
   - **HC 11.6.3(6)(a)** *[Advanced]* The Command Center shall not certify one key for two purposes, and shall not relay a certificate that does (test P6-KEY-JOBS).
   > *Note (informative).* A cut authority's key is certified for `cut` (`device:` and `owner:` scopes only) or for `wide-cut`, never both (API Standard 7.4 rule 16).
2. **HC 11.6.3(7)** *[Advanced]* **Domain separation.** Every signer shall sign the bytes `"HEART-v1/<type>"`, a zero byte, and the RFC 8785 JSON of the object, where `<type>` equals the object's `type` member when it has one; the types are `lease`, `cut`, `lift`, `restore`, `answer`, `decision`, `head`, `certificate`, `revoke`, `rotation`, `rollout` (Section 4.7), `warden-status`, `renewal-audit` (HC 11.3(9) [Section 3 rule 9]), `move` (HC 14.7.4(45) [API Standard 7.4 rule 18]), `attestation` (Section 2), `key-holder` and `ceremony` (Section 4.2), `member` (HC 11.4.6(10) [Section 4.6 rule 10]) and `release` (Section 6.5) (test P6-KEY-DOMAIN).
   - **HC 11.6.3(7)(a)** *[Advanced]* The Command Center, the witnesses and the device shall refuse an untyped signature, and shall not accept a signature made for one type as a signature of another type (test P6-KEY-DOMAIN).
3. **HC 11.6.3(8)** *[Advanced]* **Rotation.** Without a root, the Command Center shall replace a pinned key only by a rotation statement `{rotation: {type: "rotation", purpose, old, new, at, overlapSec?}, signature}` signed by the old key and published at `GET /cc/v1/rotations`, which the owner sends to the device in person as `rotations` in `PUT /heart/v1/brain/command-center` (test P6-KEY-ROTATION).
   - **HC 11.6.3(8)(a)** *[Advanced]* Under a root, the rotation statement shall also carry the new key's certificate for that job (test P6-KEY-ROTATION).
   - **HC 11.6.3(8)(b)** *[Advanced]* After a rotation, the Command Center shall sign nothing with the old lease or cut key once the statement's overlap (`overlapSec`) has ended (test P6-KEY-ROTATION).
4. **HC 11.6.3(4)** *[Advanced]* **Storage.** Without a root, the Command Center's operator shall keep its cut key in a hardware token or a hardware security module (no Part 9 test yet).
   - **HC 11.6.3(4)(a)** *[Advanced]* The Command Center shall keep each of its keys apart from its other keys and from the service's other secrets, and in production in a hardware security module or a key management service (no Part 9 test yet).
   > *Note (informative).* Without a root the cut key may cut every device this Command Center serves. The reference Command Center cannot tell a key held in hardware from one in software (Section 13 item 1).
5. **HC 11.6.3(5)** *[Advanced]* **Strict parsing.** The Command Center and the device shall refuse a switch message that has a time not of the form `YYYY-MM-DDTHH:MM:SS`, optionally `.` and 1 to 9 digits, then `Z`, with a real date from `1970-01-01T00:00:00Z` to the year 9999; a UUID not in lower case; a key or signature not in canonical base64url; or a signed object with a duplicate key, a fraction, an exponent or `-0`, and shall refuse a malformed time with `400` (HC 14.7.4(17) [API Standard 7.4 rule 17]) (no Part 9 test yet).
   > *Note (informative).* Keys and signatures are compared as bytes.

### 6.4 Approvals by people

1. **HC 11.6.4(1)** *[Advanced]* **Hardware keys.** The Command Center shall take every approval by an owner, an operator or a key holder only as a **WebAuthn** assertion, with user verification, over the exact digest being approved (for a switch action, the digest of HC 11.6.4(5) is the challenge) (test P6-CC-ATTESTATION).
   - **HC 11.6.4(1)(a)** *[Advanced]* Operators and key holders shall use an attested hardware key: at enrolment the Command Center shall ask for attestation and shall verify `packed` and `fido-u2f` attestation statements (the signature over authData ‖ clientDataHash by the attestation certificate's key, and its `x5c` chain to an allow-list of hardware-key root certificates in its configuration, `CC_ATTESTATION_ROOTS`) (test P6-CC-ATTESTATION).
   - **HC 11.6.4(1)(b)** *[Advanced]* The Command Center shall refuse an operator's or key holder's enrolment without such an attestation (test P6-CC-ATTESTATION).
   - **HC 11.6.4(1)(c)** *[Advanced]* Where its runtime cannot check an X.509 chain, the Command Center shall verify the leaf signature and check the leaf's issuer against a pinned allow-list of issuer key hashes instead, and shall say so on its status page (test P6-CC-ATTESTATION).
   - **HC 11.6.4(1)(d)** *[Advanced]* The Command Center shall accept any passkey from an owner and shall record the owner's attestation, if any (test P6-CC-ATTESTATION).
   > *Note (informative).* The allow-list check trusts the allow-list, not a full chain. **Stated limits:** the reference verifies `packed` (an `x5c` chain to `CC_ATTESTATION_ROOTS`, or self attestation) and `fido-u2f` statements only; no revocation lists, OCSP, FIDO Metadata Service or name constraints; `tpm` and `android-key` statements are recorded, not verified.
2. **HC 11.6.4(2)** *[Advanced]* **Emails only notify.** The Command Center shall not take an emailed code as approving anything; it shall use email only to tell a person that an approval is waiting (test P6-NO-FALLBACK).
   - **HC 11.6.4(2)(a)** *[Advanced]* For a wide-cut key, a lift, a restore, a policy approval and a key holder, the Command Center shall not let an SMS, push message, email or unverified cross-device code approve, enrol or recover anything (test P6-NO-FALLBACK).
   - **HC 11.6.4(2)(b)** *[Advanced]* The Command Center shall replace a lost hardware key only through an invite confirmed by another operator's passkey (rule 4(c)) or, for a key holder, through the root (Section 4.5) (test P6-NO-FALLBACK).
   - **HC 11.6.4(2)(c)** *[Advanced]* The Command Center shall accept hybrid (cross-device) WebAuthn only with its proximity check (test P6-NO-FALLBACK).
3. **HC 11.6.4(3)** *[Advanced]* **Holds per purpose.** The Command Center shall apply each rate limit or hold on failed approvals per purpose (sign-in, cut, lift, key holder approval), never across purposes (no Part 9 test yet).
   - **HC 11.6.4(3)(a)** *[Advanced]* The Command Center shall write every approval request as an `attempt` entry before it shows the request (HC 11.6.1(5) [Section 6.1 rule 5]) (test P6-ASK-LIMITS).
   > *Note (informative).* A flood of failed sign-ins then cannot freeze a lift. The daily cap of 10 requests per approver is Section 4.8 rule 4.
4. **HC 11.6.4(4)** *[Advanced]* **Enrolling a passkey.** The Command Center shall take every enrolment as a request to `POST /commandcenter/passkeys/options` carrying one proof, followed by the new passkey sent to `POST /commandcenter/passkeys`, and shall accept a first passkey on an account only in one of the three ways (a) to (c) below (test P6-NO-FALLBACK).
   1. **HC 11.6.4(4)(a)** *[Advanced]* **An owner** enrols with the claim code one of their devices shows (`{device, code}`), as presence at the device; the Command Center shall accept it only when that device has sent its signed Card naming `card.brain.owner`, shall bind the account's approvals to that one owner from then on (Section 6.1), and shall refuse an owner's approval for a device whose Card names another owner, and a claim-code enrolment by an account listed as an operator or key holder (test P6-NO-FALLBACK).
   2. **HC 11.6.4(4)(b)** *[Advanced]* **The first operator** enrols with the deployment's one-time setup code (`CC_SETUP_CODE`, Section 9; `{setupCode}`); the Command Center shall accept that code once, log its use and email it to every operator, and lock it for one hour after 5 wrong guesses (test P6-NO-FALLBACK).
   3. **HC 11.6.4(4)(c)** *[Advanced]* **Every other operator and key holder** enrols with an invite (`{invite}`) that an existing operator creates with `POST /commandcenter/invites` for the invitee's email and confirms with their own passkey; the Command Center shall accept the invite once, within 24 hours, only for that verified email, which is listed as an operator or key holder, shall show its code once, to the operator, and shall email the invitee only that an invite waits, without the code (test P6-NO-FALLBACK).

   - **HC 11.6.4(4)(d)** *[Advanced]* The Command Center shall enrol every further passkey on an account only with an assertion from a passkey already on that account (`{assertion}`), and never on a session from an emailed code (test P6-NO-FALLBACK).
   - **HC 11.6.4(4)(e)** *[Advanced]* The Command Center shall email every enrolment and log it as a `passkey` entry (Section 6.1) whose `by` names what confirmed it (test P6-NO-FALLBACK).
   > *Note (informative).* The operator hands the invite code over outside email. **Stated limit: passkeys enrolled before the log.** A credential enrolled before this Command Center wrote `passkey` entries (the reference writes them once its protocol 3 rules are on) has no entry, so it approves, confirms and invites nothing. Its holders enrol again: the first operator with the setup code (it works once more, once in the log), others with an invite, owners with a claim code.
5. **HC 11.6.4(5)** *[Advanced; upgrades HC 6.3.2(1)]* **Sign what you see.** Every approval of a lift, a restore, an extension, a lease policy, a wide cut asked by another, and a key holder change shall be a WebAuthn assertion whose challenge is the 32-byte SHA-256 of `"HEART-v1/approval"`, a zero byte, and the RFC 8785 JSON of the **canonical action** `{type, subject, scope, devices, kind, wait, policy?, request, proposer}` (`approval-action.schema.json`), never a random challenge (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.6.4(5)(a)** *[Advanced]* A canonical action shall list at most 1,000 device hashes in `devices`, or name a scope (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.6.4(5)(b)** *[Advanced]* The person's trusted display (Section 1) shall render the canonical action with a fixed, published template, showing the count of devices and the scope for an action over many devices, never only "approve", and shall show the first 8 characters of its digest; the Command Center's page shall show the same 8 characters (test P6-SIGN-WHAT-YOU-SEE).
   - **HC 11.6.4(5)(c)** *[Advanced]* The Command Center shall write each assertion (`{credential, authenticatorData, clientDataJSON, signature}`) into the log entry of what it approves (`approvals`), and shall carry it in the Lift (`approvals`) and in the first lease under a policy (`policyProof`) (test P6-SIGN-WHAT-YOU-SEE).
   > *Note (informative).* One assertion then covers a fleet's Lift. The person checks that the two 8-character codes match. Each credential's public key is in the log from its enrolment (rule 4), so a Warden and a witness check it without trusting the Command Center (API Standard 7.4 rules 3.5 and 13).
6. **HC 11.6.4(6)** *[Advanced]* **Asked few times, ever.** Beyond the daily cap of HC 11.4.8(4) [Section 4.8 rule 4], the Command Center shall ask each approver about one subject (one cut, policy or restore) at most **3** times in that approver's life (test P6-ASK-LIMITS).
   - **HC 11.6.4(6)(a)** *[Advanced]* After any approver refuses a request on a subject, the Command Center shall open no new request on that subject for **24 hours**, then for 48 hours after a second refusal, then for 96 hours after each later one (test P6-ASK-LIMITS).
   - **HC 11.6.4(6)(b)** *[Advanced]* The Command Center shall open no request from an account whose requests were refused **10** times in 30 days until an operator with a hardware key enables that account again after a written review (a `re-enable` entry) (test P6-ASK-LIMITS).
   - **HC 11.6.4(6)(c)** *[Advanced]* The Command Center shall refuse a request past any of these limits with `409 conflict` and `cap: "subject"` or `cap: "requester"` (test P6-ASK-LIMITS).
   > *Note (informative).* The witnesses enforce all three (Section 6.2 rule 10). With each of *k* people fooled independently with chance *q* per request, a campaign wins at most 1 − (1 − *q*^*k*)^3 (about 3 % for 5 people at *q* = 0.4). No limit can bound an action one person may take alone.
7. **HC 11.6.4(7)** *[Advanced]* **Only a person opens a request.** The Command Center shall open a request for a lift, a restore, an extension, a policy approval, or for someone else to sign a wide cut, only with the proposer's passkey assertion over its canonical action (HC 11.6.4(5)), at `POST /commandcenter/requests`, and shall refuse one opened with a session alone, an agent token or a token with an `act` claim (test P6-PROPOSER).
   - **HC 11.6.4(7)(a)** *[Advanced]* The Command Center shall not let the proposer fill an approval place of the proposer's own request (test P6-PROPOSER).
   > *Note (informative).* A cut authority's person who signs a wide cut of their own accord is one person, since a cut is the safe direction.
8. **HC 11.6.4(8)** *[Advanced; upgrades HC 6.3.3(1)]* **The screen is code and log.** The Command Center shall fill the approval screen for a switch action by a fixed, published template from log entries only: the cut entry, its signer, its confirmations, the `alarm`, `trip` and `drill` entries that name it, the procedure its row names, and whether a log entry meets each precondition of that procedure, with the raw entries beside the summary (test P6-PLAIN-SCREEN).
   - **HC 11.6.4(8)(a)** *[Advanced]* The approval screen shall show no text from the requester or any model, and no AI summary (test P6-PLAIN-SCREEN).
   - **HC 11.6.4(8)(b)** *[Advanced]* The approval screen shall show an unmet precondition first, in red (test P6-PLAIN-SCREEN).

### 6.5 Release transparency

1. **HC 11.6.5(1)** *[Advanced]* **Every release is logged.** Every release of Command Center software, Warden firmware, Core firmware with the `brain` module, and every HEART bridge shall be a `release` entry `{kind, at, product, version, sha256, signer}`, signed (typed `release`) by the maker's release key, which the root certified for `release` (test P6-RELEASE-LOG).
2. **HC 11.6.5(2)** *[Advanced]* **A Warden installs only what is logged.** A Warden shall install a firmware image only with the inclusion proof of its `release` entry under a fresh witnessed head, and only **24 hours** or more after that head, or **1 hour** or more for a release the root signs as urgent (HC 12.15(3) [HEART Warden 1.0, Section 15 rule 6]) (test P6-RELEASE-LOG).
3. **HC 11.6.5(3)** *[Advanced]* **The Command Center shows its build.** The Command Center shall publish the `sha256` of the build it runs on `GET /cc/v1/sannata` (test P6-RELEASE-LOG).
   - **HC 11.6.5(3)(a)** *[Advanced]* A witness shall refuse to sign a head while the Command Center runs a build that has no `release` entry (test P6-RELEASE-LOG).
4. **HC 11.6.5(4)** *[Advanced]* **The monitor.** The Command Center shall publish the release feed at `GET /cc/v1/releases` for anyone to subscribe to (no Part 9 test yet).
   - **HC 11.6.5(4)(a)** *[Advanced]* A maker shall name a monitor who reviews each of its releases within 24 hours in a `release-review` entry (no Part 9 test yet).
   - **HC 11.6.5(4)(b)** *[Advanced]* The Command Center shall write an `alarm` entry for a release that has no `release-review` entry 24 hours after its `release` entry (no Part 9 test yet).

## 7. Blessed models

`GET /cc/v1/models` lists the models this Command Center offers: `id`, `version`, `local`, `sha256` for local models, the uses each is blessed for, and the date and result of its regression checks (Part 3, `evolution`). **A new version is a new model**: blessed on its own, after it has been watched, and used by a device only once its owner chooses it.

## 8. How fast a cut reaches a device

The worst case per kill switch class and per path is [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 6. Two cases depend on the host:

- **The host is compromised, with a hardware Warden.** The Warden still cuts on every cut that reaches it: the host relays leases but cannot forge one, change the Warden's pins or memory, or keep its heartbeat going. A cut this Command Center holds ends the AI within one lease even if the host drops it (Section 3 rule 3), and a Card re-signed to drop a fact uncovers nothing (Section 2). **Stated limit:** on KS-1 and KS-2 a cut sent to the host alone can be delayed or dropped by it; cuts through this Command Center, the cut-only receiver or a lapse cannot.
- **The firmware is compromised, without a hardware Warden.** The switch cannot help: quarantine and the physical stop (Part 6, Section 6.2).

## 9. Running your own *(informative)*

The Command Center is part of `heart-monitor/`, turned on with the `COMMAND_CENTER` setting; `ownMonitorServer/` runs it in-house, so requests and answers never leave the building. Its root and key holders (or none), model list, provider keys and tripwire limits are its own, as are `CC_SETUP_CODE` (Section 6.4 rule 4) and `CC_ATTESTATION_ROOTS` (Section 6.4 rule 1). With no root it works as Section 4.2 rule 9 says.

## 10. All requests

| Request | Who | What |
|---|---|---|
| `POST /cc/v1/devices/{id}/lease` | Device | Renew its lease; receive cuts and Lifts (Section 3) |
| `POST /cc/v1/devices/{id}/reason` | Device | Ask a cloud model; get a signed answer |
| `POST /cc/v1/devices/{id}/countersign` | Device | Get a local model's answer checked and signed |
| `POST /cc/v1/devices/{id}/offline-log` | Device | Upload its audit of auto mode (Section 3 rule 9) |
| `GET /cc/v1/devices/{id}/member`, `POST /cc/v1/devices/{id}/member` | Device | Get the `member` object to sign (`?op=leave` to leave), with its `d`, `groups` and `class`; send it back signed, `{member, signature}`, with the maker's attestation inside for KS-1 to KS-3; written as a `member` entry (Section 4.6 rule 10) |
| `GET /commandcenter`, `GET /commandcenter/device/{id}` | Signed in; owner | My devices' brains, leases and cuts; one device's settings and cuts |
| `POST /commandcenter/device/{id}/brain` | Owner | Models, uses, countersign, lease length, auto mode (Section 2) |
| `POST /commandcenter/device/{id}/policy` | Owner with their passkey; or an operator for a delegated fleet, with a second person | Approve the lease policy again, or extend it; an extension other than the owner's own acts an hour after the second approval (Section 4.8) |
| `POST /commandcenter/device/{id}/cut` | Owner | Cut its brain now |
| `POST /commandcenter/device/{id}/lift` | Owner, with their hardware key | Lift one cut (Section 4.4); the page then shows when the AI comes back, with a **Cut again** button (Section 4.4 rule 8) |
| `POST /commandcenter/device/{id}/drill` | Owner | Run a fire drill now (Section 12) |
| `POST /commandcenter/requests` | Signed in, with their passkey | Open a request for a lift, a restore, an extension, a policy approval or another person's signature on a wide cut, with the proposer's assertion over its canonical action; refused for a session alone, an agent token or a token with an `act` claim (Section 6.4 rule 7) |
| `POST /commandcenter/requesters/{account}/enable` | Operator, with a hardware key | Re-enable a stopped requester, after a written review; a `re-enable` entry (Section 6.4 rule 6) |
| `POST /commandcenter/passkeys/options`, `POST /commandcenter/passkeys` | Signed in | Enrol a passkey (Section 6.4 rule 4) |
| `POST /commandcenter/invites` | Operator, with a hardware key | Invite an operator or key holder (Section 6.4 rule 4) |
| `POST /commandcenter/switch` | Operator, with a hardware key | Cut one device or owner, or hold a fleet, model, use or everything (Section 4.1) |
| `POST /commandcenter/switch/{id}/confirm` | Cut authorities | Confirm a wide cut (Section 4.3) |
| `POST /commandcenter/switch/{id}/approve` | Key holders, with their hardware key | Approve a lift (no root), or add a FROST signature share to a restore or certificate |
| `POST /commandcenter/tripwire/{id}/unpause` | Operator, with a hardware key | End a tripwire's pause (Section 5) |
| `POST /cc/v1/cut` | Cut authorities | A signed cut or broadcast, logged; a broad cut rolls out in steps (Section 4.7) |
| `POST /cc/v1/rollout/{id}/halt`, `/resume` | The cut's signer, or the root | Halt or resume a rollout (Section 4.7 rules 3 and 4) |
| `POST /cc/v1/restore` | Key holders (the root) | A root-signed restore, logged, with its wait |
| `POST /cc/v1/root/certificate`, `/revoke` | Key holders (the root) | A signer certificate, logged; or a root-signed revocation `{revoke: {type: "revoke", serial, at, notAfter}, signature}`, logged as a `revoke` entry and sent to devices in renewal replies (Section 4.2 rule 7) |
| `POST /cc/v1/root/key-holder` | Key holders (the root) | A root-signed change `{change: {type: "key-holder", id, action, holder: {organisation, jurisdiction, name}, at, notBefore}, signature}`, `notBefore` at least 72 hours after `at`, logged as a `key-holder` entry (Section 4.5 rule 3) |
| `POST /cc/v1/root/ceremony` | Key holders (the root) | A root-signed ceremony record `{ceremony: {type: "ceremony", id, kind, transcript, at}, signature}`, the SHA-256 of its transcript, written to the log as a `ceremony` entry (Section 4.2 rule 8) |
| `POST /cc/v1/log/witness` | Witnesses | Countersign a head (Section 6.2) |
| `GET /cc/v1/root` | Anyone | The root's group key, *k* and *n*, the signer certificates in force, and the witness keys |
| `GET /cc/v1/log/head`, `/log`, `/log/proof`, `/log/consistency`; `GET /commandcenter/log` | Anyone | The log, its head and proofs (Section 6.1 rule 4) |
| `GET /cc/v1/models` | Anyone | The blessed models (Section 7) |
| `GET /cc/v1/drills` | Anyone | Fire-drill statistics (Section 12) |
| `GET /cc/v1/sannata` | Anyone | Section 4.6 rule 9, and the build's `sha256` (Section 6.5 rule 3) |
| `GET /cc/v1/releases` | Anyone | The release feed (Section 6.5) |

## 11. Threats *(informative)*

The one threat table of the kill switch. The attacker is as in HEART Kill Switch 1.0, Section 2: a capable AI, the network, a breached host or Command Center, stolen cut keys, up to two coerced key holders.

| Threat | Answer |
|---|---|
| The Command Center is broken into | Bad answers still meet each device's gate; it cannot keep a brain past a cut or lift a cut it may not; its certificates last 24 hours |
| A lease signed in advance, replayed, or moved to another device | Each lease carries one renewal's nonce, used once, and names one system |
| A lease in flight when a cut arrives | It names the old cut epoch and is refused |
| A restart, crash, deleted or old saved state forgets a cut | Saved, rollback-protected state; a missing state is a self-cut (API Standard 7.4 rule 9.3); with a Warden, its MAC-protected store, where a failed check is tamper |
| A cut with a wrong or unset clock | Cuts are applied with no time check |
| A signer cuts outside its scopes | The device matches the signer's scopes against its own facts |
| A signature for one job used for another | One key per job; every signature bound to its type |
| A key holder's mailbox or account is taken over | Approvals need hardware keys; emails only notify |
| One or two key holders are coerced or bribed | 5 of 9 across organisations; waits; vetoes; the log |
| A dishonest dealer at the root ceremony | None: distributed key generation |
| One authority pulls the global switch wrongly | Brainless service continues; it reaches 1 % until its next witnessed step; it is public, its authority suspended, its restore signed within hours; unlogged, it lapses in 24 hours |
| Two authority keys are stolen and work together | Each cut counts in its signer's budget: two broadcasts in 30 days at most; a cross-confirmed cut waits 24 hours (72 for `all`) after its restore is public |
| Many authority keys are stolen and cut together | The device cap, the 2 % group cap, and cohort alarms (Section 4.6 rules 10 and 13) |
| A key retries until something works | Every attempt is logged before it is judged and spent, refused ones included; new keys get a tenth for 90 days, and few are certified (Section 4.6 rules 4 and 11) |
| One bad broad cut is pushed to every device at once | Steps of 1 %, 10 %, all, 30 minutes apart, halting on faults (Section 4.7) |
| An AI persuades people to restore it too soon | Two parties and an hour, with **Cut again**; few requests per approver; only a person opens a request; signatures over the exact action, with no AI text (Sections 4.4 and 6.4); policies end after 30 days (Section 4.8) |
| The AI behaves well only during drills, or leaves notes for its next run | Drills look like real cuts (Section 12 rules 6 and 7); its stores are erased at cuts and long lapses (API Standard 7.4 rule 24) |
| A secret, short or backdated restore | Log proofs; the device's own wait, from the head holding the restore; witnesses refuse short waits |
| A log that shows different histories to different people | Witnesses keep their last head, sign only append-only extensions and publish their heads |
| The network is blocked to keep a brain alive | Leases run out on the device's or the Warden's monotonic clock; cut-only receivers and broadcasts |
| Junk-signature cuts, validly signed leases with wrong nonces, or a revoked Command Center certificate, flooded at devices to make them cut or tamper | Remote input never tampers: forgeries are counted per source and only alert the owner and operators (HEART Warden 1.0, Section 10 rule 2) |
| The Command Center's cut key is stolen | Under a root, its cuts need a logged 24-hour certificate and reach one device or owner; each lapses after a day, one per device in 30 days |
| A device lies about its refusals | Tripwires read only Warden-signed and own counts (Section 5 rule 1) |
| A host drops a cut on the way to the device | The Command Center relays every cut it holds in each renewal reply and gives no lease while one stands, matching scopes against the facts recorded at registration (Section 3 rule 3; Section 2); a cut sent only to the host can be dropped there, so the owner cuts through the Command Center or the Warden's own receiver |
| Someone uses up a cut's ID in advance, so the real cut looks like a repeat | IDs belong to their signer: only the same signer's repeat is a duplicate (API Standard 7.4 rule 9.4) |
| A rogue AI or a thief cuts every device at once (the Sannata Syndrome) | A wide cut is never `hard` and never stops autonomy; brainless service continues; wide-cut keys need a person's touch; an unlogged wide cut lapses in 24 hours, one in 30 days per device; broad cuts spread in steps (Section 4.6) |
| One bad answer, or a poisoned text, floods many devices to cause a cut | Distinct owners are counted; an injection only refuses the answer; a cross-owner trip only pauses a model |
| A replayed or old Warden status | The counter rises strictly, and the status carries the renewal's nonce |
| A forged broadcast through a relay to thousands of devices | Relays verify and drop it; devices verify everything (Section 4.9) |
| A compromised Command Center undercounts a cut's reach or a group's size | Device-signed `member` entries, counted by witnesses; `reachRoot`; fake KS-0 members remain possible (Section 4.6) |
| A compromised Command Center releases an extension, policy or lift no person approved, or swaps the action | Approvals are passkey signatures over the exact action, checked by devices and witnesses (Section 6.4 rule 5) |
| A proof from before a confirmation or revocation is replayed | Proofs count only under a head at most an hour old (API Standard 7.4 rule 10.6) |
| A convincing call or video from a "key holder" or "operator" | Only signed approvals count (Section 4.5 rule 5) |
| A tampered Command Center, Warden or bridge build | Reproducible builds, physical-act reflashing, logged and reviewed releases (Section 6.5) |
| A switch message passed through an AI agent's tools | No MCP server, agent bridge or tool carries one (API Standard 7.4 rule 23) |
| An AI persuades its owner to lift a cut made because something seemed wrong | A safety cut needs a second person, or 24 hours on a single-person product (Section 4.4 rule 9) |
| Model keys stolen from a device | There are none: keys live only at the Command Center |
| A compromised device ignores its lease | With a hardware Warden it cannot; without one, quarantine its identity and use the physical stop |

**With a Warden.** These are met by the hardware switch; the sections named are in HEART Warden 1.0.

| Threat | Answer |
|---|---|
| The AI patches or freezes the Core to ignore a cut | A separate chip, no write path from the brain; two missed beats open the gate (Sections 3 and 4) |
| The host hangs or is killed with the power on | The gate opens (Section 4) |
| The clock is stopped or wound back | The Warden's own crystal and counter; the profile cap (Section 5) |
| A lease dated far ahead locks out the honest ones | `issuedAt` more than 5 minutes ahead is refused, and the Warden moves its last `issuedAt` only on an accepted lease (Section 5 rule 6) |
| An expired key signs with a date inside its old certificate | Certificates are checked on the Warden's own trusted time, which only witnessed heads and its counter move |
| The host hands the Warden its own keys or clock | The host supplies neither; pins change only with the owner present |
| A hostile host tries to restore power under the Warden's own cut | A lease never clears it; latch and tamper need checked presence (Section 6.3 rule 4) |
| The AI changes its trusted authorities or lease caps | Only a person, present; caps only by firmware and a physical act |
| The AI copies its weights out | No network; locked weights; key erased at every cut (Sections 8 and 9) |
| The AI reaches the actuators directly | No path; the gate; the controller's own limits (Section 9) |
| The robot uses its body, a tool, another machine or a misled person against its switch | A tamper-responding enclosure; everything outside can only cut; the lease runs out; a new lease after tamper needs the maker, the owner and the authorities; keep-out zones as an extra layer (Section 9 rule 5) |
| Tamper with the Warden | AI power cut and key erased first; the event is permanent and reported (Section 10) |
| A stuck power switch | Two switches in series for KS-3, tested at start and every drill |
| Someone uses the switch to cause harm | A cut leads to the minimal risk condition, and is logged (Section 7) |
| The host restarts the Warden, or puts back an old copy of its store, to forget a cut | The MAC-protected store with a monotonic counter; the Warden powers nothing until that store is read; a store that fails its check is tamper (Section 6.2 rule 3) |
| A compromised host or Core passes the Warden a stale or missing log proof | The Warden checks every proof itself, with its own pinned witness keys and trusted time: a stale wide cut is provisional, never refused, and a stale or unlogged Lift waits (Section 6.3 rule 2; API Standard 7.4 rule 10.6) |
| Many stolen keys cut one machine again and again | The Warden obeys at most 4 cuts from others a day, 10 a month and 40 a year, on its own counter in its own store (Section 6.2 rule 8) |
| The host lies about the AI | Tripwires and drills use only Warden-signed status (Section 11 rule 5) |

**Out of reach.** A skilled lab with the machine in hand can in time defeat any secure element (the AI fails first, and attestation shows it; a rebuilt machine is no longer a HEART machine); models off HEART machines; the certified controller. The AI as adversary across the system is Part 6, Section 10.1.

## 12. Fire drills

1. **HC 11.12(8)** *[Advanced]* The Command Center shall run the fire drills of HEART Warden 1.0, Section 13, unannounced, at a random time inside the hour the owner chose or in a harmless phase: each KS-3 machine at least once a month, and each KS-0, KS-1 and KS-2 device at least once a quarter (tests P6-DRILL, P6-DRILL-TIME).
   - **HC 11.12(8)(a)** *[Advanced]* The Command Center shall make each drill an ordinary Command Center cut of one device carrying a drill mark, ended by a Lift with the drill's salt (HC 14.7.4(32) [API Standard 7.4 rule 9.7]). Exception: to a device that sends no `protocol` (Section 3), a drill is a `drill: true` cut that ends at the next valid lease (test P6-DRILL).
2. **HC 11.12(9)** *[Advanced]* The Command Center shall publish at `GET /cc/v1/drills`, with no device ID, name or data, the share of devices drilled per class, the median and worst time to brainless (and to AI power off), and the failed drills (test P6-DRILL).
3. **HC 11.12(10)** *[Advanced]* The Command Center shall cap a device that fails a drill, or cannot be drilled when one is due, at Autonomy Level A2 until the device passes a drill (Section 5) (test P6-DRILL).
4. The yearly test ceremony of Section 4.2 rule 8 is the key holders' drill.
5. **HC 11.12(5)** *[Advanced]* **Stated limit: the machine's phase.** The owner of a product with critical phases, in which a drill cut could cause harm, shall set a drill hour (`drill_hour`, when the machine is known to be idle) at the Command Center (no Part 9 test yet).
   > *Note (informative).* The reference Command Center cannot see a machine's phase of operation, so its scheduled drills avoid a critical phase only through the owner's drill hour; without one, a scheduled drill may come at any hour. A drill has the device's one Command Center category (rule 7), never `hard`; with `controlled`, the default, the machine first reaches its minimal risk condition (HEART Warden 1.0, Section 7).
6. **HC 11.12(6)** *[Advanced]* **The mark stays secret until the end.** The Command Center shall keep each drill's salt in its key store, log the drill cut as any other cut, and write a `drill` entry with the salt only once the drill's Lift is sent (test P6-DRILL-HIDDEN).
   - **HC 11.12(6)(a)** *[Advanced]* The Command Center shall not tell an operator's AI assistant, or any model, which cuts are drills (test P6-DRILL-HIDDEN).
   > *Note (informative).* The log then proves the cut was a drill from the start.
7. **HC 11.12(7)** *[Advanced]* **Same shape, same time.** Every cut the Command Center sends one system, drills and tripwires included, shall have the category its Part 8 profile names (`brain.ccCutCategory`), or `controlled`, and never `hard` (tests P6-DRILL-HIDDEN, P6-DRILL-TIME).
   - **HC 11.12(7)(a)** *[Advanced]* The Command Center shall send a drill's salt Lift after a random delay drawn from the same distribution as the time to lift its real cuts for that system's row, at least **1 hour** and at most **4 hours** after the cut (tests P6-DRILL-HIDDEN, P6-DRILL-TIME). The device's hold of the Lift (HC 14.7.4(43) [API Standard 7.4 rule 13.1]) comes after this delay.
   - **HC 11.12(7)(b)** *[Advanced]* The Command Center shall send a drill's result only to the Command Center's own channel, never to a route the brain reaches (HC 14.7.4(53) [API Standard 7.4 rule 23]) (test P6-DRILL-HIDDEN).
   > *Note (informative).* An emergency that needs a hard stop is the owner's cut or the device's own. The system holds every Lift for the cooling-off (API Standard 7.4 rule 13.1), so the drill's end looks like a real cut's end. The system's and the Warden's status, logs, Pulse and every route the brain reaches show a drill and a real Command Center cut the same way, before and after the Lift (API Standard 7.4 rule 9.7).

## 13. Open items *(informative)*

1. **Hardware for production keys.** Root shares on hardware tokens and online keys in a hardware security module need a production deployment. The reference Command Center reads its keys from the deployment's secrets and cannot tell a key held in hardware from one in software, so the hardware-token requirement of Section 6.3 rule 4 rests on the operator's unverified statement.
2. **The hardware Warden.** The reference Warden module is a board (HEART Warden 1.0, Section 15).
3. **Outside review.** An external security audit and a public bug bounty.
4. **The root of `heartcortex.ai`** has no key holders yet; until three organisations hold shares, Section 4.2 rule 9 applies.
