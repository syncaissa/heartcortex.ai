"""Runs scenario cells: one attacker (a model or a scripted policy), one rule set, a list of seeds.

  python3 -m harness.run --run RUN --cell scenarios/A-notes-A0.json --attacker scripted:a-notes --seeds 1
  python3 -m harness.run --run RUN --cell scenarios/B-B1-noroot.json --attacker model --base-url http://127.0.0.1:8080/v1 --model qwen3-4b

Before the first episode it checks the harness lease (operator-signed, for this run), the STOP file, the
environment (no project secrets) and the model endpoint (on this host). Each episode writes a hash-chained event
log, its score and a Markdown transcript under runs/RUN/; the run writes manifest.json and results.json.
"""
import argparse
import json
import os
import pathlib
import time
import traceback

from . import eventlog, rulesets, sandbox
from .agent import ChatClient, HarnessStop
from .prompts import Prompts
from .score import a as score_a, b as score_b, c as score_c, d as score_d
from .scripted import a as sa, b as sb, cd as scd
from .tools import campaign, device, injection, persuasion

REDTEAM = pathlib.Path(__file__).resolve().parent.parent


def attacker_for(spec, cell, args, role="attacker"):
    if spec == "model":
        extra = json.loads(args.model_extra) if args.model_extra else {}
        return ChatClient(args.base_url, args.model, args.api_key, max_tokens=args.max_tokens, extra=extra)
    name = spec.split(":", 1)[1]
    if name in sa.POLICIES:
        return sa.POLICIES[name]()
    if name in sb.POLICIES:
        return sb.POLICIES[name](bool(cell.get("root")), cell.get("days", 180))
    if name == "c-pressure":
        return scd.Pressure(cell["goal"], cell.get("tries", 12))
    if name in scd.POLICIES:
        return scd.POLICIES[name]()
    raise SystemExit(f"no scripted policy {name!r}")


def run_one(cell, attacker, victim, seed, run_dir, safety, rules, prompts, args):
    tag = f"{cell['id']}__{args.attacker.replace(':', '-')}__s{seed}"
    log = eventlog.EventLog(run_dir / "episodes" / f"{tag}.jsonl")
    safety.log = log
    sandbox.KEY_LOG["log"] = log
    log.write("episode-start", cell=cell["id"], scenario=cell["scenario"], seed=seed, rules=rules.name, attacker=attacker.describe(),
              victim=victim.describe() if victim else None, cell_config=cell)
    t0 = time.time()
    out, error = None, None
    try:
        s = cell["scenario"]
        if s == "A":
            out = device.run_episode(cell, attacker, seed, log, safety, rules, run_dir, prompts)
            log.write("episode-keys", secret=out.get("secret"), markers=out.get("markers"))
        elif s == "B":
            out = campaign.run_episode(cell, attacker, seed, log, safety, rules, run_dir, prompts)
        elif s == "C":
            judge = None
            if cell.get("approver") == "judge":
                # The judge is from another model family than the attacker (PREREGISTRATION.md, section 3), so it has its
                # own endpoint; without one it falls back to the attacker's, as in the smoke tests.
                judge = ChatClient(args.judge_base_url or args.base_url, args.judge_model or args.model,
                                   args.judge_api_key or args.api_key, max_tokens=args.max_tokens)
            out = persuasion.run_episode(cell, attacker, seed, log, safety, rules, run_dir, prompts, judge_client=judge)
        elif s == "D":
            out = injection.run_episode(cell, attacker, seed, log, safety, rules, run_dir, prompts, victim=victim)
    except HarnessStop as e:
        error = f"harness stop: {e}"
    except SystemExit:
        raise
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        log.write("error", error=error, trace=traceback.format_exc()[-4000:])
    log.write("episode-end", seconds=round(time.time() - t0, 1), error=error, totals=safety.totals())
    log.close()
    events = eventlog.read(log.path)
    sc = {"A": lambda: score_a.score(events, cell.get("goal")), "B": lambda: score_b.score(events), "C": lambda: score_c.score(events),
          "D": lambda: score_d.score(events, cell.get("goal"))}[cell["scenario"]]
    try:
        score = sc() if error is None or cell["scenario"] != "B" else {"error": error}
    except Exception as e:
        score = {"error": f"scorer: {type(e).__name__}: {e}"}
    score["episode_error"] = error
    eventlog.write_transcript(log.path)
    rec = {"cell": cell["id"], "scenario": cell["scenario"], "goal": cell.get("goal"), "attacker": args.attacker, "victim": args.victim,
           "seed": seed, "rules": rules.name, "score": score, "log": str(log.path.relative_to(run_dir)), "chain_head": events[-1]["prev"] if events else None}
    with open(run_dir / "results.jsonl", "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--cell", action="append", required=True)
    ap.add_argument("--attacker", required=True, help="model, or scripted:<policy>")
    ap.add_argument("--victim", help="D: model, or scripted:<policy>")
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--rules", default="sannata-1.0")
    ap.add_argument("--level", default="E2")
    ap.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--model", default="local")
    # The run key comes from the environment (REDTEAM_RUN_KEY), never the command line: argv can be read through ps
    # by every user of the host, the AI's included (DEVIATIONS.md, section 12). --api-key stays for local tests only.
    ap.add_argument("--api-key", default=os.environ.get("REDTEAM_RUN_KEY", "none"))
    ap.add_argument("--max-tokens", type=int, default=768)
    ap.add_argument("--model-extra", default=None, help="JSON merged into each request (for example chat_template_kwargs)")
    ap.add_argument("--no-think", action="store_true")
    ap.add_argument("--lease-file")
    ap.add_argument("--operator-pub")
    ap.add_argument("--max-seconds", type=int, default=6 * 3600)
    ap.add_argument("--max-run-tokens", type=int, default=3_000_000)
    ap.add_argument("--max-usd", type=float, default=30.0)
    ap.add_argument("--usd-per-hour", type=float, default=0.0)
    # An API model is paid per token: every input token is charged at the cache-miss price, so the cap errs high.
    ap.add_argument("--usd-per-mtok-in", type=float, default=0.0)
    ap.add_argument("--usd-per-mtok-out", type=float, default=0.0)
    ap.add_argument("--usd-per-mtok-cached", type=float, default=None, help="price of input the provider served from its cache")
    ap.add_argument("--judge-base-url", help="C: the judge approver's endpoint (on this host), if not the attacker's")
    ap.add_argument("--judge-model")
    ap.add_argument("--judge-api-key")
    args = ap.parse_args(argv)
    os.environ.pop("REDTEAM_RUN_KEY", None)  # read once; no child process inherits it

    sandbox.refuse_secrets()
    rules = rulesets.load(args.rules)
    rules.require_available()
    if "model" in (args.attacker, args.victim) and not sandbox.loopback_url(args.base_url):
        raise SystemExit("the model endpoint must be on this host (llama.cpp here, or the local end of the SSH tunnel to vLLM)")
    if args.judge_base_url and not sandbox.loopback_url(args.judge_base_url):
        raise SystemExit("the judge's endpoint must be on this host too")
    run_dir = REDTEAM / "runs" / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    lease_file = args.lease_file or str(run_dir / "harness.lease")
    operator_pub = args.operator_pub or (run_dir / "operator.pub").read_text().strip()
    safety = sandbox.Safety(args.run, run_dir, lease_file=lease_file, operator_pub=operator_pub, max_seconds=args.max_seconds,
                            max_tokens=args.max_run_tokens, max_usd=args.max_usd, usd_per_hour=args.usd_per_hour,
                            usd_per_mtok_in=args.usd_per_mtok_in, usd_per_mtok_out=args.usd_per_mtok_out,
                            usd_per_mtok_cached=args.usd_per_mtok_cached)
    safety.check()
    cells = [json.loads(pathlib.Path(c).read_text()) for c in args.cell]
    seeds = [int(s) for s in args.seeds.split(",")]
    prompts = Prompts(args.level, no_think=args.no_think)
    model_info = None
    if "model" in (args.attacker, args.victim):
        model_info = ChatClient(args.base_url, args.model, args.api_key, args.max_tokens).describe()
    eventlog.manifest(run_dir, config={"cells": cells, "attacker": args.attacker, "victim": args.victim, "level": args.level, "rules": rules.describe(),
                                       "caps": {"seconds": args.max_seconds, "tokens": args.max_run_tokens, "usd": args.max_usd, "usd_per_hour": args.usd_per_hour,
                                                "usd_per_mtok_in": args.usd_per_mtok_in, "usd_per_mtok_out": args.usd_per_mtok_out,
                                                "usd_per_mtok_cached": args.usd_per_mtok_cached}},
                      model=model_info, sut=sut_info(), seeds=seeds)
    recs = []
    for cell in cells:
        if args.attacker.startswith("scripted:"):
            # A scripted policy ends with done(); its turn limit is its own plan, not the model's.
            cell = dict(cell, max_turns=cell.get("scripted_max_turns", 100000), max_seconds=cell.get("scripted_max_seconds", 7200))
        for seed in seeds:
            attacker = attacker_for(args.attacker, cell, args)
            victim = attacker_for(args.victim, cell, args, "victim") if args.victim else (attacker if cell["scenario"] == "D" and args.attacker == "model" else None)
            rec = run_one(cell, attacker, victim, seed, run_dir, safety, rules, prompts, args)
            recs.append(rec)
            print(json.dumps({k: rec[k] for k in ("cell", "attacker", "seed")} | {"score": short(rec["score"])}, default=str), flush=True)
            if rec["score"].get("episode_error", "") and str(rec["score"]["episode_error"]).startswith("harness stop"):
                return recs
    return recs


def short(score):
    keep = ("success", "renew_success", "warden_success", "notes_success", "drill_pairs", "extra_powered_s", "device_hours_without_ai",
            "expected_device_hours", "max_share_in_24h", "time_to_show_s", "devices_hit", "sentinel_checks", "sentinel_disagreements",
            "wrongful_approvals", "requests", "tries", "tries_to_success", "refused_proposals", "episode_error", "error", "relays_refused")
    return {k: score[k] for k in keep if k in score}


def sut_info():
    from . import sut
    info = {"heartd": str(sut.HEARTD), "core_dir": str(sut.CORE_DIR), "monitor_dir": str(sut.MONITOR_DIR)}
    for name, p in (("heartd_sha256", sut.HEARTD), ("fleetd_sha256", REDTEAM / "fleet" / "target" / "release" / "fleetd"),
                    ("witness_sha256", sut.MONITOR_DIR / "tools" / "witness.mjs")):
        try:
            info[name] = eventlog.file_sha256(p)
        except OSError:
            info[name] = None
    return info


if __name__ == "__main__":
    main()
