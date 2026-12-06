<!-- SPDX-License-Identifier: Apache-2.0 -->
# The switch judge in Lean

An executable Lean 4 model of the device-side kill-switch judge of the HEART
Core: a third implementation beside the Rust Core
(`heart-core/src/switch.rs`, `brain.rs`) and the Python reference
(`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`). It
follows the Rust code function by function, so a theorem about the model is
a theorem about what the code does.

```
lake build                                  # the library, no sorry, no axiom
lake exe vectors <path>/vectors.json        # vectors: 1130/1130 passed (...)
lake exe vectors <path>/vectors.json lease  # only vectors whose name holds "lease"
```

## How it is built

* **Crypto is a parameter.** Every function that checks a signature takes a
  `Crypto` (`verify : key → bytes → signature → Bool`, the Rust
  `verify_raw`, and `verifyPasskey`, the Rust `verify_passkey`). Theorems
  hold for any `verify` and `verifyPasskey`; one that needs unforgeability
  states it as a hypothesis. The runner uses `ed25519Crypto` (strict
  Ed25519, as `ed25519-dalek` `verify_strict` plus the weak-key refusal; for
  passkeys also ECDSA P-256 with a strict DER signature, `P256.lean`).
* **Typed state, JSON messages.** The saved state (`CutSet`, `CutEntry`,
  `WideItem`, `Core`) is typed. Messages stay JSON values, as the Rust reads
  `serde_json::Value`; a Cut's signal is read into a typed `Signal` after its
  shape is checked. A refused message never changes the state: the
  functions return the new state only on success, except the two changes the
  standard asks for (a forgery is counted; a smaller store records
  `memory-full`).
* **Heads.** The newest witnessed head counted while judging (the Rust
  `Cell` in `RootPins`) is the state of the `JM` monad
  (`ExceptT Refusal (StateM Nat)`); an accepted message raises the time floor
  to it.
* **Total.** No `partial`, no `sorry`, no `axiom`; loops run over ranges,
  lists or a fuel bound by the input's size.

## Lean ↔ Rust

| Lean | Rust |
|---|---|
| `Json.lean`: `JVal`, `JNum`, `parseJson` | `serde_json::Value`, `serde_json::from_str` (numbers kept exact) |
| `Jcs.lean`: `jcs`, `Jcs.number`, `Jcs.toDouble`, `Jcs.es6` | `jcs::to_string`, `jcs::number` (doubles exact, ECMAScript form) |
| `Codec.lean`: `unb64`, `b64url`, `hex`, `unhex32`, `keyOk`, `sigOk`, `sameKey`, `canonicalKey`, `hex64`, `isUuid` | `switch::unb64`, `core_impl::b64url`, `hex`, `unhex32`, `key_ok`, `sig_ok`, `same_key`, `canonical_key`, `hex64`, `is_uuid` |
| `parseRfc3339Ns`, `parseRfc3339`, `timeOf`, `rfc3339`, `rfc3339Ms`, `civilFromDays` | `time::parse_rfc3339_ns`, `parse_rfc3339`, `switch::time_of`, `time::rfc3339`, `switch::rfc3339_ms`, `time::civil_from_days` |
| `systemIdOk`, `scopeValid`, `broad`, `scopeWithin`, `USES` | `system_id_ok`, `scope_valid`, `broad`, `scope_within`, `brain::USES` |
| `Sha.lean`: `sha256`, `sha512` | `sha2` crate |
| `Ed25519.lean`: `Ed25519.verify`, `decompress`, `smallOrder` | `VerifyingKey::from_bytes`, `is_weak`, `verify_strict` (ed25519-dalek 2) |
| `P256.lean`: `P256.verify`, `point`, `derSignature` | `VerifyingKey::from_sec1_bytes`, `Signature::from_der`, `verify` (p256 0.13) |
| `Merkle.lean`: `leafHash`, `nodeHash`, `treeHash`, `largestPowerBelow`, `rootFromPath` | `leaf_hash`, `node_hash`, `tree_hash`, `largest_power_below`, `root_from_path` |
| `Log.lean`: `signedBytes`, `typedBytes`, `verifyTyped`, `numbersOk`, `TYPES`, `TYPED` | `signed_bytes`, `typed_bytes`, `verify_typed`, `numbers_ok`, `TYPES`, `TYPED` |
| `Refusal`, `refuse`, `malformed`, `denied`, `forgery`, `conflict` | `Refusal`, `refuse`, `malformed`, `denied`, `forged`, `conflict` |
| `members`, `modelOk`, `usesOk`, `strictJson` | `members`, `model_ok`, `uses_ok`, `strict_json` (+ `duplicate_keys`) |
| `RootPins`, `quorum`, `RootPins.witnessCertified`, `RootPins.newerWitnessCertificate`, `RootPins.takeWitnessCertificates` | `RootPins`, `quorum`, `witness_certified`, `newer_witness_certificate`, `take_witness_certificates` |
| `Authority`, `Pins`, `Pins.fromBrain`, `Pins.ownerKeys`, `Pins.pinned` | `Authority`, `Pins`, `from_brain`, `owner_keys`, `pinned` |
| `Facts`, `Facts.fromCard`, `Facts.modelAllowed`, `scopeMatches` | `Facts`, `from_card`, `model_allowed`, `scope_matches` |
| `headShape`, `judgeHead`, `judgeInclusion`, `Included` | `head_shape`, `judge_head`, `judge_inclusion`, `Included` |
| `certify`, `Certified`, `certificateWindow` | `certify`, `Certified`, `certificate_window` |
| `rotationShape`, `checkRotation`, `judgeRotation`, `Rotated` | `rotation_shape`, `check_rotation`, `judge_rotation`, `Rotated` |
| `Judge.lean`: `CutEntry`, `WideItem`, `CutSet`, `Applied`, `LiftCheck` | `CutEntry`, `WideItem`, `CutSet`, `Applied`, `LiftCheck` |
| `rememberBounded`, `CutSet.remember`, `CutSet.applied` | `remember_bounded`, `CutSet::remember`, `CutSet::applied` |
| `CutSet.full`, `modelCut`, `useCut`, `trusted`, `raiseFloor` | `full`, `model_cut`, `use_cut`, `trusted`, `raise_floor` |
| `CutSet.systemCut`, `systemCutEntry`, `ownCut` | `system_cut`, `own_cut` |
| `CutSet.elapse`, `ageCut` | `elapse` (the monotonic clock step) |
| `CutSet.revocations`, `dropEndedRevocations` | `revocations`, `drop_ended_revocations` |
| `Src`, `Signer`, `cutSigners`, `Signal`, `cutShape` | `Src`, `Signer`, `cut_signers`, `cut_shape` |
| `CutSet.applyCut`, `applyCutInner`, `cutCategory`, `overLimits`, `logged`, `confirm` | `apply_cut`, `apply_cut_inner` (category at "hard becomes controlled"), `over_limits`, `logged`, `confirm` |
| `liftShape`, `checkLift`, `checkLiftOne`, `liftKey`, `liftKeyOf`, `retraction`, `rootPath`, `reviewNames`, `ownerPart` | `lift_shape`, `check_lift`, `check_lift_one`, `lift_key`, `lift_key_of`, `retraction`, `root_path`, `review_names`, `owner_part` |
| `CutSet.lift`, `countForgery`, `movedFrom` | `CutSet::lift`, `count_forgery`, `moved_from` |
| `checkLease`, `LeaseOk` | `check_lease`, `LeaseOk` |
| `RingItem`, `HeldLift` (`waitMs`, `drill`), `CutSet.capRing`, `unloggedSlot`, `held`, `drills`, `drillRefunds`, `scratchEpoch`, `policyProven`, `policyProofSeen`, `lapseMs`, `policySeen`, `keyJobs` | `RingItem`, `HeldLift`, the counting fields of `CutSet` (rules 3.5, 9.7, 11, 11.1, 13.1, 13.2, 16, 24) |
| `elapse0`, `actHeld`, `capsClock`, `elapse`, `lapseClock` | `elapse_all` (the ring, the slot, the drills of 30 days and their refunds of 60, held Lifts acting after their hold), `lapse_clock` |
| `overDeviceCap`, `caps`, `countedBy`, `recordApplied` | `over_device_cap`, `caps`, the ring and slot updates of `apply_cut_inner` |
| `pickSigner`, `applyCutAs` | the two halves of `apply_cut_inner` (the signer, then the rules) |
| `bucket`, `stepBuckets`, `rolloutStep`, `provenStep`, `loggedAt` | `bucket`, `STEP_BUCKETS`, `proven_step`, `logged_at` (rule 9.8) |
| `drillMark`, `drillLift`, `drillRefundOk`, `coolExempt`, `hold`, `liftPrep` | `drill_mark`, `drill_lift`, `drill_refund_ok`, the exempt rows of `check_lift`, `hold` (with the drill refund) |
| `fresh`, `reachLeaf`, `reachOk`, `provenRollout`, `logCounts`, `cutLog`, `liftLog`, `judgeAlone` | `fresh`, `reach_leaf`, `reach_ok`, `proven_step`, `log_counts`, the log of `apply_cut_inner`, `lift_log`; `judgeAlone` runs a judgement on its own, as the Rust's `newest_head` cell does |
| `safetyLift`, `safetyHold` | `safety_lift` (its count of parties in `safetyHold`) |
| `validateAction`, `actionDigest`, `actionDisplay`, `approvalAction`, `verifyApproval`, `checkApprovals`, `Person` | `validate_action`, `action_digest`, `action_display`, `approval_action`, `verify_approval`, `check_approvals`, `Person` |
| `policyProof`, `digestHex`, `CutSet.acceptLease` | `policy_proof`, `digest_hex`, `accept_lease` |
| `relayVerify`, `relay`, `Relayed` | `relay_verify`, `relay`, `Relayed` |
| `certifyFor`, `oneKeyOneJob`, `commitJobs` | `certify_for`, `one_key_one_job`, `commit_jobs` (rule 16) |
| `canonical`, `fromCanonical` | `canonical`, `from_canonical` |
| `Core.lean`: `Device.ofCard` | `Core::brain_pins`, `brain_facts`, `physical`, `restore_needs_owner`, `max_lease_ms`, `lease_warden` |
| `Core.pins`, `trustedWall`, `advance`, `clock` | `brain_pins` + `with_revoked`, `trusted_wall`, `advance_clocks`, `brain_clock` + `cut_clock` |
| `Core.state`, `uses`, `leaseLive`, `brainless` | `brain_state`, `brain_uses`, `lease_live`, `go_brainless` |
| `Core.signalApplied`, `ownCut`, `liftAt` | `brain_signal_applied`, `brain_own_cut`, `brain_lift_at` |
| `Core.leaseJudged`, `leaseChecks` | `brain_lease_judged`, `brain_lease_inner` |
| `Core.consult`, `reply`, `witnessCertificates`, `judgeRotation` | `brain_consult`, `brain_reply` (revocations), `brain_witness_certificates`, `brain_judge_rotation` |
| `Core.switchState`, `switchLoad` | `brain_switch_state`, `brain_switch_load` |
| `Vectors.lean`: `run`, `switchVector`, `device`, `card`, `expand`, `check`, `main` | `tests/vectors.rs`: `run`, `switch_vector`, `device`, `expand`, the comparison in `every_vector_agrees_with_the_core` |

## What the model leaves out, and what it adds

Left out, because no switch state depends on it in a system without a Warden
device: records, Trials, Actions, auto mode, the Warden device, the pending
Lifts list, the Command Center a system is moving to (`cc_next`) and the
overlap of rotated keys (the retries with `brain_pins_next` and
`brain_pins_old`), the KS-0 profile check for local models, and the
platform's `clock.synced` report (the runner gives `now` as 0 when the
clock is not synchronised, as `vectors.rs` does).

Added: an optional smaller store (`Capacity`, rule 9.4: `memory-full`, the
replay window, `idAgeMs`). The Rust Core keeps the standard's store and its
runner counts the 15 vectors with `capacity` without running them; this
model runs them with the checks of the reference implementation. With
`cap = none` every function is the Rust one.
