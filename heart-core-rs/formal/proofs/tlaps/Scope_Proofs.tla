----------------------------- MODULE Scope_Proofs -----------------------------
(***************************************************************************)
(* Proofs for Scope.tla: which systems a scoped cut reaches.               *)
(*                                                                         *)
(* TLC checks two models and two uses. These proofs hold for any sets of   *)
(* models and uses, any configuration, and every order of cuts and leases: *)
(*   CutHitsOnlyNamed    a scoped cut cuts only systems whose configuration*)
(*                       names what it scopes;                             *)
(*   CutHitsEveryNamed   and every such system, whenever it arrives;       *)
(*   RunsOnlyConfigured  the brain runs only models and uses its           *)
(*                       configuration lists.                              *)
(***************************************************************************)
EXTENDS Scope, TLAPS

Design == ~EmptyFactsCover /\ ~FactsFromLease

Inv ==
    /\ cfgM \subseteq Models /\ cfgU \subseteq Uses
    /\ cuts \subseteq sent /\ sent \subseteq Scopes
    /\ CutHitsOnlyNamed /\ CutHitsEveryNamed
    /\ lease.on => lease.m \subseteq cfgM /\ lease.u \subseteq cfgU

\* With the design's facts, a scope covers the system exactly when the configuration names it.
LEMMA CoversIsNamed == ASSUME Design, NEW s \in Scopes PROVE Covers(s) <=> Named(s)
  BY DEF Design, Scopes, Covers, Named, FactM, FactU

LEMMA InitInv == Init => Inv
  BY DEF Init, Inv, NoLease, CutHitsOnlyNamed, CutHitsEveryNamed

LEMMA StepInv == ASSUME Design, Inv, [Next]_vars PROVE Inv'
<1>1. ASSUME NEW s \in Scopes, Cut(s) PROVE Inv'
  <2>1. /\ sent' = sent \cup {s} /\ cuts' = IF Covers(s) THEN cuts \cup {s} ELSE cuts
        /\ UNCHANGED <<cfgM, cfgU, lease>>
    BY <1>1 DEF Cut
  <2>2. Covers(s) <=> Named(s)
    BY CoversIsNamed
  <2>3. \A x \in Scopes : Named(x)' <=> Named(x)
    BY <2>1 DEF Named
  <2> QED BY <2>1, <2>2, <2>3 DEF Inv, CutHitsOnlyNamed, CutHitsEveryNamed
<1>2. ASSUME NEW M \in SUBSET Models, NEW U \in SUBSET Uses, Lease(M, U) PROVE Inv'
  <2>1. M \subseteq cfgM /\ U \subseteq cfgU /\ lease' = [m |-> M, u |-> U, on |-> TRUE]
        /\ UNCHANGED <<cfgM, cfgU, cuts, sent>>
    BY <1>2 DEF Lease, Design
  <2>2. \A x \in Scopes : Named(x)' <=> Named(x)
    BY <2>1 DEF Named
  <2> QED BY <2>1, <2>2 DEF Inv, CutHitsOnlyNamed, CutHitsEveryNamed
<1>3. CASE UNCHANGED vars
  <2>1. \A x \in Scopes : Named(x)' <=> Named(x)
    BY <1>3 DEF vars, Named
  <2> QED BY <1>3, <2>1 DEF vars, Inv, CutHitsOnlyNamed, CutHitsEveryNamed
<1> QED BY <1>1, <1>2, <1>3 DEF Next

THEOREM Safety == ASSUME Design PROVE Spec => [](CutHitsOnlyNamed /\ CutHitsEveryNamed /\ RunsOnlyConfigured)
<1>1. Inv => CutHitsOnlyNamed /\ CutHitsEveryNamed /\ RunsOnlyConfigured
  BY DEF Inv, RunsOnlyConfigured, Brain
<1>2. Init => Inv
  BY InitInv
<1>3. Inv /\ [Next]_vars => Inv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
