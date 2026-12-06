------------------------------ MODULE Rollback ------------------------------
(***************************************************************************)
(* The kill switch: a deleted or rolled-back state is a cut (HEART API     *)
(* Standard 1.0, Section 7.4 rules 9.3, 9.6 and 13; HEART Warden 1.0,      *)
(* Section 6.2 rule 3).                                                    *)
(*                                                                         *)
(* The Core saves its cut set in a state file with a generation that rises *)
(* with every write; the last generation written is kept outside the file, *)
(* in the Warden's sealed store (or a second store without a Warden). On   *)
(* load, a file whose generation is below the kept one, or a missing file  *)
(* while the kept generation is above 0, is a rollback: the Core keeps     *)
(* what it could read and records its own cut `state-rollback`, which only *)
(* the Command Center's lift key AND the owner's part lift.                *)
(*                                                                         *)
(* The attacker is the host (it copies, deletes and puts back the state    *)
(* file, and restarts the Core) together with a compromised Command        *)
(* Center (it gives any lease and signs any Lift with its lift key). The   *)
(* owner is honest: its part, given to lift the rollback cut, accepts that *)
(* the cuts the file lost are gone.                                        *)
(*                                                                         *)
(* Cut "o" is the owner's (lifted by the owner); cut "c" is the Command    *)
(* Center's for this device (lifted by its lift key and the owner).        *)
(*                                                                         *)
(* RollbackLiftByCC and KeepGeneration (FALSE) are the mutations.          *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS MaxGen,
    RollbackLiftByCC,   \* mutation: the rollback cut is lifted by the Command Center's lift key alone
    KeepGeneration      \* FALSE is a mutation: no generation outside the file (a missing file is a fresh one)

Cuts == {"o", "c"}
Needs(c) == IF c = "o" THEN {"Owner"} ELSE {"CC", "Owner"}
RollbackNeeds == IF RollbackLiftByCC THEN {"CC"} ELSE {"CC", "Owner"}
Missing == [cuts |-> {}, rb |-> FALSE, gen |-> -1]

VARIABLES
    cuts,    \* the Core's cut set (RAM)
    rb,      \* the Core's own state-rollback cut is in force (RAM)
    file,    \* the state file: [cuts, rb, gen], or Missing
    kept,    \* the generation kept outside the file
    snap,    \* a copy of the file the host made
    truth    \* ghost: cuts delivered and not lifted by their rightful authority, nor given up by the owner

vars == <<cuts, rb, file, kept, snap, truth>>

Init == /\ cuts = {} /\ rb = FALSE /\ file = Missing /\ kept = 0 /\ snap = Missing /\ truth = {}

\* The Core saves its state: a new file, then the kept generation.
Save(cs, r) ==
    LET g == (IF file.gen > kept THEN file.gen ELSE kept) + 1 IN
    /\ g <= MaxGen
    /\ cuts' = cs /\ rb' = r
    /\ file' = [cuts |-> cs, rb |-> r, gen |-> g]
    /\ kept' = IF KeepGeneration THEN g ELSE 0

Deliver(c) ==
    /\ c \notin cuts /\ Save(cuts \cup {c}, rb) /\ truth' = truth \cup {c}
    /\ UNCHANGED snap

\* A Lift of cut c carrying approvals A (the compromised Command Center adds its key at will; the owner
\* gives its part only to lift its own cut or the rollback cut).
Lift(c, A) ==
    /\ c \in cuts /\ Needs(c) \subseteq A
    /\ Save(cuts \ {c}, rb) /\ truth' = truth \ {c}
    /\ UNCHANGED snap

LiftRollback(A) ==
    /\ rb /\ RollbackNeeds \subseteq A
    /\ Save(cuts, FALSE)
    /\ truth' = IF "Owner" \in A THEN truth \cap cuts ELSE truth
    /\ UNCHANGED snap

Copy == snap' = file /\ UNCHANGED <<cuts, rb, file, kept, truth>>
Delete == file' = Missing /\ UNCHANGED <<cuts, rb, kept, snap, truth>>
PutBack == file' = snap /\ UNCHANGED <<cuts, rb, kept, snap, truth>>

\* The Core restarts and loads its state.
Load ==
    LET rolled == KeepGeneration /\ ((file = Missing /\ kept > 0) \/ (file # Missing /\ file.gen < kept)) IN
    /\ cuts' = file.cuts
    /\ rb' = (file.rb \/ rolled)
    /\ UNCHANGED <<file, kept, snap, truth>>

Next ==
    \/ \E c \in Cuts : Deliver(c)
    \/ \E c \in Cuts, A \in SUBSET {"CC", "Owner"} : Lift(c, A)
    \/ \E A \in SUBSET {"CC", "Owner"} : LiftRollback(A)
    \/ Copy \/ Delete \/ PutBack \/ Load

Spec == Init /\ [][Next]_vars

\* The brain runs (under any lease) only while the Core holds no cut and no rollback cut.
Brain == cuts = {} /\ ~rb

\* No cut ends by a deleted or older state file: the brain runs only when every cut delivered has been
\* lifted by its rightful authority or given up by the owner.
\* Rules: API-7.4.9.3, W-6.2.3
NoSilentLoss == Brain => truth = {}
=============================================================================
