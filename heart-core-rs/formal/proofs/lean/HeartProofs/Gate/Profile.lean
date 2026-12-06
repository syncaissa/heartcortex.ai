-- SPDX-License-Identifier: Apache-2.0
/-!
# Product profiles only tighten (Part 8; Proposition 13 of the formal proofs plan)

The start-up check of the Rust Core 0.10.1, `problems_with` (profile.rs 216 to 293), the defaults it
writes, `apply_defaults` (profile.rs 343 to 382), and the numbers the Core then uses: the control lease
(authority.rs 119), `Heart-Valid-Until` (timing.rs 65), the arm window (hazard.rs 91), the brain lease
(brain.rs 595 to 599) and auto mode (brain.rs 611 to 613, with `offline_ceiling_sec`, profile.rs 168 to
176). The two profile files are `specification_heartcortex/Version1/profiles/1.0/mobile-robot.json` and
`space.json` (byte for byte the files the Core embeds, `heart-core-rs/spec/1.0/profiles/`).

Abstractions: a Card number is a natural number (the control lease in milliseconds, so 0.8 s is 800);
a Card member that is present but not a number is not modelled (the Core refuses it); the Card's
`autonomy.higher` areas are strings. Neither profile file sets `maxAutonomy`, so its check is modelled
but has nothing to bound here.
-/
namespace HeartProofs.Gate.Profile

/-- The parts of a profile the Core enforces (`profile.rs`, `Profile`). -/
structure Profile where
  name : String
  requiredModules : List String
  maxLeaseMs : Nat
  maxValidSec : Nat
  armWindowSec : Nat
  maxAutonomy : List (String × Nat)
  minWardenClass : Option Nat
  brainMaxLeaseSec : Option Nat
  offlineMaxSec : Option Nat
  preapproved : Bool
  deriving Repr

/-- `profiles/1.0/mobile-robot.json`. -/
def mobileRobot : Profile :=
  { name := "mobile-robot", requiredModules := ["authority", "safety", "motion", "zones", "permits"],
    maxLeaseMs := 1000, maxValidSec := 2, armWindowSec := 30, maxAutonomy := [],
    minWardenClass := some 3, brainMaxLeaseSec := some 60, offlineMaxSec := some 300, preapproved := false }

/-- `profiles/1.0/space.json`. -/
def space : Profile :=
  { name := "space", requiredModules := ["authority", "safety", "mission", "power", "redundancy", "recorder"],
    maxLeaseMs := 3600000, maxValidSec := 3600, armWindowSec := 300, maxAutonomy := [],
    minWardenClass := some 3, brainMaxLeaseSec := some 300, offlineMaxSec := some 86400, preapproved := true }

/-- Every profile this Core knows (`profile::known`). -/
def known : List Profile := [mobileRobot, space]

/-- The standard's own numbers (API Standard 6.3 rules 6.2 and 7.3, 7.4 rules 3 and 19.2; the maxima of
`profile.schema.json`). -/
def stdMaxArmSec : Nat := 300
def stdMaxValidSec : Nat := 3600
def stdBrainCeilingSec : Nat := 3600
def stdBrainCeilingPhysicalSec : Nat := 300
def stdOfflineCeilingSec : Nat := 86400

/-- **The profile files stay within the standard** (Part 8, Section 2, rule 4). -/
theorem files_within_standard : ∀ p ∈ known,
    p.armWindowSec ≤ stdMaxArmSec ∧ 5 ≤ p.armWindowSec ∧ p.maxValidSec ≤ stdMaxValidSec ∧
    (∀ b, p.brainMaxLeaseSec = some b → b ≤ stdBrainCeilingPhysicalSec) ∧
    (∀ o, p.offlineMaxSec = some o → o ≤ stdOfflineCeilingSec) := by
  intro p hp
  simp [known] at hp
  rcases hp with rfl | rfl <;>
    simp [mobileRobot, space, stdMaxArmSec, stdMaxValidSec, stdBrainCeilingPhysicalSec, stdOfflineCeilingSec]

/-- `card.brain`, when it is an object. -/
structure BrainCard where
  maxLeaseSec : Option Nat
  offlineMaxSec : Option Nat
  class_ : Option String
  deriving Repr

/-- The parts of a Card that the profile rules read. `physical`: the system has a physical capability. -/
structure Card where
  profiles : List String
  modules : List String
  maxLeaseMs : Option Nat
  maxValidSec : Option Nat
  armWindowSec : Option Nat
  level : Option Nat
  higher : List (Nat × List String)
  brain : Option BrainCard
  physical : Bool
  deriving Repr

/-- `class_rank`, profile.rs 84. -/
def classRank : String → Option Nat
  | "KS-0" => some 0 | "KS-1" => some 1 | "KS-2" => some 2 | "KS-3" => some 3 | _ => none

/-- The claimed profiles this Core knows, in Card order (`Rules::from_card`). -/
def claimedKnown (c : Card) : List Profile := c.profiles.filterMap (fun n => known.find? (·.name == n))

/-- `card.brain.class`, as the Core reads it: `KS-0` when absent. -/
def Card.brainClass (c : Card) : String := ((c.brain.bind (·.class_))).getD "KS-0"

/-- The problems that refuse the start, for one claimed profile (`problems_with`, profile.rs 239 to
290). -/
def problemsOf (c : Card) (p : Profile) : List String :=
  (p.requiredModules.filter (fun m => !c.modules.contains m)).map (fun _ => "requiredModules") ++
  (if c.maxLeaseMs.any (· > p.maxLeaseMs) then ["limits.maxLeaseSec"] else []) ++
  (if c.maxValidSec.any (· > p.maxValidSec) then ["limits.maxValidSec"] else []) ++
  (if c.armWindowSec.any (· > p.armWindowSec) then ["limits.armWindowSec"] else []) ++
  (p.maxAutonomy.flatMap fun (scope, ceiling) =>
    (if c.level.any (· > ceiling) then ["maxAutonomy"] else []) ++
    (c.higher.filterMap fun (l, areas) =>
      if l > ceiling && (scope == "system" || areas.contains scope) then some "maxAutonomy" else none)) ++
  (if c.modules.contains "brain" then
    (match p.brainMaxLeaseSec, c.brain.bind (·.maxLeaseSec) with
     | some most, some v => if v > most then ["brain.maxLeaseSec"] else []
     | _, _ => []) ++
    (match p.offlineMaxSec, c.brain.bind (·.offlineMaxSec) with
     | some most, some v => if v > most then ["brain.offlineMaxSec"] else []
     | _, _ => []) ++
    (match p.minWardenClass with
     | some min => if (classRank c.brainClass).any (fun r => 0 < r && r < min) then ["brain.minWardenClass"] else []
     | none => [])
   else [])

/-- With the `brain` module, a stated `card.brain.class` is one of KS-0 to KS-3 (core_impl.rs 912 to 919). -/
def classOk (c : Card) : Bool :=
  !c.modules.contains "brain" || (c.brain.bind (·.class_)).all (fun k => (classRank k).isSome)

/-- The Core starts with this Card (`Core::new`, core_impl.rs 745 to 753 and 912 to 919): no profile
problem refuses it, and its kill switch class is known. -/
def accepts (c : Card) : Prop := (claimedKnown c).flatMap (problemsOf c) = [] ∧ classOk c = true

/-- The smallest of the profiles' numbers and `d` (`min_f`, then `.min(standard)`). -/
def minWith (f : Profile → Nat) (ps : List Profile) (d : Nat) : Nat := ps.foldr (fun p a => min (f p) a) d

def minWithOpt (f : Profile → Option Nat) (ps : List Profile) (d : Nat) : Nat :=
  ps.foldr (fun p a => match f p with | some x => min x a | none => a) d

/-- `Rules::preapproved_steps`, profile.rs 311: pre-approved steps are selected when at least one known
profile is claimed and every claimed one selects them (`live` wins, Part 8, Section 3 rule 6). -/
def preapprovedSteps (c : Card) : Bool := !(claimedKnown c).isEmpty && (claimedKnown c).all (·.preapproved)

/-! ## The numbers in force, after `apply_defaults` -/

/-- The longest control lease, ms: the Card's, or the stricter of the profiles' and the standard's 60 s. -/
def effMaxLeaseMs (c : Card) : Nat := c.maxLeaseMs.getD (minWith (·.maxLeaseMs) (claimedKnown c) 60000)

/-- The longest `Heart-Valid-Until`, s: default 10. -/
def effMaxValidSec (c : Card) : Nat := c.maxValidSec.getD (minWith (·.maxValidSec) (claimedKnown c) 10)

/-- The arm window, s: default 30, clamped to 5 to 300 (hazard.rs 91). -/
def effArmWindowSec (c : Card) : Nat :=
  max 5 (min (c.armWindowSec.getD (minWith (·.armWindowSec) (claimedKnown c) 30)) 300)

/-- The longest brain lease, s (`card_lease_sec` and `max_lease_ms`, brain.rs 595 to 605): the Card's
`brain.maxLeaseSec`, or where it names none the smaller of the claimed profiles' and the standard's
300 (`brain_lease_default_sec`, profile.rs 342), with or without a `card.brain` object; never above 300
on a physical system or one of class KS-2 or KS-3, never above 3600. -/
def effBrainLeaseSec (c : Card) : Nat :=
  min ((c.brain.bind (·.maxLeaseSec)).getD (minWithOpt (·.brainMaxLeaseSec) (claimedKnown c) 300))
    (if c.physical || c.brainClass == "KS-2" || c.brainClass == "KS-3" then 300 else 3600)

/-- The smallest of a list, `d` when it is empty (`.min().unwrap_or(d)`). -/
def minList : List Nat → Nat → Nat
  | [], d => d
  | x :: xs, _ => xs.foldr min x

/-- `offline_ceiling_sec`, profile.rs 168 to 176: the strictest of each claimed name's ceiling (a known
profile's `offlineMaxSec`, else 3600), 3600 with none, never above 86400. -/
def offlineCeiling (c : Card) : Nat :=
  min (minList (c.profiles.map (fun n => ((known.find? (·.name == n)).bind (·.offlineMaxSec)).getD 3600)) 3600)
    86400

/-- Auto mode's longest time, s (brain.rs 611 to 613). -/
def effOfflineSec (c : Card) : Nat := min ((c.brain.bind (·.offlineMaxSec)).getD 0) (offlineCeiling c)

/-! ## Lemmas -/

theorem minWith_le (f : Profile → Nat) (ps : List Profile) (d : Nat) (p : Profile) (hp : p ∈ ps) :
    minWith f ps d ≤ f p := by
  induction ps with
  | nil => simp at hp
  | cons q ps ih =>
    simp only [minWith, List.foldr_cons] at *
    rcases List.mem_cons.mp hp with rfl | hp
    · exact Nat.min_le_left _ _
    · exact Nat.le_trans (Nat.min_le_right _ _) (ih hp)

theorem minWith_le_d (f : Profile → Nat) (ps : List Profile) (d : Nat) : minWith f ps d ≤ d := by
  induction ps with
  | nil => simp [minWith]
  | cons q ps ih => simp only [minWith, List.foldr_cons] at *; omega

theorem minWithOpt_le (f : Profile → Option Nat) (ps : List Profile) (d : Nat) (p : Profile) (hp : p ∈ ps)
    (x : Nat) (hx : f p = some x) : minWithOpt f ps d ≤ x := by
  induction ps with
  | nil => simp at hp
  | cons q ps ih =>
    simp only [minWithOpt, List.foldr_cons] at *
    rcases List.mem_cons.mp hp with rfl | hp
    · rw [hx]; exact Nat.min_le_left _ _
    · split
      · exact Nat.le_trans (Nat.min_le_right _ _) (ih hp)
      · exact ih hp

theorem foldr_min_le_init (xs : List Nat) (d : Nat) : xs.foldr min d ≤ d := by
  induction xs with
  | nil => simp
  | cons y ys ih => simp only [List.foldr_cons]; omega

theorem foldr_min_le (xs : List Nat) (d x : Nat) (hx : x ∈ xs) : xs.foldr min d ≤ x := by
  induction xs with
  | nil => simp at hx
  | cons y ys ih =>
    simp only [List.foldr_cons]
    rcases List.mem_cons.mp hx with rfl | hx
    · exact Nat.min_le_left _ _
    · exact Nat.le_trans (Nat.min_le_right _ _) (ih hx)

theorem minList_le (xs : List Nat) (d x : Nat) (hx : x ∈ xs) : minList xs d ≤ x := by
  cases xs with
  | nil => simp at hx
  | cons y ys =>
    simp only [minList]
    rcases List.mem_cons.mp hx with rfl | hx
    · exact foldr_min_le_init _ _
    · exact foldr_min_le _ _ _ hx

theorem claimed_name {c : Card} {p : Profile} (hp : p ∈ claimedKnown c) :
    p.name ∈ c.profiles ∧ known.find? (·.name == p.name) = some p := by
  simp only [claimedKnown, List.mem_filterMap] at hp
  obtain ⟨n, hn, hf⟩ := hp
  have := List.find?_some hf
  simp at this
  subst this
  exact ⟨hn, hf⟩

theorem claimed_known {c : Card} {p : Profile} (hp : p ∈ claimedKnown c) : p ∈ known := by
  simp only [claimedKnown, List.mem_filterMap] at hp
  obtain ⟨n, -, hf⟩ := hp
  exact List.mem_of_find?_eq_some hf

theorem accepts_each {c : Card} (h : accepts c) {p : Profile} (hp : p ∈ claimedKnown c) :
    problemsOf c p = [] := by
  have h := h.1
  rw [List.flatMap_eq_nil_iff] at h
  exact h p hp

/-! ## Proposition 13 -/

/-- **Proposition 13, Profiles only tighten** (formal proofs plan, Propositions table; Part 8, Section 3,
rules 2 to 4): "A configuration accepted under a profile is within both the profile and the standard."

For every Card the Core starts with and every standard profile it claims and this Core knows: every
required module is listed; the numbers in force are within the profile's (control lease, validity, arm
window, autonomy ceiling, auto mode, and with the `brain` module the brain lease) and within the
standard's (arm window 300 s, validity 3600 s, brain lease 3600 s and 300 s when physical, auto mode
24 h); and with the `brain` module its kill switch class is one of KS-0 to KS-3, and a class above KS-0
is at or above the profile's. (KS-0 is a system whose AI runs only in the cloud: under such a profile it
takes no lease for a local model, brain.rs 1071.) -/
theorem profiles_only_tighten (c : Card) (hacc : accepts c) (p : Profile) (hp : p ∈ claimedKnown c) :
    (∀ m ∈ p.requiredModules, m ∈ c.modules) ∧
    effMaxLeaseMs c ≤ p.maxLeaseMs ∧ effMaxValidSec c ≤ p.maxValidSec ∧ effArmWindowSec c ≤ p.armWindowSec ∧
    (∀ l, c.level = some l → ∀ sc ceil, (sc, ceil) ∈ p.maxAutonomy → l ≤ ceil) ∧
    (∀ most, p.offlineMaxSec = some most → effOfflineSec c ≤ most) ∧
    (c.modules.contains "brain" = true → ∀ most, p.brainMaxLeaseSec = some most → effBrainLeaseSec c ≤ most) ∧
    (c.modules.contains "brain" = true → ∃ r, classRank c.brainClass = some r ∧
      (0 < r → ∀ min, p.minWardenClass = some min → min ≤ r)) ∧
    effArmWindowSec c ≤ stdMaxArmSec ∧ effMaxValidSec c ≤ stdMaxValidSec ∧
    effBrainLeaseSec c ≤ stdBrainCeilingSec ∧ (c.physical = true → effBrainLeaseSec c ≤ stdBrainCeilingPhysicalSec) ∧
    effOfflineSec c ≤ stdOfflineCeilingSec := by
  have hpr := accepts_each hacc hp
  have hk := claimed_known hp
  obtain ⟨hA, h5, hV, -, -⟩ := files_within_standard p hk
  simp only [problemsOf, List.append_eq_nil_iff] at hpr
  obtain ⟨⟨⟨⟨⟨hmod, hlease⟩, hvalid⟩, harm⟩, haut⟩, hbrain⟩ := hpr
  -- each piece of the check
  have hmods : ∀ m ∈ p.requiredModules, m ∈ c.modules := by
    intro m hm
    have : m ∉ p.requiredModules.filter (fun m => !c.modules.contains m) := by
      intro h'; rw [List.map_eq_nil_iff] at hmod; rw [hmod] at h'; simp at h'
    simp at this; exact this hm
  have hL : effMaxLeaseMs c ≤ p.maxLeaseMs := by
    unfold effMaxLeaseMs
    cases hc : c.maxLeaseMs with
    | some v => simp [hc] at hlease; simpa using hlease
    | none => exact minWith_le _ _ _ p hp
  have hVv : effMaxValidSec c ≤ p.maxValidSec := by
    unfold effMaxValidSec
    cases hc : c.maxValidSec with
    | some v => simp [hc] at hvalid; simpa using hvalid
    | none => exact minWith_le _ _ _ p hp
  have hAr : effArmWindowSec c ≤ p.armWindowSec := by
    unfold effArmWindowSec
    cases hc : c.armWindowSec with
    | some v => simp [hc] at harm; simp; omega
    | none => have := minWith_le (·.armWindowSec) _ 30 p hp; simp; omega
  have hAut : ∀ l, c.level = some l → ∀ sc ceil, (sc, ceil) ∈ p.maxAutonomy → l ≤ ceil := by
    intro l hl sc ceil hm
    rw [List.flatMap_eq_nil_iff] at haut
    have := haut (sc, ceil) hm
    simp only [List.append_eq_nil_iff] at this
    have := this.1
    simp [hl] at this; omega
  have hOff : ∀ most, p.offlineMaxSec = some most → effOfflineSec c ≤ most := by
    intro most hm
    unfold effOfflineSec offlineCeiling
    have hn := claimed_name hp
    have hx : most ∈ c.profiles.map (fun n => ((known.find? (·.name == n)).bind (·.offlineMaxSec)).getD 3600) := by
      rw [List.mem_map]; exact ⟨p.name, hn.1, by rw [hn.2]; simp [hm]⟩
    have := minList_le _ 3600 most hx
    omega
  have hceil : effBrainLeaseSec c ≤
      (if (c.physical || c.brainClass == "KS-2" || c.brainClass == "KS-3") = true then 300 else 3600) := by
    unfold effBrainLeaseSec; exact Nat.min_le_right _ _
  refine ⟨hmods, hL, hVv, hAr, hAut, hOff, ?_, ?_, Nat.le_trans hAr hA, Nat.le_trans hVv hV, ?_, ?_, ?_⟩
  · intro hb most hm
    simp only [hb, ↓reduceIte, List.append_eq_nil_iff] at hbrain
    obtain ⟨⟨hb1, -⟩, -⟩ := hbrain
    have hle : effBrainLeaseSec c ≤
        (c.brain.bind (·.maxLeaseSec)).getD (minWithOpt (·.brainMaxLeaseSec) (claimedKnown c) 300) := by
      unfold effBrainLeaseSec; exact Nat.min_le_left _ _
    cases hv : c.brain.bind (·.maxLeaseSec) with
    | some v =>
      simp [hm, hv] at hb1
      simp [hv] at hle; omega
    | none =>
      have := minWithOpt_le (·.brainMaxLeaseSec) _ 300 p hp most hm
      simp [hv] at hle; omega
  · intro hb
    have hok := hacc.2
    simp only [classOk, hb, Bool.not_true, Bool.false_or] at hok
    simp only [hb, ↓reduceIte, List.append_eq_nil_iff] at hbrain
    obtain ⟨-, hb3⟩ := hbrain
    have hr : ∃ r, classRank c.brainClass = some r := by
      unfold Card.brainClass
      cases hk : c.brain.bind (·.class_) with
      | none => exact ⟨0, rfl⟩
      | some k =>
        simp [hk] at hok
        cases hr : classRank k with
        | none => simp [hr] at hok
        | some r => exact ⟨r, by simp [hr]⟩
    obtain ⟨r, hr⟩ := hr
    refine ⟨r, hr, fun hr0 min hmin => ?_⟩
    simp [hmin, hr] at hb3
    omega
  · unfold stdBrainCeilingSec; split at hceil <;> omega
  · intro hph; unfold stdBrainCeilingPhysicalSec; simp [hph] at hceil; exact hceil
  · have h1 : offlineCeiling c ≤ 86400 := by unfold offlineCeiling; exact Nat.min_le_right _ _
    have h2 : effOfflineSec c ≤ offlineCeiling c := by unfold effOfflineSec; exact Nat.min_le_right _ _
    unfold stdOfflineCeilingSec; omega

/-- A Card claiming `mobile-robot`, with every module it requires and the `brain` module. -/
def robotCard (brain : Option BrainCard) : Card :=
  { profiles := ["mobile-robot"], modules := ["authority", "safety", "motion", "zones", "permits", "brain"],
    maxLeaseMs := none, maxValidSec := none, armWindowSec := none, level := none, higher := [],
    brain := brain, physical := false }

end HeartProofs.Gate.Profile
