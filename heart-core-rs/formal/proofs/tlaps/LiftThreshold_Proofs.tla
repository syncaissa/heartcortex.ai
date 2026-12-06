------------------------- MODULE LiftThreshold_Proofs -------------------------
(***************************************************************************)
(* Proofs for LiftThreshold.tla: a lift is harder than a cut.              *)
(*                                                                         *)
(* TLC checks two sets of four cuts, one of each row, with a cooling-off   *)
(* of 2 ticks. These proofs hold for any list of cuts of any rows, any     *)
(* cooling-off and root-path wait, and every order of Lifts with any       *)
(* parties, restarts and new cuts:                                         *)
(*   MoreSignersToLift  every Lift that lifted a cut had more parties than *)
(*                      the cut had cutters (the root path counts five),   *)
(*                      unless it is one of the exceptions;                *)
(*   CoolingHeld        every such Lift waited the cooling-off in real     *)
(*                      time since it was complete (on the root path, its  *)
(*                      public wait), unless it is one of the exceptions;  *)
(*   OwnerOneStep       the owner's Lift of their own cut acts in the step *)
(*                      it arrives (its state part, OwnerActsAtOnce).      *)
(* This is part 11 of the Sannata bounded-harm theorem.                    *)
(***************************************************************************)
EXTENDS LiftThreshold, FiniteSetTheorems, TLAPS

Design == ~OneKey /\ ~CoolFromCut /\ ~HeldDoneOnRestart /\ ~ConfirmedRetract

Consts == Row \in Seq(Rows) /\ Cool \in Nat /\ Long \in Nat /\ Cool >= 1 /\ Long >= Cool

\* The state part of OwnerOneStep.
OwnerActsAtOnce == \A c \in Ids : asked[c] => st[c] = "lifted" /\ hold[c] = -1 /\ waited[c] = 0

\* A held Lift is for a cut in force, by a path of its row that is neither an exception nor the root.
HeldOK == \A c \in Ids : hold[c] >= 0 =>
            /\ st[c] = "in" /\ via[c] \in Paths(Row[c])
            /\ ~Exempt(Row[c], via[c]) /\ ~RootPath(Row[c], via[c])

\* via is a function on the cut IDs.
ViaFcn == via = [x \in Ids |-> via[x]]

IInv == Inv /\ ViaFcn /\ HeldOK /\ MoreSignersToLift /\ CoolingHeld /\ OwnerActsAtOnce

LEMMA TwoCard == ASSUME NEW a, NEW b, a # b PROVE Cardinality({a, b}) = 2
<1>1. IsFiniteSet({a}) /\ Cardinality({a}) = 1
  BY FS_Singleton
<1>2. {a, b} = {a} \cup {b}
  OBVIOUS
<1> QED BY <1>1, <1>2, FS_AddElement

\* Every path that is held (neither an exception nor the root path) has more parties than the cut
\* has cutters. The rule's core: no row has a one-party path outside the exceptions, and a confirmed
\* cut has no path but the root's.
LEMMA HeldParties == ASSUME Design, NEW r \in Rows, NEW p \in Paths(r), ~Exempt(r, p), ~RootPath(r, p)
                     PROVE  Parties(p) > Cutters(r)
<1>1. Cardinality({"liftkey", "owner"}) = 2 /\ Cardinality({"authkey", "owner"}) = 2
  BY TwoCard
<1>2. CASE r = "owner"
  BY <1>2 DEF Paths, Exempt
<1>3. CASE r = "cc"
  <2>1. p = {"liftkey", "owner"}
    BY <1>3 DEF Paths, Design
  <2> QED BY <1>1, <1>3, <2>1 DEF Parties, Cutters
<1>4. CASE r = "self"
  <2>1. p = {"liftkey", "owner"}
    BY <1>4 DEF Paths
  <2> QED BY <1>1, <1>4, <2>1 DEF Parties, Cutters
<1>5. CASE r = "authU"
  <2>1. p = {"authkey", "owner"}
    BY <1>5 DEF Paths, RootPath
  <2> QED BY <1>1, <1>5, <2>1 DEF Parties, Cutters
<1>6. CASE r = "authC"
  BY <1>6 DEF Paths, RootPath, Design
<1>7. CASE r = "drill"
  <2>1. p = {"liftkey", "owner"}
    BY <1>7 DEF Paths, Exempt
  <2> QED BY <1>1, <1>7, <2>1 DEF Parties, Cutters
<1>8. CASE r = "moving"
  BY <1>8 DEF Paths, Exempt
<1>9. CASE r = "rootcut"
  BY <1>9 DEF Paths, Exempt
<1> QED BY <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8, <1>9 DEF Rows

LEMMA RootParties == ASSUME NEW r \in Rows, NEW p, RootPath(r, p) PROVE Parties(p) > Cutters(r)
  BY DEF RootPath, Parties, Cutters

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK /\ hold = thold /\ ViaFcn /\ HeldOK /\ MoreSignersToLift /\ CoolingHeld /\ OwnerActsAtOnce
      /\ \A c \in Ids : Row[c] \in Rows
  BY DEF IInv, Inv, Ids
<1>1. CASE Tick
  <2>1. /\ hold' = [c \in Ids |-> Up(hold[c])] /\ thold' = [c \in Ids |-> Up(thold[c])]
        /\ age' = age /\ UNCHANGED <<st, via, waited, asked>>
    BY <1>0, <1>1 DEF Tick, Design, TypeOK
  <2>2. hold' = thold' /\ hold' \in [Ids -> -1..Cool] /\ thold' \in [Ids -> -1..Cool]
    BY <1>0, <2>1 DEF Up, TypeOK
  <2>3. \A c \in Ids : (hold'[c] >= 0) = (hold[c] >= 0) /\ (hold[c] = -1 => hold'[c] = -1)
    BY <1>0, <2>1 DEF Up, TypeOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3
       DEF IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
<1>2. CASE Restart
  BY <1>2 DEF Restart, Design
<1>3. ASSUME NEW c \in Ids, Cut(c) PROVE IInv'
  <2>1. st[c] = "none" /\ st' = [st EXCEPT ![c] = "in"] /\ UNCHANGED <<hold, thold, age, via, waited, asked>>
    BY <1>3 DEF Cut
  <2>2. hold[c] < 0 /\ ~asked[c]
    BY <1>0, <2>1 DEF HeldOK, OwnerActsAtOnce, TypeOK
  <2> QED BY <1>0, <2>1, <2>2
       DEF IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
<1>4. ASSUME NEW c \in Ids, Apply(c) PROVE IInv'
  <2>1. /\ st[c] = "in" /\ hold[c] >= 0 /\ hold[c] >= Cool
        /\ st' = [st EXCEPT ![c] = "lifted"] /\ via' = [via EXCEPT ![c] = via[c]]
        /\ waited' = [waited EXCEPT ![c] = thold[c]]
        /\ hold' = [hold EXCEPT ![c] = -1] /\ thold' = [thold EXCEPT ![c] = -1]
        /\ UNCHANGED <<age, asked>>
    BY <1>4 DEF Apply, Cooled, LiftNow, Design
  <2>2. via[c] \in Paths(Row[c]) /\ ~Exempt(Row[c], via[c]) /\ ~RootPath(Row[c], via[c]) /\ ~asked[c]
    BY <1>0, <2>1 DEF HeldOK, OwnerActsAtOnce
  <2>3. Parties(via[c]) > Cutters(Row[c])
    BY <1>0, <2>2, HeldParties
  <2>4. thold[c] >= Cool /\ thold[c] \in -1..Long
    BY <1>0, <2>1 DEF TypeOK
  <2>5. TypeOK'
    BY <1>0, <2>1, <2>4 DEF TypeOK
  <2>6. via' = via
    BY <1>0, <2>1 DEF ViaFcn
  <2> QED BY <1>0, <2>1, <2>3, <2>4, <2>5, <2>6
       DEF IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
<1>5. ASSUME NEW c \in Ids, NEW p \in Paths(Row[c]), Lift(c, p) PROVE IInv'
  <2>1. st[c] = "in" /\ ~asked[c]
    BY <1>0, <1>5 DEF Lift, OwnerActsAtOnce
  <2>2. CASE Exempt(Row[c], p) \/ RootPath(Row[c], p)
    <3> DEFINE w == IF RootPath(Row[c], p) THEN RootWait(Row[c]) ELSE 0
    <3>1. /\ st' = [st EXCEPT ![c] = "lifted"] /\ via' = [via EXCEPT ![c] = p]
          /\ waited' = [waited EXCEPT ![c] = w]
          /\ hold' = [hold EXCEPT ![c] = -1] /\ thold' = [thold EXCEPT ![c] = -1]
          /\ asked' = [asked EXCEPT ![c] = asked[c] \/ (Row[c] = "owner")] /\ age' = age
      BY <1>5, <2>2 DEF Lift, LiftNow
    <3>2. Exempt(Row[c], p) \/ Parties(p) > Cutters(Row[c])
      BY <1>0, <2>2, RootParties
    <3>3. Exempt(Row[c], p) \/ w >= Cool
      BY <1>0, <2>2 DEF RootWait, Exempt, RootPath
    <3>4. w \in -1..Long
      BY DEF RootWait
    <3>5. Row[c] = "owner" => w = 0
      BY DEF RootPath
    <3>6. TypeOK'
      BY <1>0, <3>1, <3>4 DEF TypeOK
    <3> QED BY <1>0, <2>1, <3>1, <3>2, <3>3, <3>5, <3>6
         DEF IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
  <2>3. CASE ~(Exempt(Row[c], p) \/ RootPath(Row[c], p))
    <3>1. /\ hold[c] = -1 /\ hold' = [hold EXCEPT ![c] = 0] /\ thold' = [thold EXCEPT ![c] = 0]
          /\ via' = [via EXCEPT ![c] = p] /\ UNCHANGED <<st, age, waited, asked>>
      BY <1>5, <2>3 DEF Lift
    <3>2. \A x \in Ids : st[x] = "lifted" => x # c
      BY <2>1
    <3> QED BY <1>0, <2>1, <2>3, <3>1, <3>2
         DEF IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
  <2> QED BY <2>2, <2>3
<1>6. CASE UNCHANGED vars
  BY <1>0, <1>6 DEF vars, IInv, Inv, TypeOK, ViaFcn, HeldOK, MoreSignersToLift, CoolingHeld, OwnerActsAtOnce
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](MoreSignersToLift /\ CoolingHeld /\ OwnerActsAtOnce)
<1>1. IInv => MoreSignersToLift /\ CoolingHeld /\ OwnerActsAtOnce
  BY DEF IInv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
