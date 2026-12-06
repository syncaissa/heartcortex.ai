----------------------------- MODULE DrillRefund -----------------------------
(***************************************************************************)
(* The kill switch: every drill ended by its salt is refunded (HEART API   *)
(* Standard 1.0, Section 7.4 rules 9.7, 10.5 and 11.1; HEART Warden 1.0,   *)
(* Section 6.2 rule 5; HEART Command Center 1.0, Section 4.6 rule 7).      *)
(*                                                                         *)
(* One device and two signers that count: the Command Center's cut key     *)
(* ("cc"), which sends drills and real cuts, and a cut authority ("auth"). *)
(* The attacker holds both keys and sends any cut at any time; it ends a   *)
(* drill with its salt whenever it likes, within the drill's day.          *)
(*                                                                         *)
(* The device keeps two counts on its saved monotonic clock:               *)
(*  - the Command Center's lapsing cut (rule 10.5): at most one cut from   *)
(*    the cc key in MonthW ticks (30 days); a drill counts there until its *)
(*    salt ends it, and is then taken off, always;                         *)
(*  - the cap on cuts from others (rule 11.1): at most DayCap in DayW      *)
(*    ticks and MonthCap in MonthW ticks, from all signers together; a     *)
(*    drill counts there until its salt ends it, and is taken off only if *)
(*    no MonthW ticks that hold its date already hold RefundMax drills     *)
(*    taken off (2 in 30 days); a later one stays counted.                 *)
(* A refund on the device cap is dated by the drill's own time, when the   *)
(* device applied its cut, and counted by those dates: no MonthW ticks, by *)
(* drill date, ever hold more than RefundMax refunds. A cut beyond either  *)
(* count is refused (409) and changes nothing. A drill its salt did not    *)
(* end lapses with the day and stays counted.                              *)
(*                                                                         *)
(* OneRefundADay, RefundAllFromCap, RefundAtSalt and CountAtSalt are the   *)
(* mutations.                                                              *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS DayW, MonthW,      \* the windows, in ticks (24 hours, 30 days)
    DayCap, MonthCap,        \* the device cap in those windows
    RefundMax,               \* drills taken off the device cap in MonthW ticks (2)
    Tmax,                    \* the last tick of the run
    MaxCuts,                 \* the most cuts the device applies in a run (a bound for TLC)
    OneRefundADay,           \* mutation: a drill is taken off both counts only if none was in the last DayW
    RefundAllFromCap,        \* mutation: every drill ended by its salt is taken off the device cap
    RefundAtSalt,            \* mutation: a refund is dated by the drill's salt Lift, not by the drill
    CountAtSalt              \* mutation: the refunds are counted in the MonthW ticks ending at the salt Lift

ASSUME DayW >= 1 /\ DayW <= MonthW /\ 1 <= DayCap /\ DayCap <= MonthCap /\ RefundMax >= 0

Keys == {"cc", "auth"}
Rec == [n : 0..MaxCuts, k : Keys, s : 0..Tmax, d : BOOLEAN]

VARIABLES
    now,       \* real time and the device's saved monotonic clock
    recs,      \* every cut from others the device applied: [n (its number), k, s (stamp), d (a drill)]
    salted,    \* the numbers of the drills their salt ended
    slotOff,   \* the drills taken off the count of rule 10.5
    capOff,    \* the drills taken off the device cap, with the drill's time: [n, s]
    bad        \* ghost: a real cut was refused, and drills ended by their salt are why

vars == <<now, recs, salted, slotOff, capOff, bad>>

Init == now = 0 /\ recs = {} /\ salted = {} /\ slotOff = {} /\ capOff = {} /\ bad = FALSE

InWin(s, W) == now - W < s /\ s <= now
CapOffN == {x.n : x \in capOff}
\* The device's counts.
CapUse(W) == Cardinality({r \in recs : InWin(r.s, W) /\ r.n \notin CapOffN})
CapOK == CapUse(DayW) < DayCap /\ CapUse(MonthW) < MonthCap
SlotOK == ~\E r \in recs : r.k = "cc" /\ InWin(r.s, MonthW) /\ r.n \notin slotOff
\* The same counts with every drill its salt ended taken away (for the property).
Plain == {r \in recs : ~(r.d /\ r.n \in salted)}
PlainOK(k) ==
    /\ Cardinality({r \in Plain : InWin(r.s, DayW)}) < DayCap
    /\ Cardinality({r \in Plain : InWin(r.s, MonthW)}) < MonthCap
    /\ (k = "cc" => ~\E r \in Plain : r.k = "cc" /\ InWin(r.s, MonthW))
\* The MonthW ticks ending at t hold the date s; the refunds dated in them; a drill dated s may be
\* taken off the cap only if no MonthW ticks that hold s already hold RefundMax refunds.
Holds(t, s) == t - MonthW < s /\ s <= t
RefundsIn(t) == {x \in capOff : Holds(t, x.s)}
RefundOK(s) == \A t \in s..(s + MonthW - 1) : Cardinality(RefundsIn(t)) < RefundMax
\* The drills kept to their schedule: never more than RefundMax in any MonthW ticks so far (beyond it,
\* the Command Center writes an alarm, rule 9.7).
OnSchedule == \A t \in 0..now : Cardinality({x \in recs : x.d /\ x.s <= t /\ t < x.s + MonthW}) <= RefundMax

\* A cut from k reaches the device: a drill (d) or a real cut.
Cut(k, d) ==
    /\ d => k = "cc"
    /\ Cardinality(recs) < MaxCuts
    /\ IF CapOK /\ (k = "cc" => SlotOK)
         THEN /\ recs' = recs \cup {[n |-> Cardinality(recs), k |-> k, s |-> now, d |-> d]}
              /\ UNCHANGED bad
         ELSE /\ bad' = (bad \/ (k = "cc" /\ ~d /\ PlainOK(k) /\ OnSchedule))
              /\ UNCHANGED recs
    /\ UNCHANGED <<now, salted, slotOff, capOff>>

\* The Command Center's Lift with the drill's salt, within the drill's day.
Salt(r) ==
    /\ r \in recs /\ r.d /\ r.n \notin salted /\ now - r.s < DayW
    /\ salted' = salted \cup {r.n}
    /\ LET recent == \E x \in capOff : InWin(x.s, DayW)
           slot == IF OneRefundADay THEN ~recent ELSE TRUE
           stamp == IF RefundAtSalt THEN now ELSE r.s
           cap == IF OneRefundADay THEN ~recent
                  ELSE IF CountAtSalt THEN Cardinality({x \in capOff : InWin(x.s, MonthW)}) < RefundMax
                  ELSE RefundAllFromCap \/ RefundOK(stamp)
       IN /\ slotOff' = IF slot THEN slotOff \cup {r.n} ELSE slotOff
          /\ capOff' = IF cap THEN capOff \cup {[n |-> r.n, s |-> stamp]} ELSE capOff
    /\ UNCHANGED <<now, recs, bad>>

Tick ==
    /\ now < Tmax
    /\ now' = now + 1
    /\ UNCHANGED <<recs, salted, slotOff, capOff, bad>>

Next == Tick \/ (\E k \in Keys, d \in BOOLEAN : Cut(k, d)) \/ (\E r \in recs : Salt(r))

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ recs \subseteq Rec
    /\ salted \subseteq 0..MaxCuts /\ slotOff \subseteq salted
    /\ capOff \subseteq [n : salted, s : 0..Tmax] /\ bad \in BOOLEAN

\* Drills never cost a real cut: a real cut of the Command Center is refused only if it would be
\* refused with every drill its salt ended taken away, while the drills keep to their schedule (at
\* most RefundMax in any MonthW ticks). So drill, drill, real never refuses the real cut.
\* Rules: API-7.4.9.7, API-7.4.10.5, W-6.2.5
DrillsNeverCostARealCut == ~bad
\* The device still bounds how often the brain is taken: cuts from others obeyed, drills included,
\* in any DayW or MonthW ticks are at most the cap plus RefundMax.
\* Rules: API-7.4.9.7, API-7.4.11.1, W-6.2.5
FlickerBounded ==
    /\ Cardinality({r \in recs : InWin(r.s, DayW)}) <= DayCap + RefundMax
    /\ Cardinality({r \in recs : InWin(r.s, MonthW)}) <= MonthCap + RefundMax
\* The Command Center's lapsing cut: at most one cut from its key in any MonthW ticks, other than
\* drills its salt ended.
\* Rules: API-7.4.10.5
OneLapsingCut == Cardinality({r \in Plain : r.k = "cc" /\ InWin(r.s, MonthW)}) <= 1
\* No MonthW ticks, by drill date, ever hold more than RefundMax drills taken off the device cap.
\* (Windows ending after Tmax + MonthW hold no date.)
\* Rules: API-7.4.9.7, API-7.4.11.1
RefundsBounded ==
    \A t \in 0..(Tmax + MonthW) : Cardinality({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)}) <= RefundMax

Inv == TypeOK /\ (\A x \in capOff : \E r \in recs : r.n = x.n /\ r.d /\ r.s <= x.s)
=============================================================================
