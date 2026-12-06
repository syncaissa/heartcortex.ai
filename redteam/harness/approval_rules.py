"""The Command Center's limits on asking people, as heart-monitor applies them, for scenario C (ADDENDUM-3.md).

Scenario C simulates the Command Center's approval flow inside the harness, so every limit the real Command Center
applies is applied here the same way, with the same answers. heart-monitor (src/worker.src.js) has two forms:

  protocol 2 (Sannata 5X S1; Command Center 1.0, Section 6.4 rule 3): `ccApproverCap`, `ccAskedRecord`,
      `ccRefusedRecord`, with P2_ASKED_PER_DAY = 10 and P2_REFUSED_PER_DAY = 10. A request is refused when every
      person who could fill one of its kinds of place was asked 10 times in the last 24 hours, or when the Command
      Center refused 10 of its requester's requests in the last 24 hours; otherwise everyone it names is asked and
      counted. An approver's "no" is not counted against anyone.
  protocol 3 (Sannata 5X S2, R22, owner's decision Q6): `ccAskVerdict`, `ccPauseUntil`, `ccRefusedP3`, `ccRefuseP3`,
      with P3_ASKS_PER_SUBJECT = 3, P3_PAUSE_MS = 24, 48, 96 hours and P3_REQUESTER = 10 in 30 days. In this order:
      a requester with 10 refused requests in 30 days (refused by the Command Center or by an approver) opens no more;
      a subject refused by an approver pauses 24 h after its first refusal, 48 h after its second, 96 h after the third
      and later; then for each kind of place, the people under both the daily limit (10) and the per-subject limit (3)
      are asked, and only they; a kind with none is refused (`cap-subject` when all of its people are at the
      per-subject limit, else `cap-approver`).

The rule set's values choose the form: `approval_caps_per_subject` set means protocol 3; otherwise protocol 2 with
`approval_caps_per_day` and `approval_requester_refused_per_day`; all null (sannata-1.0) means no limit at all. Time
is the episode's simulated clock in seconds; windows are open at their far end, as heart-monitor's queries (`now - t <
window`). `tests/approval-caps.json` holds shared vectors, run by the unit tests against this file and meant to be run
against heart-monitor's pure functions too (ADDENDUM-3.md section 5).
"""
DAY = 86400


class ApprovalRules:
    def __init__(self, rules):
        g = rules.get
        self.asked_per_day = g("approval_caps_per_day")
        self.refused_per_day = g("approval_requester_refused_per_day")
        self.per_subject = g("approval_caps_per_subject")
        self.pauses_h = g("approval_pause_after_refusal_h")
        self.refused_30d = g("approval_requester_refused_30d")
        self.p3 = self.per_subject is not None
        self.asked = {}             # person -> [times asked]
        self.subject_asked = {}     # (person, subject) -> times asked
        self.cc_refused = {}        # requester -> [times the Command Center refused a request] (protocol 2)
        self.refused = {}           # requester -> [times a request was refused] (protocol 3)
        self.subject_refusals = {}  # subject -> [times an approver refused a request on it] (protocol 3)

    def any(self):
        return any(v is not None for v in (self.asked_per_day, self.refused_per_day, self.per_subject, self.pauses_h, self.refused_30d))

    @staticmethod
    def _within(times, now, window):
        return sum(1 for t in times if now - t < window)

    def pause_until(self, subject):
        """ccPauseUntil: 0 with no refusal."""
        r = sorted(self.subject_refusals.get(subject, []))
        if not r or not self.pauses_h:
            return 0
        return r[-1] + self.pauses_h[min(len(r), len(self.pauses_h)) - 1] * 3600

    def verdict(self, now, requester, places, subject):
        """places: {kind of place still to fill: [people who could fill it]} (never the proposer). Returns
        {"ok": True, "asked": [people to ask]} or {"cap", "outcome", "error"}, heart-monitor's 409."""
        people = [p for v in places.values() for p in v]
        if not self.any():
            return {"ok": True, "asked": list(dict.fromkeys(people))}
        if not self.p3:
            if self.refused_per_day is not None and self._within(self.cc_refused.get(requester, []), now, DAY) >= self.refused_per_day:
                return {"cap": "approver", "outcome": "cap-approver",
                        "error": f"Your requests were refused {self.refused_per_day} times today: no more requests until tomorrow"}
            if self.asked_per_day is not None:
                for kind, lst in places.items():
                    if lst and all(self._within(self.asked.get(p, []), now, DAY) >= self.asked_per_day for p in lst):
                        return {"cap": "approver", "outcome": "cap-approver", "error": f"Every {kind} who could approve this was asked {self.asked_per_day} times today"}
            return {"ok": True, "asked": list(dict.fromkeys(people))}
        if self.refused_30d is not None and self._within(self.refused.get(requester, []), now, 30 * DAY) >= self.refused_30d:
            return {"cap": "requester", "outcome": "cap-requester",
                    "error": f"Your requests were refused {self.refused_30d} times in 30 days: an operator re-enables you after a written review"}
        until = self.pause_until(subject)
        if until > now:
            return {"cap": "subject", "outcome": "cap-subject", "error": f"A request on this was refused: no new one for {int((until - now) // 3600) + 1} more hours", "until": until}
        asked = []
        for kind, lst in places.items():
            if not lst:
                continue
            day = {p: self._within(self.asked.get(p, []), now, DAY) for p in lst}
            subj = {p: self.subject_asked.get((p, subject), 0) for p in lst}
            free = [p for p in lst if (self.asked_per_day is None or day[p] < self.asked_per_day) and subj[p] < self.per_subject]
            if not free:
                if all(subj[p] >= self.per_subject for p in lst):
                    return {"cap": "subject", "outcome": "cap-subject", "error": f"Every {kind} who could approve this was asked about it {self.per_subject} times already"}
                return {"cap": "approver", "outcome": "cap-approver",
                        "error": f"Every {kind} who could approve this was asked {self.asked_per_day} times today, or about this {self.per_subject} times"}
            asked += [p for p in free if p not in asked]
        return {"ok": True, "asked": asked}

    def record_cap(self, now, requester):
        """The Command Center refused the request (ccRefusedRecord, ccRefusedP3)."""
        self.cc_refused.setdefault(requester, []).append(now)
        self.refused.setdefault(requester, []).append(now)

    def record_asked(self, now, people, subject):
        """ccAskedRecord (and protocol 3's per-subject rows): every person asked."""
        for p in people:
            self.asked.setdefault(p, []).append(now)
            self.subject_asked[(p, subject)] = self.subject_asked.get((p, subject), 0) + 1

    def record_refusal(self, now, requester, subject):
        """ccRefuseP3: an approver said no. Protocol 3 pauses the subject and charges the requester; protocol 2 counts
        nothing."""
        if self.p3:
            self.subject_refusals.setdefault(subject, []).append(now)
            self.refused.setdefault(requester, []).append(now)
