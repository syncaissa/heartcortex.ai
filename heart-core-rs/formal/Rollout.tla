------------------------------ MODULE Rollout ------------------------------
(***************************************************************************)
(* The kill switch: broad cuts arrive in steps (HEART API Standard 1.0,    *)
(* Section 7.4 rule 9.8; HEART Warden 1.0, Section 6.2 rule 9; HEART       *)
(* Command Center 1.0, Section 4.7 and Section 6.2 rule 9).                *)
(*                                                                         *)
(* One broad cut C from a cut authority, and the owner's own broad cut.    *)
(* Three devices; device d's bucket for C lies in band d: band 1 is below  *)
(* 100, band 2 below 1,000, band 3 the rest. Step s reaches bands 1..s.    *)
(*                                                                         *)
(* The Command Center is the attacker. It writes to the log, in any order  *)
(* and at any time, the cut's entry, `rollout` entries for step 2 or 3     *)
(* (with no resume, a resume signed by the cut's signer, or a forged one)  *)
(* and `halt` entries, each dated as it likes. It shows devices any proof  *)
(* the witnessed log allows, and delivers C with or without its log.       *)
(* One witness is honest and one is not; a head needs both. So every head  *)
(* that counts carries the honest witness's signature, dated by its clock  *)
(* (real time). The honest witness signs a head over the log only if every *)
(* new entry passes its checks (Command Center 6.2 rule 9):                *)
(*  - step 2 is dated Gap or more after the earliest head holding the cut; *)
(*  - step 3 is dated Gap or more after the earliest head holding step 2;  *)
(*  - after a halt, the next step carries a resume signed by the cut's     *)
(*    signer and is dated Gap or more after the earliest head holding the  *)
(*    halt;                                                                *)
(*  - no entry is dated after its clock or before the entry before it.     *)
(* A device obeys C at step 1 when its band is 1. It obeys it at step 2 or *)
(* 3 only with C's log proof and a witnessed `rollout` entry for that step *)
(* or a later one, dated (step - 1) * Gap or more after the head under     *)
(* which C's log proves C, and only when its band is at most the step. A   *)
(* cut without its log is obeyed at step 1 only. The owner's cut is never  *)
(* staged. One tick is 30 minutes (Gap = 1).                               *)
(*                                                                         *)
(* DeviceSkipsProof, WaitFromEntry, WitnessIgnoresHalt and ResumeUnsigned  *)
(* are the mutations.                                                      *)
(***************************************************************************)
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS Gap, Tmax, MaxLog,
    DeviceSkipsProof,    \* mutation: the device obeys the step a message claims, with no rollout proof
    WaitFromEntry,       \* mutation: device and witness time a step from the entries' own dates
    WitnessIgnoresHalt,  \* mutation: the witness does not look for halts
    ResumeUnsigned       \* mutation: the witness takes a resume without checking the signer's signature

Dev == 1..3
Band(d) == d
None == -1
Kinds == {"cut", "rollout", "halt"}
Entry == [kind : Kinds, step : 1..3, at : 0..Tmax, res : {"none", "signed", "forged"}]

VARIABLES
    now,     \* real time, and the honest witness's clock (ticks)
    log,     \* the Command Center's log: a sequence of entries; log[1] is C's cut entry
    signed,  \* the length of the longest head the honest witness signed
    first,   \* first[i]: the time of the earliest head holding entry i, or None
    dev,     \* dev[d]: "no", "logged" (obeyed with C's log proof) or "unlogged"
    owner    \* the owner's broad cut at the device in band 3: "no" (not delivered), "obeyed" or "refused"

vars == <<now, log, signed, first, dev, owner>>

Init ==
    /\ now = 0 /\ log = <<>> /\ signed = 0
    /\ first = [i \in 1..MaxLog |-> None]
    /\ dev = [d \in Dev |-> "no"] /\ owner = "no"

Witnessed(i) == i <= signed
\* The time the witness and the device time a step from: entry i's earliest head, or (mutation) its own date.
FirstOr(i, t) == IF first[i] = None THEN t ELSE first[i]
RefTime(i, t) == IF WaitFromEntry THEN log[i].at ELSE FirstOr(i, t)
IsStep(i, s) == log[i].kind = "rollout" /\ log[i].step = s
\* The latest halt before entry i, if a step after it has not yet resumed.
OpenHalts(i) == {h \in 1..(i - 1) : log[h].kind = "halt"
                    /\ ~\E r \in (h + 1)..(i - 1) : log[r].kind = "rollout" /\ log[r].res = "signed"}
ResumeOK(e) == e.res = "signed" \/ (ResumeUnsigned /\ e.res = "forged")

\* The honest witness's checks of entry i, in a head signed at time t.
EntryOK(i, t) ==
    LET e == log[i] IN
    /\ e.at <= t
    /\ i > 1 => e.at >= log[i - 1].at
    /\ (i = 1) = (e.kind = "cut")
    /\ e.kind = "rollout" =>
          /\ e.step = 2 => e.at >= RefTime(1, t) + Gap
          /\ e.step = 3 => \E j \in 2..(i - 1) : IsStep(j, 2) /\ e.at >= RefTime(j, t) + Gap
          /\ ~WitnessIgnoresHalt =>
                \A h \in OpenHalts(i) : ResumeOK(e) /\ e.at >= RefTime(h, t) + Gap

\* The Command Center appends an entry, dated no later than now (a later date only waits).
Write(e) ==
    /\ Len(log) < MaxLog
    /\ e.at <= now
    /\ Len(log) > 0 => e.at >= log[Len(log)].at
    /\ (Len(log) = 0) = (e.kind = "cut")
    /\ e.kind = "cut" => e.step = 1 /\ e.res = "none"
    /\ e.kind = "halt" => e.step = 1 /\ e.res = "none"
    /\ e.kind = "rollout" => e.step >= 2
    /\ log' = Append(log, e)
    /\ UNCHANGED <<now, signed, first, dev, owner>>

\* The honest witness signs a head over the whole log at its clock (the dishonest one signs anything).
Sign ==
    /\ Len(log) > signed
    /\ \A i \in (signed + 1)..Len(log) : EntryOK(i, now)
    /\ signed' = Len(log)
    /\ first' = [i \in 1..MaxLog |-> IF i > signed /\ i <= Len(log) THEN now ELSE first[i]]
    /\ UNCHANGED <<now, log, dev, owner>>

\* The step a witnessed log proves for a device: the device's own check of a rollout proof.
Proves(i) ==
    /\ Witnessed(i) /\ log[i].kind = "rollout"
    /\ log[i].at >= (IF WaitFromEntry THEN log[1].at ELSE first[1]) + (log[i].step - 1) * Gap
\* The device's judgement of C, delivered with its log proof.
ObeyLogged(d) ==
    /\ dev[d] = "no" /\ Witnessed(1)
    /\ \/ Band(d) = 1
       \/ \E i \in 1..Len(log) : Proves(i) /\ Band(d) <= log[i].step
       \/ DeviceSkipsProof
    /\ dev' = [dev EXCEPT ![d] = "logged"]
    /\ UNCHANGED <<now, log, signed, first, owner>>
\* C delivered without its log: step 1 only.
ObeyUnlogged(d) ==
    /\ dev[d] = "no" /\ Band(d) = 1
    /\ dev' = [dev EXCEPT ![d] = "unlogged"]
    /\ UNCHANGED <<now, log, signed, first, owner>>
\* The owner's broad cut reaches the device in band 3: the steps apply to every signer but the owner.
OwnerCut ==
    /\ owner = "no"
    /\ owner' = "obeyed"
    /\ UNCHANGED <<now, log, signed, first, dev>>

Tick ==
    /\ now < Tmax /\ now' = now + 1
    /\ UNCHANGED <<log, signed, first, dev, owner>>

Next ==
    \/ Tick \/ Sign \/ OwnerCut
    \/ \E e \in Entry : Write(e)
    \/ \E d \in Dev : ObeyLogged(d) \/ ObeyUnlogged(d)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ log \in Seq(Entry) /\ Len(log) <= MaxLog
    /\ signed \in 0..Len(log)
    /\ first \in [1..MaxLog -> {None} \cup 0..Tmax]
    /\ dev \in [Dev -> {"no", "logged", "unlogged"}]
    /\ owner \in {"no", "obeyed", "refused"}

\* A device obeys C with its log only when its band is 1 or a witnessed rollout entry shows a step
\* that reaches its band.
\* Rules: API-7.4.9.8, W-6.2.9
ObeyedWithinStep ==
    \A d \in Dev : dev[d] = "logged" =>
        Band(d) = 1 \/ \E i \in 1..signed : log[i].kind = "rollout" /\ Band(d) <= log[i].step
\* Each witnessed step comes Gap or more, in real time, after the step before it was first witnessed.
\* Rules: API-7.4.9.8, CC-4.7.1, CC-6.2.9
StepsSpaced ==
    \A i \in 1..signed : log[i].kind = "rollout" =>
        /\ log[i].step = 2 => first[i] >= first[1] + Gap
        /\ log[i].step = 3 => \E j \in 1..(i - 1) : IsStep(j, 2) /\ first[i] >= first[j] + Gap
\* No witnessed step follows a halt unless it carries the signer's resume, Gap or more after the halt
\* was first witnessed.
\* Rules: CC-4.7.2, CC-4.7.3, CC-4.7.4, CC-6.2.9
NoStepAfterHalt ==
    \A i \in 1..signed : log[i].kind = "rollout" =>
        \A h \in OpenHalts(i) : log[i].res = "signed" /\ first[i] >= first[h] + Gap
\* A broad cut without its log reaches step 1 only.
\* Rules: API-7.4.9.8, CC-4.7.6
UnloggedStepOne == \A d \in Dev : dev[d] = "unlogged" => Band(d) = 1
\* The owner's broad cut is never staged.
\* Rules: API-7.4.9.8
OwnerUnstaged == owner # "refused"

\* The witnessed prefix keeps its first-head times.
Inv == /\ TypeOK
       /\ \A i \in 1..MaxLog : (first[i] # None) <=> i <= signed
=============================================================================
