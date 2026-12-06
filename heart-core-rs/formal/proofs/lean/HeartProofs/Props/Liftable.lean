-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftableMain
import HeartProofs.Props.Reachable
import HeartProofs.Props.HeldWait
/-!
# Proposition 9, Every Cut Can Be Lifted, and Sannata part 5

`every_cut_liftable`: in every reachable state, every cut in force either
lapses on the device's own clock (`Lapses`), or, after one hour of that
clock, a Lift exists that the judge accepts and that removes it (`Lifted`),
given the world of `World` (LiftableWorld.lean): the key holders sign, five
of the nine root holders sign together (FROST), the log and witnesses prove
entries, the root's holders keep a current lift certificate, time passes.
The Lift is the one its row of rule 13 names (LiftableCases.lean).

`wide_lift_needs_root_or_signer`: a wide cut leaves the cut set by a Lift
only if the Lift is signed by the key that made the cut, or carries a
restore signed by the root key. Under FROST, fewer than five of the nine
shares make no root signature, so four holders (with any keys short of the
root) cannot lift another signer's wide cut.
-/
set_option linter.deprecated.syntax false

namespace HeartProofs.Props.Lift
open HeartProofs.Switch
open HeartProofs.Props

/-- Proposition 9 (rule 13, "no cut is ever left without a row"). -/
theorem every_cut_liftable (cr : Crypto) (d : Device) (c : Core) (hr : Reach cr d c)
    (e : CutEntry) (he : e ∈ c.cuts.cuts) (hns : e.safety = false) (hstart : Started d) (now : Nat)
    (w : World cr d c e now) :
    Lapses c e ∨ Lifted cr d c e now :=
  liftable_of_inv cr d c e now (rooted d) (fun c' => pins_root d c') (show InvCS _ _ _ from reach_inv hr)
    (show InvCS _ _ _ from reach_inv (Reach.step (.clock W) hr)) he hns (reach_heldWaits hr) hstart w

/-- Sannata part 5, the other half: no Lift removes a wide cut unless its own
signer or the root signed (rules 13, 14). -/
theorem wide_lift_needs_root_or_signer (cr : Crypto) (d : Device) (c : Core) (hr : Reach cr d c)
    (e : CutEntry) (he : e ∈ c.cuts.cuts) (hw : e.wide = true) (body : JVal) (oa : Bool) (now : Nat) (c' : Core)
    (hl : c.liftAt cr d body oa now = (.ok "lifted", c')) (hgone : ∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) :
    RootOrSigner cr ((c.advance now).pins d) body e :=
  wide_lift_of_inv cr d c (show InvCS _ _ _ from reach_inv hr).ids (show InvCS _ _ _ from reach_inv hr).cap
    (fun x hx hxw => (((show InvCS _ _ _ from reach_inv hr).cuts x hx).wide hxw).1) e he hw body oa now c' hl hgone

/-- The same for a Lift held for its cooling-off (rule 13.1): `check_lift`
holds a Lift of a wide cut only if its own signer or the root signed it. -/
theorem wide_hold_needs_root_or_signer (cr : Crypto) (d : Device) (c : Core) (hr : Reach cr d c)
    (e : CutEntry) (he : e ∈ c.cuts.cuts) (hw : e.wide = true) (body : JVal) (oa : Bool) (now : Nat) (hd wt : Nat)
    (hc : ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts body oa (Core.trustedWall now)).run0 =
      (.ok (.hold e.id wt), hd)) :
    RootOrSigner cr ((c.advance now).pins d) body e := by
  have hi := (show InvCS _ _ _ from reach_inv hr)
  have hspec := JM.ok_of_triple (checkLift_wide cr (c.advance now).cuts ((c.advance now).pins d) d.facts body oa
    (Core.trustedWall now) (by simpa using fun x hx hxw => ((hi.cuts x hx).wide hxw).1)) hc
  obtain ⟨c0, hc0, hc0id, hR⟩ := hspec e.id (Or.inr ⟨wt, rfl⟩)
  rw [advance_cuts] at hc0
  have := IdsUnique.eq hi.ids hc0 he hc0id
  subst this
  exact hR hw

end HeartProofs.Props.Lift
