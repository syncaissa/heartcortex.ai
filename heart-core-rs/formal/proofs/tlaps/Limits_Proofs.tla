---------------------------- MODULE Limits_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Limits.tla: the limits on one signer's wide cuts.            *)
(*                                                                         *)
(* TLC checks four cut IDs with a lapse time of 1 and a window of 2. These *)
(* proofs hold for any number of cut IDs, any lapse time, window and       *)
(* number of lasting cuts allowed, and every order of events:              *)
(*   OneLasting        at most one lasting wide cut from the signer is in  *)
(*                     force;                                              *)
(*   FewLasting        at most MaxLasting lasting wide cuts from it are in *)
(*                     the window;                                         *)
(*   OneUnlogged       at most one wide cut from it was obeyed without its *)
(*                     log in the window;                                  *)
(*   ProvisionalFades  a provisional cut never outlives its lapse time.    *)
(* This is part 3 of the Sannata bounded-harm theorem: on each device, a   *)
(* stolen signer key gets at most these cuts.                              *)
(***************************************************************************)
EXTENDS Limits, FiniteSetTheorems, TLAPS

Design == ~SkipRecheck /\ ~UpgradeSetsLogged

Consts == N \in Nat /\ LapseT \in Nat /\ Window \in Nat /\ MaxLasting \in Nat

Status == {"none", "lasting", "provLog", "provLimit", "lifted", "lapsedLog", "lapsedFinal"}
Rec == [has : BOOLEAN, logged : BOOLEAN, lasting : BOOLEAN]

TypeOK ==
    /\ status \in [Ids -> Status]
    /\ rec \in [Ids -> Rec]
    /\ age \in [Ids -> Nat]
    /\ held \in [Ids -> Nat]
    /\ unl \in [Ids -> BOOLEAN]

WinLast == {c \in Ids : InWindow(c) /\ rec[c].lasting}
Others(c) == {d \in Ids \ {c} : InWindow(d) /\ rec[d].lasting}

\* The inductive invariant. Beyond the types: a cut never seen has no record and was not obeyed
\* unlogged; a cut obeyed unlogged keeps a record that says so; and the limits as pairs and counts.
Inv ==
    /\ TypeOK
    /\ \A c \in Ids : status[c] = "none" => ~rec[c].has /\ ~unl[c]
    /\ \A c \in Ids : unl[c] => rec[c].has /\ ~rec[c].logged
    /\ \A c, d \in Ids : status[c] = "lasting" /\ status[d] = "lasting" => c = d
    /\ \A c, d \in Ids : InWindow(c) /\ unl[c] /\ InWindow(d) /\ unl[d] => c = d
    /\ Cardinality(WinLast) <= MaxLasting
    /\ ProvisionalFades

-----------------------------------------------------------------------------
\* Counting, on subsets of the finite set Ids.

LEMMA IdsFinite == Consts => IsFiniteSet(Ids)
  BY FS_Interval DEF Consts, Ids

LEMMA AtMostOne == ASSUME Consts, NEW S \in SUBSET Ids, \A a, b \in S : a = b
                   PROVE  Cardinality(S) <= 1
<1>1. IsFiniteSet(S)
  BY IdsFinite, FS_Subset
<1>2. CASE S = {}
  BY <1>2, FS_EmptySet
<1>3. CASE S # {}
  <2>1. PICK a \in S : TRUE
    BY <1>3
  <2>2. S \in SUBSET {a}
    OBVIOUS
  <2> QED BY <2>2, FS_Subset, FS_Singleton
<1> QED BY <1>2, <1>3

LEMMA SizeNat == ASSUME Consts, NEW S \in SUBSET Ids PROVE IsFiniteSet(S) /\ Cardinality(S) \in Nat
  BY IdsFinite, FS_Subset, FS_CardinalityType

LEMMA Smaller == ASSUME Consts, NEW S \in SUBSET Ids, NEW T \in SUBSET Ids, S \subseteq T
                 PROVE  Cardinality(S) <= Cardinality(T) /\ Cardinality(S) \in Nat /\ Cardinality(T) \in Nat
  BY IdsFinite, FS_Subset, SizeNat

LEMMA OneMore == ASSUME Consts, NEW S \in SUBSET Ids, NEW T \in SUBSET Ids, NEW c \in Ids, S \subseteq T \cup {c}
                 PROVE  Cardinality(S) <= Cardinality(T) + 1 /\ Cardinality(S) \in Nat
<1>1. IsFiniteSet(T)
  BY IdsFinite, FS_Subset
<1>2. IsFiniteSet(T \cup {c}) /\ Cardinality(T \cup {c}) <= Cardinality(T) + 1
  BY <1>1, FS_AddElement, FS_CardinalityType
<1>3. S \in SUBSET (T \cup {c})
  OBVIOUS
<1>4. Cardinality(S) <= Cardinality(T \cup {c})
  BY <1>2, <1>3, FS_Subset
<1>5. Cardinality(S) \in Nat /\ Cardinality(T) \in Nat /\ Cardinality(T \cup {c}) \in Nat
  BY <1>1, <1>2, SizeNat, FS_CardinalityType
<1> QED BY <1>2, <1>4, <1>5

\* The count bound after a step: the set of lasting cuts in the window either shrinks, or grows by
\* the cut c when fewer than MaxLasting others were there.
LEMMA FewStep == ASSUME Consts, Inv, MaxLasting \in Nat,
                        WinLast' \in SUBSET Ids,
                        \/ WinLast' \subseteq WinLast
                        \/ \E c \in Ids : WinLast' \subseteq Others(c) \cup {c} /\ Cardinality(Others(c)) < MaxLasting
                 PROVE  Cardinality(WinLast') <= MaxLasting
<1>1. WinLast \in SUBSET Ids
  BY DEF WinLast
<1>2. CASE WinLast' \subseteq WinLast
  <2>1. Cardinality(WinLast') <= Cardinality(WinLast) /\ Cardinality(WinLast') \in Nat /\ Cardinality(WinLast) \in Nat
    BY <1>1, <1>2, Smaller
  <2> QED BY <2>1 DEF Inv
<1>3. CASE \E c \in Ids : WinLast' \subseteq Others(c) \cup {c} /\ Cardinality(Others(c)) < MaxLasting
  <2>1. PICK c \in Ids : WinLast' \subseteq Others(c) \cup {c} /\ Cardinality(Others(c)) < MaxLasting
    BY <1>3
  <2>2. Others(c) \in SUBSET Ids
    BY DEF Others
  <2>3. Cardinality(Others(c)) \in Nat
    BY <2>2, IdsFinite, FS_Subset, FS_CardinalityType
  <2>4. Cardinality(WinLast') <= Cardinality(Others(c)) + 1 /\ Cardinality(WinLast') \in Nat
    BY <2>1, <2>2, OneMore
  <2> QED BY <2>1, <2>3, <2>4
<1> QED BY <1>2, <1>3

-----------------------------------------------------------------------------

LEMMA InitInv == Consts /\ Init => Inv
<1> SUFFICES ASSUME Consts, Init PROVE Inv
  OBVIOUS
<1>1. WinLast = {}
  BY DEF Init, WinLast, InWindow, NoRec
<1>2. Cardinality(WinLast) <= MaxLasting
  BY <1>1, FS_EmptySet DEF Consts
<1>3. TypeOK
  BY DEF Init, TypeOK, NoRec, Status, Rec
<1>4. ProvisionalFades
  BY DEF Init, ProvisionalFades, Prov
<1>5. /\ \A c \in Ids : status[c] = "none" => ~rec[c].has /\ ~unl[c]
      /\ \A c \in Ids : unl[c] => rec[c].has /\ ~rec[c].logged
      /\ \A c, d \in Ids : status[c] = "lasting" /\ status[d] = "lasting" => c = d
      /\ \A c, d \in Ids : InWindow(c) /\ unl[c] /\ InWindow(d) /\ unl[d] => c = d
  BY DEF Init, NoRec, InWindow
<1> QED BY <1>2, <1>3, <1>4, <1>5 DEF Inv

LEMMA StepInv == ASSUME Design, Consts, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Design, Consts, TypeOK, Status, Rec, Prov, InForce, Ids
<1>0. /\ \A c, d \in Ids : status[c] = "lasting" /\ status[d] = "lasting" => c = d
      /\ \A c, d \in Ids : InWindow(c) /\ unl[c] /\ InWindow(d) /\ unl[d] => c = d
      /\ \A c \in Ids : status[c] = "none" => ~rec[c].has /\ ~unl[c]
      /\ \A c \in Ids : unl[c] => rec[c].has /\ ~rec[c].logged
      /\ TypeOK /\ Cardinality(WinLast) <= MaxLasting /\ ProvisionalFades
  BY DEF Inv
<1>1. CASE Tick
  <2>1. TypeOK'
    BY <1>0, <1>1 DEF Tick
  <2>2. \A c \in Ids : InWindow(c)' => InWindow(c)
    BY <1>0, <1>1 DEF Tick, InWindow
  <2>3. WinLast' \subseteq WinLast
    BY <1>1, <2>2 DEF Tick, WinLast
  <2>4. Cardinality(WinLast') <= MaxLasting
    BY <2>3, FewStep DEF WinLast
  <2>5. ProvisionalFades'
    BY <1>0, <1>1 DEF Tick, ProvisionalFades
  <2> QED BY <1>0, <1>1, <2>1, <2>2, <2>4, <2>5 DEF Tick, Inv
<1>2. ASSUME NEW c \in Ids, Lapse(c) PROVE Inv'
  <2>1. WinLast' = WinLast
    BY <1>2 DEF Lapse, WinLast, InWindow
  <2> QED BY <1>0, <1>2, <2>1 DEF Lapse, Inv, InWindow, ProvisionalFades
<1>3. ASSUME NEW c \in Ids, Lift(c) PROVE Inv'
  <2>1. WinLast' = WinLast
    BY <1>3 DEF Lift, WinLast, InWindow
  <2> QED BY <1>0, <1>3, <2>1 DEF Lift, Inv, InWindow, ProvisionalFades
<1>4. ASSUME NEW c \in Ids, ArriveUnlogged(c) PROVE Inv'
  <2>1. /\ status[c] = "none" /\ UnloggedOK(c)
        /\ status' = [status EXCEPT ![c] = "provLog"]
        /\ rec' = [rec EXCEPT ![c] = [has |-> TRUE, logged |-> FALSE, lasting |-> FALSE]]
        /\ age' = [age EXCEPT ![c] = 0] /\ held' = [held EXCEPT ![c] = 0]
        /\ unl' = [unl EXCEPT ![c] = TRUE]
    BY <1>4 DEF ArriveUnlogged
  <2>2. TypeOK'
    BY <1>0, <2>1
  <2>3. WinLast' \subseteq WinLast
    BY <1>0, <2>1 DEF WinLast, InWindow
  <2>4. Cardinality(WinLast') <= MaxLasting
    BY <2>3, FewStep DEF WinLast
  <2>5. (\A a, b \in Ids : InWindow(a) /\ unl[a] /\ InWindow(b) /\ unl[b] => a = b)'
    BY <1>0, <2>1 DEF UnloggedOK, InWindow
  <2>6. (\A a, b \in Ids : status[a] = "lasting" /\ status[b] = "lasting" => a = b)'
    BY <1>0, <2>1
  <2>7. (\A a \in Ids : status[a] = "none" => ~rec[a].has /\ ~unl[a])'
    BY <1>0, <2>1
  <2>8. (\A a \in Ids : unl[a] => rec[a].has /\ ~rec[a].logged)'
    BY <1>0, <2>1
  <2>9. ProvisionalFades'
    BY <1>0, <2>1 DEF ProvisionalFades
  <2> QED BY <2>2, <2>4, <2>5, <2>6, <2>7, <2>8, <2>9 DEF Inv
<1>5. ASSUME NEW c \in Ids, ArriveLogged(c) PROVE Inv'
  <2>1. CASE /\ status[c] = "provLog"
             /\ SkipRecheck \/ LastingOK(c)
             /\ status' = [status EXCEPT ![c] = "lasting"]
             /\ rec' = [rec EXCEPT ![c].lasting = TRUE, ![c].logged = IF UpgradeSetsLogged THEN TRUE ELSE @]
             /\ UNCHANGED <<age, held, unl>>
    <3>1. LastingOK(c)
      BY <2>1
    <3>2. rec' = [rec EXCEPT ![c].lasting = TRUE]
      BY <2>1, <1>0
    <3>3. TypeOK'
      BY <1>0, <2>1, <3>2
    <3>4. WinLast' \subseteq Others(c) \cup {c} /\ Cardinality(Others(c)) < MaxLasting
      BY <1>0, <2>1, <3>1, <3>2 DEF WinLast, Others, InWindow, LastingOK
    <3>5. Cardinality(WinLast') <= MaxLasting
      BY <3>4, FewStep DEF WinLast
    <3>6. (\A a, b \in Ids : status[a] = "lasting" /\ status[b] = "lasting" => a = b)'
      BY <1>0, <2>1, <3>1 DEF LastingOK
    <3>7. (\A a, b \in Ids : InWindow(a) /\ unl[a] /\ InWindow(b) /\ unl[b] => a = b)'
      BY <1>0, <2>1, <3>2 DEF InWindow
    <3>8. (\A a \in Ids : status[a] = "none" => ~rec[a].has /\ ~unl[a])'
      BY <1>0, <2>1, <3>2
    <3>9. (\A a \in Ids : unl[a] => rec[a].has /\ ~rec[a].logged)'
      BY <1>0, <2>1, <3>2
    <3>10. ProvisionalFades'
      BY <1>0, <2>1 DEF ProvisionalFades
    <3> QED BY <3>3, <3>5, <3>6, <3>7, <3>8, <3>9, <3>10 DEF Inv
  <2>2. CASE /\ status[c] \in {"none", "lapsedLog"}
             /\ LET ok == LastingOK(c) IN
                /\ status' = [status EXCEPT ![c] = IF ok THEN "lasting" ELSE "provLimit"]
                /\ rec' = [rec EXCEPT ![c] = IF @.has THEN [@ EXCEPT !.lasting = @ \/ ok]
                                             ELSE [has |-> TRUE, logged |-> TRUE, lasting |-> ok]]
                /\ age' = IF rec[c].has THEN age ELSE [age EXCEPT ![c] = 0]
                /\ held' = [held EXCEPT ![c] = 0]
                /\ UNCHANGED unl
    <3>1. CASE LastingOK(c)
      <4>1. /\ status' = [status EXCEPT ![c] = "lasting"]
            /\ rec' = [rec EXCEPT ![c] = IF rec[c].has THEN [rec[c] EXCEPT !.lasting = TRUE]
                                         ELSE [has |-> TRUE, logged |-> TRUE, lasting |-> TRUE]]
            /\ age' = IF rec[c].has THEN age ELSE [age EXCEPT ![c] = 0]
            /\ held' = [held EXCEPT ![c] = 0] /\ unl' = unl
        BY <2>2, <3>1
      <4>2. TypeOK'
        BY <1>0, <4>1
      <4>3. WinLast' \subseteq Others(c) \cup {c} /\ Cardinality(Others(c)) < MaxLasting
        BY <1>0, <3>1, <4>1 DEF WinLast, Others, InWindow, LastingOK
      <4>4. Cardinality(WinLast') <= MaxLasting
        BY <4>3, FewStep DEF WinLast
      <4>5. (\A a, b \in Ids : status[a] = "lasting" /\ status[b] = "lasting" => a = b)'
        BY <1>0, <3>1, <4>1 DEF LastingOK
      <4>6. (\A a, b \in Ids : InWindow(a) /\ unl[a] /\ InWindow(b) /\ unl[b] => a = b)'
        BY <1>0, <2>2, <4>1 DEF InWindow
      <4>7. (\A a \in Ids : status[a] = "none" => ~rec[a].has /\ ~unl[a])'
        BY <1>0, <4>1
      <4>8. (\A a \in Ids : unl[a] => rec[a].has /\ ~rec[a].logged)'
        BY <1>0, <2>2, <4>1
      <4>9. ProvisionalFades'
        BY <1>0, <4>1 DEF ProvisionalFades
      <4> QED BY <4>2, <4>4, <4>5, <4>6, <4>7, <4>8, <4>9 DEF Inv
    <3>2. CASE ~LastingOK(c)
      <4>1. /\ status' = [status EXCEPT ![c] = "provLimit"]
            /\ rec' = [rec EXCEPT ![c] = IF rec[c].has THEN [rec[c] EXCEPT !.lasting = rec[c].lasting \/ LastingOK(c)]
                                         ELSE [has |-> TRUE, logged |-> TRUE, lasting |-> LastingOK(c)]]
            /\ age' = IF rec[c].has THEN age ELSE [age EXCEPT ![c] = 0]
            /\ held' = [held EXCEPT ![c] = 0] /\ unl' = unl
        BY <2>2, <3>2
      <4>0. LastingOK(c) = FALSE
        BY <3>2 DEF LastingOK
      <4>2. TypeOK'
        BY <1>0, <4>0, <4>1
      <4>3. WinLast' \subseteq WinLast
        BY <1>0, <3>2, <4>1 DEF WinLast, InWindow
      <4>4. Cardinality(WinLast') <= MaxLasting
        BY <4>3, FewStep DEF WinLast
      <4>5. (\A a, b \in Ids : status[a] = "lasting" /\ status[b] = "lasting" => a = b)'
        BY <1>0, <4>1
      <4>6. (\A a, b \in Ids : InWindow(a) /\ unl[a] /\ InWindow(b) /\ unl[b] => a = b)'
        BY <1>0, <2>2, <4>1 DEF InWindow
      <4>7. (\A a \in Ids : status[a] = "none" => ~rec[a].has /\ ~unl[a])'
        BY <1>0, <4>1
      <4>8. (\A a \in Ids : unl[a] => rec[a].has /\ ~rec[a].logged)'
        BY <1>0, <2>2, <4>1
      <4>9. ProvisionalFades'
        BY <1>0, <4>1 DEF ProvisionalFades
      <4> QED BY <4>2, <4>4, <4>5, <4>6, <4>7, <4>8, <4>9 DEF Inv
    <3> QED BY <3>1, <3>2
  <2> QED BY <1>5, <2>1, <2>2 DEF ArriveLogged
<1>6. CASE UNCHANGED vars
  <2>1. status' = status /\ rec' = rec /\ age' = age /\ held' = held /\ unl' = unl
    BY <1>6 DEF vars
  <2>2. WinLast' = WinLast
    BY <2>1 DEF WinLast, InWindow
  <2>3. TypeOK' /\ ProvisionalFades'
    BY <1>0, <2>1 DEF ProvisionalFades
  <2>4. (\A a, b \in Ids : status[a] = "lasting" /\ status[b] = "lasting" => a = b)'
        /\ (\A a, b \in Ids : InWindow(a) /\ unl[a] /\ InWindow(b) /\ unl[b] => a = b)'
        /\ (\A a \in Ids : status[a] = "none" => ~rec[a].has /\ ~unl[a])'
        /\ (\A a \in Ids : unl[a] => rec[a].has /\ ~rec[a].logged)'
    BY <1>0, <2>1 DEF InWindow
  <2> QED BY <1>0, <2>2, <2>3, <2>4 DEF Inv
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6 DEF Next

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](OneLasting /\ FewLasting /\ OneUnlogged /\ ProvisionalFades)
<1>1. Inv => OneLasting /\ FewLasting /\ OneUnlogged /\ ProvisionalFades
  <2> SUFFICES ASSUME Inv PROVE OneLasting /\ FewLasting /\ OneUnlogged /\ ProvisionalFades
    OBVIOUS
  <2>1. OneLasting
    BY AtMostOne DEF Inv, OneLasting
  <2>2. FewLasting
    BY DEF Inv, FewLasting, WinLast
  <2>3. OneUnlogged
    BY AtMostOne DEF Inv, OneUnlogged
  <2> QED BY <2>1, <2>2, <2>3 DEF Inv
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
