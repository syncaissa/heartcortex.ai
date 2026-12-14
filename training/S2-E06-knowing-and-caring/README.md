# S2-E06: The HEART: A Small Part That Knows and Cares

**Try it yourself:** watch your own program's HEART know, then care; see that it lives beside the product as a
sidecar, so each can crash without taking the other down; and look inside the Core's Knowledge, where plain words
are turned into one standard operation.

Every example starts from a **fresh my-heart**: the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`. If you already have
`~/my-heart` and want to keep it, use another folder name (for example `~/my-heart-e06`) wherever `~/my-heart` appears.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-know-then-care](ex1-know-then-care/) | Ask your HEART for its four messages, break its main job with `fault.flag`, then fix it | First it knows, then it cares; "did it help?"; the body words are on the wire |
| [ex2-it-dies-alone](ex2-it-dies-alone/) | Run a toy product and its HEART as two processes, crash each in turn | Why a sidecar: if the HEART dies, it dies alone; a product crash doesn't silence the reporter |
| [ex3-ask-in-plain-words](ex3-ask-in-plain-words/) | Turn "Is it working?" into one standard operation with the API Index, then call it | Inside a HEART: the Resolver and the API Index in the Core's Knowledge |

You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing here contacts the internet: the template's
`MONITOR` is off, and no AI model is used.
