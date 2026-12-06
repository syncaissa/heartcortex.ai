-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Restart
/-!
# What every reachable cut set is

`InvCS rooted st` says what holds of the saved cut set of every reachable
Core (`rooted`: the device pinned a root). Per cut (`CutOk`): it removes
the brain, a model or a use; a broad cut, a wide cut and a cut authority's
cut are never `hard`; a wide cut is a cut authority's, under a root; an
unlogged wide cut is provisional, for at most 24 hours; without a root
every cut but the owner's and the system's own is provisional. Per signer
key (rule 11): at most one lasting unconfirmed wide cut in force, at most
three lasting limit records and one unlogged record in the 30-day history.

This file has the parts: specifications of the judge's helpers, and one
lemma per way a judgement can change the cut set. `Reachable.lean` puts
them together over the steps.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

-- ---------------------------------------------------------------- helpers' specifications

theorem Except.ok_of_triple {ε α} {m : Except ε α} {P : α → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a => ⌜P a⌝, fun _ => ⌜True⌝⟩⦄) {a : α} (hr : m = .ok a) : P a := by
  have := h True.intro
  subst hr
  exact this

/-- `cut_shape`: what an accepted Cut's kind and category can be. -/
theorem cutShape_spec (w : JVal) :
    ⦃⌜True⌝⦄ CutSet.cutShape w
    ⦃post⟨fun sg => ⌜["brain-off", "revoke-model", "revoke-use", "autonomy-stop"].contains sg.kind ∧
      ((w.get "signal").field? "cut").all (fun v => v.asStr?.any ["soft", "controlled", "hard"].contains) ∧
      sg.category = ((w.get "signal").get "cut").asStr? ∧
      isUuid sg.id = true ∧
      (((w.get "signal").get "scope").asStr?.any fun x => decide (blen x ≤ 200) && scopeValid x) = true ∧
      sg.scope = ((w.get "signal").get "scope").text⌝, fun _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.cutShape]
  -- `Spec.throw_Except` leaves its unused monad arguments open: fill them.
  all_goals (try exact (Id : Type → Type))
  all_goals (try exact PostShape.pure)
  all_goals (try infer_instance)
  all_goals simp (config := {zetaDelta := true}) only [] at *
  all_goals simp_all [bne_iff_ne]
  all_goals (apply Classical.byContradiction; intro hc; simp_all)

def CATS : List String := ["soft", "controlled", "hard"]

theorem cutShape_category {w : JVal} {sg : CutSet.Signal} (h : CutSet.cutShape w = .ok sg) :
    sg.category.all (· ∈ CATS) = true := by
  obtain ⟨_, h2, h3, _⟩ := Except.ok_of_triple (cutShape_spec w) h
  rw [h3]
  simp only [JVal.get] at *
  cases hf : (w.get "signal").field? "cut" with
  | none => simp [JVal.get] at *; simp [hf, JVal.asStr?]
  | some v =>
    simp [JVal.get] at hf
    rw [hf] at h2 ⊢
    cases hv : v.asStr? <;> simp_all [CATS]

theorem cutShape_kind {w : JVal} {sg : CutSet.Signal} (h : CutSet.cutShape w = .ok sg) :
    sg.kind = "brain-off" ∨ sg.kind = "revoke-model" ∨ sg.kind = "revoke-use" ∨ sg.kind = "autonomy-stop" := by
  have := (Except.ok_of_triple (cutShape_spec w) h).1
  simpa using this

theorem cutShape_idscope {w : JVal} {sg : CutSet.Signal} (h : CutSet.cutShape w = .ok sg) :
    isUuid sg.id = true ∧ blen sg.scope ≤ 200 ∧ scopeValid sg.scope = true := by
  obtain ⟨_, _, _, h1, h2, h3⟩ := Except.ok_of_triple (cutShape_spec w) h
  refine ⟨h1, ?_⟩
  rw [h3]
  cases hv : ((w.get "signal").get "scope").asStr? with
  | none => rw [hv] at h2; cases h2
  | some x =>
    rw [hv] at h2
    simp only [Option.any_some, Bool.and_eq_true, decide_eq_true_eq] at h2
    have : ((w.get "signal").get "scope").text = x := by simp [JVal.text, hv]
    rw [this]; exact h2

/-- `cut_signers`: the roles a signer of a cut can have. -/
@[spec] theorem cutSigners_spec cr st pins facts w a t :
    ⦃⌜True⌝⦄ CutSet.cutSigners cr st pins facts w a t
    ⦃post⟨fun l _ => ⌜∀ s ∈ l, s.role ∈ ["owner", "authority", "command-center"] ∧
      (s.src = .root → s.role = "authority")⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.cutSigners]
  all_goals (intro s hs; simp (config := {zetaDelta := true}) only [] at *)
  all_goals (simp only [List.mem_append, List.mem_map, List.mem_cons, List.mem_nil_iff, List.nil_append] at hs)
  all_goals grind

@[spec] theorem judgeHead_spec cr root h :
    ⦃⌜True⌝⦄ judgeHead cr root h ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

/-- `judge_inclusion`: an index below 2^53. -/
@[spec] theorem judgeInclusion_spec cr root inc :
    ⦃⌜True⌝⦄ judgeInclusion cr root inc
    ⦃post⟨fun r _ => ⌜r.index < 2 ^ 53⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [judgeInclusion]
  all_goals simp_all [Option.filter_eq_some_iff]

@[spec] theorem judgeAlone_inclusion cr root inc :
    ⦃⌜True⌝⦄ judgeAlone (judgeInclusion cr root inc)
    ⦃post⟨fun r _ => ⌜r.index < 2 ^ 53 ∧ ∃ h, (judgeInclusion cr root inc).run0 = (.ok r, h)⌝, fun _ _ => ⌜True⌝⟩⦄ :=
  judgeAlone_triple (judgeInclusion_spec cr root inc)

/-- `logged`: a log index below 2^53. -/
@[spec] theorem logged_spec cr pins w k :
    ⦃⌜True⌝⦄ CutSet.logged cr pins w k
    ⦃post⟨fun r _ => ⌜r.all (· < 2 ^ 53) = true⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.logged, JM.ok?]
  all_goals simp_all

-- ---------------------------------------------------------------- the invariant

def KIND3 : List String := ["brain-off", "revoke-model", "revoke-use"]
def ROLES : List String := ["owner", "authority", "command-center", "system"]

/-- What every cut in force is. -/
structure CutOk (rooted : Bool) (sys : String) (e : CutEntry) : Prop where
  kind : e.kind ∈ KIND3
  role : e.role ∈ ROLES
  trip : e.trip = true → e.role = "command-center"
  /-- The system's own cut: no key, `brain-off`, `controlled`, with a reason of rule 9.6. -/
  system : e.role = "system" → e.key = "" ∧ e.kind = "brain-off" ∧ e.category = "controlled" ∧
    OWN_WHY.contains e.why = true
  liftKey : e.liftKey = ""
  category : e.category ∈ CATS
  /-- Rule 11: a broad cut, a wide cut and a cut authority's cut are never `hard`. -/
  gentle : (e.broad = true ∨ e.wide = true ∨ e.role = "authority") → e.category ≠ "hard"
  /-- Rule 10.1: wide is a cut authority's cut under a root. -/
  wide : e.wide = true → e.role = "authority" ∧ rooted = true
  /-- Rule 10.3: a wide cut without its log is provisional. -/
  unlogged : e.wide = true → e.logIndex = none → e.provisionalLeftMs.isSome = true
  /-- Rule 10.5: without a root every cut but the owner's and the system's own is provisional. -/
  rootless : rooted = false → e.role ≠ "owner" → e.role ≠ "system" → e.provisionalLeftMs.isSome = true
  provWide : rooted = true → e.provisionalLeftMs.isSome = true → e.wide = true ∨ e.role = "command-center"
  /-- Rules 10.3, 10.5: a provisional cut has at most 24 hours left. -/
  left : e.provisionalLeftMs.all (· ≤ PROVISIONAL_MS) = true
  logIndex : e.logIndex.all (· < 2 ^ 53) = true
  limitProv : e.limitProvisional = true → e.provisionalLeftMs.isSome = true
  /-- The recorded breadth is the scope's (rule 10.1). -/
  broadScope : e.role ≠ "system" → e.broad = broad e.scope
  /-- A cut's ID is a lower-case UUID (rules 8, 9.6). -/
  uuid : isUuid e.id = true
  /-- A signer's cut names a scope in the switch's grammar, at most 200 bytes (rule 8). -/
  scope : e.role ≠ "system" → blen e.scope ≤ 200 ∧ scopeValid e.scope = true
  /-- The system's own cut has scope `device:<system id>` (rule 13). -/
  sysScope : e.role = "system" → e.scope = "device:" ++ sys
  /-- Under a root the Command Center's cut key cuts no broad scope (rule 10.1). -/
  ccNarrow : rooted = true → e.role = "command-center" → e.broad = false
  /-- Rule 10.5: a Command Center cut, with or without a root, is provisional. -/
  ccLapse : e.role = "command-center" → e.provisionalLeftMs.isSome = true

/-- A lasting, unconfirmed wide cut in force by key `k` (the first limit of rule 11). -/
def lastingUnconfirmed (k : String) (c : CutEntry) : Bool :=
  c.key == k && c.wide && c.provisionalLeftMs.isNone && c.confirmers.isEmpty

/-- A 30-day limit record of a lasting wide cut by key `k` (the second limit of rule 11). -/
def lastingRecord (k : String) (h : WideItem) : Bool := h.key == k && h.lasting

/-- A 30-day limit record of an unlogged wide cut by key `k` (rules 10.5 and 11). -/
def unloggedRecord (k : String) (h : WideItem) : Bool := h.key == k && !h.logged

/-- What every reachable cut set is. -/
structure InvCS (rooted : Bool) (sys : String) (st : CutSet) : Prop where
  cap : st.cap = none
  ids : IdsUnique st.cuts
  cuts : ∀ e ∈ st.cuts, CutOk rooted sys e
  one : ∀ k, (st.cuts.filter (lastingUnconfirmed k)).length ≤ 1
  three : ∀ k, (st.wideHistory.filter (lastingRecord k)).length ≤ WIDE_PER_30_DAYS
  unlogged : ∀ k, (st.wideHistory.filter (unloggedRecord k)).length ≤ 1
  recs : (st.wideHistory.map (fun h => (h.key, h.id))).Nodup
  young : ∀ h ∈ st.wideHistory, h.ageMs < DAYS_30_MS

theorem InvCS.of_eq {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (h1 : st'.cuts = st.cuts)
    (h2 : st'.wideHistory = st.wideHistory) (h3 : st'.cap = st.cap) : InvCS r sy st' := by
  obtain ⟨a, b, c, d, e, f, g, i⟩ := h
  exact ⟨h3 ▸ a, h1 ▸ b, h1 ▸ c, h1 ▸ d, h2 ▸ e, h2 ▸ f, h2 ▸ g, h2 ▸ i⟩

-- ---------------------------------------------------------------- list facts

theorem length_filter_map_le {α} (l : List α) (f : α → α) (p : α → Bool) (h : ∀ a ∈ l, p (f a) = true → p a = true) :
    ((l.map f).filter p).length ≤ (l.filter p).length := by
  induction l with
  | nil => simp
  | cons a l ih =>
    simp only [List.map_cons, List.filter_cons]
    have ih' := ih (fun x hx => h x (List.mem_cons_of_mem a hx))
    by_cases h1 : p (f a) = true
    · have h2 := h a (List.mem_cons_self) h1
      simp [h1, h2]; omega
    · by_cases h2 : p a = true
      · simp [h1, h2]; omega
      · simp [h1, h2]; omega

theorem length_filter_sublist {α} {l l' : List α} (h : l'.Sublist l) (p : α → Bool) :
    (l'.filter p).length ≤ (l.filter p).length := (h.filter p).length_le

theorem IdsUnique.sublist {l l' : List CutEntry} (h : IdsUnique l) (hs : l'.Sublist l) : IdsUnique l' :=
  List.Nodup.sublist (hs.map _) h

theorem IdsUnique.map {l : List CutEntry} (h : IdsUnique l) (f : CutEntry → CutEntry) (hf : ∀ c ∈ l, (f c).id = c.id) :
    IdsUnique (l.map f) := by
  unfold IdsUnique at *
  rw [List.map_map]
  have : List.map ((·.id) ∘ f) l = List.map (·.id) l := List.map_congr_left (fun c hc => by simp [hf c hc])
  rw [this]; exact h

theorem nodup_map_eq {α β} {l : List α} {f g : α → β} (h : (l.map f).Nodup) (hfg : ∀ a ∈ l, g a = f a) :
    (l.map g).Nodup := by
  rw [List.map_congr_left hfg]; exact h

theorem len_filter_map_le_add {α} (l : List α) (f : α → α) (p q : α → Bool)
    (h : ∀ a ∈ l, p (f a) = true → (p a = true ∧ q a = false) ∨ q a = true) :
    ((l.map f).filter p).length ≤ (l.filter (fun a => p a && !q a)).length + (l.filter q).length := by
  induction l with
  | nil => simp
  | cons a l ih =>
    have ih' := ih (fun x hx => h x (List.mem_cons_of_mem a hx))
    have ha := h a List.mem_cons_self
    simp only [List.map_cons, List.filter_cons]
    by_cases h1 : p (f a) = true <;> by_cases h2 : p a = true <;> by_cases h3 : q a = true <;>
      simp_all <;> omega

theorem len_filter_append {α} (l : List α) (x : α) (p : α → Bool) :
    ((l ++ [x]).filter p).length = (l.filter p).length + (if p x then 1 else 0) := by
  simp [List.filter_append, List.filter_cons]; split <;> simp

theorem len_filter_congr {α} (l : List α) (p q : α → Bool) (h : ∀ a ∈ l, p a = q a) :
    (l.filter p).length = (l.filter q).length := by
  rw [List.filter_congr h]

theorem len_filter_eq_zero {α} (l : List α) (p : α → Bool) (h : ∀ a ∈ l, p a = false) :
    (l.filter p).length = 0 := by
  simp only [List.length_eq_zero_iff, List.filter_eq_nil_iff]; intro a ha; simp [h a ha]

/-- In a list whose `(key, id)` pairs are distinct, at most one has a given pair. -/
theorem len_filter_pair_le_one (l : List WideItem) (k i : String) (h : (l.map (fun h => (h.key, h.id))).Nodup) :
    (l.filter (fun h => h.key == k && h.id == i)).length ≤ 1 := by
  induction l with
  | nil => simp
  | cons a l ih =>
    simp only [List.map_cons, List.nodup_cons, List.mem_map] at h
    have ih' := ih h.2
    simp only [List.filter_cons]
    by_cases ha : (a.key == k && a.id == i) = true
    · simp only [ha, ↓reduceIte, List.length_cons]
      have : (l.filter (fun h => h.key == k && h.id == i)).length = 0 := by
        apply len_filter_eq_zero; intro b hb
        cases hc : (b.key == k && b.id == i)
        · rfl
        · exfalso
          simp only [Bool.and_eq_true, beq_iff_eq] at hc ha
          exact h.1 ⟨b, hb, by rw [hc.1, hc.2, ha.1, ha.2]⟩
      omega
    · have ha' : (a.key == k && a.id == i) = false := by simpa using ha
      simp only [ha', Bool.false_eq_true, ↓reduceIte]; exact ih'

theorem len_filter_id_le_one (l : List CutEntry) (i : String) (h : IdsUnique l) :
    (l.filter (fun x => x.id == i)).length ≤ 1 := by
  induction l with
  | nil => simp
  | cons a l ih =>
    simp only [IdsUnique, List.map_cons, List.nodup_cons, List.mem_map] at h
    have ih' := ih h.2
    simp only [List.filter_cons]
    by_cases ha : (a.id == i) = true
    · simp only [ha, ↓reduceIte, List.length_cons]
      have : (l.filter (fun x => x.id == i)).length = 0 := by
        apply len_filter_eq_zero; intro b hb
        cases hc : (b.id == i)
        · rfl
        · exfalso; simp only [beq_iff_eq] at hc ha; exact h.1 ⟨b, hb, by rw [hc, ha]⟩
      omega
    · have ha' : (a.id == i) = false := by simpa using ha
      simp only [ha', Bool.false_eq_true, ↓reduceIte]; exact ih'

/-- The 30-day limit record of a cut, as `apply_cut_inner` keeps it (one per ID, rule 11). -/
def wideUpdate (wh : List WideItem) (key id : String) (logged lasting : Bool) : List WideItem :=
  if wh.any (fun h => h.key == key && h.id == id) then
    wh.map fun h => if h.key == key && h.id == id then { h with lasting := h.lasting || lasting } else h
  else wh ++ [{ key, id, ageMs := 0, logged, lasting }]

theorem wideUpdate_inv (wh : List WideItem) (key id : String) (logged lasting : Bool)
    (hrecs : (wh.map (fun h => (h.key, h.id))).Nodup) (hyoung : ∀ h ∈ wh, h.ageMs < DAYS_30_MS)
    (hthree : ∀ k, (wh.filter (lastingRecord k)).length ≤ WIDE_PER_30_DAYS)
    (hunl : ∀ k, (wh.filter (unloggedRecord k)).length ≤ 1)
    (h3 : lasting = true → (wh.filter (fun h => h.key == key && h.lasting && h.id != id)).length < WIDE_PER_30_DAYS)
    (hU : logged = false → wh.any (fun h => h.key == key && h.id == id) = false →
      wh.any (fun h => h.key == key && !h.logged) = false) :
    let W := wideUpdate wh key id logged lasting
    (W.map (fun h => (h.key, h.id))).Nodup ∧ (∀ h ∈ W, h.ageMs < DAYS_30_MS) ∧
      (∀ k, (W.filter (lastingRecord k)).length ≤ WIDE_PER_30_DAYS) ∧
      (∀ k, (W.filter (unloggedRecord k)).length ≤ 1) := by
  intro W
  unfold W wideUpdate
  by_cases hany : wh.any (fun h => h.key == key && h.id == id) = true
  · simp only [hany, ite_true]
    refine ⟨?_, ?_, ?_, ?_⟩
    · rw [List.map_map]; apply nodup_map_eq hrecs; intro a _; simp only [Function.comp]; split <;> rfl
    · intro h hh; simp only [List.mem_map] at hh; obtain ⟨a, ha, rfl⟩ := hh; split <;> exact hyoung a ha
    · intro k
      have hle := len_filter_map_le_add wh
        (fun h => if (h.key == key && h.id == id) = true then { h with lasting := h.lasting || lasting } else h)
        (lastingRecord k) (fun h => h.key == key && h.id == id)
        (by intro a _ hp; by_cases hq : (a.key == key && a.id == id) = true
            · exact Or.inr hq
            · left; have hq' : (a.key == key && a.id == id) = false := by simpa using hq
              simp only [hq', Bool.false_eq_true, ↓reduceIte] at hp; exact ⟨hp, by simpa using hq⟩)
      have hone := len_filter_pair_le_one wh key id hrecs
      by_cases hk : k = key
      · subst hk
        by_cases hl : lasting = true
        · have := h3 hl
          have : (wh.filter (fun a => lastingRecord k a && !(a.key == k && a.id == id))).length =
              (wh.filter (fun h => h.key == k && h.lasting && h.id != id)).length := by
            apply len_filter_congr; intro a _
            simp only [lastingRecord, bne]
            cases a.key == k <;> cases a.lasting <;> cases a.id == id <;> rfl
          omega
        · have : ((wh.map fun h => if (h.key == k && h.id == id) = true then
                { h with lasting := h.lasting || lasting } else h).filter (lastingRecord k)).length =
              (wh.filter (lastingRecord k)).length := by
            rw [List.filter_map]; simp only [List.length_map]
            apply len_filter_congr; intro a _
            simp only [Function.comp, lastingRecord]; split <;> simp_all
          rw [this]; exact hthree k
      · have : ((wh.map fun h => if (h.key == key && h.id == id) = true then
              { h with lasting := h.lasting || lasting } else h).filter (lastingRecord k)).length =
            (wh.filter (lastingRecord k)).length := by
          rw [List.filter_map]; simp only [List.length_map]
          apply len_filter_congr; intro a _
          simp only [Function.comp, lastingRecord]; split
          · rename_i hq; simp only [Bool.and_eq_true, beq_iff_eq] at hq
            have hb : (key == k) = false := by simp [Ne.symm hk]
            simp [hq.1, hb]
          · rfl
        rw [this]; exact hthree k
    · intro k
      have : ((wh.map fun h => if (h.key == key && h.id == id) = true then
            { h with lasting := h.lasting || lasting } else h).filter (unloggedRecord k)).length =
          (wh.filter (unloggedRecord k)).length := by
        rw [List.filter_map]; simp only [List.length_map]
        apply len_filter_congr; intro a _
        simp only [Function.comp, unloggedRecord]; split <;> rfl
      rw [this]; exact hunl k
  · have hany' : wh.any (fun h => h.key == key && h.id == id) = false := by simpa using hany
    simp only [hany', Bool.false_eq_true, ite_false]
    refine ⟨?_, ?_, ?_, ?_⟩
    · simp only [List.map_append, List.map_cons, List.map_nil]
      rw [List.nodup_append]
      refine ⟨hrecs, by simp, ?_⟩
      intro a ha b hb; simp only [List.mem_singleton] at hb; subst hb
      simp only [List.mem_map] at ha; obtain ⟨x, hx, rfl⟩ := ha
      intro heq; simp only [Prod.mk.injEq] at heq
      simp only [List.any_eq_false, Bool.and_eq_true, beq_iff_eq, not_and] at hany'
      exact hany' x hx heq.1 heq.2
    · intro h hh; simp only [List.mem_append, List.mem_singleton] at hh
      rcases hh with hh | rfl
      · exact hyoung h hh
      · simp [DAYS_30_MS]
    · intro k
      rw [len_filter_append]
      by_cases hk : k = key
      · subst hk
        by_cases hl : lasting = true
        · have := h3 hl
          have : (wh.filter (lastingRecord k)).length =
              (wh.filter (fun h => h.key == k && h.lasting && h.id != id)).length := by
            apply len_filter_congr; intro a ha
            simp only [List.any_eq_false, Bool.and_eq_true, beq_iff_eq, not_and] at hany'
            simp only [lastingRecord]
            by_cases h1 : a.key = k
            · have := hany' a ha h1; simp [h1, this]
            · simp [h1]
          simp [lastingRecord, hl]; omega
        · have := hthree k; simp [lastingRecord, hl]; omega
      · have := hthree k; simp [lastingRecord, Ne.symm hk]; omega
    · intro k
      rw [len_filter_append]
      by_cases hk : k = key
      · subst hk
        by_cases hlog : logged = false
        · have hno := hU hlog hany'
          have h0 : (wh.filter (unloggedRecord k)).length = 0 := by
            apply len_filter_eq_zero; intro a ha
            simp only [List.any_eq_false] at hno; simpa [unloggedRecord] using hno a ha
          have h1 : (if unloggedRecord k { key := k, id, ageMs := 0, logged, lasting } = true then 1 else 0) ≤ 1 := by
            split <;> omega
          omega
        · have := hunl k
          have hl : logged = true := by cases logged <;> simp_all
          have h0 : (if unloggedRecord k { key := k, id, ageMs := 0, logged, lasting } = true then 1 else 0) = 0 := by
            simp [unloggedRecord, hl]
          omega
      · have := hunl k; simp [unloggedRecord, Ne.symm hk]; omega

-- ---------------------------------------------------------------- the ways a cut changes the cut set

theorem overLimits_false {st : CutSet} {k i : String} (h : st.overLimits k i = false) :
    (∀ c ∈ st.cuts, c.id ≠ i → lastingUnconfirmed k c = false) ∧
    (st.wideHistory.filter (fun h => h.key == k && h.lasting && h.id != i)).length < WIDE_PER_30_DAYS := by
  simp only [CutSet.overLimits, Bool.or_eq_false_iff, decide_eq_false_iff_not, Nat.not_le] at h
  refine ⟨?_, h.2⟩
  intro c hc hid
  have := h.1
  simp only [List.any_eq_false] at this
  have := this c hc
  simp only [lastingUnconfirmed]
  cases h1 : (c.key == k) <;> cases h2 : c.wide <;> cases h3 : c.provisionalLeftMs.isNone <;>
    cases h4 : c.confirmers.isEmpty <;> simp_all [bne]

/-- A new cut in force (`Applied::Cut`). -/
theorem inv_new {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (e : CutEntry) (logged : Bool)
    (hcuts : st'.cuts = st.cuts ++ [e]) (hcap : st'.cap = st.cap)
    (hid : ∀ c ∈ st.cuts, c.id ≠ e.id) (hok : CutOk r sy e)
    (hW : (st'.wideHistory = st.wideHistory ∧ e.wide = false) ∨
      (st'.wideHistory = wideUpdate st.wideHistory e.key e.id logged e.provisionalLeftMs.isNone ∧
        (e.provisionalLeftMs.isNone = true → st.overLimits e.key e.id = false) ∧
        (logged = false → st.wideHistory.any (fun h => h.key == e.key && h.id == e.id) = false →
          st.wideHistory.any (fun h => h.key == e.key && !h.logged) = false))) :
    InvCS r sy st' := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  have hcuts' : ∀ c ∈ st'.cuts, CutOk r sy c := by
    rw [hcuts]; intro c hc; simp only [List.mem_append, List.mem_singleton] at hc
    rcases hc with hc | rfl
    · exact hok0 c hc
    · exact hok
  have hone' : ∀ k, (st'.cuts.filter (lastingUnconfirmed k)).length ≤ 1 := by
    intro k; rw [hcuts, len_filter_append]
    by_cases hl : lastingUnconfirmed k e = true
    · have hk : e.key = k ∧ e.wide = true ∧ e.provisionalLeftMs.isNone = true := by
        simp only [lastingUnconfirmed, Bool.and_eq_true, beq_iff_eq] at hl; exact ⟨hl.1.1.1, hl.1.1.2, hl.1.2⟩
      rcases hW with ⟨_, hw⟩ | ⟨_, hov, _⟩
      · rw [hk.2.1] at hw; cases hw
      · have := (overLimits_false (hov hk.2.2)).1
        have h0 : (st.cuts.filter (lastingUnconfirmed k)).length = 0 := by
          apply len_filter_eq_zero; intro c hc; rw [← hk.1]; exact this c hc (hid c hc)
        simp [hl, h0]
    · have := hone0 k; simp only [hl]; simp; omega
  rcases hW with ⟨hw, _⟩ | ⟨hw, hov, hU⟩
  · exact ⟨hcap ▸ hc0, by
      rw [hcuts]; unfold IdsUnique; simp only [List.map_append, List.map_cons, List.map_nil]
      rw [List.nodup_append]; refine ⟨hu0, by simp, ?_⟩
      intro a ha b hb; simp at hb; subst hb; simp only [List.mem_map] at ha
      obtain ⟨c, hc, rfl⟩ := ha; exact hid c hc,
      hcuts', hone', hw ▸ hthree0, hw ▸ hunl0, hw ▸ hrecs0, hw ▸ hyoung0⟩
  · have := wideUpdate_inv st.wideHistory e.key e.id logged e.provisionalLeftMs.isNone hrecs0 hyoung0 hthree0
      hunl0 (fun hl => (overLimits_false (hov hl)).2) hU
    simp only at this
    obtain ⟨a1, a2, a3, a4⟩ := this
    refine ⟨hcap ▸ hc0, ?_, hcuts', hone', hw ▸ a3, hw ▸ a4, hw ▸ a1, hw ▸ a2⟩
    rw [hcuts]; unfold IdsUnique; simp only [List.map_append, List.map_cons, List.map_nil]
    rw [List.nodup_append]; refine ⟨hu0, by simp, ?_⟩
    intro a ha b hb; simp at hb; subst hb; simp only [List.mem_map] at ha
    obtain ⟨c, hc, rfl⟩ := ha; exact hid c hc

/-- A confirmation (`Applied::Confirmed`, rule 10.4): the cut gains a confirmer. -/
theorem inv_confirm {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (t : CutEntry) (ht : t ∈ st.cuts) (k : String)
    (p : CutEntry → Bool) (hp : ∀ c, p c = true → c.id = t.id)
    (hcuts : st'.cuts = st.cuts.map (fun c => if p c = true then
      { t with epoch := t.epoch + 1, confirmers := t.confirmers ++ [k] } else c))
    (hwh : st'.wideHistory = st.wideHistory) (hcap : st'.cap = st.cap) : InvCS r sy st' := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  have hsame : ∀ c ∈ st.cuts, p c = true → c = t := fun c hc hpc => hu0.eq hc ht (hp c hpc)
  refine ⟨hcap ▸ hc0, ?_, ?_, ?_, hwh ▸ hthree0, hwh ▸ hunl0, hwh ▸ hrecs0, hwh ▸ hyoung0⟩
  · rw [hcuts]; apply hu0.map; intro c hc; split
    · rename_i hpc; exact (hsame c hc hpc) ▸ rfl
    · rfl
  · rw [hcuts]; intro c hc; simp only [List.mem_map] at hc; obtain ⟨c0, hc0', rfl⟩ := hc
    split
    · have := hok0 t ht
      exact ⟨this.kind, this.role, this.trip, this.system, this.liftKey, this.category, this.gentle, this.wide,
        this.unlogged, this.rootless, this.provWide, this.left, this.logIndex, this.limitProv, this.broadScope,
        this.uuid, this.scope, this.sysScope, this.ccNarrow, this.ccLapse⟩
    · exact hok0 c0 hc0'
  · intro k'; rw [hcuts]
    have := hone0 k'
    have hle := length_filter_map_le st.cuts
      (fun c => if p c = true then { t with epoch := t.epoch + 1, confirmers := t.confirmers ++ [k] } else c)
      (lastingUnconfirmed k') (by
        intro a ha hl; split at hl
        · simp [lastingUnconfirmed] at hl
        · exact hl)
    omega

/-- A provisional wide cut upgraded by its logged version (rule 10.3). -/
theorem inv_upgrade {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (c : CutEntry) (hc : c ∈ st.cuts) (i k : String)
    (hi : c.id = i) (hk : c.key = k) (li : Option Nat) (hli : li.isSome = true) (hli' : li.all (· < 2 ^ 53) = true)
    (hwide : c.wide = true) (hprov : c.provisionalLeftMs.isSome = true) (hlim : c.limitProvisional = false)
    (hover : st.overLimits k i = false) (hrooted : r = true)
    (hcuts : st'.cuts = st.cuts.map (fun x => if x.id == i then
      { c with provisionalLeftMs := none, logIndex := li } else x))
    (hwh : st'.wideHistory = st.wideHistory.map (fun h => if h.id == i && h.key == k then
      { h with lasting := true } else h))
    (hcap : st'.cap = st.cap) : InvCS r sy st' := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  subst hi hk
  have hsame : ∀ x ∈ st.cuts, x.id = c.id → x = c := fun x hx hid => hu0.eq hx hc hid
  have hokc := hok0 c hc
  have hov := overLimits_false hover
  refine ⟨hcap ▸ hc0, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · rw [hcuts]; apply hu0.map; intro x hx; split
    · rename_i hpx; simp only [beq_iff_eq] at hpx; simp [hpx]
    · rfl
  · rw [hcuts]; intro x hx; simp only [List.mem_map] at hx; obtain ⟨x0, hx0, rfl⟩ := hx
    split
    · refine ⟨hokc.kind, hokc.role, hokc.trip, hokc.system, hokc.liftKey, hokc.category, hokc.gentle, hokc.wide,
        ?_, ?_, ?_, by simp, hli', ?_, hokc.broadScope, hokc.uuid, hokc.scope, hokc.sysScope, hokc.ccNarrow,
        by intro hr; simp only at hr; rw [(hokc.wide hwide).1] at hr; simp at hr⟩
      · intro _ hn; simp at hn; rw [hn] at hli; cases hli
      · intro hr; rw [hrooted] at hr; cases hr
      · intro _ hn; simp at hn
      · intro hl; simp [hlim] at hl
    · exact hok0 x0 hx0
  · intro k'; rw [hcuts]
    by_cases hkk : k' = c.key
    · subst hkk
      have hle := len_filter_map_le_add st.cuts
        (fun x => if (x.id == c.id) = true then { c with provisionalLeftMs := none, logIndex := li } else x)
        (lastingUnconfirmed c.key) (fun x => x.id == c.id)
        (by intro a _ hl; by_cases hq : (a.id == c.id) = true
            · exact Or.inr hq
            · left; simp only [hq] at hl; simp [hq] at hl ⊢; exact hl)
      have h0 : (st.cuts.filter (fun a => lastingUnconfirmed c.key a && !(a.id == c.id))).length = 0 := by
        apply len_filter_eq_zero; intro a ha
        by_cases hq : a.id = c.id
        · simp [hq]
        · simp [hov.1 a ha hq]
      have h1 := len_filter_id_le_one st.cuts c.id hu0
      omega
    · have := hone0 k'
      have hle := length_filter_map_le st.cuts
        (fun x => if (x.id == c.id) = true then { c with provisionalLeftMs := none, logIndex := li } else x)
        (lastingUnconfirmed k') (by
          intro a _ hl; split at hl
          · exfalso; apply hkk; simp [lastingUnconfirmed] at hl; grind
          · exact hl)
      omega
  · intro k'; rw [hwh]
    by_cases hkk : k' = c.key
    · subst hkk
      have hle := len_filter_map_le_add st.wideHistory
        (fun h => if (h.id == c.id && h.key == c.key) = true then { h with lasting := true } else h)
        (lastingRecord c.key) (fun h => h.key == c.key && h.id == c.id)
        (by intro a _ hl; by_cases hq : (a.key == c.key && a.id == c.id) = true
            · exact Or.inr hq
            · left
              have hq' : (a.id == c.id && a.key == c.key) = false := by
                simp only [Bool.and_eq_true, beq_iff_eq, not_and] at hq; simp only [Bool.and_eq_false_iff, bne]
                by_cases h1 : a.key = c.key <;> simp_all
              simp only [hq', Bool.false_eq_true, ↓reduceIte] at hl
              exact ⟨hl, by simpa using hq⟩)
      have h0 : (st.wideHistory.filter (fun a => lastingRecord c.key a && !(a.key == c.key && a.id == c.id))).length =
          (st.wideHistory.filter (fun h => h.key == c.key && h.lasting && h.id != c.id)).length := by
        apply len_filter_congr; intro a _
        simp only [lastingRecord, bne]
        cases a.key == c.key <;> cases a.lasting <;> cases a.id == c.id <;> rfl
      have h1 := len_filter_pair_le_one st.wideHistory c.key c.id hrecs0
      have h2 := hov.2
      simp only [WIDE_PER_30_DAYS] at *
      omega
    · have := hthree0 k'
      have hle := length_filter_map_le st.wideHistory
        (fun h => if (h.id == c.id && h.key == c.key) = true then { h with lasting := true } else h)
        (lastingRecord k') (by
          intro a _ hl; split at hl
          · rename_i hq; simp only [Bool.and_eq_true, beq_iff_eq] at hq
            simp [lastingRecord, hq.2] at hl; exact absurd hl.symm hkk
          · exact hl)
      omega
  · intro k'; rw [hwh]
    have := hunl0 k'
    have : ((st.wideHistory.map (fun h => if (h.id == c.id && h.key == c.key) = true then
        { h with lasting := true } else h)).filter (unloggedRecord k')).length =
        (st.wideHistory.filter (unloggedRecord k')).length := by
      rw [List.filter_map]; simp only [List.length_map]
      apply len_filter_congr; intro a _; simp only [Function.comp, unloggedRecord]; split <;> rfl
    omega
  · rw [hwh, List.map_map]; apply nodup_map_eq hrecs0; intro a _; simp only [Function.comp]; split <;> rfl
  · rw [hwh]; intro x hx; simp only [List.mem_map] at hx; obtain ⟨a, ha, rfl⟩ := hx
    split <;> exact hyoung0 a ha

-- ---------------------------------------------------------------- a new cut's facts

theorem role_of {l : List CutSet.Signer} {x : CutSet.Signer}
    (h : ∀ s ∈ l, s.role ∈ ["owner", "authority", "command-center"] ∧ (s.src = .root → s.role = "authority"))
    (hx : x ∈ l) : x.role ∈ ["owner", "authority", "command-center"] := (h x hx).1

theorem role_of_filter {l : List CutSet.Signer} {x : CutSet.Signer} {p : CutSet.Signer → Bool}
    (h : ∀ s ∈ l, s.role ∈ ["owner", "authority", "command-center"] ∧ (s.src = .root → s.role = "authority"))
    (hx : x ∈ l.filter p) : x.role ∈ ["owner", "authority", "command-center"] := (h x (List.mem_filter.1 hx).1).1

theorem find_none_of_eq {l : List CutEntry} {i : String} (h : l.find? (fun x => x.id == i) = none) :
    ∀ c ∈ l, c.id ≠ i := by
  intro c hc heq; rw [List.find?_eq_none] at h; have := h c hc; simp [heq] at this

theorem find_none_of_forall {l : List CutEntry} {i : String}
    (h : ∀ c, l.find? (fun x => x.id == i) = some c → False) : ∀ c ∈ l, c.id ≠ i := by
  apply find_none_of_eq
  cases hf : l.find? (fun x => x.id == i) with
  | none => rfl
  | some c => exact absurd hf (h c)

theorem cutCategory_mem {asked : Option String} (h : asked.all (· ∈ CATS) = true) (b w : Bool) (role : String) :
    CutSet.cutCategory asked b w role ∈ CATS := by
  unfold CutSet.cutCategory
  cases asked with
  | none => simp [CATS]
  | some a => simp at h; simp; split <;> simp_all [CATS]

theorem cutCategory_gentle (asked : Option String) (b w : Bool) (role : String)
    (h : b = true ∨ w = true ∨ role = "authority") : CutSet.cutCategory asked b w role ≠ "hard" := by
  unfold CutSet.cutCategory
  simp only
  split
  · simp
  · rename_i hn
    intro hh
    apply hn
    simp only [Bool.and_eq_true, beq_iff_eq, Bool.or_eq_true]
    exact ⟨hh, by rcases h with h | h | h <;> simp [h]⟩

-- ---------------------------------------------------------------- the same, on the parts

/-- `InvCS` on the three parts it reads. -/
def InvL (r : Bool) (sy : String) (cuts : List CutEntry) (wh : List WideItem) (cap : Option Capacity) : Prop :=
  InvCS r sy { cuts := cuts, wideHistory := wh, cap := cap }

theorem invCS_iff {r : Bool} {sy : String} {st : CutSet} : InvCS r sy st ↔ InvL r sy st.cuts st.wideHistory st.cap :=
  ⟨fun h => h.of_eq rfl rfl rfl, fun h => h.of_eq rfl rfl rfl⟩

theorem inv_confirmL {r : Bool} {sy : String} {st : CutSet} (h : InvCS r sy st) {t : CutEntry} (ht : t ∈ st.cuts) (k : String)
    {p : CutEntry → Bool} (hp : ∀ c, p c = true → c.id = t.id) :
    InvL r sy (st.cuts.map (fun c => if p c = true then
      { t with epoch := t.epoch + 1, confirmers := t.confirmers ++ [k] } else c)) st.wideHistory st.cap :=
  inv_confirm h t ht k p hp rfl rfl rfl

theorem inv_upgradeL {r : Bool} {sy : String} {st : CutSet} (h : InvCS r sy st) {c : CutEntry} (hc : c ∈ st.cuts) {i k : String}
    (hi : c.id = i) (hk : c.key = k) {li : Option Nat} (hli : li.isSome = true) (hli' : li.all (· < 2 ^ 53) = true)
    (hwide : c.wide = true) (hprov : c.provisionalLeftMs.isSome = true) (hlim : c.limitProvisional = false)
    (hover : st.overLimits k i = false) (hrooted : r = true) :
    InvL r sy (st.cuts.map (fun x => if (x.id == i) = true then
        { c with provisionalLeftMs := none, logIndex := li } else x))
      (st.wideHistory.map (fun h => if (h.id == i && h.key == k) = true then { h with lasting := true } else h))
      st.cap :=
  inv_upgrade h c hc i k hi hk li hli hli' hwide hprov hlim hover hrooted rfl rfl rfl

theorem inv_newL {r : Bool} {sy : String} {st : CutSet} (h : InvCS r sy st) (e : CutEntry) (add logged : Bool)
    (hid : ∀ c ∈ st.cuts, c.id ≠ e.id) (hok : CutOk r sy e)
    (hadd : add = false → e.wide = false)
    (hover : add = true → e.provisionalLeftMs.isNone = true → st.overLimits e.key e.id = false)
    (hU : add = true → logged = false → st.wideHistory.any (fun h => h.key == e.key && h.id == e.id) = false →
      st.wideHistory.any (fun h => h.key == e.key && !h.logged) = false) :
    InvL r sy (st.cuts ++ [e])
      (if add = true then wideUpdate st.wideHistory e.key e.id logged e.provisionalLeftMs.isNone else st.wideHistory)
      st.cap := by
  cases add with
  | false => exact inv_new h e logged rfl rfl hid hok (Or.inl ⟨rfl, hadd rfl⟩)
  | true => exact inv_new h e logged rfl rfl hid hok (Or.inr ⟨rfl, hover rfl, hU rfl⟩)

end HeartProofs.Props
