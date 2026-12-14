# HEART-CORTEX training: try every step yourself

These are the hands-on examples for the **HEART-CORTEX training series** on YouTube. Every episode shows a few
examples on screen with a QR code. The QR code opens that example's folder here, which holds the exact commands,
the output you should see, and any small script used.

The examples follow one path: **see a HEART working, then give your own program a HEART, one step at a time.**
Each step is small, runs on an ordinary computer, and needs nothing but Python 3 and `curl`. No hardware, no cloud
account and no AI model are needed (examples that use a model say so, and offer a mock).

## Before you start

```sh
git clone https://github.com/syncaissa/heartcortex.ai.git
cd heartcortex.ai/training
python3 --version     # 3.8 or newer
```

Every command in an example is run from that example's own folder unless it says otherwise. Every simulator runs
with `--no-monitor`, so nothing is sent anywhere: the device, its HEART and its API all live on your machine.

## The path

| Season | What you do | Where |
|---|---|---|
| 1. Embedded AI standards | Run simulated products and ask them the five questions; watch an AI proposal wait for a person; cut an AI and see the device keep working; then give your own program a HEART in five minutes | `S1-*` |
| 2. What every device says | Make your HEART say how it is: the main-function check, the Pulse, the Card, fault codes, and connecting over HTTP, a gateway, MQTT or a serial line | `S2-*` |
| 3. How the AI is gated | Set your autonomy level, mark each field's privacy, ask the owner before a change, and see the gate refuse what it should | `S3-*` |
| 4. Stopping an AI | Give your program a brain under a lease, then cut it and lift it, and see who may do each | `S4-*` |
| 5. Evidence | Run the standard's own tests and the rating tool against your program | `S5-*` |
| 6. Building products | Pick a template for your language and hardware, report to HEART Hub, and call the HEART API | `S6-*` |

Each episode's folder starts with a `README.md` listing its examples. Each example folder (`ex1-…`, `ex2-…`) has
its own `README.md` with the steps, the output you should see, and what to notice.

## Licence

Apache-2.0, like the rest of this repository.
