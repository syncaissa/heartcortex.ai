-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Gate.Diff
/-!
# Axioms used by the main theorems of `Gate/`

Each must use at most `propext`, `Classical.choice` and `Quot.sound`. `lake build` prints the list.
-/
open HeartProofs.Gate HeartProofs.Gate.Mission HeartProofs.Gate.Profile

-- The gate alone (gate.rs)
#print axioms gate_ai_peer_dangerous
#print axioms gate_automatic_destructive
#print axioms gate_observe_refuses
#print axioms gate_ai_runs_only_at_five
#print axioms gate_human
#print axioms gate_vectors_all_pass
-- Proposition 3
#print axioms confirmed_change
#print axioms serve_sends_only_reads
#print axioms serve_stop
#print axioms every_change_passes_gate
-- Proposition 4
#print axioms no_authority_escalation
#print axioms serve_operation_authority
#print axioms only_a_person_approves
#print axioms ai_own_request
-- Proposition 5
#print axioms presence_bound_action
-- Proposition 10
#print axioms brainless_is_safe
#print axioms brainless_takes_no_proposal
#print axioms brain_loss_cancels_ai
#print axioms every_send_sanctioned
-- Proposition 12
#print axioms preapproved_step_fires_once
#print axioms never_after_stop
#print axioms never_after_cancel
#print axioms changed_step_needs_new_approvals
-- Proposition 13
#print axioms profiles_only_tighten
#print axioms files_within_standard
