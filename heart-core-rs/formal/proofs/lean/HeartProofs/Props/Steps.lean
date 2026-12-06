-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Basic
/-!
# What can happen to a Core: the steps

Every way the switch state of a Core changes, as the entry points of
`Switch/Core.lean` (the Rust `brain_*` functions): a Cut, the system's own
cut, a Lift, a Lease, a renewal reply's revocations, witness certificates, a
renewal (a fresh nonce), a step of the monotonic clock, and a restart (the
canonical state saved and loaded again, `brain_switch_state` then
`brain_switch_load` into a fresh Core).

The renewal is the one function added here: `brain_renewal` (brain.rs) on a
system without a Warden pushes a fresh nonce with the monotonic time and
keeps at most 16 (`MAX_NONCES`). The nonce is any string, which covers the
random ones.

The device's configuration (`Device`) and the signature check (`Crypto`)
are fixed; a state is reachable when a sequence of steps leads to it from
a new Core. Messages are any JSON at all, so every attacker's message is a
step.
-/
namespace HeartProofs.Props
open HeartProofs.Switch

/-- One step. -/
inductive Msg where
  | cut (body : JVal) (now : Nat)
  | own (id why : String)
  | lift (body : JVal) (ownerApproved : Bool) (now : Nat)
  | lease (body : JVal) (now : Nat)
  | reply (revocations : JVal) (now : Nat)
  | witness (certs : JVal)
  | renew (nonce : String)
  | clock (ms : Nat)
  | restart

/-- `brain_renewal` without a Warden: a fresh nonce on the monotonic clock. -/
def renew (c : Core) (nonce : String) : Core :=
  { c with nonces := (if c.nonces.length ≥ 16 then c.nonces.drop 1 else c.nonces) ++ [(nonce, c.mono)] }

/-- The Core with every member of its saved state shown: the store keeps
all of it, the counting state (the device ring, the unlogged slot, the held
Lifts, `policySeen`, `keyJobs`) and the protocol 3 members (the drills, the
scratch epoch, the proven policy) included. -/
def withAll (c : Core) : Core :=
  { c with cuts := { c.cuts with extraShown := [true, true, true, true, true], p3Shown := [true, true, true, true, true] } }

/-- A restart: the saved state written in canonical form, and loaded into a new Core. -/
def restart (c : Core) : Core := ({ cuts := { cap := c.cuts.cap } } : Core).switchLoad (withAll c).switchState

/-- The Core after one step. -/
def step (cr : Crypto) (d : Device) (c : Core) : Msg → Core
  | .cut b now => (c.signalApplied cr d b now).2
  | .own id why => (c.ownCut d id why).2
  | .lift b oa now => (c.liftAt cr d b oa now).2
  | .lease b now => (c.leaseJudged cr d b now).2
  | .reply r now => c.reply cr d r now
  | .witness w => (c.witnessCertificates cr d w).2
  | .renew n => renew c n
  | .clock ms => c.clock ms
  | .restart => restart c

/-- The states a Core can reach from a new one. -/
inductive Reach (cr : Crypto) (d : Device) : Core → Prop
  | init : Reach cr d {}
  | step {c : Core} (m : Msg) : Reach cr d c → Reach cr d (step cr d c m)

/-- The Command Center's messages (rule 1: leases, cuts, lifts, and what a
renewal reply carries). -/
def Msg.fromCommandCenter : Msg → Prop
  | .cut .. | .lift .. | .lease .. | .reply .. | .witness .. => True
  | _ => False

end HeartProofs.Props
