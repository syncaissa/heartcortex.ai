--------------------------- MODULE Approvals_Proofs ---------------------------
(***************************************************************************)
(* Proofs for Approvals.tla: people sign what they see, a person proposes, *)
(* and nobody is asked too often.                                          *)
(*                                                                         *)
(* TLC checks two persons, three days and four requests. These proofs hold *)
(* for any number of persons, days and requests, any caps, and every order *)
(* of requests, answers and actions the Command Center writes:             *)
(*   SignedWhatShown      every applied action was signed by its approver  *)
(*                        after seeing exactly that action, on that        *)
(*                        subject, in the request its approval cites;      *)
(*   ProposerNotApprover  every applied action was proposed by a person,   *)
(*                        who did not approve it;                          *)
(*   SubjectAsksBounded   no approver is asked about one subject more than *)
(*                        SubjectCap times, nor more than DayCap times in  *)
(*                        a day, and a requester with RefLim refused       *)
(*                        requests opens no more.                          *)
(* These are parts 19 and 20 of the Sannata bounded-harm theorem, in its   *)
(* model.                                                                  *)
(***************************************************************************)
EXTENDS Approvals, FiniteSetTheorems, TLAPS

Design == ~RandomChallenge /\ ~DailyCapOnly /\ ~AgentProposes /\ ~WitnessSkipsBudget

Consts == /\ Days \in Nat /\ DayCap \in Nat /\ SubjectCap \in Nat /\ RefLim \in Nat /\ MaxReq \in Nat

\* The requests asking an approver about a subject, and on a day.
AskSet(p, s) == {x \in reqs : x.p = p /\ x.s = s}
DaySet(p, d) == {x \in reqs : x.p = p /\ x.d = d}
\* SubjectAsksBounded, with the day's requests named.
AsksOK == /\ \A p \in Persons, s \in Subjects : Asks(p, s) <= SubjectCap
          /\ \A p \in Persons, d \in 0..Days : Cardinality(DaySet(p, d)) <= DayCap
          /\ \A x \in reqs : x.nref < RefLim

LEMMA AsksOKIs == AsksOK => SubjectAsksBounded
  BY DEF AsksOK, SubjectAsksBounded, DaySet

\* The inductive invariant: the model's Inv, requests numbered 0, 1, ... in the order they were
\* opened, each opened by a person, each applied action citing a request for exactly that action
\* whose proposer is not the approver, and the limits.
IInv == /\ Inv
        /\ IsFiniteSet(reqs)
        /\ \A x \in reqs : x.id < Cardinality(reqs)
        /\ \A x, y \in reqs : x.id = y.id => x = y
        /\ \A x \in reqs : x.r \in Persons
        /\ \A e \in applied : \E x \in reqs : /\ x.id = e.q /\ x.s = e.s /\ x.a = e.a /\ x.r # e.p
                                            /\ \E g \in sig : g.p = e.p /\ g.id = e.q
        /\ AsksOK

\* With the numbering, R(q) is the request numbered q.
LEMMA RIs == ASSUME IInv, NEW x \in reqs PROVE R(x.id) = x
  BY DEF IInv, R

LEMMA AsksIs == \A p, s : Asks(p, s) = Cardinality(AskSet(p, s))
  BY DEF Asks, AskSet

LEMMA TodayIs == \A p : AsksToday(p) = Cardinality(DaySet(p, day))
  BY DEF AsksToday, DaySet

LEMMA DayBound == ASSUME AsksOK, NEW q \in Persons, NEW d \in 0..Days
                  PROVE  Cardinality(DaySet(q, d)) <= DayCap
  BY DEF AsksOK

\* A set of requests, one more request added.
LEMMA AddOne == ASSUME NEW S, IsFiniteSet(S), NEW y, NEW n \in Nat, Cardinality(S) < n
                PROVE  Cardinality(S \cup {y}) <= n
  BY FS_AddElement, FS_CardinalityType

LEMMA InitInv == Consts /\ Init => IInv
<1> SUFFICES ASSUME Consts, Init PROVE IInv
  OBVIOUS
<1>1. IsFiniteSet({}) /\ Cardinality({}) = 0
  BY FS_EmptySet
<1>2. \A p \in Persons, s \in Subjects : Asks(p, s) = 0
  BY <1>1 DEF Init, Asks
<1>3. \A p \in Persons, d \in 0..Days : Cardinality(DaySet(p, d)) = 0
  <2>1. \A p, d : DaySet(p, d) = {}
    BY DEF Init, DaySet
  <2> QED BY <1>1, <2>1
<1> QED BY <1>1, <1>2, <1>3 DEF Consts, Init, IInv, Inv, TypeOK, AsksOK

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts, Design
<1>0. /\ TypeOK /\ IsFiniteSet(reqs)
      /\ \A g \in sig : \E x \in reqs : x.id = g.id /\ x.p = g.p /\ g.ch = Ch(x)
      /\ \A x \in reqs : x.d <= day
      /\ \A x \in reqs : x.id < Cardinality(reqs)
      /\ \A x, y \in reqs : x.id = y.id => x = y
      /\ \A x \in reqs : x.r \in Persons
      /\ \A e \in applied : \E x \in reqs : /\ x.id = e.q /\ x.s = e.s /\ x.a = e.a /\ x.r # e.p
                                          /\ \E g \in sig : g.p = e.p /\ g.id = e.q
      /\ AsksOK
  BY DEF IInv, Inv
<1>1. CASE Tick
  <2>1. day < Days - 1 /\ day' = day + 1 /\ UNCHANGED <<reqs, sig, refs, applied>>
    BY <1>1 DEF Tick
  <2>2. AsksOK' = AsksOK
    BY <2>1 DEF AsksOK, Asks, DaySet
  <2>3. \A x \in reqs' : x.d <= day'
    BY <1>0, <2>1 DEF TypeOK, Req
  <2>4. \A g \in sig' : \E x \in reqs' : x.id = g.id /\ x.p = g.p /\ g.ch = Ch(x)'
    BY <1>0, <2>1 DEF Ch
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4 DEF IInv, Inv, TypeOK
<1>2. ASSUME NEW r \in Accounts, NEW p \in Persons, NEW s \in Subjects, NEW a \in Acts, Open(r, p, s, a)
      PROVE IInv'
  <2> DEFINE x == [id |-> Cardinality(reqs), r |-> r, p |-> p, s |-> s, a |-> a, d |-> day,
                   nref |-> Refused(r)]
  <2>1. /\ Cardinality(reqs) < MaxReq /\ r \in Persons /\ r # p
        /\ AsksToday(p) < DayCap /\ Asks(p, s) < SubjectCap /\ Refused(r) < RefLim
        /\ reqs' = reqs \cup {x} /\ UNCHANGED <<day, sig, refs, applied>>
    BY <1>2 DEF Open, BudgetOK
  <2>2. Cardinality(reqs) \in Nat
    BY <1>0, FS_CardinalityType
  <2>3. x \notin reqs
    BY <1>0
  <2>4. IsFiniteSet(reqs') /\ Cardinality(reqs') = Cardinality(reqs) + 1
    BY <1>0, <2>1, <2>3, FS_AddElement
  <2>5. Refused(r) \in 0..MaxReq
    <3>1. {y \in reqs : y.r = r /\ y.id \in refs} \subseteq reqs
      OBVIOUS
    <3>2. Cardinality({y \in reqs : y.r = r /\ y.id \in refs}) <= Cardinality(reqs)
          /\ Cardinality({y \in reqs : y.r = r /\ y.id \in refs}) \in Nat
      BY <1>0, <3>1, FS_Subset, FS_CardinalityType
    <3> QED BY <2>1, <2>2, <3>2 DEF Refused
  <2>6. TypeOK'
    <3>1. x \in Req
      BY <1>0, <2>1, <2>2, <2>5 DEF TypeOK, Req, Accounts
    <3> QED BY <1>0, <2>1, <3>1 DEF TypeOK
  <2>7. \A y \in reqs' : y.id < Cardinality(reqs')
    BY <1>0, <2>1, <2>2, <2>4 DEF TypeOK, Req
  <2>8. \A y, z \in reqs' : y.id = z.id => y = z
    BY <1>0, <2>1
  <2>9. \A g \in sig' : \E y \in reqs' : y.id = g.id /\ y.p = g.p /\ g.ch = Ch(y)'
    BY <1>0, <2>1 DEF Ch
  <2>10. \A e \in applied' : \E y \in reqs' : /\ y.id = e.q /\ y.s = e.s /\ y.a = e.a /\ y.r # e.p
                                             /\ \E g \in sig' : g.p = e.p /\ g.id = e.q
    BY <1>0, <2>1
  \* The limits: only the counts that include the new request grow, each by one, from below its cap.
  <2>11. ASSUME NEW q \in Persons, NEW t \in Subjects PROVE Cardinality(AskSet(q, t)') <= SubjectCap
    <3>0. IsFiniteSet(AskSet(q, t)) /\ Cardinality(AskSet(q, t)) <= SubjectCap
          /\ Cardinality(AskSet(q, t)) \in Nat
      <4>1. AskSet(q, t) \subseteq reqs
        BY DEF AskSet
      <4>2. Cardinality(AskSet(q, t)) <= SubjectCap
        BY <1>0, <2>11, AsksIs DEF AsksOK
      <4> QED BY <1>0, <4>1, <4>2, FS_Subset, FS_CardinalityType
    <3>2. CASE q = p /\ t = s
      <4>1. AskSet(q, t)' = AskSet(q, t) \cup {x}
        BY <2>1, <3>2 DEF AskSet
      <4>2. Cardinality(AskSet(q, t)) < SubjectCap
        BY <2>1, <3>2, AsksIs
      <4> QED BY <3>0, <4>1, <4>2, AddOne
    <3>3. CASE ~(q = p /\ t = s)
      <4>1. AskSet(q, t)' = AskSet(q, t)
        BY <2>1, <3>3 DEF AskSet
      <4> QED BY <3>0, <4>1
    <3> QED BY <3>2, <3>3
  <2>12. ASSUME NEW q \in Persons, NEW d \in 0..Days PROVE Cardinality(DaySet(q, d)') <= DayCap
    <3>0. IsFiniteSet(DaySet(q, d)) /\ Cardinality(DaySet(q, d)) <= DayCap
      <4>1. DaySet(q, d) \subseteq reqs
        BY DEF DaySet
      <4>2. Cardinality(DaySet(q, d)) <= DayCap
        BY <1>0, <2>12, DayBound
      <4> QED BY <1>0, <4>1, <4>2, FS_Subset
    <3>2. CASE q = p /\ d = day
      <4>1. DaySet(q, d)' = DaySet(q, d) \cup {x}
        BY <2>1, <3>2 DEF DaySet
      <4>2. Cardinality(DaySet(q, d)) < DayCap
        BY <2>1, <3>2, TodayIs
      <4> QED BY <3>0, <4>1, <4>2, AddOne
    <3>3. CASE ~(q = p /\ d = day)
      <4>1. DaySet(q, d)' = DaySet(q, d)
        BY <2>1, <3>3 DEF DaySet
      <4> QED BY <3>0, <4>1
    <3> QED BY <3>2, <3>3
  <2>13. \A y \in reqs' : y.nref < RefLim /\ y.d <= day' /\ y.r \in Persons
    <3>1. \A y \in reqs : y.nref < RefLim /\ y.d <= day /\ y.r \in Persons
      BY <1>0 DEF AsksOK
    <3>2. x.nref < RefLim /\ x.d <= day /\ x.r \in Persons
      BY <1>0, <2>1 DEF TypeOK
    <3> QED BY <2>1, <3>1, <3>2
  <2>14. AsksOK'
    <3>1. \A q \in Persons, t \in Subjects : Asks(q, t)' <= SubjectCap
      BY <2>11 DEF Asks, AskSet
    <3>2. \A q \in Persons, d \in 0..Days : Cardinality(DaySet(q, d)') <= DayCap
      BY <2>12
    <3> QED BY <2>13, <3>1, <3>2 DEF AsksOK
  <2> QED BY <2>4, <2>6, <2>7, <2>8, <2>9, <2>10, <2>13, <2>14 DEF IInv, Inv
<1>3. ASSUME NEW x \in reqs, NEW yes \in BOOLEAN, Answer(x, yes) PROVE IInv'
  <2>1. /\ IF yes THEN sig' = sig \cup {[p |-> x.p, id |-> x.id, ch |-> Ch(x)]} /\ UNCHANGED refs
                  ELSE refs' = refs \cup {x.id} /\ UNCHANGED sig
        /\ UNCHANGED <<day, reqs, applied>>
    BY <1>3 DEF Answer
  <2>2. x.id \in 0..MaxReq
    BY <1>0 DEF TypeOK, Req
  <2>3. AsksOK' = AsksOK
    BY <2>1 DEF AsksOK, Asks, DaySet
  <2>4. \A g \in sig' : \E y \in reqs' : y.id = g.id /\ y.p = g.p /\ g.ch = Ch(y)'
    BY <1>0, <2>1 DEF Ch
  <2>5. \A e \in applied' : \E y \in reqs' : /\ y.id = e.q /\ y.s = e.s /\ y.a = e.a /\ y.r # e.p
                                            /\ \E g \in sig' : g.p = e.p /\ g.id = e.q
    BY <1>0, <2>1
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>4, <2>5 DEF IInv, Inv, TypeOK
<1>4. ASSUME NEW s \in Subjects, NEW a \in Acts, NEW g \in sig, Apply(s, a, g) PROVE IInv'
  <2> DEFINE e == [s |-> s, a |-> a, q |-> g.id, p |-> g.p]
  <2>1. /\ g.ch = <<"digest", g.id, s, a>> /\ g.p # R(g.id).r
        /\ applied' = applied \cup {e} /\ UNCHANGED <<day, reqs, sig, refs>>
    BY <1>4 DEF Apply, Verifies
  <2>2. PICK x \in reqs : x.id = g.id /\ x.p = g.p /\ g.ch = Ch(x)
    BY <1>0
  \* The digest binds the subject and the action of the request the person was shown.
  <2>3. x.s = s /\ x.a = a
    <3>1. <<"digest", x.id, x.s, x.a>> = <<"digest", g.id, s, a>>
      BY <2>1, <2>2 DEF Ch
    <3> QED BY <3>1
  <2>4. R(g.id) = x
    BY <2>2, RIs
  <2>5. x.r # e.p
    BY <2>1, <2>2, <2>4
  <2>6. e \in [s : Subjects, a : Acts, q : 0..MaxReq, p : Persons]
    BY <1>0, <2>2 DEF TypeOK, Req
  <2>7. \A f \in applied' : \E y \in reqs' : /\ y.id = f.q /\ y.s = f.s /\ y.a = f.a /\ y.r # f.p
                                            /\ \E h \in sig' : h.p = f.p /\ h.id = f.q
    BY <1>0, <2>1, <2>2, <2>3, <2>5
  <2>8. AsksOK' = AsksOK
    BY <2>1 DEF AsksOK, Asks, DaySet
  <2>9. \A h \in sig' : \E y \in reqs' : y.id = h.id /\ y.p = h.p /\ h.ch = Ch(y)'
    BY <1>0, <2>1 DEF Ch
  <2> QED BY <1>0, <2>1, <2>6, <2>7, <2>8, <2>9 DEF IInv, Inv, TypeOK
<1>5. CASE UNCHANGED vars
  <2>1. AsksOK' = AsksOK
    BY <1>5 DEF vars, AsksOK, Asks, DaySet
  <2> QED BY <1>0, <1>5, <2>1 DEF vars, IInv, Inv, TypeOK, Ch
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5 DEF Next

LEMMA Properties == ASSUME IInv PROVE SignedWhatShown /\ ProposerNotApprover /\ SubjectAsksBounded
<1>1. ASSUME NEW e \in applied
      PROVE /\ \E g \in sig : g.p = e.p /\ g.id = e.q /\ R(e.q).s = e.s /\ R(e.q).a = e.a
            /\ R(e.q).r \in Persons /\ R(e.q).r # e.p
  <2>1. PICK x \in reqs : /\ x.id = e.q /\ x.s = e.s /\ x.a = e.a /\ x.r # e.p
                          /\ \E g \in sig : g.p = e.p /\ g.id = e.q
    BY DEF IInv
  <2>2. R(e.q) = x
    BY <2>1, RIs
  <2>3. x.r \in Persons
    BY DEF IInv
  <2> QED BY <2>1, <2>2, <2>3
<1> QED BY <1>1, AsksOKIs DEF SignedWhatShown, ProposerNotApprover, IInv

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](SignedWhatShown /\ ProposerNotApprover /\ SubjectAsksBounded)
<1>1. IInv => SignedWhatShown /\ ProposerNotApprover /\ SubjectAsksBounded
  BY Properties
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
