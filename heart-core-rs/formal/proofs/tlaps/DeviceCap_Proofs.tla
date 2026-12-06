--------------------------- MODULE DeviceCap_Proofs ---------------------------
(***************************************************************************)
(* Proofs for DeviceCap.tla: the cap on cuts from others on each device,   *)
(* and one cut outside the log per device, whoever signs.                  *)
(*                                                                         *)
(* TLC checks three keys and windows of 1, 2 and 3 ticks. These proofs     *)
(* hold for any number of keys, any windows and caps, any run length and   *)
(* every order of cuts, restarts and wall-clock changes:                   *)
(*   DeviceCapped          the device obeys at most DayCap, MonthCap and   *)
(*                         YearCap cuts from others in any window of their *)
(*                         length, in real time, whatever the number of    *)
(*                         keys;                                           *)
(*   OneUnloggedPerDevice  at most one unlogged wide cut in any MonthW     *)
(*                         ticks, whoever signs;                           *)
(*   OwnerNeverCapped      the cap never refuses the owner's cut;          *)
(*   OwnCutsNeverCapped    nor the system's, its Warden's or the root's.   *)
(* These are parts 6, 7 and the changed part 3 of the Sannata bounded-harm *)
(* theorem, on the device.                                                 *)
(***************************************************************************)
EXTENDS DeviceCap, FiniteSetTheorems, TLAPS

Design == ~PerSigner /\ ~RingInRAM /\ ~WallClock /\ ~CountsOwner /\ ~UnloggedPerSigner

Consts == /\ DayW \in Nat /\ MonthW \in Nat /\ YearW \in Nat
          /\ DayCap \in Nat /\ MonthCap \in Nat /\ YearCap \in Nat
          /\ Tmax \in Nat /\ WMax \in Nat /\ Tmax <= WMax
          /\ Keys \cap Exempt = {}

\* The inductive invariant: the model's Inv (the ring is the history of cuts from others), the ring
\* is finite and holds no record from the future, and the four properties.
IInv == /\ Inv
        /\ IsFiniteSet(ring)
        /\ \A r \in ring : r.s <= now
        /\ DeviceCapped /\ OneUnloggedPerDevice /\ OwnerNeverCapped /\ OwnCutsNeverCapped

-----------------------------------------------------------------------------
\* Counting.

LEMMA AddOne == ASSUME NEW S, NEW T, NEW x, NEW n \in Nat, IsFiniteSet(T), Cardinality(T) < n,
                       S \subseteq T \cup {x}
                PROVE  Cardinality(S) <= n
<1>1. IsFiniteSet(T \cup {x}) /\ Cardinality(T \cup {x}) <= Cardinality(T) + 1
  BY FS_AddElement, FS_CardinalityType
<1>2. IsFiniteSet(S) /\ Cardinality(S) <= Cardinality(T \cup {x})
  BY <1>1, FS_Subset
<1>3. Cardinality(T) \in Nat /\ Cardinality(S) \in Nat /\ Cardinality(T \cup {x}) \in Nat
  BY <1>1, <1>2, FS_CardinalityType
<1> QED BY <1>1, <1>2, <1>3

LEMMA Fewer == ASSUME NEW S, NEW T, NEW n \in Nat, IsFiniteSet(T), Cardinality(T) <= n, S \subseteq T
               PROVE  Cardinality(S) <= n
  BY FS_Subset, FS_CardinalityType

\* With the design, the ring's count over all signers in a window is the real-time count of cuts
\* from others in that window.
LEMMA UseIsRecent == ASSUME Design, Consts, IInv, NEW W \in Nat
                     PROVE  Use(Who, W) = Cardinality(Recent(W))
<1>1. {r \in ring : r.k \in Who /\ InWin(r.s, W)} = Recent(W)
  BY DEF IInv, Inv, TypeOK, Rec, InWin, Clk, Recent, Design
<1> QED BY <1>1 DEF Use

LEMMA RecentFinite == ASSUME IInv, NEW W PROVE IsFiniteSet(Recent(W))
  BY FS_Subset DEF IInv, Inv, Recent

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. \A W : Recent(W) = {} /\ {h \in Recent(W) : h.u} = {}
  BY DEF Init, Recent
<1>2. Cardinality({}) = 0
  BY FS_EmptySet
<1> QED BY <1>1, <1>2, FS_EmptySet
     DEF Consts, Init, IInv, Inv, TypeOK, DeviceCapped, OneUnloggedPerDevice, OwnerNeverCapped, OwnCutsNeverCapped

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK /\ ring = hist /\ IsFiniteSet(ring) /\ \A r \in ring : r.s <= now
      /\ DeviceCapped /\ OneUnloggedPerDevice /\ ~ownerRefused /\ ~ownRefused
  BY DEF IInv, Inv, OwnerNeverCapped, OwnCutsNeverCapped
<1>1. CASE Tick
  <2>1. now' = now + 1 /\ now < Tmax /\ wall' \in 0..WMax /\ UNCHANGED <<ring, hist, ownerRefused, ownRefused>>
    BY <1>0, <1>1 DEF Tick, TypeOK
  <2>2. \A W \in Nat : Recent(W)' \subseteq Recent(W)
    BY <1>0, <2>1 DEF Recent, TypeOK, Rec
  <2>3. DeviceCapped'
    <3>1. IsFiniteSet(Recent(DayW)) /\ IsFiniteSet(Recent(MonthW)) /\ IsFiniteSet(Recent(YearW))
      BY RecentFinite
    <3>2. Recent(DayW)' \subseteq Recent(DayW) /\ Recent(MonthW)' \subseteq Recent(MonthW)
          /\ Recent(YearW)' \subseteq Recent(YearW)
      BY <2>2
    <3>3. Cardinality(Recent(DayW)') <= DayCap
      BY <1>0, <3>1, <3>2, Fewer DEF DeviceCapped
    <3>4. Cardinality(Recent(MonthW)') <= MonthCap
      BY <1>0, <3>1, <3>2, Fewer DEF DeviceCapped
    <3>5. Cardinality(Recent(YearW)') <= YearCap
      BY <1>0, <3>1, <3>2, Fewer DEF DeviceCapped
    <3> QED BY <3>3, <3>4, <3>5 DEF DeviceCapped
  <2>4. OneUnloggedPerDevice'
    <3>1. {h \in Recent(MonthW)' : h.u} \subseteq {h \in Recent(MonthW) : h.u}
      BY <2>2
    <3>2. IsFiniteSet({h \in Recent(MonthW) : h.u})
      BY <1>0, RecentFinite, FS_Subset DEF IInv, Inv, OwnerNeverCapped, OwnCutsNeverCapped
    <3> QED BY <1>0, <3>1, <3>2, Fewer DEF OneUnloggedPerDevice
  <2>5. TypeOK' /\ \A r \in ring' : r.s <= now'
    BY <1>0, <2>1 DEF TypeOK, Rec
  <2> QED BY <1>0, <2>1, <2>3, <2>4, <2>5 DEF IInv, Inv, OwnerNeverCapped, OwnCutsNeverCapped
<1>2. CASE Restart
  BY <1>2 DEF Restart, Design
<1>3. ASSUME NEW w \in 0..WMax, SetWall(w) PROVE IInv'
  <2>1. wall' = w /\ UNCHANGED <<now, ring, hist, ownerRefused, ownRefused>>
    BY <1>3 DEF SetWall
  <2>2. Recent(DayW)' = Recent(DayW) /\ Recent(MonthW)' = Recent(MonthW) /\ Recent(YearW)' = Recent(YearW)
    BY <2>1 DEF Recent
  <2> QED BY <1>0, <2>1, <2>2
       DEF IInv, Inv, TypeOK, DeviceCapped, OneUnloggedPerDevice, OwnerNeverCapped, OwnCutsNeverCapped
<1>4. ASSUME NEW k \in Who, NEW u \in BOOLEAN, Cut(k, u) PROVE IInv'
  <2>1. k \in Keys /\ k # "owner" /\ k \notin {"root", "system"}
    BY <1>4 DEF Cut, Counted, Design, Exempt
  <2>2. UNCHANGED <<now, wall>>
    BY <1>4 DEF Cut
  <2>3. CASE CapOK(k) /\ (u => SlotOK(k))
    <3> DEFINE x == NewRec(ring, k, now, u)
    <3>1. ring' = ring \cup {x} /\ hist' = hist \cup {x} /\ UNCHANGED <<ownerRefused, ownRefused>>
      BY <1>0, <1>4, <2>1, <2>3 DEF Cut, Clk, Design
    <3>2. x \in Rec /\ x.s = now /\ x.u = u
      <4>1. IsFiniteSet({r \in ring : r.k = k /\ r.s = now})
        BY <1>0, FS_Subset
      <4>2. Cardinality({r \in ring : r.k = k /\ r.s = now}) \in Nat
        BY <4>1, FS_CardinalityType
      <4> QED BY <1>0, <4>2 DEF NewRec, Rec, TypeOK, Who
    <3>3. TypeOK' /\ ring' = hist' /\ IsFiniteSet(ring') /\ \A r \in ring' : r.s <= now'
      BY <1>0, <2>2, <3>1, <3>2, FS_AddElement DEF TypeOK
    <3>4. \A W : Recent(W)' \subseteq Recent(W) \cup {x}
      BY <1>0, <2>2, <3>1 DEF Recent
    \* The check passed over every signer's records, so each window had room for one more.
    <3>5. /\ Cardinality(Recent(DayW)) < DayCap
          /\ Cardinality(Recent(MonthW)) < MonthCap
          /\ Cardinality(Recent(YearW)) < YearCap
      <4>1. Pool(k) = Who
        BY DEF Pool, Design
      <4> QED BY <2>3, <4>1, UseIsRecent DEF CapOK
    <3>6. DeviceCapped'
      BY <3>4, <3>5, RecentFinite, AddOne DEF DeviceCapped
    <3>7. OneUnloggedPerDevice'
      <4>a. CASE u
        <5>1. {h \in Recent(MonthW) : h.u} = {}
          BY <1>0, <2>3, <4>a DEF SlotOK, Design, Recent, InWin, Clk
        <5>2. {h \in Recent(MonthW)' : h.u} \subseteq {h \in Recent(MonthW) : h.u} \cup {x}
          BY <3>4
        <5>3. IsFiniteSet({}) /\ Cardinality({}) < 1
          BY FS_EmptySet
        <5> QED BY <5>1, <5>2, <5>3, AddOne DEF OneUnloggedPerDevice
      <4>b. CASE ~u
        <5>1. {h \in Recent(MonthW)' : h.u} \subseteq {h \in Recent(MonthW) : h.u}
          BY <3>2, <3>4, <4>b
        <5>2. IsFiniteSet({h \in Recent(MonthW) : h.u})
          BY RecentFinite, FS_Subset
        <5> QED BY <1>0, <5>1, <5>2, Fewer DEF OneUnloggedPerDevice
      <4> QED BY <4>a, <4>b
    <3> QED BY <1>0, <3>1, <3>3, <3>6, <3>7 DEF IInv, Inv, OwnerNeverCapped, OwnCutsNeverCapped
  <2>4. CASE ~(CapOK(k) /\ (u => SlotOK(k)))
    <3>1. ownerRefused' = (ownerRefused \/ k = "owner") /\ ownRefused' = (ownRefused \/ k \in {"root", "system"})
          /\ UNCHANGED <<ring, hist>>
      BY <1>4, <2>4 DEF Cut
    <3>2. ~ownerRefused' /\ ~ownRefused'
      BY <1>0, <2>1, <3>1
    <3>3. Recent(DayW)' = Recent(DayW) /\ Recent(MonthW)' = Recent(MonthW) /\ Recent(YearW)' = Recent(YearW)
      BY <2>2, <3>1 DEF Recent
    <3> QED BY <1>0, <2>2, <3>1, <3>2, <3>3
         DEF IInv, Inv, TypeOK, DeviceCapped, OneUnloggedPerDevice, OwnerNeverCapped, OwnCutsNeverCapped
  <2> QED BY <2>3, <2>4
<1>5. CASE UNCHANGED vars
  <2>1. Recent(DayW)' = Recent(DayW) /\ Recent(MonthW)' = Recent(MonthW) /\ Recent(YearW)' = Recent(YearW)
    BY <1>5 DEF vars, Recent
  <2> QED BY <1>0, <1>5, <2>1
       DEF vars, IInv, Inv, TypeOK, DeviceCapped, OneUnloggedPerDevice, OwnerNeverCapped, OwnCutsNeverCapped
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](DeviceCapped /\ OneUnloggedPerDevice /\ OwnerNeverCapped /\ OwnCutsNeverCapped)
<1>1. IInv => DeviceCapped /\ OneUnloggedPerDevice /\ OwnerNeverCapped /\ OwnCutsNeverCapped
  BY DEF IInv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
