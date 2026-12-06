-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Steps
/-!
# A restart: the canonical state saved and loaded again

`restart c` (Steps.lean) is `brain_switch_load` of `brain_switch_state c`
into a new Core. This file shows what a restart keeps of each cut and each
30-day limit record: every cut of the new state is `cutBack e` for a cut
`e` of the old one, and back (`restart_cuts`), where `cutBack` reads back
what `canonical` writes; the same for the limit records (`restart_wide`).
The field lemmas say which fields come back unchanged.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

-- ---------------------------------------------------------------- objects

theorem str_beq (a b : String) : (a == b) = decide (a = b) := by
  by_cases h : a = b <;> simp [h]

theorem field_objInsert (acc : List (String × JVal)) (k k' : String) (v : JVal) :
    (JVal.obj (objInsert acc k v)).field? k' = if k' = k then some v else (JVal.obj acc).field? k' := by
  induction acc with
  | nil => by_cases h : k' = k <;> simp [objInsert, JVal.field?, List.find?, str_beq, h, Ne.symm]
  | cons hd rest ih =>
    obtain ⟨k0, v0⟩ := hd
    simp only [JVal.field?, str_beq] at ih ⊢
    unfold objInsert
    by_cases h1 : k = k0
    · subst h1; by_cases h : k' = k
      · subst h; simp [List.find?, str_beq]
      · simp [List.find?, str_beq, h, Ne.symm h]
    · by_cases h2 : decide (k < k0) = true
      · by_cases h : k' = k
        · subst h; simp [List.find?, str_beq, h1, h2]
        · simp [List.find?, str_beq, h1, h2, h, Ne.symm h]
      · by_cases h : k' = k0
        · subst h; simp [List.find?, str_beq, h1, h2, Ne.symm h1]
        · simp only [h1, h2, ite_false, Bool.false_eq_true, List.find?, str_beq, decide_eq_true_eq]
          by_cases h3 : k0 = k' 
          · exact absurd h3.symm h
          · simp [h3, ih]

theorem field_mkObj_foldl (kvs acc : List (String × JVal)) (k : String) :
    (JVal.obj (kvs.foldl (fun acc (kv : String × JVal) => objInsert acc kv.1 kv.2) acc)).field? k =
      match (kvs.reverse.find? (·.1 == k)) with
      | some kv => some kv.2
      | none => (JVal.obj acc).field? k := by
  induction kvs generalizing acc with
  | nil => simp
  | cons kv rest ih =>
    simp only [List.foldl_cons, List.reverse_cons, List.find?_append]
    rw [ih]
    cases hf : rest.reverse.find? (·.1 == k) with
    | some x => simp
    | none =>
      simp only [Option.none_or, List.find?_singleton]
      rw [field_objInsert]
      by_cases h : k = kv.1
      · simp [h, str_beq]
      · simp [h, str_beq, Ne.symm h]

/-- A member of `mkObj`: the last pair with that key. -/
theorem field_mkObj (kvs : List (String × JVal)) (k : String) :
    (mkObj kvs).field? k = (kvs.reverse.find? (·.1 == k)).map (·.2) := by
  unfold mkObj
  have := field_mkObj_foldl kvs [] k
  rw [this]
  cases kvs.reverse.find? (·.1 == k) <;> simp [JVal.field?]

theorem get_mkObj (kvs : List (String × JVal)) (k : String) :
    (mkObj kvs).get k = ((kvs.reverse.find? (·.1 == k)).map (·.2)).getD .null := by
  simp [JVal.get, field_mkObj]

theorem field_set (v : JVal) (k k' : String) (x : JVal) (h : k' ≠ k) : (v.set k x).field? k' = v.field? k' := by
  cases v with
  | obj kvs => simp only [JVal.set]; rw [field_objInsert]; simp [h]
  | _ => simp [JVal.set, JVal.field?, List.find?, str_beq, Ne.symm h]

theorem get_set (v : JVal) (k k' : String) (x : JVal) (h : k' ≠ k) : (v.set k x).get k' = v.get k' := by
  simp [JVal.get, field_set v k k' x h]

-- ---------------------------------------------------------------- cuts and limit records

/-- One cut as `canonical` writes it. -/
def cutJson (c : CutEntry) : JVal :=
  let system := c.role == "system"
  mkObj (CutSet.markJ c ++ [("id", .str c.id), ("signerKey", .str (if system then "" else c.key)),
    ("role", .str (if c.trip then "tripwire" else c.role)), ("scope", .str c.scope), ("kind", .str c.kind),
    ("model", CutSet.optJ (fun (i, v) => mkObj [("id", .str i), ("version", .str v)]) c.model),
    ("use", CutSet.optJ JVal.str c.use_), ("category", .str c.category), ("wide", .bool c.wide), ("broad", .bool c.broad),
    ("provisional", .bool c.provisionalLeftMs.isSome), ("provisionalLeftMs", JVal.ofNat (c.provisionalLeftMs.getD 0)),
    ("limitProvisional", .bool c.limitProvisional), ("logIndex", CutSet.optJ JVal.ofNat c.logIndex),
    ("epoch", JVal.ofNat c.epoch), ("confirmers", .arr ((sortDedup c.confirmers).map .str)),
    ("elapsedMs", JVal.ofNat c.ageMs), ("at", if c.at_ == 0 then .null else .str (rfc3339Ms c.at_)),
    ("why", if system && !c.why.isEmpty then .str c.why else .null)])

/-- One cut as `from_canonical` reads it. -/
def cutOfJson (c : JVal) : CutEntry :=
  let role := (c.get "role").text
  let system := role == "system"
  { id := (c.get "id").text, role := if role == "tripwire" then "command-center" else role,
    key := (c.get "signerKey").text, scope := (c.get "scope").text, kind := (c.get "kind").text,
    model := (c.field? "model").bind (fun m => if m.isObj then some ((m.get "id").text, (m.get "version").text) else none),
    use_ := (c.get "use").asStr?, category := ((c.get "category").asStr?).getD "controlled",
    broad := (c.get "broad").isTrue, wide := (c.get "wide").isTrue, trip := role == "tripwire",
    provisionalLeftMs := if (c.get "provisional").isTrue then some (((c.get "provisionalLeftMs").asU64?).getD PROVISIONAL_MS) else none,
    limitProvisional := (c.get "limitProvisional").isTrue, logIndex := (c.get "logIndex").asU64?,
    epoch := ((c.get "epoch").asU64?).getD 0, confirmers := (c.get "confirmers").strings,
    ageMs := ((c.get "elapsedMs").asU64?).getD 0, why := if system then (c.get "why").text else "",
    at_ := (timeOf (c.get "at")).getD 0, liftKey := "", mark := ((c.get "mark").asStr?).getD "",
    safety := (c.get "safety").isTrue }

/-- What a restart makes of one cut. -/
def cutBack (c : CutEntry) : CutEntry := cutOfJson (cutJson c)

theorem state_cuts (c : Core) :
    (c.switchState.get "cuts").items = (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id)).map cutJson := by
  cases h1 : c.cuts.cap <;> cases h2 : c.cuts.witnessCertsShown <;> cases h3 : c.cuts.revokedUntilShown <;>
    cases h4 : c.cuts.forgedShown <;>
  simp [h1, h2, h3, h4, Core.switchState, CutSet.canonical, get_set, get_mkObj, JVal.items, JVal.asArr?] <;>
  (intro a _; simp [cutJson])

theorem restart_cuts (c : Core) :
    (restart c).cuts.cuts = (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id)).map cutBack := by
  simp only [restart, Core.switchLoad, CutSet.fromCanonical]
  rw [state_cuts, List.map_map]
  rfl

-- ---------------------------------------------------------------- what comes back

theorem asU64_ofNat (n : Nat) (h : n < 2 ^ 64) : (JVal.ofNat n).asU64? = some n := by
  simp [JVal.ofNat, JVal.asU64?, JNum.asU64?, JNum.isInteger, JNum.ofNat, h]

theorem optJ_ofNat_asU64 (o : Option Nat) (h : o.all (· < 2 ^ 64)) : (CutSet.optJ JVal.ofNat o).asU64? = o := by
  cases o with
  | none => rfl
  | some n => simp at h; simp [CutSet.optJ, asU64_ofNat n h]

section
variable (e : CutEntry)
@[simp] theorem cutBack_id : (cutBack e).id = e.id := by simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text]
@[simp] theorem cutBack_scope : (cutBack e).scope = e.scope := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text]
@[simp] theorem cutBack_kind : (cutBack e).kind = e.kind := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text]
@[simp] theorem cutBack_category : (cutBack e).category = e.category := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.asStr?]
@[simp] theorem cutBack_wide : (cutBack e).wide = e.wide := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.isTrue, JVal.asBool?]
@[simp] theorem cutBack_broad : (cutBack e).broad = e.broad := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.isTrue, JVal.asBool?]
@[simp] theorem cutBack_limitProvisional : (cutBack e).limitProvisional = e.limitProvisional := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.isTrue, JVal.asBool?]
@[simp] theorem cutBack_liftKey : (cutBack e).liftKey = "" := rfl
@[simp] theorem cutBack_use : (cutBack e).use_ = e.use_ := by
  cases h : e.use_ <;> simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, h, CutSet.optJ, JVal.asStr?]
@[simp] theorem cutBack_model : (cutBack e).model = e.model := by
  cases h : e.model with
  | none => simp [cutBack, cutJson, cutOfJson, field_mkObj, h, CutSet.optJ, JVal.isObj, JVal.asObj?]
  | some m =>
    have hm : (cutJson e).field? "model" = some (mkObj [("id", .str m.1), ("version", .str m.2)]) := by
      simp [cutJson, field_mkObj, h, CutSet.optJ]
    simp only [cutBack, cutOfJson, hm]
    simp [mkObj, objInsert, JVal.isObj, JVal.asObj?, JVal.text, JVal.asStr?, JVal.get, JVal.field?, List.find?, h]
theorem filterMap_str (l : List String) : l.filterMap (JVal.asStr? ∘ JVal.str) = l := by
  induction l <;> simp [*, JVal.asStr?]

@[simp] theorem cutBack_confirmers : (cutBack e).confirmers = sortDedup e.confirmers := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.strings, JVal.items, JVal.asArr?, List.filterMap_map,
    JVal.asStr?, filterMap_str]
theorem cutBack_role (h : e.trip = true → e.role = "command-center") (h' : e.role ≠ "tripwire") :
    (cutBack e).role = e.role := by
  by_cases ht : e.trip = true
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, ht, h ht]
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, ht, h']
theorem cutBack_trip (h' : e.role ≠ "tripwire") : (cutBack e).trip = e.trip := by
  by_cases ht : e.trip = true
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, ht]
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, ht, h']
theorem cutBack_key (h : e.role = "system" → e.key = "") : (cutBack e).key = e.key := by
  by_cases hs : e.role = "system"
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, hs, h hs]
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, hs]
theorem cutBack_why (h : e.role = "system") (h2 : e.trip = false) : (cutBack e).why = e.why := by
  by_cases hw : e.why = ""
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, h, h2, hw]
  · simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, JVal.text, h, h2, hw, JVal.asStr?]
theorem cutBack_provisional (h : e.provisionalLeftMs.all (· < 2 ^ 64)) :
    (cutBack e).provisionalLeftMs = e.provisionalLeftMs := by
  cases hp : e.provisionalLeftMs with
  | none => simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, hp, JVal.isTrue, JVal.asBool?]
  | some n =>
    rw [hp] at h; simp at h
    simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, hp, JVal.isTrue, JVal.asBool?, asU64_ofNat n h]
theorem cutBack_logIndex (h : e.logIndex.all (· < 2 ^ 64)) : (cutBack e).logIndex = e.logIndex := by
  simp only [cutBack, cutJson, cutOfJson, get_mkObj]
  simp [optJ_ofNat_asU64 _ h]
theorem cutBack_epoch (h : e.epoch < 2 ^ 64) : (cutBack e).epoch = e.epoch := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, asU64_ofNat _ h]
theorem cutBack_ageMs (h : e.ageMs < 2 ^ 64) : (cutBack e).ageMs = e.ageMs := by
  simp [cutBack, cutJson, cutOfJson, get_mkObj, JVal.asStr?, JVal.text, JVal.isTrue, JVal.asBool?, asU64_ofNat _ h]

/-- A restart keeps the cut: same ID, signer, scope and what it removes. -/
theorem sameCut_cutBack (h : e.trip = true → e.role = "command-center") (h' : e.role ≠ "tripwire")
    (hk : e.role = "system" → e.key = "") : SameCut e (cutBack e) := by
  simp [SameCut, cutBack_role e h h', cutBack_key e hk]
end

/-- One limit record as `canonical` writes it. -/
def whJson (h : WideItem) : JVal :=
  mkObj [("key", .str h.key), ("id", .str h.id), ("ageMs", JVal.ofNat h.ageMs), ("logged", .bool h.logged),
    ("lasting", .bool h.lasting)]

/-- One limit record as `from_canonical` reads it. -/
def whOfJson (w : JVal) : WideItem :=
  { key := (w.get "key").text, id := (w.get "id").text, ageMs := ((w.get "ageMs").asU64?).getD 0,
    logged := (w.get "logged").isTrue, lasting := (w.get "lasting").isTrue }

def whBack (h : WideItem) : WideItem := whOfJson (whJson h)

/-- The order `canonical` writes the limit records in. -/
def whLe (a b : WideItem) : Bool := strLe a.key b.key && (a.key != b.key || strLe a.id b.id)

theorem state_wide (c : Core) :
    (c.switchState.get "wideHistory").items = (c.cuts.wideHistory.mergeSort whLe).map whJson := by
  cases h1 : c.cuts.cap <;> cases h2 : c.cuts.witnessCertsShown <;> cases h3 : c.cuts.revokedUntilShown <;>
    cases h4 : c.cuts.forgedShown <;>
  simp [h1, h2, h3, h4, Core.switchState, CutSet.canonical, get_set, get_mkObj, JVal.items, JVal.asArr?, whLe] <;>
  rfl

theorem restart_wide (c : Core) : (restart c).cuts.wideHistory = (c.cuts.wideHistory.mergeSort whLe).map whBack := by
  simp only [restart, Core.switchLoad, CutSet.fromCanonical]
  rw [state_wide, List.map_map]
  rfl

section
variable (h : WideItem)
@[simp] theorem whBack_key : (whBack h).key = h.key := by simp [whBack, whJson, whOfJson, get_mkObj, JVal.text, JVal.asStr?]
@[simp] theorem whBack_id : (whBack h).id = h.id := by simp [whBack, whJson, whOfJson, get_mkObj, JVal.text, JVal.asStr?]
@[simp] theorem whBack_logged : (whBack h).logged = h.logged := by
  simp [whBack, whJson, whOfJson, get_mkObj, JVal.isTrue, JVal.asBool?]
@[simp] theorem whBack_lasting : (whBack h).lasting = h.lasting := by
  simp [whBack, whJson, whOfJson, get_mkObj, JVal.isTrue, JVal.asBool?]
theorem whBack_ageMs (hl : h.ageMs < 2 ^ 64) : (whBack h).ageMs = h.ageMs := by
  simp [whBack, whJson, whOfJson, get_mkObj, asU64_ofNat _ hl]
end

/-- A restart keeps the store's size limits (the Rust store: `cap = none`). -/
@[simp] theorem restart_cap (c : Core) : (restart c).cuts.cap = c.cuts.cap := by
  simp only [restart, Core.switchLoad]

theorem mem_restart_cuts {c : Core} {e : CutEntry} :
    e ∈ (restart c).cuts.cuts ↔ ∃ e0 ∈ c.cuts.cuts, e = cutBack e0 := by
  rw [restart_cuts]; simp [List.mem_map, List.mem_mergeSort, eq_comm]

theorem mem_restart_wide {c : Core} {h : WideItem} :
    h ∈ (restart c).cuts.wideHistory ↔ ∃ h0 ∈ c.cuts.wideHistory, h = whBack h0 := by
  rw [restart_wide]; simp [List.mem_map, List.mem_mergeSort, eq_comm]

end HeartProofs.Props
