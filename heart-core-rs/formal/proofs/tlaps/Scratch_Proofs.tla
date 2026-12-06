---------------------------- MODULE Scratch_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Scratch.tla: nothing the AI wrote, on any path, survives a   *)
(* cut or a chosen lapse, and a drill looks like a real cut after its Lift *)
(* too.                                                                    *)
(*                                                                         *)
(* TLC checks two cuts, two writes and three lapses. These proofs hold for *)
(* any bounds, any hold and cooling-off, and every order of leases,        *)
(* chosen and unchosen lapses, writes to either path, cuts, Lifts and      *)
(* time, in two runs side by side, one with drills and one with real cuts: *)
(*   NoCarryOver       nothing written before a cut or a chosen lapse can  *)
(*                     be read after it;                                   *)
(*   SameViewAfterLift the brain's view is the same in both runs, before   *)
(*                     the Lift and after it;                              *)
(*   BlipCostsNothing  a short lapse the Command Center did not choose     *)
(*                     erases nothing.                                     *)
(* These are parts 22 and 23 of the Sannata bounded-harm theorem.          *)
(***************************************************************************)
EXTENDS Scratch, TLAPS

Design == ~KeepOverChosenLapse /\ ~TmpOutsideStore /\ ~QuickDrillLift /\ ~EraseEveryLapse

Consts == MaxE \in Nat /\ MaxW \in Nat /\ MaxL \in Nat /\ H \in Nat /\ Cool \in Nat

\* The two runs are equal but for the kind of cut.
Same == /\ epoch["A"] = epoch["B"] /\ se["A"] = se["B"] /\ lease["A"] = lease["B"] /\ held["A"] = held["B"]
        /\ store["A"] = store["B"] /\ b["A"] = b["B"] /\ ll["A"] = ll["B"]
        /\ lapse["A"] = lapse["B"] /\ lage["A"] = lage["B"]
        /\ (cut["A"] = "none") = (cut["B"] = "none")

\* In one run: a lease is held only with no cut in force and no lapse; every item is sealed under a
\* key of an epoch and a scratch epoch no later than the current ones, and was written no later than
\* now; an item under the current key was written since the last cut and chosen lapse, unless a
\* chosen lapse is pending (its lease will erase); an item written since the last cut, chosen lapse
\* and long lapse is under the current key.
RunOK(r) ==
    /\ b[r] \in Nat /\ ll[r] \in Nat
    /\ lease[r] => cut[r] = "none" /\ lapse[r] = "none"
    /\ lapse[r] = "chosen" => \A i \in store[r] : i.b < b[r]
    /\ \A i \in store[r] :
         /\ i.k \in Nat \X Nat /\ i.k[1] <= epoch[r] /\ i.k[2] <= se[r]
         /\ i.b \in Nat /\ i.ll \in Nat /\ i.b <= b[r] /\ i.ll <= ll[r]
         /\ i.k = Key(r) => (i.b = b[r] \/ lapse[r] = "chosen")
         /\ (i.b = b[r] /\ i.ll = ll[r]) => i.k = Key(r)

IInv == /\ TypeOK /\ Same /\ RunOK("A") /\ RunOK("B")

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, TypeOK, Same, RunOK, Runs

\* Every property follows from the invariant.
LEMMA Properties == ASSUME Design, IInv PROVE NoCarryOver /\ SameViewAfterLift /\ BlipCostsNothing /\ Inv
<1>0. \A r \in Runs : RunOK(r)
  BY DEF IInv, Runs
<1>1. \A r \in Runs : \A i \in store[r] : i.k # Plain
  BY <1>0 DEF RunOK, Plain
<1>2. NoCarryOver
  BY <1>0, <1>1 DEF NoCarryOver, Readable, Power, RunOK
<1>3. BlipCostsNothing
  BY <1>0 DEF BlipCostsNothing, Readable, RunOK
<1>4. SameViewAfterLift
  <2>1. Power("A") = Power("B") /\ Key("A") = Key("B") /\ store["A"] = store["B"] /\ lease["A"] = lease["B"]
    BY DEF IInv, Same, Power, Key
  <2>2. \A i : Readable("A", i) = Readable("B", i)
    BY <2>1 DEF Readable
  <2>3. {j \in store["A"] : Readable("A", j)} = {j \in store["B"] : Readable("B", j)}
    BY <2>1, <2>2
  <2> HIDE DEF Readable, Power
  <2> QED BY <2>1, <2>3 DEF View, SameViewAfterLift
<1>5. Inv
  BY DEF IInv, Inv, Same
<1> QED BY <1>2, <1>3, <1>4, <1>5

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. TypeOK /\ Same /\ \A r \in Runs : RunOK(r)
  BY DEF IInv, Runs
<1>1. CASE Lease
  <2>1. /\ lease' = [r \in Runs |-> IF cut[r] = "none" THEN TRUE ELSE lease[r]]
        /\ se' = [r \in Runs |-> IF cut[r] = "none" /\ ~lease[r] /\ lapse[r] = "chosen" THEN se[r] + 1 ELSE se[r]]
        /\ lapse' = [r \in Runs |-> IF cut[r] = "none" THEN "none" ELSE lapse[r]]
        /\ lage' = [r \in Runs |-> IF cut[r] = "none" THEN 0 ELSE lage[r]]
        /\ UNCHANGED <<epoch, cut, held, store, b, ll, nw, nl>>
    BY <1>1 DEF Lease, Erases
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key, TypeOK
  <2>3. TypeOK' /\ Same'
    BY <1>0, <2>1 DEF TypeOK, Same, Runs
  <2> QED BY <2>2, <2>3 DEF IInv, Runs
<1>2. ASSUME NEW kind \in {"chosen", "unchosen"}, Lapse(kind) PROVE IInv'
  <2>1. /\ nl < MaxL /\ nl' = nl + 1
        /\ lease' = [r \in Runs |-> FALSE]
        /\ lapse' = [r \in Runs |-> IF lease[r] THEN kind ELSE lapse[r]]
        /\ lage' = [r \in Runs |-> IF lease[r] THEN 0 ELSE lage[r]]
        /\ b' = [r \in Runs |-> IF lease[r] /\ kind = "chosen" THEN b[r] + 1 ELSE b[r]]
        /\ UNCHANGED <<epoch, se, cut, held, store, ll, nw>>
    BY <1>2 DEF Lapse
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key, TypeOK
  <2>3. TypeOK' /\ Same'
    BY <1>0, <2>1 DEF TypeOK, Same, Runs
  <2> QED BY <2>2, <2>3 DEF IInv, Runs
<1>3. ASSUME NEW p \in Paths, Write(p) PROVE IInv'
  \* Every path is inside the store: the item is sealed under the current key.
  <2>1. /\ nw < MaxW /\ nw' = nw + 1
        /\ store' = [r \in Runs |-> IF Power(r)
                        THEN store[r] \cup {[n |-> nw, k |-> Key(r), b |-> b[r], ll |-> ll[r], p |-> p]}
                        ELSE store[r]]
        /\ UNCHANGED <<epoch, se, cut, lease, lapse, lage, held, b, ll, nl>>
    BY <1>3 DEF Write
  <2>2. \A r \in Runs : Key(r) = <<epoch[r], se[r]>> /\ Key(r) \in Nat \X Nat
    BY <1>0 DEF Key, TypeOK
  <2>3. \A r \in Runs : Power(r) => lapse[r] = "none"
    BY <1>0 DEF Power, RunOK
  <2>4. \A r \in Runs : RunOK(r)'
    <3> SUFFICES ASSUME NEW r \in Runs PROVE RunOK(r)'
      OBVIOUS
    <3>0. RunOK(r) /\ epoch[r] \in Nat /\ se[r] \in Nat
      BY <1>0 DEF TypeOK
    <3>1. CASE Power(r)
      <4> DEFINE x == [n |-> nw, k |-> Key(r), b |-> b[r], ll |-> ll[r], p |-> p]
      <4>1. store'[r] = store[r] \cup {x} /\ lapse[r] = "none"
        BY <2>1, <2>3, <3>1
      <4>2. /\ x.k \in Nat \X Nat /\ x.k[1] <= epoch[r] /\ x.k[2] <= se[r]
            /\ x.b \in Nat /\ x.ll \in Nat /\ x.b <= b[r] /\ x.ll <= ll[r]
            /\ x.k = Key(r) /\ x.b = b[r]
        BY <2>2, <3>0 DEF RunOK
      <4>3. Key(r)' = Key(r) /\ UNCHANGED <<epoch[r], se[r], b[r], ll[r], lease[r], cut[r], lapse[r]>>
        BY <2>1 DEF Key
      <4> HIDE DEF x
      <4> QED BY <3>0, <4>1, <4>2, <4>3 DEF RunOK
    <3>2. CASE ~Power(r)
      <4>1. store'[r] = store[r]
        BY <2>1, <3>2
      <4> QED BY <2>1, <3>0, <4>1 DEF RunOK, Key
    <3> QED BY <3>1, <3>2
  <2>5. Power("A") = Power("B") /\ Key("A") = Key("B")
    BY <1>0 DEF Same, Power, Key
  <2>6. TypeOK' /\ Same'
    BY <1>0, <2>1, <2>5 DEF TypeOK, Same, Runs
  <2> QED BY <2>4, <2>6 DEF IInv, Runs
<1>4. CASE Cut
  <2>1. /\ \A r \in Runs : cut[r] = "none" /\ held[r] = -1
        /\ epoch["A"] < MaxE
        /\ cut' = [r \in Runs |-> IF r = "A" THEN "drill" ELSE "real"]
        /\ epoch' = [r \in Runs |-> epoch[r] + 1]
        /\ lease' = [r \in Runs |-> FALSE]
        /\ lapse' = [r \in Runs |-> "none"] /\ lage' = [r \in Runs |-> 0]
        /\ b' = [r \in Runs |-> b[r] + 1]
        /\ UNCHANGED <<se, held, store, ll, nw, nl>>
    BY <1>4 DEF Cut
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key, TypeOK
  <2>3. TypeOK' /\ Same'
    BY <1>0, <2>1 DEF TypeOK, Same, Runs
  <2> QED BY <2>2, <2>3 DEF IInv, Runs
<1>5. CASE LiftArrives
  \* The drill's salt Lift is held as long as the real cut's Lift.
  <2>1. /\ \A r \in Runs : cut[r] # "none" /\ held[r] = -1
        /\ held' = [r \in Runs |-> 0]
        /\ UNCHANGED <<cut, epoch, se, lease, lapse, lage, store, b, ll, nw, nl>>
    BY <1>5 DEF LiftArrives
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key
  <2>3. TypeOK' /\ Same'
    BY <1>0, <2>1 DEF TypeOK, Same, Runs
  <2> QED BY <2>2, <2>3 DEF IInv, Runs
<1>6. CASE ApplyLift
  <2>1. /\ cut' = [r \in Runs |-> IF held[r] >= Cool THEN "none" ELSE cut[r]]
        /\ held' = [r \in Runs |-> IF held[r] >= Cool THEN -1 ELSE held[r]]
        /\ UNCHANGED <<epoch, se, lease, lapse, lage, store, b, ll, nw, nl>>
    BY <1>6 DEF ApplyLift
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key
  <2>3. TypeOK' /\ Same'
    BY <1>0, <2>1 DEF TypeOK, Same, Runs
  <2> QED BY <2>2, <2>3 DEF IInv, Runs
<1>7. CASE Tick
  \* A lapse that passes H raises the scratch epoch, and so the key.
  <2>1. /\ lage' = [r \in Runs |-> IF LapseTimed(r) THEN lage[r] + 1 ELSE lage[r]]
        /\ se' = [r \in Runs |-> IF LapseTimed(r) /\ lage[r] = H THEN se[r] + 1 ELSE se[r]]
        /\ ll' = [r \in Runs |-> IF LapseTimed(r) /\ lage[r] = H THEN ll[r] + 1 ELSE ll[r]]
        /\ held' = [r \in Runs |-> IF held[r] >= 0 /\ held[r] < Cool THEN held[r] + 1 ELSE held[r]]
        /\ UNCHANGED <<epoch, cut, lease, lapse, store, b, nw, nl>>
    BY <1>7 DEF Tick
  <2>2. \A r \in Runs : RunOK(r)'
    BY <1>0, <2>1 DEF RunOK, Key, TypeOK, LapseTimed
  <2>3. TypeOK'
    <3>1. lage' \in [Runs -> 0..(H + 1)]
      BY <1>0, <2>1 DEF TypeOK, LapseTimed
    <3>2. se' \in [Runs -> Nat]
      BY <1>0, <2>1 DEF TypeOK
    <3>3. held' \in [Runs -> -1..Cool]
      BY <1>0, <2>1 DEF TypeOK
    <3> HIDE DEF LapseTimed
    <3> QED BY <1>0, <2>1, <3>1, <3>2, <3>3 DEF TypeOK
  <2>4. LapseTimed("A") = LapseTimed("B")
    BY <1>0 DEF Same, LapseTimed
  <2>5. Same'
    <3> HIDE DEF LapseTimed
    <3> QED BY <1>0, <2>1, <2>4 DEF Same, Runs
  <2> QED BY <2>2, <2>3, <2>5 DEF IInv, Runs
<1>8. CASE UNCHANGED vars
  BY <1>0, <1>8 DEF vars, IInv, TypeOK, Same, RunOK, Key, Runs
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](NoCarryOver /\ SameViewAfterLift /\ BlipCostsNothing /\ Inv)
<1>1. IInv => NoCarryOver /\ SameViewAfterLift /\ BlipCostsNothing /\ Inv
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
