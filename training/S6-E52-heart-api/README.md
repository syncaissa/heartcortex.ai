# S6-E52: The HEART API: One Door to Every AI

**Try it yourself:** turn your own HEART's alarm into a Reason request, send it through one door to a stand-in
Reasoning Gateway, and see a private item and a spent budget refused before any model is asked.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-reason-request-from-your-heart](ex1-reason-request-from-your-heart/) | Break your HEART's main job, then run `ask.py` to build a Reason request from its Pulse and alarm, checked against the standard's schema; add a user's question and a never-share item | Two required fields; instructions apart from data; a trust and a privacy tag on every item |
| [ex2-one-door-stand-in-gateway](ex2-one-door-stand-in-gateway/) | Start `gateway.py`, a stand-in gateway with no AI, and call `POST /heart/v1/reason` with its device key; see what its model is given; call without the key | The device asks; the gateway holds the keys; one standard answer naming who answered |
| [ex3-refused-before-any-model](ex3-refused-before-any-model/) | Send a request with one `private` item, then three calls on a budget of two; check the HEART still has its alarm | Rule 2: refused, not trimmed (`403 valve-blocked`); rule 4: `429 budget-exceeded` before the call; the HEART steps down |

Each example starts from a fresh `~/my-heart` (made with S1-E05's `start.sh`) on port 43278, and Examples 2 and 3
run the stand-in gateway on port 8787. Everything stops at the end of each example. You need Python 3.8 or newer and
`curl`, on Linux, macOS or WSL. Nothing here contacts the internet, and **no AI model is used**: the stand-in's
"model" only says what it was given.

**Why a stand-in.** The HEART API itself is one open file, `worker-api-public-dist.js`, published with its manual at
`https://heartcortex.ai/heart-api/`; it runs on Cloudflare Workers and calls real AI providers. `gateway.py` follows
its door, its order of checks and its problem codes, so you can see the rules at work on your own machine. To call
the real `api.heartcortex.ai`, sign in there and follow the manual: the same `request.json` works, with your own
device key.

Episode: S6-E52, *The HEART API: One Door to Every AI* (HEART-CORTEX training series). Source: the book's chapter
"Connecting a Device to AI: the HEART API", and Part 6, Section 5.6 of the standard,
[`HEART-Part-6-Human-Control-and-Safety-1.0.md`](../../specification_heartcortex/Version1/HEART-Part-6-Human-Control-and-Safety-1.0.md)
(rules HC 6.5.6(1) to (7)).
