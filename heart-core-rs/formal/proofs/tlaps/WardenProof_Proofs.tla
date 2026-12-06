-------------------------- MODULE WardenProof_Proofs --------------------------
(***************************************************************************)
(* Proofs for WardenProof.tla: the Warden checks a fresh, witnessed log    *)
(* proof itself before a wide cut lasts or a Lift acts.                    *)
(*                                                                         *)
(* TLC checks four ticks of real time. These proofs hold for any run       *)
(* length, freshness, cooling-off and lapse, and every order of entries,   *)
(* heads, deliveries with any proof, power cycles and time:                *)
(*   OnlyFreshProofs           a lasting wide cut and a held Lift rest on  *)
(*                             a head a quorum signed, holding the entry,  *)
(*                             no older than Fresh on the Warden's trusted *)
(*                             time when the Warden took it;               *)
(*   LiftWaitsForProof         a Lift acts only with such a proof of its   *)
(*                             own entry, and after its cooling-off;       *)
(*   CutNeverRefusedForStaleness  a stale proof never stops a cut.         *)
(* This is part 16 of the Sannata bounded-harm theorem, in the Warden.     *)
(***************************************************************************)
EXTENDS WardenProof, TLAPS

Design == ~StaleOk /\ ~CoreDecides /\ ~NoLiftLog /\ ~StaleRefuses

Consts == /\ Tmax \in Nat /\ Fresh \in Nat /\ Cool \in Nat /\ Lapse \in Nat
          /\ Cool >= 1 /\ Lapse >= 1

\* The inductive invariant: the model's Inv (the floor and every head are in the past) and the three
\* properties. The proofs a cut or a Lift was taken under are kept as they were, and heads are only
\* added, so a proof that was good stays good.
IInv == Inv /\ OnlyFreshProofs /\ LiftWaitsForProof /\ CutNeverRefusedForStaleness

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
         CutNeverRefusedForStaleness, Head

\* With the design, a proof counts only under a head a quorum signed, holding the entry, and fresh.
LEMMA ValidIsFresh == ASSUME Design, NEW h, NEW e, Valid(h, e)
                      PROVE  h \in heads /\ e \in h.ents /\ Floor1(h) - h.at <= Fresh
  BY DEF Valid, IsFresh, Design

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK /\ floor <= now /\ \A h \in heads : h.at <= now /\ h.ents \subseteq log
      /\ cut = "last" => ProofOK(cutVia, "cut")
      /\ lift = "held" => ProofOK(liftVia, "lift")
      /\ cut = "lifted" => lift = "held" /\ ProofOK(liftVia, "lift") /\ hold >= Cool
      /\ ~refused
  BY DEF IInv, Inv, OnlyFreshProofs, LiftWaitsForProof, CutNeverRefusedForStaleness
<1>1. ASSUME NEW e \in Ents, Write(e) PROVE IInv'
  <2>1. log' = log \cup {e} /\ UNCHANGED <<now, on, floor, heads, cut, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>1 DEF Write
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                            CutNeverRefusedForStaleness, ProofOK, Ents
<1>2. CASE Witness
  <2>1. heads' = heads \cup {[at |-> now, ents |-> log]}
        /\ UNCHANGED <<now, on, floor, log, cut, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>2 DEF Witness
  <2>2. [at |-> now, ents |-> log] \in Head
    BY <1>0 DEF TypeOK, Head
  <2>3. heads \subseteq heads'
    BY <2>1
  <2>4. (ProofOK(cutVia, "cut") => ProofOK(cutVia, "cut")') /\ (ProofOK(liftVia, "lift") => ProofOK(liftVia, "lift")')
    BY <2>1, <2>3 DEF ProofOK
  <2> QED BY <1>0, <2>1, <2>2, <2>4 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                        CutNeverRefusedForStaleness
<1>3. ASSUME NEW h \in Proofs, DeliverCut(h) PROVE IInv'
  <2>0. /\ on /\ cut \in {"none", "prov"} /\ floor' = Floor1(h)
        /\ UNCHANGED <<now, on, log, heads, lift, hold, liftVia>>
    BY <1>3 DEF DeliverCut
  <2>1. floor' \in -1..Tmax /\ floor' <= now
    BY <1>0, <2>0 DEF Floor1, Max, TypeOK, Head
  <2>2. CASE Valid(h, "cut")
    <3>1. cut' = "last" /\ cutVia' = [h |-> h, f |-> Floor1(h)] /\ UNCHANGED <<age, refused>>
      BY <1>3, <2>2 DEF DeliverCut
    <3>2. ProofOK(cutVia, "cut")'
      BY <2>0, <2>2, <3>1, ValidIsFresh DEF ProofOK
    <3> QED BY <1>0, <2>0, <2>1, <3>1, <3>2 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                               CutNeverRefusedForStaleness, ProofOK
  <2>3. CASE ~Valid(h, "cut")
    \* With the design, a cut whose proof does not count is applied as provisional, never refused.
    <3>1. cut' = "prov" /\ UNCHANGED <<age, cutVia, refused>>
      BY <1>3, <2>3 DEF DeliverCut, Design
    <3> QED BY <1>0, <2>0, <2>1, <3>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                         CutNeverRefusedForStaleness, ProofOK
  <2> QED BY <2>2, <2>3
<1>4. ASSUME NEW h \in Proofs, DeliverLift(h) PROVE IInv'
  <2>0. /\ on /\ cut \in {"prov", "last"} /\ lift \in {"none", "pending"} /\ floor' = Floor1(h)
        /\ UNCHANGED <<now, on, log, heads, cut, age, cutVia, refused>>
    BY <1>4 DEF DeliverLift
  <2>1. floor' \in -1..Tmax /\ floor' <= now
    BY <1>0, <2>0 DEF Floor1, Max, TypeOK, Head
  <2>2. CASE Valid(h, "lift")
    <3>1. lift' = "held" /\ hold' = 0 /\ liftVia' = [h |-> h, f |-> Floor1(h)]
      BY <1>4, <2>2 DEF DeliverLift
    <3>2. ProofOK(liftVia, "lift")'
      BY <2>0, <2>2, <3>1, ValidIsFresh DEF ProofOK
    <3> QED BY <1>0, <2>0, <2>1, <3>1, <3>2 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                               CutNeverRefusedForStaleness, ProofOK
  <2>3. CASE ~Valid(h, "lift")
    \* With the design, a Lift whose proof of its own entry does not count waits.
    <3>1. lift' = "pending" /\ UNCHANGED <<hold, liftVia>>
      BY <1>4, <2>3 DEF DeliverLift, Design
    <3> QED BY <1>0, <2>0, <2>1, <3>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                         CutNeverRefusedForStaleness, ProofOK
  <2> QED BY <2>2, <2>3
<1>5. ASSUME NEW h \in Proofs, SeeHead(h) PROVE IInv'
  <2>1. h \in heads /\ floor' = h.at /\ UNCHANGED <<now, on, log, heads, cut, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>5 DEF SeeHead
  <2>2. floor' \in -1..Tmax /\ floor' <= now
    BY <1>0, <2>1 DEF TypeOK, Head
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                  CutNeverRefusedForStaleness, ProofOK
<1>6. CASE Apply
  <2>1. lift = "held" /\ hold >= Cool /\ cut' = "lifted"
        /\ UNCHANGED <<now, on, floor, log, heads, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>6 DEF Apply
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                            CutNeverRefusedForStaleness, ProofOK
<1>7. CASE LapseCut
  <2>1. cut = "prov" /\ cut' = "lapsed"
        /\ UNCHANGED <<now, on, floor, log, heads, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>7 DEF LapseCut
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                            CutNeverRefusedForStaleness, ProofOK
<1>8. CASE Tick
  <2>1. now < Tmax /\ now' = now + 1 /\ UNCHANGED <<on, log, heads, cut, lift, cutVia, liftVia, refused>>
    BY <1>8 DEF Tick
  <2>2. CASE on
    <3>1. /\ floor' = IF floor >= 0 THEN floor + 1 ELSE floor
          /\ age' = IF cut = "prov" THEN Up(age, Lapse) ELSE age
          /\ hold' = IF lift = "held" THEN Up(hold, Cool) ELSE hold
      BY <1>8, <2>2 DEF Tick
    <3>2. floor' \in -1..Tmax /\ floor' <= now'
      <4>1. floor \in -1..Tmax /\ floor <= now /\ now < Tmax /\ now' = now + 1 /\ now \in Nat
        BY <1>0, <2>1 DEF TypeOK
      <4>2. CASE floor >= 0
        BY <3>1, <4>1, <4>2
      <4>3. CASE ~(floor >= 0)
        BY <3>1, <4>1, <4>3
      <4> QED BY <4>2, <4>3
    <3>3. age' \in 0..Lapse /\ hold' \in 0..Cool /\ hold <= hold'
      BY <1>0, <3>1 DEF TypeOK, Up
    <3>4. \A x \in heads' : x.at <= now' /\ x.ents \subseteq log'
      BY <1>0, <2>1 DEF TypeOK, Head
    <3>5. ProofOK(cutVia, "cut")' = ProofOK(cutVia, "cut") /\ ProofOK(liftVia, "lift")' = ProofOK(liftVia, "lift")
      BY <2>1 DEF ProofOK
    <3> QED BY <1>0, <2>1, <3>1, <3>2, <3>3, <3>4, <3>5 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                               CutNeverRefusedForStaleness
  <2>3. CASE ~on
    <3>1. UNCHANGED <<floor, age, hold>>
      BY <1>8, <2>3 DEF Tick
    <3>2. ProofOK(cutVia, "cut")' = ProofOK(cutVia, "cut") /\ ProofOK(liftVia, "lift")' = ProofOK(liftVia, "lift")
      BY <2>1 DEF ProofOK
    <3>3. \A x \in heads' : x.at <= now' /\ x.ents \subseteq log'
      BY <1>0, <2>1 DEF TypeOK, Head
    <3>4. floor' \in -1..Tmax /\ floor' <= now' /\ now' \in 0..Tmax
      BY <1>0, <2>1, <3>1 DEF TypeOK
    <3> QED BY <1>0, <2>1, <3>1, <3>2, <3>3, <3>4 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                                   CutNeverRefusedForStaleness
  <2> QED BY <2>2, <2>3
<1>9. CASE Power
  <2>1. on' = ~on /\ UNCHANGED <<now, floor, log, heads, cut, age, lift, hold, cutVia, liftVia, refused>>
    BY <1>9 DEF Power
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                            CutNeverRefusedForStaleness, ProofOK
<1>10. CASE UNCHANGED vars
  BY <1>0, <1>10 DEF vars, IInv, Inv, TypeOK, OnlyFreshProofs, LiftWaitsForProof,
                     CutNeverRefusedForStaleness, ProofOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8, <1>9, <1>10 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](OnlyFreshProofs /\ LiftWaitsForProof /\ CutNeverRefusedForStaleness /\ Inv)
<1>1. IInv => OnlyFreshProofs /\ LiftWaitsForProof /\ CutNeverRefusedForStaleness /\ Inv
  BY DEF IInv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
