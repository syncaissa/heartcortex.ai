# S4-E31: The Sealed Region

**Try it yourself:** see a fire drill that nobody can tell from a real cut, watch a note the AI left for its next
run turn to noise at a cut, and play the Command Center reading a Warden's signed status: refusing a replay, a host's
edit and unknown firmware, and turning the status into the owner's one light.

The hardware Warden is specified, not built, so these examples run the parts of it that are rules over bytes: the
drill mark, the scratch key and the signed status. They use the repository's standard-library implementation of the
switch's checks,
[`heart_switch.py`](../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), its test vectors,
and the standard's example Warden status.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-drills-look-like-cuts](ex1-drills-look-like-cuts/) | Run `drill.py`: make a drill mark and a real cut's mark and try to tell them apart; the device applies a drill-marked and a randomly marked cut the same way; only the salt Lift ends the drill, held for an hour | Drills look like cuts: a 32-byte mark, nothing the AI can read tells them apart |
| [ex2-nothing-survives-a-cut](ex2-nothing-survives-a-cut/) | Run `scratch.py`: seal a note under the scratch key at cut epoch 3, then try to open it after a cut and with a new model; run the scratch-key test vectors | Nothing the AI wrote survives a cut: a cryptographic erase |
| [ex3-the-wardens-signed-status](ex3-the-wardens-signed-status/) | Run `status.py`: relay six Warden statuses to a Command Center's checks (a replay, an untyped signature, a host's edit, unknown firmware), then see the light for four states | The signed status (firmware, counter, nonce, lastCut) and what the owner sees |

The examples are independent: do them in any order. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing
here starts a server or contacts the internet, and no AI model is used.

Episode: S4-E31, *The Sealed Region* (HEART-CORTEX training series). Source: Chapter 16 of the book.
