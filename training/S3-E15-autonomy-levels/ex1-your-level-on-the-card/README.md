# Example 1: your HEART's level, on its Card

**What it shows.** Episode S3-E15, *Autonomy Levels A0 to A5*. Every HEART says on its Card which Autonomy Level it
promises, in `autonomy.level`. Your `my-heart` program promises **A1, Aware**: it notices a problem and tells you, and
takes no automatic action. So it has nothing to stop, and it doesn't offer Stop. You also see one of the four extra
rules from the episode at work: **at A3 and above, the brain has a switch.** Promise A3 with an AI model but no
Command Center, and the HEART refuses to start.

The level is one `CHANGE` line in `heart.py`, `AUTONOMY_LEVEL`, which reads the environment variable
`HEART_AUTONOMY_LEVEL` (default `1`). `HEART_BRAIN_MODELS` names the AI models a brain may use. Here you set both
only for one run, so your `heart.py` stays as it is.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

- Port 43278 free.

## Steps

**1. Run your HEART.**

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Read the promised level from its Card.** In a second terminal:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool | grep -A2 '"autonomy"'
```

```text
        "autonomy": {
            "level": 1
        },
```

**3. Ask it to Stop.** Both routes of Stop: the stop request, and setting the autonomy ceiling to 2 or below.

```sh
curl -s -X POST http://127.0.0.1:43278/heart/v1/tending/stop; echo
curl -s -X PUT -d '{"max": 2}' http://127.0.0.1:43278/heart/v1/tending/autonomy; echo
```

```text
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
```

At A1 that's correct: A1 and A2 take no automatic action, so there is nothing to stop. Every system at A3 or above
must offer Stop (Example 3 shows one).

**4. Promise A3 with a model, and no brain switch.** Press Ctrl+C in the first terminal, then:

```sh
HEART_AUTONOMY_LEVEL=3 HEART_BRAIN_MODELS=example-model python3 heart.py; echo "exit $?"
```

```text
HEART: a model at Autonomy Level A3 needs the brain switch (API Standard 7.4 rule 2): turn BRAIN and MONITOR on, so the model comes only through the Command Center, or promise A2 or below
exit 1
```

It refuses to start. No model was ever called: the HEART checks the rule before it opens its port.

**5. Promise A2 with the same model.**

```sh
HEART_AUTONOMY_LEVEL=2 HEART_BRAIN_MODELS=example-model python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

In the second terminal, the Card now promises A2:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool | grep -A2 '"autonomy"'
```

```text
        "autonomy": {
            "level": 2
        },
```

> These outputs come from a real run on a test port; on the default you see 43278, as above. Everything else is
> the same.

## What to notice

- **The level is a promise, written on the Card.** Anyone can read `autonomy.level` without a key. A higher number
  is not "better": it means more automatic, nothing more.
- **A1 has no Stop, and doesn't need one.** `501 not-implemented` is the honest answer from a system that never acts
  on its own.
- **The A3 line is where the brain switch starts.** From A3 up the system carries out fixes, so a model may be reached
  only through a Command Center, under a lease. Without that, this HEART won't start at all. That's the rule
  "at A3 and above, the brain has a switch".
- **Be honest about the level.** The template only writes down the number you choose. It doesn't make your program
  able to explain, suggest or fix. Promise only what your program does: the template as it comes is A1.

## Stop and clean up

Press Ctrl+C in the first terminal (a `KeyboardInterrupt` traceback is normal). Nothing was changed in
`~/my-heart/heart.py`: the environment variables were set for one run only. **Keep `~/my-heart`** for later episodes.
