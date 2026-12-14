# Example 1: pick the template for your language, and run it

**What it shows.** The episode's deal: copy a template, change four lines, write one function. The release has
sixteen templates in two families, and the catalog says honestly which are tested. [`pick.py`](pick.py) reads that
catalog ([`../../../heart-templates/catalog.json`](../../../heart-templates/catalog.json)), shows which templates
this machine can run, and copies the one you pick into a folder of your own, with the four `CHANGE` lines set to your
values. Then you run it and find its template ID in the three places the episode names.

Episode: S6-E44, *Templates: A First Device in an Afternoon, Part 1*, slides 9, 10, 14 and 17.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` (or any free port) to the `pick.py` command in step 2, and use
  that port below.

## Steps

**1. See the templates, and which run on your machine.** From this folder:

```sh
python3 pick.py
```

```text
Release v1.2611.6 · licence Apache-2.0

Server templates: they serve HEART over HTTP themselves
  template          language                    status                       runs here?
  c-posix           C99                         tested · 8.9                 yes
  esp32-full        C99 core + ESP-IDF 5.2 port tested, chip port not built  yes
  go                Go 1.20+                    tested · 8.9                 yes
  java              Java 11+                    tested · 8.9                 yes
  javascript-node   JavaScript                  tested · 8.9                 yes
  php               PHP 8.0+                    tested · 8.9                 yes
  python            Python 3.8+                 tested · 8.9                 yes
  ruby              Ruby 3.0+                   tested · 8.9                 yes
  rust              Rust 1.70+                  tested · 8.9                 yes

Device templates: HEART Line on a serial port, plus the bridge
  template          language                    status                       runs here?
  arduino           Arduino C++                 NOT YET TESTED               no (needs arduino-cli)
  asm-arm-cortex-m  ARM Thumb-2 assembly        NOT YET TESTED               no (needs arm-none-eabi-as)
  asm-riscv32       RISC-V assembly             NOT YET TESTED               no (needs riscv64-unknown-elf-as)
  asm-x86-64-linux  x86-64 assembly             tested · 8.9                 yes
  c-baremetal       C99, no heap, no stdio      tested · 8.9                 yes
  micropython       MicroPython 1.20+           tested · 8.9                 yes
  wasm-wat          WebAssembly text format     tested · 8.9                 yes

Every device template comes with the bridge (heart_bridge.py), which serves HEART for it.
Copy one:  python3 pick.py <template> <folder>
```

The "runs here?" column depends on what your machine has installed: the test machine had compilers and runtimes for
most languages. Every machine with Python 3 can run `python` and `micropython`.

**2. Pick one, and change its four lines.** Here, the Python server template, for a plant watcher:

```sh
python3 pick.py python ~/heart-try/python --id org.example.plant-watcher --name "Plant Watcher"
```

```text
Copied heart/embeddedstandard/python/v1.2611.6 into ~/heart-try/python
  template python · HEART 1 · released November 2026 (.6: a later release in the same month)
  status: tested · 8.9
Your CHANGE lines now read:
  heart.py:100: SYSTEM_ID = "org.example.plant-watcher"     # CHANGE: reverse-DNS name under a domain you own
  heart.py:101: NAME = "Plant Watcher"                      # CHANGE
  heart.py:102: VERSION = "0.1.0"                        # CHANGE
  heart.py:103: INSTANCE = "unit-1"                      # CHANGE: must not identify a person
Then write the check of your main job: the function marked CHANGE.
Run it:  cd ~/heart-try/python && python3 heart.py
```

(Your own home folder is printed where this shows `~`.) `--version` and `--instance` set the other two lines; left out, they keep
`0.1.0` and `unit-1`. The instance is public, so it must not identify a person: "kitchen-of-jane" is a mistake. `pick.py` never overwrites a folder that is already there. It also copies the `LICENSE` and `NOTICE`
files, which the Apache 2.0 licence asks you to keep with the template.

**3. Run it.**

```sh
cd ~/heart-try/python
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running.

**4. Find the template ID in its three places.** In a second terminal:

```sh
cd ~/heart-try/python
head -n 2 heart.py
grep -n '^TEMPLATE' heart.py
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool | grep -A4 -E '"system"|template'
```

```text
#!/usr/bin/env python3
"""HEART Basic starter for Python. Template: heart/embeddedstandard/python/v1.2611.6
99:TEMPLATE = "heart/embeddedstandard/python/v1.2611.6"
        "system": {
            "id": "org.example.plant-watcher",
            "name": "Plant Watcher",
            "version": "0.1.0"
        },
--
        "template": "heart/embeddedstandard/python/v1.2611.6"
    }
}
```

**5. Another language, the same three steps.** If the list said "yes" for another language, pick it. With Node,
for example (stop the Python one first with Ctrl+C, so the port is free):

```sh
python3 pick.py javascript-node ~/heart-try/node --id org.example.plant-watcher --name "Plant Watcher"
cd ~/heart-try/node && node heart.mjs
```

```text
Copied heart/embeddedstandard/javascript-node/v1.2611.6 into ~/heart-try/node
…
Your CHANGE lines now read:
  heart.mjs:27: const SYSTEM_ID = "org.example.plant-watcher"; // CHANGE: reverse-DNS name under a domain you own
  heart.mjs:28: const NAME = "Plant Watcher"; // CHANGE
  heart.mjs:29: const VERSION = "0.1.0"; // CHANGE
  heart.mjs:30: const INSTANCE = "unit-1"; // CHANGE: must not identify a person
…
{"heart":"heart/embeddedstandard/javascript-node/v1.2611.6","listening":"127.0.0.1:43278"}
```

Its Card now says `"template": "heart/embeddedstandard/javascript-node/v1.2611.6"`. For the assembly and WebAssembly
templates, `pick.py` tells you to edit the one card line by hand; for Arduino and the ARM and RISC-V assembly ports
it tells you that they run only on a board.

> These outputs come from a real run. That run used test ports (`--port`), so its `listening` lines showed those
> ports and `pick.py` printed one more CHANGE line, for the port; on the default you see 43278, as above.

## What to notice

- **Four lines, in any language.** The same four values (system ID, name, version, instance) are the only identity
  a product needs, whether the file is Python, JavaScript, Go, Rust, C or Java.
- **The status column is honest.** Arduino and the ARM and RISC-V assembly ports say NOT YET TESTED, with the
  reason, because no toolchain was on the release machine. `esp32-full` is tested on Linux, but its chip port is
  not built.
- **The ID reads like a date.** `v1.2611.6` is HEART 1, November 2026, a later release in the same month. A newer
  number is always a newer release.
- **The ID appears in three places**: the top of the file, the `TEMPLATE` constant, and the public Card. You changed
  the four lines, and the template ID stayed as it was: it records where the code started, not who changed it.
- **Your my-heart started here too.** If you made `~/my-heart` in S1-E05, `grep -n '^TEMPLATE' ~/my-heart/heart.py`
  prints the same line 99.

## Stop and clean up

Press Ctrl+C in the terminal that runs the template (Python prints a `KeyboardInterrupt` traceback: that is
normal). Keep `~/heart-try` if you go on to Example 2; to remove everything: `rm -rf ~/heart-try`.
