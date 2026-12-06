-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Steps
/-!
# The Lifts that the judge accepts, row by row (rule 13)

For each row of the who-may-lift table this file builds a Lift message and
shows that `check_lift` (`CutSet.checkLift`) accepts it for the cut:

* an owner's cut: the owner, present (`ownerApproved`, the Core's checked
  proof of presence); no key needed (`check_owner`);
* the system's own cut, or a Command Center cut: the Command Center's
  pinned lift key, under a root with its logged certificate for `lift`,
  and the owner, present (`check_key`);
* a cut authority's cut under a root, and every wide cut: a restore signed
  by the root (five of nine key holders, FROST), in the public log, then a
  `lift` entry (`check_root`).

The world is given as hypotheses: a signature by the right key, the
certificate, the log's inclusion proofs, and the two times at which the
restore and the lift are logged (strings the standard's time grammar
reads). The judge is A's model, run as it is.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props.Lift
open HeartProofs.Switch
open HeartProofs.Props

/-- A review hash (any 64 lower-case hex digits; rule 13 asks the hash of a
published review for tripwires and tamper). -/
def REVIEW : String := "0000000000000000000000000000000000000000000000000000000000000000"

theorem review_hex : hex64 (.str REVIEW) = true := by decide

/-- The Lift object `{type, id, cut, scope, epoch, by, at, review}`. -/
def liftObj (liftId cut scope : String) (epoch : Nat) (by_ at_ : String) : JVal :=
  .obj [("at", .str at_), ("by", .str by_), ("cut", .str cut), ("epoch", JVal.ofNat epoch),
    ("id", .str liftId), ("review", .str REVIEW), ("scope", .str scope), ("type", .str "lift")]

theorem liftShape_plain (liftId cut scope : String) (epoch : Nat) (by_ at_ : String) (τ : Nat)
    (h1 : isUuid liftId = true) (h2 : isUuid cut = true) (h3 : blen scope ≤ 200) (h4 : scopeValid scope = true)
    (h5 : epoch < 2 ^ 53) (h6 : by_ ∈ ["owner", "command-center", "key-holders", "root", "cut-authority"])
    (h7 : parseRfc3339 at_ = some τ) :
    CutSet.liftShape (.obj [("lift", liftObj liftId cut scope epoch by_ at_)]) = .ok () := by
  have h5' : epoch < 2 ^ 64 := by omega
  simp only [List.mem_cons, List.not_mem_nil, or_false] at h6
  rcases h6 with rfl|rfl|rfl|rfl|rfl <;>
  simp [CutSet.liftShape, liftObj, members, JVal.get, JVal.field?, JVal.asStr?, JVal.asU64?,
    JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, timeOf, h1, h2, h3, h4, h5, h5', h7, JVal.isText,
    numbersOk, numbersOkO, bind, pure, Except.pure, review_hex]

theorem check_owner (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (now : Nat) (e : CutEntry)
    (liftId at_ : String) (τ : Nat)
    (h1 : isUuid liftId = true) (h2 : isUuid e.id = true) (h3 : blen e.scope ≤ 200) (h4 : scopeValid e.scope = true)
    (h5 : e.epoch < 2 ^ 53) (h7 : parseRfc3339 at_ = some τ)
    (hfresh : liftId ∉ st.used) (hfind : st.cuts.find? (fun c => c.id == e.id) = some e)
    (hrole : e.role = "owner") (hsafe : e.safety = false) (hwide : e.wide = false) (hlk : e.liftKey = "")
    (hheld : st.held = []) :
    (CutSet.checkLift cr st pins facts (.obj [("lift", liftObj liftId e.id e.scope e.epoch "owner" at_)]) true now).run0
      = (.ok (.lifts e.id), 0) := by
  have hs := liftShape_plain liftId e.id e.scope e.epoch "owner" at_ τ h1 h2 h3 h4 h5 (by simp) h7
  have h5' : e.epoch < 2 ^ 64 := by omega
  simp only [JM.run0, CutSet.checkLift, CutSet.liftE, hs, hheld]
  simp [CutSet.checkLiftOne, CutSet.coolExempt, liftObj, JVal.get, JVal.field?,
    JVal.asStr?, JVal.asU64?, JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, JVal.text, JVal.isText, hrole, hwide, hlk,
    hfind, hfresh, h5', hsafe]
  rfl

theorem numbersOk_lift (liftId cut scope : String) (epoch : Nat) (by_ at_ : String) (h5 : epoch < 2 ^ 53) :
    numbersOk (liftObj liftId cut scope epoch by_ at_) = true := by
  have h5' : epoch < 2 ^ 64 := by omega
  simp [liftObj, numbersOk, numbersOkO, JVal.ofNat, JNum.ofNat, JNum.isInteger, h5, h5']

/-- A signature by `k` on the Lift's signed bytes counts as `verify_typed`. -/
theorem verifyTyped_lift (cr : Crypto) (k liftId cut scope : String) (epoch : Nat) (by_ at_ sig : String)
    (h5 : epoch < 2 ^ 53)
    (hv : cr.verify k (signedBytes "lift" (liftObj liftId cut scope epoch by_ at_)) sig = true) :
    verifyTyped cr k "lift" (liftObj liftId cut scope epoch by_ at_) sig = true := by
  have hc : typedBytes "lift" (liftObj liftId cut scope epoch by_ at_) =
      some (signedBytes "lift" (liftObj liftId cut scope epoch by_ at_)) := by
    have := numbersOk_lift liftId cut scope epoch by_ at_ h5
    simp only [typedBytes, this]
    simp [TYPES, TYPED, liftObj, JVal.get, JVal.field?, JVal.asStr?]
  simp only [verifyTyped, hc]; exact hv

theorem liftShape_sig (liftId cut scope : String) (epoch : Nat) (by_ at_ sig : String) (τ : Nat)
    (h1 : isUuid liftId = true) (h2 : isUuid cut = true) (h3 : blen scope ≤ 200) (h4 : scopeValid scope = true)
    (h5 : epoch < 2 ^ 53) (h6 : by_ = "command-center") (h7 : parseRfc3339 at_ = some τ)
    (h8 : sigOk (.str sig) = true) (cert : Option JVal) (ll : Option JVal) (hll : ll.all JVal.isObj = true) :
    CutSet.liftShape (.obj ((cert.map (fun c => [("certificate", c)])).getD [] ++
      [("lift", liftObj liftId cut scope epoch by_ at_)] ++ (ll.map (fun l => [("liftLog", l)])).getD [] ++
      [("signature", .str sig)])) = .ok () := by
  have h5' : epoch < 2 ^ 64 := by omega
  subst h6
  cases cert <;> cases ll <;> simp only [Option.all_some, Option.all_none] at hll <;>
  simp [CutSet.liftShape, liftObj, members, JVal.get, JVal.field?, JVal.asStr?, JVal.asU64?,
    JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, timeOf, h1, h2, h3, h4, h5, h5', h7, h8, JVal.isText,
    numbersOk, numbersOkO, bind, pure, Except.pure, review_hex, hll]

/-- The Command Center's pinned lift key, with no root pinned. -/
theorem check_key_noroot (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (now : Nat) (e : CutEntry)
    (liftId at_ sig : String) (τ : Nat)
    (h1 : isUuid liftId = true) (h2 : isUuid e.id = true) (h3 : blen e.scope ≤ 200) (h4 : scopeValid e.scope = true)
    (h5 : e.epoch < 2 ^ 53) (h7 : parseRfc3339 at_ = some τ)
    (hfresh : liftId ∉ st.used) (hfind : st.cuts.find? (fun c => c.id == e.id) = some e)
    (hrole : e.role = "system" ∨ e.role = "command-center") (hwide : e.wide = false) (hlk : e.liftKey = "")
    (hnb : ¬(e.role = "command-center" ∧ e.broad = true ∧ e.trip = false))
    (hage : e.trip = true → WAIT_TRIP_MS ≤ e.ageMs)
    (hroot : pins.root = none) (hlift : pins.lift ≠ "") (h8 : sigOk (.str sig) = true) (hheld : st.held = [])
    (hv : verifyTyped cr pins.lift "lift" (liftObj liftId e.id e.scope e.epoch "command-center" at_) sig = true) :
    (CutSet.checkLift cr st pins facts
      (.obj [("lift", liftObj liftId e.id e.scope e.epoch "command-center" at_), ("signature", .str sig)]) true now).run0
      = (.ok (if CutSet.coolExempt (liftObj liftId e.id e.scope e.epoch "command-center" at_) e = true then .lifts e.id
          else .hold e.id COOLING_MS), 0) := by
  have hs := liftShape_sig liftId e.id e.scope e.epoch "command-center" at_ sig τ h1 h2 h3 h4 h5 rfl h7 h8 none none rfl
  simp only [Option.map_none, Option.getD_none, List.nil_append, List.append_nil, List.cons_append] at hs
  have h5' : e.epoch < 2 ^ 64 := by omega
  have hv' := hv
  simp only [liftObj, JVal.ofNat, JNum.ofNat] at hv'
  have hage' : ¬(e.trip = true ∧ e.ageMs < WAIT_TRIP_MS) := fun ⟨a, b⟩ => by have := hage a; omega
  simp only [JM.run0, CutSet.checkLift, CutSet.liftE, hs, hheld]
  have hnb' : e.role = "command-center" → ¬(e.broad = true ∧ e.trip = false) := fun hr h => hnb ⟨hr, h⟩
  rcases hrole with hr | hr <;> simp only [hr, forall_const, true_implies] at hnb' <;>
  simp [CutSet.checkLiftOne, CutSet.liftE, hage', hnb', liftObj, JVal.get, JVal.field?, CutSet.liftKey, CutSet.liftKeyOf, CutSet.ownerPart,
    JVal.asStr?, JVal.asU64?, JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, JVal.text, JVal.isText, hr, hwide, hlk,
    hfind, hfresh, h5', hroot, hlift, hv', review_hex, WARDEN_OWN, OWNER_ALWAYS, CutSet.coolExempt, HELD_MAX] <;>
  (try split) <;> rfl

mutual
theorem jbeq_refl : (v : JVal) → JVal.beq v v = true
  | .null => rfl
  | .bool b => by simp [JVal.beq]
  | .num n => by simp [JVal.beq, JNum.eqv]
  | .str s => by simp [JVal.beq]
  | .arr xs => by simp only [JVal.beq]; exact jbeqL_refl xs
  | .obj kvs => by simp only [JVal.beq]; exact jbeqO_refl kvs
theorem jbeqL_refl : (l : List JVal) → JVal.beqL l l = true
  | [] => rfl
  | x :: xs => by simp only [JVal.beqL, jbeq_refl x, jbeqL_refl xs, Bool.and_self]
theorem jbeqO_refl : (l : List (String × JVal)) → JVal.beqO l l = true
  | [] => rfl
  | (k, x) :: xs => by simp only [JVal.beqO, jbeq_refl x, jbeqO_refl xs, beq_self_eq_true, Bool.and_self]
end

theorem jval_beq_self (v : JVal) : (v == v) = true := jbeq_refl v

/-- The log entry of a Lift beyond the owner's own (rule 10.6). -/
def keyLiftEntry (cut : String) (l : JVal) : JVal := .obj [("cut", .str cut), ("kind", .str "lift"), ("lift", l)]

/-- Its inclusion `{entry, head, index, path}`. -/
def keyLiftLog (cut : String) (l hh ix pp : JVal) : JVal :=
  .obj [("entry", keyLiftEntry cut l), ("head", hh), ("index", ix), ("path", pp)]

/-- The Command Center's pinned lift key under a root, with its logged
certificate for `lift` (the certificate's check is given: `hcert`), and the
Lift's own entry in the log under a fresh head (`hj`, rule 10.6). -/
theorem check_key_root (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (now : Nat) (e : CutEntry)
    (liftId at_ sig : String) (τ : Nat) (r : RootPins) (cert : JVal) (cc : Certified) (hd : Nat)
    (h1 : isUuid liftId = true) (h2 : isUuid e.id = true) (h3 : blen e.scope ≤ 200) (h4 : scopeValid e.scope = true)
    (h5 : e.epoch < 2 ^ 53) (h7 : parseRfc3339 at_ = some τ)
    (hfresh : liftId ∉ st.used) (hfind : st.cuts.find? (fun c => c.id == e.id) = some e)
    (hrole : e.role = "system" ∨ e.role = "command-center") (hwide : e.wide = false) (hlk : e.liftKey = "")
    (hnb : ¬(e.role = "command-center" ∧ e.broad = true ∧ e.trip = false))
    (hage : e.trip = true → WAIT_TRIP_MS ≤ e.ageMs)
    (hroot : pins.root = some r) (hlift : pins.lift ≠ "") (h8 : sigOk (.str sig) = true) (hheld : st.held = [])
    (hcert : certify cr r cert "lift" τ (st.trusted now) st.revoked facts = (do noteHead hd; pure cc))
    (hck : sameKey cc.key pins.lift = true)
    (hv : verifyTyped cr pins.lift "lift" (liftObj liftId e.id e.scope e.epoch "command-center" at_) sig = true)
    (hh ix pp : JVal) (il zl tl : Nat)
    (hj : judgeInclusion cr r (keyLiftLog e.id (liftObj liftId e.id e.scope e.epoch "command-center" at_) hh ix pp) =
      (do noteHead tl; pure { index := il, size := zl, at_ := tl }))
    (hfr : fresh tl (st.trusted now) = true) :
    ∃ h', (CutSet.checkLift cr st pins facts
      (.obj [("certificate", cert), ("lift", liftObj liftId e.id e.scope e.epoch "command-center" at_),
        ("liftLog", keyLiftLog e.id (liftObj liftId e.id e.scope e.epoch "command-center" at_) hh ix pp),
        ("signature", .str sig)]) true now).run0 = (.ok (if CutSet.coolExempt
          (liftObj liftId e.id e.scope e.epoch "command-center" at_) e = true then .lifts e.id else .hold e.id COOLING_MS), h') := by
  have hs := liftShape_sig liftId e.id e.scope e.epoch "command-center" at_ sig τ h1 h2 h3 h4 h5 rfl h7 h8 (some cert)
    (some (keyLiftLog e.id (liftObj liftId e.id e.scope e.epoch "command-center" at_) hh ix pp)) (by rfl)
  simp only [Option.map_some, Option.getD_some, List.cons_append, List.nil_append] at hs
  have hj' := judgeAlone_of hj
  simp only [keyLiftLog, keyLiftEntry, liftObj, JVal.ofNat, JNum.ofNat] at hj hj'
  have h5' : e.epoch < 2 ^ 64 := by omega
  have hv' := hv
  simp only [liftObj, JVal.ofNat, JNum.ofNat] at hv'
  have hage' : ¬(e.trip = true ∧ e.ageMs < WAIT_TRIP_MS) := fun ⟨a, b⟩ => by have := hage a; omega
  simp only [JM.run0, CutSet.checkLift, CutSet.liftE, hs, hheld]
  have hnb' : e.role = "command-center" → ¬(e.broad = true ∧ e.trip = false) := fun hr h => hnb ⟨hr, h⟩
  rcases hrole with hr | hr <;> simp only [hr, forall_const, true_implies] at hnb' <;>
  simp [CutSet.checkLiftOne, CutSet.liftE, hage', hnb', liftObj, JVal.get, JVal.field?, CutSet.liftKey, CutSet.liftKeyOf, CutSet.ownerPart,
    JVal.asStr?, JVal.asU64?, JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, JVal.text, JVal.isText, hr, hwide, hlk,
    hfind, hfresh, h5', hroot, hlift, hv', review_hex, WARDEN_OWN, OWNER_ALWAYS, timeOf, h7, hcert, hck, noteHead,
    CutSet.coolExempt, HELD_MAX, CutSet.liftLog, hj', hfr, jval_beq_self, keyLiftLog, keyLiftEntry] <;>
  (try split) <;> exact ⟨_, rfl⟩

-- ---------------------------------------------------------------- the root path (rule 14)


/-- The root's restore `{type, id, cut, scope, at, notBefore, notAfter, epoch, review}`. -/
def restoreObj (rid cut scope : String) (epoch : Nat) (at0 at1 : String) : JVal :=
  .obj [("at", .str at0), ("cut", .str cut), ("epoch", JVal.ofNat epoch), ("id", .str rid), ("notAfter", .str at1),
    ("notBefore", .str at1), ("review", .str REVIEW), ("scope", .str scope), ("type", .str "restore")]

/-- The log entry of the restore. -/
def restoreEntry (rid cut scope : String) (epoch : Nat) (at0 at1 rsig : String) : JVal :=
  .obj [("at", .str at0), ("kind", .str "restore"), ("restore", restoreObj rid cut scope epoch at0 at1),
    ("signature", .str rsig)]

/-- The log entry of the lift. -/
def liftEntry (rid cut : String) (at1 : String) : JVal :=
  .obj [("at", .str at1), ("cut", .str cut), ("kind", .str "lift"), ("restore", .str rid)]

/-- The Lift by the root: the restore, its log proof and the lift's. -/
def rootBody (liftId rid cut scope : String) (epoch : Nat) (at0 at1 rsig : String) (rlog llog : JVal) : JVal :=
  .obj [("lift", liftObj liftId cut scope epoch "root" at1),
    ("restore", .obj [("liftLog", llog), ("log", rlog), ("restore", restoreObj rid cut scope epoch at0 at1),
      ("signature", .str rsig)])]

theorem numbersOk_restore (rid cut scope : String) (epoch : Nat) (at0 at1 : String) (h5 : epoch < 2 ^ 53) :
    numbersOk (restoreObj rid cut scope epoch at0 at1) = true := by
  have h5' : epoch < 2 ^ 64 := by omega
  simp [restoreObj, numbersOk, numbersOkO, JVal.ofNat, JNum.ofNat, JNum.isInteger, h5, h5']

theorem verifyTyped_restore (cr : Crypto) (k rid cut scope : String) (epoch : Nat) (at0 at1 sig : String)
    (h5 : epoch < 2 ^ 53)
    (hv : cr.verify k (signedBytes "restore" (restoreObj rid cut scope epoch at0 at1)) sig = true) :
    verifyTyped cr k "restore" (restoreObj rid cut scope epoch at0 at1) sig = true := by
  have hc : typedBytes "restore" (restoreObj rid cut scope epoch at0 at1) =
      some (signedBytes "restore" (restoreObj rid cut scope epoch at0 at1)) := by
    have := numbersOk_restore rid cut scope epoch at0 at1 h5
    simp only [typedBytes, this]
    simp [TYPES, TYPED, restoreObj, JVal.get, JVal.field?, JVal.asStr?]
  simp only [verifyTyped, hc]; exact hv

theorem liftShape_root (liftId rid cut scope : String) (epoch : Nat) (at0 at1 rsig : String) (rlog llog : JVal)
    (τ0 τ1 : Nat)
    (h1 : isUuid liftId = true) (h1' : isUuid rid = true) (h2 : isUuid cut = true) (h3 : blen scope ≤ 200)
    (h4 : scopeValid scope = true) (h5 : epoch < 2 ^ 53) (h6 : parseRfc3339 at0 = some τ0)
    (h7 : parseRfc3339 at1 = some τ1) (h8 : sigOk (.str rsig) = true) :
    CutSet.liftShape (rootBody liftId rid cut scope epoch at0 at1 rsig rlog llog) = .ok () := by
  have h5' : epoch < 2 ^ 64 := by omega
  simp [CutSet.liftShape, rootBody, liftObj, restoreObj, members, JVal.get, JVal.field?, JVal.asStr?, JVal.asU64?,
    JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, timeOf, h1, h1', h2, h3, h4, h5, h5', h6, h7, h8, JVal.isText,
    numbersOk, numbersOkO, bind, pure, Except.pure, review_hex]

set_option maxHeartbeats 4000000 in
/-- A wide cut, lifted through the root (rule 14). -/
theorem check_root (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (now : Nat) (e : CutEntry)
    (liftId rid at0 at1 rsig : String) (τ0 τ1 : Nat) (r : RootPins) (rlog llog : JVal) (i1 z1 i2 z2 : Nat)
    (h1 : isUuid liftId = true) (h1' : isUuid rid = true) (h2 : isUuid e.id = true) (h3 : blen e.scope ≤ 200)
    (h4 : scopeValid e.scope = true) (h5 : e.epoch < 2 ^ 53)
    (h6 : parseRfc3339 at0 = some τ0) (h7 : parseRfc3339 at1 = some τ1) (h8 : sigOk (.str rsig) = true)
    (hwait : τ0 + WAIT_ALL_MS ≤ τ1) (htr : st.trusted now ≤ τ1)
    (hfresh : liftId ∉ st.used) (hrfresh : rid ∉ st.usedRestores)
    (hfind : st.cuts.find? (fun c => c.id == e.id) = some e)
    (hcase : (e.wide = true ∧ e.provisionalLeftMs = none) ∨ (e.role = "authority" ∧ e.wide = false))
    (hroot : pins.root = some r) (hheld : st.held = [])
    (hv : verifyTyped cr r.key "restore" (restoreObj rid e.id e.scope e.epoch at0 at1) rsig = true)
    (hl1 : rlog.field? "entry" = some (restoreEntry rid e.id e.scope e.epoch at0 at1 rsig))
    (hj1 : judgeInclusion cr r rlog = (do noteHead τ0; pure { index := i1, size := z1, at_ := τ0 }))
    (hl2 : llog.field? "entry" = some (liftEntry rid e.id at1))
    (hj2 : judgeInclusion cr r llog = (do noteHead τ1; pure { index := i2, size := z2, at_ := τ1 }))
    (hi1 : e.logIndex.all (· < i1) = true) (hi12 : i1 < i2) (hz : z1 ≠ z2) :
    ∃ h', (CutSet.checkLift cr st pins facts (rootBody liftId rid e.id e.scope e.epoch at0 at1 rsig rlog llog)
      true now).run0 = (.ok (.lifts e.id), h') := by
  have hs := liftShape_root liftId rid e.id e.scope e.epoch at0 at1 rsig rlog llog τ0 τ1 h1 h1' h2 h3 h4 h5 h6 h7 h8
  have h5' : e.epoch < 2 ^ 64 := by omega
  have hv' := hv
  simp only [restoreObj, JVal.ofNat, JNum.ofNat] at hv'
  simp only [restoreEntry, liftEntry, restoreObj, JVal.ofNat, JNum.ofNat] at hl1 hl2
  have hT : ¬(¬st.trusted now = 0 ∧ τ1 < st.trusted now) := by omega
  have hF : fresh τ1 (st.trusted now) = true := by simp [fresh, FRESH_MS]; omega
  have hwa : WAIT_WIDE_MS ≤ WAIT_ALL_MS ∧ ROOT_PATH_MIN_MS ≤ WAIT_ALL_MS := by decide
  have hR : ¬(τ0 + RESTORE_BEFORE_LOG_MS < τ0 ∨ τ0 + RESTORE_AFTER_LOG_MS < τ0) := by omega
  have hI : ¬(i2 ≤ i1 ∨ e.logIndex.any (fun c => decide (i1 ≤ c)) = true) := by
    cases hl : e.logIndex <;> simp_all <;> omega
  simp only [JM.run0, CutSet.checkLift, CutSet.liftE, hs, hheld]
  rcases hcase with ⟨hw, hp0⟩ | ⟨ha, hw⟩
  · simp [hR, hI, CutSet.checkLiftOne, CutSet.rootPath, rootBody, liftObj, restoreObj, JVal.get, JVal.field?.eq_1, JVal.path, hT,
    JVal.asStr?, JVal.asU64?, JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, JVal.text, JVal.isText, hw,
    hfind, hfresh, hrfresh, h5', hroot, hv', review_hex, timeOf, h6, h7, hj1, hj2, hl1, hl2, hp0, noteHead, hz, jval_beq_self,
    CutSet.coolExempt, hF] <;>
    (repeat' split) <;> first | (exfalso; simp only [WAIT_ALL_MS, WAIT_WIDE_MS, ROOT_PATH_MIN_MS] at *; omega) | exact ⟨_, rfl⟩
  · simp [hR, hI, CutSet.checkLiftOne, CutSet.rootPath, rootBody, liftObj, restoreObj, JVal.get, JVal.field?.eq_1, JVal.path, hT,
    JVal.asStr?, JVal.asU64?, JVal.ofNat, JNum.asU64?, JNum.isInteger, JNum.ofNat, JVal.text, JVal.isText, hw, ha, (by omega : ¬ τ1 < τ0),
    hfind, hfresh, hrfresh, h5', hroot, hv', review_hex, timeOf, h6, h7, hj1, hj2, hl1, hl2,  noteHead, hz, jval_beq_self,
    CutSet.coolExempt, hF] <;>
    (repeat' split) <;> first | (exfalso; simp only [WAIT_ALL_MS, WAIT_WIDE_MS, ROOT_PATH_MIN_MS] at *; omega) | exact ⟨_, rfl⟩

end HeartProofs.Props.Lift
