/-
A tool check, not a result: a toy switch, to show that Lean runs here.
The model of the switch, the gate and missions goes beside it.
-/
namespace HeartProofs.ToolCheck

structure State where
  cuts  : List Nat
  lease : Bool

def renew (s : State) : State := { s with lease := true }

/-- A lease never removes a cut. -/
theorem lease_keeps_cuts (s : State) (c : Nat) (h : c ∈ s.cuts) : c ∈ (renew s).cuts := h

/-- The brain runs only with a lease and no cut. -/
def runs (s : State) : Bool := s.lease && s.cuts.isEmpty

theorem cut_stops (s : State) (c : Nat) : runs (renew { s with cuts := c :: s.cuts }) = false := by
  simp [runs, renew]

end HeartProofs.ToolCheck
