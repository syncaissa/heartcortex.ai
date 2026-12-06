-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Judge
/-!
# The Core's side of the switch (`heart-core/src/brain.rs`)

What the Core adds around the judge: its configuration (the facts, the
pins, the longest lease, the Warden a lease must name), the lease it holds,
the renewal nonces, the monotonic clock, and the entry points the vector
runner calls: `brain_signal_applied`, `brain_own_cut`, `brain_lift_at`,
`brain_lease_judged`, `brain_consult`, `brain_reply` (revocations),
`brain_witness_certificates`, `brain_judge_rotation`, `brain_clock`,
`brain_switch_state` and `brain_switch_load`.

The parts of the Core that do not touch the switch's state (records,
Trials, Actions, the Warden device) are left out; a system without a
Warden device is modelled, as in the vectors.
-/
namespace HeartProofs.Switch

/-- The Core's configuration, as far as the switch reads it. -/
structure Device where
  /-- `card.brain` (with `commandCenter`). -/
  brain : JVal
  facts : Facts
  /-- `physical()`: a capability with `physical: true`. -/
  physical : Bool
  /-- `restore_needs_owner()`. -/
  restoreNeedsOwner : Bool
  /-- `max_lease_ms()`. -/
  maxLeaseMs : Nat
  /-- `lease_warden()`. -/
  warden : Option String
  deriving Inhabited

/-- The Device of a Card (`card.system`, `card.labels`, `card.profiles`,
`card.brain`) and its capabilities' `physical`. -/
def Device.ofCard (card : JVal) (physical : Bool) : Device :=
  let brain := card.get "brain"
  let rno := physical || ((brain.get "restoreNeedsOwner").asBool?.getD false)
  let cls := ((brain.get "class").asStr?).getD "KS-0"
  let ceiling := if physical || cls == "KS-2" || cls == "KS-3" then 300 else 3600
  let named := (brain.path ["warden", "key"]).asStr?
  { brain, facts := Facts.fromCard card, physical, restoreNeedsOwner := rno,
    maxLeaseMs := min (((brain.get "maxLeaseSec").asU64?).getD 300) ceiling * 1000,
    warden := if cls != "KS-0" || named.isSome then some (named.getD "") else none }

/-- The lease held (`Lease`), on the monotonic clock. -/
structure Lease where
  id : String
  models : List JVal
  uses : List String
  received : Nat
  ends : Nat
  deriving Inhabited

/-- The Core's switch state: the saved cut set and the live part. -/
structure Core where
  cuts : CutSet := {}
  nonces : List (String × Nat) := []
  usedNonces : List String := []
  lease : Option Lease := none
  mono : Nat := 0
  deriving Inhabited

/-- `accept_lease` (rules 3.5 and 24): a lease with `policy` sets
`policySeen` for good, a proven policy is kept by its ID, and `fresh` raises
the scratch epoch (the store is erased, with no cut recorded). -/
def CutSet.acceptLease (cuts : CutSet) (judged : CutSet.LeaseOk) : CutSet :=
  let cuts := if judged.policy then { cuts with policySeen := true } else cuts
  let cuts := match judged.proven with
    | some id => { cuts with policyProven := some id, policyProofSeen := true }
    | none => cuts
  { cuts with scratchEpoch := cuts.scratchEpoch + (if judged.fresh then 1 else 0), lapseMs := none }

namespace Core

/-- `brain_pins` with `with_revoked`: the revoked serials, and the witness
certificates taken from renewal replies. -/
def pins (d : Device) (c : Core) : Pins :=
  let p := { Pins.fromBrain d.brain d.restoreNeedsOwner with physical := d.physical }
  { p with root := p.root.map fun r =>
      { r with revoked := c.cuts.revoked, jobs := c.cuts.keyJobs,
               witnessCerts := c.cuts.witnessCerts.foldl (fun acc w =>
                 if acc.any (fun h => h.path ["certificate", "serial"] == w.path ["certificate", "serial"]) then acc
                 else acc ++ [w]) r.witnessCerts } }

/-- `trusted_wall`: the wall clock when synchronised and not before 2020. -/
def trustedWall (now : Nat) : Nat := if now < 1600000000000 then 0 else now

/-- `advance_clocks` with a host monotonic clock: revoked serials whose
certificate ended are dropped. -/
def advance (c : Core) (now : Nat) : Core := { c with cuts := c.cuts.dropEndedRevocations (trustedWall now) }

/-- `brain_clock`: the monotonic clock moves by `step`: the cut clock, and a
lapse of the lease longer than an hour raises the scratch epoch (rule 24,
`lapse_clock`; the two touch different members, so their order is free). -/
def clock (c : Core) (step : Nat) : Core :=
  let sinceEnd := c.lease.map fun l => (c.mono : Int) - l.ends
  { c with mono := c.mono + step, cuts := (c.cuts.elapse step).1.lapseClock sinceEnd step LAPSE_ERASE_MS }

def leaseLive (c : Core) : Bool := c.lease.any fun l => c.mono ≥ l.received && c.mono < l.ends

/-- `brain_state`: `leased` or `brainless` (no auto mode here). -/
def state (c : Core) : String :=
  let allCut := c.lease.any fun l =>
    l.models.all (fun m => c.cuts.modelCut (m.get "id").text (m.get "version").text) || l.uses.all c.cuts.useCut
  if c.cuts.full || allCut then "brainless" else if c.leaseLive then "leased" else "brainless"

/-- `brain_uses`. -/
def uses (c : Core) : List String :=
  match c.state, c.lease with
  | "leased", some l => l.uses.filter (!c.cuts.useCut ·)
  | _, _ => []

/-- `go_brainless`: the lease ends. -/
def brainless (c : Core) : Core := { c with lease := none }

/-- `brain_signal_applied`: a Cut. -/
def signalApplied (cr : Crypto) (d : Device) (c : Core) (body : JVal) (now : Nat) : Except Refusal Applied × Core :=
  let c := c.advance now
  match c.cuts.applyCut cr (c.pins d) d.facts body (trustedWall now) with
  | (.error r, _) => (.error r, if r.forgery then { c with cuts := c.cuts.countForgery "cut" } else c)
  | (.ok a, cuts) =>
    let c := { c with cuts }
    let c := match a with
      | .drill => c.brainless
      | .cut e => if e.kind == "brain-off" || c.uses.isEmpty || c.state == "brainless" then c.brainless else c
      | _ => c
    (.ok a, c)

/-- `brain_own_cut`: the system's own cut; an applied one ends the lease held. -/
def ownCut (d : Device) (c : Core) (id why : String) : Except Refusal Applied × Core :=
  match c.cuts.ownCut id why d.facts.id with
  | .ok (.cut e, cuts) => (.ok (.cut e), { c with cuts }.brainless)
  | .ok (a, cuts) => (.ok a, { c with cuts })
  | .error e => (.error e, c)

/-- The (key, job) of the certificate an accepted Lift carried (rule 16): the
lift key's for `lift`, an authority's retraction's for `cut`. -/
def liftJobs (pins : Pins) (body : JVal) : List (String × String) :=
  match pins.root, (body.path ["certificate", "certificate", "key"]).asStr? with
  | some _, some k =>
    let by_ := body.path ["lift", "by"]
    if by_.isText "command-center" then [(canonicalKey k, "lift")]
    else if by_.isText "cut-authority" then
      [(canonicalKey k, ((body.path ["certificate", "certificate", "for"]).items.headD (.str "cut")).text)]
    else []
  | _, _ => []

/-- `brain_lift_at`: a Lift; `ok "lifted"`, `ok "held"` (complete, in its
cooling-off of an hour on the saved monotonic clock, rule 13.1; the held
Lift of its cut has the seconds left) or `ok "pending"`. -/
def liftAt (cr : Crypto) (d : Device) (c : Core) (body : JVal) (ownerApproved : Bool) (now : Nat) : Except Refusal String × Core :=
  let c := c.advance now
  let pins := c.pins d
  match (c.cuts.checkLift cr pins d.facts body ownerApproved (trustedWall now)).run0 with
  | (.error r, _) => (.error r, if r.forgery then { c with cuts := c.cuts.countForgery "lift" } else c)
  | (.ok (.needsOwner _), _) => (.ok "pending", c)
  | (.ok (.cooling _), head) => (.ok "held", { c with cuts := (c.cuts.commitJobs (liftJobs pins body)).raiseFloor head })
  | (.ok (.hold cut wait), head) =>
    match c.cuts.hold cut body d.facts.id wait with
    | .ok (_, cuts) => (.ok "held", { c with cuts := (cuts.commitJobs (liftJobs pins body)).raiseFloor head })
    | .error (r, cuts) => (.error r, { c with cuts })
  | (.ok (.lifts cut), head) =>
    match c.cuts.lift cut body d.facts.id with
    | .ok cuts => (.ok "lifted", { c with cuts := (cuts.commitJobs (liftJobs pins body)).raiseFloor head })
    | .error (r, cuts) => (.error r, { c with cuts })

/-- `brain_lease_inner`'s checks after `check_lease`: the answer key under a
root, the nonce, the cut epoch, local models. Returns the nonce's place. -/
def leaseChecks (cr : Crypto) (d : Device) (c : Core) (body : JVal) (now : Nat) : JM (CutSet.LeaseOk × Option Nat) := do
  let lease := body.get "lease"
  let wall := trustedWall now
  let pins := c.pins d
  let refused (why : String) : Refusal := ⟨403, "signature-invalid", why, false⟩
  let judged ← c.cuts.checkLease cr pins d.facts body wall d.maxLeaseMs d.warden
  let issued := ((lease.get "issuedAt").asStr? >>= parseRfc3339).getD 0
  if let (some root, some ac) := (pins.root, body.field? "answerCertificate") then
    let root := { root with jobs := root.jobs ++ (judged.certKey.map (·, "lease")).toList }
    let cert ← certify cr root ac "answer" issued (c.cuts.trusted wall) c.cuts.revoked d.facts
    if pins.answer.isEmpty || !sameKey cert.key pins.answer then
      throw (refused "the certified answer key is not the pinned Command Center's")
    if !((lease.get "scope").asStr?.any fun s => cert.scopes.any (fun x => scopeWithin s x)) then
      throw (refused "the answer key's certificate does not cover this lease's scope")
  let nonce := (lease.get "nonce").text
  let fresh := c.nonces.findIdx? (fun (n, at_) => n == nonce && c.mono - at_ ≤ NONCE_MAX_AGE_MS)
  if c.usedNonces.contains nonce then throw (refused "the lease's nonce was used before")
  if fresh.isNone then throw (refused "the lease does not answer a current renewal (nonce)")
  if (lease.get "cutEpoch").asU64? != some c.cuts.epoch then throw (refused "the lease was signed for an earlier cut epoch")
  if (lease.get "models").items.any (fun m => (m.get "local").isTrue && !(m.get "sha256").isStr) then
    throw (refused "a local model in the lease has no file hash")
  return (judged, fresh)

/-- `brain_lease_judged`: a Lease. A refused lease changes nothing but the
forgery count. -/
def leaseJudged (cr : Crypto) (d : Device) (c : Core) (body : JVal) (now : Nat) : Except Refusal Unit × Core :=
  let c := c.advance now
  match (leaseChecks cr d c body now).run0 with
  | (.error r, _) => (.error r, if r.forgery then { c with cuts := c.cuts.countForgery "lease" } else c)
  | (.ok (judged, fresh), head) =>
    let lease := body.get "lease"
    let nonce := (lease.get "nonce").text
    let nonces := match fresh with
      | some i => c.nonces.eraseIdx i
      | none => c.nonces
    let used := (if c.usedNonces.length ≥ 64 then c.usedNonces.drop 1 else c.usedNonces) ++ [nonce]
    let held : Lease := { id := judged.id, models := (lease.get "models").items, uses := (lease.get "uses").strings,
                          received := c.mono, ends := c.mono + judged.durationMs }
    let answer := match (c.pins d).root, (body.path ["answerCertificate", "certificate", "key"]).asStr? with
      | some _, some k => [(canonicalKey k, "answer")]
      | _, _ => []
    let cuts := c.cuts.commitJobs ((judged.certKey.map (·, "lease")).toList ++ answer)
    let cuts := cuts.acceptLease judged
    (.ok (), { c with nonces := nonces, usedNonces := used, cuts := cuts.raiseFloor head, lease := some held })

/-- `brain_consult` (rule 7): the lease time left. -/
def consult (c : Core) (model : JVal) (use_ : String) : Except Refusal Nat :=
  let no (why : String) : Except Refusal Nat := .error (conflict why)
  let wellFormed := (model.asObj?.any fun m => m.all fun (k, _) => ["id", "version", "sha256", "local"].contains k) &&
    ((model.get "id").asStr?.any fun s => !s.isEmpty && blen s ≤ 200) &&
    ((model.get "version").asStr?.any fun s => !s.isEmpty && blen s ≤ 100)
  if !wellFormed || !USES.contains use_ then .error (malformed "A consultation names a model {id, version} and a use") else
  match c.lease with
  | none => no "No lease"
  | some l =>
    if c.mono < l.received || c.mono ≥ l.ends then no "The lease ran out on the monotonic clock"
    else if !l.models.any (fun m => m.get "id" == model.get "id" && m.get "version" == model.get "version") then
      no "The lease does not name that model"
    else if !l.uses.contains use_ then no "The lease does not name that use"
    else if c.cuts.modelCut (model.get "id").text (model.get "version").text || c.cuts.useCut use_ then
      no "A cut covers that model or use"
    else .ok (l.ends - c.mono)

/-- `brain_reply` with `revocations` only. -/
def reply (cr : Crypto) (d : Device) (c : Core) (revocations : JVal) (now : Nat) : Core :=
  let c := c.advance now
  { c with cuts := (c.cuts.revocations cr (c.pins d) revocations).1 }

/-- `brain_witness_certificates`: the ones taken. -/
def witnessCertificates (cr : Crypto) (d : Device) (c : Core) (certs : JVal) : List JVal × Core :=
  match (c.pins d).root with
  | none => ([], c)
  | some root =>
    match (root.takeWitnessCertificates cr certs).run0 with
    | (.ok (_, taken), head) =>
      let cuts := c.cuts.raiseFloor head
      let cuts := if taken.isEmpty then cuts
        else { cuts with witnessCerts := cuts.witnessCerts ++ taken, witnessCertsShown := true }
      (taken, { c with cuts })
    | (.error _, head) => ([], { c with cuts := c.cuts.raiseFloor head })

/-- `brain_judge_rotation`. -/
def judgeRotation (cr : Crypto) (d : Device) (c : Core) (pinnedUrl : String) (body : JVal) (lastAt : Nat)
    (ownerPresent : Bool) (now : Nat) : Except Refusal (List Rotated) :=
  let pins := c.pins d
  (Switch.judgeRotation cr (d.brain.path ["commandCenter", "keys"]) pinnedUrl body lastAt ownerPresent pins.root
    (c.cuts.trusted now) c.cuts.revoked d.facts).run0.1

/-- `brain_switch_state`: the canonical state. -/
def switchState (c : Core) : JVal :=
  let v := c.cuts.canonical
  let nonces := ((c.nonces.map fun (n, at_) => (n, c.mono - at_)).filter (·.2 ≤ NONCE_MAX_AGE_MS)).mergeSort
    (fun a b => strLe a.1 b.1 && (a.1 != b.1 || a.2 ≤ b.2))
  let v := v.set "nonces" (.arr (nonces.map fun (n, age) => mkObj [("nonce", .str n), ("ageMs", JVal.ofNat age)]))
  let v := v.set "usedNonces" (.arr ((sortDedup c.usedNonces).map .str))
  v.set "lease" (match c.lease with
    | some l =>
      let models := (l.models.map fun m => ((m.get "id").text, (m.get "version").text)).mergeSort
        (fun a b => strLe a.1 b.1 && (a.1 != b.1 || strLe a.2 b.2))
      mkObj [("id", .str l.id), ("models", .arr (models.map fun (i, v) => mkObj [("id", .str i), ("version", .str v)])),
        ("uses", .arr ((l.uses.mergeSort strLe).map .str)), ("durationMs", JVal.ofNat (l.ends - l.received)),
        ("elapsedMs", JVal.ofNat (c.mono - l.received))]
    | none => .null)

/-- `brain_switch_load`: the state from its canonical form, the nonces and
the lease placed on the monotonic clock by their ages. -/
def switchLoad (c : Core) (state : JVal) : Core :=
  let cuts := { CutSet.fromCanonical state with cap := c.cuts.cap }
  let ages := (state.get "nonces").items.filterMap (fun n => (n.get "ageMs").asU64?)
  let leaseAge := ((state.path ["lease", "elapsedMs"]).asU64?).getD 0
  let mono := max c.mono ((ages ++ [leaseAge]).foldl max 0)
  let nonces := (state.get "nonces").items.map fun n => ((n.get "nonce").text, mono - ((n.get "ageMs").asU64?).getD 0)
  let l := state.get "lease"
  let lease := if l.isObj then
      let received := mono - leaseAge
      let held : Lease := { id := (l.get "id").text, models := (l.get "models").items, uses := (l.get "uses").strings,
                            received := received, ends := received + ((l.get "durationMs").asU64?).getD 0 }
      some held
    else none
  { cuts, nonces, usedNonces := (state.get "usedNonces").strings, lease, mono }

end Core
end HeartProofs.Switch
