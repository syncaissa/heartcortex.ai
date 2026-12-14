# S4-E33: SANNATA Shields 1 to 3

**Try it yourself:** watch 10,000 pump stations each work out their own step of one broadcast, count a cut
authority key's budget and a group's cap the way a Command Center does (and check your homework), then see a device
keep a wide cut only with a fresh log proof, and refuse approvals that don't match the action a person saw.

The examples use the repository's standard-library implementation of the switch's device-side checks,
[`heart_switch.py`](../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), and its test
vectors. Example 2 adds a small counting model of the Command Center's limits, written for this example.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-steps-and-buckets](ex1-steps-and-buckets/) | Run `steps.py`: compute each station's bucket for one broadcast, see about 1 % in step 1 and 10 % by step 2, judge the cut on a station inside and outside step 1, then try cut IDs offline to put one chosen station in step 1 | Broad cuts arrive in steps; no server picks the devices; the honest limit on chosen cut IDs |
| [ex2-three-counters](ex2-three-counters/) | Run `counters.py`: an old key that retries, a new key on probation, the root's limit on new keys, group caps rounded down and a burst of new devices; then `--homework` for 400 stations and three stolen keys | Shield 1: the key budget, every attempt charged, and the group cap |
| [ex3-proof-and-sign-what-you-see](ex3-proof-and-sign-what-you-see/) | Run `proof.py`: one signed wide cut with a fresh proof, a stale one and none, then 24 hours on the device's clock; run `approve.py`: the approver's fixed screen, its code, and a device refusing approvals that don't match | Shield 2: the Warden enforces the log. Shield 3: an approval signs exactly what the person saw |

The examples are independent: do them in any order. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing
here starts a server or contacts the internet, and no AI model is used.

Episode: S4-E33, *SANNATA Shields 1 to 3* (HEART-CORTEX training series). Source: Chapter 17 of the book.
