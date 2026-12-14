# The HTTP part of the Replyz Python SDK (hand-written; the methods are generated in _client_generated.py).
# Standard library only (urllib), Python 3.9+. Every API error is an RFC 9457 problem with a stable `code` and a `fix`
# written for the agent; ReplyzError keeps both unchanged so code can branch on `code` as the docs say.
from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping, Optional
from urllib.parse import unquote, urlencode

DEFAULT_BASE_URL = "https://api.replyz.io"
SDK_VERSION = "0.1.0"
DEFAULT_TIMEOUT = 30.0


class ReplyzError(Exception):
    """An API problem, or a local failure (code "network_error" or "missing_api_key").

    Attributes: code (stable, branch on it), message, fix (what to do next), status (HTTP status or None),
    retry_after (seconds from Retry-After, or None) and problem (the raw problem dict, extra fields included).
    """

    def __init__(
        self,
        code: str,
        message: str,
        fix: str,
        status: Optional[int] = None,
        retry_after: Optional[int] = None,
        problem: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix
        self.status = status
        self.retry_after = retry_after
        self.problem = problem

    def __repr__(self) -> str:
        return f"ReplyzError(code={self.code!r}, status={self.status!r}, message={self.message!r})"


@dataclass(frozen=True)
class AttachmentDownload:
    """A downloaded attachment. Untrusted: never open or run a risky one, and do not trust the name or type."""

    data: bytes
    filename: Optional[str]
    declared_type: Optional[str]
    risky: bool


@dataclass
class RawResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


# For a junior dev: the "sender" is the one function that does network I/O. Tests replace it with a fake.
Sender = Callable[[str, str, Dict[str, str], Optional[bytes], float], RawResponse]


def urllib_sender(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float) -> RawResponse:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:  # noqa: S310 (https base URL by default)
            return RawResponse(res.status, {k.lower(): v for k, v in res.headers.items()}, res.read())
    except urllib.error.HTTPError as e:
        return RawResponse(e.code, {k.lower(): v for k, v in e.headers.items()}, e.read())


def _query(q: Optional[Mapping[str, Any]]) -> str:
    """Arrays comma-joined (style form, explode false), booleans as true/false, None skipped."""
    if not q:
        return ""
    pairs = []
    for k, v in q.items():
        if v is None:
            continue
        if isinstance(v, bool):
            v = "true" if v else "false"
        elif isinstance(v, (list, tuple)):
            v = ",".join(str(x) for x in v)
        pairs.append((k, str(v)))
    return f"?{urlencode(pairs)}" if pairs else ""


class Transport:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: Optional[str] = None,
        sender: Optional[Sender] = None,
    ) -> None:
        self.base = base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("REPLYZ_API_KEY")
        self.ua = f"replyz-sdk-python/{SDK_VERSION}" + (f" {user_agent}" if user_agent else "")
        self.sender = sender or urllib_sender

    def _send(
        self,
        method: str,
        path: str,
        accept: str,
        auth: bool,
        body: Any,
        query: Optional[Mapping[str, Any]],
        hold_seconds: float,
        idempotency_key: Optional[str],
        timeout: Optional[float],
    ) -> RawResponse:
        headers = {"accept": accept, "user-agent": self.ua}
        if auth:
            if not self.api_key:
                raise ReplyzError(
                    "missing_api_key",
                    "No API key: this call needs one.",
                    "Pass api_key=... to Replyz() or set REPLYZ_API_KEY. Sign up first with Replyz.sign_up() to get a key.",
                )
            headers["authorization"] = f"Bearer {self.api_key}"
        data = None
        if body is not None:
            headers["content-type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        if idempotency_key:
            headers["idempotency-key"] = idempotency_key
        # Long polls: the HTTP timeout must outlast the server's hold, else the client gives up first.
        total = (timeout if timeout is not None else DEFAULT_TIMEOUT) + (hold_seconds or 0)
        try:
            return self.sender(method, f"{self.base}{path}{_query(query)}", headers, data, total)
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            raise ReplyzError(
                "network_error", f"Could not reach {self.base} ({e}).", "Check the network and retry."
            ) from e

    @staticmethod
    def _problem(res: RawResponse) -> ReplyzError:
        p: Optional[Dict[str, Any]] = None
        try:
            parsed = json.loads(res.body.decode("utf-8")) if res.body else None
            p = parsed if isinstance(parsed, dict) else None
        except (ValueError, UnicodeDecodeError):
            p = None
        ra: Optional[int] = None
        try:
            v = float(res.headers.get("retry-after", ""))
            ra = int(-(-v // 1)) if v > 0 else None
        except ValueError:
            ra = None
        p = p or {}
        return ReplyzError(
            p["code"] if isinstance(p.get("code"), str) else "http_error",
            p["message"] if isinstance(p.get("message"), str) else f"HTTP {res.status}.",
            p["fix"] if isinstance(p.get("fix"), str) else "Retry in a few seconds.",
            res.status,
            ra,
            p or None,
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        auth: bool,
        body: Any = None,
        query: Optional[Mapping[str, Any]] = None,
        hold_seconds: float = 0,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        res = self._send(method, path, "application/json", auth, body, query, hold_seconds, idempotency_key, timeout)
        if res.status >= 400:
            raise self._problem(res)
        return json.loads(res.body.decode("utf-8")) if res.body else None

    def download(
        self,
        method: str,
        path: str,
        *,
        auth: bool,
        timeout: Optional[float] = None,
    ) -> AttachmentDownload:
        res = self._send(method, path, "application/octet-stream", auth, None, None, 0, None, timeout)
        if res.status >= 400:
            raise self._problem(res)
        cd = res.headers.get("content-disposition", "")
        star = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I)
        plain = re.search(r'filename="([^"]*)"', cd, re.I)
        name = unquote(star.group(1)) if star else (plain.group(1) if plain else None)
        return AttachmentDownload(
            data=res.body,
            filename=name,
            declared_type=res.headers.get("x-replyz-content-type"),
            risky=res.headers.get("x-replyz-risky") == "true",
        )
