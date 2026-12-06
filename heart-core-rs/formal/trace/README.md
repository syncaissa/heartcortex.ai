# Trace check for the kill switch

`check_trace.py` checks a trace of what a device did against the kill-switch rules.
These are the rules `../KillSwitch.tla`, `../LiftThreshold.tla` and `../DeviceCap.tla` check: HEART API Standard 1.0, Section 7.4 rules 3 and 8 to 15, with the who-lifts table of rule 13 and its two parties and cooling-off (rule 13.1), the cap on cuts from others (rule 11.1) and one unlogged wide cut per system (rule 11) (also HEART Command Center 1.0, Section 4.4).

The TLA+ models check the protocol. This script checks that the code follows the protocol.
A Rust test (or any other test) writes down each event as it happens. The script replays the events through a small copy of the rules.
It reports every step where the device did something the rules forbid.

It needs Python 3 and nothing else.

```sh
python3 check_trace.py pass.json      # ok, exit 0
python3 check_trace.py fail.json      # 5 violations, exit 1
python3 check_trace.py fail.json --strict
```

Exit code 0 means the trace keeps every rule. 1 means at least one violation. 2 means the trace is malformed.
With `--strict`, a step the rules allow but the device refused is also a violation (for example, a rightful Lift the device ignored).

## What it checks

- The brain is on only while a lease is valid and no cut is in force. It must go off within `reactMs` (default 300 ms).
- A lease is accepted only if it is signed by the pinned lease key, echoes the current nonce, names the current cut epoch, and is no longer than the cap.
- A lease never removes a cut. A cut also ends the running lease: after a Lift, a new lease is needed.
- A new cut from a key entitled to it is always applied. Cut IDs are per signer: an ID the same signer used before is ignored, and an ID in force from another signer is refused (accepting it is a violation). A cut accepted from a key not entitled to its row is a violation.
- A Lift is accepted only with the parties its row of the table names, and only after the wait the device itself counts. The script derives the approvals itself, from the keys whose signatures verified on the Lift and the keys the scenario pinned. It never reads an `approvals` field; a trace that has one is malformed.
- **Two parties and the hour** (rule 13.1). Every row names two parties (the Command Center's lift key and the owner; for an authority's `device:` or `owner:` wide cut, that authority's key and the owner's part), or the root path, which may lift a wide cut whatever its confirmers. A complete Lift on such a row is held: the device writes a `hold` event when it answers `202` with `coolingSec`, and the Lift may act only once it has been held for `holdMs` (1 hour) on the saved monotonic clock, restarts included. A Lift that acts with no hold, or before the hour, is a violation, as is a hold of a Lift that is not complete. The exceptions act at once with one party: the owner's own cut by the owner, the root's own cut and the root path (whose wait is counted in the public log, `../Lift.tla`), a drill by the lift key with its salt, and the system's `moving` and `offline-ended` cuts. A provisional wide cut is lifted by no message: it lapses.
- **The cap on cuts from others** (rule 11.1). Cuts from every signer but the owner, the root and the system count once each, from when the device applies them, whatever becomes of them: at most 4 in 24 hours, 10 in 30 days and 40 in 365 days on the saved monotonic clock (`deviceCap` may lower them). A cut beyond is refused and is not recorded as seen; accepting it is a violation, and so is refusing a cut within every limit. A drill ended by its salt comes off the count, once a day.
- **One unlogged wide cut per system in 30 days, whoever signs** (rule 11): a second `prov` cut within 30 days is refused.
- Only a provisional wide cut, a Command Center cut (`cc`, `trip`, `drill`) and, without a root, a Command Center wide cut (`ccwide`) lapse, and only after their time. From one signer the device obeys one such cut in 30 days (rule 10.5): a second one within 30 days is refused (accepting it is a violation). The owner's cuts and the system's own stay until lifted.
- The cut set and the epoch survive a restart. The lease and the nonce do not.
- Monotonic time does not go back, except at a restart.

## The trace format

```json
{
  "device": {"rooted": true, "physical": false, "capMs": 300000, "reactMs": 300,
             "pins": {"lease": ["<key>"], "cut": ["<key>"], "lift": ["<key>"], "owner": ["<key>"],
                      "authority": ["<key>"], "root": ["<key>"]},
             "waitsMs": {"trip": 3600000, "ccwide": 86400000},
             "lapseMs": {"prov": 86400000, "drill": 60000}, "holdMs": 3600000,
             "deviceCap": {"day": 4, "month": 10, "year": 40}},
  "events": [
    {"t": 0,   "ev": "nonce", "nonce": "n1"},
    {"t": 50,  "ev": "lease", "nonce": "n1", "epoch": 0, "lenMs": 300000, "key": "<lease key>", "accepted": true},
    {"t": 51,  "ev": "brain", "on": true},
    {"t": 900, "ev": "cut",   "id": "c1", "kind": "cc", "key": "<cut key>", "accepted": true},
    {"t": 901, "ev": "brain", "on": false}
  ]
}
```

`pins` holds the keys the scenario pinned, per job (base64url Ed25519 public keys).

`t` is the device's monotonic clock in milliseconds since this boot. It starts again after a `restart` event; the `restart` event's own `t` is the uptime at which the device went down, so the time before the restart counts towards a cut's wait or lapse.

| Event | Fields | Meaning |
|---|---|---|
| `nonce` | `nonce` | The device asked for a renewal with this nonce |
| `lease` | `nonce`, `epoch`, `lenMs`, `key`, `accepted` | A lease arrived, signed by `key`; did the device accept it? |
| `cut` | `id`, `kind`, `key`, `accepted`, `scope`? | A cut arrived, signed by `key` (`""` for the system's own cuts). `kind` is a row of the table: `owner`, `self`, `rollback` (the system's own cut after a rollback or with its memory full), `moving` (its own `offline-ended` or `moving` cut), `cc`, `trip`, `ccwide`, `wide`, `prov`, `drill`. `scope`, optional: a `wide` cut whose scope starts with `device:` or `owner:` may also be taken back by its authority with the owner's part |
| `hold` | `id`, `key`, `ownerKey`, `restoreKey`, `holders`, `salt` | The device holds a complete Lift for its cooling-off: it answered `202` with `coolingSec`. Its keys, as for `lift` |
| `lift` | `id`, `key`, `ownerKey`, `restoreKey`, `holders`, `salt`, `accepted` | A Lift arrived, or a held Lift acted (`accepted`: the cut left on it). `key`: the key whose signature on it verified; `ownerKey`: the key whose `ownerSignature` verified; `restoreKey`: the key whose signature on its restore verified; `holders`: how many key holders the signed Lift names; `salt`: it carries a drill salt that hashes to the cut's `mark`. The script derives the approvals: `Owner` (a pinned owner key, or the owner key that made the cut), `CC` (the pinned lift key), `KH` (the lift key and 3 key holders), `Root` (the pinned root signed the restore), `Auth` (the pinned authority key that made the cut), `Salt` (the lift key with the drill's salt) |
| `lapse` | `id` | A provisional wide cut, a Command Center cut or drill, or (without a root) a Command Center wide cut, ended by itself |
| `restart` | | The device and the Warden restarted |
| `brain` | `on` | The Core's brain state went on or off (`leased` or not) |
| `state` | `cuts`, `epoch` | Optional: what the device says it holds, compared with the rules |

## The examples

- `pass.json`: a lease, a Command Center cut that survives a restart, a stale lease refused, a replayed cut ignored, the lift key alone refused, the rightful Lift held for its hour across a restart, a provisional wide cut that lapses after 24 h, a second unlogged wide cut refused, four cuts from others in a day and a fifth refused, the owner's own cut and its Lift at once.
- `fail.json`: a device that breaks the rules. A lease that was in flight is accepted after the owner's cut (the epoch rule). A Lift signed only by the Command Center's lift key removes the owner's cut (the who-lifts table). The brain comes back on a stale lease. A replayed nonce gives a second lease. A lease from a key that is not pinned is accepted.

`run.sh` also breaks `pass.json` in four ways, one rule each, and checks that every one is caught: the held Lift acting half an hour early, the Lift acting with no hold, a fifth cut from others in a day accepted, and a second unlogged wide cut accepted. It breaks the Rust traces too: a Lift by the lift key alone, an `approvals` field written in, a second cut within 30 days without a root, and the Command Center's held Lift acting at once. `run.sh --local` runs only the checks that need no Rust build.

## Limits

- `brain` is the Core's state, not the Warden's power output. The traces record what the Core decided; that the Warden holds the AI's power to the same rules is shown by the end-to-end tests (`conformance/warden.py` and `conformance/killswitch.py`) and `tests/warden.rs`, not by this script.

- The script checks what the trace says the device did, not what it really did. The keys in the trace are found by the test, which checks each signature on the real message against every key the scenario knows (`tests/trace.rs`); the script compares them with the pins.
- The script does not verify signatures or log proofs itself. A `restoreKey` that is the pinned root means the root signed the restore; that its log proof holds is checked by the device, and `../Lift.tla` shows what that proof must hold.
- The waits are in the trace header, so tests can make them short.
- It does not check the deny-list (`revoke-model`, `revoke-use`), the limits per signer on lasting wide cuts (rule 11), confirmations, the steps of broad cuts (rule 9.8; `../Rollout.tla`), the limit of 16 held Lifts, or `card.brain.restoreNeedsOwner`.
