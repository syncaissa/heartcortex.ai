# S3-E19: HEART Core: Understanding an API Without a Model

**Try it yourself:** do the Recall tier's arithmetic for the episode's four requests, check the API Index's
numbers and entries with your own commands, and build a System Map for your own program's HEART from its Card.

Example 3 starts from a **fresh my-heart**: the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`. If you already have
`~/my-heart` and want to keep it, use another folder name (for example `~/my-heart-e19`) wherever `~/my-heart`
appears. Examples 1 and 2 only read the repository.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-recall-by-hand](ex1-recall-by-hand/) | Score "Reboot the controller", "How full is the tank?", a tie and a miss, step by step, with `recall.py` | The Recall tier: stems, the overlap score, threshold 0.25 and margin 0.02 |
| [ex2-inside-the-api-index](ex2-inside-the-api-index/) | Count and measure the API Index, read the stop's entry, follow phrases, find the one operation never served | The API Index: generated from the OpenAPI file, 204 operations, under 10 kB compressed |
| [ex3-your-system-map](ex3-your-system-map/) | Build a map from your HEART's Card, add the lifecycle module and a custom definition, and watch what is understood change | The System Map: what *this* system can do |

You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing here contacts the internet: the template's
`MONITOR` is off, and no AI model is used.
