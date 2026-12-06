---------------------------- MODULE FleetCap_Proofs ----------------------------
(***************************************************************************)
(* Proofs for FleetCap.tla: the group caps, every attempt charged to its   *)
(* key, and probation for new keys.                                        *)
(*                                                                         *)
(* TLC checks three keys, five devices in two groups and windows of two    *)
(* ticks. These proofs hold for any set of keys, any finite set of         *)
(* devices, any two groups, any window, budgets, probation, smallest       *)
(* capped group, cap divisor and saturation, and every order of events,    *)
(* with every authority key stolen:                                        *)
(*   GroupCapped            in any W ticks the cuts of all keys together,  *)
(*                          accepted while a group has a cap, reach at     *)
(*                          most its cap of its devices, the size the      *)
(*                          smallest census count in the window and the    *)
(*                          count now;                                     *)
(*   KeyBudgetWithAttempts  every request judged within a key's budget     *)
(*                          counts against it, accepted or refused: in any *)
(*                          W ticks their weight stays within the budget;  *)
(*   AttemptsLogged         every validly signed request is in the log,    *)
(*                          charged to its key;                            *)
(*   HonestKeyNotStarved    the log charges a key only for what it signed; *)
(*   ProbationHeld          a key on probation spends at most a tenth.     *)
(* These are parts 8, 9 and 10 of the Sannata bounded-harm theorem, at     *)
(* the Command Center.                                                     *)
(***************************************************************************)
EXTENDS FleetCap, FiniteSetTheorems, NaturalsInduction, TLAPS

Design == ~PerKey /\ ~FixedWindow /\ ~CensusNow /\ ~CheckThenLog /\ ~ChargeNamedKey /\ ~NoProbation

Consts ==
    /\ IsFiniteSet(Dev) /\ GA \subseteq Dev /\ GB \subseteq Dev /\ Reg0 \subseteq Dev
    /\ Budget \in Nat /\ ProbBudget \in Nat /\ ProbT \in Nat /\ W \in Nat /\ Sat \in Nat
    /\ CapDiv \in Nat /\ CapDiv > 0 /\ MinGroup \in Nat
    /\ ProbBudget < Budget /\ Budget <= Sat /\ W >= 2 /\ ProbT >= 1

\* The inductive invariant. Beyond the model's own (types, the log charges exactly what was
\* signed, and spends no more than it charges): a key not yet certified has spent nothing, every
\* key's spending in the window is within its budget now, a group's reach while capped is part of
\* its whole reach, within its cap once it has one, and nothing before (the size never falls).
GInv(g) ==
    /\ \A a \in Ages : rchC[g][a] <= rch[g][a]
    /\ IF DesignCapped(g) THEN Sum(rchC[g]) <= DesignCap(g) ELSE Sum(rchC[g]) = 0
IInv ==
    /\ TypeOK
    /\ chg = signed
    /\ \A k \in Keys, a \in Ages : spent[k][a] <= chg[k][a]
    /\ \A k \in Keys : cert[k] = NotYet => Sum(spent[k]) = 0
    /\ \A k \in Keys : Sum(spent[k]) <= KBudget(k)
    /\ \A g \in Gs : GInv(g)

-----------------------------------------------------------------------------
\* Sums over the window. Sum(f) counts the pairs <<a, j>> with j in 1..f[a]: one for each unit
\* of weight a ticks ago.

Vals == [Ages -> 0..Sat]
Bag(f) == UNION {{<<x, j>> : j \in 1..f[x]} : x \in Ages}

LEMMA SumIsBag == \A f : Sum(f) = Cardinality(Bag(f))
  BY DEF Sum, SumT, Bag, Ages

LEMMA BagFinite == ASSUME Consts, NEW f \in Vals PROVE IsFiniteSet(Bag(f)) /\ Cardinality(Bag(f)) \in Nat
<1>1. Bag(f) \subseteq Ages \X (1..Sat)
  BY DEF Bag, Vals, Ages, Consts
<1>2. IsFiniteSet(Ages \X (1..Sat))
  BY FS_Interval, FS_Product DEF Ages, Consts
<1> QED BY <1>1, <1>2, FS_Subset, FS_CardinalityType

LEMMA SumNat == ASSUME Consts, NEW f \in Vals PROVE Sum(f) \in Nat
  BY BagFinite, SumIsBag

LEMMA SumZero == ASSUME Consts PROVE Sum(Zero) = 0
<1>1. Bag(Zero) = {}
  BY DEF Bag, Zero, Ages, Consts
<1> QED BY <1>1, SumIsBag, FS_EmptySet

LEMMA SumMono == ASSUME Consts, NEW f \in Vals, NEW g \in Vals, \A a \in Ages : f[a] <= g[a]
                 PROVE  Sum(f) <= Sum(g)
<1>1. Bag(f) \subseteq Bag(g)
  BY DEF Bag, Vals, Ages, Consts
<1>2. IsFiniteSet(Bag(g))
  BY BagFinite
<1> QED BY <1>1, <1>2, FS_Subset, SumIsBag

LEMMA SumAddNow == ASSUME Consts, NEW f \in Vals PROVE AddNow(f) \in Vals /\ Sum(AddNow(f)) <= Sum(f) + 1
<1>1. AddNow(f) \in Vals /\ AddNow(f)[0] <= f[0] + 1 /\ \A a \in 1..(W - 1) : AddNow(f)[a] = f[a]
  BY DEF AddNow, Inc, Vals, Ages, Consts
<1> DEFINE e == <<0, f[0] + 1>>
<1>2. Bag(AddNow(f)) \subseteq Bag(f) \cup {e}
  <2> SUFFICES ASSUME NEW x \in Ages, NEW j \in 1..AddNow(f)[x] PROVE <<x, j>> \in Bag(f) \cup {e}
    BY DEF Bag
  <2>1. CASE x = 0
    <3>1. j \in 1..f[0] \/ j = f[0] + 1
      BY <1>1, <2>1 DEF Vals, Ages, Consts
    <3> QED BY <2>1, <3>1 DEF Bag
  <2>2. CASE x # 0
    <3>1. x \in 1..(W - 1) /\ j \in 1..f[x]
      BY <1>1, <2>2 DEF Ages
    <3> QED BY <3>1 DEF Bag, Ages
  <2> QED BY <2>1, <2>2
<1>3. IsFiniteSet(Bag(f)) /\ Cardinality(Bag(f)) \in Nat
  BY BagFinite
<1>4. IsFiniteSet(Bag(f) \cup {e}) /\ Cardinality(Bag(f) \cup {e}) <= Cardinality(Bag(f)) + 1
  BY <1>3, FS_AddElement
<1>5. Cardinality(Bag(AddNow(f))) <= Cardinality(Bag(f) \cup {e})
  BY <1>2, <1>4, FS_Subset
<1>6. Cardinality(Bag(f) \cup {e}) \in Nat /\ Cardinality(Bag(AddNow(f))) \in Nat
  BY <1>2, <1>4, FS_Subset, FS_CardinalityType
<1> QED BY <1>1, <1>3, <1>4, <1>5, <1>6, SumIsBag

LEMMA SumShift == ASSUME Consts, NEW f \in Vals PROVE Shift(f) \in Vals /\ Sum(Shift(f)) <= Sum(f)
<1>1. Shift(f) \in Vals /\ Shift(f)[0] = 0 /\ \A a \in 1..(W - 1) : Shift(f)[a] = f[a - 1]
  BY DEF Shift, Vals, Ages, Consts
<1> DEFINE G(p) == <<p[1] + 1, p[2]>>
<1>2. Bag(Shift(f)) \subseteq {G(p) : p \in Bag(f)}
  <2> SUFFICES ASSUME NEW x \in Ages, NEW j \in 1..Shift(f)[x] PROVE <<x, j>> \in {G(p) : p \in Bag(f)}
    BY DEF Bag
  <2>1. x # 0
    BY <1>1
  <2>2. x - 1 \in Ages /\ j \in 1..f[x - 1] /\ (x - 1) + 1 = x
    BY <1>1, <2>1 DEF Ages, Consts
  <2>3. <<x - 1, j>> \in Bag(f)
    BY <2>2 DEF Bag
  <2>4. G(<<x - 1, j>>) = <<x, j>>
    BY <2>2
  <2> QED BY <2>3, <2>4
<1>3. IsFiniteSet(Bag(f)) /\ Cardinality(Bag(f)) \in Nat
  BY BagFinite
<1>4. IsFiniteSet({G(p) : p \in Bag(f)}) /\ Cardinality({G(p) : p \in Bag(f)}) <= Cardinality(Bag(f))
  BY <1>3, FS_Image
<1>5. Cardinality(Bag(Shift(f))) <= Cardinality({G(p) : p \in Bag(f)})
      /\ Cardinality(Bag(Shift(f))) \in Nat /\ Cardinality({G(p) : p \in Bag(f)}) \in Nat
  BY <1>2, <1>4, FS_Subset, FS_CardinalityType
<1> QED BY <1>1, <1>3, <1>4, <1>5, SumIsBag

LEMMA ShiftSum == Consts => \A f \in Vals : Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Shift(f) \in Vals
<1> SUFFICES ASSUME Consts, NEW f \in Vals PROVE Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Shift(f) \in Vals
  OBVIOUS
<1>1. Shift(f) \in Vals /\ Sum(Shift(f)) <= Sum(f)
  BY SumShift
<1> QED BY <1>1, SumNat

LEMMA ShiftAll == Consts => \A f \in Vals : /\ Shift(f) \in Vals /\ Shift(f)[0] = 0
                                          /\ \A a \in 1..(W - 1) : Shift(f)[a] = f[a - 1]
                                          /\ Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Sum(f) \in Nat
<1> SUFFICES ASSUME Consts, NEW f \in Vals
             PROVE /\ Shift(f) \in Vals /\ Shift(f)[0] = 0 /\ \A a \in 1..(W - 1) : Shift(f)[a] = f[a - 1]
                   /\ Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Sum(f) \in Nat
  OBVIOUS
<1>1. Shift(f) \in Vals /\ Sum(Shift(f)) <= Sum(f)
  BY SumShift
<1>2. Sum(Shift(f)) \in Nat /\ Sum(f) \in Nat
  BY <1>1, SumNat
<1>3. Shift(f)[0] = 0 /\ \A a \in 1..(W - 1) : Shift(f)[a] = f[a - 1]
  BY DEF Shift, Ages, Consts
<1> QED BY <1>1, <1>2, <1>3

-----------------------------------------------------------------------------
\* The size of a group never falls: the census only takes counts, and registration only adds.

LEMMA MinIs == ASSUME NEW S \in SUBSET Nat, S # {} PROVE Min(S) \in S /\ \A y \in S : Min(S) <= y
<1>1. \E x \in S : \A y \in S : x <= y
  <2> DEFINE P(x) == x \in S
  <2>1. PICK n \in Nat : P(n)
    OBVIOUS
  <2> HIDE DEF P
  <2>2. PICK m \in Nat : P(m) /\ \A k \in 0..(m - 1) : ~P(k)
    BY <2>1, SmallestNatural
  <2>3. \A y \in S : m <= y
    BY <2>2 DEF P
  <2> QED BY <2>2, <2>3 DEF P
<1> QED BY <1>1 DEF Min

LEMMA MinMono == ASSUME NEW S \in SUBSET Nat, NEW T \in SUBSET Nat, S # {}, T # {},
                        \A t \in T : \E s \in S : s <= t
                 PROVE  Min(S) <= Min(T)
  BY MinIs

LEMMA DivMono == ASSUME NEW x \in Nat, NEW y \in Nat, NEW c \in Nat, c > 0, x <= y
                 PROVE  x \div c <= y \div c /\ x \div c \in Nat /\ y \div c \in Nat
<1>1. /\ x \div c \in Nat /\ y \div c \in Nat
      /\ c * (x \div c) <= x /\ x < c * (x \div c) + c
      /\ c * (y \div c) <= y /\ y < c * (y \div c) + c
  BY SMTT(60)
<1>2. ASSUME x \div c > y \div c PROVE c * (x \div c) >= c * (y \div c) + c
  <2> DEFINE q1 == x \div c  q2 == y \div c
  <2>1. q1 - q2 >= 1 /\ q1 \in Nat /\ q2 \in Nat
    BY <1>1, <1>2
  <2>2. c * (q1 - q2) >= c * 1
    BY <2>1, SMTT(60)
  <2>3. c * (q1 - q2) = c * q1 - c * q2
    BY <2>1, SMTT(60)
  <2> QED BY <2>2, <2>3, SMTT(30)
<1> QED BY <1>1, <1>2, SMTT(60)

LEMMA CountType == ASSUME Consts, NEW R \in SUBSET Dev, NEW g \in Gs
                   PROVE Cardinality(R \cap Grp(g)) \in 0..Cardinality(Dev)
  BY FS_Subset, FS_CardinalityType DEF Consts

LEMMA SizeGrows == ASSUME Consts, NEW g \in Gs, TypeOK,
                          census' \in [Gs -> [Ages -> 0..Cardinality(Dev)]], reg' \subseteq Dev,
                          \A t \in {census'[g][a] : a \in Ages} \cup {NowCount(g)'} :
                             \E s \in {census[g][a] : a \in Ages} \cup {NowCount(g)} : s <= t
                   PROVE  DesignSize(g) <= DesignSize(g)' /\ DesignSize(g) \in Nat /\ DesignSize(g)' \in Nat
<1> DEFINE S == {census[g][a] : a \in Ages} \cup {NowCount(g)}
           T == {census'[g][a] : a \in Ages} \cup {NowCount(g)'}
<1>1. NowCount(g) \in Nat /\ NowCount(g)' \in Nat
  BY CountType DEF NowCount, TypeOK, Consts
<1>2. S \in SUBSET Nat /\ T \in SUBSET Nat /\ S # {} /\ T # {}
  BY <1>1 DEF TypeOK
<1>3. Min(S) <= Min(T) /\ Min(S) \in Nat /\ Min(T) \in Nat
  BY <1>2, MinMono, MinIs
<1> QED BY <1>3 DEF DesignSize

LEMMA SizeNat == ASSUME Consts, NEW g \in Gs, census \in [Gs -> [Ages -> 0..Cardinality(Dev)]], reg \subseteq Dev
                 PROVE  DesignSize(g) \in Nat
<1> DEFINE S == {census[g][a] : a \in Ages} \cup {NowCount(g)}
<1>1. NowCount(g) \in Nat
  BY CountType DEF NowCount
<1>2. S \in SUBSET Nat /\ S # {}
  BY <1>1
<1> QED BY <1>2, MinIs DEF DesignSize

\* A group's reach while capped, when its size can only grow and the reach only fall.
LEMMA GroupArith == ASSUME NEW s \in Nat, NEW s2 \in Nat, NEW u \in Nat, NEW u2 \in Nat, s <= s2, u2 <= u,
                           MinGroup \in Nat, CapDiv \in Nat, CapDiv > 0,
                           IF s >= MinGroup THEN u <= s \div CapDiv ELSE u = 0
                    PROVE  IF s2 >= MinGroup THEN u2 <= s2 \div CapDiv ELSE u2 = 0
<1>1. s \div CapDiv <= s2 \div CapDiv /\ s \div CapDiv \in Nat /\ s2 \div CapDiv \in Nat
  BY DivMono
<1> QED BY <1>1, SMT

\* The group invariant after a step that keeps or grows the size and keeps or shrinks the sums.
LEMMA GroupKeep == ASSUME Consts, NEW g \in Gs, GInv(g),
                          DesignSize(g) \in Nat, DesignSize(g)' \in Nat, DesignSize(g) <= DesignSize(g)',
                          rchC[g] \in Vals, rchC'[g] \in Vals,
                          Sum(rchC'[g]) <= Sum(rchC[g]),
                          \A a \in Ages : rchC'[g][a] <= rch'[g][a]
                   PROVE  GInv(g)'
<1>1. Sum(rchC[g]) \in Nat /\ Sum(rchC'[g]) \in Nat
  BY SumNat
<1>2. IF DesignSize(g) >= MinGroup THEN Sum(rchC[g]) <= DesignSize(g) \div CapDiv ELSE Sum(rchC[g]) = 0
  BY DEF GInv, DesignCapped, DesignCap
<1>3. IF DesignSize(g)' >= MinGroup THEN Sum(rchC'[g]) <= DesignSize(g)' \div CapDiv ELSE Sum(rchC'[g]) = 0
  <2> HIDE DEF DesignSize
  <2> QED BY <1>1, <1>2, GroupArith DEF Consts
<1> QED BY <1>3 DEF GInv, DesignCapped, DesignCap

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. Zero \in Vals /\ Sum(Zero) = 0
  BY SumZero DEF Zero, Vals, Ages, Consts
<1>2. TypeOK
  BY <1>1, CountType DEF Init, TypeOK, Zero, Vals, Ages, Consts, Old, NotYet
<1>3. \A g \in Gs : GInv(g)
  <2> SUFFICES ASSUME NEW g \in Gs PROVE GInv(g)
    OBVIOUS
  <2>0. DesignSize(g) \in Nat
    BY <1>2, SizeNat DEF TypeOK
  <2>1. DesignSize(g) \in Nat /\ DesignSize(g) \div CapDiv \in Nat
    BY <2>0, DivMono DEF Consts
  <2>2. rchC[g] = Zero /\ rch[g] = Zero
    BY DEF Init
  <2> QED BY <1>1, <2>1, <2>2 DEF GInv, DesignCapped, DesignCap, Zero
<1>4. \A k \in Keys : KBudget(k) \in Nat
  BY DEF KBudget, Consts
<1> QED BY <1>1, <1>2, <1>3, <1>4 DEF Init, IInv, Zero, Ages, Consts

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK
      /\ chg = signed
      /\ \A k \in Keys, a \in Ages : spent[k][a] <= chg[k][a]
      /\ \A k \in Keys : cert[k] = NotYet => Sum(spent[k]) = 0
      /\ \A k \in Keys : Sum(spent[k]) <= KBudget(k)
      /\ \A g \in Gs : GInv(g)
  BY DEF IInv
<1>a. /\ chg \in [Keys -> Vals] /\ spent \in [Keys -> Vals] /\ signed \in [Keys -> Vals] /\ rch \in [Gs -> Vals]
      /\ rchC \in [Gs -> Vals]
      /\ cert \in [Keys -> {Old, NotYet} \cup 0..(ProbT - 1)] /\ reg \subseteq Dev
      /\ census \in [Gs -> [Ages -> 0..Cardinality(Dev)]] /\ phase \in Ages
  BY <1>0 DEF TypeOK, Vals
<1>b. \A k \in Keys : KBudget(k) = IF cert[k] >= 0 THEN ProbBudget ELSE Budget
  BY DEF KBudget, OnProbation, Design
<1>c. \A k \in Keys : Sum(spent[k]) \in Nat /\ Sum(chg[k]) \in Nat
  BY <1>a, SumNat
<1>d. \A g \in Gs : Sum(rch[g]) \in Nat /\ Sum(rchC[g]) \in Nat /\ DesignSize(g) \in Nat
                    /\ DesignCap(g) \in Nat
  <2> SUFFICES ASSUME NEW g \in Gs PROVE Sum(rch[g]) \in Nat /\ Sum(rchC[g]) \in Nat /\ DesignSize(g) \in Nat
                                         /\ DesignCap(g) \in Nat
    OBVIOUS
  <2>1. DesignSize(g) \in Nat
    BY <1>a, SizeNat
  <2>2. DesignSize(g) \div CapDiv \in Nat
    BY <2>1, DivMono
  <2> QED BY <1>a, <2>1, <2>2, SumNat DEF DesignCap
<1>1. CASE Tick
  <2>1. /\ phase' = 0
        /\ census' = [g \in Gs |-> [a \in Ages |-> IF a = 0 THEN NowCount(g) ELSE census[g][a - 1]]]
        /\ cert' = [k \in Keys |-> IF cert[k] >= 0 THEN (IF cert[k] + 1 >= ProbT THEN Old ELSE cert[k] + 1)
                                   ELSE cert[k]]
        /\ chg' = [k \in Keys |-> Shift(chg[k])] /\ signed' = [k \in Keys |-> Shift(signed[k])]
        /\ spent' = [k \in Keys |-> Shift(spent[k])] /\ rch' = [g \in Gs |-> Shift(rch[g])]
        /\ rchC' = [g \in Gs |-> Shift(rchC[g])]
        /\ reg' = reg
    BY <1>1 DEF Tick, Design
  <2>2. \A g \in Gs : NowCount(g) \in 0..Cardinality(Dev) /\ NowCount(g)' = NowCount(g)
    <3> SUFFICES ASSUME NEW g \in Gs PROVE NowCount(g) \in 0..Cardinality(Dev) /\ NowCount(g)' = NowCount(g)
      OBVIOUS
    <3>1. reg' = reg
      BY <2>1
    <3>2. NowCount(g)' = NowCount(g)
      BY <3>1 DEF NowCount
    <3>3. NowCount(g) \in 0..Cardinality(Dev)
      BY <1>a, CountType DEF NowCount
    <3> QED BY <3>2, <3>3
  <2>t. \A f \in Vals : Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Shift(f) \in Vals
    BY ShiftSum
  <2>s. \A f \in Vals : /\ Shift(f) \in Vals /\ Shift(f)[0] = 0
                       /\ \A a \in 1..(W - 1) : Shift(f)[a] = f[a - 1]
                       /\ Sum(Shift(f)) <= Sum(f) /\ Sum(Shift(f)) \in Nat /\ Sum(f) \in Nat
    BY ShiftAll
  <2>3. TypeOK'
    <3>1. census' \in [Gs -> [Ages -> 0..Cardinality(Dev)]]
      <4>1. \A g \in Gs, a \in Ages : a # 0 => a - 1 \in Ages
        BY DEF Ages
      <4>2. \A g \in Gs, a \in Ages : (IF a = 0 THEN NowCount(g) ELSE census[g][a - 1]) \in 0..Cardinality(Dev)
        BY <1>a, <2>2, <4>1
      <4> QED BY <2>1, <4>2
    <3>2. cert' \in [Keys -> {Old, NotYet} \cup 0..(ProbT - 1)]
      BY <1>a, <2>1 DEF Old, NotYet
    <3>3. chg' \in [Keys -> Vals] /\ signed' \in [Keys -> Vals] /\ spent' \in [Keys -> Vals]
          /\ rch' \in [Gs -> Vals] /\ rchC' \in [Gs -> Vals]
      BY <1>a, <2>1, <2>s
    <3>4. phase' \in Ages /\ reg' \subseteq Dev
      BY <1>a, <2>1 DEF Ages
    <3> QED BY <3>1, <3>2, <3>3, <3>4 DEF TypeOK, Vals
  <2>4. chg' = signed'
    BY <1>0, <2>1
  <2>5. \A k \in Keys, a \in Ages : spent'[k][a] <= chg'[k][a]
    <3> SUFFICES ASSUME NEW k \in Keys, NEW a \in Ages PROVE spent'[k][a] <= chg'[k][a]
      OBVIOUS
    <3>1. spent'[k] = Shift(spent[k]) /\ chg'[k] = Shift(chg[k])
      BY <2>1
    <3>2. spent[k] \in Vals /\ chg[k] \in Vals
      BY <1>a
    <3>3. CASE a = 0
      BY <2>s, <3>1, <3>2, <3>3
    <3>4. CASE a # 0
      <4>1. a \in 1..(W - 1) /\ a - 1 \in Ages
        BY <3>4 DEF Ages
      <4>2. spent'[k][a] = spent[k][a - 1] /\ chg'[k][a] = chg[k][a - 1]
        BY <2>s, <3>1, <3>2, <4>1
      <4> QED BY <1>0, <4>1, <4>2
    <3> QED BY <3>3, <3>4
  <2>6. \A k \in Keys : Sum(spent'[k]) <= Sum(spent[k]) /\ Sum(spent'[k]) \in Nat
    <3> SUFFICES ASSUME NEW k \in Keys PROVE Sum(spent'[k]) <= Sum(spent[k]) /\ Sum(spent'[k]) \in Nat
      OBVIOUS
    <3>1. spent'[k] = Shift(spent[k]) /\ spent[k] \in Vals
      BY <1>a, <2>1
    <3> QED BY <2>t, <3>1
  <2>7. \A k \in Keys : cert'[k] = NotYet => Sum(spent'[k]) = 0
    <3> SUFFICES ASSUME NEW k \in Keys, cert'[k] = NotYet PROVE Sum(spent'[k]) = 0
      OBVIOUS
    <3>1. cert[k] = NotYet
      BY <1>a, <2>1 DEF Old, NotYet
    <3>2. Sum(spent[k]) = 0
      BY <1>0, <3>1
    <3> QED BY <2>6, <3>2
  <2>8. \A k \in Keys : KBudget(k) <= KBudget(k)' /\ KBudget(k)' \in Nat
    <3> SUFFICES ASSUME NEW k \in Keys PROVE KBudget(k) <= KBudget(k)' /\ KBudget(k)' \in Nat
      OBVIOUS
    <3>1. KBudget(k)' = IF cert'[k] >= 0 THEN ProbBudget ELSE Budget
      BY DEF KBudget, OnProbation, Design
    <3>2. KBudget(k) = IF cert[k] >= 0 THEN ProbBudget ELSE Budget
      BY <1>b
    <3>3. cert[k] < 0 => cert'[k] = cert[k]
      BY <1>a, <2>1 DEF Old, NotYet
    <3>4. cert[k] \in Int
      BY <1>a DEF Old, NotYet
    <3> QED BY <3>1, <3>2, <3>3, <3>4
  <2>9. \A k \in Keys : Sum(spent'[k]) <= KBudget(k)'
    <3> SUFFICES ASSUME NEW k \in Keys PROVE Sum(spent'[k]) <= KBudget(k)'
      OBVIOUS
    <3>1. Sum(spent'[k]) <= Sum(spent[k]) /\ Sum(spent'[k]) \in Nat /\ Sum(spent[k]) \in Nat
      BY <2>6, <1>c
    <3>2. Sum(spent[k]) <= KBudget(k) /\ KBudget(k) \in Nat
      BY <1>0, <1>b
    <3>3. KBudget(k) <= KBudget(k)' /\ KBudget(k)' \in Nat
      BY <2>8
    <3> QED BY <3>1, <3>2, <3>3
  <2>10. \A g \in Gs : GInv(g)'
    <3> SUFFICES ASSUME NEW g \in Gs PROVE GInv(g)'
      OBVIOUS
    <3>1. rch'[g] = Shift(rch[g]) /\ rch[g] \in Vals /\ rchC'[g] = Shift(rchC[g]) /\ rchC[g] \in Vals
      BY <1>a, <2>1
    <3>2. Sum(rchC'[g]) <= Sum(rchC[g]) /\ rchC'[g] \in Vals
      BY <2>t, <3>1
    <3>3. \A a \in Ages : rchC'[g][a] <= rch'[g][a]
      <4> SUFFICES ASSUME NEW a \in Ages PROVE rchC'[g][a] <= rch'[g][a]
        OBVIOUS
      <4>1. CASE a = 0
        BY <2>s, <3>1, <4>1
      <4>2. CASE a # 0
        <5>1. a \in 1..(W - 1) /\ a - 1 \in Ages
          BY <4>2 DEF Ages
        <5>2. rchC'[g][a] = rchC[g][a - 1] /\ rch'[g][a] = rch[g][a - 1]
          BY <2>s, <3>1, <5>1
        <5>3. rchC[g][a - 1] <= rch[g][a - 1]
          BY <1>0, <5>1 DEF GInv
        <5> QED BY <5>2, <5>3
      <4> QED BY <4>1, <4>2
    <3>4. \A t \in {census'[g][a] : a \in Ages} \cup {NowCount(g)'} :
             \E s \in {census[g][a] : a \in Ages} \cup {NowCount(g)} : s <= t
      <4>1. \A a \in Ages : census'[g][a] = IF a = 0 THEN NowCount(g) ELSE census[g][a - 1]
        BY <2>1
      <4>2. \A a \in Ages : a # 0 => a - 1 \in Ages /\ census[g][a - 1] \in Nat
        BY <1>a DEF Ages
      <4>3. NowCount(g)' = NowCount(g) /\ NowCount(g) \in Nat
        BY <2>2
      <4> SUFFICES ASSUME NEW t \in {census'[g][a] : a \in Ages} \cup {NowCount(g)'}
                   PROVE \E s \in {census[g][a] : a \in Ages} \cup {NowCount(g)} : s <= t
        OBVIOUS
      <4>4. CASE t = NowCount(g)'
        BY <4>3, <4>4
      <4>5. CASE \E a \in Ages : t = census'[g][a]
        <5>1. PICK a \in Ages : t = census'[g][a]
          BY <4>5
        <5>2. CASE a = 0
          BY <4>1, <4>3, <5>1, <5>2
        <5>3. CASE a # 0
          <6>1. a - 1 \in Ages /\ census[g][a - 1] \in Nat /\ t = census[g][a - 1]
            BY <4>1, <4>2, <5>1, <5>3
          <6>2. census[g][a - 1] \in {census[g][x] : x \in Ages}
            BY <6>1
          <6> QED BY <6>1, <6>2, SMTT(30)
        <5> QED BY <5>2, <5>3, SMTT(30)
      <4> QED BY <4>4, <4>5
    <3>7. census' \in [Gs -> [Ages -> 0..Cardinality(Dev)]] /\ reg' \subseteq Dev /\ TypeOK
      BY <1>0, <2>3 DEF TypeOK
    <3>5. DesignSize(g) <= DesignSize(g)' /\ DesignSize(g) \in Nat /\ DesignSize(g)' \in Nat
      BY <3>4, <3>7, SizeGrows, IsaT(120)
    <3>6. GInv(g)
      BY <1>0
    <3> QED BY <3>1, <3>2, <3>3, <3>5, <3>6, GroupKeep
  <2> QED BY <2>3, <2>4, <2>5, <2>7, <2>9, <2>10 DEF IInv
<1>2. ASSUME NEW d \in Dev, Register(d) PROVE IInv'
  <2>1. reg' = reg \cup {d} /\ UNCHANGED <<phase, census, cert, chg, rch, rk, rchC, signed, spent>>
    BY <1>2 DEF Register
  <2>2. TypeOK'
    BY <1>0, <1>a, <2>1 DEF TypeOK
  <2>3. \A g \in Gs : NowCount(g) <= NowCount(g)' /\ NowCount(g) \in Nat
    <3> SUFFICES ASSUME NEW g \in Gs PROVE NowCount(g) <= NowCount(g)' /\ NowCount(g) \in Nat
      OBVIOUS
    <3>1. reg \cap Grp(g) \subseteq reg' \cap Grp(g) /\ reg' \cap Grp(g) \subseteq Dev
      BY <1>a, <2>1
    <3>2. IsFiniteSet(reg' \cap Grp(g))
      BY <3>1, FS_Subset
    <3>3. Cardinality(reg \cap Grp(g)) <= Cardinality(reg' \cap Grp(g))
      BY <3>1, <3>2, FS_Subset
    <3>4. Cardinality(reg \cap Grp(g)) \in Nat /\ Cardinality(reg' \cap Grp(g)) \in Nat
      BY <3>1, <3>2, FS_Subset, FS_CardinalityType
    <3> QED BY <2>1, <3>3, <3>4 DEF NowCount
  <2>4. \A g \in Gs : GInv(g)'
    <3> SUFFICES ASSUME NEW g \in Gs PROVE GInv(g)'
      OBVIOUS
    <3>0. \A a \in Ages : census'[g][a] = census[g][a] /\ census[g][a] \in Nat
      BY <1>a, <2>1
    <3>1. \A t \in {census'[g][a] : a \in Ages} \cup {NowCount(g)'} :
             \E s \in {census[g][a] : a \in Ages} \cup {NowCount(g)} : s <= t
      BY <3>0, <2>3
    <3>7. census' \in [Gs -> [Ages -> 0..Cardinality(Dev)]] /\ reg' \subseteq Dev /\ TypeOK
      BY <1>0, <2>2 DEF TypeOK
    <3>2. DesignSize(g) <= DesignSize(g)' /\ DesignSize(g) \in Nat /\ DesignSize(g)' \in Nat
      BY <3>1, <3>7, SizeGrows, IsaT(120)
    <3>3. rchC'[g] = rchC[g] /\ rch'[g] = rch[g] /\ rchC[g] \in Vals /\ Sum(rchC[g]) \in Nat
      BY <1>a, <1>d, <2>1
    <3>6. rchC'[g] \in Vals /\ Sum(rchC'[g]) <= Sum(rchC[g])
      BY <3>3
    <3>4. \A a \in Ages : rchC'[g][a] <= rch'[g][a]
      BY <1>0, <3>3 DEF GInv
    <3>5. GInv(g)
      BY <1>0
    <3> QED BY <3>2, <3>3, <3>4, <3>5, <3>6, GroupKeep
  <2>5. \A k \in Keys : KBudget(k)' = KBudget(k)
    BY <2>1 DEF KBudget, OnProbation
  <2> QED BY <1>0, <2>1, <2>2, <2>4, <2>5 DEF IInv
<1>3. ASSUME NEW k \in Keys, Certify(k) PROVE IInv'
  <2>1. cert[k] = NotYet /\ cert' = [cert EXCEPT ![k] = 0]
        /\ UNCHANGED <<phase, reg, census, chg, rch, rk, rchC, signed, spent>>
    BY <1>3 DEF Certify
  <2>2. TypeOK'
    BY <1>0, <1>a, <2>1 DEF TypeOK
  <2>3. \A j \in Keys : Sum(spent'[j]) <= KBudget(j)'
    <3>1. \A j \in Keys : KBudget(j)' = IF cert'[j] >= 0 THEN ProbBudget ELSE Budget
      BY DEF KBudget, OnProbation, Design
    <3>2. Sum(spent[k]) = 0
      BY <1>0, <2>1
    <3> QED BY <1>0, <1>a, <1>b, <2>1, <3>1, <3>2 DEF NotYet
  <2>4. \A j \in Keys : cert'[j] = NotYet => Sum(spent'[j]) = 0
    BY <1>0, <1>a, <2>1 DEF NotYet
  <2>5. \A g \in Gs : GInv(g)'
    BY <1>0, <2>1 DEF GInv, DesignCapped, DesignCap, DesignSize, NowCount
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4, <2>5 DEF IInv
<1>4. ASSUME NEW k \in Keys, BadSignature(k) PROVE IInv'
  BY <1>4 DEF BadSignature, Design
<1>5. ASSUME NEW k \in Keys, NEW d \in Dev, NEW v \in BOOLEAN, Request(k, d, v) PROVE IInv'
  <2> DEFINE room == Sum(chg[k]) + 1 <= KBudget(k)
             capOK == \A g \in Gs : d \in Grp(g) /\ DesignCapped(g) => Sum(rch[g]) + 1 <= DesignCap(g)
             ok == room /\ v /\ capOK
  \* With the design, the Command Center counts over the whole window, all keys together, with the
  \* size from the census.
  <2>0. /\ Win(chg[k]) = Sum(chg[k])
        /\ \A g \in Gs : GroupUse(g, k) = Sum(rch[g]) /\ Cap(g) = DesignCap(g) /\ Capped(g) = DesignCapped(g)
    BY DEF Win, GroupUse, Cap, Size, DesignCap, Capped, DesignCapped, Design
  <2>1. /\ cert[k] # NotYet /\ d \in reg
        /\ LET room0 == Win(chg[k]) + 1 <= KBudget(k)
               capOK0 == \A g \in Gs : d \in Grp(g) /\ Capped(g) => GroupUse(g, k) + 1 <= Cap(g)
               ok0 == room0 /\ v /\ capOK0
           IN /\ chg' = IF ok0 \/ ~CheckThenLog THEN [chg EXCEPT ![k] = AddNow(@)] ELSE chg
              /\ signed' = [signed EXCEPT ![k] = AddNow(@)]
              /\ spent' = IF room0 THEN [spent EXCEPT ![k] = AddNow(@)] ELSE spent
              /\ rch' = IF ok0 THEN [g \in Gs |-> IF d \in Grp(g) THEN AddNow(rch[g]) ELSE rch[g]] ELSE rch
              /\ rchC' = IF ok0 THEN [g \in Gs |-> IF d \in Grp(g) /\ DesignCapped(g) THEN AddNow(rchC[g]) ELSE rchC[g]]
                         ELSE rchC
        /\ UNCHANGED <<phase, reg, census, cert>>
    BY <1>5 DEF Request
  <2>a. /\ chg' = [chg EXCEPT ![k] = AddNow(@)]
        /\ spent' = IF room THEN [spent EXCEPT ![k] = AddNow(@)] ELSE spent
        /\ rch' = IF ok THEN [g \in Gs |-> IF d \in Grp(g) THEN AddNow(rch[g]) ELSE rch[g]] ELSE rch
        /\ rchC' = IF ok THEN [g \in Gs |-> IF d \in Grp(g) /\ DesignCapped(g) THEN AddNow(rchC[g]) ELSE rchC[g]]
                   ELSE rchC
    <3>1. room <=> Win(chg[k]) + 1 <= KBudget(k)
      BY <2>0
    <3>2. capOK <=> \A g \in Gs : d \in Grp(g) /\ Capped(g) => GroupUse(g, k) + 1 <= Cap(g)
      BY <2>0
    <3> HIDE DEF room, capOK
    <3> QED BY <2>1, <3>1, <3>2 DEF Design
  <2>2. AddNow(chg[k]) \in Vals /\ AddNow(spent[k]) \in Vals /\ AddNow(signed[k]) \in Vals
        /\ \A g \in Gs : AddNow(rch[g]) \in Vals /\ AddNow(rchC[g]) \in Vals
    BY <1>a, SumAddNow
  <2>3. TypeOK'
    <3>1. chg' \in [Keys -> Vals] /\ signed' \in [Keys -> Vals]
      BY <1>a, <2>1, <2>a, <2>2
    <3>2. spent' \in [Keys -> Vals]
      <4>1. CASE room
        BY <1>a, <2>a, <2>2, <4>1
      <4>2. CASE ~room
        BY <1>a, <2>a, <4>2
      <4> QED BY <4>1, <4>2
    <3>3. rch' \in [Gs -> Vals]
      <4>1. CASE ok
        BY <1>a, <2>a, <2>2, <4>1
      <4>2. CASE ~ok
        BY <1>a, <2>a, <4>2
      <4> QED BY <4>1, <4>2
    <3>4. UNCHANGED <<phase, reg, census, cert>>
      BY <2>1
    <3>5. rchC' \in [Gs -> Vals]
      <4>1. CASE ok
        BY <1>a, <2>a, <2>2, <4>1
      <4>2. CASE ~ok
        BY <1>a, <2>a, <4>2
      <4> QED BY <4>1, <4>2
    <3> HIDE DEF room, capOK, ok
    <3> QED BY <1>a, <3>1, <3>2, <3>3, <3>4, <3>5 DEF TypeOK, Vals
  <2>4. chg' = signed'
    BY <1>0, <2>1, <2>a
  <2>5. \A j \in Keys, a \in Ages : spent'[j][a] <= chg'[j][a]
    BY <1>0, <1>a, <2>1, <2>a DEF AddNow, Inc, Vals, Ages
  <2>6. \A j \in Keys : KBudget(j)' = KBudget(j)
    BY <2>1 DEF KBudget, OnProbation
  <2>7. \A j \in Keys : Sum(spent'[j]) <= KBudget(j)'
    <3> SUFFICES ASSUME NEW j \in Keys PROVE Sum(spent'[j]) <= KBudget(j)
      BY <2>6
    <3>1. CASE j = k /\ room
      <4>1. spent'[j] = AddNow(spent[k])
        BY <1>a, <2>a, <3>1
      <4>2. Sum(spent[k]) <= Sum(chg[k])
        BY <1>0, <1>a, SumMono
      <4>3. Sum(AddNow(spent[k])) <= Sum(spent[k]) + 1 /\ Sum(AddNow(spent[k])) \in Nat
        BY <1>a, <2>2, SumAddNow, SumNat
      <4>4. Sum(chg[k]) + 1 <= KBudget(k) /\ KBudget(k) \in Nat
        BY <3>1, <1>b
      <4>5. Sum(spent[k]) \in Nat /\ Sum(chg[k]) \in Nat
        BY <1>c
      <4> HIDE DEF room
      <4> QED BY <3>1, <4>1, <4>2, <4>3, <4>4, <4>5
    <3>2. CASE ~(j = k /\ room)
      BY <1>0, <1>a, <2>a, <3>2
    <3> QED BY <3>1, <3>2
  <2>8. \A j \in Keys : cert'[j] = NotYet => Sum(spent'[j]) = 0
    BY <1>0, <1>a, <2>1, <2>a
  <2>9. \A g \in Gs : GInv(g)'
    <3> SUFFICES ASSUME NEW g \in Gs PROVE GInv(g)'
      OBVIOUS
    <3>0. DesignSize(g)' = DesignSize(g) /\ DesignCapped(g)' = DesignCapped(g) /\ DesignCap(g)' = DesignCap(g)
      BY <2>1 DEF DesignCapped, DesignCap, DesignSize, NowCount
    <3>a. \A a \in Ages : rchC[g][a] <= rch[g][a]
      BY <1>0 DEF GInv
    <3>1. CASE ok /\ d \in Grp(g) /\ DesignCapped(g)
      <4>1. rch'[g] = AddNow(rch[g]) /\ rchC'[g] = AddNow(rchC[g])
        BY <2>a, <3>1
      <4>2. Sum(AddNow(rchC[g])) <= Sum(rchC[g]) + 1 /\ Sum(AddNow(rchC[g])) \in Nat
        BY <1>a, <2>2, SumAddNow, SumNat
      <4>3. Sum(rchC[g]) <= Sum(rch[g])
        BY <1>a, <3>a, SumMono
      <4>4. Sum(rch[g]) + 1 <= DesignCap(g)
        BY <3>1
      <4>5. Sum(rchC'[g]) <= DesignCap(g)'
        BY <1>d, <3>0, <4>1, <4>2, <4>3, <4>4
      <4>6. \A a \in Ages : rchC'[g][a] <= rch'[g][a]
        BY <1>a, <3>a, <4>1 DEF AddNow, Inc, Vals, Ages
      <4> QED BY <3>0, <3>1, <4>5, <4>6 DEF GInv
    <3>2. CASE ok /\ d \in Grp(g) /\ ~DesignCapped(g)
      <4>1. rch'[g] = AddNow(rch[g]) /\ rchC'[g] = rchC[g]
        BY <2>a, <3>2
      <4>2. \A a \in Ages : rchC'[g][a] <= rch'[g][a]
        BY <1>a, <3>a, <4>1 DEF AddNow, Inc, Vals, Ages
      <4> QED BY <1>0, <3>0, <4>1, <4>2 DEF GInv
    <3>3. CASE ~(ok /\ d \in Grp(g))
      <4>1. rch'[g] = rch[g] /\ rchC'[g] = rchC[g]
        BY <2>a, <3>3
      <4> QED BY <1>0, <3>0, <3>a, <4>1 DEF GInv
    <3> QED BY <3>1, <3>2, <3>3
  <2> QED BY <2>3, <2>4, <2>5, <2>7, <2>8, <2>9 DEF IInv
<1>6. CASE UNCHANGED vars
  BY <1>0, <1>6 DEF vars, IInv, TypeOK, KBudget, OnProbation, GInv, DesignCapped, DesignCap, DesignSize, NowCount
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6 DEF Next

LEMMA Properties == ASSUME Design, Consts, IInv
                    PROVE GroupCapped /\ KeyBudgetWithAttempts /\ AttemptsLogged /\ HonestKeyNotStarved
                          /\ ProbationHeld /\ Inv
<1> USE DEF Consts
<1>1. \A k \in Keys : KBudget(k) = IF OnProbation(k) THEN ProbBudget ELSE Budget
  BY DEF KBudget, Design
<1>2. \A k \in Keys : Sum(spent[k]) \in Nat
  BY SumNat DEF IInv, TypeOK, Vals
<1>3. GroupCapped
  BY DEF IInv, GInv, GroupCapped
<1>4. KeyBudgetWithAttempts /\ ProbationHeld
  BY <1>1, <1>2 DEF IInv, KeyBudgetWithAttempts, ProbationHeld
<1>5. AttemptsLogged /\ HonestKeyNotStarved /\ Inv
  BY DEF IInv, GInv, TypeOK, AttemptsLogged, HonestKeyNotStarved, Inv
<1> QED BY <1>3, <1>4, <1>5

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](GroupCapped /\ KeyBudgetWithAttempts /\ AttemptsLogged /\ HonestKeyNotStarved
                                   /\ ProbationHeld /\ Inv)
<1>1. IInv => GroupCapped /\ KeyBudgetWithAttempts /\ AttemptsLogged /\ HonestKeyNotStarved /\ ProbationHeld /\ Inv
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
