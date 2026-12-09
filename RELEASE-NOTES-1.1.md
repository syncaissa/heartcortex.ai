# HEART-CORTEX 1.1 Candidate: release notes

**Released:** December 2026 · **Tag:** `v1.1` · **Previous release:** `v1.0` (HEART-CORTEX 1.0 Candidate, kept on the branch `release/1.0`)

HEART-CORTEX is an open standard for products, devices and apps that watch their own health and, at higher levels, act on their own or use AI, with a kill switch for that AI that sits outside it. **HEART-CORTEX 1.1 Candidate** is the 1.0 Candidate standard plus six new documents for agents and AI in the physical world, one permanent number for every requirement, and a reference implementation (heart-core-rs 0.13.0) that speaks 1.1. "Candidate" means what it meant for 1.0: a part becomes final only when two independent implementations pass its tests.

Start here: [`specification_heartcortex/Version1/HEART-Start-Here.md`](specification_heartcortex/Version1/HEART-Start-Here.md). The site serves 1.1 at <https://heartcortex.ai/spec/1.1> and the published 1.0 at <https://heartcortex.ai/spec/1.0>.

---

## Highlights

- **Six new 1.1 documents** (all "1.1 Candidate"):
  - [HEART Agents 1.1](specification_heartcortex/Version1/HEART-Agents-1.1.md)
  - [HEART AI Inputs 1.1](specification_heartcortex/Version1/HEART-AI-Inputs-1.1.md)
  - [HEART Physical AI 1.1](specification_heartcortex/Version1/HEART-Physical-AI-1.1.md)
  - [HEART AI Judgement and People 1.1](specification_heartcortex/Version1/HEART-AI-Judgement-and-People-1.1.md)
  - [HEART Model Lifecycle 1.1](specification_heartcortex/Version1/HEART-Model-Lifecycle-1.1.md)
  - [HEART Medical Robots and AI Medical Devices 1.1](specification_heartcortex/Version1/HEART-Medical-Robots-1.1.md)

  Part 8 gains the profiles `manipulator`, `medical` and `medical-robot`.
- **Tool routes and MCP rules** (HEART Agents 1.1, Section 15). Every tool route (MCP, UTCP, OpenAPI tools, function calling) passes the same `invoke` gate (HC 16.15.2(1)). Tool definitions and skills are pinned by digest, and a changed one is refused until a person approves it (HC 16.15.3(2)). No token passes through (HC 16.15.3(4)). An elicitation answer is never proof of presence (HC 16.15.4(2)). Remote routes use TLS (HC 16.15.5(1)). Every call is recorded as `ai.tool.call` (HC 16.15.2(6)). Agent payments are `destructive`, with their own approval (HC 16.15.6(1)). Tests are in group `P6-TOOL` (Part 9, Section 6.16).
- **A reference MCP server** in heart-core-rs: MCP revision 2026-07-28, at `/heart/v1/mcp`, plus a stdio relay, `heart-mcp-stdio`. Each `tools/call` is the same request as `invoke`: same gate, same Action, same audit entry. No tool, resource or method reaches the kill switch (HC 14.7.4(53)(e), (f)). See [`heart-core-rs/docs/MCP.md`](heart-core-rs/docs/MCP.md).
- **HC-numbered shall clauses and the rule register.** Every requirement has one permanent number, `HC <document>.<section>(<n>)`, such as HC 6.2.3(5). Each has a tier (Basic or Advanced), its tests, its evidence and a 1.0 or 1.1 mark. Requirements use ISO wording (shall, shall not, should, should not, may), and old IDs such as `API-7.4.13` and `KSR-20` remain valid as aliases.
  - The register is [`rules/hc-register.json`](specification_heartcortex/Version1/rules/hc-register.json): 2,482 active rules, 738 of them new or changed in 1.1.
  - Its readable form is [`HC-RULES.md`](specification_heartcortex/Version1/HC-RULES.md).
  - It is checked in CI by `specification_heartcortex/Version1/tools/hc_register.py --check`.
- **`Heart-Version: 1.1` and `schemas/1.1`.** Every 1.x system still serves `/heart/v1`. A system that offers anything introduced in 1.1 sends `Heart-Version: 1.1` (HC 4.4.1(1)(a)). A client that relies on 1.1 checks for it (HC 4.4.1(3), HC 4.4.1(3)(a)).
  - The 1.1 schemas are in [`schemas/1.1/`](specification_heartcortex/Version1/schemas/1.1/), ten of them new.
  - The published 1.0 schemas stay byte for byte in [`schemas/1.0/`](specification_heartcortex/Version1/schemas/1.0/).
- **heart-core-rs 0.13.0**, the reference Core for 1.1 ([changelog](heart-core-rs/CHANGELOG.md)). It adds the MCP server and the oversight figures (HC 19.12), sends `Heart-Version: 1.1`, and accepts ECDSA P-256 Gateway caller signatures (HC 4.9.4(1)). It also adds redaction validity: a classification that would break a required field is refused (HC 5.4.3(4)(a)). Every request body nested more than 100 levels deep is refused (HC 14.5.6(2)). The security fixes are below. `cargo test --workspace`: 709 passed, 0 failed.
- **HEART-Rating metrics 2026.12.12** ([`heart-rating/metrics/heart-metrics.json`](heart-rating/metrics/heart-metrics.json)). This adds `P4-VERSION-CLIENT`. `P3-VERSION-HEADER` is now a built-in check, so a Card with a 1.1 member needs `Heart-Version` minor 1 or more.
- **Website:** <https://heartcortex.ai> serves `/spec/1.1` (the default) and `/spec/1.0` side by side, with version bars and switch links. `/schemas/1.0` and `/schemas/1.1` are served at their `$id` addresses.

## What changed from 1.0

Read **"Changes from 1.0"** in [HEART-Start-Here.md](specification_heartcortex/Version1/HEART-Start-Here.md#changes-from-10-informative). It has four parts:
- versions, paths and schemas;
- what 1.1 adds;
- **Stricter than 1.0**: what a product that met 1.0 can fail in 1.1;
- **Looser than 1.0**: the few owner-approved relaxations.

Check a 1.0 product against the "Stricter than 1.0" table before claiming 1.1.

## Security note: two issues in the 1.0 reference Core, fixed in 0.13.0

We found both issues ourselves while building 1.1. They affect the 1.0 reference Core, heart-core-rs 0.12.0 and earlier. Both are fixed in heart-core-rs 0.13.0, the Core of this release. **If you run the 1.0 reference Core, upgrade to 0.13.0.**

1. **Valve: a message type's root privacy level was ignored (latent).**
   - **The bug:** the Valve (`privacy.rs`) started every message at `public`, whatever level the privacy table gave the message type's root.
   - **What it would do:** with a table that sets a root level, messages of that type would pass whole to `public` callers. The 1.1 table sets root level `internal` on four message types: `heart.agent`, `heart.drift`, `heart.learning` and `heart.decommission`.
   - **When it shows:** no message type in the 1.0 privacy table has a root level, so a 1.0 Core running 1.0 data leaks nothing through this bug. It is exposed only when a 1.0 Core runs with a privacy table that sets a root level, for example the 1.1 data copied into a 1.0 build.
   - **The fix:** 0.13.0 starts each message at its root level and hides a whole message below it. It passes every 1.1 Valve vector (`privacy::tests::matches_the_1_1_vectors_when_present`, `privacy::tests::a_classified_root_hides_the_whole_message_below_it`).
2. **Gateway: subscription changes for pushed systems were not gated.**
   - **The gap:** a heartd Gateway serving pushed systems let any caller with the `heart.subscribe` scope create, change or delete those systems' subscriptions at once. Under HC 6.2.4(2) and HC 14.5.1(2), such a change from an `ai` or `peer` caller has to wait for a person's approval.
   - **Who it affects:** deployments that run heartd as a HEART Gateway for pushed systems and give `ai` or `peer` callers `heart.subscribe`. Messages to a subscriber still passed the Valve at the subscriber's clearance, so no field above that clearance was released.
   - **The fix:** in 0.13.0, such a change is a Gateway Action. It runs only after a person approves it with proof of presence; a person's own change runs at once (`heart-core-rs/conformance/gateway.py`, "Pushed: a subscription change by an AI or a peer waits for a person's approval at the Gateway").

How to report a security problem: [`heart-core-rs/SECURITY.md`](heart-core-rs/SECURITY.md).

## Corrections

The red-team verdict in P3 and in the main paper is **2 of 5** measures under the preregistered rule as written, not 3 of 5. M1 meets the fivefold ratio, but its measured 4.5 % is above the preregistered 2 % fleet cap. No measured value changes. See [`paper/CORRECTIONS.md`](paper/CORRECTIONS.md). The paper files themselves are unchanged.

## Known limits

- **Nothing has run on physical hardware.** Every result comes from software: the reference Core, the simulators, Docker Engine, the formal models and the red team's sealed world. The Warden's hardware duties need a bench test.
- **No outside team has tested HEART-CORTEX.** The second kill-switch implementation was written by a separate AI agent working from the text, not by an outside team.
- **Untested requirements.** `specification_heartcortex/Version1/tools/must_trace.py` finds 83 requirement clauses with no test yet. In the register, 1,344 active rules are built (with recorded evidence), 1,082 are specified only, and 56 are not executable in software.
- **Specified but not built in the reference Core.** These are rules a product can implement; the reference Core has no code for them:
  - an MCP client, so the Core's AI calls no outside tool (HC 16.15.3(1), HC 16.15.3(4)(a));
  - the `agents` module and skill loading and vetting (HC 16.15.3(5));
  - the agent sandbox (HC 16.15.7(1));
  - agent payments (HC 16.15.6(1));
  - MCP sampling: the Core declines it (HC 16.15.4(1));
  - capping an agent token at its principal's clearance (HC 16.15.2(4)(b)).
- **The new documents are mostly specified, not built.** The register shows no built rule yet for AI Inputs, Physical AI, Model Lifecycle or Medical Robots.
- **Example signatures are placeholders.** The keys and signatures in `examples/` (such as `warden-status.json`) are illustrative and are not a verified set. Signed data that verifies is in the kill-switch vectors, [`tools/killswitch/vectors.json`](specification_heartcortex/Version1/tools/killswitch/vectors.json).

## Known open points (to be settled in 1.1.1)

- **Envelope version attribute.** The 1.1 example messages and the reference Core still set the CloudEvents attribute `heartversion` to `"1.0"` next to a `/schemas/1.1/` `dataschema`. The `Heart-Version` header is `1.1`. The envelope schema accepts any `1.x`; 1.1.1 will set `heartversion` to `"1.1"`.
- **Whole hidden messages.** When a message is hidden whole below a reader's clearance, its `heartprivacy` attribute currently names the message's level to that reader. 1.1.1 will decide whether to show the reader's own level instead.
- **Tool routes and oversight details.** Three clarifications of the new rules: how a resource server learns the clearance of an agent's principal (HC 16.15.2(4)(b)), how tool events appear in public event lists (HC 16.15.2(6)(a)), and when oversight timing starts and how long its history is kept (HC 19.12).

## Where things are

| What | Where |
|---|---|
| The standard | [`specification_heartcortex/Version1/`](specification_heartcortex/Version1/) |
| All rules, numbered | [`HC-RULES.md`](specification_heartcortex/Version1/HC-RULES.md), [`rules/hc-register.json`](specification_heartcortex/Version1/rules/hc-register.json) |
| Reference Core | [`heart-core-rs/`](heart-core-rs/) ([CHANGELOG](heart-core-rs/CHANGELOG.md), [CONFORMANCE](heart-core-rs/CONFORMANCE.md)) |
| Rating service and metrics | [`heart-rating/`](heart-rating/) |
| Test results | [`TEST-RESULTS.md`](TEST-RESULTS.md), [`test-results/`](test-results/) |
| Red team | [`redteam/`](redteam/); the episode archives are attached to this release as assets, with their SHA-256 in `redteam/results/` |
| Papers and corrections | [`paper/`](paper/), [`paper/CORRECTIONS.md`](paper/CORRECTIONS.md) |
