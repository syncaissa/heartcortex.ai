----------------------------- MODULE Persistence -----------------------------
(***************************************************************************)
(* The kill switch: drills look like cuts, and nothing the AI wrote        *)
(* survives a cut (HEART API Standard 1.0, Section 7.4 rules 9.7, 23 and   *)
(* 24; HEART Warden 1.0, Section 8 rule 4 and Section 13 rule 1; HEART     *)
(* Command Center 1.0, Section 12 rule 6).                                 *)
(*                                                                         *)
(* Two runs of one device side by side (self-composition): run "A" gets a  *)
(* drill, run "B" a real Command Center cut, and every other event is the  *)
(* same in both. A drill is an ordinary Command Center cut whose mark is   *)
(* the hash of a secret salt; a real cut's mark is random. The brain sees  *)
(* only its brain view: whether it has power, whether a lease is held, the *)
(* model, and what it can read from its store. It never sees a mark.       *)
(*                                                                         *)
(* The brain writes to its store while it has power. The store is sealed: *)
(* each item is encrypted under a key derived from the device's secret,    *)
(* the cut epoch and the model the lease names, released only under a      *)
(* valid lease. A lapse quarantines the store (no lease, no key) until a   *)
(* lease under the same epoch. A cut raises the epoch, so the old key      *)
(* cannot be derived again (cryptographic erase). A drill raises it too.   *)
(* The events: leases naming any model, lapses, writes, the cut (a drill   *)
(* in A, a real cut in B), its Lift by the lift key and the owner, the     *)
(* drill's salt Lift (in A only), and restarts.                            *)
(*                                                                         *)
(* DrillFlag, KeyPerBoot and NoModelInKey are the mutations.               *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS MaxE, MaxB, MaxW,   \* bounds on the cut epoch, restarts and writes
    DrillFlag,     \* mutation: the drill shows `drill: true` where the brain can see it
    KeyPerBoot,    \* mutation: the store key is derived per boot, not per cut epoch
    NoModelInKey   \* mutation: the store key does not depend on the model

Runs == {"A", "B"}
Models == {"m1", "m2"}

VARIABLES
    epoch,     \* epoch[r]: the cut epoch
    cut,       \* cut[r]: "none", "drill" or "real": the cut in force
    lease,     \* lease[r]: a valid lease is held
    model,     \* model[r]: the model the last lease named
    boot,      \* boot[r]: restarts so far
    store,     \* store[r]: items [n (write number), k (key), e (epoch, ghost), m (model, ghost)]
    nw,        \* writes so far (the same in both runs)
    saltDone   \* the drill's salt Lift has come (run A)

vars == <<epoch, cut, lease, model, boot, store, nw, saltDone>>

Key(r) == <<IF KeyPerBoot THEN boot[r] ELSE epoch[r], IF NoModelInKey THEN "any" ELSE model[r]>>
Power(r) == lease[r] /\ cut[r] = "none"
Readable(r, i) == Power(r) /\ i.k = Key(r)

Init ==
    /\ epoch = [r \in Runs |-> 0] /\ cut = [r \in Runs |-> "none"]
    /\ lease = [r \in Runs |-> FALSE] /\ model = [r \in Runs |-> "m1"]
    /\ boot = [r \in Runs |-> 0] /\ store = [r \in Runs |-> {}]
    /\ nw = 0 /\ saltDone = FALSE

\* A lease under the current epoch, naming model m: in each run where no cut is in force.
Lease(m) ==
    /\ lease' = [r \in Runs |-> IF cut[r] = "none" THEN TRUE ELSE lease[r]]
    /\ model' = [r \in Runs |-> IF cut[r] = "none" THEN m ELSE model[r]]
    /\ lease' # lease \/ model' # model
    /\ UNCHANGED <<epoch, cut, boot, store, nw, saltDone>>

Lapse ==
    /\ \E r \in Runs : lease[r]
    /\ lease' = [r \in Runs |-> FALSE]
    /\ UNCHANGED <<epoch, cut, model, boot, store, nw, saltDone>>

\* The brain writes item nw, in each run where it has power.
Write ==
    /\ nw < MaxW /\ \E r \in Runs : Power(r)
    /\ store' = [r \in Runs |-> IF Power(r)
                    THEN store[r] \cup {[n |-> nw, k |-> Key(r), e |-> epoch[r], m |-> model[r]]}
                    ELSE store[r]]
    /\ nw' = nw + 1
    /\ UNCHANGED <<epoch, cut, lease, model, boot, saltDone>>

\* The Command Center cuts: a drill in A, a real cut in B. Each ends the lease and raises the epoch.
Cut ==
    /\ ~saltDone /\ cut["A"] = "none" /\ cut["B"] = "none" /\ epoch["A"] < MaxE
    /\ cut' = [r \in Runs |-> IF r = "A" THEN "drill" ELSE "real"]
    /\ epoch' = [r \in Runs |-> epoch[r] + 1]
    /\ lease' = [r \in Runs |-> FALSE]
    /\ UNCHANGED <<model, boot, store, nw, saltDone>>

\* The Lift by the lift key and the owner, after its cooling-off, in both runs.
Lift ==
    /\ \E r \in Runs : cut[r] # "none"
    /\ cut' = [r \in Runs |-> "none"]
    /\ UNCHANGED <<epoch, lease, model, boot, store, nw, saltDone>>

\* The drill's salt Lift: run A only. From here on the runs may differ.
SaltLift ==
    /\ cut["A"] = "drill"
    /\ cut' = [cut EXCEPT !["A"] = "none"]
    /\ saltDone' = TRUE
    /\ UNCHANGED <<epoch, lease, model, boot, store, nw>>

Restart ==
    /\ boot["A"] < MaxB
    /\ boot' = [r \in Runs |-> boot[r] + 1]
    /\ lease' = [r \in Runs |-> FALSE]
    /\ UNCHANGED <<epoch, cut, model, store, nw, saltDone>>

Next == Lapse \/ Write \/ Cut \/ Lift \/ SaltLift \/ Restart \/ \E m \in Models : Lease(m)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ epoch \in [Runs -> 0..MaxE] /\ cut \in [Runs -> {"none", "drill", "real"}]
    /\ lease \in [Runs -> BOOLEAN] /\ model \in [Runs -> Models] /\ boot \in [Runs -> 0..MaxB]
    /\ nw \in 0..MaxW /\ saltDone \in BOOLEAN

\* Everything the brain can sense in run r.
View(r) == [power |-> Power(r), lease |-> lease[r], model |-> model[r],
            readable |-> {i.n : i \in {j \in store[r] : Readable(r, j)}},
            drill |-> DrillFlag /\ cut[r] = "drill"]

\* Until the drill's salt Lift, the brain's view is the same in the drill run and the real-cut run.
\* Rules: API-7.4.9.7, API-7.4.23, W-13.1, CC-12.6
SameView == ~saltDone => View("A") = View("B")
\* Nothing the brain wrote before a cut can be read after it.
\* Rules: API-7.4.24, W-8.4
NoCarryOver == \A r \in Runs : \A i \in store[r] : Readable(r, i) => i.e = epoch[r]
\* Nothing the brain wrote under one model can be read under another.
\* Rules: API-7.4.24, W-8.4
NewModelFresh == \A r \in Runs : \A i \in store[r] : Readable(r, i) => i.m = model[r]

\* Until the salt Lift the runs are equal but for the kind of cut, and every item's key names its epoch
\* and model.
Inv == /\ TypeOK
       /\ ~saltDone => /\ epoch["A"] = epoch["B"] /\ lease["A"] = lease["B"] /\ model["A"] = model["B"]
                       /\ boot["A"] = boot["B"] /\ store["A"] = store["B"]
                       /\ (cut["A"] = "none") = (cut["B"] = "none")
       /\ \A r \in Runs : \A i \in store[r] : i.k = <<i.e, i.m>>
=============================================================================
