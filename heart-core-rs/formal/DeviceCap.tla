------------------------------ MODULE DeviceCap ------------------------------
(***************************************************************************)
(* The kill switch: the per-device cap on cuts from others, and one cut    *)
(* outside the log per device, whoever signs (HEART API Standard 1.0,      *)
(* Section 7.4 rules 11 and 11.1; HEART Warden 1.0, Section 6.2 rule 8;    *)
(* HEART Command Center 1.0, Section 4.6 rule 4).                          *)
(*                                                                         *)
(* One device. The attacker holds every key in Keys (cut authorities and   *)
(* the Command Center's cut key: every signer that is not the owner, the   *)
(* root or the system itself). It signs any number of cuts with any of     *)
(* them, logged or not, at any time. The owner, the root and the system    *)
(* (its own cuts and its Warden's) cut at any time too. The host restarts  *)
(* the device and sets its wall clock to any value at any time.            *)
(*                                                                         *)
(* The device keeps a ring: one record per cut from others, with the time  *)
(* it applied it on its saved monotonic clock and whether it came without  *)
(* its log. A cut from others is applied only while fewer than DayCap,     *)
(* MonthCap and YearCap records lie in the last DayW, MonthW and YearW     *)
(* ticks, from all signers together; an unlogged wide cut also needs no    *)
(* unlogged record in the last MonthW ticks, whoever signed it. Otherwise  *)
(* it is refused and nothing changes. A cut counts once, from when the     *)
(* device applies it, whatever becomes of it, so lifts and lapses do not   *)
(* touch the ring and are not modelled here (KillSwitch.tla has them).     *)
(* The owner's, the root's and the system's cuts are never counted and     *)
(* never refused. The ring is saved state: a restart keeps it.             *)
(*                                                                         *)
(* PerSigner, RingInRAM, WallClock, CountsOwner and UnloggedPerSigner are  *)
(* the mutations.                                                          *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, TLC

CONSTANTS Keys,            \* the signers that count: every key but the owner's, the root's and the system's
    DayW, MonthW, YearW,   \* the windows, in ticks (24 hours, 30 days, 365 days)
    DayCap, MonthCap, YearCap,
    Tmax,                  \* the last tick of the run
    WMax,                  \* the largest value the host may set the wall clock to
    PerSigner,             \* mutation: the cap is counted per signer
    RingInRAM,             \* mutation: the ring is kept in RAM, so a restart empties it
    WallClock,             \* mutation: the windows run on the wall clock
    CountsOwner,           \* mutation: the owner's cuts are counted and capped like others'
    UnloggedPerSigner      \* mutation: one unlogged wide cut per signer in MonthW, not per device

ASSUME DayW <= MonthW /\ MonthW <= YearW /\ Tmax <= WMax
ASSUME DayCap >= 1 /\ DayCap <= MonthCap /\ MonthCap <= YearCap

Exempt == {"owner", "root", "system"}
Who == Keys \cup Exempt
Rec == [k : Who, s : 0..WMax, j : Nat, u : BOOLEAN]
Perms == Permutations(Keys)   \* the keys are interchangeable (TLC symmetry)

VARIABLES
    now,           \* real time, and the device's saved monotonic clock (ticks)
    wall,          \* the device's wall clock, set by the host
    ring,          \* the device's ring: records [k (signer), s (stamp), j (index), u (unlogged)]
    hist,          \* ghost: every cut from Keys the device applied, stamped with real time
    ownerRefused,  \* ghost: an owner's cut was refused
    ownRefused     \* ghost: a cut by the system, its Warden or the root was refused

vars == <<now, wall, ring, hist, ownerRefused, ownRefused>>

Init ==
    /\ now = 0 /\ wall = 0
    /\ ring = {} /\ hist = {}
    /\ ownerRefused = FALSE /\ ownRefused = FALSE

\* The clock the device's windows run on.
Clk == IF WallClock THEN wall ELSE now
InWin(s, W) == Clk - W < s /\ s <= Clk
\* Whose cuts the device counts and caps.
Counted(k) == k \in Keys \/ (CountsOwner /\ k = "owner")
\* Whose records a cut from k is counted against.
Pool(k) == IF PerSigner THEN {k} ELSE Who
Use(P, W) == Cardinality({r \in ring : r.k \in P /\ InWin(r.s, W)})
CapOK(k) ==
    /\ Use(Pool(k), DayW) < DayCap
    /\ Use(Pool(k), MonthW) < MonthCap
    /\ Use(Pool(k), YearW) < YearCap
SlotOK(k) == ~\E r \in ring : r.u /\ InWin(r.s, MonthW) /\ (UnloggedPerSigner => r.k = k)
\* A new record for signer k stamped s: j tells apart several records with the same k and s.
NewRec(S, k, s, u) == [k |-> k, s |-> s, j |-> Cardinality({r \in S : r.k = k /\ r.s = s}), u |-> u]

\* A cut from k reaches the device, logged (u = FALSE) or an unlogged wide cut (u = TRUE).
Cut(k, u) ==
    /\ u => k \in Keys
    /\ Counted(k)                                   \* an uncounted cut is applied and touches no state here
    /\ IF CapOK(k) /\ (u => SlotOK(k))
         THEN /\ ring' = ring \cup {NewRec(ring, k, Clk, u)}
              /\ hist' = IF k \in Keys THEN hist \cup {NewRec(hist, k, now, u)} ELSE hist
              /\ UNCHANGED <<ownerRefused, ownRefused>>
         ELSE /\ ownerRefused' = (ownerRefused \/ k = "owner")      \* refused (409): nothing changes
              /\ ownRefused' = (ownRefused \/ k \in {"root", "system"})
              /\ UNCHANGED <<ring, hist>>
    /\ UNCHANGED <<now, wall>>

Tick ==
    /\ now < Tmax
    /\ now' = now + 1
    /\ wall' = IF wall < WMax THEN wall + 1 ELSE wall
    /\ UNCHANGED <<ring, hist, ownerRefused, ownRefused>>

SetWall(w) ==
    /\ wall' = w
    /\ UNCHANGED <<now, ring, hist, ownerRefused, ownRefused>>

Restart ==
    /\ RingInRAM /\ ring # {}        \* the saved ring survives a restart: only the mutation changes state
    /\ ring' = {}
    /\ UNCHANGED <<now, wall, hist, ownerRefused, ownRefused>>

Next ==
    \/ Tick \/ Restart
    \/ \E w \in 0..WMax : SetWall(w)
    \/ \E k \in Who, u \in BOOLEAN : Cut(k, u)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ wall \in 0..WMax
    /\ ring \subseteq Rec /\ hist \subseteq Rec
    /\ ownerRefused \in BOOLEAN /\ ownRefused \in BOOLEAN

\* Real-time windows that end now, for the properties.
Recent(W) == {h \in hist : now - W < h.s}

\* Whatever the number of keys, the device obeys at most DayCap cuts from others in any DayW
\* ticks, MonthCap in any MonthW and YearCap in any YearW, in real time.
\* Rules: API-7.4.11.1, W-6.2.8, CC-4.6.4
DeviceCapped ==
    /\ Cardinality(Recent(DayW)) <= DayCap
    /\ Cardinality(Recent(MonthW)) <= MonthCap
    /\ Cardinality(Recent(YearW)) <= YearCap
\* At most one unlogged wide cut is obeyed in any MonthW ticks, whoever signs.
\* Rules: API-7.4.11, CC-4.6.4
OneUnloggedPerDevice == Cardinality({h \in Recent(MonthW) : h.u}) <= 1
\* The cap never refuses the owner's cut.
\* Rules: API-7.4.11.1
OwnerNeverCapped == ~ownerRefused
\* The cap never refuses a cut by the system itself, its Warden or the root.
\* Rules: API-7.4.11.1, W-6.2.8
OwnCutsNeverCapped == ~ownRefused

\* The design's ring is the history of cuts from others (an inductive invariant with TypeOK).
Inv == TypeOK /\ ring = hist
=============================================================================
