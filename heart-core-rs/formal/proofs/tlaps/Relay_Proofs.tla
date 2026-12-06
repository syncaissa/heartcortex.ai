----------------------------- MODULE Relay_Proofs -----------------------------
(***************************************************************************)
(* Proofs for Relay.tla: relays check before they fan out.                 *)
(*                                                                         *)
(* TLC checks three devices, a limit of 2 and three messages a tick. These *)
(* proofs hold for any number of devices, any limits and block times, any  *)
(* run length and every order of messages from the forger and the honest   *)
(* Command Center, whatever keys the forger names:                         *)
(*   NoForgeryFannedOut  no forged message reaches a device through the    *)
(*                       relay;                                            *)
(*   HonestNotStarved    every genuine message of the Command Center is    *)
(*                       passed on: forgeries are charged to their source, *)
(*                       so the Command Center is never blocked;           *)
(*   DirectBounded       a device checks at most DevLimit messages a tick  *)
(*                       from a source that is not its relay.              *)
(* This is part 18 of the Sannata bounded-harm theorem.                    *)
(***************************************************************************)
EXTENDS Relay, TLAPS

Design == ~FanOutFirst /\ ~ChargeNamedKey /\ ~NoDeviceLimit

Consts == /\ Limit \in Nat /\ Block \in Nat /\ DevLimit \in Nat /\ Tmax \in Nat /\ MaxMsgs \in Nat
          /\ Limit >= 1 /\ Block >= 1 /\ DevLimit >= 1

\* The inductive invariant: the model's Inv, the honest Command Center is never charged nor
\* blocked, and the three properties.
IInv == /\ Inv
        /\ fails["cc"] = 0 /\ until["cc"] = 0
        /\ NoForgeryFannedOut /\ HonestNotStarved /\ DirectBounded

LEMMA InitInv == Consts /\ Init => IInv
  BY DEF Consts, Init, IInv, Inv, TypeOK, W, Sources, Keys, NoForgeryFannedOut, HonestNotStarved,
         DirectBounded

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. /\ TypeOK /\ fails["cc"] = 0 /\ until["cc"] = 0 /\ fwdForged = 0 /\ ~lost
      /\ \A d \in Devices : devChecks[d] <= DevLimit
  BY DEF IInv, Inv, NoForgeryFannedOut, HonestNotStarved, DirectBounded
<1>1. CASE Tick
  <2>1. /\ now < Tmax /\ now' = now + 1 /\ sent' = 0 /\ devChecks' = [d \in Devices |-> 0]
        /\ fails' = IF (now + 1) % Block = 0 THEN [w \in W |-> 0] ELSE fails
        /\ UNCHANGED <<until, fwdForged, lost>>
    BY <1>1 DEF Tick
  <2>2. fails' \in [W -> Nat] /\ fails'["cc"] = 0
    BY <1>0, <2>1 DEF TypeOK, W, Sources
  <2>3. TypeOK'
    BY <1>0, <2>1, <2>2 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3 DEF IInv, Inv, NoForgeryFannedOut, HonestNotStarved, DirectBounded
<1>2. ASSUME NEW s \in Sources, NEW k \in Keys, Send(s, k) PROVE IInv'
  <2>0. sent < MaxMsgs /\ sent' = sent + 1 /\ UNCHANGED <<now, devChecks>>
    BY <1>2 DEF Send
  <2>1. CASE s = "cc"
    \* The Command Center signs with its own key, is never blocked, and its message verifies.
    <3>1. k = "kcc" /\ Who(s, k) = "cc"
      BY <1>2, <2>1 DEF Send, Who
    <3>2. ~(now < until["cc"])
      BY <1>0 DEF TypeOK
    <3>3. UNCHANGED <<fails, until, lost, fwdForged>>
      BY <1>2, <2>1, <3>1, <3>2 DEF Send
    <3> QED BY <1>0, <2>0, <3>3 DEF IInv, Inv, TypeOK, NoForgeryFannedOut, HonestNotStarved, DirectBounded
  <2>2. CASE s = "x"
    \* A forgery is charged to its source, never to the key it names.
    <3>1. Who(s, k) = "x" /\ ~(s = "cc" /\ k = "kcc")
      BY <2>2 DEF Who
    <3>2. CASE now < until["x"]
      <4>0. now < until[Who(s, k)]
        BY <3>1, <3>2
      <4>1. /\ lost' = (lost \/ (s = "cc" /\ k = "kcc"))
            /\ fwdForged' = IF FanOutFirst /\ ~(s = "cc" /\ k = "kcc") THEN fwdForged + Cardinality(Devices) ELSE fwdForged
            /\ UNCHANGED <<fails, until>>
        BY <1>2, <4>0 DEF Send
      <4>2. ~FanOutFirst
        BY DEF Design
      <4>3. lost' = lost
        BY <1>0, <3>1, <4>1 DEF TypeOK
      <4>5. fwdForged' = fwdForged
        BY <4>1, <4>2
      <4>6. fails' = fails /\ until' = until
        BY <4>1
      <4>4. UNCHANGED <<fails, until, lost, fwdForged>>
        BY <4>3, <4>5, <4>6
      <4> QED BY <1>0, <2>0, <4>4 DEF IInv, Inv, TypeOK, NoForgeryFannedOut, HonestNotStarved, DirectBounded
    <3>3. CASE ~(now < until["x"])
      <4>1. /\ fails' = [fails EXCEPT !["x"] = @ + 1]
            /\ until' = IF fails["x"] + 1 >= Limit THEN [until EXCEPT !["x"] = now + Block] ELSE until
            /\ UNCHANGED <<lost, fwdForged>>
        BY <1>2, <2>2, <3>1, <3>3 DEF Send
      <4>2. fails' \in [W -> Nat] /\ fails'["cc"] = 0
        BY <1>0, <4>1 DEF TypeOK, W, Sources
      <4>3. until' \in [W -> 0..(Tmax + Block)] /\ until'["cc"] = 0
        BY <1>0, <4>1 DEF TypeOK, W, Sources
      <4> QED BY <1>0, <2>0, <4>1, <4>2, <4>3
           DEF IInv, Inv, TypeOK, NoForgeryFannedOut, HonestNotStarved, DirectBounded
    <3> QED BY <3>2, <3>3
  <2> QED BY <2>1, <2>2 DEF Sources
<1>3. ASSUME NEW d \in Devices, Direct(d) PROVE IInv'
  \* A device checks a direct message only while it is under its limit for that source.
  <2>1. devChecks[d] < DevLimit /\ devChecks' = [devChecks EXCEPT ![d] = @ + 1]
        /\ UNCHANGED <<now, fails, until, sent, fwdForged, lost>>
    BY <1>3 DEF Direct
  <2> QED BY <1>0, <2>1 DEF IInv, Inv, TypeOK, NoForgeryFannedOut, HonestNotStarved, DirectBounded
<1>4. CASE UNCHANGED vars
  BY <1>0, <1>4 DEF vars, IInv, Inv, TypeOK, NoForgeryFannedOut, HonestNotStarved, DirectBounded
<1> QED BY <1>1, <1>2, <1>3, <1>4 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](NoForgeryFannedOut /\ HonestNotStarved /\ DirectBounded /\ Inv)
<1>1. IInv => NoForgeryFannedOut /\ HonestNotStarved /\ DirectBounded /\ Inv
  BY DEF IInv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
