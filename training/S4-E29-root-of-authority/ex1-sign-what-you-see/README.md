# Example 1: sign what you see

**What it shows.** In [S4-E29](../README.md), talking a person into a lift is the AI's easiest way back. HEART can't
make people careful, but it makes every approval specific. The usual passkey login signs a random challenge, and the
server says what it was for, so a compromised server could show you one action and apply your signature to another.
For a lift, a restore, an extension, a lease policy, a wide cut asked by another, or a key holder change, the
challenge is instead the **digest of the exact action**: SHA-256 of `"HEART-v1/approval"`, a zero byte, and the
RFC 8785 JSON of the canonical action `{type, subject, scope, devices, kind, wait, policy?, request, proposer}`
(HEART Command Center 1.0, HC 11.6.4(5)). Your own Heart app shows that action from a fixed template, with the
first 8 characters of its digest. The Command Center's page shows the same 8, and the two must match.

[`approval.py`](approval.py) does all of it with the repository's own code, the second implementation of the
kill switch checks ([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py))
and its test vectors ([`vectors.json`](../../../specification_heartcortex/Version1/tools/killswitch/vectors.json)).
The action is a Lift of one cut on your my-heart's system, `org.example.my-heart`.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). Nothing is started and no port is used.

## Steps

**1. Run it.** From this folder:

```sh
python3 approval.py
```

```text
1. What your Heart app shows, from the fixed template:
   HEART-CORTEX approval
   Approve: lift
   Subject: 0e290000-0000-4000-8000-000000000029
   Scope: device:org.example.my-heart
   Devices: every device in device:org.example.my-heart
   Kind: brain-off
   Wait before it acts: 3600 s
   Request: 0e290000-0000-4000-8000-000000000001
   Proposed by: 583ab7ff9eb8c06a4406d65b808b325fcf386aa7ffa08c39951b65fc26545fdc
   Code: 44fee30b
   challenge = the action's digest: 44fee30b85809d768d7c1e4becdc4219…

2. Change one thing, and the code changes:
   the action you saw         Code: 44fee30b
   the same Lift, scope all   Code: ea20e939
   the same Lift, no wait     Code: 5a307c70
   yours, members reordered   Code: 44fee30b   (RFC 8785: the same JSON, the same code)

3. Requester text can't reach the screen:
   a subject with a line break: refused (action.subject: bad format)

4. The device checks the approvals itself (the repository's test vectors):
   safety lift: the owner's approval and an operator's approval: held 1 hour
      -> accepted, 202: held 60 minutes
   safety lift refused: an approval whose challenge is a random value, not the action's digest
      -> refused, 403: approval: the challenge is not the digest of this action
   safety lift refused: approvals of another cut's action
      -> refused, 403: approvals: the action is not this Lift
```

Everything is fixed, so your output is the same.

**2. Change the action yourself.** Open `approval.py`, change one value in `SHOWN` (say `"wait": 3600` to
`"wait": 60`), and run it again. The display shows the new wait, and the code is different.

**3. Look at the template and the schema.** The screen's text is a published file beside the action's schema:

```sh
cat ../../../specification_heartcortex/Version1/schemas/1.1/approval-action.txt
```

```text
HEART-CORTEX approval
Approve: {type}
Subject: {subject}
Scope: {scope}
Devices: {devices}
Kind: {kind}
Wait before it acts: {wait} s
Policy: {policy}
Request: {request}
Proposed by: {proposer}
Code: {code}
```

```sh
grep -o 'Every string member[^"]*' ../../../specification_heartcortex/Version1/schemas/1.1/approval-action.schema.json
```

```text
Every string member has a fixed pattern, so no text from a requester or a model can reach the screen.
```

## What to notice

- **The challenge is the action.** A signature over this digest is valid for exactly one action, whoever relays it.
  A server that wants scope `all`, or no wait, needs another digest, and your app would show another code.
- **Eight characters to compare.** Your app and the Command Center's page each show the first 8 characters of
  the digest (`44fee30b` here). If they differ, don't approve.
- **The same action always gives the same code.** RFC 8785 fixes the JSON bytes, so reordering the members changes
  nothing. Two different programs (an app and a Warden) compute the same digest.
- **No requester text on the screen.** Every string member has a fixed pattern, so a "subject" that tries to carry a line
  of persuasion is refused before anything is shown. The screen is filled from the log, never from what the
  requester or a model wrote.
- **The device checks the approvals itself.** In step 4 the judge accepts real passkey approvals (and holds the
  Lift for its hour), and refuses an approval with a random challenge or one made for another cut's action, with
  403.

## Clean up

Nothing to clean up: the script writes no files. If you edited `approval.py` in step 2, `git checkout approval.py`
puts it back.
