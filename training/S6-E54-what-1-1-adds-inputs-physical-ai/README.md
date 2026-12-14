# S6-E54: What 1.1 Adds, Part 2: Attacks on the Senses, and Physical AI

**Try it yourself:** apply the confirmed-basis rule of HEART AI Inputs 1.1 to the book's delivery robot, watch a
satellite spoofer make two inputs doubtful and see the doubt settle only after ten quiet seconds, then look up the
Physical AI numbers and the built-or-specified status in the repository's own files.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-is-the-basis-confirmed](ex1-is-the-basis-confirmed/) | Run `basis.py` on the delivery robot's input declarations: one camera, one satellite fix, the fix with wheel odometry, both in doubt, a wired greenhouse thermometer, and a Card that declares a camera "not exposed" | *Every input declared*; *weak evidence asks a person, attack or not* |
| [ex2-doubt-settles-slowly](ex2-doubt-settles-slowly/) | Run `doubt.py`: a spoofer shifts the satellite position by 200 m, both inputs become doubtful, the level drops to 3 and the "continue route" Playbook asks a person; then try a spoofer that flickers | *Doubt is a signal*; ok again only after 10 s without a break |
| [ex3-look-up-the-physical-ai-rules](ex3-look-up-the-physical-ai-rules/) | Run `lookup.py` on the `manipulator` profile, the example motion chunk, the rule register and single rules | *Chunks are short commitments*; the proposed 1000 ms / 100 ms; *built or specified* |

All three only read files from the repository: no port is used, nothing runs in the background, and nothing contacts
the internet or an AI model. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing to install.

These examples don't change your `my-heart` folder. The reference HEART Core and the Python template don't implement
HEART AI Inputs 1.1 or HEART Physical AI 1.1 yet (the episode's "Status: specified"), so Examples 1 and 2 are small
teaching scripts that apply the rules exactly as the documents write them, and Example 3 reads what the repository
itself records.

Episode: S6-E54, *What 1.1 Adds, Part 2: Attacks on the Senses, and Physical AI* (HEART-CORTEX training series).
Source: Chapter 27 of the book, and the standard's
[`HEART-AI-Inputs-1.1.md`](../../specification_heartcortex/Version1/HEART-AI-Inputs-1.1.md) and
[`HEART-Physical-AI-1.1.md`](../../specification_heartcortex/Version1/HEART-Physical-AI-1.1.md).
