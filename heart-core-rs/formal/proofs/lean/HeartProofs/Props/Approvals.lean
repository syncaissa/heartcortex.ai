-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftCheck
import Lean
/-!
# People signed this action (part 19)

API Standard 7.4 rule 13; HEART Command Center 1.0, Section 6.4 rules 5 and
7. A person's approval of a Lift, a restore, an extension or a policy is a
WebAuthn assertion. WebAuthn is modelled as a signature check (`Crypto`)
over `authenticatorData ‖ SHA-256(clientDataJSON)`, with the challenge read
from `clientDataJSON`: no more is assumed of it.

`verifyApproval_ok`: an approval the judge accepts is an `Assertion`: its
challenge is the digest of the canonical action it is checked against, the
person was present and verified, its credential has a `passkey` entry whose
inclusion verifies under the pinned witnesses, and its signature verifies
under that entry's public key (`verifyPasskey`: Ed25519 or P-256, as its
`alg` names).

`checkApprovals_ok` (`sannata_part19`): under a root, every person who
fills a place is such an assertion over the action's digest, no two places
share an account, and none is the request's proposer unless the caller
lets the proposer count (a policy, rule 3.5); an owner place is the owner
of this system, as the passkey entry says. Without a root an approval is
the Command Center's word, and counts as one person at the Command Center,
never as the owner.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- Clears the join points `do` leaves in the context. -/
elab "appr_clear_jps" : tactic => do
  for _ in [0:3] do
    let g ← Lean.Elab.Tactic.getMainGoal
    let g' ← g.withContext do
      let mut g := g
      for d in (← Lean.getLCtx).decls.toList.reverse do
        if let some d := d then
          if d.userName.toString.startsWith "__do_jp" then
            try g ← g.clear d.fvarId catch _ => pure ()
      return g
    Lean.Elab.Tactic.replaceMainGoal [g']

/-- The inclusion `inc` verifies under the pinned witnesses (rule 10.2). -/
def Included (cr : Crypto) (root : RootPins) (inc : JVal) : Prop :=
  ∃ i h, (judgeInclusion cr root inc).run0 = (.ok i, h)

/-- The passkey entry an approval cites. -/
def passkeyEntry (ap : JVal) : JVal := (ap.get "passkeyLog").get "entry"

/-- One WebAuthn assertion over `digest`, by a credential whose `passkey`
entry is in the witnessed log. -/
def Assertion (cr : Crypto) (root : RootPins) (ap : JVal) (digest : ByteArray) : Prop :=
  ∃ auth cdj cd pk,
    ((ap.get "authenticatorData").asStr? >>= unb64) = some auth ∧
    ((ap.get "clientDataJSON").asStr? >>= unb64) = some cdj ∧
    (match String.fromUTF8? cdj with
      | some _ => (parseJson cdj false).toOption
      | none => none) = some cd ∧
    (cd.get "type").isText "webauthn.get" = true ∧
    (cd.get "challenge").isText (b64url digest) = true ∧
    (auth.get! 32).toNat &&& 5 = 5 ∧
    Included cr root (ap.get "passkeyLog") ∧
    ((passkeyEntry ap).get "kind").isText "passkey" = true ∧
    ((passkeyEntry ap).get "credential" == ap.get "credential") = true ∧
    ((passkeyEntry ap).get "publicKey").asStr? = some pk ∧
    cr.verifyPasskey pk (auth ++ sha256 cdj) (ap.get "signature").text = true

/-- An approval the judge accepts is an assertion over the digest it was
checked against; it returns the passkey entry's account, role and owner. -/
theorem verifyApproval_ok cr root (ap : JVal) digest :
    ⦃⌜True⌝⦄ verifyApproval cr root ap digest
    ⦃post⟨fun r _ => ⌜Assertion cr root ap digest ∧ r.1 = ((passkeyEntry ap).get "account").text ∧
        hex64 ((passkeyEntry ap).get "account") = true ∧ ((passkeyEntry ap).get "role").asStr? = some r.2.1 ∧
        r.2.2 = ((passkeyEntry ap).get "owner").asStr?⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold verifyApproval
  mvcgen [judgeAlone_ok]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals appr_clear_jps
  all_goals (simp only [Prod.mk.injEq, Option.filter_eq_some_iff] at *)
  all_goals
    rename_i hinc hA hP hR
    obtain ⟨ha, hc, _⟩ := hA
    obtain ⟨hp, _⟩ := hP
    obtain ⟨hr, _⟩ := hR
    obtain ⟨hh, hinc⟩ := hinc
    have hcd := ‹(match String.fromUTF8? _ with | some _ => (parseJson _ false).toOption | none => none) = some _›
    refine ⟨⟨_, _, _, _, ha, hc, hcd, ?_, ?_, ?_, ⟨_, hh, hinc⟩, ?_, ?_, hp, ?_⟩, rfl, ?_, hr, rfl⟩
    all_goals first | assumption | simp_all [passkeyEntry]

/-- A person who fills a place: an assertion over the action's digest,
whose passkey entry gives the person's account and role; an owner place is
this system's owner, as the passkey entry says. -/
def PlaceOk (cr : Crypto) (root : RootPins) (facts : Facts) (action ap : JVal) (p : Person) : Prop :=
  Assertion cr root ap (actionDigest action) ∧ p.account = ((passkeyEntry ap).get "account").text ∧
    ((passkeyEntry ap).get "role").asStr? = some p.role ∧
    (p.owner = true → p.role = "owner" ∧ ((passkeyEntry ap).get "owner").asStr? = some facts.owner ∧ facts.owner ≠ "")

/-- What the approvals of an action give, once `check_approvals` takes them. -/
def ApprovalsOk (cr : Crypto) (pins : Pins) (facts : Facts) (approvals action : JVal) (proposerOk : Bool)
    (people : List Person) (byP : Bool) : Prop :=
  (pins.root = none → people = [{ account := "", role := "operator", owner := false }] ∧ byP = false) ∧
  ∀ root, pins.root = some root →
    (∀ p ∈ people, ∃ ap ∈ approvals.items, PlaceOk cr root facts action ap p) ∧
    (people.map (·.account)).Nodup ∧ (∀ p ∈ people, p.account ≠ (action.get "proposer").text) ∧
    (byP = true → proposerOk = true)

/-- Part 19, on the device: approvals that `check_approvals` takes. -/
@[spec high] theorem checkApprovals_ok cr pins facts (approvals action : JVal) (proposerOk : Bool) :
    ⦃⌜True⌝⦄ checkApprovals cr pins facts approvals action proposerOk
    ⦃post⟨fun r _ => ⌜ApprovalsOk cr pins facts approvals action proposerOk r.1 r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold checkApprovals
  mvcgen [verifyApproval_ok]
  invariants
  · post⟨fun ⟨xs, acc⟩ _ => ⌜∀ root, pins.root = some root →
      (∀ p ∈ acc.1, ∃ ap ∈ xs.prefix, PlaceOk cr root facts action ap p) ∧
      (acc.1.map (·.account)).Nodup ∧ (∀ p ∈ acc.1, p.account ≠ (action.get "proposer").text) ∧
      (acc.2 = true → proposerOk = true)⌝, fun _ _ => ⌜True⌝⟩
  all_goals appr_clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try (simp_all [ApprovalsOk]; done))
  -- the end of the loop: every approval of the list was seen
  · intro hinv
    have hl1 := (Option.filter_eq_some_iff.1 ‹Option.filter _ approvals.asArr? = some _›).1
    refine ⟨fun hn => by simp_all, fun root hr => ?_⟩
    simp only [JVal.items, hl1, Option.getD_some]
    exact hinv root hr
  -- one more person
  · rename_i hl _ root0 hroot _ _ pref cur suff hsplit b _ hinv r hnot hprop _ hv
    intro root hr
    have hrr : root0 = root := Option.some.inj (hroot.symm.trans hr)
    subst hrr
    obtain ⟨h1, h2, h3, h4⟩ := hinv root0 hroot
    obtain ⟨hA, hacc, hhex, hrole, howner⟩ := hv
    simp only [Bool.or_eq_true, List.any_eq_true, beq_iff_eq, Bool.and_eq_true, not_or, not_exists, not_and] at hnot hprop
    refine ⟨?_, ?_, ?_, h4⟩
    · intro p hp
      simp only [List.mem_append, List.mem_singleton] at hp
      rcases hp with hp | rfl
      · obtain ⟨ap, hap, hpl⟩ := h1 p hp
        exact ⟨ap, by simp [hap], hpl⟩
      · refine ⟨cur, by simp, hA, hacc, hrole, ?_⟩
        intro ho
        simp only [Bool.and_eq_true, beq_iff_eq, Option.any_eq_true, Bool.not_eq_true', String.isEmpty_iff] at ho
        obtain ⟨hro, o, hso, ho1, ho2⟩ := ho
        refine ⟨hro, ?_, ?_⟩
        · rw [← howner, hso, ho1]
        · intro he; exact absurd (String.isEmpty_iff.2 he) (by simp [ho2])
    · rw [List.map_append, List.nodup_append]
      refine ⟨h2, by simp, ?_⟩
      intro x hx y hy
      simp only [List.mem_map, List.mem_singleton] at hx hy
      obtain ⟨p, hp, rfl⟩ := hx
      intro heq
      apply hnot.1 p hp
      simp_all
    · intro p hp
      simp only [List.mem_append, List.mem_singleton] at hp
      rcases hp with hp | rfl
      · exact h3 p hp
      · exact hprop

/-- What a Lift's approvals give, once the judge takes the Lift. -/
def LiftApproved (cr : Crypto) (pins : Pins) (facts : Facts) (w : JVal) (cut : CutEntry) : Prop :=
  (w.field? "approvals").isSome = true →
    ∃ people b, ApprovalsOk cr pins facts (w.get "approvals") (w.get "action") false people b ∧
      ((w.get "action").get "type").isText "lift" = true ∧ ((w.get "action").get "subject").isText cut.id = true ∧
      ((w.get "action").get "scope").isText cut.scope = true

set_option maxHeartbeats 8000000 in
theorem checkLiftOne_approvals cr st pins facts (w : JVal) oa t (cut : CutEntry) :
    ⦃⌜True⌝⦄ CutSet.checkLiftOne cr st pins facts w oa t cut
    ⦃post⟨fun _ _ => ⌜LiftApproved cr pins facts w cut⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.checkLiftOne
  mvcgen [drillLift_spec, checkApprovals_ok]
  all_goals appr_clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (intro hs)
  all_goals (try (simp_all; done))
  all_goals
    have ha := ‹w.field? "approvals" = some _›
    have hg := (show ∀ {v x : JVal} {k : String}, v.field? k = some x → v.get k = x from
      fun h => by simp [JVal.get, h]) ha
    rw [hg]
    refine ⟨_, _, ‹ApprovalsOk _ _ _ _ _ _ _ _›, ?_⟩
    simp_all

end HeartProofs.Props
