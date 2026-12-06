-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Log
/-!
# Sannata part 4: the limits across the fleet, counted on the log

A device sees only its own cuts, so the limit across devices is not in the
device judge: the Command Center and every witness count it on the public
log (HEART Command Center 1.0, Section 4.6 rule 4; Section 6.2 rules 4, 5
and 7). This file is a small model of that counting, separate from the
device model, and proves the limit from the rule.

The rule (4.6 rule 4): for each authority key, the Command Center and every
witness take its `cut` entries whose `at` lies in the last 30 days,
confirmed or not, lifted or not: a broadcast (no `system`) weighs 100, a cut
that names a `system` weighs 1, and the sum may not exceed 100; an entry
beyond that is refused. Section 6.2 rule 5: an entry's `at` is never
earlier than the entry before it (the log stamps it, the witnesses check
it). Section 6.2 rule 7 and API 7.4 rule 16: a head counts on a device only
with more than half of the witnesses plus `maxDishonest`.

Here a log entry is a cut (its key, `at`, ID, broadcast or not) or a
confirmation; confirmations and the other kinds do not change the count.
-/
namespace HeartProofs.Props.Fleet
open HeartProofs.Switch

/-- 30 days in milliseconds (4.6 rule 4, "the last 30 days"). -/
def WINDOW_MS : Nat := 30 * 24 * 3600000
/-- The sum each authority key may reach (4.6 rule 4). -/
def LIMIT : Nat := 100
/-- A broadcast weighs 100, a cut that names a system 1 (4.6 rule 4). -/
def BROADCAST_WEIGHT : Nat := 100

inductive Entry where
  | cut (key : String) (at_ : Nat) (id : String) (broadcast : Bool)
  | confirm (key : String) (at_ : Nat) (target : String)

def Entry.at_ : Entry → Nat
  | .cut _ a _ _ => a
  | .confirm _ a _ => a

def weight (broadcast : Bool) : Nat := if broadcast then BROADCAST_WEIGHT else 1

/-- The weight of one entry for `key` in the window ending at `t`, `(t - 30 days, t]`. -/
def inWindow (key : String) (t : Nat) : Entry → Nat
  | .cut k a _ b => if k == key && t < a + WINDOW_MS && a ≤ t then weight b else 0
  | .confirm .. => 0

/-- The sum the rule takes for `key` over the window ending at `t`. -/
def windowSum (log : List Entry) (key : String) (t : Nat) : Nat := (log.map (inWindow key t)).sum

/-- The check the Command Center and an honest witness make before taking
an entry (4.6 rule 4; 6.2 rule 5). -/
def takes (log : List Entry) (e : Entry) : Bool :=
  log.all (fun x => x.at_ ≤ e.at_) &&
  match e with
  | .cut k a _ b => windowSum log k a + weight b ≤ LIMIT
  | .confirm .. => true

/-- Logs built by taking entries one by one. -/
inductive Built : List Entry → Prop
  | nil : Built []
  | snoc {log : List Entry} {e : Entry} : Built log → takes log e = true → Built (log ++ [e])

theorem sum_le_sum {l : List Entry} {f g : Entry → Nat} (h : ∀ x ∈ l, f x ≤ g x) :
    (l.map f).sum ≤ (l.map g).sum := by
  induction l with
  | nil => simp
  | cons x l ih =>
    simp only [List.map_cons, List.sum_cons]
    have := h x List.mem_cons_self
    have := ih (fun y hy => h y (List.mem_cons_of_mem x hy))
    omega

/-- The invariant: in a log the checker built, every key's sum over every
30-day window is at most 100. -/
theorem built_limit {log : List Entry} (h : Built log) : ∀ k t, windowSum log k t ≤ LIMIT := by
  induction h with
  | nil => intro k t; simp [windowSum, LIMIT]
  | @snoc log e hb ht ih =>
    intro k t
    simp only [takes, Bool.and_eq_true, List.all_eq_true, decide_eq_true_eq] at ht
    obtain ⟨hord, hlim⟩ := ht
    unfold windowSum at ih ⊢
    rw [List.map_append, List.sum_append]
    cases e with
    | confirm => simp [inWindow]; exact ih k t
    | cut k' a id b =>
      simp at hlim
      simp only [List.map_cons, List.map_nil, List.sum_cons, List.sum_nil, Nat.add_zero]
      by_cases hin : (k' == k && t < a + WINDOW_MS && a ≤ t) = true
      · -- The new entry is in this window: every counted old entry is in its own window.
        simp only [inWindow, hin, ↓reduceIte]
        simp only [Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at hin
        obtain ⟨⟨hk, ht1⟩, ht2⟩ := hin
        subst hk
        have hsub : (log.map (inWindow k' t)).sum ≤ (log.map (inWindow k' a)).sum := by
          apply sum_le_sum
          intro x hx
          cases x with
          | confirm => simp [inWindow]
          | cut k'' a' id' b' =>
            have hle : a' ≤ a := hord _ hx
            simp only [inWindow]
            split
            · rename_i hx'
              simp only [Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at hx'
              have : (k'' == k' && a < a' + WINDOW_MS && a' ≤ a) = true := by
                simp only [Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq]
                exact ⟨⟨hx'.1.1, by omega⟩, hle⟩
              simp [this]
            · simp
        unfold windowSum at hlim
        omega
      · have hin' : (k' == k && t < a + WINDOW_MS && a ≤ t) = false := by simpa using hin
        simp only [inWindow, hin', Bool.false_eq_true, ↓reduceIte, Nat.add_zero]; exact ih k t

/-- The cut entries of `key` with `at` in `(t - 30 days, t]`, broadcasts (`b`) or not. -/
def counted (key : String) (t : Nat) (b : Bool) : List Entry → Nat
  | [] => 0
  | .cut k a _ b' :: rest =>
    (if k == key && t < a + WINDOW_MS && a ≤ t then (if b' == b then 1 else 0) else 0) + counted key t b rest
  | .confirm .. :: rest => counted key t b rest

theorem sum_counted (l : List Entry) (key : String) (t : Nat) :
    (l.map (inWindow key t)).sum = BROADCAST_WEIGHT * counted key t true l + counted key t false l := by
  induction l with
  | nil => simp [counted]
  | cons x l ih =>
    cases x with
    | confirm => simp only [List.map_cons, List.sum_cons, counted, inWindow, ih]; omega
    | cut k a id b =>
      simp only [List.map_cons, List.sum_cons, counted, inWindow, ih]
      split
      · cases b <;> simp [weight, BROADCAST_WEIGHT] <;> omega
      · simp [BROADCAST_WEIGHT]

/-- Sannata part 4 (4.6 rule 4): in any 30 days, the cuts of one authority
key on a log the checker built, confirmed or not, reach at most one
broadcast or at most 100 single devices, never a broadcast and a single
device both. -/
theorem fleet_limit {log : List Entry} (h : Built log) (k : String) (t : Nat) :
    BROADCAST_WEIGHT * counted k t true log + counted k t false log ≤ LIMIT ∧ counted k t true log ≤ 1 ∧
      counted k t false log ≤ LIMIT ∧ (counted k t true log = 1 → counted k t false log = 0) := by
  have hsum := built_limit h k t
  unfold windowSum at hsum
  rw [sum_counted] at hsum
  simp only [BROADCAST_WEIGHT, LIMIT] at hsum ⊢
  refine ⟨hsum, ?_, ?_, ?_⟩ <;> omega

-- ---------------------------------------------------------------- the witnesses

/-- Rule 16 and 6.2 rule 7: a head counts with `quorum n f min` signatures
from distinct pinned witnesses. If at most `f` of the `n` witnesses are
dishonest, every head that counts carries an honest witness's signature,
so it passed an honest witness's check. -/
theorem quorum_has_honest (n f min signers dishonestSigners : Nat) (hd : dishonestSigners ≤ f)
    (hs : signers ≥ quorum n f min) (hn : signers ≤ n) :
    signers - dishonestSigners ≥ 1 := by
  unfold quorum at hs
  have : signers ≥ (n + f) / 2 + 1 := Nat.le_trans (Nat.le_trans (Nat.le_max_left _ _) (Nat.le_max_left _ _)) hs
  omega

-- ================================================================ the ledger
/-!
## Parts 8 to 10, and the log half of part 12: the ledger

The Command Center counts every budget on the log (HEART Command Center 1.0,
Section 4.6 rules 4, 10 and 11; Section 6.1 rule 5; Section 6.2 rules 4, 5
and 9). The model below is the ledger: one entry kind per thing the rules
count, each with the members the counting reads.

* `cut` and `confirm`: an applied cut or confirmation, with its key, its
  `at`, its weight (100 for a broadcast or a broad cut, 1 per `system`), its
  reach in each group and, for a cut, the Command Center's count of each
  group when it logged it.
* `attempt`: every request the Command Center judges, written before its
  verdict (6.1 rule 5), with the key charged, the weight, whether it asked
  for a cut or a confirmation, and whether it was accepted.
* `step`: a broad cut's `rollout` entry for step 2 or 3, with its reach and
  counts as a cut has, and the key that signed its `resume`, if any.
* `halt`, `census` (each listed group's count; `none` for a group the
  census does not list) and `cert` (a certificate for `cut`
  or `wide-cut`, with its holder organisation).

`LBuilt` is the log the Command Center builds while it keeps its rules, as
every witness checks them. Rule 4: a request is written as an `attempt`
first; it is applied only when the key's applied cuts and confirmations and
its refused attempts in the last 30 and 365 days, with this one, weigh at
most 100 and 300, a tenth of each during its first 90 days; a refused
attempt is never refused for its weight. Rule 10: a cut or step reaches at
most a group's cap in each window. Rule 11: at most 2 new keys per holder
and 6 in all per 30 days. 6.2 rule 5: no entry is dated before an earlier
one.

Choices where the standard leaves room:
* A key's 90 days count from its first `cert` entry in the log before the
  request. A pinned authority's `since` and the root key are outside the
  log: their keys are never on probation here.
* An accepted attempt is followed by its `cut` or `confirm` entry, which is
  what is charged; the attempt itself is charged only when refused, so no
  request is charged twice (the Command Center's own counting).
* The Command Center's counts of a group (`census`, the count when it logs)
  and of each cut's reach are taken as true, as the standard says they must
  be until witnesses can check them.
* Group caps are stated at each entry, when the Command Center applies
  them, with the group's size then. A group that later shrinks may hold
  more of its devices cut than its new cap allows: the caps limit what can
  be added, never what was done.
* A group has a cap only while its size is 100 or more (the owner's
  decision of 22 November 2026); a smaller group is protected by each
  device's own cap (part 6).
-/

/-- 24 hours, 30 days, 365 days and 90 days, in milliseconds. -/
def DAY_MS : Nat := 24 * 3600000
def MONTH_MS : Nat := 30 * DAY_MS
def YEAR_MS : Nat := 365 * DAY_MS
def PROBATION_MS : Nat := 90 * DAY_MS
/-- 30 minutes: the spacing of the steps of a broad cut (4.7 rule 1). -/
def STEP_GAP_MS : Nat := 30 * 60000

/-- The windows of a group's cap (4.6 rule 10). -/
inductive Win where
  | day
  | month
  | year

def Win.ms : Win → Nat
  | .day => DAY_MS
  | .month => MONTH_MS
  | .year => YEAR_MS

/-- A group's share in per cent: 2 % a day, 6 % in 30 days, 20 % in 365 days. -/
def Win.share : Win → Nat
  | .day => 2
  | .month => 6
  | .year => 20

/-- A group's cap: its size times the share, rounded down. Only groups of
100 or more have one. -/
def groupCap (w : Win) (size : Nat) : Nat := size * w.share / 100

/-- The smallest group with a cap (4.6 rule 10). -/
def CAPPED_MIN : Nat := 100

/-- The windows of a key's budget (4.6 rule 4). -/
inductive KWin where
  | month
  | year

def KWin.ms : KWin → Nat
  | .month => MONTH_MS
  | .year => YEAR_MS

/-- A key's budget: 100 in 30 days, 300 in 365 days. -/
def KWin.limit : KWin → Nat
  | .month => 100
  | .year => 300

/-- A ledger entry. -/
inductive LEntry where
  | cut (key role id : String) (at_ weight : Nat) (reach count : String → Nat)
  | confirm (key : String) (at_ weight : Nat)
  | attempt (key : String) (at_ weight : Nat) (forCut accepted : Bool)
  | step (key role id : String) (n at_ : Nat) (reach count : String → Nat) (resume : Option String)
  | halt (key id : String) (at_ : Nat)
  | census (at_ : Nat) (count : String → Option Nat)
  | cert (key holder : String) (at_ : Nat)

def LEntry.at_ : LEntry → Nat
  | .cut _ _ _ a _ _ _ => a
  | .confirm _ a _ => a
  | .attempt _ a _ _ _ => a
  | .step _ _ _ _ a _ _ _ => a
  | .halt _ _ a => a
  | .census a _ => a
  | .cert _ _ a => a

/-- The sum of `v` over the entries with `at` in `(t - W, t]`. -/
def wsum (v : LEntry → Nat) (W t : Nat) (l : List LEntry) : Nat :=
  (l.map fun x => if t < x.at_ + W ∧ x.at_ ≤ t then v x else 0).sum

/-- The roles outside every group cap: the owner, the device itself, the root. -/
def exemptRole (role : String) : Bool := role == "owner" || role == "system" || role == "root"

/-- The roles outside every key budget: the owner and the device itself. -/
def ownRole (role : String) : Bool := role == "owner" || role == "system"

/-- An applied cut or confirmation charged to a key: its key, `at` and weight. -/
def appliedOf : LEntry → Option (String × Nat × Nat)
  | .cut k role _ a w _ _ => if ownRole role then none else some (k, a, w)
  | .confirm k a w => some (k, a, w)
  | _ => none

/-- What an entry charges key `k`: an applied cut or confirmation, or a refused attempt at either. -/
def chargeApplied (k : String) (x : LEntry) : Nat :=
  match appliedOf x with
  | some (k', _, w) => if k' == k then w else 0
  | none => 0

def chargeRefused (k : String) : LEntry → Nat
  | .attempt k' _ w fc acc => if k' == k && fc && !acc then w else 0
  | _ => 0

def charge (k : String) (x : LEntry) : Nat := chargeApplied k x + chargeRefused k x

/-- What key `k` spent in the window `(t - W, t]`. -/
def spent (k : String) (W t : Nat) (l : List LEntry) : Nat := wsum (charge k) W t l

/-- The time of key `k`'s first certificate in the log. -/
def firstCert (l : List LEntry) (k : String) : Option Nat :=
  (l.find? fun x => match x with | .cert k' _ _ => k' == k | _ => false).map LEntry.at_

/-- A key is on probation for 90 days from its first certificate. -/
def onProbation (l : List LEntry) (k : String) (t : Nat) : Bool :=
  match firstCert l k with
  | some f => decide (t < f + PROBATION_MS)
  | none => false

/-- A key's budget at `t`: a tenth on probation. -/
def budget (l : List LEntry) (k : String) (t : Nat) (w : KWin) : Nat :=
  if onProbation l k t then w.limit / 10 else w.limit

/-- What an entry adds to group `g`: the reach of a cut or step whose role the caps count. -/
def reachOf (g : String) : LEntry → Nat
  | .cut _ role _ _ _ r _ => if exemptRole role then 0 else r g
  | .step _ role _ _ _ r _ _ => if exemptRole role then 0 else r g
  | _ => 0

/-- The Command Center's count of group `g` when it logged the entry. -/
def countOf (g : String) : LEntry → Nat
  | .cut _ _ _ _ _ _ c => c g
  | .step _ _ _ _ _ _ c _ => c g
  | _ => 0

/-- The smaller of `m` and a census count; a census that does not list the
group leaves `m`. -/
def cmin (m : Nat) : Option Nat → Nat
  | some n => min m n
  | none => m

/-- A group's size at `t`: the smallest of its counts in the census entries
of the last 30 days that list it, and its count now (4.6 rule 10, with the
owner's decision of 23 November 2026). A census that does not list the
group does not count as 0, so a new group is capped from the start. -/
def sizeAt (l : List LEntry) (g : String) (t now : Nat) : Nat :=
  l.foldl (fun m x => match x with
    | .census a c => if t ≤ a + MONTH_MS ∧ a ≤ t then cmin m (c g) else m
    | _ => m) now

/-- The key-budget check of a request (4.6 rule 4; 6.2 rule 4). -/
def keyOk (l : List LEntry) (k : String) (t w : Nat) : Prop :=
  ∀ kw : KWin, spent k kw.ms t l + w ≤ budget l k t kw

/-- The group-cap check of a cut or step (4.6 rule 10), for every group of
100 or more. -/
def groupOk (l : List LEntry) (e : LEntry) : Prop :=
  ∀ g (w : Win), CAPPED_MIN ≤ sizeAt l g e.at_ (countOf g e) →
    wsum (reachOf g) w.ms e.at_ l + reachOf g e ≤ groupCap w (sizeAt l g e.at_ (countOf g e))

/-- The new certificates, in log order: each the first `cert` entry for its key. -/
def newCertsAux (pre : List LEntry) : List LEntry → List LEntry
  | [] => []
  | x :: xs =>
    (match x with
     | .cert k _ _ => if firstCert pre k = none then [x] else []
     | _ => []) ++ newCertsAux (pre ++ [x]) xs

def newCerts (l : List LEntry) : List LEntry := newCertsAux [] l

def holderIs (o : String) : LEntry → Nat
  | .cert _ o' _ => if o' == o then 1 else 0
  | _ => 0

/-- No entry dated before an earlier one (6.2 rule 5). -/
def Ordered (l : List LEntry) (a : Nat) : Prop := ∀ x ∈ l, x.at_ ≤ a

/-- The entries the Command Center may write without a check. -/
def free : LEntry → Bool
  | .attempt .. => true
  | .halt .. => true
  | .census .. => true
  | _ => false

/-- The ledger the Command Center builds while it keeps its rules. -/
inductive LBuilt : List LEntry → Prop
  | nil : LBuilt []
  | free {l : List LEntry} {x : LEntry} : LBuilt l → Ordered l x.at_ → free x = true → LBuilt (l ++ [x])
  | cut {l : List LEntry} {k role id : String} {a w : Nat} {r c : String → Nat} :
      LBuilt l → Ordered l a → (ownRole role = false → keyOk l k a w) →
      groupOk l (.cut k role id a w r c) →
      LBuilt (l ++ [.attempt k a w true true, .cut k role id a w r c])
  | confirm {l : List LEntry} {k : String} {a w : Nat} :
      LBuilt l → Ordered l a → keyOk l k a w →
      LBuilt (l ++ [.attempt k a w true true, .confirm k a w])
  | step {l : List LEntry} {e : LEntry} {k role id : String} {n a : Nat} {r c : String → Nat}
      {res : Option String} : e = .step k role id n a r c res →
      LBuilt l → Ordered l a → groupOk l e → LBuilt (l ++ [e])
  | cert {l : List LEntry} {k o : String} {a : Nat} :
      LBuilt l → Ordered l a →
      (firstCert l k = none →
        wsum (holderIs o) MONTH_MS a (newCerts l) + 1 ≤ 2 ∧ wsum (fun _ => 1) MONTH_MS a (newCerts l) + 1 ≤ 6) →
      LBuilt (l ++ [.cert k o a])

-- ---------------------------------------------------------------- sums over windows

theorem wsum_nil (v : LEntry → Nat) (W t : Nat) : wsum v W t [] = 0 := by simp [wsum]

theorem wsum_append (v : LEntry → Nat) (W t : Nat) (l m : List LEntry) :
    wsum v W t (l ++ m) = wsum v W t l + wsum v W t m := by
  simp [wsum, List.map_append, List.sum_append]

theorem wsum_single (v : LEntry → Nat) (W t : Nat) (x : LEntry) :
    wsum v W t [x] = if t < x.at_ + W ∧ x.at_ ≤ t then v x else 0 := by simp [wsum]

theorem wsum_zero {v : LEntry → Nat} (W t : Nat) {l : List LEntry} (h : ∀ x ∈ l, v x = 0) : wsum v W t l = 0 := by
  induction l with
  | nil => rfl
  | cons x l ih =>
    have := h x List.mem_cons_self
    have h2 := ih (fun y hy => h y (List.mem_cons_of_mem x hy))
    rw [show x :: l = [x] ++ l from rfl, wsum_append, wsum_single, h2]; simp [this]

theorem wsum_add (f g : LEntry → Nat) (W t : Nat) (l : List LEntry) :
    wsum (fun x => f x + g x) W t l = wsum f W t l + wsum g W t l := by
  induction l with
  | nil => simp [wsum]
  | cons x l ih =>
    rw [show x :: l = [x] ++ l from rfl, wsum_append, wsum_append, wsum_append, ih,
      wsum_single, wsum_single, wsum_single]
    split <;> omega

/-- A window ending at `t ≥ a` holds, of the entries dated at most `a`, only
ones the window ending at `a` holds too. -/
theorem wsum_shift {v : LEntry → Nat} {W a t : Nat} {l : List LEntry} (hord : Ordered l a) (hat : a ≤ t) :
    wsum v W t l ≤ wsum v W a l := by
  unfold wsum
  apply sum_le_sum_gen
  intro x hx
  have := hord x hx
  by_cases h1 : t < x.at_ + W ∧ x.at_ ≤ t
  · have h2 : a < x.at_ + W ∧ x.at_ ≤ a := ⟨by omega, this⟩
    simp [h1, h2]
  · simp [h1]
where
  sum_le_sum_gen {l : List LEntry} {f g : LEntry → Nat} (h : ∀ x ∈ l, f x ≤ g x) :
      (l.map f).sum ≤ (l.map g).sum := by
    induction l with
    | nil => simp
    | cons x l ih =>
      simp only [List.map_cons, List.sum_cons]
      have := h x List.mem_cons_self
      have := ih (fun y hy => h y (List.mem_cons_of_mem x hy))
      omega

/-- Lists checked entry by entry: each new entry is dated no earlier than the
others, and adds nothing to `v` or keeps the sum in its window within `L` of
it. -/
inductive Checked (v L : LEntry → Nat) (W : Nat) : List LEntry → Prop
  | nil : Checked v L W []
  | snoc {l : List LEntry} {e : LEntry} : Checked v L W l → Ordered l e.at_ →
      (v e = 0 ∨ wsum v W e.at_ l + v e ≤ L e) → Checked v L W (l ++ [e])

/-- In a checked list, the sum over any window is 0 or within `L` of one of
the entries in that window. -/
theorem checked_bound {v L : LEntry → Nat} {W : Nat} (_hW : 0 < W) {l : List LEntry} (h : Checked v L W l) :
    ∀ t, wsum v W t l = 0 ∨ ∃ x ∈ l, t < x.at_ + W ∧ x.at_ ≤ t ∧ wsum v W t l ≤ L x := by
  induction h with
  | nil => intro t; left; rfl
  | @snoc l e _ hord hchk ih =>
    intro t
    rw [wsum_append, wsum_single]
    by_cases hin : (t < e.at_ + W ∧ e.at_ ≤ t) ∧ v e ≠ 0
    · obtain ⟨⟨h1, h2⟩, hv⟩ := hin
      have hc : wsum v W e.at_ l + v e ≤ L e := by
        rcases hchk with h | h
        · exact absurd h hv
        · exact h
      have hs := wsum_shift (v := v) (W := W) hord h2
      right
      refine ⟨e, by simp, h1, h2, ?_⟩
      simp only [h1, h2, and_self, ↓reduceIte]
      omega
    · have hz : (if t < e.at_ + W ∧ e.at_ ≤ t then v e else 0) = 0 := by
        by_cases h1 : t < e.at_ + W ∧ e.at_ ≤ t
        · simp only [h1, and_self, ↓reduceIte]; exact Classical.byContradiction fun hne => hin ⟨h1, hne⟩
        · simp [h1]
      rw [hz, Nat.add_zero]
      rcases ih t with h | ⟨x, hx, hx1, hx2, hx3⟩
      · left; exact h
      · right; exact ⟨x, List.mem_append_left _ hx, hx1, hx2, hx3⟩

/-- A checked list with one limit `L` stays within it in every window. -/
theorem checked_const {v : LEntry → Nat} {L W : Nat} (hW : 0 < W) {l : List LEntry}
    (h : Checked v (fun _ => L) W l) (t : Nat) : wsum v W t l ≤ L := by
  rcases checked_bound hW h t with h | ⟨_, _, _, _, h⟩
  · omega
  · exact h

-- ---------------------------------------------------------------- facts about the ledger

theorem ordered_append {l : List LEntry} {a : Nat} {x : LEntry} (h : Ordered l a) (hx : x.at_ ≤ a) :
    Ordered (l ++ [x]) a := by
  intro y hy
  rcases List.mem_append.mp hy with hy | hy
  · exact h y hy
  · simp at hy; subst hy; exact hx

theorem firstCert_append_nocert (l : List LEntry) (k : String) (x : LEntry)
    (hx : ∀ k' o a, x ≠ .cert k' o a) : firstCert (l ++ [x]) k = firstCert l k := by
  unfold firstCert
  rw [List.find?_append]
  cases h : l.find? (fun x => match x with | .cert k' _ _ => k' == k | _ => false) with
  | some y => simp
  | none =>
    simp only [Option.none_or]
    cases x with
    | cert k' o a => exact absurd rfl (hx k' o a)
    | _ => simp

theorem firstCert_append_some {l : List LEntry} {k : String} {f : Nat} (h : firstCert l k = some f) (m : List LEntry) :
    firstCert (l ++ m) k = some f := by
  unfold firstCert at *
  rw [List.find?_append]
  cases h' : l.find? (fun x => match x with | .cert k' _ _ => k' == k | _ => false) with
  | some y => simp [h'] at h ⊢; exact h
  | none => simp [h'] at h

theorem sizeAt_le (l : List LEntry) (g : String) (t now : Nat) : sizeAt l g t now ≤ now := by
  unfold sizeAt
  suffices ∀ (l : List LEntry) m, List.foldl (fun m x => match x with
      | .census a c => if t ≤ a + MONTH_MS ∧ a ≤ t then cmin m (c g) else m
      | _ => m) m l ≤ m from this l now
  intro l
  induction l with
  | nil => intro m; simp
  | cons x l ih =>
    intro m
    simp only [List.foldl_cons]
    refine Nat.le_trans (ih _) ?_
    cases x with
    | census a c =>
      by_cases hh : t ≤ a + MONTH_MS ∧ a ≤ t
      · simp only [hh, and_self, ↓reduceIte]
        cases c g with
        | some n => exact Nat.min_le_left _ _
        | none => exact Nat.le_refl _
      · simp only [hh, ↓reduceIte]; exact Nat.le_refl _
    | _ => exact Nat.le_refl _

theorem sizeAt_append_noncensus (l : List LEntry) (g : String) (t now : Nat) (x : LEntry)
    (hx : ∀ a c, x ≠ .census a c) : sizeAt (l ++ [x]) g t now = sizeAt l g t now := by
  unfold sizeAt
  rw [List.foldl_append]
  cases x with
  | census a c => exact absurd rfl (hx a c)
  | _ => simp

theorem groupCap_mono (w : Win) {a b : Nat} (h : a ≤ b) : groupCap w a ≤ groupCap w b := by
  unfold groupCap
  exact Nat.div_le_div_right (Nat.mul_le_mul_right _ h)

theorem newCertsAux_snoc (pre l : List LEntry) (x : LEntry) :
    newCertsAux pre (l ++ [x]) = newCertsAux pre l ++
      (match x with
       | .cert k _ _ => if firstCert (pre ++ l) k = none then [x] else []
       | _ => []) := by
  induction l generalizing pre with
  | nil => simp [newCertsAux]
  | cons y l ih =>
    simp only [List.cons_append, newCertsAux, ih, List.append_assoc, List.nil_append]

theorem newCerts_snoc (l : List LEntry) (x : LEntry) :
    newCerts (l ++ [x]) = newCerts l ++
      (match x with
       | .cert k _ _ => if firstCert l k = none then [x] else []
       | _ => []) := by
  unfold newCerts; rw [newCertsAux_snoc]; simp

theorem newCertsAux_sub (pre l : List LEntry) : ∀ x ∈ newCertsAux pre l, x ∈ l := by
  induction l generalizing pre with
  | nil => simp [newCertsAux]
  | cons y l ih =>
    intro x hx
    simp only [newCertsAux, List.mem_append] at hx
    rcases hx with hx | hx
    · cases y with
      | cert k _ _ => split at hx <;> simp_all
      | _ => simp at hx
    · exact List.mem_cons_of_mem _ (ih _ x hx)

theorem newCerts_sub (l : List LEntry) : ∀ x ∈ newCerts l, x ∈ l := newCertsAux_sub [] l

-- ---------------------------------------------------------------- every entry, with the log before it

/-- A property of every entry with the log before it. -/
def EveryEntry (Q : List LEntry → LEntry → Prop) (l : List LEntry) : Prop :=
  ∀ pre e post, l = pre ++ e :: post → Q pre e

theorem every_nil (Q : List LEntry → LEntry → Prop) : EveryEntry Q [] := by
  intro pre e post h; simp at h

theorem every_snoc {Q : List LEntry → LEntry → Prop} {l : List LEntry} {e : LEntry}
    (h : EveryEntry Q l) (he : Q l e) : EveryEntry Q (l ++ [e]) := by
  intro pre e' post hp
  rcases List.eq_nil_or_concat post with hpost | ⟨L, b, hpost⟩
  · subst hpost
    have hp' : pre ++ [e'] = l ++ [e] := by simpa using hp.symm
    obtain ⟨h1, h2⟩ := List.append_inj' hp' rfl
    simp at h2; subst h1; subst h2; exact he
  · subst hpost
    have hp' : (pre ++ e' :: L) ++ [b] = l ++ [e] := by simpa using hp.symm
    obtain ⟨h1, _⟩ := List.append_inj' hp' rfl
    exact h _ _ _ h1.symm

-- ---------------------------------------------------------------- part 9: every attempt is charged

/-- What every applied cut or confirmation satisfies: with it, its key's
applied cuts and confirmations and its refused attempts in each window
ending at it weigh at most the key's budget then. -/
def KeyQ (pre : List LEntry) (e : LEntry) : Prop :=
  ∀ k a w, appliedOf e = some (k, a, w) → ∀ kw : KWin, spent k kw.ms a (pre ++ [e]) ≤ budget pre k a kw

theorem kw_pos (kw : KWin) : 0 < kw.ms := by cases kw <;> decide

theorem charge_attempt_acc (k k' : String) (a w : Nat) : charge k (.attempt k' a w true true) = 0 := by
  simp [charge, chargeApplied, chargeRefused, appliedOf]

theorem spent_snoc_self (k : String) (W a : Nat) (hW : 0 < W) (l : List LEntry) (x : LEntry) (hx : x.at_ = a) :
    spent k W a (l ++ [x]) = spent k W a l + charge k x := by
  unfold spent; rw [wsum_append, wsum_single]
  have : a < x.at_ + W ∧ x.at_ ≤ a := ⟨by omega, by omega⟩
  simp [this]

theorem budget_snoc_attempt (l : List LEntry) (k k' : String) (a w t : Nat) (fc acc : Bool) (kw : KWin) :
    budget (l ++ [.attempt k' a w fc acc]) k t kw = budget l k t kw := by
  unfold budget onProbation
  rw [firstCert_append_nocert]; intro _ _ _ h; cases h

theorem key_inv {log : List LEntry} (h : LBuilt log) : EveryEntry KeyQ log := by
  induction h with
  | nil => exact every_nil _
  | @free l x _ _ hf ih =>
    apply every_snoc ih
    intro k a w hx
    cases x <;> simp [free, appliedOf] at hf hx
  | @cut l k role id a w r c _ hord hkey _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.cut k role id a w r c] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.cut k role id a w r c] by simp]
    refine every_snoc (every_snoc ih ?_) ?_
    · intro k' a' w' hx; simp [appliedOf] at hx
    · intro k' a' w' hx kw
      unfold appliedOf at hx
      by_cases ho : ownRole role = true
      · simp [ho] at hx
      · simp [ho] at hx
        obtain ⟨rfl, rfl, rfl⟩ := hx
        have hk := hkey (by simpa using ho) kw
        rw [spent_snoc_self k kw.ms a (kw_pos kw) _ (LEntry.cut k role id a w r c) rfl,
          spent_snoc_self k kw.ms a (kw_pos kw) l (LEntry.attempt k a w true true) rfl,
          charge_attempt_acc, budget_snoc_attempt]
        simp [charge, chargeApplied, chargeRefused, appliedOf, ho]
        exact hk
  | @confirm l k a w _ hord hkey ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.confirm k a w] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.confirm k a w] by simp]
    refine every_snoc (every_snoc ih ?_) ?_
    · intro k' a' w' hx; simp [appliedOf] at hx
    · intro k' a' w' hx kw
      simp [appliedOf] at hx
      obtain ⟨rfl, rfl, rfl⟩ := hx
      have hk := hkey kw
      rw [spent_snoc_self k kw.ms a (kw_pos kw) _ (LEntry.confirm k a w) rfl,
        spent_snoc_self k kw.ms a (kw_pos kw) l (LEntry.attempt k a w true true) rfl,
        charge_attempt_acc, budget_snoc_attempt]
      simp [charge, chargeApplied, chargeRefused, appliedOf]
      exact hk
  | @step l e k role id n a r c res he _ _ _ ih =>
    apply every_snoc ih; subst he; intro k a w hx; simp [appliedOf] at hx
  | @cert l k o a _ _ _ ih =>
    apply every_snoc ih; intro k a w hx; simp [appliedOf] at hx

/-- Sannata part 9 (4.6 rule 4; 6.1 rule 5; 6.2 rule 4): on a ledger the
Command Center built, every applied cut or confirmation of key `k`, with
`k`'s earlier applied cuts and confirmations and its refused attempts in the
30 and 365 days ending at it, weighs at most 100 and 300. The statement
names no number of keys: each key is charged for what it signed. -/
theorem attempts_charged {log : List LEntry} (h : LBuilt log) {pre post : List LEntry} {e : LEntry}
    (he : log = pre ++ e :: post) {k : String} {a w : Nat} (ha : appliedOf e = some (k, a, w)) :
    spent k MONTH_MS a (pre ++ [e]) ≤ 100 ∧ spent k YEAR_MS a (pre ++ [e]) ≤ 300 := by
  have hq := key_inv h pre e post he k a w ha
  have hb : ∀ kw : KWin, budget pre k a kw ≤ kw.limit := by
    intro kw; unfold budget; split
    · exact Nat.div_le_self _ _
    · exact Nat.le_refl _
  exact ⟨Nat.le_trans (hq .month) (hb .month), Nat.le_trans (hq .year) (hb .year)⟩

/-- Best of N (part 9): what key `k` had applied and what it had refused, in
the 30 and 365 days ending at each of its applied cuts and confirmations,
together weigh at most 100 and 300. So every refused try lowers what can
still succeed. -/
theorem best_of_n {log : List LEntry} (h : LBuilt log) {pre post : List LEntry} {e : LEntry}
    (he : log = pre ++ e :: post) {k : String} {a w : Nat} (ha : appliedOf e = some (k, a, w)) :
    wsum (chargeApplied k) MONTH_MS a (pre ++ [e]) + wsum (chargeRefused k) MONTH_MS a (pre ++ [e]) ≤ 100 ∧
    wsum (chargeApplied k) YEAR_MS a (pre ++ [e]) + wsum (chargeRefused k) YEAR_MS a (pre ++ [e]) ≤ 300 := by
  have := attempts_charged h he ha
  unfold spent charge at this
  rw [wsum_add, wsum_add] at this
  exact this

-- ---------------------------------------------------------------- part 10: probation and issuance

/-- Sannata part 10, probation (4.6 rule 4): while key `k` is within 90 days
of its first certificate, each of its applied cuts and confirmations, with
its earlier ones and its refused attempts in the windows ending at it,
weighs at most a tenth of the budget: 10 and 30. -/
theorem probation_budget {log : List LEntry} (h : LBuilt log) {pre post : List LEntry} {e : LEntry}
    (he : log = pre ++ e :: post) {k : String} {a w : Nat} (ha : appliedOf e = some (k, a, w))
    {f : Nat} (hf : firstCert pre k = some f) (hp : a < f + PROBATION_MS) :
    spent k MONTH_MS a (pre ++ [e]) ≤ 10 ∧ spent k YEAR_MS a (pre ++ [e]) ≤ 30 := by
  have hq := key_inv h pre e post he k a w ha
  have h1 := hq .month
  have h2 := hq .year
  have hon : onProbation pre k a = true := by simp [onProbation, hf, hp]
  simp only [budget, hon, ↓reduceIte, KWin.limit, KWin.ms] at h1 h2
  exact ⟨by simpa using h1, by simpa using h2⟩

theorem month_pos : 0 < MONTH_MS := by decide

theorem cert_checked {log : List LEntry} (h : LBuilt log) (o : String) :
    Checked (holderIs o) (fun _ => 2) MONTH_MS (newCerts log) ∧
    Checked (fun _ => 1) (fun _ => 6) MONTH_MS (newCerts log) := by
  have hord : ∀ {l : List LEntry} {a : Nat}, Ordered l a → Ordered (newCerts l) a :=
    fun hl x hx => hl x (newCerts_sub _ x hx)
  induction h with
  | nil => exact ⟨.nil, .nil⟩
  | @free l x _ _ hf ih =>
    rw [newCerts_snoc]; cases x <;> simp [free] at hf <;> simpa using ih
  | @cut l k role id a w r c _ _ _ _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.cut k role id a w r c] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.cut k role id a w r c] by simp,
      newCerts_snoc, newCerts_snoc]
    simpa using ih
  | @confirm l k a w _ _ _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.confirm k a w] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.confirm k a w] by simp,
      newCerts_snoc, newCerts_snoc]
    simpa using ih
  | @step l e k role id n a r c res he _ _ _ ih =>
    subst he; rw [newCerts_snoc]; simpa using ih
  | @cert l k o' a _ hl hiss ih =>
    rw [newCerts_snoc]
    simp only
    by_cases hn : firstCert l k = none
    · simp only [hn, ↓reduceIte]
      have ⟨h1, h2⟩ := hiss hn
      refine ⟨.snoc ih.1 (hord hl) ?_, .snoc ih.2 (hord hl) (Or.inr (by simpa [LEntry.at_] using h2))⟩
      by_cases ho : o' = o
      · subst ho; right; simpa [holderIs, LEntry.at_] using h1
      · left; simp [holderIs, ho]
    · simp only [hn, ↓reduceIte, List.append_nil]; exact ih

/-- Sannata part 10, issuance (4.6 rule 11; 6.2 rule 4): in any 30 days at
most 2 new keys are certified per holder organisation, and 6 in all. -/
theorem issuance_limit {log : List LEntry} (h : LBuilt log) (o : String) (t : Nat) :
    wsum (holderIs o) MONTH_MS t (newCerts log) ≤ 2 ∧ wsum (fun _ => 1) MONTH_MS t (newCerts log) ≤ 6 :=
  ⟨checked_const month_pos (cert_checked h o).1 t, checked_const month_pos (cert_checked h o).2 t⟩

-- ---------------------------------------------------------------- part 8: the group caps

/-- What every cut and step satisfies: when it reaches a group of 100 or
more, in each window ending at it, the reach of all cuts and steps the caps
count, from every key together, it included, is within the group's cap at
its size then. -/
def GroupQ (pre : List LEntry) (e : LEntry) : Prop :=
  ∀ g (w : Win), reachOf g e ≠ 0 → CAPPED_MIN ≤ sizeAt pre g e.at_ (countOf g e) →
    wsum (reachOf g) w.ms e.at_ (pre ++ [e]) ≤ groupCap w (sizeAt pre g e.at_ (countOf g e))

theorem win_pos (w : Win) : 0 < w.ms := by cases w <;> decide

theorem reach_snoc_self (g : String) (W : Nat) (hW : 0 < W) (l : List LEntry) (x : LEntry) :
    wsum (reachOf g) W x.at_ (l ++ [x]) = wsum (reachOf g) W x.at_ l + reachOf g x := by
  rw [wsum_append, wsum_single]
  have : x.at_ < x.at_ + W ∧ x.at_ ≤ x.at_ := ⟨by omega, Nat.le_refl _⟩
  simp [this]

theorem reach_attempt (g k : String) (a w : Nat) (fc acc : Bool) : reachOf g (.attempt k a w fc acc) = 0 := rfl

theorem every_ordered {log : List LEntry} (h : LBuilt log) : EveryEntry (fun pre e => Ordered pre e.at_) log := by
  induction h with
  | nil => exact every_nil _
  | @free l x _ hord _ ih => exact every_snoc ih hord
  | @cut l k role id a w r c _ hord _ _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.cut k role id a w r c] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.cut k role id a w r c] by simp]
    exact every_snoc (every_snoc ih hord) (ordered_append hord (Nat.le_refl _))
  | @confirm l k a w _ hord _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.confirm k a w] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.confirm k a w] by simp]
    exact every_snoc (every_snoc ih hord) (ordered_append hord (Nat.le_refl _))
  | @step l e k role id n a r c res he _ hord _ ih => subst he; exact every_snoc ih hord
  | @cert l k o a _ hord _ ih => exact every_snoc ih hord

theorem group_inv {log : List LEntry} (h : LBuilt log) : EveryEntry GroupQ log := by
  induction h with
  | nil => exact every_nil _
  | @free l x _ hord hf ih =>
    have hz : ∀ g, reachOf g x = 0 := by intro g; cases x <;> simp [free] at hf <;> rfl
    exact every_snoc ih (fun g w hne => absurd (hz g) hne)
  | @cut l k role id a w r c _ hord _ hgrp ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.cut k role id a w r c] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.cut k role id a w r c] by simp]
    have hs : ∀ g wn, wsum (reachOf g) wn a (l ++ [LEntry.attempt k a w true true]) =
        wsum (reachOf g) wn a l := by
      intro g wn; rw [wsum_append, wsum_single]; simp [reach_attempt]
    have hsz : ∀ g, sizeAt (l ++ [LEntry.attempt k a w true true]) g a (c g) = sizeAt l g a (c g) := by
      intro g; apply sizeAt_append_noncensus; intro _ _ h; cases h
    refine every_snoc (every_snoc ih (fun g _ hne => absurd (reach_attempt g k a w true true) hne)) ?_
    intro g wn _ hbig
    rw [reach_snoc_self _ _ (win_pos wn)]
    simp only [LEntry.at_, countOf] at hbig ⊢
    rw [hs, hsz] at *
    exact hgrp g wn hbig
  | @confirm l k a w _ hord _ ih =>
    rw [show l ++ [LEntry.attempt k a w true true, LEntry.confirm k a w] =
      (l ++ [LEntry.attempt k a w true true]) ++ [LEntry.confirm k a w] by simp]
    exact every_snoc (every_snoc ih (fun g w hne => absurd rfl hne)) (fun g w hne => absurd rfl hne)
  | @step l e k role id n a r c res he _ hord hgrp ih =>
    subst he
    refine every_snoc ih ?_
    intro g wn _ hbig
    rw [reach_snoc_self _ _ (win_pos wn)]
    exact hgrp g wn hbig
  | @cert l k o a _ hord _ ih =>
    exact every_snoc ih (fun g w hne => absurd rfl hne)

/-- Sannata part 8 (4.6 rule 10, with the owner's decision of 22 November
2026): on a ledger the Command Center built, at every cut or step that
reaches group `g` while the group's size `s` is 100 or more, the cuts and
steps of every signer but the owner, the device and the root that reached
`g` in the 24 hours, 30 days and 365 days ending there weigh at most
`⌊s · 2/100⌋`, `⌊s · 6/100⌋` and `⌊s · 20/100⌋`. The size is the smallest of
the group's counts in the censuses of the last 30 days that list it and its
count then. The sum
runs over every entry, whoever signed it, so the bound does not grow with
the number of keys. -/
theorem group_cap {log : List LEntry} (h : LBuilt log) {pre post : List LEntry} {e : LEntry}
    (he : log = pre ++ e :: post) (g : String) (hr : reachOf g e ≠ 0)
    (hbig : CAPPED_MIN ≤ sizeAt pre g e.at_ (countOf g e)) (w : Win) :
    wsum (reachOf g) w.ms e.at_ (pre ++ [e]) ≤ groupCap w (sizeAt pre g e.at_ (countOf g e)) :=
  group_inv h pre e post he g w hr hbig

theorem every_init {Q : List LEntry → LEntry → Prop} {l : List LEntry} {e : LEntry}
    (h : EveryEntry Q (l ++ [e])) : EveryEntry Q l ∧ Q l e := by
  refine ⟨fun pre e' post hl => h pre e' (post ++ [e]) (by rw [hl]; simp), h l e [] rfl⟩

/-- Any window of a list in which every entry, with the list before it,
adds nothing or keeps its own window within `L` of it, is 0 or within `L`
of one of its entries. -/
theorem every_bound_n {v L : LEntry → Nat} {W : Nat} : ∀ (n : Nat) (l : List LEntry), l.length = n →
    EveryEntry (fun pre e => Ordered pre e.at_ ∧ (v e = 0 ∨ wsum v W e.at_ (pre ++ [e]) ≤ L e)) l →
    ∀ t, wsum v W t l = 0 ∨ ∃ x ∈ l, t < x.at_ + W ∧ x.at_ ≤ t ∧ wsum v W t l ≤ L x := by
  intro n
  induction n with
  | zero => intro l hn _ t; left; rw [List.length_eq_zero_iff.mp hn]; rfl
  | succ n ihn =>
    intro l' hn h t
    rcases List.eq_nil_or_concat l' with hnil | ⟨l, e, hle⟩
    · subst hnil; left; rfl
    subst hle
    simp only [List.concat_eq_append] at hn h ⊢
    have ih := ihn l (by simp at hn; omega)
    obtain ⟨hl, hord, hchk⟩ := every_init h
    rw [wsum_append, wsum_single]
    by_cases hin : (t < e.at_ + W ∧ e.at_ ≤ t) ∧ v e ≠ 0
    · obtain ⟨⟨h1, h2⟩, hv⟩ := hin
      have hc : wsum v W e.at_ (l ++ [e]) ≤ L e := by
        rcases hchk with h | h
        · exact absurd h hv
        · exact h
      rw [wsum_append, wsum_single] at hc
      have he : e.at_ < e.at_ + W ∧ e.at_ ≤ e.at_ := ⟨by omega, Nat.le_refl _⟩
      simp only [he, and_self, ↓reduceIte] at hc
      have hs := wsum_shift (v := v) (W := W) hord h2
      right
      refine ⟨e, by simp, h1, h2, ?_⟩
      simp only [h1, h2, and_self, ↓reduceIte]
      omega
    · have hz : (if t < e.at_ + W ∧ e.at_ ≤ t then v e else 0) = 0 := by
        by_cases h1 : t < e.at_ + W ∧ e.at_ ≤ t
        · simp only [h1, and_self, ↓reduceIte]; exact Classical.byContradiction fun hne => hin ⟨h1, hne⟩
        · simp [h1]
      rw [hz, Nat.add_zero]
      rcases ih hl t with h | ⟨x, hx, hx1, hx2, hx3⟩
      · left; exact h
      · right; exact ⟨x, List.mem_append_left _ hx, hx1, hx2, hx3⟩

theorem every_bound {v L : LEntry → Nat} {W : Nat} {l : List LEntry}
    (h : EveryEntry (fun pre e => Ordered pre e.at_ ∧ (v e = 0 ∨ wsum v W e.at_ (pre ++ [e]) ≤ L e)) l) (t : Nat) :
    wsum v W t l = 0 ∨ ∃ x ∈ l, t < x.at_ + W ∧ x.at_ ≤ t ∧ wsum v W t l ≤ L x :=
  every_bound_n l.length l rfl h t

/-- Part 8 at any time: if every cut or step that reached group `g` found it
at 100 or more, then in any window the reach in `g` is 0, or at most the
group's cap for the Command Center's count of `g` at one of the cuts or
steps in that window. -/
theorem group_cap_any {log : List LEntry} (h : LBuilt log) (g : String)
    (hbig : ∀ pre e post, log = pre ++ e :: post → reachOf g e ≠ 0 →
      CAPPED_MIN ≤ sizeAt pre g e.at_ (countOf g e)) (w : Win) (t : Nat) :
    wsum (reachOf g) w.ms t log = 0 ∨
      ∃ e ∈ log, t < e.at_ + w.ms ∧ e.at_ ≤ t ∧ wsum (reachOf g) w.ms t log ≤ groupCap w (countOf g e) := by
  apply every_bound
  intro pre e post hl
  refine ⟨every_ordered h pre e post hl, ?_⟩
  by_cases hr : reachOf g e = 0
  · exact Or.inl hr
  · exact Or.inr (Nat.le_trans (group_cap h hl g hr (hbig pre e post hl hr) w)
      (groupCap_mono w (sizeAt_le _ _ _ _)))

-- ---------------------------------------------------------------- part 12, the log half: steps under witnessed heads

/-!
### The steps of a broad cut, on a log an honest witness signed

The Command Center writes any entry at any time (`WRun.write`). A witness
signs a head over the whole log at its clock `t` only when every new entry
passes its checks (6.2 rule 9), each timed from the earliest head holding
the entry it names, or from this head when none held it before. A head that
counts carries an honest witness's signature (`quorum_has_honest`), so the
heads here are the ones it signed. `hs` lists the heads, each its time and
the log size it covers.
-/

/-- The time of the earliest head holding entry `i`. -/
def firstHead (hs : List (Nat × Nat)) (i : Nat) : Option Nat :=
  (hs.find? fun p => decide (i < p.2)).map (·.1)

def isCutOf (ent : Nat → Option LEntry) (j : Nat) (c k : String) : Prop :=
  ∃ role a w r n, ent j = some (.cut k role c a w r n)
def isStepOf (ent : Nat → Option LEntry) (j : Nat) (c k : String) (s : Nat) : Prop :=
  ∃ role a r n res, ent j = some (.step k role c s a r n res)
def isHaltOf (ent : Nat → Option LEntry) (j : Nat) (c k : String) : Prop :=
  ∃ a, ent j = some (.halt k c a)

/-- A halt of cut `c` before entry `i` with no step of `c` between them. -/
def openHalt (ent : Nat → Option LEntry) (c k : String) (h i : Nat) : Prop :=
  isHaltOf ent h c k ∧ h < i ∧ ∀ r s, h < r → r < i → ¬ isStepOf ent r c k s

/-- The witness's checks of a `rollout` entry `i` (6.2 rule 9; 4.7 rules 1
and 4), with `F j` the time it counts entry `j` first witnessed: step 2
comes 30 minutes or more after the cut, step 3 after a step 2, and the
first step after a halt carries a resume signed by the cut's signer and
comes 30 minutes or more after the halt. -/
def StepOK (F : Nat → Nat) (ent : Nat → Option LEntry) (i : Nat) : Prop :=
  ∀ k role c s a r n res, ent i = some (.step k role c s a r n res) →
    ((s = 2 ∧ (∃ j < i, isCutOf ent j c k) ∧ ∀ j < i, isCutOf ent j c k → F j + STEP_GAP_MS ≤ a) ∨
      (s = 3 ∧ ∃ j < i, isStepOf ent j c k 2 ∧ F j + STEP_GAP_MS ≤ a)) ∧
    ∀ h, openHalt ent c k h i → res = some k ∧ F h + STEP_GAP_MS ≤ a

/-- Runs of the Command Center and an honest witness. -/
inductive WRun : List LEntry → List (Nat × Nat) → Nat → Prop
  | nil : WRun [] [] 0
  | write {log : List LEntry} {hs : List (Nat × Nat)} {n : Nat} (e : LEntry) :
      WRun log hs n → WRun (log ++ [e]) hs n
  | sign {log : List LEntry} {hs : List (Nat × Nat)} {n : Nat} (t : Nat) :
      WRun log hs n → n < log.length →
      (∀ i, n ≤ i → i < log.length → StepOK (fun j => (firstHead hs j).getD t) (fun j => log[j]?) i) →
      WRun log (hs ++ [(t, log.length)]) log.length

theorem stepOK_congr {F G : Nat → Nat} {ent ent' : Nat → Option LEntry} {i : Nat}
    (hF : ∀ j < i, F j = G j) (he : ∀ j ≤ i, ent' j = ent j) (h : StepOK F ent i) : StepOK G ent' i := by
  have hc : ∀ j < i, ∀ c k, isCutOf ent' j c k ↔ isCutOf ent j c k := by
    intro j hj c k; simp only [isCutOf, he j (Nat.le_of_lt hj)]
  have hst : ∀ j < i, ∀ c k s, isStepOf ent' j c k s ↔ isStepOf ent j c k s := by
    intro j hj c k s; simp only [isStepOf, he j (Nat.le_of_lt hj)]
  have hh : ∀ h, ∀ c k, openHalt ent' c k h i → openHalt ent c k h i := by
    intro h c k ⟨⟨a, ha⟩, hlt, hno⟩
    refine ⟨⟨a, by rw [← he h (Nat.le_of_lt hlt)]; exact ha⟩, hlt, ?_⟩
    intro r s h1 h2 hs; exact hno r s h1 h2 ((hst r h2 c k s).mpr hs)
  intro k role c s a r n res hi
  obtain ⟨h1, h2⟩ := h k role c s a r n res (by rw [← he i (Nat.le_refl _)]; exact hi)
  refine ⟨?_, ?_⟩
  · rcases h1 with ⟨hs2, ⟨j, hj, hcj⟩, hall⟩ | ⟨hs3, j, hj, hsj, hle⟩
    · refine Or.inl ⟨hs2, ⟨j, hj, (hc j hj c k).mpr hcj⟩, ?_⟩
      intro j hj hcj; rw [← hF j hj]; exact hall j hj ((hc j hj c k).mp hcj)
    · exact Or.inr ⟨hs3, j, hj, (hst j hj c k 2).mpr hsj, by rw [← hF j hj]; exact hle⟩
  · intro h hoh
    have := h2 h (hh h c k hoh)
    exact ⟨this.1, by rw [← hF h hoh.2.1]; exact this.2⟩

theorem firstHead_snoc (hs : List (Nat × Nat)) (t m j : Nat) :
    firstHead (hs ++ [(t, m)]) j = (firstHead hs j).or (if j < m then some t else none) := by
  unfold firstHead
  rw [List.find?_append]
  cases hs.find? (fun p => decide (j < p.2)) with
  | some p => simp
  | none => by_cases hj : j < m <;> simp [hj]

/-- The run's invariant: the witnessed size is at most the log's, and an
entry has a first head exactly when it is witnessed. -/
theorem wrun_inv {log : List LEntry} {hs : List (Nat × Nat)} {n : Nat} (h : WRun log hs n) :
    n ≤ log.length ∧ (∀ j, (firstHead hs j).isSome = true ↔ j < n) ∧
      ∀ i < n, StepOK (fun j => (firstHead hs j).getD 0) (fun j => log[j]?) i := by
  induction h with
  | nil => exact ⟨Nat.le_refl _, fun j => by simp [firstHead], fun i hi => absurd hi (Nat.not_lt_zero _)⟩
  | @write log hs n e _ ih =>
    obtain ⟨h1, h2, h3⟩ := ih
    refine ⟨by simp; omega, h2, fun i hi => stepOK_congr (fun _ _ => rfl) ?_ (h3 i hi)⟩
    intro j hj
    exact List.getElem?_append_left (by omega)
  | @sign log hs n t _ hlt hchk ih =>
    obtain ⟨h1, h2, h3⟩ := ih
    have hfh : ∀ j, firstHead (hs ++ [(t, log.length)]) j =
        (firstHead hs j).or (if j < log.length then some t else none) := fun j => firstHead_snoc _ _ _ _
    refine ⟨Nat.le_refl _, ?_, ?_⟩
    · intro j
      rw [hfh]
      have := h2 j
      cases hf : firstHead hs j with
      | some x => simp [hf] at this ⊢; omega
      | none => simp [hf] at this ⊢
    · intro i hi
      by_cases hin : i < n
      · refine stepOK_congr ?_ (fun _ _ => rfl) (h3 i hin)
        intro j hj
        have hs' : (firstHead hs j).isSome = true := (h2 j).mpr (by omega)
        rw [hfh]
        cases hf : firstHead hs j with
        | some x => simp
        | none => simp [hf] at hs'
      · refine stepOK_congr ?_ (fun _ _ => rfl) (hchk i (by omega) hi)
        intro j hj
        rw [hfh]
        cases hf : firstHead hs j with
        | some x => simp
        | none => simp [show j < log.length by omega]

/-- Sannata part 12, the log half (4.7 rules 1 and 4; 6.2 rule 9): on a log
whose heads an honest witness signed, every entry a head holds has a first
head, and every witnessed `rollout` entry of step 2 comes 30 minutes or more
after the first head holding its cut, every step 3 30 minutes or more after
the first head holding a step 2 of the same cut, and a step after a halt of
the cut, with no step between them, carries a resume signed by the cut's
signer and comes 30 minutes or more after the first head holding the halt. -/
theorem steps_spaced {log : List LEntry} {hs : List (Nat × Nat)} {n : Nat} (h : WRun log hs n) :
    (∀ j < n, (firstHead hs j).isSome = true) ∧
      ∀ i < n, StepOK (fun j => (firstHead hs j).getD 0) (fun j => log[j]?) i :=
  ⟨fun j hj => ((wrun_inv h).2.1 j).mpr hj, (wrun_inv h).2.2⟩

end HeartProofs.Props.Fleet
