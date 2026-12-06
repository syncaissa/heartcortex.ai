-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Vectors

/-- `lake exe vectors <vectors.json> [name filter]`: runs every kill-switch
test vector through the Lean model; exit 0 only when all pass. -/
def main (args : List String) : IO UInt32 := HeartProofs.Vectors.main args
