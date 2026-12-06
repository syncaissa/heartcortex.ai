-- SPDX-License-Identifier: Apache-2.0
/-!
# The approval gate

`gateDecide` is `decide` of `heart-core-rs/crates/heart-core/src/gate.rs` (lines 83 to 109), line by
line. `modeOf` is `Core::mode` of `consult.rs` (lines 161 to 167). The Rust function takes the mode as a
string; it is only ever one of the three names, so here it is a type of three values.

The invariants below are those that `tests/prop_gate.rs`
(`the_gate_alone_holds_every_invariant_for_every_input`) checks for levels 0 to 5; here they are proved
for every level.
-/
namespace HeartProofs.Gate

/-- The kind of initiator (`vocab.rs`, `Kind`). -/
inductive Kind where
  | human | ai | peer | rule
  deriving DecidableEq, Repr, Inhabited

/-- The risk of an operation (`gate.rs`, `Risk`). -/
inductive Risk where
  | read | write | destructive | hazardous
  deriving DecidableEq, Repr, Inhabited

/-- `Risk::rank`, gate.rs line 40. -/
def Risk.rank : Risk → Nat
  | .read => 0 | .write => 1 | .destructive => 2 | .hazardous => 3

/-- The outcome of the gate (`gate.rs`, `Decision`). -/
inductive Decision where
  | run | runConfirmed | approval | refused | never
  deriving DecidableEq, Repr, Inhabited

/-- The autonomy mode. -/
inductive Mode where
  | observe | suggest | act
  deriving DecidableEq, Repr, Inhabited

/-- `Core::mode`, consult.rs lines 161 to 167: levels 0 to 2 `observe`, 3 `suggest`, 4 and 5 `act`. -/
def modeOf (level : Nat) : Mode :=
  if level ≤ 2 then .observe else if level = 3 then .suggest else .act

/-- `matches!(kind, Kind::Ai | Kind::Peer)`. -/
def Kind.isAiOrPeer : Kind → Bool
  | .ai => true | .peer => true | _ => false

/-- `gate::decide`, gate.rs lines 83 to 109. -/
def gateDecide (risk : Risk) (physical : Bool) (kind : Kind) (allowlisted : Bool) (mode : Mode)
    (level : Nat) : Decision :=
  if risk = .hazardous then
    match kind with
    | .rule => .never
    | .human => .runConfirmed
    | _ => if mode = .observe then .refused else .approval
  else
    let risk' := if physical && kind.isAiOrPeer then Risk.destructive else risk
    let automatic := kind != .human
    match risk', kind with
    | .read, _ => .run
    | .write, .human => if physical && !allowlisted then .runConfirmed else .run
    | .destructive, .human => .runConfirmed
    | _, _ =>
      if automatic && mode == .observe then .refused
      else if automatic && mode != .act then .approval
      else
        match risk', kind with
        | .write, .ai => if allowlisted && decide (5 ≤ level) then .run else .approval
        | .write, .rule => if allowlisted then .run else .approval
        | .write, .peer => if allowlisted then .run else .approval
        | _, _ => .approval

/-! ## Invariants of the gate alone -/

/-- An AI's or a peer's destructive, hazardous or physical Action never runs at once: it asks a person or
is refused. -/
theorem gate_ai_peer_dangerous (risk : Risk) (physical : Bool) (kind : Kind) (listed : Bool) (mode : Mode)
    (level : Nat) (hk : kind.isAiOrPeer = true)
    (hd : risk = .destructive ∨ risk = .hazardous ∨ physical = true) :
    gateDecide risk physical kind listed mode level = .approval ∨
    gateDecide risk physical kind listed mode level = .refused := by
  cases kind <;> simp [Kind.isAiOrPeer] at hk <;>
  cases risk <;> cases physical <;> cases mode <;> simp_all [gateDecide, Kind.isAiOrPeer]

/-- Nothing automatic (ai, peer, rule) runs a destructive or hazardous Action at once. -/
theorem gate_automatic_destructive (risk : Risk) (physical : Bool) (kind : Kind) (listed : Bool)
    (mode : Mode) (level : Nat) (hk : kind ≠ .human)
    (hd : risk = .destructive ∨ risk = .hazardous) :
    gateDecide risk physical kind listed mode level ≠ .run ∧
    gateDecide risk physical kind listed mode level ≠ .runConfirmed := by
  cases kind <;> simp at hk <;>
  cases risk <;> cases physical <;> cases mode <;> simp_all [gateDecide, Kind.isAiOrPeer] <;>
  (try split) <;> simp_all

/-- In `observe`, every non-read Action from an initiator other than a person is refused (or, for a
hazardous one from a rule, never allowed). -/
theorem gate_observe_refuses (risk : Risk) (physical : Bool) (kind : Kind) (listed : Bool) (level : Nat)
    (hk : kind ≠ .human) (hr : risk ≠ .read ∨ (physical = true ∧ kind.isAiOrPeer = true)) :
    gateDecide risk physical kind listed .observe level = .refused ∨
    gateDecide risk physical kind listed .observe level = .never := by
  cases kind <;> simp at hk <;>
  cases risk <;> cases physical <;> simp_all [gateDecide, Kind.isAiOrPeer]

/-- An AI's non-read Action runs at once only in `act`, at level 5 or above, on the allowlist. -/
theorem gate_ai_runs_only_at_five (risk : Risk) (physical : Bool) (listed : Bool) (mode : Mode)
    (level : Nat) (hr : risk ≠ .read ∨ physical = true)
    (h : gateDecide risk physical .ai listed mode level = .run) :
    mode = .act ∧ 5 ≤ level ∧ listed = true ∧ risk = .write ∧ physical = false := by
  cases risk <;> cases physical <;> cases mode <;> cases listed <;>
  simp_all [gateDecide, Kind.isAiOrPeer] <;>
  (by_cases h5 : 5 ≤ level) <;> simp_all

/-- A person's own Action: a destructive or hazardous one, or a physical write outside the owner's human
envelope, runs only with proof of presence (`runConfirmed`); every other runs. -/
theorem gate_human (risk : Risk) (physical : Bool) (listed : Bool) (mode : Mode) (level : Nat) :
    gateDecide risk physical .human listed mode level =
      (if risk = .destructive ∨ risk = .hazardous ∨ (risk = .write ∧ physical = true ∧ listed = false)
       then .runConfirmed else .run) := by
  cases risk <;> cases physical <;> cases listed <;> simp [gateDecide, Kind.isAiOrPeer]

/-- `runConfirmed` is given only to a person. -/
theorem gate_confirmed_only_human (risk : Risk) (physical : Bool) (kind : Kind) (listed : Bool)
    (mode : Mode) (level : Nat) (h : gateDecide risk physical kind listed mode level = .runConfirmed) :
    kind = .human := by
  cases kind <;> cases risk <;> cases physical <;> cases mode <;> cases listed <;>
  simp_all [gateDecide, Kind.isAiOrPeer] <;>
  (try (by_cases h5 : 5 ≤ level <;> simp_all))

end HeartProofs.Gate
