-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Core
/-!
# The kill-switch test vectors

Runs `specification_heartcortex/Version1/tools/killswitch/vectors.json`
(format `heart-killswitch-vectors/2`) through the Lean model, the way
`heart-core/tests/vectors.rs` runs them through the Rust Core: the device
is built from `pins` and `config` (the model derives its facts itself), the
state is loaded from `state`, the monotonic clock moves by `monoStepMs`, and
the input goes to the entry point of its kind. Passing follows the README:
`ok` equal; `status`, `result` and `forgery` equal where `expect` has them;
`stateAfter` equal where the vector has it. No vector is skipped: the 15
with `capacity` run with the model's smaller store.
-/
namespace HeartProofs.Vectors
open HeartProofs.Switch

def crypto : Crypto := ed25519Crypto

def obj (kvs : List (String × JVal)) : JVal := mkObj kvs

/-- `%08x-0000-4000-8000-%012x`. -/
def runId (base k : Nat) : String :=
  let hx (w n : Nat) : String :=
    let s := String.ofList (Nat.toDigits 16 n)
    String.ofList (List.replicate (w - s.length) '0') ++ s
  s!"{hx 8 (base + k)}-0000-4000-8000-{hx 12 k}"

/-- Expands the `$run` elements of a bounded ID list. -/
def expandList (l : JVal) : JVal :=
  .arr (l.items.flatMap fun x =>
    match x.field? "$run" with
    | some r =>
      let base := ((r.get "base").asU64?).getD 0
      let from_ := ((r.get "from").asU64?).getD 0
      let count := ((r.get "count").asU64?).getD 0
      (List.range count).map fun i => .str (runId base (from_ + i))
    | none => [x])

/-- Expands the runs of the four bounded ID lists. -/
def expand (st : JVal) : JVal :=
  let st := ["usedLifts", "usedRestores", "lapsed"].foldl
    (fun s f => if s.has f then s.set f (expandList (s.get f)) else s) st
  match (st.field? "applied").bind JVal.asObj? with
  | some m => st.set "applied" (.obj (m.map fun (k, l) => (k, expandList l)))
  | none => st

/-- The Card of a vector (`device` in `vectors.rs`): the parts the switch reads. -/
def card (v : JVal) : JVal :=
  let p := v.get "pins"
  let c := v.get "config"
  let system := match c.field? "maker" with
    | some m => obj [("id", c.get "system"), ("maker", m)]
    | none => obj [("id", c.get "system")]
  let labels := obj (((c.get "fleets").items.zip (List.range (c.get "fleets").items.length)).map
    fun (f, i) => (s!"fleet{i}", f))
  let brain := obj [("commandCenter", obj [("url", .str "https://cc.example.com"), ("keys", p.get "commandCenter")])]
  let brain := [("cutAuthorities", p), ("root", p), ("maxLeaseSec", p), ("class", p), ("owner", c), ("models", c), ("uses", c)].foldl
    (fun b (k, from_) => match from_.field? k with
      | some x => if x.isNull then b else b.set k x
      | none => b) brain
  let brain := if (p.get "restoreNeedsOwner").isTrue then brain.set "restoreNeedsOwner" (.bool true) else brain
  -- Rule 13.2: whether a second owner credential is enrolled.
  let brain := match (p.get "secondOwner").asBool? with
    | some b => brain.set "secondOwner" (.bool b)
    | none => brain
  let brain := match (p.get "warden").asStr? with
    | some w => brain.set "warden" (obj [("key", .str w), ("firmware", .str (String.ofList (List.replicate 64 '0')))])
    | none => brain
  let card := obj [("system", system), ("labels", labels), ("brain", brain)]
  match c.field? "profiles" with
  | some pr => card.set "profiles" pr
  | none => card

def device (v : JVal) : Device := Device.ofCard (card v) (v.path ["pins", "physical"]).isTrue

def projection (c : CutEntry) : JVal :=
  obj [("id", .str c.id), ("role", .str (if c.trip then "tripwire" else c.role)), ("kind", .str c.kind),
    ("scope", .str c.scope), ("category", .str c.category), ("wide", .bool c.wide),
    ("provisional", .bool c.provisionalLeftMs.isSome), ("epoch", JVal.ofNat c.epoch)]

/-- A refusal: `{ok: false, status?, forgery}`; a cut beyond the per-system
cap has `result: {cap: "device"}` (rule 11.1). -/
def refused (r : Refusal) (status : Bool) : JVal :=
  let o := obj [("ok", .bool false), ("forgery", .bool r.forgery), ("why", .str r.why)]
  let o := if r.code == "cap-device" then o.set "result" (obj [("cap", .str "device")]) else o
  let o := if r.code == PROOF_STALE then o.set "result" (obj [("proof", .str "stale")]) else o
  if status then o.set "status" (JVal.ofNat r.status) else o

/-- HMAC-SHA256 (RFC 2104) with a key of at most 64 bytes. -/
def hmacSha256 (key msg : ByteArray) : ByteArray :=
  let k := key ++ ByteArray.mk (Array.replicate (64 - key.size) 0)
  let x (pad : UInt8) := ByteArray.mk (k.data.map (· ^^^ pad))
  sha256 (x 0x5c ++ sha256 (x 0x36 ++ msg))

/-- The scratch key (rule 24): HMAC-SHA256 under the Warden's secret of
`"HEART-v1/scratch"`, a zero byte, the cut epoch as 8 bytes big-endian, the
scratch epoch likewise when above 0, and the models' SHA-256 values sorted
in byte order, repeats removed. -/
def scratchKey (secret : ByteArray) (epoch scratchEpoch : Nat) (models : List ByteArray) : ByteArray :=
  let lt (a b : ByteArray) : Bool := decide (a.data.toList < b.data.toList)
  let sorted := (models.mergeSort (fun a b => !lt b a)).foldl (fun acc m => if acc.any (· == m) then acc else acc ++ [m]) []
  let be8 (n : Nat) := ByteArray.mk ((List.range 8).reverse.map (fun i => (n / 2 ^ (8 * i) % 256).toUInt8)).toArray
  let se := if scratchEpoch > 0 then be8 scratchEpoch else ByteArray.empty
  hmacSha256 secret ("HEART-v1/scratch".toUTF8.push 0 ++ be8 epoch ++ se ++ sorted.foldl (· ++ ·) ByteArray.empty)

/-- Lower-case hex of 32 bytes. -/
def unhexLower (s : String) : Option ByteArray := if hex64 (.str s) then unhex32 s else none

/-- The unhex of `vectors.rs` (`u8::from_str_radix` per pair). -/
def unhexRunner (s : String) : Option ByteArray :=
  let cs := s.toList
  let hv (c : Char) : Option Nat :=
    if c.isDigit then some (c.toNat - 48) else if 'a' ≤ c && c ≤ 'f' then some (c.toNat - 87)
    else if 'A' ≤ c && c ≤ 'F' then some (c.toNat - 55) else none
  let rec go : List Char → Option (List UInt8)
    | a :: b :: rest => do
      let x ← (if a == '+' then hv b else do let x ← hv a; let y ← hv b; pure (x * 16 + y))
      let r ← go rest
      pure (x.toUInt8 :: r)
    | [] => some []
    | _ => none
  if blen s != 64 then none else (go cs).filter (·.length == 32) |>.map (fun l => ⟨l.toArray⟩)

/-- A `cut`, `lift` or `lease` vector through the Core: the result and the
state after. -/
def switchVector (v : JVal) : JVal × JVal := Id.run do
  let d := device v
  let mut c : Core := {}
  if let some cap := (v.field? "capacity").filter JVal.isObj then
    let small : Capacity := { cuts := ((cap.get "cuts").asU64?).getD 0, ids := ((cap.get "ids").asU64?).getD 0,
                              memoryFullId := (cap.get "memoryFullId").text }
    c := { c with cuts := { c.cuts with cap := some small } }
  if (v.get "state").isObj then
    let st := expand (v.get "state")
    c := c.switchLoad st
    if c.cuts.cap.isSome then
      let ages := st.get "idAgeMs"
      c := { c with cuts := { c.cuts with idAge := (sortDedup c.cuts.limitedIds).map fun x =>
        (x, ((ages.get x).asU64?).getD 0) } }
  for f in (v.path ["pins", "formerCommandCenters"]).items do
    c := { c with cuts := c.cuts.movedFrom (f.get "keys") (f.get "cuts").strings }
  c := c.clock (((v.get "monoStepMs").asU64?).getD 0)
  let now := match (v.field? "clock").filter JVal.isObj with
    | some ck =>
      if (ck.get "set").isTrue && ((ck.get "wall").asU64?).getD 0 ≥ ((ck.get "build").asU64?).getD (2 ^ 64) then
        ((ck.get "wall").asU64?).getD 0 else 0
    | none => ((v.get "now").asU64?).getD 0
  let inp := v.get "input"
  let kind := (v.get "kind").text
  if kind == "cut" then
    let (r, c') := match inp.field? "own" with
      | some own =>
        let shape := (own.asObj?.any fun (m : List (String × JVal)) => m.all fun kv => ["id", "why", "kind"].contains kv.1) &&
          (own.field? "kind").all (fun (k : JVal) => k.isText "brain-off")
        if shape then c.ownCut d (own.get "id").text (own.get "why").text
        else (.error (malformed "own cut"), c)
      | none => c.signalApplied crypto d inp now
    let got := match r with
      | .ok a =>
        let (outcome, cut) : String × Option CutEntry := match a with
          | .cut e => ("applied", some e) | .upgraded e => ("upgraded", some e) | .confirmed e => ("confirmed", some e)
          | .autonomyStop => ("autonomy-stop", none) | .drill => ("drill", none) | .duplicate => ("duplicate", none)
          | .memoryFull => ("memory-full", none) | .staged => ("staged", none)
        let res := obj [("cutEpoch", JVal.ofNat c'.cuts.epoch), ("outcome", .str outcome)]
        let res := match cut with
          | some e => res.set "cut" (projection e)
          | none => res
        obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", res)]
      | .error e => refused e true
    return (got, c'.switchState)
  else if kind == "lift" then
    let w := inp.get "wrapper"
    let (r, c') := c.liftAt crypto d w (inp.get "ownerPresent").isTrue now
    let got := match r with
      | .ok "lifted" =>
        let res := obj [("lifted", w.path ["lift", "cut"]), ("cutEpoch", JVal.ofNat c'.cuts.epoch), ("cuts", JVal.ofNat c'.cuts.cuts.length)]
        obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", res)]
      | .ok "held" =>
        let secs := (c'.cuts.held.find? (fun h => some h.cut == (w.path ["lift", "cut"]).asStr?)).map (·.coolingSec)
        obj [("ok", .bool true), ("status", JVal.ofNat 202), ("result", obj [("coolingSec", CutSet.optJ JVal.ofNat secs)])]
      | .ok _ => obj [("ok", .bool false), ("status", JVal.ofNat 202), ("forgery", .bool false)]
      | .error e => refused e true
    return (got, c'.switchState)
  else
    if let some q := inp.field? "consult" then
      let got := match c.consult (q.get "model") (q.get "use").text with
        | .ok left => obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("consult", .bool true), ("leftMs", JVal.ofNat left)])]
        | .error e => obj [("ok", .bool false), ("status", JVal.ofNat e.status)]
      return (got, c.switchState)
    else if let some w := inp.field? "witnessCertificates" then
      let one := (inp.asObj?.any (·.length == 1)) && w.isArr
      if one && (v.path ["pins", "root"]).isObj then
        let (taken, c') := c.witnessCertificates crypto d w
        return (obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("witnessCertificates",
          .arr (taken.map (·.path ["certificate", "serial"])))])], c'.switchState)
      else return (obj [("ok", .bool false)], c.switchState)
    else if let some r := inp.field? "revocations" then
      let before := c.cuts.revoked
      let c' := c.reply crypto d r now
      let after := c'.cuts.revoked
      let added := r.items.foldl (fun (acc : List String) inc =>
        match (inc.path ["entry", "serial"]).asStr? with
        | some s => if after.contains s && !before.contains s && !acc.contains s then acc ++ [s] else acc
        | none => acc) []
      return (obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("revoked", .arr (added.map .str))])],
        c'.switchState)
    else
      let (r, c') := c.leaseJudged crypto d inp now
      let got := match r, c'.lease with
        | .ok (), some l => obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("lease", .str l.id),
            ("durationMs", JVal.ofNat (l.ends - l.received)), ("brainless", .bool (c'.state != "leased"))])]
        | .ok (), none => obj [("ok", .bool true)]
        | .error e, _ => refused e false
      return (got, c'.switchState)

/-- The pins of a `head` vector (`pins` in `vectors.rs`). -/
def headPins (v : JVal) : Pins :=
  let p := v.get "pins"
  let brain := obj [("commandCenter", obj [("keys", p.get "commandCenter")]), ("cutAuthorities", p.get "cutAuthorities"),
    ("root", p.get "root")]
  let brain := match (p.get "secondOwner").asBool? with
    | some b => brain.set "secondOwner" (.bool b)
    | none => brain
  Pins.fromBrain brain ((p.get "restoreNeedsOwner").isTrue || (p.get "physical").isTrue)

/-- Runs one vector: `{ok, status?, result?, forgery?, _state?}`. -/
def run (v : JVal) : JVal :=
  let inp := v.get "input"
  let ok (r : JVal) := obj [("ok", .bool true), ("result", r)]
  let no := obj [("ok", .bool false)]
  let kind := (v.get "kind").text
  if kind == "b64" then
    match unb64 (((inp.get "text").asStr?).getD "\x01") with
    | some b => if ((inp.get "len").asU64?).all (· == b.size) then ok (.str (hex b)) else no
    | none => no
  else if kind == "time" then
    match (inp.get "text").asStr? >>= parseRfc3339Ns with
    | some ns => ok (.arr [JVal.ofNat (ns / 1000000000), JVal.ofNat (ns % 1000000000)])
    | none => no
  else if kind == "jcs" then
    match strictJson (inp.get "text").text (inp.get "floats").isTrue with
    | some val => ok (.str (jcs val))
    | none => no
  else if kind == "typed" then
    let t := (inp.get "type").text
    let o := inp.get "object"
    match (inp.get "signature").asStr? with
    | some sig => obj [("ok", .bool (verifyTyped crypto (inp.get "key").text t o sig))]
    | none => match typedBytes t o with
      | some b => ok (.str (hex b))
      | none => no
  else if kind == "merkle" then
    let op := (inp.get "op").text
    if op == "leaf" then ok (.str (hex (leafHash (inp.get "entry"))))
    else if op == "root" then ok (.str (hex (treeHash ((inp.get "entries").items.map leafHash))))
    else
      let path := (inp.get "path").items.mapM (fun p => p.asStr? >>= unhexRunner)
      let good : Option Bool := do
        let r ← rootFromPath (← (inp.get "index").asU64?) (← (inp.get "size").asU64?) (leafHash (inp.get "entry")) (← path)
        pure (some r == ((inp.get "root").asStr? >>= unhexRunner))
      obj [("ok", .bool (good == some true))]
  else if kind == "bucket" then
    let exact := (inp.asObj?.any (·.length == 3)) && (inp.get "id").isStr && (inp.get "system").isStr
    match (inp.get "key").asStr?.filter (fun k => exact && keyOk (.str k)) >>= unb64 with
    | some k => ok (JVal.ofNat (bucket k (inp.get "id").text (inp.get "system").text))
    | none => no
  else if kind == "scratch" then
    let se := match inp.field? "scratchEpoch" with
      | none => some 0
      | some x => x.asU64?.filter (· < 2 ^ 53)
    let exact := (inp.asObj?.any (·.length == 3 + (if inp.has "scratchEpoch" then 1 else 0)))
    let secret := (inp.get "secret").asStr? >>= unhexLower
    let epoch := (inp.get "epoch").asU64?.filter (· < 2 ^ 53)
    let models := (inp.get "models").asArr?.filter (fun m => 1 ≤ m.length && m.length ≤ 16) >>= (·.mapM (·.asStr? >>= unhexLower))
    match exact, secret, epoch, models, se with
    | true, some s, some e, some m, some se => ok (.str (hex (scratchKey s e se m)))
    | _, _, _, _, _ => no
  else if kind == "approval-action" then
    let exact := inp.asObj?.any (·.length == 1)
    match (inp.field? "action").filter (fun _ => exact) |>.map approvalAction with
    | some (.ok r) => ok r
    | _ => no
  else if kind == "relay" then
    let shape := inp.asObj?.any fun m => m.all fun kv => ["source", "devices", "message", "failures", "blockedAgeMs"].contains kv.1
    let devices := (inp.get "devices").asU64?.filter (fun n => 1 ≤ n && n ≤ 10000000)
    let failures : Option (List Nat) := match inp.field? "failures" with
      | none => some []
      | some f => f.asArr? >>= (·.mapM JVal.asU64?)
    let blocked : Option (Option Nat) := match inp.field? "blockedAgeMs" with
      | none => some none
      | some b => b.asU64?.map some
    let sourceOk := (inp.get "source").asStr?.any (blen · ≤ 200)
    match shape && sourceOk && inp.has "message", devices, failures, blocked with
    | true, some n, some f, some b =>
      let r := relay crypto (headPins v) (Facts.fromCard (card v)) n (inp.get "message") f b
      obj [("ok", .bool (r.status == 200)), ("status", JVal.ofNat r.status), ("result", obj [("sent", JVal.ofNat r.sent),
        ("deviceChecks", JVal.ofNat r.deviceChecks), ("failures", JVal.ofNat r.failures), ("blocked", .bool r.blocked)])]
    | _, _, _, _ => obj [("ok", .bool false), ("status", JVal.ofNat 400)]
  else if kind == "head" then
    let p := headPins v
    let st := v.get "state"
    match p.root with
    | none => obj [("ok", .bool false), ("status", JVal.ofNat 403)]
    | some r =>
      let r := { r with revoked := (st.get "revoked").strings, witnessCerts := r.witnessCerts ++ (st.get "witnessCertificates").items }
      match ((judgeHead crypto r inp).run0).1 with
      | .ok (_, _, _, n) => obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("witnesses", JVal.ofNat n)])]
      | .error e => obj [("ok", .bool false), ("status", JVal.ofNat e.status)]
  else if kind == "rotation" then
    let d := device v
    let c : Core := if (v.get "state").isObj then ({} : Core).switchLoad (expand (v.get "state")) else {}
    let last := (((inp.get "lastAt").asStr? >>= parseRfc3339Ns).map (· / 1000000)).getD 0
    let now := ((v.get "now").asU64?).getD 0
    let body := inp.get "body"
    match c.judgeRotation crypto d (inp.get "pinnedUrl").text body last (inp.get "ownerPresent").isTrue now with
    | .ok rs =>
      let keys := obj ((body.get "keys").asObj?.getD [])
      let overlap := obj ((rs.filter (fun r => ["lease", "cut", "answer"].contains r.purpose)).map
        fun r => (r.purpose, JVal.ofNat (r.overlapMs / 1000)))
      let newest := rs.foldl (fun m r => max m r.at_) 0
      let lastAt := ((body.get "rotations").items.find? (fun st =>
          ((st.path ["rotation", "at"]).asStr? >>= parseRfc3339Ns).map (· / 1000000) == some newest)).map
        (·.path ["rotation", "at"])
      obj [("ok", .bool true), ("status", JVal.ofNat 200), ("result", obj [("keys", keys), ("overlapSec", overlap),
        ("lastAt", lastAt.getD .null)])]
    | .error e => refused e true
  else if kind == "cut" || kind == "lift" || kind == "lease" then
    let (got, st) := switchVector v
    got.set "_state" st
  else obj [("ok", .bool false), ("why", .str s!"unknown kind {kind}")]

/-- Why a vector fails (empty: it passes). -/
def check (v : JVal) (got : JVal) : List String :=
  let want := v.get "expect"
  let w1 := if got.get "ok" == want.get "ok" then [] else ["ok"]
  let w2 := match want.field? "status" with
    | some s => if got.field? "status" == some s then [] else ["status"]
    | none => []
  let w3 := match want.field? "result" with
    | some r => if got.get "result" == r then [] else ["result"]
    | none => []
  let w4 := match want.field? "forgery" with
    | some f => if got.field? "forgery" == some f then [] else ["forgery"]
    | none => []
  let w5 := match (v.field? "stateAfter").filter JVal.isObj with
    | some after => if got.get "_state" == expand after then [] else ["stateAfter"]
    | none => []
  w1 ++ w2 ++ w3 ++ w4 ++ w5

def KINDS : List String := ["b64", "time", "jcs", "typed", "merkle", "head", "bucket", "scratch", "cut", "lift", "lease", "rotation",
  "approval-action", "relay"]

def main (args : List String) : IO UInt32 := do
  let some path := args.head? | do IO.eprintln "usage: vectors <vectors.json> [name filter]"; return 2
  let only := args.drop 1 |>.head?
  let bytes ← IO.FS.readBinFile path
  let doc ← match parseJson bytes false with
    | .ok d => pure d
    | .error e => do IO.eprintln s!"{path}: {e}"; return 2
  if !(doc.get "format").isText "heart-killswitch-vectors/2" then
    IO.eprintln "unknown format"; return 2
  let all := (doc.get "vectors").items
  let mut passed := 0
  let mut ran := 0
  let mut perKind : List (String × Nat) := KINDS.map (·, 0)
  for v in all do
    let name := (v.get "name").text
    if let some o := only then
      if (name.splitOn o).length < 2 then continue
    ran := ran + 1
    let got := run v
    let why := check v got
    if why.isEmpty then
      passed := passed + 1
      let k := (v.get "kind").text
      perKind := perKind.map fun (k', n) => if k' == k then (k', n + 1) else (k', n)
    else
      IO.println s!"FAIL {name} [{(v.get "kind").text}] {why}"
      IO.println s!"    want {(v.get "expect").render}"
      IO.println s!"    got  {(got.set "_state" .null).render}"
      if why.contains "stateAfter" then
        IO.println s!"    state want {(expand (v.get "stateAfter")).render}"
        IO.println s!"    state got  {(got.get "_state").render}"
  let counts := " ".intercalate (perKind.map fun (k, n) => s!"{k}={n}")
  IO.println s!"vectors: {passed}/{ran} passed ({counts})"
  return if passed == all.length then 0 else 1

end HeartProofs.Vectors
