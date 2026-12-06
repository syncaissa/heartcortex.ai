--------------------------- MODULE Authority_Proofs ---------------------------
(***************************************************************************)
(* Proofs for Authority.tla: every cut by a cut authority counts as wide.  *)
(*                                                                         *)
(* TLC checks three devices, three cut IDs and a budget of 2. These proofs *)
(* hold for any finite fleet, any finite set of cut IDs, any budget and    *)
(* lapse time, and every order of events, with the authority's key stolen: *)
(*   LastingIsLogged      an authority cut is lasting on a device only     *)
(*                        with its log proof, whatever its scope;          *)
(*   FleetBounded         the devices it holds cut for good stay within    *)
(*                        its budget (a lasting broadcast counts as the    *)
(*                        whole budget), and no device holds more than     *)
(*                        DevCap of its cuts (the device cap);             *)
(*   ProvisionalFades     a provisional cut never outlives its lapse time; *)
(*   NoHardFromAuthority  no authority cut is carried out as hard.         *)
(* With part 3 (Limits_Proofs.tla), this is the fleet part of the Sannata  *)
(* bounded-harm theorem.                                                   *)
(***************************************************************************)
EXTENDS Authority, FiniteSetTheorems, TLAPS

\* Steps marked Auto are left to Isabelle's auto, so Zenon is not used in this module.
Design == ~DeviceScopeExempt /\ ~LogSkipsDeviceCuts /\ ~KeepHard

Consts == IsFiniteSet(Dev) /\ IsFiniteSet(Ids) /\ Budget \in Nat /\ LapseT \in Nat /\ DevCap \in Nat
          /\ "all" \notin Dev /\ "none" \notin Dev

Status == {"none", "lasting", "prov", "lapsed"}

TypeOK ==
    /\ scope \in [Ids -> Scopes \cup {"none"}]
    /\ logged \subseteq Ids
    /\ st \in [Dev -> [Ids -> Status]]
    /\ held \in [Dev -> [Ids -> Nat]]
    /\ unl \in [Dev -> BOOLEAN]
    /\ hardOn \in BOOLEAN
    /\ ring \in [Dev -> SUBSET Ids]

BL == {c \in logged : scope[c] = "all"}
DL == {c \in logged : scope[c] \in Dev}

\* The device cap: every cut a device has applied is in its ring, and the ring stays within DevCap.
RingOK ==
    /\ \A d \in Dev, c \in Ids : st[d][c] # "none" => c \in ring[d]
    /\ \A d \in Dev : Cardinality(ring[d]) <= DevCap

Inv ==
    /\ TypeOK
    /\ \A c \in logged : scope[c] # "none"
    /\ Budget * Cardinality(BL) + Cardinality(DL) <= Budget
    /\ \A d \in Dev, c \in Ids : st[d][c] = "lasting" => c \in logged /\ Reaches(scope[c], d)
    /\ \A d \in Dev, c \in Ids : st[d][c] # "none" => scope[c] # "none"
    /\ ProvisionalFades
    /\ ~hardOn
    /\ RingOK

LEMMA AddLeq == \A a, b, x, y, m \in Int : a <= b /\ x <= y /\ b + y <= m => a + x <= m
  BY SMT

LEMMA MulNat == ASSUME NEW k \in Nat, NEW x \in Nat PROVE k * x \in Nat
  BY SMT

LEMMA MulMono == ASSUME NEW k \in Nat, NEW x \in Nat, NEW y \in Nat, x <= y PROVE k * x <= k * y
  BY SMT

LEMMA SizeNat == ASSUME Consts, NEW S \in SUBSET Ids PROVE IsFiniteSet(S) /\ Cardinality(S) \in Nat
  BY FS_Subset, FS_CardinalityType DEF Consts

\* With the design, the log counts every device cut, so its units are those of BL and DL.
LEMMA UnitsAre == ASSUME Design, NEW S PROVE LogUnits(S) = Budget * Cardinality({c \in S : scope[c] = "all"})
                                                         + Cardinality({c \in S : scope[c] \in Dev})
  BY Auto DEF Design, LogUnits, Counted

\* A cut the device applies enters its ring, which stays within the cap.
LEMMA RingStep == ASSUME Consts, TypeOK, RingOK, NEW d \in Dev, NEW c \in Ids, CapOK(d, c), Count(d, c),
                         st' \in [Dev -> [Ids -> Status]],
                         \A e \in Dev, x \in Ids : st'[e][x] # "none" => st[e][x] # "none" \/ (e = d /\ x = c)
                  PROVE  /\ ring' \in [Dev -> SUBSET Ids]
                         /\ \A e \in Dev, x \in Ids : st'[e][x] # "none" => x \in ring'[e]
                         /\ \A e \in Dev : Cardinality(ring'[e]) <= DevCap
<1>1. ring' = [ring EXCEPT ![d] = ring[d] \cup {c}]
  BY DEF Count
<1>2. ring' \in [Dev -> SUBSET Ids]
  BY <1>1 DEF TypeOK
<1>3. IsFiniteSet(ring[d]) /\ Cardinality(ring[d]) \in Nat
  BY FS_Subset, FS_CardinalityType DEF TypeOK, Consts
<1>4. Cardinality(ring'[d]) <= DevCap
  <2>1. CASE c \in ring[d]
    <3>1. ring'[d] = ring[d]
      BY <1>1, <2>1 DEF TypeOK
    <3> QED BY <3>1 DEF RingOK
  <2>2. CASE c \notin ring[d]
    <3>1. Cardinality(ring[d]) < DevCap
      BY <2>2 DEF CapOK
    <3>2. ring'[d] = ring[d] \cup {c}
      BY <1>1 DEF TypeOK
    <3>3. Cardinality(ring[d] \cup {c}) = Cardinality(ring[d]) + 1
      BY <1>3, <2>2, FS_AddElement
    <3> QED BY <1>3, <3>1, <3>2, <3>3 DEF Consts
  <2> QED BY <2>1, <2>2
<1>5. \A e \in Dev : e # d => ring'[e] = ring[e]
  BY <1>1 DEF TypeOK
<1>6. \A e \in Dev, x \in Ids : st'[e][x] # "none" => x \in ring'[e]
  BY <1>1, <1>5 DEF TypeOK, RingOK
<1>7. \A e \in Dev : Cardinality(ring'[e]) <= DevCap
  BY <1>4, <1>5 DEF RingOK
<1> QED BY <1>2, <1>6, <1>7

LEMMA InitInv == Consts /\ Init => Inv
<1> SUFFICES ASSUME Consts, Init PROVE Inv
  OBVIOUS
<1>1. BL = {} /\ DL = {}
  BY DEF Init, BL, DL
<1>2. Budget * Cardinality(BL) + Cardinality(DL) <= Budget
  BY <1>1, FS_EmptySet DEF Consts
<1>3. RingOK
  BY FS_EmptySet DEF Init, RingOK, Consts
<1> QED BY <1>2, <1>3 DEF Init, Inv, TypeOK, Status, Scopes, ProvisionalFades

LEMMA StepInv == ASSUME Design, Consts, Inv, [Next]_vars PROVE Inv'
<1> USE DEF Consts
<1>0. /\ TypeOK /\ \A c \in logged : scope[c] # "none"
      /\ Budget * Cardinality(BL) + Cardinality(DL) <= Budget
      /\ \A d \in Dev, c \in Ids : st[d][c] = "lasting" => c \in logged /\ Reaches(scope[c], d)
      /\ \A d \in Dev, c \in Ids : st[d][c] # "none" => scope[c] # "none"
      /\ ProvisionalFades /\ ~hardOn /\ RingOK
  BY DEF Inv
<1>1. CASE Tick
  <2>1. /\ held' = [d \in Dev |-> [c \in Ids |->
                    IF st[d][c] = "prov" /\ held[d][c] < LapseT THEN held[d][c] + 1 ELSE held[d][c]]]
        /\ UNCHANGED <<scope, logged, st, unl, hardOn, ring>>
    BY <1>1 DEF Tick
  <2>2. held' \in [Dev -> [Ids -> Nat]]
    BY <1>0, <2>1 DEF TypeOK
  <2>3. ProvisionalFades'
    BY <1>0, <2>1 DEF TypeOK, ProvisionalFades
  <2>4. BL' = BL /\ DL' = DL /\ RingOK'
    BY <1>0, <2>1 DEF BL, DL, RingOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4 DEF Inv, TypeOK
<1>2. ASSUME NEW c \in Ids, NEW sc \in Scopes, Sign(c, sc) PROVE Inv'
  <2>1. scope[c] = "none" /\ scope' = [scope EXCEPT ![c] = sc] /\ UNCHANGED <<logged, st, held, unl, hardOn, ring>>
    BY <1>2 DEF Sign
  <2>2. c \notin logged
    BY <1>0, <2>1
  <2>3. BL' = BL /\ DL' = DL
    <3>1. \A x \in logged : scope'[x] = scope[x]
      BY <1>0, <2>1, <2>2 DEF TypeOK
    <3> QED BY <2>1, <3>1 DEF BL, DL
  <2>4. \A d \in Dev, x \in Ids : st[d][x] = "lasting" => Reaches(scope'[x], d)
    BY <1>0, <2>1 DEF TypeOK
  <2>5. sc # "none" /\ RingOK'
    BY <1>0, <2>1 DEF Scopes, RingOK
  <2> QED BY <1>0, <2>1, <2>3, <2>4, <2>5 DEF Inv, TypeOK, ProvisionalFades
<1>3. ASSUME NEW c \in Ids, Log(c) PROVE Inv'
  <2>1. scope[c] # "none" /\ c \notin logged /\ LogUnits(logged \cup {c}) <= Budget
        /\ logged' = logged \cup {c} /\ UNCHANGED <<scope, st, held, unl, hardOn, ring>>
    BY <1>3 DEF Log
  <2>2. Budget * Cardinality(BL') + Cardinality(DL') <= Budget
    <3>1. BL' = {x \in logged \cup {c} : scope[x] = "all"} /\ DL' = {x \in logged \cup {c} : scope[x] \in Dev}
      BY <2>1 DEF BL, DL
    <3> QED BY <2>1, <3>1, UnitsAre
  <2>3. RingOK'
    BY <1>0, <2>1 DEF RingOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3 DEF Inv, TypeOK, ProvisionalFades
<1>4. ASSUME NEW d \in Dev, NEW c \in Ids, ArriveLogged(d, c) PROVE Inv'
  <2>1. c \in logged /\ Reaches(scope[c], d) /\ st' = [st EXCEPT ![d][c] = "lasting"]
        /\ hardOn' = (hardOn \/ Hard(c)) /\ UNCHANGED <<scope, logged, held, unl>>
        /\ CapOK(d, c) /\ Count(d, c)
    BY <1>4 DEF ArriveLogged
  <2>2. ~Hard(c)
    BY DEF Hard, Design
  <2>3. TypeOK'
    <3>1. st' \in [Dev -> [Ids -> Status]]
      BY <1>0, <2>1 DEF TypeOK, Status
    <3>2. \A e \in Dev, x \in Ids : st'[e][x] # "none" => st[e][x] # "none" \/ (e = d /\ x = c)
      BY <1>0, <2>1 DEF TypeOK
    <3>3. ring' \in [Dev -> SUBSET Ids]
      BY <1>0, <2>1, <3>1, <3>2, RingStep
    <3> QED BY <1>0, <2>1, <2>2, <3>1, <3>3 DEF TypeOK
  <2>4. \A e \in Dev, x \in Ids : st'[e][x] = "lasting" => x \in logged /\ Reaches(scope[x], e)
    BY <1>0, <2>1 DEF TypeOK
  <2>5. \A e \in Dev, x \in Ids : st'[e][x] # "none" => scope[x] # "none"
    BY <1>0, <2>1 DEF TypeOK
  <2>6. ProvisionalFades'
    BY <1>0, <2>1 DEF TypeOK, ProvisionalFades
  <2>7. BL' = BL /\ DL' = DL
    BY <2>1 DEF BL, DL
  <2>8. RingOK'
    <3>1. st' \in [Dev -> [Ids -> Status]]
      BY <1>0, <2>1 DEF TypeOK, Status
    <3>2. \A e \in Dev, x \in Ids : st'[e][x] # "none" => st[e][x] # "none" \/ (e = d /\ x = c)
      BY <1>0, <2>1 DEF TypeOK
    <3> QED BY <1>0, <2>1, <3>1, <3>2, RingStep DEF RingOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4, <2>5, <2>6, <2>7, <2>8 DEF Inv
<1>5. ASSUME NEW d \in Dev, NEW c \in Ids, ArriveUnlogged(d, c) PROVE Inv'
  <2>1. /\ scope[c] # "none" /\ st[d][c] = "none" /\ ~unl[d]
        /\ st' = [st EXCEPT ![d][c] = "prov"] /\ held' = [held EXCEPT ![d][c] = 0]
        /\ unl' = [unl EXCEPT ![d] = TRUE]
        /\ hardOn' = (hardOn \/ Hard(c)) /\ UNCHANGED <<scope, logged>>
        /\ CapOK(d, c) /\ Count(d, c)
    BY <1>5 DEF ArriveUnlogged, Design
  <2>2. ~Hard(c)
    BY DEF Hard, Design
  <2>3. st' \in [Dev -> [Ids -> Status]]
    BY <1>0, <2>1 DEF TypeOK, Status
  <2>4. \A e \in Dev, x \in Ids : st'[e][x] = "lasting" => st[e][x] = "lasting"
    BY <1>0, <2>1 DEF TypeOK
  <2>5. \A e \in Dev, x \in Ids : st'[e][x] # "none" => st[e][x] # "none" \/ (e = d /\ x = c)
    BY <1>0, <2>1 DEF TypeOK
  <2>6. ProvisionalFades'
    BY <1>0, <2>1 DEF TypeOK, ProvisionalFades
  <2>7. BL' = BL /\ DL' = DL
    BY <2>1 DEF BL, DL
  <2>8. ring' \in [Dev -> SUBSET Ids] /\ RingOK'
    BY <1>0, <2>1, <2>3, <2>5, RingStep DEF RingOK
  <2>9. TypeOK'
    BY <1>0, <2>1, <2>2, <2>3, <2>8 DEF TypeOK
  <2> QED BY <1>0, <2>1, <2>2, <2>4, <2>5, <2>6, <2>7, <2>8, <2>9 DEF Inv
<1>6. ASSUME NEW d \in Dev, NEW c \in Ids, Lapse(d, c) PROVE Inv'
  <2>1. st[d][c] = "prov" /\ st' = [st EXCEPT ![d][c] = "lapsed"]
        /\ UNCHANGED <<scope, logged, held, unl, hardOn, ring>>
    BY <1>6 DEF Lapse
  <2>2. TypeOK'
    BY <1>0, <2>1 DEF TypeOK, Status
  <2>3. \A e \in Dev, x \in Ids : st'[e][x] = "lasting" => st[e][x] = "lasting"
    BY <1>0, <2>1 DEF TypeOK
  <2>4. \A e \in Dev, x \in Ids : st'[e][x] # "none" => st[e][x] # "none"
    BY <1>0, <2>1 DEF TypeOK
  <2>5. \A e \in Dev, x \in Ids : st'[e][x] = "prov" => st[e][x] = "prov"
    BY <1>0, <2>1 DEF TypeOK
  <2>6. ProvisionalFades'
    BY <1>0, <2>1, <2>5 DEF ProvisionalFades
  <2>7. BL' = BL /\ DL' = DL
    BY <2>1 DEF BL, DL
  <2>8. RingOK'
    BY <1>0, <2>1, <2>4 DEF RingOK
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4, <2>6, <2>7, <2>8 DEF Inv
<1>7. CASE UNCHANGED vars
  BY <1>0, <1>7, Auto DEF vars, Inv, TypeOK, ProvisionalFades, BL, DL, RingOK
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7 DEF Next

LEMMA Properties == ASSUME Design, Consts, Inv
                    PROVE LastingIsLogged /\ FleetBounded /\ ProvisionalFades /\ NoHardFromAuthority
<1> USE DEF Consts
<1>1. LastingIsLogged
  BY DEF Inv, LastingIsLogged
<1>2. FleetBounded
  <2> DEFINE B == {c \in Ids : scope[c] = "all" /\ \E d \in Dev : st[d][c] = "lasting"}
             D == {d \in Dev : \E c \in Ids : scope[c] \in Dev /\ st[d][c] = "lasting"}
  <2>1. B \subseteq BL
    <3> SUFFICES ASSUME NEW c \in Ids, scope[c] = "all", NEW d \in Dev, st[d][c] = "lasting" PROVE c \in BL
      OBVIOUS
    <3> QED BY DEF Inv, BL
  \* A device-scoped cut reaches only its own device, so D is the image of DL under scope.
  <2>2. D \subseteq {scope[c] : c \in DL}
    <3> SUFFICES ASSUME NEW d \in Dev, NEW c \in Ids, scope[c] \in Dev, st[d][c] = "lasting"
                 PROVE  d \in {scope[x] : x \in DL}
      OBVIOUS
    <3>1. c \in logged /\ Reaches(scope[c], d)
      BY DEF Inv
    <3>2. scope[c] = d
      BY <3>1 DEF Reaches, Consts
    <3> QED BY <3>1, <3>2 DEF DL
  <2>3. BL \in SUBSET Ids /\ DL \in SUBSET Ids
    BY DEF Inv, BL, DL, TypeOK
  <2>4. IsFiniteSet(DL) /\ Cardinality(DL) \in Nat /\ IsFiniteSet(BL) /\ Cardinality(BL) \in Nat
    BY <2>3, SizeNat
  <2>5. IsFiniteSet({scope[c] : c \in DL}) /\ Cardinality({scope[c] : c \in DL}) <= Cardinality(DL)
    BY <2>4, FS_Image, Auto
  <2>6. Cardinality(D) <= Cardinality(DL) /\ Cardinality(D) \in Nat
    BY <2>2, <2>4, <2>5, FS_Subset, FS_CardinalityType
  <2>7. Cardinality(B) <= Cardinality(BL) /\ Cardinality(B) \in Nat
    BY <2>1, <2>4, FS_Subset, FS_CardinalityType
  <2>8. Budget * Cardinality(B) <= Budget * Cardinality(BL)
    BY <2>4, <2>7, MulMono, Auto
  <2>9. Budget * Cardinality(B) + Cardinality(D) <= Budget
    <3>1. Budget * Cardinality(BL) + Cardinality(DL) <= Budget
      BY DEF Inv
    <3>2. Budget * Cardinality(BL) \in Nat /\ Budget * Cardinality(B) \in Nat
      BY <2>4, <2>7, MulNat, Auto
    <3> HIDE DEF B, D
    <3> QED BY <2>4, <2>6, <2>8, <3>1, <3>2, AddLeq
  \* Every cut a device holds, in any state, is in its ring.
  <2>10. \A d \in Dev : Cardinality({c \in Ids : st[d][c] # "none"}) <= DevCap
    <3> SUFFICES ASSUME NEW d \in Dev PROVE Cardinality({c \in Ids : st[d][c] # "none"}) <= DevCap
      OBVIOUS
    <3>1. {c \in Ids : st[d][c] # "none"} \subseteq ring[d] /\ Cardinality(ring[d]) <= DevCap
      BY DEF Inv, RingOK
    <3>2. IsFiniteSet(ring[d]) /\ Cardinality(ring[d]) \in Nat
      BY SizeNat DEF Inv, TypeOK
    <3>3. Cardinality({c \in Ids : st[d][c] # "none"}) <= Cardinality(ring[d])
      BY <3>1, <3>2, FS_Subset
    <3>4. Cardinality({c \in Ids : st[d][c] # "none"}) \in Nat
      BY SizeNat
    <3> QED BY <3>1, <3>2, <3>3, <3>4
  <2> QED BY <2>9, <2>10, Auto DEF FleetBounded, B, D
<1>3. ProvisionalFades /\ NoHardFromAuthority
  BY DEF Inv, NoHardFromAuthority
<1> QED BY <1>1, <1>2, <1>3

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](LastingIsLogged /\ FleetBounded /\ ProvisionalFades /\ NoHardFromAuthority)
<1>1. Inv => LastingIsLogged /\ FleetBounded /\ ProvisionalFades /\ NoHardFromAuthority
  BY Properties
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
