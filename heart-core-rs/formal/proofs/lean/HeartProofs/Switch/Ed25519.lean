-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Sha
/-!
# Ed25519 verification, strict, as the Core does it

The Core verifies with `ed25519-dalek` 2: `VerifyingKey::from_bytes`, a
refusal of weak (small-order) keys, then `verify_strict`. That is:

* the key decompresses (its `y` is read modulo `p`, as dalek reads it);
* the key and `R` are not of small order;
* `S < L`;
* `R` is recomputed as `[S]B - [k]A`, `k = SHA-512(R ‖ A ‖ M) mod L`, and its
  compressed bytes must equal the signature's `R` bytes (cofactorless; a
  non-canonical `R` never matches).

Arithmetic is on natural numbers (GMP in compiled code). Points use
extended coordinates and the complete addition law for `a = -1`.
-/
namespace HeartProofs.Switch
namespace Ed25519

def P : Nat := 2 ^ 255 - 19
def L : Nat := 2 ^ 252 + 27742317777372353535851937790883648493

/-- `b^e mod m`. -/
def powMod (b e m : Nat) : Nat :=
  if h : e = 0 then 1 % m
  else
    let r := powMod (b * b % m) (e / 2) m
    if e % 2 = 1 then r * b % m else r
termination_by e
decreasing_by omega

def inv (x : Nat) : Nat := powMod x (P - 2) P
def fsub (a b : Nat) : Nat := (a + P - b % P) % P
def D : Nat := (P - 121665) * inv 121666 % P
def D2 : Nat := 2 * D % P
/-- A square root of -1. -/
def SQRTM1 : Nat := powMod 2 ((P - 1) / 4) P

/-- A point in extended coordinates `(X, Y, Z, T)`, `x = X/Z`, `y = Y/Z`, `xy = T/Z`. -/
structure Pt where
  x : Nat
  y : Nat
  z : Nat
  t : Nat

def zero : Pt := ⟨0, 1, 1, 0⟩

def add (p q : Pt) : Pt :=
  let a := fsub p.y p.x * fsub q.y q.x % P
  let b := (p.y + p.x) * (q.y + q.x) % P
  let c := p.t * D2 % P * q.t % P
  let d := 2 * p.z * q.z % P
  let e := fsub b a
  let f := fsub d c
  let g := (d + c) % P
  let h := (b + a) % P
  ⟨e * f % P, g * h % P, f * g % P, e * h % P⟩

def neg (p : Pt) : Pt := ⟨fsub 0 p.x, p.y, p.z, fsub 0 p.t⟩

/-- Little-endian number of bytes. -/
def leNum (b : ByteArray) : Nat := b.toList.foldr (fun x acc => acc * 256 + x.toNat) 0

def leBytes (n : Nat) (len : Nat) : ByteArray := Id.run do
  let mut out := ByteArray.empty
  for i in [0:len] do
    out := out.push ((n / 2 ^ (8 * i)) % 256).toUInt8
  return out

/-- Decompression as `curve25519-dalek` does it: `y` from the low 255 bits
reduced mod `p`, `x` the non-negative root of `(y²-1)/(dy²+1)`, negated
when the sign bit is set. `none` when there is no root. -/
def decompress (b : ByteArray) : Option Pt :=
  let n := leNum b
  let sign := (n / 2 ^ 255) % 2
  let y := (n % 2 ^ 255) % P
  let yy := y * y % P
  let u := fsub yy 1
  let v := (D * yy + 1) % P
  -- x = u v³ (u v⁷)^((p-5)/8)
  let v3 := v * v % P * v % P
  let v7 := v3 * v3 % P * v % P
  let x := u * v3 % P * powMod (u * v7 % P) ((P - 5) / 8) P % P
  let vxx := v * (x * x % P) % P
  let x? : Option Nat :=
    if vxx == u then some x
    else if vxx == fsub 0 u then some (x * SQRTM1 % P)
    else none
  x?.map fun x =>
    let x := if x % 2 == 1 then fsub 0 x else x   -- the non-negative root
    let x := if sign == 1 then fsub 0 x else x
    ⟨x, y, 1, x * y % P⟩

def compress (p : Pt) : ByteArray :=
  let zi := inv p.z
  let x := p.x * zi % P
  let y := p.y * zi % P
  leBytes (y + (x % 2) * 2 ^ 255) 32

/-- True if `[8]p` is the identity. -/
def smallOrder (p : Pt) : Bool :=
  let q := add (add (add p p) (add p p)) (add (add p p) (add p p))
  q.x % P == 0 && (q.y + P - q.z) % P == 0

/-- The base point: `y = 4/5`, `x` even. -/
def B : Pt := (decompress (leBytes (4 * inv 5 % P) 32)).getD zero

/-- `[s]B + [k]Q`, both scalars below `2^256`. -/
def doubleMul (s : Nat) (k : Nat) (q : Pt) : Pt := Id.run do
  let mut r := zero
  for i in [0:256] do
    r := add r r
    let bit := 255 - i
    if (s / 2 ^ bit) % 2 == 1 then r := add r B
    if (k / 2 ^ bit) % 2 == 1 then r := add r q
  return r

/-- Strict verification of `sig` (64 bytes) by `key` (32 bytes) over `msg`. -/
def verify (key : ByteArray) (msg : ByteArray) (sig : ByteArray) : Bool :=
  if key.size != 32 || sig.size != 64 then false else
  match decompress key with
  | none => false
  | some a =>
    if smallOrder a then false else
    let rb := sig.extract 0 32
    let s := leNum (sig.extract 32 64)
    if s ≥ L then false else
    match decompress rb with
    | none => false
    | some r =>
      if smallOrder r then false else
      let k := leNum (sha512 (rb ++ key ++ msg)) % L
      compress (doubleMul s k (neg a)) == rb

end Ed25519
end HeartProofs.Switch
