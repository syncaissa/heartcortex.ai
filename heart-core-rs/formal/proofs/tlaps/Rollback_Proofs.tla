---------------------------- MODULE Rollback_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Rollback.tla: a deleted or older state file is a cut.        *)
(*                                                                         *)
(* TLC checks up to six saves. These proofs hold for any number of saves,  *)
(* and every order of deliveries, lifts, restarts, copies, deletions and   *)
(* put-backs of the state file by the host:                                *)
(*   NoSilentLoss  the brain runs only when every cut delivered has been   *)
(*                 lifted by its rightful authority or given up by the     *)
(*                 owner.                                                  *)
(* The generation kept outside the file only grows. The file with that     *)
(* generation is the last one saved; any other file, or none, makes the    *)
(* Core raise its rollback cut when it loads.                              *)
(***************************************************************************)
EXTENDS Rollback, TLAPS

Design == ~RollbackLiftByCC /\ KeepGeneration

Consts == MaxGen \in Nat

FileT == [cuts : SUBSET Cuts, rb : BOOLEAN, gen : Nat]

\* What a state file says, if its generation is the one kept: it holds every cut not yet rightly
\* lifted, or the rollback cut.
FileOK(F) == F = Missing \/ (F \in FileT /\ F.gen <= kept /\ (F.gen = kept => truth \subseteq F.cuts \/ F.rb))

Inv ==
    /\ cuts \subseteq Cuts /\ rb \in BOOLEAN /\ kept \in Nat /\ truth \subseteq Cuts
    /\ truth \subseteq cuts \/ rb
    /\ FileOK(file) /\ FileOK(snap)
    /\ kept = 0 => truth = {}

LEMMA InitInv == Init => Inv
  BY DEF Init, Inv, FileOK, Missing

\* A save writes a file with a new, larger generation, and keeps it.
LEMMA SaveStep ==
    ASSUME Design, Inv, NEW cs \in SUBSET Cuts, NEW r \in BOOLEAN, Save(cs, r),
           truth' \subseteq Cuts, truth' \subseteq cs \/ r, UNCHANGED snap
    PROVE  Inv'
<1> DEFINE g == (IF file.gen > kept THEN file.gen ELSE kept) + 1
<1>1. file.gen \in Int
  BY DEF Inv, FileOK, FileT, Missing
<1>2. /\ g <= MaxGen /\ cuts' = cs /\ rb' = r /\ file' = [cuts |-> cs, rb |-> r, gen |-> g] /\ kept' = g
  BY DEF Save, Design
<1>3. g \in Nat /\ g > kept /\ g >= 1
  BY <1>1 DEF Inv
<1>4. FileOK(snap)'
  <2>1. snap = Missing \/ (snap \in FileT /\ snap.gen <= kept)
    BY DEF Inv, FileOK
  <2>2. snap' = snap
    OBVIOUS
  <2>3. snap = Missing \/ (snap' \in FileT /\ snap'.gen <= kept' /\ snap'.gen # kept')
    BY <1>2, <1>3, <2>1, <2>2 DEF FileT, Inv
  <2> QED BY <2>2, <2>3 DEF FileOK
<1>5. FileOK(file)'
  <2>1. file' \in FileT /\ file'.gen = kept' /\ file'.cuts = cs /\ file'.rb = r
    BY <1>2, <1>3 DEF FileT
  <2>2. truth' \subseteq file'.cuts \/ file'.rb
    BY <2>1
  <2>3. file'.gen <= kept'
    BY <1>2, <1>3, <2>1
  <2> QED BY <2>1, <2>2, <2>3 DEF FileOK
<1>6. (cuts \subseteq Cuts /\ rb \in BOOLEAN /\ kept \in Nat /\ truth \subseteq Cuts /\ (truth \subseteq cuts \/ rb))'
  BY <1>2, <1>3
<1>7. (kept = 0 => truth = {})'
  BY <1>2, <1>3
<1> QED BY <1>4, <1>5, <1>6, <1>7 DEF Inv

LEMMA StepInv == ASSUME Design, Inv, [Next]_vars PROVE Inv'
<1>1. ASSUME NEW c \in Cuts, Deliver(c) PROVE Inv'
  <2>1. Save(cuts \cup {c}, rb) /\ truth' = truth \cup {c} /\ UNCHANGED snap
    BY <1>1 DEF Deliver
  <2>2. /\ cuts \cup {c} \in SUBSET Cuts /\ rb \in BOOLEAN
        /\ truth' \subseteq Cuts /\ (truth' \subseteq cuts \cup {c} \/ rb)
    BY <2>1 DEF Inv
  <2> QED BY <2>1, <2>2, SaveStep
<1>2. ASSUME NEW c \in Cuts, NEW A \in SUBSET {"CC", "Owner"}, Lift(c, A) PROVE Inv'
  <2>1. Save(cuts \ {c}, rb) /\ truth' = truth \ {c} /\ UNCHANGED snap
    BY <1>2 DEF Lift
  <2>2. /\ cuts \ {c} \in SUBSET Cuts /\ rb \in BOOLEAN
        /\ truth' \subseteq Cuts /\ (truth' \subseteq cuts \ {c} \/ rb)
    BY <2>1 DEF Inv
  <2> QED BY <2>1, <2>2, SaveStep
<1>3. ASSUME NEW A \in SUBSET {"CC", "Owner"}, LiftRollback(A) PROVE Inv'
  <2>1. RollbackNeeds \subseteq A /\ Save(cuts, FALSE) /\ UNCHANGED snap
        /\ truth' = IF "Owner" \in A THEN truth \cap cuts ELSE truth
    BY <1>3 DEF LiftRollback
  <2>2. "Owner" \in A
    BY <2>1 DEF RollbackNeeds, Design
  <2> QED BY <2>1, <2>2, SaveStep DEF Inv
<1>4. CASE Copy
  BY <1>4 DEF Copy, Inv, FileOK
<1>5. CASE Delete
  BY <1>5 DEF Delete, Inv, FileOK
<1>6. CASE PutBack
  BY <1>6 DEF PutBack, Inv, FileOK
<1>7. CASE Load
  <2> DEFINE rolled == KeepGeneration /\ ((file = Missing /\ kept > 0) \/ (file # Missing /\ file.gen < kept))
  <2>1. cuts' = file.cuts /\ rb' = (file.rb \/ rolled) /\ UNCHANGED <<file, kept, snap, truth>>
    BY <1>7 DEF Load
  <2>2. CASE file = Missing
    <3>1. file.cuts = {} /\ file.rb = FALSE
      BY <2>2 DEF Missing
    <3>2. kept = 0 \/ rolled
      BY <2>2 DEF Inv, Design
    <3> QED BY <2>1, <3>1, <3>2 DEF Inv, FileOK
  <2>3. CASE file # Missing
    <3>1. file \in FileT /\ file.gen <= kept /\ (file.gen = kept => truth \subseteq file.cuts \/ file.rb)
      BY <2>3 DEF Inv, FileOK
    <3>2. file.gen = kept \/ rolled
      BY <2>3, <3>1 DEF Inv, Design, FileT
    <3> QED BY <2>1, <3>1, <3>2 DEF Inv, FileOK, FileT
  <2> QED BY <2>2, <2>3
<1>8. CASE UNCHANGED vars
  BY <1>8 DEF vars, Inv, FileOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

THEOREM Safety == ASSUME Design PROVE Spec => []NoSilentLoss
<1>1. Inv => NoSilentLoss
  BY DEF Inv, NoSilentLoss, Brain
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
