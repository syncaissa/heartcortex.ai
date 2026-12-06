------------------------------- MODULE Limits -------------------------------
(***************************************************************************)
(* The kill switch: the limits on one signer's wide cuts, as every device  *)
(* holds them itself (HEART API Standard 1.0, Section 7.4 rules 10 and 11; *)
(* HEART Command Center 1.0, Section 4.6 rule 4).                          *)
(*                                                                         *)
(* One signer's key is stolen. The attacker sends wide cuts with IDs       *)
(* 1..N, each with its log proof (logged) or without (unlogged), any       *)
(* number of times, in any order. The root lifts any cut at any time. Time *)
(* is the device's own saved clock, in ticks: a provisional cut lapses     *)
(* after LapseT ticks (24 hours), and the window is Window ticks (30       *)
(* days). The limits:                                                      *)
(*  - A logged wide cut is lasting only when no OTHER lasting wide cut     *)
(*    from the signer is in force and fewer than MaxLasting OTHER lasting  *)
(*    wide cuts from it are in the window; otherwise it is provisional     *)
(*    (over its limits), lapses, and never comes back.                     *)
(*  - An unlogged wide cut is obeyed, provisional, only when no OTHER wide *)
(*    cut entered the device without its log in the window, whoever       *)
(*    signed it; otherwise it is refused (409). The test counts every     *)
(*    signer's records, so with one signer here it is the same test;      *)
(*    DeviceCap.tla checks it with many signers.                           *)
(*  - The logged version of a provisional cut in force upgrades it only    *)
(*    if the lasting test passes NOW (else nothing changes; a later resend *)
(*    is judged again). The upgrade makes it lasting; it still counts as   *)
(*    the signer's unlogged cut.                                           *)
(*  - One record per cut ID: a cut that lapsed for want of its log comes   *)
(*    back with its logged version, under the same record.                 *)
(* Every unconfirmed: confirmations (another authority's act) are not      *)
(* modelled here.                                                          *)
(*                                                                         *)
(* SkipRecheck and UpgradeSetsLogged are the mutations.                    *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS N, LapseT, Window, MaxLasting,
    SkipRecheck,        \* mutation: the logged version upgrades a provisional cut without the lasting test
    UpgradeSetsLogged   \* mutation: an upgrade marks the record as entered with its log

ASSUME LapseT < Window

Ids == 1..N
Prov == {"provLog", "provLimit"}
InForce == {"lasting", "provLog", "provLimit"}

VARIABLES
    status,   \* none, lasting, provLog (for want of a log), provLimit (over limits), lifted, lapsedLog, lapsedFinal
    rec,      \* the limit record of each ID: has, logged (entered with its log), lasting
    age,      \* ticks since the record was made (saturates at Window)
    held,     \* ticks a provisional cut has been in force (saturates at LapseT)
    unl       \* ghost: the cut entered without its log

vars == <<status, rec, age, held, unl>>

NoRec == [has |-> FALSE, logged |-> FALSE, lasting |-> FALSE]

Init ==
    /\ status = [c \in Ids |-> "none"]
    /\ rec = [c \in Ids |-> NoRec]
    /\ age = [c \in Ids |-> 0]
    /\ held = [c \in Ids |-> 0]
    /\ unl = [c \in Ids |-> FALSE]

InWindow(d) == rec[d].has /\ age[d] < Window
LastingOK(c) ==
    /\ ~\E d \in Ids \ {c} : status[d] = "lasting"
    /\ Cardinality({d \in Ids \ {c} : InWindow(d) /\ rec[d].lasting}) < MaxLasting
UnloggedOK(c) == ~\E d \in Ids \ {c} : InWindow(d) /\ ~rec[d].logged

\* The logged version of cut c arrives.
ArriveLogged(c) ==
    \/ /\ status[c] = "provLog"                          \* upgrade in place, only if the test passes now
       /\ SkipRecheck \/ LastingOK(c)
       /\ status' = [status EXCEPT ![c] = "lasting"]
       /\ rec' = [rec EXCEPT ![c].lasting = TRUE, ![c].logged = IF UpgradeSetsLogged THEN TRUE ELSE @]
       /\ UNCHANGED <<age, held, unl>>
    \/ /\ status[c] \in {"none", "lapsedLog"}            \* new, or back after lapsing for want of its log
       /\ LET ok == LastingOK(c) IN
          /\ status' = [status EXCEPT ![c] = IF ok THEN "lasting" ELSE "provLimit"]
          /\ rec' = [rec EXCEPT ![c] = IF @.has THEN [@ EXCEPT !.lasting = @ \/ ok]
                                       ELSE [has |-> TRUE, logged |-> TRUE, lasting |-> ok]]
          /\ age' = IF rec[c].has THEN age ELSE [age EXCEPT ![c] = 0]
          /\ held' = [held EXCEPT ![c] = 0]
          /\ UNCHANGED unl

\* The unlogged version of cut c arrives: obeyed (provisional) or refused with 409.
ArriveUnlogged(c) ==
    /\ status[c] = "none" /\ UnloggedOK(c)
    /\ status' = [status EXCEPT ![c] = "provLog"]
    /\ rec' = [rec EXCEPT ![c] = [has |-> TRUE, logged |-> FALSE, lasting |-> FALSE]]
    /\ age' = [age EXCEPT ![c] = 0] /\ held' = [held EXCEPT ![c] = 0]
    /\ unl' = [unl EXCEPT ![c] = TRUE]

Tick ==
    /\ age' = [c \in Ids |-> IF rec[c].has /\ age[c] < Window THEN age[c] + 1 ELSE age[c]]
    /\ held' = [c \in Ids |-> IF status[c] \in Prov /\ held[c] < LapseT THEN held[c] + 1 ELSE held[c]]
    /\ UNCHANGED <<status, rec, unl>>

\* A provisional cut lapses; only one provisional for want of its log may come back.
Lapse(c) ==
    /\ status[c] \in Prov /\ held[c] >= LapseT
    /\ status' = [status EXCEPT ![c] = IF @ = "provLog" THEN "lapsedLog" ELSE "lapsedFinal"]
    /\ UNCHANGED <<rec, age, held, unl>>

\* The root lifts a cut in force.
Lift(c) ==
    /\ status[c] \in InForce
    /\ status' = [status EXCEPT ![c] = "lifted"]
    /\ UNCHANGED <<rec, age, held, unl>>

Next == Tick \/ \E c \in Ids : ArriveLogged(c) \/ ArriveUnlogged(c) \/ Lapse(c) \/ Lift(c)

Spec == Init /\ [][Next]_vars

\* At most one lasting wide cut from the signer is in force.
\* Rules: API-7.4.11, CC-4.6.4
OneLasting == Cardinality({c \in Ids : status[c] = "lasting"}) <= 1
\* At most MaxLasting lasting wide cuts from the signer in the window.
\* Rules: API-7.4.11, CC-4.6.4
FewLasting == Cardinality({c \in Ids : InWindow(c) /\ rec[c].lasting}) <= MaxLasting
\* At most one wide cut obeyed without its log in the window on the device, whoever signs
\* (DeviceCap.tla checks it with many signers).
\* Rules: API-7.4.11, CC-4.6.4
OneUnlogged == Cardinality({c \in Ids : InWindow(c) /\ unl[c]}) <= 1
\* A provisional cut never outlives its lapse time.
\* Rules: API-7.4.10.3, CC-4.6.5, W-6.2.5
ProvisionalFades == \A c \in Ids : status[c] \in Prov => held[c] <= LapseT
=============================================================================
