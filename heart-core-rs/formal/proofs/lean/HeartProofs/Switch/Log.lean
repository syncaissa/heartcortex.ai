-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Codec
import HeartProofs.Switch.Merkle
import HeartProofs.Switch.Ed25519
import HeartProofs.Switch.P256
/-!
# Typed signatures, refusals, pins, facts, the log and certificates

The first half of `heart-core/src/switch.rs`, function by function.

**Crypto is a parameter.** Every function that checks a signature takes a
`Crypto`: `verify key msg sig` stands for `switch::verify_raw` (base64url
key and signature, raw bytes), and `verifyPasskey key msg sig` for
`switch::verify_passkey` (a passkey's raw key, Ed25519 or P-256, API
Standard 7.4 rule 13). Theorems about the judge hold for any `verify` and
`verifyPasskey`; the vector runner uses `ed25519Crypto`, strict Ed25519 and
ECDSA P-256 with a DER signature.

**Heads.** The Rust `RootPins` keeps the newest witnessed head time counted
while a message is judged in a `Cell` (`newest_head`); the receiver raises
its time floor to it once the message is accepted. Here the judging
functions run in `JM`, which carries that time as state: `noteHead` is
`root.newest_head.set(max)`, and a refusal (`throw`) keeps the heads already
counted, as the `Cell` does.
-/
namespace HeartProofs.Switch

/-- Signature verification over raw bytes: `verify key msg sig`; a
passkey's assertion signature: `verifyPasskey key msg sig`. -/
structure Crypto where
  verify : String → ByteArray → String → Bool
  verifyPasskey : String → ByteArray → String → Bool

/-- `verify_raw` with strict Ed25519 (`ed25519-dalek` `verify_strict`);
`verify_passkey` by the key's kind: a 32-byte key is Ed25519 with a 64-byte
signature, a 65-byte uncompressed point is P-256 with a DER signature (the
judge has checked that the kind is the one the entry's `alg` names). -/
def ed25519Crypto : Crypto where
  verify key msg sig :=
    match unb64 key, unb64 sig with
    | some k, some s => k.size == 32 && s.size == 64 && Ed25519.verify k msg s
    | _, _ => false
  verifyPasskey key msg sig :=
    match unb64 key, unb64 sig with
    | some k, some s =>
      if k.size == 32 then s.size == 64 && Ed25519.verify k msg s
      else k.size == 65 && P256.verify k msg s
    | _, _ => false

-- ---------------------------------------------------------------- constants

def WAIT_WIDE_MS : Nat := 24 * 3600000
def WAIT_ALL_MS : Nat := 72 * 3600000
def WAIT_TRIP_MS : Nat := 3600000
def PROVISIONAL_MS : Nat := 24 * 3600000
def CERT_MAX_MS : Nat := 24 * 3600000
def WITNESS_CERT_MAX_MS : Nat := 365 * 24 * 3600000
def SEEN_PER_SIGNER : Nat := 4096
def WIDE_PER_30_DAYS : Nat := 3
def DAYS_30_MS : Nat := 30 * 24 * 3600000
def BROADCAST_MAX_MS : Nat := 7 * 24 * 3600000
def ISSUED_AHEAD_MS : Nat := 5 * 60000
def RESTORE_BEFORE_LOG_MS : Nat := 10 * 60000
def RESTORE_AFTER_LOG_MS : Nat := 5 * 60000
def MOVE_REVIEW_MIN_BYTES : Nat := 200
def MOVE_REVIEW_MAX_BYTES : Nat := 4000
def ROTATION_OVERLAP_DEFAULT_SEC : Nat := 600
def ROTATION_OVERLAP_MAX_SEC : Nat := 3600
def NONCE_MAX_AGE_MS : Nat := 600000
/-- The replay window of a smaller store (rule 9.4; README `capacity`). -/
def REPLAY_WINDOW_MS : Nat := 30 * 24 * 3600000

-- ---------------------------------------------------------------- typed signatures

/-- `signed_bytes`: `HEART-v1/<kind>`, a zero byte, the JCS of the object. -/
def signedBytes (kind : String) (obj : JVal) : ByteArray :=
  ("HEART-v1/" ++ kind).toUTF8.push 0 ++ jcsBytes obj

def TYPED : List String := ["lease", "cut", "lift", "restore", "answer", "head", "rotation", "move", "rollout"]
def TYPES : List String :=
  ["lease", "cut", "lift", "restore", "answer", "decision", "head", "certificate", "warden-status",
   "renewal-audit", "rotation", "move", "member", "release", "rollout"]

mutual
/-- `numbers_ok`: every number an integer below 2^53 in size (no `-0`). -/
def numbersOk : JVal → Bool
  | .num n => n.isInteger && n.mant < 2 ^ 53
  | .arr xs => numbersOkL xs
  | .obj kvs => numbersOkO kvs
  | _ => true
def numbersOkL : List JVal → Bool
  | [] => true
  | x :: xs => numbersOk x && numbersOkL xs
def numbersOkO : List (String × JVal) → Bool
  | [] => true
  | (_, x) :: xs => numbersOk x && numbersOkO xs
end

/-- `typed_bytes`. -/
def typedBytes (kind : String) (obj : JVal) : Option ByteArray :=
  if !TYPES.contains kind || (TYPED.contains kind && (obj.get "type").asStr? != some kind) || !numbersOk obj then none
  else some (signedBytes kind obj)

/-- `verify_typed`. -/
def verifyTyped (cr : Crypto) (key kind : String) (obj : JVal) (sig : String) : Bool :=
  match typedBytes kind obj with
  | some b => cr.verify key b sig
  | none => false

-- ---------------------------------------------------------------- refusals

/-- `Refusal`: HTTP status, problem code, explanation, forgery. -/
structure Refusal where
  status : Nat
  code : String
  why : String
  forgery : Bool
  deriving Repr, Inhabited

def refuse (status : Nat) (code why : String) : Refusal := ⟨status, code, why, false⟩
def malformed (why : String) : Refusal := refuse 400 "invalid-request" why
def denied (why : String) : Refusal := refuse 403 "signature-invalid" why
def forgery (why : String) : Refusal := ⟨403, "signature-invalid", why, true⟩
def conflict (why : String) : Refusal := refuse 409 "conflict" why

/-- A judgement: may refuse, and counts the newest witnessed head. -/
abbrev JM := ExceptT Refusal (StateM Nat)

def noteHead (at_ : Nat) : JM Unit := modify (fun n => max n at_)

/-- Runs a judgement from no head counted: its result and the newest head. -/
def JM.run0 {α} (m : JM α) : Except Refusal α × Nat := (ExceptT.run m).run 0

/-- Tries a judgement; a refusal becomes `none`, heads counted stay counted. -/
def JM.ok? {α} (m : JM α) : JM (Option α) := tryCatch (some <$> m) (fun _ => pure none)

-- ---------------------------------------------------------------- shapes

/-- `members`: every required member, nothing outside required and optional. -/
def members (v : JVal) (req opt : List String) : Bool :=
  match v with
  | .obj kvs => req.all (fun k => kvs.any (·.1 == k)) && kvs.all (fun kv => req.contains kv.1 || opt.contains kv.1)
  | _ => false

/-- `model_ok`. -/
def modelOk (v : JVal) : Bool :=
  members v ["id", "version"] ["sha256", "local"] &&
    ((v.get "id").asStr?.any fun s => !s.isEmpty && blen s ≤ 200) &&
    ((v.get "version").asStr?.any fun s => !s.isEmpty && blen s ≤ 100) &&
    ((v.field? "sha256").all hex64) && ((v.field? "local").all JVal.isBool)

/-- `uses_ok`: at least `min` distinct known uses. -/
def usesOk (v : JVal) (min : Nat) : Bool :=
  match v.asArr? with
  | some a =>
    a.length ≥ min && a.all (fun u => u.asStr?.any USES.contains) &&
      (List.range a.length).all fun i => i == 0 || !((a.take i).any (· == a.getD i .null))
  | none => false

-- ---------------------------------------------------------------- pins and facts

/-- `RootPins` (without `newest_head`, which `JM` carries). -/
structure RootPins where
  key : String
  witnesses : List String
  minWitnesses : Nat
  witnessCerts : List JVal
  revoked : List String
  /-- One key, one job (rule 16): the job of each key the judge holds a
  certificate for, and those of the certificates already checked in the
  message being judged (the Rust `jobs`). -/
  jobs : List (String × String) := []
  /-- `d`: the system's salted ID hash, as in its own `member` entry (rule
  9.9). With it, a wide cut lasts only with its `reach`. -/
  d : Option ByteArray := none
  deriving Inhabited

/-- `RootPins::quorum`. -/
def quorum (n f min : Nat) : Nat := max (max ((n + f) / 2 + 1) min) 2

/-- `Authority`: a pinned cut authority or owner key. -/
structure Authority where
  key : String
  scopes : Option (List String)
  role : String
  deriving Inhabited

/-- `Pins`: everything the judge trusts. -/
structure Pins where
  lease : String
  cut : String
  lift : String
  answer : String
  authorities : List Authority
  root : Option RootPins
  restoreNeedsOwner : Bool
  physical : Bool
  /-- `card.brain.secondOwner` (rule 13.2): `some false`, the owner alone
  lifts their own safety cut after 24 hours; `none`, two parties always. -/
  secondOwner : Option Bool := none
  deriving Inhabited

/-- `Pins::from_brain`. -/
def Pins.fromBrain (brain : JVal) (restoreNeedsOwner : Bool) : Pins :=
  let k (p : String) := (brain.path ["commandCenter", "keys", p]).text
  let auths := (brain.get "cutAuthorities").items.filterMap fun a =>
    (a.get "key").asStr?.map fun key =>
      { key, role := if (a.get "by").isText "owner" then "owner" else "authority",
        scopes := (a.field? "scopes").bind (fun v => if v.isNull then none else some v.strings) }
  let r := brain.get "root"
  let root := (r.get "key").asStr?.map fun key =>
    { key, witnesses := (r.get "witnesses").strings,
      minWitnesses := quorum (r.get "witnesses").strings.length ((r.get "maxDishonest").asU64?.getD 1)
        ((r.get "minWitnesses").asU64?.getD 2),
      witnessCerts := (r.get "witnessCertificates").items, revoked := [],
      d := (r.get "d").asStr? >>= unhex32 }
  { lease := k "lease", cut := k "cut", lift := k "lift", answer := k "answer", authorities := auths,
    root, restoreNeedsOwner, physical := false, secondOwner := (brain.get "secondOwner").asBool? }

def Pins.ownerKeys (p : Pins) : List String := (p.authorities.filter (·.role == "owner")).map (·.key)

/-- `Pins::pinned`: a cut authority, the owner's cut key or the root. -/
def Pins.pinned (p : Pins) (key : String) : Bool :=
  p.authorities.any (fun a => sameKey a.key key) || p.root.any (fun r => sameKey r.key key)

/-- `Facts`: what the system is, from its configuration alone (rule 9.2). -/
structure Facts where
  id : String
  owner : String
  labels : List String
  profiles : List String
  maker : String
  models : List (String × String)
  uses : List String
  deriving Inhabited

/-- `Facts::from_card`. -/
def Facts.fromCard (card : JVal) : Facts :=
  { id := (card.path ["system", "id"]).text
    owner := (card.path ["brain", "owner"]).text
    labels := ((card.get "labels").asObj?.getD []).filterMap (·.2.asStr?)
    profiles := (card.get "profiles").strings
    maker := (card.path ["system", "maker"]).text
    models := (card.path ["brain", "models"]).items.filterMap fun m =>
      ((m.get "id").asStr?.filter (!·.isEmpty)).map fun i => (i, (m.get "version").text)
    uses := (card.path ["brain", "uses"]).strings }

def Facts.modelAllowed (f : Facts) (id version : String) : Bool :=
  f.models.any fun (i, v) => i == id && (v.isEmpty || v == version)

/-- `scope_matches`: a fact the configuration does not state matches nothing. -/
def scopeMatches (scope : String) (f : Facts) : Bool :=
  match splitOnce scope ':' with
  | none => scope == "all"
  | some (kind, name) =>
    if kind == "device" then name == f.id
    else if kind == "owner" then !f.owner.isEmpty && name == f.owner
    else if kind == "fleet" then f.labels.contains name
    else if kind == "profile" then f.profiles.contains name
    else if kind == "maker" then !f.maker.isEmpty && name == f.maker
    else if kind == "use" then f.uses.contains name
    else if kind == "model" then
      match splitOnce name '@' with
      | some (id, ver) => f.models.any fun (i, v) => i == id && (v.isEmpty || v == ver)
      | none => f.models.any fun (i, _) => i == name
    else false

-- ---------------------------------------------------------------- strict JSON

mutual
/-- Every number token an integer (no fraction, no exponent, no `-0`). -/
def intTokens : JVal → Bool
  | .num n => n.int && !(n.neg && n.mant == 0)
  | .arr xs => intTokensL xs
  | .obj kvs => intTokensO kvs
  | _ => true
def intTokensL : List JVal → Bool
  | [] => true
  | x :: xs => intTokens x && intTokensL xs
def intTokensO : List (String × JVal) → Bool
  | [] => true
  | (_, x) :: xs => intTokens x && intTokensO xs
end

/-- `strict_json`: no key twice; unless `floats`, integers below 2^53 only,
without fraction, exponent or `-0`. Numbers out of the double range are
refused, as serde_json refuses them. -/
def strictJson (text : String) (floats : Bool) : Option JVal :=
  match parseJson text.toUTF8 true with
  | .error _ => none
  | .ok v =>
    if !Jcs.allFinite v then none
    else if floats then some v
    else if intTokens v && numbersOk v then some v else none

-- ---------------------------------------------------------------- the log

/-- `head_shape`: `(size, root hash, at)`. -/
def headShape (head : JVal) : Except Refusal (Nat × ByteArray × Nat) := do
  let bad := malformed "The log head is malformed"
  if !members head ["type", "size", "root", "at", "witnesses"] [] || !(head.get "type").isText "head" then throw bad
  let some size := (head.get "size").asU64?.filter (fun s => 1 ≤ s && s < 2 ^ 53) | throw bad
  let some tree := (head.get "root").asStr? >>= unhex32 | throw bad
  let some at_ := timeOf (head.get "at") | throw bad
  let some ws := (head.get "witnesses").asArr?.filter (·.length ≤ 16) | throw bad
  if !ws.all (fun w => members w ["key", "signature"] [] && keyOk (w.get "key") && sigOk (w.get "signature")) then
    throw bad
  return (size, tree, at_)

/-- `RootPins::witness_certified`. -/
def RootPins.witnessCertified (cr : Crypto) (root : RootPins) (key : String) (at_ : Nat) : Bool :=
  root.witnessCerts.any fun w =>
    let c := w.get "certificate"
    if !members w ["certificate", "signature"] ["log"] ||
        !members c ["serial", "key", "for", "scopes", "notBefore", "notAfter", "root"] ["holder"] ||
        !((c.get "serial").asStr?.any isUuid) || !keyOk (c.get "key") || !keyOk (c.get "root") ||
        !sigOk (w.get "signature") then false
    else
      match timeOf (c.get "notBefore"), timeOf (c.get "notAfter") with
      | some nb, some na =>
        sameKey (c.get "key").text key && (c.get "for") == JVal.arr [.str "witness"] &&
          sameKey (c.get "root").text root.key &&
          !root.revoked.any (fun r => (c.get "serial").asStr? == some r) &&
          na ≥ nb && na - nb ≤ WITNESS_CERT_MAX_MS && nb ≤ at_ && at_ ≤ na &&
          verifyTyped cr root.key "certificate" c (w.get "signature").text
      | _, _ => false

/-- `judge_head`: `(size, root hash, at, witnesses)`. -/
def judgeHead (cr : Crypto) (root : RootPins) (head : JVal) : JM (Nat × ByteArray × Nat × Nat) := do
  let (size, tree, at_) ← liftExcept (headShape head)
  let signed := mkObj [("type", .str "head"), ("size", JVal.ofNat size), ("root", head.get "root"),
    ("at", head.get "at")]
  let good := (head.get "witnesses").items.foldl (fun (good : List ByteArray) w =>
    match (w.get "key").asStr?, (w.get "signature").asStr? with
    | some k, some s =>
      match unb64 k with
      | some kb =>
        if root.witnesses.any (fun p => sameKey p k) && !good.contains kb && verifyTyped cr k "head" signed s &&
            root.witnessCertified cr k at_ then good ++ [kb] else good
      | none => good
    | _, _ => good) []
  if good.length < root.minWitnesses then
    throw (denied s!"The log head has {good.length} of the {root.minWitnesses} witness signatures needed")
  noteHead at_
  return (size, tree, at_, good.length)
where
  liftExcept {α} : Except Refusal α → JM α
    | .ok a => pure a
    | .error e => throw e

/-- One proved log entry: its index, the head's size and time. -/
structure Included where
  index : Nat
  size : Nat
  at_ : Nat

/-- `judge_inclusion`. -/
def judgeInclusion (cr : Crypto) (root : RootPins) (inc : JVal) : JM Included := do
  let bad := malformed "The log inclusion is malformed"
  if !members inc ["entry", "index", "path", "head"] [] || !(inc.get "entry").isObj || !numbersOk (inc.get "entry") then
    throw bad
  let some index := (inc.get "index").asU64?.filter (· < 2 ^ 53) | throw bad
  let some ps := (inc.get "path").asArr?.filter (·.length ≤ 64) | throw bad
  let some path := ps.mapM (fun h => h.asStr? >>= unhex32) | throw bad
  let (size, tree, at_, _) ← judgeHead cr root (inc.get "head")
  match rootFromPath index size (leafHash (inc.get "entry")) path with
  | some r => if r == tree then return { index, size, at_ } else throw (denied "The entry is not in the witnessed log")
  | none => throw (denied "The entry is not in the witnessed log")

/-- `RootPins::newer_witness_certificate`. -/
def RootPins.newerWitnessCertificate (cr : Crypto) (root : RootPins) (w : JVal) : JM Bool := do
  let c := w.get "certificate"
  let key := (c.get "key").text
  let (some nb, some na) := (timeOf (c.get "notBefore"), timeOf (c.get "notAfter")) | return false
  if !members w ["certificate", "signature", "log"] [] || !root.witnesses.any (fun k => sameKey k key) then return false
  let held := (root.witnessCerts.filter (fun h => sameKey (h.path ["certificate", "key"]).text key)).filterMap
    (fun h => timeOf (h.path ["certificate", "notAfter"]))
  if held.any (fun _ => true) && na ≤ held.foldl max 0 then return false
  let alone := { root with witnessCerts := [w] }
  if !alone.witnessCertified cr key nb then return false
  let some _ ← JM.ok? (judgeInclusion cr root (w.get "log")) | return false
  let e := w.path ["log", "entry"]
  return (e.get "kind").isText "certificate" && e.get "certificate" == c && e.get "signature" == w.get "signature"

/-- `RootPins::take_witness_certificates`: the root with the taken ones, and
the ones taken, each `{certificate, signature}`. -/
def RootPins.takeWitnessCertificates (cr : Crypto) (root : RootPins) (certs : JVal) : JM (RootPins × List JVal) :=
  certs.items.foldlM (fun (acc : RootPins × List JVal) w => do
    let (r, taken) := acc
    if ← r.newerWitnessCertificate cr w then
      let kept := mkObj [("certificate", w.get "certificate"), ("signature", w.get "signature")]
      return ({ r with witnessCerts := r.witnessCerts ++ [kept] }, taken ++ [kept])
    else return (r, taken)) (root, [])

-- ---------------------------------------------------------------- certificates

/-- A certificate the receiver accepted. -/
structure Certified where
  key : String
  scopes : List String
  notBefore : Nat
  notAfter : Nat
  /-- Its one purpose. -/
  job : String := ""

def CERT_FOR : List String := ["lease", "cut", "wide-cut", "lift", "answer", "decision", "witness", "release"]
/-- The purposes of a cut key's certificate (rule 16): `cut` names only
`device:` and `owner:` scopes; a broad scope needs `wide-cut`. -/
def CUT_PURPOSES : List String := ["cut", "wide-cut"]

/-- `one_key_one_job` (rule 16): `key` is refused for `job` while the judge
holds it, or has seen it in this message, certified for another job, or
holds a witness certificate for it (unless the job is `witness`). -/
def oneKeyOneJob (root : RootPins) (key job : String) : Bool :=
  let seen := (root.jobs.filter (fun (k, _) => sameKey k key)).map (·.2)
  let seen := if job != "witness" && root.witnessCerts.any (fun w => sameKey (w.path ["certificate", "key"]).text key)
    then seen ++ ["witness"] else seen
  seen.all (· == job)

/-- `certify_for_cc` (rule 16): a certificate whose one purpose is any of
`purposesOk`, knowing the Command Center's pinned cut key `ccCut` (empty for
none), whose certificate for `cut` has scope `all`: the one exception to "a
certificate for cut names only device: and owner: scopes". -/
def certifyForCc (cr : Crypto) (root : RootPins) (cert : JVal) (purposesOk : List String) (ccCut : String)
    (at_ trusted : Nat) (revoked : List String) (facts : Facts) : JM Certified := do
  let c := cert.get "certificate"
  let bad (why : String) : Refusal := malformed s!"The certificate is malformed: {why}"
  if !members cert ["certificate", "signature", "log"] [] ||
      !members c ["serial", "key", "for", "scopes", "notBefore", "notAfter", "root"] ["holder"] then
    throw (bad "members")
  if !((c.get "serial").asStr?.any isUuid) || !keyOk (c.get "key") || !keyOk (c.get "root") || !sigOk (cert.get "signature") then
    throw (bad "serial, key, root or signature")
  if !((c.get "for").asArr?.any fun f => !f.isEmpty && f.all (fun x => x.asStr?.any CERT_FOR.contains)) then
    throw (bad "for")
  if !((c.get "scopes").asArr?.any fun s =>
      1 ≤ s.length && s.length ≤ 32 && s.all (fun x => x.asStr?.any (fun x => blen x ≤ 200 && scopeValid x))) then
    throw (bad "scopes")
  if (c.field? "holder").any (fun h => !(h.asStr?.any (blen · ≤ 200))) then throw (bad "holder")
  let (some from_, some to) := (timeOf (c.get "notBefore"), timeOf (c.get "notAfter")) | throw (bad "times")
  let purposes := (c.get "for").strings
  if purposes.length != 1 then throw (denied "The certificate has more than one purpose")
  if !sameKey (c.get "root").text root.key then throw (denied "The certificate names another root")
  let longest := if purposes.headD "" == "witness" then WITNESS_CERT_MAX_MS else CERT_MAX_MS
  if to < from_ || to - from_ > longest then throw (denied "The certificate is valid for too long")
  if !verifyTyped cr root.key "certificate" c (cert.get "signature").text then
    throw (denied "The certificate is not signed by the pinned root")
  if !purposesOk.contains (purposes.headD "") then
    throw (denied s!"The certificate is not for {" or ".intercalate purposesOk}")
  let purpose := purposes.headD ""
  let ccKey := !ccCut.isEmpty && sameKey (c.get "key").text ccCut
  if purpose == "cut" && !ccKey && (c.get "scopes").strings.any broad then
    throw (denied "A certificate for cut names only device: and owner: scopes")
  let isCut := CUT_PURPOSES.contains purpose
  if (c.get "serial").asStr?.any (fun s => revoked.contains s) then throw (denied "The certificate was revoked")
  let _ ← judgeInclusion cr root (cert.get "log")
  let e := cert.path ["log", "entry"]
  if !(e.get "kind").isText "certificate" || !(e.get "certificate" == c) || !(e.get "signature" == cert.get "signature") then
    throw (denied "The certificate's log entry is not this certificate")
  if at_ < from_ || at_ > to then throw (denied "The certificate's window does not hold the signed time")
  if !isCut && trusted != 0 && trusted > to then
    throw (denied "The certificate ended on this system's trusted time")
  -- A cut may be re-sent to a system that missed it, but not with a
  -- certificate that ended a replay window ago: its revocation may be gone.
  if isCut && trusted != 0 then
    let ends := ((c.get "notAfter").asStr? >>= parseRfc3339Ns).getD 0
    if trusted * 1000000 ≥ ends + REPLAY_WINDOW_MS * 1000000 then
      throw (denied "The certificate for cut ended a replay window (30 days) or more before this system's trusted time")
  let scopes := (c.get "scopes").strings
  if !scopes.any (fun s => scopeMatches s facts) then throw (denied "The certificate's scopes do not cover this system")
  let key := canonicalKey (c.get "key").text
  if !oneKeyOneJob root key purpose then throw (denied "This key is certified for another job (one key, one job)")
  return { key, scopes, notBefore := from_, notAfter := to, job := purpose }

/-- `certify_for` (rule 16): a certificate whose one purpose is any of
`purposesOk`. -/
def certifyFor (cr : Crypto) (root : RootPins) (cert : JVal) (purposesOk : List String) (at_ trusted : Nat)
    (revoked : List String) (facts : Facts) : JM Certified :=
  certifyForCc cr root cert purposesOk "" at_ trusted revoked facts

/-- `certify` (rule 16): a certificate for `purpose`. -/
def certify (cr : Crypto) (root : RootPins) (cert : JVal) (purpose : String) (at_ trusted : Nat)
    (revoked : List String) (facts : Facts) : JM Certified :=
  certifyFor cr root cert [purpose] at_ trusted revoked facts

/-- `certificate_window`: `(notBefore, notAfter)` of `cert["certificate"]`. -/
def certificateWindow (cert : JVal) : Option (Nat × Nat) := do
  let c := cert.get "certificate"
  let nb ← (c.get "notBefore").asStr? >>= parseRfc3339
  let na ← (c.get "notAfter").asStr? >>= parseRfc3339
  return (nb, na)

-- ---------------------------------------------------------------- key rotation

def ROTATION_JOBS : List String := ["lease", "cut", "lift", "answer", "decision"]

/-- A rotation statement the receiver accepted. -/
structure Rotated where
  purpose : String
  old : String
  new : String
  at_ : Nat
  overlapMs : Nat

/-- `rotation_shape` (400 when malformed). -/
def rotationShape (w : JVal) : Except Refusal Unit := do
  let r := w.get "rotation"
  if !members w ["rotation", "signature"] ["certificate"] || !members r ["type", "purpose", "old", "new", "at"] ["overlapSec"] then
    throw (malformed "The rotation statement has unknown or missing members")
  let purpose := (r.get "purpose").text
  if !(r.get "type").isText "rotation" || !ROTATION_JOBS.contains purpose || !keyOk (r.get "old") || !keyOk (r.get "new") ||
      !sigOk (w.get "signature") || !numbersOk r then
    throw (malformed "The rotation statement names its type, purpose, old and new keys, and its signature")
  if (timeOf (r.get "at")).isNone then throw (malformed "The rotation statement has no valid time")
  if (r.field? "overlapSec").any (fun v => (v.asU64?).all (· > ROTATION_OVERLAP_MAX_SEC)) then
    throw (malformed "overlapSec is a whole number of seconds, at most 3600")

/-- `check_rotation`. -/
def checkRotation (cr : Crypto) (w : JVal) (pinned : String) (root : Option RootPins) (trusted : Nat)
    (revoked : List String) (facts : Facts) : JM Rotated := do
  let r := w.get "rotation"
  if !members w ["rotation", "signature"] ["certificate"] || !members r ["type", "purpose", "old", "new", "at"] ["overlapSec"] then
    throw (malformed "The rotation statement has unknown or missing members")
  let purpose := (r.get "purpose").text
  if !(r.get "type").isText "rotation" || !ROTATION_JOBS.contains purpose || !keyOk (r.get "old") || !keyOk (r.get "new") ||
      !sigOk (w.get "signature") || !numbersOk r then
    throw (malformed "The rotation statement names its type, purpose, old and new keys, and its signature")
  let some at_ := timeOf (r.get "at") | throw (malformed "The rotation statement has no valid time")
  let overlap ← match r.field? "overlapSec" with
    | none => pure ROTATION_OVERLAP_DEFAULT_SEC
    | some v => match v.asU64?.filter (· ≤ ROTATION_OVERLAP_MAX_SEC) with
      | some s => pure s
      | none => throw (malformed "overlapSec is a whole number of seconds, at most 3600")
  let old := (r.get "old").text
  let new := (r.get "new").text
  if sameKey old new then throw (denied "The rotation statement replaces a key with itself")
  if pinned.isEmpty || !sameKey old pinned then
    throw (denied s!"The rotation statement's old key is not the one pinned for {purpose}")
  if !verifyTyped cr old "rotation" r (w.get "signature").text then
    throw (denied "The rotation statement is not signed by the old key")
  if let some root := root then
    let some cert := w.field? "certificate" | throw (denied "Under a root, a rotation carries the new key's certificate")
    -- The new cut key is the Command Center's: its certificate for cut may name all (rule 16).
    let c ← certifyForCc cr root cert [purpose] (if purpose == "cut" then new else "") at_ trusted revoked facts
    if !sameKey c.key new then throw (denied "The certificate is not for the rotation's new key")
  let overlapMs := if purpose == "lift" || purpose == "decision" then 0 else overlap * 1000
  return { purpose, old := canonicalKey old, new := canonicalKey new, at_, overlapMs }

/-- `judge_rotation` (rule 17). Every refusal is an error, never a forgery. -/
def judgeRotation (cr : Crypto) (pinned : JVal) (pinnedUrl : String) (body : JVal) (lastAt : Nat) (ownerPresent : Bool)
    (root : Option RootPins) (trusted : Nat) (revoked : List String) (facts : Facts) : JM (List Rotated) := do
  if !members body ["url", "keys", "rotations"] [] || !((body.get "url").asStr?.any (blen · ≤ 2000)) then
    throw (malformed "A rotation is {url, keys, rotations}")
  let keys := body.get "keys"
  if !members keys ["lease", "cut", "lift", "answer"] ["decision"] || !((keys.asObj?).any (·.all (fun kv => keyOk kv.2))) then
    throw (malformed "body.keys names the lease, cut, lift and answer keys (and the decision key), each in its form")
  if ROTATION_JOBS.any (fun p => ((pinned.get p).asStr?.any (!·.isEmpty)) && (keys.field? p).isNone) then
    throw (malformed "body.keys: the full set of keys after the rotation names every pinned key")
  let statements := (body.get "rotations").items
  if statements.isEmpty || statements.length > ROTATION_JOBS.length then
    throw (malformed "body.rotations holds one statement per key that changes")
  for st in statements do
    match rotationShape st with
    | .error e => throw e
    | .ok () => pure ()
  if !ownerPresent then throw (refuse 403 "presence-required" "The owner approves a rotation in person")
  if (body.get "url").asStr? != some pinnedUrl then
    throw (denied "A rotation keeps the pinned Command Center's url; a move carries no rotations")
  let pin (p : String) := (pinned.get p).text
  let changed := ROTATION_JOBS.filter fun p =>
    (keys.field? p).any (fun k => (pin p).isEmpty || !sameKey k.text (pin p))
  let out ← statements.foldlM (fun (out : List Rotated) st => do
    let p := (st.path ["rotation", "purpose"]).text
    if out.any (·.purpose == p) then throw (denied "Two statements for one key")
    if !changed.contains p then throw (denied "A statement for a key that does not change")
    if !sameKey (st.path ["rotation", "new"]).text (keys.get p).text then
      throw (denied "The statement's new key is not the one the owner approved")
    let seen := out.map (fun r => (r.new, r.purpose))
    let r ← checkRotation cr st (pin p) (root.map fun x => { x with jobs := x.jobs ++ seen }) trusted revoked facts
    if lastAt != 0 && r.at_ ≤ lastAt then throw (denied "The rotation statement is not later than the last one accepted")
    if root.isSome then
      let c := certificateWindow (st.get "certificate")
      if c.any (fun (_, to) => trusted != 0 && trusted > to) then
        throw (denied "The certificate ended on this system's trusted time")
    return out ++ [r]) []
  if let some p := changed.find? (fun p => !out.any (·.purpose == p)) then
    throw (denied s!"The {p} key changes without a statement signed by its old key")
  return out

end HeartProofs.Switch
