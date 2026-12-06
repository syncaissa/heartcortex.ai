(* A tool check, not a result: a toy switch, to show that Rocq runs here. *)
From Stdlib Require Import List.
Import ListNotations.

Record state := { cuts : list nat; lease : bool }.

Definition renew (s : state) : state := {| cuts := cuts s; lease := true |}.
Definition runs (s : state) : bool := andb (lease s) (match cuts s with [] => true | _ => false end).

(* A lease never removes a cut. *)
Theorem lease_keeps_cuts : forall s c, In c (cuts s) -> In c (cuts (renew s)).
Proof. intros s c H. exact H. Qed.

Theorem cut_stops : forall s c, runs (renew {| cuts := c :: cuts s; lease := lease s |}) = false.
Proof. intros s c. reflexivity. Qed.
