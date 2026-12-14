# S2-E11: Three Feature Sets and Modules

**Try it yourself:** ask your own HEART how much of the standard it offers. You read the two Card fields that say
so, knock on the doors it does not have and see the difference between 501 and 404, and then turn on one module and
watch the three Action operations appear with it.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-two-fields-in-the-card](ex1-two-fields-in-the-card/) | Copy the template, run it, and read `featureSet` and `modules` from its public Card | Small core, named extras |
| [ex2-501-or-404](ex2-501-or-404/) | Ask a Basic HEART for Connected, Full and module paths, and for a misspelled one | Above the set: 501; no such thing: 404 |
| [ex3-actions-follow-the-actions](ex3-actions-follow-the-actions/) | Turn on the `lifecycle` module, restart through the API, and list, read and decide on the Action it made | The Action operations follow the Actions |

Do them in order: Example 1 makes the fresh HEART that the other two use. You need Python 3.8 or newer and `curl`, on
Linux, macOS or WSL. Nothing here contacts the internet: the template's `MONITOR` is off, and no AI model is used.
