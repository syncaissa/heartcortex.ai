# S6-E51: HEART Hub: Watching Any Device From Anywhere

**Try it yourself:** run your own HEART Hub on your own machine, let your own program's HEART report out to it, and
register it with its claim code. Then play the stranger who doesn't hold the device, and the small sensor that sends
light reports and goes to sleep.

The Hub is the HEART Hub profile, [`specification_heartcortex/Version1/HEART-Monitor-1.0.md`](../../specification_heartcortex/Version1/HEART-Monitor-1.0.md).
Your own Hub is [`ownMonitorServer/server.mjs`](../../ownMonitorServer/), which runs the same site code as
heartcortex.ai, [`heart-monitor/worker/worker.js`](../../heart-monitor/), on Node, with its data in one file.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-report-out-to-your-own-hub](ex1-report-out-to-your-own-hub/) | Start your own Hub (Way A), sign in with the code it prints, start your `my-heart` with `HEART_MONITOR_URL`, find only the hash of its claim code in the Hub's data, register it, and see its private page | The device reports outward; only hashes in the hello; nothing shown until registered; private until shared |
| [ex2-the-claim-code-is-the-proof](ex2-the-claim-code-is-the-proof/) | A spare device says hello; five wrong claim codes lock it, and then the right one is refused too; a second account types your device's real claim code and gets the same answer as a wrong code | Five tries an hour; nothing given away; one owner |
| [ex3-light-report-and-sleep](ex3-light-report-and-sleep/) | Send light reports with `curl`: an alert opens, a report too soon gets `429`, an unknown field is refused, an empty list resolves the alert, and `sleepSec: 3600` shows "asleep" with a 6-minute grace | The alert list is the whole truth; silence judged by arrival time; asleep, then a grace |

Do them in order, in one terminal: Example 1 starts the Hub, and Examples 2 and 3 use it. Example 3 needs only
Example 1. You need Python 3.8 or newer, `curl` and Node 20 or newer, on Linux, macOS or WSL. Nothing is installed.

Everything runs on loopback (`127.0.0.1`), on ports 8787 (the Hub) and 43278 (your HEART), and nothing contacts the
internet: the Hub prints its sign-in emails on its own console. Nothing is registered on heartcortex.ai. The Hub's
data goes in a new folder, `~/my-hub`, which the cleanup deletes. Your `my-heart` gets one new file,
`heart-monitor.json`, which the cleanup also deletes. No AI model is used.

The changes going back (an owner's approval, signed by the site and checked by the device) are not repeated here: you
can send good, forged, old and repeated approvals to your own HEART in
[S6-E47 Example 3](../S6-E47-case-studies-part2/ex3-the-owner-decides/).

Episode: S6-E51, *HEART Hub: Watching Any Device From Anywhere* (HEART-CORTEX training series). Source: Chapter 25
of the book, "HEART Hub: Watching Any Device From Anywhere".
