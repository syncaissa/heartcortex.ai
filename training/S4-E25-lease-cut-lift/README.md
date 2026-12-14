# S4-E25: Lease, Cut and Lift

You'll look inside the kill switch. First you hand leases to the device's own judge and watch four attacks fail. Then
you see why a cut needs no clock and only its own Lift removes it. Last, on your own my-heart program, you restore
yesterday's backup to undo a cut, and get a new cut instead.

| Example | What you'll see |
|---|---|
| [ex1-four-attacks-on-a-lease](ex1-four-attacks-on-a-lease/) | A lease must repeat the device's fresh nonce and its cut epoch. Signed in advance, replayed, moved from another machine, signed just before a cut: all four are refused. The lease is counted to the ceiling at most, and it runs out by itself when renewals stop |
| [ex2-cut-rules](ex2-cut-rules/) | On a device whose clock was never set, cuts dated a year ahead or back apply at once. A fresh lease doesn't remove them, a Lift removes only the cut it names, the lease key can't sign a cut, and another signer's cut ID can't make a real cut look like a repeat |
| [ex3-backup-cant-undo-a-cut](ex3-backup-cant-undo-a-cut/) | A fresh my-heart with its brain switch turned on keeps your cut through a restart. Restoring yesterday's state file makes it record a new cut of its own, `state-rollback`, which your owner key alone can't lift |

Examples 1 and 2 need only Python 3. They run the repository's own device-side kill switch judge,
[`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`](../../specification_heartcortex/Version1/tools/killswitch/),
the second implementation of the kill switch checks, from which the standard's test vectors are generated.

Example 3 also needs `curl`. It starts from a **fresh my-heart**, the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`, in its own folder
`~/my-heart-e25`. The template has a brain switch, off by default; environment variables turn it on, under S1-E02's
small local Command Center
([`../S1-E02-stopping-an-ai-today/ex1-lease-and-cut/`](../S1-E02-stopping-an-ai-today/ex1-lease-and-cut/)).

Everything runs on your own machine: nothing is sent anywhere else, and no AI model is used.
