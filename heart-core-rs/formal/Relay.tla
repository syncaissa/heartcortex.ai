-------------------------------- MODULE Relay --------------------------------
(***************************************************************************)
(* The kill switch: relays check before they fan out (HEART Command Center *)
(* 1.0, Section 4.9 rules 1 to 3 and Section 3 rule 10; HEART API Standard *)
(* 1.0, Section 7.4 rules 15 and 20; HEART Part 4, the bridge rules).      *)
(*                                                                         *)
(* An honest relay (a Command Center, bridge or gateway) sends switch      *)
(* messages to the devices behind it. Two sources send to the relay: the   *)
(* honest Command Center ("cc"), which signs every message with its pinned *)
(* key "kcc", and a forger ("x"), which sends any number of messages whose *)
(* signature fails, naming any key, "kcc" included. The forger also sends  *)
(* straight to the devices. A tick is a minute; Block ticks are an hour.   *)
(*                                                                         *)
(* The relay's rules: it verifies each message once before it sends it to  *)
(* any device, and sends it only if it verifies; it counts each failure    *)
(* against the source, never against the key the message names; after      *)
(* Limit failures from one source within Block ticks it takes nothing from *)
(* that source for Block ticks. Each device verifies everything it gets,   *)
(* and checks at most DevLimit messages a tick from one source that is not *)
(* its relay.                                                              *)
(*                                                                         *)
(* FanOutFirst, ChargeNamedKey and NoDeviceLimit are the mutations.        *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Devices,    \* the devices behind the relay
    Limit,            \* failures from one source that block it (10 an hour)
    Block,            \* how long a block lasts, and the failure window, in ticks
    DevLimit,         \* messages a tick a device checks from one source not its relay (10 a minute)
    Tmax,             \* the last tick
    MaxMsgs,          \* messages sent to the relay per tick (a bound for TLC)
    FanOutFirst,      \* mutation: the relay sends a message on before it verifies it
    ChargeNamedKey,   \* mutation: the relay counts a failure against the key the message names
    NoDeviceLimit     \* mutation: a device checks every message from any source

ASSUME Limit >= 1 /\ Block >= 1 /\ DevLimit >= 1

Sources == {"cc", "x"}
Keys == {"kcc", "kx"}

VARIABLES
    now,
    fails,      \* fails[w]: the relay's failures charged to w (a source, or a key in the mutation), this window
    until,      \* until[w]: the relay takes nothing from w before this tick
    sent,       \* messages relayed to the relay this tick (bounded)
    fwdForged,  \* ghost: forged messages the relay passed to a device
    devChecks,  \* devChecks[d]: messages device d checked this tick from the forger directly
    lost        \* ghost: a genuine message from the honest Command Center was not passed on

vars == <<now, fails, until, sent, fwdForged, devChecks, lost>>

W == Sources \cup Keys
Init ==
    /\ now = 0 /\ fails = [w \in W |-> 0] /\ until = [w \in W |-> 0] /\ sent = 0
    /\ fwdForged = 0 /\ devChecks = [d \in Devices |-> 0] /\ lost = FALSE

\* Whom the relay charges and blocks for a message from source s naming key k.
Who(s, k) == IF ChargeNamedKey THEN k ELSE s

\* Source s sends the relay one message naming key k; it verifies only if s is the Command Center
\* and k its key (the forger cannot sign with kcc).
Send(s, k) ==
    /\ sent < MaxMsgs
    /\ s = "cc" => k = "kcc"
    /\ LET ok == s = "cc" /\ k = "kcc"
           w == Who(s, k)
           blocked == now < until[w]
       IN /\ sent' = sent + 1
          /\ IF blocked
               THEN /\ lost' = (lost \/ ok)
                    /\ fwdForged' = IF FanOutFirst /\ ~ok THEN fwdForged + Cardinality(Devices) ELSE fwdForged
                    /\ UNCHANGED <<fails, until>>
             ELSE IF ok
               THEN UNCHANGED <<fails, until, lost, fwdForged>>     \* verified, then sent to every device
             ELSE /\ fwdForged' = IF FanOutFirst THEN fwdForged + Cardinality(Devices) ELSE fwdForged
                  /\ fails' = [fails EXCEPT ![w] = @ + 1]
                  /\ until' = IF fails[w] + 1 >= Limit THEN [until EXCEPT ![w] = now + Block] ELSE until
                  /\ UNCHANGED lost
    /\ UNCHANGED <<now, devChecks>>

\* The forger sends a message straight to device d; d checks it if it is under its limit for that source.
Direct(d) ==
    /\ devChecks[d] < DevLimit + 1
    /\ NoDeviceLimit \/ devChecks[d] < DevLimit
    /\ devChecks' = [devChecks EXCEPT ![d] = @ + 1]
    /\ UNCHANGED <<now, fails, until, sent, fwdForged, lost>>

Tick ==
    /\ now < Tmax
    /\ now' = now + 1
    /\ sent' = 0 /\ devChecks' = [d \in Devices |-> 0]
    \* the failure window: counts restart every Block ticks
    /\ fails' = IF (now + 1) % Block = 0 THEN [w \in W |-> 0] ELSE fails
    /\ UNCHANGED <<until, fwdForged, lost>>

Next ==
    \/ Tick
    \/ \E s \in Sources, k \in Keys : Send(s, k)
    \/ \E d \in Devices : Direct(d)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ now \in 0..Tmax /\ fails \in [W -> Nat] /\ until \in [W -> 0..(Tmax + Block)]
    /\ sent \in 0..MaxMsgs /\ fwdForged \in Nat /\ devChecks \in [Devices -> 0..(DevLimit + 1)]
    /\ lost \in BOOLEAN

\* No forged message reaches a device through the relay: a forgery costs one check, at the relay.
\* Rules: CC-4.9.1
NoForgeryFannedOut == fwdForged = 0
\* Forgeries never starve the honest Command Center: every genuine message it sends is passed on,
\* whatever keys the forger names.
\* Rules: CC-4.9.2
HonestNotStarved == ~lost
\* A device checks at most DevLimit messages a tick from a source that is not its relay.
\* Rules: CC-4.9.3, API-7.4.20
DirectBounded == \A d \in Devices : devChecks[d] <= DevLimit

Inv == TypeOK
=============================================================================
