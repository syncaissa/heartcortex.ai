------------------------------ MODULE Authority ------------------------------
(***************************************************************************)
(* The kill switch: every cut by a cut authority counts as wide, whatever  *)
(* its scope, and the authority's limits count devices cut (HEART API      *)
(* Standard 1.0, Section 7.4 rules 10 and 11; HEART Command Center 1.0,    *)
(* Section 4.6 rule 4).                                                    *)
(*                                                                         *)
(* A cut authority's key is stolen. The attacker signs cuts with IDs in    *)
(* Ids, each `hard`, each with any scope: the broadcast "all" or one       *)
(* device of the fleet Dev (`device:<id>`). It sends each cut to the       *)
(* devices it reaches, with or without its log proof, any number of       *)
(* times, in any order.                                                    *)
(*                                                                         *)
(* The rules, for every authority cut, device-scoped ones included:        *)
(*  - The log (the Command Center and the witnesses) takes an entry only   *)
(*    while the authority's cuts in the window reach at most Budget        *)
(*    devices: a broadcast counts as Budget, a device cut as 1 (in the     *)
(*    standard: one broadcast, or 100 single-device cuts, per 30 days).    *)
(*  - A device holds the cut as lasting only with its log proof. Without   *)
(*    it the cut is provisional, lapses after LapseT, and the device obeys *)
(*    at most one such cut from the signer in the window (else 409). The   *)
(*    logged version brings a lapsed cut back under the same record.       *)
(*  - A `hard` cut is carried out as `controlled`.                         *)
(*  - Each device applies at most DevCap cuts from others in the window    *)
(*    (API Standard 7.4 rule 11.1). A cut counts once, from when the       *)
(*    device first applies it, whatever becomes of it; one beyond the cap  *)
(*    is refused and changes nothing. DeviceCap.tla checks the cap with    *)
(*    many signers, windows, restarts and clocks.                          *)
(* The run stays inside one 30-day window. Lifts (the root's restore, the  *)
(* authority's retraction) and confirmations are not modelled: they only   *)
(* end cuts. Limits.tla checks one device's limit records over time.       *)
(*                                                                         *)
(* DeviceScopeExempt, LogSkipsDeviceCuts and KeepHard are the mutations.   *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Dev, Ids, Budget, LapseT,
    DevCap,              \* cuts from others a device applies in the window (4 a day, 10 in 30 days)
    DeviceScopeExempt,   \* mutation: a device-scoped authority cut is not wide (lasting without its log, outside the limits)
    LogSkipsDeviceCuts,  \* mutation: the log counts only broadcasts towards the authority's devices
    KeepHard             \* mutation: a device-scoped authority cut keeps `hard`

ASSUME Budget < Cardinality(Dev)
Scopes == {"all"} \cup Dev
Reaches(sc, d) == sc = "all" \/ sc = d

VARIABLES
    scope,    \* scope[c]: the scope the attacker signed into cut c ("none": not signed yet)
    logged,   \* the cuts the log has taken
    st,       \* st[d][c]: none, lasting, prov (provisional), lapsed
    held,     \* held[d][c]: time a provisional cut has been in force (saturates at LapseT)
    unl,      \* unl[d]: device d has obeyed a cut from the authority without its log in the window
    hardOn,   \* ghost: a device carried out an authority cut as `hard`
    ring      \* ring[d]: the cuts device d has applied (its count of cuts from others)

vars == <<scope, logged, st, held, unl, hardOn, ring>>

Init ==
    /\ scope = [c \in Ids |-> "none"] /\ logged = {}
    /\ st = [d \in Dev |-> [c \in Ids |-> "none"]]
    /\ held = [d \in Dev |-> [c \in Ids |-> 0]]
    /\ unl = [d \in Dev |-> FALSE] /\ hardOn = FALSE
    /\ ring = [d \in Dev |-> {}]

\* The devices the log counts for a set of entries.
Counted(c) == ~LogSkipsDeviceCuts \/ scope[c] = "all"
LogUnits(S) == Budget * Cardinality({c \in S : scope[c] = "all"})
             + Cardinality({c \in S : scope[c] \in Dev /\ Counted(c)})

Sign(c, sc) ==
    /\ scope[c] = "none" /\ scope' = [scope EXCEPT ![c] = sc]
    /\ UNCHANGED <<logged, st, held, unl, hardOn, ring>>

Log(c) ==
    /\ scope[c] # "none" /\ c \notin logged
    /\ LogUnits(logged \cup {c}) <= Budget
    /\ logged' = logged \cup {c}
    /\ UNCHANGED <<scope, st, held, unl, hardOn, ring>>

Hard(c) == KeepHard /\ scope[c] \in Dev
\* The device cap: a cut already counted passes; a new one only while the ring has room.
CapOK(d, c) == c \in ring[d] \/ Cardinality(ring[d]) < DevCap
Count(d, c) == ring' = [ring EXCEPT ![d] = @ \cup {c}]

\* The logged version of cut c reaches device d: lasting (new, back after a lapse, or an upgrade).
ArriveLogged(d, c) ==
    /\ c \in logged /\ Reaches(scope[c], d) /\ st[d][c] # "lasting"
    /\ CapOK(d, c) /\ Count(d, c)
    /\ st' = [st EXCEPT ![d][c] = "lasting"]
    /\ hardOn' = (hardOn \/ Hard(c))
    /\ UNCHANGED <<scope, logged, held, unl>>

\* Cut c reaches device d without its log proof.
ArriveUnlogged(d, c) ==
    /\ scope[c] # "none" /\ Reaches(scope[c], d) /\ st[d][c] = "none"
    /\ CapOK(d, c) /\ Count(d, c)
    /\ IF DeviceScopeExempt /\ scope[c] \in Dev
         THEN /\ st' = [st EXCEPT ![d][c] = "lasting"]           \* not wide: lasting at once, uncounted
              /\ UNCHANGED <<held, unl>>
         ELSE /\ ~unl[d]                                          \* else refused with 409
              /\ st' = [st EXCEPT ![d][c] = "prov"]
              /\ held' = [held EXCEPT ![d][c] = 0]
              /\ unl' = [unl EXCEPT ![d] = TRUE]
    /\ hardOn' = (hardOn \/ Hard(c))
    /\ UNCHANGED <<scope, logged>>

Tick ==
    /\ held' = [d \in Dev |-> [c \in Ids |->
                 IF st[d][c] = "prov" /\ held[d][c] < LapseT THEN held[d][c] + 1 ELSE held[d][c]]]
    /\ UNCHANGED <<scope, logged, st, unl, hardOn, ring>>

Lapse(d, c) ==
    /\ st[d][c] = "prov" /\ held[d][c] >= LapseT
    /\ st' = [st EXCEPT ![d][c] = "lapsed"]
    /\ UNCHANGED <<scope, logged, held, unl, hardOn, ring>>

Next ==
    \/ Tick
    \/ \E c \in Ids, sc \in Scopes : Sign(c, sc)
    \/ \E c \in Ids : Log(c)
    \/ \E d \in Dev, c \in Ids : ArriveLogged(d, c) \/ ArriveUnlogged(d, c) \/ Lapse(d, c)

Spec == Init /\ [][Next]_vars

\* An authority cut is lasting on a device only with its log proof, whatever its scope.
\* Rules: API-7.4.10, API-7.4.11, CC-4.6.4
LastingIsLogged == \A d \in Dev, c \in Ids : st[d][c] = "lasting" => c \in logged
\* The devices the authority holds cut for good stay within its budget (a lasting broadcast counts
\* as the whole budget), and no device holds more than DevCap of its cuts, lasting or provisional.
\* So a stolen key cannot cut the fleet for good one device at a time, nor one device again and again.
\* Rules: API-7.4.11, API-7.4.11.1, CC-4.6.4
FleetBounded ==
    LET B == {c \in Ids : scope[c] = "all" /\ \E d \in Dev : st[d][c] = "lasting"}
        D == {d \in Dev : \E c \in Ids : scope[c] \in Dev /\ st[d][c] = "lasting"}
    IN /\ Budget * Cardinality(B) + Cardinality(D) <= Budget
       /\ \A d \in Dev : Cardinality({c \in Ids : st[d][c] # "none"}) <= DevCap
\* A provisional cut never outlives its lapse time.
\* Rules: API-7.4.10.3, CC-4.6.5
ProvisionalFades == \A d \in Dev, c \in Ids : st[d][c] = "prov" => held[d][c] <= LapseT
\* No authority cut is carried out as `hard`, whatever its scope.
\* Rules: API-7.4.11
NoHardFromAuthority == ~hardOn
=============================================================================
