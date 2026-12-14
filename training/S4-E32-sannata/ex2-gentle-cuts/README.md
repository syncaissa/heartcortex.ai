# Example 2: every broad or wide cut is gentle

**What it shows.** The first of the episode's three rules. Every broad cut (any scope wider than one device or one
owner), every broadcast and every cut by a cut authority, **the owner's own fleet cuts included**, is only a
brain-off, a revoke-model or a revoke-use, carried out `soft` or `controlled` (API Standard 7.4 rule 11; HEART
Kill Switch 1.0, KSR-39):

- a `hard` cut (power off at once) from any of them is carried out as `controlled`, so the machine first reaches
  its minimal risk condition;
- an `autonomy-stop` (stop all autonomy, not just the AI) is accepted only from the device's own Command Center and
  its owner, and only for that one device.

A pump station in fleet `row-2` has pinned its owner's cut key and one cut authority, a regulator, with the scope
`all`. [`gentle.py`](gentle.py) signs each cut and hands it to a fresh copy of the pump's device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), which decides
what it is carried out as. Then you find the same rule in your own program.

Episode: [S4-E32, SANNATA: When the Switch Itself Is the Weapon](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `gentle.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.
- For step 2, a **fresh** my-heart, from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/).

## Steps

**1. Ask for hard cuts and for an autonomy-stop.** From this folder (`training/S4-E32-sannata/ex2-gentle-cuts`):

```sh
python3 gentle.py
```

```text
A brain-off that asks for a HARD cut (power off at once)
owner     device:pump-7  applied as hard
owner     fleet:row-2    applied as controlled
regulator device:pump-7  applied as controlled
regulator fleet:row-2    staged: bucket 9114, not in step 1
An autonomy-stop (all autonomy, not just the AI)
owner     device:pump-7  accepted (outcome autonomy-stop)
owner     fleet:row-2    REFUSED 403: autonomy-stop not for this system only
regulator device:pump-7  REFUSED 403: autonomy-stop from this signer
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same.

**2. The same rule in your own program.** Make a fresh my-heart (skip the first line if you just made one in
Example 3), and find where its HEART judges a cut:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
grep -n -o 'broad = not s\["scope"\].*\|"cut": "controlled" if broad[^,]*\|"autonomy-stop is for this one system"' ~/my-heart/heart.py
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
1593:"autonomy-stop is for this one system"
1632:broad = not s["scope"].startswith(("device:", "owner:"))
1634:"cut": "controlled" if broad and s.get("cut") == "hard" else s.get("cut"
```

> (Your own home folder is printed where this shows `~`.)

## What to notice

- **Only one cut stays hard: the owner's, for this one pump.** The owner's cut of `device:pump-7` is the one cut
  that is not broad and not by a cut authority, so it is carried out as asked.
- **The owner's own fleet cut is gentle too.** `fleet:row-2` is a broad scope, so even the owner's hard cut there
  becomes `controlled`. A wide mistake, or a stolen owner key, can't power off a whole fleet at once.
- **Every cut authority's cut is gentle, whatever its scope.** The regulator's cut of this one pump asked for hard
  and is carried out as `controlled`.
- **Only the owner and the Command Center stop all autonomy, one device at a time.** The owner's autonomy-stop for
  `fleet:row-2` is refused, and the regulator's is refused even for one pump.
- **Broad cuts also arrive in steps.** The regulator's fleet cut is `staged`: a broad cut from anyone but the owner
  reaches devices 1 %, then 10 %, then all, by a bucket each device computes from the signer's key, the cut's ID and
  its own ID. With no public log (no root is pinned here) only the first 1 % exists, and this pump's bucket, 9114,
  is not in it. The next episode covers these steps.
- **Your program does the same.** Your HEART pins no cut authority, but its owner cut key can sign broad cuts, and
  line 1634 carries a broad hard cut out as `controlled`; line 1593 refuses an autonomy-stop for any scope but its
  own device.

## Clean up

`gentle.py` starts nothing and writes no files. **Keep `~/my-heart`** for later episodes: step 2 only read it.
