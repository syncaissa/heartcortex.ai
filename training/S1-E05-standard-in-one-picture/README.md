# S1-E05: The Whole Standard in One Picture

**Try it yourself:** give your own program a HEART. You copy the Python template into a folder of your own, make it
yours, teach it what your program's main job is, and see who may read what when that job stops.

Season 1 ends here, and later seasons build on the same program: when an episode says "in your my-heart folder",
it means the folder you make in Example 1.

| Example | What you do | Layer of the one picture |
|---|---|---|
| [ex1-heart-in-five-minutes](ex1-heart-in-five-minutes/) | Copy the template with `start.sh`, change the four CHANGE lines, run it, and read its Card and Pulse on port 43278 | Says (Season 2) |
| [ex2-check-your-main-job](ex2-check-your-main-job/) | Write `check_main_function()` for a toy job, break the job, see the standard fault code `system.main-function-lost`, then fix it | Says (Season 2) |
| [ex3-who-sees-what](ex3-who-sees-what/) | Read the same alert as anyone and as the owner: the plain-words explanation goes only to the owner | Gated (Season 3) |

Do them in order: each one starts where the last one stopped. You need Python 3.8 or newer and `curl`, on Linux,
macOS or WSL. Nothing here contacts the internet: the template's `MONITOR` is off, and no AI model is used.
