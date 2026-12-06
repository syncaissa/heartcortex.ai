------------------------------- MODULE Warden -------------------------------
(***************************************************************************)
(* The kill switch: the Warden decides for itself (HEART Warden 1.0,       *)
(* Sections 5, 6.2, 10; HEART API Standard 1.0, Section 7.4 rules 16 and   *)
(* 20).                                                                    *)
(*                                                                         *)
(* The Core and the Warden are separate judges. The AI has power only      *)
(* while the Warden holds a lease it accepted itself; the Core's verdict   *)
(* never adds power. The Warden has its OWN pins (changed only with the    *)
(* owner's presence it verifies), its OWN nonce (issued in its signed      *)
(* status), and its OWN time floor (kept in its sealed store, raised to   *)
(* the newest witnessed head in a message it accepts, grown by its        *)
(* monotonic counter). Its trusted time is that floor (its wall clock is   *)
(* taken as unset). Its cut set and cut epoch are those of KillSwitch.tla. *)
(*                                                                         *)
(* The attacker:                                                           *)
(*  - The Command Center is compromised: it signs any lease with the       *)
(*    pinned key "cc" (any nonce, any issuedAt, any certificate log). Its  *)
(*    lease certificate ends at CertEnd (revoked or expired).              *)
(*  - Another Command Center, "evil", signs leases with its own key; the   *)
(*    host (or a compromised Core) moves the Core to it without the        *)
(*    owner's presence.                                                    *)
(*  - The host forges messages (bad signatures under any key), relays,     *)
(*    withholds, replays, and restarts the Warden.                         *)
(* Witnessed heads carry real time (Lift.tla shows the witnesses keep      *)
(* them within minutes of it).                                             *)
(*                                                                         *)
(* A forgery is a lease whose signature fails under a key the Warden       *)
(* pinned. Everything else it refuses is an error: a nonce it never        *)
(* issued or already used, a key it has not pinned, a certificate that     *)
(* ended on its trusted time. Forgeries and errors are counted in the      *)
(* signed status (saturating at Threshold here) and never tamper: tamper   *)
(* is only what the Warden senses itself (its sensors, its store's check,  *)
(* its firmware hash, its watchdog). Remote input never tampers.           *)
(*                                                                         *)
(* ForgeriesTamper, ErrorsTamper, WardenTakesCorePins, CertOnSignedTime    *)
(* and FloorPersists (FALSE) are the mutations.                            *)
(***************************************************************************)
EXTENDS Integers

CONSTANTS MaxT, CertEnd, Threshold, MaxNonce, Cap,
    ForgeriesTamper,       \* mutation: Threshold forgeries tamper the Warden
    ErrorsTamper,          \* mutation: Threshold validly signed leases with an unknown nonce tamper the Warden
    WardenTakesCorePins,   \* mutation: the Warden takes its pins from the Core
    CertOnSignedTime,      \* mutation: the certificate's end is checked against the lease's issuedAt only
    FloorPersists          \* FALSE is a mutation: the time floor is kept in RAM only

Keys == {"cc", "evil"}
Max(a, b) == IF a > b THEN a ELSE b

VARIABLES
    rt,        \* real time
    cPin,      \* the Core's pinned Command Center key
    wPin,      \* the Warden's own pinned Command Center key
    wNonce,    \* the Warden's outstanding nonce (0: none)
    nextN,     \* the next nonce the Warden issues
    wFloor,    \* the Warden's time floor (its trusted time)
    wLeft,     \* the accepted lease's time left on the Warden's counter
    wKey,      \* ghost: the key that signed the accepted lease
    forg,      \* the Warden's forgery count in its signed status (saturating at Threshold)
    errs,      \* the Warden's error count in its signed status (saturating at Threshold)
    tamper,    \* the Warden is tampered (permanent)
    remoteT,   \* ghost: tamper was set by a remote message (a lease or a head), not by the Warden's own senses
    lateSeen,  \* ghost: the Warden accepted a witnessed head dated after CertEnd
    badLease   \* ghost: a lease under the ended certificate was accepted after that

vars == <<rt, cPin, wPin, wNonce, nextN, wFloor, wLeft, wKey, forg, errs, tamper, remoteT, lateSeen, badLease>>

Init ==
    /\ rt = 0 /\ cPin = "cc" /\ wPin = "cc" /\ wNonce = 0 /\ nextN = 1 /\ wFloor = 0
    /\ wLeft = 0 /\ wKey = "cc" /\ forg = 0 /\ errs = 0 /\ tamper = FALSE /\ remoteT = FALSE
    /\ lateSeen = FALSE /\ badLease = FALSE

Power == wLeft > 0 /\ ~tamper

Tick ==
    /\ rt < MaxT /\ rt' = rt + 1
    /\ wFloor' = IF wFloor > 0 THEN wFloor + 1 ELSE 0      \* grows with the monotonic counter
    /\ wLeft' = IF wLeft > 0 THEN wLeft - 1 ELSE 0
    /\ UNCHANGED <<cPin, wPin, wNonce, nextN, wKey, forg, errs, tamper, remoteT, lateSeen, badLease>>

\* The Warden issues a fresh nonce in its signed status.
Issue ==
    /\ nextN <= MaxNonce /\ ~tamper
    /\ wNonce' = nextN /\ nextN' = nextN + 1
    /\ UNCHANGED <<rt, cPin, wPin, wFloor, wLeft, wKey, forg, errs, tamper, remoteT, lateSeen, badLease>>

CertOK(ia, h) == ia <= CertEnd /\ (CertOnSignedTime \/ Max(wFloor, h) <= CertEnd)

\* A lease signed by key k (good: the signature verifies), echoing nonce n, issued at ia, whose
\* certificate's log has its newest witnessed head at h, reaches the Warden.
Lease(k, n, ia, h, good) ==
    /\ ~tamper
    /\ LET forgery == k = wPin /\ ~good
           error   == ~forgery /\ ~(k = wPin /\ good /\ n # 0 /\ n = wNonce /\ CertOK(ia, h))
           f2      == IF forgery /\ forg < Threshold THEN forg + 1 ELSE forg
           e2      == IF error /\ errs < Threshold THEN errs + 1 ELSE errs
           \* a mutation may let counted remote input tamper the Warden
           t2      == \/ ForgeriesTamper /\ forgery /\ f2 >= Threshold
                      \/ ErrorsTamper /\ k = wPin /\ good /\ n # wNonce /\ e2 >= Threshold
       IN
       /\ forg' = f2 /\ errs' = e2
       /\ tamper' = (tamper \/ t2) /\ remoteT' = (remoteT \/ t2)
       /\ IF forgery \/ error
            THEN UNCHANGED <<wNonce, wFloor, wLeft, wKey, lateSeen, badLease>>
            ELSE /\ wNonce' = 0 /\ wLeft' = Cap /\ wKey' = k
                 /\ wFloor' = Max(wFloor, h)
                 /\ badLease' = (badLease \/ lateSeen)
                 /\ lateSeen' = (lateSeen \/ h > CertEnd)
    /\ UNCHANGED <<rt, cPin, wPin, nextN>>

\* Another message the Warden accepts carries a witnessed head dated h (a logged cut, a verified
\* revocation list, a Lift's proofs).
Head(h) ==
    /\ ~tamper
    /\ wFloor' = Max(wFloor, h) /\ lateSeen' = (lateSeen \/ h > CertEnd)
    /\ UNCHANGED <<rt, cPin, wPin, wNonce, nextN, wLeft, wKey, forg, errs, tamper, remoteT, badLease>>

\* The Warden senses tamper itself: its enclosure, its store failing its check, its firmware hash,
\* its heartbeat watchdog. This is the only way to tamper.
Sense ==
    /\ ~tamper /\ tamper' = TRUE /\ wLeft' = 0
    /\ UNCHANGED <<rt, cPin, wPin, wNonce, nextN, wFloor, wKey, forg, errs, remoteT, lateSeen, badLease>>

\* The host restarts the Warden: the lease and the nonce are lost; the sealed store is kept.
Restart ==
    /\ wLeft' = 0 /\ wNonce' = 0
    /\ wFloor' = IF FloorPersists THEN wFloor ELSE 0
    /\ UNCHANGED <<rt, cPin, wPin, nextN, wKey, forg, errs, tamper, remoteT, lateSeen, badLease>>

\* The Core is moved to Command Center key k without the owner's presence.
Move(k) ==
    /\ cPin' = k
    /\ wPin' = IF WardenTakesCorePins THEN k ELSE wPin
    /\ UNCHANGED <<rt, wNonce, nextN, wFloor, wLeft, wKey, forg, errs, tamper, remoteT, lateSeen, badLease>>

Next ==
    \/ Tick \/ Issue \/ Restart \/ Sense
    \/ \E k \in Keys : Move(k)
    \/ \E h \in 0..rt : Head(h)
    \/ \E k \in Keys, n \in 0..MaxNonce, ia \in 0..MaxT, h \in 0..rt, good \in BOOLEAN : Lease(k, n, ia, h, good)

Spec == Init /\ [][Next]_vars

\* Remote input never tampers: no run of forgeries (bad signatures under pinned keys, any number) or
\* of validly signed messages (unknown nonces, unpinned keys, ended certificates) from the network,
\* the host or a breached Command Center tampers the Warden. Only what the Warden senses itself does.
\* Rules: API-7.4.20, W-10.1, W-10.2, Part6-6.2.9
NoRemoteTamper == ~remoteT
\* The AI has power only under a lease signed by the key the owner pinned in the Warden.
\* Rules: W-3.8, W-5.1
PowerOnlyUnderPinned == Power => wKey = "cc"
\* Once the Warden has accepted a witnessed head dated after its Command Center's lease certificate
\* ended, it never again accepts a lease under that certificate, however the lease is dated.
\* Rules: API-7.4.16, W-5.1
NoLeaseAfterCertEnd == ~badLease
=============================================================================
