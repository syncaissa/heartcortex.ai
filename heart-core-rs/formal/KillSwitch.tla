----------------------------- MODULE KillSwitch -----------------------------
(***************************************************************************)
(* The kill switch on the device and its Warden: Lease, Cut, Lift          *)
(* (HEART API Standard 1.0, Section 7.4 rules 3 and 8-15, and the          *)
(* who-lifts table of rule 13, also in HEART Command Center 1.0,           *)
(* Section 4.4). Lift.tla checks the log side of a wide cut's Lift.        *)
(*                                                                         *)
(* The rule: the brain runs only while there is a valid Lease AND no Cut   *)
(* in force. A Lease never removes a Cut. Only a Lift removes a Cut, and   *)
(* only the one it names.                                                  *)
(*                                                                         *)
(* The attacker:                                                           *)
(*  - The Command Center is compromised: it signs any lease (any nonce it  *)
(*    has seen, any epoch, any length) and any Lift the Command Center may *)
(*    sign (including the operator's part).                                *)
(*  - The host restarts the device and the Warden at any time, and         *)
(*    delivers, delays, reorders and replays any message, any number of    *)
(*    times. Cut messages may arrive late or never.                        *)
(*  - A cut authority's key may be stolen: the attacker may make any cut.  *)
(*    (Cuts only take away, so this is a denial of service; wide ones it   *)
(*    cannot log stay provisional and lapse.)                              *)
(* Signatures cannot be forged: the owner's presence, the key holders and  *)
(* the root (with its witnessed log, Lift.tla) are honest.                 *)
(*                                                                         *)
(* Time is the device's monotonic clock, as counters that saturate: the    *)
(* lease's time left, and each cut's age since the device recorded it.     *)
(* That keeps the state space finite with no end of time, so liveness can  *)
(* be checked. The cut set, seen IDs, epoch and ages are in the Warden's   *)
(* store and survive restarts; the lease and the nonce do not.             *)
(*                                                                         *)
(* The Warden's own cuts (kind "own": its watchdog, cut_by, the AI-off     *)
(* latch, tamper, the end of auto mode, and every other cut the Warden     *)
(* makes) sit in the same cut set. No lease clears them; they are lifted   *)
(* only as own cuts: the Command Center's lift key and the owner in        *)
(* person, with presence the Warden checks itself.                         *)
(* Each cut here has its own ID; CutIds.tla checks IDs per signer.         *)
(*                                                                         *)
(* The Check*, LiftNeedsRootSig, LeaseRemovesCut, LeaseClearsOwn, Persist  *)
(* and ProofWithoutRoot switches each turn one rule off: the mutation      *)
(* configurations, which must fail.                                        *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS
    Kind,            \* Kind[c]: the table row of cut c (who made it)
    Rooted,          \* a root is pinned (only then is anything wide)
    Physical,        \* a physical system (a self-cut needs the owner too)
    Nonces,          \* the renewal nonces the device may draw
    Cap,             \* the built-in lease ceiling
    MaxLen,          \* the longest lease a compromised Command Center signs (more than Cap)
    TripWait, WideWait, ProvTime, DrillTime,
    CheckNonce, CheckEpoch, LiftNeedsRootSig, CheckWait, LeaseRemovesCut, Persist,
    LeaseClearsOwn,  \* mutation: an accepted lease clears the Warden's own cuts (the watchdog's among them)
    ProofWithoutRoot  \* mutation: with no root, the device still asks a log proof for a wide cut

Cuts == DOMAIN Kind
Kinds == {"owner", "self", "cc", "trip", "ccwide", "wide", "prov", "drill", "own"}
ASSUME \A c \in Cuts : Kind[c] \in Kinds
\* Without a root nothing is wide (rule 10.1); with a root, a Command Center wide cut is "wide".
ASSUME \A c \in Cuts : (Kind[c] \in {"wide", "prov"} => Rooted) /\ (Kind[c] = "ccwide" => ~Rooted)
ASSUME Cap < MaxLen

Compromised == {"CC"}
HonestP == {"Owner", "KH", "Root"}

\* Rule 13: who must sign (or be present for) the Lift of cut c.
Needs(c) ==
    CASE Kind[c] = "owner"  -> {"Owner"}
      [] Kind[c] = "self"   -> IF Physical THEN {"CC", "Owner"} ELSE {"CC"}
      [] Kind[c] = "cc"     -> {"CC", "Owner"}
      [] Kind[c] = "trip"   -> {"CC", "Owner"}
      [] Kind[c] = "ccwide" -> {"KH"}
      [] Kind[c] \in {"wide", "prov"} -> {"Root"}   \* root restore + lift in the witnessed log (Lift.tla)
      [] Kind[c] = "drill"  -> {}
      [] Kind[c] = "own"    -> {"CC", "Owner"}  \* lift key + the owner in person, presence the Warden checks
WaitOf(c) == CASE Kind[c] = "trip" -> TripWait [] Kind[c] = "ccwide" -> WideWait [] OTHER -> 0
LapseOf(c) == CASE Kind[c] = "prov" -> ProvTime [] Kind[c] = "drill" -> DrillTime [] OTHER -> 0
AgeCap(c) == IF WaitOf(c) > LapseOf(c) THEN WaitOf(c) ELSE LapseOf(c)
Liftable(c) == Kind[c] # "drill"

\* What the device checks (a mutation may weaken it).
DeviceNeeds(c) == IF ProofWithoutRoot /\ Kind[c] = "ccwide" THEN {"Root"} ELSE
                  IF ~LiftNeedsRootSig /\ Kind[c] \in {"wide", "prov"} THEN {"CC"} ELSE Needs(c)
DeviceOK(c, A, ag) == Liftable(c) /\ DeviceNeeds(c) \subseteq A /\ (CheckWait => ag >= WaitOf(c))
\* What the table allows.
Rightful(c, A, ag) == Liftable(c) /\ Needs(c) \subseteq A /\ ag >= WaitOf(c)

NoNonce == 0
Min(a, b) == IF a < b THEN a ELSE b

VARIABLES
    issued,     \* cuts their signer has made (on the network from then on)
    cset,       \* Warden store: cuts in force
    seen,       \* Warden store: cut IDs ever recorded
    epoch,      \* Warden store: the cut epoch (cuts recorded)
    age,        \* Warden store: monotonic time since each cut was recorded (saturating)
    appr,       \* appr[c]: honest principals that have approved lifting c
    pubN,       \* nonces the device has published (the Command Center has seen them)
    outN,       \* the outstanding renewal nonce (RAM)
    brain,      \* the Warden powers the brain
    left,       \* the accepted lease's time left (RAM)
    lEpoch,     \* the epoch the accepted lease named (RAM)
    lOK,        \* ghost: the accepted lease echoed the outstanding nonce and the epoch at the time
    powered,    \* ghost: nonces whose lease was accepted
    dup,        \* ghost: a nonce's lease was accepted twice
    badRemoval  \* ghost: a cut left the cut set other than by its rightful Lift or lapse

vars == <<issued, cset, seen, epoch, age, appr, pubN, outN, brain, left, lEpoch, lOK, powered, dup, badRemoval>>

TypeOK ==
    /\ issued \subseteq Cuts /\ cset \subseteq seen /\ seen \subseteq Cuts
    /\ epoch \in 0..Cardinality(Cuts) /\ left \in 0..MaxLen

Init ==
    /\ issued = {} /\ cset = {} /\ seen = {} /\ epoch = 0 /\ age = [c \in Cuts |-> 0]
    /\ appr = [c \in Cuts |-> {}] /\ pubN = {} /\ outN = NoNonce
    /\ brain = FALSE /\ left = 0 /\ lEpoch = 0 /\ lOK = FALSE
    /\ powered = {} /\ dup = FALSE /\ badRemoval = FALSE

\* The Warden's rule, evaluated after every step.
On(l, le, ep, cs) == l > 0 /\ (CheckEpoch => le = ep) /\ cs = {}

Tick ==
    /\ age' = [c \in Cuts |-> IF c \in cset THEN Min(age[c] + 1, AgeCap(c)) ELSE age[c]]
    /\ left' = IF left > 0 THEN left - 1 ELSE 0
    /\ brain' = On(left', lEpoch, epoch, cset)
    /\ UNCHANGED <<issued, cset, seen, epoch, appr, pubN, outN, lEpoch, lOK, powered, dup, badRemoval>>

\* The device asks for a renewal with a fresh random nonce.
Request(n) ==
    /\ n \notin pubN
    /\ pubN' = pubN \cup {n} /\ outN' = n
    /\ UNCHANGED <<issued, cset, seen, epoch, age, appr, brain, left, lEpoch, lOK, powered, dup, badRemoval>>

\* Any lease the compromised Command Center signs, delivered whenever the host likes. With the nonce
\* check off, a pre-signed lease for any nonce is accepted (the Command Center can guess none).
Lease(n, e, len) ==
    /\ CheckNonce => (outN # NoNonce /\ n = outN)
    /\ CheckEpoch => e = epoch
    /\ len <= Cap
    /\ outN' = NoNonce
    /\ left' = len /\ lEpoch' = e
    /\ lOK' = (outN # NoNonce /\ n = outN /\ e = epoch)
    /\ powered' = powered \cup {n} /\ dup' = (dup \/ n \in powered)
    /\ cset' = IF LeaseRemovesCut THEN {}
              ELSE IF LeaseClearsOwn THEN {c \in cset : Kind[c] # "own"} ELSE cset
    /\ badRemoval' = (badRemoval \/ cset' # cset)
    /\ brain' = On(len, e, epoch, cset')
    /\ UNCHANGED <<issued, seen, epoch, age, appr, pubN>>

\* A cut's signer makes it (any signer, honest or with a stolen key; for "own", the Warden itself).
Issue(c) ==
    /\ c \notin issued /\ issued' = issued \cup {c}
    /\ UNCHANGED <<cset, seen, epoch, age, appr, pubN, outN, brain, left, lEpoch, lOK, powered, dup, badRemoval>>

\* A valid, unseen cut is applied with no time check at all (rule 9.1).
DeliverCut(c) ==
    /\ c \in issued /\ c \notin seen
    /\ cset' = cset \cup {c} /\ seen' = seen \cup {c} /\ epoch' = epoch + 1
    /\ age' = [age EXCEPT ![c] = 0]
    /\ brain' = FALSE
    /\ UNCHANGED <<issued, appr, pubN, outN, left, lEpoch, lOK, powered, dup, badRemoval>>

\* An honest principal decides to lift cut c (the owner is present, the key holders sign, the root signs).
Approve(p, c) ==
    /\ c \in issued /\ p \in Needs(c) /\ p \notin appr[c]
    /\ appr' = [appr EXCEPT ![c] = @ \cup {p}]
    /\ UNCHANGED <<issued, cset, seen, epoch, age, pubN, outN, brain, left, lEpoch, lOK, powered, dup, badRemoval>>

\* A Lift for cut c carrying the approvals A (what the attacker holds plus what honest parties gave).
Lift(c, A) ==
    /\ c \in cset
    /\ A \subseteq Compromised \cup appr[c]
    /\ DeviceOK(c, A, age[c])
    /\ cset' = cset \ {c}
    /\ badRemoval' = (badRemoval \/ ~Rightful(c, A, age[c]))
    /\ brain' = On(left, lEpoch, epoch, cset')
    /\ UNCHANGED <<issued, seen, epoch, age, appr, pubN, outN, left, lEpoch, lOK, powered, dup>>

RightfulLift(c) == Lift(c, Needs(c))

\* A provisional (unlogged) wide cut lapses after ProvTime; a drill ends after DrillTime.
Lapse(c) ==
    /\ c \in cset /\ Kind[c] \in {"prov", "drill"} /\ age[c] >= LapseOf(c)
    /\ cset' = cset \ {c}
    /\ brain' = On(left, lEpoch, epoch, cset')
    /\ UNCHANGED <<issued, seen, epoch, age, appr, pubN, outN, left, lEpoch, lOK, powered, dup, badRemoval>>

\* The host restarts the device and the Warden. RAM is lost; the Warden's store is kept (unless Persist is off).
Restart ==
    /\ brain' = FALSE /\ left' = 0 /\ outN' = NoNonce /\ lOK' = FALSE
    /\ IF Persist
         THEN UNCHANGED <<cset, seen, epoch, age, badRemoval>>
         ELSE /\ cset' = {} /\ seen' = {} /\ epoch' = 0 /\ age' = [c \in Cuts |-> 0]
              /\ badRemoval' = (badRemoval \/ cset # {})
    /\ UNCHANGED <<issued, appr, pubN, lEpoch, powered, dup>>

Next ==
    \/ Tick \/ Restart
    \/ \E n \in Nonces : Request(n)
    \* the Command Center learns the epoch from renewal requests: a lease names one the device has had
    \/ \E n \in Nonces, e \in 0..epoch, len \in 1..MaxLen : Lease(n, e, len)
    \/ \E c \in Cuts : Issue(c) \/ DeliverCut(c) \/ Lapse(c)
    \/ \E c \in Cuts, p \in HonestP : Approve(p, c)
    \/ \E c \in Cuts, A \in SUBSET (Compromised \cup HonestP) : Lift(c, A)

Spec == Init /\ [][Next]_vars

\* Fairness for honest parties only: time passes, an approved Lift is eventually delivered, a lapse
\* happens. The attacker's actions (restarts, replays, leases) get no fairness.
Fairness ==
    /\ WF_vars(Tick)
    /\ \A c \in Cuts : WF_vars(RightfulLift(c)) /\ WF_vars(Lapse(c))
FairSpec == Spec /\ Fairness

(***************************************************************************)
(* Safety                                                                  *)
(***************************************************************************)
\* Brain on => a valid lease that echoed the current nonce, names the current epoch, has time left,
\* and no cut in force.
\* Rules: API-7.4.3.1, API-7.4.3.2, API-7.4.7, API-7.4.9.3, W-4.3, W-5.3, W-5.4, Part6-6.2.2
BrainSafe == brain => (left > 0 /\ lOK /\ lEpoch = epoch /\ cset = {})
\* No cut leaves the cut set except by its rightful Lift (rule 13) or its lapse. No lease, restart,
\* replay or reordering removes a cut, so no message raises capability except a rightful Lift.
\* Rules: API-7.4.9.3, API-7.4.13, API-7.4.15, W-5.7, W-6.3.1, W-6.3.3, W-6.3.4, W-12.1, Part6-6.2.2
NoWrongfulRemoval == ~badRemoval
\* No lease outlives its length on the monotonic clock (and none is longer than the ceiling).
\* Rules: API-7.4.3, W-5.5, W-5.6
LeaseBounded == left <= Cap /\ (brain => left > 0)
\* A nonce's lease is accepted at most once (replays are worthless).
\* Rules: API-7.4.3.1, W-5.3
OneUse == ~dup

(***************************************************************************)
(* Liveness (under FairSpec)                                               *)
(***************************************************************************)
\* The honest part of what the table needs has been given (the Command Center's part is available).
Intent(c) == (Needs(c) \cap HonestP) \subseteq appr[c]
\* Every cut whose rightful authority lifts it is eventually lifted, and stays lifted.
\* Rules: API-7.4.13, Part6-6.2.8
LiftLive == \A c \in Cuts : Liftable(c) => ((c \in cset /\ Intent(c)) ~> [](c \notin cset))
\* An unlogged (provisional) wide cut lapses; a drill ends.
\* Rules: API-7.4.10.3, CC-4.6.5
LapseLive == \A c \in Cuts : Kind[c] \in {"prov", "drill"} => (c \in cset ~> [](c \notin cset))

\* Cut kinds for the configurations.
KindsA == <<"owner", "trip", "wide">>     \* rooted, physical
KindsB == <<"self", "prov", "drill">>     \* rooted, physical
KindsC == <<"cc", "ccwide", "self">>      \* no root, not physical
KindsD == <<"own", "owner", "cc">>        \* rooted, physical: a Warden own cut (the watchdog) beside others
=============================================================================
