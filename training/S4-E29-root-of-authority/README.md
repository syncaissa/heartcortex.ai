# S4-E29: The Root of Authority

**Try it yourself:** compute the 8-character code of an approval and see a signature for another action refused,
count why five of nine key holders is the right threshold and what the cap on asking buys, and ask, key by key,
what a stolen key can do: first of your own program, which pins no root, then of a device under a root.

Example 3 starts from a **fresh my-heart**: the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`. If you already have
`~/my-heart` and want to keep it, use another folder name (for example `~/my-heart-e29`) wherever `~/my-heart`
appears. Examples 1 and 2 need only the repository.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-sign-what-you-see](ex1-sign-what-you-see/) | Show an approval as your Heart app would, with its 8-character code; change one field; let the device judge real approvals, a random challenge and approvals for another action | The challenge is the digest of the canonical action; the screen is a fixed template; 8 characters must match |
| [ex2-five-of-nine](ex2-five-of-nine/) | Count every group of holders for the book's layout and for one the spread rule refuses; work out P(win) ≤ 1 − (1 − q^k)^3 and simulate it | Four can't forge, four missing can't block, either needs two organizations; the lifetime cap of 3 asks |
| [ex3-what-a-stolen-key-can-do](ex3-what-a-stolen-key-can-do/) | Hand your own HEART a cut with a root certificate and a Lift with a restore; then run the book's stolen-key table through the repository's judge and vectors | Without a root nothing is wide and cuts lapse in a day; under a root, certificates, the log and the root path bound every key |

The examples are independent and can be done in any order. You need Python 3.8 or newer, on Linux, macOS or WSL.
Nothing here contacts the internet, starts a server or uses an AI model.
