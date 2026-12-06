-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Gate.Basic
/-!
# What runs: the Core's Actions as a state machine

The decision logic of the HEART Core that decides whether an Action runs, as the Rust code is written,
with I/O, time and cryptography abstracted. One event is one call into the Core.

| Event | Rust |
|---|---|
| `invoke` | `Core::invoke`, api.rs 2126 to 2340 (a direct `POST .../invoke`, `serve = None`) |
| `serve` | `Core::serve` and `act_on_intent`, serve.rs 194 to 404, and `invoke` with `serve = Some` |
| `approve` | `Core::decide` with `approve`, api.rs 2587 to 2671; `approve_hazardous`, hazard.rs 177 |
| `cancel` | `Core::decide` with `deny` or `cancel`, api.rs 2598 to 2654 |
| `fire` | `Core::execute`, hazard.rs 208 to 245 |
| `playbook` | a Playbook's run, api.rs 2440 to 2497 |
| `schedule` | a schedule's run, manage.rs 1596 to 1646 |
| `propose` | `propose_for` and `propose_checked`, consult.rs 414 to 537 |
| `stop` | `stop_autonomy`, api.rs 1126 to 1158 |
| `lease`, `brainLoss` | a lease accepted (brain.rs 996) and `go_brainless`, brain.rs 1570 to 1622 |
| `lockout` | a lockout placed or removed (machine.rs 104) |

Abstractions, each a place where this model is wider or narrower than the code:

* **Cryptography.** The digest is a parameter `D : Content → Digest`. A caller's `presence` is the list
  of digests the host verified a person's proof for (`Caller::presence`). A fleet approval is the digest
  the pinned Gateway signed (fleet.rs 48 to 108 binds the same fields as the digest: system, Action id,
  operation, arguments, physical). Nothing is assumed about either here; the theorems that need
  unforgeability take it as a hypothesis.
* **Guards, interlocks, control, timing.** `check_guards`, `next_interlock`, control and
  `Heart-Valid-Until` can only stop an Action from being sent. The model sends at the moment the code
  decides to run, so it sends at least what the code sends. The timing of interlock reads is modelled in
  `Gate/Mission.lean`, where it matters.
* **Risk.** `risk` is the effective risk (`effective_risk`, `riskWhen` applied). `allowFor` is the list of
  initiator kinds for which a person-written allowlist entry covers this request (`allowlisted`:
  target, initiator kind, envelope and counters, consult.rs 184).
* **Trials.** A Trial's later steps and its undo are covered by its first Action's digest (consult.rs
  521 to 526); the model treats a Trial as its first Action.
* **Operations.** Operations that `operation_gate` lets through free of the gate (`Gate::Free`: reads,
  claims, control renewals) create no Action and are outside this model, as they are outside "every
  Action". `serve`'s changing operations are modelled (`Intent.opChange`).
* **The device's presence button** (`Proof::Button`, api.rs 1739 to 1757) serves only a person's own
  `runConfirmed` request, which then waits for a press on the machine; it is not modelled. It adds
  nothing an AI or a peer can use.
* **Stop and Trials.** Stop also undoes running Trials (`stop_trials`); an undo restores values its
  first Action's digest covers, and is not modelled as a separate send.
* **Two approvals.** `approvalsRequired` above 1 for a hazardous Action is not modelled: one approval by a
  present person arms it. Every theorem here needs only one.
-/
namespace HeartProofs.Gate

abbrev Digest := Nat
abbrev Principal := Nat

/-- A caller (`core_impl.rs`, `Caller`): kind, principal, clearance, the digests the host verified a
proof of presence for, and the token's scopes. -/
structure Caller where
  kind : Kind
  principal : Option Principal
  clearance : Nat
  presence : List Digest
  scopes : List String
  deriving Repr, DecidableEq

/-- A capability as the gate sees it. -/
structure Cap where
  name : Nat
  risk : Risk
  physical : Bool
  level : Nat
  callers : Option (List Kind)
  allowFor : List Kind
  deriving Repr, DecidableEq

/-- `callers`, with its default `["human"]` (api.rs 2134). -/
def Cap.permits (c : Cap) (k : Kind) : Bool := (c.callers.getD [.human]).contains k

/-- What an Action's digest covers (Paper, Definition "Action digest"; api.rs 1764 to 1775): its id, its
target (capability or operation), its arguments and whether it is physical. -/
structure Content where
  id : Nat
  target : Nat
  args : Nat
  physical : Bool
  deriving Repr, DecidableEq

/-- Where an AI-initiated Action came from. -/
inductive AiSrc where
  | api | serve | brain | schedule
  deriving Repr, DecidableEq

/-- The initiator of an Action (`initiator`). -/
inductive Origin where
  | person (p : Option Principal)
  | ai (onBehalfOf : Option Principal) (src : AiSrc)
  | peer (p : Option Principal)
  | rule (playbook : Nat)
  deriving Repr, DecidableEq

def Origin.kind : Origin → Kind
  | .person _ => .human | .ai _ _ => .ai | .peer _ => .peer | .rule _ => .rule

/-- `initiator.id`, compared with the approver (api.rs 2626 to 2629). -/
def Origin.initiatorId : Origin → Option Principal
  | .person p => p | .peer p => p | _ => none

/-- The initiator of a caller's own request (api.rs 2283 to 2286). -/
def Origin.ofCaller (c : Caller) (src : AiSrc) : Origin :=
  match c.kind with
  | .human => .person c.principal
  | .ai => .ai c.principal src
  | .peer => .peer c.principal
  | .rule => .rule 0

inductive Status where
  | awaiting | approved | armed (by_ : Option Principal) | running | cancelled
  deriving Repr, DecidableEq

structure Action where
  content : Content
  risk : Risk
  origin : Origin
  status : Status
  deriving Repr, DecidableEq

/-- One thing sent to the machine: what, at what risk, from whom. -/
structure Sent where
  content : Content
  risk : Risk
  origin : Origin
  deriving Repr, DecidableEq

def Action.toSent (a : Action) : Sent := ⟨a.content, a.risk, a.origin⟩

/-- An adopted, enabled Playbook (`_adopted`): what it may run, whether it was adopted as physical, and
the targets its own allowlist entry covers. -/
structure Playbook where
  id : Nat
  caps : List Nat
  physical : Bool
  ownEntry : List Nat
  deriving Repr, DecidableEq

structure St where
  actions : List Action
  level : Nat
  brainModule : Bool
  brainUses : List Nat
  hadLease : Bool
  lockout : Bool
  playbooks : List Playbook
  nextId : Nat
  sent : List Sent
  deriving Repr

/-- `brain_allows`, brain.rs 679: always true without the `brain` module. -/
def St.brainAllows (s : St) (u : Nat) : Bool := !s.brainModule || s.brainUses.contains u

/-- Brainless: the `brain` module, and no use allowed now (`brain_state`, brain.rs 635). -/
def St.brainless (s : St) : Prop := s.brainModule = true ∧ s.brainUses = []

def St.mode (s : St) : Mode := modeOf s.level

/-! ## Helpers: the only three ways the model changes the store -/

def St.add (s : St) (a : Action) : St :=
  { s with actions := a :: s.actions, nextId := s.nextId + 1 }

/-- A new Action, sent at once (`run_action`). -/
def St.addSend (s : St) (a : Action) : St :=
  { s with actions := { a with status := .running } :: s.actions, nextId := s.nextId + 1,
           sent := a.toSent :: s.sent }

def St.setStatus (s : St) (id : Nat) (st : Status) : St :=
  { s with actions := s.actions.map (fun a => if a.content.id = id then { a with status := st } else a) }

/-- An existing Action, sent now. -/
def St.runOld (s : St) (a : Action) : St :=
  { s.setStatus a.content.id .running with sent := a.toSent :: s.sent }

def St.find (s : St) (id : Nat) : Option Action := s.actions.find? (fun a => a.content.id = id)

/-- Cancels every Action whose status is waiting or approved and that `p` selects. -/
def St.cancelWhere (s : St) (p : Action → Bool) : St :=
  { s with actions := s.actions.map (fun a =>
      if (a.status = .awaiting || a.status = .approved) && p a then { a with status := .cancelled } else a) }

/-! ## The events -/

/-- What `serve` made of a plain request. -/
inductive Intent where
  | stop
  | cap (cap : Cap) (args : Nat)
  | opRead
  | opChange (target : Nat) (risk : Risk) (scope : Option String) (args : Nat)
  | none
  deriving Repr

inductive Ev where
  | invoke (c : Caller) (cap : Cap) (args : Nat) (fleet : Option Digest)
  | serve (c : Caller) (i : Intent)
  | approve (c : Caller) (id : Nat)
  | cancel (id : Nat)
  | fire (c : Caller) (id : Nat)
  | playbook (pb : Nat) (cap : Cap) (args : Nat)
  | schedule (author : Caller) (cap : Cap) (args : Nat)
  | propose (cap : Cap) (args : Nat) (by_ : Option Principal) (use : Nat)
  | stop
  | lease (uses : List Nat)
  | brainLoss
  | lockout (on : Bool)
  deriving Repr

/-- What one request does: nothing, arm, send now, or wait for a person. -/
inductive Out where
  | none | arm | send | wait
  deriving Repr, DecidableEq

/-- Applies an outcome to the store, for the new Action `a`. -/
def St.apply (s : St) (a : Action) (arm : Option Principal) : Out → St
  | .none => s
  | .arm => s.add { a with status := .armed arm }
  | .send => s.addSend a
  | .wait => s.add a

section
variable (D : Content → Digest)

/-- Whether a direct request is physical: `cap_physical || hazardous`, api.rs 2207. -/
def physicalOf (cap : Cap) : Bool := cap.physical || cap.risk == .hazardous

/-- The gate's decision for a direct request, api.rs 2206 to 2212. -/
def invokeGate (s : St) (c : Caller) (cap : Cap) : Decision :=
  gateDecide cap.risk (physicalOf cap) c.kind (!(cap.risk == .hazardous) && cap.allowFor.contains c.kind)
    s.mode s.level

def invokeContent (s : St) (cap : Cap) (args : Nat) : Content := ⟨s.nextId, cap.name, args, physicalOf cap⟩

/-- `proof_for`, api.rs 1718 to 1777, for the digest `dg` of the Action about to be created: a fleet
approval stands for any initiator, when the gate asks for a person (`some true`); otherwise only a
person's own `runConfirmed` request can carry proof (`some true`); a proof for another digest is refused
(`none`, 403 presence-invalid); no proof is `some false`. -/
def proofOf (c : Caller) (d : Decision) (dg : Digest) : Option Digest → Option Bool
  | some f => if f = dg then some (d == .runConfirmed || d == .approval) else none
  | none =>
    if c.kind == .human && d == .runConfirmed && !c.presence.isEmpty then
      (if c.presence.contains dg then some true else none)
    else some false

/-- What a request does once it has passed the clearance, `callers`, gate and lockout checks and its
proof was judged: armed (line 2306), run at once (line 2334) or waiting (line 2322). -/
def afterProof (hazardous : Bool) (d : Decision) : Option Bool → Out
  | none => .none
  | some pr => if hazardous && pr then .arm else if pr || d == .run then .send else .wait

/-- `Core::invoke` with `serve = None`, api.rs 2126 to 2340. -/
def invokeOut (s : St) (c : Caller) (cap : Cap) (args : Nat) (fleet : Option Digest) : Out :=
  if c.clearance < cap.level then .none                                -- 404, line 2131
  else if !cap.permits c.kind then .none                               -- 403, line 2136
  else if invokeGate s c cap == .refused || invokeGate s c cap == .never then .none   -- 2215 to 2220
  else if physicalOf cap && s.lockout then .none                       -- line 2221
  else afterProof (cap.risk == .hazardous) (invokeGate s c cap)
    (proofOf c (invokeGate s c cap) (D (invokeContent s cap args)) fleet)

def invokeStep (s : St) (c : Caller) (cap : Cap) (args : Nat) (fleet : Option Digest) : St :=
  s.apply ⟨invokeContent s cap args, cap.risk, Origin.ofCaller c .api, .awaiting⟩ c.principal
    (invokeOut D s c cap args fleet)

/-- `stop_autonomy`, api.rs 1126 to 1158: the level drops to 2 at most, and every waiting or approved
Action is cancelled. -/
def stopStep (s : St) : St :=
  { (s.cancelWhere (fun _ => true)) with level := min s.level 2 }

/-- `serve` for a capability, serve.rs 366 to 383, through `invoke` as `ai` on behalf of the caller
(api.rs 2133); anything but a read waits for a person (api.rs 2311 to 2313). -/
def serveGate (s : St) (cap : Cap) : Decision :=
  gateDecide cap.risk (physicalOf cap) .ai (!(cap.risk == .hazardous) && cap.allowFor.contains .ai) s.mode s.level

def serveOut (s : St) (c : Caller) (cap : Cap) : Out :=
  if c.clearance < cap.level then .none
  else if !cap.permits .ai then .none
  else if serveGate s cap == .refused || serveGate s cap == .never then .none
  else if physicalOf cap && s.lockout then .none
  else if cap.risk != .read then .wait
  else if serveGate s cap == .run then .send else .wait

/-- `scope_check`, api.rs 3311 to 3327, for a changing route: no scope is allowed; otherwise the caller
must have credentials and hold the scope. -/
def scopeOk (c : Caller) : Option String → Bool
  | none => true
  | some sc => c.principal.isSome && c.scopes.contains sc

/-- `serve`, serve.rs 194 to 404: Stop at once; otherwise, after grounding, the caller must hold the
scope of the target's own route (`serve_scope`, serve.rs 350 to 430: `heart.invoke` for a capability, the
operation's own scope for an operation), else it is refused and no Action is made; then a capability as
above, and a changing operation always waits; a read changes nothing. -/
def serveStep (s : St) (c : Caller) : Intent → St
  | .stop => stopStep s
  | .none => s
  | .opRead => s
  | .opChange target risk scope args =>
      if scopeOk c scope then s.add ⟨⟨s.nextId, target, args, false⟩, risk, .ai c.principal .serve, .awaiting⟩
      else s
  | .cap cap args =>
      if scopeOk c (some "heart.invoke") then
        s.apply ⟨⟨s.nextId, cap.name, args, physicalOf cap⟩, cap.risk, .ai c.principal .serve, .awaiting⟩ none
          (serveOut s c cap)
      else s

/-- `decide` with `approve`, api.rs 2587 to 2671: a waiting Action, a person who is not its initiator,
with proof of presence for its digest. A hazardous one is armed (hazard.rs 177 to 205). -/
def approveStep (s : St) (c : Caller) (id : Nat) : St :=
  match s.find id with
  | Option.none => s
  | some a =>
    if a.status == .awaiting && c.kind == .human
       && !(a.origin.initiatorId.isSome && a.origin.initiatorId == c.principal)
       && c.presence.contains (D a.content) then
      if a.risk == .hazardous then s.setStatus id (.armed c.principal)
      else s.runOld a
    else s

/-- `execute`, hazard.rs 208 to 245: an armed Action, fired by the person who armed it, with fresh proof
of presence for its digest. -/
def fireStep (s : St) (c : Caller) (id : Nat) : St :=
  match s.find id with
  | Option.none => s
  | some a =>
    match a.status with
    | .armed by_ =>
      if c.kind == .human && c.principal.isSome && c.principal == by_ && c.presence.contains (D a.content)
      then s.runOld a else s
    | _ => s

/-- A Playbook's run, api.rs 2440 to 2497. -/
def playbookGate (s : St) (pb : Playbook) (cap : Cap) : Decision :=
  gateDecide cap.risk cap.physical .rule (cap.allowFor.contains .rule || pb.ownEntry.contains cap.name)
    s.mode s.level

def playbookOut (s : St) (pb : Playbook) (cap : Cap) : Out :=
  if s.mode == .observe && cap.risk != .read then .none
  else if !(cap.callers.getD []).contains .rule then .none
  else if !pb.caps.contains cap.name then .none
  else if cap.risk == .hazardous then .none
  else if playbookGate s pb cap != .run || (cap.physical && !pb.physical) then .wait
  else .send

def playbookStep (s : St) (pbId : Nat) (cap : Cap) (args : Nat) : St :=
  match s.playbooks.find? (fun p => p.id = pbId) with
  | Option.none => s
  | some pb =>
    s.apply ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, .rule pbId, .awaiting⟩ none
      (playbookOut s pb cap)

/-- A schedule's run as its author, manage.rs 1596 to 1646: never hazardous; a lockout refuses a
physical one (api.rs 1550); what needs a person waits for one. -/
def scheduleGate (s : St) (a : Caller) (cap : Cap) : Decision :=
  gateDecide cap.risk cap.physical a.kind (cap.allowFor.contains a.kind) s.mode s.level

def scheduleOut (s : St) (author : Caller) (cap : Cap) : Out :=
  if cap.risk == .hazardous then .none
  else if cap.physical && s.lockout then .none
  else if scheduleGate s author cap == .refused || scheduleGate s author cap == .never then .none
  else if scheduleGate s author cap == .run then .send else .wait

def scheduleStep (s : St) (author : Caller) (cap : Cap) (args : Nat) : St :=
  s.apply ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, Origin.ofCaller author .schedule, .awaiting⟩ none
    (scheduleOut s author cap)

/-- A brain's Proposal, consult.rs 414 to 537. With the `brain` module it must be the Command Center's
signed answer under the current lease (`brain_allows`, then `brain_check`). -/
def proposeGate (s : St) (cap : Cap) : Decision :=
  gateDecide cap.risk cap.physical .ai (cap.allowFor.contains .ai) s.mode s.level

def proposeOut (s : St) (cap : Cap) (use : Nat) : Out :=
  if !s.brainAllows use then .none
  else if s.mode == .observe then .none
  else if !(cap.callers.getD []).contains .ai then .none
  else if cap.risk == .destructive then .none
  else if proposeGate s cap == .run then .send else .wait

def proposeStep (s : St) (cap : Cap) (args : Nat) (by_ : Option Principal) (use : Nat) : St :=
  s.apply ⟨⟨s.nextId, cap.name, args, cap.physical⟩, cap.risk, .ai by_ .brain, .awaiting⟩ none
    (proposeOut s cap use)

/-- `go_brainless`, brain.rs 1570 to 1622: no lease, no use; when there was a lease, every waiting or
approved AI-initiated Action is cancelled. -/
def brainLossStep (s : St) : St :=
  let t := { s with brainUses := [], hadLease := false }
  if s.hadLease then t.cancelWhere (fun a => a.origin.kind == .ai) else t

def step (s : St) : Ev → St
  -- Each route needs its scope (`route_op`, api.rs 339 to 354): `heart.invoke` and `heart.ask`.
  | .invoke c cap args fleet => if c.scopes.contains "heart.invoke" then invokeStep D s c cap args fleet else s
  | .serve c i => if c.scopes.contains "heart.ask" then serveStep s c i else s
  | .approve c id => approveStep D s c id
  | .cancel id =>
      match s.find id with
      | some a => s.setStatus id
          (if a.status == .awaiting || a.status == .approved || a.status matches .armed _ then .cancelled
           else a.status)
      | Option.none => s
  | .fire c id => fireStep D s c id
  | .playbook pb cap args => playbookStep s pb cap args
  | .schedule author cap args => scheduleStep s author cap args
  | .propose cap args by_ use => proposeStep s cap args by_ use
  | .stop => stopStep s
  | .lease uses => { s with brainUses := uses, hadLease := true }
  | .brainLoss => brainLossStep s
  | .lockout on => { s with lockout := on }

def run (s : St) : List Ev → St
  | [] => s
  | e :: es => run (step D s e) es

end

/-! ## The store: what each helper does to `sent` -/

@[simp] theorem St.apply_sent (s : St) (a : Action) (p : Option Principal) (o : Out) :
    (s.apply a p o).sent = if o = .send then a.toSent :: s.sent else s.sent := by
  cases o <;> rfl

@[simp] theorem St.add_sent (s : St) (a : Action) : (s.add a).sent = s.sent := rfl
@[simp] theorem St.addSend_sent (s : St) (a : Action) : (s.addSend a).sent = a.toSent :: s.sent := rfl
@[simp] theorem St.setStatus_sent (s : St) (i : Nat) (t : Status) : (s.setStatus i t).sent = s.sent := rfl
@[simp] theorem St.runOld_sent (s : St) (a : Action) : (s.runOld a).sent = a.toSent :: s.sent := rfl
@[simp] theorem St.cancelWhere_sent (s : St) (p : Action → Bool) : (s.cancelWhere p).sent = s.sent := rfl
@[simp] theorem stopStep_sent (s : St) : (stopStep s).sent = s.sent := rfl
@[simp] theorem brainLossStep_sent (s : St) : (brainLossStep s).sent = s.sent := by
  unfold brainLossStep; split <;> rfl

theorem St.find_some {s : St} {id : Nat} {a : Action} (h : s.find id = some a) : a.content.id = id := by
  unfold St.find at h
  have := List.find?_some h
  simpa using this

/-- A property of each new thing sent, event by event, holds of everything sent along any run. -/
theorem run_sent {D : Content → Digest} (P : St → Ev → Sent → Prop)
    (h : ∀ s e x, x ∈ (step D s e).sent → x ∈ s.sent ∨ P s e x) :
    ∀ (es : List Ev) (s0 : St) x, x ∈ (run D s0 es).sent →
      x ∈ s0.sent ∨ ∃ s, ∃ e ∈ es, P s e x := by
  intro es
  induction es with
  | nil => intro s0 x hx; exact Or.inl hx
  | cons e es ih =>
    intro s0 x hx
    rcases ih (step D s0 e) x hx with h1 | ⟨s, e', he', hp⟩
    · rcases h s0 e x h1 with h2 | h2
      · exact Or.inl h2
      · exact Or.inr ⟨s0, e, List.mem_cons_self .., h2⟩
    · exact Or.inr ⟨s, e', List.mem_cons_of_mem _ he', hp⟩

end HeartProofs.Gate
