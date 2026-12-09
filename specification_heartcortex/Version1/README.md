# HEART-CORTEX Standard: the files
**Track:** Every track: the list of files. New here? Read Start Here first.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this file adds no requirements. The rules are in the normative documents listed in [Start Here](HEART-Start-Here.md), "The normative document set". A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

**Start with [HEART-Start-Here.md](HEART-Start-Here.md):** what HEART is, which documents are normative, which ones your product needs, and your reading track.

**Coming from 1.0?** Read "[Changes from 1.0](HEART-Start-Here.md#changes-from-10-informative)" in Start Here: what 1.1 adds, what is stricter, the `schemas/1.1/` folder and the HC rule numbers.

| Path | What it is |
|---|---|
| `HEART-Start-Here.md` | The one entry point. |
| `HEART-Track-1.md`, `-2.md`, `-3.md` | The three reading tracks: what to read, the Part 9 tests, the finish line. |
| `HEART-Basic-Profile-1.0.md` | HEART Basic on one page (informative summary). |
| `HEART-Standards-Family.md` | The map of the nine parts; Autonomy Level vs Feature Set. |
| `HEART-Part-1-Basics-1.0.md` | Part 1: terms and conformance. |
| `HEART-Part-2-Autonomy-Levels-1.0.md` | Part 2: Autonomy Levels A0 to A5. |
| `HEART-Part-3-Information-Model-1.0.md` | Part 3: messages, fault codes, Feature Sets, modules. |
| `HEART-Part-4-Connections-1.0.md` | Part 4: HTTP, logins, identity, Gateway, MQTT, HEART Line. |
| `HEART-Part-5-Privacy-1.0.md` | Part 5: privacy (the Valve); text in API Standard Section 4. |
| `HEART-Part-6-Human-Control-and-Safety-1.0.md` | Part 6: approval gate, stop, AI rules, fleets, physical safety, threats. |
| `HEART-Core-Standard-1.0.md` | Part 7: HEART Core, the runtime inside the product. |
| `HEART-Part-8-Product-Fit-1.0.md` | Part 8: product profiles (`mobile-robot`, `space`; in 1.1 also `manipulator`, `medical`, `medical-robot`). |
| `HEART-Signal-Tables-1.0.md` | Part 8: signal tables (`signals.json`). |
| `HEART-Part-9-Testing-and-Certification-1.0.md` | Part 9: tests, Declarations, rating, path to 1.0 final. |
| `HEART-Kill-Switch-1.0.md` | HEART Kill Switch 1.0: Lease, Cut and Lift. |
| `HEART-Command-Center-1.0.md` | Kill Switch annex: the Command Center protocol. |
| `HEART-Warden-1.0.md` | Kill Switch annex: the Warden, the switch in hardware. |
| `HEART-Kill-Switch-In-One-Page.md` | The kill switch in one page (informative). |
| `HEART-Kill-Switch-Safety-Case-1.0.md` | The kill switch safety case (informative). |
| `KILL-SWITCH-TRACEABILITY.md` | Kill switch rules and the tests that cite them (generated). |
| `HC-RULES.md` | Every requirement once with its HC number, tier, old IDs, tests and evidence (generated from `rules/hc-register.json`; informative). |
| `rules/hc-register.json` | The HC rule register: the source of truth for HC numbers, tiers, upgrades, old IDs, tests and evidence (with `rules/evidence-map.json`, where each test and rule was run). |
| `HEART-Monitor-1.0.md` | HEART Hub: claim, report, watch a device. |
| `HEART-API-Standard-1.0.md` | API Standard: normative for the sections its section-status table marks. |
| `HEART-Agents-1.1.md` | HEART Agents 1.1: plans, lineage, plan approval, budgets and the record for AI agents. |
| `HEART-AI-Inputs-1.1.md` | HEART AI Inputs 1.1: input provenance, instructions in the physical world, sensor spoofing, voices. |
| `HEART-Physical-AI-1.1.md` | HEART Physical AI 1.1: motion policies, humanoids, AI on small chips; the `manipulator` profile. |
| `HEART-AI-Judgement-and-People-1.1.md` | HEART AI Judgement and People 1.1: confidence, grounded explanations, the brief, no persuasion, people who need more care. |
| `HEART-Model-Lifecycle-1.1.md` | HEART Model Lifecycle 1.1: model updates, drift, learning, the AI bill of materials, end of life. |
| `HEART-Medical-Robots-1.1.md` | HEART Medical Robots and AI Medical Devices 1.1: the `medical` and `medical-robot` profiles. |
| `HEART-Regulatory-Crosswalk-1.0.md` | Where HEART's rules and tests meet laws and other standards (informative). |
| `HEART-Security-Rules-Explained-1.0.md` | Six attacks and the rules that close them (informative). |
| `HEART-Design-Note-1-Brain-and-Heart.md` | Design note: why the AI is cut and the HEART is not (informative). |
| `openapi/heart-api-1.0.yaml` | HTTP contract (OpenAPI 3.1). |
| `schemas/1.1/` | Message and request schemas of HEART-CORTEX 1.1 (JSON Schema 2020-12), with `x-heart-privacy`; `$id`s under `https://heartcortex.ai/schemas/1.1/`. The 1.1 documents, OpenAPI file, examples and tools use these. |
| `schemas/1.0/` | The published 1.0 schemas, byte for byte as released, `$id`s under `/schemas/1.0/`. Kept unchanged forever; not used by the 1.1 tools. |
| `fault-codes/1.0/` | The fault codes, machine-readable. |
| `profiles/1.0/` | Part 8 profile files. |
| `examples/` | One valid example per message and request. The keys and signatures in signed examples (such as `warden-status.json` and the `brain-*` leases, cuts and Lifts) are illustrative placeholders, not a verified set (`warden-status.json` does not verify); `tools/validate.py` checks the examples against their schemas only. Signatures that verify are in `tools/killswitch/vectors.json`. |
| `examples/custom/` | 16 custom definitions mapping commands to native protocols. |
| `core/` | API Index, C embedding header, understanding test cases. |
| `tools/validate.py` | Checks the schemas, examples, OpenAPI paths, API Index, Part 8 profiles and the privacy and injection rules against each other. |
| `tools/trace_matrix.py` | Builds `KILL-SWITCH-TRACEABILITY.md`: every kill-switch rule and the Part 9 tests, repository tests, vectors and TLA+ properties that cite it. |
| `tools/must_trace.py` | Finds every requirement clause (a numbered `HC` clause with "shall" or "shall not") in the normative documents and whether it cites a Part 9 test; `--check` fails if the untested count rises. |
| `tools/hc_register.py` | Keeps the HC rule register: each rule's tag in its document (its number in bold, **HC 6.2.3(5)**, and its tier, *[Advanced]*, at the start of the clause) is its key. `--tag` prints tags and tier markers, `--sync` follows the tags after an edit, `--apply PATCH.json` sets tier, upgrades and other metadata, `--check` fails if a tag and the register disagree, a requirement is untagged, a number is reused or a tier or upgrade is invalid; `--md`, `--tex` write `HC-RULES.md` and the book's list. |
| `tools/build_index.py` | Rebuilds the API Index from the OpenAPI file. |
| `tools/recall_check.py` | Scores the no-model Recall tier on the test cases. |
| `tools/killswitch/` | The second implementation of the device-side judge and its test vectors ([README](tools/killswitch/README.md)). |

## Validate

```sh
python3 -m venv .venv
.venv/bin/pip install 'jsonschema[format]' pyyaml
.venv/bin/python tools/validate.py              # ends "ALL CHECKS PASSED"
.venv/bin/python tools/trace_matrix.py --check  # kill switch rules and their tests
.venv/bin/python tools/must_trace.py --check    # every requirement clause and its test
.venv/bin/python tools/hc_register.py --check   # every rule tagged once in its document, and in the HC register
npx @redocly/cli lint openapi/heart-api-1.0.yaml
```

## Disclaimer

Although care has been taken to make this standard, its reference implementation, templates, proofs and results accurate, they are provided "as is", without warranty of any kind, express or implied, including fitness for a particular purpose. Products, environments, hardware, models and conditions of use vary widely, and the tests and proofs cover only the models, configurations and conditions they state. Anyone who uses HEART-CORTEX, in whole or in part, is solely responsible for testing it thoroughly for their own product, environment and applicable regulations, and for the safety of what they build. Liability for any use lies solely with the user; the author and Syncaissa Systems Inc. accept no liability for any loss, damage or injury arising from it.
