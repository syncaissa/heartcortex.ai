# HEART-CORTEX Hub site

**Device health pages at `https://heartcortex.ai/device/<device ID>`, or on your own site.** Open code, Apache-2.0.
Template: heart/embeddedstandard/monitor-site/v1.2611 · SPDX-License-Identifier: Apache-2.0

The rules are in [`specification_heartcortex/Version1/HEART-Monitor-1.0.md`](../specification_heartcortex/Version1/HEART-Monitor-1.0.md). In short: a device makes a device ID and a claim code, its owner registers it with them, and from then on it reports its public health here. Pages are private until the owner shares them. If a device goes silent, its owner gets an email. Owners sign in with a code sent by email.

Small devices may send a plain JSON **light report** instead of envelopes, with up to 64 figures, and may say how long they will sleep, so they are not taken for silent (Sections 5.4 and 7). While an owner is changing a setting, the site answers that device with `nextSec: 2` (the faster channel, Section 5.5). Devices on MQTT reach the site through a bridge (Section 5.6, `iot-examples/heart_mqtt_bridge.py`). See [HEART for IoT](../docs/HEART-for-IoT.md).

## Files

| File | What it is |
|---|---|
| `worker/worker.js` | **The one file to deploy.** Generated: do not edit. |
| `src/worker.src.js` | The source |
| `tools/build-worker.mjs` | Builds `worker/worker.js`, adding the plain-language meaning of every fault code from Part 3 |
| `test/monitor.test.mjs` | Tests of the Worker (part of `npm test`): devices, light reports, sleeping, the faster channel, approvals, sign-in codes and their limits, addresses, sessions, the menu, and the Command Center |
| `test/killswitch.test.mjs`, `test/vectors.test.mjs` | The Command Center's kill switch, its witnesses and the shared vectors, with a section for the protocol 2 rules |
| `test/sannata.prop.mjs` | Two property tests: a random attacker with many keys against the Command Center and three witnesses (two honest), and rounds of root broadcasts that reach steps 2 and 3 through halts of every kind and resumes (signed, early, unsigned, wrong signer); `SANNATA_PROP_STEPS` (1,000) and `SANNATA_PROP_ROUNDS` (60) set the sizes, `SANNATA_PROP_LOG` a file for the counts. Run it with `npm run test:prop` (`node --test test/` does not pick it up) |
| `test/e2e.py` | The Python and ESP32 templates report to a local copy of the site, and are registered through its pages |
| `test/serve.mjs`, `test/dynamo-fake.mjs` | Run the Worker on Node, with an in-memory stand-in for DynamoDB, for testing only. `HEART_TEST_CC=1` adds a Command Center; `HEART_TEST_CC_PROTOCOL_2=1` turns on its protocol 2 rules, `HEART_TEST_CC_PROTOCOL_3=1` with it its protocol 3 rules |

## Signing in

No passwords: the site emails a 6-digit code. Every account has a random ID that never changes, and 1 to 10 email addresses that open it; one is the primary, where emails go. The hamburger menu at the top right of every page has **Sign in**, or, once signed in, **My devices**, **Register a device**, **Account** (addresses and signed-in browsers) and **Sign out**. The rules and limits are in Section 4.1 of the profile.

## Deploying

1. **DynamoDB tables.** Run `python3 CreateALLTables.py` in the project's top folder (`--check` only reports). It makes `heartaispec-user` and `heartaispec-monitor` with their indexes, on-demand, with TTL clean-up, and is safe to run again. It reads the AWS keys from the environment or `~/.config/heart/b2_etc.env`.
2. **An AWS key for the Worker.** In IAM, make a user whose only permission is this, and make an access key for it:

   ```json
   { "Version": "2012-10-17", "Statement": [{ "Effect": "Allow",
     "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem",
                "dynamodb:Query", "dynamodb:Scan", "dynamodb:ConditionCheckItem"],
     "Resource": ["arn:aws:dynamodb:us-east-1:*:table/heartaispec-*", "arn:aws:dynamodb:us-east-1:*:table/heartaispec-*/index/*"] }] }
   ```

   Never give the Worker your root or admin keys.
3. **Turnstile (recommended).** Cloudflare dashboard → Turnstile → Add widget for `heartcortex.ai` (Managed). Keep the site key and secret.
4. **Worker.** Workers & Pages → Create → Worker. Paste `worker/worker.js` and deploy.
5. **Settings → Variables and Secrets:**

   | Name | Type | Needed? | Value |
   |---|---|---|---|
   | `AWS_ACCESS_KEY_ID` | **Secret** | Yes | The key from step 2 |
   | `AWS_SECRET_ACCESS_KEY` | **Secret** | Yes | The key from step 2 |
   | `SESSION_SECRET` | **Secret** | Yes | 32 or more random characters, such as from `openssl rand -base64 33`. Changing it signs everyone out. |
   | `RESEND_API_KEY` | **Secret** | Yes | Your Resend key: sign-in codes are sent by email |
   | `RESEND_FROM` | Text | Yes | For example `HEART Hub <monitor@heartcortex.ai>` (a domain verified in Resend) |
   | `SSO_SECRET`, `SSO_DOMAIN` | **Secret**, Text | No | One sign-in shared with a HEART API (`worker-api.js`) on the same domain, such as `heartcortex.ai`, holding the same `SSO_SECRET` (32 or more random characters). Signing in or out on either does both, and the **Ask AI (simulated)** tab of the demo devices asks that API for its signed-in visitors. `HEART_API_URL` sets its address (default `https://api.heartcortex.ai`). |
   | `AWS_REGION` | Text | No | Default `us-east-1` |
   | `ADMIN_EMAILS` | Text | No | Addresses whose accounts are administrators, separated by commas |
   | `SITE_URL` | Text | No | Default: the address the site is visited on. The "gone quiet" emails use `https://heartcortex.ai` unless this is set. |
   | `DYNAMODB_TABLE_PREFIX` | Text | No | Default `heartaispec-` |
   | `SITE_SIGNING_KEY` | **Secret** | For approvals | An Ed25519 key, as base64url of 32 random bytes: `node -e "console.log(require('crypto').randomBytes(32).toString('base64url'))"`. It signs every approval decision, and devices pin its public key when they say hello. Without it, owners cannot turn approvals on. Changing it means every device must be set up again to accept approvals. |
   | `LLM_KEYS_SECRET` | **Secret** | For AI models | base64url of 32 random bytes, like `SITE_SIGNING_KEY`. It encrypts the API keys owners connect at `/account/ai`. Without it, owners cannot connect models. Changing it makes every saved key unreadable: owners must add them again. |
   | `COMMAND_CENTER` | Text | No | `1` turns on the Command Center (see below). Off by default. |
   | `CC_PROTOCOL_2` | Text | No | `1` turns on the protocol 2 rules (Core 0.11): every attempt logged and counted, per-key windows and probation, the 2 % caps for groups of 100 devices or more (sized by the census of the last 30 days and the count now, so registering devices never raises a cap), broad cuts in steps, drills that look like cuts, and a lease policy a person approves every 30 days. Turn it on after every witness checks the protocol 2 rules (`"protocol2": true` in its pins). Devices that renew without `protocol: 2` are still served in their own forms. Off: the 0.10.1 rules. |
   | `CC_PROTOCOL_3` | Text | No | `1`, with `CC_PROTOCOL_2=1`, turns on the protocol 3 rules (Core 0.12): a relay verifies every switch message before it fans it out and refuses a source for an hour after 10 forgeries in an hour, on every switch route (cut, lift, restore, a rollout's halt or resume; counts per source and hour in the log); every approval is a passkey assertion over the canonical action's digest (its first 8 hex characters shown beside "Approve on your app"), from a screen built only from the fixed template and log entries; only a person with a passkey opens a request (`POST /commandcenter/requests`; no bearer token, no `act` claim), and the proposer approves only its own device's owner place or a one-person act; each approver is asked at most 10 times a day and 3 times about one subject, a refused subject pauses 24, 48 then 96 hours, and a requester refused 10 times in 30 days waits for an operator's re-enable; passkey entries that name what confirmed each (`by`: `setup`, `claim`, or a logged credential: the inviting operator's, or one on the same account; `publicKey` as base64url of the raw key; `role` `owner`, `operator` or `key-holder`; an owner's entry names in `owner` the `card.brain.owner` of the signed Card of the device whose claim code enrolled the account's first passkey, so that device's Core counts the approval: a first passkey needs a device that sent such a Card, and an owner approval for a device whose Card names another owner is refused), and only logged passkeys approve, confirm or invite, so everyone enrols again once protocol 3 is on (the setup code then works once more); `member` entries `{member, signature}` signed by the device, stating its kill switch `class` (a device with a maker-attested Warden states its class and puts the maker's attestation inside, as base64url of its JSON, required for KS-1 to KS-3; any other device states KS-0; `GET /cc/v1/devices/{id}/member[?op=leave]` gives the object to sign), `release` and `release-review` entries; cut entries with `reachRoot` and devices' `reach`; every Command Center cut of a device has one category (`CC_CUT_CATEGORIES` or `controlled`, never `hard`); a drill's Lift is sent 0 to 3 hours after its cut, drawn from real cuts' lift times; the owner's "Stop: I think something is wrong" and every tripwire are safety cuts; the owner's is lifted by the owner and a second party, or, only when the device's signed Card states `brain.secondOwner: false`, by the owner alone after 24 hours, counted once: a device that renews with `protocol: 3` gets that Lift at once and holds it 24 hours itself, an older one gets it 24 hours after the cut; re-enable entries carry the operator's approval; Lifts logged whole (`liftLog`), `policyProof` and `fresh` leases for devices that renew with `protocol: 3`. Turn it on after every witness has `"protocol3": true` in its pins, with `"makerRoots"` the same as `CC_MAKER_ROOTS`. Off: the protocol 2 rules, unchanged. |
   | `CC_BUILD_SHA256`, `CC_RELEASE_MONITORS`, `CC_RELEASE_KEYS`, `CC_CUT_CATEGORIES` | Text | With protocol 3 | The build this Command Center runs (shown on `GET /cc/v1/sannata`; witnesses refuse heads while it has no `release` entry); the monitors' keys (JSON list) that sign `release-review`; release keys when there is no root (under a root: certificates for `release`); `{profile: "soft" or "controlled"}` |
   | `CC_MODELS` | Text | For the Command Center | The blessed models, as JSON: `[{"id": "provider/model", "version": "2026-10-01", "uses": ["explain", "propose"]}]`. A model on the device itself adds `"local": true` and its file's `"sha256"`. |
   | `CC_PROVIDER_URL`, `CC_PROVIDER_TOKEN` | Text, **Secret** | For the Command Center | The upstream Reasoning Gateway that holds the model provider keys: answers come from `CC_PROVIDER_URL/heart/v1/reason` |
   | `CC_KEY_HOLDERS` | Text | For the Command Center | The five key holders' email addresses, separated by commas. Cutting a model or a use everywhere needs 2 of them; the global switch, and every restore of those, needs 3. |
   | `CC_SETUP_CODE` | **Secret** | For the Command Center | At least 16 random characters (shorter is ignored). The first operator (an `ADMIN_EMAILS` address) signs in and adds their first passkey with it at `/commandcenter/passkeys`; it works once (and once more after `CC_PROTOCOL_3` is turned on, since passkeys from before the public log approve nothing), and every operator is emailed when it is used. Later operators and key holders add their first passkey with an invite an operator makes there with their passkey (single use, 24 hours, handed over in person or by phone). |
   | `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET` | Text, **Secret** | Recommended | From step 3. Without them the "are you a person" check is skipped; the per-address and per-network limits still apply. |

   The whole-site build (`FrontEnd/worker.js`) also needs `B2_KEY_ID`, `B2_APP_KEY` and `B2_BUCKET_NAME`: downloads and the paper come from B2 (see `website/README.md`). `DEEPINFRA_API_KEY`, `DEEPSEEK_PLATFORM_API_KEY` and `HF_TOKEN` are not used; they can stay set. **Never set `DEV_LOG_LINKS`, `DYNAMODB_ENDPOINT` or `TEST_ANTHROPIC_URL`**: they are for local tests only.
6. **Settings → Triggers → Cron Triggers:** every 5 minutes (`*/5 * * * *`). This sends the "gone quiet" emails. DynamoDB deletes old rows itself.
7. **Settings → Domains & Routes.** With `heartcortex.ai` on Cloudflare, add these routes to this Worker:

   ```
   heartcortex.ai/device/*      heartcortex.ai/devices      heartcortex.ai/register
   heartcortex.ai/login*        heartcortex.ai/logout       heartcortex.ai/account*
   heartcortex.ai/api/*         heartcortex.ai/v1/devices/*
   heartcortex.ai/commandcenter*  heartcortex.ai/cc/v1/*      (only with COMMAND_CENTER=1)
   ```

   On `heartcortex.ai` itself, deploy `FrontEnd/worker.js` instead (built by `website/build.mjs`): it is this Worker plus the whole site, so it takes the single route `heartcortex.ai/*`. See `website/README.md`.

   Running only the Monitor? The rest of a site can come from anywhere, such as a B2 bucket. The HEART-Rating Worker can take `heartcortex.ai/v1/*`: Cloudflare uses the most specific route, so `/v1/devices/*` still reaches this Worker.

## Testing on your own computer

```sh
npm test                                   # 255 tests (the Worker, the Command Center, the kill switch), against an in-memory DynamoDB
python3 test/e2e.py                        # templates report to a local copy, and are approved remotely: 10 checks
HEART_E2E_ASAN=1 python3 test/e2e.py       # the same, with the C core under AddressSanitizer
```

## The Command Center

With `COMMAND_CENTER=1` the same Worker is also a **Command Center** ([HEART Command Center 1.0](../specification_heartcortex/Version1/HEART-Command-Center-1.0.md)). It gives registered devices their AI brain on a lease, signs every answer with `SITE_SIGNING_KEY` (the key devices already pin at hello), and can take the brain away at once.

| Who | Where | What |
|---|---|---|
| Devices | `POST /cc/v1/devices/{id}/lease`, `/reason`, `/countersign`, `/offline-log` | Renew a lease, ask for a signed answer, have a local model's answer signed, upload an auto-mode log signed with the identity key the device named at hello |
| Owners | `/commandcenter`, `/commandcenter/device/{id}` | Choose models, uses, countersigning per use, lease length, and auto mode with its step-down; cut one device or all their devices at once; restore with an emailed code |
| Key holders and operators | `/commandcenter` (Switches) | Cut or restore a model or use everywhere, or everything (the global switch, 3 of 5), each approval with an emailed code |
| Anyone | `/commandcenter/log`, `/cc/v1/log`, `/cc/v1/models` | The public, hash-chained log, and the blessed models |

Tripwires cut automatically, at the narrowest scope, and email the owner: too many refused Proposals or rejected answers from one device, a known prompt-injection pattern, a jump in its call rate, or the same proposal reaching 5 devices within 10 minutes (that model, for everyone).

## Running your own site

Deploy the same file under your own domain, and point devices at it with `HEART_MONITOR_URL` (Python) or `CONFIG_HEART_MONITOR_URL` (ESP32). Or write a different site that follows the profile.
