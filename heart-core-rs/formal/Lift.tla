-------------------------------- MODULE Lift --------------------------------
(***************************************************************************)
(* The kill switch: the Lift of a WIDE cut (HEART API Standard 1.0,        *)
(* Section 7.4 rule 14; HEART Command Center 1.0, Sections 4.4 and 6.2;    *)
(* the who-lifts rows for wide cuts).                                      *)
(*                                                                         *)
(* NCuts wide cuts are in force on the device (IDs 1 and 2; device-fixed   *)
(* waits W1 and W2, say 24 h and 72 h). Cut c sits in the witnessed log at *)
(* seq c.                                                                  *)
(*                                                                         *)
(* Time. `now` is real time. Honest witness w's clock reads now + Off[w].  *)
(* One tick stands for 5 minutes: Skew (5 min) is how far a head's `at`    *)
(* may be from a witness's clock and how far ahead of it an entry may be;  *)
(* a restore's signed `at` must lie in [entry at - Back, entry at + Fwd]   *)
(* (10 min before, 5 min after its log entry). A wait W stands for any     *)
(* wait much longer than these tolerances.                                 *)
(*                                                                         *)
(* The attacker:                                                           *)
(*  - The restore's signer dates it as it likes: its signed `at` is ANY    *)
(*    time, in the past or the future (a backdated restore), and its       *)
(*    notBefore is `at` plus the wait (or one tick short: a mistake).      *)
(*    Its signature cannot be forged, and it reads the veto epoch honestly.*)
(*  - The Command Center is compromised. It writes any entry with any `at` *)
(*    an honest witness could accept, forges unsigned restore objects,     *)
(*    replays the root's restores (also for the other cut), drops vetoes,  *)
(*    forks its log (shows different histories to different witnesses),    *)
(*    and asks witnesses to sign heads with any `at` they accept.          *)
(*  - Witnesses in Dishonest countersign anything, with any `at`, and      *)
(*    publish such heads.                                                  *)
(*  - The host delivers or withholds anything, vetoes included: so the    *)
(*    device may know of any number of vetoes from none to all.            *)
(* Honest witnesses check every entry (root signature, the waiting table,  *)
(* the restore's date against its entry, entry times against their clock   *)
(* and the entry before, the wait from the earliest witnessed head that    *)
(* holds the restore, single use, the veto epoch); they sign a head only   *)
(* when its `at` is within Skew of their clock and no earlier than the     *)
(* entries it covers; when Stateful, only an append-only extension of     *)
(* their last head, no earlier than it. With Gossip they also refuse a     *)
(* head that conflicts with another honest witness's head.                 *)
(*                                                                         *)
(* The device's check (rule 14) is not a step here: the invariants say     *)
(* that EVERY proof the device could be shown, now, which passes its       *)
(* check, is a rightful one. That covers a device that hears it at any     *)
(* time, and keeps the state space small.                                  *)
(*                                                                         *)
(* The Device* and Witness* switches turn single checks off: the          *)
(* mutation configurations, which must fail. LiveSpec is the honest run    *)
(* (an honest Command Center and witness quorum) for the liveness check.   *)
(***************************************************************************)
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS
    MaxTime,            \* real time runs 0 .. MaxTime
    SignBy,             \* the root signs restores only up to this real time
    MaxLog,             \* the longest log
    MaxRecs,            \* the most restore objects (root-signed or forged)
    MaxForks,           \* how often the Command Center may rewind its log
    NCuts,              \* 1 or 2 wide cuts
    W1, W2,             \* device-fixed waits of cut 1 and cut 2
    Skew,               \* head and entry tolerance against a witness's clock (5 min)
    Back, Fwd,          \* a restore's at lies in [entry at - Back, entry at + Fwd] (10 min, 5 min)
    Off,                \* Off[w]: honest witness w's clock minus real time
    Witnesses, Dishonest, MinWitnesses,
    DeviceChecksRoot, DeviceChecksWait, DeviceChecksVeto, DeviceChecksRealTime,
    WitnessChecksRoot, WitnessChecksWait, WitnessChecksVeto, WitnessChecksRealTime,
    PeerHeadsNeedQuorum, \* witnesses count the wait only from heads with enough signatures (or their own)
    Stateful,           \* honest witnesses keep their last head and sign only extensions
    Gossip              \* honest witnesses refuse a head that conflicts with another honest one's

ASSUME Dishonest \subseteq Witnesses /\ NCuts \in {1, 2}

Cuts == 1..NCuts
Wait(c) == IF c = 1 THEN W1 ELSE W2
CutSeq(c) == c
Honest == Witnesses \ Dishonest
Recs == 1..MaxRecs
OffSet == {Off[w] : w \in Honest}
MaxOff == IF Honest = {} THEN 0 ELSE CHOOSE x \in OffSet : \A y \in OffSet : y <= x
MinOff == IF Honest = {} THEN 0 ELSE CHOOSE x \in OffSet : \A y \in OffSet : x <= y
\* What the real wait may fall short of the device-fixed wait: twice the head tolerance, plus the
\* spread of the honest witnesses' clocks (10 minutes of a 24-hour wait when the clocks agree).
Slack == 2 * Skew + (MaxOff - MinOff)
TMax == MaxTime + Skew + MaxOff     \* the latest `at` anything can carry
NoTime == -1

VARIABLES
    now,
    log,        \* the log the Command Center shows now: [k, c, at, r]
    recs,       \* restore objects: [c, at, nb, ep, sig]
    wl,         \* wl[w]: the heads [l, at] honest witness w has signed
    forks,      \* rewinds so far
    vetoes,     \* ghost: the most vetoes of cut 1 any log ever held (what the host could pass on)
    firstW,     \* ghost: firstW[r], real time an honest witness first signed a head holding restore r
    liftW       \* ghost: liftW[r], real time an honest witness first signed a head holding a lift on r

vars == <<now, log, recs, wl, forks, vetoes, firstW, liftW>>

Clock(w) == now + Off[w]

Init ==
    /\ now = 0
    /\ log = [i \in Cuts |-> [k |-> "cut", c |-> i, at |-> 0, r |-> 0]]
    /\ recs = <<>>
    /\ wl = [w \in Honest |-> {}]
    /\ forks = 0
    /\ vetoes = 0
    /\ firstW = [r \in Recs |-> NoTime]
    /\ liftW = [r \in Recs |-> NoTime]

IsPrefix(a, b) == Len(a) <= Len(b) /\ SubSeq(b, 1, Len(a)) = a
Consistent(a, b) == IsPrefix(a, b) \/ IsPrefix(b, a)
VetoCount(L, c, upto) == Cardinality({i \in 1..upto : L[i].k = "veto" /\ L[i].c = c})
HasLift(L, c) == \E i \in 1..Len(L) : L[i].k = "lift" /\ L[i].c = c
HoldsRestore(L, r) == \E j \in 1..Len(L) : L[j].k = "restore" /\ L[j].r = r
HoldsLift(L, r) == \E j \in 1..Len(L) : L[j].k = "lift" /\ L[j].r = r
LastAt(L) == IF Len(L) = 0 THEN 0 ELSE L[Len(L)].at
Max3(a, b, c) == IF a >= b /\ a >= c THEN a ELSE IF b >= c THEN b ELSE c
Min(S) == CHOOSE x \in S : \A y \in S : x <= y

(***************************************************************************)
(* Heads and quorums                                                       *)
(***************************************************************************)
AllHonestHeads == UNION {wl[w] : w \in Honest}
\* Heads a device may be shown: every head an honest witness signed; with a dishonest majority, also
\* the Command Center's log under any `at` (the dishonest witnesses alone make a quorum).
Candidates == AllHonestHeads \cup
    (IF Cardinality(Dishonest) >= MinWitnesses THEN {[l |-> log, at |-> t] : t \in 0..TMax} ELSE {})
\* Countersigned by MinWitnesses (dishonest witnesses sign anything).
Quorum(h) == Cardinality({w \in Honest : h \in wl[w]}) + Cardinality(Dishonest) >= MinWitnesses
QHeads == {h \in Candidates : Quorum(h)}

\* The `at` of the earliest head holding restore r that witness w counts the wait from: its own heads
\* and the heads with enough signatures (PeerHeadsNeedQuorum), or any head one other witness signed,
\* which a dishonest witness may date as early as it likes. NoTime when there is none.
WitnessBase(w, r) ==
    IF ~PeerHeadsNeedQuorum /\ Dishonest # {} THEN 0
    ELSE LET S == {h.at : h \in {g \in wl[w] \cup (IF PeerHeadsNeedQuorum THEN QHeads ELSE AllHonestHeads) :
                                   HoldsRestore(g.l, r)}}
         IN IF S = {} THEN NoTime ELSE Min(S)

(***************************************************************************)
(* What an honest witness checks (Command Center 1.0, Section 6.2)         *)
(***************************************************************************)
EntryOK(w, L, i) ==
    LET e == L[i] IN
    /\ e.at <= Clock(w) + Skew                      \* rule 5: not ahead of its clock
    /\ i > 1 => e.at >= L[i - 1].at                 \* rule 5: not earlier than the entry before
    /\ e.k = "restore" =>
          LET rec == recs[e.r] IN
          /\ rec.c = e.c
          /\ WitnessChecksRoot => rec.sig
          /\ WitnessChecksWait => rec.nb - rec.at >= Wait(e.c)
          /\ e.at - Back <= rec.at /\ rec.at <= e.at + Fwd     \* rule 3: dated near its entry
          /\ ~\E j \in 1..(i - 1) : L[j].k = "restore" /\ L[j].r = e.r
    /\ e.k = "lift" =>
          LET rec == recs[e.r] IN
          /\ rec.c = e.c
          /\ \E j \in 1..(i - 1) : L[j].k = "restore" /\ L[j].r = e.r
          /\ e.at >= rec.nb
          \* rule 3: the wait, from its own table, after the earliest witnessed head holding the restore
          /\ WitnessChecksRealTime =>
                LET b == WitnessBase(w, e.r) IN b # NoTime /\ e.at >= b + Wait(e.c)
          /\ ~\E j \in 1..(i - 1) : L[j].k = "lift" /\ (L[j].r = e.r \/ L[j].c = e.c)   \* single use
          /\ WitnessChecksVeto => VetoCount(L, e.c, i - 1) = rec.ep

LogOK(w, L) == \A i \in 1..Len(L) : EntryOK(w, L, i)

(***************************************************************************)
(* Actions                                                                 *)
(***************************************************************************)
Tick == now < MaxTime /\ now' = now + 1 /\ UNCHANGED <<log, recs, wl, forks, vetoes, firstW, liftW>>

\* The root signs a restore for cut c dated `at` (any time), naming the veto epoch it reads in the log.
\* Its notBefore is at + the wait, or one tick short (a mistake). A later notBefore only delays a lift.
RootSign(c, short, at) ==
    /\ now <= SignBy /\ Len(recs) < MaxRecs
    /\ recs' = Append(recs, [c |-> c, at |-> at, nb |-> at + Wait(c) - (IF short THEN 1 ELSE 0),
                             ep |-> VetoCount(log, c, Len(log)), sig |-> TRUE])
    /\ UNCHANGED <<now, log, wl, forks, vetoes, firstW, liftW>>

\* The Command Center forges a restore that is right in every way but has no root signature.
Forge(c) ==
    /\ Len(recs) < MaxRecs
    /\ recs' = Append(recs, [c |-> c, at |-> now, nb |-> now + Wait(c), ep |-> VetoCount(log, c, Len(log)),
                             sig |-> FALSE])
    /\ UNCHANGED <<now, log, wl, forks, vetoes, firstW, liftW>>

\* Reduction (sound while fewer than MinWitnesses are dishonest): an entry no honest witness would
\* accept now is not written. An honest witness's verdict on an entry never turns from yes to no as
\* time passes, so writing it later loses nothing. Turned off with a dishonest majority.
Useful(L) == (\E w \in Honest : LogOK(w, L)) \/ Cardinality(Dishonest) >= MinWitnesses

Write(e) ==
    /\ Len(log) < MaxLog
    /\ Useful(Append(log, e))
    /\ log' = Append(log, e)
    /\ vetoes' = IF VetoCount(log', 1, Len(log')) > vetoes THEN VetoCount(log', 1, Len(log')) ELSE vetoes
    /\ UNCHANGED <<now, recs, wl, forks, firstW, liftW>>

\* Entries the compromised Command Center may write. A lift names any cut and any restore, dated any
\* time from the last entry's to the latest an honest witness accepts. The authority of cut 1 vetoes it
\* (a new confirmation) at most once and before its lift; the Command Center may drop the veto.
\* Reduction: a restore entry is dated as early as its window allows, and a veto as early as the entry
\* before it. Every other rule on an entry's date is a lower bound that a later date only makes harder
\* (later entries and heads must not be earlier; an honest witness refuses it ahead of its clock).
AtChoices == LastAt(log)..(now + Skew + MaxOff)
RestoreAt(rec) == IF LastAt(log) > rec.at - Fwd THEN LastAt(log) ELSE rec.at - Fwd
CCWrite ==
    \/ \E r \in 1..Len(recs) : Write([k |-> "restore", c |-> recs[r].c, at |-> RestoreAt(recs[r]), r |-> r])
    \/ \E c \in Cuts, r \in 1..Len(recs), at \in AtChoices : Write([k |-> "lift", c |-> c, at |-> at, r |-> r])
    \/ ~HasLift(log, 1) /\ VetoCount(log, 1, Len(log)) = 0
          /\ Write([k |-> "veto", c |-> 1, at |-> LastAt(log), r |-> 0])

\* A fork: the Command Center rewinds its log (it can then show witnesses different histories).
Fork(n) ==
    /\ forks < MaxForks /\ n \in NCuts..(Len(log) - 1)
    /\ log' = SubSeq(log, 1, n) /\ forks' = forks + 1
    /\ UNCHANGED <<now, recs, wl, vetoes, firstW, liftW>>

\* The ghosts: when an honest witness first signs a head holding restore r, or a lift on r.
Stamp(L) ==
    /\ firstW' = [r \in Recs |-> IF firstW[r] = NoTime /\ HoldsRestore(L, r) THEN now ELSE firstW[r]]
    /\ liftW' = [r \in Recs |-> IF liftW[r] = NoTime /\ HoldsLift(L, r) THEN now ELSE liftW[r]]

\* Honest witness w signs the Command Center's log under head time t (each log once: a later `at`
\* for the same log gives the Command Center nothing it could not get by asking later).
CanSign(w, t) ==
    /\ LogOK(w, log)
    /\ Clock(w) - Skew <= t /\ t <= Clock(w) + Skew /\ t >= 0
    /\ t >= LastAt(log)                                      \* no earlier than the entries it covers
    /\ ~\E g \in wl[w] : g.l = log
    /\ Stateful => \A g \in wl[w] : IsPrefix(g.l, log) /\ g.at <= t
    /\ Gossip => \A v \in Honest : \A g \in wl[v] : Consistent(g.l, log)

\* Reduction: a head's `at` is only ever a floor (the wait counts from it; later heads and entries must
\* not be earlier), so when one honest signature makes a quorum the earliest `at` the witness accepts
\* gives the Command Center the most. When a quorum needs two honest witnesses to sign the same head at
\* different times, every `at` is tried.
LastHeadAt(w) == IF Stateful /\ wl[w] # {} THEN CHOOSE x \in {g.at : g \in wl[w]} : \A g \in wl[w] : g.at <= x ELSE 0
LowestAt(w) == Max3(Clock(w) - Skew, LastAt(log), LastHeadAt(w))
SignTimes(w) == IF MinWitnesses - Cardinality(Dishonest) <= 1 THEN {LowestAt(w)} ELSE 0..TMax

Sign(w, t) ==
    /\ CanSign(w, t)
    /\ wl' = [wl EXCEPT ![w] = @ \cup {[l |-> log, at |-> t]}]
    /\ Stamp(log)
    /\ UNCHANGED <<now, log, recs, forks, vetoes>>

Next ==
    \/ Tick
    \/ \E at \in 0..MaxTime : RootSign(1, TRUE, at) \/ RootSign(1, FALSE, at) \/ (NCuts = 2 /\ RootSign(2, FALSE, at))
    \/ Forge(1)
    \/ CCWrite
    \/ \E n \in 1..MaxLog : Fork(n)
    \/ \E w \in Honest : \E t \in SignTimes(w) : Sign(w, t)

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* The honest run, for liveness: the root signs a rightful restore for cut *)
(* 1 dated now and the Command Center logs it at once; the Command Center  *)
(* writes the lift, dated by its clock, as soon as its clock passes        *)
(* notBefore and the first witnessed head holding the restore plus the     *)
(* wait; the honest witnesses cosign the Command Center's head (one        *)
(* cosigning round is one step). No veto, no fork. Dishonest witnesses     *)
(* sign nothing here, so the quorum is honest.                             *)
(***************************************************************************)
HonestRestore ==
    /\ now <= SignBy /\ Len(recs) < MaxRecs /\ Len(log) < MaxLog
    /\ LET rec == [c |-> 1, at |-> now, nb |-> now + Wait(1), ep |-> VetoCount(log, 1, Len(log)), sig |-> TRUE]
       IN /\ recs' = Append(recs, rec)
          /\ log' = Append(log, [k |-> "restore", c |-> 1, at |-> now, r |-> Len(recs) + 1])
    /\ UNCHANGED <<now, wl, forks, vetoes, firstW, liftW>>

FirstQuorumHeadAt(r) == Min({h.at : h \in {g \in QHeads : HoldsRestore(g.l, r)}})

HonestLift ==
    \E r \in 1..Len(recs) :
        /\ Len(log) < MaxLog /\ HoldsRestore(log, r) /\ ~HasLift(log, recs[r].c)
        /\ now >= recs[r].nb
        /\ \E g \in QHeads : HoldsRestore(g.l, r)
        /\ now >= FirstQuorumHeadAt(r) + Wait(recs[r].c)
        /\ log' = Append(log, [k |-> "lift", c |-> recs[r].c, at |-> now, r |-> r])
        /\ UNCHANGED <<now, recs, wl, forks, vetoes, firstW, liftW>>

CoSign ==
    /\ \E w \in Honest : ~\E g \in wl[w] : g.l = log
    /\ \A w \in Honest : CanSign(w, now) \/ \E g \in wl[w] : g.l = log
    /\ wl' = [w \in Honest |-> IF \E g \in wl[w] : g.l = log THEN wl[w] ELSE wl[w] \cup {[l |-> log, at |-> now]}]
    /\ Stamp(log)
    /\ UNCHANGED <<now, log, recs, forks, vetoes>>

\* Honest steps take less than a tick: time passes only when the honest witnesses have cosigned the
\* log and no lift is due.
LiveTick == Tick /\ ~ENABLED CoSign /\ ~ENABLED HonestLift
LiveNext == LiveTick \/ HonestRestore \/ HonestLift \/ CoSign
LiveSpec == Init /\ [][LiveNext]_vars /\ WF_vars(LiveTick) /\ WF_vars(HonestRestore) /\ WF_vars(HonestLift)
            /\ WF_vars(CoSign)

(***************************************************************************)
(* The device's check, and the properties                                  *)
(***************************************************************************)
\* The device accepts the Lift of wide cut c with `log` proving the restore entry at ir under head hr,
\* and `liftLog` proving the lift entry at il under head hl (rule 14). Its veto epoch is whatever the
\* host let through: any number from 0 to every veto ever written.
DeviceAccepts(c, hr, ir, hl, il) ==
    LET e == hr.l[ir]
        rec == recs[e.r]
        lf == hl.l[il] IN
    /\ Len(hl.l) > CutSeq(c)                       \* a head newer than the cut
    /\ e.k = "restore" /\ rec.c = c                 \* the restore names this cut ID
    /\ e.at - Back <= rec.at /\ rec.at <= e.at + Fwd \* dated near its log entry
    /\ DeviceChecksRoot => rec.sig
    /\ DeviceChecksWait => rec.nb - rec.at >= Wait(c)
    /\ lf.k = "lift" /\ lf.c = c /\ lf.r = e.r /\ lf.at >= rec.nb
    /\ DeviceChecksRealTime => lf.at >= hr.at + Wait(c)   \* the wait runs from the restore's witnessed head
    /\ DeviceChecksVeto => rec.ep \in 0..(IF c = 1 THEN vetoes ELSE 0)

\* a = <<c, hr, ir, hl, il>>. (Written with a[i], not as a tuple pattern: TLAPS cannot load a module
\* that extends one with a tuple-pattern set; the meaning is the same.)
Accepted == {a \in Cuts \X QHeads \X (1..MaxLog) \X QHeads \X (1..MaxLog) :
                a[3] < a[5] /\ a[3] <= Len(a[2].l) /\ a[5] <= Len(a[4].l) /\ DeviceAccepts(a[1], a[2], a[3], a[4], a[5])}
RIdx(a) == a[2].l[a[3]].r
RecOf(a) == recs[RIdx(a)]

\* No wide cut is lifted without a root-signed restore for that cut ID.
\* Rules: API-7.4.14, CC-4.4.2, W-6.3.2
LiftNeedsRoot == \A a \in Accepted : RecOf(a).sig
\* No wide cut is lifted before its device-fixed wait has passed in REAL time since the restore was
\* first witnessed (less the Slack of the clock tolerances), whatever date the restore carries.
\* Rules: API-7.4.14, CC-4.4.3
LiftWaits ==
    \A a \in Accepted :
        /\ RecOf(a).nb - RecOf(a).at >= Wait(a[1])
        /\ firstW[RIdx(a)] # NoTime
        /\ now >= firstW[RIdx(a)] + Wait(a[1]) - Slack
\* The wait runs in public: no lift on a restore is witnessed until the wait has passed in real time
\* since the restore was first witnessed. So a veto witnessed during the real wait comes before the lift
\* in the log, and (NoVetoBypass) voids the restore.
\* Rules: API-7.4.14, CC-4.4.4, CC-6.2.3
WaitRunsInPublic ==
    \A r \in 1..Len(recs) :
        liftW[r] # NoTime => firstW[r] # NoTime /\ liftW[r] >= firstW[r] + Wait(recs[r].c) - Slack
\* No wide cut is lifted on a restore that a witnessed veto (a new confirmation) has cancelled.
\* Rules: API-7.4.10.4, CC-4.4.4
NoVetoBypass ==
    \A a \in Accepted : \A h \in QHeads : VetoCount(h.l, a[1], Len(h.l)) <= RecOf(a).ep
\* A restore object lifts at most one cut, once, in any witnessed head (single use).
\* Rules: API-7.4.14
RestoreSingleUse ==
    \A h \in QHeads :
        \A i, j \in 1..Len(h.l) : (i < j /\ h.l[i].k = "lift" /\ h.l[j].k = "lift") => h.l[i].r # h.l[j].r
\* Every witnessed head keeps the declared waits of root-signed restores.
\* Rules: CC-6.2.3
WitnessedLogKeepsWaits ==
    \A h \in QHeads :
        \A i \in 1..Len(h.l) : h.l[i].k = "lift" =>
            LET rec == recs[h.l[i].r] IN
            /\ \E j \in 1..(i - 1) : h.l[j].k = "restore" /\ h.l[j].r = h.l[i].r
            /\ rec.sig /\ rec.nb - rec.at >= Wait(h.l[i].c) /\ h.l[i].at >= rec.nb

\* Liveness (under LiveSpec): a rightful restore is lifted: some proof the device accepts appears.
\* Rules: API-7.4.14, CC-4.4.2
RestoreLifted ==
    \A r \in Recs : (r <= Len(recs)) ~> (\E a \in Accepted : RIdx(a) = r)

\* Clock offsets for the configurations.
OffZero == [w \in Witnesses |-> 0]
OffSpread == [w \in Witnesses |-> IF w = "w2" THEN 1 ELSE 0]
=============================================================================
