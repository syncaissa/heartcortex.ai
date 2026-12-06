-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Json
/-!
# Encodings: base64url, hex, RFC 3339 time, IDs and scopes

Each function follows the one of the same name in
`heart-core/src/switch.rs` or `heart-core/src/time.rs`. Lengths are UTF-8
bytes, as Rust's `str::len`.
-/
namespace HeartProofs.Switch

/-- Rust `s.len()`: UTF-8 bytes. -/
def blen (s : String) : Nat := s.utf8ByteSize

def b64Val (c : UInt8) : Option Nat :=
  if 0x41 ≤ c && c ≤ 0x5a then some (c - 0x41).toNat
  else if 0x61 ≤ c && c ≤ 0x7a then some ((c - 0x61).toNat + 26)
  else if 0x30 ≤ c && c ≤ 0x39 then some ((c - 0x30).toNat + 52)
  else if c == 0x2d then some 62
  else if c == 0x5f then some 63
  else none

/-- Splits a list into chunks of four. -/
def chunks4 {α} : List α → List (List α)
  | a :: b :: c :: d :: rest => [a, b, c, d] :: chunks4 rest
  | [] => []
  | xs => [xs]

/-- `unb64`: canonical, unpadded base64url; any other spelling is refused. -/
def unb64 (s : String) : Option ByteArray := do
  let bytes := s.toUTF8.toList
  if bytes.length % 4 == 1 then none
  let mut out := ByteArray.empty
  for chunk in chunks4 bytes do
    let mut n := 0
    let mut i := 0
    for c in chunk do
      let v ← b64Val c
      n := n + v * 2 ^ (18 - 6 * i)
      i := i + 1
    let keep := chunk.length - 1
    let low := 24 - 8 * keep
    if low > 0 && n % 2 ^ low != 0 then none
    for k in [0:keep] do
      out := out.push ((n / 2 ^ (16 - 8 * k)) % 256).toUInt8
  return out

def b64Char (n : Nat) : Char :=
  if n < 26 then Char.ofNat (65 + n) else if n < 52 then Char.ofNat (97 + n - 26)
  else if n < 62 then Char.ofNat (48 + n - 52) else if n == 62 then '-' else '_'

/-- Canonical unpadded base64url. -/
def b64url (b : ByteArray) : String :=
  let rec go : List UInt8 → List Char
    | x :: y :: z :: rest =>
      let n := x.toNat * 65536 + y.toNat * 256 + z.toNat
      b64Char (n / 262144) :: b64Char (n / 4096 % 64) :: b64Char (n / 64 % 64) :: b64Char (n % 64) :: go rest
    | [x, y] =>
      let n := x.toNat * 65536 + y.toNat * 256
      [b64Char (n / 262144), b64Char (n / 4096 % 64), b64Char (n / 64 % 64)]
    | [x] =>
      let n := x.toNat * 65536
      [b64Char (n / 262144), b64Char (n / 4096 % 64)]
    | [] => []
  String.ofList (go b.toList)

/-- Lower-case hex. -/
def hex (b : ByteArray) : String :=
  String.ofList (b.toList.flatMap fun x => [hexDigit (x.toNat / 16), hexDigit (x.toNat % 16)])

def isHexLower (c : Char) : Bool := c.isDigit || ('a' ≤ c && c ≤ 'f')

def hexNib (c : Char) : Nat := if c.isDigit then c.toNat - 48 else c.toNat - 87

/-- `unhex32`: 64 lower-case hex digits. -/
def unhex32 (s : String) : Option ByteArray :=
  let cs := s.toList
  if cs.length != 64 || !cs.all isHexLower then none
  else
    let rec go : List Char → List UInt8
      | a :: b :: rest => (hexNib a * 16 + hexNib b).toUInt8 :: go rest
      | _ => []
    some ⟨(go cs).toArray⟩

/-- `b64_chars`. -/
def b64Chars (s : String) : Bool := s.toList.all fun c => c.isAlphanum && c.toNat < 128 || c == '-' || c == '_'

/-- `key_ok`: canonical base64url of 32 bytes. -/
def keyOk (v : JVal) : Bool :=
  match v.asStr? with
  | some k => blen k == 43 && b64Chars k && (unb64 k).any (·.size == 32)
  | none => false

/-- `sig_ok`: canonical base64url of 64 bytes. -/
def sigOk (v : JVal) : Bool :=
  match v.asStr? with
  | some k => blen k == 86 && b64Chars k && (unb64 k).any (·.size == 64)
  | none => false

/-- `same_key`: equal decoded bytes, 32 of them. -/
def sameKey (a b : String) : Bool :=
  match unb64 a, unb64 b with
  | some x, some y => x.size == 32 && x == y
  | _, _ => false

/-- `canonical_key`. -/
def canonicalKey (k : String) : String :=
  match unb64 k with
  | some b => b64url b
  | none => k

/-- `hex64`. -/
def hex64 (v : JVal) : Bool :=
  match v.asStr? with
  | some s => s.toList.length == 64 && s.toList.all isHexLower
  | none => false

/-- `is_uuid`: a lower-case UUID. -/
def isUuid (s : String) : Bool :=
  let cs := s.toList
  blen s == 36 && cs.length == 36 &&
    (List.range 36).all fun i =>
      let c := cs.getD i ' '
      if i == 8 || i == 13 || i == 18 || i == 23 then c == '-' else isHexLower c

-- ---------------------------------------------------------------- time (time.rs)

def digitsVal (cs : List Char) : Option Nat :=
  if cs.isEmpty || !cs.all Char.isDigit then none
  else some (cs.foldl (fun a c => a * 10 + (c.toNat - 48)) 0)

/-- `parse_rfc3339_ns`: strict `YYYY-MM-DDTHH:MM:SS[.f{1,9}]Z`, years 1970 to
9999, a real Gregorian date. Nanoseconds since 1970. -/
def parseRfc3339Ns (s : String) : Option Nat := do
  let b := s.toUTF8.toList
  let at_ (i : Nat) : UInt8 := b.getD i 0
  let n := b.length
  if n < 20 || at_ 4 != 0x2d || at_ 7 != 0x2d || at_ 10 != 0x54 || at_ 13 != 0x3a || at_ 16 != 0x3a ||
      at_ (n - 1) != 0x5a then none
  let frac : List UInt8 ←
    if n == 20 then some []
    else if 22 ≤ n && n ≤ 30 && at_ 19 == 0x2e &&
        ((b.drop 20).take (n - 21)).all (fun c => 0x30 ≤ c && c ≤ 0x39) then
      some ((b.drop 20).take (n - 21))
    else none
  let num (i j : Nat) : Option Nat :=
    let part := (b.drop i).take (j - i)
    if part.length != j - i || !part.all (fun c => 0x30 ≤ c && c ≤ 0x39) then none
    else some (part.foldl (fun a c => a * 10 + (c - 0x30).toNat) 0)
  let y ← num 0 4
  let m ← num 5 7
  let d ← num 8 10
  if y < 1970 then none
  let h ← num 11 13
  let mi ← num 14 16
  let se ← num 17 19
  let leap := (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
  let daysIn := [31, if leap then 29 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
  if m < 1 || m > 12 || d < 1 || d > daysIn.getD (m - 1) 0 || h > 23 || mi > 59 || se > 59 then none
  -- days from civil (all values are at least 1969 here, so natural numbers do)
  let y' := if m ≤ 2 then y - 1 else y
  let era := y' / 400
  let yoe := y' - era * 400
  let mp := (m + 9) % 12
  let doy := (153 * mp + 2) / 5 + d - 1
  let doe := yoe * 365 + yoe / 4 - yoe / 100 + doy
  let days := era * 146097 + doe - 719468
  let secs := days * 86400 + h * 3600 + mi * 60 + se
  let ns := (frac.zip (List.range frac.length)).foldl
    (fun a (c, i) => a + (c - 0x30).toNat * 10 ^ (8 - i)) 0
  return secs * 1000000000 + ns

/-- `parse_rfc3339`: milliseconds. -/
def parseRfc3339 (s : String) : Option Nat := (parseRfc3339Ns s).map (· / 1000000)

/-- `time_of`: a strict time of a JSON value, in ms. -/
def timeOf (v : JVal) : Option Nat := v.asStr? >>= parseRfc3339

/-- `civil_from_days`, for days since 1970 (non-negative). -/
def civilFromDays (days : Nat) : Nat × Nat × Nat :=
  let z := days + 719468
  let era := z / 146097
  let doe := z % 146097
  let yoe := (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
  let doy := doe - (365 * yoe + yoe / 4 - yoe / 100)
  let mp := (5 * doy + 2) / 153
  let d := doy - (153 * mp + 2) / 5 + 1
  let m := if mp < 10 then mp + 3 else mp - 9
  let y := yoe + era * 400 + (if m ≤ 2 then 1 else 0)
  (y, m, d)

def pad (w : Nat) (n : Nat) : String :=
  let s := toString n
  String.ofList (List.replicate (w - s.length) '0') ++ s

/-- `rfc3339`: whole seconds. -/
def rfc3339 (ms : Nat) : String :=
  let secs := ms / 1000
  let days := secs / 86400
  let rem := secs % 86400
  let (y, m, d) := civilFromDays days
  s!"{pad 4 y}-{pad 2 m}-{pad 2 d}T{pad 2 (rem / 3600)}:{pad 2 (rem % 3600 / 60)}:{pad 2 (rem % 60)}Z"

/-- `rfc3339_ms`: with milliseconds when it has any. -/
def rfc3339Ms (ms : Nat) : String :=
  let base := rfc3339 ms
  if ms % 1000 == 0 then base
  else String.ofList (base.toList.take (base.length - 1)) ++ "." ++ pad 3 (ms % 1000) ++ "Z"

-- ---------------------------------------------------------------- scopes and names

/-- `split_once(c)`. -/
def splitOnce (s : String) (c : Char) : Option (String × String) :=
  let cs := s.toList
  match cs.idxOf? c with
  | some i => some (String.ofList (cs.take i), String.ofList (cs.drop (i + 1)))
  | none => none

def isAsciiLower (c : Char) : Bool := 'a' ≤ c && c ≤ 'z'
def isAsciiDigit (c : Char) : Bool := '0' ≤ c && c ≤ '9'
def isAsciiAlnum (c : Char) : Bool := isAsciiLower c || isAsciiDigit c || ('A' ≤ c && c ≤ 'Z')

/-- The uses a lease may name (`brain::USES`). -/
def USES : List String := ["explain", "serve", "propose", "plan", "chat"]

/-- `system_id_ok`: reverse DNS, lower case, at most 128 bytes, so
`device:<id>` is a scope (rule 9.2). The check that every character is a
lower-case letter, a digit, `-` or `.` follows from the parts' checks; it is
stated as well so that proofs read it directly. -/
def systemIdOk (s : String) : Bool :=
  let parts := s.splitOn "."
  let first := parts.headD ""
  let rest := parts.drop 1
  blen s ≤ 128 && !first.isEmpty && first.toList.all (fun c => isAsciiLower c || isAsciiDigit c) &&
    !rest.isEmpty && rest.all (fun p => !p.isEmpty && p.toList.all (fun c => isAsciiLower c || isAsciiDigit c || c == '-')) &&
    s.toList.all (fun c => isAsciiLower c || isAsciiDigit c || c == '-' || c == '.')

/-- `scope_valid`: the one grammar of the switch. -/
def scopeValid (scope : String) : Bool :=
  if scope == "all" then true else
  match splitOnce scope ':' with
  | none => false
  | some (kind, name) =>
    let ok (s : String) (max : Nat) (extra : List Char) : Bool :=
      !s.isEmpty && blen s ≤ max && s.toList.all (fun c => isAsciiAlnum c || extra.contains c)
    if kind == "device" then ok name 128 ['.', '_', ':', '-']
    else if kind == "owner" then ok name 128 ['.', '_', '@', '-']
    else if kind == "fleet" || kind == "maker" then ok name 64 ['.', '_', '-']
    else if kind == "profile" then
      blen name ≥ 2 && blen name ≤ 41 && (name.toList.head?.any isAsciiLower) &&
        name.toList.all (fun c => isAsciiLower c || isAsciiDigit c || c == '-')
    else if kind == "use" then USES.contains name
    else if kind == "model" then
      match splitOnce name '@' with
      | some (id, v) => ok id 128 ['.', '_', '/', '-'] && ok v 64 ['.', '_', '-']
      | none => ok name 128 ['.', '_', '/', '-']
    else false

/-- `broad`: every scope but `device:` and `owner:`. -/
def broad (scope : String) : Bool := !(scope.startsWith "device:" || scope.startsWith "owner:")

/-- `scope_within`: equal, under `all`, or `model:<id>@<v>` under `model:<id>`. -/
def scopeWithin (inner outer : String) : Bool :=
  outer == "all" || inner == outer ||
    (outer.startsWith "model:" && !outer.contains '@' && inner.startsWith (outer ++ "@"))

end HeartProofs.Switch
