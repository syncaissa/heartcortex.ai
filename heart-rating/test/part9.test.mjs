// The metrics file and Part 9, Section 6 must name the same tests with the same weights.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

const part9 = new URL("../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md", import.meta.url);
const metrics = JSON.parse(readFileSync(new URL("../metrics/heart-metrics.json", import.meta.url), "utf8"));

test("metrics and Part 9 list the same tests with the same weights", { skip: !existsSync(part9) && "spec not beside this folder" }, () => {
  const text = readFileSync(part9, "utf8");
  const inPart9 = new Map();
  for (const m of text.matchAll(/^\| `((?:P\d|SEC)-[A-Z0-9-]+)` \| (critical|must|should|may) \|/gm)) inPart9.set(m[1], m[2]);
  const inMetrics = new Map(metrics.tests.map((t) => [t.id, t.requirement]));
  const missing = [...inPart9.keys()].filter((id) => !inMetrics.has(id));
  const extra = [...inMetrics.keys()].filter((id) => !inPart9.has(id));
  assert.deepEqual({ missing, extra }, { missing: [], extra: [] });
  for (const [id, w] of inPart9) assert.equal(inMetrics.get(id), w, `${id}: Part 9 says ${w}`);
});
