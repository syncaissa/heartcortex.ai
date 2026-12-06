------------------------------ MODULE ZenonBug ------------------------------
(* A false lemma that the bundled Zenon 0.8.4 claims to prove (Zenon_bug.txt in the project root).
   With F, the action D adds x to c, so c' # c when x \notin c: take s = l = {x}, c = {}.
   Zenon's proof uses a fact it never established; Isabelle rejects it, so prove.sh must report a failure.
   This keeps the check honest: if a later tool version accepts it, prove.sh says WRONG. *)
EXTENDS TLAPS
CONSTANT F
VARIABLES c, s, l
D(x) == IF x \in s /\ ~F THEN UNCHANGED <<c, s, l>>
                         ELSE /\ s' = s \cup {x}
                              /\ c' = c \cup {x}
                              /\ UNCHANGED l

LEMMA Unsound == ASSUME F, NEW x, D(x), x \in s, l \subseteq s PROVE UNCHANGED <<c, s, l>>
  BY Zenon DEF D
=============================================================================
