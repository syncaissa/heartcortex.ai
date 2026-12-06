-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Sha
import HeartProofs.Switch.Ed25519
/-!
# ECDSA P-256 verification, as the Core does it for ES256 passkeys

API Standard 7.4 rule 13: a `passkey` entry of `alg` -7 holds the 65-byte
uncompressed point `04 ‖ x ‖ y`, and its assertion signature is ASN.1 DER.
The Core verifies with the RustCrypto `p256` crate: `Signature::from_der`
(strict DER: minimal positive integers, nothing after them, `r` and `s`
from 1 to `n - 1`), `VerifyingKey::from_sec1_bytes` (the point on the
curve), then ECDSA with SHA-256. A low and a high `s` are both accepted,
as WebAuthn does.

Arithmetic is on natural numbers, in affine coordinates; `none` is the
point at infinity.
-/
namespace HeartProofs.Switch
namespace P256

def P : Nat := 2 ^ 256 - 2 ^ 224 + 2 ^ 192 + 2 ^ 96 - 1
def N : Nat := 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
def A : Nat := P - 3
def B : Nat := 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
def GX : Nat := 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
def GY : Nat := 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5

def fsub (a b : Nat) : Nat := (a + P - b % P) % P
def finv (x : Nat) : Nat := Ed25519.powMod x (P - 2) P

/-- Affine addition; `none` is the point at infinity. -/
def add : Option (Nat × Nat) → Option (Nat × Nat) → Option (Nat × Nat)
  | none, q => q
  | p, none => p
  | some (x1, y1), some (x2, y2) =>
    if x1 == x2 && (y1 + y2) % P == 0 then none
    else
      let lam :=
        if x1 == x2 && y1 == y2 then (3 * x1 * x1 + A) % P * finv (2 * y1 % P) % P
        else fsub y2 y1 * finv (fsub x2 x1) % P
      let x3 := fsub (fsub (lam * lam % P) x1) x2
      some (x3, fsub (lam * fsub x1 x3 % P) y1)

/-- `[u]G + [v]Q`, both scalars below `2^256`. -/
def doubleMul (u v : Nat) (q : Nat × Nat) : Option (Nat × Nat) := Id.run do
  let mut r : Option (Nat × Nat) := none
  for i in [0:256] do
    r := add r r
    let bit := 255 - i
    if (u / 2 ^ bit) % 2 == 1 then r := add r (some (GX, GY))
    if (v / 2 ^ bit) % 2 == 1 then r := add r (some q)
  return r

/-- Big-endian number of bytes. -/
def beNum (b : ByteArray) : Nat := b.toList.foldl (fun acc x => acc * 256 + x.toNat) 0

/-- The point of a 65-byte uncompressed key `04 ‖ x ‖ y` on the curve. -/
def point (key : ByteArray) : Option (Nat × Nat) :=
  if key.size != 65 || key.get! 0 != 4 then none else
  let x := beNum (key.extract 1 33)
  let y := beNum (key.extract 33 65)
  if x ≥ P || y ≥ P then none
  else if y * y % P != (x * x % P * x + A * x + B) % P then none
  else some (x, y)

/-- One DER INTEGER at `i`: positive and minimal, at most 33 bytes. Its
value and the index after it. -/
def derInt (b : ByteArray) (i : Nat) : Option (Nat × Nat) :=
  if i + 2 > b.size || b.get! i != 2 then none else
  let n := (b.get! (i + 1)).toNat
  if n == 0 || n > 33 || i + 2 + n > b.size then none else
  let v := b.extract (i + 2) (i + 2 + n)
  if (v.get! 0).toNat ≥ 128 then none
  else if n > 1 && v.get! 0 == 0 && (v.get! 1).toNat < 128 then none
  else some (beNum v, i + 2 + n)

/-- `(r, s)` of a strict DER ECDSA signature `SEQUENCE { INTEGER r, INTEGER s }`,
both from 1 to `n - 1`. -/
def derSignature (sig : ByteArray) : Option (Nat × Nat) :=
  if sig.size < 8 || sig.size > 72 || sig.get! 0 != 0x30 || (sig.get! 1).toNat + 2 != sig.size then none else
  match derInt sig 2 with
  | none => none
  | some (r, i) =>
    match derInt sig i with
    | none => none
    | some (s, j) =>
      if j != sig.size || r == 0 || r ≥ N || s == 0 || s ≥ N then none else some (r, s)

/-- ECDSA P-256 with SHA-256 over `msg`, by the raw key, a DER signature. -/
def verify (key : ByteArray) (msg : ByteArray) (sig : ByteArray) : Bool :=
  match point key, derSignature sig with
  | some q, some (r, s) =>
    let e := beNum (sha256 msg) % N
    let w := Ed25519.powMod s (N - 2) N
    match doubleMul (e * w % N) (r * w % N) q with
    | some (x, _) => x % N == r
    | none => false
  | _, _ => false

end P256
end HeartProofs.Switch
