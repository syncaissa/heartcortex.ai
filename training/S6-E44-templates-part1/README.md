# S6-E44: Templates: A First Device in an Afternoon, Part 1

**Try it yourself:** pick the HEART template for your language, change its four lines, and run it. Then run a
MicroPython device on your laptop through the bridge, and write the two-function port of the bare-metal C template.

The templates are in [`heart-templates/`](../../heart-templates/): the catalog of this release in
[`catalog.json`](../../heart-templates/catalog.json), each template in
[`templates/<name>/`](../../heart-templates/templates/), and the whole story in
[`heart-templates/README.md`](../../heart-templates/README.md).

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-pick-your-template](ex1-pick-your-template/) | List the sixteen templates with `pick.py`: family, status, and whether this machine can run them; copy one with your four values; run it and find its template ID in the file, the constant and the Card | Change four lines, write one function; the ID `heart/embeddedstandard/<name>/v1.YYMM`; an honest status column |
| [ex2-a-device-on-your-laptop](ex2-a-device-on-your-laptop/) | Run the MicroPython template under ordinary Python, piped into the bridge; read the HEART Line it sends; create and delete `fault.flag` | The device decides, the bridge serves; one alert per open problem; reports only |
| [ex3-your-own-c-port](ex3-your-own-c-port/) | Build the 38-line `heart_line.c` with a port of your own, whose check treats a reading of 0 or 1023 as an open or shorted sensor | A two-function port; the tick from the main loop, never from a safety interrupt |

Do them in order: Examples 2 and 3 use `pick.py` from Example 1. You need Python 3.8 or newer and `curl`, on Linux,
macOS or WSL; Example 3 also needs a C compiler (`cc`). Each example runs one program on port 43278 and stops it at
the end. Nothing here contacts the internet, and no AI model is used.

Everything goes in a new folder, `~/heart-try`: these examples don't change your `my-heart` folder.

Episode: S6-E44, *Templates: A First Device in an Afternoon, Part 1* (HEART-CORTEX training series). Source:
Chapter 22 of the book, and [`heart-templates/README.md`](../../heart-templates/README.md).
