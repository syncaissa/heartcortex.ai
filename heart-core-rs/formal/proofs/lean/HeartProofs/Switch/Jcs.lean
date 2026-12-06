-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Json
/-!
# RFC 8785 (JCS)

The canonical text of a JSON value, as `heart-core/src/jcs.rs` writes it:
numbers as IEEE doubles in ECMAScript's `Number.prototype.toString` form,
object keys sorted by their UTF-16 code units, strings escaping only `"`,
`\` and control characters.

Doubles are computed exactly with natural numbers: the nearest double of a
decimal (round half to even, subnormals included), and the shortest digits
that read back as the same double.
-/
namespace HeartProofs.Switch
namespace Jcs

/-- `(a, b)` scaled by `2^-e`: the rational `a / (b * 2^e)`. -/
def scale2 (a b : Nat) (e : Int) : Nat × Nat :=
  if e ≥ 0 then (a, b * 2 ^ e.toNat) else (a * 2 ^ (-e).toNat, b)

/-- Rounds `a / b` to the nearest natural number, ties to even. -/
def roundEven (a b : Nat) : Nat :=
  let q := a / b
  let r := a % b
  if 2 * r > b || (2 * r == b && q % 2 == 1) then q + 1 else q

/-- The nearest double to the positive rational `a / b` (`a > 0`, `b > 0`),
as `(m, e)` with value `m * 2^e`: `2^52 ≤ m < 2^53`, or `e = -1074` for a
subnormal. `none` when it rounds to infinity. -/
def toDouble (a b : Nat) : Option (Nat × Int) :=
  if a == 0 then some (0, -1074) else
  let e0 : Int := (Nat.log2 a : Int) - (Nat.log2 b : Int) - 52
  let q (e : Int) := let (x, y) := scale2 a b e; x / y
  let e1 := if q e0 ≥ 2 ^ 53 then e0 + 1 else if q e0 < 2 ^ 52 then e0 - 1 else e0
  let e2 := if q e1 ≥ 2 ^ 53 then e1 + 1 else if q e1 < 2 ^ 52 then e1 - 1 else e1
  let e3 := if e2 < -1074 then -1074 else e2
  let (x, y) := scale2 a b e3
  let m := roundEven x y
  let (m, e) := if m == 2 ^ 53 then (2 ^ 52, e3 + 1) else (m, e3)
  if e > 971 then none else some (m, e)

/-- The rational `s * 10^t`. -/
def pow10 (s : Nat) (t : Int) : Nat × Nat :=
  if t ≥ 0 then (s * 10 ^ t.toNat, 1) else (s, 10 ^ (-t).toNat)

/-- The number of decimal digits of `n` (`0` has none). -/
def ndigits (n : Nat) : Nat := if n == 0 then 0 else (toString n).length

/-- `n` such that `10^(n-1) ≤ a/b < 10^n`. -/
def decExp (a b : Nat) : Int :=
  let n0 : Int := (ndigits a : Int) - (ndigits b : Int)
  -- a/b < 10^n  ⇔  a * 10^-n < b
  let lt (n : Int) : Bool := let (x, y) := pow10 a (-n); x < y * b
  let n1 := if lt (n0 - 1) then n0 - 1 else n0
  if lt n1 then n1 else n1 + 1

/-- The shortest digits `s` and exponent `n` of the double `m * 2^e`
(`m > 0`): `s` read as `0.s × 10^n` rounds back to the same double, the
digits closest to it (ties even). -/
def shortest (m : Nat) (e : Int) : Nat × Int :=
  let (a, b) := scale2 m 1 (-e)
  let n := decExp a b
  let try1 (p : Nat) : Option (Nat × Int) :=
    let (x, y) := pow10 a ((p : Int) - n)
    let s := roundEven x (y * b)
    let (s, n') := if s == 10 ^ p then (10 ^ (p - 1), n + 1) else (s, n)
    let (u, v) := pow10 s (n' - p)
    if toDouble u v == some (m, e) then some (s, n') else none
  let found := (List.range 17).findSome? (fun i => try1 (i + 1))
  found.getD (roundEven a b, ndigits (roundEven a b))

/-- Drops trailing zeros of a digit list. -/
def dropZeros (ds : List Char) : List Char := (ds.reverse.dropWhile (· == '0')).reverse

/-- ECMAScript `Number::toString` of the positive double `m * 2^e`. -/
def es6 (m : Nat) (e : Int) : String :=
  let (s, n) := shortest m e
  let digits := dropZeros (toString s).toList
  let k : Int := digits.length
  let zeros (c : Int) : List Char := List.replicate c.toNat '0'
  let body : List Char :=
    if k ≤ n && n ≤ 21 then digits ++ zeros (n - k)
    else if 0 < n && n ≤ 21 then digits.take n.toNat ++ ['.'] ++ digits.drop n.toNat
    else if -6 < n && n ≤ 0 then ['0', '.'] ++ zeros (-n) ++ digits
    else
      let ex := n - 1
      let es := if ex ≥ 0 then "+" ++ toString ex else toString ex
      let mant := if k == 1 then digits else digits.take 1 ++ ['.'] ++ digits.drop 1
      mant ++ ['e'] ++ es.toList
  String.ofList body

/-- The double nearest a JSON number, `(neg, m, e)`, or `none` when it is
out of range. -/
def numDouble (n : JNum) : Option (Bool × Nat × Int) :=
  if n.mant == 0 then some (n.neg, 0, 0) else
  let d : Int := ndigits n.mant
  if n.exp + d > 310 then none
  else if n.exp + d < -330 then some (n.neg, 0, 0)
  else
    let (a, b) := pow10 n.mant n.exp
    (toDouble a b).map (fun (m, e) => (n.neg, m, e))

/-- True if the number reads as a finite double (serde_json refuses
others). -/
def finite (n : JNum) : Bool := (numDouble n).isSome

/-- The JCS text of a number: through its double, as `jcs.rs` does. -/
def number (n : JNum) : String :=
  if n.isInteger && n.mant < 2 ^ 53 then (if n.neg && n.mant != 0 then "-" else "") ++ toString n.mant
  else match numDouble n with
    | some (neg, m, e) => if m == 0 then "0" else (if neg then "-" else "") ++ es6 m e
    | none => "0"

/-- The UTF-16 code units of a string. -/
def utf16 (s : String) : List Nat :=
  s.toList.flatMap fun c =>
    let u := c.toNat
    if u < 0x10000 then [u] else [0xD800 + (u - 0x10000) / 1024, 0xDC00 + (u - 0x10000) % 1024]

def lexLt : List Nat → List Nat → Bool
  | [], [] => false
  | [], _ :: _ => true
  | _ :: _, [] => false
  | a :: as, b :: bs => if a < b then true else if b < a then false else lexLt as bs

def escape (s : String) : String :=
  let out : List Char := s.toList.flatMap fun c =>
    if c == '"' then ['\\', '"'] else if c == '\\' then ['\\', '\\']
    else if c.toNat == 8 then ['\\', 'b'] else if c.toNat == 12 then ['\\', 'f']
    else if c == '\n' then ['\\', 'n'] else if c == '\r' then ['\\', 'r'] else if c == '\t' then ['\\', 't']
    else if c.toNat < 0x20 then ['\\', 'u', '0', '0', hexDigit (c.toNat / 16), hexDigit (c.toNat % 16)]
    else [c]
  "\"" ++ String.ofList out ++ "\""

mutual
def write : JVal → String
  | .null => "null"
  | .bool b => if b then "true" else "false"
  | .num n => number n
  | .str s => escape s
  | .arr xs => "[" ++ writeL xs ++ "]"
  | .obj kvs => "{" ++ writeO kvs ++ "}"
def writeL : List JVal → String
  | [] => ""
  | [x] => write x
  | x :: xs => write x ++ "," ++ writeL xs
/-- Members, already sorted by UTF-16 code units (see `sortObj`). -/
def writeO : List (String × JVal) → String
  | [] => ""
  | [(k, x)] => escape k ++ ":" ++ write x
  | (k, x) :: xs => escape k ++ ":" ++ write x ++ "," ++ writeO xs
end

mutual
/-- Sorts every object's members by UTF-16 code units. -/
def sortObj : JVal → JVal
  | .arr xs => .arr (sortL xs)
  | .obj kvs => .obj ((sortO kvs).mergeSort (fun a b => !(lexLt (utf16 b.1) (utf16 a.1))))
  | v => v
def sortL : List JVal → List JVal
  | [] => []
  | x :: xs => sortObj x :: sortL xs
def sortO : List (String × JVal) → List (String × JVal)
  | [] => []
  | (k, x) :: xs => (k, sortObj x) :: sortO xs
end

mutual
/-- True if every number is a finite double. -/
def allFinite : JVal → Bool
  | .num n => finite n
  | .arr xs => allFiniteL xs
  | .obj kvs => allFiniteO kvs
  | _ => true
def allFiniteL : List JVal → Bool
  | [] => true
  | x :: xs => allFinite x && allFiniteL xs
def allFiniteO : List (String × JVal) → Bool
  | [] => true
  | (_, x) :: xs => allFinite x && allFiniteO xs
end

end Jcs

/-- The RFC 8785 text of a value. -/
def jcs (v : JVal) : String := Jcs.write (Jcs.sortObj v)

/-- The RFC 8785 bytes of a value. -/
def jcsBytes (v : JVal) : ByteArray := (jcs v).toUTF8

end HeartProofs.Switch
