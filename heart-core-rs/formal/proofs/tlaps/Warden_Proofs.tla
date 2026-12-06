---------------------------- MODULE Warden_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Warden.tla: the Warden decides for itself.                   *)
(*                                                                         *)
(* TLC checks the three properties with real time up to 4, two keys and   *)
(* three nonces. These proofs hold for any time, any number of nonces,     *)
(* any certificate end, lease length and threshold, and every order of     *)
(* events:                                                                 *)
(*   NoRemoteTamper        no remote input tampers the Warden;             *)
(*   PowerOnlyUnderPinned  the AI has power only under a lease signed by  *)
(*                         the key the owner pinned in the Warden;         *)
(*   NoLeaseAfterCertEnd   once the Warden has seen a witnessed head after *)
(*                         the certificate ended, it accepts no lease      *)
(*                         under that certificate.                         *)
(*                                                                         *)
(* The rules are hypotheses (Design); prove.sh reruns this proof with each *)
(* rule switched off, and it must fail.                                    *)
(***************************************************************************)
EXTENDS Warden, NaturalsInduction, TLAPS

Design == ~ForgeriesTamper /\ ~ErrorsTamper /\ ~WardenTakesCorePins /\ ~CertOnSignedTime /\ FloorPersists

\* The sizes are any natural numbers.
Consts == CertEnd \in Nat /\ Cap \in Nat /\ Threshold \in Nat /\ MaxNonce \in Nat /\ MaxT \in Nat

\* The inductive invariant. Beyond the types: the Warden's pin and the key of its lease stay the
\* owner's; and once it has seen a head after the certificate's end, its time floor stays after it.
Inv ==
    /\ rt \in Nat /\ wFloor \in Nat /\ wLeft \in Nat
    /\ wPin = "cc" /\ wKey = "cc"
    /\ remoteT = FALSE
    /\ badLease = FALSE
    /\ lateSeen => wFloor > CertEnd

LEMMA InitInv == Consts /\ Init => Inv
  BY DEF Consts, Init, Inv

LEMMA StepInv == ASSUME Design, Consts, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Design, Consts, Inv, Max
<1>1. CASE Tick
  BY <1>1 DEF Tick
<1>2. CASE Issue
  BY <1>2 DEF Issue
<1>3. CASE Restart
  BY <1>3 DEF Restart
<1>4. CASE Sense
  BY <1>4 DEF Sense
<1>5. ASSUME NEW k \in Keys, Move(k) PROVE Inv'
  BY <1>5 DEF Move
<1>6. ASSUME NEW h \in 0..rt, Head(h) PROVE Inv'
  BY <1>6 DEF Head
<1>7. ASSUME NEW k \in Keys, NEW n \in 0..MaxNonce, NEW ia \in 0..MaxT, NEW h \in 0..rt,
             NEW good \in BOOLEAN, Lease(k, n, ia, h, good)
      PROVE Inv'
  <2> DEFINE forgery == k = wPin /\ ~good
             error   == ~forgery /\ ~(k = wPin /\ good /\ n # 0 /\ n = wNonce /\ CertOK(ia, h))
  <2>1. remoteT' = FALSE /\ wPin' = wPin
    BY <1>7 DEF Lease
  <2>2. CASE forgery \/ error
    BY <1>7, <2>1, <2>2 DEF Lease
  <2>3. CASE ~(forgery \/ error)
    <3>1. k = "cc" /\ Max(wFloor, h) <= CertEnd
      BY <2>3 DEF CertOK
    <3>2. ~lateSeen
      BY <3>1
    <3>3. /\ rt' = rt /\ wKey' = k /\ wLeft' = Cap /\ wFloor' = Max(wFloor, h)
          /\ badLease' = (badLease \/ lateSeen) /\ lateSeen' = (lateSeen \/ h > CertEnd)
      BY <1>7, <2>3 DEF Lease
    <3> QED BY <2>1, <3>1, <3>2, <3>3
  <2> QED BY <2>2, <2>3
<1>8. CASE UNCHANGED vars
  BY <1>8 DEF vars
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](NoRemoteTamper /\ PowerOnlyUnderPinned /\ NoLeaseAfterCertEnd)
<1>1. Inv => NoRemoteTamper /\ PowerOnlyUnderPinned /\ NoLeaseAfterCertEnd
  BY DEF Inv, NoRemoteTamper, PowerOnlyUnderPinned, NoLeaseAfterCertEnd
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
