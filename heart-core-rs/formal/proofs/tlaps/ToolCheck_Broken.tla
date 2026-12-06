------------------------- MODULE ToolCheck_Broken -------------------------
(* The tool check with one rule broken: here a lease clears every cut. The same proof must FAIL,
   which shows that prove.sh reports a proof that does not go through. *)
EXTENDS Naturals, FiniteSets, TLAPS
VARIABLES cuts, lease
Renew == lease' = TRUE /\ cuts' = {}

THEOREM LeaseKeepsCuts == ASSUME NEW c, c \in cuts, Renew PROVE c \in cuts'
  BY DEF Renew
==========================================================================
