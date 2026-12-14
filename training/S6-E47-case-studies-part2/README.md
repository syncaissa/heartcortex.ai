# S6-E47: Case Studies, Part 2: The Photo Editor and Docker

**Try it yourself:** play the photo editor's app around its HEART with the case study's real definitions, look up the
Docker case in its published code and results, and give your own program the Ask AI run's setting: a change only the
owner makes, and only the HEART's checks let through.

The photo editor follows [guide 2, `guides/Photo-Editing-Software.md`](../../guides/Photo-Editing-Software.md), with
its example in [`heart-core-rs/examples/photo-editor/`](../../heart-core-rs/examples/photo-editor/). The Docker case
is in [`experimentalDocker/`](../../experimentalDocker/), with every step of the runs in its `REPLICATE.md` and the
live Ask AI run in its `screenshots/README.md`.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-the-app-is-the-last-gate](ex1-the-app-is-the-last-gate/) | Load the photo editor's four definitions with `lumen_app.py`, add a free-text file name and watch it refused, then run one export: pending approval, your yes or no in a dialog, an effect, the app's own `exportImage` | The Core has no I/O and returns effects; no free-text inputs; HEART asks before it changes someone's work |
| [ex2-docker-look-it-up](ex2-docker-look-it-up/) | With `grep` and one line of Python, read the results of all twelve runs, the exit code 137 rule, every Engine API path the HEART calls, the loopback-only check, and the patch script refusing a tree it doesn't know | Nothing about Docker is simulated; the one door; whoever holds the socket holds the host |
| [ex3-the-owner-decides](ex3-the-owner-decides/) | Add a CPU limit for `web` (0.5 to 4) to your `my-heart`, run a mini HEART Hub, ask for 8 and then 1, and send a forged, an old, a good and a repeated approval | The brain proposes, the heart decides, and a person decided too: signature, age, range, once |

Examples 1 and 2 only read the repository. Example 3 changes your `my-heart` folder (it keeps a copy and puts it back
at the end) and runs two programs on loopback, ports 43278 and 8787, which it stops at the end. You need Python 3.8
or newer, and `curl` for Example 3, on Linux, macOS or WSL. Nothing here contacts the internet, and no AI model is
used. Docker is not needed.

Episode: S6-E47, *Case Studies, Part 2: The Photo Editor and Docker* (HEART-CORTEX training series). Source: Chapter
23 of the book, sections "The photo editor: the Core inside an application" and "Docker: a HEART for an open-source
platform".
