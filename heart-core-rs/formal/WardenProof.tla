----------------------------- MODULE WardenProof -----------------------------
(***************************************************************************)
(* The kill switch: a fresh, stapled log proof at the Warden (HEART API    *)
(* Standard 1.0, Section 7.4 rules 10.2, 10.3, 10.6 and 14; HEART Warden   *)
(* 1.0, Section 5 rule 12 and Section 6.2 rule 5, 6.3 rule 2).             *)
(*                                                                         *)
(* One device with a Warden and a pinned root. One wide cut and its Lift   *)
(* (a Lift beyond the owner's own, so it carries `liftLog`). The public    *)
(* log holds the cut's entry and the Lift's entry once the Command Center  *)
(* writes them. Honest witnesses cosign a head of the log as it is at the  *)
(* time they sign, dated with that time; the dishonest witnesses are below *)
(* quorum, so every head with a quorum of the Warden's pinned witness keys *)
(* is one the honest witnesses signed (the set `heads`).                   *)
(*                                                                         *)
(* The attackers: a compromised Command Center, which writes its entries   *)
(* when it likes; a hostile host and Core, which deliver the cut and the   *)
(* Lift any number of times, with any head and any proof (a head no        *)
(* quorum signed, a head that does not hold the entry, an old head), and   *)
(* which say "verified" about any of them. The host also keeps the Warden  *)
(* off for a while (its monotonic counter stops).                          *)
(*                                                                         *)
(* The Warden's rules: it checks every proof itself, with its own pinned   *)
(* witness keys and its own trusted time (its floor, raised to the newest  *)
(* witnessed head it accepts, grown by its monotonic counter). A proof     *)
(* counts only under a head with a quorum, holding the entry, whose `at`   *)
(* is at most Fresh ticks (1 hour) before the floor. A wide cut with no    *)
(* such proof is applied as provisional and lapses after Lapse ticks; it   *)
(* becomes lasting when a copy with a fresh proof comes. A Lift with no    *)
(* such proof is pending (202, `proof: "stale"`) and the cut stays; the    *)
(* cooling-off (Cool ticks on the counter) starts when the Warden holds a  *)
(* complete Lift with a fresh proof of its `lift` entry.                   *)
(*                                                                         *)
(* StaleOk, CoreDecides, NoLiftLog and StaleRefuses are the mutations.     *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Tmax,      \* the last tick of real time
    Fresh,           \* how old a head may be, in ticks (1 hour)
    Cool,            \* the cooling-off of a Lift, in ticks
    Lapse,           \* a provisional cut's life, in ticks (24 hours)
    StaleOk,         \* mutation: the Warden takes a proof under any witnessed head, however old
    CoreDecides,     \* mutation: the Warden takes the Core's verdict on a proof
    NoLiftLog,       \* mutation: a Lift needs no log proof of its own entry
    StaleRefuses     \* mutation: a wide cut with a stale proof is refused, not provisional

ASSUME Fresh >= 0 /\ Cool >= 1 /\ Lapse >= 1

Ents == {"cut", "lift"}
Head == [at : 0..Tmax, ents : SUBSET Ents]
NoProof == [at |-> -1, ents |-> {}]
Proofs == Head \cup {NoProof}       \* what the host may staple to a message

VARIABLES
    now,       \* real time
    on,        \* the Warden is on (its monotonic counter runs)
    floor,     \* the Warden's trusted time, -1 before its first witnessed head
    log,       \* the entries the Command Center has written
    heads,     \* the heads a quorum signed: [at (the time they were signed), ents (the log then)]
    cut,       \* "none", "prov" (provisional), "last" (lasting), "lifted", "lapsed"
    age,       \* the provisional cut's age on the counter
    lift,      \* "none", "pending", "held"
    hold,      \* the held Lift's time on the counter
    cutVia,    \* ghost: the proof under which the cut became lasting, and the floor then
    liftVia,   \* ghost: the proof under which the Lift was held, and the floor then
    refused    \* ghost: a wide cut was refused

vars == <<now, on, floor, log, heads, cut, age, lift, hold, cutVia, liftVia, refused>>

Init ==
    /\ now = 0 /\ on = TRUE /\ floor = -1
    /\ log = {} /\ heads = {}
    /\ cut = "none" /\ age = 0 /\ lift = "none" /\ hold = 0
    /\ cutVia = [h |-> NoProof, f |-> -1] /\ liftVia = [h |-> NoProof, f |-> -1]
    /\ refused = FALSE

Max(a, b) == IF a >= b THEN a ELSE b
\* The floor after the Warden sees the proof h: raised to h's date when a quorum signed h.
Floor1(h) == IF h \in heads THEN Max(floor, h.at) ELSE floor
IsFresh(h) == Floor1(h) - h.at <= Fresh
\* The Warden's own check of a proof of entry e under head h.
Valid(h, e) == CoreDecides \/ (h \in heads /\ e \in h.ents /\ (StaleOk \/ IsFresh(h)))
Stale(h, e) == h \in heads /\ e \in h.ents /\ ~IsFresh(h)

\* The Command Center writes an entry (a Lift's entry only after its cut's).
Write(e) ==
    /\ e \notin log /\ (e = "lift" => "cut" \in log)
    /\ log' = log \cup {e}
    /\ UNCHANGED <<now, on, floor, heads, cut, age, lift, hold, cutVia, liftVia, refused>>

\* The honest witnesses cosign the log as it is now.
Witness ==
    /\ [at |-> now, ents |-> log] \notin heads
    /\ heads' = heads \cup {[at |-> now, ents |-> log]}
    /\ UNCHANGED <<now, on, floor, log, cut, age, lift, hold, cutVia, liftVia, refused>>

\* The host delivers the wide cut with the proof h.
DeliverCut(h) ==
    /\ on /\ cut \in {"none", "prov"}
    /\ floor' = Floor1(h)
    /\ IF Valid(h, "cut")
         THEN /\ cut' = "last" /\ cutVia' = [h |-> h, f |-> Floor1(h)]
              /\ UNCHANGED <<age, refused>>
         ELSE IF StaleRefuses /\ Stale(h, "cut") /\ cut = "none"
         THEN /\ refused' = TRUE
              /\ UNCHANGED <<cut, age, cutVia>>
         ELSE /\ cut' = "prov"                   \* applied at once; a copy changes nothing
              /\ UNCHANGED <<age, cutVia, refused>>
    /\ UNCHANGED <<now, on, log, heads, lift, hold, liftVia>>

\* The host delivers the complete Lift with the proof h of its own entry.
DeliverLift(h) ==
    /\ on /\ cut \in {"prov", "last"} /\ lift \in {"none", "pending"}
    /\ floor' = Floor1(h)
    /\ IF NoLiftLog \/ Valid(h, "lift")
         THEN /\ lift' = "held" /\ hold' = 0 /\ liftVia' = [h |-> h, f |-> Floor1(h)]
         ELSE /\ lift' = "pending"
              /\ UNCHANGED <<hold, liftVia>>
    /\ UNCHANGED <<now, on, log, heads, cut, age, cutVia, refused>>

\* The host delivers a renewal or a status carrying the head h: the Warden raises its floor.
SeeHead(h) ==
    /\ on /\ h \in heads /\ h.at > floor
    /\ floor' = h.at
    /\ UNCHANGED <<now, on, log, heads, cut, age, lift, hold, cutVia, liftVia, refused>>

\* The Warden applies a held Lift once it has cooled, if the cut is still in force.
Apply ==
    /\ on /\ lift = "held" /\ hold >= Cool /\ cut \in {"prov", "last"}
    /\ cut' = "lifted"
    /\ UNCHANGED <<now, on, floor, log, heads, age, lift, hold, cutVia, liftVia, refused>>

LapseCut ==
    /\ on /\ cut = "prov" /\ age >= Lapse
    /\ cut' = "lapsed"
    /\ UNCHANGED <<now, on, floor, log, heads, age, lift, hold, cutVia, liftVia, refused>>

Up(x, m) == IF x < m THEN x + 1 ELSE x
\* Real time passes; the Warden's counter runs while it is on.
Tick ==
    /\ now < Tmax
    /\ now' = now + 1
    /\ IF on
         THEN /\ floor' = IF floor >= 0 THEN floor + 1 ELSE floor
              /\ age' = IF cut = "prov" THEN Up(age, Lapse) ELSE age
              /\ hold' = IF lift = "held" THEN Up(hold, Cool) ELSE hold
         ELSE UNCHANGED <<floor, age, hold>>
    /\ UNCHANGED <<on, log, heads, cut, lift, cutVia, liftVia, refused>>

\* The host turns the Warden off or on. Its store (cuts, floor, held Lift) is sealed and kept.
Power ==
    /\ on' = ~on
    /\ UNCHANGED <<now, floor, log, heads, cut, age, lift, hold, cutVia, liftVia, refused>>

Next ==
    \/ Witness \/ Apply \/ LapseCut \/ Tick \/ Power
    \/ \E e \in Ents : Write(e)
    \/ \E h \in Proofs : DeliverCut(h) \/ DeliverLift(h) \/ SeeHead(h)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ on \in BOOLEAN /\ floor \in -1..Tmax
    /\ log \subseteq Ents /\ heads \subseteq Head
    /\ cut \in {"none", "prov", "last", "lifted", "lapsed"} /\ age \in 0..Lapse
    /\ lift \in {"none", "pending", "held"} /\ hold \in 0..Cool
    /\ refused \in BOOLEAN

ProofOK(v, e) == v.h \in heads /\ e \in v.h.ents /\ v.f - v.h.at <= Fresh

\* Every lasting wide cut and every held or applied Lift rests on a head a quorum signed, holding its
\* entry, no older than Fresh on the Warden's trusted time when the Warden took it.
\* Rules: API-7.4.10.6, API-7.4.10.2, W-5.12, W-6.2.5, W-6.3.2
OnlyFreshProofs ==
    /\ cut = "last" => ProofOK(cutVia, "cut")
    /\ lift = "held" => ProofOK(liftVia, "lift")
\* A Lift acts only after its own entry is in a fresh witnessed head, and the cooling-off counted
\* from when the Warden held it with that proof.
\* Rules: API-7.4.10.6, API-7.4.14, W-6.3.2
LiftWaitsForProof == cut = "lifted" => lift = "held" /\ ProofOK(liftVia, "lift") /\ hold >= Cool
\* A stale proof never stops a cut: a wide cut is lasting or provisional, never refused.
\* Rules: API-7.4.10.6, API-7.4.10.3
CutNeverRefusedForStaleness == ~refused

\* The floor never runs ahead of real time; heads are dated in the past and hold the log of then.
Inv == /\ TypeOK
       /\ floor <= now
       /\ \A h \in heads : h.at <= now /\ h.ents \subseteq log
=============================================================================
