-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LowerOnly
import HeartProofs.Props.CutSticks
import HeartProofs.Props.Fleet
/-!
# The Sannata bounded-harm theorem, parts 1 to 4, on the device model

The attacker holds any keys short of the root: any cut authority key, the
Command Center's keys, any signer key, and fewer than five of the nine root
shares. On the device that means: any message at all, signed by anyone, in
any order, with any clock steps and restarts (`Reach` takes every message,
and every theorem holds for any `Crypto`). So parts 1 to 3 hold whoever
signed the cuts, the attacker's included.

* Part 1 (`sannata_part1`): every cut in force removes the brain, a model or
  a use (`autonomy-stop` is never kept as a cut; it only stops autonomy for
  this system, from its Command Center or owner), and no Cut ever allows
  the device anything it was not allowed before.
* Part 2 (`sannata_part2`): every broad cut (scope wider than one device or
  one owner, rule 10.1), every wide cut and every cut authority's cut is
  `soft` or `controlled`, never `hard` (rule 11; Command Center 4.6 rule 2).
* Part 3 (`sannata_part3`): per signer key, at most one lasting unconfirmed
  wide cut in force; at most three lasting cuts and at most one unlogged
  wide cut in the 30-day records (rule 11, rule 10.5); every record is
  younger than 30 days on the monotonic clock; every unlogged wide cut is
  provisional with at most 24 hours left and lapses once they pass
  (rule 10.3).
* Part 4 is counted on the log, not on the device: `Fleet.lean`.
* Part 5 is `Liftable.lean`; the whole theorem is `SannataAll.lean`.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

theorem ageCut_lapse {ms t : Nat} {e : CutEntry} (h : e.provisionalLeftMs = some t) (hle : t ≤ ms) :
    CutSet.ageCut ms e = none := by
  simp [CutSet.ageCut, h]; omega

/-- Part 1: a cut removes only the brain, a model or a use, and never allows anything new. -/
theorem sannata_part1 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    (∀ e ∈ c.cuts.cuts, e.kind = "brain-off" ∨ e.kind = "revoke-model" ∨ e.kind = "revoke-use") ∧
    (∀ b now model use_, Allowed (step cr d c (.cut b now)) model use_ → Allowed c model use_) := by
  refine ⟨fun e he => ?_, fun b now model use_ => lower_only_cut hr b now model use_⟩
  have := ((reach_inv hr).cuts e he).kind
  simpa [KIND3] using this

/-- Part 2: a broad cut, a wide cut and a cut authority's cut are `soft` or `controlled`. -/
theorem sannata_part2 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    ∀ e ∈ c.cuts.cuts, (broad e.scope = true ∨ e.broad = true ∨ e.wide = true ∨ e.role = "authority") →
      e.category = "soft" ∨ e.category = "controlled" := by
  intro e he hb
  have hk := (reach_inv hr).cuts e he
  by_cases hs : e.role = "system"
  · exact Or.inr (hk.system hs).2.2.1
  · have hb' : e.broad = true ∨ e.wide = true ∨ e.role = "authority" := by
      rcases hb with hb | hb
      · exact Or.inl (by rw [hk.broadScope hs]; exact hb)
      · exact hb
    have hnh := hk.gentle hb'
    have hc := hk.category
    simp [CATS] at hc
    rcases hc with hc | hc | hc
    · exact Or.inl hc
    · exact Or.inr hc
    · exact absurd hc hnh

/-- Part 3, per signer key: the limits each device holds itself. -/
theorem sannata_part3_keys {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    (∀ k, (c.cuts.cuts.filter (lastingUnconfirmed k)).length ≤ 1) ∧
    (∀ k, (c.cuts.wideHistory.filter (lastingRecord k)).length ≤ 3) ∧
    (∀ k, (c.cuts.wideHistory.filter (unloggedRecord k)).length ≤ 1) ∧
    (∀ h ∈ c.cuts.wideHistory, h.ageMs < 30 * 24 * 3600000) ∧
    (∀ e ∈ c.cuts.cuts, e.wide = true → e.logIndex = none →
      ∃ t, e.provisionalLeftMs = some t ∧ t ≤ 24 * 3600000 ∧
        ∀ ms, t ≤ ms → 0 < ms → ∀ e' ∈ (step cr d c (.clock ms)).cuts.cuts, e'.id ≠ e.id) := by
  have hi := reach_inv hr
  refine ⟨hi.one, hi.three, hi.unlogged, hi.young, ?_⟩
  intro e he hw hl
  have hk := hi.cuts e he
  have hs := hk.unlogged hw hl
  cases hp : e.provisionalLeftMs with
  | none => rw [hp] at hs; cases hs
  | some t =>
    refine ⟨t, rfl, ?_, ?_⟩
    · have := hk.left; rw [hp] at this; simp only [Option.all_some, PROVISIONAL_MS] at this
      exact of_decide_eq_true this
    · intro ms hle hpos e' he'
      simp only [step, Core.clock, lapseClock_cuts] at he'
      have he2 := (elapse_cuts_sub _ _ (Nat.pos_iff_ne_zero.1 hpos)).subset he'
      obtain ⟨a, ha, hae⟩ := List.mem_filterMap.1 he2
      rw [(ageCut_some hae).1]
      intro hid
      have := hi.ids.eq ha he hid
      subst this
      rw [ageCut_lapse hp hle] at hae; cases hae

/-- Part 5, which row: every cut that is not the owner's or the system's own
is provisional (it lapses, rules 10.3 and 10.5), or is a cut authority's under
a root (lifted through the root, rule 14). -/
theorem attacker_cut_rows {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    ∀ e ∈ c.cuts.cuts, e.role ≠ "owner" → e.role ≠ "system" →
      e.provisionalLeftMs.isSome = true ∨ (e.role = "authority" ∧ rooted d = true) := by
  intro e he ho hs
  have hk := (reach_inv hr).cuts e he
  have hrl := hk.role
  simp only [ROLES, List.mem_cons, List.not_mem_nil, or_false] at hrl
  rcases hrl with h | h | h | h
  · exact absurd h ho
  · cases hrt : rooted d
    · exact Or.inl (hk.rootless hrt ho hs)
    · exact Or.inr ⟨h, rfl⟩
  · exact Or.inl (hk.ccLapse h)
  · exact absurd h hs

end HeartProofs.Props
