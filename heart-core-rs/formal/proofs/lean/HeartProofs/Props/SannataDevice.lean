-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.DeviceCap
import HeartProofs.Props.Persistence
import HeartProofs.Props.BroadSteps
/-!
# The Sannata bounded-harm theorem, the device parts

Parts 3 (per device), 6, 7, 12 (device half), 13 and 14 of the Sannata
bounded-harm theorem, on the device judge: for any signature
check, any messages, any number of keys.

* Part 3 (`sannata_part3`): beside the per-key limits (`sannata_part3_keys`),
  at most one wide cut outside the log is in force on the device, whoever
  signed it; it is the one in the unlogged slot, which an unlogged wide cut
  takes only when it is empty and which empties only on the monotonic clock
  30 days after it was taken.
* Part 6 (`sannata_part6`): the device ring holds at most 4 records younger
  than 24 hours, 10 younger than 30 days and 40 younger than 365 days, and
  every cut from others the device applies is in the ring.
* Part 7 (`sannata_part7`): the cap and the slot never refuse the owner's
  cut or the system's own; the cap never refuses the root key's.
* Part 12, device half (`sannata_part12`): a broad cut from anyone but the
  owner enters only when its bucket is below its step: 100 at step 1, 1,000
  at step 2, 10,000 at step 3, a step above 1 shown by a rollout entry for
  this cut and key dated 30 minutes per step after its own log's head.
* Part 13 (`sannata_part13`): the brain's view never reads a mark, and only a
  salt that hashes to a Command Center cut's mark ends it as a drill.
* Part 14 (`sannata_part14`): with the scratch key's derivation injective (a
  stated hypothesis), a state with another epoch has another key, and every
  cut that enters the cut set raises the epoch.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

-- ---------------------------------------------------------------- part 7

/-- A refusal of parts 3 and 6: the per-system cap, or the one unlogged slot. -/
def CapRefusal (e : Refusal) : Prop := e.code = "cap-device" ∨ e.why = CutSet.SLOT_WHY

@[spec high] theorem signerChecks_plain sg facts role scopes byRoot :
    ⦃⌜True⌝⦄ CutSet.signerChecks sg facts role scopes byRoot
    ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜¬CapRefusal e⌝⟩⦄ := by
  unfold CutSet.signerChecks
  mvcgen
  all_goals simp_all [CapRefusal, denied, refuse, CutSet.SLOT_WHY]

@[spec high] theorem broadcastChecks_plain st key sg now :
    ⦃⌜True⌝⦄ CutSet.broadcastChecks st key sg now
    ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜¬CapRefusal e⌝⟩⦄ := by
  unfold CutSet.broadcastChecks
  mvcgen
  all_goals simp_all [CapRefusal, denied, refuse, CutSet.SLOT_WHY]

@[spec high] theorem loggedAt_plain cr pins w k :
    ⦃⌜True⌝⦄ CutSet.loggedAt cr pins w k ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜¬CapRefusal e⌝⟩⦄ := by
  unfold CutSet.loggedAt
  mvcgen [JM.ok?]

@[spec high] theorem logged_plain cr pins w k :
    ⦃⌜True⌝⦄ CutSet.logged cr pins w k ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜¬CapRefusal e⌝⟩⦄ := by
  unfold CutSet.logged
  mvcgen [JM.ok?]

@[spec high] theorem provenStep_plain cr pins w i k la t :
    ⦃⌜True⌝⦄ CutSet.provenStep cr pins w i k la t ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜¬CapRefusal e⌝⟩⦄ := by
  unfold CutSet.provenStep CutSet.provenRollout
  mvcgen [JM.ok?]

set_option maxHeartbeats 0 in
/-- Part 7: the owner's cut is never refused by the cap or the slot, and the
root key's never by the cap. -/
theorem applyCutAs_exempt (cr : Crypto) (st : CutSet) pins facts w now (sg : CutSet.Signal) (signer : CutSet.Signer) :
    ⦃⌜True⌝⦄ CutSet.applyCutAs cr st pins facts w now sg signer
    ⦃post⟨fun _ _ => ⌜True⌝, fun e _ => ⌜(signer.role = "owner" → ¬CapRefusal e) ∧
      (signer.src = .root → e.code ≠ "cap-device")⌝⟩⦄ := by
  mvcgen [CutSet.applyCutAs, CutSet.confirm, signerChecks_plain, broadcastChecks_plain, loggedAt_plain,
    logged_plain, provenStep_plain]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try simp_all [CapRefusal, denied, refuse, conflict, malformed, forgery, CutSet.SLOT_WHY])
  all_goals (intro ho; simp_all)

/-- The system's own cut is never refused by the cap or the slot. -/
theorem ownCut_exempt (st : CutSet) (id why sys : String) (e : Refusal) (h : st.ownCut id why sys = .error e) :
    ¬CapRefusal e := by
  unfold CutSet.ownCut at h
  (repeat' split at h) <;> cases h <;> simp [CapRefusal, malformed, conflict, refuse, CutSet.SLOT_WHY]

/-- Part 7: the caps of parts 3 and 6 never refuse the owner or the system
itself; the cap never refuses the root key. -/
theorem sannata_part7 (cr : Crypto) (st : CutSet) pins facts w now (sg : CutSet.Signal) (signer : CutSet.Signer)
    (e : Refusal) (s : Nat) (h : (CutSet.applyCutAs cr st pins facts w now sg signer).run0 = (.error e, s)) :
    (signer.role = "owner" → ¬CapRefusal e) ∧ (signer.src = .root → e.code ≠ "cap-device") ∧
      (∀ id why sys e', st.ownCut id why sys = .error e' → ¬CapRefusal e') := by
  have := JM.of_triple (applyCutAs_exempt cr st pins facts w now sg signer) 0
  simp only [JM.run0] at h
  rw [h] at this
  exact ⟨this.1, this.2, fun id why sys e' h' => ownCut_exempt st id why sys e' h'⟩

-- ---------------------------------------------------------------- a Cut on the Core

/-- What `apply_cut` did, read from `CutKeeps` of its inner judgement. -/
theorem applyCut_as (cr : Crypto) (st : CutSet) pins facts w now (hc : st.cap = none) {a : Applied}
    (h : (st.applyCut cr pins facts w now).1 = .ok a) (hns : a ≠ .staged) :
    ∃ j st'' head, CutKeeps pins (st.commitJobs j) a st'' ∧
      (st.applyCut cr pins facts w now).2 = (st''.recordApplied a).raiseFloor head := by
  unfold CutSet.applyCut at h ⊢
  split at h
  · cases h; exact absurd rfl hns
  · rename_i a' st' head _ heq
    cases h
    obtain ⟨j, st'', hj, hrec⟩ := JM.ok_of_triple (applyCutInner_caps cr st pins facts w now hc) heq
    refine ⟨j, st'', head, hj, ?_⟩
    simp only at hrec ⊢; rw [hrec]
  · cases h

/-- A Cut on the Core: the cut it applied, and the cut set after. -/
theorem signalApplied_cut {cr : Crypto} {d : Device} {c : Core} (hi : Inv d c) {b : JVal} {now : Nat} {e : CutEntry}
    (h : (c.signalApplied cr d b now).1 = .ok (.cut e)) :
    ∃ j st'' head, CutKeeps ((c.advance now).pins d) ((c.advance now).cuts.commitJobs j) (.cut e) st'' ∧
      (step cr d c (.cut b now)).cuts = (st''.recordApplied (.cut e)).raiseFloor head := by
  have hc : (c.advance now).cuts.cap = none := by simp [hi.cap]
  simp only [Core.signalApplied] at h
  split at h
  · split at h <;> cases h
  · rename_i a cuts heq
    cases h
    have h1 : ((c.advance now).cuts.applyCut cr ((c.advance now).pins d) d.facts b (Core.trustedWall now)).1 = .ok (.cut e) := by
      rw [heq]
    obtain ⟨j, st'', head, hj, h2⟩ := applyCut_as cr _ _ _ b _ hc h1 (by simp)
    refine ⟨j, st'', head, hj, ?_⟩
    rw [heq] at h2
    simp only [step, Core.signalApplied, heq]
    split <;> (try split) <;> simp_all [Core.brainless]

theorem len_filter_mono {α} (l : List α) (p q : α → Bool) (h : ∀ a ∈ l, p a = true → q a = true) :
    (l.filter p).length ≤ (l.filter q).length := by
  induction l with
  | nil => simp
  | cons a t ih =>
    have ih' := ih (fun x hx => h x (List.mem_cons_of_mem a hx))
    have ha := h a List.mem_cons_self
    simp only [List.filter_cons]
    by_cases hp : p a = true <;> by_cases hq : q a = true <;> simp_all <;> omega

/-- Part 6: the per-device cap, whoever signs. -/
theorem sannata_part6 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    RingOk c.cuts ∧
    ∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) → (e.role = "command-center" ∨ e.role = "authority") →
      (∀ r, ((c.advance now).pins d).root = some r → canonicalKey r.key ≠ e.key) →
      ∃ x ∈ (step cr d c (.cut b now)).cuts.capRing, x.key = e.key ∧ x.id = e.id := by
  refine ⟨(reach_caps hr).1, fun b now e h hrole hroot => ?_⟩
  obtain ⟨j, st'', head, hj, h2⟩ := signalApplied_cut (reach_inv hr) h
  rw [h2, (raiseFloor_caps _ _).1]
  obtain ⟨_, _, _, _, _, hbr⟩ := hj.newcut e rfl
  have hnb : e.byRoot = false := by
    cases hb : e.byRoot
    · rfl
    · obtain ⟨r, hr', hk⟩ := hbr hb; exact absurd hk.symm (hroot r hr')
  simp only [CutSet.recordApplied]
  have hrec : ∀ (x : CutSet), x.capRing = (if st''.countedBy e = true then
      { st'' with capRing := st''.capRing ++ [{ key := e.key, id := e.id, ageMs := 0 }] } else st'').capRing →
      (if (e.wide && e.logIndex.isNone) = true then { x with unloggedSlot := some { key := e.key, id := e.id, ageMs := 0 } }
        else x).capRing = x.capRing := by intro x _; split <;> rfl
  rw [hrec _ rfl]
  by_cases hcnt : st''.countedBy e = true
  · simp only [hcnt, ↓reduceIte, List.mem_append, List.mem_singleton]
    exact ⟨_, Or.inr rfl, rfl, rfl⟩
  · simp only [hcnt, Bool.false_eq_true, ↓reduceIte]
    have hin : st''.capRing.any (fun r => r.key == e.key && r.id == e.id) = true := by
      cases hx : st''.capRing.any (fun r => r.key == e.key && r.id == e.id)
      · exfalso; apply hcnt
        rcases hrole with h | h <;> simp [CutSet.countedBy, hnb, hx, h]
      · rfl
    obtain ⟨x, hx, hk⟩ := List.any_eq_true.1 hin
    simp only [Bool.and_eq_true, beq_iff_eq] at hk
    exact ⟨x, hx, hk.1, hk.2⟩

/-- Part 3, per device: at most one wide cut outside the log in force, whoever
signed it; it is the slot's; an unlogged wide cut enters only while the slot
is empty, and fills it. -/
theorem sannata_part3 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    SlotOk c.cuts ∧
    (c.cuts.cuts.filter (fun e => e.wide && e.logIndex.isNone)).length ≤ 1 ∧
    (∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) → e.wide = true → e.logIndex = none →
      c.cuts.unloggedSlot = none ∧
      (step cr d c (.cut b now)).cuts.unloggedSlot = some { key := e.key, id := e.id, ageMs := 0 }) := by
  have hs := (reach_caps hr).2
  have hi := reach_inv hr
  refine ⟨hs, ?_, ?_⟩
  · -- every unlogged wide cut in force has the slot's ID; IDs are unique
    cases hsl : c.cuts.unloggedSlot with
    | none =>
      have : c.cuts.cuts.filter (fun e => e.wide && e.logIndex.isNone) = [] := by
        rw [List.filter_eq_nil_iff]; intro e he hx
        simp only [Bool.and_eq_true, Option.isNone_iff_eq_none] at hx
        exact no_unlogged_of_empty hs hsl e he hx.1 hx.2
      simp [this]
    | some r =>
      have hsub : ∀ e ∈ c.cuts.cuts.filter (fun e => e.wide && e.logIndex.isNone), e.id = r.id := by
        intro e he
        simp only [List.mem_filter, Bool.and_eq_true, Option.isNone_iff_eq_none] at he
        obtain ⟨_, _, _, h3⟩ := hs.held e he.1 he.2.1 he.2.2
        rw [hsl] at h3; cases h3; rfl
      have := len_filter_id_le_one c.cuts.cuts r.id hi.ids
      have hle : (c.cuts.cuts.filter (fun e => e.wide && e.logIndex.isNone)).length ≤
          (c.cuts.cuts.filter (fun x => x.id == r.id)).length := by
        apply len_filter_mono
        intro e he hx
        simp [hsub e (List.mem_filter.2 ⟨he, hx⟩)]
      omega
  · intro b now e h hw hl
    obtain ⟨j, st'', head, hj, h2⟩ := signalApplied_cut hi h
    obtain ⟨_, _, _, _, hunl, _⟩ := hj.newcut e rfl
    obtain ⟨h0, _⟩ := hunl hw hl
    refine ⟨by simpa [Core.advance, (dropEnded_caps _ _).2.1] using h0, ?_⟩
    rw [h2, (raiseFloor_caps _ _).2.1]
    have hif : (e.wide && e.logIndex.isNone) = true := by simp [hw, hl]
    simp only [CutSet.recordApplied, hif, ↓reduceIte]

theorem applyCutInner_steps (cr : Crypto) (st : CutSet) pins facts w now :
    ⦃⌜True⌝⦄ CutSet.applyCutInner cr st pins facts w now
    ⦃post⟨fun r _ => ⌜∀ e, r.1 = .cut e → broad e.scope = true → e.role ≠ "owner" →
      ∃ s, bucket ((unb64 e.key).getD ByteArray.empty) e.id facts.id < stepBuckets s ∧ StepProved w e.id e.key s⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.applyCutInner, applyCutAs_steps]
  all_goals simp_all

/-- Part 12, device half: a broad cut from anyone but the owner enters only
when its bucket is below its step. -/
theorem sannata_part12 {cr : Crypto} {d : Device} {c : Core} (_hr : Reach cr d c) :
    ∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) → broad e.scope = true → e.role ≠ "owner" →
      ∃ s, bucket ((unb64 e.key).getD ByteArray.empty) e.id d.facts.id < stepBuckets s ∧ StepProved b e.id e.key s := by
  intro b now e h hb ho
  simp only [Core.signalApplied] at h
  split at h
  · split at h <;> cases h
  · rename_i a cuts heq
    cases h
    unfold CutSet.applyCut at heq
    split at heq
    · cases heq
    · rename_i a' st' head _ hrun
      cases heq
      exact JM.ok_of_triple (applyCutInner_steps cr _ _ _ b _) hrun e rfl hb ho
    · cases heq

/-- Part 14: nothing the brain wrote survives a cut. With the scratch key's
derivation injective (a stated hypothesis), a state with another cut epoch
has another key; and every cut that enters the cut set raises the epoch. -/
theorem sannata_part14 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) (hinj : ScratchInjective) :
    (∀ (s : ByteArray) (m m' : List ByteArray) (c' : Core), c.cuts.epoch ≠ c'.cuts.epoch →
      Vectors.scratchKey s c'.cuts.epoch c'.cuts.scratchEpoch m' ≠ Vectors.scratchKey s c.cuts.epoch c.cuts.scratchEpoch m) ∧
    (∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) →
      (step cr d c (.cut b now)).cuts.epoch = c.cuts.epoch + 1) := by
  refine ⟨fun s m m' c' h => scratch_changes hinj s m m' h, fun b now e h => ?_⟩
  obtain ⟨j, st'', head, hj, h2⟩ := signalApplied_cut (reach_inv hr) h
  have hadv : (c.advance now).cuts.epoch = c.cuts.epoch := by
    simp only [Core.advance]; unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl
  have hrf : ∀ (x : CutSet) a, (x.raiseFloor a).epoch = x.epoch := by
    intro x a; unfold CutSet.raiseFloor; split <;> rfl
  obtain ⟨_, _, hep, _⟩ := hj.newcut e rfl
  rw [h2, hrf, recordApplied_epoch, hep, commitJobs_epoch, hadv]

/-- Part 13: a drill looks like a real cut to the brain, and ends as a drill
only by its salt. -/
theorem sannata_part13 :
    (∀ c, brainView (eraseMarks c) = brainView c) ∧
    (∀ cr st pins facts w oa t (cut : CutEntry) r s,
      (CutSet.checkLiftOne cr st pins facts w oa t cut).run0 = (.ok r, s) → ((w.get "lift").field? "drill").isSome = true →
      (unb64 cut.mark).any (fun m => m == drillMark ((((w.get "lift").get "drill").asStr? >>= unb64).getD ByteArray.empty))
        = true ∧ cut.role = "command-center") :=
  ⟨brainView_marks, fun cr st pins facts w oa t cut r s h hd =>
    JM.ok_of_triple (checkLiftOne_drill cr st pins facts w oa t cut) h hd⟩

end HeartProofs.Props
