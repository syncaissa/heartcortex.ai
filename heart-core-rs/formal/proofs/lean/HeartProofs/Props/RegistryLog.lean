-- SPDX-License-Identifier: Apache-2.0
/-!
# Sannata part 17, on the log: counted means the group's true size

A model of one public log that many Command Centers write to (HEART Command
Center 1.0, Section 4.6 rule 10 and Section 6.2 rule 11; HEART API Standard
1.0, Section 7.4 rule 9.9). Two kinds of entry:

* `member d g join at`: device `d` joins (or leaves) group `g`. A device
  signs its own member entry; no Command Center can write one for it. The
  group's hash is salted once per log, so a group is one group whichever
  Command Center serves its devices.
* `cut cc g reach claim at`: a cut written by Command Center `cc` for group
  `g`, with the devices it says it reaches (`reachRoot`) and the census size
  it claims.

Every Command Center is the attacker: it writes any cut entry, from any
Command Center, with any reach and any claim. The witnesses cosign a cut
entry only if every device in its reach is a member of the group by the
member entries, and, for each window of the group caps, the reach of all
cut entries for the group in that window, from every Command Center, this
one included, is within the cap of the size the member entries give (when
the group has a cap). The claim is never read. The log is in time order.

`group_capped_across_ccs`: at every cut entry, for every window, the reach
in the window ending at it (it included) is within the cap of the group's
size from the member entries alone, and every device it reaches is a
member. A device left out of the reach does not obey the cut as lasting:
that is the device side of part 17, in the judge.
-/
namespace HeartProofs.Props.Registry

/-- A group cap: a window, the share of the group per window in percent,
and the smallest group that has a cap. -/
structure Rule where
  window : Nat
  share : Nat
  minGroup : Nat

def Rule.cap (r : Rule) (size : Nat) : Nat := size * r.share / 100

inductive Entry where
  | member (d g : String) (join : Bool) (at_ : Nat)
  | cut (cc g : String) (reach : List String) (claim : Nat) (at_ : Nat)

/-- The members of group `g` after one more entry. -/
def step (g : String) (m : List String) : Entry → List String
  | .member d g' j _ =>
    if g' = g then (if j then (if d ∈ m then m else m ++ [d]) else m.filter (· ≠ d)) else m
  | .cut .. => m

/-- The members of `g` by the member entries of the log. -/
def members (l : List Entry) (g : String) : List String := l.foldl (step g) []

/-- The group's size from the member entries alone. -/
def size (l : List Entry) (g : String) : Nat := (members l g).length

/-- The reach of a cut entry for `g` in the window of length `W` ending at `t`. -/
def reachIn (g : String) (W t : Nat) : Entry → Nat
  | .cut _ g' R _ a => if g' = g ∧ a ≤ t ∧ t < a + W then R.length else 0
  | .member .. => 0

/-- The reach of every cut entry for `g` in that window, whichever Command Center wrote it. -/
def windowReach (l : List Entry) (g : String) (W t : Nat) : Nat := (l.map (reachIn g W t)).sum

/-- The witnessed log, under the caps `rules`. -/
inductive Built (rules : List Rule) : List Entry → Prop
  | nil : Built rules []
  | member {l : List Entry} {d g : String} {j : Bool} {a : Nat} :
      Built rules l → Built rules (l ++ [.member d g j a])
  | cut {l : List Entry} {cc g : String} {R : List String} {claim a : Nat} :
      Built rules l →
      (∀ d ∈ R, d ∈ members l g) →
      (∀ r ∈ rules, r.minGroup ≤ size l g →
        windowReach (l ++ [.cut cc g R claim a]) g r.window a ≤ r.cap (size l g)) →
      Built rules (l ++ [.cut cc g R claim a])

/-- The census is the member entries': cut entries, and every claim in
them, never change a group's size. -/
theorem size_cut (l : List Entry) (cc g g' : String) (R : List String) (claim a : Nat) :
    size (l ++ [.cut cc g' R claim a]) g = size l g := by
  simp [size, members, List.foldl_append, step]

/-- Part 17, on the log: at every cut entry for group `g`, every device it
reaches is a member by the member entries, and for every cap of `rules`
the reach of all cut entries for `g` in the window ending at it, from every
Command Center, is within the cap of the group's size from the member
entries, whatever census any Command Center claimed. -/
theorem group_capped_across_ccs {rules : List Rule} {log : List Entry} (h : Built rules log) :
    ∀ pre cc g R claim a post, log = pre ++ Entry.cut cc g R claim a :: post →
      (∀ d ∈ R, d ∈ members pre g) ∧
      (∀ r ∈ rules, r.minGroup ≤ size pre g →
        windowReach (pre ++ [.cut cc g R claim a]) g r.window a ≤ r.cap (size pre g)) := by
  induction h with
  | nil => intro pre cc g R claim a post e; simp at e
  | @member l d' g' j a' _ ih =>
    intro pre cc g R claim a post e
    rcases List.eq_nil_or_concat post with rfl | ⟨post', y, rfl⟩
    · have ⟨_, h2⟩ := List.append_inj' (e.symm : pre ++ [Entry.cut cc g R claim a] = l ++ [_]) rfl
      simp at h2
    · have e2 : (pre ++ Entry.cut cc g R claim a :: post') ++ [y] = l ++ [Entry.member d' g' j a'] := by
        simpa using e.symm
      exact ih pre cc g R claim a post' (List.append_inj' e2 rfl).1.symm
  | @cut l cc' g' R' claim' a' _ hR hcap ih =>
    intro pre cc g R claim a post e
    rcases List.eq_nil_or_concat post with rfl | ⟨post', y, rfl⟩
    · have ⟨h1, h2⟩ := List.append_inj' (e.symm : pre ++ [Entry.cut cc g R claim a] = l ++ [_]) rfl
      simp at h2
      obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h2
      subst h1
      exact ⟨hR, hcap⟩
    · have e2 : (pre ++ Entry.cut cc g R claim a :: post') ++ [y] = l ++ [Entry.cut cc' g' R' claim' a'] := by
        simpa using e.symm
      exact ih pre cc g R claim a post' (List.append_inj' e2 rfl).1.symm

/-- The group caps of part 8 (2 % a day, 6 % in 30 days, 20 % a year, for
groups of 100 or more), as rules of this model. -/
def DAY_MS : Nat := 24 * 3600000
def groupRules : List Rule :=
  [⟨DAY_MS, 2, 100⟩, ⟨30 * DAY_MS, 6, 100⟩, ⟨365 * DAY_MS, 20, 100⟩]

/-- Part 17 with the caps of part 8: at every cut entry for a group of 100
or more members by the member entries, the reach in the day ending at it,
from every Command Center on the log, is at most 2 % of that size. -/
theorem day_cap_across_ccs {log : List Entry} (h : Built groupRules log)
    (pre : List Entry) (cc g : String) (R : List String) (claim a : Nat) (post : List Entry)
    (e : log = pre ++ Entry.cut cc g R claim a :: post) (big : 100 ≤ size pre g) :
    windowReach (pre ++ [.cut cc g R claim a]) g DAY_MS a ≤ size pre g * 2 / 100 :=
  (group_capped_across_ccs h pre cc g R claim a post e).2 ⟨DAY_MS, 2, 100⟩ (by simp [groupRules]) big

end HeartProofs.Props.Registry
