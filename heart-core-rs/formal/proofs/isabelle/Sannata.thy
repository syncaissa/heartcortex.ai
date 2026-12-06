(* SPDX-License-Identifier: Apache-2.0 *)
(*
  The Sannata bounded-harm theorem, in Isabelle/HOL.

  A model of the HEART-CORTEX kill switch written from the standard alone:
    specification_heartcortex/Version1/HEART-API-Standard-1.0.md, Section 7.4 ("API 7.4"),
    HEART-Command-Center-1.0.md ("CC"), Sections 4.2, 4.3, 4.4, 4.6, 4.7, 6.1 and 6.2.
  Every number in the model is a named constant with the rule it comes from.

  The world: any number of devices, each with its own configuration (pins), cut set, epoch,
  seen IDs, limit records and lease; one public log, append-only, checked by the Command Center
  and the witnesses; one time line, any length, that never goes back.  Signatures are abstract:
  a message names the key that signed it, so every key, the attacker's included, may sign
  anything.  The root's FROST signature is a parameter `root_signs` on the set of key holders who
  took part, and its security is a hypothesis of the locale `sannata` (fewer than 5 cannot sign,
  any 5 of the 9 can).

  Choices where the standard leaves room (kept short, for comparison with the Lean and Rocq models):
   1. Checks that only refuse are left out (certificates and their windows, the 30-day rule for
      cut certificates, revocations, trusted time, a broadcast's notAfter and 7-day check, `by`,
      drills, moves, auto mode, the Warden, rollback, the smaller store, head quorums, restore
      dates, lift IDs). The model so accepts at least what the standard accepts, and every bound
      proved here holds for the standard too.
   2. One time line: each device's saved monotonic clock and the log's clock are the same clock.
      The log stamps each entry's `at` with that time (CC 6.2 rule 5). Device windows run on the
      device clock (rule 11); log windows on entries' `at` (CC 4.6 rule 4), relative to the new
      entry's `at`.
   3. Whether a root is pinned is fixed per device for the whole trace.
   4. Seen IDs are never forgotten (no 4,096 limit).
   5. A repeat confirmation by the same confirmer records its ID and changes nothing else.
   6. A refused second unlogged cut, or a refused second cut under rule 10.5 (409), does not
      record its ID.
   7. The logged version of a lapsed provisional cut applies again only while that lapsed record
      still holds its ID.
   8. A key with several pins takes the first of: root, cut authority, owner, Command Center.
   9. Scopes have no model versions; a revoke names its model or use in its kind.
  10. Owner presence and the Command Center's lift signature are inputs, not modelled.
  11. Command Center tripwires are Command Center cuts (same signer key, same rule 10.5 limits).
  12. The bucket of rule 9.8 is an abstract function of (signer key, cut ID, system ID) into
      0 to 9,999 (a parameter of the locale); the step a cut's rollout proves is checked against the
      log (its cut entry and a rollout entry of that step dated 30 or 60 minutes after it), else 1.
  13. The cooling-off is counted on the device clock. A complete Lift is held with the cut as it
      stood; it acts only on that same cut, unchanged (a confirmation in the hour voids it). Held
      Lifts are not limited to 16 (that limit only refuses). Every system's own cut is a self-cut,
      lifted by the Command Center's lift key and the owner's part; the offline-ended and moving cuts
      the system lifts itself, and drills, are left out. The Command Center's broad cut with no root
      is lifted as any Command Center cut. A Lift that removes a cut is recorded, with its parties
      and its wait, in a ghost list of the device.
  14. The device ring keeps every record; a cut is counted when no record of its signer and ID is
      younger than 365 days, as the device that drops records at 365 days decides.
  15. On the log: a group's reach per entry is the Command Center's count, an abstract function of
      the entry and the group (a parameter of the locale), and so is a group's count now; a
      group's size is the smallest of its count now and its counts in the census entries of the 30
      days up to the entry that list it (a census that does not list the group is not a count of
      0, and a new group is capped from the start); groups of fewer than 100 have no group cap; the caps hold at each cut and step entry, for
      the window ending at it; every cut and rollout entry counts but the root key's.
      A confirmation weighs 100 when its scope is broad, else 1. A request's attempt entry is the
      entry just before its cut or confirm entry, accepted, with its weight; refused attempts are
      charged. A certificate entry says whether it is its key's first (the witnesses check it).
      A rollout entry says whether it carries a resume signed by the cut's signer. A witnessed head
      over an entry is dated with the entry (one time line).
  16. Parts 11 (safety cuts), 16, 17 and 19 to 23 are proved on small models of their own, one per
      part or pair of parts, beside the model above, and composed with it at the end.
  17. Witnessed heads are those a quorum of pinned witness keys signed; the dishonest witnesses are
      below quorum, so each such head is one the honest witnesses signed over the log as it was.
  18. WebAuthn is an abstract signature over the challenge: only the person makes an assertion under
      their passkey. The challenge is the digest of the canonical action, a constructor, so two
      actions never share one.
  19. The registry is a set of signed facts: \<open>member\<close> entries only the device itself signs. All cuts
      of part 17 are in one window.
  20. In part 21 a drill is taken off the cap only if no 30 days that hold its date already hold
      2 drills taken off, each dated by when the device applied its cut; time is one counter.
  21. In parts 22 and 23 the scratch key's derivation is a parameter, injective by hypothesis; a lapse
      over an hour raises the scratch epoch at the next lease.
*)
theory Sannata
  imports Main
begin

section \<open>Numbers from the standard\<close>

definition DAY :: nat where "DAY = 86400"
  \<comment> \<open>API 7.4 rule 10.3: a provisional cut holds for 24 hours; rule 10.5: the Command
     Center's cuts, and without a root every cut but the owner's and the system's own, lapse
     24 hours after the system heard them. Time is counted in seconds.\<close>
definition WINDOW :: nat where "WINDOW = 30 * DAY"
  \<comment> \<open>API 7.4 rules 10.5 and 11, CC 4.6 rule 4: every limit window is 30 days.\<close>
definition MAX_LASTING :: nat where "MAX_LASTING = 3"
  \<comment> \<open>API 7.4 rule 11: at most three wide cuts per signer per 30 days are held as lasting.\<close>
definition MAX_UNLOGGED :: nat where "MAX_UNLOGGED = 1"
  \<comment> \<open>API 7.4 rule 11: at most one unlogged wide cut per signer in 30 days.\<close>
definition MAX_DAILY :: nat where "MAX_DAILY = 1"
  \<comment> \<open>API 7.4 rule 10.5: at most one cut that lapses after a day per signer key in 30 days.\<close>
definition BUDGET :: nat where "BUDGET = 100"
  \<comment> \<open>CC 4.6 rule 4: per authority key, the weights in 30 days may not exceed 100.\<close>
definition W_BCAST :: nat where "W_BCAST = 100"
  \<comment> \<open>CC 4.6 rule 4: a broadcast (no system) weighs 100.\<close>
definition W_SINGLE :: nat where "W_SINGLE = 1"
  \<comment> \<open>CC 4.6 rule 4: a cut that names a system weighs 1.\<close>
definition ROOT_N :: nat where "ROOT_N = 9"
  \<comment> \<open>CC 4.2 rule 1: the root key is shared among 9 key holders.\<close>
definition ROOT_K :: nat where "ROOT_K = 5"
  \<comment> \<open>CC 4.2 rule 1: any 5 of them sign together with FROST; fewer sign nothing.\<close>
definition WAIT_CONF :: nat where "WAIT_CONF = DAY"
  \<comment> \<open>API 7.4 rule 13: a confirmed wide cut waits 24 hours for its restore.\<close>
definition WAIT_CONF_ALL :: nat where "WAIT_CONF_ALL = 3 * DAY"
  \<comment> \<open>API 7.4 rule 13: 72 hours when the scope is all.\<close>
definition NONCE_AGE :: nat where "NONCE_AGE = 600"
  \<comment> \<open>API 7.4 rule 3.1: a lease answers a nonce sent at most 600 seconds ago.\<close>
definition HOUR :: nat where "HOUR = 3600"
  \<comment> \<open>API 7.4 rule 13.1: the cooling-off; rule 14: an unconfirmed cut's root-path wait.\<close>
definition HALF :: nat where "HALF = 1800"
  \<comment> \<open>API 7.4 rule 9.8, CC 4.7: steps of a broad cut are 30 minutes apart.\<close>
definition YEAR :: nat where "YEAR = 365 * DAY"
definition CAP_DAY :: nat where "CAP_DAY = 4"
  \<comment> \<open>API 7.4 rule 11.1: at most 4 cuts from others in any 24 hours,\<close>
definition CAP_MONTH :: nat where "CAP_MONTH = 10"
  \<comment> \<open>10 in any 30 days,\<close>
definition CAP_YEAR :: nat where "CAP_YEAR = 40"
  \<comment> \<open>and 40 in any 365 days.\<close>
definition BUDGET_YEAR :: nat where "BUDGET_YEAR = 300"
  \<comment> \<open>CC 4.6 rule 4: per authority key, the weights in 365 days may not exceed 300.\<close>
definition PROBATION :: nat where "PROBATION = 90 * DAY"
definition PROB_DIV :: nat where "PROB_DIV = 10"
  \<comment> \<open>CC 4.6 rule 4: a key spends a tenth of each budget for 90 days after its first certificate.\<close>
definition ISSUE_HOLDER :: nat where "ISSUE_HOLDER = 2"
definition ISSUE_ALL :: nat where "ISSUE_ALL = 6"
  \<comment> \<open>CC 4.6 rule 11: at most 2 new keys per holder and 6 in all are certified in 30 days.\<close>
definition PCT_DAY :: nat where "PCT_DAY = 2"
definition PCT_MONTH :: nat where "PCT_MONTH = 6"
definition PCT_YEAR :: nat where "PCT_YEAR = 20"
  \<comment> \<open>CC 4.6 rule 10: a group's cap is 2 % of its size in 24 hours, 6 % in 30 days, 20 % in 365
     days, for a group of 100 devices or more.\<close>


section \<open>Objects\<close>

text \<open>Scopes, API 7.4 rule 9.2 (one grammar). Ids are numbers. Model versions are not modelled.\<close>
datatype scope = SDevice nat | SOwner nat | SFleet nat | SProfile nat | SMaker nat
  | SModel nat | SUse nat | SAll

text \<open>Kinds, API 7.4 rule 8. A revoke names its model or use.\<close>
datatype kind = BrainOff | RevokeModel nat | RevokeUse nat | AutonomyStop

text \<open>Categories, API 7.4 rule 8 (default controlled) and rule 11.\<close>
datatype category = Soft | Controlled | Hard

text \<open>Roles of a signer, API 7.4 rule 8 (table), and the system's own cuts (rule 9.6).\<close>
datatype role = ROwner | RCC | RAuth | RRoot | RSelf

text \<open>A system's configuration: its pins (API 7.4 rules 1, 8, 16) and its facts (rule 9.2).
  A cut authority, pinned or certified under the root, is one entry of \<open>c_auth\<close> with its scopes.\<close>
record cfg =
  c_id :: nat
  c_ownerid :: nat
  c_facts :: "scope set"
  c_root :: bool
  c_rootkey :: nat
  c_cc :: nat
  c_owner :: nat
  c_auth :: "nat \<Rightarrow> scope set option"
  c_models :: "nat set"
  c_uses :: "nat set"
  c_maxlease :: nat

text \<open>A cut signal (API 7.4 rule 8) as it reaches the system. \<open>m_shares\<close> are the key holders whose
  FROST shares made a root signature. \<open>m_logged\<close>: its wrapper carries a cut-entry log proof;
  \<open>m_clogged\<close>: a confirm-entry log proof. The system step checks both against the log.\<close>
record msg =
  m_id :: nat
  m_signer :: nat
  m_shares :: "nat set"
  m_kind :: kind
  m_cat :: category
  m_scope :: scope
  m_system :: "nat option"
  m_bcast :: bool
  m_confirms :: "nat option"
  m_logged :: bool
  m_clogged :: bool
  m_step :: nat

text \<open>One place in the cut set (API 7.4 rule 9.3), with the limit record of rule 11.\<close>
record crec =
  r_signer :: nat
  r_role :: role
  r_scope :: scope
  r_kind :: kind
  r_cat :: category
  r_bcast :: bool
  r_system :: "nat option"
  r_shares :: "nat set"
  r_heard :: nat
  r_wide :: bool
  r_logged :: bool
  r_lasting :: bool
  r_over :: bool
  r_lasting_at :: nat
  r_veto :: nat
  r_confirmers :: "nat set"
  r_step :: nat

text \<open>A lease (API 7.4 rule 3).\<close>
record lease =
  ls_nonce :: nat
  ls_epoch :: nat
  ls_models :: "nat set"
  ls_uses :: "nat set"
  ls_len :: nat

text \<open>How a Lift removed a cut: the owner's own Lift, the root path with its wait, or a held Lift
  with the time it was held (rule 13.1).\<close>
datatype lpath = LOwner | LRoot nat | LHeld nat

text \<open>A system's saved state (API 7.4 rule 9.3: kept across restarts, so a restart is no event).
  \<open>d_lasting\<close>: (signer, cut ID, time) each time a wide cut became lasting (rule 11, lifted or not);
  \<open>d_unlogged\<close>: (signer, time) of each unlogged wide cut obeyed (rule 11);
  \<open>d_daily\<close>: (signer, time) of each cut obeyed under rule 10.5 (cuts that lapse after a day);
  \<open>d_ring\<close>: (signer, cut ID, time) of each cut from others counted by rule 11.1;
  \<open>d_held\<close>: per cut ID, a complete Lift in its cooling-off: when it was held and the cut it is for;
  \<open>d_lifted\<close> (ghost): each cut a Lift removed, with the Lift's parties and its path.\<close>
record dstate =
  d_cuts :: "nat \<Rightarrow> crec option"
  d_epoch :: nat
  d_seen :: "nat \<Rightarrow> nat set"
  d_own :: "nat set"
  d_lasting :: "(nat \<times> nat \<times> nat) list"
  d_unlogged :: "(nat \<times> nat) list"
  d_daily :: "(nat \<times> nat) list"
  d_rids :: "nat set"
  d_stopped :: bool
  d_nonces :: "(nat \<times> nat) set"
  d_used :: "nat set"
  d_lease :: "(lease \<times> nat) option"
  d_ring :: "(nat \<times> nat \<times> nat) list"
  d_held :: "nat \<Rightarrow> (nat \<times> crec) option"
  d_lifted :: "(crec \<times> nat \<times> lpath) list"

text \<open>Log entries (CC 6.1 rule 3), with only the members the checks read.\<close>
datatype entry =
    ECut nat nat nat "nat option" scope      \<comment> \<open>signer, cut ID, at, system, scope\<close>
  | EConfirm nat nat nat scope nat           \<comment> \<open>confirmer, cut's signer, cut ID, scope, at\<close>
  | ERestore nat nat scope nat nat "nat set" nat
      \<comment> \<open>restore ID, cut ID, scope, veto epoch, wait (notBefore - at), FROST signers, at\<close>
  | ELift nat nat nat                        \<comment> \<open>restore ID, cut ID, at\<close>
  | EAttempt nat nat bool nat                \<comment> \<open>key, weight, refused, at (CC 6.1 rule 5)\<close>
  | ECert nat nat bool nat                   \<comment> \<open>key, holder, the key's first certificate, at\<close>
  | ECensus nat nat nat                      \<comment> \<open>group, count, at (CC 4.6 rule 10)\<close>
  | ERollout nat nat nat bool nat
      \<comment> \<open>the cut's signer, cut ID, step, a resume signed by the cut's signer, at (CC 4.7)\<close>
  | EHalt nat nat nat                        \<comment> \<open>the cut's signer, cut ID, at (CC 4.7)\<close>

fun e_at :: "entry \<Rightarrow> nat" where
  "e_at (ECut _ _ a _ _) = a" | "e_at (EConfirm _ _ _ _ a) = a"
| "e_at (ERestore _ _ _ _ _ _ a) = a" | "e_at (ELift _ _ a) = a"
| "e_at (EAttempt _ _ _ a) = a" | "e_at (ECert _ _ _ a) = a" | "e_at (ECensus _ _ a) = a"
| "e_at (ERollout _ _ _ _ a) = a" | "e_at (EHalt _ _ a) = a"

text \<open>Events at one system.\<close>
datatype devev =
    DCut msg
  | DSelf nat                                       \<comment> \<open>the system's own cut, API 7.4 rule 9.6\<close>
  | DLiftRoot nat nat scope nat nat "nat set" nat nat
      \<comment> \<open>a root Lift: restore ID, cut ID, scope, epoch, wait, FROST signers, restore head at, lift at\<close>
  | DRetract nat nat bool                           \<comment> \<open>an authority takes back its own cut; the owner's part?\<close>
  | DLiftCC nat bool                                \<comment> \<open>the Command Center's lift key, owner present?\<close>
  | DLiftOwner nat                                  \<comment> \<open>the owner lifts its own cut\<close>
  | DApply nat                                      \<comment> \<open>the device applies the held Lift of a cut\<close>
  | DRenew nat                                      \<comment> \<open>the system sends a renewal with a nonce\<close>
  | DLease lease
  | DNoop

record sys =
  s_log :: "entry list"
  s_dev :: "nat \<Rightarrow> dstate"

datatype event = SAppend entry | SDeliver nat devev


section \<open>Who may cut what (API 7.4 rules 8, 9.2, 10.1, 11)\<close>

fun broad :: "scope \<Rightarrow> bool" where
  "broad (SDevice _) = False" | "broad (SOwner _) = False" | "broad _ = True"
  \<comment> \<open>rule 10.1: broad is any scope but device: or owner:\<close>

definition within :: "scope \<Rightarrow> scope \<Rightarrow> bool" where
  "within a b \<longleftrightarrow> a = b \<or> b = SAll"

definition matches :: "cfg \<Rightarrow> scope \<Rightarrow> bool" where
  "matches c sc \<longleftrightarrow> sc = SAll \<or> sc \<in> c_facts c"
  \<comment> \<open>rule 9.2: facts come from the configuration alone\<close>

definition role_of :: "cfg \<Rightarrow> nat \<Rightarrow> role option" where
  "role_of c k = (if c_root c \<and> k = c_rootkey c then Some RRoot
     else if c_auth c k \<noteq> None then Some RAuth
     else if k = c_owner c then Some ROwner
     else if k = c_cc c then Some RCC else None)"

fun signer_scopes :: "cfg \<Rightarrow> role \<Rightarrow> nat \<Rightarrow> scope set" where
  "signer_scopes c RRoot k = {SAll}"
| "signer_scopes c RAuth k = (case c_auth c k of Some S \<Rightarrow> S | None \<Rightarrow> {})"
| "signer_scopes c ROwner k = {sc. matches c sc}"
| "signer_scopes c RCC k = (if c_root c then {SDevice (c_id c), SOwner (c_ownerid c)} else {SAll})"
| "signer_scopes c RSelf k = {SDevice (c_id c)}"

definition scope_ok :: "cfg \<Rightarrow> role \<Rightarrow> nat \<Rightarrow> scope \<Rightarrow> bool" where
  "scope_ok c ro k sc \<longleftrightarrow> matches c sc \<and>
     ((\<exists>b\<in>signer_scopes c ro k. within sc b) \<or>
      (sc = SDevice (c_id c) \<and> (\<exists>b\<in>signer_scopes c ro k. matches c b)))"

definition is_auth :: "role \<Rightarrow> bool" where
  "is_auth ro \<longleftrightarrow> ro = RAuth \<or> ro = RRoot"
  \<comment> \<open>rule 8: the cut authorities are the pinned or certified ones and the root key\<close>

definition eff_cat :: "role \<Rightarrow> scope \<Rightarrow> bool \<Rightarrow> category \<Rightarrow> category" where
  "eff_cat ro sc bc ct = (if ct = Hard \<and> (broad sc \<or> bc \<or> is_auth ro) then Controlled else ct)"
  \<comment> \<open>rule 11: every broad hard cut, and every hard cut by a cut authority, is controlled\<close>

definition lapses :: "cfg \<Rightarrow> crec \<Rightarrow> bool" where
  "lapses c r \<longleftrightarrow> (if c_root c then (r_wide r \<and> \<not> r_lasting r) \<or> r_role r = RCC
                    else r_role r \<noteq> ROwner \<and> r_role r \<noteq> RSelf)"
  \<comment> \<open>rule 10.3 (provisional wide cuts) and rule 10.5 (the Command Center's cuts with or
     without a root; without a root every cut but the owner's and the system's own)\<close>

definition in_force :: "cfg \<Rightarrow> nat \<Rightarrow> crec \<Rightarrow> bool" where
  "in_force c now r \<longleftrightarrow> \<not> lapses c r \<or> now < r_heard r + DAY"

definition unconf_lasting :: "crec \<Rightarrow> bool" where
  "unconf_lasting r \<longleftrightarrow> r_wide r \<and> r_lasting r \<and> r_confirmers r = {}"

definition win_cnt :: "('a \<Rightarrow> nat) \<Rightarrow> ('a \<Rightarrow> nat) \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> 'a list \<Rightarrow> nat" where
  "win_cnt key tm k w xs = length (filter (\<lambda>x. key x = k \<and> w \<le> tm x \<and> tm x < w + WINDOW) xs)"

definition recent_cnt :: "('a \<Rightarrow> nat) \<Rightarrow> ('a \<Rightarrow> nat) \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> 'a list \<Rightarrow> nat" where
  "recent_cnt key tm k now xs = length (filter (\<lambda>x. key x = k \<and> now < tm x + WINDOW) xs)"

abbreviation l_tm :: "nat \<times> nat \<times> nat \<Rightarrow> nat" where "l_tm x \<equiv> snd (snd x)"

definition wait_req :: "crec \<Rightarrow> nat" where
  "wait_req r = (if r_confirmers r = {} then (if r_role r = RRoot then 0 else HOUR)
                 else if r_scope r = SAll then WAIT_CONF_ALL else WAIT_CONF)"
  \<comment> \<open>rules 13 and 14: an unconfirmed cut waits 1 hour on the root path, the root's own cut none;
     a confirmed one 24 h, 72 h for all\<close>

definition counts :: "role \<Rightarrow> bool" where
  "counts ro \<longleftrightarrow> ro = RCC \<or> ro = RAuth"
  \<comment> \<open>rule 11.1: cuts from others are the Command Center's and every cut authority's; never the
     owner's, the root key's or the system's own\<close>

definition bp :: "nat \<Rightarrow> nat" where
  "bp n = (if n = 3 then 10000 else if n = 2 then 1000 else 100)"
  \<comment> \<open>rule 9.8: step 1 reaches buckets below 100, step 2 below 1,000, step 3 all 10,000\<close>

text \<open>Counting in windows. \<open>cntw\<close>: the items with \<open>P\<close> in the window \<open>[w, w + W)\<close>;
  \<open>cntr\<close>: those the system sees at \<open>now\<close> as younger than \<open>W\<close>.\<close>
definition cntw :: "('a \<Rightarrow> bool) \<Rightarrow> nat \<Rightarrow> ('a \<Rightarrow> nat) \<Rightarrow> nat \<Rightarrow> 'a list \<Rightarrow> nat" where
  "cntw P W tm w xs = length (filter (\<lambda>x. P x \<and> w \<le> tm x \<and> tm x < w + W) xs)"
definition cntr :: "('a \<Rightarrow> bool) \<Rightarrow> nat \<Rightarrow> ('a \<Rightarrow> nat) \<Rightarrow> nat \<Rightarrow> 'a list \<Rightarrow> nat" where
  "cntr P W tm now xs = length (filter (\<lambda>x. P x \<and> now < tm x + W) xs)"

abbreviation rtm :: "nat \<times> nat \<times> nat \<Rightarrow> nat" where "rtm x \<equiv> snd (snd x)"

definition ring_caps :: "(nat \<times> nat \<times> nat) list \<Rightarrow> bool" where
  "ring_caps xs \<longleftrightarrow> (\<forall>w. cntw (\<lambda>_. True) DAY rtm w xs \<le> CAP_DAY)
     \<and> (\<forall>w. cntw (\<lambda>_. True) WINDOW rtm w xs \<le> CAP_MONTH)
     \<and> (\<forall>w. cntw (\<lambda>_. True) YEAR rtm w xs \<le> CAP_YEAR)"

definition cap_ok :: "nat \<Rightarrow> (nat \<times> nat \<times> nat) list \<Rightarrow> bool" where
  "cap_ok now xs \<longleftrightarrow> cntr (\<lambda>_. True) DAY rtm now xs < CAP_DAY
     \<and> cntr (\<lambda>_. True) WINDOW rtm now xs < CAP_MONTH \<and> cntr (\<lambda>_. True) YEAR rtm now xs < CAP_YEAR"
  \<comment> \<open>rule 11.1: a counted cut is refused (409) when the ring already holds 4, 10 or 40 records
     younger than 24 hours, 30 days or 365 days\<close>

definition lift_ok :: "crec \<times> nat \<times> lpath \<Rightarrow> bool" where
  "lift_ok x = (case x of (r, p, lp) \<Rightarrow> (case lp of
       LOwner \<Rightarrow> r_role r = ROwner
     | LRoot w \<Rightarrow> (HOUR \<le> w \<or> r_role r = RRoot)
                  \<and> (r_confirmers r \<noteq> {} \<longrightarrow> (if r_scope r = SAll then WAIT_CONF_ALL else WAIT_CONF) \<le> w)
     | LHeld h \<Rightarrow> Suc (card (r_confirmers r)) < p \<and> HOUR \<le> h))"
  \<comment> \<open>rule 13.1: a Lift that removes a cut is on an exempt row (here the owner's own cut, by the
     owner); or is the root path, exempt from the party count, whose public wait is 1 hour or
     more (except for the root key's own cut) and 24 hours, 72 hours for all, for a confirmed cut;
     or has more parties than the cut has cutters (its signer and each confirmer) and acts 1 hour
     or more after it was held\<close>

definition covers :: "crec \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "covers r mo u = (case r_kind r of BrainOff \<Rightarrow> True | RevokeModel m' \<Rightarrow> m' = mo
                    | RevokeUse u' \<Rightarrow> u' = u | AutonomyStop \<Rightarrow> False)"
  \<comment> \<open>rule 9.3: brain-off cuts the whole brain whatever its scope\<close>

definition lease_ok :: "cfg \<Rightarrow> dstate \<Rightarrow> nat \<Rightarrow> lease \<Rightarrow> bool" where
  "lease_ok c s now L \<longleftrightarrow> (\<exists>\<tau>. (ls_nonce L, \<tau>) \<in> d_nonces s \<and> now \<le> \<tau> + NONCE_AGE)
     \<and> ls_nonce L \<notin> d_used s \<and> ls_epoch L = d_epoch s
     \<and> ls_models L \<subseteq> c_models c \<and> ls_uses L \<subseteq> c_uses c"
  \<comment> \<open>rule 3.1, 3.2, 3.4\<close>

definition may_consult :: "cfg \<Rightarrow> dstate \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "may_consult c s now mo u \<longleftrightarrow>
     (\<exists>L \<tau>. d_lease s = Some (L, \<tau>) \<and> ls_epoch L = d_epoch s \<and> now < \<tau> + ls_len L
            \<and> mo \<in> ls_models L \<and> u \<in> ls_uses L)
   \<and> \<not> (\<exists>i r. d_cuts s i = Some r \<and> in_force c now r \<and> covers r mo u)"
  \<comment> \<open>"The rule" of API 7.4, and rule 9.3: a cut ends the use of the current lease at once\<close>


section \<open>The device's judge, in a locale over the root's signature\<close>

locale heart =
  fixes root_signs :: "nat set \<Rightarrow> bool"
    and cfgs :: "nat \<Rightarrow> cfg"
    and AK :: "nat set"
    and rootkey :: nat
    and bucket :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat"
      \<comment> \<open>rule 9.8: the bucket of (signer key, cut ID, system ID)\<close>
    and gnow :: "nat \<Rightarrow> nat \<Rightarrow> nat"
      \<comment> \<open>CC 4.6 rule 10: a group's count of devices at a time, as the Command Center counts it\<close>
    and greach :: "entry \<Rightarrow> nat \<Rightarrow> nat"
      \<comment> \<open>CC 4.6 rule 10: the devices of a group a cut or step entry reaches, as the Command Center
         counts them and writes them in the entry\<close>
  assumes bucket_lt: "bucket k i d < 10000"
begin

definition valid_cut :: "cfg \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> bool" where
  "valid_cut c m ro \<longleftrightarrow> (ro = RRoot \<longrightarrow> root_signs (m_shares m))
     \<and> scope_ok c ro (m_signer m) (m_scope m)
     \<and> (m_system m = None \<or> m_system m = Some (c_id c))
     \<and> (m_bcast m \<longrightarrow> m_system m = None \<and> is_auth ro \<and> m_kind m = BrainOff)"
  \<comment> \<open>rules 8 (broadcast only from a cut authority or the root), 9.2, and the 403 for another system\<close>

definition mk_rec :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> bool \<Rightarrow> bool \<Rightarrow> crec" where
  "mk_rec c now m ro lg la = \<lparr>r_signer = m_signer m, r_role = ro, r_scope = m_scope m,
     r_kind = m_kind m, r_cat = eff_cat ro (m_scope m) (m_bcast m) (m_cat m), r_bcast = m_bcast m,
     r_system = m_system m, r_shares = m_shares m, r_heard = now,
     r_wide = (is_auth ro \<and> c_root c), r_logged = lg, r_lasting = la, r_over = (lg \<and> \<not> la),
     r_lasting_at = now, r_veto = 0, r_confirmers = {}, r_step = m_step m\<rparr>"

definition add_cut :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> bool \<Rightarrow> bool \<Rightarrow> dstate \<Rightarrow> dstate" where
  "add_cut c now m ro lg la s = s\<lparr>d_cuts := (d_cuts s)(m_id m \<mapsto> mk_rec c now m ro lg la),
     d_epoch := Suc (d_epoch s),
     d_seen := (d_seen s)(m_signer m := insert (m_id m) (d_seen s (m_signer m))),
     d_lasting := (if la then d_lasting s @ [(m_signer m, m_id m, now)] else d_lasting s)\<rparr>"
  \<comment> \<open>rule 9.3: into the cut set, epoch up by one; rule 9.4: ID seen for this signer\<close>

definition lasting_ok :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> bool" where
  "lasting_ok c now k s \<longleftrightarrow>
     \<not> (\<exists>i r. d_cuts s i = Some r \<and> r_signer r = k \<and> unconf_lasting r \<and> in_force c now r)
   \<and> recent_cnt fst l_tm k now (d_lasting s) < MAX_LASTING"
  \<comment> \<open>rule 11: one unconfirmed lasting wide cut in force; three lasting per 30 days, lifted or not\<close>

definition step_ok :: "cfg \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> bool" where
  "step_ok c m ro \<longleftrightarrow> (broad (m_scope m) \<and> ro \<noteq> ROwner \<longrightarrow> bucket (m_signer m) (m_id m) (c_id c) < bp (m_step m))"
  \<comment> \<open>rule 9.8: a broad cut from any signer but the owner is obeyed only when its bucket is below
     the step its rollout proves; otherwise it is staged and changes nothing\<close>

definition has_rec :: "dstate \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "has_rec s k i now \<longleftrightarrow> (\<exists>\<tau>. (k, i, \<tau>) \<in> set (d_ring s) \<and> now < \<tau> + YEAR)"

definition admit :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate \<Rightarrow> dstate" where
  "admit c now m ro s s' =
     (if \<not> step_ok c m ro then s
      else if counts ro \<and> \<not> has_rec s (m_signer m) (m_id m) now
      then (if cap_ok now (d_ring s) then s'\<lparr>d_ring := d_ring s @ [(m_signer m, m_id m, now)]\<rparr> else s)
      else s')"
  \<comment> \<open>rules 9.8 and 11.1: the step, then the per-system cap; a cut from others not yet counted is
     counted once, by signer and ID, when it is applied; a refused cut changes nothing\<close>

definition new_wide :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "new_wide c now m ro s =
     (if m_logged m then admit c now m ro s (add_cut c now m ro True (lasting_ok c now (m_signer m) s) s)
      else if cntr (\<lambda>_. True) WINDOW snd now (d_unlogged s) < MAX_UNLOGGED
      then admit c now m ro s ((add_cut c now m ro False False s)\<lparr>d_unlogged := d_unlogged s @ [(m_signer m, now)]\<rparr>)
      else s)"
  \<comment> \<open>rules 10.2, 10.3, 11: logged and within limits is lasting; else provisional; a second
     unlogged one in 30 days, from any signer, is refused (409)\<close>

definition new_plain :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "new_plain c now m ro s =
     (if ro = RCC \<or> (\<not> c_root c \<and> ro \<noteq> ROwner)
      then (if recent_cnt fst snd (m_signer m) now (d_daily s) < MAX_DAILY
            then admit c now m ro s ((add_cut c now m ro False False s)\<lparr>d_daily := d_daily s @ [(m_signer m, now)]\<rparr>)
            else s)
      else admit c now m ro s (add_cut c now m ro False False s))"
  \<comment> \<open>rule 10.5: one such cut per signer key in 30 days: the Command Center's cut key always,
     and without a root every signer but the owner (the system's own cuts take another path)\<close>

definition fresh_cut :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "fresh_cut c now m ro s =
     (if (\<exists>r. d_cuts s (m_id m) = Some r \<and> in_force c now r) then s
      else if is_auth ro \<and> c_root c then new_wide c now m ro s else new_plain c now m ro s)"
  \<comment> \<open>rule 9.4: an ID in force from another signer is refused (409); rule 10.1: wide\<close>

definition same_signal :: "crec \<Rightarrow> msg \<Rightarrow> bool" where
  "same_signal r m \<longleftrightarrow> r_signer r = m_signer m \<and> r_scope r = m_scope m \<and> r_kind r = m_kind m
     \<and> r_system r = m_system m \<and> r_bcast r = m_bcast m"

definition upgrade :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> dstate \<Rightarrow> crec \<Rightarrow> dstate" where
  "upgrade c now m s r =
     (if lasting_ok c now (m_signer m) s
      then s\<lparr>d_cuts := (d_cuts s)(m_id m \<mapsto> r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>),
             d_lasting := d_lasting s @ [(m_signer m, m_id m, now)]\<rparr>
      else s)"
  \<comment> \<open>rule 10.3: upgraded in place, epoch unchanged, by the same test as rule 11\<close>

definition seen_cut :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "seen_cut c now m ro s =
     (case d_cuts s (m_id m) of None \<Rightarrow> s
      | Some r \<Rightarrow> if m_logged m \<and> same_signal r m \<and> r_wide r \<and> \<not> r_logged r \<and> \<not> r_over r
                 then (if in_force c now r then upgrade c now m s r
                       else admit c now m ro s (add_cut c now m ro True (lasting_ok c now (m_signer m) s) s))
                 else s)"
  \<comment> \<open>rule 9.4: a repeat is a duplicate, except the logged version of an unlogged provisional
     cut: in force it upgrades; after it lapsed it applies again, once, with a new epoch (rule 10.3).
     A cut provisional for being over the limits (r_over) never comes back.\<close>

definition normal_cut :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "normal_cut c now m ro s =
     (if m_id m \<in> d_seen s (m_signer m) then seen_cut c now m ro s else fresh_cut c now m ro s)"

definition confirm_cut :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "confirm_cut c now m ro tid s =
     (case d_cuts s tid of
        Some tr \<Rightarrow>
          if in_force c now tr then
            (if ro = RAuth \<and> r_wide tr \<and> m_clogged m \<and> m_scope m = r_scope tr
                \<and> m_signer m \<noteq> r_signer tr \<and> m_kind m = BrainOff \<and> m_id m \<notin> d_seen s (m_signer m)
             then (if m_signer m \<in> r_confirmers tr
                   then s\<lparr>d_seen := (d_seen s)(m_signer m := insert (m_id m) (d_seen s (m_signer m)))\<rparr>
                   else s\<lparr>d_cuts := (d_cuts s)(tid \<mapsto> tr\<lparr>r_veto := Suc (r_veto tr),
                                         r_confirmers := insert (m_signer m) (r_confirmers tr)\<rparr>),
                          d_epoch := Suc (d_epoch s),
                          d_seen := (d_seen s)(m_signer m := insert (m_id m) (d_seen s (m_signer m)))\<rparr>)
             else s)
          else normal_cut c now m ro s
      | None \<Rightarrow> normal_cut c now m ro s)"
  \<comment> \<open>rule 10.4: only a cut authority (not the root) confirms a wide cut another authority made,
     logged, same scope; it raises the veto epoch and the cut epoch; each confirmer counts once;
     a confirmation of a cut the system does not hold is applied as an ordinary cut\<close>

definition astop :: "cfg \<Rightarrow> msg \<Rightarrow> role \<Rightarrow> dstate \<Rightarrow> dstate" where
  "astop c m ro s = (if (ro = RCC \<or> ro = ROwner) \<and> m_scope m = SDevice (c_id c)
                        \<and> m_id m \<notin> d_seen s (m_signer m)
     then s\<lparr>d_stopped := True, d_seen := (d_seen s)(m_signer m := insert (m_id m) (d_seen s (m_signer m)))\<rparr>
     else s)"
  \<comment> \<open>rules 9.5 and 11: autonomy-stop only from the Command Center or the owner, for itself; not a cut\<close>

definition cut_step :: "cfg \<Rightarrow> nat \<Rightarrow> msg \<Rightarrow> dstate \<Rightarrow> dstate" where
  "cut_step c now m s =
     (case role_of c (m_signer m) of None \<Rightarrow> s
      | Some ro \<Rightarrow>
          if \<not> valid_cut c m ro then s
          else if m_kind m = AutonomyStop then astop c m ro s
          else (case m_confirms m of None \<Rightarrow> normal_cut c now m ro s
                | Some tid \<Rightarrow> confirm_cut c now m ro tid s))"
  \<comment> \<open>rule 9.1: no time check\<close>

definition self_rec :: "cfg \<Rightarrow> nat \<Rightarrow> crec" where
  "self_rec c now = \<lparr>r_signer = c_id c, r_role = RSelf, r_scope = SDevice (c_id c), r_kind = BrainOff,
     r_cat = Controlled, r_bcast = False, r_system = None, r_shares = {}, r_heard = now,
     r_wide = False, r_logged = False, r_lasting = False, r_over = False, r_lasting_at = now,
     r_veto = 0, r_confirmers = {}, r_step = 1\<rparr>"
  \<comment> \<open>rule 9.6: the system's own cuts have scope device:, category controlled\<close>

definition self_cut :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "self_cut c now i s = (if i \<in> d_own s \<or> (\<exists>r. d_cuts s i = Some r \<and> in_force c now r) then s
     else s\<lparr>d_cuts := (d_cuts s)(i \<mapsto> self_rec c now), d_epoch := Suc (d_epoch s),
            d_own := insert i (d_own s)\<rparr>)"

definition lift_root :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> scope \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat set \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "lift_root c rid tid sc ep w S pub la s =
     (case d_cuts s tid of None \<Rightarrow> s
      | Some r \<Rightarrow> if c_root c \<and> r_wide r \<and> r_lasting r \<and> sc = r_scope r \<and> ep = r_veto r
                    \<and> wait_req r \<le> w \<and> pub + w \<le> la \<and> root_signs S \<and> rid \<notin> d_rids s
                 then s\<lparr>d_cuts := (d_cuts s)(tid := None), d_rids := insert rid (d_rids s),
                        d_lifted := d_lifted s @ [(r, 5, LRoot w)]\<rparr>
                 else s)"
  \<comment> \<open>rules 13 and 14: a root-signed restore naming the cut, its exact scope and veto epoch,
     with the wait from the system's own table, counted from when the restore became public;
     a provisional wide cut has no Lift\<close>

definition remove_cut :: "nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "remove_cut tid s = s\<lparr>d_cuts := (d_cuts s)(tid := None)\<rparr>"

definition hold :: "nat \<Rightarrow> nat \<Rightarrow> crec \<Rightarrow> dstate \<Rightarrow> dstate" where
  "hold now tid r s = (if d_held s tid = None then s\<lparr>d_held := (d_held s)(tid \<mapsto> (now, r))\<rparr> else s)"
  \<comment> \<open>rule 13.1: a complete Lift is held for its cooling-off; a copy, or another Lift for a cut that
     has one held, changes nothing\<close>

definition retract :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool \<Rightarrow> dstate \<Rightarrow> dstate" where
  "retract c now k tid op s = (case d_cuts s tid of None \<Rightarrow> s
     | Some r \<Rightarrow> if op \<and> r_signer r = k \<and> r_role r = RAuth \<and> r_confirmers r = {}
                   \<and> (if c_root c then r_lasting r \<and> \<not> broad (r_scope r) else True)
                then hold now tid r s else s)"
  \<comment> \<open>rules 13 and 13.1: the same authority takes back its own unconfirmed cut (no root; or a
     device:/owner: wide cut), with the owner's part, after the cooling-off\<close>

definition lift_cc :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool \<Rightarrow> dstate \<Rightarrow> dstate" where
  "lift_cc c now tid present s = (case d_cuts s tid of None \<Rightarrow> s
     | Some r \<Rightarrow> if present \<and> (r_role r = RSelf \<or> r_role r = RCC \<or> (r_role r = RAuth \<and> \<not> c_root c))
                then hold now tid r s else s)"
  \<comment> \<open>rules 13 and 13.1: the Command Center's lift key and the owner, present, after the cooling-off\<close>

definition lift_apply :: "cfg \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "lift_apply c now tid s = (case d_held s tid of None \<Rightarrow> s
     | Some (h, r) \<Rightarrow> if d_cuts s tid = Some r \<and> in_force c now r \<and> h + HOUR \<le> now
          then s\<lparr>d_cuts := (d_cuts s)(tid := None), d_held := (d_held s)(tid := None),
                 d_lifted := d_lifted s @ [(r, 2, LHeld (now - h))]\<rparr>
          else s)"
  \<comment> \<open>rule 13.1: after 1 hour on the device clock the held Lift removes its cut, if that cut is
     still in force and unchanged\<close>

definition lift_owner :: "cfg \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate" where
  "lift_owner c tid s = (case d_cuts s tid of None \<Rightarrow> s
     | Some r \<Rightarrow> if r_role r = ROwner
                then s\<lparr>d_cuts := (d_cuts s)(tid := None), d_lifted := d_lifted s @ [(r, 1, LOwner)]\<rparr> else s)"
  \<comment> \<open>rules 13 and 13.1: the owner's cut, by the owner, at once\<close>

definition lease_step :: "cfg \<Rightarrow> nat \<Rightarrow> lease \<Rightarrow> dstate \<Rightarrow> dstate" where
  "lease_step c now L s = (if lease_ok c s now L
     then s\<lparr>d_lease := Some (L\<lparr>ls_len := min (ls_len L) (c_maxlease c)\<rparr>, now),
            d_used := insert (ls_nonce L) (d_used s)\<rparr>
     else s)"
  \<comment> \<open>rule 3: a nonce is used up only by a lease the system accepts; the lease is clamped to the cap\<close>

definition dstep :: "cfg \<Rightarrow> nat \<Rightarrow> devev \<Rightarrow> dstate \<Rightarrow> dstate" where
  "dstep c now ev s = (case ev of
       DCut m \<Rightarrow> cut_step c now m s
     | DSelf i \<Rightarrow> self_cut c now i s
     | DLiftRoot rid tid sc ep w S pub la \<Rightarrow> lift_root c rid tid sc ep w S pub la s
     | DRetract k tid op \<Rightarrow> retract c now k tid op s
     | DLiftCC tid p \<Rightarrow> lift_cc c now tid p s
     | DLiftOwner tid \<Rightarrow> lift_owner c tid s
     | DApply tid \<Rightarrow> lift_apply c now tid s
     | DRenew n \<Rightarrow> s\<lparr>d_nonces := insert (n, now) (d_nonces s)\<rparr>
     | DLease L \<Rightarrow> lease_step c now L s
     | DNoop \<Rightarrow> s)"


section \<open>The log, the Command Center and the witnesses (CC 4.6 rule 4, CC 6.2)\<close>

fun weight :: "entry \<Rightarrow> nat" where
  "weight (ECut _ _ _ None _) = W_BCAST"
| "weight (ECut _ _ _ (Some _) _) = W_SINGLE"
| "weight (EConfirm _ _ _ sc _) = (if broad sc then W_BCAST else W_SINGLE)"
| "weight (EAttempt _ w _ _) = w"
| "weight _ = 0"

fun recent_cut :: "nat \<Rightarrow> nat \<Rightarrow> entry \<Rightarrow> bool" where
  "recent_cut k t (ECut k' i a sy sc) = (k' = k \<and> t < a + WINDOW)"
| "recent_cut k t _ = False"
  \<comment> \<open>CC 4.6 rule 4: every cut entry of the last 30 days counts, confirmed or not, lifted or not\<close>

fun win_cut :: "nat \<Rightarrow> nat \<Rightarrow> entry \<Rightarrow> bool" where
  "win_cut k w (ECut k' i a sy sc) = (k' = k \<and> w \<le> a \<and> a < w + WINDOW)"
| "win_cut k w _ = False"

definition wsum :: "(entry \<Rightarrow> bool) \<Rightarrow> entry list \<Rightarrow> nat" where
  "wsum P lg = sum_list (map weight (filter P lg))"

text \<open>CC 4.6 rule 4 and 6.1 rule 5: what a key is charged, per window: its cut and confirm entries
  (applied) and its refused attempts.\<close>
fun applied :: "nat \<Rightarrow> entry \<Rightarrow> bool" where
  "applied k (ECut k' _ _ _ _) = (k' = k)" | "applied k (EConfirm b _ _ _ _) = (b = k)" | "applied k _ = False"
fun refused :: "nat \<Rightarrow> entry \<Rightarrow> bool" where
  "refused k (EAttempt k' _ rf _) = (k' = k \<and> rf)" | "refused k _ = False"

definition spend :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> nat" where
  "spend k W a lg = wsum (\<lambda>e. applied k e \<and> a < e_at e + W) lg + wsum (\<lambda>e. refused k e \<and> a < e_at e + W) lg"

fun is_cert :: "nat \<Rightarrow> entry \<Rightarrow> bool" where
  "is_cert k (ECert k' _ _ _) = (k' = k)" | "is_cert k _ = False"

definition fcert :: "nat \<Rightarrow> entry list \<Rightarrow> nat option" where
  "fcert k lg = map_option e_at (find (is_cert k) lg)"
  \<comment> \<open>the time of the key's first certificate entry\<close>

definition probation :: "nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> bool" where
  "probation k a lg \<longleftrightarrow> k \<noteq> rootkey \<and> (\<exists>f. fcert k lg = Some f \<and> a < f + PROBATION)"

definition kbudget :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> nat" where
  "kbudget k B a lg = (if probation k a lg then B div PROB_DIV else B)"

definition key_ok :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> bool" where
  "key_ok k a w lg \<longleftrightarrow> w + spend k WINDOW a lg \<le> kbudget k BUDGET a lg
                        \<and> w + spend k YEAR a lg \<le> kbudget k BUDGET_YEAR a lg"
  \<comment> \<open>CC 6.2 rule 4: a cut or confirm entry is refused when, with the key's earlier cuts,
     confirmations and refused attempts in 30 or 365 days, it would pass the key's budget\<close>

definition log_first :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> bool" where
  "log_first k w a lg \<longleftrightarrow> lg \<noteq> [] \<and> last lg = EAttempt k w False a"
  \<comment> \<open>CC 6.1 rule 5: the request's attempt entry, accepted, comes first\<close>

fun gcount :: "entry \<Rightarrow> bool" where
  "gcount (ECut k _ _ _ _) = (k \<noteq> rootkey)" | "gcount (ERollout k _ _ _ _) = (k \<noteq> rootkey)"
| "gcount _ = False"

definition gsum :: "nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> nat" where
  "gsum g W a lg = sum_list (map (\<lambda>x. greach x g) (filter (\<lambda>x. gcount x \<and> a < e_at x + W) lg))"

definition gsizes :: "nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> nat set" where
  "gsizes g a lg = {n. \<exists>a'. ECensus g n a' \<in> set lg \<and> a \<le> a' + WINDOW}"

definition gsize :: "nat \<Rightarrow> nat \<Rightarrow> entry list \<Rightarrow> nat" where
  "gsize g a lg = Min (insert (gnow g a) (gsizes g a lg))"
  \<comment> \<open>CC 4.6 rule 10: a group's size is the smallest of its count now and its counts in the
     censuses of the last 30 days that list it\<close>

definition GROUP_MIN :: nat where "GROUP_MIN = 100"
  \<comment> \<open>CC 4.6 rule 10: a group of fewer than 100 devices has no group cap (rule 11.1 covers it)\<close>

definition gcap :: "nat \<Rightarrow> nat \<Rightarrow> nat" where
  "gcap pct n = pct * n div 100"

definition group_ok :: "entry \<Rightarrow> entry list \<Rightarrow> bool" where
  "group_ok e lg \<longleftrightarrow> (\<forall>g. GROUP_MIN \<le> gsize g (e_at e) lg \<longrightarrow>
       greach e g + gsum g DAY (e_at e) lg \<le> gcap PCT_DAY (gsize g (e_at e) lg)
     \<and> greach e g + gsum g WINDOW (e_at e) lg \<le> gcap PCT_MONTH (gsize g (e_at e) lg)
     \<and> greach e g + gsum g YEAR (e_at e) lg \<le> gcap PCT_YEAR (gsize g (e_at e) lg))"
  \<comment> \<open>CC 4.6 rule 10: no cut or step takes a group of 100 or more devices past its cap, from
     every key together\<close>

fun newc :: "nat \<Rightarrow> entry \<Rightarrow> bool" where
  "newc h (ECert _ h' nw _) = (nw \<and> h' = h)" | "newc h _ = False"
fun newany :: "entry \<Rightarrow> bool" where
  "newany (ECert _ _ nw _) = nw" | "newany _ = False"

definition halt_open :: "entry list \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "halt_open lg k i ah \<longleftrightarrow> (\<exists>p < length lg. lg ! p = EHalt k i ah \<and>
     (\<forall>q s a. p < q \<longrightarrow> q < length lg \<longrightarrow> lg ! q \<noteq> ERollout k i s True a))"
  \<comment> \<open>a halt of the cut that no step with a signed resume has followed\<close>

definition rollout_ok :: "entry list \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool \<Rightarrow> nat \<Rightarrow> bool" where
  "rollout_ok lg k i st res a \<longleftrightarrow> st \<in> {2, 3}
     \<and> (st = 2 \<longrightarrow> (\<exists>a0 sy sc. ECut k i a0 sy sc \<in> set lg \<and> a0 + HALF \<le> a))
     \<and> (st = 3 \<longrightarrow> (\<exists>r2 a2. ERollout k i 2 r2 a2 \<in> set lg \<and> a2 + HALF \<le> a))
     \<and> (\<forall>ah. halt_open lg k i ah \<longrightarrow> res \<and> ah + HALF \<le> a)"
  \<comment> \<open>CC 6.2 rule 9: step 2 at least 30 minutes after the cut was witnessed, step 3 at least 30
     minutes after step 2; after a halt the next step carries a resume signed by the cut's signer,
     at least 30 minutes after the halt\<close>

fun entry_ok :: "entry list \<Rightarrow> entry \<Rightarrow> bool" where
  "entry_ok lg (ECut k i a sy sc) =
     ((\<forall>a' sy' sc'. ECut k i a' sy' sc' \<notin> set lg)
      \<and> ((k \<in> AK \<or> k = rootkey) \<longrightarrow> key_ok k a (weight (ECut k i a sy sc)) lg
                                   \<and> log_first k (weight (ECut k i a sy sc)) a lg)
      \<and> (k \<noteq> rootkey \<longrightarrow> group_ok (ECut k i a sy sc) lg))"
| "entry_ok lg (EConfirm b k i sc a) =
     (b \<in> AK \<and> b \<noteq> rootkey \<and> b \<noteq> k \<and> (\<exists>a' sy. ECut k i a' sy sc \<in> set lg)
      \<and> key_ok b a (weight (EConfirm b k i sc a)) lg \<and> log_first b (weight (EConfirm b k i sc a)) a lg)"
| "entry_ok lg (ERestore rid tid sc ep w S a) = root_signs S"
| "entry_ok lg (ELift rid tid a) = (\<exists>sc ep w S a'. ERestore rid tid sc ep w S a' \<in> set lg \<and> a' + w \<le> a)"
| "entry_ok lg (EAttempt k w rf a) = True"
| "entry_ok lg (ECert k h nw a) = (nw = (fcert k lg = None) \<and>
     (nw \<longrightarrow> cntr (newc h) WINDOW e_at a lg < ISSUE_HOLDER \<and> cntr newany WINDOW e_at a lg < ISSUE_ALL))"
| "entry_ok lg (ECensus g n a) = True"
| "entry_ok lg (ERollout k i st res a) =
     (rollout_ok lg k i st res a \<and> (k \<noteq> rootkey \<longrightarrow> group_ok (ERollout k i st res a) lg))"
| "entry_ok lg (EHalt k i a) = True"
  \<comment> \<open>CC 6.2 rules 2 (IDs; a confirm names a cut entry by ID and exact scope from another
     signer), 3 (the wait), 4 (the limits on every attempt, root included, and issuance), 9 (steps);
     CC 4.6 rule 10 (the group caps, which rest on the Command Center's census and reach); an
     attempt entry is never refused for its weight\<close>

definition log_ok :: "nat \<Rightarrow> entry list \<Rightarrow> entry \<Rightarrow> bool" where
  "log_ok now lg e \<longleftrightarrow> e_at e = now \<and> (\<forall>x\<in>set lg. e_at x \<le> e_at e) \<and> entry_ok lg e"
  \<comment> \<open>CC 6.2 rule 5: the log stamps each entry's at; no entry earlier than the one before it\<close>

definition step_proved :: "entry list \<Rightarrow> msg \<Rightarrow> nat" where
  "step_proved lg m = (if m_step m \<in> {2, 3} \<and> (\<exists>a0 sy sc res a. ECut (m_signer m) (m_id m) a0 sy sc \<in> set lg
        \<and> ERollout (m_signer m) (m_id m) (m_step m) res a \<in> set lg \<and> a0 + (m_step m - 1) * HALF \<le> a)
     then m_step m else 1)"
  \<comment> \<open>rule 9.8: step 2 or 3 only with a rollout entry dated 30 or 60 minutes after the cut's entry\<close>

definition log_fix :: "entry list \<Rightarrow> devev \<Rightarrow> devev" where
  "log_fix lg ev = (case ev of
       DCut m \<Rightarrow> DCut (m\<lparr>m_logged := m_logged m \<and> (\<exists>a. ECut (m_signer m) (m_id m) a (m_system m) (m_scope m) \<in> set lg),
                        m_clogged := m_clogged m \<and> (\<exists>a ts tid. m_confirms m = Some tid
                                         \<and> EConfirm (m_signer m) ts tid (m_scope m) a \<in> set lg),
                        m_step := step_proved lg m\<rparr>)
     | DLiftRoot rid tid sc ep w S pub la \<Rightarrow>
         (if ERestore rid tid sc ep w S pub \<in> set lg \<and> ELift rid tid la \<in> set lg then ev else DNoop)
     | _ \<Rightarrow> ev)"
  \<comment> \<open>the system checks inclusion proofs itself (rules 10.2, 14): a proof verifies exactly when
     the entry is in the log\<close>

definition sys_step :: "nat \<Rightarrow> event \<Rightarrow> sys \<Rightarrow> sys" where
  "sys_step now e S = (case e of
       SAppend x \<Rightarrow> if log_ok now (s_log S) x then S\<lparr>s_log := s_log S @ [x]\<rparr> else S
     | SDeliver d ev \<Rightarrow> S\<lparr>s_dev := (s_dev S)(d := dstep (cfgs d) now (log_fix (s_log S) ev) (s_dev S d))\<rparr>)"

definition dinit :: dstate where
  "dinit = \<lparr>d_cuts = Map.empty, d_epoch = 0, d_seen = (\<lambda>_. {}), d_own = {}, d_lasting = [],
     d_unlogged = [], d_daily = [], d_rids = {}, d_stopped = False, d_nonces = {}, d_used = {},
     d_lease = None, d_ring = [], d_held = Map.empty, d_lifted = []\<rparr>"

definition sinit :: sys where "sinit = \<lparr>s_log = [], s_dev = (\<lambda>_. dinit)\<rparr>"

text \<open>All traces: any events, by anyone, at times that never go back.\<close>
inductive reach :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  init: "reach 0 sinit"
| step: "reach t S \<Longrightarrow> t \<le> t' \<Longrightarrow> reach t' (sys_step t' e S)"


section \<open>The device invariant\<close>

definition rec_ok :: "cfg \<Rightarrow> nat \<Rightarrow> (nat \<times> nat \<times> nat) list \<Rightarrow> nat \<Rightarrow> crec \<Rightarrow> bool" where
  "rec_ok c now L i r \<longleftrightarrow>
     r_kind r \<noteq> AutonomyStop
   \<and> ((broad (r_scope r) \<or> r_bcast r \<or> is_auth (r_role r)) \<longrightarrow> r_cat r \<noteq> Hard)
   \<and> r_wide r = (is_auth (r_role r) \<and> c_root c)
   \<and> (r_lasting r \<longrightarrow> r_wide r \<and> r_logged r \<and> (r_signer r, i, r_lasting_at r) \<in> set L)
   \<and> r_heard r \<le> now
   \<and> finite (r_confirmers r) \<and> r_veto r = card (r_confirmers r)
   \<and> r_confirmers r \<subseteq> {b. role_of c b = Some RAuth \<and> b \<noteq> r_signer r}
   \<and> (r_role r = RRoot \<longrightarrow> root_signs (r_shares r))
   \<and> (r_role r \<noteq> RSelf \<longrightarrow> role_of c (r_signer r) = Some (r_role r))
   \<and> (r_system r = None \<or> r_system r = Some (c_id c))"

definition one_unconf :: "dstate \<Rightarrow> bool" where
  "one_unconf s \<longleftrightarrow> (\<forall>i j ri rj. d_cuts s i = Some ri \<longrightarrow> d_cuts s j = Some rj \<longrightarrow>
       unconf_lasting ri \<longrightarrow> unconf_lasting rj \<longrightarrow> r_signer ri = r_signer rj \<longrightarrow> i = j)"

definition wins_ok :: "dstate \<Rightarrow> bool" where
  "wins_ok s \<longleftrightarrow> (\<forall>k w. win_cnt fst l_tm k w (d_lasting s) \<le> MAX_LASTING)
     \<and> (\<forall>w. cntw (\<lambda>_. True) WINDOW snd w (d_unlogged s) \<le> MAX_UNLOGGED)
     \<and> (\<forall>k w. win_cnt fst snd k w (d_daily s) \<le> MAX_DAILY)"

definition dinv :: "cfg \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> bool" where
  "dinv c now s \<longleftrightarrow> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> rec_ok c now (d_lasting s) i r)
     \<and> one_unconf s \<and> wins_ok s
     \<and> (\<forall>L \<tau>. d_lease s = Some (L, \<tau>) \<longrightarrow> ls_epoch L \<le> d_epoch s)
     \<and> finite (d_rids s)"

text \<open>The counting part of the device invariant: the ring and its caps, the unlogged slot, the steps,
  held Lifts and the Lifts that removed cuts.\<close>
definition rinv :: "cfg \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> bool" where
  "rinv c now s \<longleftrightarrow> ring_caps (d_ring s)
     \<and> (\<forall>x\<in>set (d_ring s). rtm x \<le> now)
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> counts (r_role r) \<longrightarrow> (\<exists>\<tau>. (r_signer r, i, \<tau>) \<in> set (d_ring s)))
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> (r_signer r, r_heard r) \<in> set (d_unlogged s))
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> broad (r_scope r) \<longrightarrow> r_role r \<noteq> ROwner \<longrightarrow>
          bucket (r_signer r) i (c_id c) < bp (r_step r))
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_confirmers r \<noteq> {} \<longrightarrow> r_wide r)
     \<and> (\<forall>i h r. d_held s i = Some (h, r) \<longrightarrow> h \<le> now \<and> r_confirmers r = {})
     \<and> (\<forall>x\<in>set (d_lifted s). lift_ok x)"

end


section \<open>Small lemmas\<close>

lemma length_filter_mono:
  "(\<forall>x\<in>set xs. P x \<longrightarrow> Q x) \<Longrightarrow> length (filter P xs) \<le> length (filter Q xs)"
  by (induct xs) auto

lemma win_cnt_append:
  assumes old: "\<forall>k w. win_cnt key tm k w xs \<le> B"
    and chk: "recent_cnt key tm (key y) (tm y) xs < B"
  shows "\<forall>k w. win_cnt key tm k w (xs @ [y]) \<le> B"
proof (intro allI)
  fix k w
  show "win_cnt key tm k w (xs @ [y]) \<le> B"
  proof (cases "key y = k \<and> w \<le> tm y \<and> tm y < w + WINDOW")
    case True
    have "length (filter (\<lambda>x. key x = k \<and> w \<le> tm x \<and> tm x < w + WINDOW) xs)
          \<le> length (filter (\<lambda>x. key x = key y \<and> tm y < tm x + WINDOW) xs)"
      using True by (intro length_filter_mono) auto
    then show ?thesis using True chk by (simp add: win_cnt_def recent_cnt_def)
  next
    case False
    then show ?thesis using old[rule_format, of k w] by (auto simp: win_cnt_def)
  qed
qed

lemma role_of_not_self: "role_of c k \<noteq> Some RSelf"
  by (simp add: role_of_def)

lemma role_of_auth: "role_of c k = Some RAuth \<Longrightarrow> c_auth c k \<noteq> None"
  by (auto simp: role_of_def split: if_splits)

lemma eff_cat_ok: "(broad sc \<or> bc \<or> is_auth ro) \<Longrightarrow> eff_cat ro sc bc ct \<noteq> Hard"
  by (simp add: eff_cat_def)

lemma cntw_append:
  assumes old: "\<forall>w. cntw P W tm w xs \<le> B"
    and chk: "P y \<Longrightarrow> cntr P W tm (tm y) xs < B"
  shows "\<forall>w. cntw P W tm w (xs @ [y]) \<le> B"
proof (intro allI)
  fix w
  show "cntw P W tm w (xs @ [y]) \<le> B"
  proof (cases "P y \<and> w \<le> tm y \<and> tm y < w + W")
    case True
    have "length (filter (\<lambda>x. P x \<and> w \<le> tm x \<and> tm x < w + W) xs)
          \<le> length (filter (\<lambda>x. P x \<and> tm y < tm x + W) xs)"
      using True by (intro length_filter_mono) auto
    then show ?thesis using True chk by (simp add: cntw_def cntr_def)
  next
    case False
    then show ?thesis using old[rule_format, of w] by (auto simp: cntw_def)
  qed
qed

lemma win_cnt_mono_list:
  "win_cnt key tm k w xs \<le> win_cnt key tm k w (xs @ ys)"
  by (simp add: win_cnt_def)


context heart
begin

lemma rec_ok_mono:
  "rec_ok c now L i r \<Longrightarrow> set L \<subseteq> set L' \<Longrightarrow> now \<le> now' \<Longrightarrow> rec_ok c now' L' i r"
  by (auto simp: rec_ok_def)

lemma unconf_in_force:
  "r_wide r = (is_auth (r_role r) \<and> c_root c) \<Longrightarrow> unconf_lasting r \<Longrightarrow> in_force c now r"
  by (auto simp: unconf_lasting_def in_force_def lapses_def is_auth_def)

lemma dinv_time: "dinv c now s \<Longrightarrow> now \<le> now' \<Longrightarrow> dinv c now' s"
  unfolding dinv_def by (meson order_refl rec_ok_mono)


subsection \<open>Each step keeps the invariant\<close>

lemma dinv_add_cut:
  assumes inv: "dinv c now s"
    and ro: "role_of c (m_signer m) = Some ro" and v: "valid_cut c m ro"
    and k: "m_kind m \<noteq> AutonomyStop"
    and old: "\<not> (\<exists>r. d_cuts s (m_id m) = Some r \<and> in_force c now r)"
    and la: "la \<Longrightarrow> lg \<and> is_auth ro \<and> c_root c \<and> lasting_ok c now (m_signer m) s"
  shows "dinv c now (add_cut c now m ro lg la s)"
proof -
  let ?s' = "add_cut c now m ro lg la s"
  let ?r = "mk_rec c now m ro lg la"
  have L: "set (d_lasting s) \<subseteq> set (d_lasting ?s')" by (auto simp: add_cut_def)
  have recs: "\<forall>i r. d_cuts ?s' i = Some r \<longrightarrow> rec_ok c now (d_lasting ?s') i r"
  proof (intro allI impI)
    fix i r assume h: "d_cuts ?s' i = Some r"
    show "rec_ok c now (d_lasting ?s') i r"
    proof (cases "i = m_id m")
      case True
      then have r: "r = ?r" using h by (simp add: add_cut_def)
      have ns: "ro \<noteq> RSelf" using ro role_of_not_self by auto
      show ?thesis using r ns ro v k la True
        by (auto simp: rec_ok_def mk_rec_def add_cut_def valid_cut_def eff_cat_def)
    next
      case False
      then have "d_cuts s i = Some r" using h by (simp add: add_cut_def)
      then show ?thesis using inv L by (auto simp: dinv_def intro: rec_ok_mono)
    qed
  qed
  have one: "one_unconf ?s'"
    unfolding one_unconf_def
  proof (intro allI impI)
    fix i j ri rj
    assume hi: "d_cuts ?s' i = Some ri" and hj: "d_cuts ?s' j = Some rj"
      and ui: "unconf_lasting ri" and uj: "unconf_lasting rj" and sg: "r_signer ri = r_signer rj"
    show "i = j"
    proof (cases "i = m_id m"; cases "j = m_id m")
      assume "i = m_id m" "j = m_id m" then show ?thesis by simp
    next
      assume a: "i = m_id m" "j \<noteq> m_id m"
      then have "ri = ?r" "d_cuts s j = Some rj" using hi hj by (auto simp: add_cut_def)
      moreover have "rec_ok c now (d_lasting s) j rj" using inv \<open>d_cuts s j = Some rj\<close> by (auto simp: dinv_def)
      ultimately show ?thesis using ui uj sg la unconf_in_force[of rj c now]
        by (auto simp: mk_rec_def unconf_lasting_def lasting_ok_def rec_ok_def)
    next
      assume a: "i \<noteq> m_id m" "j = m_id m"
      then have "rj = ?r" "d_cuts s i = Some ri" using hi hj by (auto simp: add_cut_def)
      moreover have "rec_ok c now (d_lasting s) i ri" using inv \<open>d_cuts s i = Some ri\<close> by (auto simp: dinv_def)
      ultimately show ?thesis using ui uj sg la unconf_in_force[of ri c now]
        by (auto simp: mk_rec_def unconf_lasting_def lasting_ok_def rec_ok_def)
    next
      assume a: "i \<noteq> m_id m" "j \<noteq> m_id m"
      then have "d_cuts s i = Some ri" "d_cuts s j = Some rj" using hi hj by (auto simp: add_cut_def)
      then show ?thesis using inv ui uj sg by (auto simp: dinv_def one_unconf_def)
    qed
  qed
  have wins: "wins_ok ?s'"
  proof (cases la)
    case True
    then have "recent_cnt fst l_tm (m_signer m) now (d_lasting s) < MAX_LASTING"
      using la by (simp add: lasting_ok_def)
    then have "\<forall>k w. win_cnt fst l_tm k w (d_lasting s @ [(m_signer m, m_id m, now)]) \<le> MAX_LASTING"
      using inv by (intro win_cnt_append) (auto simp: dinv_def wins_ok_def)
    then show ?thesis using inv True by (simp add: dinv_def wins_ok_def add_cut_def)
  next
    case False
    then show ?thesis using inv by (simp add: dinv_def wins_ok_def add_cut_def)
  qed
  show ?thesis using recs one wins inv
    by (auto simp: dinv_def add_cut_def le_SucI)
qed

lemma dinv_unlogged:
  assumes "dinv c now s" "cntr (\<lambda>_. True) WINDOW snd now (d_unlogged s) < MAX_UNLOGGED"
  shows "dinv c now (s\<lparr>d_unlogged := d_unlogged s @ [(k, now)]\<rparr>)"
proof -
  have "\<forall>w. cntw (\<lambda>_. True) WINDOW snd w (d_unlogged s @ [(k, now)]) \<le> MAX_UNLOGGED"
    using assms by (intro cntw_append) (auto simp: dinv_def wins_ok_def)
  then show ?thesis using assms(1) by (simp add: dinv_def wins_ok_def one_unconf_def)
qed

lemma dinv_daily:
  assumes "dinv c now s" "recent_cnt fst snd k now (d_daily s) < MAX_DAILY"
  shows "dinv c now (s\<lparr>d_daily := d_daily s @ [(k, now)]\<rparr>)"
proof -
  have "\<forall>k' w. win_cnt fst snd k' w (d_daily s @ [(k, now)]) \<le> MAX_DAILY"
    using assms by (intro win_cnt_append) (auto simp: dinv_def wins_ok_def)
  then show ?thesis using assms(1) by (simp add: dinv_def wins_ok_def one_unconf_def)
qed

lemma add_cut_unlogged [simp]: "d_unlogged (add_cut c now m ro lg la s) = d_unlogged s"
  and add_cut_daily [simp]: "d_daily (add_cut c now m ro lg la s) = d_daily s"
  by (simp_all add: add_cut_def)

lemma admit_split:
  "Q s \<Longrightarrow> Q s' \<Longrightarrow> Q (s'\<lparr>d_ring := d_ring s @ [(m_signer m, m_id m, now)]\<rparr>) \<Longrightarrow> Q (admit c now m ro s s')"
  by (simp add: admit_def)

lemma dinv_ring [simp]: "dinv c now (s\<lparr>d_ring := X\<rparr>) = dinv c now s"
  by (simp add: dinv_def one_unconf_def wins_ok_def)

lemma dinv_admit: "dinv c now s \<Longrightarrow> dinv c now s' \<Longrightarrow> dinv c now (admit c now m ro s s')"
  by (rule admit_split) simp_all

lemma dinv_new_wide:
  assumes "dinv c now s" "role_of c (m_signer m) = Some ro" "valid_cut c m ro"
    "m_kind m \<noteq> AutonomyStop" "\<not> (\<exists>r. d_cuts s (m_id m) = Some r \<and> in_force c now r)"
    "is_auth ro" "c_root c"
  shows "dinv c now (new_wide c now m ro s)"
proof -
  have a: "dinv c now (add_cut c now m ro True (lasting_ok c now (m_signer m) s) s)"
    using assms by (intro dinv_add_cut) auto
  have b: "dinv c now (add_cut c now m ro False False s)"
    using assms by (intro dinv_add_cut) auto
  have b': "cntr (\<lambda>_. True) WINDOW snd now (d_unlogged s) < MAX_UNLOGGED \<Longrightarrow>
      dinv c now ((add_cut c now m ro False False s)\<lparr>d_unlogged := d_unlogged s @ [(m_signer m, now)]\<rparr>)"
    using dinv_unlogged[OF b, of "m_signer m"] by simp
  show ?thesis using assms(1) a b' by (auto simp: new_wide_def intro!: dinv_admit)
qed

lemma dinv_new_plain:
  assumes "dinv c now s" "role_of c (m_signer m) = Some ro" "valid_cut c m ro"
    "m_kind m \<noteq> AutonomyStop" "\<not> (\<exists>r. d_cuts s (m_id m) = Some r \<and> in_force c now r)"
  shows "dinv c now (new_plain c now m ro s)"
proof -
  have b: "dinv c now (add_cut c now m ro False False s)"
    using assms by (intro dinv_add_cut) auto
  have b': "recent_cnt fst snd (m_signer m) now (d_daily s) < MAX_DAILY \<Longrightarrow>
      dinv c now ((add_cut c now m ro False False s)\<lparr>d_daily := d_daily s @ [(m_signer m, now)]\<rparr>)"
    using dinv_daily[OF b, of "m_signer m"] by simp
  show ?thesis using assms(1) b b' by (auto simp: new_plain_def intro!: dinv_admit)
qed

lemma dinv_fresh:
  assumes "dinv c now s" "role_of c (m_signer m) = Some ro" "valid_cut c m ro" "m_kind m \<noteq> AutonomyStop"
  shows "dinv c now (fresh_cut c now m ro s)"
  using assms dinv_new_wide dinv_new_plain by (auto simp: fresh_cut_def)

lemma dinv_upgrade:
  assumes inv: "dinv c now s" and r: "d_cuts s (m_id m) = Some r" and sg: "r_signer r = m_signer m"
    and w: "r_wide r"
  shows "dinv c now (upgrade c now m s r)"
proof (cases "lasting_ok c now (m_signer m) s")
  case False then show ?thesis using inv by (simp add: upgrade_def)
next
  case ok: True
  let ?r' = "r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>"
  let ?s' = "s\<lparr>d_cuts := (d_cuts s)(m_id m \<mapsto> ?r'), d_lasting := d_lasting s @ [(m_signer m, m_id m, now)]\<rparr>"
  have eq: "upgrade c now m s r = ?s'" using ok by (simp add: upgrade_def)
  have rr: "rec_ok c now (d_lasting s) (m_id m) r" using inv r by (auto simp: dinv_def)
  have recs: "\<forall>i x. d_cuts ?s' i = Some x \<longrightarrow> rec_ok c now (d_lasting ?s') i x"
  proof (intro allI impI)
    fix i x assume h: "d_cuts ?s' i = Some x"
    show "rec_ok c now (d_lasting ?s') i x"
    proof (cases "i = m_id m")
      case True then have "x = ?r'" using h by simp
      then show ?thesis using rr w sg True by (auto simp: rec_ok_def)
    next
      case False then have "d_cuts s i = Some x" using h by simp
      then have "rec_ok c now (d_lasting s) i x" using inv by (auto simp: dinv_def)
      then show ?thesis by (rule rec_ok_mono) auto
    qed
  qed
  have one: "one_unconf ?s'"
    unfolding one_unconf_def
  proof (intro allI impI)
    fix i j ri rj
    assume hi: "d_cuts ?s' i = Some ri" and hj: "d_cuts ?s' j = Some rj"
      and ui: "unconf_lasting ri" and uj: "unconf_lasting rj" and sgg: "r_signer ri = r_signer rj"
    have other: "\<And>j rj. j \<noteq> m_id m \<Longrightarrow> d_cuts s j = Some rj \<Longrightarrow> unconf_lasting rj \<Longrightarrow> r_signer rj = m_signer m \<Longrightarrow> False"
    proof -
      fix j rj assume a: "j \<noteq> m_id m" "d_cuts s j = Some rj" "unconf_lasting rj" "r_signer rj = m_signer m"
      have "rec_ok c now (d_lasting s) j rj" using inv a by (auto simp: dinv_def)
      then have "in_force c now rj" using a unconf_in_force[of rj c now] by (auto simp: rec_ok_def)
      then show False using ok a by (auto simp: lasting_ok_def)
    qed
    show "i = j"
    proof (cases "i = m_id m"; cases "j = m_id m")
      assume "i = m_id m" "j = m_id m" then show ?thesis by simp
    next
      assume a: "i = m_id m" "j \<noteq> m_id m"
      then have "ri = ?r'" "d_cuts s j = Some rj" using hi hj by auto
      then show ?thesis using other[of j rj] a uj sgg sg by auto
    next
      assume a: "i \<noteq> m_id m" "j = m_id m"
      then have "rj = ?r'" "d_cuts s i = Some ri" using hi hj by auto
      then show ?thesis using other[of i ri] a ui sgg sg by auto
    next
      assume a: "i \<noteq> m_id m" "j \<noteq> m_id m"
      then have "d_cuts s i = Some ri" "d_cuts s j = Some rj" using hi hj by auto
      then show ?thesis using inv ui uj sgg by (auto simp: dinv_def one_unconf_def)
    qed
  qed
  have "recent_cnt fst l_tm (m_signer m) now (d_lasting s) < MAX_LASTING"
    using ok by (simp add: lasting_ok_def)
  then have "\<forall>k w. win_cnt fst l_tm k w (d_lasting s @ [(m_signer m, m_id m, now)]) \<le> MAX_LASTING"
    using inv by (intro win_cnt_append) (auto simp: dinv_def wins_ok_def)
  then have wins: "wins_ok ?s'" using inv by (simp add: dinv_def wins_ok_def)
  show ?thesis unfolding eq using recs one wins inv by (simp add: dinv_def)
qed

lemma dinv_seen:
  assumes inv: "dinv c now s" and ro: "role_of c (m_signer m) = Some ro" and v: "valid_cut c m ro"
    and k: "m_kind m \<noteq> AutonomyStop"
  shows "dinv c now (seen_cut c now m ro s)"
proof (cases "d_cuts s (m_id m)")
  case None then show ?thesis using inv by (simp add: seen_cut_def)
next
  case (Some r)
  show ?thesis
  proof (cases "m_logged m \<and> same_signal r m \<and> r_wide r \<and> \<not> r_logged r \<and> \<not> r_over r")
    case False then show ?thesis using inv Some by (auto simp: seen_cut_def)
  next
    case c1: True
    have rr: "rec_ok c now (d_lasting s) (m_id m) r" using inv Some by (auto simp: dinv_def)
    have ror: "ro = r_role r" "is_auth ro" "c_root c"
      using rr c1 ro by (auto simp: rec_ok_def same_signal_def is_auth_def)
    show ?thesis
    proof (cases "in_force c now r")
      case True
      then show ?thesis using c1 Some inv dinv_upgrade[of c now s m r]
        by (simp add: seen_cut_def same_signal_def)
    next
      case False
      have "dinv c now (add_cut c now m ro True (lasting_ok c now (m_signer m) s) s)"
        using inv ro v k False Some ror by (intro dinv_add_cut) auto
      then show ?thesis using c1 Some False inv by (simp add: seen_cut_def dinv_admit)
    qed
  qed
qed

lemma dinv_normal:
  assumes "dinv c now s" "role_of c (m_signer m) = Some ro" "valid_cut c m ro" "m_kind m \<noteq> AutonomyStop"
  shows "dinv c now (normal_cut c now m ro s)"
  using assms dinv_seen dinv_fresh by (simp add: normal_cut_def)

lemma dinv_seen_only:
  "dinv c now s \<Longrightarrow> dinv c now (s\<lparr>d_seen := X\<rparr>)"
  by (simp add: dinv_def one_unconf_def wins_ok_def)

lemma dinv_confirm:
  assumes inv: "dinv c now s" and ro: "role_of c (m_signer m) = Some ro" and v: "valid_cut c m ro"
    and k: "m_kind m \<noteq> AutonomyStop"
  shows "dinv c now (confirm_cut c now m ro tid s)"
proof (cases "d_cuts s tid")
  case None then show ?thesis using assms dinv_normal by (simp add: confirm_cut_def)
next
  case (Some tr)
  show ?thesis
  proof (cases "in_force c now tr")
    case False then show ?thesis using assms Some dinv_normal by (simp add: confirm_cut_def)
  next
    case fr: True
    show ?thesis
    proof (cases "ro = RAuth \<and> r_wide tr \<and> m_clogged m \<and> m_scope m = r_scope tr
                \<and> m_signer m \<noteq> r_signer tr \<and> m_kind m = BrainOff \<and> m_id m \<notin> d_seen s (m_signer m)")
      case False then show ?thesis using inv Some fr by (auto simp: confirm_cut_def)
    next
      case c1: True
      show ?thesis
      proof (cases "m_signer m \<in> r_confirmers tr")
        case True then show ?thesis using inv Some fr c1 dinv_seen_only by (simp add: confirm_cut_def)
      next
        case nin: False
        let ?tr' = "tr\<lparr>r_veto := Suc (r_veto tr), r_confirmers := insert (m_signer m) (r_confirmers tr)\<rparr>"
        let ?s' = "s\<lparr>d_cuts := (d_cuts s)(tid \<mapsto> ?tr'), d_epoch := Suc (d_epoch s),
                     d_seen := (d_seen s)(m_signer m := insert (m_id m) (d_seen s (m_signer m)))\<rparr>"
        have eq: "confirm_cut c now m ro tid s = ?s'" using Some fr c1 nin by (simp add: confirm_cut_def)
        have rr: "rec_ok c now (d_lasting s) tid tr" using inv Some by (auto simp: dinv_def)
        have recs: "\<forall>i x. d_cuts ?s' i = Some x \<longrightarrow> rec_ok c now (d_lasting ?s') i x"
        proof (intro allI impI)
          fix i x assume h: "d_cuts ?s' i = Some x"
          show "rec_ok c now (d_lasting ?s') i x"
          proof (cases "i = tid")
            case True then have "x = ?tr'" using h by simp
            then show ?thesis using rr c1 nin ro True by (auto simp: rec_ok_def)
          next
            case False then have "d_cuts s i = Some x" using h by simp
            then show ?thesis using inv by (auto simp: dinv_def)
          qed
        qed
        have one: "one_unconf ?s'"
          using inv unfolding dinv_def one_unconf_def
          by (auto simp: unconf_lasting_def split: if_splits)
        show ?thesis unfolding eq using recs one inv by (auto simp: dinv_def wins_ok_def le_SucI)
      qed
    qed
  qed
qed

lemma dinv_astop: "dinv c now s \<Longrightarrow> dinv c now (astop c m ro s)"
  by (simp add: astop_def dinv_def one_unconf_def wins_ok_def)

lemma dinv_cut_step: "dinv c now s \<Longrightarrow> dinv c now (cut_step c now m s)"
  using dinv_astop dinv_normal dinv_confirm
  by (auto simp: cut_step_def split: option.splits)

lemma dinv_remove: "dinv c now s \<Longrightarrow> dinv c now (remove_cut tid s)"
  by (auto simp: remove_cut_def dinv_def one_unconf_def wins_ok_def)

lemma dinv_self: "dinv c now s \<Longrightarrow> dinv c now (self_cut c now i s)"
  unfolding self_cut_def
  by (auto simp: dinv_def one_unconf_def wins_ok_def self_rec_def rec_ok_def unconf_lasting_def
                 is_auth_def le_SucI)

lemma dinv_lift_root: "dinv c now s \<Longrightarrow> dinv c now (lift_root c rid tid sc ep w S pub la s)"
  by (auto simp: lift_root_def dinv_def one_unconf_def wins_ok_def split: option.splits)

lemma dinv_hold: "dinv c now s \<Longrightarrow> dinv c now (hold now' tid r s)"
  by (simp add: hold_def dinv_def one_unconf_def wins_ok_def)

lemma dinv_apply: "dinv c now s \<Longrightarrow> dinv c now (lift_apply c now tid s)"
  by (auto simp: lift_apply_def dinv_def one_unconf_def wins_ok_def split: option.splits)

lemma dinv_owner: "dinv c now s \<Longrightarrow> dinv c now (lift_owner c tid s)"
  by (auto simp: lift_owner_def dinv_def one_unconf_def wins_ok_def split: option.splits)

lemma dinv_lease: "dinv c now s \<Longrightarrow> dinv c now (lease_step c now L s)"
  by (auto simp: lease_step_def dinv_def one_unconf_def wins_ok_def lease_ok_def)

lemma dinv_dstep: "dinv c now s \<Longrightarrow> dinv c now (dstep c now ev s)"
  unfolding dstep_def
  by (cases ev) (auto simp: dinv_cut_step dinv_self dinv_lift_root dinv_lease dinv_apply dinv_owner
      retract_def lift_cc_def dinv_hold split: option.splits,
      auto simp: dinv_def one_unconf_def wins_ok_def)


subsection \<open>Where a logged record comes from\<close>

definition origin :: "msg \<Rightarrow> dstate \<Rightarrow> dstate \<Rightarrow> bool" where
  "origin m s s' \<longleftrightarrow> (\<forall>i r'. d_cuts s' i = Some r' \<longrightarrow> r_logged r' \<longrightarrow>
      (\<exists>r. d_cuts s i = Some r \<and> r_logged r \<and> r_signer r = r_signer r' \<and> r_system r = r_system r')
    \<or> (m_logged m \<and> m_id m = i \<and> m_signer m = r_signer r' \<and> m_system m = r_system r'))"

lemma origin_refl: "origin m s s"
  by (auto simp: origin_def)

lemma origin_add_cut: "(lg \<Longrightarrow> m_logged m) \<Longrightarrow> origin m s (add_cut c now m ro lg la s)"
  by (auto simp: origin_def add_cut_def mk_rec_def)

lemma origin_cut_step: "origin m s (cut_step c now m s)"
proof -
  have nw: "\<And>ro. origin m s (new_wide c now m ro s)"
    by (auto simp: new_wide_def admit_def origin_refl intro: origin_add_cut
             simp del: add_cut_unlogged, auto simp: origin_def add_cut_def mk_rec_def)
  have np: "\<And>ro. origin m s (new_plain c now m ro s)"
    by (auto simp: new_plain_def admit_def origin_refl,
        auto simp: origin_def add_cut_def mk_rec_def)
  have fr: "\<And>ro. origin m s (fresh_cut c now m ro s)"
    using nw np by (auto simp: fresh_cut_def origin_refl)
  have se: "\<And>ro. origin m s (seen_cut c now m ro s)"
    by (auto simp: seen_cut_def upgrade_def admit_def origin_refl split: option.splits,
        auto simp: origin_def add_cut_def mk_rec_def same_signal_def)
  have no: "\<And>ro. origin m s (normal_cut c now m ro s)"
    using fr se by (simp add: normal_cut_def)
  have co: "\<And>ro tid. origin m s (confirm_cut c now m ro tid s)"
    using no by (auto simp: confirm_cut_def origin_refl split: option.splits,
        auto simp: origin_def)
  show ?thesis
    using no co by (auto simp: cut_step_def astop_def origin_refl split: option.splits,
        auto simp: origin_def)
qed

lemma dstep_logged:
  assumes "d_cuts (dstep c now ev s) i = Some r'" "r_logged r'"
  shows "(\<exists>r. d_cuts s i = Some r \<and> r_logged r \<and> r_signer r = r_signer r' \<and> r_system r = r_system r')
       \<or> (\<exists>m. ev = DCut m \<and> m_logged m \<and> m_id m = i \<and> m_signer m = r_signer r' \<and> m_system m = r_system r')"
proof (cases ev)
  case (DCut m)
  then show ?thesis using assms origin_cut_step[of m s c now] by (auto simp: dstep_def origin_def)
qed (use assms in \<open>auto simp: dstep_def self_cut_def self_rec_def lift_root_def retract_def lift_cc_def
       lift_owner_def remove_cut_def lease_step_def hold_def lift_apply_def split: option.splits if_splits\<close>)



subsection \<open>Part 1: a cut only takes away\<close>

definition keeps_lease :: "dstate \<Rightarrow> dstate \<Rightarrow> bool" where
  "keeps_lease s s' \<longleftrightarrow> d_lease s' = d_lease s \<and> d_nonces s' = d_nonces s \<and> d_used s' = d_used s
     \<and> (d_stopped s \<longrightarrow> d_stopped s')"

text \<open>After a cut step, either the epoch went up (so the held lease is fenced off, rule 3.2) or
  every cut in force before is still in force, with the same kind.\<close>
definition only_more :: "cfg \<Rightarrow> nat \<Rightarrow> dstate \<Rightarrow> dstate \<Rightarrow> bool" where
  "only_more c now s s' \<longleftrightarrow> keeps_lease s s' \<and>
     (d_epoch s' = Suc (d_epoch s) \<or>
      (d_epoch s' = d_epoch s \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> in_force c now r \<longrightarrow>
          (\<exists>r'. d_cuts s' i = Some r' \<and> in_force c now r' \<and> r_kind r' = r_kind r))))"

lemma om_refl: "only_more c now s s"
  by (auto simp: only_more_def keeps_lease_def)

lemma om_add: "only_more c now s (add_cut c now m ro lg la s)"
  by (simp add: only_more_def keeps_lease_def add_cut_def)

lemma om_new_wide: "only_more c now s (new_wide c now m ro s)"
  by (auto simp: new_wide_def admit_def only_more_def keeps_lease_def add_cut_def)

lemma om_new_plain: "only_more c now s (new_plain c now m ro s)"
  by (auto simp: new_plain_def admit_def only_more_def keeps_lease_def add_cut_def)

lemma om_fresh: "only_more c now s (fresh_cut c now m ro s)"
  by (auto simp: fresh_cut_def om_new_wide om_new_plain om_refl)

lemma om_upgrade:
  assumes "d_cuts s (m_id m) = Some r"
  shows "only_more c now s (upgrade c now m s r)"
proof (cases "lasting_ok c now (m_signer m) s")
  case False then show ?thesis by (simp add: upgrade_def om_refl)
next
  case True
  let ?r' = "r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>"
  have f: "in_force c now r \<Longrightarrow> in_force c now ?r'" by (auto simp: in_force_def lapses_def)
  show ?thesis using True assms f
    by (auto simp: upgrade_def only_more_def keeps_lease_def)
qed

lemma om_seen: "only_more c now s (seen_cut c now m ro s)"
  by (auto simp: seen_cut_def admit_def om_upgrade om_refl split: option.splits,
      auto simp: only_more_def keeps_lease_def add_cut_def)

lemma om_normal: "only_more c now s (normal_cut c now m ro s)"
  by (simp add: normal_cut_def om_seen om_fresh)

lemma om_confirm: "only_more c now s (confirm_cut c now m ro tid s)"
  by (auto simp: confirm_cut_def om_normal om_refl split: option.splits,
      auto simp: only_more_def keeps_lease_def)

lemma om_astop: "only_more c now s (astop c m ro s)"
  by (auto simp: astop_def only_more_def keeps_lease_def)

lemma om_cut_step: "only_more c now s (cut_step c now m s)"
  by (auto simp: cut_step_def om_refl om_astop om_normal om_confirm split: option.splits)

lemma only_more_lowers:
  assumes inv: "dinv c now s" and om: "only_more c now s s'" and mc: "may_consult c s' now mo u"
  shows "may_consult c s now mo u"
proof -
  obtain L \<tau> where l: "d_lease s' = Some (L, \<tau>)" "ls_epoch L = d_epoch s'" "now < \<tau> + ls_len L"
      "mo \<in> ls_models L" "u \<in> ls_uses L"
    and nc: "\<not> (\<exists>i r. d_cuts s' i = Some r \<and> in_force c now r \<and> covers r mo u)"
    using mc by (auto simp: may_consult_def)
  have ls: "d_lease s = Some (L, \<tau>)" using om l by (simp add: only_more_def keeps_lease_def)
  have le: "ls_epoch L \<le> d_epoch s" using inv ls by (auto simp: dinv_def)
  show ?thesis
  proof (cases "d_epoch s' = Suc (d_epoch s)")
    case True then show ?thesis using l le by simp
  next
    case False
    then have eq: "d_epoch s' = d_epoch s"
      and keep: "\<forall>i r. d_cuts s i = Some r \<longrightarrow> in_force c now r \<longrightarrow>
          (\<exists>r'. d_cuts s' i = Some r' \<and> in_force c now r' \<and> r_kind r' = r_kind r)"
      using om by (auto simp: only_more_def)
    have "\<not> (\<exists>i r. d_cuts s i = Some r \<and> in_force c now r \<and> covers r mo u)"
    proof
      assume "\<exists>i r. d_cuts s i = Some r \<and> in_force c now r \<and> covers r mo u"
      then obtain i r where "d_cuts s i = Some r" "in_force c now r" "covers r mo u" by blast
      then obtain r' where r': "d_cuts s' i = Some r'" "in_force c now r'" "r_kind r' = r_kind r"
        using keep by blast
      have "covers r' mo u" using \<open>covers r mo u\<close> r'(3) by (simp add: covers_def)
      then show False using nc r'(1,2) by blast
    qed
    then show ?thesis using ls l eq by (auto simp: may_consult_def)
  qed
qed

lemma keeps_lease_ok:
  "keeps_lease s s' \<Longrightarrow> lease_ok c s' now L \<Longrightarrow> lease_ok c s now (L\<lparr>ls_epoch := d_epoch s\<rparr>)"
  by (simp add: keeps_lease_def lease_ok_def)


subsection \<open>The log invariant (Part 4)\<close>

lemma wsum_append: "wsum P (xs @ [x]) = wsum P xs + (if P x then weight x else 0)"
  by (simp add: wsum_def)

lemma wsum_mono: "(\<forall>x\<in>set xs. P x \<longrightarrow> Q x) \<Longrightarrow> wsum P xs \<le> wsum Q xs"
  by (induct xs) (auto simp: wsum_def)

lemma recent_le_spend: "wsum (recent_cut k a) lg \<le> spend k WINDOW a lg"
proof -
  have "wsum (recent_cut k a) lg \<le> wsum (\<lambda>e. applied k e \<and> a < e_at e + WINDOW) lg"
  proof (rule wsum_mono, intro ballI impI)
    fix e assume "recent_cut k a e"
    then show "applied k e \<and> a < e_at e + WINDOW" by (cases e) auto
  qed
  then show ?thesis by (simp add: spend_def)
qed

lemma kbudget_le: "kbudget k B a lg \<le> B"
  by (simp add: kbudget_def)

definition log_inv :: "entry list \<Rightarrow> bool" where
  "log_inv lg \<longleftrightarrow> (\<forall>k w. (k \<in> AK \<or> k = rootkey) \<longrightarrow> wsum (win_cut k w) lg \<le> BUDGET)"

lemma log_inv_append:
  assumes inv: "log_inv lg" and ok: "log_ok now lg x"
  shows "log_inv (lg @ [x])"
  unfolding log_inv_def
proof (intro allI impI)
  fix k w assume k: "k \<in> AK \<or> k = rootkey"
  have old: "wsum (win_cut k w) lg \<le> BUDGET" using inv k unfolding log_inv_def by blast
  show "wsum (win_cut k w) (lg @ [x]) \<le> BUDGET"
  proof (cases "win_cut k w x")
    case False then show ?thesis using old by (simp add: wsum_append)
  next
    case True
    then obtain i a sy sc where x: "x = ECut k i a sy sc" "w \<le> a" "a < w + WINDOW"
      by (cases x) auto
    have ko: "key_ok k a (weight x) lg" using ok k x by (auto simp: log_ok_def)
    have chk: "weight x + wsum (recent_cut k a) lg \<le> BUDGET"
      using ko recent_le_spend[of k a lg] kbudget_le[of k BUDGET a lg] by (simp add: key_ok_def)
    have m2: "wsum (win_cut k w) lg \<le> wsum (recent_cut k a) lg"
    proof (rule wsum_mono, intro ballI impI)
      fix e assume "e \<in> set lg" and we: "win_cut k w e"
      show "recent_cut k a e"
      proof (cases e)
        case (ECut k'' i' a' sy' sc')
        then show ?thesis using we x(3) by auto
      qed (use we in auto)
    qed
    show ?thesis using True m2 chk by (simp add: wsum_append)
  qed
qed

fun is_bc :: "entry \<Rightarrow> bool" where
  "is_bc (ECut _ _ _ None _) = True" | "is_bc _ = False"
fun is_sg :: "entry \<Rightarrow> bool" where
  "is_sg (ECut _ _ _ (Some _) _) = True" | "is_sg _ = False"

lemma win_cut_kind:
  assumes "win_cut k w e"
  shows "(is_bc e \<and> weight e = W_BCAST \<and> \<not> is_sg e) \<or> (is_sg e \<and> weight e = W_SINGLE \<and> \<not> is_bc e)"
proof (cases e)
  case (ECut k' i a sy sc) then show ?thesis by (cases sy) auto
qed (use assms in auto)

lemma wsum_split:
  "wsum (win_cut k w) xs = W_BCAST * length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) xs)
                           + W_SINGLE * length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) xs)"
proof (induct xs)
  case Nil then show ?case by (simp add: wsum_def)
next
  case (Cons x xs)
  then show ?case using win_cut_kind[of k w x] by (auto simp: wsum_def)
qed

lemma log_counts:
  fixes w :: nat
  assumes "log_inv lg" "k \<in> AK \<or> k = rootkey"
  defines "nb \<equiv> length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) lg)"
    and "ns \<equiv> length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) lg)"
  shows "nb \<le> 1 \<and> ns \<le> 100 \<and> (nb = 1 \<longrightarrow> ns = 0)"
  \<comment> \<open>CC 4.6 rule 4: one broadcast (100 / 100) or 100 single devices (100 / 1)\<close>
proof -
  have "wsum (win_cut k w) lg \<le> BUDGET" using assms(1,2) unfolding log_inv_def by blast
  then have "W_BCAST * nb + W_SINGLE * ns \<le> BUDGET"
    using wsum_split[of k w lg] by (simp add: nb_def ns_def)
  then have "100 * nb + ns \<le> 100" by (simp add: W_BCAST_def W_SINGLE_def BUDGET_def)
  then show ?thesis by auto
qed


subsection \<open>The system invariant over every trace\<close>

definition link :: "sys \<Rightarrow> bool" where
  "link S \<longleftrightarrow> (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_logged r \<longrightarrow>
       (\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log S)))"

definition sinv :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "sinv t S \<longleftrightarrow> (\<forall>d. dinv (cfgs d) t (s_dev S d)) \<and> link S \<and> log_inv (s_log S)"

lemma sinv_init: "sinv 0 sinit"
  by (simp add: sinv_def sinit_def dinit_def dinv_def one_unconf_def wins_ok_def win_cnt_def cntw_def
      link_def log_inv_def wsum_def)

lemma log_fix_cut:
  "log_fix lg ev = DCut m' \<Longrightarrow> m_logged m' \<Longrightarrow> \<exists>a sc. ECut (m_signer m') (m_id m') a (m_system m') sc \<in> set lg"
  by (cases ev) (fastforce simp: log_fix_def split: if_splits)+

lemma link_append: "link S \<Longrightarrow> link (S\<lparr>s_log := s_log S @ [x]\<rparr>)"
  by (fastforce simp: link_def)

lemma sinv_step:
  assumes inv: "sinv t S" and tt: "t \<le> t'"
  shows "sinv t' (sys_step t' e S)"
proof (cases e)
  case (SAppend x)
  show ?thesis
  proof (cases "log_ok t' (s_log S) x")
    case True
    then show ?thesis using inv tt SAppend log_inv_append[of "s_log S" t' x] link_append[of S x]
      by (auto simp: sinv_def sys_step_def intro: dinv_time)
  next
    case False
    then show ?thesis using inv tt SAppend by (auto simp: sinv_def sys_step_def intro: dinv_time)
  qed
next
  case (SDeliver d ev)
  let ?ev = "log_fix (s_log S) ev"
  let ?S' = "sys_step t' e S"
  have devs: "\<forall>d'. dinv (cfgs d') t' (s_dev ?S' d')"
    using inv tt SDeliver by (auto simp: sinv_def sys_step_def intro: dinv_time dinv_dstep)
  have lk: "link ?S'"
    unfolding link_def
  proof (intro allI impI)
    fix d' i r assume h: "d_cuts (s_dev ?S' d') i = Some r" and lg: "r_logged r"
    show "\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log ?S')"
    proof (cases "d' = d")
      case False
      then show ?thesis using h lg inv SDeliver by (auto simp: sys_step_def sinv_def link_def)
    next
      case True
      then have "d_cuts (dstep (cfgs d) t' ?ev (s_dev S d)) i = Some r" using h SDeliver by (simp add: sys_step_def)
      from dstep_logged[OF this lg] show ?thesis
      proof
        assume "\<exists>r0. d_cuts (s_dev S d) i = Some r0 \<and> r_logged r0 \<and> r_signer r0 = r_signer r \<and> r_system r0 = r_system r"
        then obtain r0 where r0: "d_cuts (s_dev S d) i = Some r0" "r_logged r0"
            "r_signer r0 = r_signer r" "r_system r0 = r_system r" by blast
        have "link S" using inv by (simp add: sinv_def)
        then have "\<exists>a sc. ECut (r_signer r0) i a (r_system r0) sc \<in> set (s_log S)"
          using r0 unfolding link_def by blast
        then show ?thesis using r0 SDeliver by (simp add: sys_step_def)
      next
        assume "\<exists>m. ?ev = DCut m \<and> m_logged m \<and> m_id m = i \<and> m_signer m = r_signer r \<and> m_system m = r_system r"
        then show ?thesis using SDeliver log_fix_cut by (fastforce simp: sys_step_def)
      qed
    qed
  qed
  have "log_inv (s_log ?S')" using inv SDeliver by (simp add: sinv_def sys_step_def)
  then show ?thesis using devs lk by (simp add: sinv_def)
qed

lemma reach_sinv: "reach t S \<Longrightarrow> sinv t S"
  by (induct rule: reach.induct) (auto intro: sinv_init sinv_step)

lemma reach_dinv: "reach t S \<Longrightarrow> dinv (cfgs d) t (s_dev S d)"
  using reach_sinv by (simp add: sinv_def)


subsection \<open>Part 3: each device's own limits\<close>

lemma lasting_card:
  assumes inv: "dinv c now s"
  shows "card {i. \<exists>r. d_cuts s i = Some r \<and> r_lasting r \<and> r_signer r = k
                 \<and> w \<le> r_lasting_at r \<and> r_lasting_at r < w + WINDOW} \<le> MAX_LASTING"
proof -
  let ?A = "{i. \<exists>r. d_cuts s i = Some r \<and> r_lasting r \<and> r_signer r = k
                 \<and> w \<le> r_lasting_at r \<and> r_lasting_at r < w + WINDOW}"
  let ?P = "\<lambda>x::nat \<times> nat \<times> nat. fst x = k \<and> w \<le> l_tm x \<and> l_tm x < w + WINDOW"
  let ?f = "\<lambda>i. (k, i, r_lasting_at (the (d_cuts s i)))"
  have inj: "inj_on ?f ?A" by (auto simp: inj_on_def)
  have sub: "?f ` ?A \<subseteq> set (filter ?P (d_lasting s))"
    using inv by (fastforce simp: dinv_def rec_ok_def)
  have "card ?A \<le> card (set (filter ?P (d_lasting s)))"
    using card_inj_on_le[OF inj sub] by simp
  also have "\<dots> \<le> length (filter ?P (d_lasting s))" by (rule card_length)
  also have "\<dots> \<le> MAX_LASTING" using inv by (simp add: dinv_def wins_ok_def win_cnt_def)
  finally show ?thesis .
qed

lemma unlogged_lapses:
  assumes inv: "dinv c now s" and r: "d_cuts s i = Some r" and w: "r_wide r" and nl: "\<not> r_logged r"
    and f: "in_force c now r"
  shows "r_heard r \<le> now \<and> now < r_heard r + DAY"
  using assms by (auto simp: dinv_def rec_ok_def in_force_def lapses_def)


subsection \<open>The counting device invariant: ring, slot, steps and Lifts\<close>

lemma ring_caps_append:
  assumes "ring_caps xs" "cap_ok now xs"
  shows "ring_caps (xs @ [(k, i, now)])"
proof -
  have "\<forall>w. cntw (\<lambda>_. True) DAY rtm w (xs @ [(k, i, now)]) \<le> CAP_DAY"
    using assms by (intro cntw_append) (auto simp: ring_caps_def cap_ok_def)
  moreover have "\<forall>w. cntw (\<lambda>_. True) WINDOW rtm w (xs @ [(k, i, now)]) \<le> CAP_MONTH"
    using assms by (intro cntw_append) (auto simp: ring_caps_def cap_ok_def)
  moreover have "\<forall>w. cntw (\<lambda>_. True) YEAR rtm w (xs @ [(k, i, now)]) \<le> CAP_YEAR"
    using assms by (intro cntw_append) (auto simp: ring_caps_def cap_ok_def)
  ultimately show ?thesis by (simp add: ring_caps_def)
qed

lemma rinv_time: "rinv c now s \<Longrightarrow> now \<le> now' \<Longrightarrow> rinv c now' s"
  unfolding rinv_def by (meson order_trans)

lemma rinv_admit:
  assumes inv: "rinv c now s"
    and cuts: "d_cuts s' = (d_cuts s)(m_id m \<mapsto> mk_rec c now m ro lg la)"
    and same: "d_ring s' = d_ring s" "d_held s' = d_held s" "d_lifted s' = d_lifted s"
    and unl: "set (d_unlogged s) \<subseteq> set (d_unlogged s')"
    and unl1: "is_auth ro \<and> c_root c \<Longrightarrow> \<not> lg \<Longrightarrow> (m_signer m, now) \<in> set (d_unlogged s')"
  shows "rinv c now (admit c now m ro s s')"
proof -
  have base: "\<And>R. ring_caps R \<Longrightarrow> (\<forall>x\<in>set R. rtm x \<le> now) \<Longrightarrow> set (d_ring s) \<subseteq> set R
      \<Longrightarrow> (counts ro \<longrightarrow> (\<exists>\<tau>. (m_signer m, m_id m, \<tau>) \<in> set R)) \<Longrightarrow> step_ok c m ro
      \<Longrightarrow> rinv c now (s'\<lparr>d_ring := R\<rparr>)"
  proof -
    fix R assume R: "ring_caps R" "\<forall>x\<in>set R. rtm x \<le> now" "set (d_ring s) \<subseteq> set R"
      "counts ro \<longrightarrow> (\<exists>\<tau>. (m_signer m, m_id m, \<tau>) \<in> set R)" "step_ok c m ro"
    have c1: "\<forall>i r. d_cuts s' i = Some r \<longrightarrow> counts (r_role r) \<longrightarrow> (\<exists>\<tau>. (r_signer r, i, \<tau>) \<in> set R)"
    proof (intro allI impI)
      fix i r assume h: "d_cuts s' i = Some r" and ct: "counts (r_role r)"
      show "\<exists>\<tau>. (r_signer r, i, \<tau>) \<in> set R"
      proof (cases "i = m_id m")
        case True
        then have "r = mk_rec c now m ro lg la" using h cuts by simp
        then show ?thesis using True ct R(4) by (simp add: mk_rec_def)
      next
        case False
        then have "d_cuts s i = Some r" using h cuts by simp
        then have "\<exists>\<tau>. (r_signer r, i, \<tau>) \<in> set (d_ring s)" using inv ct unfolding rinv_def by blast
        then show ?thesis using R(3) by blast
      qed
    qed
    have c2: "\<forall>i r. d_cuts s' i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> (r_signer r, r_heard r) \<in> set (d_unlogged s')"
    proof (intro allI impI)
      fix i r assume h: "d_cuts s' i = Some r" and w: "r_wide r" and nl: "\<not> r_logged r"
      show "(r_signer r, r_heard r) \<in> set (d_unlogged s')"
      proof (cases "i = m_id m")
        case True
        then have "r = mk_rec c now m ro lg la" using h cuts by simp
        then show ?thesis using w nl unl1 by (simp add: mk_rec_def)
      next
        case False
        then have "d_cuts s i = Some r" using h cuts by simp
        then have "(r_signer r, r_heard r) \<in> set (d_unlogged s)" using inv w nl unfolding rinv_def by blast
        then show ?thesis using unl by blast
      qed
    qed
    have c3: "\<forall>i r. d_cuts s' i = Some r \<longrightarrow> broad (r_scope r) \<longrightarrow> r_role r \<noteq> ROwner \<longrightarrow>
          bucket (r_signer r) i (c_id c) < bp (r_step r)"
      using inv R(5) cuts by (auto simp: rinv_def mk_rec_def step_ok_def)
    have c4: "\<forall>i r. d_cuts s' i = Some r \<longrightarrow> r_confirmers r \<noteq> {} \<longrightarrow> r_wide r"
      using inv cuts by (auto simp: rinv_def mk_rec_def)
    show "rinv c now (s'\<lparr>d_ring := R\<rparr>)"
      using inv R(1,2) c1 c2 c3 c4 same by (simp add: rinv_def)
  qed
  show ?thesis
  proof (cases "step_ok c m ro")
    case False then show ?thesis using inv by (simp add: admit_def)
  next
    case st: True
    show ?thesis
    proof (cases "counts ro \<and> \<not> has_rec s (m_signer m) (m_id m) now")
      case True
      show ?thesis
      proof (cases "cap_ok now (d_ring s)")
        case False then show ?thesis using inv st True by (simp add: admit_def)
      next
        case cp: True
        have "rinv c now (s'\<lparr>d_ring := d_ring s @ [(m_signer m, m_id m, now)]\<rparr>)"
          using inv cp st by (intro base) (auto simp: rinv_def ring_caps_append)
        then show ?thesis using st True cp by (simp add: admit_def)
      qed
    next
      case False
      have "rinv c now (s'\<lparr>d_ring := d_ring s'\<rparr>)"
        using inv st False same by (intro base) (auto simp: rinv_def has_rec_def)
      then have "rinv c now s'" by simp
      then show ?thesis using st False by (auto simp: admit_def)
    qed
  qed
qed

lemma rinv_new_wide:
  assumes inv: "rinv c now s"
  shows "rinv c now (new_wide c now m ro s)"
proof -
  have A: "rinv c now (admit c now m ro s (add_cut c now m ro True la s))" for la
    by (rule rinv_admit[OF inv, where lg=True and la=la]) (simp_all add: add_cut_def)
  have B: "rinv c now (admit c now m ro s ((add_cut c now m ro False False s)\<lparr>d_unlogged := d_unlogged s @ [(m_signer m, now)]\<rparr>))"
    by (rule rinv_admit[OF inv, where lg=False and la=False]) (auto simp: add_cut_def)
  show ?thesis using A B inv by (simp add: new_wide_def)
qed

lemma rinv_new_plain:
  assumes inv: "rinv c now s" and nw: "\<not> (is_auth ro \<and> c_root c)"
  shows "rinv c now (new_plain c now m ro s)"
proof -
  have A: "rinv c now (admit c now m ro s (add_cut c now m ro False False s))"
    by (rule rinv_admit[OF inv, where lg=False and la=False]) (use nw in \<open>simp_all add: add_cut_def\<close>)
  have B: "rinv c now (admit c now m ro s ((add_cut c now m ro False False s)\<lparr>d_daily := X\<rparr>))" for X
    by (rule rinv_admit[OF inv, where lg=False and la=False]) (use nw in \<open>simp_all add: add_cut_def\<close>)
  show ?thesis
    by (cases "ro = RCC \<or> (\<not> c_root c \<and> ro \<noteq> ROwner)") (simp_all only: new_plain_def if_True if_False A B inv split: if_split, simp_all)
qed

lemma rinv_fresh: "rinv c now s \<Longrightarrow> rinv c now (fresh_cut c now m ro s)"
  by (auto simp: fresh_cut_def rinv_new_wide rinv_new_plain)

lemma rinv_mod:
  assumes inv: "rinv c now s" and old: "d_cuts s i0 = Some r"
    and cuts: "d_cuts s' = (d_cuts s)(i0 \<mapsto> r')"
    and f: "r_signer r' = r_signer r" "r_role r' = r_role r" "r_scope r' = r_scope r" "r_step r' = r_step r"
      "r_heard r' = r_heard r" "r_wide r' = r_wide r"
    and lg: "r_logged r \<Longrightarrow> r_logged r'"
    and cw: "r_confirmers r' \<noteq> {} \<Longrightarrow> r_wide r'"
    and same: "d_ring s' = d_ring s" "d_unlogged s' = d_unlogged s" "d_held s' = d_held s" "d_lifted s' = d_lifted s"
  shows "rinv c now s'"
proof -
  have P: "\<And>i x. d_cuts s' i = Some x \<Longrightarrow> (i = i0 \<and> x = r') \<or> (i \<noteq> i0 \<and> d_cuts s i = Some x)"
    using cuts by (auto split: if_splits)
  have I: "\<forall>i r. d_cuts s i = Some r \<longrightarrow> counts (r_role r) \<longrightarrow> (\<exists>\<tau>. (r_signer r, i, \<tau>) \<in> set (d_ring s))"
    "\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> (r_signer r, r_heard r) \<in> set (d_unlogged s)"
    "\<forall>i r. d_cuts s i = Some r \<longrightarrow> broad (r_scope r) \<longrightarrow> r_role r \<noteq> ROwner \<longrightarrow> bucket (r_signer r) i (c_id c) < bp (r_step r)"
    "\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_confirmers r \<noteq> {} \<longrightarrow> r_wide r"
    using inv by (simp_all add: rinv_def)
  have c1: "\<forall>i x. d_cuts s' i = Some x \<longrightarrow> counts (r_role x) \<longrightarrow> (\<exists>\<tau>. (r_signer x, i, \<tau>) \<in> set (d_ring s'))"
  proof (intro allI impI)
    fix i x assume h: "d_cuts s' i = Some x" "counts (r_role x)"
    from P[OF h(1)] show "\<exists>\<tau>. (r_signer x, i, \<tau>) \<in> set (d_ring s')"
    proof (elim disjE conjE)
      assume "i = i0" "x = r'"
      then show ?thesis using I(1)[rule_format, OF old] f h(2) same by simp
    next
      assume "i \<noteq> i0" "d_cuts s i = Some x"
      then show ?thesis using I(1)[rule_format, of i x] h(2) same by simp
    qed
  qed
  have c2: "\<forall>i x. d_cuts s' i = Some x \<longrightarrow> r_wide x \<longrightarrow> \<not> r_logged x \<longrightarrow> (r_signer x, r_heard x) \<in> set (d_unlogged s')"
  proof (intro allI impI)
    fix i x assume h: "d_cuts s' i = Some x" "r_wide x" "\<not> r_logged x"
    from P[OF h(1)] show "(r_signer x, r_heard x) \<in> set (d_unlogged s')"
    proof (elim disjE conjE)
      assume "i = i0" "x = r'"
      then have "r_wide r" "\<not> r_logged r" using f h(2,3) lg by auto
      then show ?thesis using I(2)[rule_format, OF old] f \<open>x = r'\<close> same by simp
    next
      assume "i \<noteq> i0" "d_cuts s i = Some x"
      then show ?thesis using I(2)[rule_format, of i x] h(2,3) same by simp
    qed
  qed
  have c3: "\<forall>i x. d_cuts s' i = Some x \<longrightarrow> broad (r_scope x) \<longrightarrow> r_role x \<noteq> ROwner \<longrightarrow> bucket (r_signer x) i (c_id c) < bp (r_step x)"
  proof (intro allI impI)
    fix i x assume h: "d_cuts s' i = Some x" "broad (r_scope x)" "r_role x \<noteq> ROwner"
    from P[OF h(1)] show "bucket (r_signer x) i (c_id c) < bp (r_step x)"
    proof (elim disjE conjE)
      assume "i = i0" "x = r'"
      then show ?thesis using I(3)[rule_format, OF old] f h(2,3) by simp
    next
      assume "i \<noteq> i0" "d_cuts s i = Some x"
      then show ?thesis using I(3)[rule_format, of i x] h(2,3) by simp
    qed
  qed
  have c4: "\<forall>i x. d_cuts s' i = Some x \<longrightarrow> r_confirmers x \<noteq> {} \<longrightarrow> r_wide x"
  proof (intro allI impI)
    fix i x assume h: "d_cuts s' i = Some x" "r_confirmers x \<noteq> {}"
    from P[OF h(1)] show "r_wide x"
    proof (elim disjE conjE)
      assume "i = i0" "x = r'"
      then show ?thesis using cw h(2) by simp
    next
      assume "i \<noteq> i0" "d_cuts s i = Some x"
      then show ?thesis using I(4)[rule_format, of i x] h(2) by simp
    qed
  qed
  show ?thesis using inv c1 c2 c3 c4 same unfolding rinv_def by simp
qed

lemma rinv_upgrade:
  assumes inv: "rinv c now s" and r: "d_cuts s (m_id m) = Some r"
  shows "rinv c now (upgrade c now m s r)"
proof (cases "lasting_ok c now (m_signer m) s")
  case False then show ?thesis using inv by (simp add: upgrade_def)
next
  case True
  have "rinv c now (s\<lparr>d_cuts := (d_cuts s)(m_id m \<mapsto> r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>),
          d_lasting := d_lasting s @ [(m_signer m, m_id m, now)]\<rparr>)"
  proof (rule rinv_mod[OF inv r])
    show "r_confirmers (r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>) \<noteq> {} \<Longrightarrow>
        r_wide (r\<lparr>r_logged := True, r_lasting := True, r_lasting_at := now\<rparr>)"
      using inv r unfolding rinv_def by auto
  qed simp_all
  then show ?thesis using True by (simp add: upgrade_def)
qed

lemma rinv_seen:
  assumes inv: "rinv c now s"
  shows "rinv c now (seen_cut c now m ro s)"
proof -
  have A: "rinv c now (admit c now m ro s (add_cut c now m ro True la s))" for la
    by (rule rinv_admit[OF inv, where lg=True and la=la]) (simp_all add: add_cut_def)
  show ?thesis using A inv rinv_upgrade[OF inv] by (auto simp: seen_cut_def split: option.splits)
qed

lemma rinv_normal: "rinv c now s \<Longrightarrow> rinv c now (normal_cut c now m ro s)"
  by (simp add: normal_cut_def rinv_seen rinv_fresh)

lemma rinv_confirm:
  assumes inv: "rinv c now s"
  shows "rinv c now (confirm_cut c now m ro tid s)"
proof (cases "d_cuts s tid")
  case None then show ?thesis using inv rinv_normal by (simp add: confirm_cut_def)
next
  case (Some tr)
  have X: "rinv c now (s\<lparr>d_cuts := (d_cuts s)(tid \<mapsto> tr\<lparr>r_veto := Suc (r_veto tr),
              r_confirmers := insert (m_signer m) (r_confirmers tr)\<rparr>), d_epoch := Suc (d_epoch s),
              d_seen := X\<rparr>)" if w: "r_wide tr" for X
    by (rule rinv_mod[OF inv Some, where r'="tr\<lparr>r_veto := Suc (r_veto tr),
              r_confirmers := insert (m_signer m) (r_confirmers tr)\<rparr>"]) (use w in simp_all)
  have Y: "rinv c now (s\<lparr>d_seen := X\<rparr>)" for X using inv by (simp add: rinv_def)
  show ?thesis using Some X Y inv rinv_normal by (auto simp: confirm_cut_def)
qed

lemma rinv_astop: "rinv c now s \<Longrightarrow> rinv c now (astop c m ro s)"
  by (simp add: astop_def rinv_def)

lemma rinv_cut_step: "rinv c now s \<Longrightarrow> rinv c now (cut_step c now m s)"
  by (simp add: cut_step_def rinv_astop rinv_normal rinv_confirm split: option.splits)

lemma lift_ok_root:
  assumes "wait_req r \<le> w"
  shows "lift_ok (r, 5, LRoot w)"
  using assms by (auto simp: lift_ok_def wait_req_def HOUR_def WAIT_CONF_def WAIT_CONF_ALL_def DAY_def
                       split: if_splits)

lemma rinv_dstep:
  assumes inv: "rinv c now s" and dv: "dinv c now s"
  shows "rinv c now (dstep c now ev s)"
proof (cases ev)
  case (DCut m) then show ?thesis using inv rinv_cut_step by (simp add: dstep_def)
next
  case (DSelf i) then show ?thesis using inv
    unfolding dstep_def self_cut_def rinv_def by (auto simp: self_rec_def counts_def)
next
  case (DLiftRoot rid tid sc ep w S pub la)
  show ?thesis
  proof (cases "d_cuts s tid")
    case None then show ?thesis using inv DLiftRoot by (simp add: dstep_def lift_root_def)
  next
    case (Some r)
    have "lift_ok (r, 5, LRoot w)" if "wait_req r \<le> w" using that by (rule lift_ok_root)
    then show ?thesis using inv DLiftRoot Some
      unfolding dstep_def lift_root_def rinv_def by auto
  qed
next
  case (DRetract k tid op)
  show ?thesis using inv DRetract
    unfolding dstep_def retract_def hold_def rinv_def by (auto split: option.splits)
next
  case (DLiftCC tid p)
  show ?thesis
  proof (cases "d_cuts s tid")
    case None then show ?thesis using inv DLiftCC by (simp add: dstep_def lift_cc_def)
  next
    case (Some r)
    have nw: "r_role r = RSelf \<or> r_role r = RCC \<or> (r_role r = RAuth \<and> \<not> c_root c) \<Longrightarrow> r_confirmers r = {}"
    proof -
      assume a: "r_role r = RSelf \<or> r_role r = RCC \<or> (r_role r = RAuth \<and> \<not> c_root c)"
      have "rec_ok c now (d_lasting s) tid r" using dv Some by (auto simp: dinv_def)
      then have "\<not> r_wide r" using a by (auto simp: rec_ok_def is_auth_def)
      moreover have "r_confirmers r \<noteq> {} \<longrightarrow> r_wide r"
        using inv Some unfolding rinv_def by blast
      ultimately show "r_confirmers r = {}" by blast
    qed
    show ?thesis using inv DLiftCC Some nw
      unfolding dstep_def lift_cc_def hold_def rinv_def by auto
  qed
next
  case (DLiftOwner tid)
  show ?thesis using inv DLiftOwner
    unfolding dstep_def lift_owner_def rinv_def
    by (auto simp: lift_ok_def split: option.splits)
next
  case (DApply tid)
  show ?thesis
  proof (cases "d_held s tid")
    case None then show ?thesis using inv DApply by (simp add: dstep_def lift_apply_def)
  next
    case (Some x)
    obtain h r where x: "x = (h, r)" by (cases x)
    have cf: "r_confirmers r = {}" using inv Some x by (auto simp: rinv_def)
    have lo: "h + HOUR \<le> now \<Longrightarrow> lift_ok (r, 2, LHeld (now - h))"
      using cf by (auto simp: lift_ok_def)
    show ?thesis using inv DApply Some x lo
      unfolding dstep_def lift_apply_def rinv_def by auto
  qed
next
  case (DRenew n) then show ?thesis using inv by (simp add: dstep_def rinv_def)
next
  case (DLease L) then show ?thesis using inv by (simp add: dstep_def lease_step_def rinv_def)
next
  case DNoop then show ?thesis using inv by (simp add: dstep_def)
qed


subsection \<open>Where a cut's step comes from\<close>

definition origin_s :: "msg \<Rightarrow> dstate \<Rightarrow> dstate \<Rightarrow> bool" where
  "origin_s m s s' \<longleftrightarrow> (\<forall>i r'. d_cuts s' i = Some r' \<longrightarrow>
      (\<exists>r. d_cuts s i = Some r \<and> r_signer r = r_signer r' \<and> r_step r = r_step r')
    \<or> (m_id m = i \<and> m_signer m = r_signer r' \<and> m_step m = r_step r'))"

lemma origin_s_cut_step: "origin_s m s (cut_step c now m s)"
proof -
  have ad: "\<And>ro s'. origin_s m s s' \<Longrightarrow> origin_s m s (admit c now m ro s s')"
    by (auto simp: admit_def origin_s_def)
  have refl: "origin_s m s s" by (auto simp: origin_s_def)
  have add: "\<And>ro lg la. origin_s m s (add_cut c now m ro lg la s)"
    by (auto simp: origin_s_def add_cut_def mk_rec_def)
  have nw: "\<And>ro. origin_s m s (new_wide c now m ro s)"
    using ad add refl by (auto simp: new_wide_def, auto simp: origin_s_def add_cut_def mk_rec_def admit_def)
  have np: "\<And>ro. origin_s m s (new_plain c now m ro s)"
    using ad add refl by (auto simp: new_plain_def, auto simp: origin_s_def add_cut_def mk_rec_def admit_def)
  have fr: "\<And>ro. origin_s m s (fresh_cut c now m ro s)"
    using nw np refl by (auto simp: fresh_cut_def)
  have se: "\<And>ro. origin_s m s (seen_cut c now m ro s)"
    using ad add refl by (auto simp: seen_cut_def upgrade_def split: option.splits,
        auto simp: origin_s_def same_signal_def)
  have no: "\<And>ro. origin_s m s (normal_cut c now m ro s)"
    using fr se by (simp add: normal_cut_def)
  have co: "\<And>ro tid. origin_s m s (confirm_cut c now m ro tid s)"
    using no refl by (auto simp: confirm_cut_def split: option.splits,
        auto simp: origin_s_def)
  show ?thesis
    using no co refl by (auto simp: cut_step_def astop_def split: option.splits,
        auto simp: origin_s_def)
qed

lemma dstep_step:
  assumes "d_cuts (dstep c now ev s) i = Some r'"
  shows "(\<exists>r. d_cuts s i = Some r \<and> r_signer r = r_signer r' \<and> r_step r = r_step r')
       \<or> (\<exists>m. ev = DCut m \<and> m_id m = i \<and> m_signer m = r_signer r' \<and> m_step m = r_step r')
       \<or> r_step r' = 1"
proof (cases ev)
  case (DCut m)
  then show ?thesis using assms origin_s_cut_step[of m s c now] by (auto simp: dstep_def origin_s_def)
qed (use assms in \<open>auto simp: dstep_def self_cut_def self_rec_def lift_root_def retract_def lift_cc_def
       lift_owner_def lease_step_def hold_def lift_apply_def split: option.splits if_splits\<close>)


subsection \<open>The counting system invariant\<close>

definition step_link :: "sys \<Rightarrow> bool" where
  "step_link S \<longleftrightarrow> (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_step r \<noteq> 1 \<longrightarrow> r_step r \<in> {2, 3}
     \<and> (\<exists>a0 sy sc res a. ECut (r_signer r) i a0 sy sc \<in> set (s_log S)
          \<and> ERollout (r_signer r) i (r_step r) res a \<in> set (s_log S) \<and> a0 + (r_step r - 1) * HALF \<le> a))"

definition wf_log :: "entry list \<Rightarrow> bool" where
  "wf_log lg \<longleftrightarrow> (\<forall>n < length lg. log_ok (e_at (lg ! n)) (take n lg) (lg ! n))"
  \<comment> \<open>every entry passed the checks of the Command Center and the witnesses when it was added\<close>

definition iss_inv :: "entry list \<Rightarrow> bool" where
  "iss_inv lg \<longleftrightarrow> (\<forall>h w. cntw (newc h) WINDOW e_at w lg \<le> ISSUE_HOLDER)
                  \<and> (\<forall>w. cntw newany WINDOW e_at w lg \<le> ISSUE_ALL)"

definition sinv2 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "sinv2 t S \<longleftrightarrow> (\<forall>d. rinv (cfgs d) t (s_dev S d)) \<and> step_link S \<and> wf_log (s_log S) \<and> iss_inv (s_log S)"

lemma wf_log_append: "wf_log lg \<Longrightarrow> log_ok now lg x \<Longrightarrow> wf_log (lg @ [x])"
  unfolding wf_log_def
proof (intro allI impI)
  fix n assume wf: "\<forall>n < length lg. log_ok (e_at (lg ! n)) (take n lg) (lg ! n)"
    and ok: "log_ok now lg x" and n: "n < length (lg @ [x])"
  show "log_ok (e_at ((lg @ [x]) ! n)) (take n (lg @ [x])) ((lg @ [x]) ! n)"
  proof (cases "n < length lg")
    case True then show ?thesis using wf by (simp add: nth_append)
  next
    case False
    then have "n = length lg" using n by simp
    then show ?thesis using ok by (auto simp: log_ok_def)
  qed
qed

lemma iss_inv_append: "iss_inv lg \<Longrightarrow> log_ok now lg x \<Longrightarrow> iss_inv (lg @ [x])"
proof -
  assume inv: "iss_inv lg" and ok: "log_ok now lg x"
  have A: "\<forall>w. cntw (newc h) WINDOW e_at w (lg @ [x]) \<le> ISSUE_HOLDER" for h
  proof (rule cntw_append)
    show "\<forall>w. cntw (newc h) WINDOW e_at w lg \<le> ISSUE_HOLDER" using inv by (simp add: iss_inv_def)
    show "newc h x \<Longrightarrow> cntr (newc h) WINDOW e_at (e_at x) lg < ISSUE_HOLDER"
      using ok by (cases x) (auto simp: log_ok_def)
  qed
  have B: "\<forall>w. cntw newany WINDOW e_at w (lg @ [x]) \<le> ISSUE_ALL"
  proof (rule cntw_append)
    show "\<forall>w. cntw newany WINDOW e_at w lg \<le> ISSUE_ALL" using inv by (simp add: iss_inv_def)
    show "newany x \<Longrightarrow> cntr newany WINDOW e_at (e_at x) lg < ISSUE_ALL"
      using ok by (cases x) (auto simp: log_ok_def)
  qed
  show ?thesis using A B by (simp add: iss_inv_def)
qed

lemma sinv2_init: "sinv2 0 sinit"
  by (simp add: sinv2_def sinit_def dinit_def rinv_def ring_caps_def cntw_def step_link_def wf_log_def
      iss_inv_def)

lemma sinv2_step:
  assumes inv: "sinv2 t S" and si: "sinv t S" and tt: "t \<le> t'"
  shows "sinv2 t' (sys_step t' e S)"
proof (cases e)
  case (SAppend x)
  show ?thesis
  proof (cases "log_ok t' (s_log S) x")
    case True
    have sl: "step_link (S\<lparr>s_log := s_log S @ [x]\<rparr>)"
      using inv unfolding sinv2_def step_link_def by fastforce
    show ?thesis using inv tt SAppend True sl wf_log_append iss_inv_append
      by (auto simp: sinv2_def sys_step_def intro: rinv_time)
  next
    case False
    then show ?thesis using inv tt SAppend by (auto simp: sinv2_def sys_step_def intro: rinv_time)
  qed
next
  case (SDeliver d ev)
  let ?ev = "log_fix (s_log S) ev"
  let ?S' = "sys_step t' e S"
  have devs: "\<forall>d'. rinv (cfgs d') t' (s_dev ?S' d')"
  proof
    fix d'
    have r0: "rinv (cfgs d') t' (s_dev S d')" using inv tt by (auto simp: sinv2_def intro: rinv_time)
    have d0: "dinv (cfgs d') t' (s_dev S d')" using si tt by (auto simp: sinv_def intro: dinv_time)
    show "rinv (cfgs d') t' (s_dev ?S' d')"
      using SDeliver r0 d0 rinv_dstep by (auto simp: sys_step_def)
  qed
  have sl: "step_link ?S'"
    unfolding step_link_def
  proof (intro allI impI)
    fix d' i r assume h: "d_cuts (s_dev ?S' d') i = Some r" and ns: "r_step r \<noteq> 1"
    show "r_step r \<in> {2, 3} \<and> (\<exists>a0 sy sc res a. ECut (r_signer r) i a0 sy sc \<in> set (s_log ?S')
          \<and> ERollout (r_signer r) i (r_step r) res a \<in> set (s_log ?S') \<and> a0 + (r_step r - 1) * HALF \<le> a)"
    proof (cases "d' = d")
      case False
      then show ?thesis using h ns inv SDeliver by (auto simp: sys_step_def sinv2_def step_link_def)
    next
      case True
      then have "d_cuts (dstep (cfgs d) t' ?ev (s_dev S d)) i = Some r" using h SDeliver by (simp add: sys_step_def)
      from dstep_step[OF this] ns show ?thesis
      proof (elim disjE)
        assume "\<exists>r0. d_cuts (s_dev S d) i = Some r0 \<and> r_signer r0 = r_signer r \<and> r_step r0 = r_step r"
        then obtain r0 where r0: "d_cuts (s_dev S d) i = Some r0" "r_signer r0 = r_signer r" "r_step r0 = r_step r"
          by blast
        have sl0: "step_link S" using inv by (simp add: sinv2_def)
        have "r_step r0 \<in> {2, 3} \<and> (\<exists>a0 sy sc res a. ECut (r_signer r0) i a0 sy sc \<in> set (s_log S)
            \<and> ERollout (r_signer r0) i (r_step r0) res a \<in> set (s_log S) \<and> a0 + (r_step r0 - 1) * HALF \<le> a)"
        proof -
          have "r_step r0 \<noteq> 1" using ns r0(3) by simp
          then show ?thesis using sl0 r0(1) unfolding step_link_def by blast
        qed
        then show ?thesis using r0 SDeliver by (simp add: sys_step_def)
      next
        assume "\<exists>m. ?ev = DCut m \<and> m_id m = i \<and> m_signer m = r_signer r \<and> m_step m = r_step r"
        then obtain m where m: "?ev = DCut m" "m_id m = i" "m_signer m = r_signer r" "m_step m = r_step r" by blast
        then obtain m0 where ev: "ev = DCut m0" by (cases ev) (auto simp: log_fix_def split: if_splits)
        then have "m_step m = step_proved (s_log S) m0" "m_id m = m_id m0" "m_signer m = m_signer m0"
          using m(1) by (auto simp: log_fix_def)
        then show ?thesis using m ns SDeliver ev
          by (auto simp: step_proved_def sys_step_def split: if_splits)
      next
        assume "r_step r = 1" then show ?thesis using ns by simp
      qed
    qed
  qed
  show ?thesis using devs sl inv SDeliver by (simp add: sinv2_def sys_step_def)
qed

lemma reach_sinv2: "reach t S \<Longrightarrow> sinv2 t S"
proof (induct rule: reach.induct)
  case init then show ?case by (rule sinv2_init)
next
  case (step t S t' e)
  then show ?case using sinv2_step reach_sinv by blast
qed

end


section \<open>The attacker and FROST\<close>

locale sannata = heart +
  fixes H :: "nat set"   \<comment> \<open>the root's key holders\<close>
    and SA :: "nat set"  \<comment> \<open>the holders whose shares the attacker has\<close>
    and K :: "nat set"   \<comment> \<open>every other key the attacker holds: authorities, Command Center, owners\<close>
  assumes fin_H: "finite H"
    and card_H: "card H = ROOT_N"
    and frost_sound: "\<And>S. root_signs S \<Longrightarrow> ROOT_K \<le> card (S \<inter> H)"
      \<comment> \<open>FROST security (hypothesis): fewer than 5 holders cannot make a root signature\<close>
    and frost_complete: "\<And>S. S \<subseteq> H \<Longrightarrow> ROOT_K \<le> card S \<Longrightarrow> root_signs S"
      \<comment> \<open>FROST correctness: any 5 of the 9 can\<close>
    and sa_H: "SA \<subseteq> H" and sa_few: "card SA < ROOT_K"
    and root_not_stolen: "rootkey \<notin> K"
    and cfg_root: "\<And>d. c_rootkey (cfgs d) = rootkey"
    and cfg_id: "\<And>d. c_id (cfgs d) = d"
begin

lemma attacker_cannot_sign_root: "S \<subseteq> SA \<Longrightarrow> \<not> root_signs S"
proof
  assume S: "S \<subseteq> SA" and rs: "root_signs S"
  have "finite SA" using fin_H sa_H finite_subset by blast
  then have "card (S \<inter> H) \<le> card SA" using S by (intro card_mono) auto
  then show False using frost_sound[OF rs] sa_few by simp
qed

definition attacker_rec :: "crec \<Rightarrow> bool" where
  "attacker_rec r \<longleftrightarrow> r_role r \<noteq> RSelf \<and> (r_signer r \<in> K \<or> (r_role r = RRoot \<and> r_shares r \<subseteq> SA))"
  \<comment> \<open>a cut it causes: signed with a key it holds, or a root signature from its shares only\<close>

lemma attacker_not_root:
  assumes inv: "dinv (cfgs d) t s" and r: "d_cuts s i = Some r" and a: "attacker_rec r"
  shows "r_role r \<noteq> RRoot"
proof
  assume rr: "r_role r = RRoot"
  have ok: "rec_ok (cfgs d) t (d_lasting s) i r" using inv r by (auto simp: dinv_def)
  then have "root_signs (r_shares r)" "role_of (cfgs d) (r_signer r) = Some RRoot"
    using rr by (auto simp: rec_ok_def)
  then have "r_signer r = rootkey"
    using cfg_root[of d] by (auto simp: role_of_def split: if_splits)
  then show False using a rr root_not_stolen attacker_cannot_sign_root \<open>root_signs (r_shares r)\<close>
    by (auto simp: attacker_rec_def)
qed

definition lastat :: "entry list \<Rightarrow> nat" where
  "lastat lg = Max (insert 0 (e_at ` set lg))"

lemma le_lastat: "x \<in> set lg \<Longrightarrow> e_at x \<le> lastat lg"
  by (simp add: lastat_def)

lemma fresh_id: "finite A \<Longrightarrow> Suc (Max (insert 0 A)) \<notin> A"
  using Max_ge[of "insert 0 A"] by fastforce

text \<open>Part 5, the positive half: any 5 of the 9 holders lift a lasting wide cut, by a restore and a
  lift entry in the log and the Lift that carries both (rules 13 and 14).\<close>
theorem root_lift_exists:
  assumes R: "reach t S" and root: "c_root (cfgs d)"
    and r: "d_cuts (s_dev S d) i = Some r" and la: "r_lasting r"
    and Sh: "Sh \<subseteq> H" "ROOT_K \<le> card Sh"
  shows "\<exists>t' S'. t \<le> t' \<and> reach t' S' \<and> d_cuts (s_dev S' d) i = None"
proof -
  let ?lg = "s_log S"
  let ?a0 = "max t (lastat ?lg)"
  let ?w = "wait_req r"
  let ?rid = "Suc (Max (insert 0 (d_rids (s_dev S d))))"
  let ?x1 = "ERestore ?rid i (r_scope r) (r_veto r) ?w Sh ?a0"
  let ?x2 = "ELift ?rid i (?a0 + ?w)"
  let ?ev = "DLiftRoot ?rid i (r_scope r) (r_veto r) ?w Sh ?a0 (?a0 + ?w)"
  let ?S1 = "sys_step ?a0 (SAppend ?x1) S"
  let ?S2 = "sys_step (?a0 + ?w) (SAppend ?x2) ?S1"
  let ?S3 = "sys_step (?a0 + ?w) (SDeliver d ?ev) ?S2"
  have inv: "dinv (cfgs d) t (s_dev S d)" using R by (rule reach_dinv)
  have rs: "root_signs Sh" using frost_complete Sh by blast
  have ok1: "log_ok ?a0 ?lg ?x1"
    using rs le_lastat by (fastforce simp: log_ok_def)
  then have S1: "?S1 = S\<lparr>s_log := ?lg @ [?x1]\<rparr>" by (simp add: sys_step_def)
  have ok2: "log_ok (?a0 + ?w) (?lg @ [?x1]) ?x2"
    using le_lastat by (fastforce simp: log_ok_def)
  then have S2: "?S2 = S\<lparr>s_log := ?lg @ [?x1, ?x2]\<rparr>" using S1 by (simp add: sys_step_def)
  have fx: "log_fix (?lg @ [?x1, ?x2]) ?ev = ?ev" by (simp add: log_fix_def)
  have ok: "rec_ok (cfgs d) t (d_lasting (s_dev S d)) i r" using inv r by (auto simp: dinv_def)
  then have wide: "r_wide r" using la unfolding rec_ok_def by blast
  have fin: "finite (d_rids (s_dev S d))" using inv by (simp add: dinv_def)
  have nid: "?rid \<notin> d_rids (s_dev S d)" using fresh_id[OF fin] .
  have gone: "d_cuts (s_dev ?S3 d) i = None"
    using S2 fx r root wide la rs nid by (simp add: sys_step_def dstep_def lift_root_def)
  have t1: "t \<le> ?a0" by simp
  have "reach ?a0 ?S1" using R t1 by (rule reach.step)
  then have "reach (?a0 + ?w) ?S2" by (rule reach.step) simp
  then have "reach (?a0 + ?w) ?S3" by (rule reach.step) simp
  then show ?thesis using gone t1 by (intro exI[of _ "?a0 + ?w"] exI[of _ ?S3]) auto
qed

text \<open>Part 5, the other half: four of the nine (or any set short of five) lift nothing on the root path.\<close>
lemma few_cannot_lift:
  assumes "card (Sh \<inter> H) < ROOT_K"
  shows "sys_step t' (SDeliver d (DLiftRoot rid i sc ep w Sh pub la)) S = S"
    and "\<not> log_ok now lg (ERestore rid i sc ep w Sh a)"
proof -
  have nr: "\<not> root_signs Sh" using assms frost_sound by fastforce
  have "dstep (cfgs d) t' (log_fix (s_log S) (DLiftRoot rid i sc ep w Sh pub la)) (s_dev S d) = s_dev S d"
    using nr by (auto simp: log_fix_def dstep_def lift_root_def split: option.splits)
  then show "sys_step t' (SDeliver d (DLiftRoot rid i sc ep w Sh pub la)) S = S"
    by (simp add: sys_step_def)
  show "\<not> log_ok now lg (ERestore rid i sc ep w Sh a)" using nr by (simp add: log_ok_def)
qed

text \<open>Vetoes are bounded: each distinct cut authority raises a cut's veto epoch at most once (rule 10.4).\<close>
lemma veto_bounded:
  assumes "reach t S" "d_cuts (s_dev S d) i = Some r"
  shows "r_veto r = card (r_confirmers r)"
    and "r_confirmers r \<subseteq> {b. c_auth (cfgs d) b \<noteq> None} - {r_signer r}"
proof -
  have "rec_ok (cfgs d) t (d_lasting (s_dev S d)) i r"
    using reach_dinv[OF assms(1), of d] assms(2) by (auto simp: dinv_def)
  then have "r_veto r = card (r_confirmers r)"
    and c: "r_confirmers r \<subseteq> {b. role_of (cfgs d) b = Some RAuth \<and> b \<noteq> r_signer r}"
    by (auto simp: rec_ok_def)
  then show "r_veto r = card (r_confirmers r)" by simp
  show "r_confirmers r \<subseteq> {b. c_auth (cfgs d) b \<noteq> None} - {r_signer r}"
    using c role_of_auth by blast
qed


section \<open>The theorem\<close>

definition part1 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "part1 t S \<longleftrightarrow>
     (\<forall>d m t'. t \<le> t' \<longrightarrow>
        (let s = s_dev S d; S' = sys_step t' (SDeliver d (DCut m)) S; s' = s_dev S' d in
           (\<forall>mo u. may_consult (cfgs d) s' t' mo u \<longrightarrow> may_consult (cfgs d) s t' mo u)
         \<and> keeps_lease s s'
         \<and> (\<forall>L. lease_ok (cfgs d) s' t' L \<longrightarrow> lease_ok (cfgs d) s t' (L\<lparr>ls_epoch := d_epoch s\<rparr>))
         \<and> (\<forall>d'. d' \<noteq> d \<longrightarrow> s_dev S' d' = s_dev S d')))
   \<and> (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_kind r \<in> {BrainOff} \<union> range RevokeModel \<union> range RevokeUse)"

definition part2 :: "sys \<Rightarrow> bool" where
  "part2 S \<longleftrightarrow> (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow>
      (broad (r_scope r) \<or> r_bcast r \<or> is_auth (r_role r)) \<longrightarrow> r_cat r \<in> {Soft, Controlled})"

text \<open>Part 3: per signer, one lasting unconfirmed wide cut in force and three lasting in 30 days;
  per device, whoever signs, one unlogged wide cut in 30 days, each one lapsing within a day.\<close>
definition part3 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "part3 t S \<longleftrightarrow> (\<forall>d. let c = cfgs d; s = s_dev S d in
       (\<forall>i j ri rj. d_cuts s i = Some ri \<longrightarrow> d_cuts s j = Some rj \<longrightarrow>
          unconf_lasting ri \<longrightarrow> unconf_lasting rj \<longrightarrow> in_force c t ri \<longrightarrow> in_force c t rj \<longrightarrow>
          r_signer ri = r_signer rj \<longrightarrow> i = j)
     \<and> (\<forall>k w. win_cnt fst l_tm k w (d_lasting s) \<le> MAX_LASTING)
     \<and> (\<forall>k w. card {i. \<exists>r. d_cuts s i = Some r \<and> r_lasting r \<and> r_signer r = k
                 \<and> w \<le> r_lasting_at r \<and> r_lasting_at r < w + WINDOW} \<le> MAX_LASTING)
     \<and> (\<forall>w. cntw (\<lambda>_. True) WINDOW snd w (d_unlogged s) \<le> MAX_UNLOGGED)
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> (r_signer r, r_heard r) \<in> set (d_unlogged s))
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> in_force c t r \<longrightarrow>
          r_heard r \<le> t \<and> t < r_heard r + DAY)
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_lasting r \<longrightarrow> r_wide r \<and> r_logged r)
     \<and> (\<forall>k w. win_cnt fst snd k w (d_daily s) \<le> MAX_DAILY)
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> r_role r = RCC \<longrightarrow> in_force c t r \<longrightarrow>
          r_heard r \<le> t \<and> t < r_heard r + DAY))"

definition part4 :: "sys \<Rightarrow> bool" where
  "part4 S \<longleftrightarrow>
     (\<forall>k w. (k \<in> AK \<or> k = rootkey) \<longrightarrow>
        wsum (win_cut k w) (s_log S) \<le> BUDGET
      \<and> length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) (s_log S)) \<le> 1
      \<and> length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) (s_log S)) \<le> 100
      \<and> (length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) (s_log S)) = 1 \<longrightarrow>
         length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) (s_log S)) = 0))
   \<and> (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_lasting r \<longrightarrow>
        (\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log S)) \<and> (r_system r = None \<or> r_system r = Some d))"

definition part6 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "part6 t S \<longleftrightarrow> (\<forall>d. let s = s_dev S d in
       ring_caps (d_ring s)
     \<and> (\<forall>i r. d_cuts s i = Some r \<longrightarrow> counts (r_role r) \<longrightarrow> (\<exists>\<tau>. \<tau> \<le> t \<and> (r_signer r, i, \<tau>) \<in> set (d_ring s)))
     \<and> (\<forall>ev t'. t \<le> t' \<longrightarrow> ring_caps (d_ring (s_dev (sys_step t' (SDeliver d ev) S) d))))"
  \<comment> \<open>rule 11.1: each cut from others in force was counted in the ring when the system applied it,
     and in any 24 hours, 30 days and 365 days the ring counts at most 4, 10 and 40, whatever the
     number of keys; every step keeps these bounds\<close>

definition part7 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "part7 t S \<longleftrightarrow> (\<forall>d m i t'. t \<le> t' \<longrightarrow> (let c = cfgs d; s = s_dev S d in
       (role_of c (m_signer m) = Some ROwner \<longrightarrow> valid_cut c m ROwner \<longrightarrow> m_kind m \<noteq> AutonomyStop
          \<longrightarrow> m_confirms m = None \<longrightarrow> m_id m \<notin> d_seen s (m_signer m)
          \<longrightarrow> \<not> (\<exists>r. d_cuts s (m_id m) = Some r \<and> in_force c t' r)
          \<longrightarrow> (\<exists>r. d_cuts (s_dev (sys_step t' (SDeliver d (DCut m)) S) d) (m_id m) = Some r \<and> r_role r = ROwner))
     \<and> (i \<notin> d_own s \<longrightarrow> \<not> (\<exists>r. d_cuts s i = Some r \<and> in_force c t' r)
          \<longrightarrow> (\<exists>r. d_cuts (s_dev (sys_step t' (SDeliver d (DSelf i)) S) d) i = Some r \<and> r_role r = RSelf))))"
  \<comment> \<open>rules 11 and 11.1: whatever the ring and the unlogged slot hold, a valid new cut of the owner,
     and a new cut of the system itself, is applied\<close>

definition part8 :: "sys \<Rightarrow> bool" where
  "part8 S \<longleftrightarrow> (let lg = s_log S in \<forall>n < length lg. gcount (lg ! n) \<longrightarrow> (\<forall>g. let a = e_at (lg ! n) in
       GROUP_MIN \<le> gsize g a (take n lg) \<longrightarrow>
       gsum g DAY a (take (Suc n) lg) \<le> gcap PCT_DAY (gsize g a (take n lg))
     \<and> gsum g WINDOW a (take (Suc n) lg) \<le> gcap PCT_MONTH (gsize g a (take n lg))
     \<and> gsum g YEAR a (take (Suc n) lg) \<le> gcap PCT_YEAR (gsize g a (take n lg))))"
  \<comment> \<open>CC 4.6 rule 10: at every cut or step entry, the devices of each group that cut and step entries
     of every key but the root's reached in the 24 hours, 30 days and 365 days ending at it, it
     included, are at most 2 %, 6 % and 20 % of the group's size then, for every group of 100 or
     more devices (a smaller group has no group cap; rule 11.1 bounds each device). A later census
     that lowers a group's size may leave an earlier window above the new cap: the caps limit what
     is added, not what was done.\<close>

definition part9 :: "sys \<Rightarrow> bool" where
  "part9 S \<longleftrightarrow> (let lg = s_log S in \<forall>n < length lg. \<forall>k. applied k (lg ! n) \<longrightarrow> (k \<in> AK \<or> k = rootkey) \<longrightarrow>
     (let a = e_at (lg ! n) in
       spend k WINDOW a (take (Suc n) lg) \<le> kbudget k BUDGET a (take n lg)
     \<and> spend k YEAR a (take (Suc n) lg) \<le> kbudget k BUDGET_YEAR a (take n lg)
     \<and> 0 < n \<and> lg ! (n - 1) = EAttempt k (weight (lg ! n)) False a))"
  \<comment> \<open>CC 4.6 rule 4, 6.1 rule 5, 6.2 rule 4: at every cut or confirm entry of an authority key, the
     key's cuts and confirmations (applied) and refused attempts in the 30 and 365 days ending at it,
     it included, weigh at most its budget; and its attempt entry was written just before it. So
     applied + refused never pass the budget: each refused try lowers what can still succeed.\<close>

definition part10 :: "sys \<Rightarrow> bool" where
  "part10 S \<longleftrightarrow> (let lg = s_log S in
       (\<forall>n < length lg. \<forall>k f. applied k (lg ! n) \<longrightarrow> k \<in> AK \<longrightarrow> k \<noteq> rootkey \<longrightarrow> fcert k (take n lg) = Some f
          \<longrightarrow> e_at (lg ! n) < f + PROBATION \<longrightarrow>
            spend k WINDOW (e_at (lg ! n)) (take (Suc n) lg) \<le> BUDGET div PROB_DIV
          \<and> spend k YEAR (e_at (lg ! n)) (take (Suc n) lg) \<le> BUDGET_YEAR div PROB_DIV)
     \<and> (\<forall>n < length lg. \<forall>k h nw a. lg ! n = ECert k h nw a \<longrightarrow> nw = (fcert k (take n lg) = None))
     \<and> (\<forall>h w. cntw (newc h) WINDOW e_at w lg \<le> ISSUE_HOLDER)
     \<and> (\<forall>w. cntw newany WINDOW e_at w lg \<le> ISSUE_ALL))"
  \<comment> \<open>CC 4.6 rules 4 and 11: in its first 90 days a key spends a tenth of each budget; at most 2 new
     keys per holder and 6 in all are certified in any 30 days\<close>

definition part11 :: "sys \<Rightarrow> bool" where
  "part11 S \<longleftrightarrow> (\<forall>d. \<forall>x\<in>set (d_lifted (s_dev S d)). lift_ok x)"
  \<comment> \<open>rule 13.1: every Lift that removed a cut was on an exempt row, or was the root path with its
     public wait (1 hour or more, except for the root key's own cut; 24 hours, 72 hours for all,
     for a confirmed cut), or had more parties than the cut had cutters and acted 1 hour or more
     after it was held on the device clock\<close>

definition part12 :: "sys \<Rightarrow> bool" where
  "part12 S \<longleftrightarrow>
     (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> broad (r_scope r) \<longrightarrow> r_role r \<noteq> ROwner \<longrightarrow>
        bucket (r_signer r) i d < bp (r_step r)
      \<and> (r_step r \<noteq> 1 \<longrightarrow> r_step r \<in> {2, 3} \<and> (\<exists>a0 sy sc res a. ECut (r_signer r) i a0 sy sc \<in> set (s_log S)
            \<and> ERollout (r_signer r) i (r_step r) res a \<in> set (s_log S) \<and> a0 + (r_step r - 1) * HALF \<le> a)))
   \<and> (let lg = s_log S in \<forall>n < length lg. \<forall>k i st res a. lg ! n = ERollout k i st res a \<longrightarrow>
        rollout_ok (take n lg) k i st res a)"
  \<comment> \<open>rule 9.8, CC 4.7 and 6.2 rule 9: on the device, a broad cut not by the owner is in force only
     when its bucket is below the step its rollout proves (step 1 without one); on the log, each
     step comes 30 minutes or more after the step before it, and after a halt only with a resume
     signed by the cut's signer, 30 minutes or more after the halt\<close>

definition lapses_by :: "cfg \<Rightarrow> crec \<Rightarrow> bool" where
  "lapses_by c r \<longleftrightarrow> lapses c r \<and> (\<forall>t'. r_heard r + DAY \<le> t' \<longrightarrow> \<not> in_force c t' r)"
  \<comment> \<open>rules 10.3 and 10.5: out of force from 24 hours after the system heard it\<close>

definition root_liftable :: "nat \<Rightarrow> sys \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "root_liftable t S d i \<longleftrightarrow> (\<forall>Sh. Sh \<subseteq> H \<longrightarrow> ROOT_K \<le> card Sh \<longrightarrow>
     (\<exists>t' S'. t \<le> t' \<and> reach t' S' \<and> d_cuts (s_dev S' d) i = None))"
  \<comment> \<open>any 5 of the 9 holders can remove it (rules 13 and 14)\<close>

definition owner_liftable :: "nat \<Rightarrow> sys \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> bool" where
  "owner_liftable t S d i \<longleftrightarrow> d_cuts (s_dev (sys_step t (SDeliver d (DLiftOwner i)) S) d) i = None"
  \<comment> \<open>rule 13, row "The owner": the owner's Lift removes it\<close>

definition part5 :: "nat \<Rightarrow> sys \<Rightarrow> bool" where
  "part5 t S \<longleftrightarrow>
     (\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> attacker_rec r \<longrightarrow>
        r_role r \<noteq> RRoot
      \<and> (lapses_by (cfgs d) r
         \<or> (r_role r = RAuth \<and> root_liftable t S d i)
         \<or> (r_role r = ROwner \<and> owner_liftable t S d i)))
   \<and> (\<forall>Sh d t' rid i sc ep w pub la. card (Sh \<inter> H) < ROOT_K \<longrightarrow>
        sys_step t' (SDeliver d (DLiftRoot rid i sc ep w Sh pub la)) S = S)
   \<and> (\<forall>Sh t' rid i sc ep w a. card (Sh \<inter> H) < ROOT_K \<longrightarrow> \<not> log_ok t' (s_log S) (ERestore rid i sc ep w Sh a))"

lemma part1_holds: "reach t S \<Longrightarrow> part1 t S"
proof -
  assume R: "reach t S"
  have A: "\<forall>d m t'. t \<le> t' \<longrightarrow>
        (let s = s_dev S d; S' = sys_step t' (SDeliver d (DCut m)) S; s' = s_dev S' d in
           (\<forall>mo u. may_consult (cfgs d) s' t' mo u \<longrightarrow> may_consult (cfgs d) s t' mo u)
         \<and> keeps_lease s s'
         \<and> (\<forall>L. lease_ok (cfgs d) s' t' L \<longrightarrow> lease_ok (cfgs d) s t' (L\<lparr>ls_epoch := d_epoch s\<rparr>))
         \<and> (\<forall>d'. d' \<noteq> d \<longrightarrow> s_dev S' d' = s_dev S d'))"
  proof (intro allI impI)
    fix d :: nat and m :: msg and t' :: nat assume tt: "t \<le> t'"
    let ?s = "s_dev S d"
    let ?m' = "m\<lparr>m_logged := m_logged m \<and> (\<exists>a. ECut (m_signer m) (m_id m) a (m_system m) (m_scope m) \<in> set (s_log S)),
                 m_clogged := m_clogged m \<and> (\<exists>a ts tid. m_confirms m = Some tid \<and> EConfirm (m_signer m) ts tid (m_scope m) a \<in> set (s_log S)),
                 m_step := step_proved (s_log S) m\<rparr>"
    have inv: "dinv (cfgs d) t' ?s" using reach_dinv[OF R] tt dinv_time by blast
    have eq: "s_dev (sys_step t' (SDeliver d (DCut m)) S) d = cut_step (cfgs d) t' ?m' ?s"
      by (simp add: sys_step_def dstep_def log_fix_def)
    have om: "only_more (cfgs d) t' ?s (cut_step (cfgs d) t' ?m' ?s)" by (rule om_cut_step)
    then have kl: "keeps_lease ?s (cut_step (cfgs d) t' ?m' ?s)" by (simp add: only_more_def)
    show "let s = s_dev S d; S' = sys_step t' (SDeliver d (DCut m)) S; s' = s_dev S' d in
           (\<forall>mo u. may_consult (cfgs d) s' t' mo u \<longrightarrow> may_consult (cfgs d) s t' mo u)
         \<and> keeps_lease s s'
         \<and> (\<forall>L. lease_ok (cfgs d) s' t' L \<longrightarrow> lease_ok (cfgs d) s t' (L\<lparr>ls_epoch := d_epoch s\<rparr>))
         \<and> (\<forall>d'. d' \<noteq> d \<longrightarrow> s_dev S' d' = s_dev S d')"
      unfolding Let_def eq using only_more_lowers[OF inv om] kl keeps_lease_ok[OF kl]
      by (auto simp: sys_step_def)
  qed
  have B: "\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_kind r \<in> {BrainOff} \<union> range RevokeModel \<union> range RevokeUse"
  proof (intro allI impI)
    fix d i r assume h: "d_cuts (s_dev S d) i = Some r"
    then have "r_kind r \<noteq> AutonomyStop" using reach_dinv[OF R, of d] by (auto simp: dinv_def rec_ok_def)
    then show "r_kind r \<in> {BrainOff} \<union> range RevokeModel \<union> range RevokeUse" by (cases "r_kind r") auto
  qed
  show ?thesis using A B by (simp add: part1_def)
qed

lemma part2_holds: "reach t S \<Longrightarrow> part2 S"
proof -
  assume R: "reach t S"
  show ?thesis unfolding part2_def
  proof (intro allI impI)
    fix d i r assume h: "d_cuts (s_dev S d) i = Some r" and b: "broad (r_scope r) \<or> r_bcast r \<or> is_auth (r_role r)"
    then have "r_cat r \<noteq> Hard" using reach_dinv[OF R, of d] by (auto simp: dinv_def rec_ok_def)
    then show "r_cat r \<in> {Soft, Controlled}" by (cases "r_cat r") auto
  qed
qed

lemma part3_holds: "reach t S \<Longrightarrow> part3 t S"
proof -
  assume R: "reach t S"
  show ?thesis unfolding part3_def Let_def
  proof (rule allI, intro conjI)
    fix d
    have inv: "dinv (cfgs d) t (s_dev S d)" by (rule reach_dinv[OF R])
    show "\<forall>i j ri rj. d_cuts (s_dev S d) i = Some ri \<longrightarrow> d_cuts (s_dev S d) j = Some rj \<longrightarrow>
          unconf_lasting ri \<longrightarrow> unconf_lasting rj \<longrightarrow> in_force (cfgs d) t ri \<longrightarrow> in_force (cfgs d) t rj \<longrightarrow>
          r_signer ri = r_signer rj \<longrightarrow> i = j"
      using inv by (auto simp: dinv_def one_unconf_def)
    show "\<forall>k w. win_cnt fst l_tm k w (d_lasting (s_dev S d)) \<le> MAX_LASTING"
      using inv by (simp add: dinv_def wins_ok_def)
    show "\<forall>k w. card {i. \<exists>r. d_cuts (s_dev S d) i = Some r \<and> r_lasting r \<and> r_signer r = k
                 \<and> w \<le> r_lasting_at r \<and> r_lasting_at r < w + WINDOW} \<le> MAX_LASTING"
      using lasting_card[OF inv] by blast
    show "\<forall>w. cntw (\<lambda>_. True) WINDOW snd w (d_unlogged (s_dev S d)) \<le> MAX_UNLOGGED"
      using inv by (simp add: dinv_def wins_ok_def)
    show "\<forall>i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow>
          (r_signer r, r_heard r) \<in> set (d_unlogged (s_dev S d))"
      using reach_sinv2[OF R] by (simp add: sinv2_def rinv_def)
    show "\<forall>i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_wide r \<longrightarrow> \<not> r_logged r \<longrightarrow> in_force (cfgs d) t r \<longrightarrow>
          r_heard r \<le> t \<and> t < r_heard r + DAY"
      using unlogged_lapses[OF inv] by blast
    show "\<forall>i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_lasting r \<longrightarrow> r_wide r \<and> r_logged r"
      using inv by (auto simp: dinv_def rec_ok_def)
    show "\<forall>k w. win_cnt fst snd k w (d_daily (s_dev S d)) \<le> MAX_DAILY"
      using inv by (simp add: dinv_def wins_ok_def)
    show "\<forall>i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_role r = RCC \<longrightarrow> in_force (cfgs d) t r \<longrightarrow>
          r_heard r \<le> t \<and> t < r_heard r + DAY"
      using inv by (auto simp: dinv_def rec_ok_def in_force_def lapses_def)
  qed
qed

lemma part4_holds: "reach t S \<Longrightarrow> part4 S"
proof -
  assume R: "reach t S"
  have si: "sinv t S" by (rule reach_sinv[OF R])
  have A: "\<forall>k w. (k \<in> AK \<or> k = rootkey) \<longrightarrow>
        wsum (win_cut k w) (s_log S) \<le> BUDGET
      \<and> length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) (s_log S)) \<le> 1
      \<and> length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) (s_log S)) \<le> 100
      \<and> (length (filter (\<lambda>e. win_cut k w e \<and> is_bc e) (s_log S)) = 1 \<longrightarrow>
         length (filter (\<lambda>e. win_cut k w e \<and> is_sg e) (s_log S)) = 0)"
    using si log_counts by (auto simp: sinv_def log_inv_def)
  have B: "\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> r_lasting r \<longrightarrow>
        (\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log S)) \<and> (r_system r = None \<or> r_system r = Some d)"
  proof (intro allI impI)
    fix d i r assume h: "d_cuts (s_dev S d) i = Some r" and la: "r_lasting r"
    have ok: "rec_ok (cfgs d) t (d_lasting (s_dev S d)) i r" using si h by (auto simp: sinv_def dinv_def)
    then have "r_logged r" using la by (simp add: rec_ok_def)
    then have "\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log S)"
      using si h by (auto simp: sinv_def link_def)
    moreover have "r_system r = None \<or> r_system r = Some d" using ok cfg_id[of d] by (simp add: rec_ok_def)
    ultimately show "(\<exists>a sc. ECut (r_signer r) i a (r_system r) sc \<in> set (s_log S)) \<and> (r_system r = None \<or> r_system r = Some d)"
      by blast
  qed
  show ?thesis using A B by (simp add: part4_def)
qed

lemma part5_rec:
  assumes R: "reach t S" and h: "d_cuts (s_dev S d) i = Some r" and a: "attacker_rec r"
  shows "r_role r \<noteq> RRoot
      \<and> (lapses_by (cfgs d) r
         \<or> (r_role r = RAuth \<and> root_liftable t S d i)
         \<or> (r_role r = ROwner \<and> owner_liftable t S d i))"
proof -
  have inv: "dinv (cfgs d) t (s_dev S d)" by (rule reach_dinv[OF R])
  have nr: "r_role r \<noteq> RRoot" by (rule attacker_not_root[OF inv h a])
  have ok: "rec_ok (cfgs d) t (d_lasting (s_dev S d)) i r" using inv h by (auto simp: dinv_def)
  have lb: "lapses (cfgs d) r \<Longrightarrow> lapses_by (cfgs d) r" by (auto simp: lapses_by_def in_force_def)
  have X: "lapses_by (cfgs d) r \<or> (r_role r = RAuth \<and> root_liftable t S d i)
         \<or> (r_role r = ROwner \<and> owner_liftable t S d i)"
  proof (cases "r_role r")
    case RAuth
    show ?thesis
    proof (cases "c_root (cfgs d) \<and> r_lasting r")
      case True
      then have "root_liftable t S d i" using root_lift_exists[OF R _ h] by (auto simp: root_liftable_def)
      then show ?thesis using RAuth by blast
    next
      case False
      then have "lapses (cfgs d) r" using ok RAuth by (auto simp: rec_ok_def lapses_def is_auth_def)
      then show ?thesis using lb by blast
    qed
  next
    case RCC
    then have "lapses (cfgs d) r" by (auto simp: lapses_def)
    then show ?thesis using lb by blast
  next
    case ROwner
    have "owner_liftable t S d i"
      using h ROwner by (simp add: owner_liftable_def sys_step_def log_fix_def dstep_def lift_owner_def
          remove_cut_def)
    then show ?thesis using ROwner by blast
  qed (use nr a in \<open>auto simp: attacker_rec_def\<close>)
  show ?thesis using nr X by blast
qed

lemma part5_holds:
  assumes R: "reach t S"
  shows "part5 t S"
proof -
  have A: "\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> attacker_rec r \<longrightarrow>
        r_role r \<noteq> RRoot
      \<and> (lapses_by (cfgs d) r
         \<or> (r_role r = RAuth \<and> root_liftable t S d i)
         \<or> (r_role r = ROwner \<and> owner_liftable t S d i))"
    by (intro allI impI, rule part5_rec[OF R])
  have B: "\<forall>Sh d t' rid i sc ep w pub la. card (Sh \<inter> H) < ROOT_K \<longrightarrow>
        sys_step t' (SDeliver d (DLiftRoot rid i sc ep w Sh pub la)) S = S"
    by (intro allI impI, rule few_cannot_lift(1))
  have C: "\<forall>Sh t' rid i sc ep w a. card (Sh \<inter> H) < ROOT_K \<longrightarrow> \<not> log_ok t' (s_log S) (ERestore rid i sc ep w Sh a)"
    by (intro allI impI, rule few_cannot_lift(2))
  show ?thesis using A B C unfolding part5_def by blast
qed

lemma part6_holds: "reach t S \<Longrightarrow> part6 t S"
proof -
  assume R: "reach t S"
  have A: "\<And>d. rinv (cfgs d) t (s_dev S d)" using reach_sinv2[OF R] by (simp add: sinv2_def)
  have B: "\<And>d ev t'. t \<le> t' \<Longrightarrow> ring_caps (d_ring (s_dev (sys_step t' (SDeliver d ev) S) d))"
  proof -
    fix d ev t' assume tt: "t \<le> t'"
    have "reach t' (sys_step t' (SDeliver d ev) S)" by (rule reach.step[OF R tt])
    then show "ring_caps (d_ring (s_dev (sys_step t' (SDeliver d ev) S) d))"
      using reach_sinv2 by (simp add: sinv2_def rinv_def)
  qed
  have C: "\<And>d i r. d_cuts (s_dev S d) i = Some r \<Longrightarrow> counts (r_role r) \<Longrightarrow>
      (\<exists>\<tau>. \<tau> \<le> t \<and> (r_signer r, i, \<tau>) \<in> set (d_ring (s_dev S d)))"
  proof -
    fix d i r assume "d_cuts (s_dev S d) i = Some r" "counts (r_role r)"
    then obtain \<tau> where "(r_signer r, i, \<tau>) \<in> set (d_ring (s_dev S d))"
      using A[of d] unfolding rinv_def by blast
    moreover then have "\<tau> \<le> t" using A[of d] by (fastforce simp: rinv_def)
    ultimately show "\<exists>\<tau>. \<tau> \<le> t \<and> (r_signer r, i, \<tau>) \<in> set (d_ring (s_dev S d))" by blast
  qed
  show ?thesis using A B C by (auto simp: part6_def Let_def rinv_def)
qed

lemma part7_holds: "reach t S \<Longrightarrow> part7 t S"
  unfolding part7_def Let_def
  by (auto simp: sys_step_def dstep_def log_fix_def cut_step_def normal_cut_def fresh_cut_def
      new_plain_def admit_def step_ok_def counts_def add_cut_def mk_rec_def is_auth_def valid_cut_def
      self_cut_def self_rec_def)

lemma take_Suc_nth: "n < length lg \<Longrightarrow> take (Suc n) lg = take n lg @ [lg ! n]"
  by (simp add: take_Suc_conv_app_nth)

lemma wf_nth: "wf_log lg \<Longrightarrow> n < length lg \<Longrightarrow> entry_ok (take n lg) (lg ! n)"
  by (simp add: wf_log_def log_ok_def)

lemma gsum_snoc: "0 < W \<Longrightarrow> gcount x \<Longrightarrow> gsum g W (e_at x) (xs @ [x]) = greach x g + gsum g W (e_at x) xs"
  by (simp add: gsum_def)

lemma entry_group: "entry_ok lg x \<Longrightarrow> gcount x \<Longrightarrow> group_ok x lg"
  by (cases x) auto

lemma part8_holds: "reach t S \<Longrightarrow> part8 S"
proof -
  assume R: "reach t S"
  have wf: "wf_log (s_log S)" using reach_sinv2[OF R] by (simp add: sinv2_def)
  show ?thesis unfolding part8_def Let_def
  proof (intro allI impI)
    fix n g assume n: "n < length (s_log S)" and gc: "gcount (s_log S ! n)"
      and big: "GROUP_MIN \<le> gsize g (e_at (s_log S ! n)) (take n (s_log S))"
    let ?x = "s_log S ! n" and ?p = "take n (s_log S)"
    have go: "group_ok ?x ?p" using entry_group wf_nth[OF wf n] gc by blast
    have pos: "0 < DAY" "0 < WINDOW" "0 < YEAR" by (simp_all add: DAY_def WINDOW_def YEAR_def)
    show "gsum g DAY (e_at ?x) (take (Suc n) (s_log S)) \<le> gcap PCT_DAY (gsize g (e_at ?x) ?p)
        \<and> gsum g WINDOW (e_at ?x) (take (Suc n) (s_log S)) \<le> gcap PCT_MONTH (gsize g (e_at ?x) ?p)
        \<and> gsum g YEAR (e_at ?x) (take (Suc n) (s_log S)) \<le> gcap PCT_YEAR (gsize g (e_at ?x) ?p)"
      using go pos gc big by (simp add: take_Suc_nth[OF n] gsum_snoc group_ok_def)
  qed
qed

lemma spend_snoc: "0 < W \<Longrightarrow> applied k x \<Longrightarrow> spend k W (e_at x) (xs @ [x]) = weight x + spend k W (e_at x) xs"
proof -
  assume "0 < W" "applied k x"
  moreover have "\<not> refused k x" using \<open>applied k x\<close> by (cases x) auto
  ultimately show ?thesis by (simp add: spend_def wsum_append)
qed

lemma entry_key:
  assumes "entry_ok lg x" "applied k x" "k \<in> AK \<or> k = rootkey"
  shows "key_ok k (e_at x) (weight x) lg \<and> log_first k (weight x) (e_at x) lg"
  using assms by (cases x) auto

lemma part9_holds: "reach t S \<Longrightarrow> part9 S"
proof -
  assume R: "reach t S"
  have wf: "wf_log (s_log S)" using reach_sinv2[OF R] by (simp add: sinv2_def)
  show ?thesis unfolding part9_def Let_def
  proof (intro allI impI)
    fix n k assume n: "n < length (s_log S)" and ap: "applied k (s_log S ! n)" and k: "k \<in> AK \<or> k = rootkey"
    let ?x = "s_log S ! n" and ?p = "take n (s_log S)"
    have ko: "key_ok k (e_at ?x) (weight ?x) ?p" and lf: "log_first k (weight ?x) (e_at ?x) ?p"
      using entry_key[OF wf_nth[OF wf n] ap k] by auto
    have pos: "0 < WINDOW" "0 < YEAR" by (simp_all add: DAY_def WINDOW_def YEAR_def)
    have n0: "0 < n" using lf by (auto simp: log_first_def)
    have "take n (s_log S) = take (n - 1) (s_log S) @ [s_log S ! (n - 1)]"
      using n0 n take_Suc_conv_app_nth[of "n - 1" "s_log S"] by simp
    then have "last ?p = s_log S ! (n - 1)" by simp
    then have at: "s_log S ! (n - 1) = EAttempt k (weight ?x) False (e_at ?x)" using lf by (simp add: log_first_def)
    show "spend k WINDOW (e_at ?x) (take (Suc n) (s_log S)) \<le> kbudget k BUDGET (e_at ?x) ?p
        \<and> spend k YEAR (e_at ?x) (take (Suc n) (s_log S)) \<le> kbudget k BUDGET_YEAR (e_at ?x) ?p
        \<and> 0 < n \<and> s_log S ! (n - 1) = EAttempt k (weight ?x) False (e_at ?x)"
      using ko pos ap n0 at by (simp add: take_Suc_nth[OF n] spend_snoc key_ok_def)
  qed
qed

lemma part10_holds: "reach t S \<Longrightarrow> part10 S"
proof -
  assume R: "reach t S"
  have wf: "wf_log (s_log S)" and iss: "iss_inv (s_log S)" using reach_sinv2[OF R] by (auto simp: sinv2_def)
  have p9: "part9 S" using part9_holds[OF R] .
  have A: "\<forall>n < length (s_log S). \<forall>k f. applied k (s_log S ! n) \<longrightarrow> k \<in> AK \<longrightarrow> k \<noteq> rootkey
      \<longrightarrow> fcert k (take n (s_log S)) = Some f \<longrightarrow> e_at (s_log S ! n) < f + PROBATION \<longrightarrow>
        spend k WINDOW (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> BUDGET div PROB_DIV
      \<and> spend k YEAR (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> BUDGET_YEAR div PROB_DIV"
  proof (intro allI impI)
    fix n k f assume n: "n < length (s_log S)" and ap: "applied k (s_log S ! n)" and kA: "k \<in> AK"
      and kr: "k \<noteq> rootkey" and fc: "fcert k (take n (s_log S)) = Some f"
      and lt: "e_at (s_log S ! n) < f + PROBATION"
    have pr: "probation k (e_at (s_log S ! n)) (take n (s_log S))" using kr fc lt by (simp add: probation_def)
    have "spend k WINDOW (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> kbudget k BUDGET (e_at (s_log S ! n)) (take n (s_log S))
        \<and> spend k YEAR (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> kbudget k BUDGET_YEAR (e_at (s_log S ! n)) (take n (s_log S))"
      using p9[unfolded part9_def Let_def, rule_format, OF n ap] kA by blast
    then show "spend k WINDOW (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> BUDGET div PROB_DIV
      \<and> spend k YEAR (e_at (s_log S ! n)) (take (Suc n) (s_log S)) \<le> BUDGET_YEAR div PROB_DIV"
      using pr by (simp add: kbudget_def)
  qed
  have B: "\<forall>n < length (s_log S). \<forall>k h nw a. s_log S ! n = ECert k h nw a \<longrightarrow> nw = (fcert k (take n (s_log S)) = None)"
    using wf by (auto simp: wf_log_def log_ok_def)
  show ?thesis using A B iss by (simp add: part10_def iss_inv_def)
qed

lemma part11_holds: "reach t S \<Longrightarrow> part11 S"
  using reach_sinv2 by (simp add: part11_def sinv2_def rinv_def)

lemma part12_holds: "reach t S \<Longrightarrow> part12 S"
proof -
  assume R: "reach t S"
  have s2: "sinv2 t S" by (rule reach_sinv2[OF R])
  have A: "\<forall>d i r. d_cuts (s_dev S d) i = Some r \<longrightarrow> broad (r_scope r) \<longrightarrow> r_role r \<noteq> ROwner \<longrightarrow>
        bucket (r_signer r) i d < bp (r_step r)"
    using s2 by (auto simp: sinv2_def rinv_def cfg_id)
  have B: "\<forall>n < length (s_log S). \<forall>k i st res a. s_log S ! n = ERollout k i st res a \<longrightarrow>
        rollout_ok (take n (s_log S)) k i st res a"
    using s2 by (auto simp: sinv2_def wf_log_def log_ok_def)
  show ?thesis using A B s2 by (auto simp: part12_def sinv2_def step_link_def Let_def)
qed

text \<open>Parts 1 to 12 together: for every trace (any number of devices, keys, cuts, any
  period), against an attacker holding every key in K (never the root key) and the shares of SA
  (fewer than 5 of the 9), and whatever the number of keys
  (part 3 counting unlogged wide cuts over all signers).\<close>
theorem sannata_parts_1_to_12:
  assumes "reach t S"
  shows "part1 t S \<and> part2 S \<and> part3 t S \<and> part4 S \<and> part5 t S \<and> part6 t S \<and> part7 t S
       \<and> part8 S \<and> part9 S \<and> part10 S \<and> part11 S \<and> part12 S"
  using part1_holds[OF assms] part2_holds[OF assms] part3_holds[OF assms] part4_holds[OF assms]
    part5_holds[OF assms] part6_holds[OF assms] part7_holds[OF assms] part8_holds[OF assms]
    part9_holds[OF assms] part10_holds[OF assms] part11_holds[OF assms] part12_holds[OF assms] by blast

end


section \<open>A safety cut needs two parties to lift (part 11, safety cuts)\<close>

text \<open>API 7.4 rules 13, 13.1 and 13.2; Warden 6.3 rule 5. One device and the owner's cuts, each
  ordinary or a safety cut (\<open>safety: true\<close>, or a tamper or fault cut). The parties who may approve
  the Lift of a safety cut: the owner, a second owner credential and a person at the Command Center;
  on a single-person product only the owner. The attacker has persuaded every person: any party
  approves any Lift at any time. Parties are counted, not signatures.\<close>

datatype party = POwner | POwner2 | PCC
datatype skind = SOrdinary | SSafety
datatype sstate = SNone | SIn | SLifted

lemma finite_party: "finite (A :: party set)"
proof (rule finite_subset)
  show "A \<subseteq> {POwner, POwner2, PCC}" by (auto intro: party.exhaust)
qed simp

record sls =
  sl_now :: nat
  sl_kind :: "nat \<Rightarrow> skind"
  sl_st :: "nat \<Rightarrow> sstate"
  sl_appr :: "nat \<Rightarrow> party set"
  sl_one :: "nat \<Rightarrow> nat option"
  sl_two :: "nat \<Rightarrow> nat option"
  sl_via :: "nat \<Rightarrow> party set"
  sl_at :: "nat \<Rightarrow> nat"
  \<comment> \<open>per cut: its kind and state, the parties whose approval of its Lift the device holds, when the
     owner approved, when the owner and another party had both approved; ghosts: the parties of the
     Lift that lifted it, and when\<close>

definition sl_init :: sls where
  "sl_init = \<lparr>sl_now = 0, sl_kind = (\<lambda>_. SOrdinary), sl_st = (\<lambda>_. SNone), sl_appr = (\<lambda>_. {}),
     sl_one = (\<lambda>_. None), sl_two = (\<lambda>_. None), sl_via = (\<lambda>_. {}), sl_at = (\<lambda>_. 0)\<rparr>"

definition parties :: "bool \<Rightarrow> party set" where
  "parties single = (if single then {POwner} else UNIV)"

datatype slev = LCut nat skind | LApprove nat party | LApply nat | LTick

fun sl_step :: "bool \<Rightarrow> slev \<Rightarrow> sls \<Rightarrow> sls" where
  "sl_step single (LCut c k) S = (if sl_st S c = SNone
     then S\<lparr>sl_st := (sl_st S)(c := SIn), sl_kind := (sl_kind S)(c := k)\<rparr> else S)"
  \<comment> \<open>rule 13.2: \<open>safety\<close> never makes a cut harder to place\<close>
| "sl_step single (LApprove c p) S = (if sl_st S c = SIn \<and> p \<in> parties single then
     (if sl_kind S c = SOrdinary then
        (if p = POwner then S\<lparr>sl_st := (sl_st S)(c := SLifted), sl_via := (sl_via S)(c := {POwner}),
                              sl_at := (sl_at S)(c := sl_now S)\<rparr> else S)
      else (let A = insert p (sl_appr S c) in
        S\<lparr>sl_appr := (sl_appr S)(c := A),
          sl_one := (sl_one S)(c := (if sl_one S c = None \<and> p = POwner then Some (sl_now S) else sl_one S c)),
          sl_two := (sl_two S)(c := (if sl_two S c = None \<and> POwner \<in> A \<and> 2 \<le> card A then Some (sl_now S) else sl_two S c))\<rparr>))
     else S)"
  \<comment> \<open>the owner's own ordinary cut: one step; a safety cut: the approval is held\<close>
| "sl_step single (LApply c) S = (if sl_st S c = SIn \<and> sl_kind S c = SSafety
       \<and> ((\<exists>t. sl_two S c = Some t \<and> t + HOUR \<le> sl_now S)
          \<or> (single \<and> (\<exists>t. sl_one S c = Some t \<and> t + DAY \<le> sl_now S)))
     then S\<lparr>sl_st := (sl_st S)(c := SLifted), sl_via := (sl_via S)(c := sl_appr S c), sl_at := (sl_at S)(c := sl_now S)\<rparr>
     else S)"
  \<comment> \<open>two parties and the hour from the second approval; on a single-person product, the owner and 24 hours\<close>
| "sl_step single LTick S = S\<lparr>sl_now := Suc (sl_now S)\<rparr>"

inductive sl_reach :: "bool \<Rightarrow> sls \<Rightarrow> bool" for single where
  sl_reach_init: "sl_reach single sl_init"
| sl_reach_step: "sl_reach single S \<Longrightarrow> sl_reach single (sl_step single ev S)"

definition part11_safety :: "bool \<Rightarrow> sls \<Rightarrow> bool" where
  "part11_safety single S \<longleftrightarrow>
     (\<forall>c. sl_st S c = SLifted \<and> sl_kind S c = SSafety \<longrightarrow>
        (POwner \<in> sl_via S c \<and> 2 \<le> card (sl_via S c) \<and> (\<exists>t. sl_two S c = Some t \<and> t + HOUR \<le> sl_at S c))
      \<or> (single \<and> sl_via S c = {POwner} \<and> (\<exists>t. sl_one S c = Some t \<and> t + DAY \<le> sl_at S c)))
   \<and> (\<forall>c. sl_st S c = SLifted \<and> sl_kind S c = SOrdinary \<longrightarrow> sl_via S c = {POwner})
   \<and> (\<forall>c. sl_st S c = SIn \<and> sl_kind S c = SOrdinary \<longrightarrow> sl_st (sl_step single (LApprove c POwner) S) c = SLifted)
   \<and> (\<forall>c k. sl_st S c = SNone \<longrightarrow> sl_st (sl_step single (LCut c k) S) c = SIn)"
  \<comment> \<open>no safety cut is lifted but by the owner and another party, an hour or more after the second
     approval, or, on a single-person product only, by the owner alone 24 hours or more after the
     approval; an ordinary owner cut is lifted by the owner at once; every cut is placed at once\<close>

definition sl_inv :: "bool \<Rightarrow> sls \<Rightarrow> bool" where
  "sl_inv single S \<longleftrightarrow> (\<forall>c. sl_appr S c \<subseteq> parties single)
   \<and> (\<forall>c t. sl_two S c = Some t \<longrightarrow> POwner \<in> sl_appr S c \<and> 2 \<le> card (sl_appr S c))
   \<and> (\<forall>c t. sl_one S c = Some t \<longrightarrow> POwner \<in> sl_appr S c)
   \<and> (\<forall>c. sl_st S c = SLifted \<and> sl_kind S c = SSafety \<longrightarrow>
        (POwner \<in> sl_via S c \<and> 2 \<le> card (sl_via S c) \<and> (\<exists>t. sl_two S c = Some t \<and> t + HOUR \<le> sl_at S c))
      \<or> (single \<and> sl_via S c = {POwner} \<and> (\<exists>t. sl_one S c = Some t \<and> t + DAY \<le> sl_at S c)))
   \<and> (\<forall>c. sl_st S c = SLifted \<and> sl_kind S c = SOrdinary \<longrightarrow> sl_via S c = {POwner})"

lemma sl_inv_init: "sl_inv single sl_init"
  by (simp add: sl_inv_def sl_init_def)

lemma card_insert_ge: "2 \<le> card (A :: party set) \<Longrightarrow> 2 \<le> card (insert p A)"
proof -
  assume a: "2 \<le> card A"
  have "card A \<le> card (insert p A)" by (rule card_mono[OF finite_party subset_insertI])
  then show ?thesis using a by linarith
qed

lemma sl_inv_approve: "sl_inv single S \<Longrightarrow> sl_inv single (sl_step single (LApprove c p) S)"
  using card_insert_ge[of "sl_appr S c" p]
  by (auto simp: sl_inv_def Let_def split: if_splits)

lemma sl_inv_apply: "sl_inv single S \<Longrightarrow> sl_inv single (sl_step single (LApply c) S)"
proof -
  assume I: "sl_inv single S"
  show ?thesis
  proof (cases "sl_st S c = SIn \<and> sl_kind S c = SSafety
       \<and> ((\<exists>t. sl_two S c = Some t \<and> t + HOUR \<le> sl_now S)
          \<or> (single \<and> (\<exists>t. sl_one S c = Some t \<and> t + DAY \<le> sl_now S)))")
    case True
    have single_owner: "single \<Longrightarrow> POwner \<in> sl_appr S c \<Longrightarrow> sl_appr S c = {POwner}"
      using I by (auto simp: sl_inv_def parties_def)
    have "(POwner \<in> sl_appr S c \<and> 2 \<le> card (sl_appr S c) \<and> (\<exists>t. sl_two S c = Some t \<and> t + HOUR \<le> sl_now S))
      \<or> (single \<and> sl_appr S c = {POwner} \<and> (\<exists>t. sl_one S c = Some t \<and> t + DAY \<le> sl_now S))"
      using True I single_owner by (auto simp: sl_inv_def)
    then show ?thesis using I True by (auto simp: sl_inv_def)
  next
    case False
    then have "sl_step single (LApply c) S = S" by (simp only: sl_step.simps if_not_P[OF False] if_False)
    then show ?thesis using I by simp
  qed
qed

lemma sl_inv_cut: "sl_inv single S \<Longrightarrow> sl_inv single (sl_step single (LCut c k) S)"
  by (auto simp: sl_inv_def)

lemma sl_inv_tick: "sl_inv single S \<Longrightarrow> sl_inv single (sl_step single LTick S)"
  by (simp add: sl_inv_def)

lemma sl_inv_step: "sl_inv single S \<Longrightarrow> sl_inv single (sl_step single ev S)"
  by (induct ev) (blast intro: sl_inv_cut sl_inv_approve sl_inv_apply sl_inv_tick)+

lemma sl_reach_inv: "sl_reach single S \<Longrightarrow> sl_inv single S"
  by (induct rule: sl_reach.induct) (simp_all add: sl_inv_init sl_inv_step)

lemma part11_safety_holds: "sl_reach single S \<Longrightarrow> part11_safety single S"
  using sl_reach_inv[of single S] by (auto simp: part11_safety_def sl_inv_def parties_def)

section \<open>Shield 2: the Warden checks a fresh proof itself (part 16)\<close>

text \<open>API 7.4 rules 10.2, 10.3, 10.6 and 14; Warden 5 rule 12, 6.2 rule 5 and 6.3 rule 2. One device
  with a Warden and a pinned root, one wide cut and its Lift. \<open>w_heads\<close> are the heads a quorum of
  the Warden's pinned witness keys signed: the honest witnesses sign the log as it is, dated with the
  time, and the dishonest ones are below quorum. The Command Center writes its entries when it likes;
  the host and the Core deliver the cut and the Lift any number of times, with any head, and keep the
  Warden off for a while. The Warden checks every proof with its own trusted time: its floor, raised
  to each witnessed head it takes and grown by its counter while it is on. A cut with no fresh proof is
  provisional (its lapse is not timed here: it only ends the cut); a Lift with no fresh proof waits.\<close>

definition FRESH :: nat where "FRESH = HOUR"
  \<comment> \<open>rule 10.6: a proof counts only under a head at most 1 hour older than trusted time\<close>

datatype went = WECut | WELift
datatype wcut = WCNone | WCProv | WCLast | WCLifted | WCLapsed
datatype wlift = WLNone | WLPending | WLHeld

type_synonym whead = "nat \<times> went set"

record wst =
  w_now :: nat
  w_on :: bool
  w_floor :: nat
  w_log :: "went set"
  w_heads :: "whead set"
  w_cut :: wcut
  w_lift :: wlift
  w_hold :: nat
  w_cutvia :: "whead \<times> nat"
  w_liftvia :: "whead \<times> nat"

definition w_init :: wst where
  "w_init = \<lparr>w_now = 0, w_on = True, w_floor = 0, w_log = {}, w_heads = {}, w_cut = WCNone,
     w_lift = WLNone, w_hold = 0, w_cutvia = ((0, {}), 0), w_liftvia = ((0, {}), 0)\<rparr>"

definition w_floor1 :: "wst \<Rightarrow> whead \<Rightarrow> nat" where
  "w_floor1 S h = (if h \<in> w_heads S then max (w_floor S) (fst h) else w_floor S)"

definition w_valid :: "wst \<Rightarrow> whead \<Rightarrow> went \<Rightarrow> bool" where
  "w_valid S h e \<longleftrightarrow> h \<in> w_heads S \<and> e \<in> snd h \<and> w_floor1 S h - fst h \<le> FRESH"
  \<comment> \<open>the Warden's own check: a quorum signed the head, the head holds the entry, and it is fresh\<close>

datatype wev = WWrite went | WWitness | WDeliverCut whead | WDeliverLift whead | WSeeHead whead
  | WApply | WLapse | WTick | WPower

fun w_step :: "wev \<Rightarrow> wst \<Rightarrow> wst" where
  "w_step (WWrite e) S = (if e = WELift \<and> WECut \<notin> w_log S then S else S\<lparr>w_log := insert e (w_log S)\<rparr>)"
| "w_step WWitness S = S\<lparr>w_heads := insert (w_now S, w_log S) (w_heads S)\<rparr>"
| "w_step (WDeliverCut h) S = (if w_on S \<and> w_cut S \<in> {WCNone, WCProv} then
     (if w_valid S h WECut then S\<lparr>w_floor := w_floor1 S h, w_cut := WCLast, w_cutvia := (h, w_floor1 S h)\<rparr>
      else S\<lparr>w_floor := w_floor1 S h, w_cut := WCProv\<rparr>) else S)"
| "w_step (WDeliverLift h) S = (if w_on S \<and> w_cut S \<in> {WCProv, WCLast} \<and> w_lift S \<in> {WLNone, WLPending} then
     (if w_valid S h WELift then S\<lparr>w_floor := w_floor1 S h, w_lift := WLHeld, w_hold := 0, w_liftvia := (h, w_floor1 S h)\<rparr>
      else S\<lparr>w_floor := w_floor1 S h, w_lift := WLPending\<rparr>) else S)"
| "w_step (WSeeHead h) S = (if w_on S \<and> h \<in> w_heads S then S\<lparr>w_floor := max (w_floor S) (fst h)\<rparr> else S)"
| "w_step WApply S = (if w_on S \<and> w_lift S = WLHeld \<and> HOUR \<le> w_hold S \<and> w_cut S \<in> {WCProv, WCLast}
     then S\<lparr>w_cut := WCLifted\<rparr> else S)"
| "w_step WLapse S = (if w_on S \<and> w_cut S = WCProv then S\<lparr>w_cut := WCLapsed\<rparr> else S)"
| "w_step WTick S = (if w_on S then S\<lparr>w_now := Suc (w_now S), w_floor := Suc (w_floor S),
     w_hold := (if w_lift S = WLHeld then Suc (w_hold S) else w_hold S)\<rparr> else S\<lparr>w_now := Suc (w_now S)\<rparr>)"
| "w_step WPower S = S\<lparr>w_on := \<not> w_on S\<rparr>"

inductive w_reach :: "wst \<Rightarrow> bool" where
  w_reach_init: "w_reach w_init"
| w_reach_step: "w_reach S \<Longrightarrow> w_reach (w_step ev S)"

definition w_proof_ok :: "wst \<Rightarrow> whead \<times> nat \<Rightarrow> went \<Rightarrow> bool" where
  "w_proof_ok S v e \<longleftrightarrow> fst v \<in> w_heads S \<and> e \<in> snd (fst v) \<and> e \<in> w_log S \<and> snd v - fst (fst v) \<le> FRESH"
  \<comment> \<open>the head \<open>fst v\<close> has a quorum and holds the entry, which is in the log, and was at most an hour
     old on the Warden's trusted time \<open>snd v\<close> when the Warden took it\<close>

definition part16 :: "wst \<Rightarrow> bool" where
  "part16 S \<longleftrightarrow> (w_cut S = WCLast \<longrightarrow> w_proof_ok S (w_cutvia S) WECut)
     \<and> (w_lift S = WLHeld \<longrightarrow> w_proof_ok S (w_liftvia S) WELift)
     \<and> (w_cut S = WCLifted \<longrightarrow> w_lift S = WLHeld \<and> w_proof_ok S (w_liftvia S) WELift \<and> HOUR \<le> w_hold S)
     \<and> (\<forall>h. w_on S \<longrightarrow> w_cut S \<in> {WCNone, WCProv} \<longrightarrow> w_cut (w_step (WDeliverCut h) S) \<in> {WCProv, WCLast})"
  \<comment> \<open>a lasting wide cut and a held or applied Lift each rest on a fresh witnessed head holding its
     entry; a Lift acts only an hour after the Warden held it with that proof; and a stale or missing
     proof never refuses a cut: it is provisional or lasting\<close>

definition w_inv :: "wst \<Rightarrow> bool" where
  "w_inv S \<longleftrightarrow> (w_cut S = WCLast \<longrightarrow> w_proof_ok S (w_cutvia S) WECut)
     \<and> (w_lift S = WLHeld \<longrightarrow> w_proof_ok S (w_liftvia S) WELift)
     \<and> (w_cut S = WCLifted \<longrightarrow> w_lift S = WLHeld \<and> HOUR \<le> w_hold S)
     \<and> (\<forall>h\<in>w_heads S. snd h \<subseteq> w_log S)"

lemma w_inv_init: "w_inv w_init"
  by (simp add: w_inv_def w_init_def)

lemma w_inv_step: "w_inv S \<Longrightarrow> w_inv (w_step ev S)"
  by (cases ev) (auto simp: w_inv_def w_proof_ok_def w_valid_def w_floor1_def split: if_splits)

lemma w_reach_inv: "w_reach S \<Longrightarrow> w_inv S"
  by (induct rule: w_reach.induct) (simp_all add: w_inv_init w_inv_step)

lemma part16_holds: "w_reach S \<Longrightarrow> part16 S"
  using w_reach_inv[of S] by (auto simp: part16_def w_inv_def)

section \<open>Shield 2: counted means obeyed (part 17)\<close>

text \<open>CC 4.6 rule 10 and 6.2 rule 11; API 7.4 rule 9.9; Warden 6.2 rule 10. The registry is a set of
  signed facts: each device joins and leaves by a \<open>member\<close> entry it signs itself, and no Command
  Center can sign one. Any number of Command Centers write cut entries to one log, each with a reach
  (the devices it says the cut reaches, under \<open>reachRoot\<close>) and a census claim of any size. The
  witnesses ignore the claim: they cosign a cut entry only if its reach lies in the group by the
  member entries, and the devices reached by all cut entries on the log, from every Command Center,
  stay within the cap of the group's size by the member entries (2 % from 100 members). A device obeys
  a cut as lasting only with the inclusion of its own ID in the reach. All cuts are in one window
  (part 8 has the windows).\<close>

definition REG_MIN :: nat where "REG_MIN = 100"
  \<comment> \<open>CC 4.6 rule 4: groups of fewer than 100 members have no group cap\<close>
definition REG_DIV :: nat where "REG_DIV = 50"
  \<comment> \<open>CC 4.6 rule 4: 2 % of the group in a day\<close>

record rgs =
  g_member :: "nat set"
  g_cuts :: "(nat \<times> nat set \<times> nat) list"
  g_obey :: "(nat \<times> nat \<times> bool) set"
  \<comment> \<open>\<open>g_cuts\<close>: the cosigned cut entries (Command Center, reach, the group's size by the member
     entries then); \<open>g_obey\<close>: (device, entry, as lasting)\<close>

definition g_init :: rgs where "g_init = \<lparr>g_member = {}, g_cuts = [], g_obey = {}\<rparr>"

definition g_R :: "rgs \<Rightarrow> nat \<Rightarrow> nat set" where "g_R S n = fst (snd (g_cuts S ! n))"
definition g_z :: "rgs \<Rightarrow> nat \<Rightarrow> nat" where "g_z S n = snd (snd (g_cuts S ! n))"
definition g_used :: "rgs \<Rightarrow> nat set" where "g_used S = \<Union> ((\<lambda>x. fst (snd x)) ` set (g_cuts S))"
definition g_upto :: "rgs \<Rightarrow> nat \<Rightarrow> nat set" where
  "g_upto S n = \<Union> ((\<lambda>x. fst (snd x)) ` set (take (Suc n) (g_cuts S)))"

datatype gev = GJoin nat | GLeave nat | GWrite nat "nat set" nat | GObey nat nat
  \<comment> \<open>\<open>GWrite c R claim\<close>: Command Center c writes a cut entry with reach R and census claim\<close>

fun g_step :: "gev \<Rightarrow> rgs \<Rightarrow> rgs" where
  "g_step (GJoin d) S = S\<lparr>g_member := insert d (g_member S)\<rparr>"
| "g_step (GLeave d) S = S\<lparr>g_member := g_member S - {d}\<rparr>"
| "g_step (GWrite c R claim) S = (if R \<noteq> {} \<and> R \<subseteq> g_member S
       \<and> (REG_MIN \<le> card (g_member S) \<longrightarrow> card (g_used S \<union> R) \<le> card (g_member S) div REG_DIV)
     then S\<lparr>g_cuts := g_cuts S @ [(c, R, card (g_member S))]\<rparr> else S)"
| "g_step (GObey d n) S = (if n < length (g_cuts S)
     then S\<lparr>g_obey := insert (d, n, d \<in> g_R S n) (g_obey S)\<rparr> else S)"

inductive g_reach :: "rgs \<Rightarrow> bool" where
  g_reach_init: "g_reach g_init"
| g_reach_step: "g_reach S \<Longrightarrow> g_reach (g_step ev S)"

definition part17 :: "rgs \<Rightarrow> bool" where
  "part17 S \<longleftrightarrow> (\<forall>d n. (d, n, True) \<in> g_obey S \<longrightarrow> n < length (g_cuts S) \<and> d \<in> g_R S n)
     \<and> (\<forall>n < length (g_cuts S). REG_MIN \<le> g_z S n \<longrightarrow>
          card (g_upto S n) \<le> g_z S n div REG_DIV
        \<and> card {d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S} \<le> g_z S n div REG_DIV)"
  \<comment> \<open>a device obeys a cut as lasting only if the cut's reach holds it; and up to each cut entry
     written while the group had a cap, the devices reached by the entries of every Command Center,
     and so the devices that obey them as lasting, are within the cap of the group's true size\<close>

definition g_inv :: "rgs \<Rightarrow> bool" where
  "g_inv S \<longleftrightarrow> finite (g_member S) \<and> (\<forall>x \<in> set (g_cuts S). finite (fst (snd x)))
     \<and> (\<forall>d n. (d, n, True) \<in> g_obey S \<longrightarrow> n < length (g_cuts S) \<and> d \<in> g_R S n)
     \<and> (\<forall>n < length (g_cuts S). REG_MIN \<le> g_z S n \<longrightarrow> card (g_upto S n) \<le> g_z S n div REG_DIV)"

lemma g_inv_init: "g_inv g_init"
  by (simp add: g_inv_def g_init_def)

lemma g_inv_write:
  assumes I: "g_inv S"
    and ok: "R \<noteq> {}" "R \<subseteq> g_member S"
      "REG_MIN \<le> card (g_member S) \<longrightarrow> card (g_used S \<union> R) \<le> card (g_member S) div REG_DIV"
  shows "g_inv (S\<lparr>g_cuts := g_cuts S @ [(c, R, card (g_member S))]\<rparr>)" (is "g_inv ?S")
proof -
  let ?x = "(c, R, card (g_member S))" and ?l = "length (g_cuts S)"
  have finR: "finite R" using I ok(2) finite_subset by (auto simp: g_inv_def)
  have nth: "\<And>n. n < ?l \<Longrightarrow> g_cuts ?S ! n = g_cuts S ! n" by (simp add: nth_append)
  have A: "\<forall>x \<in> set (g_cuts ?S). finite (fst (snd x))" using I finR by (auto simp: g_inv_def)
  have B: "\<forall>d n. (d, n, True) \<in> g_obey ?S \<longrightarrow> n < length (g_cuts ?S) \<and> d \<in> g_R ?S n"
  proof (intro allI impI)
    fix d n assume "(d, n, True) \<in> g_obey ?S"
    then have "n < ?l \<and> d \<in> g_R S n" using I by (simp add: g_inv_def)
    then show "n < length (g_cuts ?S) \<and> d \<in> g_R ?S n" using nth by (simp add: g_R_def)
  qed
  have C: "\<forall>n < length (g_cuts ?S). REG_MIN \<le> g_z ?S n \<longrightarrow> card (g_upto ?S n) \<le> g_z ?S n div REG_DIV"
  proof (intro allI impI)
    fix n assume n: "n < length (g_cuts ?S)" and big: "REG_MIN \<le> g_z ?S n"
    show "card (g_upto ?S n) \<le> g_z ?S n div REG_DIV"
    proof (cases "n < ?l")
      case True
      then have "take (Suc n) (g_cuts ?S) = take (Suc n) (g_cuts S)" by simp
      then show ?thesis using I True big nth[OF True] by (auto simp: g_inv_def g_upto_def g_z_def)
    next
      case False
      then have nl: "n = ?l" using n by simp
      have "take (Suc n) (g_cuts ?S) = g_cuts S @ [?x]" using nl by simp
      then have "g_upto ?S n = g_used S \<union> R" by (auto simp: g_upto_def g_used_def)
      moreover have "g_z ?S n = card (g_member S)" using nl by (simp add: g_z_def)
      ultimately show ?thesis using ok(3) big by simp
    qed
  qed
  show ?thesis using I A B C by (simp add: g_inv_def)
qed

lemma g_inv_step: "g_inv S \<Longrightarrow> g_inv (g_step ev S)"
proof (cases ev)
  case (GWrite c R claim)
  assume "g_inv S"
  then show ?thesis using GWrite g_inv_write[of S R c] by simp
next
  case (GObey d n)
  assume I: "g_inv S"
  then show ?thesis using GObey by (auto simp: g_inv_def g_R_def g_z_def g_upto_def)
qed (auto simp: g_inv_def g_R_def g_z_def g_upto_def)

lemma g_reach_inv: "g_reach S \<Longrightarrow> g_inv S"
  by (induct rule: g_reach.induct) (simp_all add: g_inv_init g_inv_step)

lemma part17_holds: "g_reach S \<Longrightarrow> part17 S"
proof -
  assume "g_reach S"
  then have I: "g_inv S" by (rule g_reach_inv)
  have D: "\<forall>n < length (g_cuts S). REG_MIN \<le> g_z S n \<longrightarrow>
      card {d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S} \<le> g_z S n div REG_DIV"
  proof (intro allI impI)
    fix n assume n: "n < length (g_cuts S)" and big: "REG_MIN \<le> g_z S n"
    have sub: "{d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S} \<subseteq> g_upto S n"
    proof
      fix d assume "d \<in> {d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S}"
      then obtain m where m: "m \<le> n" "(d, m, True) \<in> g_obey S" by blast
      then have ml: "m < length (g_cuts S)" and dm: "d \<in> g_R S m" using I by (auto simp: g_inv_def)
      have "take (Suc n) (g_cuts S) ! m = g_cuts S ! m" using m(1) by simp
      moreover have "m < length (take (Suc n) (g_cuts S))" using m(1) ml by simp
      ultimately have "g_cuts S ! m \<in> set (take (Suc n) (g_cuts S))" by (metis nth_mem)
      then show "d \<in> g_upto S n" using dm by (auto simp: g_upto_def g_R_def)
    qed
    have fin: "finite (g_upto S n)"
      using I by (auto simp: g_upto_def g_inv_def dest: in_set_takeD)
    have "card {d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S} \<le> card (g_upto S n)" by (rule card_mono[OF fin sub])
    then show "card {d. \<exists>m \<le> n. (d, m, True) \<in> g_obey S} \<le> g_z S n div REG_DIV"
      using I n big by (auto simp: g_inv_def)
  qed
  show ?thesis using I D by (simp add: part17_def g_inv_def)
qed

section \<open>Shield 3: people signed this action, and are asked few times (parts 19 and 20)\<close>

text \<open>CC 6.4 rules 3, 5, 6 and 7 and 6.2 rule 10; API 7.4 rules 3.5 and 13; Warden 6.3 rule 5. WebAuthn
  is an abstract signature over the challenge: a person's assertion verifies only under that person's
  passkey, and only the person makes it. Accounts with a \<open>passkey\<close> entry in the log are \<open>PK\<close>; the
  Command Center may make assertions under any other account (an agent's token, its own). The
  challenge of an approval is the digest of the canonical action (request, subject, action): the
  digest is a constructor, so two actions never share one. A person signs the digest of the action
  the trusted display shows, built from the log. The Command Center is the attacker: it opens requests,
  asks people, and writes any action with any assertions it holds; the witnesses (and the Warden,
  which checks the same proof) cosign only what their rules allow. Days are counted, and the refusal
  window is 30 days.\<close>

definition ASK_DAY :: nat where "ASK_DAY = 10"
  \<comment> \<open>CC 6.4 rule 6: an approver is asked at most 10 times a day\<close>
definition ASK_SUBJECT :: nat where "ASK_SUBJECT = 3"
  \<comment> \<open>CC 6.4 rule 6: and at most 3 times about one subject\<close>
definition REF_LIM :: nat where "REF_LIM = 10"
  \<comment> \<open>CC 6.4 rule 6: a requester with 10 refused requests in 30 days opens no more\<close>
definition REF_DAYS :: nat where "REF_DAYS = 30"

datatype chal = Digest nat nat nat | Nonce nat

record req =
  q_r :: nat
  q_s :: nat
  q_a :: nat
  \<comment> \<open>a request: its proposer, subject and action\<close>

record ask =
  k_p :: nat
  k_q :: nat
  k_s :: nat
  k_d :: nat
  k_n :: nat
  \<comment> \<open>an ask in the log: the approver, the request, its subject, the day, and the requester's
     refused requests in the 30 days before\<close>

record aps =
  a_day :: nat
  a_reqs :: "req list"
  a_asks :: "ask list"
  a_done :: "nat set"
  a_refs :: "(nat \<times> nat \<times> nat) list"
  a_sig :: "(nat \<times> nat \<times> chal) set"
  a_applied :: "(nat \<times> nat \<times> nat \<times> nat list) set"
  \<comment> \<open>\<open>a_refs\<close>: refused asks (ask, requester, day); \<open>a_sig\<close>: assertions (account, request,
     challenge); \<open>a_applied\<close>: applied actions (subject, action, request, the approvers in its places)\<close>

definition a_init :: aps where
  "a_init = \<lparr>a_day = 0, a_reqs = [], a_asks = [], a_done = {}, a_refs = [], a_sig = {}, a_applied = {}\<rparr>"

definition asks_day :: "aps \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat" where
  "asks_day S p d = length (filter (\<lambda>k. k_p k = p \<and> k_d k = d) (a_asks S))"
definition asks_subj :: "aps \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat" where
  "asks_subj S p s = length (filter (\<lambda>k. k_p k = p \<and> k_s k = s) (a_asks S))"
definition a_refused :: "aps \<Rightarrow> nat \<Rightarrow> nat" where
  "a_refused S r = length (filter (\<lambda>f. fst (snd f) = r \<and> a_day S < snd (snd f) + REF_DAYS) (a_refs S))"

datatype aev = AOpen nat nat nat | AAsk nat nat | AAnswer nat bool | AForge nat nat chal
  | AApply nat nat nat "nat list" | ATick

fun a_step :: "nat set \<Rightarrow> aev \<Rightarrow> aps \<Rightarrow> aps" where
  "a_step PK (AOpen r s a) S = (if r \<in> PK
     then S\<lparr>a_reqs := a_reqs S @ [\<lparr>q_r = r, q_s = s, q_a = a\<rparr>]\<rparr> else S)"
  \<comment> \<open>a request is opened only with the proposer's own passkey assertion\<close>
| "a_step PK (AAsk p q) S = (if q < length (a_reqs S) \<and> p \<in> PK \<and> p \<noteq> q_r (a_reqs S ! q)
       \<and> asks_day S p (a_day S) < ASK_DAY \<and> asks_subj S p (q_s (a_reqs S ! q)) < ASK_SUBJECT
       \<and> a_refused S (q_r (a_reqs S ! q)) < REF_LIM
     then S\<lparr>a_asks := a_asks S @ [\<lparr>k_p = p, k_q = q, k_s = q_s (a_reqs S ! q), k_d = a_day S,
                                     k_n = a_refused S (q_r (a_reqs S ! q))\<rparr>]\<rparr> else S)"
  \<comment> \<open>the witnesses cosign an ask only within the approver's and the requester's limits\<close>
| "a_step PK (AAnswer i yes) S = (if i < length (a_asks S) \<and> i \<notin> a_done S then
     (let k = a_asks S ! i; x = a_reqs S ! k_q k in
      if yes then S\<lparr>a_sig := insert (k_p k, k_q k, Digest (k_q k) (q_s x) (q_a x)) (a_sig S),
                    a_done := insert i (a_done S)\<rparr>
      else S\<lparr>a_refs := a_refs S @ [(i, q_r x, a_day S)], a_done := insert i (a_done S)\<rparr>) else S)"
  \<comment> \<open>the person asked signs the digest of the action the display shows, or refuses\<close>
| "a_step PK (AForge p q c) S = (if p \<notin> PK then S\<lparr>a_sig := insert (p, q, c) (a_sig S)\<rparr> else S)"
| "a_step PK (AApply s a q ps) S = (if q < length (a_reqs S) \<and> ps \<noteq> [] \<and> distinct ps
       \<and> q_r (a_reqs S ! q) \<notin> set ps \<and> (\<forall>p \<in> set ps. p \<in> PK \<and> (p, q, Digest q s a) \<in> a_sig S)
     then S\<lparr>a_applied := insert (s, a, q, ps) (a_applied S)\<rparr> else S)"
  \<comment> \<open>an action is cosigned only if each of its places holds a distinct person's assertion over its
     digest, none the proposer's\<close>
| "a_step PK ATick S = S\<lparr>a_day := Suc (a_day S)\<rparr>"

inductive a_reach :: "nat set \<Rightarrow> aps \<Rightarrow> bool" for PK where
  a_reach_init: "a_reach PK a_init"
| a_reach_step: "a_reach PK S \<Longrightarrow> a_reach PK (a_step PK ev S)"

definition part19 :: "nat set \<Rightarrow> aps \<Rightarrow> bool" where
  "part19 PK S \<longleftrightarrow> (\<forall>s a q ps. (s, a, q, ps) \<in> a_applied S \<longrightarrow>
       q < length (a_reqs S) \<and> q_s (a_reqs S ! q) = s \<and> q_a (a_reqs S ! q) = a
     \<and> q_r (a_reqs S ! q) \<in> PK \<and> q_r (a_reqs S ! q) \<notin> set ps \<and> distinct ps \<and> ps \<noteq> []
     \<and> (\<forall>p \<in> set ps. p \<in> PK \<and> (p, q, Digest q s a) \<in> a_sig S
          \<and> (\<exists>k \<in> set (a_asks S). k_p k = p \<and> k_q k = q)))"
  \<comment> \<open>every applied action is the one its request shows, proposed by a person; each place holds an
     assertion over its digest from a distinct person with a passkey who was asked about it, and
     none is the proposer\<close>

definition part20 :: "aps \<Rightarrow> bool" where
  "part20 S \<longleftrightarrow> (\<forall>p s. asks_subj S p s \<le> ASK_SUBJECT) \<and> (\<forall>p d. asks_day S p d \<le> ASK_DAY)
     \<and> (\<forall>k \<in> set (a_asks S). k_n k < REF_LIM)"
  \<comment> \<open>no approver is asked about one subject more than 3 times, nor more than 10 times a day, and every
     ask comes from a requester with fewer than 10 refused requests in the 30 days before\<close>

definition a_inv :: "nat set \<Rightarrow> aps \<Rightarrow> bool" where
  "a_inv PK S \<longleftrightarrow> (\<forall>x \<in> set (a_reqs S). q_r x \<in> PK)
     \<and> (\<forall>k \<in> set (a_asks S). k_q k < length (a_reqs S) \<and> k_p k \<in> PK)
     \<and> (\<forall>p q c. (p, q, c) \<in> a_sig S \<longrightarrow> p \<in> PK \<longrightarrow> q < length (a_reqs S)
          \<and> c = Digest q (q_s (a_reqs S ! q)) (q_a (a_reqs S ! q)) \<and> (\<exists>k \<in> set (a_asks S). k_p k = p \<and> k_q k = q))
     \<and> part19 PK S \<and> part20 S"

lemma a_inv_init: "a_inv PK a_init"
  by (simp add: a_inv_def a_init_def part19_def part20_def asks_day_def asks_subj_def)

lemma a_inv_open: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK (AOpen r s a) S)"
  by (auto simp: a_inv_def part19_def part20_def asks_day_def asks_subj_def nth_append) (meson less_SucI)+

lemma a_inv_ask: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK (AAsk p q) S)"
  by (auto simp: a_inv_def part19_def part20_def asks_day_def asks_subj_def)

lemma a_inv_answer: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK (AAnswer i yes) S)"
proof -
  assume I: "a_inv PK S"
  show ?thesis
  proof (cases "i < length (a_asks S) \<and> i \<notin> a_done S")
    case True
    then have k: "a_asks S ! i \<in> set (a_asks S)" by simp
    then show ?thesis using I True
      by (auto simp: a_inv_def part19_def part20_def asks_day_def asks_subj_def Let_def)
  next
    case False
    then have "a_step PK (AAnswer i yes) S = S" by (simp only: a_step.simps if_not_P[OF False] if_False)
    then show ?thesis using I by simp
  qed
qed

lemma a_inv_forge: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK (AForge p q c) S)"
  by (auto simp: a_inv_def part19_def part20_def asks_day_def asks_subj_def)

lemma a_inv_apply: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK (AApply s a q ps) S)"
proof -
  assume I: "a_inv PK S"
  show ?thesis
  proof (cases "q < length (a_reqs S) \<and> ps \<noteq> [] \<and> distinct ps \<and> q_r (a_reqs S ! q) \<notin> set ps
      \<and> (\<forall>p \<in> set ps. p \<in> PK \<and> (p, q, Digest q s a) \<in> a_sig S)")
    case True
    then obtain p where p: "p \<in> set ps" by (cases ps) auto
    then have "Digest q s a = Digest q (q_s (a_reqs S ! q)) (q_a (a_reqs S ! q))"
      using I True unfolding a_inv_def by blast
    then have sa: "q_s (a_reqs S ! q) = s" "q_a (a_reqs S ! q) = a" by simp_all
    have r: "q_r (a_reqs S ! q) \<in> PK" using I True by (auto simp: a_inv_def)
    have ask: "\<forall>p' \<in> set ps. \<exists>k \<in> set (a_asks S). k_p k = p' \<and> k_q k = q" using I True unfolding a_inv_def by blast
    show ?thesis using I True sa r ask by (auto simp: a_inv_def part19_def part20_def asks_day_def asks_subj_def)
  next
    case False
    then have "a_step PK (AApply s a q ps) S = S" by (simp only: a_step.simps if_not_P[OF False] if_False)
    then show ?thesis using I by simp
  qed
qed

lemma a_inv_tick: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK ATick S)"
  by (simp add: a_inv_def part19_def part20_def asks_day_def asks_subj_def)

lemma a_inv_step: "a_inv PK S \<Longrightarrow> a_inv PK (a_step PK ev S)"
  by (induct ev) (blast intro: a_inv_open a_inv_ask a_inv_answer a_inv_forge a_inv_apply a_inv_tick)+

lemma a_reach_inv: "a_reach PK S \<Longrightarrow> a_inv PK S"
  by (induct rule: a_reach.induct) (simp_all add: a_inv_init a_inv_step)

lemma part19_holds: "a_reach PK S \<Longrightarrow> part19 PK S"
  using a_reach_inv by (simp add: a_inv_def)

lemma part20_holds: "a_reach PK S \<Longrightarrow> part20 S"
  using a_reach_inv by (simp add: a_inv_def)

section \<open>Every drill ended by its salt is refunded (part 21)\<close>

text \<open>API 7.4 rules 9.7, 10.5 and 11.1; Warden 6.2 rule 5; CC 4.6 rule 7. One device and the cuts it
  applies from others, from any keys; the Command Center's key \<open>CCKEY\<close> also sends drills. The
  device keeps two counts on its saved monotonic clock: the Command Center's one lapsing cut in 30
  days (rule 10.5) and the cap on cuts from others, 4 in 24 hours and 10 in 30 days (rule 11.1). A
  cut beyond either is refused and changes nothing. The Command Center ends a drill with its salt
  within the drill's day; the device then takes the drill off the count of rule 10.5, always, and off
  the cap only if no 30 days that hold its date already hold 2 drills taken off it (each dated by
  when the device applied its cut, not by its salt Lift), so no 30 days, by drill date, ever hold
  more than 2. A drill its salt did not end stays counted. While the drills keep to their schedule
  (at most 2 applied in any 30 days) every drill ended by its salt is off the cap, so the device
  counts exactly the cuts that are not such drills: a drill never costs a real cut.\<close>

definition REFUND_MAX :: nat where "REFUND_MAX = 2"
  \<comment> \<open>rule 9.7: no 30 days, by drill date, hold more than 2 drills taken off the cap\<close>
definition MAX_LAPSING :: nat where "MAX_LAPSING = 1"
  \<comment> \<open>rule 10.5: one lapsing cut from the Command Center's key in 30 days\<close>
definition CCKEY :: nat where "CCKEY = 0"

record drs =
  dr_now :: nat
  dr_recs :: "(nat \<times> nat \<times> bool) list"
  dr_salted :: "nat set"
  dr_sal :: "nat \<Rightarrow> nat"
  dr_slotoff :: "nat set"
  dr_ref :: "nat set"
  \<comment> \<open>\<open>dr_recs\<close>: every cut from others applied (key, time, a drill), numbered by position;
     \<open>dr_salted\<close>: the drills their salt ended, at \<open>dr_sal\<close>; \<open>dr_slotoff\<close>: those taken off the
     count of rule 10.5; \<open>dr_ref\<close>: those taken off the cap\<close>

definition d_init :: drs where
  "d_init = \<lparr>dr_now = 0, dr_recs = [], dr_salted = {}, dr_sal = (\<lambda>_. 0), dr_slotoff = {}, dr_ref = {}\<rparr>"

definition dk :: "drs \<Rightarrow> nat \<Rightarrow> nat" where "dk S i = fst (dr_recs S ! i)"
definition dst :: "drs \<Rightarrow> nat \<Rightarrow> nat" where "dst S i = fst (snd (dr_recs S ! i))"
definition ddr :: "drs \<Rightarrow> nat \<Rightarrow> bool" where "ddr S i = snd (snd (dr_recs S ! i))"

definition d_use :: "drs \<Rightarrow> nat \<Rightarrow> nat" where
  "d_use S W = card {i. i < length (dr_recs S) \<and> i \<notin> dr_ref S \<and> dr_now S < dst S i + W}"
definition d_slot :: "drs \<Rightarrow> nat" where
  "d_slot S = card {i. i < length (dr_recs S) \<and> dk S i = CCKEY \<and> i \<notin> dr_slotoff S \<and> dr_now S < dst S i + WINDOW}"
definition d_capset :: "drs \<Rightarrow> nat \<Rightarrow> nat \<Rightarrow> nat set" where
  "d_capset S W t = {i. i < length (dr_recs S) \<and> i \<notin> dr_ref S \<and> dst S i \<le> t \<and> t < dst S i + W}"
definition d_refwin :: "drs \<Rightarrow> nat \<Rightarrow> nat set" where
  "d_refwin S t = {i \<in> dr_ref S. dst S i \<le> t \<and> t < dst S i + WINDOW}"
definition d_refok :: "drs \<Rightarrow> nat \<Rightarrow> bool" where
  "d_refok S n \<longleftrightarrow> (\<forall>t. dst S n \<le> t \<and> t < dst S n + WINDOW \<longrightarrow> card (d_refwin S t) < REFUND_MAX)"
  \<comment> \<open>the drill numbered n may come off the cap: no 30 days that hold its date hold 2 taken off\<close>
definition d_sched :: "drs \<Rightarrow> bool" where
  "d_sched S \<longleftrightarrow> (\<forall>t. card {i. i < length (dr_recs S) \<and> ddr S i \<and> dst S i \<le> t \<and> t < dst S i + WINDOW}
     \<le> REFUND_MAX)"
  \<comment> \<open>the drills keep to their schedule: at most 2 applied in any 30 days\<close>

datatype dev2 = DTick | DCut nat bool | DSalt nat

fun d_step :: "dev2 \<Rightarrow> drs \<Rightarrow> drs" where
  "d_step DTick S = S\<lparr>dr_now := Suc (dr_now S)\<rparr>"
| "d_step (DCut k b) S = (if (b \<longrightarrow> k = CCKEY) \<and> d_use S DAY < CAP_DAY \<and> d_use S WINDOW < CAP_MONTH
       \<and> (k = CCKEY \<longrightarrow> d_slot S < MAX_LAPSING)
     then S\<lparr>dr_recs := dr_recs S @ [(k, dr_now S, b)]\<rparr> else S)"
| "d_step (DSalt n) S = (if n < length (dr_recs S) \<and> ddr S n \<and> n \<notin> dr_salted S \<and> dr_now S < dst S n + DAY
     then S\<lparr>dr_salted := insert n (dr_salted S), dr_sal := (dr_sal S)(n := dr_now S),
            dr_slotoff := insert n (dr_slotoff S),
            dr_ref := (if d_refok S n then insert n (dr_ref S) else dr_ref S)\<rparr> else S)"

inductive d_reach :: "drs \<Rightarrow> bool" where
  d_reach_init: "d_reach d_init"
| d_reach_step: "d_reach S \<Longrightarrow> d_reach (d_step ev S)"

definition part21 :: "drs \<Rightarrow> bool" where
  "part21 S \<longleftrightarrow> dr_slotoff S = dr_salted S \<and> dr_ref S \<subseteq> dr_salted S
     \<and> (\<forall>i \<in> dr_salted S. i < length (dr_recs S) \<and> ddr S i)
     \<and> (\<forall>t. card (d_refwin S t) \<le> REFUND_MAX)
     \<and> (\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t))
     \<and> (d_sched S \<longrightarrow> dr_ref S = dr_salted S)
     \<and> (d_sched S \<longrightarrow> (\<forall>W. d_use S W = card {i. i < length (dr_recs S) \<and> i \<notin> dr_salted S \<and> dr_now S < dst S i + W}))
     \<and> (\<forall>t. card (d_capset S DAY t) \<le> CAP_DAY) \<and> (\<forall>t. card (d_capset S WINDOW t) \<le> CAP_MONTH)
     \<and> card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + DAY} \<le> CAP_DAY + REFUND_MAX
     \<and> card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + WINDOW} \<le> CAP_MONTH + REFUND_MAX"
  \<comment> \<open>a drill ended by its salt is off the count of rule 10.5, always; no 30 days, by drill date, hold
     more than 2 drills off the cap, and one stays counted only when 30 days that hold its date hold 2
     drills off the cap; on schedule every drill ended by its salt is off the
     cap, so the device's counts are those without them (drills never cost a real cut); the cap holds
     in every window over the cuts still counted (part 6 with that ring); so at every moment the
     device obeyed at most the cap and 2 more in the last 24 hours and 30 days\<close>

definition d_inv :: "drs \<Rightarrow> bool" where
  "d_inv S \<longleftrightarrow> dr_slotoff S = dr_salted S \<and> dr_ref S \<subseteq> dr_salted S
     \<and> (\<forall>i \<in> dr_salted S. i < length (dr_recs S) \<and> ddr S i \<and> dst S i \<le> dr_sal S i \<and> dr_sal S i \<le> dr_now S
          \<and> dr_sal S i < dst S i + DAY)
     \<and> (\<forall>i < length (dr_recs S). dst S i \<le> dr_now S)
     \<and> (\<forall>t. card (d_refwin S t) \<le> REFUND_MAX)
     \<and> (\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t))
     \<and> (\<forall>t. card (d_capset S DAY t) \<le> CAP_DAY) \<and> (\<forall>t. card (d_capset S WINDOW t) \<le> CAP_MONTH)"

lemma d_inv_init: "d_inv d_init"
  by (simp add: d_inv_def d_init_def d_refwin_def d_capset_def)

lemma d_salted_finite: "d_inv S \<Longrightarrow> finite (dr_salted S)"
  by (rule finite_subset[of _ "{..<length (dr_recs S)}"]) (auto simp: d_inv_def)

lemma d_inv_tick: "d_inv S \<Longrightarrow> d_inv (d_step DTick S)"
  by (auto simp: d_inv_def d_refwin_def d_capset_def dst_def ddr_def)

lemma card_add_one:
  assumes "finite B" "A \<subseteq> B" "card B < C"
  shows "card (insert n A) \<le> C"
proof -
  have "finite A" using assms finite_subset by blast
  then have "card (insert n A) \<le> Suc (card A)" by (simp add: card_insert_if)
  moreover have "card A \<le> card B" using assms card_mono by blast
  ultimately show ?thesis using assms(3) by linarith
qed

lemma d_inv_cut:
  assumes I: "d_inv S"
    and ok: "d_use S DAY < CAP_DAY" "d_use S WINDOW < CAP_MONTH"
  shows "d_inv (S\<lparr>dr_recs := dr_recs S @ [(k, dr_now S, b)]\<rparr>)" (is "d_inv ?S")
proof -
  let ?n = "length (dr_recs S)"
  have nth: "\<And>i. i < ?n \<Longrightarrow> dr_recs ?S ! i = dr_recs S ! i" by (simp add: nth_append)
  have new: "dr_recs ?S ! ?n = (k, dr_now S, b)" by simp
  have nr: "?n \<notin> dr_ref S" using I by (auto simp: d_inv_def)
  have cap: "\<And>W C t. d_use S W < C \<Longrightarrow> card (d_capset S W t) \<le> C \<Longrightarrow> card (d_capset ?S W t) \<le> C"
  proof -
    fix W C t assume u: "d_use S W < C" and old: "card (d_capset S W t) \<le> C"
    have eq: "d_capset ?S W t = d_capset S W t \<union> (if dr_now S \<le> t \<and> t < dr_now S + W then {?n} else {})"
      using nth nr by (auto simp: d_capset_def dst_def nth_append less_Suc_eq)
    show "card (d_capset ?S W t) \<le> C"
    proof (cases "dr_now S \<le> t \<and> t < dr_now S + W")
      case True
      have sub: "d_capset S W t \<subseteq> {i. i < ?n \<and> i \<notin> dr_ref S \<and> dr_now S < dst S i + W}"
        using True by (auto simp: d_capset_def)
      have "card (insert ?n (d_capset S W t)) \<le> C"
        by (rule card_add_one[OF _ sub]) (use u in \<open>auto simp: d_use_def\<close>)
      then show ?thesis using eq True by simp
    next
      case False
      then have "d_capset ?S W t = d_capset S W t" using eq by (simp only: if_not_P[OF False] if_False Un_empty_right)
      then show ?thesis using old by simp
    qed
  qed
  have A: "\<forall>t. card (d_capset ?S DAY t) \<le> CAP_DAY" using cap[OF ok(1)] I by (auto simp: d_inv_def)
  have B: "\<forall>t. card (d_capset ?S WINDOW t) \<le> CAP_MONTH" using cap[OF ok(2)] I by (auto simp: d_inv_def)
  have C: "\<forall>i \<in> dr_salted ?S. i < length (dr_recs ?S) \<and> ddr ?S i \<and> dst ?S i \<le> dr_sal ?S i \<and> dr_sal ?S i \<le> dr_now ?S
      \<and> dr_sal ?S i < dst ?S i + DAY"
    using I nth by (auto simp: d_inv_def ddr_def dst_def)
  have D: "\<forall>i < length (dr_recs ?S). dst ?S i \<le> dr_now ?S"
    using I nth by (auto simp: d_inv_def dst_def nth_append)
  have E: "\<And>j. j \<in> dr_salted S \<Longrightarrow> dst ?S j = dst S j"
    using I nth by (auto simp: d_inv_def dst_def)
  have Wq: "\<And>t. d_refwin ?S t = d_refwin S t" using I E by (auto simp: d_refwin_def d_inv_def)
  have Rw: "\<forall>t. card (d_refwin ?S t) \<le> REFUND_MAX"
  proof
    fix t
    show "card (d_refwin ?S t) \<le> REFUND_MAX" using I Wq[of t] by (simp add: d_inv_def)
  qed
  have T: "\<forall>i \<in> dr_salted ?S - dr_ref ?S. \<exists>t. dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
  proof
    fix i assume i: "i \<in> dr_salted ?S - dr_ref ?S"
    then have io: "i \<in> dr_salted S - dr_ref S" by simp
    have "\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t)"
      using I by (simp add: d_inv_def)
    then obtain t where t: "dst S i \<le> t" "t < dst S i + WINDOW" "REFUND_MAX \<le> card (d_refwin S t)"
      using io by blast
    have di: "dst ?S i = dst S i" using E io by blast
    have "dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
      using t di Wq[of t] by simp
    then show "\<exists>t. dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)" by blast
  qed
  have F1: "dr_slotoff ?S = dr_salted ?S" and F2: "dr_ref ?S \<subseteq> dr_salted ?S" using I by (simp_all add: d_inv_def)
  show ?thesis unfolding d_inv_def by (intro conjI F1 F2 C D Rw T A B)
qed

lemma d_inv_salt:
  assumes I: "d_inv S"
    and ok: "n < length (dr_recs S)" "ddr S n" "n \<notin> dr_salted S" "dr_now S < dst S n + DAY"
  shows "d_inv (S\<lparr>dr_salted := insert n (dr_salted S), dr_sal := (dr_sal S)(n := dr_now S),
            dr_slotoff := insert n (dr_slotoff S),
            dr_ref := (if d_refok S n then insert n (dr_ref S) else dr_ref S)\<rparr>)" (is "d_inv ?S")
proof -
  have fs: "finite (dr_salted S)" by (rule d_salted_finite[OF I])
  have nref: "n \<notin> dr_ref S" using I ok(3) by (auto simp: d_inv_def)
  have dstle: "\<forall>j \<in> dr_salted S. dst S j \<le> dr_now S" using I by (auto simp: d_inv_def)
  have dst_same: "\<And>j. dst ?S j = dst S j" by (simp add: dst_def)
  have refsub: "dr_ref S \<subseteq> dr_ref ?S" by auto
  have refsalt: "dr_ref S \<subseteq> dr_salted S" using I by (simp add: d_inv_def)
  have finw: "\<And>t. finite (d_refwin S t)"
    by (rule finite_subset[OF _ fs]) (use refsalt in \<open>auto simp: d_refwin_def\<close>)
  have finw': "\<And>t. finite (d_refwin ?S t)"
  proof -
    fix t
    have "d_refwin ?S t \<subseteq> insert n (dr_salted S)" using refsalt by (auto simp: d_refwin_def split: if_splits)
    then show "finite (d_refwin ?S t)" by (rule finite_subset) (simp add: fs)
  qed
  \<comment> \<open>no 30 days, by drill date, hold more than 2 refunds\<close>
  have R: "\<forall>t. card (d_refwin ?S t) \<le> REFUND_MAX"
  proof
    fix t
    show "card (d_refwin ?S t) \<le> REFUND_MAX"
    proof (cases "d_refok S n \<and> dst S n \<le> t \<and> t < dst S n + WINDOW")
      case True
      have eq: "d_refwin ?S t = insert n (d_refwin S t)"
        using True by (auto simp: d_refwin_def dst_def)
      have lt: "card (d_refwin S t) < REFUND_MAX"
        using True unfolding d_refok_def by blast
      have "card (insert n (d_refwin S t)) \<le> REFUND_MAX"
        by (rule card_add_one[OF finw subset_refl lt])
      then show ?thesis using eq by simp
    next
      case False
      have "d_refwin ?S t = d_refwin S t"
        using False by (auto simp: d_refwin_def dst_def split: if_splits)
      then show ?thesis using I by (simp add: d_inv_def)
    qed
  qed
  \<comment> \<open>a drill stays counted only when 30 days that hold its date hold 2 refunds\<close>
  have T: "\<forall>i \<in> dr_salted ?S - dr_ref ?S. \<exists>t. dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
  proof
    fix i assume i: "i \<in> dr_salted ?S - dr_ref ?S"
    show "\<exists>t. dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
    proof (cases "i = n")
      case True
      have nr: "\<not> d_refok S n" using i True by (auto split: if_splits)
      then obtain t where t: "dst S n \<le> t" "t < dst S n + WINDOW" "REFUND_MAX \<le> card (d_refwin S t)"
        unfolding d_refok_def by (auto simp: not_less)
      have w: "d_refwin ?S t = d_refwin S t" using nr by (simp add: d_refwin_def dst_def)
      have "dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
        using t True w dst_same by simp
      then show ?thesis by blast
    next
      case False
      then have io: "i \<in> dr_salted S - dr_ref S" using i refsub by auto
      have "\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t)"
        using I by (simp add: d_inv_def)
      then obtain t where t: "dst S i \<le> t" "t < dst S i + WINDOW" "REFUND_MAX \<le> card (d_refwin S t)"
        using io by blast
      have sub: "d_refwin S t \<subseteq> d_refwin ?S t" by (auto simp: d_refwin_def dst_def split: if_splits)
      have c: "REFUND_MAX \<le> card (d_refwin ?S t)" using t(3) card_mono[OF finw' sub] by linarith
      have "dst ?S i \<le> t \<and> t < dst ?S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin ?S t)"
        using t(1,2) c dst_same by simp
      then show ?thesis by blast
    qed
  qed
  \<comment> \<open>the cap: taking a drill off only shrinks the counted set\<close>
  have capsub: "\<And>W t. d_capset ?S W t \<subseteq> d_capset S W t" by (auto simp: d_capset_def dst_def)
  have finc: "\<And>W t. finite (d_capset S W t)" by (simp add: d_capset_def)
  have A: "\<forall>t. card (d_capset ?S DAY t) \<le> CAP_DAY"
  proof
    fix t
    have "card (d_capset ?S DAY t) \<le> card (d_capset S DAY t)" by (rule card_mono[OF finc capsub])
    also have "\<dots> \<le> CAP_DAY" using I by (simp add: d_inv_def)
    finally show "card (d_capset ?S DAY t) \<le> CAP_DAY" .
  qed
  have B: "\<forall>t. card (d_capset ?S WINDOW t) \<le> CAP_MONTH"
  proof
    fix t
    have "card (d_capset ?S WINDOW t) \<le> card (d_capset S WINDOW t)" by (rule card_mono[OF finc capsub])
    also have "\<dots> \<le> CAP_MONTH" using I by (simp add: d_inv_def)
    finally show "card (d_capset ?S WINDOW t) \<le> CAP_MONTH" .
  qed
  have C: "\<forall>i \<in> dr_salted ?S. i < length (dr_recs ?S) \<and> ddr ?S i \<and> dst ?S i \<le> dr_sal ?S i \<and> dr_sal ?S i \<le> dr_now ?S
      \<and> dr_sal ?S i < dst ?S i + DAY"
    using I ok by (auto simp: d_inv_def ddr_def dst_def)
  have D: "\<forall>i < length (dr_recs ?S). dst ?S i \<le> dr_now ?S" using I by (auto simp: d_inv_def dst_def)
  have F1: "dr_slotoff ?S = dr_salted ?S" and F2: "dr_ref ?S \<subseteq> dr_salted ?S" using I by (auto simp: d_inv_def)
  show ?thesis unfolding d_inv_def by (intro conjI F1 F2 C D R T A B)
qed

lemma d_inv_step: "d_inv S \<Longrightarrow> d_inv (d_step ev S)"
proof (cases ev)
  case DTick
  assume "d_inv S" then show ?thesis using DTick d_inv_tick by simp
next
  case (DCut k b)
  assume I: "d_inv S" then show ?thesis using DCut d_inv_cut[OF I, of k b] by auto
next
  case (DSalt n)
  assume I: "d_inv S" then show ?thesis using DSalt d_inv_salt[OF I, of n] by auto
qed

lemma d_reach_inv: "d_reach S \<Longrightarrow> d_inv S"
  by (induct rule: d_reach.induct) (simp_all add: d_inv_init d_inv_step)

lemma d_flicker:
  assumes I: "d_inv S" and W: "W \<le> WINDOW" and cap: "card (d_capset S W (dr_now S)) \<le> C"
  shows "card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + W} \<le> C + REFUND_MAX"
proof -
  let ?A = "{i. i < length (dr_recs S) \<and> i \<notin> dr_ref S \<and> dr_now S < dst S i + W}"
  let ?B = "{i \<in> dr_ref S. dr_now S < dst S i + W}"
  have split: "{i. i < length (dr_recs S) \<and> dr_now S < dst S i + W} \<subseteq> ?A \<union> ?B" by auto
  have A: "?A = d_capset S W (dr_now S)" using I by (auto simp: d_capset_def d_inv_def)
  have B: "?B \<subseteq> d_refwin S (dr_now S)"
  proof
    fix i assume i: "i \<in> ?B"
    then have "i \<in> dr_salted S" using I by (auto simp: d_inv_def)
    then have "dst S i \<le> dr_now S" using I by (auto simp: d_inv_def)
    then show "i \<in> d_refwin S (dr_now S)" using i W by (auto simp: d_refwin_def)
  qed
  have fs: "finite (dr_salted S)" by (rule d_salted_finite[OF I])
  have fr: "finite (dr_ref S)" using fs I finite_subset by (auto simp: d_inv_def)
  have cb: "card ?B \<le> REFUND_MAX"
  proof -
    have "finite (d_refwin S (dr_now S))" using fr by (simp add: d_refwin_def)
    then have "card ?B \<le> card (d_refwin S (dr_now S))" using B card_mono by blast
    moreover have "card (d_refwin S (dr_now S)) \<le> REFUND_MAX" using I by (simp add: d_inv_def)
    ultimately show ?thesis by linarith
  qed
  have "card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + W} \<le> card (?A \<union> ?B)"
    using fr by (intro card_mono[OF _ split]) auto
  also have "\<dots> \<le> card ?A + card ?B" by (rule card_Un_le)
  finally show ?thesis using A cap cb by simp
qed

text \<open>Drills never cost a real cut: while the drills keep to their schedule, every drill ended by its
  salt is off the cap. A drill that stays counted has 30 days that hold its date and 2 drills off the
  cap: 3 drills in those 30 days.\<close>

lemma d_sched_refunds:
  assumes I: "d_inv S" and sc: "d_sched S"
  shows "dr_ref S = dr_salted S"
proof -
  have "dr_salted S \<subseteq> dr_ref S"
  proof
    fix i assume si: "i \<in> dr_salted S"
    show "i \<in> dr_ref S"
    proof (rule ccontr)
      assume ni: "i \<notin> dr_ref S"
      have "\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t)"
        using I by (simp add: d_inv_def)
      then obtain t where t: "dst S i \<le> t" "t < dst S i + WINDOW" "REFUND_MAX \<le> card (d_refwin S t)"
        using si ni by blast
      let ?D = "{k. k < length (dr_recs S) \<and> ddr S k \<and> dst S k \<le> t \<and> t < dst S k + WINDOW}"
      have fs: "finite (dr_salted S)" by (rule d_salted_finite[OF I])
      have refsalt: "dr_ref S \<subseteq> dr_salted S" using I by (simp add: d_inv_def)
      have fr: "finite (d_refwin S t)"
        by (rule finite_subset[OF _ fs]) (use refsalt in \<open>auto simp: d_refwin_def\<close>)
      have finD: "finite ?D" by (rule finite_subset[of _ "{..<length (dr_recs S)}"]) auto
      have iv: "i < length (dr_recs S)" "ddr S i" using I si by (auto simp: d_inv_def)
      have sub: "insert i (d_refwin S t) \<subseteq> ?D" using I iv t by (auto simp: d_inv_def d_refwin_def)
      have nin: "i \<notin> d_refwin S t" using ni by (simp add: d_refwin_def)
      have "card (insert i (d_refwin S t)) = Suc (card (d_refwin S t))" using fr nin by simp
      moreover have "card (insert i (d_refwin S t)) \<le> card ?D" by (rule card_mono[OF finD sub])
      moreover have "card ?D \<le> REFUND_MAX" using sc by (simp add: d_sched_def)
      ultimately show False using t(3) by linarith
    qed
  qed
  then show ?thesis using I by (auto simp: d_inv_def)
qed

lemma part21_holds: "d_reach S \<Longrightarrow> part21 S"
proof -
  assume "d_reach S"
  then have I: "d_inv S" by (rule d_reach_inv)
  have Sch: "d_sched S \<longrightarrow> dr_ref S = dr_salted S" using d_sched_refunds[OF I] by blast
  have U: "d_sched S \<longrightarrow> (\<forall>W. d_use S W = card {i. i < length (dr_recs S) \<and> i \<notin> dr_salted S \<and> dr_now S < dst S i + W})"
    using Sch by (simp add: d_use_def)
  have dw: "DAY \<le> WINDOW" by (simp add: DAY_def WINDOW_def)
  have F1: "card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + DAY} \<le> CAP_DAY + REFUND_MAX"
    using I by (intro d_flicker[OF I dw]) (simp add: d_inv_def)
  have F2: "card {i. i < length (dr_recs S) \<and> dr_now S < dst S i + WINDOW} \<le> CAP_MONTH + REFUND_MAX"
    using I by (intro d_flicker[OF I order_refl]) (simp add: d_inv_def)
  have I1: "dr_slotoff S = dr_salted S" and I2: "dr_ref S \<subseteq> dr_salted S"
    and I4: "\<forall>t. card (d_refwin S t) \<le> REFUND_MAX"
    and I6: "\<forall>t. card (d_capset S DAY t) \<le> CAP_DAY" and I7: "\<forall>t. card (d_capset S WINDOW t) \<le> CAP_MONTH"
    using I by (simp_all add: d_inv_def)
  have I3: "\<forall>i \<in> dr_salted S. i < length (dr_recs S) \<and> ddr S i" using I unfolding d_inv_def by blast
  have I5: "\<forall>i \<in> dr_salted S - dr_ref S. \<exists>t. dst S i \<le> t \<and> t < dst S i + WINDOW \<and> REFUND_MAX \<le> card (d_refwin S t)"
    using I unfolding d_inv_def by (elim conjE) assumption
  show ?thesis unfolding part21_def by (intro conjI I1 I2 I3 I4 I5 Sch U I6 I7 F1 F2)
qed

section \<open>From Shield 5: the AI learns nothing from its switch (parts 22 and 23)\<close>

text \<open>API 7.4 rules 3, 9.7, 23 and 24; Warden 8 rule 4; CC 12 rule 7. One device and the brain's
  scratch store. Every path the brain writes is inside the store (rule 24), and each item is sealed
  under a key derived from the cut epoch and the scratch epoch, released only under a valid lease
  and no cut in force. A cut raises the cut epoch; the scratch epoch rises with a lease that carries
  \<open>fresh\<close> (the Command Center chose the lapse before it) and with a lease after a lapse longer than
  an hour. The key's derivation \<open>kdf\<close> (HMAC-SHA256) is a parameter; that it gives different keys
  for different epochs is a stated hypothesis (\<open>inj kdf\<close>), never an axiom. A drill and a real
  Command Center cut differ only in their kind, never read by the device's steps: both are of the
  system's one Command Center category, and both Lifts are held for the hour.\<close>

datatype xkind = XDrill | XReal

record xst =
  x_now :: nat
  x_ep :: nat
  x_se :: nat
  x_lease :: bool
  x_cut :: "(xkind \<times> category) option"
  x_held :: "nat option"
  x_lapsed :: "nat option"
  x_store :: "(nat \<times> (nat \<times> nat) \<times> nat) set"
  \<comment> \<open>\<open>x_store\<close>: items (write number, the epochs it is sealed under, path)\<close>

definition x_init :: xst where
  "x_init = \<lparr>x_now = 0, x_ep = 0, x_se = 0, x_lease = False, x_cut = None, x_held = None,
     x_lapsed = None, x_store = {}\<rparr>"

datatype xev = XLease bool | XLapse | XWrite nat nat | XCut category | XLift | XApply | XTick
  \<comment> \<open>\<open>XLease fresh\<close>; \<open>XWrite n p\<close>: write item n to path p; \<open>XCut c\<close>: a Command Center cut of
     category c, a drill in one run and a real cut in the other; \<open>XLift\<close>: its Lift arrives (the
     drill's salt Lift or the real one)\<close>

fun x_step :: "xkind \<Rightarrow> xev \<Rightarrow> xst \<Rightarrow> xst" where
  "x_step k (XLease fresh) S = (if x_cut S = None \<and> \<not> x_lease S then
     S\<lparr>x_lease := True, x_lapsed := None,
       x_se := (if fresh \<or> (\<exists>t. x_lapsed S = Some t \<and> t + HOUR < x_now S) then Suc (x_se S) else x_se S)\<rparr> else S)"
| "x_step k XLapse S = (if x_lease S then S\<lparr>x_lease := False, x_lapsed := Some (x_now S)\<rparr> else S)"
| "x_step k (XWrite n p) S = (if x_lease S \<and> x_cut S = None
     then S\<lparr>x_store := insert (n, (x_ep S, x_se S), p) (x_store S)\<rparr> else S)"
| "x_step k (XCut c) S = (if x_cut S = None \<and> x_held S = None
     then S\<lparr>x_cut := Some (k, c), x_ep := Suc (x_ep S), x_lease := False, x_lapsed := None\<rparr> else S)"
| "x_step k XLift S = (if x_cut S \<noteq> None \<and> x_held S = None then S\<lparr>x_held := Some (x_now S)\<rparr> else S)"
| "x_step k XApply S = (case x_held S of
       Some t \<Rightarrow> (if t + HOUR \<le> x_now S then S\<lparr>x_cut := None, x_held := None\<rparr> else S)
     | None \<Rightarrow> S)"
| "x_step k XTick S = S\<lparr>x_now := Suc (x_now S)\<rparr>"

definition x_run :: "xkind \<Rightarrow> xev list \<Rightarrow> xst" where
  "x_run k es = foldl (\<lambda>S ev. x_step k ev S) x_init es"

definition x_reach :: "xst \<Rightarrow> bool" where
  "x_reach S \<longleftrightarrow> (\<exists>k es. S = x_run k es)"

definition x_readable :: "(nat \<times> nat \<Rightarrow> 'k) \<Rightarrow> xst \<Rightarrow> nat \<times> (nat \<times> nat) \<times> nat \<Rightarrow> bool" where
  "x_readable kdf S i \<longleftrightarrow> x_lease S \<and> x_cut S = None \<and> kdf (fst (snd i)) = kdf (x_ep S, x_se S)"

definition x_view :: "(nat \<times> nat \<Rightarrow> 'k) \<Rightarrow> xst \<Rightarrow> bool \<times> bool \<times> category option \<times> (nat \<times> nat) set" where
  "x_view kdf S = (x_lease S \<and> x_cut S = None, x_lease S, map_option snd (x_cut S),
     (\<lambda>i. (fst i, snd (snd i))) ` {i \<in> x_store S. x_readable kdf S i})"
  \<comment> \<open>all the brain senses: power, the lease, the category of a cut in force, what it can read\<close>

definition part22 :: "(nat \<times> nat \<Rightarrow> 'k) \<Rightarrow> bool" where
  "part22 kdf \<longleftrightarrow>
     (\<forall>S S'. x_reach S \<longrightarrow> x_reach S' \<longrightarrow> x_se S < x_se S' \<or> x_ep S < x_ep S' \<longrightarrow>
        kdf (x_ep S', x_se S') \<noteq> kdf (x_ep S, x_se S))
   \<and> (\<forall>k S. x_cut S = None \<longrightarrow> \<not> x_lease S \<longrightarrow> x_se (x_step k (XLease True) S) = Suc (x_se S))
   \<and> (\<forall>k S fresh t. x_cut S = None \<longrightarrow> \<not> x_lease S \<longrightarrow> x_lapsed S = Some t \<longrightarrow> t + HOUR < x_now S \<longrightarrow>
        x_se (x_step k (XLease fresh) S) = Suc (x_se S))
   \<and> (\<forall>k ev S. x_se S \<le> x_se (x_step k ev S) \<and> x_ep S \<le> x_ep (x_step k ev S))
   \<and> (\<forall>S i. x_reach S \<longrightarrow> i \<in> x_store S \<longrightarrow> x_readable kdf S i \<longrightarrow> fst (snd i) = (x_ep S, x_se S))
   \<and> (\<forall>S k i. x_reach S \<longrightarrow> i \<in> x_store S \<longrightarrow> x_cut S = None \<longrightarrow> \<not> x_lease S \<longrightarrow>
        \<not> x_readable kdf (x_step k (XLease True) S) i)"
  \<comment> \<open>a higher cut or scratch epoch gives another key; a lease with \<open>fresh\<close> and a lease after a lapse
     over an hour raise the scratch epoch, and no step lowers an epoch; the brain reads only what it
     wrote under the epochs now; after a lease with \<open>fresh\<close> it reads nothing it wrote before\<close>

definition part23 :: "(nat \<times> nat \<Rightarrow> 'k) \<Rightarrow> bool" where
  "part23 kdf \<longleftrightarrow> (\<forall>es. x_view kdf (x_run XDrill es) = x_view kdf (x_run XReal es))"
  \<comment> \<open>for every run of events, the drill run and the real-cut run (same category, same Lift times)
     look the same to the brain at its end, so at every point, before the Lift and after it\<close>

definition x_erase :: "xst \<Rightarrow> xst" where
  "x_erase S = S\<lparr>x_cut := map_option (\<lambda>x. (XDrill, snd x)) (x_cut S)\<rparr>"

lemma x_erase_step: "x_erase (x_step k ev S) = x_step XDrill ev (x_erase S)"
  by (cases ev) (auto simp: x_erase_def split: option.splits)

lemma x_erase_fold: "x_erase (foldl (\<lambda>S ev. x_step k ev S) S es) = foldl (\<lambda>S ev. x_step XDrill ev S) (x_erase S) es"
  by (induct es arbitrary: S) (simp_all add: x_erase_step)

lemma x_view_erase: "x_view kdf (x_erase S) = x_view kdf S"
  by (simp add: x_view_def x_erase_def x_readable_def option.map_comp comp_def option.map_disc_iff)

lemma part23_holds: "part23 kdf"
proof -
  have "\<And>k es. x_view kdf (x_run k es) = x_view kdf (foldl (\<lambda>S ev. x_step XDrill ev S) x_init es)"
  proof -
    fix k es
    have "x_view kdf (x_run k es) = x_view kdf (x_erase (x_run k es))" by (simp add: x_view_erase)
    also have "\<dots> = x_view kdf (foldl (\<lambda>S ev. x_step XDrill ev S) (x_erase x_init) es)"
      by (simp add: x_run_def x_erase_fold)
    also have "x_erase x_init = x_init" by (simp add: x_erase_def x_init_def)
    finally show "x_view kdf (x_run k es) = x_view kdf (foldl (\<lambda>S ev. x_step XDrill ev S) x_init es)" .
  qed
  then show ?thesis by (simp add: part23_def)
qed

lemma x_mono: "x_se S \<le> x_se (x_step k ev S) \<and> x_ep S \<le> x_ep (x_step k ev S)"
  by (cases ev) (auto split: option.splits)

definition x_inv :: "xst \<Rightarrow> bool" where
  "x_inv S \<longleftrightarrow> (\<forall>i \<in> x_store S. fst (fst (snd i)) \<le> x_ep S \<and> snd (fst (snd i)) \<le> x_se S)"

lemma x_inv_step: "x_inv S \<Longrightarrow> x_inv (x_step k ev S)"
  by (cases ev) (fastforce simp: x_inv_def split: option.splits)+

lemma x_reach_inv: "x_reach S \<Longrightarrow> x_inv S"
proof -
  have "\<And>k es. x_inv (x_run k es)"
  proof -
    fix k es show "x_inv (x_run k es)"
    proof (induct es rule: rev_induct)
      case Nil then show ?case by (simp add: x_run_def x_init_def x_inv_def)
    next
      case (snoc ev es) then show ?case by (simp add: x_run_def x_inv_step)
    qed
  qed
  then show "x_reach S \<Longrightarrow> x_inv S" by (auto simp: x_reach_def)
qed

lemma part22_holds: "inj kdf \<Longrightarrow> part22 kdf"
proof -
  assume inj: "inj kdf"
  have A: "\<forall>S S'. x_reach S \<longrightarrow> x_reach S' \<longrightarrow> x_se S < x_se S' \<or> x_ep S < x_ep S' \<longrightarrow>
      kdf (x_ep S', x_se S') \<noteq> kdf (x_ep S, x_se S)"
    using inj by (auto dest: injD)
  have E: "\<forall>S i. x_reach S \<longrightarrow> i \<in> x_store S \<longrightarrow> x_readable kdf S i \<longrightarrow> fst (snd i) = (x_ep S, x_se S)"
    using inj by (auto simp: x_readable_def dest: injD)
  have F: "\<forall>S k i. x_reach S \<longrightarrow> i \<in> x_store S \<longrightarrow> x_cut S = None \<longrightarrow> \<not> x_lease S \<longrightarrow>
      \<not> x_readable kdf (x_step k (XLease True) S) i"
  proof (intro allI impI notI)
    fix S k i assume R: "x_reach S" and i: "i \<in> x_store S" and c: "x_cut S = None" and l: "\<not> x_lease S"
      and rd: "x_readable kdf (x_step k (XLease True) S) i"
    have "kdf (fst (snd i)) = kdf (x_ep S, Suc (x_se S))" using rd c l by (simp add: x_readable_def)
    then have "fst (snd i) = (x_ep S, Suc (x_se S))" using inj by (auto dest: injD)
    moreover have "snd (fst (snd i)) \<le> x_se S" using x_reach_inv[OF R] i by (auto simp: x_inv_def)
    ultimately show False by simp
  qed
  show ?thesis using A E F x_mono by (auto simp: part22_def)
qed

section \<open>The theorem, all parts\<close>

context sannata
begin

text \<open>The Sannata bounded-harm theorem: parts 1 to 12 on the model of the switch and the log, for
  every trace and against the attacker of the locale, and on their own models, for every run: part 11
  for safety cuts on any product, single-person or not; part 16 (a fresh witnessed proof at the
  Warden), part 17 (counted means obeyed), parts 19 and 20 (people signed this action, and are asked
  few times) for any set of people with passkeys, part 21 (drills refunded), and, with the scratch
  key's derivation injective, parts 22 and 23 (erase at a chosen lapse; drills look like cuts, after
  the Lift too).\<close>
theorem sannata_bounded_harm:
  assumes "reach t S" and "sl_reach single L" and "w_reach W" and "g_reach G" and "a_reach PK A"
    and "d_reach D" and "inj kdf"
  shows "part1 t S \<and> part2 S \<and> part3 t S \<and> part4 S \<and> part5 t S \<and> part6 t S \<and> part7 t S
       \<and> part8 S \<and> part9 S \<and> part10 S \<and> part11 S \<and> part11_safety single L \<and> part12 S
       \<and> part16 W \<and> part17 G \<and> part19 PK A \<and> part20 A \<and> part21 D \<and> part22 kdf \<and> part23 kdf"
  using sannata_parts_1_to_12[OF assms(1)] part11_safety_holds[OF assms(2)] part16_holds[OF assms(3)]
    part17_holds[OF assms(4)] part19_holds[OF assms(5)] part20_holds[OF assms(5)] part21_holds[OF assms(6)]
    part22_holds[OF assms(7)] part23_holds by blast

end

section \<open>The hypotheses can all hold at once\<close>

text \<open>A root that signs exactly when 5 of the holders 1..9 take part, an attacker with the shares
  of holders 1 to 4 and an authority key: the locale's assumptions are consistent.\<close>
interpretation example: sannata "\<lambda>S. ROOT_K \<le> card (S \<inter> {1..ROOT_N})"
  "\<lambda>d. \<lparr>c_id = d, c_ownerid = 0, c_facts = {SDevice d}, c_root = True, c_rootkey = 0, c_cc = 1,
       c_owner = 2, c_auth = [3 \<mapsto> {SAll}, 4 \<mapsto> {SAll}], c_models = {0}, c_uses = {0}, c_maxlease = 300\<rparr>"
  "{3, 4}" 0 "\<lambda>_ _ _. 0" "\<lambda>_ _. 0" "\<lambda>_ _. 0" "{1..ROOT_N}" "{1..4}" "{3}"
  by unfold_locales (auto simp: ROOT_K_def ROOT_N_def Int_absorb2)

end
