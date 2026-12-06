------------------------------ MODULE FleetCap ------------------------------
(***************************************************************************)
(* The kill switch at the Command Center: the group caps, and the limits   *)
(* per authority key on every attempt, with probation (HEART Command       *)
(* Center 1.0, Section 4.6 rules 4 and 10, Section 6.1 rule 5, Section 6.2 *)
(* rule 4).                                                                *)
(*                                                                         *)
(* The attacker holds every authority key in Keys. Each key's first        *)
(* certificate is old, or comes during the run (Certify). The attacker     *)
(* signs any number of cut requests with any key, each naming one          *)
(* registered device (weight 1), valid or refused for another reason (out  *)
(* of scope, a bad certificate, the wrong job). It also sends messages     *)
(* whose signature fails, naming any key. Devices register at any time.   *)
(* Time passes in ticks, with no end.                                      *)
(*                                                                         *)
(* The Command Center follows its rules (the group caps rest on its        *)
(* census; the witnesses hold the per-key sums from the same log):         *)
(*  - Log first. Every request whose signature verifies is written as an   *)
(*    attempt, charged to its key, before it is judged. A message whose    *)
(*    signature fails is charged to no key (it is counted per source).     *)
(*  - A key's charged weight in the last W ticks, this request included,   *)
(*    must stay within Budget, or ProbBudget while the key is within ProbT *)
(*    ticks of its first certificate. Every attempt is charged, accepted   *)
(*    or refused.                                                          *)
(*  - The two groups GA and GB overlap. A group's size is the smallest of  *)
(*    its census counts in the last W ticks and its count now; a census    *)
(*    entry is written at each tick. A group of MinGroup devices or more   *)
(*    has a cap of size \div CapDiv (2 % of at least 100 in the standard,  *)
(*    with no floor); a smaller group has no group cap. A cut is accepted  *)
(*    only if, in each capped group it reaches, the devices reached by     *)
(*    accepted cuts in the last W ticks, from every key together, this cut *)
(*    included, stay within the cap. Cuts accepted while a group was below *)
(*    MinGroup count in its sums too, so a group that reaches MinGroup     *)
(*    takes no new cut until they leave the window; the property speaks of *)
(*    the cuts accepted while it had a cap.                                *)
(*  - All windows slide.                                                   *)
(* The log is kept as sums per tick, by age: index 0 is the tick now,      *)
(* index a the tick a ticks ago. Older ticks leave every window and are    *)
(* dropped.                                                                *)
(*                                                                         *)
(* PerKey, FixedWindow, CensusNow, CheckThenLog, ChargeNamedKey and        *)
(* NoProbation are the mutations.                                          *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, TLC

CONSTANTS Keys, Dev, GA, GB, Reg0,
    Budget, ProbBudget, ProbT,   \* a key's budget per W ticks; a tenth of it for ProbT ticks after its first certificate
    W,                           \* the windows (a key's 30 days, a group's 24 hours, the census's 30 days), in ticks
    MinGroup,                    \* the smallest group with a cap: 100 devices in the standard
    CapDiv,                      \* a capped group's cap is size \div CapDiv: 2 % in the standard
    Sat,                         \* sums per tick stop at Sat
    PerKey,          \* mutation: the group cap is counted per key
    FixedWindow,     \* mutation: the windows reset on a grid of their length
    CensusNow,       \* mutation: a group's size is its count now
    CheckThenLog,    \* mutation: only accepted requests are logged
    ChargeNamedKey,  \* mutation: a message whose signature fails is charged to the key it names
    NoProbation      \* mutation: a new key has the full budget at once

ASSUME GA \subseteq Dev /\ GB \subseteq Dev /\ Reg0 \subseteq Dev
ASSUME ProbBudget < Budget /\ Budget <= Sat /\ W >= 2 /\ ProbT >= 1 /\ MinGroup >= CapDiv /\ CapDiv >= 1

Gs == {"A", "B"}
Grp(g) == IF g = "A" THEN GA ELSE GB
Ages == 0..(W - 1)
Perms == Permutations(Keys)   \* the keys are interchangeable (TLC symmetry)
Max(a, b) == IF a > b THEN a ELSE b
Min(S) == CHOOSE x \in S : \A y \in S : x <= y
Inc(x) == IF x < Sat THEN x + 1 ELSE Sat
Old == -1     \* cert[k]: the key's first certificate is ProbT or more ticks old
NotYet == -2  \* cert[k]: the key is not certified yet

\* f[a] + ... + f[b]: the number of pairs <<x, j>> with x in a..b and j in 1..f[x]
SumT(f, a, b) == Cardinality(UNION {{<<x, j>> : j \in 1..f[x]} : x \in a..b})
Sum(f) == SumT(f, 0, W - 1)
\* Every value moves one tick older; the oldest leaves the window.
Shift(f) == [a \in Ages |-> IF a = 0 THEN 0 ELSE f[a - 1]]
Zero == [a \in Ages |-> 0]

VARIABLES
    phase,   \* ticks since the last grid boundary (kept only for the mutation FixedWindow; else 0)
    reg,     \* the registered devices
    census,  \* census[g][a]: the census entry for group g written a ticks ago
    cert,    \* cert[k]: Old, NotYet, or the age in ticks of the key's first certificate
    chg,     \* the log: chg[k][a], the weight charged to key k a ticks ago (cut and attempt entries)
    rch,     \* the log: rch[g][a], the devices of group g reached by cuts accepted a ticks ago
    rk,      \* rk[k][g][a]: as rch, per key (kept only for the mutation PerKey; else 0)
    rchC,    \* ghost: rchC[g][a], as rch, for cuts accepted while group g had a cap
    signed,  \* ghost: signed[k][a], the weight of requests validly signed by k and judged a ticks ago
    spent    \* ghost: spent[k][a], the weight of k's requests judged a ticks ago while within its budget

vars == <<phase, reg, census, cert, chg, rch, rk, rchC, signed, spent>>

NowCount(g) == Cardinality(reg \cap Grp(g))

Init ==
    /\ phase = 0 /\ reg = Reg0
    /\ census = [g \in Gs |-> [a \in Ages |-> Cardinality(Reg0 \cap Grp(g))]]
    /\ cert \in [Keys -> {Old, NotYet}]
    /\ chg = [k \in Keys |-> Zero] /\ signed = [k \in Keys |-> Zero] /\ spent = [k \in Keys |-> Zero]
    /\ rch = [g \in Gs |-> Zero] /\ rk = [k \in Keys |-> [g \in Gs |-> Zero]]
    /\ rchC = [g \in Gs |-> Zero]

\* The ticks the Command Center counts in a window: all W of them, or (mutation) back to the grid boundary.
Win(f) == IF FixedWindow THEN SumT(f, 0, phase) ELSE Sum(f)

OnProbation(k) == cert[k] >= 0
KBudget(k) == IF OnProbation(k) /\ ~NoProbation THEN ProbBudget ELSE Budget
DesignSize(g) == Min({census[g][a] : a \in Ages} \cup {NowCount(g)})
Size(g) == IF CensusNow THEN NowCount(g) ELSE DesignSize(g)
Capped(g) == Size(g) >= MinGroup
Cap(g) == Size(g) \div CapDiv
DesignCapped(g) == DesignSize(g) >= MinGroup
DesignCap(g) == DesignSize(g) \div CapDiv
GroupUse(g, k) == IF PerKey THEN Win(rk[k][g]) ELSE Win(rch[g])
AddNow(f) == [f EXCEPT ![0] = Inc(@)]

\* Key k asks to cut device d; valid = FALSE: the request is refused for another reason.
Request(k, d, valid) ==
    /\ cert[k] # NotYet /\ d \in reg
    /\ LET room == Win(chg[k]) + 1 <= KBudget(k)
           capOK == \A g \in Gs : d \in Grp(g) /\ Capped(g) => GroupUse(g, k) + 1 <= Cap(g)
           ok == room /\ valid /\ capOK
       IN /\ chg' = IF ok \/ ~CheckThenLog THEN [chg EXCEPT ![k] = AddNow(@)] ELSE chg
          /\ signed' = [signed EXCEPT ![k] = AddNow(@)]
          /\ spent' = IF room THEN [spent EXCEPT ![k] = AddNow(@)] ELSE spent
          /\ rch' = IF ok THEN [g \in Gs |-> IF d \in Grp(g) THEN AddNow(rch[g]) ELSE rch[g]] ELSE rch
          /\ rchC' = IF ok THEN [g \in Gs |-> IF d \in Grp(g) /\ DesignCapped(g) THEN AddNow(rchC[g]) ELSE rchC[g]]
                     ELSE rchC
          /\ rk' = IF ok /\ PerKey
                     THEN [rk EXCEPT ![k] = [g \in Gs |-> IF d \in Grp(g) THEN AddNow(rk[k][g]) ELSE rk[k][g]]]
                     ELSE rk
    /\ UNCHANGED <<phase, reg, census, cert>>

\* A message naming key k whose signature fails. The design counts it per source (not modelled), never
\* against k, so only the mutation changes state here.
BadSignature(k) ==
    /\ ChargeNamedKey
    /\ chg' = [chg EXCEPT ![k] = AddNow(@)]
    /\ UNCHANGED <<phase, reg, census, cert, rch, rk, rchC, signed, spent>>

Certify(k) ==
    /\ cert[k] = NotYet
    /\ cert' = [cert EXCEPT ![k] = 0]
    /\ UNCHANGED <<phase, reg, census, chg, rch, rk, rchC, signed, spent>>

Register(d) ==
    /\ d \notin reg
    /\ reg' = reg \cup {d}
    /\ UNCHANGED <<phase, census, cert, chg, rch, rk, rchC, signed, spent>>

\* A tick passes; the Command Center writes a census entry with the counts now.
Tick ==
    /\ phase' = IF FixedWindow THEN (phase + 1) % W ELSE 0
    /\ census' = [g \in Gs |-> [a \in Ages |-> IF a = 0 THEN NowCount(g) ELSE census[g][a - 1]]]
    /\ cert' = [k \in Keys |-> IF cert[k] >= 0 THEN (IF cert[k] + 1 >= ProbT THEN Old ELSE cert[k] + 1)
                               ELSE cert[k]]
    /\ chg' = [k \in Keys |-> Shift(chg[k])]
    /\ signed' = [k \in Keys |-> Shift(signed[k])]
    /\ spent' = [k \in Keys |-> Shift(spent[k])]
    /\ rch' = [g \in Gs |-> Shift(rch[g])]
    /\ rk' = [k \in Keys |-> [g \in Gs |-> Shift(rk[k][g])]]
    /\ rchC' = [g \in Gs |-> Shift(rchC[g])]
    /\ UNCHANGED reg

Next ==
    \/ Tick
    \/ \E d \in Dev : Register(d)
    \/ \E k \in Keys : Certify(k) \/ BadSignature(k)
    \/ \E k \in Keys, d \in Dev, v \in BOOLEAN : Request(k, d, v)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ phase \in Ages /\ reg \subseteq Dev
    /\ census \in [Gs -> [Ages -> 0..Cardinality(Dev)]]
    /\ cert \in [Keys -> {Old, NotYet} \cup 0..(ProbT - 1)]
    /\ chg \in [Keys -> [Ages -> 0..Sat]] /\ signed \in [Keys -> [Ages -> 0..Sat]]
    /\ spent \in [Keys -> [Ages -> 0..Sat]] /\ rch \in [Gs -> [Ages -> 0..Sat]]
    /\ rchC \in [Gs -> [Ages -> 0..Sat]]

\* In any W ticks, the cuts of all keys together accepted while a group had a cap reach at most its
\* cap of its devices, with the group's size the smallest of its census counts in the last W ticks and
\* its count now. (Cuts accepted while the group was below MinGroup still count in the Command
\* Center's sums, so a group that reaches MinGroup takes no new cut until they leave the window.)
\* Rules: CC-4.6.10
GroupCapped == \A g \in Gs : DesignCapped(g) => Sum(rchC[g]) <= DesignCap(g)
\* Every request judged within a key's budget counts against it, accepted or refused: in any W ticks
\* the weight of such requests stays within the budget. So each refused try lowers what can still
\* succeed (best of N).
\* Rules: CC-4.6.4, CC-6.1.5, CC-6.2.4
KeyBudgetWithAttempts == \A k \in Keys : Sum(spent[k]) <= Budget
\* Every request whose signature verifies is in the log, charged to its key.
\* Rules: CC-6.1.5, CC-4.6.4
AttemptsLogged == \A k \in Keys, a \in Ages : chg[k][a] >= signed[k][a]
\* The log charges a key only for requests the key signed: a message whose signature fails, naming
\* an honest key, never spends that key's budget.
\* Rules: CC-4.6.4, CC-6.1.5
HonestKeyNotStarved == \A k \in Keys, a \in Ages : chg[k][a] <= signed[k][a]
\* A key within ProbT ticks of its first certificate spends at most ProbBudget in any W ticks.
\* Rules: CC-4.6.4, CC-6.2.4
ProbationHeld == \A k \in Keys : OnProbation(k) => Sum(spent[k]) <= ProbBudget

\* The design's log charges exactly what was signed, and spends no more than it charges.
Inv == /\ TypeOK
       /\ chg = signed
       /\ \A k \in Keys, a \in Ages : spent[k][a] <= chg[k][a]
       /\ \A g \in Gs, a \in Ages : rchC[g][a] <= rch[g][a]
=============================================================================
