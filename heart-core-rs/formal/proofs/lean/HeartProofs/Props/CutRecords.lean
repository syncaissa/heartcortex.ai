-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Cut
/-!
# What a Cut does to the counting state (`applyCutAs_caps`)

A Cut leaves the held Lifts and the drills alone, adds at most one
record to the device ring (and only while no window of rule 11.1 is full),
fills the unlogged slot only from empty and only with the new unlogged wide
cut it applies (rule 11), and records every cut from others in the ring
(rule 11.1). A broad cut from anyone but the owner enters only when its
bucket is below its step (rule 9.8). And whoever signs, the owner's cut is
never refused by the cap or the slot (`applyCutAs_owner`).
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- What `applyCutAs` does to the counting state: none of them, and a new cut
enters only when the cap and the slot allow it. -/
structure CutKeeps (pins : Pins) (st : CutSet) (a : Applied) (st' : CutSet) : Prop where
  ring : st'.capRing = st.capRing
  slot : st'.unloggedSlot = st.unloggedSlot
  held : st'.held = st.held
  refund : st'.drills = st.drills
  newcut : ∀ e, a = .cut e → st'.cuts = st.cuts ++ [e] ∧ e.ageMs = 0 ∧ st'.epoch = st.epoch + 1 ∧
    (st.countedBy e = true → st.overDeviceCap = false) ∧
    (e.wide = true → e.logIndex = none → st.unloggedSlot = none ∧ e.provisionalLeftMs = some PROVISIONAL_MS) ∧
    (e.byRoot = true → ∃ r, pins.root = some r ∧ e.key = canonicalKey r.key)
  other : (∀ e, a ≠ .cut e) → ∀ e' ∈ st'.cuts, e'.wide = true → e'.logIndex = none →
    ∃ e ∈ st.cuts, e.key = e'.key ∧ e.id = e'.id ∧ e.ageMs = e'.ageMs ∧
      e.provisionalLeftMs = e'.provisionalLeftMs ∧ e.wide = true ∧ e.logIndex = none

theorem mem_map_if {l : List CutEntry} {p : CutEntry → Bool} {t e' : CutEntry}
    (he : e' ∈ l.map (fun c => if p c = true then t else c)) : e' ∈ l ∨ e' = t := by
  obtain ⟨c, hc, h⟩ := List.mem_map.1 he
  split at h
  · exact Or.inr h.symm
  · exact Or.inl (h ▸ hc)

/-- A confirmation keeps the counting state, and changes only the confirmed cut's epoch and confirmers. -/
theorem confirm_caps {st : CutSet} (hc : st.cap = none) cr pins w sg key role byRoot target system :
    ⦃⌜True⌝⦄ CutSet.confirm cr st pins w sg key role byRoot target system
    ⦃post⟨fun r _ => ⌜CutKeeps pins st r.1 r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.confirm
  mvcgen
  all_goals (try simp (config := {zetaDelta := true}) only [idFull_none, hc, Bool.false_eq_true, ↓reduceIte] at *)
  all_goals (refine ⟨by simp_all, by simp_all, by simp_all, by simp_all, fun e he => by simp at he, ?_⟩)
  all_goals (intro _ e' he' hw hl)
  all_goals (try (exact ⟨e', by simpa using he', rfl, rfl, rfl, rfl, hw, hl⟩))
  all_goals
    simp only [remember_cuts] at he'
    rcases mem_map_if he' with h1 | h1
    · exact ⟨e', h1, rfl, rfl, rfl, rfl, hw, hl⟩
    · subst h1
      have hf := ‹List.find? _ st.cuts = some _›
      exact ⟨_, List.mem_of_find?_eq_some hf, rfl, rfl, rfl, rfl, by simpa using hw, by simpa using hl⟩
set_option maxHeartbeats 0 in
/-- What `applyCutAs` does to the counting state, for the signer `signer`. -/
theorem applyCutAs_caps (cr : Crypto) (st : CutSet) pins facts wrapper now (sg : CutSet.Signal) (signer : CutSet.Signer)
    (hc : st.cap = none) (hsr : SignerRoot pins signer) :
    ⦃⌜True⌝⦄ CutSet.applyCutAs cr st pins facts wrapper now sg signer
    ⦃post⟨fun r _ => ⌜CutKeeps pins st r.1 r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  have hcf := confirm_caps hc
  mvcgen [CutSet.applyCutAs, hcf, provenStep_spec]
  all_goals clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [idFull_none, memoryFull_none, cutRoom_none, hc,
    Bool.false_eq_true, ↓reduceIte] at *)
  -- a confirmation
  all_goals (try (assumption; done))
  all_goals (refine ⟨?_, ?_, ?_, ?_, ?_, ?_⟩)
  -- the frame: the counting state is untouched
  all_goals (try ((repeat' split) <;> simp_all; done))
  -- a new cut (`newcut`), or no new cut (`other`)
  all_goals (first
    | (intro hn e' he' hw hl
       first
       | exact absurd rfl (hn _)
       | exact ⟨e', by simpa using he', rfl, rfl, rfl, rfl, hw, hl⟩
       | ((try simp only [remember_cuts] at he')
          (try dsimp only at he')
          rcases mem_map_if he' with h1 | h1
          · exact ⟨e', h1, rfl, rfl, rfl, rfl, hw, hl⟩
          · subst h1
            first
            | (exfalso; simp_all; done)
            | (have hf := ‹List.find? _ st.cuts = some _›
               exact ⟨_, List.mem_of_find?_eq_some hf, rfl, rfl, rfl, rfl, by simp_all, by simp_all⟩)))
    | (intro e he
       first
       | (simp at he; done)
       | (cases he; refine ⟨by (repeat' split) <;> simp_all, rfl, by (repeat' split) <;> simp_all, ?_, ?_, ?_⟩ <;>
          (try (intro h1; simp only [] at h1; obtain ⟨r, hr, hk⟩ := hsr ((src_beq _ _).1 h1);
                exact ⟨r, hr, by simp [hk]⟩)) <;>
          (try (intro h1; simp_all [CutSet.countedBy, CutSet.overDeviceCap]; done)) <;>
          (try (intro h1 h2; simp_all; done)) <;>
          (try (intro h1; simp_all [SignerRoot]; done)))))
  all_goals (fail "open goal")

/-- What a Cut does to the counting state: `applyCutAs` keeps them, then the
applied cut is recorded (`recordApplied`). -/
theorem applyCutInner_caps (cr : Crypto) (st : CutSet) pins facts wrapper now (hc : st.cap = none) :
    ⦃⌜True⌝⦄ CutSet.applyCutInner cr st pins facts wrapper now
    ⦃post⟨fun r _ => ⌜∃ j st', CutKeeps pins (st.commitJobs j) r.1 st' ∧ r.2 = st'.recordApplied r.1⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  have hAs : ∀ sg signer jobs, ⦃⌜True⌝⦄ CutSet.applyCutAs cr (st.commitJobs jobs) pins facts wrapper now sg signer
      ⦃post⟨fun r _ => ⌜SignerRoot pins signer → ∃ j, CutKeeps pins (st.commitJobs j) r.1 r.2⌝,
        fun _ _ => ⌜True⌝⟩⦄ := by
    intro sg signer jobs
    apply JM.triple_imp
    intro hs
    exact JM.triple_mono (applyCutAs_caps cr (st.commitJobs jobs) pins facts wrapper now sg signer (by simp [hc]) hs)
      (fun r hr => ⟨jobs, hr⟩)
  mvcgen [CutSet.applyCutInner, hAs]
  all_goals simp_all
  all_goals (obtain ⟨j, hj⟩ := ‹∃ j, CutKeeps _ _ _ _›; exact ⟨j, _, hj, rfl⟩)

end HeartProofs.Props
