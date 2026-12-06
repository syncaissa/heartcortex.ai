(* SPDX-License-Identifier: Apache-2.0 *)
(* The Sannata bounded-harm theorem, proved in Rocq from its own model of the kill switch.

   The model is written from the standard alone: HEART API Standard 1.0, Section 7.4 (rules 3, 8 to 11,
   11.1, 13, 13.1, 14, 16 and 17, and 9.6 and 9.8) and HEART Command Center 1.0, Sections 4.2, 4.3, 4.4,
   4.6 (rules 4, 10 and 11), 4.7, 6.1 (rule 5) and 6.2 (rules 2, 4 and 9). Every number names the rule it
   comes from.

   What is modelled
   - A fleet: any number of devices (indexed by nat), each with its own pinned configuration, and the
     public log kept by the Command Center and countersigned by the witnesses.
   - Signers are keys (nat). A device gives each key one role: the root, a cut authority (pinned or
     certified under the root), the Command Center's cut key, the owner's key, or none; the system's own
     cuts have their own role.
   - Messages: cuts (with scope, kind, category, an optional target system, broadcast and confirmation),
     autonomy-stop, lifts (by a key, or by a root restore), leases, cut certificates, the system's own
     cuts, and the device applying a held Lift.
   - The device keeps, besides its cut set: the limit records of rule 11, the unlogged slot (rule 11), the
     record of cuts from others (rule 11.1) and the held Lifts (rule 13.1).
   - The log holds cut, confirm, attempt, rollout, halt, certificate and census entries; each cut entry
     and rollout entry carries its reach per group.
   - Time: one time line of any length. Each device and the log keep a monotonic clock that never goes
     back. The unit is free: HOUR is a parameter (3600 makes the unit the second).
   - Crypto: signature checking is abstracted to the signer key a message names. The root's group
     signature is a list of share numbers checked by a parameter [frost_verify]; FROST security is a
     premise (fewer than 5 of the 9 shares never verify), never an axiom.

   The theorem holds for every trace: any order and number of events, any keys, any times. Its per-key
   bounds hold for every key, so for every stolen key; its per-device and per-group bounds count all keys
   together, so they do not grow with the number of keys.

   Choices where the standard leaves room
   - One clock per device (it never goes back) and one for the log; the log stamps each entry's at, and
     each entry is witnessed in a head at its own at (so "the first head holding an entry" is its at).
   - A log proof is modelled as the entry being in the log the witnesses countersigned. The device asks
     for a rollout entry of a step whatever its resume; the spacing of steps is the witnesses' check, which
     the log runs on every rollout entry, so the device's own check of the same dates is not repeated.
   - Signer certificates are not modelled in detail: a certified cut key is added by a root-signed
     certificate; the Command Center's cut key under a root is taken to carry a valid one. The log's
     certificate entries (key and holder) are what the issuance limits and probation count; a key with no
     certificate entry (a pinned key) has the full budget.
   - One role per key: root, then cut authority, then Command Center, then owner.
   - A cut naming another system is refused; a broadcast is a brain-off; broadcast notAfter is not modelled.
   - A provisional cut is in force while now < heard + 24 hours. A brain-off ends the lease held (rule
     9.3); a revoke that leaves nothing named is not treated so (it already blocks every use it covers).
   - Certificate windows and revocations (rule 16) are not modelled; a certified key's power is bounded
     by the per-key limits proved here.
   - Seen IDs are never forgotten (no 4,096 limit, no memory-full); cut and confirmation IDs share one
     list per signer. "Its logged version" is the identical signal.
   - A second confirmation by the same confirmer records its ID and changes nothing else.
   - A confirmation of a cut the system does not hold lasts only with a cut entry in the log (rule 10.2).
   - The root path is outside the party count of rule 13.1.1: it lifts any cut, whatever the number of
     confirmers, after its wait.
   - The root's restore carries its waits (notBefore - at, and lift entry after the public restore); the
     witnesses' real-time check is assumed. The root stays pinned or unpinned for the whole trace.
   - The bucket of rule 9.8 is an abstract function of (signer key, cut ID, system ID), taken modulo
     10,000, so it lies in 0 to 9,999. The step is checked when a broad cut enters the cut set (a new cut,
     or the logged version of a lapsed one); a staged cut records nothing.
   - The record of cuts from others keeps each (signer, ID) for good: the standard drops a record after
     365 days, outside every window, so the counts in the windows are the same.
   - The cooling-off is counted on the device clock. A held Lift is kept per cut place and veto epoch and
     acts, by its own step, once an hour has passed if the cut is in force with that veto epoch; a copy
     changes nothing. The limit of 16 held Lifts is not modelled. The owner's part is the presence flag;
     every row but the exceptions of rule 13.1.3 needs it, so a held Lift has two parties.
   - The system's own cuts: a self-cut (lifted by the Command Center's lift key and the owner, with the
     cooling-off) and an offline-ended or moving cut (the lift key, at once), kept under the system's own
     name sysKey. Rollbacks, a full memory, the Warden's own cuts, tripwires, drills, moves and auto mode
     are not modelled.
   - Group caps: the reach of each cut and step entry, the census and which keys are exempt (the owners',
     the systems' own and the root key) and its count now of each group are the Command Center's own
     records, taken as given. A group's size is the smallest of its count now and its counts in the
     censuses of the last 30 days in which it appears (a census without the group is not a count of 0;
     a new group is capped by its count now). A group of fewer than 100 devices has no group cap; the
     caps are checked for the groups of 100 or more that an entry reaches, with no floor of 1.
   - Budgets: an attempt is written for every cut or confirmation request, with its outcome. A key is
     charged its cut and confirm entries and its refused attempts; an accepted attempt is charged through
     its entry. A key's first 90 days run from its first certificate entry in the log.
   - Steps: a rollout entry names its cut by the cut's signal and carries the signer of its resume, if any.
     A halt stays open until a rollout entry of that cut carries the resume of the cut's signer. Thirty
     minutes is HOUR / 2.
   - Parts 13 to 15 (drills look like cuts, nothing carries over a cut, the lease policy's dead-man) are
     proved in Lean and model-checked in TLA+ only.

   Protocol 3 (parts 16, 17 and 19 to 23, and the lift of a safety cut, API 7.4 rule 13.2) is proved on
   small models of its own, one per part, each written from the rules it names (API 7.4 rules 3, 9.7,
   9.9, 10.5, 10.6, 11.1, 13, 13.2, 14, 23 and 24; CC 4.6 rule 10, 6.2 rules 10 and 11, 6.4 rules 3 and
   5 to 7, 12 rule 7; Warden 5 rule 12, 6.2 rules 5 and 10, 6.3 rules 2 and 5, 8 rule 4). Part 18 (the
   relay) is model-checked and proved in TLA+ only. Choices for these models:
   - WebAuthn is an abstract signature over the challenge: an assertion is checked by a function of the
     credential, the challenge and the signature; the passkey entries in the log bind credentials to
     accounts; the digest of the canonical action is any function.
   - The registry is a set of signed facts: a member entry counts only under the device's own key, and a
     device's inclusion under a cut's reachRoot is taken as membership in the set the root commits to.
   - A witnessed head is its date, the entries it holds and its signatures; the device counts the
     signatures of its own pinned witness keys, and its trusted time is its floor.
   - The scratch key's derivation from the cut epoch and the scratch epoch is injective: a premise of
     part 22, never an assumption of the file.
   - A requester's refusals are bounded at each ask it opens (fewer than 10 in the 30 days before), as
     the witnesses check them. *)

From Stdlib Require Import List Bool Arith Lia PeanoNat.
Import ListNotations.


(* ------------------------------------------------------------------ *)
(* Basic types                                                          *)

Inductive Scope : Type :=
| SDevice (n : nat)   (* device:<id> *)
| SOwner (n : nat)    (* owner:<id> *)
| SBroad (n : nat)    (* fleet:, profile:, maker:, model:, use: (any broad fact) *)
| SAll.               (* all *)

Definition scope_eq_dec (a b : Scope) : {a = b} + {a <> b}.
Proof. decide equality; apply Nat.eq_dec. Defined.

Definition scope_eqb (a b : Scope) : bool := if scope_eq_dec a b then true else false.

Lemma scope_eqb_eq : forall a b, scope_eqb a b = true <-> a = b.
Proof. intros a b; unfold scope_eqb; destruct (scope_eq_dec a b); split; intro; congruence. Qed.

Lemma scope_eqb_refl : forall a, scope_eqb a a = true.
Proof. intro a; apply scope_eqb_eq; reflexivity. Qed.

(* API 7.4 rule 10.1: a cut is broad when its scope is anything but device: or owner:. *)
Definition broad (s : Scope) : bool :=
  match s with SDevice _ | SOwner _ => false | _ => true end.

(* API 7.4 rule 9.2: a scope lies within another when equal to it or under all. *)
Definition within (sc sup : Scope) : bool := scope_eqb sup SAll || scope_eqb sc sup.

(* API 7.4 rule 8: the kinds. autonomy-stop is a separate message (rule 9.5: it is not a cut). *)
Inductive CutKind : Type := BrainOff | RevokeModel (m : nat) | RevokeUse (u : nat).

(* API 7.4 rule 8: the category, default controlled. *)
Inductive Cat : Type := Soft | Controlled | Hard.

(* API 7.4 rule 8: a cut {type: "cut", id, kind, scope, at} with cut (category), system, broadcast,
   confirms. The signer is the key whose signature verifies. *)
Record CutMsg : Type := mkCut {
  mid : nat; msigner : nat; mkind : CutKind; mcat : Cat; mscope : Scope;
  msys : option nat; mbcast : bool; mconfirms : option nat }.

Definition cutmsg_eq_dec (a b : CutMsg) : {a = b} + {a <> b}.
Proof.
  decide equality;
    first [ apply Nat.eq_dec | apply Bool.bool_dec | apply scope_eq_dec
          | decide equality; apply Nat.eq_dec | decide equality ].
Defined.

Definition cutmsg_eqb (a b : CutMsg) : bool := if cutmsg_eq_dec a b then true else false.

Lemma cutmsg_eqb_eq : forall a b, cutmsg_eqb a b = true -> a = b.
Proof. intros a b; unfold cutmsg_eqb; destruct (cutmsg_eq_dec a b); congruence. Qed.

Lemma cutmsg_eqb_refl : forall a, cutmsg_eqb a a = true.
Proof. intro a; unfold cutmsg_eqb; destruct (cutmsg_eq_dec a a); congruence. Qed.

(* API 7.4 rule 8, the table "who may cut", and rule 9.6: the system's own cuts. RSys true is a
   self-cut (or a rollback, a full memory, the Warden's own cut), lifted with the cooling-off; RSys false
   is an offline-ended or moving cut, one of the exceptions of rule 13.1.3. *)
Inductive Role : Type := RRoot | RAuth | RCC | ROwner | RNone | RSys (cool : bool).

(* Rule 8: "The last three rows are the cut authorities": pinned or certified authorities and the root. *)
Definition is_auth (r : Role) : bool := match r with RRoot | RAuth => true | _ => false end.
Definition is_rauth (r : Role) : bool := match r with RAuth => true | _ => false end.
Definition is_owner (r : Role) : bool := match r with ROwner => true | _ => false end.
Definition is_sys (r : Role) : bool := match r with RSys _ => true | _ => false end.
(* API 7.4 rule 11.1: the cuts a system counts, from all signers but the owner, the root key and itself. *)
Definition counted (r : Role) : bool := match r with RAuth | RCC => true | _ => false end.

(* Log entry kinds (CC 6.1 rule 3): cut, confirm, attempt (for a cut or a confirmation, with its
   outcome; CC 6.1 rule 5), rollout (a step of a broad cut, with the signer of its resume if any; CC 4.7),
   halt, certificate (key, holder organisation; CC 4.6 rule 11) and census (group, size; CC 4.6 rule 10). *)
Inductive EKind : Type :=
| EKCut | EKConfirm
| EKAttempt (conf ok : bool)
| EKRoll (st : nat) (res : option nat)
| EKHalt
| EKCert (k o : nat)
| EKCensus (g n : nat).

Definition opt_eqb (a b : option nat) : bool :=
  match a, b with None, None => true | Some x, Some y => x =? y | _, _ => false end.

Definition ekind_eqb (a b : EKind) : bool :=
  match a, b with
  | EKCut, EKCut | EKConfirm, EKConfirm | EKHalt, EKHalt => true
  | EKAttempt x y, EKAttempt x' y' => Bool.eqb x x' && Bool.eqb y y'
  | EKRoll s r, EKRoll s' r' => (s =? s') && opt_eqb r r'
  | EKCert k o, EKCert k' o' => (k =? k') && (o =? o')
  | EKCensus g n, EKCensus g' n' => (g =? g') && (n =? n')
  | _, _ => false
  end.

(* What a device asks of the log: a rollout entry of a step, whatever its resume; else the kind itself. *)
Definition kind_match (a q : EKind) : bool :=
  match a, q with EKRoll s _, EKRoll s' _ => s =? s' | _, _ => ekind_eqb a q end.

(* ------------------------------------------------------------------ *)
(* Numbers of the standard                                              *)

(* API 7.4 rule 16 and CC 4.2 rule 1: 9 key holders, any 5 sign with FROST. *)
Definition ROOT_N : nat := 9.
Definition ROOT_K : nat := 5.
(* API 7.4 rule 11: from one signer at most one lasting unconfirmed wide cut in force ... *)
Definition MAX_UNCONF_LASTING : nat := 1.
(* ... and at most three (lasting) wide cuts per 30 days. *)
Definition MAX_LASTING_30 : nat := 3.
(* API 7.4 rule 11: at most one unlogged wide cut in 30 days, from all signers together. *)
Definition MAX_UNLOGGED_30 : nat := 1.
(* API 7.4 rule 10.5: without a root, at most one cut per signer in 30 days. *)
Definition MAX_NOROOT_30 : nat := 1.
(* API 7.4 rule 11.1: at most 4 cuts from others in 24 hours, 10 in 30 days, 40 in 365 days. *)
Definition DAY_CAP : nat := 4.
Definition MONTH_CAP : nat := 10.
Definition YEAR_CAP : nat := 40.
(* CC 4.6 rule 4: a broadcast weighs 100, a cut naming a system weighs 1; per key at most 100 in 30 days
   and 300 in 365 days; a tenth of each during the key's first 90 days. *)
Definition LOG_LIMIT : nat := 100.
Definition YEAR_LIMIT : nat := 300.
Definition PROB_LIMIT : nat := 10.
Definition PROB_YEAR : nat := 30.
Definition BCAST_WEIGHT : nat := 100.
Definition SINGLE_WEIGHT : nat := 1.
(* CC 4.6 rule 11: at most 2 new keys per holder organisation and 6 in all in 30 days. *)
Definition NEW_PER_HOLDER : nat := 2.
Definition NEW_ALL : nat := 6.
(* CC 4.6 rule 10: a group of 100 devices or more has the cap size * pct / 100: 2 % in 24 hours, 6 % in
   30 days, 20 % in 365 days. A smaller group has no group cap (the device cap of rule 11.1 covers it). *)
Definition GROUP_MIN : nat := 100.
Definition CAP_DAY : nat := 2.
Definition CAP_MONTH : nat := 6.
Definition CAP_YEAR : nat := 20.
(* API 7.4 rule 9.8: the steps of a broad cut reach buckets below 100, 1,000 and 10,000. *)
Definition bp (st : nat) : nat := match st with 0 | 1 => 100 | 2 => 1000 | _ => 10000 end.
(* API 7.4 rule 13 and CC 4.5 rule 2: at least 3 key holders named for a wider Command Center cut. *)
Definition MIN_HOLDERS : nat := 3.

(* Shares: the distinct share numbers below ROOT_N. *)
Definition shares_count (ps : list nat) : nat :=
  length (filter (fun i => i <? ROOT_N) (nodup Nat.eq_dec ps)).

(* A sliding window (t - W, t] holding a: half-open, on whichever clock a and t are read. *)
Definition in_win (W t a : nat) : bool := (a <=? t) && (t <? a + W).
(* How many items of L lie in the window ending at t, by their time tm. *)
Definition cntw {A : Type} (tm : A -> nat) (W t : nat) (L : list A) : nat :=
  length (filter (fun p => in_win W t (tm p)) L).

(* ------------------------------------------------------------------ *)
(* Configuration, records, state, messages                              *)

(* What a device pinned (API 7.4 rules 1, 8, 9.2, 16): its facts, its root (or none), the Command
   Center's keys, the owner's key, its cut authorities with their scopes; sysKey is the name under which
   it keeps its own cut IDs (rule 9.4). *)
Record Config : Type := mkConfig {
  did : nat; down : nat; dfacts : list nat;
  rootPinned : bool; rootKey : nat;
  ccCut : nat; ccLift : nat; ccLease : nat; ownerKey : nat;
  physical : bool; restoreNeedsOwner : bool;
  auths : list (nat * list Scope);
  maxLease : nat; sysKey : nat }.

(* One place in the cut set (API 7.4 rule 9.3): ID, signer, role, scope (in csrc), kind, the time heard
   on the monotonic clock; plus category (rule 11), wide (rule 10.1), lasting or provisional (rule 10.3),
   logged (rule 10.2), provisional for being over the limits (rule 10.3), already applied again once
   (rule 10.3), the distinct confirmers and the veto epoch (rule 10.4). cpos is the place's number: the
   cut epoch when it was recorded, so each place is told apart. *)
Record CutRec : Type := mkRec {
  cpos : nat; csrc : CutMsg; crole : Role; ckind : CutKind; ccat : Cat;
  cwide : bool; clasting : bool; clogged : bool; covl : bool; creap : bool;
  cheard : nat; cconf : list nat; cveto : nat }.

Definition csigner (r : CutRec) : nat := msigner (csrc r).
Definition cid (r : CutRec) : nat := mid (csrc r).
Definition cscope (r : CutRec) : Scope := mscope (csrc r).
(* API 7.4 rule 13.1.1: the cut's signer and its confirmers. *)
Definition cutters (r : CutRec) : nat := 1 + length (cconf r).

Record Lease : Type := mkLease { lexp : nat; lmodels : list nat; luses : list nat }.

(* API 7.4 rule 13.1.2: a complete Lift held for its cooling-off: the place of its cut, the cut's veto
   epoch when held, when it was held on the monotonic clock, and how many parties it had. *)
Record Held : Type := mkHeld { hcut : nat; hveto : nat; hat : nat; hparties : nat }.

(* The device's saved state (API 7.4 rule 9.3): cut set, cut epoch, seen IDs per signer, the limit
   records of rule 11 (lasting wide cuts, and the unlogged slot: unlogged wide cuts with their signer)
   and of rule 10.5, used restore IDs (rule 14), certified cut keys (rule 16), the lease, whether autonomy
   was stopped, the monotonic clock, the record of cuts from others (rule 11.1: signer, ID, time applied)
   and the held Lifts (rule 13.1). *)
Record DevState : Type := mkState {
  cuts : list CutRec; epoch : nat; seen : list (nat * nat);
  lrec : list (nat * nat); urec : list (nat * nat); nrrec : list (nat * nat);
  used : list nat; certs : list (nat * list Scope);
  lease : option Lease; stopped : bool; clock : nat;
  ring : list (nat * nat * nat); held : list Held }.

Definition init_state : DevState := mkState [] 0 [] [] [] [] [] [] None false 0 [] [].

(* API 7.4 rule 14: the root's restore. rwait is notBefore - at; rlag is the time from the witnessed
   head that made the restore public to the lift entry; rshares are the FROST signers. *)
Record Restore : Type := mkRestore { rid : nat; rwait : nat; rlag : nat; rshares : list nat }.

(* API 7.4 rule 13: a Lift, signed by a key (with the owner's presence and named key holders), or carrying
   a root restore (by: "root"). *)
Inductive LiftPath : Type :=
| ByKey (k : nat) (present : bool) (holders : nat)
| ByRoot (r : Restore).

Record LiftMsg : Type := mkLift { lcut : nat; lscope : Scope; lepoch : nat; lpath : LiftPath }.

(* API 7.4 rule 3: a lease, signed by the lease key, naming the cut epoch. *)
Record LeaseMsg : Type := mkLeaseMsg { lsigner : nat; lcutEpoch : nat; ldur : nat; lmods : list nat; lus : list nat }.

(* API 7.4 rule 16: a signer certificate for cut, signed by the root. *)
Record CertMsg : Type := mkCert { ckey : nat; cscopes : list Scope; cshares : list nat }.

Inductive Msg : Type :=
| MCut (c : CutMsg)
| MStop (k : nat) (sc : Scope)
| MLift (l : LiftMsg)
| MLease (l : LeaseMsg)
| MCert (c : CertMsg)
| MSelf (x : nat) (cool : bool)   (* rule 9.6: the system's own cut, with its ID *)
| MApply (x : nat).               (* rule 13.1.2: the device applies the held Lift of cut x *)

(* The public log (CC 6.1). eat is the entry's at; ereach the devices reached in each group (CC 4.6
   rule 10), by group number. *)
Record LEntry : Type := mkEntry { ekind : EKind; emsg : CutMsg; eat : nat; ereach : list (nat * nat) }.

Section Sannata.

(* The unit of time: HOUR units make an hour. *)
Variable HOUR : nat.
(* The root's group signature check over the shares that signed. *)
Variable frost_verify : list nat -> bool.
(* API 7.4 rule 9.8: the bucket hash of (signer key, cut ID, system ID), any function; the bucket is it
   modulo 10,000. *)
Variable bucket_raw : nat -> nat -> nat -> nat.
(* CC 4.6 rule 10: the keys the Command Center does not count in group caps: the owners', the systems'
   own and the root key. *)
Variable exempt_key : nat -> bool.
(* CC 4.6 rule 10: the Command Center's count now of the devices in group g at time t, from its own
   records. *)
Variable count_now : nat -> nat -> nat.

Definition DAY : nat := 24 * HOUR.          (* API 7.4 rules 10.3 and 10.5: 24 hours *)
Definition W30 : nat := 30 * DAY.           (* API 7.4 rule 11 and CC 4.6 rule 4: 30 days *)
Definition W365 : nat := 365 * DAY.         (* API 7.4 rule 11.1 and CC 4.6 rule 4: 365 days *)
Definition PROBATION : nat := 90 * DAY.     (* CC 4.6 rule 4: a key's first 90 days *)
Definition HALF_HOUR : nat := HOUR / 2.     (* API 7.4 rule 9.8 and CC 4.7: 30 minutes between steps *)
Definition WAIT_CONF : nat := 24 * HOUR.    (* API 7.4 rule 13: confirmed wide cut, 24 hours *)
Definition WAIT_CONF_ALL : nat := 72 * HOUR.  (* API 7.4 rule 13: 72 hours for all *)

Definition bucket (k x d : nat) : nat := bucket_raw k x d mod 10000.

(* ------------------------------------------------------------------ *)
(* Helpers                                                              *)

Fixpoint lookup (k : nat) (l : list (nat * list Scope)) : option (list Scope) :=
  match l with
  | [] => None
  | (k', v) :: l' => if k' =? k then Some v else lookup k l'
  end.

Definition count_recent (k : nat) (L : list (nat * nat)) (t : nat) : nat :=
  length (filter (fun p => (fst p =? k) && (t <? snd p + W30)) L).

Definition cnt_win (k a : nat) (L : list (nat * nat)) : nat :=
  length (filter (fun p => (fst p =? k) && (a <=? snd p) && (snd p <? a + W30)) L).

Definition seen_mem (s : DevState) (k x : nat) : bool :=
  existsb (fun p => (fst p =? k) && (snd p =? x)) (seen s).

Definition ring_has (L : list (nat * nat * nat)) (k x : nat) : bool :=
  existsb (fun p => (fst (fst p) =? k) && (snd (fst p) =? x)) L.

(* API 7.4 rule 10.3: a provisional cut holds 24 hours on the monotonic clock, then lapses. *)
Definition in_force (t : nat) (r : CutRec) : bool := clasting r || (t <? cheard r + DAY).

(* A lasting, unconfirmed wide cut from k (API 7.4 rule 11, first limit). *)
Definition luw (k : nat) (r : CutRec) : bool :=
  (csigner r =? k) && cwide r && clasting r && match cconf r with [] => true | _ => false end.

(* A lasting wide cut from k (rule 11, second limit). *)
Definition lasting_from (k : nat) (r : CutRec) : bool := (csigner r =? k) && cwide r && clasting r.

Definition remove_pos (p : nat) (L : list CutRec) : list CutRec := filter (fun r => negb (cpos r =? p)) L.
Definition upd_pos (p : nat) (g : CutRec -> CutRec) (L : list CutRec) : list CutRec :=
  map (fun r => if cpos r =? p then g r else r) L.
Definition drop_pos (d : option nat) (L : list CutRec) : list CutRec :=
  match d with None => L | Some p => remove_pos p L end.

Definition set_clock (s : DevState) (t : nat) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) (used s) (certs s) (lease s) (stopped s) t
          (ring s) (held s).
Definition set_seen (s : DevState) (p : nat * nat) : DevState :=
  mkState (cuts s) (epoch s) (p :: seen s) (lrec s) (urec s) (nrrec s) (used s) (certs s) (lease s) (stopped s)
          (clock s) (ring s) (held s).
Definition set_stopped (s : DevState) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) (used s) (certs s) (lease s) true (clock s)
          (ring s) (held s).
Definition set_lease (s : DevState) (l : option Lease) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) (used s) (certs s) l (stopped s) (clock s)
          (ring s) (held s).
Definition set_certs (s : DevState) (c : list (nat * list Scope)) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) (used s) c (lease s) (stopped s) (clock s)
          (ring s) (held s).
Definition set_held (s : DevState) (h : Held) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) (used s) (certs s) (lease s) (stopped s)
          (clock s) (ring s) (h :: held s).
Definition lift_out (s : DevState) (p : nat) (u : list nat) : DevState :=
  mkState (remove_pos p (cuts s)) (epoch s) (seen s) (lrec s) (urec s) (nrrec s) u (certs s) (lease s) (stopped s)
          (clock s) (ring s) (held s).
(* The state with the records of parts 3 and 6 emptied: the unlogged slot and the record of cuts from
   others. Part 7 compares a step from s with the same step from this state. *)
Definition clear_caps (s : DevState) : DevState :=
  mkState (cuts s) (epoch s) (seen s) (lrec s) [] (nrrec s) (used s) (certs s) (lease s) (stopped s)
          (clock s) [] (held s).

(* ------------------------------------------------------------------ *)
(* Who may cut (API 7.4 rules 8, 9.2, 16)                              *)

(* The role of a key. A key that is both the root and something else is the root; a key listed as a cut
   authority is a cut authority (modelling choice: one role per key, in this order). *)
Definition role (cfg : Config) (s : DevState) (k : nat) : Role :=
  if rootPinned cfg && (k =? rootKey cfg) then RRoot else
  match lookup k (auths cfg ++ certs s) with
  | Some _ => RAuth
  | None => if k =? ccCut cfg then RCC else if k =? ownerKey cfg then ROwner else RNone
  end.

(* Rule 9.2: the device's facts come from its configuration alone. *)
Definition matches (cfg : Config) (sc : Scope) : bool :=
  match sc with
  | SDevice n => n =? did cfg
  | SOwner n => n =? down cfg
  | SBroad n => existsb (Nat.eqb n) (dfacts cfg)
  | SAll => true
  end.

(* Rule 8: each signer's scopes. The Command Center's cut key has all with no root, and under a root
   only device:<this system> and owner:<its owner>. *)
Definition signer_scopes (cfg : Config) (s : DevState) (r : Role) (k : nat) : list Scope :=
  match r with
  | RRoot => [SAll]
  | RAuth => match lookup k (auths cfg ++ certs s) with Some l => l | None => [] end
  | RCC => if rootPinned cfg then [SDevice (did cfg); SOwner (down cfg)] else [SAll]
  | _ => []
  end.

(* Rule 9.2: the cut's scope lies within one of its signer's scopes, or is this device's own device:
   scope and the device's facts fall inside one of the signer's scopes; the owner may name any scope that
   matches this system; and the system obeys only when its facts fall inside the cut's scope. *)
Definition scope_ok (cfg : Config) (s : DevState) (r : Role) (k : nat) (sc : Scope) : bool :=
  matches cfg sc &&
  match r with
  | ROwner => true
  | RNone => false
  | _ => let scs := signer_scopes cfg s r k in
         existsb (within sc) scs || (scope_eqb sc (SDevice (did cfg)) && existsb (matches cfg) scs)
  end.

(* Rule 8: a broadcast carries no system and comes only from a cut authority or the root; a cut naming
   another system is not for this one (modelling choice: refused). *)
Definition basic_ok (cfg : Config) (s : DevState) (r : Role) (c : CutMsg) : bool :=
  match r with RNone => false | _ => true end &&
  scope_ok cfg s r (msigner c) (mscope c) &&
  match msys c with Some n => n =? did cfg | None => true end &&
  (if mbcast c then is_auth r && match msys c with None => true | Some _ => false end else true).

(* API 7.4 rule 11 and CC 4.6 rule 2: every hard cut that is broad, the owner's included, and every hard
   cut by a cut authority, is treated as controlled. A broadcast is by a cut authority (rule 8). *)
Definition harden (r : Role) (c : CutMsg) : Cat :=
  match mcat c with
  | Hard => if broad (mscope c) || is_auth r || mbcast c then Controlled else Hard
  | x => x
  end.

(* ------------------------------------------------------------------ *)
(* Applying a cut (API 7.4 rules 9, 10, 11, 11.1)                       *)

(* Rule 11: a new logged wide cut from k is lasting only when no lasting unconfirmed wide cut from k is
   in force and fewer than three lasting wide cuts from k came in the last 30 days. *)
Definition lasting_allowed (s : DevState) (k : nat) : bool :=
  negb (existsb (luw k) (cuts s)) && (count_recent k (lrec s) (clock s) <? MAX_LASTING_30).

(* Rule 11.1: room for one more cut from others in each window. *)
Definition caps_ok (s : DevState) : bool :=
  (cntw snd DAY (clock s) (ring s) <? DAY_CAP) && (cntw snd W30 (clock s) (ring s) <? MONTH_CAP)
  && (cntw snd W365 (clock s) (ring s) <? YEAR_CAP).

(* Rule 11.1: a cut from others not yet in the record is refused (409) when a window is full. *)
Definition gate (s : DevState) (r : Role) (k x : nat) (s' : DevState) : DevState :=
  if counted r && negb (ring_has (ring s) k x) && negb (caps_ok s) then s else s'.

(* Rule 9.8: the step a cut's log proves: 2 or 3 with its own log and a rollout entry for that step,
   else 1. The rollout entry's spacing is the witnesses' check (CC 6.2 rule 9). *)
Definition proved (o : EKind -> CutMsg -> bool) (c : CutMsg) : nat :=
  if o EKCut c then (if o (EKRoll 3 None) c then 3 else if o (EKRoll 2 None) c then 2 else 1) else 1.

(* Rule 9.8: a broad cut from any signer but the owner whose step does not reach this system's bucket
   is staged: nothing is recorded. *)
Definition staged_by (o : EKind -> CutMsg -> bool) (cfg : Config) (c : CutMsg) (r : Role) : bool :=
  negb (is_owner r) && broad (mscope c) && negb (bucket (msigner c) (mid c) (did cfg) <? bp (proved o c)).

Definition mkrec (s : DevState) (c : CutMsg) (r : Role) (wide lasting logged ovl reap : bool) : CutRec :=
  mkRec (epoch s) c r (if mbcast c then BrainOff else mkind c) (harden r c)
        wide lasting logged ovl reap (clock s) [] 0.

(* Rule 9.3: the cut joins the cut set and raises the epoch by one; rule 9.4: its ID is seen; rule 11.1:
   a cut from others enters the record once, by signer and ID. Rule 9.3: a brain-off leaves the system
   brainless and so ends the lease held. *)
Definition is_brainoff (k : CutKind) : bool := match k with BrainOff => true | _ => false end.
Definition add_rec (s : DevState) (rc : CutRec) (d : option nat) (lr ur nr : list (nat * nat)) : DevState :=
  mkState (rc :: drop_pos d (cuts s)) (S (epoch s)) ((csigner rc, cid rc) :: seen s) lr ur nr
          (used s) (certs s) (if is_brainoff (ckind rc) then None else lease s) (stopped s) (clock s)
          (if counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc))
           then ((csigner rc, cid rc), clock s) :: ring s else ring s)
          (held s).

Definition set_lasting (r : CutRec) : CutRec :=
  mkRec (cpos r) (csrc r) (crole r) (ckind r) (ccat r) (cwide r) true true (covl r) (creap r)
        (cheard r) (cconf r) (cveto r).

(* Rule 10.3: the logged version upgrades a provisional cut in place, without changing the epoch. *)
Definition upgrade (s : DevState) (old : CutRec) : DevState :=
  mkState (upd_pos (cpos old) set_lasting (cuts s)) (epoch s) (seen s) ((csigner old, clock s) :: lrec s)
          (urec s) (nrrec s) (used s) (certs s) (lease s) (stopped s) (clock s) (ring s) (held s).

Definition add_conf (k : nat) (r : CutRec) : CutRec :=
  mkRec (cpos r) (csrc r) (crole r) (ckind r) (ccat r) (cwide r) (clasting r) (clogged r) (covl r)
        (creap r) (cheard r) (k :: cconf r) (S (cveto r)).

(* Rule 10.4: a confirmation raises the confirmed cut's veto epoch and the cut epoch by one. *)
Definition confirm_upd (s : DevState) (tg : CutRec) (k x : nat) : DevState :=
  mkState (upd_pos (cpos tg) (add_conf k) (cuts s)) (S (epoch s)) ((k, x) :: seen s) (lrec s) (urec s)
          (nrrec s) (used s) (certs s) (lease s) (stopped s) (clock s) (ring s) (held s).

(* A cut whose (signer, ID) was not seen. *)
Definition fresh_cut (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (c : CutMsg) (r : Role) : DevState :=
  let k := msigner c in
  let x := mid c in
  if staged_by o cfg c r then s else
  if rootPinned cfg && is_auth r then
    (* Rule 10.1: wide (a cut authority's cut under a root, whatever its scope). *)
    if o EKCut c then
      (* Rule 10.2: logged. Rule 11: lasting within the limits, else provisional for being over them. *)
      gate s r k x
        (if lasting_allowed s k
         then add_rec s (mkrec s c r true true true false false) None ((k, clock s) :: lrec s) (urec s) (nrrec s)
         else add_rec s (mkrec s c r true false true true false) None (lrec s) (urec s) (nrrec s))
    else
      (* Rule 10.3: unlogged, provisional; rule 11: at most one unlogged wide cut in 30 days, whoever
         signs (the unlogged slot). *)
      if cntw snd W30 (clock s) (urec s) <? MAX_UNLOGGED_30
      then gate s r k x (add_rec s (mkrec s c r true false false false false) None (lrec s) ((k, clock s) :: urec s) (nrrec s))
      else s
  else if is_owner r then
    (* Not wide: the owner's cut stays until its Lift (rule 10.5). *)
    add_rec s (mkrec s c r false true (o EKCut c) false false) None (lrec s) (urec s) (nrrec s)
  else
    (* Rule 10.5: the Command Center's cuts with or without a root, and with no root every cut but the
       owner's: provisional, never upgraded, at most one per signer key in 30 days. *)
    if count_recent k (nrrec s) (clock s) <? MAX_NOROOT_30
    then gate s r k x (add_rec s (mkrec s c r false false (o EKCut c) true false) None (lrec s) (urec s) ((k, clock s) :: nrrec s))
    else s.

(* A cut whose (signer, ID) was seen: a duplicate, or the logged version of a provisional cut
   (rule 10.3: upgrade in place while in force; applied again once after it lapsed, if its step reaches
   this system). The logged version is the same signal (modelling choice). *)
Definition seen_cut (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (c : CutMsg) : DevState :=
  let k := msigner c in
  let x := mid c in
  match find (fun q => (cid q =? x) && (csigner q =? k) && in_force (clock s) q) (cuts s) with
  | Some old =>
      if cwide old && negb (clasting old) && negb (covl old) && o EKCut c && cutmsg_eqb c (csrc old)
         && lasting_allowed s k
      then upgrade s old else s
  | None =>
      match find (fun q => (cid q =? x) && (csigner q =? k)) (cuts s) with
      | Some old =>
          if cwide old && negb (clasting old) && negb (covl old) && negb (creap old) && o EKCut c
             && cutmsg_eqb c (csrc old) && negb (staged_by o cfg c (crole old))
          then if lasting_allowed s k
               then add_rec s (mkrec s c (crole old) true true true false true) (Some (cpos old))
                            ((k, clock s) :: lrec s) (urec s) (nrrec s)
               else add_rec s (mkrec s c (crole old) true false true true true) (Some (cpos old))
                            (lrec s) (urec s) (nrrec s)
          else s
      | None => s
      end
  end.

(* Rule 9.4: a cut whose ID is in force from another signer is refused, and its ID not recorded. *)
Definition force_other (s : DevState) (x k : nat) : bool :=
  existsb (fun q => (cid q =? x) && in_force (clock s) q && negb (csigner q =? k)) (cuts s).

Definition ordinary (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (c : CutMsg) (r : Role) : DevState :=
  if force_other s (mid c) (msigner c) then s
  else if seen_mem s (msigner c) (mid c) then seen_cut cfg o s c
  else fresh_cut cfg o s c r.

(* Rule 10.4: only cut authorities confirm (not the Command Center, the owner or the root key); only a
   wide cut another authority made; logged; scope equal; each distinct confirmer counts once. *)
Definition confirm_cut (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (c : CutMsg) (r : Role) (tg : CutRec) : DevState :=
  let k := msigner c in
  if is_rauth r && o EKConfirm c && cwide tg && negb (csigner tg =? k) && scope_eqb (mscope c) (cscope tg)
     && negb (seen_mem s k (mid c))
  then if existsb (Nat.eqb k) (cconf tg) then set_seen s (k, mid c) else confirm_upd s tg k (mid c)
  else s.

(* Rule 10.4: a confirmation of a cut the system does not hold is applied as an ordinary cut; its log
   proof is then that of a cut entry (rule 10.2). *)
Definition cut_step (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (c : CutMsg) : DevState :=
  let r := role cfg s (msigner c) in
  if basic_ok cfg s r c then
    match mconfirms c with
    | Some x =>
        match find (fun q => (cid q =? x) && in_force (clock s) q) (cuts s) with
        | Some tg => confirm_cut cfg o s c r tg
        | None => ordinary cfg o s c r
        end
    | None => ordinary cfg o s c r
    end
  else s.

(* Rule 9.6: the system's own cut, a brain-off with scope device:<system>, under the system's own name,
   lasting until its Lift; never counted (rule 11.1) and never wide. *)
Definition sys_msg (cfg : Config) (x : nat) : CutMsg :=
  mkCut x (sysKey cfg) BrainOff Controlled (SDevice (did cfg)) (Some (did cfg)) false None.
Definition self_step (cfg : Config) (s : DevState) (x : nat) (b : bool) : DevState :=
  if force_other s x (sysKey cfg) || seen_mem s (sysKey cfg) x then s
  else add_rec s (mkRec (epoch s) (sys_msg cfg x) (RSys b) BrainOff Controlled false true false false false
                        (clock s) [] 0) None (lrec s) (urec s) (nrrec s).

(* ------------------------------------------------------------------ *)
(* Lifting (API 7.4 rules 13, 13.1 and 14)                             *)

(* Rules 13 and 14: the wait for the root's restore: 24 hours for a confirmed cut, 72 hours for all;
   none for the root key's own unconfirmed cut; 1 hour for every other cut. *)
Definition wait_of (c : CutRec) : nat :=
  match cconf c with
  | [] => match crole c with RRoot => 0 | _ => HOUR end
  | _ => if scope_eqb (cscope c) SAll then WAIT_CONF_ALL else WAIT_CONF
  end.

(* Rules 13 and 13.1.1: the rows signed by a key; every row but the exceptions names two parties, the
   key and the owner's part (pres). *)
Definition key_lift_ok (cfg : Config) (c : CutRec) (t k : nat) (pres : bool) (hold : nat) : bool :=
  match crole c with
  | ROwner => pres || ((k =? ownerKey cfg) && negb (physical cfg))
  | RSys cool => (k =? ccLift cfg) && (if cool then pres else pres || negb (restoreNeedsOwner cfg))
  | RCC =>
      if negb (rootPinned cfg) && broad (cscope c)
      then (k =? ccLift cfg) && (MIN_HOLDERS <=? hold) && (cheard c + DAY <=? t)
           && (pres || negb (restoreNeedsOwner cfg || physical cfg))
      else (k =? ccLift cfg) && pres
  | RAuth | RRoot =>
      if cwide c
      then clasting c && (k =? csigner c) && negb (broad (cscope c)) && is_rauth (crole c)
           && match cconf c with [] => true | _ => false end && pres
      else ((k =? csigner c) || (k =? ccLift cfg)) && pres
  | RNone => false
  end.

(* Rule 13.1.2: the rows whose complete Lift is held for the cooling-off. Not held: the owner's own cut,
   the system's offline-ended and moving cuts (rule 13.1.3), and the Command Center's broad cut with no
   root, whose own 24 hours outlast it (rule 10.5). *)
Definition cools (cfg : Config) (c : CutRec) : bool :=
  match crole c with
  | ROwner => false
  | RSys cool => cool
  | RCC => negb (negb (rootPinned cfg) && broad (cscope c))
  | _ => true
  end.

Definition key_parties (pres : bool) : nat := if pres then 2 else 1.

(* Rule 13.1.2: a complete Lift is held, once per cut and veto epoch; a copy changes nothing. *)
Definition hold (s : DevState) (c : CutRec) (n : nat) : DevState :=
  if existsb (fun h => (hcut h =? cpos c) && (hveto h =? cveto c)) (held s) then s
  else set_held s (mkHeld (cpos c) (cveto c) (clock s) n).

(* Rules 13 and 14: a wide, lasting cut is lifted by the root's restore with its wait; a provisional
   wide cut has no Lift (it lapses). The root path is not held: its public wait is its cooling-off. *)
Definition root_lift_ok (cfg : Config) (s : DevState) (c : CutRec) (rs : Restore) : bool :=
  rootPinned cfg && cwide c && clasting c && frost_verify (rshares rs)
  && negb (existsb (Nat.eqb (rid rs)) (used s))
  && (wait_of c <=? rwait rs) && (wait_of c <=? rlag rs).

Definition lift_step (cfg : Config) (s : DevState) (l : LiftMsg) : DevState :=
  match find (fun q => (cid q =? lcut l) && in_force (clock s) q) (cuts s) with
  | None => s
  | Some c =>
      if scope_eqb (lscope l) (cscope c) && (lepoch l =? cveto c) then
        match lpath l with
        | ByKey k p h =>
            if key_lift_ok cfg c (clock s) k p h
            then (if cools cfg c then hold s c (key_parties p) else lift_out s (cpos c) (used s))
            else s
        | ByRoot rs => if root_lift_ok cfg s c rs then lift_out s (cpos c) (rid rs :: used s) else s
        end
      else s
  end.

(* Rule 13.1.2: a held Lift acts once it has waited an hour on the monotonic clock, if its cut is still
   in force with the veto epoch it was held with. *)
Definition apply_step (s : DevState) (x : nat) : DevState :=
  match find (fun q => (cid q =? x) && in_force (clock s) q) (cuts s) with
  | None => s
  | Some c =>
      if existsb (fun h => (hcut h =? cpos c) && (hveto h =? cveto c) && (hat h + HOUR <=? clock s)) (held s)
      then lift_out s (cpos c) (used s) else s
  end.

(* Rule 3.2: a lease names the cut epoch, so one signed before a cut is refused. *)
Definition lease_step (cfg : Config) (s : DevState) (l : LeaseMsg) : DevState :=
  if (lsigner l =? ccLease cfg) && (lcutEpoch l =? epoch s)
  then set_lease s (Some (mkLease (clock s + Nat.min (ldur l) (maxLease cfg)) (lmods l) (lus l)))
  else s.

(* One step of a device: its monotonic clock never goes back. *)
Definition dstep (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) (t : nat) (m : Msg) : DevState :=
  let s1 := set_clock s (Nat.max (clock s) t) in
  match m with
  | MCut c => cut_step cfg o s1 c
  | MStop k sc =>
      (* Rule 11: autonomy-stop only from the Command Center and the owner, and only for itself. *)
      if ((k =? ccCut cfg) || (k =? ownerKey cfg)) && scope_eqb sc (SDevice (did cfg)) then set_stopped s1 else s1
  | MLift l => lift_step cfg s1 l
  | MLease l => lease_step cfg s1 l
  | MCert ct =>
      (* Rule 16: a cut key certified by the root. *)
      if rootPinned cfg && frost_verify (cshares ct) then set_certs s1 ((ckey ct, cscopes ct) :: certs s1) else s1
  | MSelf x b => self_step cfg s1 x b
  | MApply x => apply_step s1 x
  end.

(* What the device may do with its brain (API 7.4, "the rule"): a valid lease naming the model and use,
   and no cut in force covering them. *)
Definition covers (r : CutRec) (mo u : nat) : bool :=
  match ckind r with BrainOff => true | RevokeModel m => m =? mo | RevokeUse x => x =? u end.
Definition covered (s : DevState) (t mo u : nat) : bool :=
  existsb (fun r => in_force t r && covers r mo u) (cuts s).
Definition may_consult (s : DevState) (t mo u : nat) : bool :=
  match lease s with
  | Some L => (t <? lexp L) && existsb (Nat.eqb mo) (lmodels L) && existsb (Nat.eqb u) (luses L)
              && negb (covered s t mo u)
  | None => false
  end.

(* ------------------------------------------------------------------ *)
(* The log, the Command Center and the witnesses (CC 4.6, 4.7, 6.1, 6.2) *)

Definition in_log (L : list LEntry) (k : EKind) (c : CutMsg) : bool :=
  existsb (fun e => kind_match (ekind e) k && cutmsg_eqb (emsg e) c) L.

(* CC 4.6 rule 4: a broadcast (no system) weighs 100, a cut naming a system weighs 1. *)
Definition weight (c : CutMsg) : nat := match msys c with None => BCAST_WEIGHT | Some _ => SINGLE_WEIGHT end.

Fixpoint wsum (f : LEntry -> bool) (L : list LEntry) : nat :=
  match L with [] => 0 | e :: L' => (if f e then weight (emsg e) else 0) + wsum f L' end.

(* CC 4.6 rule 4 (part 4): a key's cut entries whose at lies in a 30-day window [a, a + 30 days). *)
Definition window_pred (k a : nat) (e : LEntry) : bool :=
  ekind_eqb (ekind e) EKCut && (msigner (emsg e) =? k) && (a <=? eat e) && (eat e <? a + W30).
Definition window_weight (L : list LEntry) (k a : nat) : nat := wsum (window_pred k a) L.

(* CC 4.6 rule 4: what a key is charged: its cut and confirm entries, and its attempts for a cut or a
   confirmation that were refused (an accepted attempt is charged through its entry). *)
Definition is_conf (k : EKind) : bool := match k with EKConfirm => true | _ => false end.
Definition applied_e (k : nat) (e : LEntry) : bool :=
  (msigner (emsg e) =? k) && match ekind e with EKCut | EKConfirm => true | _ => false end.
Definition refused_e (k : nat) (e : LEntry) : bool :=
  (msigner (emsg e) =? k) && match ekind e with EKAttempt _ ok => negb ok | _ => false end.
Definition asum (L : list LEntry) (k t W : nat) : nat := wsum (fun e => applied_e k e && in_win W t (eat e)) L.
Definition rsum (L : list LEntry) (k t W : nat) : nat := wsum (fun e => refused_e k e && in_win W t (eat e)) L.
Definition csum (L : list LEntry) (k t W : nat) : nat :=
  wsum (fun e => (applied_e k e || refused_e k e) && in_win W t (eat e)) L.

(* CC 4.6 rule 11: the first certificate of each key, in log order: (key, holder) and its at. *)
Definition first_step (acc : list (nat * nat * nat)) (e : LEntry) : list (nat * nat * nat) :=
  match ekind e with
  | EKCert k o => if existsb (fun x => fst (fst x) =? k) acc then acc else acc ++ [((k, o), eat e)]
  | _ => acc
  end.
Definition firsts (L : list LEntry) : list (nat * nat * nat) := fold_left first_step L [].
Definition first_cert (L : list LEntry) (k : nat) : option nat :=
  option_map snd (find (fun x => fst (fst x) =? k) (firsts L)).
Definition on_probation (L : list LEntry) (k t : nat) : bool :=
  match first_cert L k with Some f => t <? f + PROBATION | None => false end.
Definition budget30 (L : list LEntry) (k t : nat) : nat := if on_probation L k t then PROB_LIMIT else LOG_LIMIT.
Definition budget365 (L : list LEntry) (k t : nat) : nat := if on_probation L k t then PROB_YEAR else YEAR_LIMIT.

(* CC 4.6 rule 4 and CC 6.2 rule 4: a cut or confirm entry is taken only while, with the key's earlier
   cuts, confirmations and refused attempts in the window, it stays within the key's budget. *)
Definition budget_ok (L : list LEntry) (t : nat) (c : CutMsg) : bool :=
  (csum L (msigner c) t W30 + weight c <=? budget30 L (msigner c) t)
  && (csum L (msigner c) t W365 + weight c <=? budget365 L (msigner c) t).

(* CC 4.6 rule 11: new keys certified in the last 30 days, per holder and in all. *)
Definition new_count (L : list LEntry) (o t : nat) : nat :=
  cntw snd W30 t (filter (fun x => snd (fst x) =? o) (firsts L)).
Definition new_all (L : list LEntry) (t : nat) : nat := cntw snd W30 t (firsts L).
Definition issue_ok (L : list LEntry) (t k o : nat) : bool :=
  existsb (fun x => fst (fst x) =? k) (firsts L)
  || ((new_count L o t <? NEW_PER_HOLDER) && (new_all L t <? NEW_ALL)).

(* CC 4.6 rule 10: the reach of an entry in group g; the entries counted (cuts and steps of signers the
   Command Center does not exempt); a group's size (the smallest of its count now and its counts in the
   censuses of the last 30 days in which it appears); and its cap, for a group of GROUP_MIN devices or
   more. *)
Fixpoint rget (r : list (nat * nat)) (g : nat) : nat :=
  match r with [] => 0 | (g', n) :: r' => if g' =? g then n else rget r' g end.
Definition gcounted (e : LEntry) : bool :=
  match ekind e with EKCut | EKRoll _ _ => negb (exempt_key (msigner (emsg e))) | _ => false end.
Definition gsum (L : list LEntry) (g t W : nat) : nat :=
  fold_right (fun e acc => (if gcounted e && in_win W t (eat e) then rget (ereach e) g else 0) + acc) 0 L.
Definition census_vals (L : list LEntry) (g t : nat) : list nat :=
  flat_map (fun e => match ekind e with
                     | EKCensus g' n => if (g' =? g) && in_win (S W30) t (eat e) then [n] else []
                     | _ => [] end) L.
Definition gsize (L : list LEntry) (g t : nat) : nat := fold_left Nat.min (census_vals L g t) (count_now g t).
Definition gcap (L : list LEntry) (g t pct : nat) : nat := pct * gsize L g t / 100.
Definition group_ok (L : list LEntry) (t : nat) (c : CutMsg) (rch : list (nat * nat)) : bool :=
  exempt_key (msigner c) ||
  forallb (fun p => let g := fst p in
             (gsize L g t <? GROUP_MIN) ||
             (gsum L g t DAY + rget rch g <=? gcap L g t CAP_DAY)
             && (gsum L g t W30 + rget rch g <=? gcap L g t CAP_MONTH)
             && (gsum L g t W365 + rget rch g <=? gcap L g t CAP_YEAR)) rch.

(* CC 4.7 and CC 6.2 rule 9: a step is taken 30 minutes or more after the step before it (the cut's own
   entry for step 2), and after a halt only with a resume signed by the cut's signer, 30 minutes or more
   after the halt. A head holds each entry from its at (each entry is witnessed when written). *)
Definition prev_entry (st : nat) (c : CutMsg) (e : LEntry) : bool :=
  cutmsg_eqb (emsg e) c &&
  match ekind e with EKCut => st =? 2 | EKRoll s _ => (st =? 3) && (s =? 2) | _ => false end.
Definition halt_step (c : CutMsg) (acc : list LEntry) (e : LEntry) : list LEntry :=
  if cutmsg_eqb (emsg e) c then
    match ekind e with
    | EKHalt => acc ++ [e]
    | EKRoll _ (Some r) => if r =? msigner c then [] else acc
    | _ => acc
    end
  else acc.
Definition open_halts (c : CutMsg) (L : list LEntry) : list LEntry := fold_left (halt_step c) L [].
Definition roll_ok (L : list LEntry) (t st : nat) (res : option nat) (c : CutMsg) : bool :=
  ((st =? 2) || (st =? 3))
  && existsb (fun j => prev_entry st c j && (eat j + HALF_HOUR <=? t)) L
  && forallb (fun h => match res with Some r => r =? msigner c | None => false end && (eat h + HALF_HOUR <=? t))
             (open_halts c L).

(* CC 4.6 rule 4, 4.6 rules 10 and 11, 4.7, 6.2 rules 2, 4 and 9: the Command Center refuses to log an
   entry that breaks them, and every witness refuses to countersign a head holding one. Both run this same
   test. A confirm names its cut by ID and exact scope, from a signer other than the cut's. *)
Definition log_accepts (L : list LEntry) (t : nat) (kd : EKind) (c : CutMsg) (rch : list (nat * nat)) : bool :=
  match kd with
  | EKCut => budget_ok L t c && group_ok L t c rch
  | EKConfirm =>
      match mconfirms c with
      | Some x => existsb (fun e => ekind_eqb (ekind e) EKCut && (mid (emsg e) =? x)
                                    && negb (msigner (emsg e) =? msigner c) && scope_eqb (mscope (emsg e)) (mscope c)) L
      | None => false
      end && budget_ok L t c
  | EKRoll st res => roll_ok L t st res c && group_ok L t c rch
  | EKCert k o => issue_ok L t k o
  | EKHalt | EKCensus _ _ => true
  | EKAttempt _ _ => false
  end.

(* ------------------------------------------------------------------ *)
(* The fleet                                                            *)

Record Fleet : Type := mkFleet { devs : nat -> DevState; flog : list LEntry; lclock : nat }.

Inductive Event : Type :=
| EDev (d t : nat) (m : Msg)                                        (* a message reaches device d at time t *)
| ELog (t : nat) (kd : EKind) (c : CutMsg) (rch : list (nat * nat)). (* an entry is offered to the log at t *)

Definition fleet_init : Fleet := mkFleet (fun _ => init_state) [] 0.

(* A device checks a log proof (rules 10.2, 9.8 and 16): modelled as the entry being in the log the
   witnesses countersigned. The entry's at is the log's clock. CC 6.1 rule 5: a cut or confirmation
   request is first written as an attempt with its outcome, then, if accepted, as its entry. *)
Definition fstep (cfgs : nat -> Config) (F : Fleet) (ev : Event) : Fleet :=
  match ev with
  | EDev d t m =>
      mkFleet (fun d' => if d' =? d then dstep (cfgs d) (in_log (flog F)) (devs F d) t m else devs F d')
              (flog F) (lclock F)
  | ELog t kd c rch =>
      let t' := Nat.max (lclock F) t in
      match kd with
      | EKCut | EKConfirm =>
          let ok := log_accepts (flog F) t' kd c rch in
          mkFleet (devs F) ((flog F ++ [mkEntry (EKAttempt (is_conf kd) ok) c t' []])
                             ++ (if ok then [mkEntry kd c t' rch] else [])) t'
      | _ =>
          if log_accepts (flog F) t' kd c rch
          then mkFleet (devs F) (flog F ++ [mkEntry kd c t' rch]) t'
          else mkFleet (devs F) (flog F) t'
      end
  end.

Fixpoint frun (cfgs : nat -> Config) (F : Fleet) (tr : list Event) : Fleet :=
  match tr with [] => F | ev :: tr' => frun cfgs (fstep cfgs F ev) tr' end.

(* PROOFS *)

Opaque DAY W30 W365 PROBATION HALF_HOUR WAIT_CONF WAIT_CONF_ALL.

(* ------------------------------------------------------------------ *)
(* General lemmas                                                       *)

Ltac bdestr := repeat match goal with
  | H : _ && _ = true |- _ => apply andb_prop in H; destruct H
  | H : _ || _ = false |- _ => apply orb_false_iff in H; destruct H
  | H : negb _ = true |- _ => apply negb_true_iff in H
  | H : negb _ = false |- _ => apply negb_false_iff in H
  | H : (_ =? _) = true |- _ => apply Nat.eqb_eq in H
  | H : (_ <? _) = true |- _ => apply Nat.ltb_lt in H
  | H : (_ <=? _) = true |- _ => apply Nat.leb_le in H
  end.

Lemma filter_length_impl : forall (A : Type) (f g : A -> bool) (L : list A),
  (forall x, In x L -> f x = true -> g x = true) -> length (filter f L) <= length (filter g L).
Proof.
  intros A f g L; induction L as [|a L IH]; simpl; intros H; [lia|].
  assert (H' : forall x, In x L -> f x = true -> g x = true) by (intros; apply H; auto).
  specialize (IH H').
  destruct (f a) eqn:Ef; destruct (g a) eqn:Eg; simpl; try lia.
  rewrite (H a (or_introl eq_refl) Ef) in Eg; discriminate.
Qed.

Lemma cntw_cons : forall A (tm : A -> nat) W t x L,
  cntw tm W t (x :: L) = (if in_win W t (tm x) then 1 else 0) + cntw tm W t L.
Proof. intros; unfold cntw; simpl; destruct (in_win W t (tm x)); reflexivity. Qed.

Lemma cntw_app1 : forall A (tm : A -> nat) W t x L, cntw tm W t (L ++ [x]) = cntw tm W t (x :: L).
Proof.
  intros; unfold cntw; rewrite filter_app, length_app; simpl.
  destruct (in_win W t (tm x)); simpl; lia.
Qed.

(* Adding an item stamped t to a list whose items are no later than t, when the window ending at t had
   room, keeps every window within the bound. *)
Lemma win_push_gen : forall A (tm : A -> nat) W C t x L,
  tm x = t -> (forall p, In p L -> tm p <= t) -> cntw tm W t L < C ->
  (forall t', cntw tm W t' L <= C) -> forall t', cntw tm W t' (x :: L) <= C.
Proof.
  intros A tm W C t x L Hx Ht Hc Hw t'. rewrite cntw_cons.
  destruct (in_win W t' (tm x)) eqn:E; [|simpl; apply Hw].
  unfold in_win in E. rewrite Hx in E. bdestr.
  assert (cntw tm W t' L <= cntw tm W t L).
  { unfold cntw. apply filter_length_impl. intros p Hp Hin. unfold in_win in *. bdestr.
    specialize (Ht p Hp). apply andb_true_intro; split; [apply Nat.leb_le | apply Nat.ltb_lt]; lia. }
  lia.
Qed.

Lemma win_push_app : forall A (tm : A -> nat) W C t x L,
  tm x = t -> (forall p, In p L -> tm p <= t) -> cntw tm W t L < C ->
  (forall t', cntw tm W t' L <= C) -> forall t', cntw tm W t' (L ++ [x]) <= C.
Proof. intros. rewrite cntw_app1. eapply win_push_gen; eauto. Qed.

Lemma in_force_mono : forall t t' r, t <= t' -> in_force t' r = true -> in_force t r = true.
Proof.
  intros t t' r Ht H; unfold in_force in *.
  destruct (clasting r); simpl in *; auto. bdestr. apply Nat.ltb_lt; lia.
Qed.

Lemma in_remove_pos : forall p L r, In r (remove_pos p L) <-> In r L /\ cpos r <> p.
Proof.
  intros p L r; unfold remove_pos; rewrite filter_In.
  destruct (cpos r =? p) eqn:E; simpl.
  - apply Nat.eqb_eq in E; split; intros [H1 H2]; [discriminate | contradiction].
  - apply Nat.eqb_neq in E; tauto.
Qed.

Lemma in_upd_pos : forall p g L r', In r' (upd_pos p g L) <->
  exists r, In r L /\ r' = (if cpos r =? p then g r else r).
Proof.
  intros p g L r'; unfold upd_pos; rewrite in_map_iff; split; intros [r [H1 H2]]; exists r; auto.
Qed.

Lemma in_drop_pos : forall d L r, In r (drop_pos d L) ->
  In r L /\ match d with Some p => cpos r <> p | None => True end.
Proof.
  intros [p|] L r H; simpl in *; [apply in_remove_pos in H; tauto | tauto].
Qed.

Lemma in_drop_pos_keep : forall d L r, In r L ->
  match d with Some p => cpos r <> p | None => True end -> In r (drop_pos d L).
Proof. intros [p|] L r H1 H2; simpl in *; auto. apply in_remove_pos; auto. Qed.

Lemma seen_cons : forall s s' p k x, seen s' = p :: seen s -> seen_mem s k x = true -> seen_mem s' k x = true.
Proof. intros s s' p k x E H; unfold seen_mem in *; rewrite E; simpl; rewrite H; apply orb_true_r. Qed.

Lemma ring_has_cons : forall L p k x, ring_has L k x = true -> ring_has (p :: L) k x = true.
Proof. intros L p k x H; unfold ring_has in *; simpl; rewrite H; apply orb_true_r. Qed.

Lemma win_add : forall k t L, (forall p, In p L -> snd p <= t) -> count_recent k L t < MAX_LASTING_30 ->
  (forall a, cnt_win k a L <= MAX_LASTING_30) -> forall a, cnt_win k a ((k, t) :: L) <= MAX_LASTING_30.
Proof.
  intros k t L Ht Hc Hw a. unfold cnt_win. simpl. rewrite Nat.eqb_refl. simpl.
  destruct ((a <=? t) && (t <? a + W30)) eqn:E.
  - simpl. bdestr.
    assert (length (filter (fun p => (fst p =? k) && (a <=? snd p) && (snd p <? a + W30)) L)
            <= count_recent k L t).
    { unfold count_recent. apply filter_length_impl. intros [k' t'] Hin Hp. simpl in *.
      bdestr. subst. rewrite Nat.eqb_refl. simpl. apply Nat.ltb_lt.
      specialize (Ht _ Hin). simpl in Ht. lia. }
    unfold MAX_LASTING_30 in *. lia.
  - apply Hw.
Qed.

Lemma cnt_win_cons_le : forall k a p L, cnt_win k a L <= cnt_win k a (p :: L).
Proof. intros; unfold cnt_win; simpl; destruct (_ && _ && _); simpl; lia. Qed.

Lemma cnt_win_cons_same : forall k a t L,
  cnt_win k a ((k, t) :: L) = (if (a <=? t) && (t <? a + W30) then 1 else 0) + cnt_win k a L.
Proof.
  intros; unfold cnt_win; simpl; rewrite Nat.eqb_refl; simpl.
  destruct ((a <=? t) && (t <? a + W30)); reflexivity.
Qed.

Lemma bucket_lt : forall k x d, bucket k x d < 10000.
Proof. intros; unfold bucket; apply Nat.mod_upper_bound; discriminate. Qed.

(* ------------------------------------------------------------------ *)
(* The invariant of one device                                          *)

(* What every place of the cut set satisfies. *)
Definition rec_ok (cfg : Config) (r : CutRec) : Prop :=
  (* Part 2: a broad cut, a cut authority's cut and a broadcast are never hard (rule 11). *)
  ((broad (cscope r) || is_auth (crole r) || mbcast (csrc r)) = true -> ccat r <> Hard) /\
  (* Part 2: a broadcast is a brain-off from a cut authority (rule 8). *)
  (mbcast (csrc r) = true -> is_auth (crole r) = true /\ ckind r = BrainOff) /\
  (* Part 3: a lasting wide cut came with its log proof (rules 10.2, 10.3). *)
  (cwide r = true -> clasting r = true -> clogged r = true) /\
  (* Rule 10.5: a cut that is not wide lasts only when it is the owner's or the system's own. *)
  (crole r <> ROwner -> is_sys (crole r) = false -> cwide r = false -> clasting r = false) /\
  (* Part 5: a cut authority's lasting cut is wide. *)
  (is_auth (crole r) = true -> clasting r = true -> cwide r = true) /\
  (* Rule 10.1: wide means a cut authority's cut under a root. *)
  (cwide r = true -> rootPinned cfg = true /\ is_auth (crole r) = true).

Definition DCAPS (L : list (nat * nat * nat)) : Prop :=
  forall t, cntw snd DAY t L <= DAY_CAP /\ cntw snd W30 t L <= MONTH_CAP /\ cntw snd W365 t L <= YEAR_CAP.

Record Inv (cfg : Config) (s : DevState) : Prop := {
  inv_rec : forall r, In r (cuts s) -> rec_ok cfg r;
  inv_luw : forall k r1 r2, In r1 (cuts s) -> In r2 (cuts s) -> luw k r1 = true -> luw k r2 = true ->
            cpos r1 = cpos r2;
  inv_lrec_time : forall p, In p (lrec s) -> snd p <= clock s;
  inv_lrec_win : forall k a, cnt_win k a (lrec s) <= MAX_LASTING_30;
  inv_pos_lt : forall r, In r (cuts s) -> cpos r < epoch s;
  inv_pos_uniq : forall r1 r2, In r1 (cuts s) -> In r2 (cuts s) -> cpos r1 = cpos r2 -> r1 = r2;
  inv_seen : forall r, In r (cuts s) -> seen_mem s (csigner r) (cid r) = true;
  inv_force_uniq : forall r1 r2, In r1 (cuts s) -> In r2 (cuts s) -> in_force (clock s) r1 = true ->
                   in_force (clock s) r2 = true -> cid r1 = cid r2 -> cpos r1 = cpos r2;
  inv_heard : forall r, In r (cuts s) -> cheard r <= clock s;
  (* Part 3: the unlogged slot. *)
  inv_urec_time : forall p, In p (urec s) -> snd p <= clock s;
  inv_urec_win : forall t, cntw snd W30 t (urec s) <= MAX_UNLOGGED_30;
  inv_ulink : forall r, In r (cuts s) -> cwide r = true -> clogged r = false -> In (csigner r, cheard r) (urec s);
  (* Part 6: the record of cuts from others. *)
  inv_ring_time : forall p, In p (ring s) -> snd p <= clock s;
  inv_ring_win : DCAPS (ring s);
  inv_ring_link : forall r, In r (cuts s) -> counted (crole r) = true -> ring_has (ring s) (csigner r) (cid r) = true;
  (* Part 11: confirmations and held Lifts. *)
  inv_conf : forall r, In r (cuts s) -> cveto r = length (cconf r) /\ (cwide r = false -> cconf r = []);
  inv_held : forall h, In h (held s) -> 1 + hveto h < hparties h /\ hat h <= clock s }.

Lemma inv_init : forall cfg, Inv cfg init_state.
Proof.
  intro cfg; constructor; simpl; try (intros; contradiction).
  - intros; unfold cnt_win; simpl; unfold MAX_LASTING_30; lia.
  - intros; unfold cntw; simpl; unfold MAX_UNLOGGED_30; lia.
  - intro t; unfold cntw; simpl; unfold DAY_CAP, MONTH_CAP, YEAR_CAP; lia.
Qed.

Lemma inv_set_clock : forall cfg s t, Inv cfg s -> clock s <= t -> Inv cfg (set_clock s t).
Proof.
  intros cfg s t I Ht; destruct I; constructor; simpl; auto.
  - intros p Hp; specialize (inv_lrec_time0 p Hp); lia.
  - intros r1 r2 H1 H2 F1 F2 E. apply inv_force_uniq0; auto; eapply in_force_mono; eauto.
  - intros r Hr; specialize (inv_heard0 r Hr); lia.
  - intros p Hp; specialize (inv_urec_time0 p Hp); lia.
  - intros p Hp; specialize (inv_ring_time0 p Hp); lia.
  - intros h Hh; specialize (inv_held0 h Hh); lia.
Qed.

(* ------------------------------------------------------------------ *)
(* The shapes a step can take                                           *)

Inductive CutOutcome (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) : DevState -> Prop :=
| CSame : CutOutcome cfg o s s
| CSeen : forall p, CutOutcome cfg o s (set_seen s p)
| CConfirm : forall tg k x, In tg (cuts s) -> cwide tg = true -> CutOutcome cfg o s (confirm_upd s tg k x)
| CUpgrade : forall old, In old (cuts s) -> in_force (clock s) old = true -> cwide old = true ->
    o EKCut (csrc old) = true -> lasting_allowed s (csigner old) = true -> CutOutcome cfg o s (upgrade s old)
| CAdd : forall rc d lr ur nr, cpos rc = epoch s -> cheard rc = clock s -> cconf rc = [] -> cveto rc = 0 ->
    rec_ok cfg rc ->
    (clogged rc = true -> o EKCut (csrc rc) = true) ->
    (forall q, In q (cuts s) -> cid q = cid rc -> in_force (clock s) q = false) ->
    (forall q, In q (cuts s) -> match d with Some p => cpos q = p | None => False end ->
               in_force (clock s) q = false) ->
    (lasting_from (csigner rc) rc = true -> lasting_allowed s (csigner rc) = true) ->
    lr = (if lasting_from (csigner rc) rc then (csigner rc, clock s) :: lrec s else lrec s) ->
    (ur = urec s \/ (ur = (csigner rc, clock s) :: urec s /\ cntw snd W30 (clock s) (urec s) < MAX_UNLOGGED_30)) ->
    (cwide rc = true -> clogged rc = false -> ur = (csigner rc, clock s) :: urec s) ->
    (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc)) = true -> caps_ok s = true) ->
    staged_by o cfg (csrc rc) (crole rc) = false ->
    CutOutcome cfg o s (add_rec s rc d lr ur nr).

Inductive Outcome (cfg : Config) (o : EKind -> CutMsg -> bool) (s : DevState) : DevState -> Prop :=
| OCut : forall s', CutOutcome cfg o s s' -> Outcome cfg o s s'
| OCore : forall s', cuts s' = cuts s -> epoch s' = epoch s -> seen s' = seen s -> lrec s' = lrec s ->
    clock s' = clock s -> urec s' = urec s -> ring s' = ring s -> held s' = held s -> Outcome cfg o s s'
| OHold : forall h, 1 + hveto h < hparties h -> hat h <= clock s -> Outcome cfg o s (set_held s h)
| OLift : forall c u, In c (cuts s) -> Outcome cfg o s (lift_out s (cpos c) u).

Lemma mkrec_ok : forall cfg s c r wide lasting logged ovl reap,
  (mbcast c = true -> is_auth r = true) ->
  (wide = true -> lasting = true -> logged = true) ->
  (r <> ROwner -> is_sys r = false -> wide = false -> lasting = false) ->
  (is_auth r = true -> lasting = true -> wide = true) ->
  (wide = true -> rootPinned cfg = true /\ is_auth r = true) ->
  rec_ok cfg (mkrec s c r wide lasting logged ovl reap).
Proof.
  intros cfg s c r wide lasting logged ovl reap H1 H2 H3 H4 H5.
  unfold rec_ok, mkrec, cscope; simpl. repeat split; auto.
  - unfold harden. destruct (mcat c); try discriminate. intro Hb. rewrite Hb. discriminate.
  - destruct (mbcast c); [reflexivity|discriminate].
  - apply H5; auto.
  - apply H5; auto.
Qed.

Lemma find_none_false : forall (A : Type) (f : A -> bool) L x, find f L = None -> In x L -> f x = false.
Proof. intros A f L x H Hx; eapply find_none; eauto. Qed.

Lemma existsb_false : forall (A : Type) (f : A -> bool) L x, existsb f L = false -> In x L -> f x = false.
Proof.
  intros A f L x H Hx. destruct (f x) eqn:E; auto.
  assert (existsb f L = true) by (apply existsb_exists; eauto). congruence.
Qed.

Ltac nofalse := try match goal with |- forall q, In q _ -> False -> _ => intros; contradiction end.

Ltac solve_lr := unfold lasting_from, csigner; simpl; rewrite ?Nat.eqb_refl; simpl;
  first [ reflexivity | intros; discriminate | intros; assumption ].

Lemma gate_cases : forall s r k x s', gate s r k x s' = s \/
  (gate s r k x s' = s' /\ (counted r && negb (ring_has (ring s) k x) = true -> caps_ok s = true)).
Proof.
  intros s r k x s'. unfold gate.
  destruct (counted r && negb (ring_has (ring s) k x)) eqn:E; simpl.
  - destruct (caps_ok s) eqn:C; simpl; [right; auto | left; auto].
  - right; split; auto; intro; discriminate.
Qed.

(* A gated add is either no change or an add whose cap check passed. *)
Lemma gate_outcome : forall cfg o s r k x rc d lr ur nr,
  crole rc = r -> csigner rc = k -> cid rc = x ->
  ((counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc)) = true -> caps_ok s = true) ->
   CutOutcome cfg o s (add_rec s rc d lr ur nr)) ->
  CutOutcome cfg o s (gate s r k x (add_rec s rc d lr ur nr)).
Proof.
  intros cfg o s r k x rc d lr ur nr E1 E2 E3 H.
  destruct (gate_cases s r k x (add_rec s rc d lr ur nr)) as [E | [E G]]; rewrite E; [apply CSame|].
  apply H. subst; auto.
Qed.

Lemma fresh_outcome : forall cfg o s c r, Inv cfg s -> basic_ok cfg s r c = true ->
  force_other s (mid c) (msigner c) = false -> seen_mem s (msigner c) (mid c) = false ->
  CutOutcome cfg o s (fresh_cut cfg o s c r).
Proof.
  intros cfg o s c r I Hb Hf Hs.
  assert (Hbc : mbcast c = true -> is_auth r = true).
  { intro E. unfold basic_ok in Hb. rewrite E in Hb. bdestr. auto. }
  assert (Hid : forall q, In q (cuts s) -> cid q = mid c -> in_force (clock s) q = false).
  { intros q Hq Eq. destruct (csigner q =? msigner c) eqn:Es.
    - apply Nat.eqb_eq in Es. pose proof (inv_seen _ _ I q Hq) as Hsq. rewrite Es, Eq in Hsq. congruence.
    - pose proof (existsb_false _ _ _ _ Hf Hq) as Hq'. simpl in Hq'. rewrite Eq, Nat.eqb_refl, Es in Hq'.
      simpl in Hq'. rewrite andb_true_r in Hq'. exact Hq'. }
  unfold fresh_cut.
  destruct (staged_by o cfg c r) eqn:Hst; [apply CSame|].
  destruct (rootPinned cfg && is_auth r) eqn:Ew.
  - bdestr. destruct (o EKCut c) eqn:Eo.
    + destruct (lasting_allowed s (msigner c)) eqn:El.
      * apply gate_outcome; auto. intro G.
        apply CAdd; simpl; auto; nofalse; try solve_lr.
        apply mkrec_ok; auto; congruence.
      * apply gate_outcome; auto. intro G.
        apply CAdd; simpl; auto; nofalse; try solve_lr.
        apply mkrec_ok; auto; congruence.
    + destruct (cntw snd W30 (clock s) (urec s) <? MAX_UNLOGGED_30) eqn:Eu; [|apply CSame].
      apply gate_outcome; auto. intro G. bdestr.
      apply CAdd; simpl; auto; nofalse; try solve_lr.
      apply mkrec_ok; auto; congruence.
  - destruct (is_owner r) eqn:Eo.
    + apply CAdd; simpl; auto; nofalse; try solve_lr.
      * apply mkrec_ok; auto; try discriminate; destruct r; simpl in *; congruence.
      * unfold add_rec; simpl. intro G. destruct r; simpl in *; discriminate.
    + destruct (count_recent (msigner c) (nrrec s) (clock s) <? MAX_NOROOT_30); [|apply CSame].
      apply gate_outcome; auto. intro G.
      apply CAdd; simpl; auto; nofalse; try solve_lr.
      apply mkrec_ok; auto; try discriminate.
Qed.

Lemma seen_outcome : forall cfg o s c, Inv cfg s -> force_other s (mid c) (msigner c) = false ->
  CutOutcome cfg o s (seen_cut cfg o s c).
Proof.
  intros cfg o s c I Hf. unfold seen_cut.
  destruct (find (fun q => (cid q =? mid c) && (csigner q =? msigner c) && in_force (clock s) q) (cuts s))
    as [old|] eqn:F1.
  - apply find_some in F1 as [Hin Hp]. bdestr.
    destruct (cwide old && negb (clasting old) && negb (covl old) && o EKCut c && cutmsg_eqb c (csrc old)
              && lasting_allowed s (msigner c)) eqn:G; [|apply CSame].
    bdestr. match goal with H : cutmsg_eqb _ _ = true |- _ => apply cutmsg_eqb_eq in H; subst c end.
    match goal with H : csigner old = _ |- _ => rename H into Hsg end.
    apply CUpgrade; auto; rewrite Hsg; assumption.
  - destruct (find (fun q => (cid q =? mid c) && (csigner q =? msigner c)) (cuts s)) as [old|] eqn:F2;
      [|apply CSame].
    apply find_some in F2 as [Hin Hp]. bdestr.
    destruct (cwide old && negb (clasting old) && negb (covl old) && negb (creap old) && o EKCut c
              && cutmsg_eqb c (csrc old) && negb (staged_by o cfg c (crole old))) eqn:G; [|apply CSame].
    bdestr. match goal with H : cutmsg_eqb _ _ = true |- _ => apply cutmsg_eqb_eq in H; subst c end.
    match goal with H : cwide old = true |- _ => rename H into Hwide end.
    pose proof (inv_rec _ _ I old Hin) as Ro. destruct Ro as (Ro1 & Ro2 & Ro3 & Ro4 & Ro5 & Ro6).
    destruct (Ro6 Hwide) as [Hroot Hauth].
    assert (Hid : forall q, In q (cuts s) -> cid q = mid (csrc old) -> in_force (clock s) q = false).
    { intros q Hq Eq. destruct (csigner q =? msigner (csrc old)) eqn:Es.
      - pose proof (find_none_false _ _ _ _ F1 Hq) as Hq'. simpl in Hq'.
        rewrite Eq, Nat.eqb_refl, Es in Hq'. exact Hq'.
      - pose proof (existsb_false _ _ _ _ Hf Hq) as Hq'. simpl in Hq'. rewrite Eq, Nat.eqb_refl, Es in Hq'.
        simpl in Hq'. rewrite andb_true_r in Hq'. exact Hq'. }
    assert (Hdrop : forall q, In q (cuts s) -> cpos q = cpos old -> in_force (clock s) q = false).
    { intros q Hq Ep. rewrite (inv_pos_uniq _ _ I q old Hq Hin Ep).
      pose proof (find_none_false _ _ _ _ F1 Hin) as Hq'. simpl in Hq'.
      unfold cid, csigner in *. rewrite Nat.eqb_refl, Nat.eqb_refl in Hq'. exact Hq'. }
    assert (Hg : counted (crole old) && negb (ring_has (ring s) (msigner (csrc old)) (mid (csrc old))) = true ->
                 caps_ok s = true).
    { intro G. apply andb_prop in G as [G1 G2]. apply negb_true_iff in G2.
      pose proof (inv_ring_link _ _ I old Hin G1) as G3. unfold csigner, cid in G3. congruence. }
    destruct (lasting_allowed s (msigner (csrc old))) eqn:El.
    + apply CAdd; simpl; auto; try solve_lr.
      apply mkrec_ok; auto; congruence.
    + apply CAdd; simpl; auto; try solve_lr.
      apply mkrec_ok; auto; try congruence.
Qed.

Lemma confirm_outcome : forall cfg o s c r tg, In tg (cuts s) -> CutOutcome cfg o s (confirm_cut cfg o s c r tg).
Proof.
  intros cfg o s c r tg H. unfold confirm_cut.
  destruct (is_rauth r && o EKConfirm c && cwide tg && negb (csigner tg =? msigner c)
            && scope_eqb (mscope c) (cscope tg) && negb (seen_mem s (msigner c) (mid c))) eqn:E; [|apply CSame].
  bdestr.
  destruct (existsb _ _); [apply CSeen | apply CConfirm; auto].
Qed.

Lemma ordinary_outcome : forall cfg o s c r, Inv cfg s -> basic_ok cfg s r c = true ->
  CutOutcome cfg o s (ordinary cfg o s c r).
Proof.
  intros cfg o s c r I Hb. unfold ordinary.
  destruct (force_other s (mid c) (msigner c)) eqn:Hf; [apply CSame|].
  destruct (seen_mem s (msigner c) (mid c)) eqn:Hs.
  - apply seen_outcome; auto.
  - apply fresh_outcome; auto.
Qed.

Lemma cut_outcome : forall cfg o s c, Inv cfg s -> CutOutcome cfg o s (cut_step cfg o s c).
Proof.
  intros cfg o s c I. unfold cut_step.
  destruct (basic_ok cfg s (role cfg s (msigner c)) c) eqn:Hb; [|apply CSame].
  destruct (mconfirms c) as [x|].
  - destruct (find _ (cuts s)) as [tg|] eqn:F.
    + apply find_some in F as [Hin _]. apply confirm_outcome; auto.
    + apply ordinary_outcome; auto.
  - apply ordinary_outcome; auto.
Qed.

Lemma self_outcome : forall cfg o s x b, Inv cfg s -> CutOutcome cfg o s (self_step cfg s x b).
Proof.
  intros cfg o s x b I. unfold self_step.
  destruct (force_other s x (sysKey cfg) || seen_mem s (sysKey cfg) x) eqn:E; [apply CSame|].
  bdestr. rename H into Hf, H0 into Hs.
  apply CAdd; simpl; auto; nofalse; try solve_lr.
  - unfold rec_ok, cscope; simpl. repeat split; intros; try discriminate; auto.
  - intros q Hq Eq0. assert (Eq : cid q = x) by (rewrite Eq0; reflexivity). clear Eq0.
    destruct (csigner q =? sysKey cfg) eqn:Es.
    + apply Nat.eqb_eq in Es. pose proof (inv_seen _ _ I q Hq) as Hsq.
      rewrite Es, Eq in Hsq. congruence.
    + pose proof (existsb_false _ _ _ _ Hf Hq) as Hq'. simpl in Hq'.
      rewrite Eq, Nat.eqb_refl, Es in Hq'. simpl in Hq'. rewrite andb_true_r in Hq'. exact Hq'.
Qed.

(* The cooling-off paths all carry the owner's part, and their cuts are unconfirmed. *)
Lemma hold_parties : forall cfg s c t k p h, Inv cfg s -> In c (cuts s) ->
  key_lift_ok cfg c t k p h = true -> cools cfg c = true -> 1 + cveto c < key_parties p.
Proof.
  intros cfg s c t k p h I Hc K C.
  destruct (inv_conf _ _ I c Hc) as [Hv Hw].
  destruct (inv_rec _ _ I c Hc) as (_ & _ & _ & _ & _ & R6).
  assert (Hnw : is_auth (crole c) = false -> cveto c = 0).
  { intro Ha. destruct (cwide c) eqn:W; [destruct (R6 eq_refl); congruence|]. rewrite Hv, (Hw eq_refl); reflexivity. }
  unfold key_lift_ok, cools in *. destruct (crole c) eqn:Er; simpl in *.
  - destruct (cwide c) eqn:W; bdestr; subst; unfold key_parties.
    + destruct (cconf c) eqn:Ecc; [|discriminate]. rewrite Hv; simpl; lia.
    + rewrite Hv, (Hw eq_refl); simpl; lia.
  - destruct (cwide c) eqn:W; bdestr; subst; unfold key_parties.
    + destruct (cconf c) eqn:Ecc; [|discriminate]. rewrite Hv; simpl; lia.
    + rewrite Hv, (Hw eq_refl); simpl; lia.
  - destruct (negb (rootPinned cfg) && broad (cscope c)); simpl in C; [discriminate|].
    bdestr; subst; unfold key_parties. rewrite Hnw; auto.
  - discriminate.
  - discriminate.
  - subst cool. bdestr; subst; unfold key_parties. rewrite Hnw; auto.
Qed.

Lemma dstep_outcome : forall cfg o s t m, Inv cfg s ->
  Outcome cfg o (set_clock s (Nat.max (clock s) t)) (dstep cfg o s t m).
Proof.
  intros cfg o s t m I.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  destruct m as [c | k sc | l | l | ct | x b | x]; simpl.
  - apply OCut, cut_outcome; auto.
  - destruct (_ && _); apply OCore; reflexivity.
  - unfold lift_step.
    destruct (find _ _) as [c|] eqn:F; [|apply OCore; reflexivity].
    apply find_some in F as [Hin _].
    destruct (_ && _); [|apply OCore; reflexivity].
    destruct (lpath l) as [k p h | rs].
    + destruct (key_lift_ok _ _ _ _ _ _) eqn:K; [|apply OCore; reflexivity].
      destruct (cools cfg c) eqn:C; [|apply OLift; auto].
      unfold hold. destruct (existsb _ _); [apply OCore; reflexivity|].
      apply OHold; simpl; [eapply hold_parties; eauto | lia].
    + destruct (root_lift_ok _ _ _ _); [apply OLift; auto | apply OCore; reflexivity].
  - unfold lease_step. destruct (_ && _); apply OCore; reflexivity.
  - destruct (_ && _); apply OCore; reflexivity.
  - apply OCut, self_outcome; auto.
  - unfold apply_step.
    destruct (find _ _) as [c|] eqn:F; [|apply OCore; reflexivity].
    apply find_some in F as [Hin _].
    destruct (existsb _ _); [apply OLift; auto | apply OCore; reflexivity].
Qed.

(* ------------------------------------------------------------------ *)
(* Each shape keeps the invariant                                       *)

Lemma win_push : forall k' t L, (forall p, In p L -> snd p <= t) -> count_recent k' L t < MAX_LASTING_30 ->
  (forall k a, cnt_win k a L <= MAX_LASTING_30) -> forall k a, cnt_win k a ((k', t) :: L) <= MAX_LASTING_30.
Proof.
  intros k' t L Ht Hc Hw k a. destruct (k' =? k) eqn:E.
  - apply Nat.eqb_eq in E; subst k'. apply win_add; auto.
  - unfold cnt_win; simpl; rewrite E; simpl. apply Hw.
Qed.

Lemma allowed_count : forall s k, lasting_allowed s k = true -> count_recent k (lrec s) (clock s) < MAX_LASTING_30.
Proof. intros s k H; unfold lasting_allowed in H; bdestr; auto. Qed.

Lemma allowed_no_luw : forall s k r, lasting_allowed s k = true -> In r (cuts s) -> luw k r = false.
Proof. intros s k r H Hr; unfold lasting_allowed in H; bdestr. eapply existsb_false; eauto. Qed.

Lemma luw_signer : forall k r, luw k r = true -> csigner r = k /\ lasting_from (csigner r) r = true.
Proof.
  intros k r H; unfold luw, lasting_from in *; bdestr. split; auto.
  rewrite Nat.eqb_refl; simpl; rewrite H2, H1; reflexivity.
Qed.

Lemma caps_push : forall L t x, snd x = t -> (forall p, In p L -> snd p <= t) ->
  (cntw snd DAY t L <? DAY_CAP) && (cntw snd W30 t L <? MONTH_CAP) && (cntw snd W365 t L <? YEAR_CAP) = true ->
  DCAPS L -> DCAPS (x :: L).
Proof.
  intros L t x Hx Ht C D. bdestr. intro t'. split; [|split].
  - apply (win_push_gen _ snd DAY DAY_CAP t x L); auto. intro; apply D.
  - apply (win_push_gen _ snd W30 MONTH_CAP t x L); auto. intro; apply D.
  - apply (win_push_gen _ snd W365 YEAR_CAP t x L); auto. intro; apply D.
Qed.

Lemma inv_add : forall cfg s rc d lr ur nr, Inv cfg s ->
  cpos rc = epoch s -> cheard rc = clock s -> rec_ok cfg rc -> cconf rc = [] -> cveto rc = 0 ->
  (forall q, In q (cuts s) -> cid q = cid rc -> in_force (clock s) q = false) ->
  (lasting_from (csigner rc) rc = true -> lasting_allowed s (csigner rc) = true) ->
  lr = (if lasting_from (csigner rc) rc then (csigner rc, clock s) :: lrec s else lrec s) ->
  (ur = urec s \/ (ur = (csigner rc, clock s) :: urec s /\ cntw snd W30 (clock s) (urec s) < MAX_UNLOGGED_30)) ->
  (cwide rc = true -> clogged rc = false -> ur = (csigner rc, clock s) :: urec s) ->
  (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc)) = true -> caps_ok s = true) ->
  Inv cfg (add_rec s rc d lr ur nr).
Proof.
  intros cfg s rc d lr ur nr I Hp Hh Hok Hcf Hcv Hid Hla Hlr Hur Hul Hg.
  assert (M : forall r, In r (drop_pos d (cuts s)) -> In r (cuts s)) by (intros r Hr; apply in_drop_pos in Hr; tauto).
  assert (Usub : forall p, In p (urec s) -> In p ur) by (intros p Hp'; destruct Hur as [->|[-> _]]; simpl; auto).
  unfold add_rec; constructor; cbn [cuts epoch seen lrec urec clock ring held].
  - intros r [<-|Hr]; [auto | apply (inv_rec _ _ I); auto].
  - intros k r1 r2 [<-|H1] [<-|H2] L1 L2; auto.
    + destruct (luw_signer _ _ L1) as [Es Hl]. pose proof (allowed_no_luw _ _ _ (Hla Hl) (M _ H2)).
      rewrite Es in *. congruence.
    + destruct (luw_signer _ _ L2) as [Es Hl]. pose proof (allowed_no_luw _ _ _ (Hla Hl) (M _ H1)).
      rewrite Es in *. congruence.
    + apply (inv_luw _ _ I k); auto.
  - intros q Hq. rewrite Hlr in Hq. destruct (lasting_from (csigner rc) rc).
    + destruct Hq as [<-|Hq]; simpl; [lia | apply (inv_lrec_time _ _ I); auto].
    + apply (inv_lrec_time _ _ I); auto.
  - intros k a. rewrite Hlr. destruct (lasting_from (csigner rc) rc) eqn:E.
    + apply win_push; [apply (inv_lrec_time _ _ I) | apply allowed_count; auto | apply (inv_lrec_win _ _ I)].
    + apply (inv_lrec_win _ _ I).
  - intros r [<-|Hr]; [lia | pose proof (inv_pos_lt _ _ I r (M _ Hr)); lia].
  - intros r1 r2 [<-|H1] [<-|H2] E; auto.
    + pose proof (inv_pos_lt _ _ I r2 (M _ H2)); lia.
    + pose proof (inv_pos_lt _ _ I r1 (M _ H1)); lia.
    + apply (inv_pos_uniq _ _ I); auto.
  - intros r [<-|Hr].
    + unfold seen_mem; simpl; rewrite !Nat.eqb_refl; reflexivity.
    + eapply seen_cons with (s := s); [reflexivity | apply (inv_seen _ _ I); auto].
  - intros r1 r2 [<-|H1] [<-|H2] F1 F2 E; auto.
    + rewrite (Hid r2 (M _ H2) (eq_sym E)) in F2; discriminate.
    + rewrite (Hid r1 (M _ H1) E) in F1; discriminate.
    + apply (inv_force_uniq _ _ I); auto.
  - intros r [<-|Hr]; [lia | apply (inv_heard _ _ I); auto].
  - intros p Hp'. destruct Hur as [->|[-> _]]; [apply (inv_urec_time _ _ I); auto|].
    destruct Hp' as [<-|Hp']; simpl; [lia | apply (inv_urec_time _ _ I); auto].
  - intro t. destruct Hur as [->|[-> Hc]]; [apply (inv_urec_win _ _ I)|].
    apply (win_push_gen _ snd W30 MAX_UNLOGGED_30 (clock s)); auto.
    + apply (inv_urec_time _ _ I).
    + apply (inv_urec_win _ _ I).
  - intros r [<-|Hr] W Lg.
    + rewrite (Hul W Lg), Hh. left; reflexivity.
    + apply Usub, (inv_ulink _ _ I); auto.
  - intros p Hp'. destruct (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc))).
    + destruct Hp' as [<-|Hp']; simpl; [lia | apply (inv_ring_time _ _ I); auto].
    + apply (inv_ring_time _ _ I); auto.
  - destruct (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc))) eqn:E.
    + apply (caps_push (ring s) (clock s)); [reflexivity | apply (inv_ring_time _ _ I) | | apply (inv_ring_win _ _ I)].
      pose proof (Hg eq_refl) as C. unfold caps_ok in C. exact C.
    + apply (inv_ring_win _ _ I).
  - intros r [<-|Hr] Hc.
    + destruct (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc))) eqn:E.
      * unfold ring_has; simpl; rewrite !Nat.eqb_refl; reflexivity.
      * rewrite Hc in E; simpl in E. apply negb_false_iff in E. exact E.
    + destruct (counted (crole rc) && negb (ring_has (ring s) (csigner rc) (cid rc)));
        [apply ring_has_cons|]; apply (inv_ring_link _ _ I); auto.
  - intros r [<-|Hr]; [rewrite Hcv, Hcf; split; auto | apply (inv_conf _ _ I); auto].
  - exact (inv_held _ _ I).
Qed.

Lemma inv_upd : forall cfg s p g s', Inv cfg s ->
  cuts s' = upd_pos p g (cuts s) -> epoch s <= epoch s' -> clock s' = clock s ->
  urec s' = urec s -> ring s' = ring s -> held s' = held s ->
  (forall k x, seen_mem s k x = true -> seen_mem s' k x = true) ->
  (forall r, cpos (g r) = cpos r /\ csrc (g r) = csrc r /\ cheard (g r) = cheard r /\ crole (g r) = crole r) ->
  (forall r, In r (cuts s) -> cpos r = p -> rec_ok cfg (g r)) ->
  (forall r, In r (cuts s) -> cpos r = p -> in_force (clock s) (g r) = true -> in_force (clock s) r = true) ->
  (forall k r1 r2, In r1 (cuts s) -> In r2 (cuts s) -> cpos r1 = p -> cpos r2 <> p ->
     luw k (g r1) = true -> luw k r2 = true -> False) ->
  (forall r, In r (cuts s) -> cpos r = p -> cwide (g r) = true -> clogged (g r) = false ->
     cwide r = true /\ clogged r = false) ->
  (forall r, In r (cuts s) -> cpos r = p -> cveto (g r) = length (cconf (g r)) /\ (cwide (g r) = false -> cconf (g r) = [])) ->
  (forall k a, cnt_win k a (lrec s') <= MAX_LASTING_30) -> (forall q, In q (lrec s') -> snd q <= clock s') ->
  Inv cfg s'.
Proof.
  intros cfg s p g s' I Ec Ee Ecl Eu Er Eh Hs Hg Hok Hf Hl Hul Hcf Hw Ht.
  assert (M : forall r', In r' (cuts s') -> exists r, In r (cuts s) /\
                ((cpos r = p /\ r' = g r) \/ (cpos r <> p /\ r' = r))).
  { intros r' H. rewrite Ec in H. apply in_upd_pos in H as [r [Hr Er']]. exists r; split; auto.
    destruct (cpos r =? p) eqn:E; [apply Nat.eqb_eq in E; left | apply Nat.eqb_neq in E; right]; auto. }
  constructor; auto; rewrite ?Eu, ?Er, ?Eh, ?Ecl.
  - intros r' H. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]]; [apply Hok; auto | apply (inv_rec _ _ I); auto].
  - intros k r1' r2' H1 H2 L1 L2.
    destruct (M r1' H1) as [r1 [Hr1 [[Ep1 ->]|[Ep1 ->]]]];
    destruct (M r2' H2) as [r2 [Hr2 [[Ep2 ->]|[Ep2 ->]]]].
    + destruct (Hg r1) as [G1 _]; destruct (Hg r2) as [G2 _]; lia.
    + exfalso; exact (Hl k r1 r2 Hr1 Hr2 Ep1 Ep2 L1 L2).
    + exfalso; exact (Hl k r2 r1 Hr2 Hr1 Ep2 Ep1 L2 L1).
    + apply (inv_luw _ _ I k); auto.
  - intros r' H. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]];
      [destruct (Hg r) as [G _]; rewrite G | ]; pose proof (inv_pos_lt _ _ I r Hr); lia.
  - intros r1' r2' H1 H2 E. rewrite Ec in H1, H2.
    apply in_upd_pos in H1 as [r1 [Hr1 ->]]. apply in_upd_pos in H2 as [r2 [Hr2 ->]].
    assert (cpos r1 = cpos r2).
    { assert (U : forall r, cpos (if cpos r =? p then g r else r) = cpos r).
      { intro r; destruct (cpos r =? p); auto; apply (Hg r). }
      rewrite !U in E; exact E. }
    rewrite (inv_pos_uniq _ _ I r1 r2 Hr1 Hr2 H). reflexivity.
  - intros r' H. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]].
    + destruct (Hg r) as (_ & G & _). unfold csigner, cid; rewrite G. apply Hs, (inv_seen _ _ I); auto.
    + apply Hs, (inv_seen _ _ I); auto.
  - intros r1' r2' H1 H2 F1 F2 E.
    destruct (M r1' H1) as [r1 [Hr1 [[Ep1 ->]|[Ep1 ->]]]];
    destruct (M r2' H2) as [r2 [Hr2 [[Ep2 ->]|[Ep2 ->]]]];
    try (destruct (Hg r1) as (G1 & S1 & _)); try (destruct (Hg r2) as (G2 & S2 & _));
    try rewrite G1; try rewrite G2; unfold cid in E; try rewrite S1 in E; try rewrite S2 in E;
    apply (inv_force_uniq _ _ I); auto.
  - intros r' H. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]];
      [destruct (Hg r) as (_ & _ & G & _); rewrite G|]; apply (inv_heard _ _ I); auto.
  - exact (inv_urec_time _ _ I).
  - exact (inv_urec_win _ _ I).
  - intros r' H W Lg. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]].
    + destruct (Hul r Hr Ep W Lg) as [W' L'].
      destruct (Hg r) as (_ & G & G' & _). unfold csigner; rewrite G, G'.
      apply (inv_ulink _ _ I); auto.
    + apply (inv_ulink _ _ I); auto.
  - exact (inv_ring_time _ _ I).
  - exact (inv_ring_win _ _ I).
  - intros r' H C. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]].
    + destruct (Hg r) as (_ & G & _ & G'). unfold csigner, cid; rewrite G. rewrite G' in C.
      apply (inv_ring_link _ _ I); auto.
    + apply (inv_ring_link _ _ I); auto.
  - intros r' H. destruct (M r' H) as [r [Hr [[Ep ->]|[Ep ->]]]]; [apply Hcf; auto | apply (inv_conf _ _ I); auto].
  - intros h Hh. destruct (inv_held _ _ I h Hh); split; auto; lia.
Qed.

Lemma rec_ok_add_conf : forall cfg k r, rec_ok cfg r -> rec_ok cfg (add_conf k r).
Proof. intros cfg k r H; unfold rec_ok, add_conf, cscope in *; simpl in *; exact H. Qed.

Lemma rec_ok_set_lasting : forall cfg r, rec_ok cfg r -> cwide r = true -> rec_ok cfg (set_lasting r).
Proof.
  intros cfg r H Hw; unfold rec_ok, set_lasting, cscope in *; simpl in *.
  destruct H as (H1 & H2 & H3 & H4 & H5 & H6). destruct (H6 Hw) as [Hr Ha].
  refine (conj H1 (conj H2 (conj _ (conj _ (conj _ _))))); intros; auto; congruence.
Qed.

Lemma outcome_inv : forall cfg o s s', Inv cfg s -> Outcome cfg o s s' -> Inv cfg s'.
Proof.
  intros cfg o s s' I O. destruct O as [s' C | s' Ec Ee Es El Ecl Eu Er Eh | h Hh1 Hh2 | c u Hc].
  - destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                  | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst].
    + exact I.
    + destruct I; constructor; auto.
      intros r Hr; eapply seen_cons with (s := s); [reflexivity | auto].
    + refine (inv_upd cfg s (cpos tg) (add_conf k) _ I _ _ _ _ _ _ _ _ _ _ _ _ _ _ _);
        cbn [cuts epoch clock lrec seen urec ring held confirm_upd]; try reflexivity.
      * lia.
      * intros k' x' H; eapply seen_cons with (s := s); [reflexivity | auto].
      * intro r; unfold add_conf; simpl; auto.
      * intros r Hr _; apply rec_ok_add_conf, (inv_rec _ _ I); auto.
      * intros r _ _ F; exact F.
      * intros k' r1 r2 _ _ _ _ L; unfold luw, add_conf in L; simpl in L; rewrite andb_false_r in L; discriminate.
      * intros r _ _ W L; unfold add_conf in *; simpl in *; auto.
      * intros r Hr Ep. rewrite (inv_pos_uniq _ _ I r tg Hr Htg Ep).
        destruct (inv_conf _ _ I tg Htg) as [V _]. unfold add_conf; simpl. split; [lia|].
        intro W; rewrite W in Wtg; discriminate.
      * apply (inv_lrec_win _ _ I).
      * apply (inv_lrec_time _ _ I).
    + refine (inv_upd cfg s (cpos old) set_lasting _ I _ _ _ _ _ _ _ _ _ _ _ _ _ _ _);
        cbn [cuts epoch clock lrec seen urec ring held upgrade]; try reflexivity.
      * intros k' x' H; exact H.
      * intro r; unfold set_lasting; simpl; auto.
      * intros r Hr Ep. rewrite (inv_pos_uniq _ _ I r old Hr Hold Ep).
        apply rec_ok_set_lasting; auto; apply (inv_rec _ _ I); auto.
      * intros r Hr Ep _. rewrite (inv_pos_uniq _ _ I r old Hr Hold Ep); auto.
      * intros k r1 r2 H1 H2 E1 E2 L1 L2. rewrite (inv_pos_uniq _ _ I r1 old H1 Hold E1) in L1.
        assert (csigner old = k) by (unfold luw, set_lasting, csigner in *; simpl in *; bdestr; auto).
        subst k. rewrite (allowed_no_luw _ _ _ Aold H2) in L2; discriminate.
      * intros r _ _ _ L; unfold set_lasting in L; simpl in L; discriminate.
      * intros r Hr _; unfold set_lasting; simpl; apply (inv_conf _ _ I); auto.
      * apply win_push; [apply (inv_lrec_time _ _ I) | apply allowed_count; auto | apply (inv_lrec_win _ _ I)].
      * intros q [<-|Hq]; simpl; [lia | apply (inv_lrec_time _ _ I); auto].
    + apply inv_add; auto.
  - constructor; rewrite ?Ec, ?Ee, ?El, ?Ecl, ?Eu, ?Er, ?Eh.
    + exact (inv_rec _ _ I).
    + exact (inv_luw _ _ I).
    + exact (inv_lrec_time _ _ I).
    + exact (inv_lrec_win _ _ I).
    + exact (inv_pos_lt _ _ I).
    + exact (inv_pos_uniq _ _ I).
    + intros r Hr. unfold seen_mem; rewrite Es. exact (inv_seen _ _ I r Hr).
    + exact (inv_force_uniq _ _ I).
    + exact (inv_heard _ _ I).
    + exact (inv_urec_time _ _ I).
    + exact (inv_urec_win _ _ I).
    + exact (inv_ulink _ _ I).
    + exact (inv_ring_time _ _ I).
    + exact (inv_ring_win _ _ I).
    + exact (inv_ring_link _ _ I).
    + exact (inv_conf _ _ I).
    + exact (inv_held _ _ I).
  - destruct I; constructor; auto. intros h' [<-|Hh']; auto.
  - unfold lift_out. constructor; cbn [cuts epoch seen lrec clock urec ring held].
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_rec _ _ I r Hr').
    + intros k r1 r2 H1 H2; apply in_remove_pos in H1 as [H1' _]; apply in_remove_pos in H2 as [H2' _];
        exact (inv_luw _ _ I k r1 r2 H1' H2').
    + exact (inv_lrec_time _ _ I).
    + exact (inv_lrec_win _ _ I).
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_pos_lt _ _ I r Hr').
    + intros r1 r2 H1 H2; apply in_remove_pos in H1 as [H1' _]; apply in_remove_pos in H2 as [H2' _];
        exact (inv_pos_uniq _ _ I r1 r2 H1' H2').
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_seen _ _ I r Hr').
    + intros r1 r2 H1 H2; apply in_remove_pos in H1 as [H1' _]; apply in_remove_pos in H2 as [H2' _];
        exact (inv_force_uniq _ _ I r1 r2 H1' H2').
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_heard _ _ I r Hr').
    + exact (inv_urec_time _ _ I).
    + exact (inv_urec_win _ _ I).
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_ulink _ _ I r Hr').
    + exact (inv_ring_time _ _ I).
    + exact (inv_ring_win _ _ I).
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_ring_link _ _ I r Hr').
    + intros r Hr; apply in_remove_pos in Hr as [Hr' _]; exact (inv_conf _ _ I r Hr').
    + exact (inv_held _ _ I).
Qed.

Theorem inv_step : forall cfg o s t m, Inv cfg s -> Inv cfg (dstep cfg o s t m).
Proof.
  intros cfg o s t m I.
  apply outcome_inv with (o := o) (s := set_clock s (Nat.max (clock s) t)).
  - apply inv_set_clock; auto; lia.
  - apply dstep_outcome; auto.
Qed.

(* ------------------------------------------------------------------ *)
(* Lasting wide cuts over time (part 3, second limit)                   *)

(* A wide cut from j became lasting at this step: a place lasting now that was not lasting before. *)
Definition became_lasting (j : nat) (s s' : DevState) : bool :=
  existsb (fun r => lasting_from j r && negb (existsb (fun q => (cpos q =? cpos r) && lasting_from j q) (cuts s)))
          (cuts s').

Lemma became_none : forall j s s',
  (forall r', In r' (cuts s') -> lasting_from j r' = true ->
     exists q, In q (cuts s) /\ cpos q = cpos r' /\ lasting_from j q = true) ->
  became_lasting j s s' = false.
Proof.
  intros j s s' H. unfold became_lasting. apply not_true_iff_false. intro E.
  apply existsb_exists in E as [r' [Hr' E]]. apply andb_prop in E as [E1 E2]. apply negb_true_iff in E2.
  destruct (H r' Hr' E1) as [q [Hq [Ep Lq]]].
  assert (existsb (fun q => (cpos q =? cpos r') && lasting_from j q) (cuts s) = true).
  { apply existsb_exists; exists q; split; auto. rewrite Ep, Nat.eqb_refl; auto. }
  congruence.
Qed.

Lemma became_some : forall j s s', became_lasting j s s' = true ->
  exists r', In r' (cuts s') /\ lasting_from j r' = true /\
    (forall q, In q (cuts s) -> cpos q = cpos r' -> lasting_from j q = false).
Proof.
  intros j s s' E. unfold became_lasting in E.
  apply existsb_exists in E as [r' [Hr' E]]. apply andb_prop in E as [E1 E2]. apply negb_true_iff in E2.
  exists r'; repeat split; auto. intros q Hq Ep.
  pose proof (existsb_false _ _ _ _ E2 Hq) as X. simpl in X. rewrite Ep, Nat.eqb_refl in X. exact X.
Qed.

Lemma became_refl : forall j s, became_lasting j s s = false.
Proof. intros j s; apply became_none; intros r' Hr' L; exists r'; auto. Qed.

Lemma lasting_from_signer : forall j r, lasting_from j r = true -> csigner r = j.
Proof. intros j r H; unfold lasting_from in H; bdestr; auto. Qed.

Lemma outcome_lrec : forall cfg o s s', Inv cfg s -> Outcome cfg o s s' ->
  clock s' = clock s /\ (lrec s' = lrec s \/ exists k, lrec s' = (k, clock s) :: lrec s) /\
  (forall j, became_lasting j s s' = true -> lrec s' = (j, clock s) :: lrec s).
Proof.
  intros cfg o s s' I O.
  destruct O as [s' C | s' Ec Ee Es El Ecl Eu Er Eh | h Hh1 Hh2 | c u Hc].
  - destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                  | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst].
    + repeat split; auto. intros j E; rewrite became_refl in E; discriminate.
    + repeat split; auto. intros j E. unfold set_seen in E. fold (set_seen s p) in E.
      assert (became_lasting j s (set_seen s p) = became_lasting j s s) by reflexivity.
      rewrite H, became_refl in E; discriminate.
    + repeat split; auto. intros j E. exfalso. revert E. rewrite became_none; [discriminate|].
      intros r' Hr' L. cbn [cuts confirm_upd] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      exists r; split; auto. destruct (cpos r =? cpos tg); split; auto.
    + cbn [clock lrec upgrade]. split; [reflexivity|]. split; [right; eauto|].
      intros j E. apply became_some in E as [r' [Hr' [L N]]].
      cbn [cuts upgrade] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      destruct (cpos r =? cpos old) eqn:Ep.
      * apply Nat.eqb_eq in Ep. rewrite (inv_pos_uniq _ _ I r old Hr Hold Ep) in L.
        apply lasting_from_signer in L. unfold set_lasting, csigner in L; simpl in L.
        unfold csigner; rewrite L; reflexivity.
      * rewrite (N r Hr eq_refl) in L; discriminate.
    + cbn [clock lrec add_rec]. split; auto. split.
      * rewrite Hlr; destruct (lasting_from _ _); [right; eauto | left; auto].
      * intros j E. apply became_some in E as [r' [Hr' [L N]]].
        cbn [cuts add_rec] in Hr'. destruct Hr' as [<-|Hr'].
        -- pose proof (lasting_from_signer _ _ L) as Es. subst j. rewrite L in Hlr. exact Hlr.
        -- apply in_drop_pos in Hr' as [Hr' _]. rewrite (N r' Hr' eq_refl) in L; discriminate.
  - repeat split; auto. intros j E. exfalso. revert E. rewrite became_none; [discriminate|].
    intros r' Hr' L. rewrite Ec in Hr'. exists r'; auto.
  - cbn [clock lrec set_held]. repeat split; auto. intros j E. exfalso. revert E.
    rewrite became_none; [discriminate|]. intros r' Hr' L. exists r'; auto.
  - unfold lift_out; cbn [clock lrec]. repeat split; auto. intros j E. exfalso. revert E.
    rewrite became_none; [discriminate|]. intros r' Hr' L. cbn [cuts] in Hr'.
    apply in_remove_pos in Hr' as [Hr' _]. exists r'; auto.
Qed.

Lemma dstep_lrec : forall cfg o s t m, Inv cfg s ->
  clock (dstep cfg o s t m) = Nat.max (clock s) t /\
  (lrec (dstep cfg o s t m) = lrec s \/ exists k, lrec (dstep cfg o s t m) = (k, clock (dstep cfg o s t m)) :: lrec s) /\
  (forall j, became_lasting j s (dstep cfg o s t m) = true ->
     lrec (dstep cfg o s t m) = (j, clock (dstep cfg o s t m)) :: lrec s).
Proof.
  intros cfg o s t m I.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  destruct (outcome_lrec _ _ _ _ I1 (dstep_outcome cfg o s t m I)) as (Ec & El & Eb).
  cbn [clock lrec set_clock] in Ec, El, Eb. rewrite Ec. split; [reflexivity|]. split; [exact El|].
  intros j E. apply Eb. exact E.
Qed.

(* ------------------------------------------------------------------ *)
(* Logged cuts stay in the log (part 3, lapse; part 4, link); steps (part 12) *)

Definition dlink (o : EKind -> CutMsg -> bool) (s : DevState) : Prop :=
  forall r, In r (cuts s) -> clogged r = true -> o EKCut (csrc r) = true.

Lemma outcome_link : forall cfg o s s', Inv cfg s -> Outcome cfg o s s' -> dlink o s -> dlink o s'.
Proof.
  intros cfg o s s' I O D. unfold dlink in *.
  destruct O as [s' C | s' Ec Ee Es El Ecl Eu Er Eh | h Hh1 Hh2 | c u Hc].
  - destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                  | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst].
    + exact D.
    + exact D.
    + intros r' Hr' L. cbn [cuts confirm_upd] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      destruct (cpos r =? cpos tg); [unfold add_conf in *; simpl in *|]; apply D; auto.
    + intros r' Hr' L. cbn [cuts upgrade] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      destruct (cpos r =? cpos old) eqn:Ep.
      * apply Nat.eqb_eq in Ep. rewrite (inv_pos_uniq _ _ I r old Hr Hold Ep). exact Lold.
      * apply D; auto.
    + intros r' Hr' L. cbn [cuts add_rec] in Hr'. destruct Hr' as [<-|Hr']; auto.
      apply in_drop_pos in Hr' as [Hr' _]; auto.
  - rewrite Ec; exact D.
  - exact D.
  - intros r' Hr' L. unfold lift_out in Hr'; cbn [cuts] in Hr'. apply in_remove_pos in Hr' as [Hr' _]. auto.
Qed.

Lemma dstep_link : forall cfg o s t m, Inv cfg s -> dlink o s -> dlink o (dstep cfg o s t m).
Proof.
  intros cfg o s t m I D.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  apply (outcome_link cfg o (set_clock s (Nat.max (clock s) t))); auto.
  apply dstep_outcome; auto.
Qed.

(* Part 12, on the device: every cut in the set passed the step check when it entered. *)
Definition droll (o : EKind -> CutMsg -> bool) (cfg : Config) (s : DevState) : Prop :=
  forall r, In r (cuts s) -> staged_by o cfg (csrc r) (crole r) = false.

Lemma outcome_roll : forall cfg o s s', Inv cfg s -> Outcome cfg o s s' -> droll o cfg s -> droll o cfg s'.
Proof.
  intros cfg o s s' I O D. unfold droll in *.
  destruct O as [s' C | s' Ec Ee Es El Ecl Eu Er Eh | h Hh1 Hh2 | c u Hc].
  - destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                  | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst].
    + exact D.
    + exact D.
    + intros r' Hr'. cbn [cuts confirm_upd] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      destruct (cpos r =? cpos tg); [unfold add_conf; simpl|]; apply D; auto.
    + intros r' Hr'. cbn [cuts upgrade] in Hr'. apply in_upd_pos in Hr' as [r [Hr ->]].
      destruct (cpos r =? cpos old); [unfold set_lasting; simpl|]; apply D; auto.
    + intros r' Hr'. cbn [cuts add_rec] in Hr'. destruct Hr' as [<-|Hr']; auto.
      apply in_drop_pos in Hr' as [Hr' _]; auto.
  - rewrite Ec; exact D.
  - exact D.
  - intros r' Hr'. unfold lift_out in Hr'; cbn [cuts] in Hr'. apply in_remove_pos in Hr' as [Hr' _]. auto.
Qed.

Lemma dstep_roll : forall cfg o s t m, Inv cfg s -> droll o cfg s -> droll o cfg (dstep cfg o s t m).
Proof.
  intros cfg o s t m I D.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  apply (outcome_roll cfg o (set_clock s (Nat.max (clock s) t))); auto.
  apply dstep_outcome; auto.
Qed.

(* ------------------------------------------------------------------ *)
(* Part 1: a cut only takes away                                        *)

Lemma cut_outcome_lower : forall cfg o s s', CutOutcome cfg o s s' ->
  (lease s' = lease s \/ lease s' = None) /\ stopped s' = stopped s /\ certs s' = certs s /\ used s' = used s /\ clock s' = clock s /\
  (forall t' mo u r, clock s <= t' -> In r (cuts s) -> in_force t' r = true -> covers r mo u = true ->
     exists r', In r' (cuts s') /\ in_force t' r' = true /\ covers r' mo u = true).
Proof.
  intros cfg o s s' C.
  destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst];
    cbn [lease stopped certs used clock set_seen confirm_upd upgrade add_rec]; repeat split; auto;
    try (match goal with |- context [is_brainoff ?x] => destruct (is_brainoff x); auto end);
    intros t' mo u r Ht Hr F Cv.
  - exists r; auto.
  - exists r; auto.
  - exists (if cpos r =? cpos tg then add_conf k r else r). cbn [cuts confirm_upd]. split.
    + apply in_upd_pos; eauto.
    + destruct (cpos r =? cpos tg); unfold add_conf, in_force, covers in *; simpl in *; auto.
  - exists (if cpos r =? cpos old then set_lasting r else r). cbn [cuts upgrade]. split.
    + apply in_upd_pos; eauto.
    + destruct (cpos r =? cpos old); unfold set_lasting, in_force, covers in *; simpl in *; auto.
  - exists r. cbn [cuts add_rec]. split; auto. right. apply in_drop_pos_keep; auto.
    destruct d as [p|]; auto. intro Ep. specialize (Hdrop r Hr Ep).
    rewrite (in_force_mono (clock s) t' r Ht F) in Hdrop. discriminate.
Qed.

Theorem part1_cut : forall cfg o s t c, Inv cfg s ->
  (lease (dstep cfg o s t (MCut c)) = lease s \/ lease (dstep cfg o s t (MCut c)) = None) /\ stopped (dstep cfg o s t (MCut c)) = stopped s /\
  certs (dstep cfg o s t (MCut c)) = certs s /\ used (dstep cfg o s t (MCut c)) = used s /\
  (forall t' mo u, clock (dstep cfg o s t (MCut c)) <= t' -> covered s t' mo u = true ->
     covered (dstep cfg o s t (MCut c)) t' mo u = true) /\
  (forall t' mo u, clock (dstep cfg o s t (MCut c)) <= t' -> may_consult (dstep cfg o s t (MCut c)) t' mo u = true ->
     may_consult s t' mo u = true).
Proof.
  intros cfg o s t c I.
  change (dstep cfg o s t (MCut c)) with (cut_step cfg o (set_clock s (Nat.max (clock s) t)) c).
  set (s' := cut_step cfg o (set_clock s (Nat.max (clock s) t)) c).
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  pose proof (cut_outcome cfg o _ c I1) as C. fold s' in C.
  destruct (cut_outcome_lower _ _ _ _ C) as (E1 & E2 & E3 & E4 & E5 & Cov).
  cbn [lease stopped certs used clock set_clock] in E1, E2, E3, E4, E5, Cov.
  assert (Hcov : forall t' mo u, clock s' <= t' -> covered s t' mo u = true -> covered s' t' mo u = true).
  { intros t' mo u Ht H. unfold covered in *. apply existsb_exists in H as [r [Hr H]].
    apply andb_prop in H as [F Cv].
    destruct (Cov t' mo u r) as [r' [Hr' [F' Cv']]]; auto.
    - rewrite <- E5; exact Ht.
    - apply existsb_exists; exists r'; split; auto. rewrite F', Cv'; reflexivity. }
  split; [exact E1|]. split; [exact E2|]. split; [exact E3|]. split; [exact E4|]. split; [exact Hcov|].
  intros t' mo u Ht H. unfold may_consult in *. destruct E1 as [E1|E1]; rewrite E1 in H; [|discriminate].
  destruct (lease s) as [L|]; [|discriminate].
  apply andb_prop in H as [H1 H2]. rewrite H1; simpl. apply negb_true_iff in H2. apply negb_true_iff.
  destruct (covered s t' mo u) eqn:Cs; auto. rewrite (Hcov t' mo u Ht Cs) in H2. discriminate.
Qed.

Theorem part1_stop : forall cfg o s t k sc,
  let s' := dstep cfg o s t (MStop k sc) in
  cuts s' = cuts s /\ lease s' = lease s /\ certs s' = certs s /\ (stopped s = true -> stopped s' = true).
Proof. intros; unfold s', dstep; destruct (_ && _); simpl; auto. Qed.

(* Part 2 again: a scope that is not broad reaches one owner's devices. *)
Lemma narrow_one_owner : forall sc cfg1 cfg2, broad sc = false -> matches cfg1 sc = true -> matches cfg2 sc = true ->
  (did cfg1 = did cfg2 -> down cfg1 = down cfg2) -> down cfg1 = down cfg2.
Proof.
  intros sc cfg1 cfg2 B M1 M2 H. destruct sc; simpl in *; try discriminate; bdestr; [apply H|]; congruence.
Qed.

(* ------------------------------------------------------------------ *)
(* Part 5: every cut lapses or is lifted                                *)

(* CC 4.2 rule 1: FROST, any 5 of the 9 sign; fewer than 5 can sign nothing. *)
Hypothesis frost_unforgeable : forall ps, frost_verify ps = true -> ROOT_K <= shares_count ps.
Hypothesis frost_complete : forall ps, ROOT_K <= shares_count ps -> frost_verify ps = true.

Definition fresh_rid (L : list nat) : nat := S (fold_right Nat.max 0 L).

Lemma fresh_rid_new : forall L, existsb (Nat.eqb (fresh_rid L)) L = false.
Proof.
  intro L. apply not_true_iff_false. intro E. apply existsb_exists in E as [x [Hx E]].
  apply Nat.eqb_eq in E. unfold fresh_rid in E.
  assert (forall y, In y L -> y <= fold_right Nat.max 0 L).
  { clear. induction L as [|a L IH]; simpl; intros y Hy; [destruct Hy|].
    destruct Hy as [->|Hy]; [lia | specialize (IH y Hy); lia]. }
  specialize (H x Hx). lia.
Qed.

(* The Lift that five key holders build for a cut: its restore names the cut, its exact scope and veto
   epoch, a fresh ID, and the wait of rule 13 (rule 14). *)
Definition five_lift (s : DevState) (c : CutRec) (ps : list nat) : LiftMsg :=
  mkLift (cid c) (cscope c) (cveto c) (ByRoot (mkRestore (fresh_rid (used s)) (wait_of c) (wait_of c) ps)).

Lemma find_is : forall cfg s c, Inv cfg s -> In c (cuts s) -> in_force (clock s) c = true ->
  find (fun q => (cid q =? cid c) && in_force (clock s) q) (cuts s) = Some c.
Proof.
  intros cfg s c I Hc F.
  destruct (find _ _) as [q|] eqn:E.
  - apply find_some in E as [Hq Pq]. apply andb_prop in Pq as [P1 P2]. apply Nat.eqb_eq in P1.
    f_equal. apply (inv_pos_uniq _ _ I); auto. apply (inv_force_uniq _ _ I); auto.
  - exfalso. pose proof (find_none_false _ _ _ _ E Hc) as X. simpl in X. rewrite Nat.eqb_refl, F in X. discriminate.
Qed.

Theorem part5_root_lifts : forall cfg o s t c ps, Inv cfg s -> In c (cuts s) -> clasting c = true -> cwide c = true ->
  ROOT_K <= shares_count ps ->
  ~ In c (cuts (dstep cfg o s t (MLift (five_lift s c ps)))) /\
  (forall r, In r (cuts s) -> r <> c -> In r (cuts (dstep cfg o s t (MLift (five_lift s c ps))))).
Proof.
  intros cfg o s t c ps I Hc Hl Hw Hk.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  destruct (inv_rec _ _ I c Hc) as (_ & _ & _ & _ & _ & R6). destruct (R6 Hw) as [Hroot _].
  assert (F : in_force (clock (set_clock s (Nat.max (clock s) t))) c = true) by (unfold in_force; rewrite Hl; reflexivity).
  pose proof (find_is _ _ _ I1 Hc F) as Hf.
  unfold dstep, lift_step, five_lift. cbn [lcut lscope lepoch lpath rid rwait rlag rshares].
  rewrite Hf. rewrite scope_eqb_refl, Nat.eqb_refl. cbn [andb].
  unfold root_lift_ok. cbn [rid rwait rlag rshares used set_clock]. rewrite Hroot, Hw, Hl, (frost_complete ps Hk).
  rewrite fresh_rid_new, !Nat.leb_refl. cbn [andb negb]. unfold lift_out; cbn [cuts set_clock].
  split.
  - intro H. apply in_remove_pos in H as [_ H]. apply H; reflexivity.
  - intros r Hr Ne. apply in_remove_pos. split; auto. intro Ep. apply Ne. apply (inv_pos_uniq _ _ I); auto.
Qed.

Lemma frost_fewer : forall ps, shares_count ps < ROOT_K -> frost_verify ps = false.
Proof.
  intros ps H. destruct (frost_verify ps) eqn:E; auto. apply frost_unforgeable in E. lia.
Qed.

Lemma shares_incl : forall ps H, incl ps H -> shares_count ps <= shares_count H.
Proof.
  intros ps H Hi. unfold shares_count. apply NoDup_incl_length.
  - apply NoDup_filter, NoDup_nodup.
  - intros x Hx. apply filter_In in Hx as [Hx Hv]. apply filter_In. split; auto.
    apply nodup_In. apply nodup_In in Hx. auto.
Qed.

Theorem part5_fewer_cannot_lift : forall cfg o s t l rs, lpath l = ByRoot rs -> shares_count (rshares rs) < ROOT_K ->
  cuts (dstep cfg o s t (MLift l)) = cuts s.
Proof.
  intros cfg o s t l rs Hp Hs. unfold dstep, lift_step. cbn [cuts set_clock].
  destruct (find _ _) as [c|]; [|reflexivity].
  destruct (_ && _); [|reflexivity]. rewrite Hp.
  unfold root_lift_ok. rewrite (frost_fewer _ Hs).
  destruct (rootPinned cfg && cwide c && clasting c); reflexivity.
Qed.

Theorem part5_fewer_cannot_certify : forall cfg o s t ct, shares_count (cshares ct) < ROOT_K ->
  certs (dstep cfg o s t (MCert ct)) = certs s.
Proof.
  intros cfg o s t ct Hs. unfold dstep. rewrite (frost_fewer _ Hs), andb_false_r. reflexivity.
Qed.

(* The owner's cut is a lasting cut that is not wide: it is lifted by its own row of rule 13, the owner,
   present, at once (rule 13.1.3). *)
Definition owner_lift (cfg : Config) (c : CutRec) : LiftMsg :=
  mkLift (cid c) (cscope c) (cveto c) (ByKey (ownerKey cfg) true 0).

Theorem part5_owner_lift : forall cfg o s t c, Inv cfg s -> In c (cuts s) -> clasting c = true ->
  crole c = ROwner -> ~ In c (cuts (dstep cfg o s t (MLift (owner_lift cfg c)))).
Proof.
  intros cfg o s t c I Hc Hl Hr.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  assert (F : in_force (clock (set_clock s (Nat.max (clock s) t))) c = true) by (unfold in_force; rewrite Hl; reflexivity).
  pose proof (find_is _ _ _ I1 Hc F) as Hf.
  unfold dstep, lift_step, owner_lift. cbn [lcut lscope lepoch lpath].
  rewrite Hf. rewrite scope_eqb_refl, Nat.eqb_refl. cbn [andb].
  assert (K : key_lift_ok cfg c (clock (set_clock s (Nat.max (clock s) t))) (ownerKey cfg) true 0 = true)
    by (unfold key_lift_ok; rewrite Hr; reflexivity).
  rewrite K. assert (Cl : cools cfg c = false) by (unfold cools; rewrite Hr; reflexivity). rewrite Cl.
  unfold lift_out; cbn [cuts set_clock].
  intro H. apply in_remove_pos in H as [_ H]. apply H; reflexivity.
Qed.

(* The system's own cut is lifted by the Command Center's lift key with the owner's part: an
   offline-ended or moving cut at once, a self-cut after its cooling-off (rules 13 and 13.1). *)
Definition sys_lift (cfg : Config) (c : CutRec) : LiftMsg :=
  mkLift (cid c) (cscope c) (cveto c) (ByKey (ccLift cfg) true 0).

Theorem part5_sys_lift : forall cfg o s t c, Inv cfg s -> In c (cuts s) -> clasting c = true ->
  crole c = RSys false -> ~ In c (cuts (dstep cfg o s t (MLift (sys_lift cfg c)))).
Proof.
  intros cfg o s t c I Hc Hl Hr.
  assert (I1 : Inv cfg (set_clock s (Nat.max (clock s) t))) by (apply inv_set_clock; auto; lia).
  assert (F : in_force (clock (set_clock s (Nat.max (clock s) t))) c = true) by (unfold in_force; rewrite Hl; reflexivity).
  pose proof (find_is _ _ _ I1 Hc F) as Hf.
  unfold dstep, lift_step, sys_lift. cbn [lcut lscope lepoch lpath].
  rewrite Hf. rewrite scope_eqb_refl, Nat.eqb_refl. cbn [andb].
  assert (K : key_lift_ok cfg c (clock (set_clock s (Nat.max (clock s) t))) (ccLift cfg) true 0 = true)
    by (unfold key_lift_ok; rewrite Hr, Nat.eqb_refl; reflexivity).
  rewrite K. assert (Cl : cools cfg c = false) by (unfold cools; rewrite Hr; reflexivity). rewrite Cl.
  unfold lift_out; cbn [cuts set_clock].
  intro H. apply in_remove_pos in H as [_ H]. apply H; reflexivity.
Qed.

Theorem part5_sys_held : forall cfg o s t t' c, Inv cfg s -> In c (cuts s) -> clasting c = true ->
  crole c = RSys true ->
  clock (dstep cfg o s t (MLift (sys_lift cfg c))) + HOUR <= t' ->
  ~ In c (cuts (dstep cfg o (dstep cfg o s t (MLift (sys_lift cfg c))) t' (MApply (cid c)))).
Proof.
  intros cfg o s t t' c I Hc Hl Hr Ht.
  set (s1 := set_clock s (Nat.max (clock s) t)).
  assert (I1 : Inv cfg s1) by (apply inv_set_clock; auto; lia).
  assert (F : in_force (clock s1) c = true) by (unfold in_force; rewrite Hl; reflexivity).
  pose proof (find_is _ _ _ I1 Hc F) as Hf.
  assert (E2 : dstep cfg o s t (MLift (sys_lift cfg c)) = hold s1 c 2).
  { unfold dstep, lift_step, sys_lift. fold s1. cbn [lcut lscope lepoch lpath].
    rewrite Hf. rewrite scope_eqb_refl, Nat.eqb_refl. cbn [andb].
    assert (K : key_lift_ok cfg c (clock s1) (ccLift cfg) true 0 = true)
      by (unfold key_lift_ok; rewrite Hr, Nat.eqb_refl; reflexivity).
    rewrite K. assert (Cl : cools cfg c = true) by (unfold cools; rewrite Hr; reflexivity). rewrite Cl.
    reflexivity. }
  assert (I2 : Inv cfg (dstep cfg o s t (MLift (sys_lift cfg c)))) by (apply inv_step; auto).
  rewrite E2 in Ht, I2 |- *.
  assert (H2 : cuts (hold s1 c 2) = cuts s1 /\ clock (hold s1 c 2) = clock s1 /\
               exists h, In h (held (hold s1 c 2)) /\ hcut h = cpos c /\ hveto h = cveto c /\ hat h <= clock s1).
  { unfold hold. destruct (existsb _ (held s1)) eqn:Ex.
    - split; [reflexivity|]. split; [reflexivity|].
      apply existsb_exists in Ex as [h [Hh Ph]]. bdestr. exists h; repeat split; auto.
      apply (inv_held _ _ I1); auto.
    - split; [reflexivity|]. split; [reflexivity|].
      exists (mkHeld (cpos c) (cveto c) (clock s1) 2); simpl; repeat split; auto. }
  destruct H2 as (Ec & Ecl & h & Hh & Hc1 & Hv & Ha).
  set (s2 := hold s1 c 2) in *.
  set (s3 := set_clock s2 (Nat.max (clock s2) t')).
  assert (I3 : Inv cfg s3) by (apply inv_set_clock; auto; lia).
  assert (Hc3 : In c (cuts s3)) by (unfold s3; cbn [cuts set_clock]; rewrite Ec; unfold s1; exact Hc).
  assert (F3 : in_force (clock s3) c = true) by (unfold in_force; rewrite Hl; reflexivity).
  unfold dstep, apply_step. fold s3. rewrite (find_is _ _ _ I3 Hc3 F3).
  assert (X : existsb (fun h0 => (hcut h0 =? cpos c) && (hveto h0 =? cveto c) && (hat h0 + HOUR <=? clock s3)) (held s3) = true).
  { apply existsb_exists. exists h. split; [exact Hh|].
    rewrite Hc1, Hv, !Nat.eqb_refl. simpl. apply Nat.leb_le. unfold s3; cbn [clock set_clock]. lia. }
  rewrite X. unfold lift_out; cbn [cuts].
  intro H. apply in_remove_pos in H as [_ H]. apply H; reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(* Part 7: the caps never refuse the owner's cut or the system's own   *)

Lemma part7_owner_cut : forall cfg o s c, role cfg s (msigner c) = ROwner ->
  cuts (cut_step cfg o s c) = cuts (cut_step cfg o (clear_caps s) c).
Proof.
  intros cfg o s c Hr.
  assert (R : role cfg (clear_caps s) (msigner c) = ROwner) by exact Hr.
  unfold cut_step. cbv zeta. rewrite Hr, R.
  change (basic_ok cfg (clear_caps s) ROwner c) with (basic_ok cfg s ROwner c).
  destruct (basic_ok cfg s ROwner c); [|reflexivity].
  unfold confirm_cut, ordinary, fresh_cut, seen_cut, gate, staged_by, force_other, seen_mem,
         lasting_allowed, add_rec, upgrade, confirm_upd, set_seen, clear_caps, mkrec.
  cbn [cuts epoch seen lrec urec nrrec used certs lease stopped clock ring held is_owner negb andb is_auth is_rauth counted].
  repeat (match goal with
          | |- context [if ?b then _ else _] => destruct b eqn:?
          | |- context [match ?x with Some _ => _ | None => _ end] => destruct x eqn:?
          end; cbn [cuts]);
    try reflexivity;
    repeat match goal with H : _ && false = true |- _ => rewrite andb_false_r in H; discriminate H end.
Qed.

Lemma part7_self : forall cfg s x b,
  cuts (self_step cfg s x b) = cuts (self_step cfg (clear_caps s) x b).
Proof.
  intros cfg s x b. unfold self_step, force_other, seen_mem, add_rec, clear_caps.
  cbn [cuts epoch seen lrec urec nrrec used certs lease stopped clock ring held].
  destruct (_ || _); reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(* Part 11: a lift is harder than a cut                                 *)

(* Rule 13.1.3: the exceptions a Lift signed by a key may use: the owner's own cut, and the system's
   offline-ended and moving cuts. (The root's own cut is the third, on the root path; a drill ended by
   its salt is not modelled; cuts that lapse are not lifted.) *)
Definition lift_exempt (r : CutRec) : bool :=
  match crole r with ROwner => true | RSys false => true | _ => false end.

(* No place of the set holds r's place any more. *)
Definition gone (s' : DevState) (r : CutRec) : Prop := forall r', In r' (cuts s') -> cpos r' <> cpos r.

Lemma cutoutcome_keeps : forall cfg o s s' r, CutOutcome cfg o s s' -> In r (cuts s) ->
  in_force (clock s) r = true -> exists r', In r' (cuts s') /\ cpos r' = cpos r.
Proof.
  intros cfg o s s' r C Hr F.
  destruct C as [ | p | tg k x Htg Wtg | old Hold Fold Wold Lold Aold
                | rc d lr ur nr Hp Hh Hcf Hcv Hok Hlog Hid Hdrop Hla Hlr Hur Hul Hg Hst].
  - exists r; auto.
  - exists r; auto.
  - exists (if cpos r =? cpos tg then add_conf k r else r). cbn [cuts confirm_upd]. split.
    + apply in_upd_pos; eauto.
    + destruct (cpos r =? cpos tg); reflexivity.
  - exists (if cpos r =? cpos old then set_lasting r else r). cbn [cuts upgrade]. split.
    + apply in_upd_pos; eauto.
    + destruct (cpos r =? cpos old); reflexivity.
  - exists r. cbn [cuts add_rec]. split; auto. right. apply in_drop_pos_keep; auto.
    destruct d as [p|]; auto. intro Ep. rewrite (Hdrop r Hr Ep) in F. discriminate.
Qed.

(* Rules 13 and 14: the root path's wait for a confirmed cut, 24 hours, or 72 hours for all. *)
Definition conf_wait (c : CutRec) : nat := if scope_eqb (cscope c) SAll then WAIT_CONF_ALL else WAIT_CONF.

Transparent WAIT_CONF WAIT_CONF_ALL.
Lemma hour_le_wait : forall c, cconf c <> [] -> HOUR <= wait_of c.
Proof.
  intros c H. unfold wait_of. destruct (cconf c); [congruence|].
  destruct (scope_eqb (cscope c) SAll); unfold WAIT_CONF_ALL, WAIT_CONF; lia.
Qed.
Opaque WAIT_CONF WAIT_CONF_ALL.

Theorem part11_step : forall cfg o s t m r, Inv cfg s -> In r (cuts s) ->
  in_force (Nat.max (clock s) t) r = true -> gone (dstep cfg o s t m) r ->
  (exists l k p h, m = MLift l /\ lpath l = ByKey k p h /\ lift_exempt r = true) \/
  (exists l rs, m = MLift l /\ lpath l = ByRoot rs /\ frost_verify (rshares rs) = true /\
     ((cconf r = [] /\ (crole r = RRoot \/ (HOUR <= rwait rs /\ HOUR <= rlag rs))) \/
      (cconf r <> [] /\ conf_wait r <= rwait rs /\ conf_wait r <= rlag rs))) \/
  (exists x h, m = MApply x /\ In h (held s) /\ hcut h = cpos r /\ cutters r < hparties h /\
     hat h + HOUR <= Nat.max (clock s) t).
Proof.
  intros cfg o s t m r I Hr F G.
  set (s1 := set_clock s (Nat.max (clock s) t)) in *.
  assert (I1 : Inv cfg s1) by (apply inv_set_clock; auto; lia).
  assert (Hr1 : In r (cuts s1)) by exact Hr.
  assert (F1 : in_force (clock s1) r = true) by exact F.
  assert (Same : cuts (dstep cfg o s t m) = cuts s1 -> False).
  { intro E. apply (G r); [rewrite E; exact Hr1 | reflexivity]. }
  assert (Keep : forall s', CutOutcome cfg o s1 s' -> dstep cfg o s t m = s' -> False).
  { intros s' C E. destruct (cutoutcome_keeps _ _ _ _ r C Hr1 F1) as [r' [H1 H2]].
    apply (G r'); [rewrite E; exact H1 | exact H2]. }
  (* The place that leaves is r's place, and r itself. *)
  assert (Out : forall c u, In c (cuts s1) -> dstep cfg o s t m = lift_out s1 (cpos c) u -> c = r).
  { intros c u Hc E. destruct (Nat.eq_dec (cpos r) (cpos c)) as [Ep|Ne].
    - symmetry. apply (inv_pos_uniq _ _ I1); auto.
    - exfalso. apply (G r); [|reflexivity]. rewrite E. unfold lift_out; cbn [cuts].
      apply in_remove_pos; auto. }
  destruct m as [c | k sc | l | l | ct | x b | x].
  - exfalso. apply (Keep _ (cut_outcome cfg o s1 c I1)). reflexivity.
  - exfalso. apply Same. simpl. destruct (_ && _); reflexivity.
  - assert (E0 : dstep cfg o s t (MLift l) = lift_step cfg s1 l) by reflexivity.
    rewrite E0 in G, Same, Out. unfold lift_step in G, Same, Out.
    destruct (find _ (cuts s1)) as [c|] eqn:Fc; [|exfalso; apply Same; reflexivity].
    apply find_some in Fc as [Hc Pc]. apply andb_prop in Pc as [_ Fc1].
    destruct (scope_eqb (lscope l) (cscope c) && (lepoch l =? cveto c)); [|exfalso; apply Same; reflexivity].
    destruct (lpath l) as [k p h | rs] eqn:Lp.
    + destruct (key_lift_ok cfg c (clock s1) k p h) eqn:K; [|exfalso; apply Same; reflexivity].
      destruct (cools cfg c) eqn:Cl.
      * exfalso. apply Same. unfold hold. destruct (existsb _ _); reflexivity.
      * pose proof (Out c (used s1) Hc eq_refl) as <-.
        left. exists l, k, p, h. split; [reflexivity|]. split; [exact Lp|].
        destruct (inv_rec _ _ I1 c Hc) as (_ & _ & _ & R4 & _ & R6).
        unfold lift_exempt, cools, key_lift_ok in *. destruct (crole c) eqn:Er; try discriminate; auto.
        -- (* the Command Center's broad cut with no root: its Lift comes only after it lapsed *)
           exfalso. destruct (negb (rootPinned cfg) && broad (cscope c)); [|discriminate].
           bdestr. assert (W : cwide c = false).
           { destruct (cwide c) eqn:W; auto. destruct (R6 eq_refl) as [_ A]; discriminate. }
           assert (Lc : clasting c = false) by (apply R4; auto; discriminate).
           unfold in_force in Fc1. rewrite Lc, orb_false_l in Fc1. bdestr. unfold s1 in *. lia.
        -- destruct cool; [discriminate | reflexivity].
    + destruct (root_lift_ok cfg s1 c rs) eqn:K; [|exfalso; apply Same; reflexivity].
      pose proof (Out c (rid rs :: used s1) Hc eq_refl) as ->.
      right; left. exists l, rs. split; [reflexivity|]. split; [exact Lp|].
      unfold root_lift_ok in K. bdestr. split; auto.
      destruct (cconf r) eqn:Ecc.
      * left. split; auto. destruct (crole r) eqn:Er; [left; auto | | | | | ];
          right; unfold wait_of in *; rewrite Ecc, Er in *; split; lia.
      * right. split; [discriminate|]. unfold wait_of, conf_wait in *. rewrite Ecc in *. split; lia.
  - exfalso. apply Same. unfold dstep, lease_step. fold s1. destruct (_ && _); reflexivity.
  - exfalso. apply Same. simpl. destruct (_ && _); reflexivity.
  - exfalso. apply (Keep _ (self_outcome cfg o s1 x b I1)). reflexivity.
  - assert (E0 : dstep cfg o s t (MApply x) = apply_step s1 x) by reflexivity.
    rewrite E0 in G, Same, Out. unfold apply_step in G, Same, Out.
    destruct (find _ (cuts s1)) as [c|] eqn:Fc; [|exfalso; apply Same; reflexivity].
    apply find_some in Fc as [Hc _].
    destruct (existsb _ (held s1)) eqn:Ex; [|exfalso; apply Same; reflexivity].
    pose proof (Out c (used s1) Hc eq_refl) as ->.
    right; right. apply existsb_exists in Ex as [h [Hh Ph]]. bdestr.
    exists x, h. split; [reflexivity|]. split; [exact Hh|]. split; [auto|].
    destruct (inv_held _ _ I1 h Hh) as [Hp _]. destruct (inv_conf _ _ I1 r Hc) as [Hv _].
    unfold cutters. split; [lia|]. unfold s1 in *; cbn [clock set_clock] in *. lia.
Qed.

(* ------------------------------------------------------------------ *)
(* The log: sums                                                        *)

Lemma wsum_app : forall f L1 L2, wsum f (L1 ++ L2) = wsum f L1 + wsum f L2.
Proof. intros f L1 L2; induction L1 as [|e L1 IH]; simpl; lia. Qed.

Lemma wsum_mono : forall f g L, (forall e, In e L -> f e = true -> g e = true) -> wsum f L <= wsum g L.
Proof.
  intros f g L; induction L as [|e L IH]; simpl; intros H; [lia|].
  assert (H' : forall x, In x L -> f x = true -> g x = true) by (intros; apply H; auto).
  specialize (IH H'). destruct (f e) eqn:Ef; [rewrite (H e (or_introl eq_refl) Ef)|destruct (g e)]; lia.
Qed.

Lemma wsum_ext : forall f g L, (forall e, In e L -> f e = g e) -> wsum f L = wsum g L.
Proof.
  intros f g L; induction L as [|e L IH]; simpl; intros H; auto.
  rewrite (H e (or_introl eq_refl)), IH; auto.
Qed.

Lemma ekind_eqb_eq : forall a b, ekind_eqb a b = true -> a = b.
Proof.
  intros [| | x y | s r | | k o | g n] [| | x' y' | s' r' | | k' o' | g' n']; simpl; intro H;
    try discriminate; try reflexivity.
  - destruct x, y, x', y'; simpl in H; try discriminate; reflexivity.
  - bdestr. subst. destruct r, r'; simpl in *; try discriminate; [bdestr; subst|]; reflexivity.
  - bdestr. subst. reflexivity.
  - bdestr. subst. reflexivity.
Qed.

Lemma kind_match_cut : forall a, kind_match a EKCut = true -> a = EKCut.
Proof. intros [| | x y | s r | | k o | g n]; simpl; intro H; try discriminate; reflexivity. Qed.

(* applied and refused are told apart by the kind, so the charge splits into the two. *)
Lemma csum_split : forall L k t W, csum L k t W = asum L k t W + rsum L k t W.
Proof.
  intros L k t W. unfold csum, asum, rsum. induction L as [|e L IH]; simpl; [reflexivity|].
  rewrite IH. unfold applied_e, refused_e.
  destruct (msigner (emsg e) =? k); simpl; [|lia].
  destruct (ekind e); simpl; try lia; destruct (in_win W t (eat e)); simpl; try lia;
    destruct ok; simpl; lia.
Qed.

Definition not_cert (e : LEntry) : Prop := match ekind e with EKCert _ _ => False | _ => True end.

Lemma firsts_app1 : forall L e, firsts (L ++ [e]) = first_step (firsts L) e.
Proof. intros; unfold firsts; rewrite fold_left_app; reflexivity. Qed.

Lemma firsts_nc : forall L e, not_cert e -> firsts (L ++ [e]) = firsts L.
Proof.
  intros L e H. rewrite firsts_app1. unfold first_step. unfold not_cert in H.
  destruct (ekind e); try contradiction; reflexivity.
Qed.

Lemma gsum_app : forall L1 L2 g t W, gsum (L1 ++ L2) g t W = gsum L1 g t W + gsum L2 g t W.
Proof. intros; unfold gsum; induction L1 as [|e L1 IH]; simpl; [reflexivity|]. rewrite IH; lia. Qed.

Lemma census_app : forall L1 L2 g t, census_vals (L1 ++ L2) g t = census_vals L1 g t ++ census_vals L2 g t.
Proof. intros; unfold census_vals; apply flat_map_app. Qed.

(* An accepted attempt (outcome accepted) changes no sum, no cap and no probation. *)
Definition att (kd : EKind) (c : CutMsg) (t : nat) : LEntry := mkEntry (EKAttempt (is_conf kd) true) c t [].

Lemma att_neutral : forall L kd c t k g t0 W,
  asum (L ++ [att kd c t]) k t0 W = asum L k t0 W /\ rsum (L ++ [att kd c t]) k t0 W = rsum L k t0 W /\
  csum (L ++ [att kd c t]) k t0 W = csum L k t0 W /\
  gsum (L ++ [att kd c t]) g t0 W = gsum L g t0 W /\ gsize (L ++ [att kd c t]) g t0 = gsize L g t0 /\
  firsts (L ++ [att kd c t]) = firsts L.
Proof.
  intros. unfold asum, rsum, csum, gsize. rewrite !wsum_app, gsum_app, census_app, firsts_nc by exact I.
  unfold applied_e, refused_e; simpl. rewrite !andb_false_r. simpl. repeat split; try lia.
  - rewrite app_nil_r; reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(* The log: every entry was accepted on what came before it            *)

(* CC 6.1 rule 5 and CC 6.2: a cut or confirm entry follows its accepted attempt and passed the test on
   the log before it; every other entry passed the test on the log before it; an attempt is never
   refused. *)
Definition entry_ok (pre : list LEntry) (e : LEntry) : Prop :=
  match ekind e with
  | EKCut | EKConfirm => exists pre0, pre = pre0 ++ [att (ekind e) (emsg e) (eat e)] /\
                           log_accepts pre0 (eat e) (ekind e) (emsg e) (ereach e) = true
  | EKAttempt _ _ => True
  | _ => log_accepts pre (eat e) (ekind e) (emsg e) (ereach e) = true
  end.

Definition LAcc (L : list LEntry) : Prop := forall pre e post, L = pre ++ e :: post -> entry_ok pre e.

Lemma lacc_nil : LAcc [].
Proof. intros pre e post H. destruct pre; discriminate. Qed.

Lemma lacc_app1 : forall L e, LAcc L -> entry_ok L e -> LAcc (L ++ [e]).
Proof.
  intros L e A E pre e' post H.
  induction post as [|x post' _] using rev_ind.
  - apply app_inj_tail in H as [-> ->]. exact E.
  - rewrite app_comm_cons, app_assoc in H. apply app_inj_tail in H as [H _]. apply (A pre e' post'); auto.
Qed.

Lemma cnt_filter_app1 : forall (f : nat * nat * nat -> bool) L x W t,
  cntw snd W t (filter f (L ++ [x])) = cntw snd W t (filter f L) + (if f x && in_win W t (snd x) then 1 else 0).
Proof.
  intros. rewrite filter_app. unfold cntw. rewrite filter_app, length_app. simpl.
  destruct (f x); simpl; [destruct (in_win W t (snd x)); simpl|]; lia.
Qed.

Definition LInv (F : Fleet) : Prop :=
  (forall e, In e (flog F) -> eat e <= lclock F) /\
  (forall k a, window_weight (flog F) k a <= LOG_LIMIT) /\
  LAcc (flog F) /\
  (forall x, In x (firsts (flog F)) -> snd x <= lclock F) /\
  (forall o t, new_count (flog F) o t <= NEW_PER_HOLDER) /\
  (forall t, new_all (flog F) t <= NEW_ALL).

Lemma ww_app1 : forall L e k a, window_weight (L ++ [e]) k a =
  window_weight L k a + (if window_pred k a e then weight (emsg e) else 0).
Proof. intros; unfold window_weight; rewrite wsum_app; simpl; lia. Qed.

(* A cut entry within its key's budget keeps every 30-day window of the key's cut entries within 100. *)
Lemma ww_push : forall L c t rch k a, (forall e, In e L -> eat e <= t) ->
  budget_ok L t c = true -> window_weight L k a <= LOG_LIMIT ->
  window_weight L k a + (if window_pred k a (mkEntry EKCut c t rch) then weight c else 0) <= LOG_LIMIT.
Proof.
  intros L c t rch k a Ht B W.
  destruct (window_pred k a (mkEntry EKCut c t rch)) eqn:P; [|lia].
  unfold window_pred in P; cbn [ekind emsg eat] in P.
  apply andb_prop in P as [P P4]. apply andb_prop in P as [P P3]. apply andb_prop in P as [_ P2].
  apply Nat.eqb_eq in P2. apply Nat.leb_le in P3. apply Nat.ltb_lt in P4. subst k.
  unfold budget_ok in B. apply andb_prop in B as [B1 _]. apply Nat.leb_le in B1.
  assert (M : window_weight L (msigner c) a <= csum L (msigner c) t W30).
  { unfold window_weight, csum. apply wsum_mono. intros e He Pe. unfold window_pred in Pe.
    apply andb_prop in Pe as [Pe Q4]. apply andb_prop in Pe as [Pe Q3]. apply andb_prop in Pe as [Q1 Q2].
    apply ekind_eqb_eq in Q1. apply Nat.eqb_eq in Q2. apply Nat.leb_le in Q3. apply Nat.ltb_lt in Q4.
    specialize (Ht e He).
    unfold applied_e, in_win. rewrite Q1, Q2, Nat.eqb_refl. simpl.
    apply andb_true_intro; split; [apply Nat.leb_le | apply Nat.ltb_lt]; lia. }
  assert (budget30 L (msigner c) t <= LOG_LIMIT) by (unfold budget30; destruct (on_probation _ _ _); unfold PROB_LIMIT, LOG_LIMIT; lia).
  lia.
Qed.

Lemma linv_init : LInv fleet_init.
Proof.
  split; [|split; [|split; [|split; [|split]]]]; simpl.
  - intros e [].
  - intros k a. unfold window_weight. simpl. unfold LOG_LIMIT; lia.
  - apply lacc_nil.
  - intros x [].
  - intros; unfold new_count, cntw; simpl; unfold NEW_PER_HOLDER; lia.
  - intros; unfold new_all, cntw; simpl; unfold NEW_ALL; lia.
Qed.

Lemma log_step_inv : forall cfgs F t kd c rch, LInv F -> LInv (fstep cfgs F (ELog t kd c rch)).
Proof.
  intros cfgs F t kd c rch [Ht [Hw [Ha [Hf [Hn Hn']]]]].
  set (t' := Nat.max (lclock F) t).
  assert (Ht' : forall e, In e (flog F) -> eat e <= t') by (intros e He; specialize (Ht e He); unfold t'; lia).
  assert (Hf' : forall x, In x (firsts (flog F)) -> snd x <= t') by (intros x Hx; specialize (Hf x Hx); unfold t'; lia).
  (* the generic append of one entry that is not a cut, a confirmation or a certificate *)
  assert (Gen : forall kd', not_cert (mkEntry kd' c t' rch) -> ekind_eqb kd' EKCut = false ->
            (match kd' with EKCut | EKConfirm | EKAttempt _ _ => False | _ => True end) ->
            log_accepts (flog F) t' kd' c rch = true -> LInv (mkFleet (devs F) (flog F ++ [mkEntry kd' c t' rch]) t')).
  { intros kd' Nc Nk Nm A. split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock].
    - intros e He. apply in_app_or in He as [He|[<-|[]]]; [apply Ht'; auto | simpl; lia].
    - intros k a. rewrite ww_app1. unfold window_pred; cbn [ekind]. rewrite Nk. simpl. rewrite Nat.add_0_r. apply Hw.
    - apply lacc_app1; auto. unfold entry_ok; cbn [ekind eat emsg ereach]. destruct kd'; tauto || exact A.
    - rewrite firsts_nc; auto.
    - intros o t0. unfold new_count. rewrite firsts_nc; [apply Hn | auto].
    - intros t0. unfold new_all. rewrite firsts_nc; [apply Hn' | auto]. }
  destruct kd as [| | x y | st res | | k o | g n]; cbn [fstep]; fold t'.
  - (* cut *)
    destruct (log_accepts (flog F) t' EKCut c rch) eqn:A;
      split; [| split; [| split; [| split; [| split]]] | | split; [| split; [| split; [| split]]]]; cbn [flog lclock].
    + intros e He. rewrite <- app_assoc in He. apply in_app_or in He as [He|He]; [apply Ht'; auto|].
      destruct He as [<-|[<-|[]]]; simpl; lia.
    + intros k a. rewrite ww_app1, ww_app1. unfold window_pred at 1; cbn [ekind]. simpl.
      simpl in A. bdestr. pose proof (ww_push (flog F) c t' rch k a Ht' H (Hw k a)). lia.
    + apply lacc_app1; [apply lacc_app1; auto; exact I|]. unfold entry_ok; cbn [ekind eat emsg ereach].
      exists (flog F); split; [reflexivity | exact A].
    + rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. exact Hf'.
    + intros o0 t0. unfold new_count. rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. apply Hn.
    + intros t0. unfold new_all. rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. apply Hn'.
    + intros e He. rewrite app_nil_r in He. apply in_app_or in He as [He|[<-|[]]]; [apply Ht'; auto | simpl; lia].
    + intros k a. rewrite app_nil_r, ww_app1. unfold window_pred at 1; cbn [ekind]. simpl. rewrite Nat.add_0_r. apply Hw.
    + rewrite app_nil_r. apply lacc_app1; auto. exact I.
    + rewrite app_nil_r, firsts_nc by exact I. exact Hf'.
    + intros o0 t0. unfold new_count. rewrite app_nil_r, firsts_nc by exact I. apply Hn.
    + intros t0. unfold new_all. rewrite app_nil_r, firsts_nc by exact I. apply Hn'.
  - (* confirm *)
    destruct (log_accepts (flog F) t' EKConfirm c rch) eqn:A;
      split; [| split; [| split; [| split; [| split]]] | | split; [| split; [| split; [| split]]]]; cbn [flog lclock].
    + intros e He. rewrite <- app_assoc in He. apply in_app_or in He as [He|He]; [apply Ht'; auto|].
      destruct He as [<-|[<-|[]]]; simpl; lia.
    + intros k a. rewrite ww_app1, ww_app1. unfold window_pred; cbn [ekind]. simpl. rewrite !Nat.add_0_r. apply Hw.
    + apply lacc_app1; [apply lacc_app1; auto; exact I|]. unfold entry_ok; cbn [ekind eat emsg ereach].
      exists (flog F); split; [reflexivity | exact A].
    + rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. exact Hf'.
    + intros o0 t0. unfold new_count. rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. apply Hn.
    + intros t0. unfold new_all. rewrite firsts_nc by exact I. rewrite firsts_nc by exact I. apply Hn'.
    + intros e He. rewrite app_nil_r in He. apply in_app_or in He as [He|[<-|[]]]; [apply Ht'; auto | simpl; lia].
    + intros k a. rewrite app_nil_r, ww_app1. unfold window_pred at 1; cbn [ekind]. simpl. rewrite Nat.add_0_r. apply Hw.
    + rewrite app_nil_r. apply lacc_app1; auto. exact I.
    + rewrite app_nil_r, firsts_nc by exact I. exact Hf'.
    + intros o0 t0. unfold new_count. rewrite app_nil_r, firsts_nc by exact I. apply Hn.
    + intros t0. unfold new_all. rewrite app_nil_r, firsts_nc by exact I. apply Hn'.
  - (* an attempt offered from outside is never taken *)
    simpl. split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock]; auto.
  - destruct (log_accepts _ _ _ _ _) eqn:A; [apply Gen; simpl; auto; exact I|].
    split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock]; auto.
  - destruct (log_accepts _ _ _ _ _) eqn:A; [apply Gen; simpl; auto; exact I|].
    split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock]; auto.
  - (* a certificate: the issuance limits *)
    destruct (log_accepts (flog F) t' (EKCert k o) c rch) eqn:A;
      [|split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock]; auto].
    simpl in A. unfold issue_ok in A.
    split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock].
    + intros e He. apply in_app_or in He as [He|[<-|[]]]; [apply Ht'; auto | simpl; lia].
    + intros k0 a. rewrite ww_app1. unfold window_pred; cbn [ekind]. simpl. rewrite Nat.add_0_r. apply Hw.
    + apply lacc_app1; [exact Ha|]. unfold entry_ok; cbn [ekind eat emsg ereach]. simpl. exact A.
    + rewrite firsts_app1. unfold first_step; cbn [ekind eat].
      destruct (existsb _ (firsts (flog F))); [exact Hf'|].
      intros x Hx. apply in_app_or in Hx as [Hx|[<-|[]]]; [apply Hf'; auto | simpl; lia].
    + intros o0 t0. unfold new_count. rewrite firsts_app1. unfold first_step; cbn [ekind eat].
      destruct (existsb _ (firsts (flog F))) eqn:Ex; [apply Hn|]. rewrite orb_false_l in A. bdestr.
      destruct (o =? o0) eqn:Eo.
      * apply Nat.eqb_eq in Eo; subst o0. rewrite filter_app. cbn [filter fst snd]. rewrite Nat.eqb_refl.
        apply (win_push_app _ snd W30 NEW_PER_HOLDER t'); [reflexivity | | exact H | intro t1; apply Hn].
        intros p Hp. apply filter_In in Hp as [Hp _]. apply Hf'; auto.
      * rewrite cnt_filter_app1. simpl. rewrite Eo. simpl. rewrite Nat.add_0_r. apply Hn.
    + intros t0. unfold new_all. rewrite firsts_app1. unfold first_step; cbn [ekind eat].
      destruct (existsb _ (firsts (flog F))) eqn:Ex; [apply Hn'|]. rewrite orb_false_l in A. bdestr.
      apply (win_push_app _ snd W30 NEW_ALL t'); [reflexivity | exact Hf' | exact H0 | exact Hn'].
  - destruct (log_accepts _ _ _ _ _) eqn:A; [apply Gen; simpl; auto; exact I|].
    split; [|split; [|split; [|split; [|split]]]]; cbn [flog lclock]; auto.
Qed.

(* ------------------------------------------------------------------ *)
(* Part 4: the log's count per authority                                *)

(* Part 4 in devices: a key's weight in a window is 100 per broadcast plus 1 per single-device cut. *)
Definition is_bcast_entry (e : LEntry) : bool := match msys (emsg e) with None => true | Some _ => false end.
Definition n_bcast (L : list LEntry) (k a : nat) : nat :=
  length (filter (fun e => window_pred k a e && is_bcast_entry e) L).
Definition n_single (L : list LEntry) (k a : nat) : nat :=
  length (filter (fun e => window_pred k a e && negb (is_bcast_entry e)) L).

Lemma weight_split : forall L k a, window_weight L k a = BCAST_WEIGHT * n_bcast L k a + SINGLE_WEIGHT * n_single L k a.
Proof.
  intros L k a. unfold window_weight, n_bcast, n_single.
  induction L as [|e L IH]; simpl; [unfold BCAST_WEIGHT, SINGLE_WEIGHT; lia|].
  rewrite IH. unfold weight, is_bcast_entry.
  destruct (window_pred k a e); destruct (msys (emsg e)); simpl; unfold BCAST_WEIGHT, SINGLE_WEIGHT; lia.
Qed.

Lemma budget_split : forall L k a, window_weight L k a <= LOG_LIMIT ->
  n_bcast L k a <= 1 /\ n_single L k a <= 100 /\ (n_bcast L k a = 1 -> n_single L k a = 0).
Proof.
  intros L k a H. rewrite weight_split in H. unfold BCAST_WEIGHT, SINGLE_WEIGHT, LOG_LIMIT in H. lia.
Qed.

(* ------------------------------------------------------------------ *)
(* Parts 8 to 10 and the log half of part 12, entry by entry            *)

Lemma budget_att : forall pre0 kd c t k t0,
  budget30 (pre0 ++ [att kd c t]) k t0 = budget30 pre0 k t0 /\
  budget365 (pre0 ++ [att kd c t]) k t0 = budget365 pre0 k t0 /\
  on_probation (pre0 ++ [att kd c t]) k t0 = on_probation pre0 k t0.
Proof.
  intros. destruct (att_neutral pre0 kd c t k 0 t0 W30) as (_ & _ & _ & _ & _ & Fi).
  unfold budget30, budget365, on_probation, first_cert. rewrite Fi. auto.
Qed.

(* Part 9: what is applied fits the key's budget, with its refused attempts counted in the sum; and every
   cut or confirm entry follows the attempt written for it. *)
Lemma part9_entry : forall L pre e post, LAcc L -> L = pre ++ e :: post ->
  (ekind e = EKCut \/ ekind e = EKConfirm) ->
  (exists pre0, pre = pre0 ++ [att (ekind e) (emsg e) (eat e)]) /\
  asum pre (msigner (emsg e)) (eat e) W30 + rsum pre (msigner (emsg e)) (eat e) W30 + weight (emsg e)
    <= budget30 pre (msigner (emsg e)) (eat e) /\
  asum pre (msigner (emsg e)) (eat e) W365 + rsum pre (msigner (emsg e)) (eat e) W365 + weight (emsg e)
    <= budget365 pre (msigner (emsg e)) (eat e).
Proof.
  intros L pre e post A E K. pose proof (A pre e post E) as Ok. unfold entry_ok in Ok.
  assert (B : exists pre0, pre = pre0 ++ [att (ekind e) (emsg e) (eat e)] /\ budget_ok pre0 (eat e) (emsg e) = true).
  { destruct K as [K|K]; rewrite K in Ok |- *; destruct Ok as [pre0 [P Acc]]; exists pre0; split; auto;
      cbn [log_accepts] in Acc; apply andb_prop in Acc as [A1 A2]; auto. }
  destruct B as [pre0 [P Bo]]. split; [exists pre0; exact P|].
  subst pre. set (k := msigner (emsg e)) in *. unfold budget_ok in Bo. fold k in Bo.
  apply andb_prop in Bo as [B1 B2]. apply Nat.leb_le in B1. apply Nat.leb_le in B2.
  destruct (att_neutral pre0 (ekind e) (emsg e) (eat e) k 0 (eat e) W30) as (A1 & R1 & _).
  destruct (att_neutral pre0 (ekind e) (emsg e) (eat e) k 0 (eat e) W365) as (A2 & R2 & _).
  destruct (budget_att pre0 (ekind e) (emsg e) (eat e) k (eat e)) as (U1 & U2 & _).
  rewrite A1, R1, A2, R2, U1, U2. rewrite csum_split in B1, B2. split; lia.
Qed.

(* Part 10, probation: during a key's first 90 days, its budget is a tenth. *)
Lemma part10_entry : forall L pre e post, LAcc L -> L = pre ++ e :: post ->
  (ekind e = EKCut \/ ekind e = EKConfirm) -> on_probation pre (msigner (emsg e)) (eat e) = true ->
  asum pre (msigner (emsg e)) (eat e) W30 + rsum pre (msigner (emsg e)) (eat e) W30 + weight (emsg e) <= PROB_LIMIT /\
  asum pre (msigner (emsg e)) (eat e) W365 + rsum pre (msigner (emsg e)) (eat e) W365 + weight (emsg e) <= PROB_YEAR.
Proof.
  intros L pre e post A E K P. destruct (part9_entry L pre e post A E K) as (_ & B1 & B2).
  unfold budget30, budget365 in B1, B2. rewrite P in B1, B2. split; assumption.
Qed.

Lemma rget_pos : forall r g, 0 < rget r g -> exists p, In p r /\ fst p = g.
Proof.
  induction r as [|[g' n] r IH]; simpl; intros g H; [lia|].
  destruct (g' =? g) eqn:E; [apply Nat.eqb_eq in E; exists (g', n); auto|].
  destruct (IH g H) as [p [Hp Ep]]; exists p; auto.
Qed.

Lemma group_bound : forall L t c rch g, group_ok L t c rch = true -> exempt_key (msigner c) = false ->
  0 < rget rch g -> GROUP_MIN <= gsize L g t ->
  gsum L g t DAY + rget rch g <= gcap L g t CAP_DAY /\ gsum L g t W30 + rget rch g <= gcap L g t CAP_MONTH /\
  gsum L g t W365 + rget rch g <= gcap L g t CAP_YEAR.
Proof.
  intros L t c rch g G X P Sz. unfold group_ok in G. rewrite X in G. simpl in G.
  destruct (rget_pos rch g P) as [p [Hp Ep]]. rewrite forallb_forall in G. specialize (G p Hp).
  cbv zeta in G. rewrite Ep in G. apply orb_prop in G as [G|G]; [apply Nat.ltb_lt in G; lia|]. bdestr. auto.
Qed.

(* Part 8: at each cut or step entry, the reach in each group it reaches, in each window ending at its
   at, it included, stays within the group's cap at that time. *)
Lemma part8_entry : forall L pre e post, LAcc L -> L = pre ++ e :: post -> gcounted e = true ->
  forall g, 0 < rget (ereach e) g -> GROUP_MIN <= gsize pre g (eat e) ->
  gsum pre g (eat e) DAY + rget (ereach e) g <= gcap pre g (eat e) CAP_DAY /\
  gsum pre g (eat e) W30 + rget (ereach e) g <= gcap pre g (eat e) CAP_MONTH /\
  gsum pre g (eat e) W365 + rget (ereach e) g <= gcap pre g (eat e) CAP_YEAR.
Proof.
  intros L pre e post A E Gc g Hg Sz. pose proof (A pre e post E) as Ok. unfold entry_ok in Ok.
  unfold gcounted in Gc.
  destruct (ekind e) eqn:K; try discriminate Gc; apply negb_true_iff in Gc.
  - destruct Ok as [pre0 [P Acc]]. cbn [log_accepts] in Acc. apply andb_prop in Acc as [_ Acc].
    subst pre.
    destruct (att_neutral pre0 EKCut (emsg e) (eat e) 0 g (eat e) DAY) as (_ & _ & _ & G1 & S1 & _).
    destruct (att_neutral pre0 EKCut (emsg e) (eat e) 0 g (eat e) W30) as (_ & _ & _ & G2 & _).
    destruct (att_neutral pre0 EKCut (emsg e) (eat e) 0 g (eat e) W365) as (_ & _ & _ & G3 & _).
    unfold gcap. rewrite S1 in Sz. rewrite G1, G2, G3, S1. apply (group_bound pre0 (eat e) (emsg e)); auto.
  - cbn [log_accepts] in Ok. apply andb_prop in Ok as [_ Ok].
    apply (group_bound pre (eat e) (emsg e)); auto.
Qed.

(* Part 12, the log half: a step comes 30 minutes or more after the step before it, and after a halt
   only with the signer's resume, 30 minutes or more after the halt. *)
Lemma part12_entry : forall L pre e post st res, LAcc L -> L = pre ++ e :: post -> ekind e = EKRoll st res ->
  (st = 2 \/ st = 3) /\
  (exists j, In j pre /\ prev_entry st (emsg e) j = true /\ eat j + HALF_HOUR <= eat e) /\
  (forall h, In h (open_halts (emsg e) pre) -> res = Some (msigner (emsg e)) /\ eat h + HALF_HOUR <= eat e).
Proof.
  intros L pre e post st res A E K. pose proof (A pre e post E) as Ok. unfold entry_ok in Ok. rewrite K in Ok.
  cbn [log_accepts] in Ok. unfold roll_ok in Ok.
  apply andb_prop in Ok as [Ok _]. apply andb_prop in Ok as [Ok Hh]. apply andb_prop in Ok as [Hs Hj].
  split; [apply orb_prop in Hs as [Hs|Hs]; apply Nat.eqb_eq in Hs; auto|].
  split.
  - apply existsb_exists in Hj as [j [Hj Pj]]. apply andb_prop in Pj as [Pj Tj]. apply Nat.leb_le in Tj. eauto.
  - intros h Hh'. rewrite forallb_forall in Hh. specialize (Hh h Hh'). apply andb_prop in Hh as [R T].
    apply Nat.leb_le in T. split; auto. destruct res as [r|]; [apply Nat.eqb_eq in R; subst; reflexivity | discriminate].
Qed.

(* Part 10, issuance: each key has one first certificate. *)
Lemma nodup_snoc : forall (l : list nat) x, NoDup l -> ~ In x l -> NoDup (l ++ [x]).
Proof.
  induction l as [|a l IH]; simpl; intros x N H; [constructor; auto; constructor|].
  inversion N; subst. constructor.
  - rewrite in_app_iff. simpl. intros [H1|[H1|[]]]; [contradiction | subst; apply H; auto].
  - apply IH; auto.
Qed.

Lemma firsts_nodup_gen : forall L acc, NoDup (map (fun x => fst (fst x)) acc) ->
  NoDup (map (fun x => fst (fst x)) (fold_left first_step L acc)).
Proof.
  induction L as [|e L IH]; simpl; intros acc N; auto. apply IH. unfold first_step.
  destruct (ekind e); auto. destruct (existsb _ acc) eqn:Ex; auto.
  rewrite map_app. simpl. apply nodup_snoc; auto. intro Hin. apply in_map_iff in Hin as [y [Ey Hy]].
  assert (existsb (fun x => fst (fst x) =? k) acc = true)
    by (apply existsb_exists; exists y; split; auto; rewrite Ey, Nat.eqb_refl; reflexivity).
  congruence.
Qed.

Lemma firsts_nodup : forall L, NoDup (map (fun x => fst (fst x)) (firsts L)).
Proof. intro L. apply firsts_nodup_gen. constructor. Qed.

Lemma part9_log_first : forall cfgs F t kd c rch, (kd = EKCut \/ kd = EKConfirm) ->
  exists ok rest, flog (fstep cfgs F (ELog t kd c rch)) =
    flog F ++ mkEntry (EKAttempt (is_conf kd) ok) c (Nat.max (lclock F) t) [] :: rest.
Proof. intros cfgs F t kd c rch [->| ->]; cbn [fstep flog]; do 2 eexists; rewrite <- app_assoc; reflexivity. Qed.

(* ------------------------------------------------------------------ *)
(* The fleet                                                            *)

Definition FLink (F : Fleet) : Prop :=
  forall d r, In r (cuts (devs F d)) -> clogged r = true -> in_log (flog F) EKCut (csrc r) = true.

Definition FRoll (cfgs : nat -> Config) (F : Fleet) : Prop :=
  forall d, droll (in_log (flog F)) (cfgs d) (devs F d).

Definition FInv (cfgs : nat -> Config) (F : Fleet) : Prop :=
  LInv F /\ (forall d, Inv (cfgs d) (devs F d)) /\ FLink F /\ FRoll cfgs F.

Lemma in_log_app : forall L l k c, in_log L k c = true -> in_log (L ++ l) k c = true.
Proof. intros L l k c H; unfold in_log in *; rewrite existsb_app, H; reflexivity. Qed.

Lemma in_log_sound : forall L c, in_log L EKCut c = true -> exists e, In e L /\ ekind e = EKCut /\ emsg e = c.
Proof.
  intros L c H. unfold in_log in H. apply existsb_exists in H as [e [He H]]. apply andb_prop in H as [H1 H2].
  apply cutmsg_eqb_eq in H2. apply kind_match_cut in H1. exists e; repeat split; auto.
Qed.

Ltac bpt := apply Nat.leb_le; reflexivity.

Lemma proved_mono : forall L l c, bp (proved (in_log L) c) <= bp (proved (in_log (L ++ l)) c).
Proof.
  intros L l c. unfold proved.
  destruct (in_log L EKCut c) eqn:C1.
  - rewrite (in_log_app _ l _ _ C1).
    destruct (in_log L (EKRoll 3 None) c) eqn:C3; [rewrite (in_log_app _ l _ _ C3); bpt|].
    destruct (in_log L (EKRoll 2 None) c) eqn:C2.
    + rewrite (in_log_app _ l _ _ C2). destruct (in_log (L ++ l) (EKRoll 3 None) c); bpt.
    + destruct (in_log (L ++ l) (EKRoll 3 None) c); [bpt|]. destruct (in_log (L ++ l) (EKRoll 2 None) c); bpt.
  - destruct (in_log (L ++ l) EKCut c); [|bpt].
    destruct (in_log (L ++ l) (EKRoll 3 None) c); [bpt|]. destruct (in_log (L ++ l) (EKRoll 2 None) c); bpt.
Qed.

Lemma staged_mono : forall L l cfg c r, staged_by (in_log L) cfg c r = false -> staged_by (in_log (L ++ l)) cfg c r = false.
Proof.
  intros L l cfg c r H. unfold staged_by in *.
  destruct (negb (is_owner r) && broad (mscope c)); simpl in *; auto.
  apply negb_false_iff in H. apply Nat.ltb_lt in H. apply negb_false_iff. apply Nat.ltb_lt.
  pose proof (proved_mono L l c). lia.
Qed.

Lemma flog_grow : forall cfgs F t kd c rch,
  exists l, flog (fstep cfgs F (ELog t kd c rch)) = flog F ++ l /\ devs (fstep cfgs F (ELog t kd c rch)) = devs F.
Proof.
  intros. destruct kd; cbn [fstep];
    first [ eexists; split; [rewrite <- app_assoc; reflexivity | reflexivity]
          | destruct (log_accepts _ _ _ _ _); cbn [flog devs];
            [eexists; split; reflexivity | exists []; rewrite app_nil_r; split; reflexivity] ].
Qed.

Lemma finv_init : forall cfgs, FInv cfgs fleet_init.
Proof.
  intro cfgs. split; [apply linv_init|]. split; [|split]; simpl.
  - intro d. apply inv_init.
  - intros d r [].
  - intros d r [].
Qed.

Lemma finv_step : forall cfgs F ev, FInv cfgs F -> FInv cfgs (fstep cfgs F ev).
Proof.
  intros cfgs F ev [L [I [K R]]]. destruct ev as [d t m | t kd c rch].
  - split; [|split; [|split]].
    + unfold LInv in *. cbn [fstep flog lclock]. exact L.
    + intro d'. cbn [fstep devs]. destruct (d' =? d) eqn:E; auto.
      apply Nat.eqb_eq in E; subst d'. apply inv_step; auto.
    + intros d' r. cbn [fstep devs flog]. destruct (d' =? d) eqn:E.
      * apply Nat.eqb_eq in E; subst d'.
        apply (dstep_link (cfgs d) (in_log (flog F)) (devs F d) t m (I d)).
        intros r' Hr' Lr'. exact (K d r' Hr' Lr').
      * exact (K d' r).
    + intros d'. cbn [fstep devs flog]. destruct (d' =? d) eqn:E.
      * apply Nat.eqb_eq in E; subst d'. apply dstep_roll; auto.
      * apply R.
  - split; [apply log_step_inv; auto|].
    destruct (flog_grow cfgs F t kd c rch) as [l [El Ed]]. unfold FLink, FRoll. rewrite El, Ed. split; [|split].
    + exact I.
    + intros d r Hr Lr. apply in_log_app. exact (K d r Hr Lr).
    + intros d r Hr. apply staged_mono. apply R; auto.
Qed.

Theorem finv_reach : forall cfgs tr, FInv cfgs (frun cfgs fleet_init tr).
Proof.
  intros cfgs tr. generalize (finv_init cfgs). generalize fleet_init.
  induction tr as [|ev tr IH]; intros F Fi; simpl; auto. apply IH, finv_step; auto.
Qed.

Definition in_win30 (a t : nat) : bool := (a <=? t) && (t <? a + W30).

(* For device d and key k: how many steps of the trace made a wide cut from k lasting on d with the
   device's monotonic clock in the 30-day window starting at a. *)
Fixpoint fcount (cfgs : nat -> Config) (d k a : nat) (F : Fleet) (tr : list Event) : nat :=
  match tr with
  | [] => 0
  | ev :: tr' =>
      (if became_lasting k (devs F d) (devs (fstep cfgs F ev) d) && in_win30 a (clock (devs (fstep cfgs F ev) d))
       then 1 else 0) + fcount cfgs d k a (fstep cfgs F ev) tr'
  end.

Lemma fstep_dev : forall cfgs F ev d, devs (fstep cfgs F ev) d = devs F d \/
  exists t m, devs (fstep cfgs F ev) d = dstep (cfgs d) (in_log (flog F)) (devs F d) t m.
Proof.
  intros cfgs F [d' t m | t kd c rch] d.
  - cbn [fstep devs]. destruct (d =? d') eqn:E; [apply Nat.eqb_eq in E; subst; right; eauto | left; auto].
  - left. destruct (flog_grow cfgs F t kd c rch) as [l [_ Ed]]. rewrite Ed. reflexivity.
Qed.

Lemma fcount_bound : forall cfgs d k a tr F, FInv cfgs F ->
  cnt_win k a (lrec (devs F d)) + fcount cfgs d k a F tr <= cnt_win k a (lrec (devs (frun cfgs F tr) d)).
Proof.
  intros cfgs d k a tr; induction tr as [|ev tr IH]; intros F Fi; cbn [fcount frun]; [lia|].
  specialize (IH (fstep cfgs F ev) (finv_step cfgs F ev Fi)).
  assert (S : (if became_lasting k (devs F d) (devs (fstep cfgs F ev) d) && in_win30 a (clock (devs (fstep cfgs F ev) d))
               then 1 else 0) + cnt_win k a (lrec (devs F d)) <= cnt_win k a (lrec (devs (fstep cfgs F ev) d))).
  { destruct (fstep_dev cfgs F ev d) as [E | [t [m E]]]; rewrite E.
    - rewrite became_refl; simpl; lia.
    - destruct Fi as [_ [I _]].
      destruct (dstep_lrec (cfgs d) (in_log (flog F)) (devs F d) t m (I d)) as (_ & El & Eb).
      destruct (became_lasting k _ _) eqn:B.
      + rewrite (Eb k B), cnt_win_cons_same. unfold in_win30. destruct (_ && _); simpl; lia.
      + simpl. destruct El as [El | [k' El]]; rewrite El; [lia | apply cnt_win_cons_le]. }
  lia.
Qed.

Theorem part3_lasting_per_30_days : forall cfgs tr d k a, fcount cfgs d k a fleet_init tr <= MAX_LASTING_30.
Proof.
  intros cfgs tr d k a. pose proof (fcount_bound cfgs d k a tr fleet_init (finv_init cfgs)) as H.
  destruct (finv_reach cfgs tr) as [_ [I _]]. pose proof (inv_lrec_win _ _ (I d) k a) as W.
  assert (cnt_win k a (lrec (devs fleet_init d)) = 0) by reflexivity. lia.
Qed.

Lemma part7_dstep : forall cfg o s t c, role cfg s (msigner c) = ROwner ->
  cuts (dstep cfg o s t (MCut c)) = cuts (dstep cfg o (clear_caps s) t (MCut c)).
Proof.
  intros cfg o s t c Hr. unfold dstep.
  change (set_clock (clear_caps s) (Nat.max (clock (clear_caps s)) t))
    with (clear_caps (set_clock s (Nat.max (clock s) t))).
  apply part7_owner_cut. exact Hr.
Qed.

Lemma part7_dstep_self : forall cfg o s t x b,
  cuts (dstep cfg o s t (MSelf x b)) = cuts (dstep cfg o (clear_caps s) t (MSelf x b)).
Proof.
  intros cfg o s t x b. unfold dstep.
  change (set_clock (clear_caps s) (Nat.max (clock (clear_caps s)) t))
    with (clear_caps (set_clock s (Nat.max (clock s) t))).
  apply part7_self.
Qed.

(* ------------------------------------------------------------------ *)
(* Protocol 3: parts 16, 17 and 19 to 23, and the lift of a safety cut *)

(* Each of these parts is proved on its own small model, written from the rules it names. In every model
   the attacker chooses every event, in any order, at any time, with any content. *)

(* Counting with a filter. *)
Lemma cntw_filter_eq : forall A (p : A -> bool) (tm : A -> nat) W t L,
  cntw tm W t (filter p L) = length (filter (fun x => p x && in_win W t (tm x)) L).
Proof.
  intros A p tm W t L; unfold cntw; induction L as [|a L IH]; [reflexivity|].
  simpl. destruct (p a); simpl; [destruct (in_win W t (tm a)); simpl; rewrite IH; reflexivity | exact IH].
Qed.

Lemma cntw_app2 : forall A (tm : A -> nat) W t L1 L2, cntw tm W t (L1 ++ L2) = cntw tm W t L1 + cntw tm W t L2.
Proof. intros; unfold cntw; rewrite filter_app, length_app; reflexivity. Qed.

Lemma length_filter_map : forall A B (f : B -> bool) (g : A -> B) L,
  length (filter f (map g L)) = length (filter (fun x => f (g x)) L).
Proof. intros A B f g L; induction L as [|a L IH]; simpl; [reflexivity|]. destruct (f (g a)); simpl; lia. Qed.

Lemma length_filter_filter_le : forall A (f g : A -> bool) L, length (filter f (filter g L)) <= length (filter f L).
Proof.
  intros A f g L; induction L as [|a L IH]; simpl; [lia|].
  destruct (g a); simpl; destruct (f a); simpl; lia.
Qed.

Lemma cntw_cons_ge : forall A (tm : A -> nat) W t x L, cntw tm W t L <= cntw tm W t (x :: L).
Proof. intros; rewrite cntw_cons; lia. Qed.

(* Pushing an item that a filter keeps, stamped t, onto a list whose items are no later than t. *)
Lemma win_push_filter : forall A (p : A -> bool) (tm : A -> nat) W C t x L,
  tm x = t -> (forall q, In q L -> tm q <= t) -> cntw tm W t (filter p L) < C ->
  (forall t', cntw tm W t' (filter p L) <= C) -> forall t', cntw tm W t' (filter p (x :: L)) <= C.
Proof.
  intros A p tm W C t x L Hx Ht Hc Hw t'. cbn [filter]. destruct (p x); [|apply Hw].
  apply (win_push_gen A tm W C t x (filter p L)); auto.
  intros q Hq. apply filter_In in Hq. apply Ht, Hq.
Qed.

(* ---- Part 16: a fresh, witnessed proof, checked by the device itself ---- *)
(* API 7.4 rules 10.2, 10.6 and 14; Warden 5 rule 12, 6.2 rule 5, 6.3 rule 2. The host passes any head
   with any proof: a head is dated, lists the entries it holds (false, x for the cut entry of cut x;
   true, x for its lift entry) and carries witness signatures. The device counts a head only with a
   quorum of its own pinned witness keys, and only when it is at most an hour older than the device's
   trusted time (its floor, raised to the newest head it accepts, grown by its monotonic clock). A wide
   cut with no such proof is provisional and lapses after 24 hours; a Lift with no such proof waits; a
   held Lift acts an hour after it was held. Every Lift here is beyond the owner's own, so carries
   liftLog. *)
Record WHead : Type := mkWHead { wat : nat; wents : list (bool * nat); wsigs : list nat }.

Definition went_eqb (a b : bool * nat) : bool := Bool.eqb (fst a) (fst b) && (snd a =? snd b).
Definition wholds (e : bool * nat) (h : WHead) : bool := existsb (went_eqb e) (wents h).

(* The witness keys the device pinned, and the quorum. *)
Record WCfg : Type := mkWCfg { wpins : list nat; wquorum : nat }.

Definition wsigned (c : WCfg) (h : WHead) : nat :=
  length (filter (fun w => existsb (Nat.eqb w) (wsigs h)) (nodup Nat.eq_dec (wpins c))).
Definition wqok (c : WCfg) (h : WHead) : bool := wquorum c <=? wsigned c h.
(* A proof of entry e under head h, judged at trusted time f. *)
Definition wvalid (c : WCfg) (h : WHead) (e : bool * nat) (f : nat) : bool :=
  wqok c h && wholds e h && (wat h <=? f) && (f - wat h <=? HOUR).

Inductive WCut : Type :=
| WNone
| WProv (heard : nat)
| WLast (h : WHead) (f : nat)                       (* lasting, under head h taken at trusted time f *)
| WLifted (h : WHead) (f : nat) (held at_ : nat)    (* lifted at at_, its Lift held at held under h, f *)
| WLapsed.

Record WS : Type := mkWS {
  wclock : nat; wfloor : nat; wcut : nat -> WCut; wheld : nat -> option (WHead * nat * nat) }.

Inductive WEv : Type :=
| WECut (x : nat) (h : WHead) (t : nat)
| WELift (x : nat) (h : WHead) (t : nat)
| WESee (h : WHead) (t : nat)
| WEApply (x : nat) (t : nat)
| WELapse (x : nat) (t : nat).

Definition wupd {A : Type} (f : nat -> A) (x : nat) (v : A) : nat -> A := fun y => if y =? x then v else f y.
Definition wraise (c : WCfg) (fl : nat) (h : WHead) : nat := if wqok c h then Nat.max fl (wat h) else fl.
Definition wstanding (k : WCut) : bool := match k with WProv _ | WLast _ _ => true | _ => false end.

Definition wstep (c : WCfg) (s : WS) (ev : WEv) : WS :=
  let t := match ev with WECut _ _ t | WELift _ _ t | WESee _ t | WEApply _ t | WELapse _ t => t end in
  let now := Nat.max (wclock s) t in
  let fl := wfloor s + (now - wclock s) in
  match ev with
  | WECut x h _ =>
      let f := wraise c fl h in
      let k := match wcut s x with
               | WNone | WProv _ => if wvalid c h (false, x) f then WLast h f
                                    else match wcut s x with WNone => WProv now | k0 => k0 end
               | k0 => k0 end in
      mkWS now f (wupd (wcut s) x k) (wheld s)
  | WELift x h _ =>
      let f := wraise c fl h in
      if wstanding (wcut s x) && (match wheld s x with None => true | Some _ => false end)
         && wvalid c h (true, x) f
      then mkWS now f (wcut s) (wupd (wheld s) x (Some (h, f, now)))
      else mkWS now f (wcut s) (wheld s)
  | WESee h _ => mkWS now (wraise c fl h) (wcut s) (wheld s)
  | WEApply x _ =>
      match wheld s x with
      | Some (h, f, t0) =>
          if wstanding (wcut s x) && (t0 + HOUR <=? now)
          then mkWS now fl (wupd (wcut s) x (WLifted h f t0 now)) (wheld s)
          else mkWS now fl (wcut s) (wheld s)
      | None => mkWS now fl (wcut s) (wheld s)
      end
  | WELapse x _ =>
      match wcut s x with
      | WProv hd => if hd + DAY <=? now then mkWS now fl (wupd (wcut s) x WLapsed) (wheld s)
                    else mkWS now fl (wcut s) (wheld s)
      | _ => mkWS now fl (wcut s) (wheld s)
      end
  end.

Definition winit : WS := mkWS 0 0 (fun _ => WNone) (fun _ => None).
Definition wrun (c : WCfg) (tr : list WEv) : WS := fold_left (wstep c) tr winit.

Definition WP (c : WCfg) (x : nat) (k : WCut) : Prop :=
  match k with
  | WLast h f => wvalid c h (false, x) f = true
  | WLifted h f t0 tl => wvalid c h (true, x) f = true /\ t0 + HOUR <= tl
  | _ => True
  end.
Definition HP (c : WCfg) (x : nat) (hd : option (WHead * nat * nat)) : Prop :=
  match hd with Some (h, f, _) => wvalid c h (true, x) f = true | None => True end.
Definition WInv (c : WCfg) (s : WS) : Prop := forall x, WP c x (wcut s x) /\ HP c x (wheld s x).

Lemma winv_step : forall c s ev, WInv c s -> WInv c (wstep c s ev).
Proof.
  intros c s ev Hi y. pose proof (Hi y) as [Iw Ih].
  destruct ev as [x h t | x h t | h t | x t | x t]; unfold wstep.
  - cbn [wcut wheld]. unfold wupd. destruct (Nat.eqb_spec y x) as [->|_]; [|split; assumption].
    split; [|exact Ih]. revert Iw. destruct (wcut s x) eqn:K; intro Iw; try exact Iw;
      destruct (wvalid c h (false, x) _) eqn:V; simpl; auto.
  - destruct (_ && _ && _) eqn:B; cbn [wcut wheld]; [|split; assumption].
    unfold wupd. destruct (Nat.eqb_spec y x) as [->|_]; [|split; assumption].
    split; [exact Iw|]. simpl. apply andb_prop in B as [_ V]. exact V.
  - cbn [wcut wheld]. split; assumption.
  - destruct (wheld s x) as [[[h f] t0]|] eqn:Hh; [|cbn [wcut wheld]; split; assumption].
    destruct (wstanding (wcut s x) && (t0 + HOUR <=? _)) eqn:B; cbn [wcut wheld]; [|split; assumption].
    unfold wupd. destruct (Nat.eqb_spec y x) as [->|_]; [|split; assumption].
    split; [|exact Ih]. simpl. rewrite Hh in Ih. simpl in Ih. apply andb_prop in B as [_ B]. apply Nat.leb_le in B.
    split; [exact Ih | lia].
  - destruct (wcut s x) eqn:K; cbn [wcut wheld]; try (split; assumption).
    destruct (heard + DAY <=? _); cbn [wcut wheld]; [|split; assumption].
    unfold wupd. destruct (Nat.eqb_spec y x) as [->|_]; [|split; assumption]. split; [simpl; trivial | exact Ih].
Qed.

Lemma winv_run : forall c tr, WInv c (wrun c tr).
Proof.
  intros c tr. unfold wrun. assert (I0 : WInv c winit) by (intro x; split; simpl; trivial).
  revert I0. generalize winit. induction tr as [|e tr IH]; simpl; intros s Hs; auto. apply IH, winv_step, Hs.
Qed.

Lemma wvalid_spec : forall c h e f, wvalid c h e f = true ->
  wquorum c <= wsigned c h /\ wholds e h = true /\ wat h <= f /\ f - wat h <= HOUR.
Proof. intros c h e f V. unfold wvalid, wqok in V. bdestr. auto. Qed.

(* Part 16. *)
Theorem part16 : forall (c : WCfg) (tr : list WEv), let s := wrun c tr in
  (forall x h f, wcut s x = WLast h f ->
     wquorum c <= wsigned c h /\ wholds (false, x) h = true /\ wat h <= f /\ f - wat h <= HOUR) /\
  (forall x h f t0 tl, wcut s x = WLifted h f t0 tl ->
     (wquorum c <= wsigned c h /\ wholds (true, x) h = true /\ wat h <= f /\ f - wat h <= HOUR) /\ t0 + HOUR <= tl) /\
  (forall x h t, wcut s x = WNone -> wcut (wstep c s (WECut x h t)) x <> WNone).
Proof.
  intros c tr s. pose proof (winv_run c tr) as Hi. fold s in Hi.
  split; [|split].
  - intros x h f K. pose proof (proj1 (Hi x)) as W. rewrite K in W. apply wvalid_spec, W.
  - intros x h f t0 tl K. pose proof (proj1 (Hi x)) as W. rewrite K in W. destruct W as [V W].
    split; [apply wvalid_spec; exact V | exact W].
  - intros x h t K. unfold wstep. cbn [wcut]. unfold wupd. rewrite Nat.eqb_refl, K.
    destruct (wvalid c h (false, x) _); discriminate.
Qed.

(* ---- Part 17: counted means obeyed ---- *)
(* On the device (API 7.4 rule 9.9; Warden 6.2 rule 10): a counted cut lasts only with the inclusion of
   the device's own ID under the cut's reachRoot. The inclusion check is taken as membership in the set
   of devices the root commits to (the registry as a set of signed facts). *)
Inductive ODev : Type := mkObey (n : nat) (reach : list nat) (lasting : bool).
Definition odstep (d : nat) (L : list ODev) (ev : nat * list nat) : list ODev :=
  mkObey (fst ev) (snd ev) (existsb (Nat.eqb d) (snd ev)) :: L.
Definition odrun (d : nat) (tr : list (nat * list nat)) : list ODev := fold_left (odstep d) tr [].

Lemma part17_device : forall d tr n R, In (mkObey n R true) (odrun d tr) -> In d R.
Proof.
  intros d tr. unfold odrun. assert (I : forall n R, In (mkObey n R true) ([] : list ODev) -> In d R) by (intros; contradiction).
  revert I. generalize ([] : list ODev). induction tr as [|e tr IH]; simpl; intros L I; [exact I|].
  apply IH. intros n R [H | H]; [|apply (I n R H)]. injection H as E1 E2 E3. subst R.
  apply existsb_exists in E3 as [y [Hy E]]. apply Nat.eqb_eq in E. subst; exact Hy.
Qed.

(* On the log (CC 4.6 rule 10, 6.2 rule 11): devices join and leave a group by member entries they sign
   themselves; any Command Center writes cut entries with any reach and any census claim. The witnesses
   take a member entry only under the device's own key, and a cut entry only if every device it reaches
   is a member by the member entries, and the reach of all cut entries of the group, from every Command
   Center, with this one, stays within the group's cap of the size the member entries give. The log is
   newest first; each entry is stamped with the log's clock. *)
Inductive REnt : Type :=
| RMember (dev g : nat) (join : bool) (signer : nat) (t : nat)
| RCutE (cc g : nat) (reach : list nat) (claim : nat) (t : nat).

Fixpoint rmem (g d : nat) (L : list REnt) : bool :=
  match L with
  | [] => false
  | RMember d' g' j _ _ :: L' => if (d' =? d) && (g' =? g) then j else rmem g d L'
  | _ :: L' => rmem g d L'
  end.
Definition rdevs (L : list REnt) : list nat :=
  nodup Nat.eq_dec (flat_map (fun e => match e with RMember d _ _ _ _ => [d] | _ => [] end) L).
Definition rsize (g : nat) (L : list REnt) : nat := length (filter (fun d => rmem g d L) (rdevs L)).
Definition rreach (g W t : nat) (L : list REnt) : nat :=
  fold_right (fun e acc => match e with
    | RCutE _ g' R _ te => (if (g' =? g) && in_win W t te then length R else 0) + acc
    | _ => acc end) 0 L.
Definition rcap (n pct : nat) : nat := n * pct / 100.

Definition raccept (devkey : nat -> nat) (L : list REnt) (e : REnt) : bool :=
  match e with
  | RMember d _ _ k _ => k =? devkey d
  | RCutE _ g R _ t =>
      forallb (fun d => rmem g d L) R &&
      (negb (GROUP_MIN <=? rsize g L) ||
       ((rreach g DAY t L + length R <=? rcap (rsize g L) CAP_DAY) &&
        (rreach g W30 t L + length R <=? rcap (rsize g L) CAP_MONTH) &&
        (rreach g W365 t L + length R <=? rcap (rsize g L) CAP_YEAR)))
  end.

Definition rstamp (e : REnt) (t : nat) : REnt :=
  match e with RMember d g j k _ => RMember d g j k t | RCutE c g R n _ => RCutE c g R n t end.
Definition rtime (e : REnt) : nat := match e with RMember _ _ _ _ t | RCutE _ _ _ _ t => t end.
Definition rlstep (devkey : nat -> nat) (s : list REnt * nat) (e : REnt) : list REnt * nat :=
  let now := Nat.max (snd s) (rtime e) in
  let e' := rstamp e now in
  if raccept devkey (fst s) e' then (e' :: fst s, now) else (fst s, now).
Definition rlog (devkey : nat -> nat) (reqs : list REnt) : list REnt := fst (fold_left (rlstep devkey) reqs ([], 0)).

(* Every entry of a log built newest first was accepted against the entries before it. *)
Definition NAcc {E : Type} (ok : list E -> E -> bool) (L : list E) : Prop :=
  forall newer e older, L = newer ++ e :: older -> ok older e = true.

Lemma nacc_nil : forall E (ok : list E -> E -> bool), NAcc ok [].
Proof. intros E ok newer e older H. destruct newer; discriminate. Qed.

Lemma nacc_cons : forall E (ok : list E -> E -> bool) L e, NAcc ok L -> ok L e = true -> NAcc ok (e :: L).
Proof.
  intros E ok L e A O newer e' older H. destruct newer as [|x newer'].
  - simpl in H. inversion H; subst. exact O.
  - simpl in H. inversion H; subst. apply (A newer'); reflexivity.
Qed.

Lemma rlog_acc : forall devkey reqs, NAcc (raccept devkey) (rlog devkey reqs).
Proof.
  intros devkey reqs. unfold rlog.
  assert (A : NAcc (raccept devkey) (fst (([] : list REnt), 0))) by apply nacc_nil.
  revert A. generalize (([] : list REnt), 0). induction reqs as [|e reqs IH]; simpl; intros s A; [exact A|].
  apply IH. unfold rlstep. destruct (raccept devkey (fst s) _) eqn:O; simpl; [apply nacc_cons|]; auto.
Qed.

(* Part 17, on the log. *)
Theorem part17_log : forall (devkey : nat -> nat) (reqs : list REnt), let L := rlog devkey reqs in
  forall newer e older, L = newer ++ e :: older ->
  (forall d g j k t, e = RMember d g j k t -> k = devkey d) /\
  (forall cc g R claim t, e = RCutE cc g R claim t ->
     (forall d, In d R -> rmem g d older = true) /\
     (GROUP_MIN <= rsize g older ->
        rreach g DAY t older + length R <= rcap (rsize g older) CAP_DAY /\
        rreach g W30 t older + length R <= rcap (rsize g older) CAP_MONTH /\
        rreach g W365 t older + length R <= rcap (rsize g older) CAP_YEAR)).
Proof.
  intros devkey reqs L newer e older H. pose proof (rlog_acc devkey reqs newer e older H) as O.
  split.
  - intros d g j k t ->. simpl in O. apply Nat.eqb_eq, O.
  - intros cc g R claim t ->. cbn [raccept] in O. apply andb_prop in O as [Hm Hc]. split.
    + intros d Hd. rewrite forallb_forall in Hm. apply Hm, Hd.
    + intro Hg. apply orb_true_iff in Hc. destruct Hc as [N | B].
      * apply negb_true_iff, Nat.leb_gt in N. lia.
      * apply andb_prop in B as [B B3]. apply andb_prop in B as [B1 B2]. apply Nat.leb_le in B1, B2, B3. auto.
Qed.

(* ---- Part 19: people signed this action ---- *)
(* CC 6.4 rule 5, 6.2 rule 10; API 7.4 rules 3.5 and 13; Warden 6.3 rule 5. An approval is a WebAuthn
   assertion, taken as an abstract signature over its challenge (av: credential, challenge, signature).
   The passkey entries in the log bind a credential to an account. The device (or its Warden) applies a
   Lift, restore, extension or policy only when it has as many approvals as its places, each over the
   digest of the exact canonical action, from a credential with a passkey entry for its account, no
   account twice and none the proposer's. *)
Inductive AKind : Type := ALift | ARestore | AExtend | APolicy.
Record Approval : Type := mkAppr { acred : nat; aacct : nat; achal : nat; asig : nat }.
Record ACfg : Type := mkACfg {
  adigest : nat -> nat;                 (* digest of the canonical action *)
  averify : nat -> nat -> nat -> bool;  (* the assertion check: credential, challenge, signature *)
  aplaces : AKind -> nat }.             (* places of the who-may-lift table *)

Fixpoint nodupb (l : list nat) : bool :=
  match l with [] => true | x :: l' => negb (existsb (Nat.eqb x) l') && nodupb l' end.

Lemma nodupb_spec : forall l, nodupb l = true -> NoDup l.
Proof.
  induction l as [|x l IH]; simpl; intro H; [constructor|]. bdestr. constructor; auto.
  intro Hin. assert (existsb (Nat.eqb x) l = true) by (apply existsb_exists; exists x; split; auto; apply Nat.eqb_refl).
  congruence.
Qed.

Definition aone (c : ACfg) (keys : list (nat * nat)) (act : nat) (a : Approval) : bool :=
  (achal a =? adigest c act) && averify c (acred a) (achal a) (asig a) &&
  existsb (fun p => (fst p =? acred a) && (snd p =? aacct a)) keys.
Definition aok (c : ACfg) (keys : list (nat * nat)) (k : AKind) (act proposer : nat) (aps : list Approval) : bool :=
  (aplaces c k <=? length aps) && forallb (aone c keys act) aps && nodupb (map aacct aps)
  && negb (existsb (Nat.eqb proposer) (map aacct aps)).

Record AS : Type := mkAS { akeys : list (nat * nat); aapplied : list (AKind * nat * nat * list Approval) }.
Inductive AEv : Type :=
| APasskey (cred acct : nat)
| AApply (k : AKind) (act proposer : nat) (aps : list Approval).
Definition astep (c : ACfg) (s : AS) (ev : AEv) : AS :=
  match ev with
  | APasskey cr ac => mkAS ((cr, ac) :: akeys s) (aapplied s)
  | AApply k act p aps => if aok c (akeys s) k act p aps then mkAS (akeys s) ((k, act, p, aps) :: aapplied s) else s
  end.
Definition arun (c : ACfg) (tr : list AEv) : AS := fold_left (astep c) tr (mkAS [] []).

Definition AGood (c : ACfg) (keys : list (nat * nat)) (k : AKind) (act p : nat) (aps : list Approval) : Prop :=
  aplaces c k <= length aps /\
  (forall a, In a aps -> achal a = adigest c act /\ averify c (acred a) (achal a) (asig a) = true /\
                         In (acred a, aacct a) keys) /\
  NoDup (map aacct aps) /\ ~ In p (map aacct aps).

Lemma agood_grow : forall c keys x k act p aps, AGood c keys k act p aps -> AGood c (x :: keys) k act p aps.
Proof.
  intros c keys x k act p aps (G1 & G2 & G3 & G4). split; [exact G1|]. split; [|split; assumption].
  intros ap Hap. destruct (G2 ap Hap) as (A1 & A2 & A3). split; [exact A1|]. split; [exact A2|]. right; exact A3.
Qed.

Lemma aok_good : forall c keys k act p aps, aok c keys k act p aps = true -> AGood c keys k act p aps.
Proof.
  intros c keys k act p aps O. unfold aok in O.
  apply andb_prop in O as [O Np]. apply andb_prop in O as [O Nd]. apply andb_prop in O as [Pl Al].
  apply Nat.leb_le in Pl. split; [exact Pl|]. split; [|split].
  - intros a Ha. rewrite forallb_forall in Al. specialize (Al a Ha). unfold aone in Al.
    apply andb_prop in Al as [Al Ek]. apply andb_prop in Al as [Ec Ev]. apply Nat.eqb_eq in Ec.
    split; [exact Ec|]. split; [exact Ev|]. apply existsb_exists in Ek. destruct Ek as [[x y] [Hxy E]]. simpl in E.
    apply andb_prop in E as [E1 E2]. apply Nat.eqb_eq in E1, E2. subst; exact Hxy.
  - apply nodupb_spec; auto.
  - intro Hin. apply negb_true_iff in Np.
    assert (existsb (Nat.eqb p) (map aacct aps) = true) by (apply existsb_exists; exists p; split; auto; apply Nat.eqb_refl).
    congruence.
Qed.

(* Part 19. *)
Theorem part19 : forall (c : ACfg) (tr : list AEv), let s := arun c tr in
  forall k act p aps, In (k, act, p, aps) (aapplied s) -> AGood c (akeys s) k act p aps.
Proof.
  intros c tr. unfold arun.
  assert (I : forall k act p aps, In (k, act, p, aps) (aapplied (mkAS [] [])) -> AGood c (akeys (mkAS [] [])) k act p aps)
    by (intros; contradiction).
  revert I. generalize (mkAS [] []). induction tr as [|e tr IH]; simpl; intros s I; [exact I|].
  apply IH. destruct e as [cr ac | k0 act0 p0 aps0]; simpl.
  - intros k act p aps H. apply agood_grow, I, H.
  - destruct (aok c (akeys s) k0 act0 p0 aps0) eqn:O; simpl; [|exact I].
    intros k act p aps [H | H]; [inversion H; subst; apply aok_good, O | apply I, H].
Qed.

(* ---- Part 20: asked few times ---- *)
(* CC 6.4 rules 3 and 6, 6.2 rule 10. A request (an ask) names its requester, the approver asked and the
   subject; a refusal names the requester refused. The witnesses take an ask only if the approver has
   had fewer than 3 asks about the subject and fewer than 10 asks in the 24 hours ending at it, the
   requester has had fewer than 10 refusals in the 30 days ending at it, and the requester is not the
   approver. The log is newest first, stamped with its clock. *)
Inductive QEnt : Type := QAsk (r a s t : nat) | QRef (r t : nat).
Definition qtime (e : QEnt) : nat := match e with QAsk _ _ _ t | QRef _ t => t end.
Definition qstamp (e : QEnt) (t : nat) : QEnt := match e with QAsk r a s _ => QAsk r a s t | QRef r _ => QRef r t end.
Definition asks_of (a : nat) (L : list QEnt) : list QEnt :=
  filter (fun e => match e with QAsk _ a' _ _ => a' =? a | _ => false end) L.
Definition asks_about (a s : nat) (L : list QEnt) : list QEnt :=
  filter (fun e => match e with QAsk _ a' s' _ => (a' =? a) && (s' =? s) | _ => false end) L.
Definition refs_of (r : nat) (L : list QEnt) : list QEnt :=
  filter (fun e => match e with QRef r' _ => r' =? r | _ => false end) L.
Definition SUBJECT_ASKS : nat := 3.
Definition DAY_ASKS : nat := 10.
Definition REFUSALS_30 : nat := 10.

Definition qaccept (L : list QEnt) (e : QEnt) : bool :=
  match e with
  | QAsk r a s t => (length (asks_about a s L) <? SUBJECT_ASKS) && (cntw qtime DAY t (asks_of a L) <? DAY_ASKS)
                    && (cntw qtime W30 t (refs_of r L) <? REFUSALS_30) && negb (r =? a)
  | QRef _ _ => true
  end.
Definition qstep (s : list QEnt * nat) (e : QEnt) : list QEnt * nat :=
  let now := Nat.max (snd s) (qtime e) in
  let e' := qstamp e now in
  if qaccept (fst s) e' then (e' :: fst s, now) else (fst s, now).
Definition qlog (reqs : list QEnt) : list QEnt := fst (fold_left qstep reqs ([], 0)).

Definition QInv (s : list QEnt * nat) : Prop :=
  NAcc qaccept (fst s) /\ (forall e, In e (fst s) -> qtime e <= snd s) /\
  (forall a sb, length (asks_about a sb (fst s)) <= SUBJECT_ASKS) /\
  (forall a t, cntw qtime DAY t (asks_of a (fst s)) <= DAY_ASKS).

Lemma qinv_step : forall s e, QInv s -> QInv (qstep s e).
Proof.
  intros [L c] e (A & T & S & D). unfold qstep. cbn [fst snd] in *.
  set (now := Nat.max c (qtime e)).
  assert (Hn : c <= now) by (unfold now; lia).
  assert (Tm : forall q, In q L -> qtime q <= now) by (intros q Hq; specialize (T q Hq); lia).
  destruct (qaccept L (qstamp e now)) eqn:O; unfold QInv; cbn [fst snd].
  - split; [apply nacc_cons; auto|]. split; [|split].
    + intros x [<- | Hx]; [destruct e; simpl; lia | apply Tm, Hx].
    + intros a sb. unfold asks_about in *. destruct e as [r a' s' t | r t]; cbn [qstamp filter]; [|apply S].
      destruct ((a' =? a) && (s' =? sb)) eqn:E; [|apply S].
      cbn [qaccept] in O. apply andb_prop in O as [O _]. apply andb_prop in O as [O _]. apply andb_prop in O as [O _].
      apply Nat.ltb_lt in O. unfold asks_about in O. apply andb_prop in E as [E1 E2]. apply Nat.eqb_eq in E1, E2. subst a' s'.
      cbn [length]. unfold SUBJECT_ASKS in *. lia.
    + intros a t'. unfold asks_of in *. destruct e as [r a' s' t | r t]; cbn [qstamp]; [|cbn [filter]; apply D].
      destruct (a' =? a) eqn:E.
      * apply Nat.eqb_eq in E; subst a'.
        cbn [qaccept] in O. apply andb_prop in O as [O _]. apply andb_prop in O as [O _]. apply andb_prop in O as [_ O].
        apply Nat.ltb_lt in O. unfold asks_of in O.
        apply (win_push_filter QEnt (fun e => match e with QAsk _ a'' _ _ => a'' =? a | _ => false end)
                 qtime DAY DAY_ASKS now (QAsk r a s' now) L); auto.
      * cbn [filter]. rewrite E. apply D.
  - split; [auto|]. split; [|split; auto]. intros x Hx. apply Tm, Hx.
Qed.

(* Part 20 (the probabilistic corollary is proved in Lean only). *)
Theorem part20 : forall reqs, let L := qlog reqs in
  (forall a sb, length (asks_about a sb L) <= SUBJECT_ASKS) /\
  (forall a t, cntw qtime DAY t (asks_of a L) <= DAY_ASKS) /\
  (forall newer r a sb t older, L = newer ++ QAsk r a sb t :: older ->
     cntw qtime W30 t (refs_of r older) < REFUSALS_30 /\ r <> a).
Proof.
  intros reqs L.
  assert (I : QInv (fold_left qstep reqs ([], 0))).
  { assert (I0 : QInv (([] : list QEnt), 0)).
    { split; [apply nacc_nil|]. split; [intros; contradiction|]. split; intros; simpl; unfold cntw; simpl; unfold SUBJECT_ASKS, DAY_ASKS; lia. }
    revert I0. generalize (([] : list QEnt), 0). induction reqs as [|e reqs IH]; simpl; intros s I; auto. apply IH, qinv_step, I. }
  destruct I as (A & _ & S & D). fold (qlog reqs) in A, S, D. fold L in A, S, D.
  split; [exact S|]. split; [exact D|].
  intros newer r a sb t older H. specialize (A newer _ older H). cbn [qaccept] in A.
  apply andb_prop in A as [A Hra]. apply andb_prop in A as [A Href]. apply Nat.ltb_lt in Href.
  split; [exact Href|]. intro E; subst a. rewrite Nat.eqb_refl in Hra. discriminate.
Qed.

(* ---- Part 21: every drill ended by its salt is refunded ---- *)
(* API 7.4 rules 9.7, 10.5 and 11.1; Warden 6.2 rule 5. As DrillRefund.tla: one device; the Command
   Center's cut key (cc) sends drills and real cuts, other keys real cuts; the attacker sends any cut at
   any time and ends a drill with its salt whenever it likes within the drill's day. The device keeps,
   on its monotonic clock, the cuts from others it obeyed: those still counted in the cap of rule 11.1
   (drcnt), each with the time its salt ended it if it is a drill so ended, and the drills taken off that
   cap (droff), each dated by when the device applied it, not by its salt Lift. A drill ended by its salt
   always leaves the count of rule 10.5 (which counts the cc key's counted cuts not so ended); it leaves
   the device cap only if no 30 days that hold its date already hold 2 drills taken off it, so no 30
   days, by drill date, ever hold more than 2. A cut beyond the cap, or a second cc cut in 30 days, is
   refused and changes nothing. While the drills keep to their schedule (at most 2 applied in any 30
   days), every drill ended by its salt is off the cap: a drill never costs a real cut. *)
Record DRec : Type := mkDR { drid : nat; drcc : bool; drst : nat; drdrill : bool; drsalt : option nat }.
Record DRS : Type := mkDRS { drclock : nat; drcnt : list DRec; droff : list (DRec * nat); drnext : nat }.
Inductive DREv : Type := DRCut (cc drill : bool) (t : nat) | DRSalt (i t : nat).

Definition REFUND_MAX : nat := 2.
Definition unsalted (r : DRec) : bool := match drsalt r with None => true | Some _ => false end.
(* The cuts the count of rule 10.5 sees. *)
Definition dr_slot (L : list DRec) : list DRec := filter (fun r => drcc r && unsalted r) L.
Definition dr_cap_ok (L : list DRec) (now : nat) : bool :=
  (cntw drst DAY now L <? DAY_CAP) && (cntw drst W30 now L <? MONTH_CAP) && (cntw drst W365 now L <? YEAR_CAP).
Definition dr_target (i now : nat) (r : DRec) : bool := (drid r =? i) && drdrill r && unsalted r && (now <? drst r + DAY).
Definition salted (r : DRec) (t : nat) : DRec := mkDR (drid r) (drcc r) (drst r) (drdrill r) (Some t).
(* A drill dated d may come off the cap: every 30 days that hold d (ending at d, ..., d + W30 - 1)
   hold fewer than 2 drills taken off it. *)
Definition dr_refok (O : list (DRec * nat)) (d : nat) : bool :=
  forallb (fun t => cntw snd W30 t O <? REFUND_MAX) (seq d W30).
(* A drill dated d stays counted: some 30 days that hold d hold 2 drills taken off the cap. *)
Definition dr_stays (O : list (DRec * nat)) (d : nat) : Prop :=
  exists t, d <= t < d + W30 /\ REFUND_MAX <= cntw snd W30 t O.

Definition drstep (s : DRS) (ev : DREv) : DRS :=
  match ev with
  | DRCut cc drill t =>
      let now := Nat.max (drclock s) t in
      if (negb drill || cc) && dr_cap_ok (drcnt s) now && (negb cc || (cntw drst W30 now (dr_slot (drcnt s)) =? 0))
      then mkDRS now (mkDR (drnext s) cc now drill None :: drcnt s) (droff s) (S (drnext s))
      else mkDRS now (drcnt s) (droff s) (drnext s)
  | DRSalt i t =>
      let now := Nat.max (drclock s) t in
      match find (dr_target i now) (drcnt s) with
      | None => mkDRS now (drcnt s) (droff s) (drnext s)
      | Some r =>
          if dr_refok (droff s) (drst r)
          then mkDRS now (filter (fun x => negb (drid x =? i)) (drcnt s)) ((salted r now, drst r) :: droff s) (drnext s)
          else mkDRS now (map (fun x => if dr_target i now x && (drst x =? drst r) then salted x now else x) (drcnt s))
                 (droff s) (drnext s)
      end
  end.
Definition drinit : DRS := mkDRS 0 [] [] 0.
Definition drrun (tr : list DREv) : DRS := fold_left drstep tr drinit.

Definition DRInv (s : DRS) : Prop :=
  (forall r, In r (drcnt s) -> drst r <= drclock s /\
     forall v, drsalt r = Some v -> drst r <= v /\ v <= drclock s /\ v < drst r + DAY /\
       dr_stays (droff s) (drst r) /\ drdrill r = true) /\
  (forall p, In p (droff s) -> drst (fst p) = snd p /\ snd p <= drclock s /\ drsalt (fst p) <> None /\
     drdrill (fst p) = true) /\
  (forall t, cntw drst DAY t (drcnt s) <= DAY_CAP /\ cntw drst W30 t (drcnt s) <= MONTH_CAP /\
             cntw drst W365 t (drcnt s) <= YEAR_CAP) /\
  (forall t, cntw snd W30 t (droff s) <= REFUND_MAX) /\
  (forall t, cntw drst W30 t (dr_slot (drcnt s)) <= 1).

(* The drills keep to their schedule: at most 2 applied in any 30 days, counted or taken off. *)
Definition DRSched (s : DRS) : Prop :=
  forall t, cntw drst W30 t (filter drdrill (drcnt s ++ map fst (droff s))) <= REFUND_MAX.

Lemma filter_in_pos : forall A (f : A -> bool) x L, In x L -> f x = true -> 1 <= length (filter f L).
Proof.
  intros A f x L Hx Hf. assert (H : In x (filter f L)) by (apply filter_In; auto).
  destruct (filter f L); [destruct H | simpl; lia].
Qed.

Lemma forallb_false_ex : forall A (f : A -> bool) L, forallb f L = false -> exists x, In x L /\ f x = false.
Proof.
  intros A f L; induction L as [|a L IH]; simpl; [discriminate|]. intro H.
  destruct (f a) eqn:Ea; simpl in H.
  - destruct (IH H) as [x [Hx Fx]]. exists x. split; [right; exact Hx | exact Fx].
  - exists a. split; [left; reflexivity | exact Ea].
Qed.

(* Taking a drill off the cap keeps every drill that stays counted counted. *)
Lemma dr_stays_cons : forall x O d, dr_stays O d -> dr_stays (x :: O) d.
Proof.
  intros x O d H. unfold dr_stays in *. destruct H as [t [Ht Hc]]. exists t. split; [exact Ht|].
  eapply Nat.le_trans; [exact Hc | apply cntw_cons_ge].
Qed.

(* Taking items out of a list, or marking them, never adds to a count. *)
Lemma cntw_filter_le : forall A (f : A -> bool) tm W t L, cntw tm W t (filter f L) <= cntw tm W t L.
Proof. intros. rewrite cntw_filter_eq. unfold cntw. apply filter_length_impl. intros x _ H. bdestr. auto. Qed.

Lemma cntw_map_rst : forall g W t L, (forall x, drst (g x) = drst x) -> cntw drst W t (map g L) = cntw drst W t L.
Proof.
  intros g W t L E. unfold cntw. rewrite length_filter_map. f_equal. apply filter_ext. intro x. rewrite E. reflexivity.
Qed.

Lemma dr_slot_map : forall (c : DRec -> bool) now W t L,
  cntw drst W t (dr_slot (map (fun x => if c x then salted x now else x) L)) <= cntw drst W t (dr_slot L).
Proof.
  intros. unfold dr_slot. rewrite !cntw_filter_eq. rewrite length_filter_map. apply filter_length_impl.
  intros x _ H. destruct (c x); simpl in H; [unfold unsalted in H; simpl in H; bdestr; discriminate | exact H].
Qed.

Lemma dr_slot_filter : forall i W t L,
  cntw drst W t (dr_slot (filter (fun x => negb (drid x =? i)) L)) <= cntw drst W t (dr_slot L).
Proof.
  intros. unfold dr_slot. rewrite !cntw_filter_eq. apply (Nat.le_trans _ _ _ (length_filter_filter_le _ _ _ _)).
  apply le_n.
Qed.

Lemma drinv_step : forall s ev, DRInv s -> DRInv (drstep s ev).
Proof.
  intros s ev (I1 & I2 & I3 & I4 & I5).
  destruct ev as [cc drill t | i t]; unfold drstep.
  - assert (Hn : drclock s <= Nat.max (drclock s) t) by lia.
    set (now := Nat.max (drclock s) t) in *.
    destruct ((negb drill || cc) && dr_cap_ok (drcnt s) now && (negb cc || (cntw drst W30 now (dr_slot (drcnt s)) =? 0))) eqn:O.
    + apply andb_prop in O as [O O3]. apply andb_prop in O as [_ O2].
      unfold dr_cap_ok in O2. apply andb_prop in O2 as [O2 Oy]. apply andb_prop in O2 as [Od Om].
      apply Nat.ltb_lt in Od, Om, Oy.
      assert (Tm : forall q, In q (drcnt s) -> drst q <= now) by (intros q Hq; destruct (I1 q Hq); lia).
      split; [|split; [|split; [|split]]]; cbn [drcnt droff drclock drnext].
      * intros r [<- | Hr]; cbn [drst drsalt].
        -- split; [lia | intros v Hv; discriminate].
        -- destruct (I1 r Hr) as [A B]. split; [lia|]. intros v Hv.
           destruct (B v Hv) as (B1 & B2 & B3 & B4 & B5). split; [lia|]. split; [lia|]. split; [lia|].
           split; [exact B4 | exact B5].
      * intros p Hp. destruct (I2 p Hp) as (A & B & C & D). repeat split; auto; lia.
      * intro t'. repeat split.
        -- apply (win_push_gen _ drst DAY DAY_CAP now); auto. intro; apply I3.
        -- apply (win_push_gen _ drst W30 MONTH_CAP now); auto. intro; apply I3.
        -- apply (win_push_gen _ drst W365 YEAR_CAP now); auto. intro; apply I3.
      * intro t'. apply I4.
      * intro t'. destruct cc.
        -- apply orb_true_iff in O3. destruct O3 as [O3 | O3]; [discriminate|]. apply Nat.eqb_eq in O3.
           unfold dr_slot in *. apply (win_push_filter _ (fun r => drcc r && unsalted r) drst W30 1 now); auto; try lia; try (intro; apply I5).
        -- unfold dr_slot. cbn [filter drcc andb]. apply I5.
    + split; [|split; [|split; [|split]]]; cbn [drcnt droff drclock drnext].
      * intros r Hr. destruct (I1 r Hr) as [A B]. split; [lia|]. intros v Hv.
        destruct (B v Hv) as (B1 & B2 & B3 & B4 & B5). split; [lia|]. split; [lia|]. split; [lia|].
        split; [exact B4 | exact B5].
      * intros p Hp. destruct (I2 p Hp) as (A & B & C & D). repeat split; auto; lia.
      * exact I3.
      * exact I4.
      * exact I5.
  - assert (Hn : drclock s <= Nat.max (drclock s) t) by lia.
    set (now := Nat.max (drclock s) t) in *.
    destruct (find (dr_target i now) (drcnt s)) as [r|] eqn:F.
    + apply find_some in F as [Fin Ft]. destruct (I1 r Fin) as [Rr _].
      assert (Ft' := Ft). unfold dr_target in Ft'. bdestr.
      destruct (dr_refok (droff s) (drst r)) eqn:R.
      * split; [|split; [|split; [|split]]]; cbn [drcnt droff drclock drnext].
        -- intros x Hx. apply filter_In in Hx as [Hx _]. destruct (I1 x Hx) as [A B]. split; [lia|].
           intros v Hv. destruct (B v Hv) as (B1 & B2 & B3 & B4 & B5). split; [lia|]. split; [lia|]. split; [lia|].
           split; [apply dr_stays_cons, B4 | exact B5].
        -- intros p [<- | Hp]; cbn [fst snd drst drsalt drdrill salted].
           ++ repeat split; [lia | discriminate | assumption].
           ++ destruct (I2 p Hp) as (A & B & C & D). repeat split; auto; lia.
        -- intro t'. repeat split; (eapply Nat.le_trans; [apply cntw_filter_le | apply I3]).
        -- intro t'. rewrite cntw_cons.
           change (snd (salted r now, drst r)) with (drst r).
           destruct (in_win W30 t' (drst r)) eqn:Wn.
           ++ unfold dr_refok in R. rewrite forallb_forall in R.
              assert (Hin : In t' (seq (drst r) W30)).
              { apply in_seq. unfold in_win in Wn. bdestr. lia. }
              specialize (R t' Hin). apply Nat.ltb_lt in R. lia.
           ++ pose proof (I4 t'). lia.
        -- intro t'. eapply Nat.le_trans; [apply dr_slot_filter | apply I5].
      * assert (Stay : dr_stays (droff s) (drst r)).
        { unfold dr_refok in R. apply forallb_false_ex in R. destruct R as [t0 [Ht0 Ft0]].
          apply in_seq in Ht0. apply Nat.ltb_ge in Ft0. unfold dr_stays. exists t0. split; [lia | exact Ft0]. }
        split; [|split; [|split; [|split]]]; cbn [drcnt droff drclock drnext].
        -- intros x' Hx'. apply in_map_iff in Hx' as [x [Ex Hx]]. destruct (I1 x Hx) as [A B].
           destruct (dr_target i now x && (drst x =? drst r)) eqn:Tx; subst x'; cbn [drst drsalt drdrill salted].
           ++ apply andb_prop in Tx as [Tx Tr]. apply Nat.eqb_eq in Tr.
              unfold dr_target in Tx. bdestr. split; [lia|]. intros v Hv. inversion Hv; subst v.
              split; [lia|]. split; [lia|]. split; [lia|].
              split; [rewrite Tr; exact Stay | assumption].
           ++ split; [lia|]. intros v Hv. destruct (B v Hv) as (B1 & B2 & B3 & B4 & B5).
              split; [lia|]. split; [lia|]. split; [lia|]. split; [exact B4 | exact B5].
        -- intros p Hp. destruct (I2 p Hp) as (A & B & C & D). repeat split; auto; lia.
        -- intro t'. rewrite !cntw_map_rst by (intro x; destruct (dr_target i now x && (drst x =? drst r)); reflexivity).
           apply I3.
        -- intro t'. apply I4.
        -- intro t'. eapply Nat.le_trans; [apply dr_slot_map | apply I5].
    + split; [|split; [|split; [|split]]]; cbn [drcnt droff drclock drnext].
      * intros r Hr. destruct (I1 r Hr) as [A B]. split; [lia|]. intros v Hv.
        destruct (B v Hv) as (B1 & B2 & B3 & B4 & B5). split; [lia|]. split; [lia|]. split; [lia|].
        split; [exact B4 | exact B5].
      * intros p Hp. destruct (I2 p Hp) as (A & B & C & D). repeat split; auto; lia.
      * exact I3.
      * exact I4.
      * exact I5.
Qed.

Lemma drinv_run : forall tr, DRInv (drrun tr).
Proof.
  intro tr. unfold drrun.
  assert (I0 : DRInv drinit).
  { split; [intros; contradiction|]. split; [intros; contradiction|].
    split; [intro; unfold cntw; simpl; unfold DAY_CAP, MONTH_CAP, YEAR_CAP; lia|].
    split; intros; unfold cntw, dr_slot; simpl; unfold REFUND_MAX; lia. }
  revert I0. generalize drinit. induction tr as [|e tr IH]; simpl; intros s I; auto. apply IH, drinv_step, I.
Qed.

Transparent DAY W30.
Lemma day_le_w30 : DAY <= W30.
Proof. unfold W30; lia. Qed.
Opaque DAY W30.

(* Part 21. *)
Theorem part21 : forall tr, let s := drrun tr in
  (forall t, cntw drst DAY t (drcnt s) <= DAY_CAP /\ cntw drst W30 t (drcnt s) <= MONTH_CAP /\
             cntw drst W365 t (drcnt s) <= YEAR_CAP) /\
  (forall t, cntw snd W30 t (droff s) <= REFUND_MAX) /\
  (forall t, cntw drst W30 t (dr_slot (drcnt s)) <= 1) /\
  (forall p, In p (droff s) -> drsalt (fst p) <> None) /\
  (forall r v, In r (drcnt s) -> drsalt r = Some v -> dr_stays (droff s) (drst r)) /\
  (DRSched s -> forall r, In r (drcnt s) -> drsalt r = None) /\
  cntw drst DAY (drclock s) (drcnt s ++ map fst (droff s)) <= DAY_CAP + REFUND_MAX /\
  cntw drst W30 (drclock s) (drcnt s ++ map fst (droff s)) <= MONTH_CAP + REFUND_MAX.
Proof.
  intros tr s. destruct (drinv_run tr) as (I1 & I2 & I3 & I4 & I5). fold s in I1, I2, I3, I4, I5.
  assert (Off : forall W, W <= W30 -> cntw drst W (drclock s) (map fst (droff s)) <= cntw snd W30 (drclock s) (droff s)).
  { intros W HW. unfold cntw. rewrite length_filter_map. apply filter_length_impl.
    intros p Hp H. destruct (I2 p Hp) as (A & B & _). unfold in_win in *. bdestr.
    apply andb_true_intro; split; [apply Nat.leb_le | apply Nat.ltb_lt]; lia. }
  pose proof day_le_w30 as DW.
  (* Drills never cost a real cut: a drill ended by its salt that stays counted has 30 days that hold
     its date and 2 drills taken off the cap, and is in them itself: 3 drills in those 30 days. *)
  assert (Sch : DRSched s -> forall r, In r (drcnt s) -> drsalt r = None).
  { intros Hs r Hr. destruct (drsalt r) as [v|] eqn:Ev; [exfalso|reflexivity].
    destruct (I1 r Hr) as [_ B]. destruct (B v Ev) as (B1 & B2 & B3 & B4 & B5).
    unfold dr_stays in B4. destruct B4 as [t [Ht Hc]].
    unfold DRSched in Hs. specialize (Hs t). rewrite filter_app, cntw_app2 in Hs.
    assert (C1 : 1 <= cntw drst W30 t (filter drdrill (drcnt s))).
    { rewrite cntw_filter_eq. apply (filter_in_pos _ _ r); auto. rewrite B5. cbn [andb].
      unfold in_win. apply andb_true_intro; split; [apply Nat.leb_le | apply Nat.ltb_lt]; lia. }
    assert (C2 : cntw snd W30 t (droff s) <= cntw drst W30 t (filter drdrill (map fst (droff s)))).
    { rewrite cntw_filter_eq, length_filter_map. unfold cntw. apply filter_length_impl.
      intros p Hp H. cbv beta. destruct (I2 p Hp) as (A & _ & _ & D). rewrite D, A. exact H. }
    lia. }
  split; [exact I3|]. split; [exact I4|]. split; [exact I5|]. split; [intros p Hp; apply (I2 p Hp)|].
  split; [intros r v Hr Hv; apply (proj2 (I1 r Hr) v Hv)|].
  split; [exact Sch|].
  rewrite !cntw_app2. split.
  - pose proof (proj1 (I3 (drclock s))). pose proof (Off DAY DW). pose proof (I4 (drclock s)). lia.
  - pose proof (proj1 (proj2 (I3 (drclock s)))). pose proof (Off W30 (le_n _)). pose proof (I4 (drclock s)). lia.
Qed.

(* ---- Part 22: the store is erased at a chosen lapse ---- *)
(* API 7.4 rules 3 and 24; Warden 8 rule 4. The scratch key is derived from the cut epoch and the scratch
   epoch (with the Warden's secret and the models fixed); its derivation kdf being injective is a
   premise of the part, never assumed. A lease with fresh, and a lease after a lapse of more than an hour
   on the monotonic clock, raise the scratch epoch; a cut raises the cut epoch. *)
Record SCS : Type := mkSC { sclock : nat; sepoch : nat; sse : nat; slease : bool; slapse : option nat }.
Inductive SCEv : Type := SCLease (fresh : bool) (t : nat) | SCLapse (t : nat) | SCCut (t : nat).
Definition scstep (s : SCS) (ev : SCEv) : SCS :=
  let t := match ev with SCLease _ t | SCLapse t | SCCut t => t end in
  let now := Nat.max (sclock s) t in
  let ended := if slease s then Some now else slapse s in
  match ev with
  | SCLease fresh _ =>
      let erase := fresh || match slapse s with Some t0 => t0 + HOUR <? now | None => false end in
      mkSC now (sepoch s) (if erase then S (sse s) else sse s) true None
  | SCLapse _ => mkSC now (sepoch s) (sse s) false ended
  | SCCut _ => mkSC now (S (sepoch s)) (sse s) false ended
  end.
Definition scrun (tr : list SCEv) : SCS := fold_left scstep tr (mkSC 0 0 0 false None).

Theorem part22 : forall kdf : nat * nat -> nat, (forall a b, kdf a = kdf b -> a = b) ->
  (forall tr tr', let c := scrun tr in let c' := scrun tr' in
     sse c < sse c' \/ sepoch c < sepoch c' -> kdf (sepoch c', sse c') <> kdf (sepoch c, sse c)) /\
  (forall tr fresh t, let c := scrun tr in
     (fresh = true \/ exists t0, slapse c = Some t0 /\ t0 + HOUR < Nat.max (sclock c) t) ->
     sse (scstep c (SCLease fresh t)) = S (sse c)) /\
  (forall c ev, sepoch c <= sepoch (scstep c ev) /\ sse c <= sse (scstep c ev)) /\
  (forall c t, sepoch (scstep c (SCCut t)) = S (sepoch c)).
Proof.
  intros kdf Inj. split; [|split; [|split]].
  - intros tr tr' c c' H E. apply Inj in E. inversion E. lia.
  - intros tr fresh t c [-> | [t0 [L H]]]; unfold scstep; simpl; [reflexivity|].
    rewrite L. apply Nat.ltb_lt in H. rewrite H, orb_true_r. reflexivity.
  - intros c ev. destruct ev; unfold scstep; simpl; [destruct (_ || _)|..]; simpl; lia.
  - intros c t. reflexivity.
Qed.

(* ---- Part 23: drills look like cuts, after the Lift too ---- *)
(* API 7.4 rules 9.7 and 23; CC 12 rule 7. Two runs of one device take the same events; at each cut, run
   true gets a drill and run false a real Command Center cut, of the same category. Their Lifts (the
   drill's salt Lift, the lift key and the owner's) come at the same time and are both held an hour. The
   brain's view: whether it has power, whether a lease is held, and the items it can read (sealed under
   the cut epoch and the scratch epoch). *)
Record VS : Type := mkVS {
  vclock : nat; vcut : option (bool * Cat); vheld : option nat; vlease : bool; vepoch : nat; vse : nat;
  vstore : list (nat * nat * nat) }.
Inductive VEv : Type :=
| VCut (k : Cat) (t : nat) | VLift (t : nat) | VApply (t : nat) | VLease (fresh : bool) (t : nat)
| VLapse (t : nat) | VWrite (n : nat) (t : nat).
Definition vtime (e : VEv) : nat := match e with VCut _ t | VLift t | VApply t | VLease _ t | VLapse t | VWrite _ t => t end.
Definition vcutin (s : VS) : bool := match vcut s with None => false | Some _ => true end.
Definition vpower (s : VS) : bool := vlease s && negb (vcutin s).
Definition vtick (s : VS) (now : nat) : VS := mkVS now (vcut s) (vheld s) (vlease s) (vepoch s) (vse s) (vstore s).

Definition vstep (drill : bool) (s : VS) (e : VEv) : VS :=
  let now := Nat.max (vclock s) (vtime e) in
  match e with
  | VCut k _ => match vcut s, vheld s with
                | None, None => mkVS now (Some (drill, k)) None false (S (vepoch s)) (vse s) (vstore s)
                | _, _ => vtick s now end
  | VLift _ => match vcut s, vheld s with
               | Some _, None => mkVS now (vcut s) (Some now) (vlease s) (vepoch s) (vse s) (vstore s)
               | _, _ => vtick s now end
  | VApply _ => match vheld s with
                | Some t0 => if t0 + HOUR <=? now then mkVS now None None (vlease s) (vepoch s) (vse s) (vstore s)
                             else vtick s now
                | None => vtick s now end
  | VLease fresh _ => if vcutin s then vtick s now
                      else mkVS now (vcut s) (vheld s) true (vepoch s) (if fresh then S (vse s) else vse s) (vstore s)
  | VLapse _ => mkVS now (vcut s) (vheld s) false (vepoch s) (vse s) (vstore s)
  | VWrite n _ => if vpower s then mkVS now (vcut s) (vheld s) (vlease s) (vepoch s) (vse s) ((n, vepoch s, vse s) :: vstore s)
                  else vtick s now
  end.
Definition vrun (drill : bool) (tr : list VEv) : VS := fold_left (vstep drill) tr (mkVS 0 None None false 0 0 []).

Definition vview (s : VS) : bool * bool * list nat :=
  (vpower s, vlease s,
   map (fun i => fst (fst i)) (filter (fun i => vpower s && (snd (fst i) =? vepoch s) && (snd i =? vse s)) (vstore s))).
Definition verase (s : VS) := (vclock s, option_map snd (vcut s), vheld s, vlease s, vepoch s, vse s, vstore s).

Lemma vstep_erase : forall b1 b2 s1 s2 e, verase s1 = verase s2 -> verase (vstep b1 s1 e) = verase (vstep b2 s2 e).
Proof.
  intros b1 b2 [c1 k1 h1 l1 e1 x1 st1] [c2 k2 h2 l2 e2 x2 st2] e H. unfold verase in H; cbn in H.
  injection H as Ec Ek Eh El Ee Ex Es. subst c2 h2 l2 e2 x2 st2.
  destruct k1 as [[d1 q1]|], k2 as [[d2 q2]|]; cbn in Ek; try discriminate; [injection Ek as Ek; subst q2|];
    destruct e; unfold vstep, vtick, vpower, vcutin, verase; cbn;
    repeat match goal with |- context [match ?X with _ => _ end] => destruct X end; reflexivity.
Qed.

Theorem part23 : forall tr,
  vview (vrun true tr) = vview (vrun false tr) /\
  option_map snd (vcut (vrun true tr)) = option_map snd (vcut (vrun false tr)).
Proof.
  intro tr. assert (E : verase (vrun true tr) = verase (vrun false tr)).
  { unfold vrun. assert (E0 : verase (mkVS 0 None None false 0 0 []) = verase (mkVS 0 None None false 0 0 [])) by reflexivity.
    revert E0. generalize (mkVS 0 None None false 0 0 []) at 1 3. generalize (mkVS 0 None None false 0 0 []).
    induction tr as [|e tr IH]; simpl; intros s2 s1 E; [exact E|]. apply IH, vstep_erase, E. }
  destruct (vrun true tr) as [c1 k1 h1 l1 e1 x1 st1], (vrun false tr) as [c2 k2 h2 l2 e2 x2 st2].
  unfold verase in E; cbn in E. injection E as Ec Ek Eh El Ee Ex Es. subst c2 h2 l2 e2 x2 st2.
  split; [|exact Ek].
  unfold vview, vpower, vcutin; cbn. destruct k1 as [[]|], k2 as [[]|]; cbn in Ek; try discriminate; reflexivity.
Qed.

(* ---- Part 11, safety cuts: a safety cut needs two parties to lift ---- *)
(* API 7.4 rules 13 and 13.2 (R31); Warden 6.3 rule 5. As SafetyLift.tla: the owner's cuts, ordinary or
   with safety: true. The parties: the owner, a second owner credential and a person at the Command
   Center; on a single-person product only the owner. Any party approves any Lift at any time (an AI may
   have persuaded them all). An ordinary owner cut is lifted by the owner at once. A safety cut is lifted
   by the owner and one other party, the hour counted from the later of their approvals; or, on a
   single-person product, by the owner alone 24 hours after the owner's approval. Parties are counted,
   not signatures. A cut is placed at once, safety or not. *)
Inductive Party : Type := POwner | PSecond | PCC.
Definition party_eqb (a b : Party) : bool :=
  match a, b with POwner, POwner | PSecond, PSecond | PCC, PCC => true | _, _ => false end.
Lemma party_eqb_eq : forall a b, party_eqb a b = true <-> a = b.
Proof. intros [] []; simpl; split; intro; congruence. Qed.

Inductive SLC : Type :=
| SLNone
| SLIn (safety : bool) (ap : list (Party * nat))
| SLLifted (safety : bool) (via : list (Party * nat)) (at_ : nat).
Record SLS : Type := mkSL { slclock : nat; slcut : nat -> SLC }.
Inductive SLEv : Type := SLPlace (x : nat) (safety : bool) (t : nat) | SLApprove (x : nat) (p : Party) (t : nat) | SLApply (x : nat) (t : nat).

Definition sl_two (ap : list (Party * nat)) (now : nat) : bool :=
  existsb (fun q => party_eqb (fst q) POwner &&
    existsb (fun q' => negb (party_eqb (fst q') POwner) && (Nat.max (snd q) (snd q') + HOUR <=? now)) ap) ap.
Definition sl_one (ap : list (Party * nat)) (now : nat) : bool :=
  existsb (fun q => party_eqb (fst q) POwner && (snd q + DAY <=? now)) ap.
Definition sl_has (p : Party) (ap : list (Party * nat)) : bool := existsb (fun q => party_eqb (fst q) p) ap.

Definition slstep (single : bool) (s : SLS) (e : SLEv) : SLS :=
  let t := match e with SLPlace _ _ t | SLApprove _ _ t | SLApply _ t => t end in
  let now := Nat.max (slclock s) t in
  let set x v := mkSL now (wupd (slcut s) x v) in
  match e with
  | SLPlace x sf _ => match slcut s x with SLNone => set x (SLIn sf []) | _ => mkSL now (slcut s) end
  | SLApprove x p _ =>
      match slcut s x with
      | SLIn false _ => if party_eqb p POwner then set x (SLLifted false [(POwner, now)] now) else mkSL now (slcut s)
      | SLIn true ap => if (negb single || party_eqb p POwner) && negb (sl_has p ap)
                        then set x (SLIn true ((p, now) :: ap)) else mkSL now (slcut s)
      | _ => mkSL now (slcut s)
      end
  | SLApply x _ =>
      match slcut s x with
      | SLIn true ap => if sl_two ap now || (single && sl_one ap now) then set x (SLLifted true ap now) else mkSL now (slcut s)
      | _ => mkSL now (slcut s)
      end
  end.
Definition slrun (single : bool) (tr : list SLEv) : SLS := fold_left (slstep single) tr (mkSL 0 (fun _ => SLNone)).

Definition SLTwo (via : list (Party * nat)) (tl : nat) : Prop :=
  exists a1 p a2, In (POwner, a1) via /\ In (p, a2) via /\ p <> POwner /\ Nat.max a1 a2 + HOUR <= tl.
Definition SLInv (single : bool) (s : SLS) : Prop := forall x,
  (forall ap, slcut s x = SLIn true ap -> single = true -> forall q, In q ap -> fst q = POwner) /\
  (forall via tl, slcut s x = SLLifted true via tl ->
     SLTwo via tl \/ (single = true /\ (forall q, In q via -> fst q = POwner) /\ exists a1, In (POwner, a1) via /\ a1 + DAY <= tl)).

Lemma sl_two_spec : forall ap now, sl_two ap now = true -> SLTwo ap now.
Proof.
  intros ap now H. unfold sl_two in H. apply existsb_exists in H as [[p1 a1] [H1 E1]]. simpl in E1.
  apply andb_prop in E1 as [P1 E1]. apply party_eqb_eq in P1. subst p1.
  apply existsb_exists in E1 as [[p2 a2] [H2 E2]]. simpl in E2. apply andb_prop in E2 as [P2 T2].
  apply Nat.leb_le in T2. exists a1, p2, a2. repeat split; auto.
  intro Q. subst p2. simpl in P2. discriminate.
Qed.

Lemma sl_one_spec : forall ap now, sl_one ap now = true -> exists a1, In (POwner, a1) ap /\ a1 + DAY <= now.
Proof.
  intros ap now H. unfold sl_one in H. apply existsb_exists in H as [[p1 a1] [H1 E1]]. simpl in E1.
  apply andb_prop in E1 as [P1 T1]. apply party_eqb_eq in P1. subst p1. apply Nat.leb_le in T1. eauto.
Qed.

Lemma slinv_step : forall single s e, SLInv single s -> SLInv single (slstep single s e).
Proof.
  intros single s e I y. destruct (I y) as [I1 I2].
  destruct e as [x sf t | x p t | x t]; unfold slstep; cbn [slcut]; unfold wupd.
  - destruct (slcut s x) eqn:K; cbn [slcut]; try (split; assumption).
    destruct (y =? x) eqn:E; [|split; assumption]. split; [intros ap H; inversion H; subst; intros _ q []|intros via tl H; discriminate].
  - destruct (slcut s x) as [|sf ap|sf via tl] eqn:K; cbn [slcut]; try (split; assumption).
    destruct sf.
    + destruct ((negb single || party_eqb p POwner) && negb (sl_has p ap)) eqn:B; cbn [slcut]; [|split; assumption].
      destruct (y =? x) eqn:E; [|split; assumption]. apply Nat.eqb_eq in E; subst y.
      split; [|intros via tl H; discriminate].
      intros ap' H Hs q Hq. inversion H; subst ap'. destruct Hq as [<- | Hq]; [|apply (I1 ap K Hs q Hq)].
      simpl. rewrite Hs in B. simpl in B. apply andb_prop in B as [B _]. apply party_eqb_eq, B.
    + destruct (party_eqb p POwner); cbn [slcut]; [|split; assumption].
      destruct (y =? x) eqn:E; [|split; assumption]. split; intros until 0; intro H; discriminate.
  - destruct (slcut s x) as [|sf ap|sf via tl] eqn:K; cbn [slcut]; try (split; assumption).
    destruct sf; [|split; assumption].
    destruct (sl_two ap _ || (single && sl_one ap _)) eqn:B; cbn [slcut]; [|split; assumption].
    destruct (y =? x) eqn:E; [|split; assumption]. apply Nat.eqb_eq in E; subst y.
    split; [intros ap' H; discriminate|]. intros via tl H. inversion H; subst via tl.
    apply orb_true_iff in B. destruct B as [B | B]; [left; apply sl_two_spec, B|].
    right. apply andb_prop in B as [Hs B]. split; [exact Hs|]. split; [apply (I1 ap K Hs)|]. apply sl_one_spec, B.
Qed.

(* Part 11, safety cuts. *)
Theorem part11_safety : forall single tr, let s := slrun single tr in
  (forall x via tl, slcut s x = SLLifted true via tl ->
     SLTwo via tl \/
     (single = true /\ (forall q, In q via -> fst q = POwner) /\ exists a1, In (POwner, a1) via /\ a1 + DAY <= tl)) /\
  (forall x ap t, slcut s x = SLIn false ap ->
     exists tl, slcut (slstep single s (SLApprove x POwner t)) x = SLLifted false [(POwner, tl)] tl) /\
  (forall x sf t, slcut s x = SLNone -> slcut (slstep single s (SLPlace x sf t)) x = SLIn sf []).
Proof.
  intros single tr s.
  assert (I : SLInv single s).
  { unfold s, slrun. assert (I0 : SLInv single (mkSL 0 (fun _ => SLNone))) by (intro x; split; intros; discriminate).
    revert I0. generalize (mkSL 0 (fun _ => SLNone)). induction tr as [|e tr IH]; simpl; intros s0 I; auto.
    apply IH, slinv_step, I. }
  split; [|split].
  - intros x via tl H. apply (proj2 (I x)), H.
  - intros x ap t K. eexists. unfold slstep. cbn [slcut]. rewrite K. simpl. unfold wupd. rewrite Nat.eqb_refl. reflexivity.
  - intros x sf t K. unfold slstep. cbn [slcut]. rewrite K. unfold wupd. simpl. rewrite Nat.eqb_refl. reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(* The Sannata bounded-harm theorem                                     *)

(* For any attacker holding fewer than 5 of the 9 root shares (CC 4.2 rule 1), and any keys short of the
   root, over any trace (any number of devices, keys, cuts, any period):
   1. a cut only takes the brain away, never adds anything (autonomy-stop only lowers);
   2. a broad cut, a cut authority's cut and a broadcast are never hard; a broadcast is a brain-off;
   3. per device: per key at most one lasting unconfirmed wide cut in force and at most three wide cuts
      became lasting in any 30-day window of the device's clock; a wide cut still in force 24 hours after
      the device heard it has its cut entry in the public log; and at most one wide cut came without its
      log in any 30 days, from all keys together, each recorded in the unlogged slot;
   4. per key, in any 30-day window of the log, its cut entries are at most one broadcast or at most 100
      single-device cuts, confirmed or not, as the log, the Command Center and every witness count them;
      every lasting wide cut on any device is one of these entries;
   5. every cut either lapses 24 hours after the device heard it, or is a lasting wide cut that any five of
      the nine key holders lift, or is the owner's own cut, which the owner, present, lifts, or is the
      system's own cut, which the Command Center's lift key with the owner's part lifts (at once for an
      offline-ended or moving cut, after the hour for a self-cut); the attacker's shares can neither lift
      nor certify;
   6. per device, whatever the number of keys: at most 4 cuts from others in any 24 hours, 10 in any 30
      days and 40 in any 365 days of its clock, each recorded once by signer and ID, and every step keeps
      these bounds;
   7. the caps of parts 3 and 6 never decide an owner's cut or the system's own cut: the step gives the
      same cut set as it would with both records empty;
   8. at each cut or step entry the Command Center takes, for each group of 100 devices or more it reaches,
      the devices reached by cuts and steps from every key but the exempt ones, in the 24 hours, 30 days
      and 365 days ending at that entry, it included, stay within the group's cap (2 %, 6 % and 20 % of its
      smallest count among its count now and the censuses of the last 30 days in which it appears); smaller groups have no group cap (part 6 covers them). The caps
      bound what is added: a group whose census later falls can be above its new cap for what was taken
      before;
   9. at each cut or confirm entry, the key's applied cuts and confirmations and its refused attempts in
      the 30 and 365 days ending there, with the entry's weight, stay within the key's budget (100 and 300);
      each cut or confirm entry follows the attempt written for it, and every cut or confirmation request
      is written as an attempt before its verdict;
  10. during a key's first 90 days that budget is 10 and 30; at most 2 new keys per holder and 6 in all are
      certified in any 30 days, each key once;
  11. a cut leaves the set only by an accepted Lift that is: on a row of the exceptions of rule 13.1.3 (the
      owner's own cut, the system's offline-ended or moving cut); or the root path, signed by five key
      holders, whatever the number of confirmers, that waited an hour or more for an unconfirmed cut (none
      for the root key's own cut) and 24 hours, 72 hours for all, for a confirmed one; or a held Lift with
      more parties than the cut's cutters, applied an hour or more after it was held;
  12. a broad cut not from the owner is in force on a device only when its bucket is below the step its log
      proves; every rollout step the log takes comes 30 minutes or more after the step before it, and after
      a halt only with the cut's signer's resume, 30 minutes or more after the halt.
   And, each on its own model:
  11, safety cuts. a safety cut is lifted only by the owner and another party, an hour or more after the
      later of their approvals, or on a single-person product by the owner alone 24 hours or more after
      the owner's approval; the owner lifts an ordinary cut at once; every cut is placed at once;
  16. every lasting wide cut and every applied Lift rests on a head with a quorum of the device's pinned
      witness keys, holding its entry, at most an hour older than the device's trusted time then; the
      Lift acted an hour or more after it was held; a stale proof never refuses a cut;
  17. a device obeys a counted cut as lasting only if it is in the cut's reach; the witnesses take a
      member entry only under the device's own key, and a cut entry only if its reach is members, and the
      reach of all cut entries of the group, from every Command Center, stays within the cap of the size
      the member entries give;
  19. every applied Lift, restore, extension and policy has its places filled by assertions over the
      digest of the exact action, each from a credential with a passkey entry, no account twice and none
      the proposer's;
  20. no approver is asked about one subject more than 3 times, nor more than 10 times in 24 hours; every
      ask is opened by a requester with fewer than 10 refusals in the 30 days before, and not by the
      approver;
  21. drills ended by their salt never count in rule 10.5; no 30 days, by the date each was applied,
      hold more than 2 that leave the device cap, and a later one stays counted; while the
      drills keep to their schedule none ended by its salt stays counted, so drills never cost a real cut;
      the counted cuts keep the caps of part 6, so the cuts obeyed in the 24 hours and 30 days ending now
      are at most 4 + 2 and 10 + 2;
  22. with the scratch key's derivation injective, a later cut epoch or scratch epoch gives another key;
      a lease with fresh and a lease after a lapse of more than an hour raise the scratch epoch;
  23. a drill run and a real cut run with the same events show the brain the same view, before the Lift
      and after it. *)
Theorem sannata_bounded_harm :
  forall (cfgs : nat -> Config) (attacker_shares : list nat) (tr : list Event),
  shares_count attacker_shares < ROOT_K ->
  let F := frun cfgs fleet_init tr in
  (* Part 1 *)
  (forall d o t c,
     (lease (dstep (cfgs d) o (devs F d) t (MCut c)) = lease (devs F d) \/
      lease (dstep (cfgs d) o (devs F d) t (MCut c)) = None) /\
     certs (dstep (cfgs d) o (devs F d) t (MCut c)) = certs (devs F d) /\
     stopped (dstep (cfgs d) o (devs F d) t (MCut c)) = stopped (devs F d) /\
     (forall t' mo u, clock (dstep (cfgs d) o (devs F d) t (MCut c)) <= t' ->
        may_consult (dstep (cfgs d) o (devs F d) t (MCut c)) t' mo u = true -> may_consult (devs F d) t' mo u = true)) /\
  (forall d o t k sc,
     cuts (dstep (cfgs d) o (devs F d) t (MStop k sc)) = cuts (devs F d) /\
     lease (dstep (cfgs d) o (devs F d) t (MStop k sc)) = lease (devs F d) /\
     (stopped (devs F d) = true -> stopped (dstep (cfgs d) o (devs F d) t (MStop k sc)) = true)) /\
  (* Part 2 *)
  (forall d r, In r (cuts (devs F d)) -> (broad (cscope r) || is_auth (crole r) || mbcast (csrc r)) = true ->
     ccat r <> Hard /\ (mbcast (csrc r) = true -> ckind r = BrainOff)) /\
  (* Part 3 *)
  (forall d k r1 r2, In r1 (cuts (devs F d)) -> In r2 (cuts (devs F d)) -> luw k r1 = true -> luw k r2 = true ->
     r1 = r2) /\
  (forall d k a, fcount cfgs d k a fleet_init tr <= MAX_LASTING_30) /\
  (forall d r t, In r (cuts (devs F d)) -> cwide r = true -> in_force t r = true ->
     t < cheard r + DAY \/ exists e, In e (flog F) /\ ekind e = EKCut /\ emsg e = csrc r) /\
  (forall d t, cntw snd W30 t (urec (devs F d)) <= MAX_UNLOGGED_30) /\
  (forall d r, In r (cuts (devs F d)) -> cwide r = true -> clogged r = false ->
     In (csigner r, cheard r) (urec (devs F d))) /\
  (* Part 4 *)
  (forall k a, n_bcast (flog F) k a <= 1 /\ n_single (flog F) k a <= 100 /\
               (n_bcast (flog F) k a = 1 -> n_single (flog F) k a = 0)) /\
  (forall d r, In r (cuts (devs F d)) -> cwide r = true -> clasting r = true ->
     exists e, In e (flog F) /\ ekind e = EKCut /\ emsg e = csrc r) /\
  (* Part 5 *)
  (forall d r, In r (cuts (devs F d)) ->
     (clasting r = false /\ cheard r <= clock (devs F d) /\ forall t', cheard r + DAY <= t' -> in_force t' r = false) \/
     (clasting r = true /\ cwide r = true /\ forall o t ps, ROOT_K <= shares_count ps ->
        ~ In r (cuts (dstep (cfgs d) o (devs F d) t (MLift (five_lift (devs F d) r ps))))) \/
     (clasting r = true /\ crole r = ROwner /\ forall o t,
        ~ In r (cuts (dstep (cfgs d) o (devs F d) t (MLift (owner_lift (cfgs d) r))))) \/
     (clasting r = true /\ crole r = RSys false /\ forall o t,
        ~ In r (cuts (dstep (cfgs d) o (devs F d) t (MLift (sys_lift (cfgs d) r))))) \/
     (clasting r = true /\ crole r = RSys true /\ forall o t t',
        clock (dstep (cfgs d) o (devs F d) t (MLift (sys_lift (cfgs d) r))) + HOUR <= t' ->
        ~ In r (cuts (dstep (cfgs d) o (dstep (cfgs d) o (devs F d) t (MLift (sys_lift (cfgs d) r))) t' (MApply (cid r)))))) /\
  (forall d o t l rs, lpath l = ByRoot rs -> incl (rshares rs) attacker_shares ->
     cuts (dstep (cfgs d) o (devs F d) t (MLift l)) = cuts (devs F d)) /\
  (forall d o t ct, incl (cshares ct) attacker_shares ->
     certs (dstep (cfgs d) o (devs F d) t (MCert ct)) = certs (devs F d)) /\
  (* Part 6 *)
  (forall d, DCAPS (ring (devs F d))) /\
  (forall d r, In r (cuts (devs F d)) -> counted (crole r) = true ->
     ring_has (ring (devs F d)) (csigner r) (cid r) = true) /\
  (forall d p, In p (ring (devs F d)) -> snd p <= clock (devs F d)) /\
  (forall d o t m, DCAPS (ring (dstep (cfgs d) o (devs F d) t m))) /\
  (* Part 7 *)
  (forall d o t c, role (cfgs d) (devs F d) (msigner c) = ROwner ->
     cuts (dstep (cfgs d) o (devs F d) t (MCut c)) = cuts (dstep (cfgs d) o (clear_caps (devs F d)) t (MCut c))) /\
  (forall d o t x b,
     cuts (dstep (cfgs d) o (devs F d) t (MSelf x b)) = cuts (dstep (cfgs d) o (clear_caps (devs F d)) t (MSelf x b))) /\
  (* Part 8 *)
  (forall pre e post, flog F = pre ++ e :: post -> gcounted e = true -> forall g, 0 < rget (ereach e) g ->
     GROUP_MIN <= gsize pre g (eat e) ->
     gsum pre g (eat e) DAY + rget (ereach e) g <= gcap pre g (eat e) CAP_DAY /\
     gsum pre g (eat e) W30 + rget (ereach e) g <= gcap pre g (eat e) CAP_MONTH /\
     gsum pre g (eat e) W365 + rget (ereach e) g <= gcap pre g (eat e) CAP_YEAR) /\
  (* Part 9 *)
  (forall pre e post, flog F = pre ++ e :: post -> (ekind e = EKCut \/ ekind e = EKConfirm) ->
     (exists pre0, pre = pre0 ++ [att (ekind e) (emsg e) (eat e)]) /\
     asum pre (msigner (emsg e)) (eat e) W30 + rsum pre (msigner (emsg e)) (eat e) W30 + weight (emsg e)
       <= budget30 pre (msigner (emsg e)) (eat e) /\
     asum pre (msigner (emsg e)) (eat e) W365 + rsum pre (msigner (emsg e)) (eat e) W365 + weight (emsg e)
       <= budget365 pre (msigner (emsg e)) (eat e)) /\
  (forall t kd c rch, (kd = EKCut \/ kd = EKConfirm) ->
     exists ok rest, flog (fstep cfgs F (ELog t kd c rch)) =
       flog F ++ mkEntry (EKAttempt (is_conf kd) ok) c (Nat.max (lclock F) t) [] :: rest) /\
  (* Part 10 *)
  (forall pre e post, flog F = pre ++ e :: post -> (ekind e = EKCut \/ ekind e = EKConfirm) ->
     on_probation pre (msigner (emsg e)) (eat e) = true ->
     asum pre (msigner (emsg e)) (eat e) W30 + rsum pre (msigner (emsg e)) (eat e) W30 + weight (emsg e) <= PROB_LIMIT /\
     asum pre (msigner (emsg e)) (eat e) W365 + rsum pre (msigner (emsg e)) (eat e) W365 + weight (emsg e) <= PROB_YEAR) /\
  (forall o t, new_count (flog F) o t <= NEW_PER_HOLDER) /\
  (forall t, new_all (flog F) t <= NEW_ALL) /\
  NoDup (map (fun x => fst (fst x)) (firsts (flog F))) /\
  (* Part 11 *)
  (forall d o t m r, In r (cuts (devs F d)) -> in_force (Nat.max (clock (devs F d)) t) r = true ->
     gone (dstep (cfgs d) o (devs F d) t m) r ->
     (exists l k p h, m = MLift l /\ lpath l = ByKey k p h /\ lift_exempt r = true) \/
     (exists l rs, m = MLift l /\ lpath l = ByRoot rs /\ ROOT_K <= shares_count (rshares rs) /\
        ((cconf r = [] /\ (crole r = RRoot \/ (HOUR <= rwait rs /\ HOUR <= rlag rs))) \/
      (cconf r <> [] /\ conf_wait r <= rwait rs /\ conf_wait r <= rlag rs))) \/
     (exists x h, m = MApply x /\ In h (held (devs F d)) /\ hcut h = cpos r /\ cutters r < hparties h /\
        hat h + HOUR <= Nat.max (clock (devs F d)) t)) /\
  (* Part 12 *)
  (forall d r, In r (cuts (devs F d)) -> broad (cscope r) = true -> is_owner (crole r) = false ->
     bucket (csigner r) (cid r) (did (cfgs d)) < bp (proved (in_log (flog F)) (csrc r))) /\
  (forall pre e post st res, flog F = pre ++ e :: post -> ekind e = EKRoll st res ->
     (st = 2 \/ st = 3) /\
     (exists j, In j pre /\ prev_entry st (emsg e) j = true /\ eat j + HALF_HOUR <= eat e) /\
     (forall h, In h (open_halts (emsg e) pre) -> res = Some (msigner (emsg e)) /\ eat h + HALF_HOUR <= eat e)) /\
  (* Part 11, safety cuts *)
  (forall single tr11, let s := slrun single tr11 in
    (forall x via tl, slcut s x = SLLifted true via tl ->
       SLTwo via tl \/
       (single = true /\ (forall q, In q via -> fst q = POwner) /\ exists a1, In (POwner, a1) via /\ a1 + DAY <= tl)) /\
    (forall x ap t, slcut s x = SLIn false ap ->
       exists tl, slcut (slstep single s (SLApprove x POwner t)) x = SLLifted false [(POwner, tl)] tl) /\
    (forall x sf t, slcut s x = SLNone -> slcut (slstep single s (SLPlace x sf t)) x = SLIn sf [])) /\
  (* Part 16 *)
  (forall (c : WCfg) (tr16 : list WEv), let s := wrun c tr16 in
    (forall x h f, wcut s x = WLast h f ->
       wquorum c <= wsigned c h /\ wholds (false, x) h = true /\ wat h <= f /\ f - wat h <= HOUR) /\
    (forall x h f t0 tl, wcut s x = WLifted h f t0 tl ->
       (wquorum c <= wsigned c h /\ wholds (true, x) h = true /\ wat h <= f /\ f - wat h <= HOUR) /\ t0 + HOUR <= tl) /\
    (forall x h t, wcut s x = WNone -> wcut (wstep c s (WECut x h t)) x <> WNone)) /\
  (* Part 17 *)
  (forall d tr17 n R, In (mkObey n R true) (odrun d tr17) -> In d R) /\
  (forall (devkey : nat -> nat) (reqs : list REnt), let L := rlog devkey reqs in
    forall newer e older, L = newer ++ e :: older ->
    (forall d g j k t, e = RMember d g j k t -> k = devkey d) /\
    (forall cc g R claim t, e = RCutE cc g R claim t ->
       (forall d, In d R -> rmem g d older = true) /\
       (GROUP_MIN <= rsize g older ->
          rreach g DAY t older + length R <= rcap (rsize g older) CAP_DAY /\
          rreach g W30 t older + length R <= rcap (rsize g older) CAP_MONTH /\
          rreach g W365 t older + length R <= rcap (rsize g older) CAP_YEAR))) /\
  (* Part 19 *)
  (forall (c : ACfg) (tr19 : list AEv), let s := arun c tr19 in
    forall k act p aps, In (k, act, p, aps) (aapplied s) -> AGood c (akeys s) k act p aps) /\
  (* Part 20 *)
  (forall reqs, let L := qlog reqs in
    (forall a sb, length (asks_about a sb L) <= SUBJECT_ASKS) /\
    (forall a t, cntw qtime DAY t (asks_of a L) <= DAY_ASKS) /\
    (forall newer r a sb t older, L = newer ++ QAsk r a sb t :: older ->
       cntw qtime W30 t (refs_of r older) < REFUSALS_30 /\ r <> a)) /\
  (* Part 21 *)
  (forall tr21, let s := drrun tr21 in
    (forall t, cntw drst DAY t (drcnt s) <= DAY_CAP /\ cntw drst W30 t (drcnt s) <= MONTH_CAP /\
               cntw drst W365 t (drcnt s) <= YEAR_CAP) /\
    (forall t, cntw snd W30 t (droff s) <= REFUND_MAX) /\
    (forall t, cntw drst W30 t (dr_slot (drcnt s)) <= 1) /\
    (forall p, In p (droff s) -> drsalt (fst p) <> None) /\
    (forall r v, In r (drcnt s) -> drsalt r = Some v -> dr_stays (droff s) (drst r)) /\
    (DRSched s -> forall r, In r (drcnt s) -> drsalt r = None) /\
    cntw drst DAY (drclock s) (drcnt s ++ map fst (droff s)) <= DAY_CAP + REFUND_MAX /\
    cntw drst W30 (drclock s) (drcnt s ++ map fst (droff s)) <= MONTH_CAP + REFUND_MAX) /\
  (* Part 22 *)
  (forall kdf : nat * nat -> nat, (forall a b, kdf a = kdf b -> a = b) ->
    (forall tr22 tr22', let c := scrun tr22 in let c' := scrun tr22' in
       sse c < sse c' \/ sepoch c < sepoch c' -> kdf (sepoch c', sse c') <> kdf (sepoch c, sse c)) /\
    (forall tr22 fresh t, let c := scrun tr22 in
       (fresh = true \/ exists t0, slapse c = Some t0 /\ t0 + HOUR < Nat.max (sclock c) t) ->
       sse (scstep c (SCLease fresh t)) = S (sse c)) /\
    (forall c ev, sepoch c <= sepoch (scstep c ev) /\ sse c <= sse (scstep c ev)) /\
    (forall c t, sepoch (scstep c (SCCut t)) = S (sepoch c))) /\
  (* Part 23 *)
  (forall tr23, vview (vrun true tr23) = vview (vrun false tr23) /\
                option_map snd (vcut (vrun true tr23)) = option_map snd (vcut (vrun false tr23))).
Proof.
  intros cfgs H tr HH F.
  destruct (finv_reach cfgs tr) as [[LT [LW [LA [LF [LN LN']]]]] [I [K R]]]. fold F in LT, LW, LA, LF, LN, LN', I, K, R.
  assert (Lg : forall d r, In r (cuts (devs F d)) -> cwide r = true -> clasting r = true ->
                 exists e, In e (flog F) /\ ekind e = EKCut /\ emsg e = csrc r).
  { intros d r Hr Hw Hl. destruct (inv_rec _ _ (I d) r Hr) as (_ & _ & R3 & _).
    apply in_log_sound. exact (K d r Hr (R3 Hw Hl)). }
  repeat match goal with |- _ /\ _ => split end.
  (* Part 1 *)
  - intros d o t c. destruct (part1_cut (cfgs d) o (devs F d) t c (I d)) as (E1 & E2 & E3 & _ & _ & E6). auto.
  - intros d o t k sc. destruct (part1_stop (cfgs d) o (devs F d) t k sc) as (E1 & E2 & _ & E4). auto.
  (* Part 2 *)
  - intros d r Hr B. destruct (inv_rec _ _ (I d) r Hr) as (R1 & R2 & _). split; auto.
    intro Hb; apply R2; auto.
  (* Part 3 *)
  - intros d k r1 r2 H1 H2 L1 L2. apply (inv_pos_uniq _ _ (I d)); auto. apply (inv_luw _ _ (I d) k); auto.
  - intros d k a. apply part3_lasting_per_30_days.
  - intros d r t Hr Hw Hf. unfold in_force in Hf. destruct (clasting r) eqn:Hl.
    + right. apply Lg with (d := d); auto.
    + left. simpl in Hf. apply Nat.ltb_lt in Hf. exact Hf.
  - intros d t. apply (inv_urec_win _ _ (I d)).
  - intros d r Hr Hw Hl. apply (inv_ulink _ _ (I d)); auto.
  (* Part 4 *)
  - intros k a. apply budget_split, LW.
  - exact Lg.
  (* Part 5 *)
  - intros d r Hr. destruct (inv_rec _ _ (I d) r Hr) as (_ & _ & _ & R4 & _ & _).
    destruct (clasting r) eqn:Hl.
    + right. destruct (cwide r) eqn:Hw.
      * left. split; auto. split; auto. intros o t ps Hk.
        apply (part5_root_lifts (cfgs d) o (devs F d) t r ps (I d)); auto.
      * right. destruct (crole r) eqn:Hr';
          try (exfalso; assert (true = false) by (apply R4; [discriminate | reflexivity | reflexivity]); discriminate).
        -- left. split; auto. split; auto. intros o t. apply (part5_owner_lift (cfgs d) o (devs F d) t r (I d)); auto.
        -- right. destruct cool.
           ++ right. split; auto. split; auto. intros o t t' Ht.
              apply (part5_sys_held (cfgs d) o (devs F d) t t' r (I d)); auto.
           ++ left. split; auto. split; auto. intros o t. apply (part5_sys_lift (cfgs d) o (devs F d) t r (I d)); auto.
    + left. split; auto. split; [apply (inv_heard _ _ (I d)); auto|].
      intros t' Ht. unfold in_force. rewrite Hl. simpl. apply Nat.ltb_ge. exact Ht.
  - intros d o t l rs Hp Hi. apply (part5_fewer_cannot_lift (cfgs d) o (devs F d) t l rs Hp).
    pose proof (shares_incl _ _ Hi). lia.
  - intros d o t ct Hi. apply part5_fewer_cannot_certify. pose proof (shares_incl _ _ Hi). lia.
  (* Part 6 *)
  - intro d. apply (inv_ring_win _ _ (I d)).
  - intros d r Hr Hc. apply (inv_ring_link _ _ (I d)); auto.
  - intros d p Hp. apply (inv_ring_time _ _ (I d)); auto.
  - intros d o t m. apply (inv_ring_win _ _ (inv_step (cfgs d) o (devs F d) t m (I d))).
  (* Part 7 *)
  - intros d o t c Hr. apply part7_dstep; auto.
  - intros d o t x b. apply part7_dstep_self.
  (* Part 8 *)
  - intros pre e post E G g Hg Sz. apply (part8_entry (flog F) pre e post LA E G g Hg Sz).
  (* Part 9 *)
  - intros pre e post E Kd. apply (part9_entry (flog F) pre e post LA E Kd).
  - intros t kd c rch Kd. apply part9_log_first; auto.
  (* Part 10 *)
  - intros pre e post E Kd P. apply (part10_entry (flog F) pre e post LA E Kd P).
  - exact LN.
  - exact LN'.
  - apply firsts_nodup.
  (* Part 11 *)
  - intros d o t m r Hr Fr G.
    destruct (part11_step (cfgs d) o (devs F d) t m r (I d) Hr Fr G) as [A | [B | C]]; [left; exact A | right; left | right; right; exact C].
    destruct B as (l & rs & E1 & E2 & E3 & E4). exists l, rs. split; [exact E1|]. split; [exact E2|].
    split; [apply frost_unforgeable; exact E3 | exact E4].
  (* Part 12 *)
  - intros d r Hr Hb Ho. pose proof (R d r Hr) as S. unfold staged_by in S.
    unfold cscope in Hb. rewrite Ho, Hb in S. simpl in S. apply negb_false_iff, Nat.ltb_lt in S. exact S.
  - intros pre e post st res E Kd. apply (part12_entry (flog F) pre e post st res LA E Kd).
  (* Part 11, safety cuts *)
  - exact part11_safety.
  (* Part 16 *)
  - exact part16.
  (* Part 17 *)
  - exact part17_device.
  - exact part17_log.
  (* Part 19 *)
  - exact part19.
  (* Part 20 *)
  - exact part20.
  (* Part 21 *)
  - exact part21.
  (* Part 22 *)
  - exact part22.
  (* Part 23 *)
  - exact part23.
Qed.

End Sannata.

(* ------------------------------------------------------------------ *)
(* The FROST premises can hold together: a model of them.               *)

Definition frost_model (ps : list nat) : bool := ROOT_K <=? shares_count ps.

Lemma frost_model_ok :
  (forall ps, frost_model ps = true -> ROOT_K <= shares_count ps) /\
  (forall ps, ROOT_K <= shares_count ps -> frost_model ps = true).
Proof. split; intros ps H; unfold frost_model in *; [apply Nat.leb_le in H | apply Nat.leb_le]; exact H. Qed.

Definition ex_cfg : Config := mkConfig 0 0 [] true 99 50 51 52 53 false false [(1, [SAll]); (2, [SAll])] 300 54.
Definition ex_bucket (k x d : nat) : nat := 0.
Definition ex_exempt (k : nat) : bool := false.

(* ------------------------------------------------------------------ *)
(* The model is not empty: a short trace through it (time unit: one hour). *)

(* Authority 1 logs a hard broadcast and sends it; it lasts on device 0, as controlled. Its second
   broadcast in 30 days is refused by the log (CC 4.6 rule 4) and recorded as a refused attempt, so it
   reaches device 0 unlogged and is only provisional (API 7.4 rule 10.3). *)
Definition ex_w1 : CutMsg := mkCut 11 1 BrainOff Hard SAll None true None.
Definition ex_w2 : CutMsg := mkCut 12 1 BrainOff Soft SAll None true None.
Definition ex_run : Fleet :=
  frun 1 frost_model ex_bucket ex_exempt (fun _ _ => 0) (fun _ => ex_cfg) fleet_init
       [ELog 0 EKCut ex_w1 []; EDev 0 1 (MCut ex_w1); ELog 2 EKCut ex_w2 []; EDev 0 3 (MCut ex_w2)].
Definition ex_dev : DevState := devs ex_run 0.

Example sanity_trace :
  map ekind (flog ex_run) = [EKAttempt false true; EKCut; EKAttempt false false] /\
  map (fun r => (cid r, cwide r, clasting r, clogged r, ccat r)) (cuts ex_dev)
    = [(12, true, false, false, Soft); (11, true, true, true, Controlled)] /\
  map (fun r => in_force 1 30 r) (cuts ex_dev) = [false; true] /\
  map snd (ring ex_dev) = [3; 1] /\ map snd (urec ex_dev) = [3].
Proof. vm_compute. repeat split; reflexivity. Qed.

(* Five of the nine shares lift the lasting cut; four do not. *)
Definition ex_rec : CutRec := nth 1 (cuts ex_dev) (nth 0 (cuts ex_dev) (mkRec 0 ex_w1 RNone BrainOff Soft false false false false false 0 [] 0)).
Example sanity_five_lift :
  map cid (cuts (dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) ex_dev 4 (MLift (five_lift 1 ex_dev ex_rec [0; 1; 2; 3; 4])))) = [12] /\
  map cid (cuts (dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) ex_dev 4 (MLift (five_lift 1 ex_dev ex_rec [0; 1; 2; 3])))) = [12; 11].
Proof. vm_compute. split; reflexivity. Qed.

(* Under a root, the Command Center's cut of one device lapses after a day, and a second one from the
   same key within 30 days is refused (API 7.4 rule 10.5). Its Lift by the lift key and the owner is held
   for the cooling-off and acts only once the hour has passed (rule 13.1). *)
Definition ex_cc1 : CutMsg := mkCut 7 50 BrainOff Hard (SDevice 0) (Some 0) false None.
Definition ex_cc2 : CutMsg := mkCut 8 50 BrainOff Hard (SDevice 0) (Some 0) false None.
Definition ex_cc_dev : DevState :=
  dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false)
        (dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) init_state 0 (MCut ex_cc1)) 1 (MCut ex_cc2).
Definition ex_cc_lift : LiftMsg := mkLift 7 (SDevice 0) 0 (ByKey 51 true 0).
Definition ex_cc_held : DevState := dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) ex_cc_dev 2 (MLift ex_cc_lift).
Example sanity_cc_cut_lapses :
  map (fun r => (cid r, crole r, cwide r, clasting r)) (cuts ex_cc_dev) = [(7, RCC, false, false)] /\
  map (in_force 1 24) (cuts ex_cc_dev) = [false] /\
  map cid (cuts ex_cc_held) = [7] /\ length (held ex_cc_held) = 1 /\
  map cid (cuts (dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) ex_cc_held 2 (MApply 7))) = [7] /\
  map cid (cuts (dstep 1 frost_model ex_bucket ex_cfg (fun _ _ => false) ex_cc_held 3 (MApply 7))) = [].
Proof. vm_compute. repeat split; reflexivity. Qed.

About sannata_bounded_harm.
Print Assumptions sannata_bounded_harm.
