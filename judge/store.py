"""A recording file holds one assistant reply and the judge verdicts for it.

    {
      "reply": {...the /ask JSON...},
      "judge": {"<cache key>": {...JudgeVerdict...}}
    }

CI replays these files: the reply is re-checked by code, and the judge
verdict is read from here, so no key is needed.
"""
from __future__ import annotations

import json
from pathlib import Path


class RecordingFile:
    def __init__(self, path: str | Path, reply: dict | None = None):
        self.path = Path(path)
        self.data = {"reply": reply, "judge": {}}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            self.data.setdefault("judge", {})
            if reply is not None and self.data.get("reply") != reply:
                # a different reply invalidates the old verdicts
                self.data = {"reply": reply, "judge": {}}

    @property
    def reply(self) -> dict | None:
        return self.data.get("reply")

    def get_verdict(self, key: str) -> dict | None:
        return self.data["judge"].get(key)

    def put_verdict(self, key: str, verdict: dict) -> None:
        self.data["judge"][key] = verdict

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
