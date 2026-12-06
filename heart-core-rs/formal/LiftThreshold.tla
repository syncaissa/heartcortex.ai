---------------------------- MODULE LiftThreshold ----------------------------
(***************************************************************************)
(* The kill switch: a lift is harder than a cut (HEART API Standard 1.0,   *)
(* Section 7.4 rules 13 and 13.1; HEART Command Center 1.0, Section 4.4;   *)
(* HEART Warden 1.0, Section 6.3 rule 5).                                  *)
(*                                                                         *)
(* One device and its cuts, each with a row of the who-lifts table (Row).  *)
(* The rows: "owner" (the owner's own cut), "cc" (the Command Center's     *)
(* cut of this device), "self" (a self-cut, or a cut after a rollback or a *)
(* full memory), "authU" (an authority's lasting wide cut, unconfirmed,    *)
(* `device:` scope), "authC" (a wide cut another authority confirmed),     *)
(* "drill" (a Command Center drill), "moving" (the system's own            *)
(* `offline-ended` or `moving` cut) and "rootcut" (the root's own cut).    *)
(*                                                                         *)
(* The attacker holds every key and persuades every person: it sends any   *)
(* Lift with any parties, any number of times, restarts the device, and    *)
(* cuts again at any time. A Lift whose parties match no path of its row   *)
(* is pending or refused and changes nothing, so only complete Lifts are   *)
(* sent here. The rules:                                                   *)
(*  - Two parties. Each row's paths name two parties at least: the lift    *)
(*    key and the owner, or the authority key and the owner's part. The    *)
(*    root path counts as five. A confirmed cut has two cutters and is     *)
(*    lifted only by the root path.                                        *)
(*  - The cooling-off. The device holds a complete Lift for Cool ticks (1  *)
(*    hour) on its saved monotonic clock, then applies it if the cut is    *)
(*    still in force. A copy changes nothing; a restart keeps the time     *)
(*    already waited. On the root path the wait counted in public          *)
(*    (Lift.tla) is the cooling-off: Cool for an unconfirmed cut, Long (24 *)
(*    hours) for a confirmed one.                                          *)
(*  - Exceptions, one party and no cooling-off: the owner's own cut by the *)
(*    owner; the root's own cut by the root; a drill by the lift key with  *)
(*    its salt; the system's `offline-ended` and `moving` cuts.            *)
(* A new cut is a new ID: it stays whatever a held Lift does.              *)
(*                                                                         *)
(* OneKey, CoolFromCut, HeldDoneOnRestart and ConfirmedRetract are the     *)
(* mutations.                                                              *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, Sequences

CONSTANTS Row,     \* Row[c]: the row of cut c (a tuple, one per cut)
    Cool, Long,    \* the cooling-off (1 hour) and a confirmed cut's root-path wait (24 hours), in ticks
    OneKey,            \* mutation: the lift key alone lifts a Command Center cut
    CoolFromCut,       \* mutation: the hour is counted from the cut, not from the complete Lift
    HeldDoneOnRestart, \* mutation: a restart treats held Lifts as cooled
    ConfirmedRetract   \* mutation: an authority retracts a confirmed cut (its key and the owner's part)

ASSUME Cool >= 1 /\ Long >= Cool

\* The cuts of the configurations (Row <- RowsA, or Row <- RowsB).
RowsA == <<"cc", "authC", "owner", "self">>
RowsB == <<"authU", "drill", "moving", "rootcut">>

Ids == 1..Len(Row)
Rows == {"owner", "cc", "self", "authU", "authC", "drill", "moving", "rootcut"}
ASSUME \A c \in Ids : Row[c] \in Rows

\* The paths that complete a Lift of each row: each a set of parties.
Paths(r) ==
    CASE r = "owner"   -> {{"owner"}}
      [] r = "cc"      -> {{"liftkey", "owner"}} \cup (IF OneKey THEN {{"liftkey"}} ELSE {})
      [] r = "self"    -> {{"liftkey", "owner"}}
      [] r = "authU"   -> {{"root"}, {"authkey", "owner"}}
      [] r = "authC"   -> {{"root"}} \cup (IF ConfirmedRetract THEN {{"authkey", "owner"}} ELSE {})
      [] r = "drill"   -> {{"liftkey", "salt"}, {"liftkey", "owner"}}
      [] r = "moving"  -> {{"system"}}
      [] r = "rootcut" -> {{"root"}}
\* The five exceptions of rule 13.1.3.
Exempt(r, p) ==
    \/ r = "owner" /\ p = {"owner"}
    \/ r = "rootcut" /\ p = {"root"}
    \/ r = "drill" /\ p = {"liftkey", "salt"}
    \/ r = "moving" /\ p = {"system"}
RootPath(r, p) == r \in {"authU", "authC"} /\ p = {"root"}
RootWait(r) == IF r = "authC" THEN Long ELSE Cool
Cutters(r) == IF r = "authC" THEN 2 ELSE 1
Parties(p) == IF "root" \in p THEN 5 ELSE Cardinality(p)

VARIABLES
    st,      \* st[c]: "none" (not sent yet), "in" (in force), "lifted"
    hold,    \* hold[c]: the device's timer on the held Lift of c, or -1 when none is held
    thold,   \* ghost: the real time since the held Lift of c became complete, or -1
    age,     \* age[c]: ticks since cut c (kept only for the mutation CoolFromCut; else 0)
    via,     \* via[c]: the path of the held or applied Lift of c ({} when none)
    waited,  \* ghost: the cooling-off the Lift that lifted c waited, or -1
    asked    \* ghost: the owner sent the Lift of their own cut c

vars == <<st, hold, thold, age, via, waited, asked>>

Init ==
    /\ st = [c \in Ids |-> "none"]
    /\ hold = [c \in Ids |-> -1] /\ thold = [c \in Ids |-> -1] /\ age = [c \in Ids |-> 0]
    /\ via = [c \in Ids |-> {}] /\ waited = [c \in Ids |-> -1] /\ asked = [c \in Ids |-> FALSE]

Cut(c) ==
    /\ st[c] = "none"
    /\ st' = [st EXCEPT ![c] = "in"]
    /\ UNCHANGED <<hold, thold, age, via, waited, asked>>

LiftNow(c, p, w) ==
    /\ st' = [st EXCEPT ![c] = "lifted"]
    /\ via' = [via EXCEPT ![c] = p]
    /\ waited' = [waited EXCEPT ![c] = w]
    /\ hold' = [hold EXCEPT ![c] = -1] /\ thold' = [thold EXCEPT ![c] = -1]

\* A complete Lift of cut c by the parties p arrives.
Lift(c, p) ==
    /\ st[c] = "in" /\ p \in Paths(Row[c])
    /\ IF Exempt(Row[c], p) \/ RootPath(Row[c], p)
         THEN /\ LiftNow(c, p, IF RootPath(Row[c], p) THEN RootWait(Row[c]) ELSE 0)
              /\ asked' = [asked EXCEPT ![c] = @ \/ (Row[c] = "owner")]
              /\ UNCHANGED age
         ELSE /\ hold[c] = -1                         \* held; a copy of a held Lift changes nothing
              /\ hold' = [hold EXCEPT ![c] = 0] /\ thold' = [thold EXCEPT ![c] = 0]
              /\ via' = [via EXCEPT ![c] = p]
              /\ UNCHANGED <<st, age, waited, asked>>

Cooled(c) == IF CoolFromCut THEN age[c] >= Cool ELSE hold[c] >= Cool

\* The device applies a held Lift once it has cooled, if the cut is still in force.
Apply(c) ==
    /\ st[c] = "in" /\ hold[c] >= 0 /\ Cooled(c)
    /\ LiftNow(c, via[c], thold[c])
    /\ UNCHANGED <<age, asked>>

Up(x) == IF x >= 0 /\ x < Cool THEN x + 1 ELSE x
TickEnabled ==
    \E c \in Ids : (hold[c] >= 0 /\ hold[c] < Cool) \/ (thold[c] >= 0 /\ thold[c] < Cool)
                   \/ (CoolFromCut /\ st[c] = "in" /\ age[c] < Cool)
Tick ==
    /\ TickEnabled
    /\ hold' = [c \in Ids |-> Up(hold[c])]
    /\ thold' = [c \in Ids |-> Up(thold[c])]
    /\ age' = [c \in Ids |-> IF CoolFromCut /\ st[c] = "in" /\ age[c] < Cool THEN age[c] + 1 ELSE age[c]]
    /\ UNCHANGED <<st, via, waited, asked>>

\* A restart: the held Lifts and their timers are saved state, so only the mutation changes anything.
Restart ==
    /\ HeldDoneOnRestart /\ \E c \in Ids : hold[c] >= 0 /\ hold[c] < Cool
    /\ hold' = [c \in Ids |-> IF hold[c] >= 0 THEN Cool ELSE -1]
    /\ UNCHANGED <<st, thold, age, via, waited, asked>>

Next ==
    \/ Tick \/ Restart
    \/ \E c \in Ids : Cut(c) \/ Apply(c) \/ \E p \in Paths(Row[c]) : Lift(c, p)

Spec == Init /\ [][Next]_vars

\* The honest run: whoever may lift a cut sends its Lift, time passes, and the device applies it.
LiveSpec == Spec /\ WF_vars(Tick) /\ \A c \in Ids : WF_vars(Apply(c)) /\ WF_vars(\E p \in Paths(Row[c]) : Lift(c, p))

TypeOK ==
    /\ st \in [Ids -> {"none", "in", "lifted"}]
    /\ hold \in [Ids -> -1..Cool] /\ thold \in [Ids -> -1..Cool] /\ age \in [Ids -> 0..Cool]
    /\ waited \in [Ids -> -1..Long] /\ asked \in [Ids -> BOOLEAN]

\* Every Lift that lifted a cut had more parties than the cut had cutters (the root path counts
\* five), unless it is one of the exceptions.
\* Rules: API-7.4.13, API-7.4.13.1, CC-4.4.8
MoreSignersToLift ==
    \A c \in Ids : st[c] = "lifted" => Exempt(Row[c], via[c]) \/ Parties(via[c]) > Cutters(Row[c])
\* Every Lift that lifted a cut waited the cooling-off in real time since it was complete (on the root
\* path, its public wait), unless it is one of the exceptions.
\* Rules: API-7.4.13.1, API-7.4.14, W-6.3.5, CC-4.4.8
CoolingHeld ==
    \A c \in Ids : st[c] = "lifted" => Exempt(Row[c], via[c]) \/ waited[c] >= Cool
\* Every cut can be lifted: when those who may lift it send their Lift, it is lifted.
\* Rules: API-7.4.13, API-7.4.13.1
EveryCutLiftable == \A c \in Ids : (st[c] = "in") ~> (st[c] = "lifted")
\* The owner's Lift of their own cut acts in the step it arrives: never held.
\* Rules: API-7.4.13.1
OwnerOneStep == [](\A c \in Ids : asked[c] => st[c] = "lifted" /\ hold[c] = -1 /\ waited[c] = 0)

\* The held timers and the ghost agree in the design.
Inv == TypeOK /\ hold = thold
=============================================================================
