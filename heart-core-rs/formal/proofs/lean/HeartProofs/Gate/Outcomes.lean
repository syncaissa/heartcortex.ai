-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Gate.Machine
/-!
# When each request is sent at once

One lemma per entry point: what must hold when the Core sends the new Action at once (`Out.send`).
-/
namespace HeartProofs.Gate

/-- The gate runs a non-person's Action at once only if it is a read or an allowlist entry covers it. -/
theorem gate_run_automatic {risk : Risk} {physical : Bool} {kind : Kind} {allow : Bool} {mode : Mode}
    {level : Nat} (hk : kind ≠ .human) (h : gateDecide risk physical kind allow mode level = .run) :
    risk = .read ∨ allow = true := by
  cases kind <;> simp at hk <;> cases risk <;> cases physical <;> cases mode <;> cases allow <;>
  simp_all [gateDecide, Kind.isAiOrPeer] <;> (try (by_cases h5 : 5 ≤ level <;> simp_all))

theorem gate_run_ai_peer_safe {risk : Risk} {physical : Bool} {kind : Kind} {allow : Bool} {mode : Mode}
    {level : Nat} (hk : kind.isAiOrPeer = true) (h : gateDecide risk physical kind allow mode level = .run) :
    risk ≠ .destructive ∧ risk ≠ .hazardous ∧ physical = false := by
  have := gate_ai_peer_dangerous risk physical kind allow mode level hk
  refine ⟨?_, ?_, ?_⟩
  · intro hr; rcases this (Or.inl hr) with h1 | h1 <;> simp_all
  · intro hr; rcases this (Or.inr (Or.inl hr)) with h1 | h1 <;> simp_all
  · cases hp : physical
    · rfl
    · rcases this (Or.inr (Or.inr hp)) with h1 | h1 <;> simp_all

section
variable {D : Content → Digest}

theorem afterProof_send {hz : Bool} {d : Decision} {p : Option Bool} (h : afterProof hz d p = .send) :
    p = some true ∨ (p = some false ∧ d = .run) := by
  cases p with
  | none => simp [afterProof] at h
  | some pr => cases pr <;> cases hz <;> cases d <;> simp [afterProof] at h ⊢

theorem proofOf_true {c : Caller} {d : Decision} {dg : Digest} {fl : Option Digest}
    (h : proofOf c d dg fl = some true) : fl = some dg ∨ (fl = none ∧ c.kind = .human ∧ dg ∈ c.presence) := by
  cases fl with
  | some f =>
    by_cases hf : f = dg
    · exact Or.inl (by rw [hf])
    · simp [proofOf, hf] at h
  | none =>
    simp only [proofOf] at h
    by_cases hc : (c.kind == .human && d == .runConfirmed && !c.presence.isEmpty) = true
    · by_cases hin : c.presence.contains dg = true
      · simp at hc; exact Or.inr ⟨rfl, hc.1.1, by simpa using hin⟩
      · simp only [hc, ↓reduceIte] at h; simp at h hin; exact absurd h hin
    · simp [hc] at h

theorem proofOf_false {c : Caller} {d : Decision} {dg : Digest} {fl : Option Digest}
    (h : proofOf c d dg fl = some false) : fl = none ∨ fl = some dg := by
  cases fl with
  | none => exact Or.inl rfl
  | some f =>
    by_cases hf : f = dg
    · exact Or.inr (by rw [hf])
    · simp [proofOf, hf] at h

theorem invokeOut_send {s : St} {c : Caller} {cap : Cap} {args : Nat} {fl : Option Digest}
    (h : invokeOut D s c cap args fl = .send) :
    cap.level ≤ c.clearance ∧ cap.permits c.kind = true ∧
    (fl = some (D (invokeContent s cap args)) ∨
     (c.kind = .human ∧ D (invokeContent s cap args) ∈ c.presence) ∨
     invokeGate s c cap = .run) := by
  unfold invokeOut at h
  split at h
  · simp at h
  rename_i h1
  split at h
  · simp at h
  rename_i h2
  split at h
  · simp at h
  split at h
  · simp at h
  refine ⟨by omega, by simpa using h2, ?_⟩
  rcases afterProof_send h with hp | ⟨_, hd⟩
  · rcases proofOf_true hp with h3 | ⟨_, h3, h4⟩
    · exact Or.inl h3
    · exact Or.inr (Or.inl ⟨h3, h4⟩)
  · exact Or.inr (Or.inr hd)

theorem serveOut_send {s : St} {c : Caller} {cap : Cap} (h : serveOut s c cap = .send) :
    cap.risk = .read ∧ physicalOf cap = false ∧ cap.level ≤ c.clearance ∧ cap.permits .ai = true := by
  unfold serveOut at h
  split at h
  · simp at h
  rename_i h1
  split at h
  · simp at h
  rename_i h2
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · simp at h
  rename_i h5
  split at h
  · rename_i h6
    have hr : cap.risk = .read := by simpa using h5
    have hrun : serveGate s cap = .run := by simpa using h6
    have := gate_run_ai_peer_safe (kind := .ai) rfl hrun
    exact ⟨hr, this.2.2, by omega, by simpa using h2⟩
  · simp at h

theorem playbookOut_send {s : St} {pb : Playbook} {cap : Cap} (h : playbookOut s pb cap = .send) :
    playbookGate s pb cap = .run ∧ (cap.risk = .read ∨ cap.allowFor.contains .rule = true ∨ pb.ownEntry.contains cap.name = true) ∧
    (cap.physical = true → pb.physical = true) ∧ pb.caps.contains cap.name = true := by
  unfold playbookOut at h
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · simp at h
  rename_i h3
  split at h
  · simp at h
  split at h
  · simp at h
  rename_i h5
  simp only [Bool.or_eq_true, bne_iff_ne, ne_eq, Bool.and_eq_true, Bool.not_eq_true', not_or,
    Decidable.not_not] at h5
  have hrun : playbookGate s pb cap = .run := h5.1
  refine ⟨hrun, ?_, ?_, by simpa using h3⟩
  · rcases gate_run_automatic (by simp) hrun with h6 | h6
    · exact Or.inl h6
    · right; simpa using h6
  · intro hp; have := h5.2; simp_all

theorem scheduleOut_send {s : St} {a : Caller} {cap : Cap} (h : scheduleOut s a cap = .send) :
    scheduleGate s a cap = .run := by
  unfold scheduleOut at h
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · rename_i h4; simpa using h4
  · simp at h

theorem proposeOut_send {s : St} {cap : Cap} {use : Nat} (h : proposeOut s cap use = .send) :
    s.brainAllows use = true ∧ proposeGate s cap = .run := by
  unfold proposeOut at h
  split at h
  · simp at h
  rename_i h1
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · simp at h
  split at h
  · rename_i h5; exact ⟨by simpa using h1, by simpa using h5⟩
  · simp at h

/-! ## Each event: where a new thing sent comes from -/

/-- The facts about one new thing sent, for each kind of event. -/
def SendFacts (D : Content → Digest) (s : St) : Ev → Sent → Prop
  | .invoke c cap args fl, x =>
      x = ⟨invokeContent s cap args, cap.risk, Origin.ofCaller c .api⟩ ∧
      cap.level ≤ c.clearance ∧ cap.permits c.kind = true ∧
      (fl = some (D x.content) ∨ (c.kind = .human ∧ D x.content ∈ c.presence) ∨ invokeGate s c cap = .run)
  | .serve c (.cap cap args), x =>
      x = ⟨⟨s.nextId, cap.name, args, physicalOf cap⟩, cap.risk, .ai c.principal .serve⟩ ∧
      cap.risk = .read ∧ physicalOf cap = false ∧ cap.level ≤ c.clearance ∧ cap.permits .ai = true
  | .serve _ _, _ => False
  | .approve c _, x => c.kind = .human ∧ D x.content ∈ c.presence
  | .fire c _, x => c.kind = .human ∧ D x.content ∈ c.presence
  | .playbook pbId cap args, x =>
      x = ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, .rule pbId⟩ ∧
      ∃ pb ∈ s.playbooks, pb.id = pbId ∧ playbookGate s pb cap = .run ∧
        (cap.risk = .read ∨ cap.allowFor.contains .rule = true ∨ pb.ownEntry.contains cap.name = true) ∧
        (cap.physical = true → pb.physical = true) ∧ pb.caps.contains cap.name = true
  | .schedule a cap args, x =>
      x = ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, Origin.ofCaller a .schedule⟩ ∧
      scheduleGate s a cap = .run
  | .propose cap args by_ use, x =>
      x = ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, .ai by_ .brain⟩ ∧ s.brainAllows use = true ∧
      proposeGate s cap = .run
  | _, _ => False

/-- Every new thing sent, at every event, comes with its `SendFacts`. -/
theorem step_send_facts (s : St) (e : Ev) (x : Sent) (hx : x ∈ (step D s e).sent) :
    x ∈ s.sent ∨ SendFacts D s e x := by
  cases e with
  | invoke c cap args fl =>
    simp only [step] at hx
    split at hx
    case isFalse => exact Or.inl hx
    simp only [invokeStep, St.apply_sent] at hx
    split at hx
    · rename_i ho
      rcases List.mem_cons.mp hx with hx | hx
      · right; subst hx
        exact ⟨rfl, invokeOut_send ho⟩
      · exact Or.inl hx
    · exact Or.inl hx
  | serve c i =>
    simp only [step] at hx
    split at hx
    case isFalse => exact Or.inl hx
    cases i with
    | stop => simp [serveStep] at hx; exact Or.inl hx
    | none => simp [serveStep] at hx; exact Or.inl hx
    | opRead => simp [serveStep] at hx; exact Or.inl hx
    | opChange t r sc a => simp only [serveStep] at hx; left; split at hx <;> simpa using hx
    | cap cap args =>
      simp only [serveStep] at hx
      split at hx
      case isFalse => exact Or.inl hx
      simp only [St.apply_sent] at hx
      split at hx
      · rename_i ho
        rcases List.mem_cons.mp hx with hx | hx
        · right; subst hx; exact ⟨rfl, serveOut_send ho⟩
        · exact Or.inl hx
      · exact Or.inl hx
  | approve c id =>
    simp only [step, approveStep] at hx
    split at hx
    · exact Or.inl hx
    · rename_i a ha
      split at hx
      · rename_i hc
        split at hx
        · exact Or.inl hx
        · rcases List.mem_cons.mp hx with hx | hx
          · right; subst hx
            simp only [Bool.and_eq_true, beq_iff_eq, Bool.not_eq_true', List.contains_iff_mem] at hc
            exact ⟨hc.1.1.2, by simpa [Action.toSent] using hc.2⟩
          · exact Or.inl hx
      · exact Or.inl hx
  | cancel id =>
    left
    simp only [step] at hx
    split at hx <;> simpa using hx
  | fire c id =>
    simp only [step, fireStep] at hx
    split at hx
    · exact Or.inl hx
    · split at hx
      · split at hx
        · rename_i hc
          rcases List.mem_cons.mp hx with hx | hx
          · right; subst hx
            simp only [Bool.and_eq_true, beq_iff_eq, List.contains_iff_mem] at hc
            exact ⟨hc.1.1.1, by simpa [Action.toSent] using hc.2⟩
          · exact Or.inl hx
        · exact Or.inl hx
      · exact Or.inl hx
  | playbook pbId cap args =>
    simp only [step, playbookStep] at hx
    split at hx
    · exact Or.inl hx
    · rename_i pb hpb
      simp only [St.apply_sent] at hx
      split at hx
      · rename_i ho
        rcases List.mem_cons.mp hx with hx | hx
        · right; subst hx
          have hm := List.mem_of_find?_eq_some hpb
          have hid := List.find?_some hpb
          refine ⟨rfl, pb, hm, by simpa using hid, playbookOut_send ho⟩
        · exact Or.inl hx
      · exact Or.inl hx
  | schedule a cap args =>
    simp only [step, scheduleStep, St.apply_sent] at hx
    split at hx
    · rename_i ho
      rcases List.mem_cons.mp hx with hx | hx
      · right; subst hx; exact ⟨rfl, scheduleOut_send ho⟩
      · exact Or.inl hx
    · exact Or.inl hx
  | propose cap args by_ use =>
    simp only [step, proposeStep, St.apply_sent] at hx
    split at hx
    · rename_i ho
      rcases List.mem_cons.mp hx with hx | hx
      · right; subst hx; exact ⟨rfl, proposeOut_send ho⟩
      · exact Or.inl hx
    · exact Or.inl hx
  | stop => simp [step] at hx; exact Or.inl hx
  | lease u => exact Or.inl hx
  | brainLoss => simp [step] at hx; exact Or.inl hx
  | lockout b => exact Or.inl hx

end

end HeartProofs.Gate
