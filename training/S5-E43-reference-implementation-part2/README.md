# S5-E43: The Reference Implementation, Part 2: WebAssembly, heartd and Tests

**Try it yourself:** check the episode's claims about the reference HEART Core without building it. Find the one
line of `unsafe` code and the plain interface of the WebAssembly host, the photo editor's four definitions, and
heartd's refusals at start; rebuild the five layers of evidence from the recorded release round, failures and
reruns included; and run the second, Python implementation of the kill switch against the 1,296 shared vectors.

The code is in [`heart-core-rs/`](../../heart-core-rs/): the logic in
[`crates/heart-core/`](../../heart-core-rs/crates/heart-core/), the browser build in
[`crates/heart-wasm/`](../../heart-core-rs/crates/heart-wasm/), the daemon in
[`crates/heartd/`](../../heart-core-rs/crates/heartd/), and the end-to-end suites in
[`conformance/`](../../heart-core-rs/conformance/). The recorded round is in
[`test-results/rel0120-pod/`](../../test-results/rel0120-pod/). None of these examples needs a Rust toolchain.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-read-the-hosts](ex1-read-the-hosts/) | With `grep` and one-line Python, find the only `unsafe` line, the module's eight exports, the photo editor's definitions (no "delete"), heartd's commands, the refusal of A3 without a switch and of plain HTTP off loopback, and the recorded tests that check them | One Core, two hosts; a HEART can only do what its definitions declare; a capable AI without a switch is a configuration error |
| [ex2-evidence-in-layers](ex2-evidence-in-layers/) | Run `layers.py`: it adds up the 0.12.0 round's logs into the five layers (651; 1,281 of 1,296; 83 + 26 + 89; proofs; red team), then shows what failed first and where the causes are written | The evidence in layers, from the cheapest to the strongest; the records keep their failures |
| [ex3-two-implementations-agree](ex3-two-implementations-agree/) | Run the Python kill switch against its 1,296 vectors, count the 15 `capacity` vectors the Rust test reports as not applicable, and regenerate the Valve, gate and Recall vectors byte for byte | Agreement shows consistency, not correctness of the reading |

Every example only reads the repository; example 3 also writes a scratch copy of the specification in `/tmp` and
removes it at the end. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing here starts a server, contacts
the internet or uses an AI model.

These examples don't change your `my-heart` folder: this episode is about the Rust Core, which is a different
program from the Python template.

Episode: S5-E43, *The Reference Implementation, Part 2: WebAssembly, heartd and Tests* (HEART-CORTEX training
series). Source: Chapter 21 of the book, [`heart-core-rs/README.md`](../../heart-core-rs/README.md) and
[`TEST-RESULTS.md`](../../TEST-RESULTS.md).
