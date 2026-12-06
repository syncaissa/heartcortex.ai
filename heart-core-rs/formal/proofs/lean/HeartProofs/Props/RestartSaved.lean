-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Restart
/-!
# A restart keeps the device ring, the slot and the held Lifts

The device ring (rule 11.1), the unlogged slot (rule 11) and the held Lifts
(rule 13.1) are saved state: a restart writes them in canonical form and
reads them back (`restart_ring`, `restart_slot`, `restart_held`), so a
restart never empties the ring, the slot or a held Lift's timer.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

/-- One ring record as `canonical` writes it. -/
def ringJson (r : RingItem) : JVal := mkObj [("key", .str r.key), ("id", .str r.id), ("ageMs", JVal.ofNat r.ageMs)]

/-- One ring record as `from_canonical` reads it. -/
def ringOfJson (r : JVal) : RingItem :=
  { key := (r.get "key").text, id := (r.get "id").text, ageMs := ((r.get "ageMs").asU64?).getD 0 }

theorem ringBack (r : RingItem) (h : r.ageMs < 2 ^ 64) : ringOfJson (ringJson r) = r := by
  cases r
  simp [ringOfJson, ringJson, get_mkObj, JVal.text, JVal.asStr?, asU64_ofNat _ h]

/-- The order `canonical` writes the ring in. -/
def ringLe (a b : RingItem) : Bool := strLe a.key b.key && (a.key != b.key || strLe a.id b.id)

/-- One held Lift as `canonical` writes it. -/
def heldJson (h : HeldLift) : JVal :=
  mkObj ([("lift", .str h.lift), ("cut", .str h.cut), ("key", .str h.key), ("epoch", JVal.ofNat h.epoch),
    ("ageMs", JVal.ofNat h.ageMs)] ++ (if h.wait != COOLING_MS then [("waitMs", JVal.ofNat h.wait)] else []))

/-- One held Lift as `from_canonical` reads it. -/
def heldOfJson (h : JVal) : HeldLift :=
  { lift := (h.get "lift").text, cut := (h.get "cut").text, key := (h.get "key").text,
    epoch := ((h.get "epoch").asU64?).getD 0, ageMs := ((h.get "ageMs").asU64?).getD 0,
    waitMs := (((h.get "waitMs").asU64?).filter (· != COOLING_MS)).getD 0 }

/-- A held Lift comes back with its hold; whether it was a drill's salt Lift
(shown only in its result) is not saved. -/
theorem heldBack (h : HeldLift) (h1 : h.epoch < 2 ^ 64) (h2 : h.ageMs < 2 ^ 64) (h3 : h.wait < 2 ^ 64) :
    heldOfJson (heldJson h) = { h with waitMs := if h.wait = COOLING_MS then 0 else h.wait, drill := false } := by
  obtain ⟨l, c, k, e, a, w, dr⟩ := h
  by_cases hw : HeldLift.wait ⟨l, c, k, e, a, w, dr⟩ = COOLING_MS
  · have hn : JVal.null.asU64? = none := rfl
    simp [heldOfJson, heldJson, hw, get_mkObj, JVal.text, JVal.asStr?, asU64_ofNat _ h1, asU64_ofNat _ h2, hn]
  · simp [heldOfJson, heldJson, hw, get_mkObj, JVal.text, JVal.asStr?, asU64_ofNat _ h1, asU64_ofNat _ h2,
      asU64_ofNat _ h3, Option.filter]

/-- A held Lift's hold comes back from the canonical form. -/
theorem heldBack_wait (h : HeldLift) (h3 : h.wait < 2 ^ 64) :
    (heldOfJson (heldJson h)).waitMs = if h.wait = COOLING_MS then 0 else h.wait := by
  by_cases hw : h.wait = COOLING_MS
  · have hn : JVal.null.asU64? = none := rfl
    simp [heldOfJson, heldJson, hw, get_mkObj, hn]
  · simp [heldOfJson, heldJson, hw, get_mkObj, asU64_ofNat _ h3, Option.filter]

theorem state_ring (c : Core) :
    ((withAll c).switchState.get "capRing").items = (c.cuts.capRing.mergeSort ringLe).map ringJson := by
  cases h1 : c.cuts.cap <;> cases h2 : c.cuts.witnessCertsShown <;> cases h3 : c.cuts.revokedUntilShown <;>
    cases h4 : c.cuts.forgedShown <;>
  simp [h1, h2, h3, h4, withAll, Core.switchState, CutSet.canonical, get_set, get_mkObj, JVal.items, JVal.asArr?,
    ringLe, ringJson] <;> rfl

theorem state_slot (c : Core) :
    (withAll c).switchState.field? "unloggedSlot" = some (CutSet.optJ ringJson c.cuts.unloggedSlot) := by
  cases h1 : c.cuts.cap <;> cases h2 : c.cuts.witnessCertsShown <;> cases h3 : c.cuts.revokedUntilShown <;>
    cases h4 : c.cuts.forgedShown <;>
  simp [h1, h2, h3, h4, withAll, Core.switchState, CutSet.canonical, field_set, field_mkObj, ringJson] <;> rfl

theorem state_held (c : Core) :
    ((withAll c).switchState.get "held").items =
      (c.cuts.held.mergeSort (fun a b => strLe a.lift b.lift)).map heldJson := by
  cases h1 : c.cuts.cap <;> cases h2 : c.cuts.witnessCertsShown <;> cases h3 : c.cuts.revokedUntilShown <;>
    cases h4 : c.cuts.forgedShown <;>
  simp [h1, h2, h3, h4, withAll, Core.switchState, CutSet.canonical, get_set, get_mkObj, JVal.items, JVal.asArr?,
    heldJson] <;> rfl

theorem restart_ring (c : Core) :
    (restart c).cuts.capRing = (c.cuts.capRing.mergeSort ringLe).map (fun r => ringOfJson (ringJson r)) := by
  simp only [restart, Core.switchLoad, CutSet.fromCanonical]
  rw [state_ring, List.map_map]
  rfl

theorem restart_slot (c : Core) :
    (restart c).cuts.unloggedSlot = c.cuts.unloggedSlot.map (fun r => ringOfJson (ringJson r)) := by
  simp only [restart, Core.switchLoad, CutSet.fromCanonical, state_slot]
  cases c.cuts.unloggedSlot <;> simp [CutSet.optJ, ringJson, mkObj, objInsert, JVal.isObj, Option.filter, ringOfJson,
    JVal.asObj?]

theorem restart_held (c : Core) :
    (restart c).cuts.held = (c.cuts.held.mergeSort (fun a b => strLe a.lift b.lift)).map (fun h => heldOfJson (heldJson h)) := by
  simp only [restart, Core.switchLoad, CutSet.fromCanonical]
  rw [state_held, List.map_map]
  rfl

theorem mem_restart_ring {c : Core} (h : ∀ r ∈ c.cuts.capRing, r.ageMs < 2 ^ 64) :
    ∀ r, r ∈ (restart c).cuts.capRing ↔ r ∈ c.cuts.capRing := by
  intro r
  rw [restart_ring, List.mem_map]
  constructor
  · rintro ⟨a, ha, rfl⟩
    have ha' := List.mem_mergeSort.1 ha
    rw [ringBack a (h a ha')]; exact ha'
  · intro hr; exact ⟨r, List.mem_mergeSort.2 hr, ringBack r (h r hr)⟩

/-- A restart keeps the counts of every window of the ring. -/
theorem restart_ring_count {c : Core} (h : ∀ r ∈ c.cuts.capRing, r.ageMs < 2 ^ 64) (w : Nat) :
    ((restart c).cuts.capRing.filter (·.ageMs < w)).length = (c.cuts.capRing.filter (·.ageMs < w)).length := by
  rw [restart_ring]
  have hm : (c.cuts.capRing.mergeSort ringLe).map (fun r => ringOfJson (ringJson r)) = c.cuts.capRing.mergeSort ringLe := by
    rw [List.map_congr_left (fun r hr => ringBack r (h r (List.mem_mergeSort.1 hr))), List.map_id']
  rw [hm]
  exact ((List.mergeSort_perm _ _).filter _).length_eq

theorem restart_slot_eq {c : Core} (h : ∀ r, c.cuts.unloggedSlot = some r → r.ageMs < 2 ^ 64) :
    (restart c).cuts.unloggedSlot = c.cuts.unloggedSlot := by
  rw [restart_slot]
  cases hs : c.cuts.unloggedSlot with
  | none => rfl
  | some r => simp [ringBack r (h r hs)]

end HeartProofs.Props
