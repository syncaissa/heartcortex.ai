# Example 3: who sees what, on your own alert

**What it shows.** The second layer of the episode's picture is how the AI is *gated*, and one part of it is the
Valve: privacy is a property of the data. Every field has a level, and each caller sees only what its clearance
allows. Your HEART already does this. Anyone may read an alert's code, severity and status (`public`), but its
summary and your plain-words explanation are `internal`: only the owner sees them.

To have an owner, turn on the template's optional restart and shutdown module with `HEART_LIFECYCLE=1`. At its first
start the HEART makes an **owner key**, prints it once, and keeps only its SHA-256 in `heart-lifecycle.json`.

## Prerequisites

- Examples 1 and 2 done: `~/my-heart/heart.py` has your `check_main_function()`, and nothing is running on port 43278.
- The toy job is stopped (as Example 2 left it), so the HEART raises its alert at once.

## Steps

**1. Start the HEART with an owner.** In your my-heart folder. The HEART's messages go to `heart.log`, so you can
pick up the key from it:

```sh
cd ~/my-heart
export HEART_LIFECYCLE=1 HEART_PULSE_SEC=2
python3 heart.py 2> heart.log &
sleep 15
cat heart.log
```

```text
HEART: owner key (shown once, keep it safe): 0Dm0Zc89RD4M…
HEART escalate: Main function lost
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Your key is different. Keep it: it is shown only this once.

**2. Keep the key and the address in two variables.**

```sh
KEY=$(sed -n 's/.*keep it safe): //p' heart.log)
A=http://127.0.0.1:43278/heart/v1/arrhythmias
```

**3. Read the alert as anyone.**

```sh
curl -s $A | python3 -m json.tool
```

```text
{
    "items": [
        {
            …
            "type": "heart.arrhythmia",
            …
            "heartprivacy": "public",
            "data": {
                "id": "1834a734-ef4e-4b2c-a9aa-dfd35228a71d",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
                "detectedAt": "2026-12-14T19:00:38Z"
            }
        }
    ],
    "nextCursor": null
}
```

**4. Read the same alert as the owner.**

```sh
curl -s -H "Authorization: Bearer $KEY" $A | python3 -m json.tool
```

```text
{
    "items": [
        {
            …
            "type": "heart.arrhythmia",
            …
            "heartprivacy": "internal",
            "data": {
                "id": "1834a734-ef4e-4b2c-a9aa-dfd35228a71d",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
                "detectedAt": "2026-12-14T19:00:38Z",
                "summary": "Main function lost",
                "explanation": "job.txt was last updated 20 seconds ago: the job has stopped."
            }
        }
    ],
    "nextCursor": null
}
```

**5. Try a wrong key.**

```sh
curl -s -H "Authorization: Bearer not-the-key" $A
```

```text
{"items": [{"specversion": "1.0", … "heartprivacy": "public", "data": {"id": "1834a734-ef4e-4b2c-a9aa-dfd35228a71d", "code": "system.main-function-lost", "severity": "critical", "status": "escalated", "detectedAt": "2026-12-14T19:00:38Z"}}], "nextCursor": null}
```

> Recorded on a test port; with the default you see 43278 in the `listening` line. Your key, IDs, times and the
> number of seconds in the explanation differ.

## What to notice

- **Same alert, same `id`, two views.** The owner's copy adds `summary` and `explanation`, and its envelope says
  `heartprivacy: internal`. The public copy is labelled `public` and carries only public fields.
- **Your own words stay with the owner.** The explanation is what your `check_main_function()` returned. A product's
  explanation can name files, places or people, so the template never shows it to just anyone.
- **A wrong key is not an error, just no clearance**: the caller gets the public view, as anyone does.
- **The key is never stored.** `heart-lifecycle.json` keeps only its SHA-256, and the HEART compares hashes.
- **The Card changed too.** It now lists `"modules": ["lifecycle"]`; with the owner key it also shows the restart
  and shutdown operations. Those are for a later season.

## Stop and clean up

```sh
kill %1
unset HEART_LIFECYCLE HEART_PULSE_SEC
```

(`%1` is the HEART, the only job in this terminal: check with `jobs`.) Keep `~/my-heart` for later seasons.
`heart-lifecycle.json` and `heart-lifecycle.json.gen` hold the owner key's hash: keep them private. To make a new
owner key, stop the HEART, delete both files, and start it again with `HEART_LIFECYCLE=1`.
