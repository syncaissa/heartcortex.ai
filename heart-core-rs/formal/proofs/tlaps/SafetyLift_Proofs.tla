-------------------------- MODULE SafetyLift_Proofs --------------------------
(***************************************************************************)
(* Proofs for SafetyLift.tla: a safety cut needs two parties to lift.      *)
(*                                                                         *)
(* TLC checks an ordinary owner cut and two safety cuts, holds of 1 and 2  *)
(* ticks, with and without a second party. These proofs hold for any       *)
(* number of cuts of either kind, any holds, on a product with a second    *)
(* party and on a single-person one, and every order of approvals, any     *)
(* number of times, from parties the attacker persuaded:                   *)
(*   SafetyTwoParties  no safety cut is lifted with fewer than two         *)
(*                     parties, the owner among them, except by the owner  *)
(*                     alone on a single-person product;                   *)
(*   SafetyHoldKept    it is lifted only an hour after the second party's  *)
(*                     approval, or 24 hours after the owner's;            *)
(*   OrdinaryOneStep   an ordinary owner cut keeps its one step.           *)
(* This is the safety-cut clause of part 11 of the Sannata bounded-harm    *)
(* theorem. That every cut can be lifted (EveryCutLiftable) is a liveness  *)
(* property: TLC checks it.                                                *)
(***************************************************************************)
EXTENDS SafetyLift, FiniteSetTheorems, TLAPS

Design == ~OwnerAlone /\ ~HoldFromFirst /\ ~SameTwice /\ ~SinglePathAlways /\ ~SafetyForAll

Consts == /\ \A c \in Ids : Row[c] \in {"owner", "osafety"} /\ Single \in BOOLEAN
          /\ Cool \in Nat /\ Long \in Nat /\ Cool >= 1 /\ Long > Cool

\* The inductive invariant: the model's Inv; an ordinary cut the owner approved is lifted, and its
\* approvals are never counted; a safety cut's count of approvals is the number of its parties; and
\* the properties.
\* The ghosts are functions on the cuts.
VT == via \in [Ids -> SUBSET Parties] /\ w1 \in [Ids -> Int] /\ w2 \in [Ids -> Int]

IInv == /\ Inv /\ VT
        /\ \A c \in Ids : Row[c] = "owner" => (appr[c] = {} \/ st[c] = "lifted") /\ napp[c] = 0
        /\ \A c \in Ids : Row[c] = "osafety" => napp[c] = Cardinality(appr[c])
        /\ SafetyTwoParties /\ SafetyHoldKept /\ OrdinaryOneStep

-----------------------------------------------------------------------------
\* Counting parties.

LEMMA PartiesFinite == IsFiniteSet(Parties) /\ Cardinality(Parties) <= 3
<1>1. IsFiniteSet({"owner"}) /\ Cardinality({"owner"}) = 1
  BY FS_Singleton
<1>2. IsFiniteSet({"owner"} \cup {"owner2"}) /\ Cardinality({"owner"} \cup {"owner2"}) = 2
  BY <1>1, FS_AddElement
<1>3. IsFiniteSet(({"owner"} \cup {"owner2"}) \cup {"ccperson"})
      /\ Cardinality(({"owner"} \cup {"owner2"}) \cup {"ccperson"}) = 3
  BY <1>2, FS_AddElement
<1>4. ({"owner"} \cup {"owner2"}) \cup {"ccperson"} = {"owner", "owner2", "ccperson"}
  OBVIOUS
<1> QED BY <1>1, <1>3, <1>4 DEF Parties

LEMMA FewParties == ASSUME NEW S \in SUBSET Parties
                    PROVE  IsFiniteSet(S) /\ Cardinality(S) \in 0..3
  BY PartiesFinite, FS_Subset, FS_CardinalityType

LEMMA AddParty == ASSUME NEW S \in SUBSET Parties, NEW p \in Parties, p \notin S
                  PROVE  Cardinality(S \cup {p}) = Cardinality(S) + 1
  BY FewParties, FS_AddElement

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. Cardinality({}) = 0
  BY FS_EmptySet
<1> QED BY <1>1 DEF Consts, Init, IInv, Inv, TypeOK, VT, SafetyTwoParties, SafetyHoldKept, OrdinaryOneStep

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK /\ VT
      /\ \A c \in Ids : Row[c] = "owner" => (appr[c] = {} \/ st[c] = "lifted") /\ napp[c] = 0
      /\ \A c \in Ids : Row[c] = "osafety" => napp[c] = Cardinality(appr[c])
      /\ SafetyTwoParties /\ SafetyHoldKept
  BY DEF IInv, Inv
<1>a. \A c \in Ids : Row[c] \in {"owner", "osafety"} /\ (IsSafety(c) <=> Row[c] = "osafety")
  BY DEF IsSafety, Design
\* OrdinaryOneStep follows from the second conjunct.
<1>z. (\A c \in Ids : (Row[c] = "owner" => (appr[c] = {} \/ st[c] = "lifted"))') => OrdinaryOneStep'
  BY DEF OrdinaryOneStep
<1>1. CASE Tick
  <2>1. /\ tFirst' = [c \in Ids |-> IF st[c] = "in" THEN Up(tFirst[c]) ELSE tFirst[c]]
        /\ tOne' = [c \in Ids |-> IF st[c] = "in" THEN Up(tOne[c]) ELSE tOne[c]]
        /\ tTwo' = [c \in Ids |-> IF st[c] = "in" THEN Up(tTwo[c]) ELSE tTwo[c]]
        /\ UNCHANGED <<st, appr, napp, via, w1, w2>>
    BY <1>1 DEF Tick
  <2>2. TypeOK'
    <3>1. \A x \in -1..Long : Up(x) \in -1..Long
      BY DEF Up
    <3>2. tFirst' \in [Ids -> -1..Long] /\ tOne' \in [Ids -> -1..Long] /\ tTwo' \in [Ids -> -1..Long]
      BY <1>0, <2>1, <3>1 DEF TypeOK
    <3> HIDE DEF Up
    <3> QED BY <1>0, <2>1, <3>2 DEF TypeOK
  <2> QED BY <1>0, <1>z, <2>1, <2>2 DEF IInv, Inv, TypeOK, VT, SafetyTwoParties, SafetyHoldKept
<1>2. ASSUME NEW c \in Ids, Cut(c) PROVE IInv'
  <2>1. st[c] = "none" /\ st' = [st EXCEPT ![c] = "in"] /\ UNCHANGED <<appr, napp, tFirst, tOne, tTwo, via, w1, w2>>
    BY <1>2 DEF Cut
  <2>2. TypeOK'
    BY <1>0, <2>1 DEF TypeOK, VT
  <2> QED BY <1>0, <1>z, <2>1, <2>2 DEF IInv, Inv, TypeOK, VT, SafetyTwoParties, SafetyHoldKept
<1>3. ASSUME NEW c \in Ids, Apply(c) PROVE IInv'
  \* The device applies a held Lift of a safety cut only when two parties, the owner among them,
  \* approved it an hour ago or more, or on a single-person product the owner 24 hours ago or more.
  <2>1. /\ st[c] = "in" /\ Row[c] = "osafety" /\ Ready(c)
        /\ st' = [st EXCEPT ![c] = "lifted"] /\ via' = [via EXCEPT ![c] = appr[c]]
        /\ w1' = [w1 EXCEPT ![c] = tOne[c]] /\ w2' = [w2 EXCEPT ![c] = tTwo[c]]
        /\ UNCHANGED <<appr, napp, tFirst, tOne, tTwo>>
    BY <1>3, <1>a DEF Apply, LiftNow, Design
  <2>2. \/ "owner" \in appr[c] /\ Cardinality(appr[c]) >= 2 /\ tTwo[c] >= Cool
        \/ Single /\ appr[c] = {"owner"} /\ tOne[c] >= Long
    <3>1. CASE TwoDone(appr[c], napp[c]) /\ tTwo[c] >= Cool
      BY <3>1 DEF TwoDone, Design
    <3>2. CASE OneDone(appr[c]) /\ tOne[c] >= Long
      <4>1. Single /\ "owner" \in appr[c]
        BY <3>2 DEF OneDone, Design
      <4>2. appr[c] \subseteq {"owner"}
        BY <1>0, <4>1 DEF TypeOK, VT, Parties
      <4> QED BY <3>2, <4>1, <4>2
    <3> QED BY <2>1, <3>1, <3>2 DEF Ready, Design
  <2>3. SafetyTwoParties' /\ SafetyHoldKept'
    BY <1>0, <2>1, <2>2 DEF TypeOK, VT, SafetyTwoParties, SafetyHoldKept
  <2>4. TypeOK'
    BY <1>0, <2>1 DEF TypeOK, VT
  <2> QED BY <1>0, <1>z, <2>1, <2>3, <2>4 DEF IInv, Inv, TypeOK, VT
<1>4. ASSUME NEW c \in Ids, NEW p \in Parties, Approve(c, p) PROVE IInv'
  <2>0. st[c] = "in" /\ p \notin appr[c]
    BY <1>4 DEF Approve, Design
  <2>1. CASE Row[c] = "owner"
    \* An ordinary owner cut: the owner's one step lifts it at once.
    <3>1. /\ p = "owner" /\ st' = [st EXCEPT ![c] = "lifted"] /\ via' = [via EXCEPT ![c] = appr[c] \cup {p}]
          /\ appr' = [appr EXCEPT ![c] = appr[c] \cup {p}]
          /\ w1' = [w1 EXCEPT ![c] = 0] /\ w2' = [w2 EXCEPT ![c] = 0]
          /\ UNCHANGED <<napp, tFirst, tOne, tTwo>>
      BY <1>4, <1>a, <2>1 DEF Approve, LiftNow, Design
    <3>2. TypeOK'
      BY <1>0, <3>1 DEF TypeOK, VT
    <3>3. SafetyTwoParties' /\ SafetyHoldKept'
      BY <1>0, <2>1, <3>1 DEF TypeOK, VT, SafetyTwoParties, SafetyHoldKept
    <3> QED BY <1>0, <1>z, <2>1, <3>1, <3>2, <3>3 DEF IInv, Inv, TypeOK, VT
  <2>2. CASE Row[c] = "osafety"
    \* A safety cut: the approval is held; each party counts once.
    <3>1. /\ appr' = [appr EXCEPT ![c] = appr[c] \cup {p}] /\ napp' = [napp EXCEPT ![c] = napp[c] + 1]
          /\ tFirst' = [tFirst EXCEPT ![c] = IF @ = -1 THEN 0 ELSE @]
          /\ tOne' = [tOne EXCEPT ![c] = IF @ = -1 /\ p = "owner" THEN 0 ELSE @]
          /\ tTwo' = [tTwo EXCEPT ![c] = IF @ = -1 /\ TwoDone(appr[c] \cup {p}, napp[c] + 1) THEN 0 ELSE @]
          /\ UNCHANGED <<st, via, w1, w2>>
      BY <1>4, <1>a, <2>2 DEF Approve, Design
    <3>2. appr[c] \in SUBSET Parties
      BY <1>0 DEF TypeOK, VT
    <3>3. Cardinality(appr[c] \cup {p}) = napp[c] + 1 /\ appr[c] \cup {p} \in SUBSET Parties
      BY <1>0, <2>0, <2>2, <3>2, AddParty
    <3>4. napp[c] + 1 \in 0..3
      BY <3>3, FewParties
    <3>5. TypeOK'
      BY <1>0, <3>1, <3>4 DEF TypeOK, VT
    <3>6. SafetyTwoParties' /\ SafetyHoldKept'
      BY <1>0, <2>0, <3>1 DEF TypeOK, VT, SafetyTwoParties, SafetyHoldKept
    <3>7. \A x \in Ids : (Row[x] = "osafety" => napp[x] = Cardinality(appr[x]))'
      BY <1>0, <2>2, <3>1, <3>3 DEF TypeOK, VT
    <3>8. \A x \in Ids : (Row[x] = "owner" => (appr[x] = {} \/ st[x] = "lifted") /\ napp[x] = 0)'
      BY <1>0, <2>2, <3>1 DEF TypeOK, VT
    <3>9. VT'
      BY <1>0, <3>1 DEF VT
    <3> QED BY <1>z, <3>5, <3>6, <3>7, <3>8, <3>9 DEF IInv, Inv
  <2> QED BY <1>a, <2>1, <2>2
<1>5. CASE UNCHANGED vars
  BY <1>0, <1>z, <1>5 DEF vars, IInv, Inv, TypeOK, VT, SafetyTwoParties, SafetyHoldKept
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](SafetyTwoParties /\ SafetyHoldKept /\ OrdinaryOneStep /\ Inv)
<1>1. IInv => SafetyTwoParties /\ SafetyHoldKept /\ OrdinaryOneStep /\ Inv
  BY DEF IInv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
