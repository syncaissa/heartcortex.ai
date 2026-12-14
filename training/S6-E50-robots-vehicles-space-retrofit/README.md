# S6-E50: Robots, Vehicles, Space and Retrofit

**Try it yourself:** read the product profiles side by side from their own files, see a setting that breaks a
profile stop a simulator at start, and see the mobile-robot profile make a position reset hazardous on the warehouse
robot simulator.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-compare-the-profiles](ex1-compare-the-profiles/) | Run `profiles.py` on the five profile files and the profile schema; list the mobile-robot profile's VDA 5050 and ISO 3691-4 mappings | Two built profiles, their numbers, and *only tightens*; *maps, never replaces* |
| [ex2-a-profile-fails-closed](ex2-a-profile-fails-closed/) | Start the rover and the warehouse robot with an arm window one second too long, a two-hour lease, a missing module, and ask the rover for a brain | It fails closed, naming the rule and the value; why the rover has no brain |
| [ex3-position-reset-is-hazardous](ex3-position-reset-is-hazardous/) | Ask the warehouse robot for a position reset, try to approve your own request, arm and fire it, then fire one too late | A profile makes a request hazardous; arm, then fire, within 30 s |

Examples 1 and 2 only read files or stop at once. Example 3 starts the warehouse robot simulator on its port 43282,
with `--no-monitor`, and stops it at the end. You need Python 3.8 or newer (the rover asks for 3.9) and `curl`, on
Linux, macOS or WSL. Nothing here contacts the internet, and no AI model is used.

These examples don't change your `my-heart` folder: profiles are for machines that move, and the two simulators
that claim them are separate programs from the Python template.

**Retrofit, by reading.** Retrofit is planned, not built, so there is nothing to run. The nearest thing in the
repository is a software one: [`experimentalDocker/`](../../experimentalDocker/README.md) gives Docker Engine a HEART
in two ways, built into the daemon as one new package, or as a sidecar program beside an unchanged `dockerd` that
reads Docker only through its own Engine API socket. It is experimental, and it is not one of the book's five
retrofit ways for physical products.

Episode: S6-E50, *Robots, Vehicles, Space and Retrofit* (HEART-CORTEX training series). Source: Chapter 24 of the
book, and Part 8 of the standard,
[`HEART-Part-8-Product-Fit-1.0.md`](../../specification_heartcortex/Version1/HEART-Part-8-Product-Fit-1.0.md).
