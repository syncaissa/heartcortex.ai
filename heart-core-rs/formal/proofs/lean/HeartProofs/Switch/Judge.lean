-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Log
/-!
# The judge: the cut set, Cut, Lift and Lease

The second half of `heart-core/src/switch.rs`: the saved state (`CutSet`),
the monotonic clock step (`elapse`), the system's own cuts, Cut, Lift and
Lease, revocations, and the canonical state of the test vectors. Each Lean
function names the Rust function it follows (see `Switch/README.md`).

The state is typed. A refused message never changes it (the functions
return the new state only on success), with the two exceptions of the
standard: a forgery is counted (`countForgery`, by the caller), and a Lift
refused for a full store records `memory-full`.

**Smaller stores.** The Rust Core keeps the standard's store (4,096 IDs per
list, no fixed cut-set size) and never meets `memory-full`; its test runner
counts the 15 vectors with `capacity` as not for its store. This model
carries an optional `Capacity` (rule 9.4, README "capacity"): with `none`
every function is the Rust one; with `some` it adds the checks of the
reference implementation (`heart_switch.py`) for a smaller store.
-/
namespace HeartProofs.Switch

/-- One cut in force (`CutEntry`). -/
structure CutEntry where
  id : String
  role : String
  key : String
  scope : String
  kind : String
  model : Option (String × String)
  use_ : Option String
  category : String
  broad : Bool
  wide : Bool
  trip : Bool
  provisionalLeftMs : Option Nat
  limitProvisional : Bool
  logIndex : Option Nat
  epoch : Nat
  confirmers : List String
  ageMs : Nat
  why : String
  at_ : Nat
  liftKey : String
  /-- The cut's `mark` (rule 9.7), as it came; empty when it had none. -/
  mark : String := ""
  /-- Signed by the root key (rule 11.1 does not count it; not saved). -/
  byRoot : Bool := false
  /-- A safety cut (rule 13.2): the owner's cut on a suspected tamper, fault
  or danger (`safety: true`). Its Lift needs two parties. -/
  safety : Bool := false
  deriving Inhabited

/-- A record of the device ring (rule 11.1), or of the one unlogged slot
(rule 11): signer key, cut ID, age on the monotonic clock (`RingItem`). -/
structure RingItem where
  key : String
  id : String
  ageMs : Nat
  deriving Inhabited, BEq

/-- A complete Lift in its cooling-off (rule 13.1, `HeldLift`). -/
structure HeldLift where
  lift : String
  cut : String
  key : String
  epoch : Nat
  ageMs : Nat
  /-- Its hold when not the hour of rule 13.1 (0): a one-person safety
  Lift's 24 hours (rule 13.2). -/
  waitMs : Nat := 0
  /-- A drill's salt Lift (rule 9.7). -/
  drill : Bool := false
  deriving Inhabited, BEq

/-- A limited cut one signer made (`WideItem`), for the limits of rule 11. -/
structure WideItem where
  key : String
  id : String
  ageMs : Nat
  logged : Bool
  lasting : Bool
  deriving Inhabited

/-- A smaller store (README `capacity`): places in the cut set (one kept for
`memory-full`), IDs per limited list, and the ID of the `memory-full` cut. -/
structure Capacity where
  cuts : Nat
  ids : Nat
  memoryFullId : String
  deriving Inhabited

/-- The saved state of a judge (`CutSet`). Maps are association lists kept
sorted by key, like the Rust `BTreeMap`s. -/
structure CutSet where
  cuts : List CutEntry := []
  epoch : Nat := 0
  seen : List (String × List String) := []
  used : List String := []
  usedRestores : List String := []
  wideHistory : List WideItem := []
  lapsed : List String := []
  revoked : List String := []
  revokedUntil : List (String × String) := []
  revokedUntilShown : Bool := false
  witnessCerts : List JVal := []
  witnessCertsShown : Bool := false
  newestAt : List (String × Nat) := []
  timeFloor : Nat := 0
  former : List String := []
  forged : List Nat := [0, 0, 0, 0]
  forgedShown : Bool := false
  cap : Option Capacity := none
  idAge : List (String × Nat) := []
  /-- The device ring (rule 11.1). -/
  capRing : List RingItem := []
  /-- The one unlogged wide cut of the last 30 days, whoever signed it (rule 11). -/
  unloggedSlot : Option RingItem := none
  /-- Complete Lifts in their cooling-off (rule 13.1), at most 16. -/
  held : List HeldLift := []
  /-- The monotonic age of each drill ended by its salt in the last 30 days (rule 9.7),
  dated by when its cut was applied. -/
  drills : List Nat := []
  /-- The monotonic age of each drill ended by its salt that left the device ring (rule 9.7),
  dated likewise, for 60 days. -/
  drillRefunds : List Nat := []
  /-- The scratch epoch (rule 24): raised by a lease with `fresh`, a lapse
  longer than an hour and a drill. Never lowered. -/
  scratchEpoch : Nat := 0
  /-- The `policy.id` whose `policyProof` the system accepted (rule 3.5). -/
  policyProven : Option String := none
  /-- A lease with `policyProof` was accepted: never set back (rule 3.5). -/
  policyProofSeen : Bool := false
  /-- How long ago the lease ran out while no lease replaced it (rule 24); not saved. -/
  lapseMs : Option Nat := none
  /-- A lease with `policy` was accepted (rule 3.5): never set back. -/
  policySeen : Bool := false
  /-- The job of each key the system accepted a certificate for (rule 16). -/
  keyJobs : List (String × String) := []
  /-- The canonical form shows each member of the counting state (`capRing`, `unloggedSlot`,
  `held`, `policySeen`, `keyJobs`): a state that carried it. -/
  extraShown : List Bool := [false, false, false, false, false]
  /-- Likewise each protocol 3 member (`drills`, `scratchEpoch`, `policyProven`, `policyProofSeen`,
  `drillRefunds`). -/
  p3Shown : List Bool := [false, false, false, false, false]
  deriving Inhabited

/-- What applying a cut did (`Applied`). `memoryFull` is for a smaller store. -/
inductive Applied where
  | cut (c : CutEntry)
  | upgraded (c : CutEntry)
  | confirmed (c : CutEntry)
  | autonomyStop
  | drill
  | duplicate
  | memoryFull
  /-- A broad cut its step does not reach on this system (rule 9.8): nothing recorded. -/
  | staged

/-- What a Lift needs that it does not yet have (`LiftCheck`). -/
inductive LiftCheck where
  | lifts (cut : String)
  | needsOwner (cut : String)
  /-- Complete: held for its cooling-off (rule 13.1), or the hold given in ms
  (a one-person safety Lift's 24 hours, rule 13.2), then it removes this cut. -/
  | hold (cut : String) (waitMs : Nat)
  /-- A Lift for this cut is held already: the seconds left; nothing changes. -/
  | cooling (secs : Nat)

def OWN_WHY : List String := ["self-cut", "offline-ended", "moving", "state-rollback", "memory-full", "ai-off", "tamper"]
def OWNER_ALWAYS : List String := ["self-cut", "state-rollback", "memory-full", "ai-off", "tamper"]
def WARDEN_OWN : List String := ["ai-off", "tamper"]
/-- The system's own cuts that record a timer and a move the owner made:
lifted at once, with no cooling-off (rule 13.1). -/
def TIMER_OR_MOVE : List String := ["offline-ended", "moving"]

def DAY_MS : Nat := 24 * 3600000
/-- The per-system cap of cuts from others (rule 11.1): at most this many in
each window, on the saved monotonic clock. -/
def CAP_WINDOWS : List (Nat × Nat) := [(DAY_MS, 4), (30 * DAY_MS, 10), (365 * DAY_MS, 40)]
/-- A ring record leaves after the longest window. -/
def CAP_KEEP_MS : Nat := 365 * DAY_MS
/-- The cooling-off of a complete Lift (rule 13.1). -/
def COOLING_MS : Nat := 3600000
/-- The most Lifts held at once (rule 13.1). -/
def HELD_MAX : Nat := 16
/-- The shortest wait on the root path (rule 14). -/
def ROOT_PATH_MIN_MS : Nat := 3600000
/-- The buckets of a broad cut (rule 9.8). -/
def BUCKETS : Nat := 10000
/-- The buckets step 1, 2 and 3 reach (rule 9.8). -/
def stepBuckets (step : Nat) : Nat := if step ≤ 1 then 100 else if step == 2 then 1000 else 10000
/-- How long after the witnessed head of the cut's own log a step's
`rollout` entry may be dated (rule 9.8). -/
def stepAfterMs (step : Nat) : Nat := if step == 2 then 30 * 60000 else 60 * 60000
/-- Under a root, a proof counts only under a witnessed head at most this
old on the trusted time (rule 10.6). -/
def FRESH_MS : Nat := 3600000
/-- A lapse of the lease longer than this erases the brain's store (rule 24). -/
def LAPSE_ERASE_MS : Nat := 3600000
/-- Drills ended by their salt are counted over this long (rule 9.7). -/
def DRILL_WINDOW_MS : Nat := 30 * DAY_MS
/-- Drills ended by their salt also leave the device ring, but no 30 days, by
the drills' own dates, ever hold more than this many that left it (rule 9.7). -/
def DRILL_CAP_REFUNDS : Nat := 2
/-- A drill that left the device ring is remembered this long, by its date. -/
def DRILL_REFUND_KEEP_MS : Nat := 2 * DRILL_WINDOW_MS
/-- `drill_refund_ok` (rule 9.7): a drill of age `age` may leave the device
ring only if no 30 days that hold its date already hold `DRILL_CAP_REFUNDS`
drills that left it (`refunds`, their ages). Only the 30 days starting, in
age, at the drill or at a refund need be checked. -/
def drillRefundOk (refunds : List Nat) (age : Nat) : Bool :=
  (age :: refunds).all fun b =>
    !(decide (b ≤ age) && decide (age - b < DRILL_WINDOW_MS)) ||
      decide ((refunds.filter fun r => decide (b ≤ r) && decide (r - b < DRILL_WINDOW_MS)).length < DRILL_CAP_REFUNDS)
/-- The hold of an owner's safety cut lifted by the owner alone, on a system
whose Card states no second owner is enrolled (rule 13.2). -/
def SINGLE_PERSON_WAIT_MS : Nat := DAY_MS
/-- The most approvals one Lift or policy proof carries. -/
def APPROVALS_MAX : Nat := 8
/-- A relay blocks a source after this many failures in an hour, for an hour. -/
def RELAY_FAILURES : Nat := 10
def RELAY_BLOCK_MS : Nat := 3600000
/-- The refusal code of a Lift that waits for a fresh log proof (rule 10.6):
`202` with `proof: "stale"`. It changes nothing. -/
def PROOF_STALE : String := "proof-stale"
/-- A lease policy ends at most this long after a person approved it (rule 3.5). -/
def POLICY_MAX_MS : Nat := 30 * DAY_MS

/-- `bucket` (rule 9.8): SHA-256 of `"HEART-v1/bucket"`, a zero byte, the
signer's 32 key bytes, the cut ID, a zero byte and the system ID; its first
four bytes big-endian, modulo 10,000. -/
def bucket (key : ByteArray) (id system : String) : Nat :=
  let d := sha256 ("HEART-v1/bucket".toUTF8.push 0 ++ key ++ id.toUTF8 ++ (ByteArray.empty.push 0) ++ system.toUTF8)
  (d.get! 0).toNat * 2 ^ 24 + (d.get! 1).toNat * 2 ^ 16 + (d.get! 2).toNat * 2 ^ 8 + (d.get! 3).toNat
    |> (· % BUCKETS)

/-- `drill_mark` (rule 9.7): SHA-256 of `"HEART-v1/drill"`, a zero byte and the salt. -/
def drillMark (salt : ByteArray) : ByteArray := sha256 ("HEART-v1/drill".toUTF8.push 0 ++ salt)

/-- `b64u32_ok`: 32 bytes in canonical base64url. -/
def b64u32Ok (v : JVal) : Bool := v.asStr?.any fun s => s.length == 43 && (unb64 s).any (·.size == 32)

/-- A held Lift's hold: the cooling-off, or its own `waitMs`. -/
def HeldLift.wait (h : HeldLift) : Nat := if h.waitMs == 0 then COOLING_MS else h.waitMs

/-- The whole seconds left of a held Lift's hold, rounded up. -/
def HeldLift.coolingSec (h : HeldLift) : Nat := (h.wait - h.ageMs + 999) / 1000

/-- `fresh` (rule 10.6): a proof under a witnessed head of time `headMs`
counts on the trusted time `trusted` (0 for none) when at most an hour old. -/
def fresh (headMs trusted : Nat) : Bool := trusted == 0 || headMs + FRESH_MS ≥ trusted

/-- `reach_leaf` (rule 9.9): SHA-256 of a zero byte and the system's salted ID hash. -/
def reachLeaf (d : ByteArray) : ByteArray := sha256 ((ByteArray.empty.push 0) ++ d)

/-- `reach_ok` (rule 9.9): `reach` (`{index, size, path}`) proves `d` in
`entry`'s `reachRoot`. A reach that fails is no reach. -/
def reachOk (d : ByteArray) (reach entry : JVal) : Bool :=
  members reach ["index", "size", "path"] [] &&
  match (reach.get "index").asU64?.filter (· < 2 ^ 53), (reach.get "size").asU64?.filter (fun s => 1 ≤ s && s < 2 ^ 53),
      (reach.get "path").asArr?.filter (·.length ≤ 64) >>= (·.mapM (·.asStr? >>= unhex32)),
      (entry.get "reachRoot").asStr? >>= unhex32 with
  | some i, some n, some p, some r => rootFromPath i n (reachLeaf d) p == some r
  | _, _, _, _ => false

-- ---------------------------------------------------------------- small helpers

/-- Sorted association list: the value of `k`. -/
def amGet {β} (m : List (String × β)) (k : String) : Option β := (m.find? (·.1 == k)).map (·.2)

/-- Sorted association list: sets `k`. -/
def amSet {β} (m : List (String × β)) (k : String) (v : β) : List (String × β) :=
  match m with
  | [] => [(k, v)]
  | (k', v') :: rest =>
    if k == k' then (k, v) :: rest
    else if decide (k < k') then (k, v) :: (k', v') :: rest
    else (k', v') :: amSet rest k v

def strLe (a b : String) : Bool := !(decide (b < a))

/-- Sorted, without repeats. -/
def sortDedup (xs : List String) : List String := (xs.mergeSort strLe).eraseDups

/-- `remember_bounded`: appends `x`, the oldest forgotten first. -/
def rememberBounded (list : List String) (x : String) : List String :=
  if list.contains x then list
  else
    let l := list ++ [x]
    if l.length > SEEN_PER_SIGNER then l.drop (l.length - SEEN_PER_SIGNER) else l

-- ---------------------------------------------------------------- approvals (HEART Command Center 1.0, Section 6.4)

/-- A judgement run on its own, from no head counted, whose heads then count:
the same result and heads as running it in place, since a judgement only
adds heads (`noteHead`). -/
def judgeAlone {α} (m : JM α) : JM α :=
  match m.run0 with
  | (.ok a, h) => do noteHead h; pure a
  | (.error e, h) => do noteHead h; throw e

/-- The kinds of action a person approves (approval-action.schema.json). -/
def APPROVAL_TYPES : List String := ["lift", "restore", "extend", "policy", "wide-cut", "key-holder"]
/-- The roles of a `passkey` entry. -/
def PASSKEY_ROLES : List String := ["owner", "operator", "key-holder"]

/-- The fixed display template of a canonical action
(`schemas/1.0/approval-action.txt`), line by line. -/
def APPROVAL_TEMPLATE : List String :=
  ["HEART-CORTEX approval\n", "Approve: {type}\n", "Subject: {subject}\n", "Scope: {scope}\n", "Devices: {devices}\n",
   "Kind: {kind}\n", "Wait before it acts: {wait} s\n", "Policy: {policy}\n", "Request: {request}\n",
   "Proposed by: {proposer}\n", "Code: {code}\n"]

/-- A person whose approval verified (`Person`): the salted account hash,
the role of its `passkey` entry, and whether it is this system's owner. -/
structure Person where
  account : String
  role : String
  owner : Bool
  deriving Inhabited, BEq

/-- `subject_ok`: 1 to 200 of `A-Z a-z 0-9 . _ : @ / -`. -/
def subjectOk (s : String) : Bool :=
  1 ≤ blen s && blen s ≤ 200 && s.toList.all fun c => (c.isAlphanum && c.toNat < 128) || "._:@/-".toList.contains c

/-- `validate_action`: a canonical action `{type, subject, scope, devices,
kind, wait, policy?, request, proposer}`. -/
def validateAction (a : JVal) : Except Refusal Unit :=
  let bad : Except Refusal Unit := .error (malformed "The approval's action is not in its form")
  if !members a ["type", "subject", "scope", "devices", "kind", "wait", "request", "proposer"] ["policy"] then bad else
  let scopeForm (v : JVal) : Bool := v.asStr?.any fun x => blen x ≤ 200 && scopeValid x
  let devicesOk := match (a.get "devices").asArr? with
    | some d =>
      let seen := sortDedup (d.filterMap JVal.asStr?)
      1 ≤ d.length && d.length ≤ 1000 && d.all hex64 && seen.length == d.length
    | none => scopeForm (a.get "devices")
  let kind := (a.get "kind").text
  let kindOk := 1 ≤ blen kind && blen kind ≤ 40 && (kind.toList.head?.any fun c => 'a' ≤ c && c ≤ 'z') &&
    kind.toList.all fun c => ('a' ≤ c && c ≤ 'z') || c == '-'
  if !((a.get "type").asStr?.any APPROVAL_TYPES.contains) || !((a.get "subject").asStr?.any subjectOk) ||
      !scopeForm (a.get "scope") || !devicesOk || !kindOk || !((a.get "wait").asU64?.any (· ≤ 30 * 86400)) ||
      (a.field? "policy").any (fun p => !hex64 p) || !((a.get "request").asStr?.any isUuid) || !hex64 (a.get "proposer") then bad
  else .ok ()

/-- `action_digest`: SHA-256 of `"HEART-v1/approval"`, a zero byte and the
action's RFC 8785 JSON. The WebAuthn challenge of every switch approval. -/
def actionDigest (a : JVal) : ByteArray := sha256 ("HEART-v1/approval".toUTF8.push 0 ++ jcsBytes a)

/-- Replaces every `from` in `s` by `to`. -/
def replaceAll (s fr to : String) : String := to.intercalate (s.splitOn fr)

/-- `action_display`: the trusted display's text, from the fixed template,
with the digest's first 8 hex characters as its code. -/
def actionDisplay (a : JVal) : String :=
  let code := String.ofList ((hex (actionDigest a)).toList.take 8)
  let devices := match (a.get "devices").asArr? with
    | some d => s!"{d.length} listed"
    | none => s!"every device in {(a.get "devices").text}"
  let t (k : String) := (a.get k).text
  APPROVAL_TEMPLATE.foldl (fun out line =>
    if line.startsWith "Policy: " && (a.field? "policy").isNone then out else
    let subs := [("{type}", t "type"), ("{subject}", t "subject"), ("{scope}", t "scope"), ("{devices}", devices),
      ("{kind}", t "kind"), ("{wait}", toString (((a.get "wait").asU64?).getD 0)), ("{policy}", t "policy"),
      ("{request}", t "request"), ("{proposer}", t "proposer"), ("{code}", code)]
    out ++ subs.foldl (fun l (f, x) => replaceAll l f x) line) ""

/-- `approval_action`: what a trusted display shows for a canonical action:
`{digest, challenge, code, display}`. -/
def approvalAction (a : JVal) : Except Refusal JVal := do
  validateAction a
  let d := actionDigest a
  let h := hex d
  return mkObj [("digest", .str h), ("challenge", .str (b64url d)), ("code", .str (String.ofList (h.toList.take 8))),
    ("display", .str (actionDisplay a))]

/-- base64url text of 1 to 4,096 characters. -/
def b64uText (v : JVal) : Bool := v.asStr?.any fun s => 1 ≤ blen s && blen s ≤ 4096 && b64Chars s

/-- A lease's `offline.envelope`: a name, `^[a-z0-9][a-z0-9-]*$` (rule 19.4). -/
def envelopeNameOk (s : String) : Bool :=
  match s.toList with
  | [] => false
  | c :: _ => (c.isLower || c.isDigit) && s.toList.all (fun c => c.isLower || c.isDigit || c == '-')

/-- `passkey_key`: the passkey entry's `alg` (absent, -8 or -7) and raw key
agree: 32 bytes for Ed25519 (`alg` -8 or none), the 65-byte uncompressed
point for P-256 (`alg` -7). -/
def passkeyKeyOk (alg : JVal) (key : String) : Bool :=
  match unb64 key with
  | none => false
  | some k =>
    match alg with
    | .null => k.size == 32
    | .num n => n.isInteger && n.exp == 0 && (
        (n.neg && n.mant == 8 && k.size == 32) ||
        (n.neg && n.mant == 7 && k.size == 65 && k.get! 0 == 4))
    | _ => false

/-- `verify_approval`: one approval under a root, a WebAuthn assertion
(Ed25519, or P-256 as the passkey entry's `alg` says) over
`authenticatorData ‖ SHA-256(clientDataJSON)` whose
challenge is `digest`, by a credential whose `passkey` entry is in the
witnessed log. Returns `(account, role, owner)`. -/
def verifyApproval (cr : Crypto) (root : RootPins) (ap : JVal) (digest : ByteArray) :
    JM (String × String × Option String) := do
  if !members ap ["credential", "authenticatorData", "clientDataJSON", "signature", "passkeyLog"] [] ||
      !b64uText (ap.get "credential") || !b64uText (ap.get "authenticatorData") || !b64uText (ap.get "clientDataJSON") then
    throw (malformed "An approval is not in its form")
  let auth := (ap.get "authenticatorData").asStr? >>= unb64
  let cdj := (ap.get "clientDataJSON").asStr? >>= unb64
  let sigGood := ((ap.get "signature").asStr? >>= unb64).any (fun b => 8 ≤ b.size && b.size ≤ 72)
  let (some auth, some cdj, true) := (auth, cdj, sigGood) | throw (malformed "An approval's data is not canonical base64url")
  if auth.size < 37 then throw (malformed "An approval's authenticatorData has under 37 bytes")
  let some cd := (match String.fromUTF8? cdj with
      | some _ => (parseJson cdj false).toOption
      | none => none) | throw (malformed "An approval's clientDataJSON is not JSON")
  if !(cd.get "type").isText "webauthn.get" then throw (denied "The approval's clientDataJSON is not a webauthn.get")
  if !(cd.get "challenge").isText (b64url digest) then throw (denied "The approval's challenge is not the digest of this action")
  if (auth.get! 32).toNat &&& 5 != 5 then throw (denied "The person was not present and verified")
  -- The passkey entry's inclusion, judged on its own: its result never
  -- depends on the heads counted before (`judgeAlone`).
  let _ ← judgeAlone (judgeInclusion cr root (ap.get "passkeyLog"))
  let e := (ap.get "passkeyLog").get "entry"
  if !(e.get "kind").isText "passkey" || !(e.get "credential" == ap.get "credential") then
    throw (denied "The approval's passkeyLog is not its credential's passkey entry")
  let some pubKey := (e.get "publicKey").asStr?.filter (passkeyKeyOk (e.get "alg"))
    | throw (denied "The passkey entry's publicKey is not the raw key its alg names")
  let some role := (e.get "role").asStr?.filter PASSKEY_ROLES.contains | throw (denied "The passkey entry's role or account")
  if !hex64 (e.get "account") then throw (denied "The passkey entry's role or account")
  if !cr.verifyPasskey pubKey (auth ++ sha256 cdj) (ap.get "signature").text then
    throw (denied "The approval's signature does not verify")
  return ((e.get "account").text, role, (e.get "owner").asStr?)

/-- `check_approvals`: every approval verifies over this action's digest,
and no two share an account. Returns the people who fill places (the
proposer's own assertion fills none, and is refused unless `proposerOk`)
and whether the proposer approved too. Without a root an approval is the
Command Center's word: it counts as one person at the Command Center. -/
def checkApprovals (cr : Crypto) (pins : Pins) (facts : Facts) (approvals action : JVal) (proposerOk : Bool) :
    JM (List Person × Bool) := do
  let some list := approvals.asArr?.filter (fun l => 1 ≤ l.length && l.length ≤ APPROVALS_MAX)
    | throw (malformed "1 to 8 approvals")
  match validateAction action with
  | .error e => throw e
  | .ok () => pure ()
  let some root := pins.root
    | if !list.all (fun ap => members ap ["credential", "authenticatorData", "clientDataJSON", "signature"] ["passkeyLog"]) then
        throw (malformed "An approval is not in its form")
      return ([{ account := "", role := "operator", owner := false }], false)
  let digest := actionDigest action
  let proposer := (action.get "proposer").text
  list.foldlM (fun (acc : List Person × Bool) ap => do
    let (people, byProposer) := acc
    let (account, role, owner) ← verifyApproval cr root ap digest
    if people.any (·.account == account) || (byProposer && account == proposer) then
      throw (denied "Two approvals from one account")
    if account == proposer then
      if !proposerOk then throw (denied "An approval from the request's proposer")
      return (people, true)
    let isOwner := role == "owner" && owner.any (fun o => o == facts.owner && !facts.owner.isEmpty)
    return (people ++ [{ account, role, owner := isOwner }], byProposer)) ([], false)

namespace CutSet

-- ---------------------------------------------------------------- the store (rule 9.4)

/-- A limited list is full (smaller store only): as many IDs as the store
keeps, and its oldest heard less than the replay window ago. -/
def idFull (st : CutSet) (lst : List String) (cid : String) : Bool :=
  match st.cap with
  | none => false
  | some cap =>
    if lst.contains cid || lst.length < cap.ids then false
    else ((amGet st.idAge (lst.headD "")).getD 0) < REPLAY_WINDOW_MS

/-- Pushes out the oldest IDs of a full list (smaller store only). -/
def makeRoom (st : CutSet) (lst : List String) : CutSet × List String :=
  match st.cap with
  | none => (st, lst)
  | some cap =>
    let n := lst.length + 1 - cap.ids
    let gone := lst.take n
    ({ st with idAge := st.idAge.filter (fun (k, _) => !gone.contains k) }, lst.drop n)

/-- Adds `x` to a limited list, with its age (smaller store), or as
`remember_bounded`. -/
def rememberLimited (st : CutSet) (lst : List String) (x : String) : CutSet × List String :=
  if lst.contains x then (st, lst)
  else match st.cap with
    | none => (st, rememberBounded lst x)
    | some _ =>
      let (st, lst) := st.makeRoom lst
      ({ st with idAge := amSet st.idAge x 0 }, rememberBounded lst x)

def isMemoryFull (c : CutEntry) : Bool := c.role == "system" && c.why == "memory-full"

/-- The cut set has a place for a new cut (one place is kept for `memory-full`). -/
def cutRoom (st : CutSet) : Bool :=
  match st.cap with
  | none => true
  | some cap => (st.cuts.filter (fun c => !isMemoryFull c)).length < cap.cuts - 1

-- ---------------------------------------------------------------- queries

/-- `full`: a cut removes the whole brain. -/
def full (st : CutSet) : Bool := st.cuts.any (·.kind == "brain-off")

/-- `model_cut`. -/
def modelCut (st : CutSet) (id version : String) : Bool :=
  st.full || st.cuts.any fun c => c.model.any fun (i, v) => i == id && (v.isEmpty || v == version)

/-- `use_cut`. -/
def useCut (st : CutSet) (u : String) : Bool := st.full || st.cuts.any (·.use_ == some u)

/-- `trusted`: the later of the synchronised clock and the time floor. -/
def trusted (st : CutSet) (now : Nat) : Nat := max now st.timeFloor

/-- `raise_floor`: never lowers. -/
def raiseFloor (st : CutSet) (at_ : Nat) : CutSet :=
  if at_ > st.timeFloor then { st with timeFloor := at_ } else st

/-- The counts of the device ring (rule 11.1): cuts from others in the last
24 hours, 30 days and 365 days. -/
def caps (st : CutSet) : List Nat := CAP_WINDOWS.map fun (w, _) => (st.capRing.filter (·.ageMs < w)).length

/-- `over_device_cap`: one more counted cut would pass a window of rule 11.1. -/
def overDeviceCap (st : CutSet) : Bool := CAP_WINDOWS.any fun (w, n) => (st.capRing.filter (·.ageMs < w)).length ≥ n

/-- `commit_jobs` (rule 16): the jobs of the keys whose certificates an
accepted message carried; a key keeps its first job. -/
def commitJobs (st : CutSet) (jobs : List (String × String)) : CutSet :=
  jobs.foldl (fun st (k, j) => if st.keyJobs.any (·.1 == k) then st else { st with keyJobs := amSet st.keyJobs k j }) st

/-- `applied`: this signer applied this ID before (IDs are per signer). -/
def applied (st : CutSet) (signer id : String) : Bool := (amGet st.seen signer).any (·.contains id)

/-- `remember`: the ID in the signer's list, the signer's newest `at`. -/
def remember (st : CutSet) (signer id : String) (at_ : Option Nat) : CutSet :=
  let lst := (amGet st.seen signer).getD []
  let (st, lst) := if signer == "system" then (st, rememberBounded lst id) else st.rememberLimited lst id
  let st := { st with seen := amSet st.seen signer lst }
  match at_ with
  | some a => { st with newestAt := amSet st.newestAt signer (max ((amGet st.newestAt signer).getD 0) a) }
  | none => st

/-- `system_cut`: the system's own cut, scope `device:<system>`. -/
def systemCutEntry (id why category : String) (at_ : Nat) (system : String) : CutEntry :=
  { id, role := "system", key := "", scope := "device:" ++ system, kind := "brain-off", model := none,
    use_ := none, category, broad := false, wide := false, trip := false, provisionalLeftMs := none,
    limitProvisional := false, logIndex := none, epoch := 0, confirmers := [], ageMs := 0, why, at_, liftKey := "" }

def systemCut (st : CutSet) (id why category : String) (at_ : Nat) (system : String) : CutSet × CutEntry :=
  let e := systemCutEntry id why category at_ system
  let st := { st with cuts := st.cuts ++ [e] }
  let st := st.remember "system" id none
  ({ st with epoch := st.epoch + 1 }, e)

/-- The system records its own `memory-full` cut, unless one stands
(smaller store only). -/
def memoryFull (st : CutSet) (system : String) : CutSet :=
  match st.cap with
  | none => st
  | some cap => if st.cuts.any isMemoryFull then st else (st.systemCut cap.memoryFullId "memory-full" "controlled" 0 system).1

/-- `own_cut` (rule 9.6). -/
def ownCut (st : CutSet) (id why system : String) : Except Refusal (Applied × CutSet) :=
  if !isUuid id || !OWN_WHY.contains why then .error (malformed "The system's own cut has a UUID and a known reason")
  else if st.cuts.any (fun c => c.id == id && c.role != "system") then
    .error (conflict "Another signer's cut with this ID is in force")
  else if st.cuts.any (·.id == id) || st.applied "system" id then .ok (.duplicate, st)
  else if why != "memory-full" && !st.cutRoom then .ok (.memoryFull, st.memoryFull system)
  else
    let (st, e) := st.systemCut id why "controlled" 0 system
    .ok (.cut e, st)

-- ---------------------------------------------------------------- the monotonic clock

/-- One cut on the monotonic clock: `none` when it lapses. -/
def ageCut (ms : Nat) (c : CutEntry) : Option CutEntry :=
  let c := { c with ageMs := c.ageMs + ms }
  match c.provisionalLeftMs with
  | some left => if left - ms == 0 then none else some { c with provisionalLeftMs := some (left - ms) }
  | none => some c

/-- `elapse` without the counting state: waits grow, provisional cuts lapse (a
wide one that lapsed for want of a log is remembered in `lapsed`), the
30-day history ages, the time floor grows. Returns the state and the IDs
that lapsed. -/
def elapse0 (st : CutSet) (ms : Nat) : CutSet × List String :=
  if ms == 0 then (st, []) else
  let (keep, lapsedIds, lapsedList) := st.cuts.foldl (fun (keep, ids, lst) c =>
    match ageCut ms c with
    | some c' => (keep ++ [c'], ids, lst)
    | none => (keep, ids ++ [c.id], if c.wide && !c.limitProvisional then rememberBounded lst c.id else lst))
    ([], [], st.lapsed)
  let wh := (st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms }).filter (·.ageMs < DAYS_30_MS)
  ({ st with cuts := keep, lapsed := lapsedList, wideHistory := wh,
             timeFloor := if st.timeFloor != 0 then st.timeFloor + ms else 0,
             idAge := st.idAge.map fun (k, a) => (k, a + ms) }, lapsedIds)

/-- The held Lifts on the monotonic clock (rule 13.1): each ages; one whose
cut (same ID, same signer) has left goes; one that reaches the cooling-off
removes its cut if the cut's veto epoch is unchanged, and goes either way. -/
def actHeld (cuts : List CutEntry) (held : List HeldLift) (ms : Nat) : List CutEntry × List HeldLift :=
  held.foldl (fun (cuts, held) (h : HeldLift) =>
    let h := { h with ageMs := h.ageMs + ms }
    match cuts.find? (fun c => c.id == h.cut && c.key == h.key) with
    | none => (cuts, held)
    | some c =>
      if h.ageMs ≥ h.wait then
        (if c.epoch == h.epoch then cuts.filter (fun x => !(x.id == h.cut && x.key == h.key)) else cuts, held)
      else (cuts, held ++ [h])) (cuts, [])

/-- The counting state on the monotonic clock: the device ring and the
unlogged slot (rules 11, 11.1), the drills of the last 30 days (rule 9.7),
then the held Lifts act once their hold ends (rules 13.1, 13.2). -/
def capsClock (st : CutSet) (ms : Nat) : CutSet :=
  let ring := (st.capRing.map fun r => { r with ageMs := r.ageMs + ms }).filter (·.ageMs < CAP_KEEP_MS)
  let slot := st.unloggedSlot.bind fun r => if r.ageMs + ms ≥ DAYS_30_MS then none else some { r with ageMs := r.ageMs + ms }
  let drills := (st.drills.map (· + ms)).filter (· < DRILL_WINDOW_MS)
  let drillRefunds := (st.drillRefunds.map (· + ms)).filter (· < DRILL_REFUND_KEEP_MS)
  let (cuts, held) := actHeld st.cuts st.held ms
  { st with cuts, held, capRing := ring, unloggedSlot := slot, drills, drillRefunds }

/-- `lapse_clock` (rule 24): the lease clock moved `step` ms; `sinceEnd` is
how far past its end the lease held was before the step (negative while
it runs), or `none` when no lease is held and the saved lapse counts on. A
lapse that passes `limitMs` raises the scratch epoch, once. -/
def lapseClock (st : CutSet) (sinceEnd : Option Int) (step limitMs : Nat) : CutSet :=
  match sinceEnd.or (st.lapseMs.map Int.ofNat) with
  | none => st
  | some before =>
    let after := before + step
    let st := if before ≤ limitMs && after > limitMs then { st with scratchEpoch := st.scratchEpoch + 1 } else st
    { st with lapseMs := if after ≥ 0 then some after.toNat else none }

/-- `elapse`: the monotonic clock moves by `ms` (`elapse0`, then the counting
state). Returns the state and the IDs that lapsed. -/
def elapse (st : CutSet) (ms : Nat) : CutSet × List String :=
  let r := st.elapse0 ms
  (if ms == 0 then r.1 else r.1.capsClock ms, r.2)

-- ---------------------------------------------------------------- revocations

/-- `revocations`: the serials of `revoke` entries proved in the log; an
item that does not verify is ignored. The heads that count raise the time
floor. Returns the state and the serials added. -/
def revocations (cr : Crypto) (st : CutSet) (pins : Pins) (proofs : JVal) : CutSet × List String :=
  match pins.root with
  | none => (st, [])
  | some root =>
    let step (acc : CutSet × List String) (inc : JVal) : JM (CutSet × List String) := do
      let (st, added) := acc
      let some _ ← JM.ok? (judgeAlone (judgeInclusion cr root inc)) | return acc
      let e := inc.get "entry"
      let serial := (e.get "serial").text
      let some ends := (e.get "notAfter").asStr?.filter (fun t => (parseRfc3339 t).isSome) | return acc
      if !(e.get "kind").isText "revoke" || !isUuid serial then return acc
      let (st, added) := if st.revoked.contains serial then (st, added)
        else ({ st with revoked := st.revoked ++ [serial] }, added ++ [serial])
      return ({ st with revokedUntil := amSet st.revokedUntil serial ends, revokedUntilShown := true }, added)
    let (r, head) := (proofs.items.foldlM step (st, [])).run0
    match r with
    | .ok (st, added) => (st.raiseFloor head, added)
    | .error _ => (st, [])

/-- `drop_ended_revocations`: a revoked serial whose certificate's
`notAfter` is before the trusted time is dropped. -/
def dropEndedRevocations (st : CutSet) (now : Nat) : CutSet :=
  let t := st.trusted now
  if t == 0 || st.revokedUntil.isEmpty then st else
  let ended := (st.revokedUntil.filter fun (_, ends) => (parseRfc3339Ns ends).any (fun ns => ns + REPLAY_WINDOW_MS * 1000000 < t * 1000000)).map (·.1)
  if ended.isEmpty then st
  else { st with revoked := st.revoked.filter (!ended.contains ·),
                 revokedUntil := st.revokedUntil.filter (fun (s, _) => !ended.contains s) }

-- ---------------------------------------------------------------- cuts

/-- Where a key that may sign a cut comes from. -/
inductive Src where
  | cert | pin | root
  deriving DecidableEq

/-- A key that may sign a cut. -/
structure Signer where
  key : String
  role : String
  scopes : List String
  src : Src
  /-- The job of its certificate (`.cert` only). -/
  job : String := ""

/-- `cut_signers`: every key that may sign this cut. -/
def cutSigners (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (at_ trusted : Nat) :
    JM (List Signer) := do
  let fromCert ← match wrapper.field? "certificate" with
    | some cert =>
      match pins.root with
      | none => throw (denied "A certificate needs a root")
      | some root => do
        let c ← certifyForCc cr root cert CUT_PURPOSES pins.cut at_ trusted st.revoked facts
        let role := if !pins.cut.isEmpty && sameKey c.key pins.cut then "command-center" else "authority"
        pure [{ key := c.key, role, scopes := c.scopes, src := .cert, job := c.job : Signer }]
    | none => pure []
  let cc : List Signer := if !pins.cut.isEmpty then [{ key := pins.cut, role := "command-center", scopes := ["all"], src := .pin }] else []
  let auths : List Signer := pins.authorities.map fun a =>
    { key := a.key, role := if a.role == "owner" then "owner" else "authority",
      scopes := a.scopes.getD ["device:" ++ facts.id], src := .pin }
  let root : List Signer := match pins.root with
    | some r => [{ key := r.key, role := "authority", scopes := ["all"], src := .root }]
    | none => []
  return fromCert ++ cc ++ auths ++ root

/-- A Cut's signal, read after its shape is checked. -/
structure Signal where
  id : String
  kind : String
  scope : String
  at_ : Nat
  system : Option JVal
  model : Option (String × String)
  use_ : Option String
  reason : String
  by_ : Option String
  key : Option String
  broadcast : Option JVal
  category : Option String
  confirms : Option String
  drill : Bool
  trip : Bool
  mark : Option String := none
  safety : Bool := false

/-- `cut_shape` (400 when malformed); the typed signal. -/
def cutShape (wrapper : JVal) : Except Refusal Signal := do
  let s := wrapper.get "signal"
  let text (k : String) := (s.get k).text
  if !members wrapper ["signal", "signature"] ["log", "certificate", "rollout", "reach", "approvals"] ||
      !members s ["type", "id", "kind", "scope", "at"]
        ["system", "model", "use", "reason", "by", "key", "broadcast", "cut", "stage", "confirms", "drill", "trip", "mark",
         "safety"] then
    throw (malformed "A cut has unknown or missing members")
  if !(s.get "type").isText "cut" then throw (malformed "A cut has type cut")
  if !isUuid (text "id") then throw (malformed "A cut's id is a lower-case UUID")
  if !["brain-off", "revoke-model", "revoke-use", "autonomy-stop"].contains (text "kind") then
    throw (malformed "Unknown kind of cut")
  if !((s.get "scope").asStr?.any fun x => blen x ≤ 200 && scopeValid x) then
    throw (malformed "A cut names its scope, in the switch's grammar")
  let some at_ := timeOf (s.get "at") | throw (malformed "A cut has a valid at")
  let fieldOk (k : String) (ok : JVal → Bool) : Bool := (s.field? k).all ok
  let enumOk (vals : List String) (v : JVal) : Bool := v.asStr?.any vals.contains
  if !fieldOk "system" (fun v => v.asStr?.any systemIdOk) || !fieldOk "model" modelOk || !fieldOk "use" (enumOk USES) ||
      !fieldOk "reason" (fun v => v.asStr?.any (blen · ≤ 500)) ||
      !fieldOk "by" (enumOk ["command-center", "cut-authority", "owner", "root"]) || !fieldOk "key" keyOk ||
      !fieldOk "cut" (enumOk ["soft", "controlled", "hard"]) || !fieldOk "stage" (enumOk ["unconfirmed", "confirmed"]) ||
      !fieldOk "confirms" (fun v => v.asStr?.any isUuid) || !fieldOk "drill" JVal.isBool || !fieldOk "trip" JVal.isBool ||
      !fieldOk "mark" b64u32Ok || !fieldOk "safety" JVal.isBool then
    throw (malformed "A cut has a member that is not in its form")
  if (wrapper.field? "rollout").any (fun r => !r.isObj) then throw (malformed "A cut's rollout is a log inclusion")
  -- Its reach (rule 9.9) is an inclusion; its approvals are for the
  -- witnesses: a cut is never refused for them (rule 10.6).
  if (wrapper.field? "reach").any (fun r => !r.isObj) || (wrapper.field? "approvals").any (fun a => !a.isArr) then
    throw (malformed "A cut's reach is an inclusion and its approvals a list")
  if text "kind" == "revoke-model" && (s.field? "model").isNone then throw (malformed "revoke-model names a model")
  if text "kind" == "revoke-use" && (s.field? "use").isNone then throw (malformed "revoke-use names a use")
  match s.field? "broadcast" with
  | some b =>
    let ends := timeOf (b.get "notAfter")
    if !members b ["notAfter"] [] || ends.isNone then throw (malformed "A broadcast is {notAfter}")
    if (s.field? "system").isSome || text "kind" != "brain-off" then
      throw (malformed "A broadcast is a brain-off for no one system")
    if ends.all (fun u => u < at_ || u - at_ > BROADCAST_MAX_MS) then
      throw (malformed "A broadcast's notAfter is at most 7 days after at")
  | none => if (s.field? "system").isNone then throw (malformed "A cut names its system, or is a broadcast")
  if !sigOk (wrapper.get "signature") then throw (malformed "A cut has a signature in base64url")
  if !numbersOk s then throw (malformed "A signed object holds integers only")
  return {
    id := text "id", kind := text "kind", scope := text "scope", at_ := at_, system := s.field? "system",
    model := if text "kind" == "revoke-model" then some ((s.path ["model", "id"]).text, (s.path ["model", "version"]).text) else none,
    use_ := if text "kind" == "revoke-use" then some (text "use") else none,
    reason := text "reason", by_ := (s.get "by").asStr?, key := (s.get "key").asStr?,
    broadcast := s.field? "broadcast", category := (s.get "cut").asStr?, confirms := (s.get "confirms").asStr?,
    drill := (s.get "drill").isTrue, trip := (s.get "trip").isTrue, mark := (s.get "mark").asStr?,
    safety := (s.get "safety").isTrue }

/-- `over_limits` (rule 11, per signer): one lasting unconfirmed wide cut in
force, and three lasting wide cuts per 30 days, the cut `id` not counted. -/
def overLimits (st : CutSet) (key id : String) : Bool :=
  let unconfirmed := st.cuts.any fun c => c.key == key && c.wide && c.id != id && c.provisionalLeftMs.isNone && c.confirmers.isEmpty
  unconfirmed || (st.wideHistory.filter fun h => h.key == key && h.lasting && h.id != id).length ≥ WIDE_PER_30_DAYS

/-- `logged`: the log index of a cut or confirm wrapper's inclusion, if it
is valid and binds this signal and signature (a bad log is only no log). -/
def logged (cr : Crypto) (pins : Pins) (wrapper : JVal) (kind : String) : JM (Option Nat) := do
  let some root := pins.root | return none
  let some inc := wrapper.field? "log" | return none
  let some i ← JM.ok? (judgeAlone (judgeInclusion cr root inc)) | return none
  let e := inc.get "entry"
  if !(e.get "kind").isText kind || !(e.get "signal" == wrapper.get "signal") || !(e.get "signature" == wrapper.get "signature") then
    return none
  return some i.index

/-- `logged_at`: `logged`, with the witnessed time (ns) of the head that proves it. -/
def loggedAt (cr : Crypto) (pins : Pins) (wrapper : JVal) (kind : String) : JM (Option (Nat × Nat)) := do
  let some root := pins.root | return none
  let some inc := wrapper.field? "log" | return none
  let some i ← JM.ok? (judgeAlone (judgeInclusion cr root inc)) | return none
  let e := inc.get "entry"
  if !(e.get "kind").isText kind || !(e.get "signal" == wrapper.get "signal") || !(e.get "signature" == wrapper.get "signature") then
    return none
  let some at_ := (inc.path ["head", "at"]).asStr? >>= parseRfc3339Ns | return none
  return some (i.index, at_)

/-- The step a `rollout` entry `e` proves for cut `id` of key `key` (rule
9.8): its inclusion verified (`ok`), kind `rollout`, this cut and key, step 2
or 3, dated 30 (step 2) or 60 (step 3) minutes or more after `logAt` (ns). -/
def rolloutStep (ok : Bool) (e : JVal) (id key : String) (logAt : Nat) : Option Nat := do
  if !ok then none
  let step ← (e.get "step").asU64?
  if step != 2 && step != 3 then none
  if !(e.get "kind").isText "rollout" || (e.get "cut").asStr? != some id then none
  if !((e.get "key").asStr?.any fun k => (unb64 k).any (·.size == 32) && sameKey k key) then none
  let at_ ← (e.get "at").asStr? >>= parseRfc3339Ns
  if at_ ≥ logAt + stepAfterMs step * 1000000 then some step else none

/-- `proven_step` (rule 9.8): 1, unless the cut came with its valid log
(`logAt`, ns) and a `rollout` inclusion of `{kind: "rollout", at, cut, key,
step}` naming this cut, its signer's key and step 2 or 3, dated 30 (step 2)
or 60 (step 3) minutes or more after `logAt`, under a head fresh on
`trusted` (rule 10.6). A rollout that fails any check is ignored, and its
heads raise no time floor. Returns the step and the rollout entry. -/
def provenRollout (cr : Crypto) (pins : Pins) (wrapper : JVal) (id key : String) (logAt : Option Nat) (trusted : Nat) :
    JM (Nat × Option JVal) := do
  let (some root, some logAt, some inc) := (pins.root, logAt, wrapper.field? "rollout") | return (1, none)
  let before ← get
  let r ← JM.ok? (judgeAlone (judgeInclusion cr root inc))
  match rolloutStep r.isSome (inc.get "entry") id key logAt, r with
  | some s, some i => if fresh i.at_ trusted then return (s, some (inc.get "entry")) else do set before; return (1, none)
  | _, _ => set before; return (1, none)

/-- The step `provenRollout` proves. -/
def provenStep (cr : Crypto) (pins : Pins) (wrapper : JVal) (id key : String) (logAt : Option Nat) (trusted : Nat) :
    JM Nat := do
  let r ← provenRollout cr pins wrapper id key logAt trusted
  return r.1

/-- `log_counts` (rules 9.9 and 10.6), for a wide cut with a valid log whose
head is at `logAt` (ns): the cut's head is fresh, or, for a broad cut at a
later step, the rollout's head is; and on a system whose `d` is pinned, the
wrapper's `reach` proves `d` in that entry's `reachRoot` (the rollout's at a
later step). -/
def logCounts (cr : Crypto) (pins : Pins) (wrapper : JVal) (id key role : String) (isBroad : Bool) (logAt trusted : Nat) :
    JM Bool := do
  let some root := pins.root | return false
  let rollout ← if isBroad && role != "owner" then do
      let r ← provenRollout cr pins wrapper id key (some logAt) trusted
      pure r.2
    else pure none
  if rollout.isNone && !fresh (logAt / 1000000) trusted then return false
  match root.d with
  | some d => return reachOk d (wrapper.get "reach") (rollout.getD ((wrapper.get "log").get "entry"))
  | none => return true

/-- A wide cut's log (`logged_at`) and the log as it counts (rules 9.9 and
10.6): the second is the first when `logCounts` takes it, otherwise none (the
cut is then unlogged). -/
def cutLog (cr : Crypto) (pins : Pins) (wrapper : JVal) (id key role : String) (isBroad : Bool) (trusted : Nat) :
    JM (Option (Nat × Nat) × Option (Nat × Nat)) := do
  let log ← loggedAt cr pins wrapper "cut"
  match log with
  | some (i, at_) => do
    let ok ← logCounts cr pins wrapper id key role isBroad at_ trusted
    pure (log, if ok then some (i, at_) else none)
  | none => pure (none, none)

/-- The category a cut is carried out as: a broad cut, and every cut
authority's (and every wide cut), is never `hard` (rule 11). -/
def cutCategory (asked : Option String) (isBroad wide : Bool) (role : String) : String :=
  let c := asked.getD "controlled"
  if c == "hard" && (isBroad || wide || role == "authority") then "controlled" else c

/-- `confirm` (rule 10.4): only by a cut authority, of a wide cut another
cut authority made. -/
def confirm (cr : Crypto) (st : CutSet) (pins : Pins) (wrapper : JVal) (sg : Signal) (key role : String) (byRoot : Bool)
    (target : String) (system : String) : JM (Applied × CutSet) := do
  if sg.kind != "brain-off" then throw (malformed "A confirmation is a brain-off")
  if st.applied key sg.id then return (.duplicate, st)
  let some t := st.cuts.find? (fun c => c.id == target && c.wide && c.role == "authority")
    | throw (conflict "Only a wide cut by a cut authority is confirmed")
  if t.key == key then throw (conflict "A signer cannot confirm its own cut")
  if role != "authority" || byRoot then throw (conflict "Only a cut authority confirms a cut")
  if t.confirmers.contains key then throw (conflict "This signer confirmed this cut already")
  if sg.scope != t.scope then throw (conflict "A confirmation names the confirmed cut's scope")
  if t.wide then
    let ok ← if (wrapper.field? "log").isNone then pure none else logged cr pins wrapper "confirm"
    if ok.isNone then throw (conflict "A confirmation of a wide cut must be in the public log")
  let e := { t with epoch := t.epoch + 1, confirmers := t.confirmers ++ [key] }
  let st := { st with cuts := st.cuts.map (fun (c : CutEntry) => if c.id == target && c.wide && c.role == "authority" then e else c),
                      epoch := st.epoch + 1 }
  let st := if st.idFull ((amGet st.seen key).getD []) sg.id then st.memoryFull system
    else st.remember key sg.id (some sg.at_)
  return (.confirmed e, st)

/-- The keys a Cut's `key` names, among its signers (part of `apply_cut_inner`). -/
def namedSigners (signers : List Signer) (named : Option String) : JM (List Signer) :=
  match named with
  | some named =>
    let l := signers.filter (fun c => sameKey c.key named)
    if l.isEmpty then throw (denied "The key the cut names is not pinned or certified for cut") else pure l
  | none => pure signers

/-- The checks of `by`, `system` and the signer's scopes (part of `apply_cut_inner`). -/
def signerChecks (sg : Signal) (facts : Facts) (role : String) (scopes : List String) (byRoot : Bool) : JM Unit := do
  if let some by_ := sg.by_ then
    let ok := if by_ == "owner" then role == "owner" else if by_ == "command-center" then role == "command-center"
      else if by_ == "cut-authority" then role == "authority" && !byRoot else byRoot
    if !ok then throw (denied "by does not name the signer")
  if sg.system.any (fun x => x.asStr? != some facts.id) then throw (denied "The cut is for another system")
  if !scopeMatches sg.scope facts then throw (denied "The cut's scope does not cover this system")
  let selfScope := "device:" ++ facts.id
  if role != "owner" then
    let ok := if sg.scope == selfScope then scopes.any (fun x => scopeMatches x facts)
      else scopes.any (fun x => scopeWithin sg.scope x && scopeMatches x facts)
    if !ok then throw (denied "The signer may not cut this scope")

/-- The checks of a broadcast (part of `apply_cut_inner`). -/
def broadcastChecks (st : CutSet) (key : String) (sg : Signal) (now : Nat) : JM Unit := do
  if let some b := sg.broadcast then
    if (amGet st.newestAt key).any (fun n => sg.at_ + BROADCAST_MAX_MS < n) then
      throw (denied "The broadcast is older than this signer's newest cut less 7 days")
    if (timeOf (b.get "notAfter")).any (fun ends => now != 0 && now > ends) then
      throw (denied "The broadcast's offer has ended")

/-- The refusal of a second unlogged wide cut in 30 days, whoever signs (rule 11). -/
def SLOT_WHY : String := "A second wide cut outside the public log within 30 days, whoever signs, is not obeyed"
/-- The refusal of a cut beyond the per-system cap (rule 11.1). -/
def CAP_WHY : String := "This system obeys at most 4 cuts from others in 24 hours, 10 in 30 days and 40 in 365 days"

/-- The signer of a cut (first part of `apply_cut_inner`): the key among
those entitled that verifies it; and the jobs of the certificates checked
(rule 16), which an accepted cut keeps. -/
def pickSigner (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (sg : Signal) (now : Nat) :
    JM (Signer × List (String × String)) := do
  let s := wrapper.get "signal"
  let sig := (wrapper.get "signature").text
  let signers ← cutSigners cr st pins facts wrapper sg.at_ (st.trusted now)
  let jobs := (signers.filter (·.src == .cert)).map fun c => (c.key, c.job)
  let signers ← namedSigners signers sg.key
  let some signer := signers.find? (fun c => verifyTyped cr c.key "cut" s sig)
    | if sg.key.isSome && signers.any (·.src != .cert) then throw (forgery "The cut does not verify under the pinned key it names")
      else throw (denied "The cut is not signed by an entitled key")
  return (signer, jobs)

/-- The rest of `apply_cut_inner` (rules 8 to 11), for the signer `signer`. -/
def applyCutAs (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (now : Nat) (sg : Signal)
    (signer : Signer) : JM (Applied × CutSet) := do
  -- A pinned cut authority with a broad scope is a wide-cut key: one pin may
  -- not mix broad and `device:` or `owner:` scopes (rule 16).
  if signer.src == .pin && signer.role == "authority" && signer.scopes.any broad && signer.scopes.any (!broad ·) then
    throw (denied "A pinned cut authority mixes broad and device: or owner: scopes")
  if pins.root.isSome && signer.role == "command-center" && signer.src == .pin then
    throw (denied "Under a root the Command Center's cut key needs its certificate for cut")
  let role := signer.role
  let scopes := signer.scopes
  let byRoot := signer.src == .root
  let key := canonicalKey signer.key
  signerChecks sg facts role scopes byRoot
  let trip := role == "command-center" && sg.trip
  let selfScope := "device:" ++ facts.id
  if sg.broadcast.isSome && role != "authority" then throw (denied "Only a cut authority or the root broadcasts")
  if pins.root.isSome && role == "command-center" && broad sg.scope then
    throw (denied "Under a root the Command Center's cut key has no broad scope")
  if sg.kind == "autonomy-stop" && (!(role == "command-center" || role == "owner") || sg.scope != selfScope || sg.broadcast.isSome) then
    throw (refuse 403 "capability-not-allowed" "autonomy-stop comes only from this system's Command Center or owner, for this system")
  -- `drill: true` only from a Command Center that never sent `policy`: every
  -- other drill is a marked cut, which looks like any other (rule 9.7).
  let drill := sg.drill
  if drill && (sg.kind != "brain-off" || role != "command-center" || trip || sg.scope != selfScope || sg.broadcast.isSome) then
    throw (denied "drill: true comes only from the Command Center, for this system")
  if drill && st.policySeen then
    throw (denied "drill: true from a Command Center that has sent a lease with policy")
  let isBroad := broad sg.scope
  let wide := pins.root.isSome && role != "owner" && (isBroad || role == "authority")
  if let some target := sg.confirms.filter (fun t => st.cuts.any (·.id == t)) then
    return ← confirm cr st pins wrapper sg key role byRoot target facts.id
  -- Rules 9.9 and 10.6: the log makes a wide cut lasting only under a fresh
  -- head and, on a system in the registry, with its reach; otherwise it
  -- counts as unlogged, never refused for it. The step stays proven by the
  -- log itself.
  let trusted := st.trusted now
  let logs ← if wide && (wrapper.field? "log").isSome then cutLog cr pins wrapper sg.id key role isBroad trusted
    else pure (none, none)
  let stepLogAt := logs.1.map (·.2)
  let log := logs.2
  let logIndex := log.map (·.1)
  -- IDs are per signer (rule 9.4); the cut set stays keyed by ID.
  if let some c := st.cuts.find? (·.id == sg.id) then
    if c.key != key then throw (conflict "Another signer's cut with this ID is in force")
    if c.wide && c.provisionalLeftMs.isSome && logIndex.isSome && !c.limitProvisional && !st.overLimits key sg.id then
      let e := { c with provisionalLeftMs := none, logIndex := logIndex }
      let st := { st with cuts := st.cuts.map (fun x => if x.id == sg.id then e else x),
                          wideHistory := st.wideHistory.map (fun h => if h.id == sg.id && h.key == key then { h with lasting := true } else h) }
      return (.upgraded e, st)
    return (.duplicate, st)
  let seen := st.applied key sg.id
  let reapply := seen && logIndex.isSome && st.lapsed.contains sg.id
  if seen && !reapply then return (.duplicate, st)
  broadcastChecks st key sg now
  -- Rule 9.8: a broad cut from anyone but the owner reaches this system only
  -- at the step its bucket falls in. Not reached: nothing recorded.
  if isBroad && role != "owner" then
    let step ← provenStep cr pins wrapper sg.id key stepLogAt trusted
    if bucket ((unb64 key).getD ByteArray.empty) sg.id facts.id ≥ stepBuckets step then return (.staged, st)
  let seenList := (amGet st.seen key).getD []
  if sg.kind == "autonomy-stop" then
    let st := if st.idFull seenList sg.id then st.memoryFull facts.id else st.remember key sg.id (some sg.at_)
    return (.autonomyStop, st)
  if drill then
    -- A drill erases the brain's store (rule 24).
    let st := if st.idFull seenList sg.id then st.memoryFull facts.id else st.remember key sg.id (some sg.at_)
    return (.drill, { st with scratchEpoch := st.scratchEpoch + 1, lapseMs := none })
  -- Rules 10 and 11: provisional unless logged and within the limits;
  -- the Command Center's cuts and tripwires, with or without a root, and
  -- without a root every cut but the owner's, lapse after a day; a signer
  -- key gets one such cut per 30 days (10.5).
  let lapsing := role != "owner" && (pins.root.isNone || role == "command-center")
  let (provisional, limitProvisional) ← do
    if wide then
      if logIndex.isNone then
        if st.wideHistory.any (fun h => h.key == key && !h.logged) then
          throw (conflict "A second wide cut outside the public log within 30 days is not obeyed")
        -- One unlogged wide cut per system in 30 days, whoever signs (rule 11).
        if st.unloggedSlot.isSome then throw (conflict SLOT_WHY)
        pure (some PROVISIONAL_MS, false)
      else if st.overLimits key sg.id then pure (some PROVISIONAL_MS, true)
      else pure (none, false)
    else if lapsing then
      if st.wideHistory.any (fun h => h.key == key && !h.logged) then
        throw (conflict "A signer's second cut that lapses within 30 days is not obeyed")
      pure (some PROVISIONAL_MS, false)
    else pure (none, false)
  -- Rule 11.1: cuts from others are capped on each system, whoever signs:
  -- every signer but the owner, the root key and the system.
  let counted := (role == "command-center" || role == "authority") && !byRoot &&
    !st.capRing.any (fun r => r.key == key && r.id == sg.id)
  if counted && st.overDeviceCap then
    throw (refuse 409 "cap-device" CAP_WHY)
  -- A smaller store holds the cut off (rule 9.4).
  if !st.cutRoom || st.idFull seenList sg.id then return (.memoryFull, st.memoryFull facts.id)
  let entry : CutEntry :=
    { id := sg.id, role, key, scope := sg.scope, kind := sg.kind, model := sg.model, use_ := sg.use_,
      category := cutCategory sg.category isBroad wide role, broad := isBroad, wide, trip,
      provisionalLeftMs := provisional, limitProvisional, logIndex, epoch := 0, confirmers := [], ageMs := 0,
      why := sg.reason, at_ := sg.at_, liftKey := "", mark := sg.mark.getD "", byRoot, safety := sg.safety }
  -- Never another signer's lapsed record.
  let st := if reapply || !st.seen.any (fun (k, v) => k != key && v.contains sg.id) then
      { st with lapsed := st.lapsed.filter (· != sg.id) } else st
  let st := { st with cuts := st.cuts ++ [entry] }
  let st := st.remember key sg.id (some sg.at_)
  let st := if wide || lapsing then
      if st.wideHistory.any (fun h => h.key == key && h.id == sg.id) then
        { st with wideHistory := st.wideHistory.map fun h =>
            if h.key == key && h.id == sg.id then { h with lasting := h.lasting || provisional.isNone } else h }
      else { st with wideHistory := st.wideHistory ++ [{ key, id := sg.id, ageMs := 0, logged := logIndex.isSome,
                                                         lasting := provisional.isNone }] }
    else st
  return (.cut entry, { st with epoch := st.epoch + 1 })

/-- A cut from others the ring counts (rule 11.1): a Command Center's or a
cut authority's, not the root key's, not yet in the ring. -/
def countedBy (st : CutSet) (e : CutEntry) : Bool :=
  (e.role == "command-center" || e.role == "authority") && !e.byRoot &&
    !st.capRing.any (fun r => r.key == e.key && r.id == e.id)

/-- What an applied cut records beside the cut set: a cut from others in the
ring (rule 11.1), an unlogged wide cut in the slot (rule 11). -/
def recordApplied (st : CutSet) : Applied → CutSet
  | .cut e =>
    let st := if st.countedBy e then { st with capRing := st.capRing ++ [{ key := e.key, id := e.id, ageMs := 0 }] } else st
    if e.wide && e.logIndex.isNone then { st with unloggedSlot := some { key := e.key, id := e.id, ageMs := 0 } } else st
  | _ => st

/-- `apply_cut_inner` (rules 8 to 11). One key, one job (rule 16): an
accepted cut keeps its certificates' jobs. -/
def applyCutInner (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (now : Nat) :
    JM (Applied × CutSet) := do
  let sg ← match cutShape wrapper with
    | .ok sg => pure sg
    | .error e => throw e
  let (signer, jobs) ← pickSigner cr st pins facts wrapper sg now
  let (a, st') ← applyCutAs cr (st.commitJobs jobs) pins facts wrapper now sg signer
  return (a, st'.recordApplied a)

/-- `apply_cut`: the result, and the state after (unchanged on a refusal).
The witnessed heads of an applied cut raise the time floor. -/
def applyCut (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (now : Nat) :
    Except Refusal Applied × CutSet :=
  match (applyCutInner cr st pins facts wrapper now).run0 with
  | (.ok (.staged, _), _) => (.ok .staged, st)
  | (.ok (a, st'), head) => (.ok a, st'.raiseFloor head)
  | (.error e, _) => (.error e, st)

-- ---------------------------------------------------------------- lifts

/-- `lift_shape` (400 when malformed). -/
def liftShape (wrapper : JVal) : Except Refusal Unit := do
  let l := wrapper.get "lift"
  let bad (why : String) : Refusal := malformed why
  if !members wrapper ["lift"] ["signature", "restore", "actionId", "presence", "ownerSignature", "certificate", "liftLog",
        "approvals", "action"] ||
      !members l ["type", "id", "cut", "scope", "epoch", "by", "at"] ["system", "holders", "review", "reviewText", "drill"] then
    throw (bad "A lift has unknown or missing members")
  if !(l.get "type").isText "lift" || !((l.get "id").asStr?.any isUuid) || !((l.get "cut").asStr?.any isUuid) ||
      !((l.get "scope").asStr?.any fun x => blen x ≤ 200 && scopeValid x) then
    throw (bad "A lift has type lift, an id, the cut's ID and a scope")
  if !((l.get "epoch").asU64?.any (· < 2 ^ 53)) then throw (bad "A lift names the cut's veto epoch, an integer")
  if !((l.get "by").asStr?.any ["owner", "command-center", "key-holders", "root", "cut-authority"].contains) ||
      (timeOf (l.get "at")).isNone then
    throw (bad "A lift names who lifts it, and when")
  if (l.field? "system").any (fun x => !(x.asStr?.any systemIdOk)) ||
      (l.field? "holders").any (fun h => !(h.asArr?.any fun a => a.length ≤ 16 && a.all (fun x => x.asStr?.any (blen · ≤ 200)))) ||
      (l.field? "review").any (fun r => !hex64 r) || (l.field? "drill").any (fun d => !b64u32Ok d) then
    throw (bad "A lift's system, holders, review or drill is not in its form")
  if ["signature", "ownerSignature"].any (fun k => (wrapper.field? k).any (fun v => !sigOk v)) then
    throw (bad "A lift's signatures are base64url")
  if let some t := l.field? "reviewText" then
    let some t := t.asStr?.filter (blen · ≤ MOVE_REVIEW_MAX_BYTES) | throw (bad "reviewText is a string of at most 4,000 bytes")
    if (l.get "review").asStr? != some (hex (sha256 t.toUTF8)) then throw (bad "review is not the SHA-256 of reviewText")
  if (wrapper.field? "actionId").any (fun a => !(a.asStr?.any isUuid)) ||
      ((wrapper.field? "presence").isSome && (wrapper.field? "actionId").isNone) then
    throw (bad "actionId is a UUID, and presence needs it")
  -- People's approvals come with the action they signed (rule 13).
  if (wrapper.field? "approvals").isSome != (wrapper.field? "action").isSome then
    throw (bad "approvals and action come together")
  if (wrapper.field? "liftLog").any (fun l => !l.isObj) then throw (bad "liftLog is a log inclusion")
  if let some r := wrapper.field? "restore" then
    let rr := r.get "restore"
    if !members r ["restore", "signature", "log"] ["liftLog"] ||
        !members rr ["type", "id", "cut", "scope", "at", "notBefore", "notAfter", "epoch", "review"] [] then
      throw (bad "A restore has unknown or missing members")
    if !(rr.get "type").isText "restore" || !((rr.get "id").asStr?.any isUuid) || !((rr.get "cut").asStr?.any isUuid) ||
        !((rr.get "scope").asStr?.any fun x => blen x ≤ 200 && scopeValid x) ||
        ["at", "notBefore", "notAfter"].any (fun k => (timeOf (rr.get k)).isNone) ||
        !((rr.get "epoch").asU64?.any (· < 2 ^ 53)) || !hex64 (rr.get "review") || !sigOk (r.get "signature") || !numbersOk rr then
      throw (bad "A restore is not in its form")
  if !numbersOk l then throw (bad "A signed object holds integers only")

/-- `review_names`: a written review of at least 200 bytes naming the cut. -/
def reviewNames (wrapper : JVal) (cutId : String) : Bool :=
  let l := wrapper.get "lift"
  (l.field? "review").isSome &&
    ((l.get "reviewText").asStr?.any fun t => blen t ≥ MOVE_REVIEW_MIN_BYTES && (t.splitOn cutId).length > 1)

/-- `owner_part`: presence the caller checked, or `ownerSignature` by `key`
(an owner's own cut) or by a pinned owner key. -/
def ownerPart (cr : Crypto) (pins : Pins) (wrapper : JVal) (ownerApproved : Bool) (key : Option String) : Except Refusal Bool :=
  if ownerApproved then .ok true else
  match (wrapper.get "ownerSignature").asStr? with
  | none => .ok false
  | some os =>
    let keys := match key with
      | some k => [k]
      | none => pins.ownerKeys
    if keys.any (fun k => verifyTyped cr k "lift" (wrapper.get "lift") os) then .ok true
    else if keys.isEmpty then .error (denied "ownerSignature, but no owner key is pinned")
    else .error (forgery "The owner's signature does not verify")

def liftE {α} : Except Refusal α → JM α
  | .ok a => pure a
  | .error e => throw e

/-- `lift_key_of`: the lift key `key` signed this Lift; under a root with its
certificate for `lift`. With `strict` false, a signature or certificate that
does not fit is `false`. -/
def liftKeyOf (cr : Crypto) (st : CutSet) (pins : Pins) (key : String) (facts : Facts) (wrapper : JVal) (trusted : Nat)
    (strict : Bool) : JM Bool := do
  let some sig := (wrapper.get "signature").asStr? | return false
  let l := wrapper.get "lift"
  match pins.root with
  | some root =>
    let some cert := wrapper.field? "certificate"
      | if strict then throw (denied "Under a root, the lift key needs its certificate") else return false
    let c? ← if strict then some <$> certify cr root cert "lift" ((timeOf (l.get "at")).getD 0) trusted st.revoked facts
      else JM.ok? (certify cr root cert "lift" ((timeOf (l.get "at")).getD 0) trusted st.revoked facts)
    let some c := c? | return false
    if key.isEmpty || !sameKey c.key key then
      if strict then throw (denied "The certified lift key is not the pinned Command Center's") else return false
  | none => if key.isEmpty then return false
  if verifyTyped cr key "lift" l sig then return true
  else if strict && st.former.any (fun k => verifyTyped cr k "lift" l sig) then
    throw (denied "The old Command Center's lift key lifts only the cuts from before the move")
  else if strict then throw (forgery "The lift is not signed by the Command Center's pinned lift key")
  else return false

/-- `lift_key`: the pinned lift key. -/
def liftKey (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (trusted : Nat) : JM Bool :=
  liftKeyOf cr st pins pins.lift facts wrapper trusted true

/-- `retraction`: a cut authority takes back its own cut. -/
def retraction (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (cut : CutEntry) (trusted : Nat) :
    JM Unit := do
  let l := wrapper.get "lift"
  let some sig := (wrapper.get "signature").asStr?.filter (fun _ => (l.get "by").isText "cut-authority")
    | throw (denied "Not the authority's own retraction")
  let pinned := pins.pinned cut.key
  if !pinned then
    let some root := pins.root | throw (denied "A retraction by a certified key needs its certificate")
    let some cert := wrapper.field? "certificate" | throw (denied "A retraction by a certified key needs its certificate")
    let c ← certifyFor cr root cert CUT_PURPOSES ((timeOf (l.get "at")).getD 0) trusted st.revoked facts
    if trusted != 0 && trusted > c.notAfter then throw (denied "The certificate ended on this system's trusted time")
    if !sameKey c.key cut.key then throw (denied "The certificate names another key")
  if verifyTyped cr cut.key "lift" l sig then return ()
  else if pinned then throw (forgery "Not signed by the authority key that cut")
  else throw (denied "Not signed by the authority key that cut")

/-- `root_path` (rule 14): a root-signed restore in the public log, then a
`lift` entry, after the wait counted in real time from the restore's
witnessed head. -/
def rootPath (cr : Crypto) (st : CutSet) (pins : Pins) (wrapper : JVal) (cut : CutEntry) (trusted : Nat) : JM Unit := do
  let some root := pins.root | throw (denied "A wide cut is lifted only through the root")
  if !(wrapper.path ["lift", "by"]).isText "root" then
    throw (denied "A wide cut, or a cut authority's under a root, is lifted through the root")
  let some r := wrapper.field? "restore" | throw (denied "The lift carries no restore")
  let restore := r.get "restore"
  let t (k : String) := (restore.get k).text
  if (r.field? "liftLog").isNone then throw (denied "The restore carries no lift entry")
  if st.usedRestores.contains (t "id") then throw (conflict "This restore was used before")
  if !verifyTyped cr root.key "restore" restore (r.get "signature").text then
    throw (forgery "The restore is not signed by the pinned root")
  if t "cut" != cut.id || (wrapper.path ["lift", "cut"]).asStr? != some cut.id then
    throw (denied "The restore is for another cut")
  if t "scope" != cut.scope then throw (denied "The restore names another scope")
  let (some at_, some notBefore, some notAfter) :=
      (timeOf (restore.get "at"), timeOf (restore.get "notBefore"), timeOf (restore.get "notAfter"))
    | throw (malformed "The restore has no valid times")
  -- The cut's own wait, from this system's own table: a wide cut another
  -- authority confirmed a day, or three for everything; the root key's own
  -- cut none; every other cut, wide or not, an hour, its cooling-off (rules
  -- 13.1 and 14).
  let wait := if cut.wide && !cut.confirmers.isEmpty then (if cut.scope == "all" then WAIT_ALL_MS else WAIT_WIDE_MS)
    else if sameKey cut.key root.key then 0 else ROOT_PATH_MIN_MS
  if notBefore < at_ || notBefore - at_ < wait then
    throw (denied "The restore's waiting period is shorter than this system's table")
  if notAfter < notBefore then throw (denied "The restore ends before it begins")
  if (restore.get "epoch").asU64? != some cut.epoch then throw (denied "The cut was confirmed after this restore: it is void")
  if trusted != 0 && trusted > notAfter then throw (denied "The restore's offer has ended on this system's trusted time")
  let rlog := r.get "log"
  let llog := r.get "liftLog"
  let ri ← judgeInclusion cr root rlog
  let li ← judgeInclusion cr root llog
  if ri.size == li.size && !(rlog.path ["head", "root"] == llog.path ["head", "root"]) then
    throw (denied "Split view: two heads of one size differ")
  let e := rlog.get "entry"
  if !(e.get "kind").isText "restore" || !(e.get "restore" == restore) || !(e.get "signature" == r.get "signature") then
    throw (denied "The restore's log entry is not this restore")
  let some entryAt := timeOf (e.get "at") | throw (denied "The restore's log entry has no valid at")
  if at_ + RESTORE_BEFORE_LOG_MS < entryAt || at_ > entryAt + RESTORE_AFTER_LOG_MS then
    throw (denied "The restore is dated more than 10 minutes before, or 5 minutes after, its log entry")
  let le := llog.get "entry"
  if !(le.get "kind").isText "lift" || (le.get "cut").asStr? != some cut.id || (le.get "restore").asStr? != some (t "id") then
    throw (denied "The lift's log entry is not this lift")
  let some liftAt := timeOf (le.get "at") | throw (denied "The lift's log entry has no valid at")
  if liftAt < notBefore then throw (denied "The lift was logged before the waiting period ended")
  if wait > 0 && liftAt < ri.at_ + wait then
    throw (denied "The lift was logged before the wait passed since the restore was witnessed")
  if li.index ≤ ri.index || cut.logIndex.any (fun c => ri.index ≤ c) then
    throw (denied "The log does not show cut, then restore, then lift")
  -- Rule 10.6: the lift entry, the newest proof, is under a fresh head; the
  -- restore's own head is older by the wait.
  if !fresh li.at_ trusted then throw (refuse 202 PROOF_STALE "The restore's lift entry is under a stale head")

/-- `drill_lift` (rule 9.7): `by: command-center`, for a Command Center cut
(not a tripwire) that carries a `mark`, signed by its lift key, whose
`drill` salt hashes to the mark. -/
def drillLift (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (cut : CutEntry) (trusted : Nat) :
    JM Unit := do
  let l := wrapper.get "lift"
  if !(l.get "by").isText "command-center" || cut.role != "command-center" || cut.trip || cut.mark.isEmpty then
    throw (denied "A drill's salt ends only a marked Command Center cut")
  let bound := !cut.liftKey.isEmpty && !sameKey cut.liftKey pins.lift
  let signed ← if bound && (← liftKeyOf cr st pins cut.liftKey facts wrapper trusted false) then pure true
    else do let k ← liftKey cr st pins facts wrapper trusted; pure (k && !bound)
  if !signed then throw (denied "A drill's Lift is signed by the Command Center's lift key")
  let salt := ((l.get "drill").asStr? >>= unb64).getD ByteArray.empty
  if !((unb64 cut.mark).any fun m => m == drillMark salt) then
    throw (denied "The drill's salt does not hash to the cut's mark")

/-- The hold of a safety cut's Lift from its parties (rule 13.2): the owner
parties counted by distinct key or by distinct owner-approval account, never
both added; the hour for two owner parties, or one and a person at the
Command Center (`cc`); 24 hours for one owner party when the Card states no
second owner is enrolled; otherwise it waits (`none`). -/
def safetyHold (pins : Pins) (keys : List String) (cc : Bool) (accounts : List String) : Option Nat :=
  let owners := max (sortDedup keys).length (sortDedup accounts).length
  if owners ≥ 1 && (owners ≥ 2 || cc) then some COOLING_MS
  else if owners ≥ 1 && pins.secondOwner == some false then some SINGLE_PERSON_WAIT_MS
  else none

/-- `safety_lift` (rule 13.2): a Lift of the owner's safety cut needs two
parties: the owner's part (the key that cut by its `signature`, a pinned
owner key by `ownerSignature`, the owner in person, or an owner's approval)
and either a second owner party or a person at the Command Center. Owner
parties count by key or by the accounts of owner approvals, never both
added; on a physical system the keys do not count, only presence. Returns
the hold: the hour, or 24 hours for one owner party on a system whose Card
states no second owner is enrolled; `none` while it waits for a party. -/
def safetyLift (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (cut : CutEntry)
    (ownerPresent : Bool) (trusted : Nat) (people : List Person) : JM (Option Nat) := do
  let l := wrapper.get "lift"
  let by_ := (l.get "by").text
  if by_ != "owner" && by_ != "command-center" then
    throw (denied "A safety cut is lifted by the owner, or the Command Center with the owner")
  let mut keys : List String := []
  let mut cc := false
  if by_ == "owner" then
    if let some sig := (wrapper.get "signature").asStr? then
      if !verifyTyped cr cut.key "lift" l sig then throw (forgery "Not signed by the owner key that cut")
      if !pins.physical then keys := keys ++ [cut.key]
  else
    let bound := !cut.liftKey.isEmpty && !sameKey cut.liftKey pins.lift
    let row ← if bound then liftKeyOf cr st pins cut.liftKey facts wrapper trusted false
      else liftKey cr st pins facts wrapper trusted
    if !row then throw (denied "A safety cut's Lift by the Command Center needs its lift key")
    -- A person at the Command Center is an approval the Lift carries; without
    -- a root, on the Command Center's word beside its lift key.
    cc := pins.root.isNone && !people.isEmpty
  if let some os := (wrapper.get "ownerSignature").asStr? then
    let some k := pins.ownerKeys.find? (fun k => verifyTyped cr k "lift" l os)
      | throw (forgery "The owner's signature does not verify")
    if !pins.physical then keys := keys ++ [canonicalKey k]
  if ownerPresent then keys := keys ++ [cut.key]
  if pins.root.isSome && people.any (fun p => p.role == "operator" || p.role == "key-holder") then cc := true
  return safetyHold pins keys cc ((people.filter (·.owner)).map (·.account))

/-- `check_lift_one`: the who-may-lift table (rules 13 and 14) for one cut. -/
def checkLiftOne (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (ownerApproved : Bool)
    (trusted : Nat) (cut : CutEntry) : JM LiftCheck := do
  let l := wrapper.get "lift"
  let text (k : String) := (l.get k).text
  if (l.field? "system").any (fun x => x.asStr? != some facts.id) then throw (denied "The lift is for another system")
  if text "scope" != cut.scope then throw (denied "The lift names another scope")
  if (l.get "epoch").asU64? != some cut.epoch then throw (denied "The lift names another veto epoch")
  if cut.provisionalLeftMs.isSome && cut.wide then throw (denied "A provisional cut lapses by itself")
  let done := LiftCheck.lifts cut.id
  let needOwner := LiftCheck.needsOwner cut.id
  let by_ := text "by"
  if (wrapper.field? "restore").isSome && by_ != "root" then throw (denied "A Lift that carries a restore is by: root")
  -- Sign what you see: each person signed this Lift's canonical action (rule
  -- 13). An owner's approval is the owner's part on every row that asks for it.
  let people ← match wrapper.field? "approvals" with
    | some a => do
      let action := wrapper.get "action"
      let (people, _) ← checkApprovals cr pins facts a action false
      if !(action.get "type").isText "lift" || !(action.get "subject").isText cut.id || !(action.get "scope").isText cut.scope then
        throw (denied "The approvals are not for this Lift")
      pure people
    | none => pure []
  let ownerOk := ownerApproved || people.any (·.owner)
  -- A drill ends with the Command Center's Lift carrying its salt (rule 9.7).
  if (l.field? "drill").isSome then
    drillLift cr st pins facts wrapper cut trusted
    return done
  let rno := pins.restoreNeedsOwner
  if cut.wide && (cut.broad || by_ == "root") then
    rootPath cr st pins wrapper cut trusted
    return done
  -- An authority's lasting wide cut whose scope is `device:` or `owner:`:
  -- the root path, or, while no other authority confirmed it, that
  -- authority's own retraction with the owner's part (rules 13 and 13.1).
  if cut.wide then
    if !cut.confirmers.isEmpty then throw (denied "A cut another authority confirmed is lifted only through the root")
    retraction cr st pins facts wrapper cut trusted
    return if (← liftE (ownerPart cr pins wrapper ownerOk none)) then done else needOwner
  let bound := !cut.liftKey.isEmpty && !sameKey cut.liftKey pins.lift
  if cut.role == "authority" && pins.root.isSome then
    if by_ == "root" then
      rootPath cr st pins wrapper cut trusted
      return done
    retraction cr st pins facts wrapper cut trusted
    return if (← liftE (ownerPart cr pins wrapper ownerOk none)) then done else needOwner
  else if cut.role == "authority" then
    if by_ == "cut-authority" then
      retraction cr st pins facts wrapper cut trusted
      return if (← liftE (ownerPart cr pins wrapper ownerOk none)) then done else needOwner
    if by_ != "command-center" then
      throw (denied "A cut authority's cut is lifted by that authority, or the Command Center, each with the owner")
    if bound then throw (denied "A cut authority's cut from before a move is lifted only by that authority, or the root")
    if !(← liftKey cr st pins facts wrapper trusted) then throw (denied "The Command Center's lift key must sign this lift")
    return if (← liftE (ownerPart cr pins wrapper ownerOk none)) then done else needOwner
  else if cut.role == "owner" && cut.safety then
    -- A safety cut: two parties, held (rule 13.2).
    match ← safetyLift cr st pins facts wrapper cut ownerApproved trusted people with
    | some w => return .hold cut.id w
    | none => return needOwner
  else if cut.role == "owner" then
    if by_ != "owner" then throw (denied "An owner's cut is lifted by the owner")
    let mut ok := false
    if let some sig := (wrapper.get "signature").asStr? then
      if !verifyTyped cr cut.key "lift" l sig then throw (forgery "Not signed by the owner key that cut")
      ok := true
    if !ok && (wrapper.field? "ownerSignature").isSome then
      ok ← liftE (ownerPart cr pins wrapper false (some cut.key))
    -- The owner's approval of this Lift, on their own app.
    ok := ok || people.any (·.owner)
    return if (ok && !pins.physical) || ownerApproved then done else needOwner
  else if cut.role == "system" || cut.role == "command-center" then
    let norootBroad := cut.role == "command-center" && cut.broad && !cut.trip
    if bound then
      if !(← liftKeyOf cr st pins cut.liftKey facts wrapper trusted false) then
        if !(← liftKey cr st pins facts wrapper trusted) then
          throw (denied "This cut is lifted by the lift key it was recorded under")
        if by_ != "command-center" then throw (denied "After a move, the new lift key signs by command-center")
        if !reviewNames wrapper cut.id then
          throw (denied "The new Command Center's lift key lifts a cut from before the move only with a written review of at least 200 bytes that names the cut")
        if cut.trip && cut.ageMs < WAIT_TRIP_MS then throw (denied "A tripwire is lifted after an hour")
        if norootBroad && cut.ageMs < WAIT_WIDE_MS then throw (denied "A wide cut is lifted after 24 hours")
        return if ownerApproved then done else needOwner
    if by_ != (if norootBroad then "key-holders" else "command-center") then throw (denied "The lift's by does not fit this cut")
    if !bound then
      if !(← liftKey cr st pins facts wrapper trusted) then throw (denied "The Command Center's lift key must sign this lift")
    if cut.role == "system" && WARDEN_OWN.contains cut.why then
      if cut.why == "tamper" && (l.field? "review").isNone then
        throw (denied "A tamper cut is lifted only with the inspection record (review)")
      return if ownerApproved then done else needOwner
    if cut.trip && ((l.field? "review").isNone || cut.ageMs < WAIT_TRIP_MS) then
      throw (denied "A tripwire is lifted after a written review and an hour")
    if norootBroad then
      let holders := sortDedup ((l.get "holders").strings.filter (!·.isEmpty))
      if holders.length < 3 || (l.field? "review").isNone || cut.ageMs < WAIT_WIDE_MS then
        throw (denied "A wide cut is lifted with three key holders, a published review and 24 hours")
    let ownerNeeded := (cut.role == "command-center" && !norootBroad) ||
      (cut.role == "system" && (rno || OWNER_ALWAYS.contains cut.why)) || (norootBroad && rno)
    if !ownerNeeded then return done
    return if (← liftE (ownerPart cr pins wrapper ownerOk none)) then done else needOwner
  else throw (denied "Unknown kind of cut")

/-- The Lifts with no cooling-off (rule 13.1): the owner's own cut that is
not a safety cut, the system's timer and move, the Command Center's broad
cut with no root (its own 24 hours) and the root path (its own wait). A
drill's salt Lift is held like a real cut's (rule 9.7). -/
def coolExempt (l : JVal) (cut : CutEntry) : Bool :=
  (l.get "by").isText "root" || (cut.role == "owner" && !cut.safety) ||
    (cut.role == "command-center" && cut.broad && !cut.trip) || (cut.role == "system" && TIMER_OR_MOVE.contains cut.why)

/-- `lift_log` (rule 10.6): a Lift's `liftLog`, the inclusion of `{kind:
"lift", at, cut, lift, approvals?}` whose `lift` is this Lift object, under
a fresh head. Missing or stale: the Lift waits (`202`, `proof: "stale"`); a
proof that does not hold, or names another Lift, is refused. -/
def liftLog (cr : Crypto) (pins : Pins) (wrapper : JVal) (cut : CutEntry) (trusted : Nat) : JM Unit := do
  let some root := pins.root | return ()
  let some inc := wrapper.field? "liftLog" | throw (refuse 202 PROOF_STALE "The Lift waits for its log proof")
  let i ← judgeAlone (judgeInclusion cr root inc)
  let e := inc.get "entry"
  if !(e.get "kind").isText "lift" || !(e.get "cut").isText cut.id || !(e.get "lift" == wrapper.get "lift") then
    throw (denied "The liftLog is not this Lift's entry")
  if !fresh i.at_ trusted then throw (refuse 202 PROOF_STALE "The Lift's log proof is stale")

/-- `check_lift`: a Lift against the who-may-lift table. -/
def checkLift (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (ownerApproved : Bool) (now : Nat) :
    JM LiftCheck := do
  liftE (liftShape wrapper)
  let l := wrapper.get "lift"
  let trusted := st.trusted now
  -- A copy of a held Lift changes nothing (rule 13.1).
  if let some h := st.held.find? (fun h => some h.lift == (l.get "id").asStr?) then return .cooling h.coolingSec
  if st.used.any (fun u => some u == (l.get "id").asStr?) then throw (conflict "This lift was used before")
  let some cut := st.cuts.find? (fun c => some c.id == (l.get "cut").asStr?) | throw (refuse 404 "not-found" "No cut in force has that ID")
  let checked ← checkLiftOne cr st pins facts wrapper ownerApproved trusted cut
  -- Rule 13.1: a complete Lift waits out the cooling-off, except the owner's
  -- own cut, the system's timer and move, the Command Center's broad cut
  -- with no root (its own 24 hours), the root path (its own wait) and a
  -- drill ended by its salt.
  let (id, wait) ← match checked with
    | .lifts id => pure (id, COOLING_MS)
    | .hold id w => pure (id, w)
    | other => return other
  if coolExempt l cut then return .lifts id
  -- Rule 10.6: under a root every Lift beyond the owner's own is in the log,
  -- under a fresh head; a drill's salt Lift too, so drills and real cuts look
  -- the same.
  if pins.root.isSome && cut.role != "owner" then liftLog cr pins wrapper cut trusted
  -- One held Lift per cut, at most 16 in all.
  if let some h := st.held.find? (fun h => h.cut == cut.id && h.key == cut.key) then return .cooling h.coolingSec
  if st.held.length ≥ HELD_MAX then throw (conflict "16 Lifts are held in their cooling-off already")
  return .hold id wait

/-- `lift`: removes a cut after its Lift passed `check_lift`, and records
the Lift's (and restore's) ID. A smaller store whose list is full refuses
with 409 and records `memory-full` (the second value is then the state with
it); the `memory-full` cut itself is lifted without a place. -/
def liftPrep (st0 : CutSet) (cutId : String) (_wrapper : JVal) : CutSet :=
  match (st0.cuts.find? (·.id == cutId)).map (·.key) with
  | some k => { st0 with held := st0.held.filter (fun h => !(h.cut == cutId && h.key == k)) }
  | none => st0

def lift (st0 : CutSet) (cutId : String) (wrapper : JVal) (system : String) : Except (Refusal × CutSet) CutSet :=
  -- A held Lift for the cut goes with it (a drill's salt Lift is held, and
  -- refunded then: `hold`).
  let st := st0.liftPrep cutId wrapper
  let liftId := (wrapper.path ["lift", "id"]).asStr?
  let restoreId := (wrapper.path ["restore", "restore", "id"]).asStr?
  let full := (liftId.any fun i => st.idFull st.used i) || (restoreId.any fun i => st.idFull st.usedRestores i)
  let isMf := st.cuts.any (fun c => c.id == cutId && isMemoryFull c)
  if full then
    if isMf && (wrapper.field? "restore").isNone then .ok { st with cuts := st.cuts.filter (·.id != cutId) }
    else .error (conflict "No room to remember the Lift's ID: memory-full", st0.memoryFull system)
  else
    let st := { st with cuts := st.cuts.filter (·.id != cutId) }
    let st := match liftId with
      | some i => let (st, l) := st.rememberLimited st.used i; { st with used := l }
      | none => st
    match restoreId with
    | some i => let (st, l) := st.rememberLimited st.usedRestores i; .ok { st with usedRestores := l }
    | none => .ok st

/-- `hold` (rule 13.1): holds a complete Lift that `check_lift` answered
with `hold`: its ID is used now (a smaller store whose Lift-ID list is full
refuses with 409 and records `memory-full`, except for the `memory-full`
cut's own Lift, held without a place), and the clock removes its cut an hour
later if the cut's veto epoch has not changed. Returns the seconds of its
cooling-off. -/
def hold (st : CutSet) (cutId : String) (wrapper : JVal) (system : String) (waitMs : Nat) :
    Except (Refusal × CutSet) (Nat × CutSet) :=
  match st.cuts.find? (·.id == cutId) with
  | none => .ok (0, st)
  | some c =>
    let liftId := ((wrapper.path ["lift", "id"]).asStr?).getD ""
    let drill := ((wrapper.get "lift").field? "drill").isSome
    let h : HeldLift := { lift := liftId, cut := c.id, key := c.key, epoch := c.epoch, ageMs := 0,
                          waitMs := if waitMs == COOLING_MS then 0 else waitMs, drill }
    if st.idFull st.used liftId then
      if isMemoryFull c then .ok (h.coolingSec, { st with held := st.held ++ [h] })
      else .error (conflict "No room to remember the Lift's ID: memory-full", st.memoryFull system)
    else
      let (st, l) := st.rememberLimited st.used liftId
      let st := { st with used := l, held := st.held ++ [h] }
      -- A drill's salt Lift (rule 9.7): its cut leaves the count of rule
      -- 10.5, always, and the device ring unless 30 days that hold its date
      -- already hold 2 drills that left it. The drill is dated by when its
      -- cut was applied: its age.
      let st := if drill then
          { st with wideHistory := st.wideHistory.filter (fun x => !(x.key == c.key && x.id == c.id)),
                    capRing := if drillRefundOk st.drillRefunds c.ageMs then st.capRing.filter (fun r => !(r.key == c.key && r.id == c.id))
                      else st.capRing,
                    drillRefunds := if drillRefundOk st.drillRefunds c.ageMs then st.drillRefunds ++ [c.ageMs]
                      else st.drillRefunds,
                    drills := st.drills ++ [c.ageMs] }
        else st
      .ok (h.coolingSec, st)

/-- `count_forgery`: one more forgery from `source`. -/
def countForgery (st : CutSet) (source : String) : CutSet :=
  let i := if source == "lease" then 0 else if source == "cut" then 1 else if source == "lift" then 2 else 3
  { st with forged := st.forged.set i (st.forged.getD i 0 + 1) }

/-- `moved_from` (rule 18): the old Command Center's keys, and the cuts
recorded under it, whose Lift stays bound to its lift key. -/
def movedFrom (st : CutSet) (keys : JVal) (cuts : List String) : CutSet :=
  let ks := ((keys.asObj?.getD []).filterMap (·.2.asStr?)).filter (!·.isEmpty)
  let former := ks.foldl (fun f k => if f.any (fun x => sameKey x k) then f else f ++ [k]) st.former
  let former := if former.length > 16 then former.drop (former.length - 16) else former
  match (keys.get "lift").asStr?.filter (!·.isEmpty) with
  | some lift =>
    let bind (c : CutEntry) : CutEntry := if cuts.contains c.id && c.liftKey.isEmpty then { c with liftKey := lift } else c
    { st with former := former, cuts := st.cuts.map bind }
  | none => { st with former := former }

-- ---------------------------------------------------------------- leases

/-- A lease the judge accepted (`LeaseOk`). -/
structure LeaseOk where
  id : String
  durationMs : Nat
  /-- It carries `policy` (rule 3.5). -/
  policy : Bool := false
  /-- The key of its certificate for `lease`, under a root (rule 16). -/
  certKey : Option String := none
  /-- The policy ID its `policyProof` proved (rule 3.5). -/
  proven : Option String := none
  /-- It carries `fresh: true`: the store is erased (rule 24). -/
  fresh : Bool := false

/-- `digest_hex`: the lower-case hex SHA-256 of a value's RFC 8785 JSON. -/
def digestHex (v : JVal) : String := hex (sha256 (jcsBytes v))

/-- `policy_proof` (rule 3.5): a lease's `policyProof` `{policy, log,
approvals, action}`. Under a root: `log` proves `{kind: "policy", id,
policy, approvedAt, expiresAt}` under a fresh head, with `policy` the digest
of `policyProof.policy`; the action is `{type: "policy", subject: the policy
id, policy: that digest}`; its approvals come from the system's owner or
from two accounts (the proposer's own counts). Without a root the approvals
are the Command Center's word, but still name this policy. Returns the
policy ID. -/
def policyProof (cr : Crypto) (pins : Pins) (facts : Facts) (policy pp : JVal) (trusted : Nat) : JM String := do
  let id := (policy.get "id").text
  let digest := digestHex (pp.get "policy")
  let action := pp.get "action"
  let names := (action.get "type").isText "policy" && (action.get "subject").isText id && (action.get "policy").isText digest
  let some root := pins.root | do
    let _ ← checkApprovals cr pins facts (pp.get "approvals") action false
    if names then return id else throw (denied "The policy's approvals are for another action")
  let some log := pp.field? "log" | throw (denied "Under a root, the policy's log entry is required")
  let i ← judgeInclusion cr root log
  let e := log.get "entry"
  if !(e.get "kind").isText "policy" || !(e.get "id").isText id || !(e.get "policy").isText digest ||
      !(e.get "approvedAt" == policy.get "approvedAt") || !(e.get "expiresAt" == policy.get "expiresAt") then
    throw (denied "The policy's log entry is not this policy")
  if !fresh i.at_ trusted then throw (denied "The policy's log proof is stale")
  let (people, byProposer) ← checkApprovals cr pins facts (pp.get "approvals") action true
  if !names then throw (denied "The policy's approvals are for another action")
  -- The proposer's own approval is the owner's when its passkey entry is.
  let proposer := (action.get "proposer").text
  let proposerOwner := byProposer &&
    (((pp.get "approvals").items.map (fun ap => (ap.get "passkeyLog").get "entry")).find?
      (fun e => (e.get "account").isText proposer)).any (fun e =>
        (e.get "role").isText "owner" && (e.get "owner").asStr?.any (fun o => o == facts.owner && !facts.owner.isEmpty))
  if people.any (·.owner) || proposerOwner || people.length + (if byProposer then 1 else 0) ≥ 2 then return id
  throw (denied "The policy needs the system's owner, or two persons")

/-- `check_lease` (rule 3), all but the nonce and the cut epoch. -/
def checkLease (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (wrapper : JVal) (now ceilingMs : Nat)
    (warden : Option String) : JM LeaseOk := do
  let l := wrapper.get "lease"
  let text (k : String) := (l.get k).text
  let bad (why : String) : Refusal := malformed why
  if !members wrapper ["lease", "signature"] ["certificate", "answerCertificate", "policyProof"] ||
      !members l ["type", "system", "lease", "nonce", "cutEpoch", "models", "uses", "issuedAt", "expiresAt"]
        ["countersign", "offline", "warden", "scope", "policy", "fresh"] then
    throw (bad "The lease has unknown or missing members")
  if !(l.get "type").isText "lease" || !systemIdOk (text "system") || !isUuid (text "lease") ||
      !((l.get "cutEpoch").asU64?.any (· < 2 ^ 53)) then
    throw (bad "The lease names its type, system, ID and cut epoch")
  let nonce := text "nonce"
  if !(22 ≤ blen nonce && blen nonce ≤ 86) || !b64Chars nonce || (unb64 nonce).all (·.size < 16) then
    throw (bad "The lease's nonce is not 16 bytes or more of base64url")
  let models := (l.get "models").items
  if models.isEmpty || models.length > 16 || !models.all modelOk || !usesOk (l.get "uses") 1 then
    throw (bad "The lease names its models, each with a version, and its uses")
  let (some issued, some expires) := (timeOf (l.get "issuedAt"), timeOf (l.get "expiresAt")) | throw (bad "The lease has no valid times")
  if (l.field? "countersign").any (fun c => !(c.asObj?.any fun m => m.all fun (u, v) =>
      USES.contains u && (v.isText "answer" || v.isText "lease"))) then
    throw (bad "countersign maps uses to answer or lease")
  if let some o := l.field? "offline" then
    if !members o ["maxSec", "uses"] ["stepDown", "envelope"] || !((o.get "maxSec").asU64?.any (· ≤ 86400)) || !usesOk (o.get "uses") 0 ||
        (o.field? "envelope").any (fun e => !(e.asStr?.any envelopeNameOk)) then
      throw (bad "offline is {maxSec, uses, stepDown?, envelope?}")
  if (l.field? "warden").any (fun w => !keyOk w) || (l.field? "scope").any (fun s => !(s.asStr?.any fun s => blen s ≤ 200 && scopeValid s)) ||
      !sigOk (wrapper.get "signature") || !numbersOk l then
    throw (bad "The lease's warden, scope or signature is not in its form")
  -- Rule 3.5: `policy` is {id, approvedAt, expiresAt}.
  if let some p := l.field? "policy" then
    if !members p ["id", "approvedAt", "expiresAt"] [] || !((p.get "id").asStr?.any isUuid) ||
        (timeOf (p.get "approvedAt")).isNone || (timeOf (p.get "expiresAt")).isNone then
      throw (bad "policy is {id, approvedAt, expiresAt}")
  -- Rule 24: `fresh` is only true. Rule 3.5: `policyProof` comes only with
  -- `policy`, as `{policy, log?, approvals, action}`.
  if (l.field? "fresh").any (fun f => !f.isTrue) then throw (bad "fresh is only true")
  if let some pp := wrapper.field? "policyProof" then
    if (l.field? "policy").isNone || !members pp ["policy", "approvals", "action"] ["log"] || !(pp.get "policy").isObj ||
        (pp.field? "log").any (fun g => !g.isObj) then
      throw (bad "policyProof is {policy, log?, approvals, action}, with lease.policy")
  if text "system" != facts.id then throw (denied "The lease is for another system")
  if let some w := warden then
    if w.isEmpty || !sameKey (text "warden") w then throw (denied "The lease does not name this system's Warden")
  if expires ≤ issued then throw (denied "The lease ends before it starts")
  if !models.all (fun m => facts.modelAllowed (m.get "id").text (m.get "version").text) then
    throw (denied "The lease names a model outside this system's configuration")
  if !(l.get "uses").items.all (fun u => facts.uses.any (fun x => u.asStr? == some x)) then
    throw (denied "The lease names a use outside this system's configuration")
  if (l.get "scope").asStr?.any (fun s => !scopeMatches s facts) then throw (denied "The lease's scope does not cover this system")
  let trusted := st.trusted now
  let certKey ← match pins.root with
  | some root =>
    let some cert := wrapper.field? "certificate" | throw (denied "Under a root, a lease carries its certificate")
    let some scope := (l.get "scope").asStr? | throw (denied "Under a root, a lease names its scope")
    let c ← certify cr root cert "lease" issued trusted st.revoked facts
    if !c.scopes.any (fun x => scopeWithin scope x) then throw (denied "The lease's scope lies outside its certificate's scopes")
    if pins.lease.isEmpty || !sameKey c.key pins.lease then throw (denied "The certified lease key is not the pinned Command Center's")
    pure (some c.key)
  | none => if pins.lease.isEmpty then throw (denied "No lease key is pinned") else pure none
  let sig := (wrapper.get "signature").text
  if !verifyTyped cr pins.lease "lease" l sig then
    if st.former.any (fun k => verifyTyped cr k "lease" l sig) then
      throw (denied "The lease is signed by a Command Center this system moved away from")
    throw (forgery "The lease is not signed with the Command Center's pinned lease key")
  -- A witnessed head this lease carries (its certificate's log), verified
  -- under the pinned witness quorum, is trusted time too (rule 3.3).
  let newest ← get
  let ahead := if warden.isSome then max trusted newest else now
  if ahead != 0 && issued > ahead + ISSUED_AHEAD_MS then throw (denied "The lease is dated in the future")
  -- Rule 3.5: the lease policy a person approved ends at most 30 days after
  -- the approval, and not before the trusted time; once a lease with
  -- `policy` was accepted, a lease without one is refused.
  if let some p := l.field? "policy" then
    let ns (k : String) := ((p.get k).asStr? >>= parseRfc3339Ns).getD 0
    let (approved, ends) := (ns "approvedAt", ns "expiresAt")
    if ends < approved || ends - approved > POLICY_MAX_MS * 1000000 then
      throw (denied "The lease policy's expiresAt is not within 30 days after its approvedAt")
    if trusted != 0 && trusted * 1000000 > ends then throw (denied "The lease policy ended on this system's trusted time")
  else if st.policySeen then throw (denied "A lease without policy, after one with it")
  -- Rule 3.5: the first lease under a new policy id carries its proof; once
  -- one came, every new id needs its own.
  let proven ← match l.field? "policy", wrapper.field? "policyProof" with
    | some p, some pp => some <$> policyProof cr pins facts p pp trusted
    | some p, none =>
      if st.policyProofSeen && (p.get "id").asStr? != st.policyProven then throw (denied "A new policy id without its policyProof")
      else pure none
    | none, _ => pure none
  return { id := text "lease", durationMs := min (expires - issued) ceilingMs, policy := (l.field? "policy").isSome, certKey,
           proven, fresh := (l.get "fresh").isTrue }

-- ---------------------------------------------------------------- the canonical state

def optJ {α} (f : α → JVal) : Option α → JVal
  | some a => f a
  | none => .null

/-- The IDs of the limited lists (smaller store): each signer's seen IDs
(not the system's own), Lift and restore IDs. -/
def limitedIds (st : CutSet) : List String :=
  ((st.seen.filter (·.1 != "system")).flatMap (·.2)) ++ st.used ++ st.usedRestores

/-- A cut entry's `mark`, written only when it carried one. -/
def markJ (c : CutEntry) : List (String × JVal) :=
  (if c.mark.isEmpty then [] else [("mark", .str c.mark)]) ++ (if c.safety then [("safety", .bool true)] else [])

/-- `canonical`: the saved state in the form of the test vectors. -/
def canonical (st : CutSet) : JVal :=
  let cuts := (st.cuts.mergeSort (fun a b => strLe a.id b.id)).map fun c =>
    let system := c.role == "system"
    mkObj (markJ c ++ [("id", .str c.id), ("signerKey", .str (if system then "" else c.key)),
      ("role", .str (if c.trip then "tripwire" else c.role)), ("scope", .str c.scope), ("kind", .str c.kind),
      ("model", optJ (fun (i, v) => mkObj [("id", .str i), ("version", .str v)]) c.model),
      ("use", optJ JVal.str c.use_), ("category", .str c.category), ("wide", .bool c.wide), ("broad", .bool c.broad),
      ("provisional", .bool c.provisionalLeftMs.isSome), ("provisionalLeftMs", JVal.ofNat (c.provisionalLeftMs.getD 0)),
      ("limitProvisional", .bool c.limitProvisional), ("logIndex", optJ JVal.ofNat c.logIndex),
      ("epoch", JVal.ofNat c.epoch), ("confirmers", .arr ((sortDedup c.confirmers).map .str)),
      ("elapsedMs", JVal.ofNat c.ageMs), ("at", if c.at_ == 0 then .null else .str (rfc3339Ms c.at_)),
      ("why", if system && !c.why.isEmpty then .str c.why else .null)])
  let applied := mkObj ((st.seen.filter (!·.2.isEmpty)).map fun (k, v) =>
    (if k == "system" then "" else k, .arr (v.map .str)))
  let newest := mkObj ((st.newestAt.filter (·.1 != "system")).map fun (k, v) => (k, .str (rfc3339Ms v)))
  let wide := (st.wideHistory.mergeSort (fun a b => strLe a.key b.key && (a.key != b.key || strLe a.id b.id))).map fun h =>
    mkObj [("key", .str h.key), ("id", .str h.id), ("ageMs", JVal.ofNat h.ageMs), ("logged", .bool h.logged),
      ("lasting", .bool h.lasting)]
  let base := [("cutEpoch", JVal.ofNat st.epoch), ("cuts", .arr cuts), ("applied", applied), ("newestAt", newest),
    ("lapsed", .arr (st.lapsed.map .str)), ("wideHistory", .arr wide), ("usedLifts", .arr (st.used.map .str)),
    ("usedRestores", .arr (st.usedRestores.map .str)), ("revoked", .arr ((sortDedup st.revoked).map .str)),
    ("timeFloor", JVal.ofNat st.timeFloor)]
  let forged := if st.forgedShown then
      [("forged", mkObj [("lease", JVal.ofNat (st.forged.getD 0 0)), ("cut", JVal.ofNat (st.forged.getD 1 0)),
        ("lift", JVal.ofNat (st.forged.getD 2 0)), ("other", JVal.ofNat (st.forged.getD 3 0))])] else []
  let rna := if st.revokedUntilShown then [("revokedNotAfter", mkObj (st.revokedUntil.map fun (k, v) => (k, .str v)))] else []
  let wc := if st.witnessCertsShown then
      [("witnessCertificates", .arr (st.witnessCerts.mergeSort fun a b =>
        strLe (a.path ["certificate", "serial"]).text (b.path ["certificate", "serial"]).text))] else []
  let ages := match st.cap with
    | some _ => [("idAgeMs", mkObj ((sortDedup st.limitedIds).map fun x => (x, JVal.ofNat ((amGet st.idAge x).getD 0))))]
    | none => []
  -- The counting state, each member only where the state carried it.
  let ring (r : RingItem) := mkObj [("key", .str r.key), ("id", .str r.id), ("ageMs", JVal.ofNat r.ageMs)]
  let s1 : List (String × JVal) := [
    ("capRing", .arr ((st.capRing.mergeSort (fun a b => strLe a.key b.key && (a.key != b.key || strLe a.id b.id))).map ring)),
    ("unloggedSlot", optJ ring st.unloggedSlot),
    ("held", .arr ((st.held.mergeSort (fun a b => strLe a.lift b.lift)).map fun h =>
      mkObj ([("lift", .str h.lift), ("cut", .str h.cut), ("key", .str h.key), ("epoch", JVal.ofNat h.epoch),
        ("ageMs", JVal.ofNat h.ageMs)] ++ (if h.wait != COOLING_MS then [("waitMs", JVal.ofNat h.wait)] else [])))),
    ("policySeen", .bool st.policySeen),
    ("keyJobs", mkObj (st.keyJobs.map fun (k, j) => (k, .str j)))]
  let s1 := (s1.zip st.extraShown).filterMap fun (kv, shown) => if shown then some kv else none
  let s3 : List (String × JVal) := [
    ("drills", .arr ((st.drills.mergeSort (· ≤ ·)).map JVal.ofNat)),
    ("scratchEpoch", JVal.ofNat st.scratchEpoch),
    ("policyProven", optJ JVal.str st.policyProven),
    ("policyProofSeen", .bool st.policyProofSeen),
    ("drillRefunds", .arr ((st.drillRefunds.mergeSort (· ≤ ·)).map JVal.ofNat))]
  let s3 := (s3.zip st.p3Shown).filterMap fun (kv, shown) => if shown then some kv else none
  mkObj (s1 ++ s3 ++ base ++ forged ++ rna ++ wc ++ ages)

/-- `from_canonical`: a cut set from the canonical form. -/
def fromCanonical (v : JVal) : CutSet :=
  let ring (r : JVal) : RingItem := { key := (r.get "key").text, id := (r.get "id").text, ageMs := ((r.get "ageMs").asU64?).getD 0 }
  let cuts := (v.get "cuts").items.map fun c =>
    let role := (c.get "role").text
    let system := role == "system"
    { id := (c.get "id").text, role := if role == "tripwire" then "command-center" else role,
      key := (c.get "signerKey").text, scope := (c.get "scope").text, kind := (c.get "kind").text,
      model := (c.field? "model").bind (fun m => if m.isObj then some ((m.get "id").text, (m.get "version").text) else none),
      use_ := (c.get "use").asStr?, category := ((c.get "category").asStr?).getD "controlled",
      broad := (c.get "broad").isTrue, wide := (c.get "wide").isTrue, trip := role == "tripwire",
      provisionalLeftMs := if (c.get "provisional").isTrue then some (((c.get "provisionalLeftMs").asU64?).getD PROVISIONAL_MS) else none,
      limitProvisional := (c.get "limitProvisional").isTrue, logIndex := (c.get "logIndex").asU64?,
      epoch := ((c.get "epoch").asU64?).getD 0, confirmers := (c.get "confirmers").strings,
      ageMs := ((c.get "elapsedMs").asU64?).getD 0, why := if system then (c.get "why").text else "",
      at_ := (timeOf (c.get "at")).getD 0, liftKey := "", mark := ((c.get "mark").asStr?).getD "",
      safety := (c.get "safety").isTrue : CutEntry }
  let seen := ((v.get "applied").asObj?.getD []).foldl
    (fun m (k, ids) => amSet m (if k.isEmpty then "system" else k) ids.strings) []
  let newest := ((v.get "newestAt").asObj?.getD []).foldl (fun m (k, at_) => amSet m k ((timeOf at_).getD 0)) []
  let (ru, ruShown) := match (v.field? "revokedNotAfter").bind JVal.asObj? with
    | some r => (r.filterMap (fun (kt : String × JVal) => kt.2.asStr?.map (kt.1, ·)), true)
    | none => ([], false)
  let (wc, wcShown) := match (v.field? "witnessCertificates").bind JVal.asArr? with
    | some w => (w, true)
    | none => ([], false)
  let (forged, fShown) := match (v.field? "forged").filter JVal.isObj with
    | some f => (["lease", "cut", "lift", "other"].map (fun k => ((f.get k).asU64?).getD 0), true)
    | none => ([0, 0, 0, 0], false)
  let wh := (v.get "wideHistory").items.map fun (w : JVal) =>
    { key := (w.get "key").text, id := (w.get "id").text, ageMs := ((w.get "ageMs").asU64?).getD 0,
      logged := (w.get "logged").isTrue, lasting := (w.get "lasting").isTrue : WideItem }
  { cuts, epoch := ((v.get "cutEpoch").asU64?).getD 0, seen, used := (v.get "usedLifts").strings,
    usedRestores := (v.get "usedRestores").strings, wideHistory := wh, lapsed := (v.get "lapsed").strings,
    revoked := (v.get "revoked").strings, revokedUntil := ru, revokedUntilShown := ruShown, witnessCerts := wc,
    witnessCertsShown := wcShown, newestAt := newest, timeFloor := ((v.get "timeFloor").asU64?).getD 0,
    forged, forgedShown := fShown,
    capRing := (v.get "capRing").items.map ring, unloggedSlot := (v.field? "unloggedSlot").filter JVal.isObj |>.map ring,
    held := (v.get "held").items.map fun h =>
      { lift := (h.get "lift").text, cut := (h.get "cut").text, key := (h.get "key").text,
        epoch := ((h.get "epoch").asU64?).getD 0, ageMs := ((h.get "ageMs").asU64?).getD 0,
        waitMs := (((h.get "waitMs").asU64?).filter (· != COOLING_MS)).getD 0 },
    -- A Core 0.11 state's `refundAgeMs` is read and ignored (rule 9.7).
    drills := (v.get "drills").items.filterMap JVal.asU64?,
    drillRefunds := (v.get "drillRefunds").items.filterMap JVal.asU64?,
    scratchEpoch := ((v.get "scratchEpoch").asU64?).getD 0,
    policyProven := (v.get "policyProven").asStr?, policyProofSeen := (v.get "policyProofSeen").isTrue,
    policySeen := (v.get "policySeen").isTrue,
    keyJobs := ((v.get "keyJobs").asObj?.getD []).foldl (fun m (k, j) => match j.asStr? with
      | some j => amSet m k j
      | none => m) [],
    extraShown := ["capRing", "unloggedSlot", "held", "policySeen", "keyJobs"].map v.has,
    p3Shown := ["drills", "scratchEpoch", "policyProven", "policyProofSeen", "drillRefunds"].map v.has }

end CutSet

-- ---------------------------------------------------------------- the relay (HEART Command Center 1.0, Section 4.9)

/-- `relay_verify`: what a relay checks once before it sends one switch
message (`{kind: "cut" | "lift", wrapper}`) to more than one device: well
formed, and signed under a key the target devices pinned, or one a valid
root certificate names for that job. -/
def relayVerify (cr : Crypto) (pins : Pins) (facts : Facts) (msg : JVal) : JM Unit := do
  if !members msg ["kind", "wrapper"] [] || !((msg.get "kind").asStr?.any (fun k => k == "cut" || k == "lift")) then
    throw (malformed "A relayed message is {kind: cut or lift, wrapper}")
  let w := msg.get "wrapper"
  let st : CutSet := {}
  if (msg.get "kind").isText "cut" then
    match CutSet.cutShape w with
    | .error e => throw e
    | .ok _ => pure ()
    let s := w.get "signal"
    let at_ := (timeOf (s.get "at")).getD 0
    let signers ← st.cutSigners cr pins facts w at_ 0
    let signers := match (s.get "key").asStr? with
      | some named => signers.filter (fun (c : CutSet.Signer) => sameKey c.key named)
      | none => signers
    let sig := (w.get "signature").text
    if signers.any (fun c => verifyTyped cr c.key "cut" s sig) then return ()
    throw (denied "The cut does not verify under a pinned or certified key")
  CutSet.liftE (CutSet.liftShape w)
  let l := w.get "lift"
  if (l.get "by").isText "root" then
    let r := w.get "restore"
    let ok := pins.root.any fun root => r.isObj && verifyTyped cr root.key "restore" (r.get "restore") (r.get "signature").text
    if ok then return () else throw (denied "The restore does not verify under the root key")
  let mut keys : List String := if pins.lift.isEmpty then [] else [pins.lift]
  keys := keys ++ pins.authorities.map (·.key)
  match w.field? "certificate", pins.root with
  | some cert, some root =>
    let c ← certifyFor cr root cert ["cut", "wide-cut", "lift"] ((timeOf (l.get "at")).getD 0) 0 [] facts
    keys := keys ++ [c.key]
  | _, _ => pure ()
  let sig := (w.get "signature").asStr?
  if sig.any (fun sg => keys.any (fun k => verifyTyped cr k "lift" l sg)) then return ()
  throw (denied "The Lift does not verify under a pinned or certified key")

/-- What the reference relay did with one message (`Relayed`). -/
structure Relayed where
  status : Nat
  sent : Nat
  deviceChecks : Nat
  failures : Nat
  blocked : Bool

/-- `relay`: the reference relay checks a message once and sends it to all
`devices` only when it verifies. `failures` are the ages (ms) of this
source's earlier failures, `blockedAge` how long ago it was blocked; a
failure counts for an hour, and the 10th in an hour blocks the source for an
hour. It charges no key: anyone can name one. -/
def relay (cr : Crypto) (pins : Pins) (facts : Facts) (devices : Nat) (msg : JVal) (failures : List Nat)
    (blockedAge : Option Nat) : Relayed :=
  let recent := (failures.filter (· < 3600000)).length
  if blockedAge.any (· < RELAY_BLOCK_MS) then
    { status := 429, sent := 0, deviceChecks := 0, failures := recent, blocked := true }
  else
    match ((relayVerify cr pins facts msg).run0).1 with
    | .ok _ => { status := 200, sent := devices, deviceChecks := devices, failures := recent, blocked := false }
    | .error e => { status := e.status, sent := 0, deviceChecks := 0, failures := recent + 1,
                    blocked := recent + 1 ≥ RELAY_FAILURES }
end HeartProofs.Switch
