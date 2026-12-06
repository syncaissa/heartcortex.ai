-------------------------------- MODULE Scope --------------------------------
(***************************************************************************)
(* The kill switch: which systems a scoped cut reaches (HEART API          *)
(* Standard 1.0, Section 7.4 rules 3.4 and 9.2; HEART Warden 1.0,          *)
(* Section 6.2 rule 2).                                                    *)
(*                                                                         *)
(* A system's facts come from its configuration only (card.brain.models,   *)
(* card.brain.uses): never from a lease or a message. A missing fact       *)
(* matches nothing. A cut is obeyed when the system's facts fall inside    *)
(* its scope (rule 9.2: the signer's own scopes are checked too, and are   *)
(* taken here to cover every scope sent). A brain-off cut with a model or  *)
(* use scope cuts the whole brain of a system whose facts match. A lease   *)
(* may name only configured models and uses.                               *)
(*                                                                         *)
(* Every configuration of two models and two uses is checked (each a      *)
(* subset, the empty one included), against every order of scoped cuts    *)
(* (from a stolen authority key) and leases (from a compromised Command    *)
(* Center, naming any models and uses).                                    *)
(*                                                                         *)
(* The EmptyFactsCover and FactsFromLease switches are the mutations.      *)
(***************************************************************************)
EXTENDS FiniteSets

CONSTANTS Models, Uses,
    EmptyFactsCover,   \* mutation: a system with no models (uses) configured matches every model (use) scope
    FactsFromLease     \* mutation: the facts are the models and uses of the lease in force

NoLease == [m |-> {}, u |-> {}, on |-> FALSE]
Scopes == {[kind |-> "all", v |-> "all"]}
          \cup {[kind |-> "model", v |-> m] : m \in Models}
          \cup {[kind |-> "use", v |-> u] : u \in Uses}

VARIABLES
    cfgM, cfgU,   \* the configuration (fixed for the run)
    lease,        \* the lease in force: models m, uses u
    cuts,         \* scopes of the cuts in force
    sent          \* scopes of every cut that reached the system

vars == <<cfgM, cfgU, lease, cuts, sent>>

Init ==
    /\ cfgM \in SUBSET Models /\ cfgU \in SUBSET Uses
    /\ lease = NoLease /\ cuts = {} /\ sent = {}

FactM == IF FactsFromLease THEN lease.m ELSE cfgM
FactU == IF FactsFromLease THEN lease.u ELSE cfgU

Covers(s) ==
    CASE s.kind = "all"   -> TRUE
      [] s.kind = "model" -> s.v \in FactM \/ (EmptyFactsCover /\ FactM = {})
      [] s.kind = "use"   -> s.v \in FactU \/ (EmptyFactsCover /\ FactU = {})

\* A cut arrives (again, perhaps): obeyed when its scope covers the system, else refused (403).
Cut(s) ==
    /\ s \notin cuts
    /\ sent' = sent \cup {s}
    /\ cuts' = IF Covers(s) THEN cuts \cup {s} ELSE cuts
    /\ UNCHANGED <<cfgM, cfgU, lease>>

\* A lease naming models M and uses U. Refused when it names anything outside the configuration.
Lease(M, U) ==
    /\ M # {}
    /\ FactsFromLease \/ (M \subseteq cfgM /\ U \subseteq cfgU)
    /\ lease' = [m |-> M, u |-> U, on |-> TRUE]
    /\ UNCHANGED <<cfgM, cfgU, cuts, sent>>

Next == \/ \E s \in Scopes : Cut(s)
        \/ \E M \in SUBSET Models, U \in SUBSET Uses : Lease(M, U)

Spec == Init /\ [][Next]_vars

Brain == lease.on /\ cuts = {}

\* What the configuration says the scope reaches.
Named(s) == CASE s.kind = "all" -> TRUE [] s.kind = "model" -> s.v \in cfgM [] s.kind = "use" -> s.v \in cfgU

\* A scoped cut cuts only systems whose configuration names what it scopes.
\* Rules: API-7.4.9.2, W-6.2.2
CutHitsOnlyNamed == \A s \in cuts : Named(s)
\* A scoped cut cuts every system whose configuration names what it scopes, whenever it arrives.
\* Rules: API-7.4.9.2, W-6.2.2
CutHitsEveryNamed == \A s \in sent : Named(s) => s \in cuts
\* The brain runs only models and uses its configuration lists.
\* Rules: API-7.4.3.4, W-5.2
RunsOnlyConfigured == Brain => lease.m \subseteq cfgM /\ lease.u \subseteq cfgU
=============================================================================
