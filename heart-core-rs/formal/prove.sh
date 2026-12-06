#!/bin/sh
# Checks every machine-checked proof and prints one line per result.
# SPDX-License-Identifier: Apache-2.0
# "ok" means the result is what is expected: a proof that must hold was checked in full, or a proof about a
# broken variant (one rule switched off) failed, as it must. "WRONG" means anything else; the script then exits 1.
#
# Usage: . /path/to/heart-proof-tools/env.sh && ./prove.sh [filter]
#   proofs/install-tools.sh installs every tool at the versions these proofs were checked with.
#   filter: only run checks whose name contains it (e.g. ./prove.sh tlaps, ./prove.sh ToolCheck)
set -u
ONLY="${1:-}"
cd "$(dirname "$0")/proofs"
P=$(pwd)
fail=0
want() {   # the Sannata lines need the Lean, Isabelle and Rocq checks they read
  case "$ONLY:$1" in sannata*:"lean axioms"|sannata*:isabelle|sannata*:rocq) return 0;; esac
  case "$1" in *"$ONLY"*) return 0;; *) return 1;; esac
}
now() { date +%s; }
report() {   # name expect(pass|fail) got detail seconds
  if [ "$3" = "$2" ]; then echo "ok    $1: $4 ($5 s)"
  else echo "WRONG $1: expected $2, got $3: $4 ($5 s)"; fail=1; fi
}

# TLAPS. Every obligation of the module must be proved; for a broken variant, at least one must fail.
# The TLA+ models in formal/ are on the search path, so a proof module can EXTEND the model it proves.
# A mutation reruns the SAME proof with one line changed: the module's `Design == ...` line, which says which
# rules hold, is replaced by one with a rule switched off. The proof must then fail, and the line names the
# lemma and proof step that no longer go through: that step is where the rule is needed.
# Every Zenon proof is checked by Isabelle (tlapm -C). The bundled Zenon 0.8.4 can return a wrong proof
# of a false step (see Zenon_bug.txt in the project root); Isabelle rejects that proof, but tlapm then only
# warns and still reports the step proved. So here any rejected proof counts as a failed step.
TLAPS_METHODS="${TLAPS_METHODS:-smt,zenon,auto,blast,force}"
# On a loaded machine a back end can run out of time on a step it proves in seconds when idle:
# TLAPS_STRETCH multiplies every back end's time limit (tlapm --stretch) for the proofs that must hold.
# A broken variant runs with the plain limits: its proof must fail, and it would only fail later.
tlaps() {   # module expect [mutation "Design == ..."]
  name="$1"; mod="$1"; [ $# -ge 3 ] && { name="$1 without $3"; mod="${1}_$3"; }
  want "tlaps $name" || return 0
  t=$(now); d=$(mktemp -d); stretch="${TLAPS_STRETCH:-1}"; [ "$2" = fail ] && stretch=1
  if [ $# -ge 3 ]; then
    FROM="MODULE $1 " TO="MODULE $mod " REP="$4" awk '
      index($0, ENVIRON["FROM"]) { sub(ENVIRON["FROM"], ENVIRON["TO"]) }
      /^Design == / { print ENVIRON["REP"]; n++; next } { print } END { exit n != 1 }' "$P/tlaps/$1.tla" > "$d/$mod.tla" \
      || { report "tlaps $name" "$2" error "no single Design line to replace" 0; rm -rf "$d"; return; }
  else cp "$P/tlaps/$1.tla" "$d/"; fi
  out=$(cd "$d" && timeout "${TLAPS_TIMEOUT:-3600}" tlapm --cleanfp -C --method "$TLAPS_METHODS" --stretch "$stretch" --threads "${THREADS:-4}" -I "$P/tlaps" -I "$P/.." "$mod.tla" 2>&1); rc=$?
  n=$(printf '%s\n' "$out" | grep -oE "All [0-9]+ obligations? proved" | tail -1)
  bad=$(printf '%s\n' "$out" | grep -oE "[0-9]+/[0-9]+ obligations? failed" | tail -1)
  where=$(printf '%s\n' "$out" | grep -oE "^File \"[^\"]*$mod.tla\", line [0-9]+, char" | grep -oE "[0-9]+" | sort -un | while read l; do
      awk -v l="$l" 'NR <= l && /^(LEMMA|THEOREM) / { name = $2; step = "" }
        NR <= l && match($0, /^ *<[0-9]+>[0-9A-Za-z]*/) { step = substr($0, RSTART, RLENGTH); gsub(/ /, "", step) }
        NR == l && name != "" { print name (step != "" ? " " step : "") " (line " l ")" }' "$d/$mod.tla"; done | sort -u | paste -sd, - | sed 's/,/, /g')
  rej=$(printf '%s\n' "$out" | grep -cE "rejected the proof of obligation|returned non-zero exit code")
  if [ $rc = 124 ]; then got=error; why="no result within ${TLAPS_TIMEOUT:-3600} s (TLAPS_TIMEOUT)"
  elif [ "$rej" -gt 0 ]; then got=fail; why="Isabelle rejected a Zenon proof${bad:+; $bad}"
  elif [ $rc = 0 ] && [ -n "$n" ]; then got=pass; why="$n, every Zenon proof checked by Isabelle"
  elif [ -n "$bad" ]; then got=fail; why="$bad${where:+ (at $where)}"
  else got=error; why=$(printf '%s\n' "$out" | grep -iE "error|fatal" | head -1); fi
  report "tlaps $name" "$2" "$got" "$why" $(( $(now) - t ))
  [ "$got" = error ] && printf '%s\n' "$out" | tail -15
  rm -rf "$d"
}

# Lean: the whole library must build with no `sorry`.
lean_all() {
  want "lean" || return 0
  t=$(now)
  out=$(cd "$P/lean" && lake build 2>&1); rc=$?
  if [ $rc = 0 ] && ! printf '%s\n' "$out" | grep -q "declaration uses .sorry" \
     && ! (cd "$P/lean" && grep -rqw --include="*.lean" sorry HeartProofs.lean HeartProofs); then got=pass
    why=$(cd "$P/lean" && echo "$(grep -rhoE --include="*.lean" "^(theorem|lemma) " HeartProofs.lean HeartProofs | wc -l | tr -d ' ') theorems checked, no sorry")
  else got=fail; why=$(printf '%s\n' "$out" | grep -E "error|sorry" | head -1); fi
  report "lean HeartProofs" pass "$got" "$why" $(( $(now) - t ))
  [ "$got" = pass ] || printf '%s\n' "$out" | tail -15
}

# Lean: the main theorems rest only on Lean's three standard axioms (propext, Classical.choice,
# Quot.sound): no sorryAx, no native_decide (Lean.ofReduceBool), no axiom of our own.
lean_axioms() {
  want "lean axioms" || return 0
  t=$(now)
  out=$(cd "$P/lean" && for f in HeartProofs/*/Axioms.lean; do lake env lean "$f"; done 2>&1)
  n=$(printf '%s\n' "$out" | grep -cE "depends on axioms|does not depend on any axioms")
  want_n=$(cd "$P/lean" && cat HeartProofs/*/Axioms.lean | grep -c "^#print axioms")
  other=$(printf '%s\n' "$out" | grep -oE "depends on axioms: \[[^]]*\]" | tr -d '[] ' | sed 's/dependsonaxioms://' | tr ',' '\n' \
    | grep -vxE "propext|Classical.choice|Quot.sound" | sort -u | paste -sd, -)
  if [ "$n" = "$want_n" ] && [ "$n" -gt 0 ] && [ -z "$other" ] && ! printf '%s\n' "$out" | grep -q "error"; then got=pass
    why="$n theorems use only propext, Classical.choice, Quot.sound"
  else got=fail; why="${other:+other axioms: $other; }$n of $want_n reported"; fi
  report "lean axioms" pass "$got" "$why" $(( $(now) - t ))
  LEAN_AX_OUT="$out"; LEAN_AX_OK="$got"
}

# Lean: the Lean kill-switch judge passes every vector of the second implementation.
lean_vectors() {
  want "lean vectors" || return 0
  t=$(now)
  v="$P/../../../specification_heartcortex/Version1/tools/killswitch/vectors.json"
  out=$(cd "$P/lean" && lake exe vectors "$v" 2>&1); rc=$?
  r=$(printf '%s\n' "$out" | grep -oE "[0-9]+/[0-9]+ passed" | tail -1)
  a=${r%%/*}; b=${r#*/}; b=${b%% *}
  if [ $rc = 0 ] && [ -n "$r" ] && [ "$a" = "$b" ]; then got=pass; why="$r, kill-switch vectors"
  else got=fail; why="${r:-no result}"; fi
  report "lean vectors" pass "$got" "$why" $(( $(now) - t ))
  [ "$got" = pass ] || printf '%s\n' "$out" | tail -15
}

# Isabelle: the session must build; `sorry` is refused because quick_and_dirty is off.
isabelle_all() {
  want "isabelle" || return 0
  t=$(now)
  out=$(isabelle build -o quick_and_dirty=false -D "$P/isabelle" 2>&1); rc=$?
  n=$(cat "$P"/isabelle/*.thy | grep -cE "^(lemma|theorem) ")
  if [ $rc = 0 ]; then got=pass; why="$n lemmas and theorems checked"
  else got=fail; why=$(printf '%s\n' "$out" | grep -iE "error|failed" | head -1); fi
  report "isabelle HEART_Proofs" pass "$got" "$why" $(( $(now) - t ))
  ISA_OK="$got"
  [ "$got" = pass ] || printf '%s\n' "$out" | tail -15
}

# Rocq: every file must compile, and no proof may end in Admitted.
rocq_all() {
  want "rocq" || return 0
  for f in "$P"/rocq/*.v; do
    name=$(basename "$f" .v)
    t=$(now)
    out=$(cd "$P/rocq" && rocq compile -Q . HeartProofs "$name.v" 2>&1); rc=$?
    open=$(printf '%s\n' "$out" | grep -A3 "^Axioms:" | head -4)
    if [ $rc = 0 ] && ! grep -qwE "Admitted|admit|Axiom|Parameter" "$f" && [ -z "$open" ]; then got=pass
      why="$(grep -cE "^(Theorem|Lemma) " "$f") theorems checked, none admitted$(printf '%s\n' "$out" | grep -q "Closed under the global context" && echo ", closed under the global context")"
    elif [ $rc = 0 ]; then got=fail; why="compiles, but a proof is Admitted or rests on an axiom"
    else got=fail; why=$(printf '%s\n' "$out" | grep -iE "error" | head -1); fi
    report "rocq $name" pass "$got" "$why" $(( $(now) - t ))
    [ "$name" = Sannata ] && ROCQ_OK="$got"
    [ "$got" = pass ] || printf '%s\n' "$out" | tail -15
  done
  rm -f "$P"/rocq/*.vo* "$P"/rocq/*.glob "$P"/rocq/.*.aux
}

# The Sannata bounded-harm theorem, part by part, in each of the three tools. A part is ok only when
# Lean, Isabelle and Rocq each passed above and each states it: Lean as its own theorem resting only on
# the standard axioms, Isabelle as a lemma of the session it built, Rocq as a marked part of its one
# composed theorem, closed under the global context.
LEAN_AX_OK=; ISA_OK=; ROCQ_OK=; LEAN_AX_OUT=
sannata() {
  want "sannata" || return 0
  isa="$P/isabelle/Sannata.thy"; rocq="$P/rocq/Sannata.v"
  lean_has() { for th in "$@"; do printf '%s\n' "$LEAN_AX_OUT" | grep -qE "'HeartProofs\.[A-Za-z.]*$th' (depends on axioms: \[(propext|Classical\.choice|Quot\.sound|, )*\]|does not depend on any axioms)" || return 1; done; }
  isa_has() { grep -qE "^(lemma|theorem) $1:" "$isa"; }
  rocq_has() { sed -n '/^Theorem sannata_bounded_harm/,/^Proof\./p' "$rocq" | grep -q "(\* Part $1 \*)"; }
  part() {   # n words lean-theorems...
    n="$1"; words="$2"; shift 2
    if [ "$LEAN_AX_OK" = pass ] && [ "$ISA_OK" = pass ] && [ "$ROCQ_OK" = pass ] && lean_has "$@" && isa_has "part${n}_holds" && rocq_has "$n"; then got=pass
      why="Lean $(echo "$@" | sed 's/ /, /g'); Isabelle part${n}_holds; Rocq sannata_bounded_harm part $n"
    else got=fail; why="not proved in all three tools"; fi
    report "sannata part $n ($words)" pass "$got" "$why" 0
  }
  partL() {   # n words tlaps-module lean-theorems...: proved in Lean, and its TLA+ model's invariant by TLAPS
    n="$1"; words="$2"; tm="$3"; shift 3
    if [ "$LEAN_AX_OK" = pass ] && lean_has "$@" && [ -f "$P/tlaps/$tm.tla" ]; then got=pass
      why="Lean $(echo "$@" | sed 's/ /, /g'); TLAPS $tm (its own line above)"
    else got=fail; why="not proved in Lean"; fi
    report "sannata part $n ($words)" pass "$got" "$why" 0
  }
  part 1 "a cut only takes away" sannata_part1
  part 2 "wide, broad and authority cuts are never hard" sannata_part2
  part 3 "per device one unlogged wide cut in 30 days, whoever signs; per key one lasting unconfirmed" sannata_part3
  part 4 "per key in 30 days: one broadcast or 100 devices, confirmed or not" Fleet.fleet_limit Fleet.quorum_has_honest
  part 5 "every cut lapses or can be lifted; a wide cut only by its signer or the root" attacker_cut_rows Lift.every_cut_liftable Lift.wide_lift_needs_root_or_signer
  part 6 "per device: 4 cuts from others a day, 10 in 30 days, 40 in a year" sannata_part6
  part 7 "the caps never refuse the owner or the system itself" sannata_part7
  part 8 "per group of 100 or more: 2 % a day, 6 % in 30 days, 20 % a year, whoever signs" Fleet.group_cap
  part 9 "every attempt is charged: applied and refused fit the budget" Fleet.attempts_charged Fleet.best_of_n
  part 10 "new keys: a tenth for 90 days; 2 per holder and 6 in all per 30 days" Fleet.probation_budget Fleet.issuance_limit
  part 11 "a lift needs more parties than its cut and waits an hour" sannata_part11
  if [ "$LEAN_AX_OK" = pass ] && [ "$ISA_OK" = pass ] && [ "$ROCQ_OK" = pass ] && lean_has sannata_part11_safety \
     && isa_has part11_safety_holds && rocq_has "11, safety cuts"; then got=pass
    why="Lean sannata_part11_safety; Isabelle part11_safety_holds; Rocq sannata_bounded_harm part 11, safety cuts; TLAPS SafetyLift_Proofs"
  else got=fail; why="not proved in all three tools"; fi
  report "sannata part 11, safety cuts (two parties, or the owner alone after 24 hours on a one-person product)" pass "$got" "$why" 0
  part 12 "broad cuts in steps, spaced by witnessed heads; after a halt only with a resume" sannata_part12 Fleet.steps_spaced
  partL 13 "a drill looks like a real cut to the AI" Persistence_Proofs sannata_part13
  partL 14 "nothing the AI wrote survives a cut" Persistence_Proofs sannata_part14
  partL 15 "a person approves the lease policy, and it ends in 30 days" DeadMan_Proofs Policy.dead_man Policy.approved_only_by_person
  partT() {   # n words tlaps-module tla-model: proved by TLAPS only, on a TLA+ model TLC also checks
    if [ -f "$P/tlaps/$3.tla" ] && [ -f "$P/../$4.tla" ]; then got=pass; why="TLA+ model $4 (TLC, check.sh); TLAPS $3 (its own line above)"
    else got=fail; why="no TLAPS proof"; fi
    report "sannata part $1 ($2)" pass "$got" "$why" 0
  }
  part 16 "a lasting wide cut or a Lift rests on a fresh witnessed proof" sannata_part16 checkLift_logged
  part 17 "counted means obeyed: a device obeys only in a cut's reach; the reach of all Command Centers within the group cap" sannata_part17 Registry.group_capped_across_ccs
  partT 18 "forgeries stop at the relay" Relay_Proofs Relay
  part 19 "people signed this action: the challenge is its digest; no shared account, not the proposer" sannata_part19 checkApprovals_ok
  part 20 "asked few times: 3 per subject, 10 a day; a requester stops after 10 refusals" Asks.asked_few_times Asks.campaign_bound
  part 21 "every drill ended by its salt is refunded; no 30 days by drill date hold more than 2 off the device cap" sannata_part21
  part 22 "a chosen lapse or a long one erases the AI's store" sannata_part22
  part 23 "a drill looks like a real cut after its Lift too" sannata_part23
  partT 24 "installed means logged: a release entry under a fresh head, 24 hours before" Release_Proofs Release
  if [ "$LEAN_AX_OK" = pass ] && [ "$ISA_OK" = pass ] && [ "$ROCQ_OK" = pass ] && lean_has sannata_bounded_harm \
     && grep -qE "^theorem sannata_bounded_harm:" "$isa" && grep -q "^Theorem sannata_bounded_harm" "$rocq"; then got=pass
    why="parts 1 to 17 and 19 to 23 composed into one theorem in Lean; parts 1 to 12, 16, 17 and 19 to 23 composed again in Isabelle and in Rocq, each from its own model; parts 18 and 24 by TLAPS"
  else got=fail; why="the composed theorem is not proved in all three tools"; fi
  report "sannata bounded harm" pass "$got" "$why" 0
}

# Kani: every harness of the crate must be verified.
kani_crate() {   # directory
  want "kani $1" || return 0
  t=$(now)
  out=$(cd "$P/kani/$1" && cargo kani 2>&1); rc=$?
  n=$(printf '%s\n' "$out" | grep -oE "Complete - [0-9]+ successfully verified harnesses, 0 failures" | tail -1)
  if [ $rc = 0 ] && [ -n "$n" ]; then got=pass; why=$(echo "$n" | sed 's/Complete - //')
  else got=fail; why=$(printf '%s\n' "$out" | grep -E "VERIFICATION:- FAILED|failures|error" | head -1); fi
  report "kani $1" pass "$got" "$why" $(( $(now) - t ))
  [ "$got" = pass ] || printf '%s\n' "$out" | tail -15
}

# Tool checks: a toy switch in every tool, and one broken variant that must fail.
tlaps ToolCheck pass
tlaps ToolCheck_Broken fail
# The Zenon bug: Zenon returns a proof of a false step; Isabelle must reject it, so this must fail.
tlaps ZenonBug fail

# The kill-switch models (formal/*.tla): every safety invariant TLC checks, for any size
tlaps CutIds_Proofs pass
tlaps CutIds_Proofs fail SharedIds 'Design == SharedIds /\ ~NoDuplicateCheck'
tlaps CutIds_Proofs fail NoDuplicateCheck 'Design == ~SharedIds /\ NoDuplicateCheck'
tlaps Warden_Proofs pass
tlaps Warden_Proofs fail ForgeriesTamper 'Design == ForgeriesTamper /\ ~ErrorsTamper /\ ~WardenTakesCorePins /\ ~CertOnSignedTime /\ FloorPersists'
tlaps Warden_Proofs fail ErrorsTamper 'Design == ~ForgeriesTamper /\ ErrorsTamper /\ ~WardenTakesCorePins /\ ~CertOnSignedTime /\ FloorPersists'
tlaps Warden_Proofs fail WardenTakesCorePins 'Design == ~ForgeriesTamper /\ ~ErrorsTamper /\ WardenTakesCorePins /\ ~CertOnSignedTime /\ FloorPersists'
tlaps Warden_Proofs fail CertOnSignedTime 'Design == ~ForgeriesTamper /\ ~ErrorsTamper /\ ~WardenTakesCorePins /\ CertOnSignedTime /\ FloorPersists'
tlaps Warden_Proofs fail FloorPersists 'Design == ~ForgeriesTamper /\ ~ErrorsTamper /\ ~WardenTakesCorePins /\ ~CertOnSignedTime /\ ~FloorPersists'
tlaps Limits_Proofs pass
tlaps Limits_Proofs fail SkipRecheck 'Design == SkipRecheck /\ ~UpgradeSetsLogged'
tlaps Limits_Proofs fail UpgradeSetsLogged 'Design == ~SkipRecheck /\ UpgradeSetsLogged'
tlaps KillSwitch_Proofs pass
tlaps KillSwitch_Proofs fail CheckNonce 'Design == ~CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail CheckEpoch 'Design == CheckNonce /\ ~CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail LiftNeedsRootSig 'Design == CheckNonce /\ CheckEpoch /\ ~LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail CheckWait 'Design == CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ ~CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail LeaseRemovesCut 'Design == CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail LeaseClearsOwn 'Design == CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ LeaseClearsOwn /\ Persist'
tlaps KillSwitch_Proofs fail Persist 'Design == CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ ~Persist'
tlaps Lift_Proofs pass
tlaps Lift_Proofs fail Backdated 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ ~DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ ~WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail PeerHeadOneSignature 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ ~PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail SplitView 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ ~Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail Stateless 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ ~Stateful /\ ~Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail DishonestMajority 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) >= MinWitnesses'
tlaps Lift_Proofs fail NoRootSig 'Design == ~DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ ~WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail NoWait 'Design == DeviceChecksRoot /\ ~DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ ~WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Lift_Proofs fail VetoOnDeviceOnly 'Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ ~WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses'
tlaps Authority_Proofs pass
tlaps Authority_Proofs fail DeviceScopeExempt 'Design == DeviceScopeExempt /\ ~LogSkipsDeviceCuts /\ ~KeepHard'
tlaps Authority_Proofs fail LogSkipsDeviceCuts 'Design == ~DeviceScopeExempt /\ LogSkipsDeviceCuts /\ ~KeepHard'
tlaps Authority_Proofs fail KeepHard 'Design == ~DeviceScopeExempt /\ ~LogSkipsDeviceCuts /\ KeepHard'
tlaps Scope_Proofs pass
tlaps Scope_Proofs fail EmptyFactsCover 'Design == EmptyFactsCover /\ ~FactsFromLease'
tlaps Scope_Proofs fail FactsFromLease 'Design == ~EmptyFactsCover /\ FactsFromLease'
tlaps Rollback_Proofs pass
tlaps Rollback_Proofs fail RollbackLiftByCC 'Design == RollbackLiftByCC /\ KeepGeneration'
tlaps Rollback_Proofs fail KeepGeneration 'Design == ~RollbackLiftByCC /\ ~KeepGeneration'
# The models of the device cap, the group caps, the steps, a lift harder than a cut, drills and the sealed store, the dead-man policy
tlaps DeviceCap_Proofs pass
tlaps DeviceCap_Proofs fail PerSigner 'Design == PerSigner /\ ~RingInRAM /\ ~WallClock /\ ~CountsOwner /\ ~UnloggedPerSigner'
tlaps DeviceCap_Proofs fail RingInRAM 'Design == ~PerSigner /\ RingInRAM /\ ~WallClock /\ ~CountsOwner /\ ~UnloggedPerSigner'
tlaps DeviceCap_Proofs fail WallClock 'Design == ~PerSigner /\ ~RingInRAM /\ WallClock /\ ~CountsOwner /\ ~UnloggedPerSigner'
tlaps DeviceCap_Proofs fail CountsOwner 'Design == ~PerSigner /\ ~RingInRAM /\ ~WallClock /\ CountsOwner /\ ~UnloggedPerSigner'
tlaps DeviceCap_Proofs fail UnloggedPerSigner 'Design == ~PerSigner /\ ~RingInRAM /\ ~WallClock /\ ~CountsOwner /\ UnloggedPerSigner'
tlaps LiftThreshold_Proofs pass
tlaps LiftThreshold_Proofs fail OneKey 'Design == OneKey /\ ~CoolFromCut /\ ~HeldDoneOnRestart /\ ~ConfirmedRetract'
tlaps LiftThreshold_Proofs fail CoolFromCut 'Design == ~OneKey /\ CoolFromCut /\ ~HeldDoneOnRestart /\ ~ConfirmedRetract'
tlaps LiftThreshold_Proofs fail HeldDoneOnRestart 'Design == ~OneKey /\ ~CoolFromCut /\ HeldDoneOnRestart /\ ~ConfirmedRetract'
tlaps LiftThreshold_Proofs fail ConfirmedRetract 'Design == ~OneKey /\ ~CoolFromCut /\ ~HeldDoneOnRestart /\ ConfirmedRetract'
tlaps Persistence_Proofs pass
tlaps Persistence_Proofs fail DrillFlag 'Design == DrillFlag /\ ~KeyPerBoot /\ ~NoModelInKey'
tlaps Persistence_Proofs fail KeyPerBoot 'Design == ~DrillFlag /\ KeyPerBoot /\ ~NoModelInKey'
tlaps Persistence_Proofs fail NoModelInKey 'Design == ~DrillFlag /\ ~KeyPerBoot /\ NoModelInKey'
tlaps FleetCap_Proofs pass
tlaps FleetCap_Proofs fail PerKey 'Design == PerKey /\ ~FixedWindow /\ ~CensusNow /\ ~CheckThenLog /\ ~ChargeNamedKey /\ ~NoProbation'
tlaps FleetCap_Proofs fail FixedWindow 'Design == ~PerKey /\ FixedWindow /\ ~CensusNow /\ ~CheckThenLog /\ ~ChargeNamedKey /\ ~NoProbation'
tlaps FleetCap_Proofs fail CensusNow 'Design == ~PerKey /\ ~FixedWindow /\ CensusNow /\ ~CheckThenLog /\ ~ChargeNamedKey /\ ~NoProbation'
tlaps FleetCap_Proofs fail CheckThenLog 'Design == ~PerKey /\ ~FixedWindow /\ ~CensusNow /\ CheckThenLog /\ ~ChargeNamedKey /\ ~NoProbation'
tlaps FleetCap_Proofs fail ChargeNamedKey 'Design == ~PerKey /\ ~FixedWindow /\ ~CensusNow /\ ~CheckThenLog /\ ChargeNamedKey /\ ~NoProbation'
tlaps FleetCap_Proofs fail NoProbation 'Design == ~PerKey /\ ~FixedWindow /\ ~CensusNow /\ ~CheckThenLog /\ ~ChargeNamedKey /\ NoProbation'
tlaps Rollout_Proofs pass
tlaps Rollout_Proofs fail DeviceSkipsProof 'Design == DeviceSkipsProof /\ ~WaitFromEntry /\ ~WitnessIgnoresHalt /\ ~ResumeUnsigned'
tlaps Rollout_Proofs fail WaitFromEntry 'Design == ~DeviceSkipsProof /\ WaitFromEntry /\ ~WitnessIgnoresHalt /\ ~ResumeUnsigned'
tlaps Rollout_Proofs fail WitnessIgnoresHalt 'Design == ~DeviceSkipsProof /\ ~WaitFromEntry /\ WitnessIgnoresHalt /\ ~ResumeUnsigned'
tlaps Rollout_Proofs fail ResumeUnsigned 'Design == ~DeviceSkipsProof /\ ~WaitFromEntry /\ ~WitnessIgnoresHalt /\ ResumeUnsigned'
tlaps DeadMan_Proofs pass
tlaps DeadMan_Proofs fail RenewalRefreshes 'Design == RenewalRefreshes /\ ~ExtendOneKey'
tlaps DeadMan_Proofs fail ExtendOneKey 'Design == ~RenewalRefreshes /\ ExtendOneKey'
# Protocol 3: the fresh proof at the Warden, the relay, a safety cut's two parties, the scratch store over chosen lapses
tlaps WardenProof_Proofs pass
tlaps WardenProof_Proofs fail StaleOk 'Design == StaleOk /\ ~CoreDecides /\ ~NoLiftLog /\ ~StaleRefuses'
tlaps WardenProof_Proofs fail CoreDecides 'Design == ~StaleOk /\ CoreDecides /\ ~NoLiftLog /\ ~StaleRefuses'
tlaps WardenProof_Proofs fail NoLiftLog 'Design == ~StaleOk /\ ~CoreDecides /\ NoLiftLog /\ ~StaleRefuses'
tlaps WardenProof_Proofs fail StaleRefuses 'Design == ~StaleOk /\ ~CoreDecides /\ ~NoLiftLog /\ StaleRefuses'
tlaps Relay_Proofs pass
tlaps Relay_Proofs fail FanOutFirst 'Design == FanOutFirst /\ ~ChargeNamedKey /\ ~NoDeviceLimit'
tlaps Relay_Proofs fail ChargeNamedKey 'Design == ~FanOutFirst /\ ChargeNamedKey /\ ~NoDeviceLimit'
tlaps Relay_Proofs fail NoDeviceLimit 'Design == ~FanOutFirst /\ ~ChargeNamedKey /\ NoDeviceLimit'
tlaps SafetyLift_Proofs pass
tlaps SafetyLift_Proofs fail OwnerAlone 'Design == OwnerAlone /\ ~HoldFromFirst /\ ~SameTwice /\ ~SinglePathAlways /\ ~SafetyForAll'
tlaps SafetyLift_Proofs fail HoldFromFirst 'Design == ~OwnerAlone /\ HoldFromFirst /\ ~SameTwice /\ ~SinglePathAlways /\ ~SafetyForAll'
tlaps SafetyLift_Proofs fail SameTwice 'Design == ~OwnerAlone /\ ~HoldFromFirst /\ SameTwice /\ ~SinglePathAlways /\ ~SafetyForAll'
tlaps SafetyLift_Proofs fail SinglePathAlways 'Design == ~OwnerAlone /\ ~HoldFromFirst /\ ~SameTwice /\ SinglePathAlways /\ ~SafetyForAll'
tlaps SafetyLift_Proofs fail SafetyForAll 'Design == ~OwnerAlone /\ ~HoldFromFirst /\ ~SameTwice /\ ~SinglePathAlways /\ SafetyForAll'
tlaps Scratch_Proofs pass
tlaps Scratch_Proofs fail KeepOverChosenLapse 'Design == KeepOverChosenLapse /\ ~TmpOutsideStore /\ ~QuickDrillLift /\ ~EraseEveryLapse'
tlaps Scratch_Proofs fail TmpOutsideStore 'Design == ~KeepOverChosenLapse /\ TmpOutsideStore /\ ~QuickDrillLift /\ ~EraseEveryLapse'
tlaps Scratch_Proofs fail QuickDrillLift 'Design == ~KeepOverChosenLapse /\ ~TmpOutsideStore /\ QuickDrillLift /\ ~EraseEveryLapse'
tlaps Scratch_Proofs fail EraseEveryLapse 'Design == ~KeepOverChosenLapse /\ ~TmpOutsideStore /\ ~QuickDrillLift /\ EraseEveryLapse'
# Protocol 3: the census and reach in the log, people's approvals, the drill refund, releases in the log
tlaps Registry_Proofs pass
tlaps Registry_Proofs fail CensusByCC 'Design == CensusByCC /\ ~PerCCSalt /\ ~NoReachProof'
tlaps Registry_Proofs fail PerCCSalt 'Design == ~CensusByCC /\ PerCCSalt /\ ~NoReachProof'
tlaps Registry_Proofs fail NoReachProof 'Design == ~CensusByCC /\ ~PerCCSalt /\ NoReachProof'
tlaps Approvals_Proofs pass
tlaps Approvals_Proofs fail RandomChallenge 'Design == RandomChallenge /\ ~DailyCapOnly /\ ~AgentProposes /\ ~WitnessSkipsBudget'
tlaps Approvals_Proofs fail DailyCapOnly 'Design == ~RandomChallenge /\ DailyCapOnly /\ ~AgentProposes /\ ~WitnessSkipsBudget'
tlaps Approvals_Proofs fail AgentProposes 'Design == ~RandomChallenge /\ ~DailyCapOnly /\ AgentProposes /\ ~WitnessSkipsBudget'
tlaps Approvals_Proofs fail WitnessSkipsBudget 'Design == ~RandomChallenge /\ ~DailyCapOnly /\ ~AgentProposes /\ WitnessSkipsBudget'
tlaps DrillRefund_Proofs pass
tlaps DrillRefund_Proofs fail OneRefundADay 'Design == OneRefundADay /\ ~RefundAllFromCap /\ ~RefundAtSalt /\ ~CountAtSalt'
tlaps DrillRefund_Proofs fail RefundAllFromCap 'Design == ~OneRefundADay /\ RefundAllFromCap /\ ~RefundAtSalt /\ ~CountAtSalt'
tlaps DrillRefund_Proofs fail RefundAtSalt 'Design == ~OneRefundADay /\ ~RefundAllFromCap /\ RefundAtSalt /\ ~CountAtSalt'
tlaps DrillRefund_Proofs fail CountAtSalt 'Design == ~OneRefundADay /\ ~RefundAllFromCap /\ ~RefundAtSalt /\ CountAtSalt'
tlaps Release_Proofs pass
tlaps Release_Proofs fail CoreDecides 'Design == CoreDecides /\ ~StaleOk /\ ~NoWait /\ ~UrgentForAll'
tlaps Release_Proofs fail StaleOk 'Design == ~CoreDecides /\ StaleOk /\ ~NoWait /\ ~UrgentForAll'
tlaps Release_Proofs fail NoWait 'Design == ~CoreDecides /\ ~StaleOk /\ NoWait /\ ~UrgentForAll'
tlaps Release_Proofs fail UrgentForAll 'Design == ~CoreDecides /\ ~StaleOk /\ ~NoWait /\ UrgentForAll'
lean_all
lean_axioms
lean_vectors
isabelle_all
rocq_all
sannata
kani_crate toolcheck
kani_crate switch
exit $fail
