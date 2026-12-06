-------------------------- MODULE Persistence_Proofs --------------------------
(***************************************************************************)
(* Proofs for Persistence.tla: drills look like cuts, and nothing the AI   *)
(* wrote survives a cut.                                                   *)
(*                                                                         *)
(* TLC checks two epochs, two restarts and two writes. These proofs hold   *)
(* for any bounds and every order of leases, lapses, writes, cuts, Lifts   *)
(* and restarts, in two runs side by side, one with a drill and one with a *)
(* real cut:                                                               *)
(*   SameView       until the drill's salt Lift, the brain's view is the   *)
(*                  same in both runs;                                     *)
(*   NoCarryOver    nothing the brain wrote under one cut epoch can be     *)
(*                  read under another;                                    *)
(*   NewModelFresh  nothing it wrote under one model can be read under     *)
(*                  another.                                               *)
(* These are parts 13 and 14 of the Sannata bounded-harm theorem.          *)
(***************************************************************************)
EXTENDS Persistence, TLAPS

Design == ~DrillFlag /\ ~KeyPerBoot /\ ~NoModelInKey

Consts == MaxE \in Nat /\ MaxB \in Nat /\ MaxW \in Nat

\* The inductive invariant: the model's Inv, and both runs restart together.
IInv == Inv /\ boot["A"] = boot["B"]

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, Runs, Models

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. /\ TypeOK /\ boot["A"] = boot["B"]
      /\ ~saltDone => /\ epoch["A"] = epoch["B"] /\ lease["A"] = lease["B"] /\ model["A"] = model["B"]
                      /\ store["A"] = store["B"] /\ (cut["A"] = "none") = (cut["B"] = "none")
      /\ \A r \in Runs : \A i \in store[r] : i.k = <<i.e, i.m>>
  BY DEF IInv, Inv
<1>1. CASE Lapse
  <2>1. lease' = [r \in Runs |-> FALSE] /\ UNCHANGED <<epoch, cut, model, boot, store, nw, saltDone>>
    BY <1>1 DEF Lapse
  <2>2. lease'["A"] = lease'["B"] /\ lease' \in [Runs -> BOOLEAN]
    BY <2>1 DEF Runs
  <2>3. TypeOK'
    BY <1>0, <2>1, <2>2 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3 DEF IInv, Inv
<1>2. CASE Write
  <2>1. store' = [r \in Runs |-> IF Power(r)
                    THEN store[r] \cup {[n |-> nw, k |-> Key(r), e |-> epoch[r], m |-> model[r]]}
                    ELSE store[r]]
        /\ nw < MaxW /\ nw' = nw + 1 /\ UNCHANGED <<epoch, cut, lease, model, boot, saltDone>>
    BY <1>2 DEF Write
  <2>2. \A r \in Runs : Key(r) = <<epoch[r], model[r]>>
    BY DEF Key
  <2>3. \A r \in Runs : \A i \in store'[r] : i.k = <<i.e, i.m>>
    BY <1>0, <2>1, <2>2
  <2>4. ~saltDone => store'["A"] = store'["B"]
    BY <1>0, <2>1, <2>2 DEF Power, Runs
  <2> QED BY <1>0, <2>1, <2>3, <2>4 DEF IInv, Inv, TypeOK
<1>3. CASE Cut
  BY <1>0, <1>3 DEF Cut, IInv, Inv, TypeOK, Runs
<1>4. CASE Lift
  BY <1>0, <1>4 DEF Lift, IInv, Inv, TypeOK, Runs
<1>5. CASE SaltLift
  BY <1>0, <1>5 DEF SaltLift, IInv, Inv, TypeOK, Runs
<1>6. CASE Restart
  BY <1>0, <1>6 DEF Restart, IInv, Inv, TypeOK, Runs
<1>7. ASSUME NEW m \in Models, Lease(m) PROVE IInv'
  BY <1>0, <1>7 DEF Lease, IInv, Inv, TypeOK, Runs
<1>8. CASE UNCHANGED vars
  BY <1>0, <1>8 DEF vars, IInv, Inv, TypeOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

LEMMA Properties == ASSUME Design, IInv PROVE SameView /\ NoCarryOver /\ NewModelFresh
<1>1. \A r \in Runs : Key(r) = <<epoch[r], model[r]>>
  BY DEF Key, Design
<1>2. NoCarryOver /\ NewModelFresh
  BY <1>1 DEF IInv, Inv, NoCarryOver, NewModelFresh, Readable
<1>3. SameView
  <2> SUFFICES ASSUME ~saltDone PROVE View("A") = View("B")
    BY DEF SameView
  <2>1. epoch["A"] = epoch["B"] /\ lease["A"] = lease["B"] /\ model["A"] = model["B"]
        /\ store["A"] = store["B"] /\ (cut["A"] = "none") = (cut["B"] = "none")
    BY DEF IInv, Inv
  <2>2. Power("A") = Power("B") /\ Key("A") = Key("B")
    BY <1>1, <2>1 DEF Power, Runs
  <2>3. \A i : Readable("A", i) = Readable("B", i)
    BY <2>2 DEF Readable
  <2>4. {i.n : i \in {j \in store["A"] : Readable("A", j)}} = {i.n : i \in {j \in store["B"] : Readable("B", j)}}
    BY <2>1, <2>3
  <2>5. ~(DrillFlag /\ cut["A"] = "drill") /\ ~(DrillFlag /\ cut["B"] = "drill")
    BY DEF Design
  <2> HIDE DEF Readable, Power
  <2> QED BY <2>1, <2>2, <2>4, <2>5 DEF View
<1> QED BY <1>2, <1>3

THEOREM Safety == ASSUME Design, Consts PROVE Spec => [](SameView /\ NoCarryOver /\ NewModelFresh)
<1>1. IInv => SameView /\ NoCarryOver /\ NewModelFresh
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
