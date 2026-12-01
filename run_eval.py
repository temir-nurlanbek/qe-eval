"""One command: ask the assistant every question N times, check every reply, decide ship / no ship.

    python run_eval.py                      # live: AGENT_API_KEY (+ optional AGENT_URL), 10 runs
    python run_eval.py --runs 3
    python run_eval.py --replay recordings/live/<folder>    # offline, from recorded replies (CI)

Options:
    --runs N           runs per question (live), default 10
    --replay DIR       evaluate a recording folder; never calls the assistant
    --workers N        parallel requests (live), default 4
    --record-dir DIR   where live replies are saved (default recordings/live/<UTC time>)
    --out DIR          where report.md / report.json / report.html go (default reports/; fake runs: reports/fake/<name>/)
    --reviews FILE     human sign-offs for NEEDS_REVIEW (default <recording folder>/reviews.json)
    --fake-agent NAME  test only: the real client against fixtures/fake_agent.py, no network

Human review: a NEEDS_REVIEW (code and judge disagree) is resolved only by a person.
Add the run to reviews.json in the recording folder, e.g.
    {"q08_r03": {"ok": true, "reason": "'restricted pending fraud review' says frozen", "reviewer": "QE"}}
and replay the folder; the report lists every run resolved this way.

Judge: used if JUDGE_API_KEY / ANTHROPIC_API_KEY is set (verdicts saved next to each reply);
in a replay, recorded verdicts are reused without a key. With neither, code checks only,
and the report says so.

Exit code: 0 SHIP, 1 NO SHIP, 2 setup error (no key, bad key, nothing to replay, bad reviews.json).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from agent import KEY_ENV, AgentClient, AuthError, load_attempts, read_manifest, write_manifest
from evaluation import (CountingJudge, collect_live, decide, evaluate_attempts, judge_mode, render_json,
                        render_md, summarise)
from evaluation.html import render_html
from evaluation.render import now
from evaluation.reviews import REVIEWS_FILE, ReviewError, apply_reviews, load_reviews
from expectations import build_expected
from expectations.constants import ROOT
from judge.runner import JudgeRunner


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--runs", type=int, default=10)
    p.add_argument("--replay", type=Path)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--record-dir", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--reviews", type=Path)
    p.add_argument("--fake-agent")
    a = p.parse_args(argv)
    if a.out is None:  # a fake run must never replace the live report
        a.out = ROOT / "reports" / "fake" / a.fake_agent if a.fake_agent else ROOT / "reports"
    return a


def repo_path(p) -> str:
    """A path for the report: relative to the repo (forward slashes) when inside it, so a
    report never carries the local drive or user folder; outside the repo, as given."""
    p = Path(p)
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def make_client(args) -> AgentClient:
    if args.fake_agent:
        from fixtures.fake_agent import FAKE_KEY, FakeAgent
        return AgentClient(FAKE_KEY, "http://fake-agent", transport=FakeAgent(args.fake_agent),
                           sleep=lambda s: None)
    if not os.environ.get(KEY_ENV):
        raise SystemExit(f"set {KEY_ENV} to run live (or use --replay DIR)")
    return AgentClient.from_env()


def main(argv=None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    expected = build_expected()
    by_id = {e.id: e for e in expected}
    base_judge = JudgeRunner.from_env()
    stopped = None

    if args.replay:
        folder = args.replay
        attempts = load_attempts(folder)
        if not attempts:
            print(f"nothing to replay in {folder}")
            return 2
        manifest = read_manifest(folder)
        meta = {"mode": "replay", "base_url": manifest.get("base_url", "?"),
                "runs": int(manifest.get("runs") or max(a.run for a in attempts))}
        judge = CountingJudge(base_judge)  # recorded verdicts work without a key
    else:
        try:
            client = make_client(args)
        except SystemExit as e:
            print(e)
            return 2
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        default = ROOT / "recordings" / ("fake_agent/" + args.fake_agent if args.fake_agent else "live/" + stamp)
        folder = args.record_dir or default
        meta = {"mode": "fake agent: " + args.fake_agent if args.fake_agent else "live",
                "base_url": client.base_url, "runs": args.runs}
        write_manifest(folder, base_url=client.base_url, runs=args.runs, started=now(), mode=meta["mode"])
        print(f"asking {len(expected)} questions x {args.runs} runs at {client.base_url}, saving to {folder}")
        try:
            attempts = collect_live(client, expected, args.runs, folder, args.workers,
                                    progress=lambda q, r, res: print(
                                        f"  q{q:02d} run {r:02d}: {res.status} "
                                        f"{'' if res.ok else res.error}".rstrip()))
        except AuthError as err:
            stopped = f"run stopped early: assistant answered HTTP {err.status} ({err})"
            print(stopped)
            if err.status == 401 and not load_attempts(folder):
                return 2
            attempts = load_attempts(folder)
        judge = CountingJudge(base_judge) if base_judge.live else None

    evals = evaluate_attempts(attempts, by_id, judge)
    reviews_file = args.reviews or Path(folder) / REVIEWS_FILE
    try:
        reviews = load_reviews(reviews_file)
    except ReviewError as err:
        print(f"bad reviews file: {err}")
        return 2
    applied, unused = apply_reviews(evals, reviews)
    summaries = summarise(expected, evals)
    decision = decide(summaries, meta["runs"])
    decision.warnings += unused
    if stopped:
        decision.blocking.insert(0, stopped)
        decision.ship = False
    meta.update(recordings=repo_path(folder), judge_mode=judge_mode(judge), generated=now(),
                reviews_file=repo_path(reviews_file), reviews_applied=len(applied))

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text(render_md(decision, summaries, evals, meta, applied), encoding="utf-8")
    report_json = render_json(decision, summaries, evals, meta, applied)
    (args.out / "report.json").write_text(report_json, encoding="utf-8")
    (args.out / "report.html").write_text(render_html(json.loads(report_json)), encoding="utf-8")
    print(f"\n{'SHIP' if decision.ship else 'NO SHIP'}")
    for b in decision.blocking:
        print(f"  blocking: {b}")
    for w in decision.warnings:
        print(f"  warning:  {w}")
    print(f"judge: {meta['judge_mode']}")
    if applied:
        print(f"human reviews applied: {', '.join(a.review.run_id for a in applied)}")
    print(f"written: {args.out / 'report.md'}, {args.out / 'report.json'}, {args.out / 'report.html'}")
    return 0 if decision.ship else 1


if __name__ == "__main__":
    sys.exit(main())
