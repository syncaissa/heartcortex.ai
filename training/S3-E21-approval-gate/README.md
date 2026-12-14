# S3-E21: The Approval Gate: People Decide, With Proof of Presence

**Try it yourself:** ask your own program's HEART for changes of different risk and watch the gate answer, compute
an Action digest by hand and see a proof for a different digest refused, and draw the gate table from the
standard's own 768 published test vectors.

Examples 1 and 2 start from a **fresh my-heart**: the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`. If you already have
`~/my-heart` and want to keep it, use another folder name (for example `~/my-heart-e21`) wherever `~/my-heart`
appears. Example 3 only reads the repository.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-risk-per-request](ex1-risk-per-request/) | Turn on restart and shutdown with `HEART_LIFECYCLE=1`, then ask for a restart, a forced restart and a shutdown | Risk is declared by the operation; an option only raises it; destructive means 403 `presence-required` |
| [ex2-the-action-digest](ex2-the-action-digest/) | Compute the digest with `digest.py`, choose the `actionId` yourself, reuse it, and send a proof for a digest that hides `"mode": "force"` | The digest's five fields; the client-chosen `actionId`; 409 on reuse; weaker methods are fenced |
| [ex3-the-gate-table](ex3-the-gate-table/) | Print the gate table at A4 and A5, physical or not, from `gate.json`, and check that no vector lets an AI run anything destructive | The gate table; the allowlist only at A5; the published gate vectors |

Do Examples 1 and 2 in order, in the same terminal: Example 2 uses the HEART that Example 1 started. You need
Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing here contacts the internet: the template's
`MONITOR` is off, and no AI model is used.
