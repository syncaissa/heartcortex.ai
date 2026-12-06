#!/bin/sh
# Checks every configuration and says whether each gave the expected result.
# "pass" means TLC found no error; "fail" means TLC found the counterexample we expect (a mutation: one rule switched off).
# Usage: TLA2TOOLS=/path/to/tla2tools.jar ./check.sh [filter]
#   filter: only run configurations whose name contains it (e.g. ./check.sh Lift-)
# TLC's state directory goes to a temporary folder (METADIR, default mktemp -d) and is deleted after
# each run; trace files TLC may write here (*_TTrace_*) are deleted too.
set -u
J="${TLA2TOOLS:?set TLA2TOOLS to the path of tla2tools.jar}"
WORKERS="${WORKERS:-2}"
ONLY="${1:-}"
cd "$(dirname "$0")"
fail=0
run() {   # module config expect(pass|fail)
  case "$2" in *"$ONLY"*) ;; *) return ;; esac
  d=$(mktemp -d "${METADIR:-${TMPDIR:-/tmp}}/tlc.XXXXXX")
  out=$(java -XX:+UseParallelGC -Djava.io.tmpdir="$d" -cp "$J" tlc2.TLC -workers "$WORKERS" -checkpoint 0 \
        -deadlock -metadir "$d/states" -config "$2.cfg" "$1.tla" 2>&1)
  rm -rf "$d"; rm -f ./*_TTrace_*
  if echo "$out" | grep -q "No error has been found"; then got=pass
  elif echo "$out" | grep -qE "is violated|Temporal properties were violated"; then got=fail
  else got=error; fi
  n=$(echo "$out" | grep -E "distinct states found" | tail -1 | sed -E 's/.* ([0-9,]+) distinct states found.*/\1/')
  why=$(echo "$out" | grep -E "Invariant .* is violated|Temporal properties were violated" | head -1 | sed 's/^Error: //')
  [ "$got" = pass ] && why="all properties hold"
  if [ "$got" = "$3" ]; then echo "ok    $2: $why ($n distinct states)"
  else echo "WRONG $2: expected $3, got $got ($why)"; echo "$out" | grep -E "Error|error" | head -5; fail=1; fi
}
# The device and its Warden: the design must PASS, every mutation must FAIL
run KillSwitch KillSwitch-DesignA pass
run KillSwitch KillSwitch-DesignB pass
run KillSwitch KillSwitch-DesignC pass
run KillSwitch KillSwitch-DesignD pass
run KillSwitch KillSwitch-NoEpoch fail
run KillSwitch KillSwitch-NoNonce fail
run KillSwitch KillSwitch-LiftNoRootSig fail
run KillSwitch KillSwitch-NoWait fail
run KillSwitch KillSwitch-LeaseRemovesCut fail
run KillSwitch KillSwitch-LeaseClearsOwn fail
run KillSwitch KillSwitch-NoPersist fail
run KillSwitch KillSwitch-ProofWithoutRoot fail
# Cut IDs per signer
run CutIds CutIds-Design pass
run CutIds CutIds-SharedIds fail
run CutIds CutIds-NoDuplicateCheck fail
# The Warden's own judgement: pins, nonce, time floor; remote input never tampers
run Warden Warden-Design pass
run Warden Warden-ForgeriesTamper fail
run Warden Warden-ErrorsTamper fail
run Warden Warden-TrustCorePins fail
run Warden Warden-CertOnSignedTime fail
run Warden Warden-FloorInRAM fail
# The limits on one signer's wide cuts
run Limits Limits-Design pass
run Limits Limits-SkipRecheck fail
run Limits Limits-UpgradeSetsLogged fail
# Every authority cut counts as wide, whatever its scope; limits count devices
run Authority Authority-Design pass
run Authority Authority-DeviceScopeExempt fail
run Authority Authority-LogSkipsDeviceCuts fail
run Authority Authority-KeepHard fail
# Scoped cuts and the system's facts
run Scope Scope-Design pass
run Scope Scope-EmptyFactsCover fail
run Scope Scope-FactsFromLease fail
# A deleted or rolled-back state
run Rollback Rollback-Design pass
run Rollback Rollback-LiftByCC fail
run Rollback Rollback-NoGeneration fail
# The Lift of a wide cut (log, witnesses, root): the designs must PASS, every mutation must FAIL
run Lift Lift-Design pass
run Lift Lift-TwoCuts pass
run Lift Lift-Quorum pass
run Lift Lift-Clocks pass
run Lift Lift-WitnessTrustsNotBefore pass
run Lift Lift-DeviceTrustsWitnesses pass
run Lift Lift-Live pass
run Lift Lift-Backdated fail
run Lift Lift-PeerHeadOneSignature fail
run Lift Lift-SplitView fail
run Lift Lift-Stateless fail
run Lift Lift-DishonestMajority fail
run Lift Lift-NoRootSig fail
run Lift Lift-NoWait fail
run Lift Lift-VetoOnDeviceOnly fail
# The cap on cuts from others on each device, and one cut outside the log per device
run DeviceCap DeviceCap-Design pass
run DeviceCap DeviceCap-PerSigner fail
run DeviceCap DeviceCap-RingInRAM fail
run DeviceCap DeviceCap-WallClock fail
run DeviceCap DeviceCap-CountsOwner fail
run DeviceCap DeviceCap-UnloggedPerSigner fail
# The Command Center's group caps, and every attempt charged to its key, with probation
run FleetCap FleetCap-Design pass
run FleetCap FleetCap-PerKey fail
run FleetCap FleetCap-FixedWindow fail
run FleetCap FleetCap-CensusNow fail
run FleetCap FleetCap-CheckThenLog fail
run FleetCap FleetCap-ChargeNamedKey fail
run FleetCap FleetCap-NoProbation fail
# Broad cuts arrive in steps, with halts and resumes
run Rollout Rollout-Design pass
run Rollout Rollout-DeviceSkipsProof fail
run Rollout Rollout-WaitFromEntry fail
run Rollout Rollout-WitnessIgnoresHalt fail
run Rollout Rollout-ResumeUnsigned fail
# A lift is harder than a cut: two parties and a cooling-off
run LiftThreshold LiftThreshold-Design pass
run LiftThreshold LiftThreshold-DesignB pass
run LiftThreshold LiftThreshold-OneKey fail
run LiftThreshold LiftThreshold-CoolFromCut fail
run LiftThreshold LiftThreshold-HeldDoneOnRestart fail
run LiftThreshold LiftThreshold-ConfirmedRetract fail
# Drills look like cuts; nothing the AI wrote survives a cut (two runs side by side)
run Persistence Persistence-Design pass
run Persistence Persistence-DrillFlag fail
run Persistence Persistence-KeyPerBoot fail
run Persistence Persistence-NoModelInKey fail
# A person approves the lease policy, and it ends
run DeadMan DeadMan-Design pass
run DeadMan DeadMan-RenewalRefreshes fail
run DeadMan DeadMan-ExtendOneKey fail
# the Warden checks a fresh, stapled log proof itself
run WardenProof WardenProof-Design pass
run WardenProof WardenProof-StaleOk fail
run WardenProof WardenProof-CoreDecides fail
run WardenProof WardenProof-NoLiftLog fail
run WardenProof WardenProof-StaleRefuses fail
# every drill ended by its salt is refunded; drills stay bounded by the device cap
run DrillRefund DrillRefund-Design pass
run DrillRefund DrillRefund-OneRefundADay fail
run DrillRefund DrillRefund-RefundAllFromCap fail
run DrillRefund DrillRefund-LongDay pass
run DrillRefund DrillRefund-LongDay-RefundAtSalt fail
run DrillRefund DrillRefund-LongDay-OneRefundADay fail
run DrillRefund DrillRefund-LongDay-RefundAllFromCap fail
run DrillRefund DrillRefund-LongDay-CountAtSalt fail
# a safety cut needs two parties to lift; ordinary owner cuts keep the one step
run SafetyLift SafetyLift-Design pass
run SafetyLift SafetyLift-DesignSingle pass
run SafetyLift SafetyLift-OwnerAlone fail
run SafetyLift SafetyLift-HoldFromFirst fail
run SafetyLift SafetyLift-SameTwice fail
run SafetyLift SafetyLift-SinglePathAlways fail
run SafetyLift SafetyLift-SafetyForAll fail
# people sign what they see, a person proposes, and the witnesses hold the people's limits
run Approvals Approvals-Design pass
run Approvals Approvals-RandomChallenge fail
run Approvals Approvals-DailyCapOnly fail
run Approvals Approvals-AgentProposes fail
run Approvals Approvals-WitnessSkipsBudget fail
# the census and each cut's reach in the log, checked by the witnesses, across Command Centers
run Registry Registry-Design pass
run Registry Registry-CensusByCC fail
run Registry Registry-PerCCSalt fail
run Registry Registry-NoReachProof fail
# relays verify once before they fan out; forgeries are counted per source, never per key
run Relay Relay-Design pass
run Relay Relay-FanOutFirst fail
run Relay Relay-ChargeNamedKey fail
run Relay Relay-NoDeviceLimit fail
# the scratch store over cuts, chosen lapses and drills; every writable path; held drill Lifts
run Scratch Scratch-Design pass
run Scratch Scratch-KeepOverChosenLapse fail
run Scratch Scratch-TmpOutsideStore fail
run Scratch Scratch-QuickDrillLift fail
run Scratch Scratch-EraseEveryLapse fail
# a Warden installs only a release that is in the log, a day after a fresh witnessed head
run Release Release-Design pass
run Release Release-CoreDecides fail
run Release Release-StaleOk fail
run Release Release-NoWait fail
run Release Release-UrgentForAll fail
exit $fail
