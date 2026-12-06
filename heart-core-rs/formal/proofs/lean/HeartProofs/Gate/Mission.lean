-- SPDX-License-Identifier: Apache-2.0
/-!
# A pre-approved hazardous mission step (API Standard 13.2 rule 26.9)

One pre-approved step of a running mission and its step Action, following `mission.rs` and `api.rs` of
the Rust Core 0.10.1 as written, with time a natural-number clock.

| Event | Rust |
|---|---|
| `simulate` | `preapproved_simulated`, mission.rs 813 to 848 |
| `approve` | `decide` (api.rs 2617 to 2691) then `approve_step`, mission.rs 893 to 931 |
| `cancel` | `decide` with `cancel` or `deny` |
| `tick` | `mission_step` (mission.rs 528 to 576), `preapproved_due` (933 to 1022), `watch_step` (663 to 700) |
| `readReturn` | the host answers the precondition read: `resume_effect` with `Cont::Interlock` and `ended_while_read` (api.rs 2808 to 2827, 2574 to 2584), then `next_interlock` with `preapproved_refusal` (api.rs 2517 to 2566, mission.rs 1030 to 1046) and `send_action` (api.rs 2586) |
| `stop` | `stop_autonomy`, api.rs 1126: cancels the step Action, pauses the mission |
| `pause`, `resume` | `mission_pause`; resume |
| `lockout`, `safety`, `cut` | a lockout; the safety system's stop or a stop request (`heart.safety` `stopped`); a `brain-off` cut |
| `restart` | `restore`, core_impl.rs 981: effects with the host are lost; `approved` and `_fired` are kept |
| `redefine` | a person's approved `PUT /custom/{name}` of the step's capability (api.rs 983) |
| `reenter` | another step's failure branches back to this one (`branch:<id>`, mission.rs 505) |

Abstractions: the step's preconditions and interlocks are one read, whose answer (`holds`) is the value
read at that moment; what is sent is the definition in force (`defs`, what `custom::render` gives); the
step Action's digest covers `input` = (what it would send, the twin's expected result), the rest of
`step` being fixed by the upload, so "what it would send changed" (`preapproved_refusal`) is
`defs ≠ input.1`. A step Action that was sent ends `succeeded` here (the host's own answer, success or
failure, is not modelled; both are final). The clock never goes back: an event with an earlier time
than `now` changes nothing (the host gives the time; this is the hypothesis). Two approvals are needed
(`approvalsRequired`, at least 2). "A cut" is a `brain-off` cut (`cuts.full()`), as the code checks.
The mission's own end (`endsBy`) and the other steps are not modelled, except that any of them may branch
back to this step at any time (`reenter`).

## Proposition 12, "Pre-approved step fires once"

The wording (formal proofs plan, Propositions table; paper line 1436 in prose; API Standard 13.2 rule
26.9.5): "A pre-approved hazardous mission step fires at most once, only in its window, only if its
preconditions hold, never after Stop, a cut or a lockout, and never after its content changes."
It is `preapproved_step_fires_once`, with `never_after_stop` and `changed_step_needs_new_approvals`.
-/
namespace HeartProofs.Gate.Mission

/-- The step Action's status. `awaiting l` and `approved l` carry the approvals (`approvals`). -/
inductive AS where
  | none | awaiting (l : List Nat) | approved (l : List Nat) | succeeded | failed | cancelled | expired
  deriving DecidableEq, Repr

/-- The mission's status of the step: waiting, started (`running`), or finished. -/
inductive Phase where
  | waiting | started | finished
  deriving DecidableEq, Repr

/-- The step as uploaded and checked (`mission_check`): its `at`, `validForSec`, the person who uploaded
it (the step Action's initiator) and `timeoutSec`. -/
structure Cfg where
  at_ : Nat
  validFor : Nat
  initiator : Nat
  timeout : Nat
  deriving Repr

def Cfg.window_end (c : Cfg) : Nat := c.at_ + c.validFor

/-- One fire: when, which step Action, what was sent. -/
structure Fire where
  t : Nat
  gen : Nat
  what : Nat
  deriving DecidableEq, Repr

structure M where
  now : Nat
  running : Bool
  phase : Phase
  status : AS
  gen : Nat
  input : Nat × Nat
  fired : Bool
  defs : Nat
  timeoutAt : Nat
  lockout : Bool
  safety : Bool
  cut : Bool
  reads : List Nat
  sent : List Fire
  deriving DecidableEq, Repr

inductive E where
  | simulate (expected : Nat)
  | approve (p : Nat) (proof : Bool)
  | cancel
  | tick (t : Nat)
  | readReturn (holds : Bool) (t : Nat)
  | stop | pause | resume
  | lockout (b : Bool) | safety (b : Bool) | cut (b : Bool)
  | restart | redefine | reenter
  deriving DecidableEq, Repr

def AS.waitsOrApproved : AS → Bool
  | .awaiting _ => true | .approved _ => true | _ => false

def AS.isApproved : AS → Bool
  | .approved _ => true | _ => false

/-- `preapproved_refusal`, mission.rs 1030 to 1046: a lockout, a stop of the machine, a cut of the brain,
or a change of what it would send since it was approved. -/
def M.refused (s : M) : Bool := s.lockout || s.safety || s.cut || s.defs != s.input.1

section
variable (cfg : Cfg)

/-- `preapproved_simulated`: a step with no step Action gets one; one whose step Action waits or is
approved, and whose input changed, gets a new one (the old one and its approvals are cancelled); any
other keeps what it has. -/
def simulateStep (s : M) (exp : Nat) : M :=
  let inp := (s.defs, exp)
  match s.status with
  | .none => { s with status := .awaiting [], gen := s.gen + 1, input := inp, fired := false }
  | .awaiting _ | .approved _ =>
    if s.input = inp then s
    else { s with status := .awaiting [], gen := s.gen + 1, input := inp, fired := false }
  | _ => s

/-- `approve_step`: a person with proof of presence over the digest, not the initiator, not twice;
the second leaves it `approved`. -/
def approveStep (s : M) (p : Nat) (proof : Bool) : M :=
  match s.status with
  | .awaiting l =>
    if proof = true ∧ p ≠ cfg.initiator ∧ p ∉ l then
      if 2 ≤ l.length + 1 then { s with status := .approved (l ++ [p]) }
      else { s with status := .awaiting (l ++ [p]) }
    else s
  | _ => s

/-- `preapproved_due` when the step is waiting and due, and `watch_step` once it started. -/
def tickStep (s : M) (t : Nat) : M :=
  if t < s.now then s else
  let s := { s with now := t }
  if !s.running then s else
  match s.phase with
  | .waiting =>
    if t < cfg.at_ then s
    else if cfg.window_end ≤ t then
      { s with status := if s.status.waitsOrApproved then .expired else s.status, phase := .finished }
    else
      match s.status with
      | .none | .awaiting _ => s
      | .approved _ =>
        if s.fired then { s with status := .failed, phase := .finished }          -- it fires once
        else if s.refused then { s with status := .failed, phase := .finished }
        else { s with phase := .started, fired := true, timeoutAt := t + cfg.timeout, reads := s.gen :: s.reads }
      | _ => { s with phase := .finished }
  | .started =>
    match s.status with
    | .succeeded | .failed | .cancelled | .expired => { s with phase := .finished }
    | _ =>
      if s.timeoutAt ≤ t then
        { s with status := if s.status.isApproved then .failed else s.status, phase := .finished }
      else s
  | .finished => s

/-- The host answers the oldest pending precondition read. Nothing is sent unless the step Action it is
for is still the step's and still `approved` (`ended_while_read`), the read holds, no refusal applies
(`preapproved_refusal`), and the window is open (`still_valid`). -/
def readStep (s : M) (holds : Bool) (t : Nat) : M :=
  match s.reads with
  | [] => s
  | g :: rest =>
    if t < s.now then s else
    let s := { s with now := t, reads := rest }
    if g ≠ s.gen ∨ s.status.isApproved = false then s
    else if !holds then { s with status := .failed }
    else if s.refused then { s with status := .failed }
    else if cfg.window_end ≤ t then { s with status := .expired }
    else { s with sent := ⟨t, g, s.defs⟩ :: s.sent, status := .succeeded }

def stepM (s : M) : E → M
  | .simulate exp => simulateStep s exp
  | .approve p proof => approveStep cfg s p proof
  | .cancel => if s.status.waitsOrApproved then { s with status := .cancelled } else s
  | .tick t => tickStep cfg s t
  | .readReturn holds t => readStep cfg s holds t
  | .stop => { s with status := if s.status.waitsOrApproved then .cancelled else s.status, running := false }
  | .pause => { s with running := false }
  | .resume => { s with running := true }
  | .lockout b => { s with lockout := b }
  | .safety b => { s with safety := b }
  | .cut b => { s with cut := b }
  | .restart => { s with reads := [] }
  | .redefine => { s with defs := s.defs + 1 }
  | .reenter => { s with phase := .waiting }

def runM (s : M) : List E → M
  | [] => s
  | e :: es => runM (stepM cfg s e) es

end

/-- Before upload and simulation: nothing. -/
def init : M :=
  { now := 0, running := false, phase := .waiting, status := .none, gen := 0, input := (0, 0), fired := false,
    defs := 0, timeoutAt := 0, lockout := false, safety := false, cut := false, reads := [], sent := [] }

theorem runM_append (cfg : Cfg) (s : M) (a b : List E) : runM cfg s (a ++ b) = runM cfg (runM cfg s a) b := by
  induction a generalizing s with
  | nil => rfl
  | cons e a ih => exact ih _

/-- An invariant kept by every event keeps holding along any run. -/
theorem runM_inv (cfg : Cfg) (I : M → Prop) (h : ∀ s e, I s → I (stepM cfg s e)) :
    ∀ es s, I s → I (runM cfg s es) := by
  intro es
  induction es with
  | nil => intro s hs; exact hs
  | cons e es ih => intro s hs; exact ih _ (h s e hs)

/-- Each fire along a run was sent by one event of it, from the state the run had reached. -/
theorem runM_sent (cfg : Cfg) : ∀ (es : List E) (s0 : M) (f : Fire), f ∈ (runM cfg s0 es).sent →
    f ∈ s0.sent ∨ ∃ pre e post, es = pre ++ e :: post ∧
      f ∈ (stepM cfg (runM cfg s0 pre) e).sent ∧ f ∉ (runM cfg s0 pre).sent := by
  intro es
  induction es with
  | nil => intro s0 f hf; exact Or.inl hf
  | cons e es ih =>
    intro s0 f hf
    rcases ih (stepM cfg s0 e) f hf with h | ⟨pre, e', post, rfl, h1, h2⟩
    · by_cases h0 : f ∈ s0.sent
      · exact Or.inl h0
      · exact Or.inr ⟨[], e, es, rfl, h, h0⟩
    · exact Or.inr ⟨e :: pre, e', post, rfl, h1, h2⟩

section
variable {cfg : Cfg}

/-! ## What each event can do -/

/-- Only an answered read sends, and only for the current step Action while it is approved, with its
precondition holding, no lockout, stop or cut, the content it was approved for, inside the window. -/
theorem stepM_fire (s : M) (e : E) (f : Fire) (hf : f ∈ (stepM cfg s e).sent) (hnew : f ∉ s.sent) :
    ∃ t rest l, e = .readReturn true t ∧ s.reads = s.gen :: rest ∧ s.status = .approved l ∧
      s.now ≤ t ∧ t < cfg.window_end ∧ s.lockout = false ∧ s.safety = false ∧ s.cut = false ∧
      s.defs = s.input.1 ∧ f = ⟨t, s.gen, s.defs⟩ ∧ (stepM cfg s e).sent = f :: s.sent ∧
      (stepM cfg s e).status = .succeeded := by
  cases e with
  | readReturn holds t =>
    simp only [stepM, readStep] at hf ⊢
    split at hf
    · exact absurd hf hnew
    · rename_i g rest hr
      simp only [hr]
      split at hf
      · exact absurd hf hnew
      · rename_i ht
        split at hf
        · exact absurd hf hnew
        · rename_i hga
          split at hf
          · exact absurd hf hnew
          · rename_i hh
            split at hf
            · exact absurd hf hnew
            · rename_i hrf
              split at hf
              · exact absurd hf hnew
              · rename_i hw
                simp only [not_or, Bool.not_eq_false, Decidable.not_not] at hga
                obtain ⟨hg, hap⟩ := hga
                subst hg
                cases hst : s.status <;> simp [hst, AS.isApproved] at hap
                rename_i l
                simp only [M.refused, Bool.or_eq_true, bne_iff_ne, ne_eq, not_or, Decidable.not_not] at hrf
                simp only [Bool.not_eq_true', Bool.not_eq_false] at hh
                rcases List.mem_cons.mp hf with hf | hf
                · subst hf
                  refine ⟨t, rest, l, by rw [hh], rfl, rfl, by omega, by simp [Cfg.window_end] at hw ⊢; omega,
                    ?_, ?_, ?_, hrf.2, rfl, ?_, ?_⟩ <;>
                    simp_all [AS.isApproved, M.refused] <;> simp [Nat.not_lt.mpr ht, Nat.not_le.mpr hw]
                · exact absurd hf hnew
  | _ =>
    exfalso; apply hnew
    simp only [stepM, simulateStep, approveStep, tickStep] at hf
    revert hf
    repeat' split
    all_goals simp

/-- A sent step Action stays `succeeded`, and nothing more is sent. -/
theorem succeeded_stays (s : M) (e : E) (h : s.status = .succeeded) :
    (stepM cfg s e).status = .succeeded ∧ (stepM cfg s e).sent = s.sent := by
  cases e with
  | readReturn holds t =>
    simp only [stepM, readStep]
    split
    · exact ⟨h, rfl⟩
    · split
      · exact ⟨h, rfl⟩
      · simp [h, AS.isApproved]
  | _ =>
    simp only [stepM, simulateStep, approveStep, tickStep, h]
    repeat' split
    all_goals simp_all [AS.waitsOrApproved]

/-- A cancelled step Action stays cancelled, and nothing more is sent. -/
theorem cancelled_stays (s : M) (e : E) (h : s.status = .cancelled) :
    (stepM cfg s e).status = .cancelled ∧ (stepM cfg s e).sent = s.sent := by
  cases e with
  | readReturn holds t =>
    simp only [stepM, readStep]
    split
    · exact ⟨h, rfl⟩
    · split
      · exact ⟨h, rfl⟩
      · simp [h, AS.isApproved]
  | _ =>
    simp only [stepM, simulateStep, approveStep, tickStep, h]
    repeat' split
    all_goals simp_all [AS.waitsOrApproved]

/-- The step Action only moves forward: its number never goes down. -/
theorem gen_mono (s : M) (e : E) : s.gen ≤ (stepM cfg s e).gen := by
  cases e with
  | readReturn holds t =>
    simp only [stepM, readStep]
    repeat' split
    all_goals simp
  | _ =>
    simp only [stepM, simulateStep, approveStep, tickStep]
    repeat' split
    all_goals simp

/-- A read with the host was asked for inside the window. -/
theorem reads_after_at (s : M) (e : E) (h : s.reads = [] ∨ cfg.at_ ≤ s.now) :
    (stepM cfg s e).reads = [] ∨ cfg.at_ ≤ (stepM cfg s e).now := by
  cases e with
  | readReturn holds t =>
    simp only [stepM, readStep]
    split
    · exact h
    · rename_i g rest hr
      have hat : cfg.at_ ≤ s.now := by rcases h with h | h; simp [h] at hr; exact h
      split
      · exact Or.inr hat
      · rename_i ht
        repeat' split
        all_goals (right; simp; omega)
  | tick t =>
    simp only [stepM, tickStep]
    split
    · exact h
    · rename_i ht
      repeat' split
      all_goals (rcases h with h | h <;> simp_all <;> omega)
  | _ =>
    simp only [stepM, simulateStep, approveStep]
    repeat' split
    all_goals simp_all

/-- The approvals of a step Action: different people, none the initiator; at least two once approved. -/
def Approvals (cfg : Cfg) (s : M) : Prop :=
  match s.status with
  | .awaiting l => l.Nodup ∧ cfg.initiator ∉ l
  | .approved l => 2 ≤ l.length ∧ l.Nodup ∧ cfg.initiator ∉ l
  | _ => True

theorem approvals_step (s : M) (e : E) (h : Approvals cfg s) : Approvals cfg (stepM cfg s e) := by
  cases e with
  | approve p proof =>
    simp only [stepM, approveStep]
    split
    · rename_i l hl
      simp only [Approvals, hl] at h
      split
      · rename_i hc
        obtain ⟨-, hpi, hpl⟩ := hc
        have hnd : (l ++ [p]).Nodup := by
          rw [List.nodup_append]
          exact ⟨h.1, by simp, by intro a ha b hb; simp at hb; subst hb; intro hab; subst hab; exact hpl ha⟩
        have hni : cfg.initiator ∉ l ++ [p] := by
          simp only [List.mem_append, List.mem_singleton, not_or]; exact ⟨h.2, fun h' => hpi h'.symm⟩
        split
        · simp only [Approvals]; exact ⟨by simp; omega, hnd, hni⟩
        · simp only [Approvals]; exact ⟨hnd, hni⟩
      · simp only [Approvals, hl]; exact h
    · exact h
  | readReturn holds t =>
    simp only [stepM, readStep]
    repeat' split
    all_goals (first | exact h | simp [Approvals])
  | tick t =>
    simp only [stepM, tickStep]
    repeat' split
    all_goals (first | exact h | simp [Approvals] | (unfold Approvals at h ⊢; simp_all))
  | simulate exp =>
    simp only [stepM, simulateStep]
    repeat' split
    all_goals (first | exact h | simp [Approvals])
  | cancel =>
    simp only [stepM]; split
    · simp [Approvals]
    · exact h
  | stop =>
    simp only [stepM]; split
    · simp [Approvals]
    · unfold Approvals at h ⊢; simp_all
  | _ => exact h

/-! ## Proposition 12 -/

/-- What held at the moment a fire was sent. -/
def FireConditions (cfg : Cfg) (s : M) (e : E) (f : Fire) : Prop :=
  -- its precondition, read at that moment, held
  e = .readReturn true f.t ∧
  -- inside its window
  cfg.at_ ≤ f.t ∧ f.t < cfg.window_end ∧
  -- its step Action approved by at least two different people, none its initiator, each with proof
  (∃ l, s.status = .approved l ∧ 2 ≤ l.length ∧ l.Nodup ∧ cfg.initiator ∉ l) ∧
  -- no lockout, no stop of the machine, no cut of the brain
  s.lockout = false ∧ s.safety = false ∧ s.cut = false ∧
  -- what it sent is what its step Action was approved for
  f.what = s.input.1 ∧ f.gen = s.gen

/-- The invariant behind "at most once": a fire leaves its step Action `succeeded`, for good. -/
def Once (cfg : Cfg) (s : M) : Prop :=
  (s.sent = [] ∨ (s.sent.length = 1 ∧ s.status = .succeeded)) ∧ (s.reads = [] ∨ cfg.at_ ≤ s.now) ∧
  Approvals cfg s

theorem once_step (s : M) (e : E) (h : Once cfg s) : Once cfg (stepM cfg s e) := by
  obtain ⟨h1, h2, h3⟩ := h
  refine ⟨?_, reads_after_at s e h2, approvals_step s e h3⟩
  rcases h1 with h1 | ⟨h1, hs⟩
  · by_cases hn : (stepM cfg s e).sent = []
    · exact Or.inl hn
    · obtain ⟨f, hf⟩ := List.exists_mem_of_ne_nil _ hn
      have hnew : f ∉ s.sent := by rw [h1]; simp
      obtain ⟨-, -, -, -, -, -, -, -, -, -, -, -, -, hsent, hst⟩ := stepM_fire s e f hf hnew
      exact Or.inr ⟨by rw [hsent, h1]; rfl, hst⟩
  · obtain ⟨hst, hsent⟩ := succeeded_stays (cfg := cfg) s e hs
    exact Or.inr ⟨by rw [hsent]; exact h1, hst⟩

theorem once_run (es : List E) : Once cfg (runM cfg init es) :=
  runM_inv cfg (Once cfg) (fun s e h => once_step s e h) es init ⟨Or.inl rfl, Or.inl rfl, by simp [Approvals, init]⟩

/-- **Proposition 12, Pre-approved step fires once.** Along any run, whatever the order of events
(approvals, ticks, answers of the host, Stop, pauses, lockouts, stops, cuts, restarts, changed
definitions, new simulations, branches back to the step): the step is sent at most once, and when it is
sent, at that moment, its precondition read then held, it is inside its window, its step Action is
approved by two different people who are not its initiator, no lockout, stop of the machine or cut of
the brain is in force, and what it sends is what was approved. With `never_after_stop` (Stop, or a
person's cancel, ends it for good) and `changed_step_needs_new_approvals` (a changed step is a new step
Action that needs its own two approvals). -/
theorem preapproved_step_fires_once (es : List E) :
    (runM cfg init es).sent.length ≤ 1 ∧
    ∀ f ∈ (runM cfg init es).sent, ∃ pre e post, es = pre ++ e :: post ∧
      FireConditions cfg (runM cfg init pre) e f := by
  refine ⟨?_, ?_⟩
  · rcases (once_run (cfg := cfg) es).1 with h | ⟨h, -⟩ <;> simp [h]
  · intro f hf
    rcases runM_sent cfg es init f hf with h | ⟨pre, e, post, hes, h1, h2⟩
    · simp [init] at h
    · refine ⟨pre, e, post, hes, ?_⟩
      obtain ⟨-, h2', hA⟩ := once_run (cfg := cfg) pre
      obtain ⟨t, rest, l, rfl, hr, hst, hnt, hw, hl, hs, hc, hd, rfl, -, -⟩ := stepM_fire _ e f h1 h2
      have hat : cfg.at_ ≤ (runM cfg init pre).now := by rcases h2' with h | h; simp [hr] at h; exact h
      simp only [Approvals, hst] at hA
      exact ⟨rfl, by simp; omega, hw, ⟨l, hst, hA⟩, hl, hs, hc, hd.symm ▸ rfl, rfl⟩

/-- **Never after Stop.** Once Stop comes while the step Action waits or is approved, the step is never
sent afterwards, whatever follows: a read coming back, a new simulation, approvals, resume, restart. -/
theorem never_after_stop (s : M) (hw : s.status.waitsOrApproved = true) (es : List E) :
    (runM cfg (stepM cfg s .stop) es).sent = s.sent := by
  have := runM_inv cfg (fun t => t.status = .cancelled ∧ t.sent = s.sent)
    (fun t e ⟨h1, h2⟩ => let ⟨a, b⟩ := cancelled_stays (cfg := cfg) t e h1; ⟨a, b.trans h2⟩) es
    (stepM cfg s .stop) ⟨by simp [stepM, hw], rfl⟩
  exact this.2

/-- The same for a person's `cancel` or `deny`. -/
theorem never_after_cancel (s : M) (hw : s.status.waitsOrApproved = true) (es : List E) :
    (runM cfg (stepM cfg s .cancel) es).sent = s.sent := by
  have := runM_inv cfg (fun t => t.status = .cancelled ∧ t.sent = s.sent)
    (fun t e ⟨h1, h2⟩ => let ⟨a, b⟩ := cancelled_stays (cfg := cfg) t e h1; ⟨a, b.trans h2⟩) es
    (stepM cfg s .cancel) ⟨by simp [stepM, hw], by simp [stepM, hw]⟩
  exact this.2

/-- **A changed step needs new approvals** (rule 26.9.3). A new simulation that changes what the step
would send or the twin's expected result ends the old step Action: nothing is ever sent for it; every
later fire is of a newer step Action, which needs its own two approvals. -/
theorem changed_step_needs_new_approvals (s : M) (exp : Nat) (hw : s.status.waitsOrApproved = true)
    (hc : s.input ≠ (s.defs, exp)) (es : List E) (f : Fire)
    (hf : f ∈ (runM cfg (stepM cfg s (.simulate exp)) es).sent) : f ∈ s.sent ∨ s.gen < f.gen := by
  let I : M → Prop := fun t => s.gen < t.gen ∧ ∀ f ∈ t.sent, f ∈ s.sent ∨ s.gen < f.gen
  have hstep : ∀ t e, I t → I (stepM cfg t e) := by
    intro t e ⟨h1, h2⟩
    refine ⟨Nat.lt_of_lt_of_le h1 (gen_mono t e), ?_⟩
    intro f hf
    by_cases hn : f ∈ t.sent
    · exact h2 f hn
    · obtain ⟨t', rest, l, -, -, -, -, -, -, -, -, -, hf', -, -⟩ := stepM_fire t e f hf hn
      exact Or.inr (by rw [hf']; exact h1)
  have h0 : I (stepM cfg s (.simulate exp)) := by
    simp only [stepM, simulateStep]
    cases hst : s.status <;> simp [hst, AS.waitsOrApproved] at hw <;>
      simp [hc, I] <;> exact fun f hf => Or.inl hf
  exact (runM_inv cfg I hstep es _ h0).2 f hf

end

end HeartProofs.Gate.Mission
