------------------------------ MODULE Approvals ------------------------------
(***************************************************************************)
(* The kill switch: people sign what they see, a person proposes, and      *)
(* nobody is asked too often (HEART Command Center 1.0, Section 6.4 rules  *)
(* 3, 5, 6 and 7 and Section 6.2 rule 10; HEART API Standard 1.0, Section  *)
(* 7.4 rules 3.5 and 13; HEART Warden 1.0, Section 6.3 rule 5).            *)
(*                                                                         *)
(* People (Persons) with passkeys, and an agent account with only a token. *)
(* A subject (one cut to lift) and two actions on it: the one a person is  *)
(* shown ("good") and another a compromised Command Center would like      *)
(* applied instead ("evil"). Days pass.                                    *)
(*                                                                         *)
(* The Command Center is the attacker. It opens requests whenever it       *)
(* likes, from any account to any person, and writes any action entry      *)
(* with any assertion it holds. Persons answer each request they are       *)
(* asked as they like (an AI may have persuaded them): an assertion, or a  *)
(* refusal. Only an action whose entry is in a witnessed head acts, so the *)
(* witnesses (with the Warden, which checks the same proof) are the        *)
(* judges. Their rules:                                                    *)
(*  - Sign what you see: an approval is a WebAuthn assertion whose         *)
(*    challenge is the digest of the canonical action (subject, action,    *)
(*    request), so it verifies only for that action of that request.       *)
(*  - A person proposes: a request is opened only with the proposer's      *)
(*    passkey assertion, and the proposer is not the approver.             *)
(*  - Asked few times: an attempt entry that takes an approver past DayCap *)
(*    requests in a day or past SubjectCap requests about one subject in   *)
(*    its life, or that comes from a requester with RefLim refused         *)
(*    requests, is refused, and its head is not cosigned.                  *)
(* An ask the Command Center makes off the log gives it nothing: no action *)
(* entry can cite a request that is not in the log.                        *)
(*                                                                         *)
(* RandomChallenge, DailyCapOnly, AgentProposes and WitnessSkipsBudget are *)
(* the mutations.                                                          *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS Persons,     \* people with passkeys
    Days,              \* the days of the run
    DayCap,            \* requests per approver per day (10)
    SubjectCap,        \* requests per approver per subject, ever (3)
    RefLim,            \* refused requests that stop a requester (10 in 30 days)
    MaxReq,            \* the most requests in a run (a bound for TLC)
    RandomChallenge,   \* mutation: the challenge is a random nonce; the Command Center says what it was for
    DailyCapOnly,      \* mutation: the witnesses check only the daily cap
    AgentProposes,     \* mutation: an agent account may open a request
    WitnessSkipsBudget \* mutation: the witnesses check no budget of people (only the Command Center does)

Accounts == Persons \cup {"agent"}
Subjects == {"s1"}
Acts == {"good", "evil"}
Req == [id : 0..MaxReq, r : Accounts, p : Persons, s : Subjects, a : Acts, d : 0..Days, nref : 0..MaxReq]

VARIABLES
    day,      \* today
    reqs,     \* the requests in the witnessed log
    sig,      \* the assertions persons made: [p, id, ch]
    refs,     \* the requests refused
    applied   \* the actions applied: [s, a, q (the request its approval cites), p (the approver)]

vars == <<day, reqs, sig, refs, applied>>

Init == day = 0 /\ reqs = {} /\ sig = {} /\ refs = {} /\ applied = {}

R(q) == CHOOSE x \in reqs : x.id = q
Asks(p, s) == Cardinality({x \in reqs : x.p = p /\ x.s = s})
AsksToday(p) == Cardinality({x \in reqs : x.p = p /\ x.d = day})
Refused(r) == Cardinality({x \in reqs : x.r = r /\ x.id \in refs})
\* The challenge of person p's assertion on request x.
Ch(x) == IF RandomChallenge THEN <<"nonce", x.id>> ELSE <<"digest", x.id, x.s, x.a>>
\* What the witnesses (and the Warden) take as verifying for action a on subject s.
Verifies(c, q, s, a) == IF RandomChallenge THEN c = <<"nonce", q>> ELSE c = <<"digest", q, s, a>>

BudgetOK(r, p, s) ==
    \/ WitnessSkipsBudget
    \/ DailyCapOnly /\ AsksToday(p) < DayCap
    \/ /\ ~DailyCapOnly
       /\ AsksToday(p) < DayCap /\ Asks(p, s) < SubjectCap /\ Refused(r) < RefLim

\* The Command Center opens a request from account r asking person p about action a on subject s.
Open(r, p, s, a) ==
    /\ Cardinality(reqs) < MaxReq
    /\ r \in Persons \/ AgentProposes        \* the proposer's own passkey assertion opens it
    /\ r # p                                 \* the proposer fills no approval place
    /\ BudgetOK(r, p, s)
    /\ reqs' = reqs \cup {[id |-> Cardinality(reqs), r |-> r, p |-> p, s |-> s, a |-> a, d |-> day,
                           nref |-> Refused(r)]}
    /\ UNCHANGED <<day, sig, refs, applied>>

Answered(q) == q \in refs \/ \E x \in sig : x.id = q
\* The person asked reads the action on the trusted display and signs it, or refuses.
Answer(x, yes) ==
    /\ x \in reqs /\ ~Answered(x.id)
    /\ IF yes THEN /\ sig' = sig \cup {[p |-> x.p, id |-> x.id, ch |-> Ch(x)]}
                   /\ UNCHANGED refs
              ELSE /\ refs' = refs \cup {x.id}
                   /\ UNCHANGED sig
    /\ UNCHANGED <<day, reqs, applied>>

\* The Command Center writes the action a on subject s with the assertion g, citing request q;
\* the witnesses cosign it only if g verifies for that action and is not the requester's.
Apply(s, a, g) ==
    /\ g \in sig
    /\ \E x \in reqs : x.id = g.id
    /\ Verifies(g.ch, g.id, s, a)
    /\ g.p # R(g.id).r
    /\ applied' = applied \cup {[s |-> s, a |-> a, q |-> g.id, p |-> g.p]}
    /\ UNCHANGED <<day, reqs, sig, refs>>

Tick ==
    /\ day < Days - 1
    /\ day' = day + 1
    /\ UNCHANGED <<reqs, sig, refs, applied>>

Next ==
    \/ Tick
    \/ \E r \in Accounts, p \in Persons, s \in Subjects, a \in Acts : Open(r, p, s, a)
    \/ \E x \in reqs, yes \in BOOLEAN : Answer(x, yes)
    \/ \E s \in Subjects, a \in Acts, g \in sig : Apply(s, a, g)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ day \in 0..Days /\ reqs \subseteq Req /\ refs \subseteq 0..MaxReq
    /\ applied \subseteq [s : Subjects, a : Acts, q : 0..MaxReq, p : Persons]

\* Every applied action was signed by its approver after seeing exactly that action, on that subject,
\* in the request its approval cites.
\* Rules: CC-6.4.5, CC-6.2.10, API-7.4.3.5, W-6.3.5
SignedWhatShown ==
    \A e \in applied : \E g \in sig : g.p = e.p /\ g.id = e.q /\ R(e.q).s = e.s /\ R(e.q).a = e.a
\* Every applied action was proposed by a person, who did not approve it.
\* Rules: CC-6.4.7, CC-6.2.10
ProposerNotApprover == \A e \in applied : R(e.q).r \in Persons /\ R(e.q).r # e.p
\* No approver is asked about one subject more than SubjectCap times in its life, nor more than DayCap
\* times in a day, and a requester with RefLim refused requests opens no more.
\* Rules: CC-6.4.3, CC-6.4.6, CC-6.2.10
SubjectAsksBounded ==
    /\ \A p \in Persons, s \in Subjects : Asks(p, s) <= SubjectCap
    /\ \A p \in Persons, d \in 0..Days : Cardinality({x \in reqs : x.p = p /\ x.d = d}) <= DayCap
    /\ \A x \in reqs : x.nref < RefLim

Inv == /\ TypeOK
       /\ \A g \in sig : \E x \in reqs : x.id = g.id /\ x.p = g.p /\ g.ch = Ch(x)
       /\ \A x \in reqs : x.d <= day
=============================================================================
