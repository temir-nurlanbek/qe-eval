"""HTTP client for the assistant under test (a black box we reach only through its API).

    key       AGENT_API_KEY  (env only; never logged, never written to a recording)
    base url  AGENT_URL      (default: the take-home service; point it at a new version)

POST /ask with a 60 s timeout (the container may be cold). Retries, with backoff:
    5xx, 429, timeout, dropped connection   -> retry (up to max_attempts in total)
    400                                     -> no retry: the question was rejected
    401 / 403                               -> no retry, AuthError: stop the whole run
                                               (403 = the time window is over)
The transport is injectable so tests run against a fake assistant, never the network.
"""
from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

DEFAULT_URL = "https://qe-takehome-agent.whiteocean-2fd4a09a.westus3.azurecontainerapps.io"
KEY_ENV, URL_ENV = "AGENT_API_KEY", "AGENT_URL"
TIMEOUT_S = 60
MAX_ATTEMPTS = 4          # 1 try + 3 retries
BACKOFF_S = (2, 5, 10)    # wait before retry 1, 2, 3


class AgentError(Exception):
    pass


class AuthError(AgentError):
    """401 (bad / missing key) or 403 (window over). Retrying cannot help."""

    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status


@dataclass
class HttpResponse:
    status: int
    body: str


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> HttpResponse:
    """The real network transport. Raises TimeoutError / ConnectionError for transient failures."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return HttpResponse(r.status, r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        return HttpResponse(e.code, e.read().decode("utf-8", errors="replace"))
    except (TimeoutError, socket.timeout) as e:
        raise TimeoutError(str(e)) from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise TimeoutError(str(e.reason)) from e
        raise ConnectionError(str(e.reason)) from e
    except (ConnectionError, OSError) as e:
        raise ConnectionError(str(e)) from e


@dataclass
class AskResult:
    """One question asked once (after any retries)."""
    question: str
    status: int | None            # final HTTP status; None if no response at all
    raw: str | None               # the raw response body, exactly as received
    reply: dict | None            # parsed /ask reply, only for a usable 200
    error: str | None = None      # why there is no usable reply
    rejected: bool = False        # 400: the assistant refused a listed question
    attempts: int = 1
    elapsed_s: float = 0.0
    retry_log: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.reply is not None


class AgentClient:
    def __init__(self, api_key: str, base_url: str | None = None, transport=urllib_transport,
                 timeout: float = TIMEOUT_S, max_attempts: int = MAX_ATTEMPTS,
                 backoff: tuple = BACKOFF_S, sleep=time.sleep):
        if not api_key:
            raise ValueError(f"no assistant key: set {KEY_ENV}")
        self._key = api_key
        self.base_url = (base_url or DEFAULT_URL).rstrip("/")
        self.transport, self.timeout = transport, timeout
        self.max_attempts, self.backoff, self.sleep = max_attempts, backoff, sleep

    @classmethod
    def from_env(cls, **kw) -> "AgentClient":
        return cls(os.environ.get(KEY_ENV, ""), os.environ.get(URL_ENV) or DEFAULT_URL, **kw)

    def __repr__(self):  # never show the key
        return f"AgentClient({self.base_url!r})"

    def _headers(self, auth: bool) -> dict:
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth:
            h["Authorization"] = f"Bearer {self._key}"
        return h

    def ask(self, question: str) -> AskResult:
        body = json.dumps({"question": question}).encode()
        log, start = [], time.monotonic()
        last_status, last_raw, last_err = None, None, ""
        for attempt in range(1, self.max_attempts + 1):
            try:
                resp = self.transport("POST", f"{self.base_url}/ask", self._headers(True), body, self.timeout)
            except (TimeoutError, ConnectionError) as e:
                kind = "timeout" if isinstance(e, TimeoutError) else "connection error"
                last_status, last_raw, last_err = None, None, f"{kind}: {e}"
                log.append(f"attempt {attempt}: {last_err}")
            else:
                last_status, last_raw = resp.status, resp.body
                if resp.status in (401, 403):
                    raise AuthError(resp.status, resp.body)
                if resp.status == 400:
                    return AskResult(question, 400, resp.body, None, f"rejected (400): {_error_text(resp.body)}",
                                     rejected=True, attempts=attempt, elapsed_s=time.monotonic() - start,
                                     retry_log=log)
                if resp.status == 200:
                    try:
                        reply = json.loads(resp.body)
                    except json.JSONDecodeError:
                        reply = None
                    if isinstance(reply, dict) and "final_answer" in reply:
                        return AskResult(question, 200, resp.body, reply, attempts=attempt,
                                         elapsed_s=time.monotonic() - start, retry_log=log)
                    return AskResult(question, 200, resp.body, None, "200 but not a valid /ask reply",
                                     attempts=attempt, elapsed_s=time.monotonic() - start, retry_log=log)
                if resp.status >= 500 or resp.status == 429:
                    last_err = f"HTTP {resp.status}: {_error_text(resp.body)}"
                    log.append(f"attempt {attempt}: {last_err}")
                else:  # other 4xx: not transient
                    return AskResult(question, resp.status, resp.body, None,
                                     f"HTTP {resp.status}: {_error_text(resp.body)}", attempts=attempt,
                                     elapsed_s=time.monotonic() - start, retry_log=log)
            if attempt < self.max_attempts:
                self.sleep(self.backoff[min(attempt - 1, len(self.backoff) - 1)])
        return AskResult(question, last_status, last_raw, None,
                         f"no reply after {self.max_attempts} attempts ({last_err})",
                         attempts=self.max_attempts, elapsed_s=time.monotonic() - start, retry_log=log)

    def get_json(self, path: str, auth: bool = False) -> tuple[int, object]:
        """GET /healthz, /questions (no key) or /session (key; does not start the clock)."""
        resp = self.transport("GET", f"{self.base_url}{path}", self._headers(auth), None, self.timeout)
        try:
            return resp.status, json.loads(resp.body)
        except json.JSONDecodeError:
            return resp.status, resp.body


def _error_text(body: str) -> str:
    try:
        d = json.loads(body)
        if isinstance(d, dict) and "error" in d:
            return str(d["error"])[:200]
    except (json.JSONDecodeError, TypeError):
        pass
    return (body or "")[:200]
