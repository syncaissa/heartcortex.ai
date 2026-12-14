# S1-E02: How Do You Stop an AI Today?

You'll give a simulated greenhouse's brain a short signed Lease from a tiny Command Center outside it, cut the brain
with your own owner key, watch the greenhouse keep working without it, and then lift the cut.

| Example | What you'll see |
|---|---|
| [ex1-lease-and-cut](ex1-lease-and-cut/) | A local Command Center hands the greenhouse's brain a 30-second signed Lease, renewed again and again. You sign a Cut with your own key, and the HEART goes Brainless at once and raises `ai.brain-revoked` |
| [ex2-brainless-then-lift](ex2-brainless-then-lift/) | After the Cut, the Command Center gives no lease, but the greenhouse keeps watering and its HEART keeps noticing. A Lift signed with the wrong key is refused. Your real Lift waits for you at the greenhouse, and then the brain comes back under a fresh lease |

Both use only Python 3 and `curl`, the greenhouse simulator in this repository, and two small standard-library
helpers in `ex1-lease-and-cut/`. Everything runs on `127.0.0.1`: nothing leaves your machine. Run Example 2 straight
after Example 1, in the same terminal.
