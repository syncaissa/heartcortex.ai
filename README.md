# HEART-CORTEX: an open standard for embedded AI

> **HEART**: Holistic Evolving AI for Reconnaissance & Tending
> **CORTEX**: Control and Oversight of Reasoning, Trust and EXecution

HEART keeps a product healthy; CORTEX keeps people in control of its AI. A small HEART inside every app, product and device notices its own faults, explains them in words anyone can read, and works with no network. AI may advise and propose, but people decide, and one switch can take the AI away. In technical text the standard is called HEART for short.

Website: **https://heartcortex.ai**

## This repository is the source of truth

Everything about HEART-CORTEX lives here, and this repository is kept up to date as the standard and its code change:
- the standard
- the reference implementation and the templates
- every test, the step-by-step guides to run them, and the latest results

The paper (`paper/`) describes the standard as it was on its date. When the paper and this repository differ, **the standard in [`specification_heartcortex/Version1/`](specification_heartcortex/Version1/) is normative**, and the code and results here are the current ones.

## Start here, step by step

1. **Read the standard.** Start at [Start Here](specification_heartcortex/Version1/HEART-Start-Here.md). It points you to Track 1, 2 or 3, depending on what you build. [Understanding HEART-CORTEX](docs/Understanding-HEART.md) explains it in plain words.
2. **Try it.** [Quick Start](docs/Quick-Start.md) runs a HEART in minutes. The [templates](heart-templates/) give you a starting point in your language.
3. **Install the test tools.** Follow [TESTING.md, Step 1](TESTING.md).
4. **Run every test.** Use `./run-all-tests.sh`, which writes `test-results/SUMMARY.txt` and one log per suite in `test-results/logs/`. [TESTING.md](TESTING.md) explains each suite, what it checks, and what passing looks like.
5. **Check a claim.** [REPRODUCE.md](REPRODUCE.md) lists every number the paper and the standard state, with the exact command and the expected output.
6. **Compare with ours.** [TEST-RESULTS.md](TEST-RESULTS.md) holds the latest full run, with the machine and versions it ran on. The full logs are in [`test-results/`](test-results/).

## What is in it

| Folder | What it is |
|---|---|
| [`specification_heartcortex/Version1/`](specification_heartcortex/Version1/) | **The standard**, version 1. It holds the API and Core standards, Parts 1 to 9, and the profiles: HEART Hub, Command Center, Warden, Signal Tables and the Tracks. It also has the kill switch on one page and its safety case, the JSON schemas, the OpenAPI, and the checking tools (`tools/`). `tools/killswitch/` is a second implementation of the kill switch, written from the standard alone, with the shared test vectors. |
| [`heart-core-rs/`](heart-core-rs/) | **HEART Core**, the reference implementation in Rust. It has the library, the `heartd` daemon and WebAssembly, plus the end-to-end suites (`conformance/`), the TLA+ models of the kill switch (`formal/`) and the trace checker (`formal/trace/`). |
| [`heart-templates/`](heart-templates/) | Starting templates for many languages and platforms, including C, Rust, Go, Python, ESP32 and assembly. Their test tools are in `tools/`. |
| [`heart-monitor/`](heart-monitor/) | **HEART Hub** and the reference **Command Center**: device pages, owner approvals, and the kill switch's cloud side. `tools/` holds the witness and the FROST root-key tool. |
| [`ownMonitorServer/`](ownMonitorServer/) | Run your own HEART Hub on one machine. |
| [`heart-rating/`](heart-rating/) | HEART-Rating, which scores how closely a system follows the standard (Part 9). |
| [`website/`](website/), [`FrontEnd/`](FrontEnd/) | Build heartcortex.ai. `FrontEnd/worker.js` is the whole site in one Cloudflare Worker. |
| [`docs/`](docs/), [`guides/`](guides/) | Manuals and step-by-step guides. |
| `*Simulator/` | Simulated devices, each one Python file with its own end-to-end test. |
| [`iot-examples/`](iot-examples/), [`experimentalDocker/`](experimentalDocker/) | HEART in IoT devices and in Docker's daemon. |
| [`paper/`](paper/) | The paper, a dated description of the standard. |
| `run-all-tests.sh`, [`TESTING.md`](TESTING.md), [`REPRODUCE.md`](REPRODUCE.md), [`TEST-RESULTS.md`](TEST-RESULTS.md), [`test-results/`](test-results/) | How to test everything, and the latest results. |
| `CreateALLTables.py` | Creates the DynamoDB tables the site uses. |

## Versions

| What | Format | Where it is recorded |
|---|---|---|
| The standard | `major.minor` | each document's Status line |
| HEART Core | semver | [`heart-core-rs/CHANGELOG.md`](heart-core-rs/CHANGELOG.md) |
| Templates | `v1.YYMM.n` | [`heart-templates/catalog.json`](heart-templates/catalog.json) |
| Rating metrics | dated | `heart-rating/` |

Released downloads are on https://heartcortex.ai/downloads, each with its SHA-256.

## Licence

Apache-2.0 (see [`LICENSE`](LICENSE)). HEART Core is also available under MIT.
