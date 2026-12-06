------------------------------ MODULE SafetyLift ------------------------------
(***************************************************************************)
(* The kill switch: a safety cut needs two parties to lift (HEART API      *)
(* Standard 1.0, Section 7.4 rules 13 and 13.1, safety cuts; HEART Warden  *)
(* 1.0, Section 6.3 rule 5).                                               *)
(*                                                                         *)
(* One device and the owner's cuts: an ordinary cut ("owner") and a cut    *)
(* the owner made because they suspect tampering, a fault or danger, with  *)
(* `safety: true` ("osafety"). The parties who may approve its Lift: the   *)
(* owner, a second owner credential (another person of the household or    *)
(* organisation) and a person at the Command Center. On a single-person    *)
(* product (Single) only the owner is enrolled and there is no Command     *)
(* Center person.                                                          *)
(*                                                                         *)
(* The attacker has persuaded every person: any party approves any Lift    *)
(* at any time, any number of times. The device's rules:                   *)
(*  - an ordinary owner cut is lifted by the owner at once, in one step;   *)
(*  - a safety cut is lifted by the owner and one other party, each        *)
(*    signing; the hold of one hour (Cool ticks) runs from the second      *)
(*    approval; on a single-person product, by the owner alone after a     *)
(*    24-hour hold (Long ticks) from the owner's approval;                 *)
(*  - parties are counted, not signatures: one party signing twice is one; *)
(*  - `safety` never makes a cut harder to place: every cut applies at     *)
(*    once.                                                                *)
(*                                                                         *)
(* OwnerAlone, HoldFromFirst, SameTwice, SinglePathAlways and              *)
(* SafetyForAll are the mutations.                                         *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, Sequences

CONSTANTS Row,         \* Row[c]: "owner" or "osafety", one per cut
    Single,            \* a single-person product: only the owner is enrolled, no Command Center person
    Cool, Long,        \* the hold after two parties (1 hour) and the single-person hold (24 hours), in ticks
    OwnerAlone,        \* mutation: the owner alone lifts a safety cut at once, like an ordinary one
    HoldFromFirst,     \* mutation: the hour is counted from the first approval, not the second
    SameTwice,         \* mutation: two approvals count as two parties, even from the same party
    SinglePathAlways,  \* mutation: the owner alone after 24 hours, on any product
    SafetyForAll       \* mutation: every owner cut is lifted as a safety cut

ASSUME Cool >= 1 /\ Long > Cool

\* The cuts of the configurations (Row <- Rows3): an ordinary owner cut and two safety cuts.
Rows3 == <<"owner", "osafety", "osafety">>

Ids == 1..Len(Row)
ASSUME \A c \in Ids : Row[c] \in {"owner", "osafety"}
Parties == IF Single THEN {"owner"} ELSE {"owner", "owner2", "ccperson"}
IsSafety(c) == Row[c] = "osafety" \/ SafetyForAll

VARIABLES
    st,      \* st[c]: "none" (not cut yet), "in" (in force), "lifted"
    appr,    \* appr[c]: the parties whose approval of the Lift of c the device holds
    napp,    \* napp[c]: approval messages counted (only the mutation SameTwice reads it)
    tFirst,  \* ticks since the first approval of c, or -1
    tOne,    \* ticks since the owner's approval of c, or -1
    tTwo,    \* ticks since the owner and another party had both approved c, or -1
    via,     \* ghost: the parties of the Lift that lifted c
    w1, w2   \* ghost: tOne and tTwo when c was lifted

vars == <<st, appr, napp, tFirst, tOne, tTwo, via, w1, w2>>

Init ==
    /\ st = [c \in Ids |-> "none"] /\ appr = [c \in Ids |-> {}] /\ napp = [c \in Ids |-> 0]
    /\ tFirst = [c \in Ids |-> -1] /\ tOne = [c \in Ids |-> -1] /\ tTwo = [c \in Ids |-> -1]
    /\ via = [c \in Ids |-> {}] /\ w1 = [c \in Ids |-> -1] /\ w2 = [c \in Ids |-> -1]

\* A cut is placed at once, safety or not.
Cut(c) ==
    /\ st[c] = "none"
    /\ st' = [st EXCEPT ![c] = "in"]
    /\ UNCHANGED <<appr, napp, tFirst, tOne, tTwo, via, w1, w2>>

TwoDone(A, n) == "owner" \in A /\ (Cardinality(A) >= 2 \/ (SameTwice /\ n >= 2))
OneDone(A) == (Single \/ SinglePathAlways) /\ "owner" \in A

LiftNow(c, A) ==
    /\ st' = [st EXCEPT ![c] = "lifted"]
    /\ via' = [via EXCEPT ![c] = A]

\* Party p's signed approval of the Lift of c arrives.
Approve(c, p) ==
    /\ st[c] = "in"
    /\ (p \notin appr[c] \/ (SameTwice /\ napp[c] < 2))
    /\ LET A == appr[c] \cup {p}
           n == napp[c] + 1
       IN IF ~IsSafety(c) \/ OwnerAlone
            THEN \* the owner's one step (for a safety cut too, in the mutation OwnerAlone)
                 /\ p = "owner"
                 /\ LiftNow(c, A)
                 /\ appr' = [appr EXCEPT ![c] = A]
                 /\ w1' = [w1 EXCEPT ![c] = 0] /\ w2' = [w2 EXCEPT ![c] = 0]
                 /\ UNCHANGED <<napp, tFirst, tOne, tTwo>>
            ELSE /\ appr' = [appr EXCEPT ![c] = A] /\ napp' = [napp EXCEPT ![c] = n]
                 /\ tFirst' = [tFirst EXCEPT ![c] = IF @ = -1 THEN 0 ELSE @]
                 /\ tOne' = [tOne EXCEPT ![c] = IF @ = -1 /\ p = "owner" THEN 0 ELSE @]
                 /\ tTwo' = [tTwo EXCEPT ![c] = IF @ = -1 /\ TwoDone(A, n) THEN 0 ELSE @]
                 /\ UNCHANGED <<st, via, w1, w2>>

\* The device applies a held Lift of a safety cut once its hold has passed.
Ready(c) ==
    \/ TwoDone(appr[c], napp[c]) /\ (IF HoldFromFirst THEN tFirst[c] >= Cool ELSE tTwo[c] >= Cool)
    \/ OneDone(appr[c]) /\ tOne[c] >= Long
Apply(c) ==
    /\ st[c] = "in" /\ IsSafety(c) /\ ~OwnerAlone /\ Ready(c)
    /\ LiftNow(c, appr[c])
    /\ w1' = [w1 EXCEPT ![c] = tOne[c]] /\ w2' = [w2 EXCEPT ![c] = tTwo[c]]
    /\ UNCHANGED <<appr, napp, tFirst, tOne, tTwo>>

Up(x) == IF x >= 0 /\ x < Long THEN x + 1 ELSE x
Running(c) == st[c] = "in" /\ \E x \in {tFirst[c], tOne[c], tTwo[c]} : x >= 0 /\ x < Long
Tick ==
    /\ \E c \in Ids : Running(c)
    /\ tFirst' = [c \in Ids |-> IF st[c] = "in" THEN Up(tFirst[c]) ELSE tFirst[c]]
    /\ tOne' = [c \in Ids |-> IF st[c] = "in" THEN Up(tOne[c]) ELSE tOne[c]]
    /\ tTwo' = [c \in Ids |-> IF st[c] = "in" THEN Up(tTwo[c]) ELSE tTwo[c]]
    /\ UNCHANGED <<st, appr, napp, via, w1, w2>>

Next ==
    \/ Tick
    \/ \E c \in Ids : Cut(c) \/ Apply(c) \/ \E p \in Parties : Approve(c, p)

Spec == Init /\ [][Next]_vars
\* The honest run: the parties approve, time passes, the device applies.
LiveSpec == Spec /\ WF_vars(Tick)
            /\ \A c \in Ids : WF_vars(Apply(c)) /\ \A p \in Parties : WF_vars(Approve(c, p))

TypeOK ==
    /\ st \in [Ids -> {"none", "in", "lifted"}] /\ appr \in [Ids -> SUBSET Parties]
    /\ napp \in [Ids -> 0..3]
    /\ tFirst \in [Ids -> -1..Long] /\ tOne \in [Ids -> -1..Long] /\ tTwo \in [Ids -> -1..Long]

\* No safety cut is lifted with fewer than two parties (the owner and another), except by the owner
\* alone on a single-person product.
\* Rules: API-7.4.13, API-7.4.13.1, W-6.3.5
SafetyTwoParties ==
    \A c \in Ids : Row[c] = "osafety" /\ st[c] = "lifted" =>
        \/ "owner" \in via[c] /\ Cardinality(via[c]) >= 2
        \/ Single /\ via[c] = {"owner"}
\* A safety cut is lifted only after the hour since the second party's approval, or after 24 hours
\* since the owner's.
\* Rules: API-7.4.13.1, API-7.4.14, W-6.3.5
SafetyHoldKept ==
    \A c \in Ids : Row[c] = "osafety" /\ st[c] = "lifted" =>
        (Cardinality(via[c]) >= 2 /\ w2[c] >= Cool) \/ w1[c] >= Long
\* An ordinary owner cut keeps its one step: the owner's Lift acts at once.
\* Rules: API-7.4.13.1
OrdinaryOneStep == \A c \in Ids : Row[c] = "owner" /\ "owner" \in appr[c] => st[c] = "lifted"
\* Every cut can be lifted by those who may lift it.
\* Rules: API-7.4.13, API-7.4.13.1
EveryCutLiftable == \A c \in Ids : (st[c] = "in") ~> (st[c] = "lifted")

Inv == TypeOK
=============================================================================
