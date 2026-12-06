-- SPDX-License-Identifier: Apache-2.0
/-!
# JSON values with exact numbers

The judge reads messages as JSON values, as the Rust Core reads
`serde_json::Value`. Numbers are kept exact (sign, digits, base-10
exponent), so `0.5` and `2^53` stay what the text says. `JNum.isInteger`
follows serde_json: an integer token that fits `u64` or `i64` is an integer,
everything else (fractions, exponents, `-0`, huge integers) is a double.

Objects are kept sorted by key with one entry per key, like serde_json's
`BTreeMap`: equality of values does not depend on member order.
-/
namespace HeartProofs.Switch

/-- An exact JSON number: `(-1)^neg * mant * 10^exp`. `int` is true when the
token had neither fraction nor exponent. -/
structure JNum where
  neg  : Bool
  mant : Nat
  exp  : Int
  int  : Bool
  deriving BEq, Inhabited, Repr

namespace JNum

/-- serde_json keeps an integer token as `u64` or `i64`; anything else is a
double (`-0` included). -/
def isInteger (n : JNum) : Bool :=
  n.int && n.exp == 0 && (if n.neg then 0 < n.mant && n.mant ≤ 2^63 else n.mant < 2^64)

/-- serde_json's `as_u64`. -/
def asU64? (n : JNum) : Option Nat :=
  if n.isInteger && !n.neg then some n.mant else none

/-- Removes trailing zero digits (for comparing values). -/
def strip (m : Nat) (e : Int) : Nat × Int :=
  if h : 0 < m ∧ m % 10 = 0 then strip (m / 10) (e + 1) else (m, e)
termination_by m
decreasing_by omega

/-- Value equality as serde_json's `Number` has it: integers with integers,
doubles with doubles. -/
def eqv (a b : JNum) : Bool :=
  a.isInteger == b.isInteger &&
    ((a.mant == 0 && b.mant == 0) || (a.neg == b.neg && strip a.mant a.exp == strip b.mant b.exp))

/-- An integer number. -/
def ofNat (n : Nat) : JNum := { neg := false, mant := n, exp := 0, int := true }

end JNum

/-- A JSON value. -/
inductive JVal where
  | null
  | bool (b : Bool)
  | num (n : JNum)
  | str (s : String)
  | arr (xs : List JVal)
  | obj (kvs : List (String × JVal))
  deriving Inhabited, Repr

namespace JVal

mutual
/-- Deep equality (objects are sorted, so member order never matters). -/
def beq : JVal → JVal → Bool
  | .null, .null => true
  | .bool a, .bool b => a == b
  | .num a, .num b => a.eqv b
  | .str a, .str b => a == b
  | .arr a, .arr b => beqL a b
  | .obj a, .obj b => beqO a b
  | _, _ => false
def beqL : List JVal → List JVal → Bool
  | [], [] => true
  | x :: xs, y :: ys => beq x y && beqL xs ys
  | _, _ => false
def beqO : List (String × JVal) → List (String × JVal) → Bool
  | [], [] => true
  | (k, x) :: xs, (k', y) :: ys => k == k' && beq x y && beqO xs ys
  | _, _ => false
end

instance : BEq JVal := ⟨beq⟩

/-- `v.get(k)`: the member `k` of an object. -/
def field? : JVal → String → Option JVal
  | .obj kvs, k => (kvs.find? (·.1 == k)).map (·.2)
  | _, _ => none

/-- `v[k]`: the member, or `null`. -/
def get (v : JVal) (k : String) : JVal := (v.field? k).getD .null

/-- True if the object has the member `k`. -/
def has (v : JVal) (k : String) : Bool := (v.field? k).isSome

def asStr? : JVal → Option String
  | .str s => some s
  | _ => none

def asArr? : JVal → Option (List JVal)
  | .arr xs => some xs
  | _ => none

def asObj? : JVal → Option (List (String × JVal))
  | .obj kvs => some kvs
  | _ => none

def asU64? : JVal → Option Nat
  | .num n => n.asU64?
  | _ => none

def asBool? : JVal → Option Bool
  | .bool b => some b
  | _ => none

def isObj (v : JVal) : Bool := v.asObj?.isSome
def isArr (v : JVal) : Bool := v.asArr?.isSome
def isStr (v : JVal) : Bool := v.asStr?.isSome
def isBool (v : JVal) : Bool := v.asBool?.isSome
def isNull : JVal → Bool
  | .null => true
  | _ => false

/-- `v == true`. -/
def isTrue (v : JVal) : Bool := v.asBool? == some true

/-- `v == "s"`. -/
def isText (v : JVal) (s : String) : Bool := v.asStr? == some s

/-- `v.as_str().unwrap_or("")`. -/
def text (v : JVal) : String := v.asStr?.getD ""

/-- The elements of an array, none otherwise (`into_iter().flatten()`). -/
def items (v : JVal) : List JVal := v.asArr?.getD []

/-- The strings among the elements of an array. -/
def strings (v : JVal) : List String := v.items.filterMap asStr?

/-- `v["a"]["b"]...`. -/
def path (v : JVal) : List String → JVal
  | [] => v
  | k :: ks => (v.get k).path ks

def ofNat (n : Nat) : JVal := .num (JNum.ofNat n)

end JVal

/-- Inserts into a sorted object, replacing an equal key. -/
def objInsert (kvs : List (String × JVal)) (k : String) (v : JVal) : List (String × JVal) :=
  match kvs with
  | [] => [(k, v)]
  | (k', v') :: rest =>
    if k == k' then (k, v) :: rest
    else if decide (k < k') then (k, v) :: (k', v') :: rest
    else (k', v') :: objInsert rest k v

/-- An object from members in any order; a later member replaces an
earlier one with the same key. -/
def mkObj (kvs : List (String × JVal)) : JVal :=
  .obj (kvs.foldl (fun acc (k, v) => objInsert acc k v) [])

/-- Sets a member of an object (`v[k] = x`); a value that is not an object
becomes one. -/
def JVal.set (v : JVal) (k : String) (x : JVal) : JVal :=
  match v with
  | .obj kvs => .obj (objInsert kvs k x)
  | _ => .obj [(k, x)]

-- ---------------------------------------------------------------- parsing

namespace Parse

def isWs (c : UInt8) : Bool := c == 0x20 || c == 0x09 || c == 0x0a || c == 0x0d
def isDigit (c : UInt8) : Bool := 0x30 ≤ c && c ≤ 0x39

def skipWs (b : ByteArray) : Nat → Nat → Nat
  | 0, i => i
  | f + 1, i => if i < b.size && isWs b[i]! then skipWs b f (i + 1) else i

def hexVal (c : UInt8) : Option Nat :=
  if 0x30 ≤ c && c ≤ 0x39 then some (c - 0x30).toNat
  else if 0x61 ≤ c && c ≤ 0x66 then some ((c - 0x61).toNat + 10)
  else if 0x41 ≤ c && c ≤ 0x46 then some ((c - 0x41).toNat + 10)
  else none

def hex4 (b : ByteArray) (i : Nat) : Option Nat := do
  if i + 4 > b.size then none
  let a ← hexVal b[i]!
  let c ← hexVal b[i+1]!
  let d ← hexVal b[i+2]!
  let e ← hexVal b[i+3]!
  return ((a * 16 + c) * 16 + d) * 16 + e

/-- The UTF-8 bytes of a code point. -/
def utf8 (cp : Nat) : List UInt8 :=
  if cp < 0x80 then [cp.toUInt8]
  else if cp < 0x800 then [(0xC0 + cp / 64).toUInt8, (0x80 + cp % 64).toUInt8]
  else if cp < 0x10000 then
    [(0xE0 + cp / 4096).toUInt8, (0x80 + (cp / 64) % 64).toUInt8, (0x80 + cp % 64).toUInt8]
  else
    [(0xF0 + cp / 262144).toUInt8, (0x80 + (cp / 4096) % 64).toUInt8,
     (0x80 + (cp / 64) % 64).toUInt8, (0x80 + cp % 64).toUInt8]

/-- The body of a string from `i` (after the opening quote): the decoded
bytes and the position after the closing quote. -/
def strBody (b : ByteArray) : Nat → Nat → ByteArray → Except String (ByteArray × Nat)
  | 0, _, _ => .error "string too long"
  | f + 1, i, acc =>
    if i ≥ b.size then .error "unterminated string" else
    let c := b[i]!
    if c == 0x22 then .ok (acc, i + 1)
    else if c < 0x20 then .error "control character in string"
    else if c == 0x5c then
      if i + 1 ≥ b.size then .error "bad escape" else
      let e := b[i+1]!
      let simple : Option UInt8 :=
        if e == 0x22 then some 0x22 else if e == 0x5c then some 0x5c else if e == 0x2f then some 0x2f
        else if e == 0x62 then some 0x08 else if e == 0x66 then some 0x0c else if e == 0x6e then some 0x0a
        else if e == 0x72 then some 0x0d else if e == 0x74 then some 0x09 else none
      match simple with
      | some x => strBody b f (i + 2) (acc.push x)
      | none =>
        if e != 0x75 then .error "bad escape" else
        match hex4 b (i + 2) with
        | none => .error "bad \\u escape"
        | some u =>
          if 0xD800 ≤ u && u ≤ 0xDBFF then
            if i + 7 < b.size && b[i+6]! == 0x5c && b[i+7]! == 0x75 then
              match hex4 b (i + 8) with
              | some lo =>
                if 0xDC00 ≤ lo && lo ≤ 0xDFFF then
                  let cp := 0x10000 + (u - 0xD800) * 0x400 + (lo - 0xDC00)
                  strBody b f (i + 12) ((utf8 cp).foldl ByteArray.push acc)
                else .error "lone surrogate"
              | none => .error "bad \\u escape"
            else .error "lone surrogate"
          else if 0xDC00 ≤ u && u ≤ 0xDFFF then .error "lone surrogate"
          else strBody b f (i + 6) ((utf8 u).foldl ByteArray.push acc)
    else strBody b f (i + 1) (acc.push c)

def str (b : ByteArray) (i : Nat) : Except String (String × Nat) := do
  let (bytes, j) ← strBody b (b.size + 1) i ByteArray.empty
  match String.fromUTF8? bytes with
  | some s => return (s, j)
  | none => throw "invalid UTF-8"

/-- Digits from `i`: their value, how many, and the position after. -/
def digits (b : ByteArray) : Nat → Nat → Nat → Nat → Nat × Nat × Nat
  | 0, i, v, n => (v, n, i)
  | f + 1, i, v, n =>
    if i < b.size && isDigit b[i]! then digits b f (i + 1) (v * 10 + (b[i]! - 0x30).toNat) (n + 1)
    else (v, n, i)

def number (b : ByteArray) (i : Nat) : Except String (JNum × Nat) := do
  let fuel := b.size + 1
  let neg := i < b.size && b[i]! == 0x2d
  let i := if neg then i + 1 else i
  if !(i < b.size && isDigit b[i]!) then throw "bad number"
  let (iv, n, j) := digits b fuel i 0 0
  if n > 1 && b[i]! == 0x30 then throw "leading zero"
  let mut mant := iv
  let mut exp : Int := 0
  let mut j := j
  let mut int := true
  if j < b.size && b[j]! == 0x2e then
    let (fv, fn_, k) := digits b fuel (j + 1) 0 0
    if fn_ == 0 then throw "bad fraction"
    mant := mant * 10 ^ fn_ + fv
    exp := exp - fn_
    j := k
    int := false
  if j < b.size && (b[j]! == 0x65 || b[j]! == 0x45) then
    let mut k := j + 1
    let mut eneg := false
    if k < b.size && (b[k]! == 0x2b || b[k]! == 0x2d) then
      eneg := b[k]! == 0x2d
      k := k + 1
    let (ev, en, k2) := digits b fuel k 0 0
    if en == 0 then throw "bad exponent"
    exp := exp + (if eneg then -(ev : Int) else (ev : Int))
    j := k2
    int := false
  return ({ neg, mant, exp, int }, j)

/-- Sorted object from parsed members; `strict` refuses a key twice. -/
def object (strict : Bool) (kvs : List (String × JVal)) : Except String JVal :=
  if strict then
    let keys := (kvs.map (·.1)).mergeSort (fun a b => !(decide (b < a)))
    let dup := (keys.zip (keys.drop 1)).any (fun (a, b) => a == b)
    if dup then .error "duplicate key" else .ok (mkObj kvs)
  else .ok (mkObj kvs)

mutual
def value (strict : Bool) (b : ByteArray) : Nat → Nat → Except String (JVal × Nat)
  | 0, _ => .error "too deep"
  | f + 1, i =>
    let i := skipWs b (b.size + 1) i
    if i ≥ b.size then .error "unexpected end" else
    let c := b[i]!
    if c == 0x7b then objMembers strict b f (skipWs b (b.size + 1) (i + 1)) [] true
    else if c == 0x5b then arrItems strict b f (skipWs b (b.size + 1) (i + 1)) [] true
    else if c == 0x22 then (str b (i + 1)).map (fun (s, j) => (.str s, j))
    else if c == 0x74 then
      if i + 4 ≤ b.size && b[i+1]! == 0x72 && b[i+2]! == 0x75 && b[i+3]! == 0x65 then .ok (.bool true, i + 4)
      else .error "bad literal"
    else if c == 0x66 then
      if i + 5 ≤ b.size && b[i+1]! == 0x61 && b[i+2]! == 0x6c && b[i+3]! == 0x73 && b[i+4]! == 0x65 then
        .ok (.bool false, i + 5)
      else .error "bad literal"
    else if c == 0x6e then
      if i + 4 ≤ b.size && b[i+1]! == 0x75 && b[i+2]! == 0x6c && b[i+3]! == 0x6c then .ok (.null, i + 4)
      else .error "bad literal"
    else if c == 0x2d || isDigit c then (number b i).map (fun (n, j) => (.num n, j))
    else .error "unexpected character"
/-- Array items from `i`; `first`: no item read yet. -/
def arrItems (strict : Bool) (b : ByteArray) : Nat → Nat → List JVal → Bool → Except String (JVal × Nat)
  | 0, _, _, _ => .error "too deep"
  | f + 1, i, acc, first =>
    if i < b.size && b[i]! == 0x5d && first then .ok (.arr acc.reverse, i + 1) else
    match value strict b f i with
    | .error e => .error e
    | .ok (x, j) =>
      let j := skipWs b (b.size + 1) j
      if j < b.size && b[j]! == 0x2c then arrItems strict b f (skipWs b (b.size + 1) (j + 1)) (x :: acc) false
      else if j < b.size && b[j]! == 0x5d then .ok (.arr (x :: acc).reverse, j + 1)
      else .error "bad array"
/-- Object members from `i`. -/
def objMembers (strict : Bool) (b : ByteArray) : Nat → Nat → List (String × JVal) → Bool →
    Except String (JVal × Nat)
  | 0, _, _, _ => .error "too deep"
  | f + 1, i, acc, first =>
    if i < b.size && b[i]! == 0x7d && first then (object strict acc.reverse).map (·, i + 1) else
    if !(i < b.size && b[i]! == 0x22) then .error "bad key" else
    match str b (i + 1) with
    | .error e => .error e
    | .ok (k, j) =>
      let j := skipWs b (b.size + 1) j
      if !(j < b.size && b[j]! == 0x3a) then .error "missing colon" else
      match value strict b f (j + 1) with
      | .error e => .error e
      | .ok (x, j) =>
        let j := skipWs b (b.size + 1) j
        if j < b.size && b[j]! == 0x2c then
          objMembers strict b f (skipWs b (b.size + 1) (j + 1)) ((k, x) :: acc) false
        else if j < b.size && b[j]! == 0x7d then (object strict ((k, x) :: acc).reverse).map (·, j + 1)
        else .error "bad object"
end

end Parse

/-- Parses a whole JSON text. `strict` refuses a key twice in an object;
otherwise the later member wins, as serde_json's map keeps it. -/
def parseJson (bytes : ByteArray) (strict : Bool := true) : Except String JVal := do
  let (v, i) ← Parse.value strict bytes (bytes.size + 2) 0
  let i := Parse.skipWs bytes (bytes.size + 1) i
  if i != bytes.size then throw "trailing characters"
  return v

-- ---------------------------------------------------------------- writing (not canonical)

def hexDigit (n : Nat) : Char := if n < 10 then Char.ofNat (48 + n) else Char.ofNat (87 + n)

def JNum.render (n : JNum) : String :=
  let s := toString n.mant
  let body := if n.exp == 0 then s else s ++ "e" ++ toString n.exp
  (if n.neg then "-" else "") ++ body

def quoteStr (s : String) : String :=
  let esc : List Char := s.toList.flatMap fun c =>
    if c == '"' then ['\\', '"'] else if c == '\\' then ['\\', '\\']
    else if c == '\n' then ['\\', 'n'] else if c == '\r' then ['\\', 'r'] else if c == '\t' then ['\\', 't']
    else if c.toNat < 0x20 then ['\\', 'u', '0', '0', hexDigit (c.toNat / 16), hexDigit (c.toNat % 16)]
    else [c]
  "\"" ++ String.ofList esc ++ "\""

mutual
/-- A readable JSON text (for reports). -/
def JVal.render : JVal → String
  | .null => "null"
  | .bool b => if b then "true" else "false"
  | .num n => n.render
  | .str s => quoteStr s
  | .arr xs => "[" ++ JVal.renderL xs ++ "]"
  | .obj kvs => "{" ++ JVal.renderO kvs ++ "}"
def JVal.renderL : List JVal → String
  | [] => ""
  | [x] => x.render
  | x :: xs => x.render ++ "," ++ JVal.renderL xs
def JVal.renderO : List (String × JVal) → String
  | [] => ""
  | [(k, x)] => quoteStr k ++ ":" ++ x.render
  | (k, x) :: xs => quoteStr k ++ ":" ++ x.render ++ "," ++ JVal.renderO xs
end

end HeartProofs.Switch
