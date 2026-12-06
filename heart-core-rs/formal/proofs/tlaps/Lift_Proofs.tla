----------------------------- MODULE Lift_Proofs -----------------------------
(***************************************************************************)
(* Proofs for Lift.tla: the Lift of a wide cut.                            *)
(*                                                                         *)
(* TLC checks three witnesses, a log of four entries, one restore and real *)
(* time up to 3. These proofs hold for any finite set of witnesses with    *)
(* any clock offsets, any number of them dishonest as long as they are     *)
(* fewer than a quorum, any log length, any number of restores, forks and  *)
(* ticks, any waits and tolerances, and every order of events, with the    *)
(* Command Center compromised and the restore's signer dating it as it     *)
(* likes:                                                                  *)
(*   LiftNeedsRoot           no wide cut is lifted without a root-signed   *)
(*                           restore for it;                               *)
(*   LiftWaits               nor before its wait has passed in real time   *)
(*                           since the restore was first witnessed, less   *)
(*                           the clock tolerances (Slack);                 *)
(*   WaitRunsInPublic        no lift is witnessed before that;             *)
(*   NoVetoBypass            nor on a restore a witnessed veto cancelled;  *)
(*   RestoreSingleUse        a restore lifts at most once in any witnessed *)
(*                           head;                                         *)
(*   WitnessedLogKeepsWaits  every witnessed lift keeps its restore's      *)
(*                           declared wait.                                *)
(*                                                                         *)
(* The heart of it: with fewer dishonest witnesses than a quorum, every    *)
(* head a device accepts was signed by an honest witness, and what an      *)
(* honest witness checked when it signed stays true (restore objects are   *)
(* only appended, never changed).                                          *)
(*                                                                         *)
(* Design holds every check of the device and the witnesses. TLC also      *)
(* passes some designs with one of a pair of checks off (the device and    *)
(* the witnesses both check the wait, and both check real time), and the   *)
(* Quorum design, where Gossip is off but quorums meet in a stateful       *)
(* honest witness: those are checked by TLC, not proved here.              *)
(***************************************************************************)
EXTENDS Lift, FiniteSetTheorems, SequenceTheorems, NaturalsInduction, TLAPS

\* Every check on, and fewer dishonest witnesses than a quorum. (One line: prove.sh replaces it for the mutations.)
Design == DeviceChecksRoot /\ DeviceChecksWait /\ DeviceChecksVeto /\ DeviceChecksRealTime /\ WitnessChecksRoot /\ WitnessChecksWait /\ WitnessChecksVeto /\ WitnessChecksRealTime /\ PeerHeadsNeedQuorum /\ Stateful /\ Gossip /\ Cardinality(Dishonest) < MinWitnesses

Consts ==
    /\ MaxTime \in Nat /\ SignBy \in Nat /\ MaxLog \in Nat /\ MaxRecs \in Nat /\ MaxForks \in Nat
    /\ NCuts \in {1, 2} /\ W1 \in Nat /\ W2 \in Nat /\ Skew \in Nat /\ Back \in Nat /\ Fwd \in Nat
    /\ IsFiniteSet(Witnesses) /\ Dishonest \subseteq Witnesses /\ Off \in [Witnesses -> Int]
    /\ MinWitnesses \in Nat

EKinds == {"cut", "restore", "lift", "veto"}
EntT == [k : EKinds, c : Cuts, at : Int, r : Nat]
RecT == [c : Cuts, at : Int, nb : Int, ep : Nat, sig : BOOLEAN]
HeadT == [l : Seq(EntT), at : Nat]

TypeOK ==
    /\ now \in 0..MaxTime
    /\ recs \in Seq(RecT) /\ Len(recs) <= MaxRecs
    /\ log \in Seq(EntT)
    /\ wl \in [Honest -> SUBSET HeadT]
    /\ forks \in Nat /\ vetoes \in Nat
    /\ firstW \in [Recs -> Int] /\ liftW \in [Recs -> Int]

\* Every restore and lift entry names a restore object that exists.
Refs(L) == \A i \in 1..Len(L) : L[i].k \in {"restore", "lift"} => L[i].r \in 1..Len(recs)

\* Vetoes are of cut 1, and none follows a lift of cut 1 in the same log.
VetoRule(L) ==
    /\ \A i \in 1..Len(L) : L[i].k = "veto" => L[i].c = 1
    /\ \A i, j \in 1..Len(L) : i < j /\ L[i].k = "lift" /\ L[i].c = 1 => L[j].k # "veto"

\* What an honest witness checked of each entry, apart from time: it stays true.
Static(L) ==
    \A i \in 1..Len(L) :
        /\ L[i].k = "restore" =>
              /\ recs[L[i].r].c = L[i].c /\ recs[L[i].r].sig
              /\ recs[L[i].r].nb - recs[L[i].r].at >= Wait(L[i].c)
        /\ L[i].k = "lift" =>
              /\ recs[L[i].r].c = L[i].c
              /\ \E j \in 1..(i - 1) : L[j].k = "restore" /\ L[j].r = L[i].r
              /\ L[i].at >= recs[L[i].r].nb
              /\ ~\E j \in 1..(i - 1) : L[j].k = "lift" /\ (L[j].r = L[i].r \/ L[j].c = L[i].c)
              /\ VetoCount(L, L[i].c, i - 1) = recs[L[i].r].ep

\* What follows from when honest witness w signed head g.
Signed(w, g) ==
    /\ \A r \in Recs : HoldsRestore(g.l, r) => firstW[r] # NoTime /\ firstW[r] + Off[w] - Skew <= g.at
    /\ \A i \in 1..Len(g.l) : g.l[i].at <= now + Off[w] + Skew

Inv ==
    /\ TypeOK
    /\ Refs(log) /\ VetoRule(log)
    /\ \A w \in Honest : \A g \in wl[w] : Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(w, g)
    /\ \A v, w \in Honest : \A g \in wl[v] : \A g2 \in wl[w] : Consistent(g.l, g2.l)
    /\ \A r \in Recs : firstW[r] # NoTime => firstW[r] \in 0..now
    /\ \A r \in Recs : r > Len(recs) => firstW[r] = NoTime /\ liftW[r] = NoTime
    /\ WaitRunsInPublic
    /\ \A w \in Honest : IsFiniteSet(wl[w])

-----------------------------------------------------------------------------
(* Facts about the constants                                               *)

LEMMA HonestFinite == Consts => IsFiniteSet(Honest)
  BY FS_Subset DEF Consts, Honest

\* A finite non-empty set has an element where an integer measure is largest, and one where it is least.
LEMMA Extremes == ASSUME NEW S, IsFiniteSet(S), S # {}, NEW F(_), \A x \in S : F(x) \in Int
                  PROVE  /\ \E v \in S : \A u \in S : F(u) <= F(v)
                         /\ \E v \in S : \A u \in S : F(v) <= F(u)
<1> DEFINE Hi(T) == T = {} \/ \E v \in T : \A u \in T : F(u) <= F(v)
           Lo(T) == T = {} \/ \E v \in T : \A u \in T : F(v) <= F(u)
<1>1. Hi(S)
  <2>1. Hi({}) OBVIOUS
  <2>2. ASSUME NEW T \in SUBSET S, IsFiniteSet(T), Hi(T), NEW x \in S \ T PROVE Hi(T \cup {x})
    BY <2>2
  <2> HIDE DEF Hi
  <2> QED BY <2>1, <2>2, FS_Induction
<1>2. Lo(S)
  <2>1. Lo({}) OBVIOUS
  <2>2. ASSUME NEW T \in SUBSET S, IsFiniteSet(T), Lo(T), NEW x \in S \ T PROVE Lo(T \cup {x})
    BY <2>2
  <2> HIDE DEF Lo
  <2> QED BY <2>1, <2>2, FS_Induction
<1> QED BY <1>1, <1>2

\* The honest witnesses' clock offsets lie between MinOff and MaxOff.
LEMMA OffBounds == ASSUME Consts PROVE /\ MaxOff \in Int /\ MinOff \in Int
                                       /\ \A w \in Honest : MinOff <= Off[w] /\ Off[w] <= MaxOff
<1> USE DEF Consts
<1>0. \A w \in Honest : Off[w] \in Int
  BY DEF Honest
<1>1. CASE Honest = {}
  BY <1>1 DEF MaxOff, MinOff
<1>2. CASE Honest # {}
  <2> DEFINE F(w) == Off[w]
  <2>0. \A x \in Honest : F(x) \in Int
    BY <1>0
  <2>1. /\ \E v \in Honest : \A u \in Honest : F(u) <= F(v)
        /\ \E v \in Honest : \A u \in Honest : F(v) <= F(u)
    <3> HIDE DEF F
    <3> QED BY <1>2, <2>0, HonestFinite, Extremes
  <2>3. PICK v \in Honest : \A u \in Honest : Off[u] <= Off[v]
    BY <2>1
  <2>4. PICK m \in Honest : \A u \in Honest : Off[m] <= Off[u]
    BY <2>1
  <2>5. MaxOff \in OffSet /\ \A y \in OffSet : y <= MaxOff
    BY <1>2, <2>3 DEF MaxOff, OffSet
  <2>6. MinOff \in OffSet /\ \A y \in OffSet : MinOff <= y
    BY <1>2, <2>4 DEF MinOff, OffSet
  <2> QED BY <1>0, <2>5, <2>6 DEF OffSet
<1> QED BY <1>1, <1>2

\* The latest head time of an honest witness is a natural number.
LEMMA LastHeadNat == ASSUME NEW w, IsFiniteSet(wl[w]), wl[w] \in SUBSET HeadT PROVE LastHeadAt(w) \in Nat
<1>1. CASE Stateful /\ wl[w] # {}
  <2> DEFINE F(g) == g.at
  <2>0. \A g \in wl[w] : F(g) \in Int
    BY DEF HeadT
  <2>1. \E v \in wl[w] : \A u \in wl[w] : F(u) <= F(v)
    <3> HIDE DEF F
    <3> QED BY <1>1, <2>0, Extremes
  <2>2. PICK v \in wl[w] : \A u \in wl[w] : u.at <= v.at
    BY <2>1
  <2>3. \E x \in {g.at : g \in wl[w]} : \A g \in wl[w] : g.at <= x
    BY <2>2
  <2> QED BY <1>1, <2>3 DEF LastHeadAt, HeadT
<1>2. CASE ~(Stateful /\ wl[w] # {})
  BY <1>2 DEF LastHeadAt
<1> QED BY <1>1, <1>2

\* A non-empty set of naturals has a least element, and Min picks it.
LEMMA MinNat == ASSUME NEW S \in SUBSET Nat, S # {} PROVE Min(S) \in S /\ \A y \in S : Min(S) <= y
<1>1. PICK n \in S : TRUE
  OBVIOUS
<1>2. \E m \in Nat : m \in S /\ \A k \in 0..(m - 1) : k \notin S
  <2> DEFINE P(x) == x \in S
  <2>1. n \in Nat /\ P(n)
    BY <1>1
  <2> HIDE DEF P
  <2>2. \E m \in Nat : P(m) /\ \A k \in 0..(m - 1) : ~P(k)
    BY <2>1, SmallestNatural
  <2> QED BY <2>2 DEF P
<1>3. \E m \in S : \A y \in S : m <= y
  BY <1>2
<1> QED BY <1>3 DEF Min

LEMMA VetoCountNat == ASSUME NEW L, NEW c, NEW n \in Int PROVE VetoCount(L, c, n) \in Nat
  BY FS_Interval, FS_Subset, FS_CardinalityType DEF VetoCount

\* Fewer veto indices, a smaller count.
LEMMA VetoCountLeq ==
    ASSUME NEW L1, NEW L2, NEW c, NEW n1 \in Nat, NEW n2 \in Nat,
           {i \in 1..n1 : L1[i].k = "veto" /\ L1[i].c = c} \subseteq {i \in 1..n2 : L2[i].k = "veto" /\ L2[i].c = c}
    PROVE  VetoCount(L1, c, n1) <= VetoCount(L2, c, n2)
<1>1. IsFiniteSet({i \in 1..n2 : L2[i].k = "veto" /\ L2[i].c = c})
  BY FS_Interval, FS_Subset
<1> QED BY <1>1, FS_Subset DEF VetoCount

\* With fewer dishonest witnesses than a quorum, every head a device may be shown is an honest one.
LEMMA QHeadsHonest == ASSUME Design, Consts, NEW h \in QHeads PROVE \E w \in Honest : h \in wl[w]
<1>1. Cardinality(Dishonest) \in Nat
  BY FS_Subset, FS_CardinalityType DEF Consts
<1>2. Candidates = AllHonestHeads
  BY <1>1 DEF Design, Consts, Candidates
<1> QED BY <1>2 DEF QHeads, AllHonestHeads

LEMMA PrefixSelf == ASSUME NEW S, NEW L \in Seq(S) PROVE IsPrefix(L, L)
<1>1. SubSeq(L, 1, Len(L)) \in Seq(S) /\ Len(SubSeq(L, 1, Len(L))) = Len(L)
      /\ \A i \in 1..Len(L) : SubSeq(L, 1, Len(L))[i] = L[i]
  BY SubSeqProperties, LenProperties
<1>2. SubSeq(L, 1, Len(L)) = L
  BY <1>1, SeqEqual
<1> QED BY <1>2 DEF IsPrefix

\* The entries of a prefix are those of the longer sequence.
LEMMA PrefixEntries == ASSUME NEW S, NEW A \in Seq(S), NEW B \in Seq(S), IsPrefix(A, B)
                       PROVE  Len(A) <= Len(B) /\ \A i \in 1..Len(A) : A[i] = B[i]
<1>1. Len(A) <= Len(B) /\ SubSeq(B, 1, Len(A)) = A
  BY DEF IsPrefix
<1>2. \A i \in 1..Len(A) : SubSeq(B, 1, Len(A))[i] = B[i]
  BY <1>1, SubSeqProperties, LenProperties
<1> QED BY <1>1, <1>2

-----------------------------------------------------------------------------
(* The device's proofs                                                     *)

LEMMA AcceptedFacts ==
    ASSUME NEW a \in Accepted
    PROVE  /\ a[1] \in Cuts /\ a[2] \in QHeads /\ a[3] \in 1..MaxLog /\ a[4] \in QHeads /\ a[5] \in 1..MaxLog
           /\ a[3] < a[5] /\ a[3] <= Len(a[2].l) /\ a[5] <= Len(a[4].l)
           /\ DeviceAccepts(a[1], a[2], a[3], a[4], a[5])
  BY DEF Accepted

-----------------------------------------------------------------------------
(* The invariant                                                           *)

LEMMA InitInv == Consts /\ Init => Inv
<1> SUFFICES ASSUME Consts, Init PROVE Inv
  OBVIOUS
<1> USE DEF Consts, Init
<1>1. log \in Seq(EntT)
  BY DEF EntT, EKinds, Cuts
<1>2. Len(log) = NCuts /\ \A i \in 1..Len(log) : log[i].k = "cut"
  BY DEF Cuts
<1>3. TypeOK
  BY <1>1, EmptySeq DEF TypeOK, NoTime, Recs
<1>4. Refs(log) /\ VetoRule(log)
  BY <1>2 DEF Refs, VetoRule
<1>5. \A w \in Honest : IsFiniteSet(wl[w])
  BY FS_EmptySet
<1> QED BY <1>3, <1>4, <1>5, EmptySeq DEF Inv, NoTime, WaitRunsInPublic

LEMMA StepInv == ASSUME Design, Consts, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Design, Consts
<1>0. /\ TypeOK /\ Refs(log) /\ VetoRule(log)
      /\ \A w \in Honest : \A g \in wl[w] : Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(w, g)
      /\ \A v, w \in Honest : \A g \in wl[v] : \A g2 \in wl[w] : Consistent(g.l, g2.l)
      /\ \A r \in Recs : firstW[r] # NoTime => firstW[r] \in 0..now
      /\ \A r \in Recs : r > Len(recs) => firstW[r] = NoTime /\ liftW[r] = NoTime
      /\ WaitRunsInPublic
      /\ \A w \in Honest : IsFiniteSet(wl[w])
  BY DEF Inv
<1>c. 1 \in Cuts /\ (NCuts = 2 => 2 \in Cuts) /\ \A c \in Cuts : Wait(c) \in Nat
  BY DEF Cuts, Wait
<1>a. /\ MaxOff \in Int /\ MinOff \in Int
      /\ \A w \in Honest : MinOff <= Off[w] /\ Off[w] <= MaxOff
      /\ \A w \in Honest : Off[w] \in Int
  BY OffBounds DEF Honest
<1>b. LastAt(log) \in Int
  BY <1>0, LenProperties DEF TypeOK, LastAt, EntT
<1>1. CASE Tick
  <2>1. now' = now + 1 /\ now + 1 <= MaxTime /\ UNCHANGED <<log, recs, wl, forks, vetoes, firstW, liftW>>
    BY <1>0, <1>1 DEF Tick, TypeOK
  <2>2. \A w \in Honest : \A g \in wl[w] : Signed(w, g)'
    BY <1>0, <1>a, <2>1 DEF Signed, TypeOK, HeadT, EntT
  <2> QED BY <1>0, <2>1, <2>2 DEF Inv, TypeOK, Refs, VetoRule, Static, WaitRunsInPublic, Consistent, IsPrefix
<1>2. ASSUME NEW rec \in RecT, recs' = Append(recs, rec), Len(recs) < MaxRecs,
             UNCHANGED <<now, log, wl, forks, vetoes, firstW, liftW>>
      PROVE  Inv'
  <2>2. /\ recs' \in Seq(RecT) /\ Len(recs') = Len(recs) + 1
        /\ \A i \in 1..Len(recs) : recs'[i] = recs[i]
    BY <1>0, <1>2, AppendProperties DEF TypeOK
  <2>3. ASSUME NEW L \in Seq(EntT), Refs(L) PROVE Refs(L)'
    BY <1>0, <2>2, <2>3, LenProperties DEF Refs, TypeOK
  <2>4. ASSUME NEW L \in Seq(EntT), Refs(L), Static(L) PROVE Static(L)'
    <3>1. \A i \in 1..Len(L) : L[i].k \in {"restore", "lift"} => recs'[L[i].r] = recs[L[i].r]
      BY <2>2, <2>4 DEF Refs
    <3> QED BY <2>4, <3>1 DEF Static
  <2>5. TypeOK'
    BY <1>0, <1>2, <2>2 DEF TypeOK
  <2>6. \A w \in Honest : \A g \in wl[w] : (Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(w, g))'
    BY <1>0, <1>2, <2>3, <2>4 DEF TypeOK, HeadT, VetoRule, Signed, HoldsRestore
  <2>7. WaitRunsInPublic'
    BY <1>0, <1>2, <2>2 DEF WaitRunsInPublic, TypeOK, Recs
  <2>8. (Refs(log) /\ VetoRule(log))'
    BY <1>0, <1>2, <2>3 DEF TypeOK, VetoRule
  <2>9. (\A r \in Recs : r > Len(recs) => firstW[r] = NoTime /\ liftW[r] = NoTime)'
    <3>1. firstW' = firstW /\ liftW' = liftW
      BY <1>2
    <3>2. Len(recs) \in Nat /\ Len(recs') = Len(recs) + 1
      BY <1>0, <2>2, LenProperties DEF TypeOK
    <3>3. \A r \in Recs : r > Len(recs) + 1 => r > Len(recs)
      BY <3>2 DEF Recs
    <3> QED BY <1>0, <3>1, <3>2, <3>3
  <2>10. (\A w \in Honest : IsFiniteSet(wl[w]))' /\ (\A r \in Recs : firstW[r] # NoTime => firstW[r] \in 0..now)'
    BY <1>0, <1>2
  <2>11. (\A v, w \in Honest : \A g \in wl[v] : \A g2 \in wl[w] : Consistent(g.l, g2.l))'
    BY <1>0, <1>2 DEF Consistent, IsPrefix
  <2> QED BY <1>2, <2>5, <2>6, <2>7, <2>8, <2>9, <2>10, <2>11 DEF Inv
<1>2a. ASSUME NEW c \in Cuts, NEW short \in BOOLEAN, NEW at \in 0..MaxTime, RootSign(c, short, at) PROVE Inv'
  <2> DEFINE rec == [c |-> c, at |-> at, nb |-> at + Wait(c) - (IF short THEN 1 ELSE 0),
                     ep |-> VetoCount(log, c, Len(log)), sig |-> TRUE]
  <2>1. VetoCount(log, c, Len(log)) \in Nat
    BY <1>0, VetoCountNat, LenProperties DEF TypeOK
  <2>2. rec \in RecT
    BY <1>c, <2>1 DEF RecT
  <2> QED BY <1>2, <1>2a, <2>2 DEF RootSign
<1>2b. ASSUME NEW c \in Cuts, Forge(c) PROVE Inv'
  <2> DEFINE rec == [c |-> c, at |-> now, nb |-> now + Wait(c), ep |-> VetoCount(log, c, Len(log)), sig |-> FALSE]
  <2>1. VetoCount(log, c, Len(log)) \in Nat
    BY <1>0, VetoCountNat, LenProperties DEF TypeOK
  <2>2. rec \in RecT
    BY <1>0, <1>c, <2>1 DEF RecT, TypeOK
  <2> QED BY <1>2, <1>2b, <2>2 DEF Forge
<1>3. ASSUME NEW e, Write(e), e \in EntT, e.k \in {"restore", "lift"} => e.r \in 1..Len(recs),
             e.k = "veto" => e.c = 1 /\ ~HasLift(log, 1)
      PROVE  Inv'
  <2>1. log' = Append(log, e) /\ UNCHANGED <<now, recs, wl, forks, firstW, liftW>>
    BY <1>3 DEF Write
  <2>2. /\ log' \in Seq(EntT) /\ Len(log') = Len(log) + 1
        /\ (\A i \in 1..Len(log) : log'[i] = log[i]) /\ log'[Len(log) + 1] = e
    BY <1>0, <1>3, <2>1, AppendProperties DEF TypeOK
  <2>3. vetoes' \in Nat
    <3>1. VetoCount(log', 1, Len(log')) \in Nat
      BY <2>2, VetoCountNat, LenProperties
    <3> QED BY <1>0, <1>3, <3>1 DEF Write, TypeOK
  <2>0. Len(log) \in Nat /\ Len(recs) \in Nat
    BY <1>0, LenProperties DEF TypeOK
  <2>4. Refs(log)'
    <3> SUFFICES ASSUME NEW i \in 1..Len(log'), log'[i].k \in {"restore", "lift"} PROVE log'[i].r \in 1..Len(recs)
      BY <2>1 DEF Refs
    <3>1. CASE i <= Len(log)
      BY <1>0, <2>0, <2>2, <3>1 DEF Refs
    <3>2. CASE i = Len(log) + 1
      BY <1>3, <2>2, <3>2
    <3> QED BY <2>0, <2>2, <3>1, <3>2
  <2>5. VetoRule(log)'
    <3>1. ASSUME NEW i \in 1..Len(log'), log'[i].k = "veto" PROVE log'[i].c = 1
      <4>1. CASE i <= Len(log)
        BY <1>0, <2>0, <2>2, <3>1, <4>1 DEF VetoRule
      <4>2. CASE i = Len(log) + 1
        BY <1>3, <2>2, <3>1, <4>2
      <4> QED BY <2>0, <2>2, <4>1, <4>2
    <3>2. ASSUME NEW i \in 1..Len(log'), NEW j \in 1..Len(log'), i < j, log'[i].k = "lift", log'[i].c = 1
          PROVE  log'[j].k # "veto"
      <4>1. CASE j <= Len(log)
        BY <1>0, <2>0, <2>2, <3>2, <4>1 DEF VetoRule
      <4>2. CASE j = Len(log) + 1
        <5>1. i \in 1..Len(log) /\ log[i].k = "lift" /\ log[i].c = 1
          BY <2>0, <2>2, <3>2, <4>2
        <5>2. HasLift(log, 1)
          BY <5>1 DEF HasLift
        <5>3. e.k # "veto"
          BY <1>3, <5>2
        <5> QED BY <2>2, <4>2, <5>3
      <4> QED BY <2>0, <2>2, <4>1, <4>2
    <3> QED BY <3>1, <3>2 DEF VetoRule
  <2>6. \A w \in Honest : \A g \in wl[w] : (Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(w, g))'
    BY <1>0, <2>1 DEF Refs, VetoRule, Static, Signed, HoldsRestore
  <2>7. TypeOK'
    BY <1>0, <2>1, <2>2, <2>3 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>4, <2>5, <2>6, <2>7 DEF Inv, WaitRunsInPublic, Consistent, IsPrefix
<1>4. CASE CCWrite
  <2>1. CASE \E r \in 1..Len(recs) : Write([k |-> "restore", c |-> recs[r].c, at |-> RestoreAt(recs[r]), r |-> r])
    <3>1. PICK r \in 1..Len(recs) : Write([k |-> "restore", c |-> recs[r].c, at |-> RestoreAt(recs[r]), r |-> r])
      BY <2>1
    <3>2. recs[r] \in RecT
      BY <1>0 DEF TypeOK
    <3>3. RestoreAt(recs[r]) \in Int
      BY <1>b, <3>2 DEF RestoreAt, RecT
    <3> QED BY <1>3, <3>1, <3>2, <3>3 DEF EntT, EKinds, RecT
  <2>2. CASE \E c \in Cuts, r \in 1..Len(recs), at \in AtChoices : Write([k |-> "lift", c |-> c, at |-> at, r |-> r])
    <3>1. PICK c \in Cuts, r \in 1..Len(recs), at \in AtChoices : Write([k |-> "lift", c |-> c, at |-> at, r |-> r])
      BY <2>2
    <3>2. at \in Int
      BY <1>a, <1>b, <1>0 DEF AtChoices, TypeOK
    <3> QED BY <1>3, <3>1, <3>2 DEF EntT, EKinds
  <2>3. CASE ~HasLift(log, 1) /\ VetoCount(log, 1, Len(log)) = 0
                /\ Write([k |-> "veto", c |-> 1, at |-> LastAt(log), r |-> 0])
    <3>1. 1 \in Cuts
      BY DEF Cuts
    <3> QED BY <1>3, <2>3, <3>1, <1>b DEF EntT, EKinds
  <2> QED BY <1>4, <2>1, <2>2, <2>3 DEF CCWrite
<1>5. ASSUME NEW n \in 1..MaxLog, Fork(n) PROVE Inv'
  <2>1. n \in NCuts..(Len(log) - 1) /\ log' = SubSeq(log, 1, n) /\ forks' = forks + 1
        /\ UNCHANGED <<now, recs, wl, vetoes, firstW, liftW>>
    BY <1>5 DEF Fork
  <2>2. log' \in Seq(EntT) /\ Len(log') = n /\ \A i \in 1..n : log'[i] = log[i]
    BY <1>0, <2>1, SubSeqProperties, LenProperties DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>2 DEF Inv, TypeOK, Refs, VetoRule, Static, Signed, HoldsRestore,
                                   WaitRunsInPublic, Consistent, IsPrefix
<1>6. ASSUME NEW w \in Honest, NEW t \in SignTimes(w), Sign(w, t) PROVE Inv'
  <2> DEFINE g0 == [l |-> log, at |-> t]
  <2>1. /\ CanSign(w, t)
        /\ wl' = [wl EXCEPT ![w] = @ \cup {g0}]
        /\ firstW' = [r \in Recs |-> IF firstW[r] = NoTime /\ HoldsRestore(log, r) THEN now ELSE firstW[r]]
        /\ liftW' = [r \in Recs |-> IF liftW[r] = NoTime /\ HoldsLift(log, r) THEN now ELSE liftW[r]]
        /\ UNCHANGED <<now, log, recs, forks, vetoes>>
    BY <1>6 DEF Sign, Stamp
  <2>2. /\ LogOK(w, log) /\ Clock(w) - Skew <= t /\ t <= Clock(w) + Skew /\ t >= 0
        /\ \A v \in Honest : \A g \in wl[v] : Consistent(g.l, log)
    BY <2>1 DEF CanSign
  <2>3. t \in Int
    <3>0. LastHeadAt(w) \in Nat
      BY <1>0, LastHeadNat DEF TypeOK
    <3>1. LowestAt(w) \in Int
      BY <1>0, <1>a, <1>b, <3>0 DEF LowestAt, Max3, Clock, TypeOK
    <3>2. TMax \in Int
      BY <1>a DEF TMax
    <3> QED BY <3>1, <3>2 DEF SignTimes
  <2>4. g0 \in HeadT
    BY <1>0, <2>2, <2>3 DEF HeadT, TypeOK
  \* What the witness checked of the log it signs.
  <2>5. Static(log)
    BY <2>2 DEF LogOK, EntryOK, Static
  <2>6. \A i \in 1..Len(log) : log[i].at <= now + Off[w] + Skew
    BY <2>2 DEF LogOK, EntryOK, Clock
  <2>7. \A r \in Recs : HoldsRestore(log, r) \/ HoldsLift(log, r) => r \in 1..Len(recs)
    BY <1>0 DEF Refs, HoldsRestore, HoldsLift
  <2>8. \A r \in Recs : firstW'[r] # NoTime => firstW'[r] \in 0..now
    BY <1>0, <2>1 DEF NoTime, TypeOK
  <2>9. \A r \in Recs : HoldsRestore(log, r) => firstW'[r] # NoTime /\ firstW'[r] + Off[w] - Skew <= t
    BY <1>0, <1>a, <2>1, <2>2, <2>3, <2>8 DEF NoTime, Clock, TypeOK
  <2>10. \A r \in Recs : firstW[r] # NoTime => firstW'[r] = firstW[r]
    BY <2>1
  <2>11. \A v \in Honest : \A g \in wl'[v] : (Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(v, g))'
    <3> SUFFICES ASSUME NEW v \in Honest, NEW g \in wl'[v] PROVE (Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(v, g))'
      OBVIOUS
    <3>1. CASE g \in wl[v]
      BY <1>0, <2>1, <2>10, <3>1 DEF Refs, VetoRule, Static, Signed, HoldsRestore, TypeOK
    <3>2. CASE g = g0 /\ v = w
      BY <1>0, <2>1, <2>5, <2>6, <2>9, <3>2 DEF Refs, VetoRule, Static, Signed
    <3> QED BY <1>0, <2>1, <3>1, <3>2 DEF TypeOK
  <2>12. \A u, v \in Honest : \A g \in wl'[u] : \A g2 \in wl'[v] : Consistent(g.l, g2.l)
    <3>1. IsPrefix(log, log)
      BY <1>0, PrefixSelf DEF TypeOK
    <3>2. \A u \in Honest : \A g \in wl[u] : Consistent(g.l, log) /\ Consistent(log, g.l)
      BY <2>2 DEF Consistent
    <3> QED BY <1>0, <2>1, <3>1, <3>2 DEF Consistent, TypeOK
  \* A lift first witnessed now: the wait has run in real time since the restore was first witnessed.
  <2>13. ASSUME NEW r \in 1..Len(recs), liftW[r] = NoTime, HoldsLift(log, r)
         PROVE  firstW[r] # NoTime /\ now >= firstW[r] + Wait(recs[r].c) - Slack
    <3>1. PICK i \in 1..Len(log) : log[i].k = "lift" /\ log[i].r = r
      BY <2>13 DEF HoldsLift
    <3>2. /\ recs[r].c = log[i].c
          /\ log[i].at <= now + Off[w] + Skew
          /\ WitnessBase(w, r) # NoTime /\ log[i].at >= WitnessBase(w, r) + Wait(log[i].c)
      BY <2>2, <3>1 DEF LogOK, EntryOK, Clock
    <3> DEFINE S == {h.at : h \in {g \in wl[w] \cup QHeads : HoldsRestore(g.l, r)}}
    <3>3. WitnessBase(w, r) = IF S = {} THEN NoTime ELSE Min(S)
      BY DEF WitnessBase
    <3>4. S \in SUBSET Nat
      <4>1. \A h \in QHeads : \E u \in Honest : h \in wl[u]
        BY QHeadsHonest
      <4> QED BY <1>0, <4>1 DEF TypeOK, HeadT
    <3>5. S # {} /\ WitnessBase(w, r) = Min(S)
      BY <3>2, <3>3 DEF NoTime
    <3>6. Min(S) \in S
      BY <3>4, <3>5, MinNat
    <3>7. PICK h \in wl[w] \cup QHeads : HoldsRestore(h.l, r) /\ h.at = Min(S)
      BY <3>6
    <3>8. PICK u \in Honest : h \in wl[u]
      BY <3>7, QHeadsHonest
    <3>9. r \in Recs
      BY <1>0 DEF TypeOK, Recs
    <3>10. firstW[r] # NoTime /\ firstW[r] + Off[u] - Skew <= h.at
      BY <1>0, <3>7, <3>8, <3>9 DEF Signed
    <3>11. firstW[r] \in Int /\ recs[r] \in RecT /\ log[i] \in EntT
      BY <1>0, <3>9 DEF TypeOK
    <3>12. Wait(log[i].c) \in Int
      BY <3>11 DEF Wait, EntT
    <3>13. h.at \in Nat /\ now \in Int /\ Off[u] \in Int /\ Off[w] \in Int /\ log[i].at \in Int
      BY <1>0, <1>a, <3>8, <3>11 DEF TypeOK, HeadT, EntT
    <3> QED BY <1>a, <3>2, <3>5, <3>7, <3>10, <3>11, <3>12, <3>13 DEF Slack, Wait
  <2>14. WaitRunsInPublic'
    <3> SUFFICES ASSUME NEW r \in 1..Len(recs), liftW'[r] # NoTime
                 PROVE  firstW'[r] # NoTime /\ liftW'[r] >= firstW'[r] + Wait(recs[r].c) - Slack
      BY <2>1 DEF WaitRunsInPublic
    <3>1. r \in Recs
      BY <1>0 DEF TypeOK, Recs
    <3>2. CASE liftW[r] # NoTime
      BY <1>0, <2>1, <2>10, <3>1, <3>2 DEF WaitRunsInPublic
    <3>3. CASE liftW[r] = NoTime
      <4>1. HoldsLift(log, r) /\ liftW'[r] = now
        BY <2>1, <3>1, <3>3
      <4>2. firstW[r] # NoTime /\ now >= firstW[r] + Wait(recs[r].c) - Slack
        BY <2>13, <3>3, <4>1
      <4> QED BY <2>1, <2>10, <3>1, <4>1, <4>2
    <3> QED BY <3>2, <3>3
  <2>15. TypeOK'
    BY <1>0, <2>1, <2>4 DEF TypeOK, NoTime
  <2>16. \A r \in Recs : r > Len(recs) => firstW'[r] = NoTime /\ liftW'[r] = NoTime
    BY <1>0, <2>1, <2>7 DEF TypeOK, Recs
  <2>17. \A v \in Honest : IsFiniteSet(wl'[v])
    BY <1>0, <2>1, FS_AddElement DEF TypeOK
  <2>18. (Refs(log) /\ VetoRule(log))'
    BY <1>0, <2>1 DEF Refs, VetoRule
  <2> QED BY <1>0, <2>1, <2>8, <2>11, <2>12, <2>14, <2>15, <2>16, <2>17, <2>18 DEF Inv
<1>7. CASE UNCHANGED vars
  BY <1>0, <1>7 DEF vars, Inv, TypeOK, Refs, VetoRule, Static, Signed, HoldsRestore, WaitRunsInPublic,
                    Consistent, IsPrefix
<1> QED BY <1>c, <1>1, <1>2a, <1>2b, <1>4, <1>5, <1>6, <1>7 DEF Next

-----------------------------------------------------------------------------
(* The properties                                                          *)

LEMMA Properties == ASSUME Design, Consts, Inv
                    PROVE  /\ LiftNeedsRoot /\ LiftWaits /\ WaitRunsInPublic /\ NoVetoBypass
                           /\ RestoreSingleUse /\ WitnessedLogKeepsWaits
<1> USE DEF Design, Consts
<1>0. /\ TypeOK
      /\ \A w \in Honest : \A g \in wl[w] : Refs(g.l) /\ VetoRule(g.l) /\ Static(g.l) /\ Signed(w, g)
      /\ \A v, w \in Honest : \A g \in wl[v] : \A g2 \in wl[w] : Consistent(g.l, g2.l)
      /\ WaitRunsInPublic
  BY DEF Inv
<1>a. /\ MaxOff \in Int /\ MinOff \in Int
      /\ \A w \in Honest : MinOff <= Off[w] /\ Off[w] <= MaxOff /\ Off[w] \in Int
  BY OffBounds DEF Honest
\* Every head a device may be shown is an honest witness's, with everything that says.
<1>h. \A h \in QHeads : \E w \in Honest : h \in wl[w] /\ Refs(h.l) /\ VetoRule(h.l) /\ Static(h.l) /\ Signed(w, h)
                                          /\ h \in HeadT
  BY <1>0, QHeadsHonest DEF TypeOK
<1>1. LiftNeedsRoot
  BY AcceptedFacts DEF LiftNeedsRoot, DeviceAccepts, RecOf, RIdx
<1>2. LiftWaits
  <2> SUFFICES ASSUME NEW a \in Accepted
               PROVE  /\ RecOf(a).nb - RecOf(a).at >= Wait(a[1])
                      /\ firstW[RIdx(a)] # NoTime
                      /\ now >= firstW[RIdx(a)] + Wait(a[1]) - Slack
    BY DEF LiftWaits
  <2>1. /\ a[1] \in Cuts /\ a[2] \in QHeads /\ a[4] \in QHeads /\ a[3] \in 1..MaxLog /\ a[5] \in 1..MaxLog
        /\ a[3] <= Len(a[2].l) /\ a[5] <= Len(a[4].l) /\ DeviceAccepts(a[1], a[2], a[3], a[4], a[5])
    BY AcceptedFacts
  <2>2. PICK v \in Honest : a[2] \in wl[v] /\ Refs(a[2].l) /\ Signed(v, a[2]) /\ a[2] \in HeadT
    BY <1>h, <2>1
  <2>3. PICK u \in Honest : a[4] \in wl[u] /\ Signed(u, a[4]) /\ a[4] \in HeadT
    BY <1>h, <2>1
  <2>4. /\ a[2].l[a[3]].k = "restore" /\ RIdx(a) = a[2].l[a[3]].r
        /\ RecOf(a).nb - RecOf(a).at >= Wait(a[1])
        /\ a[4].l[a[5]].at >= a[2].at + Wait(a[1])
    BY <2>1 DEF DeviceAccepts, RecOf, RIdx
  <2>5. RIdx(a) \in Recs /\ HoldsRestore(a[2].l, RIdx(a))
    BY <1>0, <2>1, <2>2, <2>4 DEF Refs, HoldsRestore, TypeOK, Recs, RIdx, HeadT
  <2>6. firstW[RIdx(a)] # NoTime /\ firstW[RIdx(a)] + Off[v] - Skew <= a[2].at
    BY <2>2, <2>5 DEF Signed
  <2>7. a[4].l[a[5]].at <= now + Off[u] + Skew
    BY <2>1, <2>3 DEF Signed
  <2>8. /\ firstW[RIdx(a)] \in Int /\ a[2].at \in Int /\ a[4].l[a[5]].at \in Int /\ Wait(a[1]) \in Int
        /\ now \in Int
    BY <1>0, <2>1, <2>2, <2>3, <2>5 DEF TypeOK, HeadT, EntT, Wait
  <2> QED BY <1>a, <2>4, <2>6, <2>7, <2>8 DEF Slack
<1>3. WaitRunsInPublic
  BY <1>0
<1>4. NoVetoBypass
  <2> SUFFICES ASSUME NEW a \in Accepted, NEW h \in QHeads
               PROVE  VetoCount(h.l, a[1], Len(h.l)) <= RecOf(a).ep
    BY DEF NoVetoBypass
  <2>1. /\ a[1] \in Cuts /\ a[2] \in QHeads /\ a[4] \in QHeads /\ a[3] \in 1..MaxLog /\ a[5] \in 1..MaxLog
        /\ a[3] <= Len(a[2].l) /\ a[5] <= Len(a[4].l) /\ DeviceAccepts(a[1], a[2], a[3], a[4], a[5])
    BY AcceptedFacts
  <2> DEFINE c == a[1]  L == a[4].l  il == a[5]  H == h.l
  <2>2. PICK u \in Honest : a[4] \in wl[u] /\ VetoRule(L) /\ Static(L) /\ a[4] \in HeadT
    BY <1>h, <2>1
  <2>3. PICK v \in Honest : h \in wl[v] /\ VetoRule(H) /\ h \in HeadT
    BY <1>h
  <2>4. L[il].k = "lift" /\ L[il].c = c /\ L[il].r = a[2].l[a[3]].r /\ RecOf(a) = recs[L[il].r]
    BY <2>1 DEF DeviceAccepts, RecOf, RIdx
  <2>5. VetoCount(L, c, il - 1) = RecOf(a).ep
    BY <2>1, <2>2, <2>4 DEF Static
  <2>6. Consistent(H, L)
    BY <1>0, <2>2, <2>3
  <2>7. L \in Seq(EntT) /\ H \in Seq(EntT)
    BY <2>2, <2>3 DEF HeadT
  \* Every veto of cut c in H is at an index before the lift in L, where L has the same veto.
  <2>8. {i \in 1..Len(H) : H[i].k = "veto" /\ H[i].c = c} \subseteq {i \in 1..(il - 1) : L[i].k = "veto" /\ L[i].c = c}
    <3> SUFFICES ASSUME NEW i \in 1..Len(H), H[i].k = "veto", H[i].c = c
                 PROVE  i \in 1..(il - 1) /\ L[i].k = "veto" /\ L[i].c = c
      OBVIOUS
    <3>1. c = 1
      BY <2>3 DEF VetoRule
    <3>2. CASE IsPrefix(H, L)
      <4>1. Len(H) <= Len(L) /\ H[i] = L[i]
        BY <2>7, <3>2, PrefixEntries
      <4>0. i \in 1..Len(L) /\ il \in 1..Len(L) /\ L[i].k = "veto"
        BY <2>1, <2>7, <4>1, LenProperties
      <4>2. ~(il < i)
        BY <2>2, <2>4, <3>1, <4>0 DEF VetoRule
      <4>3. il # i
        BY <2>4, <4>0
      <4> QED BY <4>0, <4>1, <4>2, <4>3
    <3>3. CASE IsPrefix(L, H)
      <4>1. Len(L) <= Len(H) /\ \A j \in 1..Len(L) : L[j] = H[j]
        BY <2>7, <3>3, PrefixEntries
      <4>2. H[il].k = "lift" /\ H[il].c = 1
        BY <2>1, <2>4, <3>1, <4>1
      <4>0. il \in 1..Len(H) /\ il \in 1..Len(L) /\ Len(L) \in Nat /\ Len(H) \in Nat
        BY <2>1, <2>7, <4>1, LenProperties
      <4>3. ~(il < i)
        BY <2>3, <4>0, <4>2 DEF VetoRule
      <4>4. il # i
        BY <4>2
      <4>5. i < il /\ i \in 1..Len(L)
        BY <2>1, <4>0, <4>3, <4>4
      <4> QED BY <2>1, <4>0, <4>1, <4>5
    <3> QED BY <2>6, <3>2, <3>3 DEF Consistent
  <2>9. il - 1 \in Nat /\ Len(H) \in Nat
    BY <2>1, <2>7, LenProperties
  <2>10. VetoCount(H, c, Len(H)) <= VetoCount(L, c, il - 1)
    BY <2>8, <2>9, VetoCountLeq
  <2> QED BY <2>5, <2>10
<1>5. RestoreSingleUse
  <2> SUFFICES ASSUME NEW h \in QHeads, NEW i \in 1..Len(h.l), NEW j \in 1..Len(h.l),
                      i < j, h.l[i].k = "lift", h.l[j].k = "lift"
               PROVE  h.l[i].r # h.l[j].r
    BY DEF RestoreSingleUse
  <2>1. Static(h.l)
    BY <1>h
  <2> QED BY <2>1 DEF Static
<1>6. WitnessedLogKeepsWaits
  <2> SUFFICES ASSUME NEW h \in QHeads, NEW i \in 1..Len(h.l), h.l[i].k = "lift"
               PROVE  LET rec == recs[h.l[i].r] IN
                      /\ \E j \in 1..(i - 1) : h.l[j].k = "restore" /\ h.l[j].r = h.l[i].r
                      /\ rec.sig /\ rec.nb - rec.at >= Wait(h.l[i].c) /\ h.l[i].at >= rec.nb
    BY DEF WitnessedLogKeepsWaits
  <2>1. Static(h.l)
    BY <1>h
  <2>2. PICK j \in 1..(i - 1) : h.l[j].k = "restore" /\ h.l[j].r = h.l[i].r
    BY <2>1 DEF Static
  <2>3. j \in 1..Len(h.l)
    BY <1>h, LenProperties DEF HeadT
  <2> QED BY <2>1, <2>2, <2>3 DEF Static
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](/\ LiftNeedsRoot /\ LiftWaits /\ WaitRunsInPublic /\ NoVetoBypass
                                   /\ RestoreSingleUse /\ WitnessedLogKeepsWaits)
<1>1. Inv => /\ LiftNeedsRoot /\ LiftWaits /\ WaitRunsInPublic /\ NoVetoBypass
             /\ RestoreSingleUse /\ WitnessedLogKeepsWaits
  BY Properties
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
