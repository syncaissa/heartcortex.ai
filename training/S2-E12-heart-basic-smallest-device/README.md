# S2-E12: HEART Basic and the Smallest Device

**Try it yourself:** see how little HEART Basic asks for. You ask your own HEART the four Basic reads, then build the
smallest conforming device on your computer, a "chip" that writes HEART Line v1 and a bridge that serves it, and
finally play the chip yourself to see the bridge's rules.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-four-reads](ex1-four-reads/) | Start a fresh my-heart, ask it the four Basic reads with `four-reads.py`, break its main job, and see the Pulse answer 200 while failing and the log answer 501 | The 7 operations; a product that only reports needs 4 |
| [ex2-smallest-device](ex2-smallest-device/) | Run the MicroPython device template under ordinary Python, pipe its JSON lines into the HEART Line bridge, and ask the same four reads | The smallest conforming device: chip + bridge |
| [ex3-be-the-chip](ex3-be-the-chip/) | Type HEART Line v1 into the bridge by hand: nothing before the card, other lines ignored, no commands, then a Flatline | What the bridge does; why reports only |

Do them in order: Example 3 uses the bridge copied in Example 2. You need Python 3.8 or newer and `curl`, on Linux,
macOS or WSL. Nothing here contacts the internet, needs hardware, or uses an AI model.
