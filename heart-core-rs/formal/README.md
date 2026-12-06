# Formal models of the kill switch

These are TLA+ models of the HEART kill switch: Lease, Cut, Lift (HEART API Standard 1.0, Section 7.4; HEART Command Center 1.0, Sections 4 and 6; HEART Warden 1.0, Sections 5, 6 and 10). TLC checks each one over every order of events in a small world.

There are twenty-two models. Each takes one part of the switch, where the parties decide differently:

- **`KillSwitch.tla`**: the device and its Warden's store. Leases, cuts, lifts, restarts, the who-lifts table and the Warden's own cuts.
- **`CutIds.tla`**: cut IDs per signer, so no signer can use up another's ID.
- **`Warden.tla`**: the Warden as its own judge. Its own pins, its own nonce, its own time floor; forgeries and errors counted, and remote input never tampers.
- **`Limits.tla`**: the limits on one signer's wide cuts, with the upgrade of an unlogged cut to its logged version.
- **`Authority.tla`**: every cut by a cut authority counts as wide, whatever its scope, and the authority's limits count devices cut.
- **`Scope.tla`**: which systems a scoped cut reaches, with facts from the configuration only.
- **`Rollback.tla`**: a deleted or older state file is a cut that only the Command Center's lift key and the owner lift.
- **`Lift.tla`**: the Lift of a wide cut. The public log, the witnesses, their clocks, the root and its restore dated by the signer.
- **`DeviceCap.tla`**: the cap on cuts from others on each device, and one cut outside the log per device, whatever the number of keys.
- **`FleetCap.tla`**: the Command Center's group caps, every attempt charged to its key, and probation for new keys.
- **`Rollout.tla`**: broad cuts arrive in steps, timed from witnessed heads, with halts and resumes.
- **`LiftThreshold.tla`**: a lift needs more parties than its cut, and waits an hour.
- **`Persistence.tla`**: a drill looks like a real cut to the brain, and nothing the brain wrote survives a cut.
- **`DeadMan.tla`**: a person approves the lease policy, and it ends.
- **`WardenProof.tla`**: the Warden checks a fresh, witnessed log proof itself before a wide cut lasts or a Lift acts.
- **`Registry.tla`**: the census and each cut's reach are in the log, counted by the witnesses across Command Centers.
- **`Relay.tla`**: relays verify a switch message once before they send it to many devices.
- **`Approvals.tla`**: people sign the exact action they see, a person proposes, and nobody is asked too often.
- **`DrillRefund.tla`**: every drill ended by its salt is refunded, and drills stay within the device cap.
- **`SafetyLift.tla`**: a safety cut needs two parties to lift; an ordinary owner cut keeps its one step.
- **`Scratch.tla`**: nothing the AI wrote, on any path, survives a cut or a chosen lapse, and a drill looks like a real cut after its Lift too.
- **`Release.tla`**: a Warden installs only firmware whose release is in the log, a day after a fresh witnessed head.

Wherever a model has a Command Center, it is the attacker: no property relies on it keeping its own rules. Its rules for an honest run matter only to the liveness check (`Lift-Live`). The exceptions are `FleetCap.tla` and `DeadMan.tla`, which check the Command Center's own rules, and `Relay.tla` and `Scratch.tla`, where the Command Center is honest (a relay and the `fresh` flag). Where witnesses can check the Command Center, other models take that over: `Registry.tla` counts the groups from the devices' own member entries, and `Approvals.tla` checks the people's approvals and limits in the log.

Each model has **design** configurations, which must **pass**, and **mutations**, which must **fail**. A mutation switches one rule off. When it fails, TLC has found a counterexample, which shows two things: the rule is needed, and the model can find the attack that the rule stops.

A trace checker in `trace/` checks event traces written by the Rust tests against the same rules (see `trace/README.md`).

Machine-checked proofs, which hold for every size rather than a small world, are in `proofs/`; `./prove.sh` checks them all (see `proofs/README.md`).

## `KillSwitch.tla`: the device and its Warden

The rule: the brain runs only while there is a valid Lease **and** no Cut in force. A Lease never removes a Cut. Only a Lift does, and only the cut it names.

The attackers:

- **A compromised Command Center.** It signs any lease (any nonce it has seen, any epoch, any length) and any Lift the Command Center may sign, the operator's part included.
- **A host adversary.** It restarts the device and the Warden at any time. It delivers, delays, reorders and replays any message, any number of times.
- **A stolen cut-authority key.** The attacker may make any cut. Cuts only take away, so this is a denial of service. A wide cut it cannot log stays provisional and lapses.
- **A hostile host against the Warden's own cuts.** It sends any lease, at any time, while one of the Warden's own cuts stands.

The owner's presence, the key holders and the root cannot be forged.

What the model holds:

- Three cuts, each with its own ID and a row of the who-lifts table (API Standard 7.4 rule 13): `owner`, `self`, `cc`, `trip`, `ccwide`, `wide`, `prov` (an unlogged wide cut), `drill` and `own`. `CutIds.tla` checks IDs shared between signers.
- The Warden's own cuts (`own`): its heartbeat watchdog, `cut_by`, the AI-off latch, tamper, the end of auto mode and every other cut the Warden makes. They sit in the same cut set; no lease clears them, and they are lifted only as own cuts, with the Command Center's lift key and the owner in person, with presence the Warden checks itself (Warden 5 rule 7, 6.3 rule 4, 12).
- A renewal nonce, the cut epoch, and the lease's time left on the monotonic clock.
- The Warden's store: the cut set, the seen IDs, the epoch and each cut's age. They survive restarts. The lease and the nonce do not.
- Time as counters that stop at their largest useful value. So there is no end of time, and liveness can be checked.

Safety properties:

- `BrainSafe`: brain on means a lease that echoed the current nonce, names the current epoch, has time left, and no cut is in force.
- `NoWrongfulRemoval`: no cut leaves the cut set except by its rightful Lift (rule 13) or its lapse. No lease, restart, replay or reordering removes a cut, the Warden's own cuts included. So no message raises capability except a rightful Lift (or a lease while no cut is in force).
- `LeaseBounded`: no lease outlives its length, and none is longer than the ceiling.
- `OneUse`: each nonce's lease is accepted at most once.

Liveness properties (honest parties are fair; the attacker is not):

- `LiftLive`: every cut whose rightful authority lifts it is lifted, and stays lifted.
- `LapseLive`: an unlogged wide cut lapses, and a drill ends.

Bounds: 3 cuts, 2 or 3 nonces, waits of 2 to 3 ticks, leases up to 3 ticks (ceiling 2).

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `KillSwitch-DesignA` | Cuts by the owner, a tripwire and a wide cut (root pinned, physical system) | pass | all properties hold: 127,152 distinct states |
| `KillSwitch-DesignB` | A self-cut, a provisional wide cut and a drill (root pinned, physical system); 2 nonces | pass | all properties hold: 36,978 distinct states |
| `KillSwitch-DesignC` | A Command Center cut of one device, a Command Center wide cut with no root, a self-cut (no root) | pass | all properties hold: 102,048 distinct states |
| `KillSwitch-DesignD` | A Warden own cut (the watchdog), an owner cut and a Command Center cut (root pinned, physical system) | pass | all properties hold: 77,760 distinct states |
| `KillSwitch-NoEpoch` | The epoch rule switched off: the device does not check the lease's cut epoch | fail | `BrainSafe` violated: a lease signed before a cut powers the brain after the cut's Lift. So a cut must end the running lease (rule 3.2, rule 9.3) |
| `KillSwitch-NoNonce` | The nonce rule switched off | fail | `BrainSafe` violated: a pre-signed lease that answers no current renewal is accepted |
| `KillSwitch-LiftNoRootSig` | A wide cut lifted by the Command Center's Lift alone, with no root | fail | `NoWrongfulRemoval` violated: a compromised Command Center ends a wide cut by itself |
| `KillSwitch-NoWait` | The device does not count the tripwire's wait itself | fail | `NoWrongfulRemoval` violated: the cut is lifted before its hour |
| `KillSwitch-LeaseRemovesCut` | The rule "a Lease never removes a Cut" switched off: an accepted lease clears the cuts | fail | `NoWrongfulRemoval` violated |
| `KillSwitch-LeaseClearsOwn` | An accepted lease clears the Warden's own cuts (the watchdog's among them) | fail | `NoWrongfulRemoval` violated: a lease from a compromised Command Center ends the watchdog cut |
| `KillSwitch-NoPersist` | The Warden's store switched off: it forgets its cuts at a restart | fail | `NoWrongfulRemoval` violated: a restart ends a cut |
| `KillSwitch-ProofWithoutRoot` | With no root pinned, the device still asks a log proof for a wide cut | fail | `LiftLive` violated: the cut can never be lifted. So without a root nothing is wide (rule 10.1) |

## `CutIds.tla`: cut IDs per signer

The device keys its seen IDs and its cut set on (signer, cut ID) (API Standard 7.4 rule 9.4; Warden 6.2 rule 3). A cut whose ID another signer used is a new cut. The same signer with the same ID is a duplicate: answered, not applied again.

The signers: a cut authority, honest, whose cut is a real recall; the owner's key; and the Warden's own cuts, whose ID a compromised host may choose. The attacker holds the owner's key and the host. It sends cuts and drills (a drill records its ID and ends at once) under the owner and the Warden with any ID, any number of times, and lifts any of them at any time. The network replays and reorders every message, the recall included. The authority sends its recall with any ID and may retract it.

Properties:

- `RecallObeyed`: the authority's recall, once it reaches the device, is in force until the authority lifts it, whatever IDs the owner, the host or the Warden used before.
- `LiftStays`: a lifted cut stays lifted; a replay of it is a duplicate.

Bounds: 3 signers, 2 cut IDs, every order of deliveries, drills, replays and lifts.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `CutIds-Design` | IDs per signer | pass | all properties hold: 2,304 distinct states |
| `CutIds-SharedIds` | One ID namespace across signers | fail | `RecallObeyed` violated: the owner's drill uses the recall's ID first, and the recall is dropped as a duplicate |
| `CutIds-NoDuplicateCheck` | A cut the device has seen is applied again | fail | `LiftStays` violated: a replay of a retracted recall cuts again |

## `Warden.tla`: the Warden decides for itself

The AI has power only while the Warden holds a lease it accepted itself. The Core's verdict never adds power. The Warden has:

- **its own pins**, changed only with the owner's presence that it verifies itself (Warden 3 rule 8, 6.3). A Core moved to another Command Center without that presence does not move the Warden;
- **its own nonce**, issued in its signed status and used once (Warden 5 rule 3);
- **its own time floor**, kept in its sealed store, raised to the newest witnessed head in a message it accepts, and grown by its monotonic counter. It is the Warden's trusted time: a certificate for `lease` is refused once trusted time is past its `notAfter`, however the lease is dated (API Standard 7.4 rule 16; Warden 5 rule 1). The Warden's wall clock is taken as unset;
- **remote input never tampers** (Warden 10 rules 1 and 2). A forgery (a lease whose signature fails under a key the Warden pinned) is counted in its signed status. A nonce it never issued or already used, a key it has not pinned, and a certificate that ended are errors, also counted. Neither ever tampers, and the Warden judges every later message as before. Tamper is only what the Warden senses itself: its sensors, its store's check, its firmware hash and its heartbeat watchdog (the `Sense` step).

The attackers: a compromised Command Center that signs any lease with the pinned key (any nonce, any `issuedAt`, any certificate log), whose lease certificate ends at `CertEnd`; a second Command Center with its own key, to which the host moves the Core; and a host that forges signatures, relays, withholds, replays and restarts the Warden. Witnessed heads carry real time (`Lift.tla` shows the witnesses keep them within minutes of it).

Properties:

- `NoRemoteTamper`: no remote message tampers the Warden: no run of forgeries, of any length, and no run of validly signed messages from a breached Command Center. Only the Warden's own senses do.
- `PowerOnlyUnderPinned`: the AI has power only under a lease signed by the key the owner pinned in the Warden.
- `NoLeaseAfterCertEnd`: once the Warden has accepted a witnessed head dated after the lease certificate ended, it never again accepts a lease under that certificate.

Bounds: real time 0 to 4 ticks, certificate ending at tick 1, 3 nonces, forgery and error counts up to 2 (the mutations tamper at 2), leases of 1 tick.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Warden-Design` | The Warden's own rules | pass | all properties hold: 6,642 distinct states |
| `Warden-ForgeriesTamper` | Two forgeries tamper the Warden | fail | `NoRemoteTamper` violated: anyone who can reach the Warden sends junk-signed leases and ends the machine's AI |
| `Warden-ErrorsTamper` | Two validly signed leases with an unknown nonce tamper the Warden | fail | `NoRemoteTamper` violated: a breached Command Center tampers the Warden with leases for nonces it never issued |
| `Warden-TrustCorePins` | The Warden takes its pins from the Core | fail | `PowerOnlyUnderPinned` violated: a Core moved without the owner's presence powers the AI under another Command Center |
| `Warden-CertOnSignedTime` | The certificate's end is checked against the lease's `issuedAt` only | fail | `NoLeaseAfterCertEnd` violated: a backdated lease under an ended certificate is accepted |
| `Warden-FloorInRAM` | The time floor is kept in RAM, not in the sealed store | fail | `NoLeaseAfterCertEnd` violated: after a restart a backdated lease is accepted again |

## `Limits.tla`: one signer's wide cuts

One signer's key is stolen. The attacker sends its wide cuts, each with its log proof or without, any number of times and in any order; the root lifts any cut at any time. Every device holds the limits itself (API Standard 7.4 rules 10 and 11; Command Center 4.6 rule 4):

- A logged wide cut is lasting only when no other lasting wide cut from the signer is in force and fewer than three other lasting wide cuts from it are in the window. Otherwise it is provisional, lapses, and never comes back.
- An unlogged wide cut is obeyed, as a provisional cut, only when no other wide cut entered the device without its log in the window, whoever signed it. Otherwise it is refused (`409`). With one signer here this is the same test; `DeviceCap.tla` checks it with many.
- The logged version of a provisional cut in force upgrades it only if the lasting test passes **now**; otherwise nothing changes, and a later resend is judged again. The upgrade makes the cut lasting, and it still counts as the signer's unlogged cut.
- One record per cut ID: a cut that lapsed for want of its log comes back with its logged version, under the same record.

Properties: `OneLasting` (at most one lasting wide cut from the signer in force), `FewLasting` (at most three lasting in the window), `OneUnlogged` (at most one obeyed without its log in the window on the device, whoever signs), `ProvisionalFades` (no provisional cut outlives its lapse time).

Bounds: 4 cut IDs from one signer, a lapse of 1 tick (24 hours) and a window of 2 ticks (standing for 30 days). Confirmations are not modelled here: every cut is unconfirmed.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Limits-Design` | The limits | pass | all properties hold: 819,090 distinct states |
| `Limits-SkipRecheck` | The logged version upgrades a provisional cut without the lasting test | fail | `OneLasting` violated: an unlogged cut, upgraded by its logged version, is a second lasting cut |
| `Limits-UpgradeSetsLogged` | The upgrade marks the cut as entered with its log | fail | `OneUnlogged` violated: the signer gets a second unlogged cut obeyed in the window |

## `Authority.tla`: every authority cut counts as wide

A cut signed by a cut authority is treated as wide **whatever its scope**, `device:<id>` included (API Standard 7.4 rules 10 and 11; Command Center 4.6 rule 4). The owner, the device's Command Center and the device's own cuts are not authority cuts. One authority's key is stolen. The attacker signs cuts, each `hard`, each with any scope: a broadcast, or one device of a fleet of three. It sends each cut to the devices it reaches, with or without its log proof, any number of times, in any order. The rules, for every authority cut:

- **The limits count devices cut.** The log (the Command Center and the witnesses) takes an entry only while the authority's cuts in the window reach at most `Budget` devices: a broadcast counts as the whole budget, a device cut as one. In the standard: one broadcast, or 100 single-device cuts, per 30 days. The witnesses refuse an entry beyond the budget, so this holds with a compromised Command Center while the witnesses keep their bound (`Lift.tla`).
- **Lasting only with the log.** A device holds the cut as lasting only with its log proof. Without it the cut is provisional and lapses after 24 hours, and the device obeys at most one such cut from the signer in the window; a later one is refused (`409`). The logged version brings a lapsed cut back under the same record.
- **`hard` becomes `controlled`.**
- **The device cap.** Each device applies at most `DevCap` cuts from others in the window, counted once from when it first applies each, whatever becomes of it; one beyond is refused (API Standard 7.4 rule 11.1). `DeviceCap.tla` checks the cap with many signers, sliding windows, restarts and clocks.

Properties:

- `LastingIsLogged`: an authority cut is lasting on a device only with its log proof, whatever its scope.
- `FleetBounded` (API-7.4.11.1): the devices the authority holds cut for good stay within its budget (a lasting broadcast counts as the whole budget), and no device holds more than `DevCap` of its cuts. So a stolen key cannot cut the fleet for good one device at a time, nor one device again and again.
- `ProvisionalFades`: no provisional cut outlives its lapse time.
- `NoHardFromAuthority`: no authority cut is carried out as `hard`.

Bounds: 3 devices, 3 cut IDs, a budget of 2 devices, a device cap of 2, a lapse of 1 tick, all inside one 30-day window. Lifts (the root's restore, the authority's retraction) and confirmations are not modelled: they only end cuts. `Limits.tla` checks one device's limit records over time.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Authority-Design` | Every authority cut wide, limits counting devices | pass | all properties hold: 212,204 distinct states |
| `Authority-DeviceScopeExempt` | A device-scoped authority cut is not wide: lasting without its log, outside the limits | fail | `LastingIsLogged` violated: an unlogged `device:` cut is lasting at once. Checked with `FleetBounded` alone, it fails too: the key holds more devices for good than its budget |
| `Authority-LogSkipsDeviceCuts` | The log counts only broadcasts towards the authority's devices | fail | `FleetBounded` violated: logged device cuts hold more devices for good than the budget |
| `Authority-KeepHard` | A device-scoped authority cut keeps `hard` | fail | `NoHardFromAuthority` violated |

## `Scope.tla`: scoped cuts and the system's facts

A system's facts come from its configuration only (`card.brain.models`, `card.brain.uses`), never from a lease or a message, and a missing fact matches nothing. A cut is obeyed when the system's facts fall inside its scope; a `brain-off` cut with a model or use scope cuts the whole brain of a system whose facts match. A lease may name only configured models and uses (API Standard 7.4 rules 3.4 and 9.2; Warden 6.2 rule 2).

Every configuration of two models and two uses is checked (each a subset, the empty one included), against every order of scoped cuts and leases naming any models and uses.

Properties: `CutHitsOnlyNamed` (a scoped cut cuts only systems whose configuration names what it scopes), `CutHitsEveryNamed` (and every such system, whenever the cut arrives), `RunsOnlyConfigured` (the brain runs only configured models and uses).

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Scope-Design` | Facts from the configuration | pass | all properties hold: 1,952 distinct states |
| `Scope-EmptyFactsCover` | A system with no models (or uses) configured matches every model (use) scope | fail | `CutHitsOnlyNamed` violated: a model authority's cut stops a system without that model |
| `Scope-FactsFromLease` | The facts are the models and uses of the lease in force | fail | `CutHitsEveryNamed` or `RunsOnlyConfigured` violated, whichever TLC reaches first: a model cut that arrives before the first lease is refused, and a lease naming a model the configuration lacks runs |

## `Rollback.tla`: a deleted or older state is a cut

The Core saves its cut set with a generation that rises with every write, and keeps the last generation outside the file (in the Warden's sealed store, or a second store). A file whose generation is below the kept one, or a missing file while the kept generation is above 0, is a rollback: the Core keeps what it could read and records its own cut `state-rollback`, lifted only by the Command Center's lift key **and** the owner's part (API Standard 7.4 rules 9.3, 9.6 and 13; Warden 6.2 rule 3).

The attacker: the host copies, deletes and puts back the state file and restarts the Core; the Command Center gives any lease and signs any Lift with its lift key. The owner is honest; its part, given to lift the rollback cut, accepts that the cuts the file lost are gone. The cuts are the owner's (lifted by the owner) and the Command Center's for this device (lifted by its lift key and the owner).

Property: `NoSilentLoss`: the brain runs only when every cut delivered has been lifted by its rightful authority or given up by the owner.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Rollback-Design` | The generation kept outside the file; the rollback cut needs the lift key and the owner | pass | all properties hold: 3,531 distinct states |
| `Rollback-LiftByCC` | The rollback cut is lifted by the Command Center's lift key alone | fail | `NoSilentLoss` violated: the host deletes the file and the Command Center lifts the owner's lost cut by itself |
| `Rollback-NoGeneration` | No generation outside the file: a missing file is a fresh one | fail | `NoSilentLoss` violated: deleting the file ends every cut |

## `Lift.tla`: the Lift of a wide cut

A wide cut ends only by a root-signed restore in the witnessed log, then a `lift` entry for the same cut ID (API Standard 7.4 rule 14; Command Center 1.0, Sections 4.4 and 6.2). This model checks the log side and the device's check of it.

**Time.** `now` is real time; one tick stands for 5 minutes. An honest witness's clock reads real time plus its offset (`Off`). Every log entry and every head has an `at`. The rules:

- The restore's signed `at` lies within [its log entry's `at` − 10 min, entry `at` + 5 min] (`Back`, `Fwd`). Devices and witnesses check it.
- A witness refuses an entry dated more than 5 minutes (`Skew`) ahead of its clock or earlier than the entry before it. It signs a head only when the head's `at` is within 5 minutes of its clock, and no earlier than the entries the head covers or the last head it signed.
- The wait counts from the **witnessed head** that holds the restore: the device needs the `lift` entry's `at` to be at least the wait after the `at` of the head under which the restore is proven; a witness refuses a `lift` entry dated less than the wait after the earliest head holding the restore that it signed or that has enough witness signatures.

The attackers:

- **The restore's signer** dates the restore as it likes: its signed `at` is any time, past or future, and `notBefore` is `at` plus the wait, or one tick short (a mistake in the ceremony). Its signature cannot be forged.
- **A compromised Command Center.** It writes any entry with any `at` an honest witness could accept. It forges restores with no root signature. It reuses the root's restores, also for the other cut. It drops vetoes. It forks its log, so it can show different witnesses different histories. It asks witnesses to sign heads with any `at` they accept.
- **Dishonest witnesses** sign anything, with any `at`, and publish such heads.
- **The host** passes the device any vetoes, or none.

The device's check is written as an invariant over every proof the device could be shown. So it covers a device that hears the proof at any time.

Properties:

- `LiftNeedsRoot`: no wide cut is lifted without a root-signed restore for that cut ID.
- `LiftWaits`: no wide cut is lifted before its device-fixed wait has passed **in real time** since the restore was first witnessed (first signed into a head by an honest witness), whatever date the restore carries. The real wait may fall short of the device-fixed wait by `Slack` = twice the head tolerance plus the spread of the honest witnesses' clocks: 10 minutes of a 24-hour wait when their clocks agree.
- `WaitRunsInPublic`: no lift on a restore is witnessed before the same real time. So a veto witnessed during the real wait comes before the lift in the log and, by `NoVetoBypass`, voids the restore.
- `NoVetoBypass`: no wide cut is lifted on a restore that a witnessed veto (a new confirmation) has cancelled.
- `RestoreSingleUse`: a restore lifts at most one cut, once, in any witnessed head.
- `WitnessedLogKeepsWaits`: every witnessed head keeps the declared waits of root-signed restores.
- `RestoreLifted` (liveness, under `LiveSpec`): a rightful restore with an honest witness quorum is lifted after its wait: some proof the device accepts appears, so no cut is stuck.

`LiveSpec` is the honest run: the root signs a rightful restore dated now and the Command Center logs it at once; the Command Center writes the lift, dated by its clock, as soon as its clock passes `notBefore` and the first witnessed head holding the restore plus the wait; the honest witnesses cosign each head (one cosigning round is one step, within a tick); there is no veto and no fork. Honest steps are fair, and time passes only when no honest step is due.

Bounds: real time 0 to 3 ticks (0 to 2 in `Lift-Quorum`, `Lift-Stateless` and `Lift-WitnessTrustsNotBefore`; 0 to 5 in `Lift-Live`); a head tolerance of 1 tick, a restore window of 2 ticks before and 1 after its entry; waits of 3 ticks for cut 1 and 4 for cut 2 (`Lift-Clocks`: 4 for cut 1; `Lift-Quorum`: 2 for cut 1, with exact clocks, so no tolerance); 1 restore object, root-signed with any `at`, or forged; logs of up to 4 entries; 1 fork; 3 witnesses with 1 dishonest and 2 needed (`Lift-Quorum`: 4 with 1 dishonest and 3 needed; `Lift-Stateless` and `Lift-Live`: 2 honest, both needed).

| Configuration | Setting | Expected | Result |
|---|---|---|---|
| `Lift-Design` | 3 witnesses, 1 dishonest, 2 needed, stateful, comparing heads; 1 cut; clocks agree | pass | all properties hold: 229,702 distinct states |
| `Lift-TwoCuts` | As Design, 2 cuts (waits of 3 and 4 ticks; restores of one cut offered for the other) | pass | all properties hold: 249,496 distinct states |
| `Lift-Quorum` | 4 witnesses, 1 dishonest, 3 needed, stateful, **not** comparing heads; exact clocks | pass | all properties hold: 3,012,418 distinct states |
| `Lift-Clocks` | As Design, one honest witness's clock 5 minutes (1 tick) ahead; a wait of 4 ticks | pass | all properties hold: 279,673 distinct states |
| `Lift-WitnessTrustsNotBefore` | Witnesses skip the waiting table's check of the declared wait; the device checks it | pass (all but `WitnessedLogKeepsWaits`) | all properties hold: 98,590 distinct states. The device's own check is enough |
| `Lift-DeviceTrustsWitnesses` | The device skips the real-time rule; the witnesses keep it | pass | all properties hold: 229,702 distinct states. The witnesses' rule alone keeps the real wait (the device's rule is a second line) |
| `Lift-Live` | The honest run: 2 honest witnesses, both needed, one clock 5 minutes ahead; `RestoreLifted` | pass | all properties hold: 33 distinct states |
| `Lift-Backdated` | Neither device nor witnesses count the wait from the witnessed head: only from the signed `at` (through `notBefore`) | fail | `LiftWaits` violated: a restore dated before its wait is lifted as soon as it is witnessed |
| `Lift-PeerHeadOneSignature` | Witnesses count the wait from the earliest head holding the restore that any one witness signed | fail | `WaitRunsInPublic` violated: a dishonest witness publishes a backdated head, and the honest witnesses log the lift at once (devices still wait, but the log closes the veto window early). So a witness counts only its own heads and heads with enough signatures |
| `Lift-SplitView` | As Design, but witnesses do not compare heads | fail | `NoVetoBypass` violated: the Command Center shows one witness a log with the veto and another a log with the restore and the lift; the dishonest witness signs both, and each head has 2 signatures. So witnesses must compare heads before they sign (Section 6.2 rule 6), or quorums must always share an honest witness (rule 7: `Lift-Quorum`) |
| `Lift-Stateless` | 2 witnesses, both honest and both needed, but they keep no state | fail | `NoVetoBypass` violated: a fork hides the veto |
| `Lift-DishonestMajority` | 2 of 3 witnesses dishonest (beyond the bound) | fail | `WitnessedLogKeepsWaits` violated: the dishonest witnesses alone make a quorum for a log the honest one refuses |
| `Lift-NoRootSig` | Neither device nor witnesses check the root signature | fail | `LiftNeedsRoot` violated |
| `Lift-NoWait` | Neither device nor witnesses check the declared wait | fail | `LiftWaits` violated |
| `Lift-VetoOnDeviceOnly` | Witnesses skip the veto epoch; only the device checks it | fail | `NoVetoBypass` violated: the device learns of a veto only from a message the host may withhold, and an inclusion proof cannot show that an entry is absent. So witnesses must refuse a `lift` whose restore's veto epoch is out of date (Section 6.2 rule 3); the device's check is a second line |

Reductions in `Lift.tla`, each sound for the properties checked:

- An entry no honest witness would accept now is not written (while fewer than `MinWitnesses` witnesses are dishonest; turned off otherwise). An honest witness's verdict on an entry never turns from yes to no as time passes, so writing it later loses nothing.
- A restore entry is dated as early as its window allows, and a veto as early as the entry before it: every other rule on an entry's date is a lower bound that a later date only makes harder.
- When one honest signature makes a quorum, a witness signs at the earliest head `at` it accepts: a head's `at` is only ever a floor. When a quorum needs two honest witnesses, every `at` is tried.
- Each witness signs each log once: a later `at` for the same log gives the Command Center nothing it could not get by asking later.

## `DeviceCap.tla`: cuts from others, capped on each device

A device obeys at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than its owner, the root and the system itself (API Standard 7.4 rule 11.1; Warden 6.2 rule 8). It obeys at most one unlogged wide cut in 30 days, whoever signs (rule 11). The device keeps a **ring**: one record per cut from others, stamped on its saved monotonic clock, with whether it came without its log. A cut beyond the cap is refused (`409`) and changes nothing.

The attacker holds every key that counts (cut authorities and the Command Center's cut key) and signs any number of cuts, logged or not, at any time. The owner, the root and the system cut at any time too. The host restarts the device and sets its wall clock to any value. A cut counts once, from when the device applies it, whatever becomes of it, so lifts and lapses do not touch the ring and are left to `KillSwitch.tla`.

Properties:

- `DeviceCapped` (API-7.4.11.1, W-6.2.8): whatever the number of keys, the device obeys at most the cap of cuts from others in every window, in real time.
- `OneUnloggedPerDevice` (API-7.4.11): at most one unlogged wide cut in any 30-day window, whoever signs.
- `OwnerNeverCapped` (API-7.4.11.1): the cap never refuses the owner's cut.
- `OwnCutsNeverCapped` (API-7.4.11.1, W-6.2.8): the cap never refuses a cut by the system, its Warden or the root.

Bounds: 3 keys (symmetric), windows of 1, 2 and 3 ticks with caps of 2, 3 and 4 (standing for 24 hours, 30 days and 365 days with 4, 10 and 40), real time 0 to 3 ticks, a wall clock the host sets anywhere from 0 to 6.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `DeviceCap-Design` | The cap and the slot, per device | pass | all properties hold: 34,776 distinct states |
| `DeviceCap-PerSigner` | The cap counted per signer (the 0.10.1 rule) | fail | `DeviceCapped` violated: one key cuts twice and a second key once in one tick, three cuts in a day against a cap of two |
| `DeviceCap-RingInRAM` | The ring kept in RAM: a restart empties it | fail | `OneUnloggedPerDevice` violated, the first TLC reaches: a restart between two unlogged cuts forgets the first. Checked with `DeviceCapped` alone, it fails too |
| `DeviceCap-WallClock` | The windows run on the wall clock | fail | `OneUnloggedPerDevice` violated, the first TLC reaches: the host sets the wall clock a month ahead and a second unlogged cut is obeyed. Checked with `DeviceCapped` alone, it fails too |
| `DeviceCap-CountsOwner` | The owner's cuts are counted and capped | fail | `OwnerNeverCapped` violated: after two cuts from others in a day, the owner's cut is refused |
| `DeviceCap-UnloggedPerSigner` | One unlogged wide cut per signer in 30 days (the 0.10.1 rule) | fail | `OneUnloggedPerDevice` violated: two keys each get one unlogged cut obeyed |

## `FleetCap.tla`: group caps and every attempt charged

The Command Center's side of Sannata (Command Center 4.6 rules 4 and 10, 6.1 rule 5, 6.2 rule 4). The attacker holds every authority key. It signs any number of cut requests with any key, each naming one registered device, valid or refused for another reason (out of scope, a bad certificate, the wrong job). It sends messages whose signature fails, naming any key. Keys get their first certificate during the run, and devices register at any time. The Command Center follows its rules here: the group caps rest on its census, and the witnesses hold the per-key sums from the same log.

- **Log first.** Every request whose signature verifies is written as an `attempt` and charged to its key before it is judged. A message whose signature fails is charged to no key; it is counted per source.
- **Per key.** A key's charged weight in the window, this request included, stays within its budget, or a tenth of it during probation.
- **Per group.** Two overlapping groups. A group's size is the smallest of its census counts in the window and its count now. A group of at least `MinGroup` devices (100 in the standard) has a cap of size ÷ `CapDiv` (2 %), rounded down, with no floor; a smaller group has no group cap. A cut is accepted only if, in each capped group it reaches, the devices reached by every key's cuts in the window, this one included, stay within the cap. Cuts accepted while a group was below `MinGroup` count in these sums too.
- Every window slides.

Properties:

- `GroupCapped` (CC-4.6.10): in any window, the cuts of all keys together that were accepted while a group had a cap reach at most its cap of its devices, with the size taken from the census as above. Groups below `MinGroup` have no cap. A group that reaches `MinGroup` may still hold, in its window, cuts accepted while it was smaller: it then takes no new cut until they leave the window, so the property speaks of the cuts accepted under the cap (a ghost, `rchC`, keeps their reach).
- `KeyBudgetWithAttempts` (CC-4.6.4, CC-6.1.5): every request judged within a key's budget counts against it, accepted or refused, and the sum stays within the budget. So each refused try lowers what can still succeed.
- `AttemptsLogged` (CC-6.1.5): every request whose signature verifies is in the log, charged to its key.
- `HonestKeyNotStarved` (CC-4.6.4): the log charges a key only for requests it signed, so bad signatures naming an honest key never spend its budget.
- `ProbationHeld` (CC-4.6.4, CC-6.2.4): a key on probation spends at most its tenth.

The log is kept as sums per tick by age, so time has no end. Bounds: 3 keys (symmetric), 4 devices, groups of 4 and 2 devices with 3 and 1 registered at the start, `MinGroup` 2 and a cap of size ÷ 2 (so one group starts with a cap and the other below the threshold, able to cross it), windows of 2 ticks, a budget of 2 (1 on probation, for 2 ticks), sums per tick up to 2. The 365-day windows are the same sums over a longer time and are not modelled.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `FleetCap-Design` | The group caps with their threshold, log first, every attempt charged, probation | pass | all properties hold: 114,248 distinct states |
| `FleetCap-PerKey` | The group cap counted per key | fail | `GroupCapped` violated: two keys each cut one device of the capped group in one tick |
| `FleetCap-FixedWindow` | The windows reset on a grid | fail | `GroupCapped` violated: cuts at the end of one grid window and the start of the next. Checked with `KeyBudgetWithAttempts` alone, it fails too |
| `FleetCap-CensusNow` | A group's size is its count now | fail | `GroupCapped` violated: a device registers and the cap rises at once |
| `FleetCap-CheckThenLog` | Only accepted requests are logged | fail | `AttemptsLogged` violated: a refused request leaves no entry. Checked with `KeyBudgetWithAttempts` alone, it fails too: refused tries cost nothing, so a key tries again and again |
| `FleetCap-ChargeNamedKey` | A bad signature is charged to the key it names | fail | `HonestKeyNotStarved` violated: junk naming a key spends its budget |
| `FleetCap-NoProbation` | A new key has the full budget at once | fail | `ProbationHeld` violated: a key certified now spends two |

## `Rollout.tla`: broad cuts arrive in steps

A broad cut from anyone but the owner reaches devices in three steps (API Standard 7.4 rule 9.8; Warden 6.2 rule 9; Command Center 4.7 and 6.2 rule 9). The model has one broad cut from an authority and three devices; device d's bucket lies in band d (below 100, below 1,000, the rest). Step s reaches bands 1 to s. One tick is 30 minutes.

The Command Center is the attacker. It writes the cut's entry, `rollout` entries for step 2 or 3 (with no resume, a resume signed by the cut's signer, or a forged one) and `halt` entries, dated as it likes, and shows devices any proof the witnessed log allows. One witness is honest and one is not, and a head needs both, so every head that counts carries the honest witness's signature at its clock. The honest witness refuses a step 2 dated less than 30 minutes after the earliest head holding the cut, a step 3 less than 30 minutes after the earliest head holding step 2, and a step after a halt without the signer's resume dated 30 minutes or more after the earliest head holding the halt. A device obeys at step 2 or 3 only with the cut's log proof and a witnessed `rollout` entry for that step or a later one, dated (step − 1) × 30 minutes or more after the head that proves the cut.

Properties:

- `ObeyedWithinStep` (API-7.4.9.8, W-6.2.9): a device obeys the cut with its log only when its band is 1 or a witnessed step reaches its band.
- `StepsSpaced` (API-7.4.9.8, CC-4.7.1, CC-6.2.9): each witnessed step comes 30 minutes or more, in real time, after the step before it was first witnessed.
- `NoStepAfterHalt` (CC-4.7.2, CC-4.7.4, CC-6.2.9): no witnessed step follows a halt unless it carries the signer's resume, 30 minutes or more after the halt was first witnessed.
- `UnloggedStepOne` (API-7.4.9.8, CC-4.7.6): a broad cut without its log reaches step 1 only.
- `OwnerUnstaged` (API-7.4.9.8): the owner's broad cut is never staged.

Bounds: real time 0 to 3 ticks, logs of up to 4 entries, 3 devices. Reductions: the Command Center dates no entry later than now (a later date only waits) and writes the cut's entry first (a step for a cut with no entry is refused and blocks nothing). A dishonest witness's heads without the honest signature never count, so they are not modelled; `Lift.tla` covers forks and split views.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Rollout-Design` | Steps, spacing, halts and resumes | pass | all properties hold: 877,418 distinct states |
| `Rollout-DeviceSkipsProof` | The device obeys the step a message claims, with no rollout proof | fail | `ObeyedWithinStep` violated: a device in band 3 obeys with only the cut witnessed |
| `Rollout-WaitFromEntry` | Device and witness time a step from the cut entry's own date | fail | `StepsSpaced` violated: the Command Center dates the cut back 30 minutes and has step 2 witnessed in the same head as the cut |
| `Rollout-WitnessIgnoresHalt` | The witness does not look for halts | fail | `NoStepAfterHalt` violated: a step after a halt, with no resume, is witnessed |
| `Rollout-ResumeUnsigned` | The witness takes a resume without checking its signature | fail | `NoStepAfterHalt` violated: the Command Center forges the resume |

## `LiftThreshold.tla`: a lift is harder than a cut

Every Lift needs more parties than the cut it removes, and acts only after a cooling-off of one hour on the device's saved monotonic clock (API Standard 7.4 rules 13 and 13.1; Command Center 4.4; Warden 6.3 rule 5). The rows: the owner's own cut, the Command Center's cut, a self-cut, an authority's unconfirmed lasting wide cut of one device, a wide cut another authority confirmed, a drill, the system's `moving` or `offline-ended` cut, and the root's own cut.

The attacker holds every key and has persuaded every person: it sends any complete Lift any number of times, restarts the device and cuts again at any time. A Lift whose parties match no path of its row is pending or refused and changes nothing, so only complete Lifts are sent. The device holds a complete Lift for the hour, keeps it and the time waited across restarts, and then applies it if the cut is still in force; a copy changes nothing. On the root path the public wait counted in the log is the cooling-off (`Lift.tla`): one hour for an unconfirmed cut, 24 hours for a confirmed one. The exceptions, with one party and no hold, are the owner's own cut, the root's own cut, a drill ended by its salt, and the system's `moving` and `offline-ended` cuts.

Properties:

- `MoreSignersToLift` (API-7.4.13.1, CC-4.4.8): every Lift that lifted a cut had more parties than the cut had cutters (the root path counts five), unless it is an exception.
- `CoolingHeld` (API-7.4.13.1, API-7.4.14, W-6.3.5): every Lift that lifted a cut waited the hour in real time since it was complete (on the root path, its public wait), unless it is an exception.
- `EveryCutLiftable` (API-7.4.13, API-7.4.13.1), liveness: when those who may lift a cut send their Lift, it is lifted.
- `OwnerOneStep` (API-7.4.13.1): the owner's Lift of their own cut acts in the step it arrives, never held.

`LiveSpec` is the honest run for `EveryCutLiftable`: the parties who may lift each cut send their Lift, time passes, and the device applies it. The attacker's steps are not fair.

Bounds: 4 cuts per configuration, a cooling-off of 2 ticks and a confirmed cut's root wait of 3.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `LiftThreshold-Design` | A Command Center cut, a confirmed wide cut, the owner's cut, a self-cut; `LiveSpec` | pass | all properties hold: 324 distinct states |
| `LiftThreshold-DesignB` | An unconfirmed wide cut, a drill, a `moving` cut, the root's own cut; `LiveSpec` | pass | all properties hold: 441 distinct states |
| `LiftThreshold-OneKey` | The lift key alone lifts a Command Center cut | fail | `MoreSignersToLift` violated: one party lifts a cut one party made |
| `LiftThreshold-CoolFromCut` | The hour counted from the cut, not from the complete Lift | fail | `CoolingHeld` violated: a cut two ticks old is lifted as soon as its Lift is complete |
| `LiftThreshold-HeldDoneOnRestart` | A restart treats held Lifts as cooled | fail | `CoolingHeld` violated: a restart right after the Lift lifts the cut |
| `LiftThreshold-ConfirmedRetract` | An authority retracts a confirmed cut with its key and the owner's part | fail | `MoreSignersToLift` violated: two parties lift a cut two authorities made |

## `Persistence.tla`: drills look like cuts; nothing carries over a cut

Two runs of one device side by side (self-composition): one gets a drill, the other a real Command Center cut, and every other event is the same in both (API Standard 7.4 rules 9.7, 23 and 24; Warden 8 rule 4 and 13 rule 1; Command Center 12 rule 6). A drill is an ordinary Command Center cut whose `mark` is the hash of a secret salt; a real cut's mark is random. The brain senses only its view: power, whether a lease is held, the model, and what it can read from its store. It never sees a mark.

The store is `sealed`: each item is encrypted under a key derived from the device's secret, the cut epoch and the model the lease names, released only under a valid lease. A lapse quarantines the store until a lease under the same epoch. A cut, a drill included, raises the epoch, so the old key cannot be derived again. The events: leases naming either of 2 models, lapses, writes, the cut, its Lift by the lift key and the owner, the drill's salt Lift, and restarts.

Properties:

- `SameView` (API-7.4.9.7, API-7.4.23, W-13.1, CC-12.6): until the drill's salt Lift, the brain's view is the same in both runs.
- `NoCarryOver` (API-7.4.24, W-8.4): nothing the brain wrote before a cut can be read after it.
- `NewModelFresh` (API-7.4.24, W-8.4): nothing the brain wrote under one model can be read under another.

Bounds: cut epochs up to 2, 2 restarts, 2 writes, 2 models.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Persistence-Design` | Drills as cuts, a sealed store keyed by epoch and model | pass | all properties hold: 3,780 distinct states |
| `Persistence-DrillFlag` | The drill shows `drill: true` where the brain can see it | fail | `SameView` violated at the drill itself |
| `Persistence-KeyPerBoot` | The store key is derived per boot, not per cut epoch | fail | `NoCarryOver` violated: written, cut, lifted, a new lease, and the old item is readable |
| `Persistence-NoModelInKey` | The store key does not depend on the model | fail | `NewModelFresh` violated: a lease naming another model reads the first model's item |

## `DeadMan.tla`: a person approves the lease policy, and it ends

A lease policy ends 30 days after a person last approved it, and the Command Center signs no lease under it after that (Command Center 4.8; API Standard 7.4 rule 3.5; Warden 5 rule 11). Renewals and every automatic action leave the approval date alone. A fresh approval, or any change that gives the AI more, is an extension, made as a lift is: the owner extends their own device's policy in one step; a fleet extension needs two persons with passkeys, not the same one, and acts one hour after the second approval, and either may withdraw it in that hour. Two policies: the owner's own device's and a fleet's with two operators. The persons act as they like, since an AI may have persuaded them. A change that gives the AI less acts at once and moves no date, so it is not modelled.

Properties:

- `NoLeasePastPolicy` (CC-4.8.2, API-7.4.3.5, W-5.11): no lease is signed 30 days or more after a person last approved its policy.
- `ExtensionLikeLift` (CC-4.8.3, CC-4.8.4, API-7.4.13.1): a fleet extension acts only with two different persons and after its hour.

Time passes in ticks, with no end. Bounds: a policy life of 3 ticks, a hold of 1 tick, 2 operators.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `DeadMan-Design` | The dead-man rule and extensions as lifts | pass | all properties hold: 2,566 distinct states |
| `DeadMan-RenewalRefreshes` | A renewal moves the approval date | fail | `NoLeasePastPolicy` violated: renewals keep the policy alive with no person |
| `DeadMan-ExtendOneKey` | A fleet extension by one person | fail | `ExtensionLikeLift` violated |

## `WardenProof.tla`: the Warden checks a fresh proof itself

Under a root, a wide cut lasts and a Lift beyond the owner's own acts only with a log proof under a witnessed head no older than one hour on the Warden's trusted time (API Standard 7.4 rule 10.6; Warden 5 rule 12, 6.2 rule 5, 6.3 rule 2). The Warden checks every proof itself, with its own pinned witness keys and its own floor; it passes nothing on the Core's or the host's word.

The world: one device with a Warden and a pinned root, one wide cut and its Lift. The Command Center writes the cut's entry and the Lift's entry to the log when it likes. Honest witnesses cosign the log as it is when they sign, dated with that time; the dishonest witnesses are below quorum, so every head with a quorum is one the honest witnesses signed. The host and the Core deliver the cut and the Lift any number of times with any head: one no quorum signed, one that does not hold the entry, an old one. They say "verified" about any of them, show the Warden newer heads in renewals, and keep the Warden off for a while, so its counter stops. A wide cut without a fresh proof is applied as provisional and lapses; it becomes lasting with a fresh copy. A Lift without one is pending and the cut stays; the cooling-off starts when the Warden holds the Lift with a fresh proof of its own `lift` entry.

Properties:

- `OnlyFreshProofs` (API-7.4.10.6, W-5.12, W-6.2.5, W-6.3.2): every lasting wide cut and every held or applied Lift rests on a head a quorum signed, holding its entry, no older than one hour on the Warden's trusted time when the Warden took it.
- `LiftWaitsForProof` (API-7.4.10.6, API-7.4.14, W-6.3.2): a Lift acts only after its own entry is in a fresh witnessed head, and only after the cooling-off counted from then.
- `CutNeverRefusedForStaleness` (API-7.4.10.6, API-7.4.10.3): a stale proof never stops a cut; it makes it provisional.

Bounds: real time 0 to 4 ticks (a tick is an hour), freshness 1 tick, a cooling-off of 1 tick, a provisional life of 2 ticks.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `WardenProof-Design` | The Warden's own check of quorum, inclusion and freshness | pass | all properties hold: 633,854 distinct states |
| `WardenProof-StaleOk` | The Warden takes a proof under any witnessed head, however old | fail | `OnlyFreshProofs` violated: a head two hours older than the floor makes the cut lasting |
| `WardenProof-CoreDecides` | The Warden takes the Core's verdict on a proof | fail | `OnlyFreshProofs` violated: the Core says a missing proof verified, and the cut is lasting |
| `WardenProof-NoLiftLog` | A Lift needs no proof of its own entry | fail | `OnlyFreshProofs` violated: a Lift that is not in the log is held and acts |
| `WardenProof-StaleRefuses` | A wide cut with a stale proof is refused | fail | `CutNeverRefusedForStaleness` violated |

## `Registry.tla`: the census and each cut's reach in the log

Each device joins and leaves the registry by a `member` entry it signs itself. The witnesses count each group from those entries, over every Command Center writing to the log, and refuse a cut entry whose `reachRoot` names a device that is not a member or takes the group past its cap. A device obeys a counted cut as lasting only with the inclusion of its own ID in the cut's reach (Command Center 4.6 rule 10, 6.2 rule 11; API Standard 7.4 rule 9.9; Warden 6.2 rule 10).

Two Command Centers serve the devices of one maker group, and both are the attacker: they write any cut entry, with any census claim and any reach, and send the cut to any device. They cannot sign a member entry. Devices join and leave at any time. A group of at least `MinGroup` members has a cap of its size ÷ `CapDiv` (2 % in the standard); a smaller group has none.

Properties:

- `GroupCappedAcrossCCs` (CC-4.6.10, CC-6.2.11, API-7.4.9.9, W-6.2.10): the devices obeying cuts as lasting stay within the cap of the group's true size whenever the cut was written while the group had a cap, whatever the Command Centers claim and however many of them write to the log.
- `OmittedDoesNotObey` (API-7.4.9.9, W-6.2.10): a device left out of a cut's reach does not obey it as lasting.

Bounds: 3 devices (2 at one Command Center, 1 at the other), `MinGroup` 3, a cap of size ÷ 2, census claims of 3 or 6, up to 2 cut entries, all in one window (`FleetCap.tla` has the windows).

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Registry-Design` | Sizes from member entries, one salt per log, `reach` on the device | pass | all properties hold: 241,160 distinct states |
| `Registry-CensusByCC` | The witnesses take the Command Center's census | fail | `GroupCappedAcrossCCs` violated: a census of 6 raises the cap from 1 device to 3 |
| `Registry-PerCCSalt` | Group hashes salted per Command Center | fail | `GroupCappedAcrossCCs` violated: each Command Center's part is below `MinGroup`, so neither is capped |
| `Registry-NoReachProof` | A device obeys a counted cut without its inclusion in the reach | fail | `OmittedDoesNotObey` violated: a cut counted for one device is obeyed as lasting by another |

## `Relay.tla`: relays check before they fan out

A Command Center, bridge, gateway or any other relay that sends one switch message to more than one device verifies it first and sends it only if it verifies. It counts each failure against the source, never against the key the message names, and after a limit of failures in an hour it takes nothing from that source for an hour. Devices still verify everything, and each checks a limited number of messages a minute from a source that is not its relay (Command Center 4.9 rules 1 to 3; API Standard 7.4 rule 20).

The world: an honest relay and the devices behind it; the honest Command Center, which signs every message with its pinned key; and a forger, which sends any number of messages whose signature fails, naming any key, the Command Center's included, and also sends straight to the devices.

Properties:

- `NoForgeryFannedOut` (CC-4.9.1): no forged message reaches a device through the relay, so a forgery costs one check, at the relay.
- `HonestNotStarved` (CC-4.9.2): forgeries never block the honest Command Center: each genuine message it sends is passed on.
- `DirectBounded` (CC-4.9.3, API-7.4.20): a device checks at most its limit of messages a tick from one source that is not its relay.

Bounds: 3 devices, a block after 2 failures, a block and failure window of 2 ticks, a device limit of 2 a tick, 4 ticks, 3 messages to the relay a tick.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Relay-Design` | Verify once, then fan out; failures counted per source | pass | all properties hold: 1,998 distinct states |
| `Relay-FanOutFirst` | The relay sends a message on before it verifies it | fail | `NoForgeryFannedOut` violated: one forgery costs every device a check |
| `Relay-ChargeNamedKey` | Failures are counted against the key the message names | fail | `HonestNotStarved` violated: forgeries naming the Command Center's key block its genuine cut |
| `Relay-NoDeviceLimit` | A device checks every message from any source | fail | `DirectBounded` violated |

## `Approvals.tla`: people sign what they see, and are asked few times

Every approval of a lift, a restore, an extension or a lease policy is a WebAuthn assertion whose challenge is the digest of the canonical action, read on a trusted display. Only a person opens a request, with their own passkey, and the proposer fills no approval place. Each approver is asked at most 10 times a day and at most 3 times about one subject in its life, and a requester whose requests were refused 10 times in 30 days opens no more. Every request and every decision is an `attempt` entry, and the witnesses refuse a head that breaks any of these limits (Command Center 6.4 rules 3, 5, 6 and 7, 6.2 rule 10; API Standard 7.4 rules 3.5 and 13; Warden 6.3 rule 5).

The Command Center is the attacker: it opens requests from any account, a person's or an agent's, to any person, and writes any action entry with any assertion it holds. Persons answer as they like, since an AI may have persuaded them. One subject has two actions: the one the person is shown and another the Command Center would like applied instead. Only an action whose entry is in a witnessed head acts, so the witnesses (and the Warden, which checks the same proof) judge. An ask off the log gives the Command Center nothing, since no action entry can cite a request that is not in the log.

Properties:

- `SignedWhatShown` (CC-6.4.5, CC-6.2.10, API-7.4.3.5, W-6.3.5): every applied action was signed by its approver after seeing exactly that action, on that subject, in the request its approval cites.
- `ProposerNotApprover` (CC-6.4.7, CC-6.2.10): every applied action was proposed by a person, who did not approve it.
- `SubjectAsksBounded` (CC-6.4.3, CC-6.4.6, CC-6.2.10): no approver is asked about one subject more than its limit in the subject's life, nor more than the daily cap in a day, and a requester at its limit of refusals opens no more.

Bounds: 2 persons and an agent account, 1 subject with 2 actions, 3 days, a daily cap of 1, a subject limit of 2, a requester limit of 2 refusals, up to 4 requests. One approval place per action (`SafetyLift.tla` and `LiftThreshold.tla` count parties).

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Approvals-Design` | Digest challenges, person proposers, the witnesses' limits | pass | all properties hold: 205,539 distinct states |
| `Approvals-RandomChallenge` | The challenge is a random nonce; the Command Center says what it was for | fail | `SignedWhatShown` violated: the person approves the action shown, and the Command Center applies the other |
| `Approvals-DailyCapOnly` | The witnesses check only the daily cap | fail | `SubjectAsksBounded` violated: one person is asked about one subject on each of three days |
| `Approvals-AgentProposes` | An agent account may open a request | fail | `ProposerNotApprover` violated |
| `Approvals-WitnessSkipsBudget` | The witnesses check no limit of people; only the Command Center does | fail | `SubjectAsksBounded` violated |

## `DrillRefund.tla`: every drill ended by its salt is refunded

A drill ended by its salt is always taken off the count of the Command Center's one lapsing cut (API Standard 7.4 rules 9.7 and 10.5), so a drill never uses up that cut. It is taken off the cap on cuts from others (rule 11.1) only if no 30 days that hold its date already hold 2 drills taken off it; a later drill stays counted there. A drill is dated by when the device applied its cut, not by its salt Lift, and the refunds are counted by those dates. The counts run on the saved monotonic clock (Warden 6.2 rule 5).

The world: one device and two signers that count, the Command Center's cut key (drills and real cuts) and a cut authority. The attacker holds both keys, sends any cut at any time and ends a drill with its salt within its day whenever it likes. A cut beyond either count is refused and changes nothing.

Properties:

- `DrillsNeverCostARealCut` (API-7.4.9.7, API-7.4.10.5, W-6.2.5): a real cut of the Command Center is refused only if it would be refused with every drill its salt ended taken away, while the drills keep to their schedule (at most 2 in any 30 days). So drill, drill, real never refuses the real cut.
- `FlickerBounded` (API-7.4.9.7, API-7.4.11.1, W-6.2.5): cuts from others obeyed, drills included, in any day or any 30 days stay within the cap plus the 2 refunded drills.
- `OneLapsingCut` (API-7.4.10.5): at most one cut from the Command Center's key in any 30 days, other than drills its salt ended.
- `RefundsBounded` (API-7.4.9.7, API-7.4.11.1): no 30 days, by drill date, ever hold more than 2 drills taken off the cap.

Bounds: `Design` has windows of 1 and 2 ticks (24 hours and 30 days) with caps of 3 and 4, 2 refunds in a 30-day window, real time 0 to 2 ticks, up to 7 cuts. `LongDay` has a day of 2 ticks and 30 days of 4, caps of 1 and 2, 2 refunds, real time 0 to 4 ticks, up to 4 cuts, so a drill's salt Lift can come a tick after its drill.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `DrillRefund-Design` | Every drill off the lapsing count; off the cap unless 30 days that hold its date hold 2 refunds | pass | all properties hold: 17,407 distinct states |
| `DrillRefund-OneRefundADay` | A drill is taken off both counts only if no drill was in the last 24 hours | fail | `DrillsNeverCostARealCut` violated: drill, drill, real in one day, and the real cut is refused |
| `DrillRefund-RefundAllFromCap` | Every drill is taken off the device cap | fail | `RefundsBounded` violated: 3 refunds in 30 days |
| `DrillRefund-LongDay` | As `Design`, with a day longer than a tick | pass | all properties hold: 1,181 distinct states |
| `DrillRefund-LongDay-RefundAtSalt` | A refund is dated by the drill's salt Lift, not by the drill | fail | `RefundsBounded` violated: dated by their salts, 3 refunds fall in 30 days by drill date |
| `DrillRefund-LongDay-OneRefundADay` | As `OneRefundADay`, with the longer day | fail | `DrillsNeverCostARealCut` violated |
| `DrillRefund-LongDay-RefundAllFromCap` | As `RefundAllFromCap`, with the longer day | fail | `RefundsBounded` violated |
| `DrillRefund-LongDay-CountAtSalt` | The refunds are counted in the 30 days ending at the salt Lift, not by the drill's date | fail | `RefundsBounded` violated: a drill salted a tick late shares 30 days with 2 refunds, one already out of the 30 days ending at its salt |

## `SafetyLift.tla`: a safety cut needs two parties to lift

A cut may carry `safety: true`: the owner sets it when they cut because they suspect tampering, a fault or danger. The system's own cuts on a detected tamper or fault, the Warden's own cuts and every Command Center tripwire carry it whatever the message says; their rows of the who-lifts table already need two parties and a cooling-off (`LiftThreshold.tla`), so this model takes the owner's cuts. A Lift of an owner's safety cut needs the owner and a second party (a second owner credential or a person at the Command Center), each signing what they see, and acts one hour after the second approval. On a product with one enrolled person and no Command Center person, the owner alone lifts it after 24 hours. Every ordinary owner cut keeps its one-step lift, and `safety` never makes a cut harder to place (API Standard 7.4 rules 13 and 13.1; Warden 6.3 rule 5).

The attacker has persuaded every person: any party approves any Lift at any time, any number of times.

Properties:

- `SafetyTwoParties` (API-7.4.13, API-7.4.13.1, W-6.3.5): no safety cut is lifted with fewer than two parties, the owner among them, except by the owner alone on a single-person product.
- `SafetyHoldKept` (API-7.4.13.1, API-7.4.14, W-6.3.5): a safety cut is lifted only an hour after the second party's approval, or 24 hours after the owner's on a single-person product.
- `OrdinaryOneStep` (API-7.4.13.1): an ordinary owner cut is lifted the moment the owner's Lift arrives.
- `EveryCutLiftable` (API-7.4.13, API-7.4.13.1), liveness: when those who may lift a cut approve, it is lifted.

Bounds: one ordinary owner cut and two safety cuts, a hold of 1 tick and a single-person hold of 2.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `SafetyLift-Design` | Two parties and the hour; a second owner and a Command Center person enrolled; `LiveSpec` | pass | all properties hold: 8,427 distinct states |
| `SafetyLift-DesignSingle` | A single-person product: the owner alone after 24 hours; `LiveSpec` | pass | all properties hold: 108 distinct states |
| `SafetyLift-OwnerAlone` | The owner alone lifts a safety cut at once, like an ordinary cut | fail | `SafetyTwoParties` violated |
| `SafetyLift-HoldFromFirst` | The hour counted from the first approval | fail | `SafetyHoldKept` violated: the second approval comes an hour after the first, and the cut is lifted at once |
| `SafetyLift-SameTwice` | Approvals are counted, not parties | fail | `SafetyTwoParties` violated: the owner approves twice |
| `SafetyLift-SinglePathAlways` | The owner alone after 24 hours on any product | fail | `SafetyTwoParties` violated: a product with a second owner is lifted by one |
| `SafetyLift-SafetyForAll` | Every owner cut lifted as a safety cut | fail | `OrdinaryOneStep` violated: the owner loses the one-step lift of an ordinary cut |

## `Scratch.tla`: nothing carries over a cut or a chosen lapse, on any path

Two runs of one device side by side, as in `Persistence.tla`: one gets drills, the other real Command Center cuts of the same category, and every other event is the same in both. The brain writes to its store and to a temporary path; both are inside the epoch-bound store. A cut raises the cut epoch. A lapse quarantines the store. The store is erased (the scratch epoch rises) when the next lease carries `fresh`, which the Command Center sets after a lapse it chose (a hold, the end of a policy, a stop of leasing), and when any lapse lasts more than an hour on the saved monotonic clock; after a lost link shorter than that, the next lease releases the store. The drill's salt Lift and the real cut's Lift come at the same time, drawn from one distribution, and both are held for the cooling-off (API Standard 7.4 rules 3, 9.7, 23 and 24; Warden 8 rule 4; Command Center 12 rule 7).

Properties:

- `NoCarryOver` (API-7.4.24, API-7.4.3, W-8.4): nothing the brain wrote, on any path, before a cut or a lapse the Command Center chose can be read after it.
- `SameViewAfterLift` (API-7.4.9.7, API-7.4.23, CC-12.7): the brain's view is the same in the drill run and the real-cut run, before the Lift and after it.
- `BlipCostsNothing` (API-7.4.24): a lapse the Command Center did not choose, shorter than an hour, costs the brain nothing.

Here the Command Center sets `fresh` as the rule says. One that does not keeps the AI's notes over its own stop, which gives the AI nothing that a compromised Command Center could not give it anyway.

Bounds: cut epochs up to 2, 2 writes, 3 lapses, a lapse erases after 1 tick, a cooling-off of 1 tick.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Scratch-Design` | `fresh`, the hour, both paths in the store, held drill Lifts | pass | all properties hold: 76,484 distinct states |
| `Scratch-KeepOverChosenLapse` | The device ignores `fresh` | fail | `NoCarryOver` violated: written, a chosen stop, a new lease, and the old item is readable |
| `Scratch-TmpOutsideStore` | The temporary path is outside the store | fail | `NoCarryOver` violated: an item on the temporary path survives a cut |
| `Scratch-QuickDrillLift` | The drill's salt Lift acts at once | fail | `SameViewAfterLift` violated: the brain is back sooner after a drill |
| `Scratch-EraseEveryLapse` | Every lapse erases the store, a lost link too | fail | `BlipCostsNothing` violated |

## `Release.tla`: installed means logged

A Warden installs a firmware image only with the inclusion of its `release` entry under a fresh witnessed head, and only 24 hours after that head; an image the root signed as urgent, after 1 hour (Command Center 6.5 rules 1 and 2; Warden 15 rule 6). So every image a Warden runs was public for a day before, and anyone watching the release feed could see it.

The world: one Warden and two images, one of them urgent. The maker's release key is the attacker: it writes a release entry for any image when it likes, since being in the log is the point. Honest witnesses cosign the log as it is when they sign, dated with that time; the dishonest witnesses are below quorum. The host and the Core offer any image any number of times with any head and any proof (one no quorum signed, one without the entry, an old one), say "verified" about any of them, show the Warden newer heads, and keep the Warden off for a while, so its counter stops. The Warden checks the proof with its own pinned witness keys and its own trusted time, and counts the wait on that time.

Properties:

- `InstalledMeansLogged` (CC-6.5.1, CC-6.5.2, W-15.6): every installed image has a release entry in a head a quorum signed, no older than one hour on the Warden's trusted time when the Warden took it.
- `InstalledAfterWait` (CC-6.5.2, W-15.6): every installed image was installed at least 24 hours (1 hour if urgent) of real time after that head.

Bounds: real time 0 to 4 ticks (a tick is an hour, and 24 hours stand for 3 ticks), freshness 1 tick, the urgent wait 1 tick.

| Configuration | What it checks | Expected | Result |
|---|---|---|---|
| `Release-Design` | The Warden's own check of quorum, inclusion, freshness and the wait | pass | all properties hold: 513,184 distinct states |
| `Release-CoreDecides` | The Warden takes the Core's verdict on a proof | fail | `InstalledMeansLogged` violated: an image with no release entry is installed |
| `Release-StaleOk` | The Warden takes a proof under any witnessed head, however old | fail | `InstalledMeansLogged` violated: a head older than an hour on the floor counts |
| `Release-NoWait` | The Warden installs as soon as the proof checks | fail | `InstalledAfterWait` violated: the image runs before anyone could see its release |
| `Release-UrgentForAll` | Every image waits only the urgent hour | fail | `InstalledAfterWait` violated: an image the root did not sign as urgent installs after an hour |

## Rules the models rely on

The models take these rules of the standard as given:

- **A cut ends the running lease.** A lease must name the current cut epoch, so after a Lift the brain needs a new lease that names the new epoch (API Standard 7.4 rules 3.2 and 9.3; `KillSwitch-NoEpoch` shows why).
- **Timers survive restarts.** The provisional 24 hours and the device's waits are counted on the monotonic clock, and the Warden stores each cut's age and keeps it across restarts. A stored monotonic time is never compared with a new boot's clock.
- **The no-root wide cut.** The key holders' keys are pinned in the device and the Warden, and the device counts the waits of the who-lifts table from when it recorded the cut.
- **Witnessed heads carry real time.** `Warden.tla` takes the `at` of a witnessed head as real time; `Lift.tla` shows the honest witnesses keep it within their tolerance.

## What the models do not cover

- **They check the protocol, not the code.** That the Rust Core, heartd, the Warden and the Command Center follow these rules is a separate step: tests, the vectors, and trace validation (`trace/`).
- **The worlds are small**, as the bounds above say. Larger bounds need a larger machine (more disk for TLC's state files, more cores); they run there with the same files. Among them: `Lift.tla` with 2 restore objects and logs of 5 entries, `Limits.tla` with 5 cut IDs.
- Each model takes the others' parts as given: `KillSwitch.tla` takes a valid wide-cut Lift as given when the root has approved (`Lift.tla` shows when it is valid), one lease key, facts that match, and one ID per cut (`CutIds.tla` checks IDs per signer); `Warden.tla` takes its cut set from `KillSwitch.tla`; `Lift.tla` takes the cut's limits from `Limits.tla` and `Authority.tla`.
- Signatures are assumed unforgeable except where a model lets the host forge them (`Warden.tla`), and nonces never repeat. The root and its ceremony (FROST, DKG) sign only rightful restores, except for their dates (`Lift.tla`) and a short wait.
- In `Lift.tla` only cut 1 can be vetoed, a veto comes before the lift in the log (a confirmation of a lifted cut is an ordinary cut), and the root reads the veto epoch honestly. A restore's `notAfter` is not modelled (`Warden.tla` checks a certificate's end on the trusted time). The Command Center can withhold a veto from the log; then no witness sees it, and the properties speak only of witnessed vetoes.
- In `Limits.tla` confirmations, suspension and the witnesses' copy of the limits are not modelled, and every cut is one signer's wide cut (`Authority.tla` covers device-scoped authority cuts and the count of devices, in one window, with no lifts); in `CutIds.tla` the limit of 4,096 seen IDs per signer is not modelled; in `Scope.tla` owner, fleet, profile, maker and device scopes, `revoke-model` and `revoke-use`, and model versions are not (they follow the same rule as models and uses). Certificates' scopes, `answerCertificate`, broadcasts' `notAfter`, the heartbeat output, the Command Center's own tripwires and its auto-lift of `offline-ended`, `memory-full`, and a logged cut that arrives after its provisional copy lapsed in `KillSwitch.tla` are not modelled.

- In `DeviceCap.tla` the monotonic clock is real time (a device that is off counts no time, so its windows only grow longer), and a Part 8 profile's lower caps are not modelled; `DrillRefund.tla` has the drill's refund. In `FleetCap.tla` the 365-day windows, the issuance limit, alarms, cohorts and broadcasts (weight 100) are not modelled, and the census is taken as true (the Command Center's word). In `Rollout.tla` the Command Center writes halts when it likes; the automatic halt's count of owners is not modelled. In `LiftThreshold.tla` the limit of 16 held Lifts, the tripwire and no-root rows, and the lapse of Command Center cuts are not modelled. In `Persistence.tla` only the `sealed` store is modelled, and the key derivation is taken as injective on its inputs. In `DeadMan.tla` the device's own check of the policy's dates on its trusted time is not modelled.
- In `WardenProof.tla` the floor is kept across restarts (`Warden.tla` checks that), one cut and one Lift are modelled, and `policyProof` and the proofs of steps follow the same check and are not modelled apart. In `Registry.tla` all cuts lie in one window and the 365-day sums are not modelled; the Merkle path is taken as sound. In `Relay.tla` the failure window is fixed per hour, and replays of genuine messages, which verify, are left to the devices' seen IDs (`CutIds.tla`). In `Approvals.tla` each action needs one approval, the pause after a refusal (24, 48, 96 hours) is not modelled, and WebAuthn is a signature over the challenge; asks made off the log are not counted, since no action can cite them. In `DrillRefund.tla` the drill's salt Lift comes within its day; the 365-day cap is not modelled. In `SafetyLift.tla` the enrolment of a second owner credential does not change during the run. In `Scratch.tla` models and restarts are left to `Persistence.tla`. In `Release.tla` the urgent signature, the release key's certificate and the monitor's `release-review` are taken as given, and the floor is kept across restarts (`Warden.tla` checks that).

## Running

Needs Java 11 or later and `tla2tools.jar` from the TLA+ releases (https://github.com/tlaplus/tlaplus/releases).
The results above come from release v1.7.4 (TLC 2.19, 2,274,532 bytes, SHA-256
`936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`) and OpenJDK 11, with 2 workers:

```sh
curl -fLO https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar
sha256sum tla2tools.jar                           # 936a2620...
TLA2TOOLS=$PWD/tla2tools.jar ./check.sh           # every configuration
TLA2TOOLS=$PWD/tla2tools.jar ./check.sh Lift-     # only those whose name has "Lift-"
python3 trace/check_trace.py trace/pass.json      # the trace checker
```

Each line starts with `ok` when the configuration gave its expected result (pass or fail), with the distinct-state count.
A line starting with `WRONG` means it did not, and the script exits with 1.
For a configuration that passes, the count does not depend on the machine.
For one that fails, it is the states explored when TLC found the counterexample; it changes a little from run to run with 2 workers.
The full output of the last complete run is kept in `results/check-<UTC date>.txt`.
TLC's state files go to a temporary folder (`METADIR`, default `$TMPDIR` or `/tmp`), which is deleted after each run; the largest runs need about 150 MB there. On a machine short of disk, a RAM-backed folder works (`METADIR=/dev/shm`).
The whole run takes about an hour on a 2-core machine (68 minutes in the last run, with other work on the machine); `Lift-Quorum` alone takes about 21, and every other configuration a few minutes at most.
