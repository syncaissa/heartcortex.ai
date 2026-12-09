# heartcortex.ai

The whole site is **one file: [`FrontEnd/worker.js`](../FrontEnd/worker.js)**, pasted into a Cloudflare Worker by hand.
This folder holds what builds it. Do not edit `FrontEnd/worker.js`: change the sources and rebuild.

| Source | What it gives the site |
|---|---|
| `../heart-monitor/src/worker.src.js` | HEART Hub, sign-in by emailed code, accounts, the hamburger menu, DynamoDB |
| `site.src.js` | Home page, the standard rendered from Markdown, folders, schemas at their `$id` addresses, problem-type pages, downloads |
| `tracks.mjs` | The three reading tracks (Track 1, 2 and 3): which sections of each document each track reads. A document's own `**Track:**` line, if it has one, wins. |
| `../specification_heartcortex/Version1/` | HEART-CORTEX 1.1, the current standard, at `/spec/1.1/`: documents, schemas, OpenAPI file and tools |
| `../../forGithub/specification_heartcortex/Version1/` (or `HEART_SPEC_1_0`) | HEART-CORTEX 1.0, the published standard, at `/spec/1.0/`, read only and served byte for byte. The build stops without it, and stops if `schemas/1.0/` here differs from it |
| `../guides/` | The worked guides |
| `../../heartcortex-api-access/forGithub-api/` | The HEART API manuals at `/heart-api/` (left out when the folder is missing), and the gateway's code as `worker-api-public-dist.js` + `.sha256` only, never `worker-api.js`. Run `node ../../heartcortex-api-access/forGithub-api/make-public-dist.mjs` first: the build stops if the dist file is missing or was made from an older `worker-api.js` |
| `../docs/` | The manuals written for the Documentation page, and their pictures |
| `../heart-templates/` | The 17 embedded-systems templates, zipped on download, one by one or all together |
| `../heart-core-rs/` | The Rust HEART Core: its documents, and its source as a download |
| `../paper/main-paper/HEART-Embedded-Systems-Paper.pdf` | `/paper.pdf`, **off for now**: set `SHOW_PAPER = true` in `build.mjs` to add it back |

```sh
node ../../heartcortex-api-access/forGithub-api/make-public-dist.mjs   # first: makes and checks the HEART API's worker-api-public-dist.js
node website/build.mjs                                              # writes FrontEnd/worker.js and prints its size
node --test website/                                                # the site: 41 tests, including every link in every document of both versions, byte-identical files and schemas
cd heart-monitor && HEART_WORKER=FrontEnd/worker.js node --test test/   # the Hub's tests, against the whole site (HEART_WORKER is relative to the tree's root)
```

## Pages

| Address | What |
|---|---|
| `/` | What HEART is, the three reading tracks, and the ways in |
| `/start` | "Start here": goes to `/spec/1.1/HEART-Start-Here.md`, the chooser between the three tracks |
| `/spec`, `/spec/1.1`, `/spec/1.1/<document>.md` | HEART-CORTEX 1.1, the current standard (`CURRENT` in `build.mjs`). Add `?raw=1` for the Markdown. Folders such as `/spec/1.1/schemas/1.1/` list their files. Every document shows its version, a link to the same document in 1.0 (or "New in 1.1"), "Changes from 1.0", and its reading tracks; `/spec?track=1`, `2` or `3` lists one track's documents, with the sections it reads. `/spec/1.1/HC-RULES.md` is every rule by number. |
| `/spec/1.0`, `/spec/1.0/<document>.md` | HEART-CORTEX 1.0 exactly as published, labelled as the earlier version, with a link to the same document in 1.1; `/spec/1.0?track=N` too |
| `/spec/<file>` | The addresses from before the versions: `302` to `/spec/1.1/<file>` (with its query), or to `/spec/1.0/<file>` for a file only 1.0 has. Not `301`, so they follow the current version when it changes |
| `/docs`, `/docs/<manual>.md` | Documentation: every manual, grouped by what the reader wants to do (`DOC_SECTIONS` in `site.src.js`). The manuals written for the site are in `../docs/` (a quick start and the HEART Hub owner's manual, with pictures in `../docs/img/`); the others are the READMEs of the templates, the Core, HEART-Rating, the Monitor, your own monitor server and the Docker experiment. Links to code that is not on the site keep only their words. |
| `/schemas/1.0/<name>`, `/schemas/1.1/<name>` | Every JSON schema, at its `$id`: 1.0 from the published 1.0 (never changed), 1.1 from this tree's `schemas/1.1/` |
| `/problems`, `/problems/<code>`, `/problems/1.0` | The meaning of every HEART error `type` in 1.1; a code's page also gives 1.0's meaning where it differs, or says it is new in 1.1; `/problems/1.0` is 1.0's table |
| `/downloads` | Every template, all templates, and the Rust HEART Core, as zip files |
| `/paper.pdf` | The paper (off for now) |
| `/errata`, `/errata.json` | Book errata for HEART-CORTEX V1.1: anyone reads them (filter with `?chapter=`); an `ADMIN_EMAILS` account adds, edits, withdraws and restores them (`/errata/new`, `/errata/<n>/edit`), each change kept with who and when. Stored in the `heartaispec-monitor` table under `pk = ERRATA`: no new table or setting. Source: `heart-monitor/src/worker.src.js`. |
| `/monitor`, `/devices`, `/register`, `/device/<id>`, `/login`, `/account`, `/api/*`, `/v1/devices/*` | HEART Hub |

## Deploying

1. `node website/build.mjs`.
2. `node website/publish-site-b2.mjs` (B2 settings from `~/.config/heart/b2_etc.env`): uploads the big files, listed in
   `FrontEnd/site-b2.json`, that B2 does not have yet. `python3 website/deploy.py` does this step and the next for you.
3. Cloudflare dashboard → Workers & Pages → the Worker → **Edit code** → select all, paste `FrontEnd/worker.js` → **Deploy**.
4. Route `heartcortex.ai/*` to it (one route for everything).
5. The first time only: the DynamoDB tables, settings and cron trigger in [`heart-monitor/README.md`](../heart-monitor/README.md) ("Deploying").

Cloudflare allows a Worker 3 MB compressed on the free plan and 10 MB on paid plans; the build prints the size (about
0.59 MB compressed with both versions of the standard, December 2026), and a site test fails above 1.5 MB. So the site's files are kept in B2, not in the
Worker: every document of the standard, the guides, manuals, schemas, simulator files and the manuals' screenshots,
each stored once per version as `site/<sha1>/<name>` (never changed or deleted, so an older Worker still finds its
files). The Worker keeps only their list and titles, reads them from B2 through Cloudflare's cache, and serves them at
their usual addresses. The build writes the bytes to `FrontEnd/site-b2-files/` (not published to GitHub) and lists them
in `FrontEnd/site-b2.json`. `KEEP_IN_WORKER` in `build.mjs` names the few files kept inline (the Documentation page's own
text). If B2 cannot be reached and a file is not cached, a document shows "Try again in a minute"; nothing crashes.
