---------------------------- MODULE Rollout_Proofs ----------------------------
(***************************************************************************)
(* Proofs for Rollout.tla: broad cuts arrive in steps.                     *)
(*                                                                         *)
(* TLC checks a log of four entries over three ticks. These proofs hold    *)
(* for any length of log, any time and any spacing Gap, and every order of *)
(* events, with the Command Center writing any entry at any time:          *)
(*   ObeyedWithinStep  a device obeys the cut with its log only when its   *)
(*                     band is 1 or a witnessed rollout entry reaches it;  *)
(*   StepsSpaced       each witnessed step comes Gap or more after the     *)
(*                     step before it was first witnessed;                 *)
(*   NoStepAfterHalt   no witnessed step follows a halt without the        *)
(*                     signer's resume, Gap or more after the halt;        *)
(*   UnloggedStepOne   a cut without its log reaches step 1 only;          *)
(*   OwnerUnstaged     the owner's broad cut is never staged.              *)
(* This is the log half of part 12 of the Sannata bounded-harm theorem.    *)
(***************************************************************************)
EXTENDS Rollout, SequenceTheorems, TLAPS

Design == ~DeviceSkipsProof /\ ~WaitFromEntry /\ ~WitnessIgnoresHalt /\ ~ResumeUnsigned

Consts == Gap \in Nat /\ Tmax \in Nat /\ MaxLog \in Nat

\* The halts before entry i of log L that no signed resume has followed yet.
OH(L, i) == {h \in 1..(i - 1) : L[h].kind = "halt"
                /\ ~\E r \in (h + 1)..(i - 1) : L[r].kind = "rollout" /\ L[r].res = "signed"}

\* What the honest witness checked of entry i of log L, with F the times of the first heads:
\* entry i is dated no later than its own first head, and a step is spaced from the heads of
\* the cut, the step before and every open halt.
WOK(L, F, i) ==
    /\ L[i].at <= F[i]
    /\ L[i].kind = "rollout" =>
          /\ L[i].step = 2 => L[i].at >= F[1] + Gap
          /\ L[i].step = 3 => \E j \in 2..(i - 1) : L[j].kind = "rollout" /\ L[j].step = 2 /\ L[i].at >= F[j] + Gap
          /\ \A h \in OH(L, i) : L[i].res = "signed" /\ L[i].at >= F[h] + Gap

\* The inductive invariant. Beyond the types: the witnessed prefix has its first-head times, every
\* witnessed entry passed the witness's checks against them, and the device's verdicts.
IInv ==
    /\ TypeOK
    /\ \A i \in 1..MaxLog : (first[i] # None) <=> i <= signed
    /\ \A i \in 1..signed : WOK(log, first, i)
    /\ \A d \in Dev : dev[d] = "logged" =>
          Band(d) = 1 \/ \E i \in 1..signed : log[i].kind = "rollout" /\ Band(d) <= log[i].step
    /\ UnloggedStepOne
    /\ OwnerUnstaged

-----------------------------------------------------------------------------

\* The checks of entry i look only at entries 1..i and their first heads.
LEMMA WOKStable ==
    ASSUME NEW L, NEW L2, NEW F, NEW F2, NEW i \in Nat, i >= 1,
           \A x \in 1..i : L2[x] = L[x] /\ F2[x] = F[x],
           WOK(L, F, i)
    PROVE  WOK(L2, F2, i)
<1>1. OH(L2, i) = OH(L, i)
  BY DEF OH
<1>2. L2[i] = L[i] /\ F2[i] = F[i] /\ F2[1] = F[1]
  OBVIOUS
<1>3. \A j \in 2..(i - 1) : L2[j] = L[j] /\ F2[j] = F[j]
  OBVIOUS
<1>4. \A h \in OH(L, i) : F2[h] = F[h]
  BY DEF OH
<1>5. L2[i].at <= F2[i]
  BY <1>2 DEF WOK
<1>6. L2[i].kind = "rollout" /\ L2[i].step = 2 => L2[i].at >= F2[1] + Gap
  BY <1>2 DEF WOK
<1>7. L2[i].kind = "rollout" /\ L2[i].step = 3 =>
        \E j \in 2..(i - 1) : L2[j].kind = "rollout" /\ L2[j].step = 2 /\ L2[i].at >= F2[j] + Gap
  <2> SUFFICES ASSUME L2[i].kind = "rollout", L2[i].step = 3
               PROVE \E j \in 2..(i - 1) : L2[j].kind = "rollout" /\ L2[j].step = 2 /\ L2[i].at >= F2[j] + Gap
    OBVIOUS
  <2>1. PICK j \in 2..(i - 1) : L[j].kind = "rollout" /\ L[j].step = 2 /\ L[i].at >= F[j] + Gap
    BY <1>2 DEF WOK
  <2> QED BY <2>1, <1>2, <1>3
<1>8. L2[i].kind = "rollout" => \A h \in OH(L2, i) : L2[i].res = "signed" /\ L2[i].at >= F2[h] + Gap
  BY <1>1, <1>2, <1>4 DEF WOK
<1> QED BY <1>5, <1>6, <1>7, <1>8 DEF WOK

\* Every entry of the log is an entry.
LEMMA LogEntries == ASSUME TypeOK PROVE \A i \in 1..Len(log) : log[i] \in Entry
  BY ElementOfSeq DEF TypeOK

LEMMA InitInv == Consts /\ Init => IInv
  BY EmptySeq DEF Consts, Init, IInv, TypeOK, None, UnloggedStepOne, OwnerUnstaged, Dev

LEMMA StepInv == ASSUME Design, Consts, IInv, [Next]_vars PROVE IInv'
<1> USE DEF Consts
<1>0. /\ TypeOK
      /\ \A i \in 1..MaxLog : (first[i] # None) <=> i <= signed
      /\ \A i \in 1..signed : WOK(log, first, i)
      /\ \A d \in Dev : dev[d] = "logged" =>
            Band(d) = 1 \/ \E i \in 1..signed : log[i].kind = "rollout" /\ Band(d) <= log[i].step
      /\ UnloggedStepOne /\ OwnerUnstaged
  BY DEF IInv
<1>a. /\ log \in Seq(Entry) /\ Len(log) \in Nat /\ Len(log) <= MaxLog /\ signed \in 0..Len(log)
      /\ now \in 0..Tmax /\ first \in [1..MaxLog -> {None} \cup 0..Tmax]
      /\ dev \in [Dev -> {"no", "logged", "unlogged"}] /\ owner \in {"no", "obeyed", "refused"}
      /\ \A i \in 1..Len(log) : log[i] \in Entry
  BY <1>0, LogEntries DEF TypeOK
<1>1. CASE Tick
  BY <1>0, <1>a, <1>1 DEF Tick, IInv, TypeOK, UnloggedStepOne, OwnerUnstaged
<1>2. ASSUME NEW e \in Entry, Write(e) PROVE IInv'
  <2>1. /\ Len(log) < MaxLog /\ log' = Append(log, e)
        /\ UNCHANGED <<now, signed, first, dev, owner>>
    BY <1>2 DEF Write
  <2>2. log' \in Seq(Entry) /\ Len(log') = Len(log) + 1 /\ \A x \in 1..Len(log) : log'[x] = log[x]
    BY <1>a, <2>1, AppendProperties
  <2>3. TypeOK'
    BY <1>a, <2>1, <2>2 DEF TypeOK
  <2>4. \A i \in 1..signed : WOK(log', first, i)
    <3> SUFFICES ASSUME NEW i \in 1..signed PROVE WOK(log', first, i)
      OBVIOUS
    <3>1. \A x \in 1..i : log'[x] = log[x] /\ first[x] = first[x]
      BY <1>a, <2>2
    <3>2. WOK(log, first, i)
      BY <1>0
    <3> QED BY <3>1, <3>2, WOKStable
  <2>5. \A d \in Dev : dev[d] = "logged" =>
            Band(d) = 1 \/ \E i \in 1..signed : log'[i].kind = "rollout" /\ Band(d) <= log'[i].step
    BY <1>0, <1>a, <2>2
  <2> QED BY <1>0, <2>1, <2>3, <2>4, <2>5 DEF IInv, UnloggedStepOne, OwnerUnstaged
<1>3. CASE Sign
  <2>1. /\ Len(log) > signed /\ \A i \in (signed + 1)..Len(log) : EntryOK(i, now)
        /\ signed' = Len(log)
        /\ first' = [i \in 1..MaxLog |-> IF i > signed /\ i <= Len(log) THEN now ELSE first[i]]
        /\ UNCHANGED <<now, log, dev, owner>>
    BY <1>3 DEF Sign
  <2>2. TypeOK'
    BY <1>a, <2>1 DEF TypeOK, None
  <2>3. \A i \in 1..MaxLog : (first'[i] # None) <=> i <= signed'
    BY <1>0, <1>a, <2>1 DEF None
  \* The time a step is counted from, in the witness's check, is the new first head.
  <2>4. \A j \in 1..Len(log) : FirstOr(j, now) = first'[j] /\ RefTime(j, now) = first'[j]
    BY <1>0, <1>a, <2>1 DEF FirstOr, RefTime, Design, None
  <2>5. \A i \in 1..signed : WOK(log, first', i)
    <3> SUFFICES ASSUME NEW i \in 1..signed PROVE WOK(log, first', i)
      OBVIOUS
    <3>1. \A x \in 1..i : log[x] = log[x] /\ first'[x] = first[x]
      BY <1>a, <2>1
    <3>2. WOK(log, first, i)
      BY <1>0
    <3> QED BY <3>1, <3>2, WOKStable
  <2>6. \A i \in (signed + 1)..Len(log) : WOK(log, first', i)
    <3> SUFFICES ASSUME NEW i \in (signed + 1)..Len(log) PROVE WOK(log, first', i)
      OBVIOUS
    <3>1. EntryOK(i, now)
      BY <2>1
    <3>2. first'[i] = now
      BY <1>a, <2>1
    <3>3. OH(log, i) = OpenHalts(i)
      BY DEF OH, OpenHalts
    <3>4. ResumeOK(log[i]) <=> log[i].res = "signed"
      BY DEF ResumeOK, Design
    <3>5. \A j \in 1..i : RefTime(j, now) = first'[j]
      BY <2>4, <1>a
    <3>6. log[i].at <= first'[i]
      BY <3>1, <3>2 DEF EntryOK
    <3>7. log[i].kind = "rollout" /\ log[i].step = 2 => log[i].at >= first'[1] + Gap
      BY <3>1, <3>5, <1>a DEF EntryOK
    <3>8. log[i].kind = "rollout" /\ log[i].step = 3 =>
            \E j \in 2..(i - 1) : log[j].kind = "rollout" /\ log[j].step = 2 /\ log[i].at >= first'[j] + Gap
      BY <3>1, <3>5, <1>a DEF EntryOK, IsStep
    <3>9. log[i].kind = "rollout" =>
            \A h \in OH(log, i) : log[i].res = "signed" /\ log[i].at >= first'[h] + Gap
      <4> SUFFICES ASSUME log[i].kind = "rollout", NEW h \in OH(log, i)
                   PROVE log[i].res = "signed" /\ log[i].at >= first'[h] + Gap
        OBVIOUS
      <4>1. h \in OpenHalts(i) /\ h \in 1..i
        BY <3>3 DEF OH
      <4>2. ResumeOK(log[i]) /\ log[i].at >= RefTime(h, now) + Gap
        BY <3>1, <4>1 DEF EntryOK, Design
      <4> QED BY <4>1, <4>2, <3>4, <3>5
    <3> QED BY <3>6, <3>7, <3>8, <3>9 DEF WOK
  <2>7. \A i \in 1..signed' : WOK(log, first', i)
    BY <2>1, <2>5, <2>6, <1>a
  <2>8. \A d \in Dev : dev[d] = "logged" =>
            Band(d) = 1 \/ \E i \in 1..signed' : log[i].kind = "rollout" /\ Band(d) <= log[i].step
    BY <1>0, <1>a, <2>1
  <2> QED BY <1>0, <2>1, <2>2, <2>3, <2>7, <2>8 DEF IInv, UnloggedStepOne, OwnerUnstaged
<1>4. CASE OwnerCut
  BY <1>0, <1>a, <1>4 DEF OwnerCut, IInv, TypeOK, UnloggedStepOne, OwnerUnstaged
<1>5. ASSUME NEW d \in Dev, ObeyLogged(d) PROVE IInv'
  <2>1. /\ dev[d] = "no"
        /\ Band(d) = 1 \/ \E i \in 1..Len(log) : Proves(i) /\ Band(d) <= log[i].step
        /\ dev' = [dev EXCEPT ![d] = "logged"]
        /\ UNCHANGED <<now, log, signed, first, owner>>
    BY <1>5 DEF ObeyLogged, Design
  <2>2. Band(d) = 1 \/ \E i \in 1..signed : log[i].kind = "rollout" /\ Band(d) <= log[i].step
    BY <2>1, <1>a DEF Proves, Witnessed
  <2> QED BY <1>0, <1>a, <2>1, <2>2 DEF IInv, TypeOK, UnloggedStepOne, OwnerUnstaged
<1>6. ASSUME NEW d \in Dev, ObeyUnlogged(d) PROVE IInv'
  BY <1>0, <1>a, <1>6 DEF ObeyUnlogged, IInv, TypeOK, UnloggedStepOne, OwnerUnstaged
<1>7. CASE UNCHANGED vars
  BY <1>0, <1>7 DEF vars, IInv, TypeOK, UnloggedStepOne, OwnerUnstaged
<1> QED BY <1>1, <1>2, <1>3, <1>4, <1>5, <1>6, <1>7 DEF Next

LEMMA Properties == ASSUME Design, Consts, IInv
                    PROVE ObeyedWithinStep /\ StepsSpaced /\ NoStepAfterHalt /\ UnloggedStepOne /\ OwnerUnstaged
<1> USE DEF Consts
<1>1. ObeyedWithinStep
  BY DEF IInv, ObeyedWithinStep
<1>2. \A i \in 1..signed : first[i] \in 0..Tmax /\ log[i] \in Entry
  BY LogEntries DEF IInv, TypeOK, None
<1>3. \A i \in 1..signed : OH(log, i) = OpenHalts(i)
  BY DEF OH, OpenHalts
<1>4. StepsSpaced
  <2> SUFFICES ASSUME NEW i \in 1..signed, log[i].kind = "rollout"
               PROVE /\ log[i].step = 2 => first[i] >= first[1] + Gap
                     /\ log[i].step = 3 => \E j \in 1..(i - 1) : IsStep(j, 2) /\ first[i] >= first[j] + Gap
    BY DEF StepsSpaced
  <2>1. WOK(log, first, i)
    BY DEF IInv
  <2>2. \A j \in 1..i : first[j] \in 0..Tmax
    BY <1>2 DEF IInv, TypeOK
  <2> QED BY <2>1, <2>2, <1>2 DEF WOK, IsStep, Entry
<1>5. NoStepAfterHalt
  <2> SUFFICES ASSUME NEW i \in 1..signed, log[i].kind = "rollout", NEW h \in OpenHalts(i)
               PROVE log[i].res = "signed" /\ first[i] >= first[h] + Gap
    BY DEF NoStepAfterHalt
  <2>1. WOK(log, first, i) /\ h \in OH(log, i)
    BY <1>3 DEF IInv
  <2>2. h \in 1..i /\ first[h] \in 0..Tmax
    BY <1>2 DEF OpenHalts, IInv, TypeOK
  <2> QED BY <2>1, <2>2, <1>2 DEF WOK, Entry
<1>6. UnloggedStepOne /\ OwnerUnstaged
  BY DEF IInv
<1> QED BY <1>1, <1>4, <1>5, <1>6

THEOREM Safety == ASSUME Design, Consts
                  PROVE Spec => [](ObeyedWithinStep /\ StepsSpaced /\ NoStepAfterHalt /\ UnloggedStepOne
                                   /\ OwnerUnstaged /\ Inv)
<1>1. IInv => ObeyedWithinStep /\ StepsSpaced /\ NoStepAfterHalt /\ UnloggedStepOne /\ OwnerUnstaged /\ Inv
  BY Properties DEF IInv, Inv
<1>2. Init => IInv
  BY InitInv
<1>3. IInv /\ [Next]_vars => IInv'
  BY StepInv
<1> QED BY <1>1, <1>2, <1>3, PTL DEF Spec
=============================================================================
