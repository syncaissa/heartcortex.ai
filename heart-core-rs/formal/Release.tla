------------------------------- MODULE Release -------------------------------
(***************************************************************************)
(* The kill switch: releases are in the log (HEART Command Center 1.0,     *)
(* Section 6.5 rules 1 and 2; HEART Warden 1.0, Section 15 rule 6).        *)
(*                                                                         *)
(* One Warden and the firmware images it may be asked to install. A        *)
(* release is a `release` entry in the public log, signed by the maker's   *)
(* release key. Some images are urgent: the root signed them as urgent.    *)
(* Honest witnesses cosign a head of the log as it is when they sign,      *)
(* dated with that time; the dishonest witnesses are below quorum, so      *)
(* every head with a quorum of the Warden's pinned witness keys is one the *)
(* honest witnesses signed (the set `heads`).                              *)
(*                                                                         *)
(* The attackers: the maker's release key (it writes a release entry for   *)
(* any image when it likes: being public is the point), and a hostile host *)
(* and Core, which offer any image any number of times with any head and   *)
(* any proof, say "verified" about any of them, show the Warden newer      *)
(* heads, and keep the Warden off for a while (its counter stops).         *)
(*                                                                         *)
(* The Warden's rules: it checks the proof itself, with its own pinned     *)
(* witness keys and its own trusted time (its floor, raised to the newest  *)
(* witnessed head it accepts, grown by its monotonic counter). A proof     *)
(* counts only under a head with a quorum, holding the image's release     *)
(* entry, whose `at` is at most Fresh ticks (1 hour) before the floor. It  *)
(* installs the image only once its trusted time is Long ticks (24 hours)  *)
(* past that head, or Short ticks (1 hour) for an urgent image.            *)
(*                                                                         *)
(* CoreDecides, StaleOk, NoWait and UrgentForAll are the mutations.        *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Imgs,      \* the firmware images
    Urgent,          \* the images the root signed as urgent
    Tmax,            \* the last tick of real time
    Fresh,           \* how old a head may be, in ticks (1 hour)
    Long, Short,     \* the wait after the head: 24 hours, and 1 hour for an urgent image
    CoreDecides,     \* mutation: the Warden takes the Core's verdict on a proof
    StaleOk,         \* mutation: the Warden takes a proof under any witnessed head, however old
    NoWait,          \* mutation: the Warden installs as soon as the proof checks
    UrgentForAll     \* mutation: every image waits only the urgent hour

ASSUME Urgent \subseteq Imgs /\ Fresh >= 0 /\ Short >= 1 /\ Long >= Short

Head == [at : 0..Tmax, ents : SUBSET Imgs]
NoProof == [at |-> -1, ents |-> {}]
Proofs == Head \cup {NoProof}       \* what the host may offer with an image

\* The wait the rule asks of image i, and the wait the Warden applies.
WaitOf(i) == IF i \in Urgent THEN Short ELSE Long
Wait(i) == IF UrgentForAll THEN Short ELSE WaitOf(i)

VARIABLES
    now,       \* real time
    on,        \* the Warden is on (its monotonic counter runs)
    floor,     \* the Warden's trusted time, -1 before its first witnessed head
    log,       \* the images with a release entry in the log
    heads,     \* the heads a quorum signed: [at (the time they were signed), ents (the log then)]
    staged,    \* staged[i]: the Warden holds image i with a proof it took
    inst,      \* inst[i]: image i is installed
    via,       \* ghost: via[i] = the proof the Warden took for i, and its floor then
    tInst      \* ghost: tInst[i] = the real time i was installed, or -1

vars == <<now, on, floor, log, heads, staged, inst, via, tInst>>

Init ==
    /\ now = 0 /\ on = TRUE /\ floor = -1
    /\ log = {} /\ heads = {}
    /\ staged = [i \in Imgs |-> FALSE] /\ inst = [i \in Imgs |-> FALSE]
    /\ via = [i \in Imgs |-> [h |-> NoProof, f |-> -1]] /\ tInst = [i \in Imgs |-> -1]

Max(a, b) == IF a >= b THEN a ELSE b
\* The floor after the Warden sees the proof h: raised to h's date when a quorum signed h.
Floor1(h) == IF h \in heads THEN Max(floor, h.at) ELSE floor
IsFresh(h) == Floor1(h) - h.at <= Fresh
\* The Warden's own check of a proof of image i's release entry under head h.
Valid(h, i) == CoreDecides \/ (h \in heads /\ i \in h.ents /\ (StaleOk \/ IsFresh(h)))

\* The maker's release key writes a release entry for image i.
Write(i) ==
    /\ i \notin log
    /\ log' = log \cup {i}
    /\ UNCHANGED <<now, on, floor, heads, staged, inst, via, tInst>>

\* The honest witnesses cosign the log as it is now.
Witness ==
    /\ [at |-> now, ents |-> log] \notin heads
    /\ heads' = heads \cup {[at |-> now, ents |-> log]}
    /\ UNCHANGED <<now, on, floor, log, staged, inst, via, tInst>>

\* The host offers image i with the proof h; the Warden keeps it only if the proof checks.
Offer(i, h) ==
    /\ on /\ ~staged[i]
    /\ floor' = Floor1(h)
    /\ IF Valid(h, i)
         THEN /\ staged' = [staged EXCEPT ![i] = TRUE]
              /\ via' = [via EXCEPT ![i] = [h |-> h, f |-> Floor1(h)]]
         ELSE UNCHANGED <<staged, via>>
    /\ UNCHANGED <<now, on, log, heads, inst, tInst>>

\* The Warden installs a staged image once its trusted time is the wait past the proof's head.
Install(i) ==
    /\ on /\ staged[i] /\ ~inst[i]
    /\ NoWait \/ floor - via[i].h.at >= Wait(i)
    /\ inst' = [inst EXCEPT ![i] = TRUE]
    /\ tInst' = [tInst EXCEPT ![i] = now]
    /\ UNCHANGED <<now, on, floor, log, heads, staged, via>>

\* The host delivers a renewal or a status carrying the head h: the Warden raises its floor.
SeeHead(h) ==
    /\ on /\ h \in heads /\ h.at > floor
    /\ floor' = h.at
    /\ UNCHANGED <<now, on, log, heads, staged, inst, via, tInst>>

\* Real time passes; the Warden's counter runs while it is on.
Tick ==
    /\ now < Tmax
    /\ now' = now + 1
    /\ floor' = IF on /\ floor >= 0 THEN floor + 1 ELSE floor
    /\ UNCHANGED <<on, log, heads, staged, inst, via, tInst>>

\* The host turns the Warden off or on. Its store (staged images, floor) is sealed and kept.
Power ==
    /\ on' = ~on
    /\ UNCHANGED <<now, floor, log, heads, staged, inst, via, tInst>>

Next ==
    \/ Witness \/ Tick \/ Power
    \/ \E i \in Imgs : Write(i) \/ Install(i) \/ \E h \in Proofs : Offer(i, h)
    \/ \E h \in Proofs : SeeHead(h)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ on \in BOOLEAN /\ floor \in -1..Tmax
    /\ log \subseteq Imgs /\ heads \subseteq Head
    /\ staged \in [Imgs -> BOOLEAN] /\ inst \in [Imgs -> BOOLEAN]
    /\ via \in [Imgs -> [h : Proofs, f : -1..Tmax]] /\ tInst \in [Imgs -> -1..Tmax]

\* Every installed image has a release entry in a head a quorum signed, no older than Fresh on the
\* Warden's trusted time when the Warden took it.
\* Rules: CC-6.5.1, CC-6.5.2, W-15.6
InstalledMeansLogged ==
    \A i \in Imgs : inst[i] =>
        via[i].h \in heads /\ i \in via[i].h.ents /\ via[i].f - via[i].h.at <= Fresh
\* Every installed image was installed at least 24 hours (1 hour if urgent) of real time after that
\* head, so its release was public that long before.
\* Rules: CC-6.5.2, W-15.6
InstalledAfterWait == \A i \in Imgs : inst[i] => tInst[i] - via[i].h.at >= WaitOf(i)

Inv == TypeOK
=============================================================================
