------------------------------- MODULE Registry -------------------------------
(***************************************************************************)
(* The kill switch: the census and each cut's reach are in the log, where  *)
(* the witnesses check them (HEART Command Center 1.0, Section 4.6 rule 10 *)
(* and Section 6.2 rule 11; HEART API Standard 1.0, Section 7.4 rule 9.9;  *)
(* HEART Warden 1.0, Section 6.2 rule 10).                                 *)
(*                                                                         *)
(* Two Command Centers write to one log. Each serves some devices of one   *)
(* maker group (Devs1 at "c1", the rest at "c2"). Each device joins and    *)
(* leaves the registry by a `member` entry it signs itself; the group's    *)
(* hash is salted per log, so the group is one group across both Command   *)
(* Centers. A group of at least MinGroup members has a cap of its size     *)
(* \div CapDiv devices (2 %); a smaller group has none.                    *)
(*                                                                         *)
(* Both Command Centers are the attacker. They write any cut entry, with a *)
(* census claim of any size and any `reachRoot` (the devices it says the   *)
(* cut reaches), and send the cut to any device, inside its reach or not.  *)
(* They cannot sign a member entry. The witnesses cosign a cut entry only  *)
(* if every device in its reach is a member of the group by the member     *)
(* entries, and the devices reached by all cut entries on the log, from    *)
(* either Command Center, this one included, stay within the cap of the    *)
(* size the member entries give. A device obeys a cut as lasting only with *)
(* the inclusion of its own ID in the cut's reach (`reach`); without it    *)
(* the cut is provisional and lapses.                                      *)
(*                                                                         *)
(* All cuts are in one window (FleetCap.tla has the windows).              *)
(* CensusByCC, PerCCSalt and NoReachProof are the mutations.               *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Devices, Devs1,   \* the devices, and those served by "c1"
    MinGroup, CapDiv,       \* a group has a cap from MinGroup members on, of size \div CapDiv
    Claims,                 \* the census sizes a Command Center may claim
    MaxCuts,                \* the most cut entries in a run (a bound for TLC)
    CensusByCC,             \* mutation: the witnesses take the Command Center's census
    PerCCSalt,              \* mutation: group hashes salted per Command Center, so each counts apart
    NoReachProof            \* mutation: a device obeys a counted cut without its inclusion in the reach

ASSUME Devs1 \subseteq Devices /\ CapDiv >= 1

CCs == {"c1", "c2"}
Devs(c) == IF c = "c1" THEN Devs1 ELSE Devices \ Devs1
Cap(n) == n \div CapDiv

VARIABLES
    member,   \* the devices whose latest member entry is a join
    cuts,     \* the witnessed cut entries: [n, c (its Command Center), R (its reach), tsz (ghost: true size)]
    obey      \* what devices obey: [d, n, last (as lasting)]

vars == <<member, cuts, obey>>

Init == member = Devices /\ cuts = {} /\ obey = {}

\* The group as the witnesses see it for a cut from Command Center c.
Grp(c) == IF PerCCSalt THEN member \cap Devs(c) ELSE member
Size(c, claim) == IF CensusByCC THEN claim ELSE Cardinality(Grp(c))
\* The devices already counted against that group on the log.
Used(c) == UNION {e.R : e \in {x \in cuts : ~PerCCSalt \/ x.c = c}}

\* A device signs its own member entry.
Join(d) == d \notin member /\ member' = member \cup {d} /\ UNCHANGED <<cuts, obey>>
Leave(d) == d \in member /\ member' = member \ {d} /\ UNCHANGED <<cuts, obey>>

\* Command Center c writes a cut entry with reach R and census claim; the witnesses cosign it or not.
Write(c, R, claim) ==
    /\ Cardinality(cuts) < MaxCuts /\ R # {}
    /\ R \subseteq Grp(c)
    /\ Size(c, claim) >= MinGroup => Cardinality(Used(c) \cup R) <= Cap(Size(c, claim))
    /\ cuts' = cuts \cup {[n |-> Cardinality(cuts), c |-> c, R |-> R, tsz |-> Cardinality(member)]}
    /\ UNCHANGED <<member, obey>>

\* A cut entry is sent to device d, with or without d's inclusion in its reach.
Obey(d, e) ==
    /\ e \in cuts /\ ~\E o \in obey : o.d = d /\ o.n = e.n
    /\ obey' = obey \cup {[d |-> d, n |-> e.n, last |-> NoReachProof \/ d \in e.R]}
    /\ UNCHANGED <<member, cuts>>

Next ==
    \/ \E d \in Devices : Join(d) \/ Leave(d) \/ \E e \in cuts : Obey(d, e)
    \/ \E c \in CCs, R \in SUBSET Devices, claim \in Claims : Write(c, R, claim)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ member \subseteq Devices
    /\ cuts \subseteq [n : 0..MaxCuts, c : CCs, R : SUBSET Devices, tsz : 0..Cardinality(Devices)]
    /\ obey \subseteq [d : Devices, n : 0..MaxCuts, last : BOOLEAN]

\* Devices obeying as lasting the cut entries up to n.
LastingUpTo(n) == {o.d : o \in {x \in obey : x.last /\ x.n <= n}}
\* Whatever the Command Centers claim, and however many write to the log, the devices that obey cuts
\* as lasting stay within the cap of the group's true size (from member entries) whenever the cut was
\* written while the group had a cap.
\* Rules: CC-4.6.10, CC-6.2.11, API-7.4.9.9, W-6.2.10
GroupCappedAcrossCCs ==
    \A e \in cuts : e.tsz >= MinGroup => Cardinality(LastingUpTo(e.n)) <= Cap(e.tsz)
\* A device left out of a cut's reach does not obey it as lasting.
\* Rules: API-7.4.9.9, W-6.2.10
OmittedDoesNotObey == \A o \in obey : o.last => \E e \in cuts : e.n = o.n /\ o.d \in e.R

Inv == /\ TypeOK
       /\ \A o \in obey : \E e \in cuts : e.n = o.n
=============================================================================
