# HEART Full starter for ESP32

**Template:** `heart/embeddedstandard/esp32-full/v1.2611.6` · **Licence:** Apache-2.0 (`SPDX-License-Identifier: Apache-2.0`)

This template turns an ESP32 into a small HEART server for its own product. It does four things:

| | What it does | How it stays safe |
|---|---|---|
| **F1** | Serves the HEART API over **HTTPS** on port 43278, and announces itself on the local network as `_heart._tcp` | TLS only. The announcement repeats only what the public Card shows. |
| **F2** | Knows **every signal** in the product, from the signal table `signals.json`: its unit, range and privacy | A signal not in the table is invisible. Public signals for anyone; internal and private ones only with the owner key; `never-share` ones never leave the chip. |
| **F3** | Asks a **cloud AI model** to explain an alert, through a **Reasoning Gateway**, or with the brain module through a **Command Center** under a brain lease (5b) | No model API keys on the chip. Private signals are never sent. Every request leaves a receipt with a salted commitment. A daily budget. With the brain module, an answer is used only if its signature checks out. The model's words are shown to people as a suggestion and never acted on. |
| **F4** | Takes **commands** from people: change a signal, Stop, Resume | Needs the owner key. Anything **physical**, and resuming after Stop, waits for a press of the **button on the device itself**. A key alone, or an AI that holds it, can never approve. |

It also **restarts and sleeps** on request (module `lifecycle`, API Standard 13.2 rule 3), with the owner key:

| Request | What happens |
|---|---|
| `POST /heart/v1/lifecycle/restart` | Once `heart_port_lifecycle_ready()` says the product is ready, `esp_restart()`. If it is not ready by `timeoutSec` (default 60), the restart fails and is never forced |
| `... restart` with `{"mode": "force"}` | Destructive: waits for a press of the button, like a physical change |
| `POST /heart/v1/lifecycle/sleep` with `{"durationSec": 600}` or `{"wakeAt": "..."}` | Deep sleep (`esp_deep_sleep_start()`), woken by the timer or the button (`wakeSources: ["timer", "button"]`). It cannot answer while asleep: the Action's `nextReachableAt` says when it will |

The last restart or sleep is kept in RTC memory, so afterwards `GET /heart/v1/actions/{id}` says it `succeeded`, and a Stop still holds after a restart. Change `heart_port_lifecycle_ready()` in `port_esp32.c` to save the product's work first. On the ESP32-C3 and C6, the button must be on a pin that can wake the chip from deep sleep (GPIO 0 to 5 on the C3).

It works **offline**: noticing problems and raising alerts need no network (Autonomy Level A1). A1 is also as far as its control goes: the mode is always `observe`, so nothing acts on its own. Stop works all the same, and a change a person confirms with the button is that person's own action, whatever the mode.

## Status: what is tested, and what is not

| Part | Status |
|---|---|
| `main/heart_core.c` (all four functions) | **Tested on Linux** through `host/port_linux.c`: the HEART Basic contract, schema checks on every reply, the HEART-Rating (8.9 Good, provisional), and the tests of F2–F4, lifecycle and the brain switch (Lease, Cut, Lift) in `tools/test_full_starter.py` (with `--asan`, under AddressSanitizer), and the standard's kill-switch vectors (`tools/run_vectors_esp32.py`). Also run against the real Command Center of `heart-monitor/` by `tools/test_brain.py`. |
| `main/port_esp32.c` and the ESP-IDF build files | **Never built with ESP-IDF, and never run on a chip.** The only check is a syntax check: `gcc -fsyntax-only -std=c99 -Wall -Wextra -Werror -Ihost/esp_stubs -Imain main/port_esp32.c`, against small stub headers in `host/esp_stubs/` that declare the ESP-IDF 5.2 functions as this port uses them (part of `tools/test_full_starter.py`). It catches typos, wrong argument counts and C mistakes; it cannot tell whether the stubs match the real ESP-IDF. Please report what you find. |

## Files

| File | What it is | Change it? |
|---|---|---|
| `signals.json` | The product's signals. Make it with `heart_signals.py` (below). | **Yes** |
| `main/heart_signals.h` | The sealed table as C, generated from `signals.json` | Regenerate, never edit |
| `main/port_esp32.c` | Wi-Fi, HTTPS, mDNS, ADC and GPIO, the button, the LED, the gateway | **Yes**: lines marked CHANGE |
| `main/heart_core.c`, `heart_core.h` | Everything HEART does: portable C99, no heap | No |
| `main/Kconfig.projbuild` | Settings shown in `idf.py menuconfig` | Through menuconfig |
| `host/port_linux.c` | The same core on a computer, with simulated parts, for trying and testing | No |

## 1. Describe your product's signals

```sh
python3 heart_signals.py draft --system com.yourco.product --header firmware_signals.h > signals.json
python3 heart_signals.py check signals.json         # decide every open question
python3 heart_signals.py seal signals.json --by "Your Name"
python3 heart_signals.py export signals.json --out main/heart_signals.h
```

`heart_signals.py` is in the templates' `tools/` folder. The HEART refuses to start with a table that is not reviewed, that makes a safety signal writable, or that names an alert code that is not a fault code.

A signal with an `outside-range` alert raises the `code` and `severity` its table names, such as `power.battery-low` and `error`. Without them it raises `sensors.out-of-range` as a `warning`. `heart_signals.py` checks each code against the fault-code pattern of Part 3, Section 5.

Each signal's `source` tells the port where to read it:

| In `signals.json` | In the C table | Read by |
|---|---|---|
| `{"protocol": "on-chip", "channel": 3}`, a number | `adc:3` | ADC1 channel 3, then `scale` and `offset` |
| `{"protocol": "on-chip", "channel": 4}`, a boolean | `gpio:4` | GPIO 4 |
| `{"protocol": "on-chip", "symbol": "fan_rpm"}` | `sym:fan_rpm` | The firmware variable listed in `SYMBOLS[]` in `port_esp32.c` |
| Modbus or CAN | `modbus:...`, `can:...` | Not built in: add `esp-modbus` or the TWAI driver to `heart_port_read()` |

## 2. Your own certificate

Every device needs its own TLS key. Templates never include a private key. For development:

```sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 825 \
  -keyout main/certs/prvtkey.pem -out main/certs/servercert.pem -subj "/CN=heart-device.local"
```

For products, write each device's own certificate and key to NVS (namespace `heart`, blobs `cert` and `key`) on the production line. The port uses them instead of the development files.

## 3. Build and flash

```sh
idf.py set-target esp32          # or esp32s3, esp32c3, esp32c6
idf.py menuconfig                # HEART: Wi-Fi, gateway URL, button and LED pins
idf.py build flash monitor
```

At first start, the console shows the **owner key** once. Write it down: the device keeps only its SHA-256 (the Basic credential profile, API Standard 8.2). To make a new one, hold the button while powering on, for 10 seconds; the old key stops working at once.

The Wi-Fi password and gateway token in menuconfig are for development. Products should get them through provisioning, never in a shared `sdkconfig`.

## 4. Use it

```sh
KEY=...   # the owner key
curl -k https://heart-ab12cd.local:43278/.well-known/heart-card.json
curl -k https://heart-ab12cd.local:43278/heart/v1/properties                       # public signals
curl -k -H "Authorization: Bearer $KEY" https://heart-ab12cd.local:43278/heart/v1/properties
curl -k -H "Authorization: Bearer $KEY" -X PUT -d '{"value": 60}' \
  https://heart-ab12cd.local:43278/heart/v1/properties/org.example.fan-controller.fan_speed_target
# 202: waiting. The LED blinks and the console shows a 6-character code. Check it, then press the button.
curl -k -H "Authorization: Bearer $KEY" -X POST https://heart-ab12cd.local:43278/heart/v1/tending/stop
```

(`-k` skips the certificate check: only for a development certificate you made yourself.)

| Request | Who | What happens |
|---|---|---|
| `GET /.well-known/heart-card.json`, `/heart/v1/pulse`, `/heart/v1/arrhythmias` | Anyone | Public parts only. The owner also sees summaries and AI explanations. |
| `GET /heart/v1/properties[/{name}]` | Anyone: public signals. Owner: also internal and private. | A signal you may not see is "not found". |
| `PUT /heart/v1/properties/{name}` `{"value": ...}` | Owner | Checked against the type and range. Non-physical: done at once. Physical: an Action waits for the button. A read-only or safety signal answers `409 conflict`. |
| `GET /heart/v1/actions[/{id}]`, `POST .../decision` `{"decision": "deny"}` | Owner | `deny` and `cancel` need no proof. `approve` is refused: without `presence` with `presence-required`, with a proof that does not verify with `presence-invalid`, and with a valid `remote-site` proof (below) with `capability-not-allowed`, because the owner key always started the Action and never approves its own. Press the button, approve on the HEART Hub, or send the request again with `actionId` and `presence`. |
| `POST /heart/v1/lifecycle/restart`, `.../sleep` | Owner | Needs an `Idempotency-Key` header. A repeat with the same key and body returns the first Action and runs nothing; the same key with another body answers `422 idempotency-conflict`. `actionId` names the Action; with `presence` too, a verified proof runs it at once. |
| `POST /heart/v1/tending/stop` | Owner, or **hold the button 3 s** (no login, no network) | Stop at once. Waiting actions are cancelled. |
| `GET /heart/v1/tending/autonomy` | Anyone | The `heart.control`: the ceiling `max` (1 at start), the `current` level (the lower of `max` and the Card's autonomy level 1) and the `mode`, which is always `observe`. After a Stop it also shows `stoppedAt`. |
| `PUT /heart/v1/tending/autonomy` `{"max": 2}` | Owner, then the button | The device offers a `max` of 0, 1 or 2; any other value answers `400 invalid-request`. A lower `max`, or the same one while running, is Stop, at once. A higher `max`, or starting again after Stop, is destructive, so it waits for the button. Other `control` operations answer `501`. The owner's Pulse shows `autonomy` with `max`, `current`, and `limitedBy: stopped` while `max` is 0. |
| `GET /heart/v1/receipts` | Owner | One receipt for every analysis request |

## 5. Analysis through a Reasoning Gateway

Set the gateway URL (https only) and this device's gateway token in menuconfig. When an alert opens, the device sends one Reason request (API Standard, `POST /heart/v1/reason`) with the fault code and the public and internal signal values. Private and never-share signals are never included. The gateway holds the model provider's keys, chooses the model and keeps to its budget. Without a gateway, everything else still works.

## 5a. Watching it from anywhere: HEART Hub

Turn on **HEART Hub** in menuconfig to report health to `https://heartcortex.ai` (or your own site). At first start the console shows a device ID and claim code. Register the device with them, and its page at `https://heartcortex.ai/device/<ID>` shows its health to you alone until you share it. Only the public Pulse and public alerts are sent, over HTTPS, outbound only: the site can never send the device a command. For products, print the claim code and a QR code on a label instead of the console.

With `CONFIG_HEART_MONITOR_APPROVALS`, the owner may also approve a waiting change on the site. The device accepts the site's signed decision (presence method `remote-site`) in the reply to its report, for a signal write. A restart or sleep request may carry the same proof as `presence`, with `actionId`, and then runs at once. Neither is accepted for a brain Lift or a resume. It checks the signature with the decision key it pinned (typed `HEART-v1/decision`), the Action's ID and digest, and that the decision is at most 300 s old. With its clock not set (before SNTP answers) it accepts no approval from the site, but a signed `deny` still counts.

## 5b. An AI brain on a lease (brain module)

Turn on **HEART Hub** and then **AI brain** (`HEART_BRAIN`) in menuconfig. The monitor site is then also the device's **Command Center** (API Standard 7.4, `specification_heartcortex/Version1/HEART-Command-Center-1.0.md`): it holds the model keys and signs with five keys of its own, one per job (lease, cut, lift, answer, decision), which the device pins at its first hello (or fetches once from `GET /cc/v1/keys`). Every signature covers `HEART-v1/<type>`, a zero byte and the RFC 8785 JSON, so a signature made for one job never counts for another. On the device's page there, the owner chooses the model and turns the brain on. This is the kill switch: three objects, **Lease**, **Cut** and **Lift**, and one rule: the brain is used only while a valid Lease is held and no Cut is in force. A Lease never removes a Cut.

| What | How it works |
|---|---|
| The lease | The device renews every few seconds until it has one, then when a third is left. Each renewal (`POST /cc/v1/devices/{id}/lease`) carries a fresh 16-byte nonce, its cut epoch and its cut set, and states the device's kill switch class, `class: "KS-0"` (it has no Warden), as its hello does too. A lease is taken only if it is signed with the lease key, for this device, names only models and uses in its configuration (below), answers a nonce sent at most 600 s ago (each nonce once), and names the device's current cut epoch: a lease signed before a cut is useless. Its `issuedAt` may be at most 5 minutes ahead of the device's clock, checked only while that clock is **synchronised** (API Standard 7.4 rule 17): SNTP has set it since boot (`heart_port_clock_set`; a port with GNSS or an RTC with a valid flag says so the same way) and it reads at or after the firmware's build time (`HEART_BUILD_UTC_MS`, set by `main/CMakeLists.txt`; without it, the compiler's `__DATE__` and `__TIME__`). Before that, no `issuedAt` is refused for being ahead. The lease wrapper may carry `answerCertificate`, an object: this device pins no root, so it takes it and does not use it. It lasts at most `expiresAt − issuedAt` and at most `HEART_BRAIN_MAX_LEASE_SEC` (300 s by default; never above 300 s on a product with a physical signal, nor above 3600 s on any), counted on the device's own monotonic clock from the moment it was taken, and is kept in RAM only. |
| Facts | What a scoped cut or a lease is judged against comes from the configuration only (API Standard 7.4 rule 9.2), never from a lease: the system ID, `HEART_BRAIN_MODELS` (`id@version`, or `id` for every version), `HEART_BRAIN_USES` (`explain` by default), `HEART_BRAIN_OWNER`, `HEART_LABELS` (fleets), `HEART_PROFILES` and `HEART_MAKER`, in menuconfig (environment variables of the same names on a computer). A fact that is not set matches nothing. With no models set, every lease is refused. A device whose system ID is empty or malformed refuses to start the brain, and so does one with a physical signal that is set not to need its owner for a Lift. |
| Analysis (F3) | Only while the lease allows `explain` and no cut covers it. The request goes to `/cc/v1/devices/{id}/reason`, and the answer is shown only if it is signed with the answer key, as an answer, for that request, under that lease, by a model the lease names. A forged answer is rejected, recorded as `ai.answer-rejected`, and three in an hour make the device cut its own brain (`why: self-cut`). |
| Cuts | `brain-off`, `revoke-model` and `revoke-use`, signed with the Command Center's cut key, or with the owner's own cut key if one is set (`HEART_BRAIN_OWNER_KEY`), arrive in a renewal reply or at `POST /heart/v1/brain/signal`. **No clock decides a cut**: a valid, unseen cut is obeyed at once, whatever its time says. The scope must match this device's facts (`device:<system id>`, `all`, `model:`, `use:`, `owner:`, `fleet:`, `profile:`, `maker:`), so a model cut is kept before the first lease and across restarts, and no lease brings the model back. Each cut enters the **cut set** and raises the cut epoch; both, with the IDs seen and the Lift IDs used, are saved in NVS and survive a restart and a power loss. A repeat answers `{"duplicate": true}`. **No root, so no cut by the Command Center outlasts a day** (API Standard 7.4 rule 10.5): its cuts, tripwires included, are provisional (`provisional: true` in the brain view) and lapse 24 h after the device heard them, on the saved monotonic clock; the ID stays seen, so a resend is a duplicate and the cut never applies again. The Command Center's cut keys (an old one in its rotation overlap included) get one such cut in 30 days, whether it lapsed or was lifted: a further one is refused `409`. Its limit record (the cut's ID and when the device heard it) is saved with the cut set. The owner's cuts and the device's own stay until their Lift and are not limited. IDs are per signer: an ID that only another signer used is a new cut, and an ID in force from another signer is refused (`409`) and not recorded, so it applies once that cut is lifted. A confirmation (`confirms`) of a cut in force is refused (`409`): only a cut authority confirms, and only a wide authority cut, so no veto epoch ever moves here. `autonomy-stop` is Stop, and a drill ends only the lease held: neither enters the cut set. This device pins no cut authority but the owner's key, so the cut authorities' scopes (no `scopes` member: this device only; `scopes: []`: nothing) do not arise, and it pins **no root**: no certificates, restores, logs or wide cuts, and no root certificate for the Command Center's cut key (API Standard 7.4 rule 16). So it never holds a cut authority's cut, and the rules for those (every authority cut counted as wide whatever its scope, the per-authority limits on devices cut) and for revocation lists do not arise here. A Cut, Lift or Lease is read strictly (API Standard 7.4 rule 17): the schema's members only, every length limit in UTF-8 bytes, no repeated key, integers only in signed objects, canonical base64url, strict RFC 3339 times (a real calendar date, two-digit fields, `T` and `Z` upper-case), and Ed25519 with S below the group order, canonical point encodings, and keys and R of small order refused. Each refusal is logged as a forgery (a signature under a pinned key that does not verify) or an error. |
| Brainless | When the lease runs out (even with the link blocked), or a cut covers it, the device stops asking at once and keeps working without AI. `GET /heart/v1/brain` shows `state` and `why` to anyone, and to the owner the cut set, the epoch and the Lifts that wait. The autonomy level stays 1: without a brain the device could still reach 4, so a cut does not lower it and the Pulse shows no `limitedBy: brain-cut`. |
| Lifts | A cut ends only by a Lift that names it, with its exact scope and epoch, by the authority the who-may-lift table names (API Standard 7.4 rule 13). The Command Center's cut for this device or its owner: `by: command-center`, the lift key, **and the owner's part**. Its broad cut (`all`, `fleet:`, `model:` and the like): `by: key-holders`, the lift key, at least 3 distinct key holders, a review, 24 h on the device's monotonic clock since it heard the cut, and the owner's part; with no root the cut lapses at that same moment, so in practice it ends by lapsing. A tripwire's: the lift key, a review, an hour, and the owner's part. The device's own: the lift key and the owner's part (always for `state-rollback` and `memory-full`). The owner's cut: `by: owner`, signed by the owner's key as `signature` or `ownerSignature`, or the owner at the device alone; on a product with a physical signal (as this example is) the owner's key alone waits for the button. The owner's part is `ownerSignature` by the owner's key, or a press of the button. A Lift that needs the button waits: it comes in a renewal reply, or the owner sends it to `POST /heart/v1/brain/lift` with the owner key (`202`, an Action whose digest covers the Lift), and a press of the button lifts it. Without the key, the same POST answers `202` and the Lift simply waits for the button. `404` for a cut not in force, `409` for a used Lift ID, `403` for a wrong key, scope, epoch or authority. |
| Saved state | The cut set (each cut with whether it is provisional), the epoch, the IDs seen per signer, the Lift IDs used, the limit record of rule 10.5, and the count of rejected answers with its one-hour window are one NVS blob (`brain.bin` on a computer). A generation mark is kept apart (NVS key `brain_gen`, `brain.gen`) and written after it. Each of these is a rollback: a state older than the mark (put back from a copy), a state missing while the mark says one was written, a mark missing while a state exists, and either one unreadable. The device then keeps what it could read and records its own brain-off cut (`why: state-rollback`), with an epoch past both. Deleting both is a fresh device: without a Warden, that is the stated limit of class KS-0. |
| Room | 12 cuts at once. The last slot is kept for the device's own `memory-full` cut: when the others are full, a further cut (the device's own included) is **held off**: not kept, and the device records `memory-full` instead (scope `device:<system id>`, brain-off, category `controlled`, like every cut of its own), once: a further held-off cut while it stands changes nothing. `POST /heart/v1/brain/signal` answers `200 {"memoryFull": true}`. A cut is never refused for room and never dropped without the brain being cut. Its ID is not remembered either: the Command Center sends it again, and once there is room it is obeyed. |
| IDs kept | The IDs of cuts, drills and autonomy-stops are kept per signer (the Command Center's cut key, the owner's key, the device itself), and the Lift IDs in one list, 16 bytes each, oldest first, in the same NVS blob. The standard asks for the 4,096 newest of each; the computer build keeps that many (`HEART_BRAIN_SEEN_MAX`, `HEART_BRAIN_LIFT_MAX` in `heart_core.c`). On the chip the lists are as long as menuconfig says (`HEART_BRAIN_SEEN_IDS`, `HEART_BRAIN_LIFT_IDS`, 32 each by default: about 2 KB, so the blob fits the default 24 KB NVS partition). A list shorter than 4,096 never forgets early: each ID keeps how long ago the device heard it (saved, on the monotonic clock), and a new ID takes the place of the oldest only once that one is at least 30 days old (the replay window). Until then a new cut is held off and the device records `memory-full`; an autonomy-stop or a drill is still done, without keeping its ID. Lifting `memory-full` makes no room. A Lift whose ID finds no room is refused (`409`), its cut stays, and the device records `memory-full`; the Lift of the `memory-full` cut itself is applied without a place in the list (its ID never comes back). For the full 4,096 (about 270 KB of IDs), give NVS a partition of at least 1 MB, as a rewrite holds the old blob and the new one. |
| Log | A refused lease has no HTTP answer: the device logs it (`lease refused: ...`, with the reason, such as the nonce or the cut epoch, and whether it was a forgery or an error), and refused cuts and lifts too. |
| Test vectors | `python3 tools/run_vectors_esp32.py` runs the standard's kill-switch vectors (`specification_heartcortex/Version1/tools/killswitch/vectors.json`) against this core, built on a computer with `host/vectors.c` and AddressSanitizer: every vector this device can hold passes (encodings, time, RFC 8785, typed signatures, and the cuts, Lifts and leases of a system with no root; vectors with `capacity` run on a judge built with that smaller store, and vectors with `clock` set the wall clock, its time source and the build time). Those that need a root, a cut authority other than the owner, certificates, a Merkle log or a Warden are counted, by reason, as not applicable. |
| Key rotation | `PUT /heart/v1/brain/command-center` with the owner key and `{url, keys, reason?, rotations}` (API Standard 7.4 rule 17): the pinned `url`, every key after the rotation, and one statement per key that changes, signed (type `rotation`) by the old key of that job. Checked at once, then held as a destructive Action (`202`) for a press of the button, checked again, and applied: the new keys and the newest statement's `at` are saved together (`heart_port_monitor_save`: `monitor.id` on a computer, NVS `cc_rotated` on the chip). For `overlapSec` (default 600, at most 3600) the old lease, cut and answer keys still count; the old lift and decision keys never do; a restart ends every overlap. A statement carrying a certificate is refused (no root here), and so is a body without `rotations` (`501`: this device does not move to another Command Center; re-provision it), so the rules for cuts made before a move do not arise either. Every refusal is logged as an error, never a forgery. The request body may be up to 3 KB (`port_esp32.c`). |
| Rate limit | `POST /heart/v1/brain/signal` and `/brain/lift` take 10 a minute from one client (by address, `heart_request_t.client`), then `429 rate-limited` with `Retry-After` (`heart_response_t.retry_after`). Each costs signature checks and needs no key, so one client's flood never blocks another's cut. `heart_config_t.brain_posts_per_min` changes the number (0: 10); a product never raises it above 10. |
| Forgeries | Counted per source (lease, cut, lift, other) and logged, never more: no count cuts the brain or stops the device. The totals only go up, are saved with the cut set (within a minute when only they changed), and go to the Command Center in every renewal as `forged: {lease, cut, lift, other}`, the shape of a Warden status, so the Command Center can alert the owner and its operators when they rise; it never cuts, holds leases or raises a tripwire because of them. Each cut in the renewal carries its veto epoch (`epoch`). |
| Auto mode | This device has none. `PUT /heart/v1/brain/offline` with `{"enabled": false}` answers the brain view, and with `{"enabled": true}` `409 conflict`. The body may also carry `maxSec`, and `actionId` with `presence`; anything else answers `400`. |

On a computer: `HEART_BRAIN=1 HEART_MONITOR_URL=http://127.0.0.1:8787 ./heart`, with a local site started as `HEART_TEST_CC=1 node heart-monitor/test/serve.mjs 8787`.

**Upgrading.** The saved state format of this version is new. A device updated from an older version reads its old saved state as unreadable, which is a rollback: it records its own `state-rollback` cut, and the brain stays cut until that cut is lifted by the Command Center's Lift and the owner's part (the owner's key or a press of the button), as for any cut by the device itself.

## 6. Try it on a computer first

```sh
cc -O2 -std=c99 -Wall -Imain -o heart host/port_linux.c main/heart_core.c main/heart_ed25519.c -lm
./heart                                     # http://127.0.0.1:43278
touch fault.flag                            # the main job "fails"
echo 99 > sim.room_temp                     # a signal goes out of range
touch button.press                          # a short press;  button.hold: a long press (Stop)
HEART_GATEWAY_PORT=8099 ./heart             # send analysis to a gateway on 127.0.0.1:8099
HEART_MONITOR_URL=http://127.0.0.1:8787 ./heart   # report to a local monitor site (heart-monitor/test/serve.mjs)
```

## Known gaps

- The brain module is tested on Linux only. On the chip it uses the same HTTPS client as HEART Hub, and a larger task stack (16 KB) for its checks; neither has been run on a chip.

- The ESP-IDF port is untested (above).
- The owner key is a local secret, not a HEART token. For HEART Connected (tokens with audience and key binding), put a HEART Gateway in front of the device.
- The device does not yet sign its Card, or check a gateway's signed caller headers.
- The clock shows 1970 until SNTP answers, and counts as synchronised only after SNTP has set it since boot.
- The template promises Autonomy Level A1. Built with a promised level of A3 or above (`AUTONOMY_LEVEL`), it refuses to start with a model (a Reasoning Gateway or brain models) but no brain switch (API Standard 7.4 rule 2).
- Signals are checked against their range, but not yet for being stuck.
- An `Idempotency-Key` is kept with the Action it created, so only the keys of the last 8 Actions are known, not every key of the last 24 hours (API Standard 5.5).
