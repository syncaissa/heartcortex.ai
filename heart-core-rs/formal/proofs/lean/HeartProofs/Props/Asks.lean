-- SPDX-License-Identifier: Apache-2.0
/-!
# Sannata part 20: nobody is asked too often

A model of the witnessed log of approval requests (HEART Command Center 1.0,
Section 6.4 rules 3 and 6, Section 6.2 rule 10). Each request entry names
its requester (the person who proposes), the approver it asks, the subject
(the cut, policy or extension it is about) and its time. A refusal entry
says the approver refused a request of that requester. Persons refuse
whenever they like.

The Command Center is the attacker: it writes any entry at any time. The
witnesses cosign a request entry only if, counted from the log they hold:

* the approver was asked about this subject fewer than 3 times before;
* the approver was asked fewer than 10 times in the 24 hours ending now;
* the requester had fewer than 10 refused requests in the 30 days ending now;
* the requester is not the approver;
* it is dated no earlier than every entry before it (the log's order).

A request the Command Center makes off the log is worth nothing: no
approval can cite it, so it is not modelled.

Then (`asked_few_times`): an approver is asked about one subject at most 3
times ever and at most 10 times in any 24 hours, and every request was
opened while its requester had fewer than 10 refusals in the 30 days before.

The campaign bound (`campaign_bound`): if each approver says yes to a
wrongful ask with chance `q = a / b`, independently, and an ask succeeds
only when all `k` approvers it needs say yes, then over the at most 3 asks
about one subject the chance that some ask succeeds is at most
`1 - (1 - q^k)^3`. The asks are modelled as the finite space of every
outcome, each equally likely: an approver's answer is a number below `b`,
and below `a` means yes.
-/
namespace HeartProofs.Props.Asks

/-- 24 hours and 30 days, in milliseconds. -/
def DAY_MS : Nat := 24 * 3600000
def MONTH_MS : Nat := 30 * DAY_MS
/-- The witnesses' limits: asks per approver and subject, ever; per approver
in 24 hours; refusals that stop a requester in 30 days. -/
def SUBJECT_CAP : Nat := 3
def DAY_CAP : Nat := 10
def REFUSAL_LIMIT : Nat := 10

inductive Entry where
  /-- A request from `r` asking `p` about subject `s`, at `at_`. -/
  | request (r p s : String) (at_ : Nat)
  /-- A refusal of a request of requester `r`, at `at_`. -/
  | refusal (r : String) (at_ : Nat)

def Entry.at_ : Entry → Nat
  | .request _ _ _ t => t
  | .refusal _ t => t

/-- In the window of length `W` ending at `t`: `(t - W, t]`. -/
def inWin (W t a : Nat) : Bool := a ≤ t && t < a + W

/-- 1 for a request asking `p` about `s`. -/
def askOf (p s : String) : Entry → Nat
  | .request _ p' s' _ => if p' = p ∧ s' = s then 1 else 0
  | _ => 0

/-- 1 for a request asking `p` in the 24 hours ending at `t`. -/
def dayAskOf (p : String) (t : Nat) : Entry → Nat
  | .request _ p' _ a => if p' = p ∧ inWin DAY_MS t a then 1 else 0
  | _ => 0

/-- 1 for a refusal of `r`'s request in the 30 days ending at `t`. -/
def refusalOf (r : String) (t : Nat) : Entry → Nat
  | .refusal r' a => if r' = r ∧ inWin MONTH_MS t a then 1 else 0
  | _ => 0

def count (f : Entry → Nat) (l : List Entry) : Nat := (l.map f).sum

/-- Asks of `p` about `s` in the log. -/
def asks (l : List Entry) (p s : String) : Nat := count (askOf p s) l
/-- Asks of `p` in the 24 hours ending at `t`. -/
def asksToday (l : List Entry) (p : String) (t : Nat) : Nat := count (dayAskOf p t) l
/-- Refusals of `r` in the 30 days ending at `t`. -/
def refusals (l : List Entry) (r : String) (t : Nat) : Nat := count (refusalOf r t) l

/-- Every entry is dated no later than `a`. -/
def Upto (l : List Entry) (a : Nat) : Prop := ∀ x ∈ l, x.at_ ≤ a

/-- The witnessed log: each entry cosigned under the witnesses' rules. -/
inductive Built : List Entry → Prop
  | nil : Built []
  | request {l : List Entry} {r p s : String} {a : Nat} :
      Built l → Upto l a → r ≠ p →
      asks l p s < SUBJECT_CAP → asksToday l p a < DAY_CAP → refusals l r a < REFUSAL_LIMIT →
      Built (l ++ [.request r p s a])
  | refusal {l : List Entry} {r : String} {a : Nat} :
      Built l → Upto l a → Built (l ++ [.refusal r a])

theorem count_append (f : Entry → Nat) (l m : List Entry) : count f (l ++ m) = count f l + count f m := by
  simp [count, List.map_append, List.sum_append]

theorem count_single (f : Entry → Nat) (x : Entry) : count f [x] = f x := by
  simp [count]

theorem count_mono {f g : Entry → Nat} {l : List Entry} (h : ∀ x ∈ l, f x ≤ g x) : count f l ≤ count g l := by
  induction l with
  | nil => simp [count]
  | cons x l ih =>
    simp only [count, List.map_cons, List.sum_cons] at *
    exact Nat.add_le_add (h x (by simp)) (ih fun y hy => h y (by simp [hy]))

theorem askOf_le_one (p s : String) (x : Entry) : askOf p s x ≤ 1 := by
  cases x <;> simp [askOf] <;> split <;> simp

theorem dayAskOf_le_one (p : String) (t : Nat) (x : Entry) : dayAskOf p t x ≤ 1 := by
  cases x <;> simp [dayAskOf] <;> split <;> simp

/-- A request in the window ending at `t`, older than `a ≤ t`, is in the
window ending at `a` too. -/
theorem dayAsk_shift {p : String} {t a : Nat} {x : Entry} (hx : x.at_ ≤ a) (ha : a ≤ t) :
    dayAskOf p t x ≤ dayAskOf p a x := by
  cases x with
  | refusal _ _ => simp [dayAskOf]
  | request r' p' s' b =>
    simp only [Entry.at_] at hx
    simp only [dayAskOf, inWin, Bool.and_eq_true, decide_eq_true_eq]
    split
    next h => simp [h.1, hx, show a < b + DAY_MS by omega]
    next => exact Nat.zero_le _

/-- The per-subject cap holds over the whole log. -/
theorem built_subject {l : List Entry} (h : Built l) : ∀ p s, asks l p s ≤ SUBJECT_CAP := by
  induction h with
  | nil => intro p s; simp [asks, count, SUBJECT_CAP]
  | @request l r p' s' a _ _ _ hs _ _ ih =>
    intro p s
    simp only [asks, count_append, count_single] at *
    by_cases e : p' = p ∧ s' = s
    · obtain ⟨rfl, rfl⟩ := e
      have : askOf p' s' (.request r p' s' a) = 1 := by simp [askOf]
      omega
    · have : askOf p s (.request r p' s' a) = 0 := by simp [askOf, e]
      have := ih p s; omega
  | @refusal l r a _ _ ih =>
    intro p s
    simp only [asks, count_append, count_single] at *
    have : askOf p s (.refusal r a) = 0 := by simp [askOf]
    have := ih p s; omega

/-- The daily cap holds in every 24 hours, not only at the entries. -/
theorem built_day {l : List Entry} (h : Built l) : ∀ p t, asksToday l p t ≤ DAY_CAP := by
  induction h with
  | nil => intro p t; simp [asksToday, count, DAY_CAP]
  | @request l r p' s' a _ hup _ _ hd _ ih =>
    intro p t
    simp only [asksToday, count_append, count_single] at *
    by_cases e : p' = p ∧ inWin DAY_MS t a = true
    · obtain ⟨rfl, hw⟩ := e
      have ha : a ≤ t := by simp [inWin] at hw; omega
      have hle : count (dayAskOf p' t) l ≤ count (dayAskOf p' a) l :=
        count_mono fun x hx => dayAsk_shift (hup x hx) ha
      have := dayAskOf_le_one p' t (.request r p' s' a)
      omega
    · have : dayAskOf p t (.request r p' s' a) = 0 := by simp [dayAskOf, e]
      have := ih p t; omega
  | @refusal l r a _ _ ih =>
    intro p t
    simp only [asksToday, count_append, count_single] at *
    have : dayAskOf p t (.refusal r a) = 0 := by simp [dayAskOf]
    have := ih p t; omega

/-- Every request entry, with the log before it. -/
theorem built_requests {l : List Entry} (h : Built l) :
    ∀ pre r p s a post, l = pre ++ Entry.request r p s a :: post →
      r ≠ p ∧ refusals pre r a < REFUSAL_LIMIT := by
  induction h with
  | nil => intro pre r p s a post e; simp at e
  | @request l r' p' s' a' _ _ hne _ _ hr ih =>
    intro pre r p s a post e
    rcases List.eq_nil_or_concat post with rfl | ⟨post', y, rfl⟩
    · have e2 : pre ++ [Entry.request r p s a] = l ++ [Entry.request r' p' s' a'] := e.symm
      have ⟨h1, h2⟩ := List.append_inj' e2 rfl
      simp at h2; obtain ⟨rfl, rfl, rfl, rfl⟩ := h2; subst h1; exact ⟨hne, hr⟩
    · have e2 : (pre ++ Entry.request r p s a :: post') ++ [y] = l ++ [Entry.request r' p' s' a'] := by
        simpa using e.symm
      have ⟨h1, _⟩ := List.append_inj' e2 rfl
      exact ih pre r p s a post' h1.symm
  | @refusal l r' a' _ _ ih =>
    intro pre r p s a post e
    rcases List.eq_nil_or_concat post with rfl | ⟨post', y, rfl⟩
    · have e2 : pre ++ [Entry.request r p s a] = l ++ [Entry.refusal r' a'] := e.symm
      have ⟨_, h2⟩ := List.append_inj' e2 rfl
      simp at h2
    · have e2 : (pre ++ Entry.request r p s a :: post') ++ [y] = l ++ [Entry.refusal r' a'] := by
        simpa using e.symm
      have ⟨h1, _⟩ := List.append_inj' e2 rfl
      exact ih pre r p s a post' h1.symm

/-- Part 20: on the witnessed log, an approver is asked about one subject at
most 3 times ever and at most 10 times in any 24 hours; every request was
opened by someone other than its approver, while its requester had fewer
than 10 refused requests in the 30 days before (so a requester with 10
refusals in 30 days opens none). -/
theorem asked_few_times {l : List Entry} (h : Built l) :
    (∀ p s, asks l p s ≤ 3) ∧ (∀ p t, asksToday l p t ≤ 10) ∧
    (∀ pre r p s a post, l = pre ++ Entry.request r p s a :: post → r ≠ p ∧ refusals pre r a < 10) :=
  ⟨built_subject h, built_day h, built_requests h⟩

-----------------------------------------------------------------------------
/-! ## The campaign bound -/

/-- Every list `v :: t` with `v` from `A` and `t` from `B`. -/
def prodL {α} (A : List α) (B : List (List α)) : List (List α) := A.flatMap fun v => B.map (v :: ·)

/-- Every list of length `n` with each element from `A`: the outcomes of `n`
independent trials, each equally likely. -/
def space {α} (A : List α) : Nat → List (List α)
  | 0 => [[]]
  | n + 1 => prodL A (space A n)

theorem length_prodL {α} (A : List α) (B : List (List α)) : (prodL A B).length = A.length * B.length := by
  induction A with
  | nil => simp [prodL]
  | cons x A ih =>
    simp only [prodL, List.flatMap_cons, List.length_append, List.length_map] at *
    rw [ih, List.length_cons, Nat.succ_mul]; omega

theorem countP_prodL {α} (f : α → Bool) (A : List α) (B : List (List α)) :
    (prodL A B).countP (List.all · f) = A.countP f * B.countP (List.all · f) := by
  induction A with
  | nil => simp [prodL]
  | cons x A ih =>
    simp only [prodL, List.flatMap_cons, List.countP_append] at *
    rw [ih, List.countP_map]
    by_cases hx : f x = true
    · have : ((fun l => List.all l f) ∘ (x :: ·)) = fun l => List.all l f := by
        funext l; simp [hx]
      rw [this, List.countP_cons_of_pos hx, Nat.succ_mul]; omega
    · have : ((fun l => List.all l f) ∘ (x :: ·)) = fun _ => false := by
        funext l; simp [hx]
      rw [this, List.countP_cons_of_neg hx]; simp

theorem length_space {α} (A : List α) (n : Nat) : (space A n).length = A.length ^ n := by
  induction n with
  | zero => simp [space]
  | succ n ih => simp only [space, length_prodL, ih, Nat.pow_succ]; exact Nat.mul_comm _ _

theorem countP_space {α} (f : α → Bool) (A : List α) (n : Nat) :
    (space A n).countP (List.all · f) = A.countP f ^ n := by
  induction n with
  | zero => simp [space]
  | succ n ih => simp only [space, countP_prodL, ih, Nat.pow_succ]; exact Nat.mul_comm _ _

theorem countP_not {α} (p : α → Bool) (l : List α) : l.countP (fun x => !p x) = l.length - l.countP p := by
  have := List.length_eq_countP_add_countP p (l := l)
  have e : l.countP (fun x => ¬ p x = true) = l.countP (fun x => !p x) := by
    congr 1
  omega

theorem countP_range_lt (a b : Nat) (h : a ≤ b) : (List.range b).countP (fun v => decide (v < a)) = a := by
  induction b with
  | zero => have : a = 0 := by omega
            subst this; simp
  | succ b ih =>
    rw [List.range_succ, List.countP_append]
    by_cases hb : a ≤ b
    · rw [ih hb]; simp; omega
    · have ha : a = b + 1 := by omega
      subst ha
      have : (List.range b).countP (fun v => decide (v < b + 1)) = b := by
        rw [List.countP_eq_length.mpr (by intro v hv; simp at hv ⊢; omega), List.length_range]
      rw [this]; simp

/-- An approver's answer to an ask: a number below `b`; yes when below `a`. -/
def answers (b : Nat) : List Nat := List.range b
def yes (a : Nat) (v : Nat) : Bool := decide (v < a)
/-- One ask fails unless all its `k` approvers say yes. -/
def askFails (a : Nat) (t : List Nat) : Bool := !(t.all (yes a))
/-- A campaign of asks wins when some ask has all its approvers say yes. -/
def wins (a : Nat) (o : List (List Nat)) : Bool := !(o.all (askFails a))

/-- The campaign bound (part 20's corollary). With `a ≤ b`, `k` approvers
per ask and `n ≤ 3` asks about one subject, the outcomes are
`space (space (answers b) k) n`, each equally likely. There are `(b^k)^n` of
them; the winning ones number `(b^k)^n - (b^k - a^k)^n`, so the chance of a
win is `1 - (1 - q^k)^n` with `q = a / b`; and it is at most
`1 - (1 - q^k)^3`: winning outcomes times `(b^k)^3` is at most
`(b^k)^3 - (b^k - a^k)^3` times all outcomes. -/
theorem campaign_bound (a b k n : Nat) (hab : a ≤ b) (hn : n ≤ 3) :
    let O := space (space (answers b) k) n
    O.length = (b ^ k) ^ n ∧
    O.countP (wins a) = (b ^ k) ^ n - (b ^ k - a ^ k) ^ n ∧
    O.countP (wins a) * (b ^ k) ^ 3 ≤ ((b ^ k) ^ 3 - (b ^ k - a ^ k) ^ 3) * O.length := by
  intro O
  have hT : (space (answers b) k).length = b ^ k := by simp [length_space, answers]
  have hY : (space (answers b) k).countP (fun t => t.all (yes a)) = a ^ k := by
    rw [countP_space]
    exact congrArg (· ^ k) (countP_range_lt a b hab)
  have hF : (space (answers b) k).countP (askFails a) = b ^ k - a ^ k := by
    unfold askFails; exact (countP_not (fun t : List Nat => t.all (yes a)) _).trans (by rw [hT, hY])
  have hL : O.length = (b ^ k) ^ n := by simp only [O, length_space, hT]
  have hLose : O.countP (fun o => o.all (askFails a)) = (b ^ k - a ^ k) ^ n := by
    simp only [O]; rw [countP_space, hF]
  have hW : O.countP (wins a) = (b ^ k) ^ n - (b ^ k - a ^ k) ^ n := by
    unfold wins; exact (countP_not (fun o : List (List Nat) => o.all (askFails a)) _).trans (by rw [hL, hLose])
  refine ⟨hL, hW, ?_⟩
  rw [hW, hL]
  -- With B = b^k and c = b^k - a^k ≤ B: (B^n - c^n) B^3 ≤ (B^3 - c^3) B^n, since c^3 B^n ≤ c^n B^3.
  generalize hc : b ^ k - a ^ k = c
  generalize hB : b ^ k = B at hc
  have hcB : c ≤ B := by omega
  obtain ⟨m, hm⟩ : ∃ m, 3 = n + m := ⟨3 - n, by omega⟩
  rw [hm]
  have key : c ^ (n + m) * B ^ n ≤ c ^ n * B ^ (n + m) := by
    rw [Nat.pow_add, Nat.pow_add, Nat.mul_assoc]
    apply Nat.mul_le_mul_left
    rw [Nat.mul_comm]
    exact Nat.mul_le_mul_left _ (Nat.pow_le_pow_left hcB m)
  rw [Nat.sub_mul, Nat.sub_mul, Nat.mul_comm (B ^ (n + m)) (B ^ n)]
  exact Nat.sub_le_sub_left key _

end HeartProofs.Props.Asks
