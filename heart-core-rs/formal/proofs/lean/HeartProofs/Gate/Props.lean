-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Gate.Outcomes
/-!
# Propositions 3, 4, 5 and 10 of the paper, about the model of `Gate/Machine.lean`

The paper is `paper/main-paper/HEART-Embedded-Systems-Paper.tex`: the propositions are stated at lines 611
(Confirmed Change), 618 (No Authority Escalation), 707 (Presence-Bound Action) and 968 (Brainless Is
Safe), and in plain words in the table "The eleven propositions in plain words" (line 1499).

A run starts from a state where nothing was sent (`s0.sent = []`) and takes any list of events: any
callers, any capabilities, any proofs, in any order.
-/
namespace HeartProofs.Gate

section
variable {D : Content → Digest}

/-- The caller of an event, when it has one. -/
def Ev.caller? : Ev → Option Caller
  | .invoke c .. => some c | .serve c _ => some c | .approve c _ => some c | .fire c _ => some c
  | .schedule a .. => some a | _ => none

/-- The fleet approval an event carries. -/
def Ev.fleet? : Ev → Option Digest
  | .invoke _ _ _ f => f | _ => none

/-- The capability an event asks for. -/
def Ev.cap? : Ev → Option Cap
  | .invoke _ cap _ _ => some cap | .serve _ (.cap cap _) => some cap | .playbook _ cap _ => some cap
  | .schedule _ cap _ => some cap | .propose cap _ _ _ => some cap | _ => none

/-- The event carries evidence that a person approved digest `d`: a person's proof of presence that the
host verified (`Caller::presence`: a WebAuthn or CIBA assertion), or a fleet approval the pinned Gateway
signed. -/
def Evidence (e : Ev) (d : Digest) : Prop :=
  (∃ c, e.caller? = some c ∧ c.kind = .human ∧ d ∈ c.presence) ∨ e.fleet? = some d

/-- Destructive, hazardous or physical. -/
def Sent.dangerous (x : Sent) : Prop :=
  x.risk = .destructive ∨ x.risk = .hazardous ∨ x.content.physical = true

theorem ofCaller_kind (c : Caller) (src : AiSrc) : (Origin.ofCaller c src).kind = c.kind := by
  unfold Origin.ofCaller; split <;> simp_all [Origin.kind]

theorem ofCaller_serve {c : Caller} {src : AiSrc} {p : Option Principal}
    (h : Origin.ofCaller c src = .ai p .serve) : src = .serve := by
  unfold Origin.ofCaller at h; split at h <;> simp_all

/-! ## Proposition 5: Presence-Bound Action -/

theorem step_presence (s : St) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent) :
    x ∈ s.sent ∨ (x.origin.kind.isAiOrPeer = true → x.dangerous → Evidence e (D x.content)) := by
  rcases step_send_facts s e x hx with h | h
  · exact Or.inl h
  right; intro hk hd
  cases e with
  | invoke c cap args fl =>
    obtain ⟨rfl, _, _, h3⟩ := h
    rcases h3 with h3 | h3 | h3
    · exact Or.inr h3
    · exact Or.inl ⟨c, rfl, h3.1, h3.2⟩
    · exfalso
      rw [ofCaller_kind] at hk
      have := gate_run_ai_peer_safe hk h3
      simp only [Sent.dangerous, invokeContent] at hd
      rcases hd with hd | hd | hd
      · exact this.1 hd
      · exact this.2.1 hd
      · simp_all
  | serve c i =>
    cases i with
    | cap cap args =>
      obtain ⟨rfl, h2, h3, _⟩ := h
      simp only [Sent.dangerous] at hd
      rcases hd with hd | hd | hd <;> simp_all
    | _ => exact h.elim
  | approve c id => exact Or.inl ⟨c, rfl, h.1, h.2⟩
  | fire c id => exact Or.inl ⟨c, rfl, h.1, h.2⟩
  | playbook pb cap args =>
    obtain ⟨rfl, _⟩ := h
    simp [Origin.kind, Kind.isAiOrPeer] at hk
  | schedule a cap args =>
    obtain ⟨rfl, h2⟩ := h
    exfalso
    rw [ofCaller_kind] at hk
    have := gate_run_ai_peer_safe hk h2
    simp only [Sent.dangerous] at hd
    rcases hd with hd | hd | hd
    · exact this.1 hd
    · exact this.2.1 hd
    · simp_all
  | propose cap args by_ use =>
    obtain ⟨rfl, _, h3⟩ := h
    exfalso
    have := gate_run_ai_peer_safe (kind := .ai) rfl h3
    simp only [Sent.dangerous] at hd
    rcases hd with hd | hd | hd
    · exact this.1 hd
    · exact this.2.1 hd
    · simp_all
  | _ => exact h.elim

/-- **Proposition 5, Presence-Bound Action** (paper line 707). "Assume that AI agents and peers cannot
produce presence proofs, that is, they do not control a registered person's authenticator, and that
signatures cannot be forged. Then, in a conforming system, a `destructive` or `physical` action
initiated directly or indirectly by an AI or a peer runs only after a presence proof for its own
digest."

The assumption is the hypothesis `hUnforgeable`: every proof of presence or fleet approval that any
event of the run carries, for a digest `d`, means that a registered person, present, approved `d`
(`PersonApproved d`). The conclusion is about the very content sent, so the proof is for exactly that
Action: its digest `D x.content` covers its id, target, arguments and whether it is physical.

Narrower than the prose: "indirectly" covers here a schedule an AI made (it runs as its author, case
(iv) of the paper's proof) and a Trial (one Action); a Playbook runs as `rule` and is the person's
adoption (case (iii)), so it is not counted as AI-initiated here; that an AI's delegated token counts as
`ai` (case (ii)) is how the host sets `Caller::kind`, outside this model. Hazardous is included. -/
theorem presence_bound_action (PersonApproved : Digest → Prop) (s0 : St) (h0 : s0.sent = [])
    (es : List Ev) (hUnforgeable : ∀ e ∈ es, ∀ d, Evidence e d → PersonApproved d)
    (x : Sent) (hx : x ∈ (run D s0 es).sent)
    (hai : x.origin.kind.isAiOrPeer = true) (hd : x.dangerous) :
    PersonApproved (D x.content) := by
  rcases run_sent (D := D)
      (fun _ e x => x.origin.kind.isAiOrPeer = true → x.dangerous → Evidence e (D x.content))
      (fun s e x hx => step_presence s e x hx) es s0 x hx with h | ⟨_, e, he, hp⟩
  · simp [h0] at h
  · exact hUnforgeable e he _ (hp hai hd)

/-! ## Proposition 3: Confirmed Change -/

/-- `serve` itself sends only what changes nothing: a non-physical read. -/
theorem serve_sends_only_reads (s : St) (c : Caller) (i : Intent) (x : Sent)
    (hx : x ∈ (step D s (.serve c i)).sent) :
    x ∈ s.sent ∨ (x.risk = .read ∧ x.content.physical = false) := by
  rcases step_send_facts s _ x hx with h | h
  · exact Or.inl h
  cases i with
  | cap cap args => obtain ⟨rfl, h2, h3, _⟩ := h; exact Or.inr ⟨h2, h3⟩
  | _ => exact h.elim

/-- Stop, said in plain words, runs at once: it sends nothing, only lowers the level to 2 at most, and
only cancels (api.rs 1126 to 1158). -/
theorem serve_stop (s : St) (c : Caller) (hsc : "heart.ask" ∈ c.scopes) :
    step D s (.serve c .stop) = stopStep s ∧ (stopStep s).sent = s.sent ∧
    (stopStep s).level ≤ 2 ∧ (stopStep s).level ≤ s.level ∧
    ∀ a ∈ (stopStep s).actions, a.status = .cancelled ∨ a ∈ s.actions := by
  refine ⟨by simp [step, hsc, serveStep], rfl, by simp [stopStep]; omega, by simp [stopStep]; omega, ?_⟩
  intro a ha
  simp only [stopStep, St.cancelWhere, List.mem_map] at ha
  obtain ⟨b, hb, rfl⟩ := ha
  split
  · exact Or.inl rfl
  · exact Or.inr hb

/-- An approval or a firing, by a person, with proof of presence for digest `d`. -/
def ApprovedBy (e : Ev) (d : Digest) : Prop :=
  ∃ c id, (e = .approve c id ∨ e = .fire c id) ∧ c.kind = .human ∧ d ∈ c.presence

theorem step_serve_confirmed (s : St) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent) :
    x ∈ s.sent ∨ ((∃ p, x.origin = .ai p .serve) → x.risk ≠ .read → ApprovedBy e (D x.content)) := by
  rcases step_send_facts s e x hx with h | h
  · exact Or.inl h
  right; intro ⟨p, hp⟩ hr
  cases e with
  | invoke c cap args fl =>
    obtain ⟨rfl, _⟩ := h; exact absurd (ofCaller_serve hp) (by simp)
  | serve c i =>
    cases i with
    | cap cap args => obtain ⟨rfl, h2, _⟩ := h; exact absurd h2 hr
    | _ => exact h.elim
  | approve c id => exact ⟨c, id, Or.inl rfl, h.1, h.2⟩
  | fire c id => exact ⟨c, id, Or.inr rfl, h.1, h.2⟩
  | playbook pb cap args => obtain ⟨rfl, _⟩ := h; simp at hp
  | schedule a cap args => obtain ⟨rfl, _⟩ := h; exact absurd (ofCaller_serve hp) (by simp)
  | propose cap args by_ use => obtain ⟨rfl, _⟩ := h; simp at hp
  | _ => exact h.elim

/-- **Proposition 3, Confirmed Change** (paper line 611). "In a conforming Core, every state change
caused by `serve`, other than stopping autonomy, is confirmed through the approval path before it
runs."

A change is anything sent whose risk is not `read` (the one-door rule). Every such thing that came from
`serve` (`initiator` `ai`, on behalf of the caller) was sent by an approval or a firing of a person with
proof of presence for its own digest. With `serve_sends_only_reads` (`serve` itself sends only reads) and
`serve_stop` (Stop runs at once and only lowers), this is the proposition. The plain-words row ("Only
'stop' skips the queue") is `serve_stop` with this theorem. The wider reading "no change runs without
passing the gate" is `every_change_passes_gate` below. -/
theorem confirmed_change (s0 : St) (h0 : s0.sent = []) (es : List Ev) (x : Sent)
    (hx : x ∈ (run D s0 es).sent) (hserve : ∃ p, x.origin = .ai p .serve) (hr : x.risk ≠ .read) :
    ∃ e ∈ es, ApprovedBy e (D x.content) := by
  rcases run_sent (D := D)
      (fun _ e x => (∃ p, x.origin = .ai p .serve) → x.risk ≠ .read → ApprovedBy e (D x.content))
      (fun s e x hx => step_serve_confirmed s e x hx) es s0 x hx with h | ⟨_, e, he, hp⟩
  · simp [h0] at h
  · exact ⟨e, he, hp hserve hr⟩

/-- How a change passed the gate at an event. -/
def GatePassed (D : Content → Digest) (s : St) : Ev → Sent → Prop
  | .approve c _, x => c.kind = .human ∧ D x.content ∈ c.presence
  | .fire c _, x => c.kind = .human ∧ D x.content ∈ c.presence
  | .invoke c cap _ fl, x =>
      fl = some (D x.content) ∨ (c.kind = .human ∧ D x.content ∈ c.presence) ∨ invokeGate s c cap = .run
  | .playbook pbId cap _, _ => ∃ pb ∈ s.playbooks, pb.id = pbId ∧ playbookGate s pb cap = .run
  | .schedule a cap _, _ => scheduleGate s a cap = .run
  | .propose cap _ _ _, _ => proposeGate s cap = .run
  | _, _ => False

/-- Every change sent passed the gate: the gate said `run`, or a person approved or fired it with proof
of presence for its digest, or a person's own request carried that proof, or a fleet approval for its
digest came with it. -/
theorem every_change_passes_gate (s : St) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent)
    (hr : x.risk ≠ .read) : x ∈ s.sent ∨ GatePassed D s e x := by
  rcases step_send_facts s e x hx with h | h
  · exact Or.inl h
  right
  cases e with
  | invoke c cap args fl => obtain ⟨rfl, _, _, h3⟩ := h; exact h3
  | serve c i =>
    cases i with
    | cap cap args => obtain ⟨rfl, h2, _⟩ := h; exact absurd h2 hr
    | _ => exact h.elim
  | approve c id => exact h
  | fire c id => exact h
  | playbook pbId cap args =>
    obtain ⟨rfl, pb, hpb, hid, hg, _⟩ := h; exact ⟨pb, hpb, hid, hg⟩
  | schedule a cap args => exact h.2
  | propose cap args by_ use => exact h.2.2
  | _ => exact h.elim

/-! ## Proposition 4: No Authority Escalation -/

/-- `A(p)` for a route: authority is clearance and scopes (API Standard 7.3; Part 6, Section 5.1). A
capability is within `p`'s authority through a route when it is within `p`'s clearance and `p` holds the
route's scope. -/
def A (p : Caller) (scope : String) (cap : Cap) : Prop := cap.level ≤ p.clearance ∧ scope ∈ p.scopes

/-- `K`: the capabilities whose `callers` include `ai`. `callers` says which kind of initiator may call
a capability; it is not authority. -/
def K (cap : Cap) : Prop := cap.permits .ai = true

@[simp] theorem St.apply_nextId (s : St) (a : Action) (p : Option Principal) (o : Out) :
    (s.apply a p o).nextId = if o = .none then s.nextId else s.nextId + 1 := by
  cases o <;> rfl

/-- Nobody but a person approves or fires: an AI's or a peer's approval, or a rule's, changes nothing
(api.rs 2621, hazard.rs 220). -/
theorem only_a_person_approves (s : St) (c : Caller) (id : Nat) (hk : c.kind ≠ .human) :
    step D s (.approve c id) = s ∧ step D s (.fire c id) = s := by
  constructor
  · simp only [step, approveStep]
    split
    · rfl
    · split
      · rename_i h; simp at h; exact absurd h.1.1.2 hk
      · rfl
  · simp only [step, fireStep]
    split
    · rfl
    · split
      · split
        · rename_i h; simp at h; exact absurd h.1.1.1 hk
        · rfl
      · rfl

/-- An AI's own request (a caller of kind `ai`, such as an agent with a delegated token) makes an Action
only within that caller's own authority, and only for a capability whose `callers` include its kind. -/
theorem ai_own_request (s : St) (c : Caller) (cap : Cap) (args : Nat) (fl : Option Digest)
    (h : (step D s (.invoke c cap args fl)).nextId ≠ s.nextId) :
    A c "heart.invoke" cap ∧ cap.permits c.kind = true := by
  simp only [step] at h
  split at h
  case isFalse => exact absurd rfl h
  rename_i hsc
  simp only [invokeStep, St.apply_nextId] at h
  split at h
  · exact absurd rfl h
  · rename_i ho
    unfold invokeOut at ho
    split at ho
    · exact absurd rfl ho
    · rename_i h1
      split at ho
      · exact absurd rfl ho
      · rename_i h2
        exact ⟨⟨by omega, by simpa using hsc⟩, by simpa using h2⟩

/-- **Proposition 4, No Authority Escalation** (paper line 618). "Let `A(p)` be the set of operations
principal `p` may perform. An AI-initiated action on behalf of `p` has authority `A(ai, p) ⊆ A(p)`",
with `A(ai, p) = A(p) ∩ K`, authority being clearance and scopes (API Standard 7.3; Core Standard 6.2
rule 1).

If `serve` makes any Action at all for `p` on a capability (sent or waiting, `initiator` `ai` on behalf
of `p`), then `p` holds `heart.ask` (for `serve` itself), the capability is within `p`'s authority through
its own route (`A p "heart.invoke" cap`: clearance and the scope `invokeCapability` needs), and it is in
`K`. `serve_operation_authority` is the same for an operation and its own scope. The one exception is
Stop, which needs only `heart.ask` and only lowers (`serve_stop`). With `only_a_person_approves`,
`confirmed_change` and `ai_own_request`. -/
theorem no_authority_escalation (s : St) (c : Caller) (cap : Cap) (args : Nat)
    (h : (step D s (.serve c (.cap cap args))).nextId ≠ s.nextId) :
    "heart.ask" ∈ c.scopes ∧ A c "heart.invoke" cap ∧ K cap := by
  simp only [step] at h
  split at h
  case isFalse => exact absurd rfl h
  rename_i hask
  simp only [serveStep] at h
  split at h
  case isFalse => exact absurd rfl h
  rename_i hsc
  simp only [St.apply_nextId] at h
  split at h
  · exact absurd rfl h
  · rename_i ho
    unfold serveOut at ho
    split at ho
    · exact absurd rfl ho
    · rename_i h1
      split at ho
      · exact absurd rfl ho
      · rename_i h2
        simp [scopeOk] at hsc
        exact ⟨by simpa using hask, ⟨by omega, hsc.2⟩, by simpa [K] using h2⟩

/-- The same for a changing operation reached through `serve`: `p` holds `heart.ask` and the scope the
operation needs when called directly. -/
theorem serve_operation_authority (s : St) (c : Caller) (target : Nat) (risk : Risk)
    (scope : Option String) (args : Nat)
    (h : (step D s (.serve c (.opChange target risk scope args))).nextId ≠ s.nextId) :
    "heart.ask" ∈ c.scopes ∧ ∀ sc, scope = some sc → sc ∈ c.scopes := by
  simp only [step] at h
  split at h
  case isFalse => exact absurd rfl h
  rename_i hask
  simp only [serveStep] at h
  split at h
  case isFalse => exact absurd rfl h
  rename_i hsc
  refine ⟨by simpa using hask, fun sc hs => ?_⟩
  subst hs; simp [scopeOk] at hsc; exact hsc.2

/-- A state to start from: level 4 (`act`), nothing yet. -/
def s0 : St :=
  { actions := [], level := 4, brainModule := false, brainUses := [], hadLease := false, lockout := false,
    playbooks := [], nextId := 0, sent := [] }

/-! ## Proposition 10: Brainless Is Safe -/

/-- Person-sanctioned: it changes nothing (a read), or a person approved it (proof of presence or a fleet
approval for its digest), or it is a person's own request, or a person-written allowlist entry covers
it for its initiator kind, or an adopted Playbook runs it. -/
def Sanctioned (D : Content → Digest) (s : St) (e : Ev) (x : Sent) : Prop :=
  x.risk = .read ∨ Evidence e (D x.content) ∨ x.origin.kind = .human ∨
  (∃ cap, e.cap? = some cap ∧ x.origin.kind ∈ cap.allowFor) ∨
  (∃ pb, x.origin = .rule pb ∧ ∃ p ∈ s.playbooks, p.id = pb)

theorem step_sanctioned (s : St) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent) :
    x ∈ s.sent ∨ Sanctioned D s e x := by
  rcases step_send_facts s e x hx with h | h
  · exact Or.inl h
  right
  cases e with
  | invoke c cap args fl =>
    obtain ⟨rfl, _, _, h3⟩ := h
    rcases h3 with h3 | h3 | h3
    · exact Or.inr (Or.inl (Or.inr h3))
    · exact Or.inr (Or.inl (Or.inl ⟨c, rfl, h3.1, h3.2⟩))
    · by_cases hk : c.kind = .human
      · exact Or.inr (Or.inr (Or.inl (by rw [ofCaller_kind]; exact hk)))
      · rcases gate_run_automatic hk h3 with h4 | h4
        · exact Or.inl h4
        · refine Or.inr (Or.inr (Or.inr (Or.inl ⟨cap, rfl, ?_⟩)))
          rw [ofCaller_kind]; simp at h4; exact h4.2
  | serve c i =>
    cases i with
    | cap cap args => obtain ⟨rfl, h2, _⟩ := h; exact Or.inl h2
    | _ => exact h.elim
  | approve c id => exact Or.inr (Or.inl (Or.inl ⟨c, rfl, h.1, h.2⟩))
  | fire c id => exact Or.inr (Or.inl (Or.inl ⟨c, rfl, h.1, h.2⟩))
  | playbook pbId cap args =>
    obtain ⟨rfl, pb, hpb, hid, _⟩ := h
    exact Or.inr (Or.inr (Or.inr (Or.inr ⟨pbId, rfl, pb, hpb, hid⟩)))
  | schedule a cap args =>
    obtain ⟨rfl, h2⟩ := h
    by_cases hk : a.kind = .human
    · exact Or.inr (Or.inr (Or.inl (by rw [ofCaller_kind]; exact hk)))
    · rcases gate_run_automatic hk h2 with h4 | h4
      · exact Or.inl h4
      · refine Or.inr (Or.inr (Or.inr (Or.inl ⟨cap, rfl, ?_⟩)))
        rw [ofCaller_kind]; simpa using h4
  | propose cap args by_ use =>
    obtain ⟨rfl, _, h3⟩ := h
    rcases gate_run_automatic (by simp) h3 with h4 | h4
    · exact Or.inl h4
    · exact Or.inr (Or.inr (Or.inr (Or.inl ⟨cap, rfl, by simpa [Origin.kind] using h4⟩)))
  | _ => exact h.elim

/-- Without a brain, no brain answer is taken: a Proposal changes nothing (consult.rs 418 to 421). -/
theorem brainless_takes_no_proposal (s : St) (hs : s.brainless) (cap : Cap) (args : Nat)
    (by_ : Option Principal) (use : Nat) : step D s (.propose cap args by_ use) = s := by
  obtain ⟨h1, h2⟩ := hs
  simp [step, proposeStep, proposeOut, St.brainAllows, h1, h2, St.apply]

/-- Going brainless after a lease cancels every waiting or approved AI-initiated Action
(brain.rs 1603 to 1612). -/
theorem brain_loss_cancels_ai (s : St) (hl : s.hadLease = true) :
    ∀ a ∈ (step D s .brainLoss).actions, a.origin.kind = .ai → a.status ≠ .awaiting ∧ a.status ≠ .approved := by
  intro a ha hk
  simp only [step, brainLossStep, hl, ↓reduceIte, St.cancelWhere, List.mem_map] at ha
  obtain ⟨b, _, rfl⟩ := ha
  split
  · simp
  · rename_i hc
    simp_all

/-- **Proposition 10, Brainless Is Safe** (paper line 968). "In the brainless state, every Action a
conforming Core performs is person-sanctioned."

In a brainless state (the `brain` module, no use allowed), everything the Core sends is
person-sanctioned (`Sanctioned`), and nothing comes from a brain's answer: a Proposal changes nothing.
With `brain_loss_cancels_ai`, the AI work that waited when the brain went is cancelled.

Narrower than the prose: a read counts as sanctioned, as it changes nothing (an AI's read through
`serve` or its own token still runs while brainless); "basic self-care" (Minimum Tending) has no
mechanism of its own in the reference Core, so it is not a case here; the undo of a Trial is part of its
first Action. Note for the paper's proof: it says that no new AI-initiated Action can arise while
brainless; in the code, `serve` by recall and an AI caller with a delegated token still create
AI-initiated Actions (`note_brainless_ai_action`), and they pass the gate, so the proposition holds. -/
theorem brainless_is_safe (s : St) (hs : s.brainless) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent) :
    x ∈ s.sent ∨ (Sanctioned D s e x ∧ ∀ cap args by_ use, e ≠ .propose cap args by_ use) := by
  cases e with
  | propose cap args by_ use =>
    rw [brainless_takes_no_proposal s hs] at hx; exact Or.inl hx
  | _ =>
    rcases step_sanctioned s _ x hx with h | h
    · exact Or.inl h
    · exact Or.inr ⟨h, fun _ _ _ _ h' => by cases h'⟩

/-- Along any run, everything sent is person-sanctioned at the event that sent it. -/
theorem every_send_sanctioned (s0 : St) (h0 : s0.sent = []) (es : List Ev) (x : Sent)
    (hx : x ∈ (run D s0 es).sent) : ∃ s, ∃ e ∈ es, Sanctioned D s e x := by
  rcases run_sent (D := D) (Sanctioned D) (fun s e x hx => step_sanctioned s e x hx) es s0 x hx with h | h
  · simp [h0] at h
  · exact h

/-- While brainless, a plain request still makes an AI-initiated Action (waiting for a person). -/
theorem note_brainless_ai_action :
    let s : St := { s0 with brainModule := true }
    let pat : Caller := ⟨.human, some 1, 0, [], ["heart.ask"]⟩
    s.brainless ∧ ((step D s (.serve pat (.opChange 3 .write none 0))).actions.map (·.origin.kind)) = [.ai] := by
  simp [St.brainless, s0, step, serveStep, St.add, Origin.kind, scopeOk]

end

end HeartProofs.Gate
