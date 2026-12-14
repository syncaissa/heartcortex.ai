# S3-E15: Autonomy Levels A0 to A5

**Try it yourself:** see the levels at work. You read the level your own HEART promises, and see the A3 rule that
keeps a model behind a switch. Then you read an A2 explanation and check its evidence, and press Stop on an A3
system and start it again.

Example 1 builds on your `my-heart` folder from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/), and works from a fresh one.
Examples 2 and 3 use the [thermostat simulator](../../thermostatSimulator/README.md), which promises A3.

| Example | What you'll see | Episode idea |
|---|---|---|
| [ex1-your-level-on-the-card](ex1-your-level-on-the-card/) | Your Card says `autonomy.level: 1`. Stop answers `501`: an A1 system has nothing to stop. Promise A3 with a model and no Command Center, and the HEART refuses to start | The levels; "at A3 and above, the brain has a switch" |
| [ex2-a2-explains-with-evidence](ex2-a2-explains-with-evidence/) | A short-cycling boiler: `why.py` prints the alert's likely cause, its confidence (`medium`) and the Rhythm event behind it, with the readings. Without the key, none of it shows | A2, Explains: cause, confidence, evidence |
| [ex3-stop-is-easy-going-is-not](ex3-stop-is-easy-going-is-not/) | One `POST /tending/stop`: level 3 drops to 2, the AI's waiting suggestion is cancelled, the heating goes on. Raising it again waits for the thermostat's button | Rule 1: Stop always works; any one can stop, many must agree to go |

You need Python 3.8 or newer and `curl`. Everything runs on `127.0.0.1`: nothing leaves your machine, `MONITOR`
stays off, the simulator runs with `--no-monitor`, and no AI model is used (the thermostat's "AI" is a labelled mock).
