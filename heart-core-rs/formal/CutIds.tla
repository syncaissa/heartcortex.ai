------------------------------- MODULE CutIds -------------------------------
(***************************************************************************)
(* The kill switch: cut IDs are per signer (HEART API Standard 1.0,        *)
(* Section 7.4 rule 9.4; HEART Warden 1.0, Section 6.2 rule 3).            *)
(*                                                                         *)
(* The device keys its seen IDs and its cut set on (signer, cut ID). A cut *)
(* whose ID another signer used is a new cut; the same signer with the     *)
(* same ID is a duplicate (answered 200, not applied again).               *)
(*                                                                         *)
(* The signers: a cut authority ("auth"), honest, whose cut is a real      *)
(* recall; the owner's key ("owner"); and the Warden's own cuts            *)
(* ("warden"), whose ID a compromised host may choose. The attacker holds  *)
(* the owner's key and the host: it sends cuts and drills (a drill records *)
(* its ID and ends at once) under "owner" and "warden" with any ID, any    *)
(* number of times, and lifts any of them at any time. The network         *)
(* replays and reorders every message, the recall included. The authority *)
(* sends its recall with any ID, and may retract it.                       *)
(*                                                                         *)
(* SharedIds and NoDuplicateCheck are the mutations.                       *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Ids,
    SharedIds,          \* mutation: one ID namespace across signers (seen IDs keyed on the ID alone)
    NoDuplicateCheck    \* mutation: a cut the device has seen is applied again

Signers == {"auth", "owner", "warden"}
Attacker == {"owner", "warden"}

VARIABLES
    cset,     \* the cut set: <<signer, id>> in force
    seen,     \* the seen IDs: <<signer, id>> ever recorded
    lifted,   \* ghost: cuts lifted by their rightful authority
    got       \* ghost: IDs of the authority's recall that reached the device

vars == <<cset, seen, lifted, got>>

Init == cset = {} /\ seen = {} /\ lifted = {} /\ got = {}

Seen(s, i) == IF SharedIds THEN \E t \in Signers : <<t, i>> \in seen ELSE <<s, i>> \in seen

\* A cut (or, from the attacker, a drill) signed by s with ID i reaches the device.
Deliver(s, i, drill) ==
    /\ drill => s \in Attacker
    /\ got' = IF s = "auth" THEN got \cup {i} ELSE got
    /\ IF Seen(s, i) /\ ~NoDuplicateCheck
         THEN UNCHANGED <<cset, seen, lifted>>                     \* duplicate (or 409): not applied
         ELSE /\ seen' = seen \cup {<<s, i>>}
              /\ cset' = IF drill THEN cset ELSE cset \cup {<<s, i>>}
              /\ UNCHANGED lifted

\* A cut in force is lifted: the attacker lifts its own; the authority retracts its recall.
Lift(s, i) ==
    /\ <<s, i>> \in cset
    /\ cset' = cset \ {<<s, i>>} /\ lifted' = lifted \cup {<<s, i>>}
    /\ UNCHANGED <<seen, got>>

Next ==
    \/ \E s \in Signers, i \in Ids, drill \in BOOLEAN : Deliver(s, i, drill)
    \/ \E s \in Signers, i \in Ids : Lift(s, i)

Spec == Init /\ [][Next]_vars

\* The authority's recall, once it reaches the device, is in force until the authority lifts it,
\* whatever IDs the owner, the host or the Warden used before.
\* Rules: API-7.4.9.4, W-6.2.3
RecallObeyed == \A i \in got : <<"auth", i>> \in cset \/ <<"auth", i>> \in lifted
\* A lifted cut stays lifted: a replay of it is a duplicate.
\* Rules: API-7.4.9.4, API-7.4.15
LiftStays == lifted \cap cset = {}
=============================================================================
