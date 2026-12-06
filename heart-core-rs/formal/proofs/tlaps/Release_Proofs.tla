---------------------------- MODULE Release_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Release.tla: a Warden installs only what is logged.          *)
(*                                                                         *)
(* TLC checks two images, real time up to 4 ticks and a wait of 3. These   *)
(* proofs hold for any images, any waits and freshness, any run length and *)
(* every order of releases, heads, offers with any proof, power cuts and   *)
(* time:                                                                   *)
(*   InstalledMeansLogged  every installed image has a release entry in a  *)
(*                         head a quorum signed, fresh on the Warden's     *)
(*                         trusted time when the Warden took it;           *)
(*   InstalledAfterWait    it was installed 24 hours (1 hour if urgent) of *)
(*                         real time after that head, or more.             *)
(* The wait is counted on the Warden's trusted time, which never runs      *)
(* ahead of real time. This is part 24 of the Sannata bounded-harm         *)
(* theorem.                                                                *)
(***************************************************************************)
EXTENDS Release, TLAPS

Design == ~CoreDecides /\ ~StaleOk /\ ~NoWait /\ ~UrgentForAll

Consts == Tmax \in Nat /\ Fresh \in Nat /\ Long \in Nat /\ Short \in Nat

\* The inductive invariant: the model's Inv, the floor and every head are not ahead of real time,
\* a staged image rests on a fresh proof, and an installed image was staged and waited.
IInv == /\ Inv
        /\ floor <= now
        /\ \A h \in heads : h.at <= now
        /\ \A i \in Imgs : staged[i] =>
             via[i].h \in heads /\ i \in via[i].h.ents /\ via[i].f - via[i].h.at <= Fresh
        /\ \A i \in Imgs : inst[i] => staged[i] /\ tInst[i] - via[i].h.at >= WaitOf(i)

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, Proofs, NoProof

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. /\ TypeOK /\ floor <= now /\ \A h \in heads : h.at <= now
      /\ \A i \in Imgs : staged[i] =>
           via[i].h \in heads /\ i \in via[i].h.ents /\ via[i].f - via[i].h.at <= Fresh
      /\ \A i \in Imgs : inst[i] => staged[i] /\ tInst[i] - via[i].h.at >= WaitOf(i)
  BY DEF IInv, Inv
<1>1. CASE Witness
  <2>1. heads' = heads \cup {[at |-> now, ents |-> log]}
        /\ UNCHANGED <<now, on, floor, log, staged, inst, via, tInst>>
    BY <1>1 DEF Witness
  <2>2. [at |-> now, ents |-> log] \in Head
    BY <1>0 DEF TypeOK, Head
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, Inv, TypeOK
<1>2. CASE Tick
  <2>1. now < Tmax /\ now' = now + 1 /\ floor' = (IF on /\ floor >= 0 THEN floor + 1 ELSE floor)
        /\ UNCHANGED <<on, log, heads, staged, inst, via, tInst>>
    BY <1>2 DEF Tick
  <2>2. floor' \in -1..Tmax /\ floor' <= now' /\ now' \in 0..Tmax
    BY <1>0, <2>1 DEF TypeOK
  <2>3. \A h \in heads' : h.at <= now'
    BY <1>0, <2>1, <2>2 DEF TypeOK, Head
  <2>4. TypeOK'
    BY <1>0, <2>1, <2>2 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4 DEF IInv, Inv
<1>3. CASE Power
  <2>1. on' = ~on /\ UNCHANGED <<now, floor, log, heads, staged, inst, via, tInst>>
    BY <1>3 DEF Power
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK
<1>4. ASSUME NEW i \in Imgs, Write(i) PROVE IInv'
  <2>1. log' = log \cup {i} /\ UNCHANGED <<now, on, floor, heads, staged, inst, via, tInst>>
    BY <1>4 DEF Write
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK
<1>5. ASSUME NEW i \in Imgs, Install(i) PROVE IInv'
  <2>1. /\ on /\ staged[i] /\ ~inst[i] /\ floor - via[i].h.at >= WaitOf(i)
        /\ inst' = [inst EXCEPT ![i] = TRUE] /\ tInst' = [tInst EXCEPT ![i] = now]
        /\ UNCHANGED <<now, on, floor, log, heads, staged, via>>
    BY <1>5 DEF Install, Wait
  <2>2. via[i].h \in heads
    BY <1>0, <2>1
  <2>3. via[i].h.at \in 0..Tmax /\ WaitOf(i) \in Nat
    BY <1>0, <2>2 DEF TypeOK, Head, WaitOf
  <2>4. now - via[i].h.at >= WaitOf(i)
    BY <1>0, <2>1, <2>3 DEF TypeOK
  <2>5. TypeOK'
    BY <1>0, <2>1 DEF TypeOK
  <2>6. \A j \in Imgs : inst'[j] => staged'[j] /\ tInst'[j] - via'[j].h.at >= WaitOf(j)
    BY <1>0, <2>1, <2>4 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>5, <2>6 DEF IInv, Inv
<1>6. ASSUME NEW i \in Imgs, NEW h \in Proofs, Offer(i, h) PROVE IInv'
  <2>1. /\ on /\ ~staged[i] /\ floor' = Floor1(h)
        /\ IF Valid(h, i)
             THEN /\ staged' = [staged EXCEPT ![i] = TRUE]
                  /\ via' = [via EXCEPT ![i] = [h |-> h, f |-> Floor1(h)]]
             ELSE UNCHANGED <<staged, via>>
        /\ UNCHANGED <<now, on, log, heads, inst, tInst>>
    BY <1>6 DEF Offer
  <2>2. Floor1(h) \in -1..Tmax /\ Floor1(h) <= now
    BY <1>0 DEF Floor1, Max, TypeOK, Proofs, Head, NoProof
  <2>3. CASE Valid(h, i)
    <3>1. h \in heads /\ i \in h.ents /\ Floor1(h) - h.at <= Fresh
      BY <2>3 DEF Valid, IsFresh
    <3>2. \A j \in Imgs : inst[j] => j # i
      BY <1>0, <2>1
    <3> QED BY <1>0, <2>1, <2>2, <2>3, <3>1, <3>2 DEF IInv, Inv, TypeOK
  <2>4. CASE ~Valid(h, i)
    BY <1>0, <2>1, <2>2, <2>4 DEF IInv, Inv, TypeOK
  <2> QED BY <2>3, <2>4
<1>7. ASSUME NEW h \in Proofs, SeeHead(h) PROVE IInv'
  <2>1. h \in heads /\ floor' = h.at /\ UNCHANGED <<now, on, log, heads, staged, inst, via, tInst>>
    BY <1>7 DEF SeeHead
  <2>2. h.at \in 0..Tmax /\ h.at <= now
    BY <1>0, <2>1 DEF TypeOK, Head
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, Inv, TypeOK
<1>8. CASE UNCHANGED vars
  BY <1>0, <1>8 DEF vars, IInv, Inv, TypeOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](InstalledMeansLogged /\ InstalledAfterWait)
<1>1. IInv => InstalledMeansLogged /\ InstalledAfterWait
  BY DEF IInv, InstalledMeansLogged, InstalledAfterWait
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
