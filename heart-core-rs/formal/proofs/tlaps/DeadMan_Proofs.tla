---------------------------- MODULE DeadMan_Proofs ----------------------------
(***************************************************************************)
(* Proofs for DeadMan.tla: a person approves the lease policy, and it      *)
(* ends.                                                                   *)
(*                                                                         *)
(* TLC checks two operators, a life of 3 ticks and a hold of 1. These      *)
(* proofs hold for any set of operators, any life and hold, and every      *)
(* order of events, with every person persuaded by the AI:                 *)
(*   NoLeasePastPolicy  no lease is signed under a policy a life or more   *)
(*                      after a person last approved it;                   *)
(*   ExtensionLikeLift  a fleet extension acts only with two different     *)
(*                      persons and after its hold.                        *)
(* This is part 15 of the Sannata bounded-harm theorem, at the Command     *)
(* Center.                                                                 *)
(***************************************************************************)
EXTENDS DeadMan, FiniteSetTheorems, TLAPS

Design == ~RenewalRefreshes /\ ~ExtendOneKey

Consts == Life \in Nat /\ Cool \in Nat /\ Life >= 1 /\ Cool >= 1 /\ "none" \notin Ops

\* The extension in progress: empty, proposed, or proposed and seconded by another person.
PropOK ==
    /\ prop \in [by : Ops \cup {"none"}, second : Ops \cup {"none"}, held : -1..Cool]
    /\ prop.by = "none" => prop = NoProp
    /\ prop.second = "none" => prop.held = -1
    /\ prop.second # "none" => prop.by # "none" /\ prop.by # prop.second /\ prop.held >= 0

ExtOK == lastExt = NoExt \/ (lastExt \in [persons : SUBSET Ops, waited : -1..Cool]
                              /\ Cardinality(lastExt.persons) >= 2 /\ lastExt.waited >= Cool)

LeaseOK == \A p \in Pols : lastLease[p] < Life

\* The inductive invariant: the model's Inv (only a person moves the approval date), and the above.
IInv == Inv /\ PropOK /\ ExtOK /\ LeaseOK

LEMMA TwoCard == ASSUME NEW a, NEW b, a # b PROVE Cardinality({a, b}) = 2
<1>1. IsFiniteSet({a}) /\ Cardinality({a}) = 1
  BY FS_Singleton
<1>2. {a, b} = {a} \cup {b}
  OBVIOUS
<1> QED BY <1>1, <1>2, FS_AddElement

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK, NoProp, NoExt, Pols

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. TypeOK /\ age = tage /\ PropOK /\ ExtOK /\ LeaseOK
  BY DEF IInv, Inv
<1>1. CASE Tick
  <2>1. age' = tage' /\ age' \in [Pols -> 0..Life] /\ tage' \in [Pols -> 0..Life]
    BY <1>0, <1>1 DEF Tick, Up, TypeOK
  <2>2. PropOK'
    <3>1. CASE prop.held >= 0
      <4>1. prop' = [prop EXCEPT !.held = Up(@, Cool)]
        BY <1>1, <3>1 DEF Tick
      <4> QED BY <1>0, <3>1, <4>1 DEF PropOK, Up, NoProp
    <3>2. CASE ~(prop.held >= 0)
      BY <1>0, <1>1, <3>2 DEF Tick, PropOK
    <3> QED BY <3>1, <3>2
  <2>3. UNCHANGED <<lastLease, lastExt>>
    BY <1>1 DEF Tick
  <2> QED BY <1>0, <2>1, <2>2, <2>3 DEF IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK
<1>2. CASE OwnerApprove
  BY <1>0, <1>2 DEF OwnerApprove, IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK, Pols
<1>3. CASE Withdraw
  BY <1>0, <1>3 DEF Withdraw, IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK, NoProp
<1>4. CASE Act
  <2>1. prop.held >= Cool /\ prop' = NoProp
        /\ lastExt' = [persons |-> {prop.by, prop.second}, waited |-> prop.held]
        /\ age' = [age EXCEPT !["fleet"] = 0] /\ tage' = [tage EXCEPT !["fleet"] = 0]
        /\ UNCHANGED lastLease
    BY <1>4 DEF Act
  <2>2. prop.second # "none" /\ prop.by # "none" /\ prop.by # prop.second
        /\ prop.by \in Ops /\ prop.second \in Ops /\ prop.held \in 0..Cool
    BY <1>0, <2>1 DEF PropOK
  <2>3. Cardinality({prop.by, prop.second}) = 2
    BY <2>2, TwoCard
  <2>4. ExtOK'
    BY <2>1, <2>2, <2>3 DEF ExtOK
  <2> QED BY <1>0, <2>1, <2>4 DEF IInv, Inv, TypeOK, PropOK, LeaseOK, NoProp, Pols
<1>5. ASSUME NEW o \in Ops, Propose(o) PROVE IInv'
  BY <1>0, <1>5 DEF Propose, IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK, NoProp
<1>6. ASSUME NEW o \in Ops, Second(o) PROVE IInv'
  <2>1. prop.by # "none" /\ prop.second = "none" /\ o # prop.by
        /\ prop' = [prop EXCEPT !.second = o, !.held = 0]
        /\ UNCHANGED <<age, tage, lastLease, lastExt>>
    BY <1>6 DEF Second
  <2>2. PropOK'
    BY <1>0, <2>1 DEF PropOK, NoProp
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK
<1>7. ASSUME NEW p \in Pols, Renew(p) PROVE IInv'
  <2>1. age[p] < Life /\ lastLease' = [lastLease EXCEPT ![p] = tage[p]] /\ age' = age
        /\ UNCHANGED <<tage, prop, lastExt>>
    BY <1>7 DEF Renew
  <2>2. LeaseOK' /\ lastLease' \in [Pols -> -1..Life]
    BY <1>0, <2>1 DEF LeaseOK, TypeOK
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, Inv, TypeOK, PropOK, ExtOK
<1>8. CASE UNCHANGED vars
  BY <1>0, <1>8 DEF vars, IInv, Inv, TypeOK, PropOK, ExtOK, LeaseOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

LEMMA Properties == ASSUME Consts, IInv PROVE NoLeasePastPolicy /\ ExtensionLikeLift
  BY DEF IInv, LeaseOK, ExtOK, NoLeasePastPolicy, ExtensionLikeLift

THEOREM Safety == ASSUME Design, Consts PROVE Spec => [](NoLeasePastPolicy /\ ExtensionLikeLift)
<1>1. IInv => NoLeasePastPolicy /\ ExtensionLikeLift
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
