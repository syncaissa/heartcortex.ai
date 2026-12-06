--------------------------- MODULE Registry_Proofs ---------------------------
(***************************************************************************)
(* Proofs for Registry.tla: the census and each cut's reach are in the     *)
(* log, counted by the witnesses across Command Centers.                   *)
(*                                                                         *)
(* TLC checks three devices, two Command Centers and two cut entries.      *)
(* These proofs hold for any number of devices, any group size and cap,    *)
(* any census claims, any number of cut entries from either Command        *)
(* Center, and every order of joins, leaves, entries and deliveries:       *)
(*   GroupCappedAcrossCCs  the devices that obey cuts as lasting stay      *)
(*                         within the cap of the group's true size, taken  *)
(*                         from the devices' own member entries, however   *)
(*                         many Command Centers write and whatever they    *)
(*                         claim;                                          *)
(*   OmittedDoesNotObey    a device left out of a cut's reach does not     *)
(*                         obey it as lasting.                             *)
(* These are part 17 of the Sannata bounded-harm theorem, in its model.    *)
(***************************************************************************)
EXTENDS Registry, FiniteSetTheorems, TLAPS

Design == ~CensusByCC /\ ~PerCCSalt /\ ~NoReachProof

Consts == /\ IsFiniteSet(Devices)
          /\ MinGroup \in Nat /\ CapDiv \in Nat /\ CapDiv >= 1 /\ MaxCuts \in Nat

\* The devices reached by the cut entries numbered up to n, from either Command Center.
UpTo(n) == UNION {x.R : x \in {y \in cuts : y.n <= n}}

\* The inductive invariant: the model's Inv, the entries are numbered 0, 1, ... in the order they
\* were written, each obeyed entry names a device in its reach when obeyed as lasting, and the reach
\* of all entries up to each one is within the cap of the true size when that one was written.
IInv == /\ TypeOK
        /\ IsFiniteSet(cuts)
        /\ \A e \in cuts : e.n < Cardinality(cuts)
        /\ \A e1, e2 \in cuts : e1.n = e2.n => e1 = e2
        /\ \A o \in obey : \E e \in cuts : e.n = o.n /\ (o.last => o.d \in e.R)
        /\ \A e \in cuts : e.tsz >= MinGroup => Cardinality(UpTo(e.n)) <= Cap(e.tsz)

LEMMA DevicesCard == Consts => Cardinality(Devices) \in Nat
  BY FS_CardinalityType DEF Consts

LEMMA UpToFinite == ASSUME Consts, TypeOK, NEW n
                    PROVE  UpTo(n) \subseteq Devices /\ IsFiniteSet(UpTo(n))
<1>1. UpTo(n) \subseteq Devices
  BY DEF UpTo, TypeOK
<1> QED BY <1>1, FS_Subset DEF Consts

LEMMA CapNat == ASSUME Consts, NEW t \in 0..Cardinality(Devices) PROVE Cap(t) \in Nat
  BY DevicesCard DEF Cap, Consts

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. IsFiniteSet({}) /\ Cardinality({}) = 0
  BY FS_EmptySet
<1> QED BY <1>1 DEF Init, IInv, TypeOK

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Design
<1>0. /\ TypeOK /\ IsFiniteSet(cuts)
      /\ \A e \in cuts : e.n < Cardinality(cuts)
      /\ \A e1, e2 \in cuts : e1.n = e2.n => e1 = e2
      /\ \A o \in obey : \E e \in cuts : e.n = o.n /\ (o.last => o.d \in e.R)
      /\ \A e \in cuts : e.tsz >= MinGroup => Cardinality(UpTo(e.n)) <= Cap(e.tsz)
  BY DEF IInv
<1>1. ASSUME NEW d \in Devices, Join(d) \/ Leave(d) PROVE IInv'
  <2>1. member' \subseteq Devices /\ UNCHANGED <<cuts, obey>>
    BY <1>0, <1>1 DEF Join, Leave, TypeOK
  <2>2. \A n : UpTo(n)' = UpTo(n)
    BY <2>1 DEF UpTo
  <2> QED BY <1>0, <2>1, <2>2 DEF IInv, TypeOK
<1>2. ASSUME NEW d \in Devices, NEW e \in cuts, Obey(d, e) PROVE IInv'
  <2> DEFINE o == [d |-> d, n |-> e.n, last |-> d \in e.R]
  <2>1. obey' = obey \cup {o} /\ UNCHANGED <<member, cuts>>
    BY <1>2 DEF Obey
  <2>2. o \in [d : Devices, n : 0..MaxCuts, last : BOOLEAN]
    BY <1>0 DEF TypeOK
  <2>3. \A n : UpTo(n)' = UpTo(n)
    BY <2>1 DEF UpTo
  <2>4. \A x \in obey' : \E y \in cuts' : y.n = x.n /\ (x.last => x.d \in y.R)
    BY <1>0, <2>1
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4 DEF IInv, TypeOK
<1>3. ASSUME NEW c \in CCs, NEW R \in SUBSET Devices, NEW claim \in Claims, Write(c, R, claim)
      PROVE IInv'
  <2> DEFINE x == [n |-> Cardinality(cuts), c |-> c, R |-> R, tsz |-> Cardinality(member)]
  <2>1. /\ Cardinality(cuts) < MaxCuts /\ R \subseteq member
        /\ Cardinality(member) >= MinGroup =>
             Cardinality((UNION {y.R : y \in cuts}) \cup R) <= Cap(Cardinality(member))
        /\ cuts' = cuts \cup {x} /\ UNCHANGED <<member, obey>>
    <3>1. Grp(c) = member /\ Size(c, claim) = Cardinality(member)
      BY DEF Grp, Size
    <3>2. Used(c) = UNION {y.R : y \in cuts}
      BY DEF Used
    <3> QED BY <1>3, <3>1, <3>2 DEF Write
  <2>2. Cardinality(cuts) \in Nat
    BY <1>0, FS_CardinalityType
  <2>3. x \notin cuts
    BY <1>0
  <2>4. IsFiniteSet(cuts') /\ Cardinality(cuts') = Cardinality(cuts) + 1
    BY <1>0, <2>1, <2>3, FS_AddElement
  <2>5. IsFiniteSet(member) /\ Cardinality(member) \in 0..Cardinality(Devices)
    BY <1>0, FS_Subset, FS_CardinalityType DEF TypeOK, Consts
  <2>6. TypeOK'
    <3>1. x \in [n : 0..MaxCuts, c : CCs, R : SUBSET Devices, tsz : 0..Cardinality(Devices)]
      BY <2>1, <2>2, <2>5
    <3> QED BY <1>0, <2>1, <3>1 DEF TypeOK
  <2>7. \A e \in cuts' : e.n < Cardinality(cuts')
    BY <1>0, <2>1, <2>2, <2>4 DEF TypeOK
  <2>8. \A e1, e2 \in cuts' : e1.n = e2.n => e1 = e2
    BY <1>0, <2>1
  <2>9. \A o \in obey' : \E e \in cuts' : e.n = o.n /\ (o.last => o.d \in e.R)
    BY <1>0, <2>1
  \* An entry written earlier keeps its sum: the new entry has a larger number.
  <2>10. ASSUME NEW e \in cuts PROVE UpTo(e.n)' = UpTo(e.n)
    <3>1. {y \in cuts' : y.n <= e.n} = {y \in cuts : y.n <= e.n}
      BY <1>0, <2>1, <2>2 DEF TypeOK
    <3> QED BY <2>1, <3>1 DEF UpTo
  \* The new entry's sum is every earlier reach and its own: the check the witnesses made.
  <2>11. ASSUME NEW e \in cuts', e = x PROVE UpTo(e.n)' = (UNION {y.R : y \in cuts}) \cup R
    <3>1. {y \in cuts' : y.n <= e.n} = cuts'
      BY <1>0, <2>1, <2>2, <2>11 DEF TypeOK
    <3>2. UpTo(e.n)' = UNION {y.R : y \in cuts'}
      BY <3>1 DEF UpTo
    <3>3. {y.R : y \in cuts'} = {y.R : y \in cuts} \cup {R}
      BY <2>1
    <3>4. \A S, T : UNION (S \cup {T}) = (UNION S) \cup T
      OBVIOUS
    <3> QED BY <3>2, <3>3, <3>4
  <2>12. ASSUME NEW e \in cuts', e.tsz >= MinGroup PROVE Cardinality(UpTo(e.n)') <= Cap(e.tsz)
    <3>1. CASE e \in cuts
      BY <1>0, <2>10, <2>12, <3>1
    <3>2. CASE e = x
      <4>1. Cardinality(member) >= MinGroup
        BY <2>12, <3>2
      <4>2. UpTo(e.n)' = (UNION {y.R : y \in cuts}) \cup R
        BY <2>11, <3>2
      <4> QED BY <2>1, <3>2, <4>1, <4>2
    <3> QED BY <2>1, <2>12, <3>1, <3>2
  <2> QED BY <2>4, <2>6, <2>7, <2>8, <2>9, <2>12 DEF IInv
<1>4. CASE UNCHANGED vars
  <2>1. \A n : UpTo(n)' = UpTo(n)
    BY <1>4 DEF vars, UpTo
  <2> QED BY <1>0, <1>4, <2>1 DEF vars, IInv, TypeOK
<1> QED BY <1>1, <1>2, <1>3, <1>4 DEF Next

LEMMA Properties == ASSUME Consts, IInv PROVE GroupCappedAcrossCCs /\ OmittedDoesNotObey
<1>0. TypeOK
  BY DEF IInv
<1>1. ASSUME NEW e \in cuts, e.tsz >= MinGroup PROVE Cardinality(LastingUpTo(e.n)) <= Cap(e.tsz)
  <2>1. LastingUpTo(e.n) \subseteq UpTo(e.n)
    BY DEF IInv, LastingUpTo, UpTo
  <2>2. IsFiniteSet(UpTo(e.n))
    BY <1>0, UpToFinite
  <2>3. IsFiniteSet(LastingUpTo(e.n)) /\ Cardinality(LastingUpTo(e.n)) <= Cardinality(UpTo(e.n))
    BY <2>1, <2>2, FS_Subset
  <2>4. Cardinality(UpTo(e.n)) <= Cap(e.tsz)
    BY <1>1 DEF IInv
  <2>5. Cardinality(LastingUpTo(e.n)) \in Nat /\ Cardinality(UpTo(e.n)) \in Nat /\ Cap(e.tsz) \in Nat
    BY <1>0, <2>2, <2>3, FS_CardinalityType, CapNat DEF TypeOK
  <2> QED BY <2>3, <2>4, <2>5
<1>2. OmittedDoesNotObey
  BY DEF IInv, OmittedDoesNotObey
<1> QED BY <1>1, <1>2 DEF GroupCappedAcrossCCs

THEOREM Safety == ASSUME Design, Consts PROVE Spec => [](GroupCappedAcrossCCs /\ OmittedDoesNotObey)
<1>1. IInv => GroupCappedAcrossCCs /\ OmittedDoesNotObey
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
