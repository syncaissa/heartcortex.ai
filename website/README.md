# heartcortex.ai

The whole site is **one file: [`FrontEnd/worker.js`](../FrontEnd/worker.js)**, pasted into a Cloudflare Worker by hand.
This folder holds what builds it. Do not edit `FrontEnd/worker.js`: change the sources and rebuild.

| Source | What it gives the site |
|---|---|
| `../heart-monitor/src/worker.src.js` | HEART Hub, sign-in by emailed code, accounts, the hamburger menu, DynamoDB |
| `site.src.js` | Home page, the standard rendered from Markdown, folders, schemas at their `$id` addresses, problem-type pages, downloads |
| `tracks.mjs` | The three reading tracks (Track 1, 2 and 3): which sections of each document each track reads. A document's own `**Track:**` line, if it has one, wins. |
| `../specification_heartcortex/Version1/`, `../guides/` | The documents, schemas, OpenAPI file and tools |
| `../docs/` | The manuals written for the Documentation page, and their pictures |
| `../heart-templates/` | The 17 embedded-systems templates, zipped on download, one by one or all together |
| `../heart-core-rs/` | The Rust HEART Core: its documents, and its source as a download |
| `../paper/main-paper/HEART-Embedded-Systems-Paper.pdf` | `/paper.pdf`, **off for now**: set `SHOW_PAPER = true` in `build.mjs` to add it back |

```sh
node website/build.mjs                                              # writes FrontEnd/worker.js and prints its size
node --test website/                                                # the site: 23 tests, including every link in every document and every section the track pages cite
cd heart-monitor && HEART_WORKER=FrontEnd/worker.js node --test test/   # the Monitor's 27 tests, against the whole site
```

## Pages

| Address | What |
|---|---|
| `/` | What HEART is, the three reading tracks, and the ways in |
| `/start` | "Start here": goes to `specification_heartcortex/Version1/HEART-Start-Here.md`, the chooser between the three tracks |
| `/spec`, `/spec/<document>.md` | The standard. Add `?raw=1` for the Markdown. Folders such as `/spec/schemas/1.0/` list their files. Every document shows its reading tracks; `/spec?track=1`, `2` or `3` lists one track's documents, with the sections it reads. |
| `/docs`, `/docs/<manual>.md` | Documentation: every manual, grouped by what the reader wants to do (`DOC_SECTIONS` in `site.src.js`). The manuals written for the site are in `../docs/` (a quick start and the HEART Hub owner's manual, with pictures in `../docs/img/`); the others are the READMEs of the templates, the Core, HEART-Rating, the Monitor, your own monitor server and the Docker experiment. Links to code that is not on the site keep only their words. |
| `/schemas/1.0/<name>.schema.json` | Every JSON schema, at its `$id` |
| `/problems`, `/problems/<code>` | The meaning of every HEART error `type` |
| `/downloads` | Every template, all templates, and the Rust HEART Core, as zip files |
| `/paper.pdf` | The paper (off for now) |
| `/monitor`, `/devices`, `/register`, `/device/<id>`, `/login`, `/account`, `/api/*`, `/v1/devices/*` | HEART Hub |

## Deploying

1. `node website/build.mjs`.
2. Cloudflare dashboard → Workers & Pages → the Worker → **Edit code** → select all, paste `FrontEnd/worker.js` → **Deploy**.
3. Route `heartcortex.ai/*` to it (one route for everything).
4. The first time only: the DynamoDB tables, settings and cron trigger in [`heart-monitor/README.md`](../heart-monitor/README.md) ("Deploying").

The file is about 2 MB without the paper (2.7 MB with it). Cloudflare allows 3 MB compressed on the free plan and 10 MB on paid plans.
