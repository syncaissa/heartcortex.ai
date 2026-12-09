# The HEART-CORTEX Standards Family

**The map of the nine parts, and the two scales a product claims**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Track:** Every track, optional: the map of the nine parts, and Autonomy Level vs Feature Set.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in the normative documents listed in [Start Here](HEART-Start-Here.md), "The normative document set". A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

New here? Start with [Start Here](HEART-Start-Here.md). This page is the map.

---

## The parts

HEART-CORTEX is nine parts, each answering one question, in the manner of multi-part standards such as IEC 62443 or OPC UA. Which of them are normative is stated once, in [Start Here](HEART-Start-Here.md).

| Part | Question | What it covers |
|---|---|---|
| [1 Basics](HEART-Part-1-Basics-1.0.md) | What is HEART, and what do its words mean? | The idea, every term once, the principles, related standards (MCP, A2A, OPC UA, Web of Things, OpenTelemetry), conformance |
| [2 Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | How much does a system do on its own? | Levels A0 to A5, rules for every level, areas, promised and current level, how a level is tested |
| [3 Information Model](HEART-Part-3-Information-Model-1.0.md) | What does a HEART say, and in what shape? | The envelope; Card, Pulse (health report), Rhythm (history), Arrhythmia (alarm), Capability, Action, Receipt; fault codes; Feature Sets; modules; registries |
| [4 Connections](HEART-Part-4-Connections-1.0.md) | How do I reach a HEART? | Port 43278 and `heart://`, HTTP, logins and scopes, TLS and device identity, the Gateway, Unix sockets, MQTT, HEART Line for microcontrollers |
| [5 Privacy (the Valve)](HEART-Part-5-Privacy-1.0.md) | What data may leave, and how is it proved? | Privacy levels per field, filtering by the caller's clearance, model egress, Receipts with salted commitments. Its text is API Standard Section 4 |
| [6 Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Who is in charge, and how is harm prevented? | The approval gate and proof of presence, the stop control, AI rules, model changes, fleets, physical safety, the threat list |
| [7 HEART Core](HEART-Core-Standard-1.0.md) | What runs inside the product? | The runtime: rules and Playbooks first, an operation resolver, an optional model, Trials with undo, Core classes |
| [8 Product Fit](HEART-Part-8-Product-Fit-1.0.md) | How does HEART fit my kind of product? | Profiles (`mobile-robot`, `space`, and in 1.1 `manipulator`, `medical`, `medical-robot`) that only tighten HEART; [Signal Tables](HEART-Signal-Tables-1.0.md); custom commands (still in API Standard Section 14) |
| [9 Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | How do I prove my product meets the standard? | Test IDs and weights, Declarations, the HEART-Rating, the path to 1.0 final |

Beside the parts: [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) with its annexes [Command Center](HEART-Command-Center-1.0.md) and [Warden](HEART-Warden-1.0.md); [HEART Hub](HEART-Monitor-1.0.md) (a remote monitor for Parts 4 and 5); the [API Standard](HEART-API-Standard-1.0.md), whose section-status table names, for each of its sections, whether it is normative there or which Part holds the text; and the [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md).

HEART-CORTEX 1.1 adds six documents beside the parts:

| Document | What it covers |
|---|---|
| [HEART Agents 1.1](HEART-Agents-1.1.md) | AI agents that act in many steps: plans, lineage, plan approval, budgets and the record |
| [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md) | Attacks on what the AI sees and hears: input provenance, instructions in the physical world, sensor spoofing, synthetic voices and voice interfaces |
| [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md) | AI models that drive motors: motion policies, humanoids, and AI on small chips; the `manipulator` profile |
| [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md) | Confidence and out-of-domain, grounded explanations, the brief before approval, no persuasion, children, supported decisions and accessible approval |
| [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) | Model updates, drift, learning, the AI bill of materials and end of life |
| [HEART Medical Robots and AI Medical Devices 1.1](HEART-Medical-Robots-1.1.md) | Medical robots and the AI medical devices HEART watches, with the `medical` and `medical-robot` profiles of Part 8 |

In short: Parts 3 and 4 are the *language* (what is said, and how it travels); Parts 2, 5 and 6 are the *rules* (how much freedom, what stays private, who decides); Parts 7 and 8 are the *build*; Part 9 is the *proof*.

---

## Autonomy Level and Feature Set: two separate scales

This is the one place the difference is explained; other documents point here, and [Part 1](HEART-Part-1-Basics-1.0.md), Section 5.6, lists every scale in HEART.

| Scale | Question | Values | Normative text |
|---|---|---|---|
| **Feature Set** | How much of the *API* does it offer? | Basic, Connected, Full (`card.featureSet`) | API Standard Section 2; Part 3, Section 7 |
| **Autonomy Level** | How much does it do *on its own*? | A0 to A5 (`card.autonomy.level`) | Part 2 |

A phone is a good comparison: its feature set is which apps and ports it has; its autonomy is how much it does without you tapping anything. The two are linked only by minimums ([Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Section 8): every HEART reaches A1, A2 needs Connected, and A3 and above need Full. Only the Autonomy Level is called a "level".

---

## Versions and governance

Each part has its own version, and a product's claim names the version of each part it was tested against (Part 9, Section 2; test `P9-DECLARATION`). Within one major version (1.0, 1.1, ...) a later version only adds, and anything that worked still works; only a new major version may change meaning. HEART is to move to a neutral home with an open patent policy; that home is not yet chosen, and until then the editor keeps the registries.
