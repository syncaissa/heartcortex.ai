-------------------------- MODULE KillSwitch_Proofs --------------------------
(***************************************************************************)
(* Proofs for KillSwitch.tla: the device and its Warden's store.           *)
(*                                                                         *)
(* TLC checks three cuts and three nonces. These proofs hold for any       *)
(* finite set of cuts of any kinds, any set of nonces, any lease ceiling,  *)
(* waits and lapse times, and every order of events, with the Command      *)
(* Center compromised and the host restarting, replaying and reordering:   *)
(*   BrainSafe          the brain is on only under a lease that echoed the *)
(*                      outstanding nonce, names the current epoch, has    *)
(*                      time left, and with no cut in force;               *)
(*   NoWrongfulRemoval  no cut leaves the cut set except by its rightful   *)
(*                      Lift (rule 13) or its lapse;                       *)
(*   LeaseBounded       no lease outlives its length or the ceiling;       *)
(*   OneUse             a nonce's lease is accepted at most once;          *)
(*   TypeOK             the model's own type invariant (the epoch counts   *)
(*                      the cuts recorded).                                *)
(*                                                                         *)
(* ProofWithoutRoot is left free: these safety properties hold with it on  *)
(* or off. It is a liveness mutation (a wide cut can never be lifted),     *)
(* which TLC shows with KillSwitch-ProofWithoutRoot.cfg.                   *)
(***************************************************************************)
EXTENDS KillSwitch, FiniteSetTheorems, TLAPS

Design == CheckNonce /\ CheckEpoch /\ LiftNeedsRootSig /\ CheckWait /\ ~LeaseRemovesCut /\ ~LeaseClearsOwn /\ Persist

Consts ==
    /\ IsFiniteSet(Cuts)
    /\ \A c \in Cuts : Kind[c] \in Kinds
    /\ Cap \in Nat /\ MaxLen \in Nat
    /\ TripWait \in Nat /\ WideWait \in Nat /\ ProvTime \in Nat /\ DrillTime \in Nat

\* The types of the variables the model's TypeOK leaves out.
Types ==
    /\ age \in [Cuts -> Nat]
    /\ appr \in [Cuts -> SUBSET HonestP]
    /\ pubN \subseteq Nonces /\ powered \subseteq Nonces
    /\ outN \in Nonces \cup {NoNonce}
    /\ lEpoch \in Nat
    /\ brain \in BOOLEAN /\ lOK \in BOOLEAN /\ dup \in BOOLEAN /\ badRemoval \in BOOLEAN

\* The inductive invariant. Beyond the types:
\*   the epoch counts the cuts recorded;
\*   a lease with time left echoed the outstanding nonce and the epoch;
\*   the outstanding nonce was published and has powered no lease yet;
\*   every nonce that powered a lease was published;
\*   honest principals only approve what the table lets them approve.
Inv ==
    /\ TypeOK /\ Types
    /\ epoch = Cardinality(seen)
    /\ BrainSafe
    /\ left > 0 => lOK
    /\ ~badRemoval
    /\ left <= Cap
    /\ ~dup
    /\ outN # NoNonce => outN \in pubN /\ outN \notin powered
    /\ powered \subseteq pubN
    /\ \A c \in Cuts : appr[c] \subseteq Needs(c)

-----------------------------------------------------------------------------
\* Counting the cuts recorded.

LEMMA SeenSize == ASSUME Consts, NEW S \in SUBSET Cuts
                  PROVE  IsFiniteSet(S) /\ Cardinality(S) \in Nat /\ Cardinality(S) <= Cardinality(Cuts)
  BY FS_Subset, FS_CardinalityType DEF Consts

LEMMA SeenGrows == ASSUME Consts, NEW S \in SUBSET Cuts, NEW c \in Cuts, c \notin S
                   PROVE  Cardinality(S \cup {c}) = Cardinality(S) + 1
  BY SeenSize, FS_AddElement

-----------------------------------------------------------------------------

\* Every lift the device accepts is rightful: the device's own check implies the table's.
LEMMA LiftRightful ==
    ASSUME Design, Consts, NEW c \in Cuts, NEW A, A \subseteq Compromised \cup appr[c],
           appr[c] \subseteq Needs(c), DeviceOK(c, A, age[c])
    PROVE  Rightful(c, A, age[c])
<1> USE DEF Design, Consts, Kinds
<1>1. Kind[c] \in Kinds
  OBVIOUS
<1>2. CASE ProofWithoutRoot /\ Kind[c] = "ccwide"
  \* The device asks the root's part, which no one may give for this cut: no lift is accepted.
  <2>1. Needs(c) = {"KH"}
    BY <1>2 DEF Needs
  <2>2. "Root" \in A
    BY <1>2 DEF DeviceOK, DeviceNeeds
  <2> QED BY <2>1, <2>2 DEF Compromised
<1>3. CASE ~(ProofWithoutRoot /\ Kind[c] = "ccwide")
  <2>1. DeviceNeeds(c) = Needs(c)
    BY <1>3 DEF DeviceNeeds
  <2> QED BY <2>1 DEF DeviceOK, Rightful
<1> QED BY <1>2, <1>3

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => Inv
<1> SUFFICES ASSUME Consts, Init PROVE Inv
  OBVIOUS
<1>1. Cardinality(seen) = 0
  BY FS_EmptySet DEF Init
<1>2. 0 \in 0..Cardinality(Cuts)
  BY SeenSize DEF Consts
<1> QED BY <1>1, <1>2 DEF Init, Inv, TypeOK, Types, BrainSafe, Consts, NoNonce

LEMMA StepInv == ASSUME Design, Consts, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Design, Consts, NoNonce
<1>0. /\ TypeOK /\ Types /\ epoch = Cardinality(seen) /\ BrainSafe /\ (left > 0 => lOK) /\ ~badRemoval
      /\ left <= Cap /\ ~dup /\ (outN # NoNonce => outN \in pubN /\ outN \notin powered)
      /\ powered \subseteq pubN /\ \A c \in Cuts : appr[c] \subseteq Needs(c)
  BY DEF Inv
<1>a. Cardinality(seen) \in Nat
  BY <1>0, SeenSize DEF TypeOK
<1>1. CASE Tick
  BY <1>0, <1>a, <1>1 DEF Tick, Inv, TypeOK, Types, BrainSafe, On, Min, AgeCap, WaitOf, LapseOf
<1>2. CASE Restart
  BY <1>0, <1>2 DEF Restart, Inv, TypeOK, Types, BrainSafe
<1>3. ASSUME NEW n \in Nonces, Request(n) PROVE Inv'
  BY <1>0, <1>3 DEF Request, Inv, TypeOK, Types, BrainSafe
<1>4. ASSUME NEW n \in Nonces, NEW e \in 0..epoch, NEW len \in 1..MaxLen, Lease(n, e, len) PROVE Inv'
  <2>1. /\ outN # NoNonce /\ n = outN /\ e = epoch /\ len <= Cap
        /\ outN' = NoNonce /\ left' = len /\ lEpoch' = e /\ lOK' = TRUE
        /\ powered' = powered \cup {n} /\ dup' = (dup \/ n \in powered)
        /\ cset' = cset /\ badRemoval' = badRemoval
        /\ brain' = On(len, e, epoch, cset)
        /\ UNCHANGED <<issued, seen, epoch, age, appr, pubN>>
    BY <1>0, <1>4 DEF Lease, Types
  <2> QED BY <1>0, <1>a, <2>1 DEF Inv, TypeOK, Types, BrainSafe, On
<1>5. ASSUME NEW c \in Cuts, Issue(c) PROVE Inv'
  BY <1>0, <1>5 DEF Issue, Inv, TypeOK, Types, BrainSafe
<1>6. ASSUME NEW c \in Cuts, DeliverCut(c) PROVE Inv'
  <2>1. /\ c \notin seen /\ seen' = seen \cup {c} /\ cset' = cset \cup {c} /\ epoch' = epoch + 1
        /\ age' = [age EXCEPT ![c] = 0] /\ brain' = FALSE
        /\ UNCHANGED <<issued, appr, pubN, outN, left, lEpoch, lOK, powered, dup, badRemoval>>
    BY <1>6 DEF DeliverCut
  <2>2. Cardinality(seen') = Cardinality(seen) + 1
    BY <1>0, <2>1, SeenGrows DEF TypeOK
  <2>3. Cardinality(seen') <= Cardinality(Cuts)
    BY <1>0, <2>1, SeenSize DEF TypeOK
  <2> QED BY <1>0, <1>a, <2>1, <2>2, <2>3 DEF Inv, TypeOK, Types, BrainSafe
<1>7. ASSUME NEW c \in Cuts, NEW p \in HonestP, Approve(p, c) PROVE Inv'
  BY <1>0, <1>7 DEF Approve, Inv, TypeOK, Types, BrainSafe
<1>8. ASSUME NEW c \in Cuts, NEW A \in SUBSET (Compromised \cup HonestP), Lift(c, A) PROVE Inv'
  <2>1. /\ c \in cset /\ A \subseteq Compromised \cup appr[c] /\ DeviceOK(c, A, age[c])
        /\ cset' = cset \ {c} /\ badRemoval' = (badRemoval \/ ~Rightful(c, A, age[c]))
        /\ brain' = On(left, lEpoch, epoch, cset')
        /\ UNCHANGED <<issued, seen, epoch, age, appr, pubN, outN, left, lEpoch, lOK, powered, dup>>
    BY <1>8 DEF Lift
  <2>2. Rightful(c, A, age[c])
    BY <1>0, <2>1, LiftRightful
  <2> QED BY <1>0, <1>a, <2>1, <2>2 DEF Inv, TypeOK, Types, BrainSafe, On
<1>9. ASSUME NEW c \in Cuts, Lapse(c) PROVE Inv'
  BY <1>0, <1>a, <1>9 DEF Lapse, Inv, TypeOK, Types, BrainSafe, On
<1>10. CASE UNCHANGED vars
  BY <1>0, <1>10 DEF vars, Inv, TypeOK, Types, BrainSafe
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7, <1>8, <1>9, <1>10 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](TypeOK /\ BrainSafe /\ NoWrongfulRemoval /\ LeaseBounded /\ OneUse)
<1>1. Inv => TypeOK /\ BrainSafe /\ NoWrongfulRemoval /\ LeaseBounded /\ OneUse
  BY DEF Inv, BrainSafe, NoWrongfulRemoval, LeaseBounded, OneUse
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
