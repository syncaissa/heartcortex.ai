------------------------------- MODULE DeadMan -------------------------------
(***************************************************************************)
(* The kill switch at the Command Center: a person approves the lease      *)
(* policy, and it ends (HEART Command Center 1.0, Section 4.8; HEART API   *)
(* Standard 1.0, Section 7.4 rule 3.5; HEART Warden 1.0, Section 5 rule    *)
(* 11).                                                                    *)
(*                                                                         *)
(* Two lease policies: "own", the policy of an owner's own device, and     *)
(* "fleet", the policy of a fleet whose owners delegated it to operators.  *)
(* A policy ends Life ticks (30 days) after a person last approved it; the *)
(* Command Center signs a lease under it only before then. Renewals and    *)
(* every automatic action leave the approval date alone.                   *)
(*                                                                         *)
(* A fresh approval, or any change that gives the AI more, is an           *)
(* extension, made as a lift is: the owner extends their own device's      *)
(* policy in one step; a fleet extension needs two persons with passkeys   *)
(* (a proposer and an approver, not the same person) and acts Cool ticks   *)
(* (1 hour) after the second approval. Within that hour either may         *)
(* withdraw it. A change that gives the AI less acts at once and moves no  *)
(* date, so it is not modelled.                                            *)
(*                                                                         *)
(* The persons act as they like (an AI may have persuaded them); the       *)
(* Command Center renews leases whenever its rules allow. Time passes in   *)
(* ticks, with no end.                                                     *)
(*                                                                         *)
(* RenewalRefreshes and ExtendOneKey are the mutations.                    *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Ops,      \* the operators who may propose and approve fleet extensions
    Life, Cool,     \* a policy's life (30 days) and the extension's hold (1 hour), in ticks
    RenewalRefreshes,  \* mutation: a renewal moves the policy's approval date
    ExtendOneKey       \* mutation: a fleet extension needs one person only

ASSUME Life >= 1 /\ Cool >= 1

Pols == {"own", "fleet"}
NoProp == [by |-> "none", second |-> "none", held |-> -1]
NoExt == [persons |-> {}, waited |-> -1]

VARIABLES
    age,       \* age[p]: ticks since the policy's approval date, as the Command Center keeps it (stops at Life)
    tage,      \* ghost: ticks since a person last approved policy p (stops at Life)
    prop,      \* the fleet extension in progress: proposer, second approver, ticks held
    lastLease, \* ghost: lastLease[p], tage[p] when the last lease under p was signed, or -1
    lastExt    \* ghost: the persons and the hold of the last fleet extension that acted

vars == <<age, tage, prop, lastLease, lastExt>>

Init ==
    /\ age = [p \in Pols |-> 0] /\ tage = [p \in Pols |-> 0]
    /\ prop = NoProp
    /\ lastLease = [p \in Pols |-> -1] /\ lastExt = NoExt

\* The owner approves their own device's policy again, present: one step.
OwnerApprove ==
    /\ age' = [age EXCEPT !["own"] = 0] /\ tage' = [tage EXCEPT !["own"] = 0]
    /\ UNCHANGED <<prop, lastLease, lastExt>>

Propose(o) ==
    /\ prop = NoProp
    /\ prop' = [by |-> o, second |-> "none", held |-> -1]
    /\ UNCHANGED <<age, tage, lastLease, lastExt>>

Second(o) ==
    /\ prop.by # "none" /\ prop.second = "none"
    /\ ExtendOneKey \/ o # prop.by
    /\ prop' = [prop EXCEPT !.second = o, !.held = 0]
    /\ UNCHANGED <<age, tage, lastLease, lastExt>>

Withdraw ==
    /\ prop # NoProp
    /\ prop' = NoProp
    /\ UNCHANGED <<age, tage, lastLease, lastExt>>

\* The fleet extension acts after its hold: the persons' approval is the policy's new date.
Act ==
    /\ prop.held >= Cool
    /\ age' = [age EXCEPT !["fleet"] = 0] /\ tage' = [tage EXCEPT !["fleet"] = 0]
    /\ lastExt' = [persons |-> {prop.by, prop.second}, waited |-> prop.held]
    /\ prop' = NoProp
    /\ UNCHANGED lastLease

\* The Command Center signs a lease under policy p, only before the policy ends.
Renew(p) ==
    /\ age[p] < Life
    /\ lastLease' = [lastLease EXCEPT ![p] = tage[p]]
    /\ age' = IF RenewalRefreshes THEN [age EXCEPT ![p] = 0] ELSE age
    /\ UNCHANGED <<tage, prop, lastExt>>

Up(x, m) == IF x < m THEN x + 1 ELSE x
Tick ==
    /\ age' = [p \in Pols |-> Up(age[p], Life)]
    /\ tage' = [p \in Pols |-> Up(tage[p], Life)]
    /\ prop' = IF prop.held >= 0 THEN [prop EXCEPT !.held = Up(@, Cool)] ELSE prop
    /\ UNCHANGED <<lastLease, lastExt>>

Next ==
    \/ Tick \/ OwnerApprove \/ Withdraw \/ Act
    \/ \E o \in Ops : Propose(o) \/ Second(o)
    \/ \E p \in Pols : Renew(p)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ age \in [Pols -> 0..Life] /\ tage \in [Pols -> 0..Life]
    /\ prop.held \in -1..Cool
    /\ lastLease \in [Pols -> -1..Life]
    /\ lastExt.waited \in -1..Cool

\* No lease is signed under a policy Life or more ticks after a person last approved it.
\* Rules: CC-4.8.2, API-7.4.3.5, W-5.11
NoLeasePastPolicy == \A p \in Pols : lastLease[p] < Life
\* A fleet extension acts only with two different persons and after its hold, as a lift does.
\* Rules: CC-4.8.3, CC-4.8.4, API-7.4.13.1
ExtensionLikeLift == lastExt = NoExt \/ (Cardinality(lastExt.persons) >= 2 /\ lastExt.waited >= Cool)

\* Only a person moves the approval date.
Inv == TypeOK /\ age = tage
=============================================================================
