"""Every raw reply from the assistant is saved, one file per question per run:

    recordings/<run folder>/q01_r01.json
    {
      "reply": {...parsed /ask reply, or null...},
      "judge": {...judge verdicts, added later...},
      "raw":   "...the body exactly as received...",
      "meta":  {"qid", "run", "status", "error", "rejected", "attempts", "elapsed_s",
                "retry_log", "base_url", "recorded_at"}
    }
    recordings/<run folder>/manifest.json   (base url, runs, when, judge mode)

The same file format as judge.store.RecordingFile, so the judge can add its
verdicts next to the reply and a replay (CI) needs neither the assistant nor
a judge key. The assistant key is never written.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .client import AskResult

FILE_RE = re.compile(r"q(\d+)_r(\d+)\.json$")


def attempt_path(folder: Path, qid: int, run: int) -> Path:
    return Path(folder) / f"q{qid:02d}_r{run:02d}.json"


def save_attempt(folder: Path, qid: int, run: int, res: AskResult, base_url: str) -> Path:
    path = attempt_path(folder, qid, run)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "reply": res.reply,
        "judge": {},
        "raw": res.raw,
        "meta": {"qid": qid, "run": run, "question": res.question, "status": res.status, "error": res.error,
                 "rejected": res.rejected, "attempts": res.attempts, "elapsed_s": round(res.elapsed_s, 3),
                 "retry_log": res.retry_log, "base_url": base_url,
                 "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
    }
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_manifest(folder: Path, **info) -> None:
    Path(folder).mkdir(parents=True, exist_ok=True)
    (Path(folder) / "manifest.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n",
                                                encoding="utf-8")


def read_manifest(folder: Path) -> dict:
    p = Path(folder) / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@dataclass
class Attempt:
    qid: int
    run: int
    reply: dict | None
    error: str | None
    rejected: bool
    path: Path


def load_attempts(folder: Path) -> list[Attempt]:
    out = []
    for p in sorted(Path(folder).glob("q*_r*.json")):
        m = FILE_RE.search(p.name)
        if not m:
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        meta = d.get("meta", {})
        out.append(Attempt(int(m.group(1)), int(m.group(2)), d.get("reply"), meta.get("error"),
                           bool(meta.get("rejected")), p))
    return out
