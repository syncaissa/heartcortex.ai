# S3-E17: The Valve: Privacy as Structure

**Try it yourself:** see a private field removed rather than nulled, watch every field of a Pulse get its level in
four fixed steps, run your own HEART's Pulse through a reference Valve, and play the maker whose alert the privacy
lint refuses.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-removed-not-null](ex1-removed-not-null/) | Read the dog collar's properties as anyone and as the owner: `distance_from_home_m` is simply not there for anyone; see what a null-blanking filter would leak, and a private stream refused with `403 insufficient-clearance` | Rule two: removed, not null; rule five: `shares` |
| [ex2-pulse-through-the-valve](ex2-pulse-through-the-valve/) | With `valve.py`, see each field's level and the step that gave it (schema, inheritance, Card, fail closed), compute the public Pulse and match the standard's own, then add a field to your my-heart's Pulse and watch it fail closed | Four steps; the Valve as a filter |
| [ex3-the-lint-refuses](ex3-the-lint-refuses/) | Lint the standard's schemas, make an alert's `cause` required as a maker would, see the lint refuse it and the public view turn invalid, then try the tempting fix | Redaction Validity and the lint |

Do Example 2 before Example 3: Example 3 uses its `valve.py`. You need Python 3.8 or newer, and `curl` for Examples 1
and 2, on Linux, macOS or WSL. The helpers use only the standard library. Everything runs on `127.0.0.1` or on files
in this repository: nothing leaves your machine, and no AI model is used.
