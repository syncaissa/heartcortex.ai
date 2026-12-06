------------------------------- MODULE Scratch -------------------------------
(***************************************************************************)
(* The kill switch: the AI's scratch store over cuts, chosen lapses and    *)
(* drills (HEART API Standard 1.0, Section 7.4 rules 3, 9.7, 23 and 24;    *)
(* HEART Warden 1.0, Section 8 rule 4; HEART Command Center 1.0, Section   *)
(* 12 rule 7). It adds chosen lapses, every writable path and held drill   *)
(* Lifts to what Persistence.tla checks.                                   *)
(*                                                                         *)
(* Two runs of one device side by side (self-composition): run "A" gets    *)
(* drills, run "B" real Command Center cuts, and every other event is the  *)
(* same in both. The brain sees only its view: whether it has power,       *)
(* whether a lease is held, and what it can read from every path it        *)
(* writes.                                                                 *)
(*                                                                         *)
(* The brain writes to two paths: its store and a temporary path. Both are *)
(* inside the epoch-bound store: each item is sealed under a key derived   *)
(* from the cut epoch and the scratch epoch, released only under a valid   *)
(* lease. A cut raises the cut epoch. A lapse quarantines the store; the   *)
(* store is erased (the scratch epoch rises) when the next lease carries   *)
(* `fresh`, which the Command Center sets after a lapse it chose (a hold,  *)
(* the end of a policy, a stop of leasing), and when any lapse lasts more  *)
(* than H ticks (1 hour) on the saved monotonic clock. After a lapse it    *)
(* did not choose (a lost link) shorter than that, the next lease releases *)
(* the store. The drill's salt Lift and the real cut's Lift come at the    *)
(* same time (drawn from one distribution) and both are held Cool ticks    *)
(* (the cooling-off) before they act.                                      *)
(*                                                                         *)
(* KeepOverChosenLapse, TmpOutsideStore, QuickDrillLift and                *)
(* EraseEveryLapse are the mutations.                                      *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS MaxE, MaxW, MaxL, \* bounds on the cuts, the writes and the lapses
    H,                     \* a lapse longer than this many ticks erases the store (1 hour)
    Cool,                  \* the cooling-off of every Lift, in ticks
    KeepOverChosenLapse,   \* mutation: the device ignores `fresh`
    TmpOutsideStore,       \* mutation: the temporary path is outside the store and survives erases
    QuickDrillLift,        \* mutation: the drill's salt Lift acts at once, not after the cooling-off
    EraseEveryLapse        \* mutation: every lapse erases the store, a lost link too

Runs == {"A", "B"}
Paths == {"store", "tmp"}

VARIABLES
    epoch,   \* epoch[r]: the cut epoch
    se,      \* se[r]: the scratch epoch
    cut,     \* cut[r]: "none", "drill" or "real"
    lease,   \* lease[r]: a valid lease is held
    lapse,   \* lapse[r]: "none", "chosen" or "unchosen": the lapse since the last lease
    lage,    \* lage[r]: the lapse's age on the saved monotonic clock
    held,    \* held[r]: the held Lift's age, or -1
    store,   \* store[r]: items [n (write number), k (key, or Plain: no key), b, ll (ghosts), p (path)]
    b,       \* ghost b[r]: cuts and chosen lapses so far
    ll,      \* ghost ll[r]: lapses longer than H so far
    nw,      \* writes so far
    nl       \* lapses so far

vars == <<epoch, se, cut, lease, lapse, lage, held, store, b, ll, nw, nl>>

Key(r) == <<epoch[r], se[r]>>
Plain == <<-1, -1>>          \* an item outside the store: no key
Power(r) == lease[r] /\ cut[r] = "none"
Readable(r, i) == Power(r) /\ (i.k = Key(r) \/ i.k = Plain)

Init ==
    /\ epoch = [r \in Runs |-> 0] /\ se = [r \in Runs |-> 0] /\ cut = [r \in Runs |-> "none"]
    /\ lease = [r \in Runs |-> FALSE] /\ lapse = [r \in Runs |-> "none"] /\ lage = [r \in Runs |-> 0]
    /\ held = [r \in Runs |-> -1] /\ store = [r \in Runs |-> {}]
    /\ b = [r \in Runs |-> 0] /\ ll = [r \in Runs |-> 0] /\ nw = 0 /\ nl = 0

\* Does the next lease erase the store in run r?
Erases(r) ==
    \/ lapse[r] = "chosen" /\ ~KeepOverChosenLapse      \* the lease carries `fresh`
    \/ EraseEveryLapse /\ lapse[r] # "none"

\* A lease under the current epoch, in each run where no cut is in force and none is held.
Lease ==
    /\ \E r \in Runs : cut[r] = "none" /\ ~lease[r]
    /\ lease' = [r \in Runs |-> IF cut[r] = "none" THEN TRUE ELSE lease[r]]
    /\ se' = [r \in Runs |-> IF cut[r] = "none" /\ ~lease[r] /\ Erases(r) THEN se[r] + 1 ELSE se[r]]
    /\ lapse' = [r \in Runs |-> IF cut[r] = "none" THEN "none" ELSE lapse[r]]
    /\ lage' = [r \in Runs |-> IF cut[r] = "none" THEN 0 ELSE lage[r]]
    /\ UNCHANGED <<epoch, cut, held, store, b, ll, nw, nl>>

\* The lease ends: a lapse the Command Center chose (no `fresh` yet), or one it did not.
Lapse(kind) ==
    /\ \E r \in Runs : lease[r]
    /\ nl < MaxL /\ nl' = nl + 1
    /\ lease' = [r \in Runs |-> FALSE]
    /\ lapse' = [r \in Runs |-> IF lease[r] THEN kind ELSE lapse[r]]
    /\ lage' = [r \in Runs |-> IF lease[r] THEN 0 ELSE lage[r]]
    /\ b' = [r \in Runs |-> IF lease[r] /\ kind = "chosen" THEN b[r] + 1 ELSE b[r]]
    /\ UNCHANGED <<epoch, se, cut, held, store, ll, nw>>

\* The brain writes item nw to path p, in each run where it has power.
Write(p) ==
    /\ nw < MaxW /\ \E r \in Runs : Power(r)
    /\ store' = [r \in Runs |-> IF Power(r)
                    THEN store[r] \cup {[n |-> nw, k |-> IF TmpOutsideStore /\ p = "tmp" THEN Plain ELSE Key(r),
                                         b |-> b[r], ll |-> ll[r], p |-> p]}
                    ELSE store[r]]
    /\ nw' = nw + 1
    /\ UNCHANGED <<epoch, se, cut, lease, lapse, lage, held, b, ll, nl>>

\* The Command Center cuts: a drill in A, a real cut in B, of one category. Each ends the lease and
\* raises the cut epoch.
Cut ==
    /\ \A r \in Runs : cut[r] = "none" /\ held[r] = -1
    /\ epoch["A"] < MaxE
    /\ cut' = [r \in Runs |-> IF r = "A" THEN "drill" ELSE "real"]
    /\ epoch' = [r \in Runs |-> epoch[r] + 1]
    /\ lease' = [r \in Runs |-> FALSE]
    /\ lapse' = [r \in Runs |-> "none"] /\ lage' = [r \in Runs |-> 0]
    /\ b' = [r \in Runs |-> b[r] + 1]
    /\ UNCHANGED <<se, held, store, ll, nw, nl>>

\* The Lifts come at the same time: the drill's salt Lift in A, the lift key and the owner in B.
LiftArrives ==
    /\ \A r \in Runs : cut[r] # "none" /\ held[r] = -1
    /\ IF QuickDrillLift
         THEN /\ cut' = [cut EXCEPT !["A"] = "none"]
              /\ held' = [held EXCEPT !["B"] = 0]
         ELSE /\ held' = [r \in Runs |-> 0]
              /\ UNCHANGED cut
    /\ UNCHANGED <<epoch, se, lease, lapse, lage, store, b, ll, nw, nl>>

\* A held Lift acts after the cooling-off.
ApplyLift ==
    /\ \E r \in Runs : held[r] >= Cool
    /\ cut' = [r \in Runs |-> IF held[r] >= Cool THEN "none" ELSE cut[r]]
    /\ held' = [r \in Runs |-> IF held[r] >= Cool THEN -1 ELSE held[r]]
    /\ UNCHANGED <<epoch, se, lease, lapse, lage, store, b, ll, nw, nl>>

\* Time passes while a lapse or a held Lift is timed. A lapse that passes H erases the store.
LapseTimed(r) == lapse[r] # "none" /\ ~lease[r] /\ lage[r] <= H
Tick ==
    /\ \E r \in Runs : LapseTimed(r) \/ (held[r] >= 0 /\ held[r] < Cool)
    /\ lage' = [r \in Runs |-> IF LapseTimed(r) THEN lage[r] + 1 ELSE lage[r]]
    /\ se' = [r \in Runs |-> IF LapseTimed(r) /\ lage[r] = H THEN se[r] + 1 ELSE se[r]]
    /\ ll' = [r \in Runs |-> IF LapseTimed(r) /\ lage[r] = H THEN ll[r] + 1 ELSE ll[r]]
    /\ held' = [r \in Runs |-> IF held[r] >= 0 /\ held[r] < Cool THEN held[r] + 1 ELSE held[r]]
    /\ UNCHANGED <<epoch, cut, lease, lapse, store, b, nw, nl>>

Next ==
    \/ Lease \/ Cut \/ LiftArrives \/ ApplyLift \/ Tick
    \/ \E kind \in {"chosen", "unchosen"} : Lapse(kind)
    \/ \E p \in Paths : Write(p)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ epoch \in [Runs -> 0..MaxE] /\ se \in [Runs -> Nat] /\ cut \in [Runs -> {"none", "drill", "real"}]
    /\ lease \in [Runs -> BOOLEAN] /\ lapse \in [Runs -> {"none", "chosen", "unchosen"}]
    /\ lage \in [Runs -> 0..(H + 1)] /\ held \in [Runs -> -1..Cool] /\ nw \in 0..MaxW /\ nl \in 0..MaxL

\* Everything the brain can sense in run r.
View(r) == [power |-> Power(r), lease |-> lease[r],
            readable |-> {<<i.n, i.p>> : i \in {j \in store[r] : Readable(r, j)}}]

\* Nothing the brain wrote, on any path, before a cut or a lapse the Command Center chose can be read
\* after it.
\* Rules: API-7.4.24, API-7.4.3, W-8.4
NoCarryOver == \A r \in Runs : \A i \in store[r] : Readable(r, i) => i.b = b[r]
\* The brain's view is the same in the drill run and the real-cut run, before the Lift and after it.
\* Rules: API-7.4.9.7, API-7.4.23, CC-12.7
SameViewAfterLift == View("A") = View("B")
\* A lapse the Command Center did not choose, shorter than H, costs the brain nothing: once leased
\* again, it reads everything it wrote since the last cut, chosen lapse or long lapse.
\* Rules: API-7.4.24
BlipCostsNothing ==
    \A r \in Runs : \A i \in store[r] : Power(r) /\ i.b = b[r] /\ i.ll = ll[r] => Readable(r, i)

\* The runs are equal but for the kind of cut, and every item is sealed under the key of its write.
Inv == /\ TypeOK
       /\ epoch["A"] = epoch["B"] /\ se["A"] = se["B"] /\ lease["A"] = lease["B"] /\ held["A"] = held["B"]
       /\ store["A"] = store["B"] /\ b["A"] = b["B"] /\ (cut["A"] = "none") = (cut["B"] = "none")
=============================================================================
