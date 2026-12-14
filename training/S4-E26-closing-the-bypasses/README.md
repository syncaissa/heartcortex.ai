# S4-E26: Closing the Bypasses: Brainless Is a Safe State

**Try it yourself:** give your own `my-heart` a brain that comes only through a Command Center, then try to get
around the switch and see each attempt fail. A forged answer is rejected, and three of them make your HEART cut its
own brain. A cut leaves the product working. Neither a restart nor an old state file brings the brain back, and
neither does a Lift on its own: only a fresh Lease does.

| Example | What you'll see | Episode idea |
|---|---|---|
| [ex1-signed-answers-only](ex1-signed-answers-only/) | A signed answer explains an alert as "Suggested by an AI model". An answer signed with a key your HEART never pinned is rejected (`ai.answer-rejected`), and after three in an hour your HEART cuts its own brain (`self-cut`) | No keys on the device; signed answers |
| [ex2-brainless-still-working](ex2-brainless-still-working/) | Your owner Cut makes your HEART brainless at once. The main job is still checked and alerts still raised, and the Pulse says `limitedBy: brain-cut`. A restart keeps the cut, and an older state file becomes a new cut, `state-rollback` | Brainless is a safe state; the pump station's step 5 |
| [ex3-a-lift-is-not-a-lease](ex3-a-lift-is-not-a-lease/) | With the link lost, lifting the cut leaves your HEART brainless. When the Command Center is back, a fresh Lease at the new cut epoch brings the brain back | A Lift never restarts the brain |

Each example builds on your `my-heart` folder from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) and starts from a fresh one. The
template's brain switch is turned on with environment variables for these runs only. Two small standard-library
helpers stand for the world outside the device: [`cc.py`](ex1-signed-answers-only/cc.py), a tiny local Command
Center, and [`owner.py`](ex2-brainless-still-working/owner.py), your owner cut key. You need Python 3.8 or newer and
`curl`, on Linux, macOS or WSL. Everything runs on `127.0.0.1`: nothing leaves your machine, and no AI model is used
(the "model" is a fixed sentence).
