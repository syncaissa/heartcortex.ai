---------------------------- MODULE ToolCheck ----------------------------
(* A tool check, not a result: a toy switch with leases and cuts, small enough to read at a glance.
   It shows that TLAPS and its back ends run here. The proofs of the real models are beside it. *)
EXTENDS Naturals, FiniteSets, TLAPS
CONSTANT Ids
VARIABLES cuts, lease
vars == <<cuts, lease>>

TypeOK == cuts \subseteq Ids /\ lease \in BOOLEAN
Init == cuts = {} /\ lease = FALSE
Cut(i)  == cuts' = cuts \cup {i} /\ lease' = FALSE
Renew   == lease' = TRUE /\ UNCHANGED cuts
Lift(i) == i \in cuts /\ cuts' = cuts \ {i} /\ UNCHANGED lease
Next == (\E i \in Ids : Cut(i) \/ Lift(i)) \/ Renew
Spec == Init /\ [][Next]_vars

\* A lease never removes a cut.
THEOREM LeaseKeepsCuts == ASSUME NEW c, c \in cuts, Renew PROVE c \in cuts'
  BY DEF Renew

THEOREM TypeInvariant == Spec => []TypeOK
<1>1. Init => TypeOK BY DEF Init, TypeOK
<1>2. TypeOK /\ [Next]_vars => TypeOK' BY DEF TypeOK, Next, vars, Cut, Renew, Lift
<1>. QED BY <1>1, <1>2, PTL DEF Spec
==========================================================================
