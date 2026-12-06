-------------------------- MODULE DrillRefund_Proofs --------------------------
(***************************************************************************)
(* Proofs for DrillRefund.tla: every drill ended by its salt is refunded,  *)
(* and drills stay within the device cap.                                  *)
(*                                                                         *)
(* TLC checks windows of 1 and 2 ticks and of 2 and 4 ticks, and up to 7  *)
(* cuts. These proofs hold for any windows, caps and number of refunds,    *)
(* any run length and every order of cuts, drills and salts:               *)
(*   FlickerBounded           cuts from others obeyed, drills included, in *)
(*                            any DayW or MonthW ticks are at most the cap *)
(*                            plus RefundMax;                              *)
(*   OneLapsingCut            at most one cut from the Command Center's    *)
(*                            key in any MonthW ticks, other than drills   *)
(*                            its salt ended;                              *)
(*   DrillsNeverCostARealCut  while the drills keep to their schedule, a   *)
(*                            real cut of the Command Center is refused    *)
(*                            only if it would be refused with every drill *)
(*                            its salt ended taken away;                   *)
(*   RefundsBounded           no MonthW ticks, by drill date, ever hold    *)
(*                            more than RefundMax drills taken off the     *)
(*                            device cap.                                  *)
(* A drill's refund on the device cap is dated by the drill's own time,    *)
(* when the device applied its cut, wherever its salt Lift falls, and      *)
(* counted by those dates. These are part 21 of the Sannata bounded-harm   *)
(* theorem, in its model.                                                  *)
(***************************************************************************)
EXTENDS DrillRefund, FiniteSetTheorems, TLAPS

Design == ~OneRefundADay /\ ~RefundAllFromCap /\ ~RefundAtSalt /\ ~CountAtSalt

Consts == /\ DayW \in Nat /\ MonthW \in Nat /\ DayCap \in Nat /\ MonthCap \in Nat
          /\ RefundMax \in Nat /\ Tmax \in Nat /\ MaxCuts \in Nat
          /\ 1 <= DayW /\ DayW <= MonthW

\* The records the device counts on its cap in a window, the refunds in a window, the Command
\* Center's cuts in the 30 days other than salted drills, and the drills in the 30 days up to t.
UseSet(W) == {r \in recs : InWin(r.s, W) /\ r.n \notin CapOffN}
CapWin(W) == {x \in capOff : InWin(x.s, W)}
PlainCC == {r \in Plain : r.k = "cc" /\ InWin(r.s, MonthW)}
DWin(t) == {x \in recs : x.d /\ x.s <= t /\ t < x.s + MonthW}
\* The record numbered n.
Num(n) == CHOOSE q \in recs : q.n = n
\* No MonthW ticks, ending at any time, hold more than RefundMax refunds by their dates.
RefundsFew == \A t \in Int : Cardinality(RefundsIn(t)) <= RefundMax

\* The inductive invariant. Records are numbered in order, a salted number is a drill's, every salted
\* drill is off the lapsing count, a refund is dated with its drill, the refunds in any MonthW ticks
\* are at most RefundMax, the device's counts are within the cap, the drills on schedule are all
\* refunded, and no real cut was refused because of a drill.
IInv == /\ TypeOK
        /\ IsFiniteSet(recs) /\ IsFiniteSet(capOff)
        /\ \A r \in recs : r.n < Cardinality(recs) /\ r.s <= now
        /\ \A r1, r2 \in recs : r1.n = r2.n => r1 = r2
        /\ \A n \in salted : n < Cardinality(recs)
        /\ \A r \in recs : r.n \in salted => r.d
        /\ slotOff = salted
        /\ \A x \in capOff : \E r \in recs : r.n = x.n /\ r.s = x.s /\ x.s <= now
        /\ \A x, y \in capOff : x.n = y.n => x = y
        /\ RefundsFew
        /\ Cardinality(UseSet(DayW)) <= DayCap /\ Cardinality(UseSet(MonthW)) <= MonthCap
        /\ Cardinality(PlainCC) <= 1
        /\ OnSchedule => salted \subseteq CapOffN
        /\ ~bad

-----------------------------------------------------------------------------
\* Counting.

LEMMA AddOne == ASSUME NEW S, NEW T, NEW x, NEW n \in Nat, IsFiniteSet(T), Cardinality(T) < n,
                       S \subseteq T \cup {x}
                PROVE  IsFiniteSet(S) /\ Cardinality(S) <= n
<1>1. IsFiniteSet(T \cup {x}) /\ Cardinality(T \cup {x}) <= Cardinality(T) + 1
  BY FS_AddElement, FS_CardinalityType
<1>2. IsFiniteSet(S) /\ Cardinality(S) <= Cardinality(T \cup {x})
  BY <1>1, FS_Subset
<1>3. Cardinality(T) \in Nat /\ Cardinality(S) \in Nat /\ Cardinality(T \cup {x}) \in Nat
  BY <1>1, <1>2, FS_CardinalityType
<1> QED BY <1>1, <1>2, <1>3

LEMMA Fewer == ASSUME NEW S, NEW T, NEW n \in Nat, IsFiniteSet(T), Cardinality(T) <= n, S \subseteq T
               PROVE  IsFiniteSet(S) /\ Cardinality(S) <= n
  BY FS_Subset, FS_CardinalityType

LEMMA RecSup == ASSUME NEW S, NEW T, S \subseteq T, NEW U, NEW z \in [n : S, s : U] PROVE z \in [n : T, s : U]
  OBVIOUS

LEMMA SchedAt == ASSUME OnSchedule, NEW t \in 0..now PROVE Cardinality(DWin(t)) <= RefundMax
  BY Isa DEF OnSchedule, DWin

LEMMA NumIs == ASSUME NEW q \in recs, \A r1, r2 \in recs : r1.n = r2.n => r1 = r2
               PROVE  Num(q.n) = q
  BY DEF Num

\* The refunded records in a window are no more than the refunds dated in it.
LEMMA RefundedFew == ASSUME Consts, IInv, NEW W \in Nat
                     PROVE  /\ IsFiniteSet({r \in recs : InWin(r.s, W) /\ r.n \in CapOffN})
                            /\ Cardinality({r \in recs : InWin(r.s, W) /\ r.n \in CapOffN})
                                 <= Cardinality(CapWin(W))
<1> DEFINE B == {r \in recs : InWin(r.s, W) /\ r.n \in CapOffN}
           Op(x) == Num(x.n)
<1>1. IsFiniteSet(CapWin(W))
  BY FS_Subset DEF IInv, CapWin
<1>2. B \subseteq {Op(x) : x \in CapWin(W)}
  <2>1. SUFFICES ASSUME NEW q \in B PROVE \E x \in CapWin(W) : q = Op(x)
    OBVIOUS
  <2>2. PICK x \in capOff : x.n = q.n
    BY <2>1 DEF CapOffN
  <2>3. PICK r \in recs : r.n = x.n /\ r.s = x.s /\ x.s <= now
    BY DEF IInv
  <2>4. r = q /\ Num(q.n) = q
    BY <2>1, <2>2, <2>3, NumIs DEF IInv
  <2>5. r.s \in Int /\ x.s \in Int /\ now \in Int
    BY <2>2, <2>3 DEF IInv, TypeOK, Rec
  <2>6. x \in CapWin(W)
    BY <2>1, <2>2, <2>3, <2>4, <2>5 DEF CapWin, InWin
  <2> QED BY <2>2, <2>4, <2>6
<1>3. IsFiniteSet({Op(x) : x \in CapWin(W)}) /\ Cardinality({Op(x) : x \in CapWin(W)}) <= Cardinality(CapWin(W))
  BY <1>1, FS_Image
<1>4. IsFiniteSet(B) /\ Cardinality(B) <= Cardinality({Op(x) : x \in CapWin(W)})
  BY <1>2, <1>3, FS_Subset
<1>5. Cardinality(B) \in Nat /\ Cardinality({Op(x) : x \in CapWin(W)}) \in Nat /\ Cardinality(CapWin(W)) \in Nat
  BY <1>1, <1>3, <1>4, FS_CardinalityType
<1> QED BY <1>3, <1>4, <1>5

\* Likewise, by the drills' dates: the refunded records dated in the MonthW ticks ending at t are no
\* more than the refunds dated in them.
LEMMA RefundedFewAt == ASSUME Consts, IInv, NEW t \in Int
                       PROVE  /\ IsFiniteSet({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)})
                              /\ Cardinality({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)})
                                   <= Cardinality(RefundsIn(t))
<1> DEFINE B == {r \in recs : r.n \in CapOffN /\ Holds(t, r.s)}
           Op(x) == Num(x.n)
<1>1. IsFiniteSet(RefundsIn(t))
  BY FS_Subset DEF IInv, RefundsIn
<1>2. B \subseteq {Op(x) : x \in RefundsIn(t)}
  <2>1. SUFFICES ASSUME NEW q \in B PROVE \E x \in RefundsIn(t) : q = Op(x)
    OBVIOUS
  <2>2. PICK x \in capOff : x.n = q.n
    BY <2>1 DEF CapOffN
  <2>3. PICK r \in recs : r.n = x.n /\ r.s = x.s /\ x.s <= now
    BY DEF IInv
  <2>4. r = q /\ Num(q.n) = q
    BY <2>1, <2>2, <2>3, NumIs DEF IInv
  <2>5. x \in RefundsIn(t)
    BY <2>1, <2>2, <2>3, <2>4 DEF RefundsIn
  <2> QED BY <2>2, <2>4, <2>5
<1>3. IsFiniteSet({Op(x) : x \in RefundsIn(t)}) /\ Cardinality({Op(x) : x \in RefundsIn(t)}) <= Cardinality(RefundsIn(t))
  BY <1>1, FS_Image
<1>4. IsFiniteSet(B) /\ Cardinality(B) <= Cardinality({Op(x) : x \in RefundsIn(t)})
  BY <1>2, <1>3, FS_Subset
<1>5. Cardinality(B) \in Nat /\ Cardinality({Op(x) : x \in RefundsIn(t)}) \in Nat /\ Cardinality(RefundsIn(t)) \in Nat
  BY <1>1, <1>3, <1>4, FS_CardinalityType
<1> QED BY <1>3, <1>4, <1>5

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. IsFiniteSet({}) /\ Cardinality({}) = 0
  BY FS_EmptySet
<1>2. UseSet(DayW) = {} /\ UseSet(MonthW) = {} /\ PlainCC = {}
  BY DEF Init, UseSet, PlainCC, Plain
<1>3. RefundsFew
  <2>1. SUFFICES ASSUME NEW t \in Int PROVE Cardinality(RefundsIn(t)) <= RefundMax
    BY DEF RefundsFew
  <2>2. RefundsIn(t) = {}
    BY DEF Init, RefundsIn
  <2> QED BY <1>1, <2>2 DEF Consts
<1> QED BY <1>1, <1>2, <1>3 DEF Consts, Init, IInv, TypeOK

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. /\ TypeOK /\ IsFiniteSet(recs) /\ IsFiniteSet(capOff)
      /\ \A r \in recs : r.n < Cardinality(recs) /\ r.s <= now
      /\ \A r1, r2 \in recs : r1.n = r2.n => r1 = r2
      /\ \A n \in salted : n < Cardinality(recs)
      /\ \A r \in recs : r.n \in salted => r.d
      /\ slotOff = salted
      /\ \A x \in capOff : \E r \in recs : r.n = x.n /\ r.s = x.s /\ x.s <= now
      /\ \A x, y \in capOff : x.n = y.n => x = y
      /\ RefundsFew
      /\ Cardinality(UseSet(DayW)) <= DayCap /\ Cardinality(UseSet(MonthW)) <= MonthCap
      /\ Cardinality(PlainCC) <= 1
      /\ OnSchedule => salted \subseteq CapOffN
      /\ ~bad
  BY DEF IInv
<1>a. Cardinality(recs) \in Nat
  BY <1>0, FS_CardinalityType
<1>b. \A r \in recs : r.n \in Nat /\ r.s \in Nat /\ r.k \in Keys /\ r.d \in BOOLEAN
  BY <1>0 DEF TypeOK, Rec
<1>c. now \in Nat /\ \A x \in capOff : x.n \in salted /\ x.s \in Nat
  BY <1>0 DEF TypeOK
\* Time passes: every window keeps only records it held.
<1>1. CASE Tick
  <2>1. now < Tmax /\ now' = now + 1 /\ UNCHANGED <<recs, salted, slotOff, capOff, bad>>
    BY <1>1 DEF Tick
  <2>2. \A s \in Nat, W \in Nat : s <= now => (InWin(s, W)' => InWin(s, W))
    BY <2>1, <1>c DEF InWin
  <2>3. UseSet(DayW)' \subseteq UseSet(DayW) /\ UseSet(MonthW)' \subseteq UseSet(MonthW)
    BY <1>0, <1>b, <2>1, <2>2 DEF UseSet, CapOffN
  \* The refunds keep their dates: every MonthW ticks hold the same refunds.
  <2>4. RefundsFew'
    BY <1>0, <2>1 DEF RefundsFew, RefundsIn
  <2>5. PlainCC' \subseteq PlainCC
    BY <1>0, <1>b, <2>1, <2>2 DEF PlainCC, Plain
  <2>6. /\ Cardinality(UseSet(DayW)') <= DayCap /\ Cardinality(UseSet(MonthW)') <= MonthCap
        /\ Cardinality(PlainCC') <= 1
    <3>1. IsFiniteSet(UseSet(DayW)) /\ IsFiniteSet(UseSet(MonthW)) /\ IsFiniteSet(PlainCC)
      BY <1>0, FS_Subset DEF UseSet, PlainCC, Plain
    <3> QED BY <1>0, <2>3, <2>5, <3>1, Fewer
  \* The schedule kept up to now' was kept up to now: the same drills, fewer windows.
  <2>7. OnSchedule' => OnSchedule
    <3>1. SUFFICES ASSUME OnSchedule', NEW t \in 0..now PROVE Cardinality(DWin(t)) <= RefundMax
      BY DEF OnSchedule, DWin
    <3>2. t \in 0..now'
      BY <2>1, <1>c
    <3>3. Cardinality(DWin(t)') <= RefundMax
      BY <3>1, <3>2, Isa DEF OnSchedule, DWin
    <3>4. DWin(t)' = DWin(t)
      BY <2>1 DEF DWin
    <3> QED BY <3>3, <3>4
  <2>8. /\ TypeOK'
        /\ \A r \in recs' : r.n < Cardinality(recs') /\ r.s <= now'
        /\ \A x \in capOff' : \E r \in recs' : r.n = x.n /\ r.s = x.s /\ x.s <= now'
    <3>1. TypeOK'
      BY <1>0, <2>1 DEF TypeOK
    <3>2. \A r \in recs' : r.n < Cardinality(recs') /\ r.s <= now'
      BY <1>0, <1>b, <1>c, <2>1
    <3>3. ASSUME NEW x \in capOff'
          PROVE \E r \in recs' : r.n = x.n /\ r.s = x.s /\ x.s <= now'
      BY <1>0, <1>c, <2>1
    <3> QED BY <3>1, <3>2, <3>3
  <2>9. /\ IsFiniteSet(recs') /\ IsFiniteSet(capOff') /\ CapOffN' = CapOffN
        /\ \A r1, r2 \in recs' : r1.n = r2.n => r1 = r2
        /\ \A n \in salted' : n < Cardinality(recs')
        /\ \A r \in recs' : r.n \in salted' => r.d
        /\ slotOff' = salted'
        /\ \A x, y \in capOff' : x.n = y.n => x = y
        /\ OnSchedule' => salted' \subseteq CapOffN'
        /\ ~bad'
    BY <1>0, <2>1, <2>7 DEF CapOffN
  <2> QED BY <2>4, <2>6, <2>8, <2>9 DEF IInv
\* A cut reaches the device.
<1>2. ASSUME NEW k \in Keys, NEW d \in BOOLEAN, Cut(k, d) PROVE IInv'
  <2>0. /\ (d => k = "cc") /\ Cardinality(recs) < MaxCuts
        /\ UNCHANGED <<now, salted, slotOff, capOff>>
    BY <1>2 DEF Cut
  <2>1. CASE CapOK /\ (k = "cc" => SlotOK)
    <3> DEFINE y == [n |-> Cardinality(recs), k |-> k, s |-> now, d |-> d]
    <3>1. recs' = recs \cup {y} /\ UNCHANGED bad
      BY <1>2, <2>1 DEF Cut
    <3>2. y \notin recs /\ y \in Rec /\ y.n \notin salted /\ y.n \notin CapOffN
      <4>1. y \notin recs
        BY <1>0, <1>a, <1>b
      <4>2. y \in Rec
        BY <1>0, <1>a, <2>0 DEF TypeOK, Rec
      <4>3. y.n \notin salted
        BY <1>0, <1>a DEF TypeOK
      <4>4. y.n \notin CapOffN
        BY <1>c, <4>3 DEF CapOffN
      <4> QED BY <4>1, <4>2, <4>3, <4>4
    <3>3. IsFiniteSet(recs') /\ Cardinality(recs') = Cardinality(recs) + 1
      BY <1>0, <3>1, <3>2, FS_AddElement
    <3>4. CapOffN' = CapOffN /\ Plain' = Plain \cup {y}
      BY <2>0, <3>1, <3>2 DEF CapOffN, Plain
    <3>5. Cardinality(UseSet(DayW)') <= DayCap /\ Cardinality(UseSet(MonthW)') <= MonthCap
      <4>1. UseSet(DayW)' \subseteq UseSet(DayW) \cup {y} /\ UseSet(MonthW)' \subseteq UseSet(MonthW) \cup {y}
        BY <2>0, <3>1, <3>4 DEF UseSet, InWin
      <4>2. Cardinality(UseSet(DayW)) < DayCap /\ Cardinality(UseSet(MonthW)) < MonthCap
        BY <2>1 DEF CapOK, CapUse, UseSet
      <4>3. IsFiniteSet(UseSet(DayW)) /\ IsFiniteSet(UseSet(MonthW))
        BY <1>0, FS_Subset DEF UseSet
      <4> QED BY <4>1, <4>2, <4>3, AddOne
    <3>6. RefundsFew'
      BY <1>0, <2>0 DEF RefundsFew, RefundsIn
    \* The lapsing count: a cut from the cc key passed SlotOK, so every cc record in the 30 days was
    \* a salted drill, and the new record is the only one counted.
    <3>7. Cardinality(PlainCC') <= 1
      <4>1. CASE k = "cc"
        <5>1. PlainCC = {}
          <6>1. SUFFICES ASSUME NEW r \in PlainCC PROVE FALSE
            OBVIOUS
          <6>2. r \in recs /\ r.k = "cc" /\ InWin(r.s, MonthW) /\ ~(r.d /\ r.n \in salted)
            BY <6>1 DEF PlainCC, Plain
          <6>3. r.n \in slotOff
            BY <2>1, <4>1, <6>2 DEF SlotOK
          <6> QED BY <1>0, <6>2, <6>3
        <5>2. PlainCC' \subseteq PlainCC \cup {y}
          BY <2>0, <3>1, <3>4 DEF PlainCC, InWin
        <5>3. IsFiniteSet({}) /\ Cardinality({}) < 1
          BY FS_EmptySet
        <5>4. 1 \in Nat
          OBVIOUS
        <5> QED BY <5>1, <5>2, <5>3, <5>4, AddOne
      <4>2. CASE k # "cc"
        <5>1. PlainCC' \subseteq PlainCC
          BY <2>0, <3>1, <3>4, <4>2 DEF PlainCC, InWin
        <5>2. IsFiniteSet(PlainCC)
          BY <1>0, FS_Subset DEF PlainCC, Plain
        <5>3. 1 \in Nat
          OBVIOUS
        <5> QED BY <1>0, <5>1, <5>2, <5>3, Fewer
      <4> QED BY <4>1, <4>2
    \* A schedule kept now was kept before: each window of MonthW ticks only gained records.
    <3>8. OnSchedule' => OnSchedule
      <4>1. SUFFICES ASSUME OnSchedule', NEW t \in 0..now
                     PROVE Cardinality(DWin(t)) <= RefundMax
        BY DEF OnSchedule, DWin
      <4>2. Cardinality(DWin(t)') <= RefundMax /\ IsFiniteSet(DWin(t)')
        <5>1. t \in 0..now'
          BY <2>0
        <5>2. Cardinality(DWin(t)') <= RefundMax
          BY <4>1, <5>1, Isa DEF OnSchedule, DWin
        <5> QED BY <3>3, <5>2, FS_Subset DEF DWin
      <4>3. DWin(t) \subseteq DWin(t)'
        BY <3>1 DEF DWin
      <4> QED BY <4>2, <4>3, Fewer
    <3>9. TypeOK'
      BY <1>0, <2>0, <3>1, <3>2 DEF TypeOK
    <3>10. \A r \in recs' : r.n < Cardinality(recs') /\ r.s <= now'
      BY <1>0, <1>a, <1>b, <1>c, <2>0, <3>1, <3>3
    <3>11. \A r1, r2 \in recs' : r1.n = r2.n => r1 = r2
      BY <1>0, <3>1
    <3>12. /\ \A n \in salted' : n < Cardinality(recs')
           /\ \A r \in recs' : r.n \in salted' => r.d
      BY <1>0, <1>a, <1>b, <2>0, <3>1, <3>2, <3>3 DEF TypeOK
    <3>13. \A x \in capOff' : \E r \in recs' : r.n = x.n /\ r.s = x.s /\ x.s <= now'
      BY <1>0, <2>0, <3>1
    <3>14. /\ IsFiniteSet(capOff') /\ slotOff' = salted'
           /\ \A x, z \in capOff' : x.n = z.n => x = z
           /\ RefundsFew'
           /\ OnSchedule' => salted' \subseteq CapOffN'
           /\ ~bad'
      BY <1>0, <2>0, <3>1, <3>4, <3>6, <3>8
    <3> QED BY <3>3, <3>5, <3>7, <3>9, <3>10, <3>11, <3>12, <3>13, <3>14 DEF IInv
  <2>2. CASE ~(CapOK /\ (k = "cc" => SlotOK))
    <3>1. bad' = (bad \/ (k = "cc" /\ ~d /\ PlainOK(k) /\ OnSchedule)) /\ UNCHANGED recs
      BY <1>2, <2>2 DEF Cut
    \* With the drills on schedule every salted drill is refunded, so the device's counts are the
    \* counts without the salted drills: a real cut that passes those passes.
    <3>2. ~(k = "cc" /\ PlainOK(k) /\ OnSchedule)
      <4>1. SUFFICES ASSUME k = "cc", PlainOK(k), OnSchedule PROVE FALSE
        OBVIOUS
      <4>2. CapOffN = salted
        BY <1>0, <1>c, <4>1 DEF CapOffN
      <4>3. \A W : UseSet(W) = {r \in Plain : InWin(r.s, W)}
        BY <1>0, <4>2 DEF UseSet, Plain
      <4>4. CapOK
        BY <4>1, <4>3 DEF PlainOK, CapOK, CapUse, UseSet
      <4>5. SlotOK
        BY <1>0, <4>1 DEF PlainOK, SlotOK, Plain
      <4> QED BY <2>2, <4>4, <4>5
    <3>3. /\ UseSet(DayW)' = UseSet(DayW) /\ UseSet(MonthW)' = UseSet(MonthW)
          /\ PlainCC' = PlainCC /\ OnSchedule' = OnSchedule
      BY <2>0, <3>1 DEF UseSet, PlainCC, Plain, CapOffN, OnSchedule, InWin
    <3>4. TypeOK' /\ ~bad'
      BY <1>0, <2>0, <3>1, <3>2 DEF TypeOK
    <3>5. /\ IsFiniteSet(recs') /\ IsFiniteSet(capOff')
          /\ \A r \in recs' : r.n < Cardinality(recs') /\ r.s <= now'
          /\ \A r1, r2 \in recs' : r1.n = r2.n => r1 = r2
          /\ \A n \in salted' : n < Cardinality(recs')
          /\ \A r \in recs' : r.n \in salted' => r.d
          /\ slotOff' = salted'
          /\ \A x \in capOff' : \E r \in recs' : r.n = x.n /\ r.s = x.s /\ x.s <= now'
          /\ \A x, z \in capOff' : x.n = z.n => x = z
          /\ RefundsFew'
          /\ Cardinality(UseSet(DayW)') <= DayCap /\ Cardinality(UseSet(MonthW)') <= MonthCap
          /\ Cardinality(PlainCC') <= 1
          /\ OnSchedule' => salted' \subseteq CapOffN'
      <4>1. CapOffN' = CapOffN
        BY <2>0 DEF CapOffN
      <4>2. RefundsFew'
        BY <1>0, <2>0 DEF RefundsFew, RefundsIn
      <4> QED BY <1>0, <2>0, <3>1, <3>3, <4>1, <4>2
    <3> QED BY <3>4, <3>5 DEF IInv
  <2> QED BY <2>1, <2>2
\* A drill's salt ends it.
<1>3. ASSUME NEW r \in recs, Salt(r) PROVE IInv'
  <2>0. /\ r.d /\ r.n \notin salted /\ now - r.s < DayW
        /\ salted' = salted \cup {r.n} /\ slotOff' = slotOff \cup {r.n}
        /\ capOff' = IF RefundOK(r.s) THEN capOff \cup {[n |-> r.n, s |-> r.s]} ELSE capOff
        /\ UNCHANGED <<now, recs, bad>>
    BY <1>3 DEF Salt
  <2>1. r.n \in Nat /\ r.s \in Nat /\ r.s <= now /\ r.n < Cardinality(recs)
    BY <1>0, <1>b
  <2>2. Plain' \subseteq Plain /\ CapOffN \subseteq CapOffN'
    BY <2>0 DEF Plain, CapOffN
  <2>3. UseSet(DayW)' \subseteq UseSet(DayW) /\ UseSet(MonthW)' \subseteq UseSet(MonthW)
    BY <2>0, <2>2 DEF UseSet, InWin
  <2>4. PlainCC' \subseteq PlainCC
    BY <2>0, <2>2 DEF PlainCC, InWin
  <2>5. /\ Cardinality(UseSet(DayW)') <= DayCap /\ Cardinality(UseSet(MonthW)') <= MonthCap
        /\ Cardinality(PlainCC') <= 1
    <3>1. IsFiniteSet(UseSet(DayW)) /\ IsFiniteSet(UseSet(MonthW)) /\ IsFiniteSet(PlainCC)
      BY <1>0, FS_Subset DEF UseSet, PlainCC, Plain
    <3>2. Cardinality(UseSet(DayW)') <= DayCap
      <4>1. Cardinality(UseSet(DayW)) <= DayCap /\ DayCap \in Nat
        BY <1>0
      <4> QED BY <2>3, <3>1, <4>1, Fewer
    <3>3. Cardinality(UseSet(MonthW)') <= MonthCap
      <4>1. Cardinality(UseSet(MonthW)) <= MonthCap /\ MonthCap \in Nat
        BY <1>0
      <4> QED BY <2>3, <3>1, <4>1, Fewer
    <3>4. Cardinality(PlainCC') <= 1
      <4>1. Cardinality(PlainCC) <= 1 /\ 1 \in Nat
        BY <1>0
      <4> QED BY <2>4, <3>1, <4>1, Fewer
    <3> QED BY <3>2, <3>3, <3>4
  <2>6. \A n \in salted' : n < Cardinality(recs')
    BY <1>0, <2>0, <2>1
  <2>7. \A q \in recs' : q.n \in salted' => q.d
    BY <1>0, <2>0
  <2>8. OnSchedule' = OnSchedule /\ ~bad'
    BY <1>0, <2>0 DEF OnSchedule
  \* The refunds in any MonthW ticks before this one.
  <2>a. ASSUME NEW t \in Int PROVE IsFiniteSet(RefundsIn(t)) /\ Cardinality(RefundsIn(t)) <= RefundMax
    <3>1. IsFiniteSet(RefundsIn(t))
      BY <1>0, FS_Subset DEF RefundsIn
    <3>2. Cardinality(RefundsIn(t)) <= RefundMax
      BY <1>0 DEF RefundsFew
    <3> QED BY <3>1, <3>2
  \* A refund: no MonthW ticks that hold the drill's date held RefundMax refunds, so each now holds at
  \* most RefundMax; the other MonthW ticks hold the same refunds as before.
  <2>9. CASE RefundOK(r.s)
    <3> DEFINE x == [n |-> r.n, s |-> r.s]
    <3>1. capOff' = capOff \cup {x}
      BY <2>0, <2>9
    <3>2. x \notin capOff
      BY <1>c, <2>0
    <3>3. IsFiniteSet(capOff')
      BY <1>0, <3>1, FS_AddElement
    <3>4. RefundsFew'
      <4>1. SUFFICES ASSUME NEW t \in Int PROVE Cardinality(RefundsIn(t)') <= RefundMax
        BY DEF RefundsFew
      <4>2. IsFiniteSet(RefundsIn(t)) /\ Cardinality(RefundsIn(t)) <= RefundMax
        BY <2>a
      <4>3. CASE Holds(t, r.s)
        <5>1. t \in r.s..(r.s + MonthW - 1)
          BY <2>1, <4>3 DEF Holds, Consts
        <5>2. Cardinality(RefundsIn(t)) < RefundMax
          BY <2>9, <5>1 DEF RefundOK
        <5>3. RefundsIn(t)' \subseteq RefundsIn(t) \cup {x}
          BY <3>1 DEF RefundsIn
        <5>4. RefundMax \in Nat
          BY DEF Consts
        <5> QED BY <4>2, <5>2, <5>3, <5>4, AddOne
      <4>4. CASE ~Holds(t, r.s)
        <5>1. RefundsIn(t)' = RefundsIn(t)
          BY <3>1, <4>4 DEF RefundsIn
        <5> QED BY <4>2, <5>1
      <4> QED BY <4>3, <4>4
    <3>5. TypeOK'
      <4>1. now' \in 0..Tmax /\ recs' \subseteq Rec /\ bad' \in BOOLEAN
        BY <1>0, <2>0 DEF TypeOK
      <4>2. salted' \subseteq 0..MaxCuts /\ slotOff' \subseteq salted' /\ salted \subseteq salted'
        BY <1>0, <2>0 DEF TypeOK, Rec
      <4>3. \A z \in capOff : z \in [n : salted', s : 0..Tmax]
        BY <1>0, <4>2, RecSup DEF TypeOK
      <4>4. x \in [n : salted', s : 0..Tmax]
        BY <1>0, <2>0, <2>1 DEF TypeOK, Rec
      <4>5. capOff' \subseteq [n : salted', s : 0..Tmax]
        BY <3>1, <4>3, <4>4
      <4> QED BY <4>1, <4>2, <4>5, Auto DEF TypeOK
    <3>6. \A z \in capOff' : \E q \in recs' : q.n = z.n /\ q.s = z.s /\ z.s <= now'
      BY <1>0, <1>c, <2>0, <2>1, <3>1
    <3>7. \A y, z \in capOff' : y.n = z.n => y = z
      BY <1>0, <1>c, <2>0, <3>1
    <3>8. OnSchedule' => salted' \subseteq CapOffN'
      BY <1>0, <2>0, <2>8, <3>1 DEF CapOffN
    <3> QED BY <1>0, <2>0, <2>5, <2>6, <2>7, <2>8, <3>3, <3>4, <3>5, <3>6, <3>7, <3>8 DEF IInv
  \* No refund on the cap: some MonthW ticks ending at t hold the drill's date and RefundMax refunds.
  \* Each refund is dated with its drill, by now; so the MonthW ticks ending at u, the earlier of t and
  \* now, hold those refunds' drills and this drill: more than RefundMax drills, off schedule.
  <2>10. CASE ~RefundOK(r.s)
    <3>1. capOff' = capOff
      BY <2>0, <2>10
    <3>2. ~OnSchedule
      <4>1. SUFFICES ASSUME OnSchedule PROVE FALSE
        OBVIOUS
      <4>2. PICK t \in r.s..(r.s + MonthW - 1) : ~(Cardinality(RefundsIn(t)) < RefundMax)
        BY <2>10 DEF RefundOK
      <4> DEFINE u == IF t <= now THEN t ELSE now
                 Op(q) == [n |-> q.n, s |-> q.s]
                 D == DWin(u)
      <4>3. /\ t \in Int /\ u \in Int /\ u \in 0..now /\ r.s <= u /\ u < r.s + MonthW /\ u <= t
            /\ (t <= now => u = t) /\ (~(t <= now) => u = now)
        <5>1. /\ r.s \in Nat /\ now \in Nat /\ MonthW \in Nat /\ r.s <= now
              /\ t \in Int /\ r.s <= t /\ t <= r.s + MonthW - 1
          BY <2>1, <1>c, <4>2 DEF Consts
        <5>2. (t <= now => u = t) /\ (~(t <= now) => u = now)
          OBVIOUS
        <5> QED BY <5>1, <5>2
      <4>4. RefundsIn(t) \subseteq RefundsIn(u)
        <5>1. SUFFICES ASSUME NEW z \in RefundsIn(t) PROVE z \in RefundsIn(u)
          OBVIOUS
        <5>2. z \in capOff /\ Holds(t, z.s)
          BY <5>1 DEF RefundsIn
        <5>3. z.s \in Nat /\ z.s <= now
          <6>1. z.s \in Nat
            BY <5>2, <1>c
          <6>2. PICK q \in recs : q.n = z.n /\ q.s = z.s /\ z.s <= now
            BY <5>2, <1>0
          <6> QED BY <6>1, <6>2
        <5>4. /\ t - MonthW < z.s /\ z.s <= t /\ MonthW \in Nat
          BY <5>2 DEF Holds, Consts
        <5>5. u - MonthW < z.s /\ z.s <= u
          BY <4>3, <5>3, <5>4, <1>c
        <5>6. Holds(u, z.s)
          BY <5>5 DEF Holds
        <5> QED BY <5>2, <5>6 DEF RefundsIn
      <4>5. RefundsIn(u) \subseteq {Op(q) : q \in D \ {r}}
        <5>1. SUFFICES ASSUME NEW z \in RefundsIn(u) PROVE \E q \in D \ {r} : z = Op(q)
          OBVIOUS
        <5>2. z \in capOff /\ Holds(u, z.s) /\ z \in [n : salted, s : 0..Tmax]
          BY <1>0 DEF RefundsIn, TypeOK
        <5>3. PICK q \in recs : q.n = z.n /\ q.s = z.s /\ z.s <= now
          BY <1>0, <5>2
        <5>4. q.d /\ q # r /\ q.s \in Nat /\ z.s \in Nat
          BY <1>0, <1>b, <5>2, <5>3, <2>0
        <5>5a. /\ u \in Int /\ MonthW \in Nat /\ q.s \in Nat
               /\ u - MonthW < q.s /\ q.s <= u
          BY <4>3, <5>2, <5>3, <5>4 DEF Holds, Consts
        <5>5b. q.s <= u /\ u < q.s + MonthW
          BY <5>5a
        <5>5. q \in D
          BY <5>3, <5>4, <5>5b DEF DWin
        <5>6. z = Op(q)
          BY <5>2, <5>3
        <5> QED BY <5>4, <5>5, <5>6
      <4>6. IsFiniteSet(D) /\ IsFiniteSet(D \ {r})
        BY <1>0, FS_Subset DEF DWin
      <4>7. Cardinality(RefundsIn(u)) <= Cardinality(D \ {r}) /\ Cardinality(RefundsIn(u)) \in Nat
        <5>1. IsFiniteSet({Op(q) : q \in D \ {r}})
              /\ Cardinality({Op(q) : q \in D \ {r}}) <= Cardinality(D \ {r})
          BY <4>6, FS_Image
        <5>2. IsFiniteSet(RefundsIn(u))
              /\ Cardinality(RefundsIn(u)) <= Cardinality({Op(q) : q \in D \ {r}})
          BY <4>5, <5>1, FS_Subset
        <5>3. /\ Cardinality(RefundsIn(u)) \in Nat
              /\ Cardinality({Op(q) : q \in D \ {r}}) \in Nat
              /\ Cardinality(D \ {r}) \in Nat
          BY <4>6, <5>1, <5>2, FS_CardinalityType
        <5> QED BY <5>1, <5>2, <5>3
      <4>8. r \in D
        BY <2>0, <2>1, <4>3 DEF DWin
      <4>9. Cardinality(D \ {r}) = Cardinality(D) - 1 /\ Cardinality(D) \in Nat
        BY <4>6, <4>8, FS_RemoveElement, FS_CardinalityType
      <4>10. Cardinality(D) <= RefundMax
        BY <4>1, <4>3, SchedAt
      <4>11. Cardinality(RefundsIn(t)) <= Cardinality(RefundsIn(u)) /\ Cardinality(RefundsIn(t)) \in Nat
        <5>1. IsFiniteSet(RefundsIn(u))
          BY <1>0, FS_Subset DEF RefundsIn
        <5>2. IsFiniteSet(RefundsIn(t)) /\ Cardinality(RefundsIn(t)) <= Cardinality(RefundsIn(u))
          BY <4>4, <5>1, FS_Subset
        <5> QED BY <5>2, FS_CardinalityType
      <4>12. RefundMax \in Nat
        BY DEF Consts
      <4> QED BY <4>2, <4>7, <4>9, <4>10, <4>11, <4>12
    <3>3. TypeOK'
      <4>1. now' \in 0..Tmax /\ recs' \subseteq Rec /\ bad' \in BOOLEAN
        BY <1>0, <2>0 DEF TypeOK
      <4>2. salted' \subseteq 0..MaxCuts /\ slotOff' \subseteq salted' /\ salted \subseteq salted'
        BY <1>0, <2>0 DEF TypeOK, Rec
      <4>3. \A z \in capOff : z \in [n : salted', s : 0..Tmax]
        BY <1>0, <4>2, RecSup DEF TypeOK
      <4>5. capOff' \subseteq [n : salted', s : 0..Tmax]
        BY <3>1, <4>3
      <4> QED BY <4>1, <4>2, <4>5, Auto DEF TypeOK
    <3>4. RefundsFew'
      BY <1>0, <3>1 DEF RefundsFew, RefundsIn
    <3>5. OnSchedule' => salted' \subseteq CapOffN'
      BY <2>8, <3>2
    <3> QED BY <1>0, <2>0, <2>5, <2>6, <2>7, <2>8, <3>1, <3>3, <3>4, <3>5 DEF IInv
  <2> QED BY <2>9, <2>10
<1>4. CASE UNCHANGED vars
  <2>1. /\ now' = now /\ recs' = recs /\ salted' = salted /\ slotOff' = slotOff
        /\ capOff' = capOff /\ bad' = bad
    BY <1>4 DEF vars
  <2>2. /\ UseSet(DayW)' = UseSet(DayW) /\ UseSet(MonthW)' = UseSet(MonthW)
        /\ PlainCC' = PlainCC
        /\ OnSchedule' = OnSchedule /\ CapOffN' = CapOffN
    BY <2>1 DEF UseSet, PlainCC, Plain, CapOffN, OnSchedule, InWin
  <2>3. TypeOK'
    BY <1>0, <2>1 DEF TypeOK
  <2>4. RefundsFew'
    BY <1>0, <2>1 DEF RefundsFew, RefundsIn
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4 DEF IInv
<1> QED BY <1>1, <1>2, <1>3, <1>4 DEF Next

-----------------------------------------------------------------------------

LEMMA Flicker == ASSUME Consts, IInv PROVE FlickerBounded
<1>1. ASSUME NEW W \in {DayW, MonthW}, NEW C \in Nat, Cardinality(UseSet(W)) <= C
      PROVE Cardinality({r \in recs : InWin(r.s, W)}) <= C + RefundMax
  <2> DEFINE A == UseSet(W)
             B == {r \in recs : InWin(r.s, W) /\ r.n \in CapOffN}
  <2>1. {r \in recs : InWin(r.s, W)} = A \cup B
    BY DEF UseSet
  <2>0. W \in Nat
    BY DEF Consts
  <2>2. IsFiniteSet(A) /\ IsFiniteSet(B) /\ Cardinality(B) <= Cardinality(CapWin(W))
    <3>1. IsFiniteSet(A)
      <4>1. A \subseteq recs /\ IsFiniteSet(recs)
        BY DEF UseSet, IInv
      <4> QED BY <4>1, FS_Subset
    <3>2. IsFiniteSet(B) /\ Cardinality(B) <= Cardinality(CapWin(W))
      BY <2>0, RefundedFew
    <3> QED BY <3>1, <3>2
  <2>3. CapWin(W) \subseteq CapWin(MonthW) /\ IsFiniteSet(CapWin(MonthW))
    BY FS_Subset DEF CapWin, InWin, Consts, IInv, TypeOK
  \* The refunds in the MonthW ticks ending now.
  <2>3a. Cardinality(CapWin(MonthW)) <= RefundMax
    <3>1. now \in Int
      BY DEF IInv, TypeOK, Consts
    <3>2. CapWin(MonthW) = RefundsIn(now)
      BY DEF CapWin, RefundsIn, InWin, Holds
    <3>3. Cardinality(RefundsIn(now)) <= RefundMax
      BY <3>1 DEF IInv, RefundsFew
    <3> QED BY <3>2, <3>3
  <2>4. Cardinality(CapWin(W)) <= RefundMax
    BY <2>3, <2>3a, Fewer DEF Consts
  <2>5. Cardinality(A \cup B) <= Cardinality(A) + Cardinality(B)
        /\ Cardinality(A) \in Nat /\ Cardinality(B) \in Nat /\ Cardinality(A \cap B) \in Nat
    BY <2>2, FS_Union, FS_Intersection, FS_CardinalityType
  <2>6. Cardinality(CapWin(W)) \in Nat
    BY <2>3, FS_Subset, FS_CardinalityType
  <2>7. Cardinality(A) <= C /\ RefundMax \in Nat
    BY <1>1 DEF Consts
  <2>8. Cardinality({r \in recs : InWin(r.s, W)}) = Cardinality(A \cup B)
    BY <2>1
  <2>9. IsFiniteSet(A \cup B) /\ Cardinality(A \cup B) \in Nat
    BY <2>2, FS_Union, FS_CardinalityType
  <2>10. Cardinality(A) + Cardinality(B) <= C + RefundMax
    BY <2>2, <2>4, <2>5, <2>6, <2>7
  <2> QED BY <2>5, <2>7, <2>8, <2>9, <2>10 DEF Consts
<1>2. Cardinality({r \in recs : InWin(r.s, DayW)}) <= DayCap + RefundMax
  <2>1. Cardinality(UseSet(DayW)) <= DayCap /\ DayCap \in Nat /\ DayW \in {DayW, MonthW}
    BY DEF IInv, Consts
  <2> QED BY <1>1, <2>1
<1>3. Cardinality({r \in recs : InWin(r.s, MonthW)}) <= MonthCap + RefundMax
  <2>1. Cardinality(UseSet(MonthW)) <= MonthCap /\ MonthCap \in Nat /\ MonthW \in {DayW, MonthW}
    BY DEF IInv, Consts
  <2> QED BY <1>1, <2>1
<1> QED BY <1>2, <1>3 DEF FlickerBounded

LEMMA OneLapsing == ASSUME IInv PROVE OneLapsingCut
  BY DEF IInv, OneLapsingCut, PlainCC

\* No MonthW ticks, by drill date, hold more than RefundMax drills taken off the cap.
LEMMA Bounded == ASSUME Consts, IInv PROVE RefundsBounded
<1>1. SUFFICES ASSUME NEW t \in 0..(Tmax + MonthW)
               PROVE Cardinality({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)}) <= RefundMax
  BY DEF RefundsBounded
<1>2. t \in Int
  BY DEF Consts
<1>3. /\ IsFiniteSet({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)})
      /\ Cardinality({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)}) <= Cardinality(RefundsIn(t))
  BY <1>2, RefundedFewAt
<1>4. Cardinality(RefundsIn(t)) <= RefundMax
  BY <1>2 DEF IInv, RefundsFew
<1>5. /\ Cardinality({r \in recs : r.n \in CapOffN /\ Holds(t, r.s)}) \in Nat
      /\ Cardinality(RefundsIn(t)) \in Nat /\ RefundMax \in Nat
  <2>1. IsFiniteSet(RefundsIn(t))
    BY FS_Subset DEF IInv, RefundsIn
  <2> QED BY <1>3, <2>1, FS_CardinalityType DEF Consts
<1> QED BY <1>3, <1>4, <1>5

\* DrillsNeverCostARealCut, FlickerBounded, OneLapsingCut and RefundsBounded, for any windows.
THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](DrillsNeverCostARealCut /\ FlickerBounded /\ OneLapsingCut /\ RefundsBounded)
<1>1. IInv => DrillsNeverCostARealCut /\ FlickerBounded /\ OneLapsingCut /\ RefundsBounded
  BY Flicker, OneLapsing, Bounded DEF IInv, DrillsNeverCostARealCut
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
