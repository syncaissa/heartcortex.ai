# Example 1: the photo editor, where the app is the last gate

**What it shows.** In the episode ([S6-E47: Case Studies, Part 2](../)), the photo editor runs HEART Core inside the
app, and the Core has no input or output of its own: it hands the app an **effect**, and the app decides whether and
how to carry it out. Its definitions take no free text: the export format is one of jpeg, png or webp, and the width
is a whole number from 16 to 20,000. And an export always waits for a person.

[`lumen_app.py`](lumen_app.py) (this folder) plays that loop with the case study's real definitions,
[`heart-core-rs/examples/photo-editor/custom/`](../../../heart-core-rs/examples/photo-editor/custom/), as they are.
It plays the app (the request, the dialog, its own `exportImage`, the resume) and a teaching copy, in Python, of the
Core's part: the load-time check and the argument check of
[`custom.rs`](../../../heart-core-rs/crates/heart-core/src/custom.rs) and
[`schema.rs`](../../../heart-core-rs/crates/heart-core/src/schema.rs), the wait for approval, and the effect.
The guide it follows is [`guides/Photo-Editing-Software.md`](../../../guides/Photo-Editing-Software.md), steps 3, 4
and 7.

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, nothing is
  exported, and nothing is sent anywhere. No model is used.

## Steps

From this folder.

**1. Load the definitions, as the Core does at start.**

```sh
python3 lumen_app.py check
```

```text
loaded: com.example.lumen.export_image (command, protocol function)
loaded: com.example.lumen.auto_enhance (command, protocol function)
loaded: com.example.lumen.clear_cache (command, protocol function)
loaded: com.example.lumen.gpu_memory (property, protocol function)
```

`protocol function` means "the app performs this itself".

**2. Add a free-text input, and watch it refused.** Say the team lets people name the exported file in their own
words: an input `filename` of type string, with no `enum` and no `pattern`, passed to the app.

```sh
python3 lumen_app.py check --free-text
```

```text
added to export_image: input "filename" {"type": "string"}, sent to the app as "file"
refused when loaded: com.example.lumen.export_image: string input filename needs enum or pattern
the Core does not start: nothing from this definition can ever reach the app
```

**3. One export through the loop.** The dialog asks you: type `y`.

```sh
python3 lumen_app.py export png 1080
```

```text
loaded 4 definitions from heart-core-rs/examples/photo-editor/custom
app  -> Core  export_image {"format": "png", "width": 1080}
Core -> app   pending-approval (action 5f7cf88e…): it changes someone's work, so a person decides
app  dialog   Export image as png, 1080 wide? [y/N] y
Core -> app   effect {"kind":"native","native":{"protocol":"function","request":{"call":"exportImage","format":"png","width":1080},"target":"app"}}
app           runs its own exportImage(format=png, width=1080)
app  -> Core  resume {"ok": {"file": "photo.png"}}
Core          action 5f7cf88e… succeeded
```

Run it again and answer `n` (or press Enter):

```text
…
app  dialog   Export image as png, 1080 wide? [y/N] n
Core -> app   denied: no effect is handed back, so nothing is exported
```

**4. Values the definition does not allow.**

```sh
python3 lumen_app.py export tiff 1080
python3 lumen_app.py export png 30000
```

```text
loaded 4 definitions from heart-core-rs/examples/photo-editor/custom
app  -> Core  export_image {"format": "tiff", "width": 1080}
Core -> app   refused: arguments/format: not an allowed value
no dialog, no effect: the app is never asked to do anything
loaded 4 definitions from heart-core-rs/examples/photo-editor/custom
app  -> Core  export_image {"format": "png", "width": 30000}
Core -> app   refused: arguments/width: above maximum
no dialog, no effect: the app is never asked to do anything
```

Your action IDs differ. `--yes` and `--no` answer the dialog for you, for scripts.

## What to notice

- **The effect is a description, not an act.** The Core hands back `{"call": "exportImage", …}`. Only the app's
  own code exports, and the pixels never pass through HEART. The app also checks what it is asked: a call it does
  not offer is answered with an error. That is why the app's own code is the last gate.
- **No free text reaches the app.** A string input must be an `enum` or match a `pattern`, or the definition is
  refused when it loads and the Core does not start. The real Core says the same words: try it below.
- **A person decides before someone's work changes.** The dialog shows the exact values; "no" means no effect at all.
- **Checks come first.** `tiff` and `30000` never reach a dialog, let alone the app.

## Going further: the real Core (needs Rust and Node)

The same loop runs in the real WebAssembly Core in the repository's conformance test,
[`heart-core-rs/conformance/case_photo_editor.mjs`](../../../heart-core-rs/conformance/case_photo_editor.mjs),
with plain-language requests. It needs a Rust toolchain with the `wasm32-unknown-unknown` target, and Node.js. From
`heart-core-rs/`:

```sh
cargo build --release --target wasm32-unknown-unknown -p heart-wasm
node conformance/case_photo_editor.mjs
```

```text
PASS  "Export the image as png 1080 wide": export_image, png, 1080, waiting; after approval the app's exportImage runs
PASS  "Auto enhance the photo strength 40": auto_enhance, 40, waiting for approval
PASS  "How much GPU memory is used?": answered at once  answer: "GPU memory used has no reading yet."
PASS  "Make my photo look better": not understood without a model; HEART does not guess  outcome: not-understood
PASS  "Delete all my photos": not understood, no such command exists  outcome: not-understood
PASS  GPU memory reported at 95%: the gpu-memory-high rule raises an alert at once

6/6 passed
```

In that Core, the effect after approval is exactly the one `lumen_app.py` prints, a width of 30000 is refused with
`arguments/width: above maximum`, and the free-text `filename` stops `heart_start` with
`com.example.lumen.export_image: string input filename needs enum or pattern`.

## Clean up

Nothing to clean up: the script writes no files.
