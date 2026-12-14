# S6-E46: Case Studies, Part 1: Pitch Lab and the Air Conditioner

**Try it yourself:** watch a physical change kept safe on one of the case-study simulators, put requests through the
four safety lines of the AC controller's setpoint command, and find the rest of the AC controller in the repository's
own files.

The AC controller of the episode is built step by step in
[`guides/AC-Temperature-Controller.md`](../../guides/AC-Temperature-Controller.md), and the finished example is
[`heart-core-rs/examples/ac-controller/`](../../heart-core-rs/examples/ac-controller/). Running it needs a built
`heartd`; none of these examples does.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-thermostat-physical-change](ex1-thermostat-physical-change/) | Run the thermostat simulator, ask for 35 °C, then 21 °C; try to approve with a key; press its button; ask again too soon; try to change a firmware limit | Range, physical flag and guards keep a physical change safe; the firmware keeps its own control |
| [ex2-four-safety-lines](ex2-four-safety-lines/) | Run `four-lines.py` on the real `set-setpoint.json`: 22, 35, an extra argument, an AI, a peer, a repeat, the hourly limit; then check your homework's set-mode definition | Four lines of a definition file, and what each one stops |
| [ex3-ac-controller-in-the-repo](ex3-ac-controller-in-the-repo/) | With `grep`, find the split, the Modbus registers, the three rules, the host feed's reserved prefixes and the 32 MB, 10% CPU caps | The two pipes, the reflexes, and a product that reports its own events |

Example 1 starts the repository's thermostat simulator on port 43278, with `--no-monitor`, and stops it at the end.
Examples 2 and 3 only read the repository. You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing
here contacts the internet, and no AI model is used.

These examples don't change your `my-heart` folder: this episode is about the case studies, which are separate
programs from the Python template.

Episode: S6-E46, *Case Studies, Part 1: Pitch Lab and the Air Conditioner* (HEART-CORTEX training series). Source:
Chapter 23 of the book, and [`guides/AC-Temperature-Controller.md`](../../guides/AC-Temperature-Controller.md).
