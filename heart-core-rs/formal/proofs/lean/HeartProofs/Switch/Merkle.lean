-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Jcs
import HeartProofs.Switch.Sha
/-!
# The public log's Merkle tree (RFC 9162)

`leaf_hash`, `node_hash`, `tree_hash` and `root_from_path` of
`heart-core/src/switch.rs`.
-/
namespace HeartProofs.Switch

/-- `leaf_hash`: SHA-256 of a zero byte and the entry's RFC 8785 JSON. -/
def leafHash (entry : JVal) : ByteArray := sha256 ((ByteArray.empty.push 0) ++ jcsBytes entry)

/-- `node_hash`: SHA-256 of a one byte and both children. -/
def nodeHash (l r : ByteArray) : ByteArray := sha256 ((ByteArray.empty.push 1) ++ l ++ r)

/-- `largest_power_below`: the largest power of two below `n` (`n ≥ 2`). -/
def largestPowerBelow (n : Nat) : Nat :=
  let rec go : Nat → Nat → Nat
    | 0, k => k
    | f + 1, k => if k * 2 < n then go f (k * 2) else k
  go n 1

/-- `tree_hash` (RFC 9162, Section 2.1.1). `fuel` bounds the recursion; the
list length is enough. -/
def treeHashF : Nat → List ByteArray → ByteArray
  | 0, _ => sha256 ByteArray.empty
  | f + 1, leaves =>
    match leaves with
    | [] => sha256 ByteArray.empty
    | [x] => x
    | _ =>
      let k := largestPowerBelow leaves.length
      nodeHash (treeHashF f (leaves.take k)) (treeHashF f (leaves.drop k))

def treeHash (leaves : List ByteArray) : ByteArray := treeHashF (leaves.length + 1) leaves

/-- `root_from_path` (RFC 9162, Section 2.1.3.2), or `none` if the proof is
malformed. -/
def rootFromPath (index size : Nat) (leaf : ByteArray) (path : List ByteArray) : Option ByteArray :=
  if index ≥ size then none else
  let rec shift : Nat → Nat → Nat → Nat × Nat
    | 0, fn_, sn => (fn_, sn)
    | f + 1, fn_, sn => if fn_ % 2 == 0 && fn_ != 0 then shift f (fn_ / 2) (sn / 2) else (fn_, sn)
  let step : Option (Nat × Nat × ByteArray) → ByteArray → Option (Nat × Nat × ByteArray)
    | none, _ => none
    | some (fn_, sn, r), p =>
      if sn == 0 then none
      else if fn_ % 2 == 1 || fn_ == sn then
        let r := nodeHash p r
        let (fn_, sn) := if fn_ % 2 == 0 then shift 64 fn_ sn else (fn_, sn)
        some (fn_ / 2, sn / 2, r)
      else some (fn_ / 2, sn / 2, nodeHash r p)
  match path.foldl step (some (index, size - 1, leaf)) with
  | some (_, sn, r) => if sn == 0 then some r else none
  | none => none

end HeartProofs.Switch
