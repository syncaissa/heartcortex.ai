---------------------------- MODULE CutIds_Proofs ----------------------------
(***************************************************************************)
(* Proofs for CutIds.tla: cut IDs are per signer.                         *)
(*                                                                         *)
(* TLC checks RecallObeyed and LiftStays over a small set of IDs. These    *)
(* proofs hold for every set of IDs, of any size, and every order of       *)
(* events: the authority's recall, once it reaches the device, stays in   *)
(* force until the authority lifts it, and a lifted cut stays lifted.      *)
(*                                                                         *)
(* Both rules are hypotheses of the theorems: keys are per signer          *)
(* (~SharedIds) and a seen cut is not applied again (~NoDuplicateCheck).   *)
(* CutIds_Mutations.tla shows that the inductive step fails without each. *)
(***************************************************************************)
EXTENDS CutIds, TLAPS

Design == ~SharedIds /\ ~NoDuplicateCheck

TypeOK ==
    /\ cset \subseteq Signers \X Ids
    /\ seen \subseteq Signers \X Ids
    /\ lifted \subseteq Signers \X Ids
    /\ got \subseteq Ids

\* The inductive invariant. Beyond the types:
\*   a cut in force or lifted was seen, so a replay of it is a duplicate;
\*   the authority never drills, so every authority ID it has seen is in force or was lifted;
\*   every recall that reached the device was seen under the authority's own key.
Inv ==
    /\ TypeOK
    /\ cset \subseteq seen
    /\ lifted \subseteq seen
    /\ LiftStays
    /\ \A i \in Ids : <<"auth", i>> \in seen => <<"auth", i>> \in cset \cup lifted
    /\ \A i \in got : <<"auth", i>> \in seen

LEMMA InitInv == Init => Inv
  BY DEF Init, Inv, TypeOK, LiftStays

LEMMA StepInv == ASSUME Design, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Design, Inv, TypeOK, LiftStays, Seen, Signers, Attacker
<1>1. ASSUME NEW s \in Signers, NEW i \in Ids, NEW drill \in BOOLEAN, Deliver(s, i, drill) PROVE Inv'
  <2>1. got' = IF s = "auth" THEN got \cup {i} ELSE got
    BY <1>1 DEF Deliver
  <2>2. CASE <<s, i>> \in seen
    <3>1. UNCHANGED <<cset, seen, lifted>>
      BY <1>1, <2>2 DEF Deliver
    <3> QED BY <2>1, <2>2, <3>1
  <2>3. CASE <<s, i>> \notin seen
    <3>1. /\ seen' = seen \cup {<<s, i>>}
          /\ cset' = IF drill THEN cset ELSE cset \cup {<<s, i>>}
          /\ lifted' = lifted
      BY <1>1, <2>3 DEF Deliver
    <3>2. s = "auth" => ~drill
      BY <1>1 DEF Deliver
    <3>3. <<s, i>> \notin lifted
      BY <2>3
    <3> QED BY <2>1, <3>1, <3>2, <3>3
  <2> QED BY <2>2, <2>3
<1>2. ASSUME NEW s \in Signers, NEW i \in Ids, Lift(s, i) PROVE Inv'
  <2>1. /\ <<s, i>> \in cset
        /\ cset' = cset \ {<<s, i>>}
        /\ lifted' = lifted \cup {<<s, i>>}
        /\ seen' = seen /\ got' = got
    BY <1>2 DEF Lift
  <2>2. TypeOK'
    BY <2>1
  <2>3. (cset \subseteq seen /\ lifted \subseteq seen)'
    BY <2>1
  <2>4. LiftStays'
    BY <2>1
  <2>5. (\A j \in Ids : <<"auth", j>> \in seen => <<"auth", j>> \in cset \cup lifted)'
    BY <2>1
  <2>6. (\A j \in got : <<"auth", j>> \in seen)'
    BY <2>1
  <2> QED BY <2>2, <2>3, <2>4, <2>5, <2>6
<1>3. CASE UNCHANGED vars
  BY <1>3 DEF vars
<1> QED BY <1>1, <1>2, <1>3 DEF Next

THEOREM Safety == ASSUME Design PROVE Spec => [](RecallObeyed /\ LiftStays)
<1>1. Inv => RecallObeyed /\ LiftStays
  BY DEF Inv, TypeOK, RecallObeyed
<1>2. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY InitInv, <1>2, <1>1, PTL DEF Spec
=============================================================================
