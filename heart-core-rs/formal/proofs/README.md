# Machine-checked proofs

The TLA+ models in `formal/` are checked by TLC over every order of events in a small world. The proofs here
hold for every size and every case. Each is checked by a proof assistant whose small kernel is trusted, and
`../prove.sh` checks them all and prints one line per result.

| Folder | Tool | What goes here |
|---|---|---|
| `tlaps/` | TLAPS, the TLA+ Proof System (back ends Zenon, Isabelle, Z3, LS4) | Proofs of the invariants of the kill-switch models in `formal/`, for any number of devices, cuts and signers |
| `lean/` | Lean 4 | An executable model of the switch, the gate and missions; the paper's propositions proved about it |
| `isabelle/` | Isabelle/HOL | A second, independent proof of parts 1 to 12, 16, 17 and 19 to 23 of the Sannata bounded-harm theorem, and of the safety-cut clause of part 11 |
| `rocq/` | Rocq | A third, independent proof of the same parts |
| `kani/` | Kani | Bounded proofs about the Rust code as written (`switch`: the device ring, the bucket, the held Lift, freshness, the drill window, Merkle path lengths, the passkey key dispatch) |

Each folder holds a **tool check** (`ToolCheck`, `toolcheck`): a toy switch with leases and cuts that shows
the tool runs, not a result about HEART. `tlaps/ToolCheck_Broken.tla` is the same toy with one rule broken;
its proof must fail, which shows that `prove.sh` reports a proof that does not go through.

## Running

```sh
sh proofs/install-tools.sh            # once: every tool at its pinned version, each download checked by SHA-256
. ~/heart-proof-tools/env.sh
./prove.sh                            # every proof; ./prove.sh tlaps runs only the TLAPS ones
```

The tools need about 15 GB of disk. A proof that ends in `sorry` (Lean), `Admitted` (Rocq) or uses
`quick_and_dirty` (Isabelle) is refused.

## The Sannata bounded-harm theorem, part by part

`prove.sh` prints one `sannata part N` line per part, naming the tools that prove it. Lean proves every
part on its executable model of the switch (`lean/HeartProofs/Switch/`, which passes every test vector)
and on its models of the log and the lease policy (`Props/Fleet.lean`, `Props/Policy.lean`), and composes
parts 1 to 17 and 19 to 23 into `sannata_bounded_harm` (`Props/SannataAll.lean`, the protocol 3 parts in
`Props/SannataS2.lean`). Isabelle and Rocq prove parts 1 to 12, 16, 17 and 19 to 23 and the safety-cut clause
of part 11 again, each from its own model written from the standard, and compose them. Parts 13 to 15 are
structural (a view that never reads a mark, a key that depends on the epoch, a dated approval) and are
proved in Lean, with their TLA+ models proved by TLAPS (`Persistence_Proofs`, `DeadMan_Proofs`). Parts 18
(the relay) and 24 (installed means logged) are TLA+ models (`Relay.tla`, `Release.tla`) proved by TLAPS.

| Part | What it says | Lean | Isabelle, Rocq | TLAPS |
|---|---|---|---|---|
| 1 | A cut only takes away | `sannata_part1` | yes | `KillSwitch_Proofs` |
| 2 | Wide, broad and authority cuts are never hard | `sannata_part2` | yes | `Authority_Proofs` |
| 3 | Per key: one lasting unconfirmed wide cut, three lasting in 30 days. Per device: one wide cut outside the log in 30 days, whoever signs | `sannata_part3_keys`, `sannata_part3` | yes | `Limits_Proofs`, `DeviceCap_Proofs` |
| 4 | Per key in 30 days: one broadcast or 100 devices | `Fleet.fleet_limit` | yes | `Authority_Proofs` |
| 5 | Every cut lapses or can be lifted; a wide cut only by its signer or the root | `Lift.every_cut_liftable`, `Lift.wide_lift_needs_root_or_signer` | yes | `Lift_Proofs` |
| 6 | Per device: 4 cuts from others a day, 10 in 30 days, 40 in a year, whoever signs | `sannata_part6` | yes | `DeviceCap_Proofs` |
| 7 | The caps never refuse the owner or the system itself | `sannata_part7` | yes | `DeviceCap_Proofs` |
| 8 | Per group of 100 or more: 2 % a day, 6 % in 30 days, 20 % a year | `Fleet.group_cap` | yes | `FleetCap_Proofs` |
| 9 | Every attempt is charged: applied cuts and refused attempts fit the budget | `Fleet.attempts_charged`, `Fleet.best_of_n` | yes | `FleetCap_Proofs` |
| 10 | New keys: a tenth of the budget for 90 days; 2 per holder and 6 in all per 30 days | `Fleet.probation_budget`, `Fleet.issuance_limit` | yes | `FleetCap_Proofs` |
| 11 | A lift is harder than a cut, and waits an hour | `sannata_part11` | yes | `LiftThreshold_Proofs` |
| 12 | Broad cuts arrive in steps spaced by witnessed heads; after a halt only with the signer's resume | `sannata_part12`, `Fleet.steps_spaced` | yes | `Rollout_Proofs` |
| 13 | A drill looks like a real cut to the AI | `sannata_part13` | no | `Persistence_Proofs` |
| 14 | Nothing the AI wrote survives a cut | `sannata_part14` | no | `Persistence_Proofs` |
| 15 | A person approves the lease policy, and it ends in 30 days | `Policy.dead_man`, `Policy.approved_only_by_person` | no | `DeadMan_Proofs` |
| 11, safety cuts | A safety cut is lifted only by two parties, an hour after the second; on a one-person product by the owner alone after 24 hours | `sannata_part11_safety` | yes | `SafetyLift_Proofs` |
| 16 | A lasting wide cut or a held Lift rests on a fresh witnessed proof of its entry, whatever the host passes | `sannata_part16`, `checkLift_logged` | yes | `WardenProof_Proofs` |
| 17 | A device obeys a counted cut only in its reach; the reach of every Command Center stays within the group cap, sized by member entries | `sannata_part17`, `Registry.group_capped_across_ccs` | yes | `Registry_Proofs` |
| 18 | A forgery stops at an honest relay; the honest Command Center is never starved | no | no | `Relay_Proofs` |
| 19 | Each approval is a passkey assertion over the action's digest; no shared account, not the proposer | `sannata_part19`, `checkApprovals_ok` | yes | `Approvals_Proofs` |
| 20 | 3 asks per approver and subject, 10 a day; a requester stops at 10 refusals in 30 days; the campaign bound | `Asks.asked_few_times`, `Asks.campaign_bound` | yes (no campaign bound) | `Approvals_Proofs` |
| 21 | A drill ended by its salt never counts as the lapsing cut, and leaves the device cap unless 30 days that hold its date already hold 2 that left it, each dated by when its cut was applied: no 30 days hold more than 2; on schedule a drill never costs a real cut | `sannata_part21`, `DrillSchedule.refunds_bounded`, `DrillSchedule.drills_never_cost_a_real_cut` | yes | `DrillRefund_Proofs` |
| 22 | A chosen lapse, or one over an hour, erases the AI's store | `sannata_part22` | yes | `Scratch_Proofs` |
| 23 | A drill looks like a real cut after its Lift too | `sannata_part23` | yes | `Scratch_Proofs` |
| 24 | A Warden installs an image only with its release entry under a fresh head, 24 hours (urgent: 1 hour) before | no | no | `Release_Proofs` |

How some parts are stated:

* **Part 8** is stated at each cut or step entry: the reach in the window ending at that entry, the entry
  included, is within the cap of the group's size at that time, the smallest of its counts in the censuses
  of the last 30 days that list it and its count then. A group that shrinks later can leave an old window
  above its new, smaller cap; the caps limit what is added. A group under 100 has no group cap: each
  device's own cap (part 6) covers it.
* **Part 11**: every Lift that removes a cut is on a row with no cooling-off (the owner's own cut by the
  owner, the system's timer and move, the Command Center's broad cut with no root, a drill by its salt),
  or is the root path, which may lift any cut and waits an hour or more (24 or 72 hours for a confirmed
  cut, none for the root key's own cut), or has more parties than the cut has cutters and acts an hour or
  more after it was held. A lapse also ends a provisional cut. In Lean a held Lift names its two parties:
  the Command Center's pinned lift key, or the cut authority's own key on its own cut, and the owner's
  part (present on the device, or a pinned owner key's signature).
* **Part 20**: the requester's limit is checked at each ask (fewer than 10 refusals in the 30 days before
  it), as the witnesses check it; asks made under the limit may all be refused later.
* **Part 21** dates a drill by when the device applied its cut, wherever its salt Lift falls in the drill's
  day, as the Core does (`CutSet::hold` records the cut's age), and counts the refunds by those dates: a
  drill leaves the cap only if no 30 days that hold its date already hold 2 that left it
  (`switch::drill_refund_ok`). `DrillRefund_Proofs` proves `RefundsBounded` (no 30 days, by drill date,
  hold more than the number of refunds), `DrillsNeverCostARealCut`, `FlickerBounded` and `OneLapsingCut`
  for any windows, caps and number of refunds, and in any order of salts; the mutation `CountAtSalt`
  (the refunds counted in the 30 days ending at the salt Lift) fails. Isabelle and Rocq prove on their
  own models that no 30 days hold more than 2 refunds and that while the drills keep to their schedule
  (at most 2 applied in any 30 days) no drill ended by its salt stays counted, so the device counts
  exactly the other cuts. Lean proves the judge's own refund step (`sannata_part21`, with
  `drillRefundOk`, the refunds kept 60 days) and, for any day and 30 days on an abstract model of that
  step, both results (`DrillSchedule.refunds_bounded`, `DrillSchedule.drills_never_cost_a_real_cut`).
* **Parts 11 (safety cuts), 16, 17 and 22** in Lean: part 11's safety clause proves the counting of the
  parties and the holds of 1 and 24 hours on the safety-Lift path; parts 16 and 17 are proved where the
  judge counts a log proof (`logCounts`, `cutLog`, `checkLift`); part 22 on accepting a lease. Isabelle,
  Rocq and TLAPS prove each of them whole on their own models.
* **Part 14** rests on one stated hypothesis, never an axiom: the scratch key's derivation (HMAC-SHA256)
  gives different keys for different cut epochs.

## Kani

`kani/switch` runs on `heart-core` as written (it uses SHA-256 in plain Rust, since Kani cannot run the
CPU's SHA instructions): the ring's window arithmetic cannot overflow and the clock drops exactly the
records whose age reached 365 days; a broad cut's bucket is below 10,000 for every signer key; a held
Lift's timer saturates, its seconds left never pass its hold (the hour, or a one-person safety Lift's 24
hours), and it acts exactly at its hold when its cut's veto epoch is unchanged; the freshness test of a log
proof cannot overflow and takes a head exactly when it is at most an hour older than the trusted time; the
drills ended by their salt keep exactly those younger than 30 days, aged by the step; and a Merkle
inclusion path (a `reach` or a log proof) of the wrong length is always rejected, for every tree of up to
65,536 leaves and every path of up to 17 hashes; and a passkey's key kind (API Standard 7.4 rule 13) never
panics and names Ed25519 exactly for 32 bytes under `alg` -8 or none, P-256 exactly for the 65-byte
uncompressed point under `alg` -7, for every `alg` and key of up to 66 bytes. In the Merkle proof the node hash is replaced by any value
(Kani's stubbing), since whether a path is taken depends only on its length. That a held Lift and the ring
survive a restart is proved in Lean (`Props/RestartSaved.lean`).

## A bug in Zenon, and how these proofs stay safe from it

TLAPS 1.6 ships with the Zenon prover, version 0.8.4. Zenon can return a "proof" of a false step: it drops a
case and cites a fact that does not exist. TLAPS then reports the step proved. The full report is in
`Zenon_bug.txt` at the project root, with a 12-line example and how to report it upstream
(`Zenon_bug_how_to_report.txt`).

We still use Zenon, because it proves many steps the other back ends do not, but no Zenon proof is trusted on its own:

1. `prove.sh` runs `tlapm -C`, so **Isabelle re-checks every proof Zenon writes**. Isabelle rejects Zenon's
   wrong proof.
2. With `-C`, tlapm only prints a warning when Isabelle rejects a proof and still says the step is proved.
   So `prove.sh` reads tlapm's output and counts every "rejected the proof of obligation" as a **failed step**.
   A module passes only if every step is proved and no proof was rejected.
3. The example of the bug is kept as a test, `tlaps/ZenonBug.tla`. `prove.sh` expects it to **fail**: if a
   later Zenon or TLAPS accepted it, or `prove.sh` stopped catching the rejection, the run reports `WRONG`.

4. Isabelle can take hours to re-check a long Zenon proof. Where that happens, the step is written so that
   Zenon is not needed: it is split into smaller steps that the SMT solver proves, or marked `Auto`, which
   hands it to Isabelle's own `auto` method. `Authority_Proofs.tla` and `Rollback_Proofs.tla` use no Zenon
   proof at all.

Every TLAPS result here passed with all four in place.
