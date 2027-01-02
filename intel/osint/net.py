"""Every call to the outside goes through `Fetcher`: retries, a pause per host, a provenance record for every try, and no keys in any log.
In a dry run it only reads the test files named in fixtures/manifest.json and never touches the network."""
from __future__ import annotations

import json
import random
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from .signal import Provenance, digest

UA = {"User-Agent": "Mozilla/5.0 (compatible; signal-log/1.0)"}
TIMEOUT, TRIES, LONGEST_WAIT, BIGGEST = (10, 20), 3, 30, 120_000_000  # the British sanctions list alone has 50 million bytes
SECRET = re.compile(r"key|token|secret|signature|password|auth|session|api_id|api_hash|credential", re.I)
FIXTURES = Path(__file__).parent / "fixtures"


class FetchError(Exception):
    """Its text never holds a key: only the host and what went wrong."""


def redact(url):
    u = urlsplit(url)
    q = [(k, "REDACTED" if SECRET.search(k) and k != "token_id" else v) for k, v in parse_qsl(u.query, keep_blank_values=True)]
    return urlunsplit((u.scheme, u.hostname + (f":{u.port}" if u.port else ""), u.path, urlencode(q), ""))


class Limiter:
    """At least `gap` seconds between two calls to one host, over all collectors of a run."""

    def __init__(self, gap=1.0, clock=time.monotonic, sleep=time.sleep):
        self.gap, self.clock, self.sleep, self.free, self.lock = gap, clock, sleep, {}, threading.Lock()

    def wait(self, host, gap=None):
        with self.lock:
            now = self.clock()
            at = max(now, self.free.get(host, now))
            self.free[host] = at + (self.gap if gap is None else gap)
        if at > now:
            self.sleep(at - now)


@dataclass(frozen=True)
class Reply:
    raw: bytes
    provenance: Provenance

    @property
    def text(self):
        return self.raw.decode("utf8", "replace")

    def json(self):
        return json.loads(self.raw)


class Fetcher:
    def __init__(self, collector, version, limiter=None, log=None, now=None, dry=False, send=requests.request, sleep=time.sleep, fixtures=FIXTURES):
        self.collector, self.version, self.limiter, self.log = collector, version, limiter or Limiter(), log if log is not None else []
        self.now, self.dry, self.send, self.sleep, self.fixtures = now, dry, send, sleep, fixtures
        self.routes = json.loads((fixtures / "manifest.json").read_text("utf8"))["routes"] if dry else []

    def _clock(self):
        return self.now if self.dry else datetime.now(timezone.utc)

    def _note(self, url, attempt, **more):
        self.log.append({"at": self._clock().isoformat(), "collector": self.collector, "version": self.version, "url": redact(url), "attempt": attempt, "fixture": self.dry} | more)

    def record(self, url, raw):
        """Provenance for bytes that came another way, such as the pixels of a picture."""
        p = Provenance(redact(url), self._clock(), self.collector, self.version, digest(raw), len(raw), self.dry)
        self._note(url, 1, sha256=p.payload_sha256, size=p.size)
        return p

    def fixture(self, url):
        for part, file in self.routes:
            if part in url:
                return (self.fixtures / file).read_bytes()
        raise FetchError(f"no test file for {urlsplit(url).hostname}{urlsplit(url).path}")

    def get(self, url, params=None, headers=None, **more):
        return self.ask("GET", url, params, headers, **more)

    def ask(self, method, url, params=None, headers=None, data=None, body=None, gap=None, tries=TRIES):
        params = {k: v for k, v in (params or {}).items() if v is not None}
        full = url + ("&" if "?" in url else "?") * bool(params) + urlencode(params, doseq=True)
        if self.dry:
            raw = self.fixture(full)
            return Reply(raw, self.record(full, raw))
        host, secret = urlsplit(url).hostname, bool(headers or data) or any(SECRET.search(k) for k in params)
        for attempt in range(1, tries + 1):
            self.limiter.wait(host, gap)
            wait, last = 2 ** attempt + random.random(), attempt == tries
            try:  # a request with a key in it never follows a redirect to somewhere else
                r = self.send(method, full, headers=UA | (headers or {}), data=data, json=body, timeout=TIMEOUT, allow_redirects=not secret)
            except requests.RequestException as e:
                self._note(full, attempt, error=type(e).__name__)
                if last:
                    raise FetchError(f"{host}: {type(e).__name__}") from None  # the original text can hold the full address
                self.sleep(wait)
                continue
            if r.status_code == 200:
                if len(r.content) > BIGGEST:
                    raise FetchError(f"{host}: reply too large")
                p = Provenance(redact(full), self._clock(), self.collector, self.version, digest(r.content), len(r.content))
                self._note(full, attempt, status=200, sha256=p.payload_sha256, size=p.size)
                return Reply(r.content, p)
            self._note(full, attempt, status=r.status_code)
            if r.status_code == 429 or r.status_code >= 500:
                asked = r.headers.get("Retry-After", "")
                wait = float(asked) if asked.isdigit() else wait
                if not last and wait <= LONGEST_WAIT:
                    self.sleep(wait)
                    continue
            raise FetchError(f"{host}: HTTP {r.status_code}")
