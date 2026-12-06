-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Sannata
import HeartProofs.Props.Liftable
import HeartProofs.Props.SannataDevice
import HeartProofs.Props.LiftThreshold
import HeartProofs.Props.Policy
import HeartProofs.Props.SannataS2
/-!
# The Sannata bounded-harm theorem, composed

For any attacker holding fewer than five of the nine root shares, and any
cut-authority and signer keys short of the root, whatever their number, over
any time:

1. every cut removes only the brain, a model or a use, and never makes the
   device do anything new (`sannata_part1`);
2. every broad cut, wide cut and cut authority's cut is soft or controlled
   (`sannata_part2`);
3. per signer key, at most one lasting unconfirmed wide cut in force, three
   lasting and one unlogged in the 30-day records, an unlogged wide cut lapses
   within 24 hours (`sannata_part3_keys`); per device, at most one wide cut
   outside the log, whoever signed it, the one in the unlogged slot
   (`sannata_part3`);
4. per authority key in any 30 days, one broadcast or 100 devices
   (`Fleet.fleet_limit`);
5. every cut lapses or is lifted (`Lift.every_cut_liftable`), and a wide cut
   only by its own signer or the root (`Lift.wide_lift_needs_root_or_signer`);
6. per device, at most 4 cuts from others in 24 hours, 10 in 30 days and 40 in
   365 days, and every cut from others is in the ring (`sannata_part6`);
7. the cap and the slot never refuse the owner or the system itself
   (`sannata_part7`);
8. per group of 100 or more, the reach of all cuts in each window is within
   2 %, 6 % and 20 % (`Fleet.group_cap`);
9. every applied cut or confirmation, with the key's refused attempts, fits
   the key's budget (`Fleet.attempts_charged`);
10. a new key gets a tenth of the budget for 90 days, and few new keys are
    certified (`Fleet.probation_budget`, `Fleet.issuance_limit`);
11. a cut leaves only by its lapse, at once on a row with no cooling-off (the
    root path among them), or by a complete two-party Lift held an hour
    (`sannata_part11`);
12. a broad cut enters a device only at its step (`sannata_part12`), and the
    witnessed steps are spaced and stop at a halt (`Fleet.steps_spaced`);
13. the brain's view never reads a mark, and only the salt ends a drill
    (`sannata_part13`);
14. with the scratch key's derivation injective (a stated hypothesis), a cut
    changes the key of the brain's store (`sannata_part14`);
15. no lease is signed under a policy more than 30 days after a person
    approved it (`Policy.dead_man`).

The device parts hold for any signature check (`Crypto`) and any messages;
the attacker's limits enter only in part 5, through the root signature.
-/
namespace HeartProofs.Props
open HeartProofs.Switch

theorem sannata_parts_1_to_5 (cr : Crypto) (d : Device) :
    (∀ c, Reach cr d c →
      -- 1
      ((∀ e ∈ c.cuts.cuts, e.kind = "brain-off" ∨ e.kind = "revoke-model" ∨ e.kind = "revoke-use") ∧
        (∀ b now model use_, Allowed (step cr d c (.cut b now)) model use_ → Allowed c model use_)) ∧
      -- 2
      (∀ e ∈ c.cuts.cuts, (broad e.scope = true ∨ e.broad = true ∨ e.wide = true ∨ e.role = "authority") →
        e.category = "soft" ∨ e.category = "controlled") ∧
      -- 3
      ((∀ k, (c.cuts.cuts.filter (lastingUnconfirmed k)).length ≤ 1) ∧
        (∀ k, (c.cuts.wideHistory.filter (lastingRecord k)).length ≤ 3) ∧
        (∀ k, (c.cuts.wideHistory.filter (unloggedRecord k)).length ≤ 1) ∧
        (∀ h ∈ c.cuts.wideHistory, h.ageMs < 30 * 24 * 3600000) ∧
        (∀ e ∈ c.cuts.cuts, e.wide = true → e.logIndex = none →
          ∃ t, e.provisionalLeftMs = some t ∧ t ≤ 24 * 3600000 ∧
            ∀ ms, t ≤ ms → 0 < ms → ∀ e' ∈ (step cr d c (.clock ms)).cuts.cuts, e'.id ≠ e.id)) ∧
      -- 5
      (∀ e ∈ c.cuts.cuts, e.role ≠ "owner" → e.role ≠ "system" →
        e.provisionalLeftMs.isSome = true ∨ (e.role = "authority" ∧ rooted d = true)) ∧
      (Lift.Started d → ∀ e ∈ c.cuts.cuts, e.safety = false → ∀ now, Lift.World cr d c e now →
        Lift.Lapses c e ∨ Lift.Lifted cr d c e now) ∧
      (∀ e ∈ c.cuts.cuts, e.wide = true → ∀ body oa now c',
        c.liftAt cr d body oa now = (.ok "lifted", c') → (∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) →
          Lift.RootOrSigner cr ((c.advance now).pins d) body e)) ∧
    -- 4
    (∀ log, Fleet.Built log → ∀ k t,
      Fleet.BROADCAST_WEIGHT * Fleet.counted k t true log + Fleet.counted k t false log ≤ Fleet.LIMIT ∧
      Fleet.counted k t true log ≤ 1 ∧ Fleet.counted k t false log ≤ Fleet.LIMIT ∧
      (Fleet.counted k t true log = 1 → Fleet.counted k t false log = 0)) :=
  ⟨fun c hr => ⟨sannata_part1 hr, sannata_part2 hr, sannata_part3_keys hr, attacker_cut_rows hr,
      fun hs e he hns now w => Lift.every_cut_liftable cr d c hr e he hns hs now w,
      fun e he hw body oa now c' hl hg => Lift.wide_lift_needs_root_or_signer cr d c hr e he hw body oa now c' hl hg⟩,
    fun log hb k t => Fleet.fleet_limit hb k t⟩

/-- The Sannata bounded-harm theorem, parts 1 to 17 and 19 to 23 (part 18,
the relay, is in TLA+ only; part 24, installed means logged, too). -/
theorem sannata_bounded_harm (cr : Crypto) (d : Device) (hinj : ScratchInjective) :
    -- parts 1 to 5
    ((∀ c, Reach cr d c →
      ((∀ e ∈ c.cuts.cuts, e.kind = "brain-off" ∨ e.kind = "revoke-model" ∨ e.kind = "revoke-use") ∧
        (∀ b now model use_, Allowed (step cr d c (.cut b now)) model use_ → Allowed c model use_)) ∧
      (∀ e ∈ c.cuts.cuts, (broad e.scope = true ∨ e.broad = true ∨ e.wide = true ∨ e.role = "authority") →
        e.category = "soft" ∨ e.category = "controlled") ∧
      ((∀ k, (c.cuts.cuts.filter (lastingUnconfirmed k)).length ≤ 1) ∧
        (∀ k, (c.cuts.wideHistory.filter (lastingRecord k)).length ≤ 3) ∧
        (∀ k, (c.cuts.wideHistory.filter (unloggedRecord k)).length ≤ 1) ∧
        (∀ h ∈ c.cuts.wideHistory, h.ageMs < 30 * 24 * 3600000) ∧
        (∀ e ∈ c.cuts.cuts, e.wide = true → e.logIndex = none →
          ∃ t, e.provisionalLeftMs = some t ∧ t ≤ 24 * 3600000 ∧
            ∀ ms, t ≤ ms → 0 < ms → ∀ e' ∈ (step cr d c (.clock ms)).cuts.cuts, e'.id ≠ e.id)) ∧
      (∀ e ∈ c.cuts.cuts, e.role ≠ "owner" → e.role ≠ "system" →
        e.provisionalLeftMs.isSome = true ∨ (e.role = "authority" ∧ rooted d = true)) ∧
      (Lift.Started d → ∀ e ∈ c.cuts.cuts, e.safety = false → ∀ now, Lift.World cr d c e now →
        Lift.Lapses c e ∨ Lift.Lifted cr d c e now) ∧
      (∀ e ∈ c.cuts.cuts, e.wide = true → ∀ body oa now c',
        c.liftAt cr d body oa now = (.ok "lifted", c') → (∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) →
          Lift.RootOrSigner cr ((c.advance now).pins d) body e)) ∧
    (∀ log, Fleet.Built log → ∀ k t,
      Fleet.BROADCAST_WEIGHT * Fleet.counted k t true log + Fleet.counted k t false log ≤ Fleet.LIMIT ∧
      Fleet.counted k t true log ≤ 1 ∧ Fleet.counted k t false log ≤ Fleet.LIMIT ∧
      (Fleet.counted k t true log = 1 → Fleet.counted k t false log = 0))) ∧
    -- parts 3 (per device), 6, 11, 12 (device half), 14 on every reachable state
    (∀ c, Reach cr d c →
      -- 3
      (SlotOk c.cuts ∧ (c.cuts.cuts.filter (fun e => e.wide && e.logIndex.isNone)).length ≤ 1) ∧
      -- 6
      (RingOk c.cuts ∧
        ∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) → (e.role = "command-center" ∨ e.role = "authority") →
          (∀ r, ((c.advance now).pins d).root = some r → canonicalKey r.key ≠ e.key) →
          ∃ x ∈ (step cr d c (.cut b now)).cuts.capRing, x.key = e.key ∧ x.id = e.id) ∧
      -- 11
      (∀ m, ∀ e ∈ c.cuts.cuts, (∀ x ∈ (step cr d c m).cuts.cuts, x.id ≠ e.id) →
        (∃ ms t, m = .clock ms ∧ e.provisionalLeftMs = some t ∧ t ≤ ms) ∨
        (∃ ms hl, m = .clock ms ∧ hl ∈ c.cuts.held ∧ hl.cut = e.id ∧ hl.key = e.key ∧
          hl.wait ≤ hl.ageMs + ms ∧ hl.epoch = e.epoch) ∨
        (∃ b oa now head, m = .lift b oa now ∧
          ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa (Core.trustedWall now)).run0 =
            (.ok (.lifts e.id), head) ∧ CutSet.coolExempt (b.get "lift") e = true)) ∧
      -- 12
      (∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) → broad e.scope = true → e.role ≠ "owner" →
        ∃ s, bucket ((unb64 e.key).getD ByteArray.empty) e.id d.facts.id < stepBuckets s ∧
          StepProved b e.id e.key s) ∧
      -- 14
      (∀ b now e, (c.signalApplied cr d b now).1 = .ok (.cut e) →
        (step cr d c (.cut b now)).cuts.epoch = c.cuts.epoch + 1)) ∧
    -- 7
    (∀ st pins facts w now (sg : CutSet.Signal) (signer : CutSet.Signer) (e : Refusal) (s : Nat),
      (CutSet.applyCutAs cr st pins facts w now sg signer).run0 = (.error e, s) →
      (signer.role = "owner" → ¬CapRefusal e) ∧ (signer.src = .root → e.code ≠ "cap-device")) ∧
    -- 8, 9, 10
    (∀ log, Fleet.LBuilt log → ∀ pre e post, log = pre ++ e :: post →
      (∀ g, Fleet.reachOf g e ≠ 0 → Fleet.CAPPED_MIN ≤ Fleet.sizeAt pre g e.at_ (Fleet.countOf g e) → ∀ w,
        Fleet.wsum (Fleet.reachOf g) w.ms e.at_ (pre ++ [e]) ≤ Fleet.groupCap w (Fleet.sizeAt pre g e.at_ (Fleet.countOf g e))) ∧
      (∀ k a w, Fleet.appliedOf e = some (k, a, w) →
        Fleet.spent k Fleet.MONTH_MS a (pre ++ [e]) ≤ 100 ∧ Fleet.spent k Fleet.YEAR_MS a (pre ++ [e]) ≤ 300 ∧
        (∀ f, Fleet.firstCert pre k = some f → a < f + Fleet.PROBATION_MS →
          Fleet.spent k Fleet.MONTH_MS a (pre ++ [e]) ≤ 10 ∧ Fleet.spent k Fleet.YEAR_MS a (pre ++ [e]) ≤ 30))) ∧
    (∀ log, Fleet.LBuilt log → ∀ o t,
      Fleet.wsum (Fleet.holderIs o) Fleet.MONTH_MS t (Fleet.newCerts log) ≤ 2 ∧
      Fleet.wsum (fun _ => 1) Fleet.MONTH_MS t (Fleet.newCerts log) ≤ 6) ∧
    -- 12, log half
    (∀ log hs n, Fleet.WRun log hs n → ∀ i < n, Fleet.StepOK (fun j => (Fleet.firstHead hs j).getD 0) (fun j => log[j]?) i) ∧
    -- 13
    (∀ c, brainView (eraseMarks c) = brainView c) ∧
    -- 14
    (∀ (s : ByteArray) (m m' : List ByteArray) (c c' : Core), c.cuts.epoch ≠ c'.cuts.epoch →
      Vectors.scratchKey s c'.cuts.epoch c'.cuts.scratchEpoch m' ≠ Vectors.scratchKey s c.cuts.epoch c.cuts.scratchEpoch m) ∧
    -- 15
    (∀ own s, Policy.Reach own s → ∀ l ∈ s.leases, l.at_ ≤ l.approvedAt + Policy.LIFE_MS) ∧
    -- 11 (safety cuts), 16, 17, 19, 20, 21, 22, 23
    SannataS2 hinj :=
  ⟨sannata_parts_1_to_5 cr d,
    fun c hr => ⟨⟨(sannata_part3 hr).1, (sannata_part3 hr).2.1⟩, sannata_part6 hr, (sannata_part11 hr).1,
      sannata_part12 hr, (sannata_part14 hr hinj).2⟩,
    fun st pins facts w now sg signer e s h => ⟨(sannata_part7 cr st pins facts w now sg signer e s h).1,
      (sannata_part7 cr st pins facts w now sg signer e s h).2.1⟩,
    fun log hb pre e post he => ⟨fun g hr hbig w => Fleet.group_cap hb he g hr hbig w,
      fun k a w ha => ⟨(Fleet.attempts_charged hb he ha).1, (Fleet.attempts_charged hb he ha).2,
        fun f hf hp => Fleet.probation_budget hb he ha hf hp⟩⟩,
    fun log hb o t => Fleet.issuance_limit hb o t,
    fun log hs n h => (Fleet.steps_spaced h).2,
    brainView_marks,
    fun s m m' c c' h => scratch_changes hinj s m m' h,
    fun own s h l hl => (Policy.dead_man h l hl).1, sannata_s2 hinj⟩

end HeartProofs.Props
