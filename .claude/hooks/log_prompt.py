"""Claude Code hook: append every prompt and response to prompt-log.md.

UserPromptSubmit -> writes the user's prompt.
Stop             -> writes the assistant's reply text (plus a one-line list of tools used)
                    for the turn that just finished, read from the session transcript.
"""
import json
import os
import re
import sys
from datetime import datetime

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG = os.path.join(ROOT, "prompt-log.md")


# never log a key: the assistant key, the judge keys, and anything shaped like an Anthropic key
SECRET_ENVS = ("AGENT_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY")
ANTHROPIC_KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")


def redact(text):
    for name in SECRET_ENVS:
        key = os.environ.get(name)
        if key and len(key) >= 8:
            text = text.replace(key, f"<redacted {name}>")
    return ANTHROPIC_KEY.sub("<redacted key>", text)


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def append(text):
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as f:
        if new:
            f.write("# Prompt log\n\nEvery prompt I gave my AI tool (Claude Code) and its reply, logged automatically by a hook (`.claude/hooks/log_prompt.py`).\n\n")
        f.write(text)


def last_turn(transcript_path):
    """Return (reply_text, tools_used) for the assistant messages after the last real user prompt."""
    lines = []
    with open(transcript_path, encoding="utf-8") as f:
        for line in f:
            try:
                lines.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    start = 0
    for i, e in enumerate(lines):
        if e.get("type") == "user":
            c = e.get("message", {}).get("content")
            if isinstance(c, str) or (isinstance(c, list) and any(b.get("type") == "text" for b in c if isinstance(b, dict))):
                start = i
    texts, tools = [], []
    for e in lines[start + 1:]:
        if e.get("type") != "assistant":
            continue
        for b in e.get("message", {}).get("content", []) or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and b.get("text", "").strip():
                texts.append(b["text"].strip())
            elif b.get("type") == "tool_use":
                tools.append(b.get("name", "?"))
    return "\n\n".join(texts), tools


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    event = data.get("hook_event_name")
    if event == "UserPromptSubmit":
        prompt = redact(data.get("prompt", "").strip())
        append(f"---\n\n## Prompt ({now()})\n\n{prompt}\n\n")
    elif event == "Stop":
        tp = data.get("transcript_path")
        if not tp or not os.path.exists(tp):
            return
        reply, tools = last_turn(tp)
        reply = redact(reply)
        tool_line = ""
        if tools:
            counts = {}
            for t in tools:
                counts[t] = counts.get(t, 0) + 1
            tool_line = "_Tools used: " + ", ".join(f"{k} x{v}" for k, v in counts.items()) + "_\n\n"
        append(f"### Response ({now()})\n\n{tool_line}{reply}\n\n")


if __name__ == "__main__":
    main()
