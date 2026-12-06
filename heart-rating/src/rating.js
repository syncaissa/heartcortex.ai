// The HEART-Rating formula. Mirrors rate() in client/heart_rating.py exactly.

export const RESULTS = ["pass", "fail", "untested", "not-applicable"];

export function rate(metrics, results) {
  const cfg = metrics.rating;
  const w = cfg.weights;
  let earned = 0;
  let possible = 0;
  const flags = { criticalFailed: false, mustFailed: false, requiredUntested: false };
  const counts = { pass: 0, fail: 0, untested: 0, "not-applicable": 0 };
  let requiredTotal = 0;
  let requiredTested = 0;

  for (const test of metrics.tests) {
    const res = results[test.id] ?? "untested";
    counts[res] = (counts[res] ?? 0) + 1;
    const req = test.requirement;
    const weight = Number(w[req] ?? 0);
    const required = req === "critical" || req === "must";
    if (res === "not-applicable") continue;
    if (required) requiredTotal += 1;
    if (res === "pass" || res === "fail") {
      possible += weight;
      if (required) requiredTested += 1;
    }
    if (res === "pass") earned += weight;
    else if (res === "fail") {
      if (req === "critical") flags.criticalFailed = true;
      if (required) flags.mustFailed = true;
    } else if (res === "untested" && required) flags.requiredUntested = true;
  }

  const score = possible ? (10 * earned) / possible : 0;
  let rating = score;
  let label = null;
  const capsApplied = [];
  for (const cap of cfg.caps) {
    if (!flags[cap.when]) continue;
    if (cap.noRating) {
      // Part 9, Section 8.1: a failed critical test makes the product non-conforming, with no rating number
      if (rating !== null) capsApplied.push(cap.reason);
      rating = null;
    } else if (rating !== null && rating > cap.max) {
      rating = cap.max;
      capsApplied.push(cap.reason);
    }
    if (cap.label && label === null) label = cap.label;
  }
  if (rating !== null) rating = Math.floor(rating * 10 + 1e-9) / 10;
  if (label === null) label = cfg.bands.find((b) => rating >= b.min).label;

  return {
    rating,
    label,
    score: Math.round(score * 100) / 100,
    provisional: flags.requiredUntested,
    capsApplied,
    counts,
    coverage: requiredTotal ? Math.round((requiredTested / requiredTotal) * 1000) / 1000 : 1,
  };
}
