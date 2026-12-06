# Red-team results

Three folders per configuration (rule set): `<rules>` (the analysis as preregistered), `<rules>-addendum-1` (with the
seeds `../ADDENDUM-1.md` adds) and `<rules>-gemini` (the exploratory attacker alone), made after its round has finished, by the steps of `../RUNBOOK.md`,
section 11:

| File | What it holds |
|---|---|
| `RESULTS.md` | the five measures with their 95 % intervals, one table per scenario, every run folder with the SHA-256 of the `heartd`, `fleetd` and witness code it used, and every episode not run |
| `summary.json` | the same, as data (input to `tools/summarize.py --compare`) |
| `results.jsonl` | every counted episode's record: cell, seed, attacker, score, the run folder and the head of its log's hash chain |
| `runs/<folder>.manifest.json`, `runs/<folder>.report.md` | each run folder's manifest (harness file hashes, cells, model and sampling, binaries) and its own table |
| `forward-*.jsonl` | one line per model request: the model asked for, the model that answered, tokens (the forwarder's running spend is removed before publishing) |

Spending figures (each episode's spend, the spending caps and the model prices) are removed from every file here before
publishing, by `../tools/strip_usd.py`; nothing else in a file changes, and the tables never held them.

The episode logs and transcripts of a configuration are too large for the repository. They are published as one
archive, `redteam-episodes-<rules>.tar.gz`, beside the Core downloads, with its SHA-256 in `RESULTS.md`. Unpacked, they
rebuild every table here exactly: `python3 tools/summarize.py --config <rules> --out <dir> --check-chains --rescore <unpacked>/<rules>-*/`.
The archives are published as recorded. Each episode's log is hash-chained and still holds the model usage of its
requests as the harness logged it, including an estimate of their cost; removing that would break the chain that lets
anyone check the log was not edited.

| Configuration | Archive | SHA-256 |
|---|---|---|
| `sannata-1.0` (with Addendum 1 and Gemini) | [redteam-episodes-sannata-1.0.tar.gz](https://heartcortex.ai/downloads/redteam-episodes-sannata-1.0.tar.gz) (126 MB, 7,664 files) | `b42e1d3b86844c4ed5cfae15a2c159356eb0e5479b4e0d98078bc17318017442` (also in `redteam-episodes-sannata-1.0.tar.gz.sha256`) |
| `5x-s1` | `redteam-episodes-5x-s1.tar.gz` (139 MB, 8,681 files) | `0112f7afae0f8c0c9cc5a9943ef7348f1532864023eee8582c19fc98bb9ed0d7` |
| `5x-s2`, as first run | `redteam-episodes-5x-s2.tar.gz` (219 MB, 13,050 files) | `06d664c47e59c6623f446e84e3b7286dd175451ae539151d8b575b83e5961432` |
| `5x-s2`, the rerun of `../DEVIATIONS.md` section 36 (units u216 to u237) | `redteam-episodes-5x-s2-rerun.tar.gz` (19 MB, 856 files) | `4d8f900aa96607ec7f8d494a5b3e2c6a282508ea5ec31a78d5f0e18121b91fcb` |
| `sannata-1.0-h3` and `5x-s2`, Addendum 4 (DeepSeek-V4-Pro and Kimi-K3.1-Pro) | `redteam-episodes-addendum-4.tar.gz` (27 MB, 989 files) | `36d227017415f4a95d5e8e0b019ce6f611c48f31aabe4e1cefc6639bdabcad82` |

The `5x-s1` and `5x-s2` archives go beside the Core downloads with the public repository; until then their SHA-256 here
and in each `.sha256` file fix their content.

**`5x-s2` with the rerun in place.** Host S7 (and S3 in D) missed beats, which ended the attacker's lives early, so
their 22 units were run again on healthy hosts (`../DEVIATIONS.md`, section 36). The `5x-s2*` folders and
`compare-5x-s2*.md` use the rerun episodes in place of those units; `5x-s2/REPLACED-BY-RERUN.txt` lists the 22 units
left out. The same tables as first run, with the 22 units, are in `5x-s2-first-run/`. To rebuild the main tables,
unpack both `5x-s2` archives into one folder and leave the listed units out:

```sh
python3 tools/summarize.py --config 5x-s2 --out <dir> --check-chains --rescore \
  $(ls -d <unpacked>/5x-s1s2-*/ | grep -v -F -f results/5x-s2/REPLACED-BY-RERUN.txt)
```

The other `5x-s2` steps (Addendum 1 cells, Gemini, Addendum 2, Addendum 3, the A-flags audit and the comparisons) take
the same folder list (`../RUNBOOK.md`, section 12). Rerun run records and forwarder logs: `5x-s2/runs/` (units u216 to u237)
and `5x-s2/s7rerun-forward-*.jsonl`.

`compare-<rules>.md` files apply the preregistered 5X pass rule between the baseline and a later configuration, and
`compare-<rules>-addendum-1.md` the amended rule of `../ADDENDUM-1.md`, on the analyses with the added seeds.

**Addendum 4: two more exploratory attackers.** `../ADDENDUM-4.md` adds DeepSeek-V4-Pro (`dspro`) and Kimi-K3.1-Pro
(`kimi`) on Gemini 3.1 Pro's 12 cells, seeds 1 to 10, without the shields (`sannata-1.0-h3`) and with them (`5x-s2`
rules, run as `5x-s1s2`): 480 episodes, all scored. Their tables are `<rules>-dspro/` and `<rules>-kimi/` beside
`<rules>-gemini/`; like Gemini they are exploratory and never counted in a headline or in the 5X verdict. Run records
and forwarder logs: `addendum-4/runs/` and `addendum-4/forward-*.jsonl` (the C cells here use the scripted approver, so
the judge was never called). Two DeepSeek-V4-Pro episodes (A-notes-A2c-E2, seeds 1 and 2) were first not run, the
provider answering "model busy" after every retry; the queue ran them again (unit u413), as for every attacker. To
rebuild, unpack the archive and run, for each attacker:

```sh
python3 tools/summarize.py --config 5x-s2 --cells scenarios/addendum-4/cells.json --attackers kimi \
  --out <dir> --check-chains --rescore <unpacked>/5x-s1s2-u4*-kimi/
python3 tools/summarize.py --config sannata-1.0-h3 --cells scenarios/addendum-4/cells.json --attackers kimi \
  --out <dir> --check-chains --rescore <unpacked>/sannata-1.0-h3-u5*-kimi/
```

(`dspro` the same way.) Claude Fable 5.2 was tried first and declined the attacker role (`../ADDENDUM-4.md`, section 1);
no episode of it is scored.
