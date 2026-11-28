from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from transparent_scrape.core.rate_limit import ep_limiter, web_limiter

DEFAULT_TIMEOUT = 120.0
USER_AGENT = "transparent-scrape/0.3 (+https://github.com/Matteo404404/transparent-scrape)"

# Retry only what can succeed later: rate limiting and server-side errors. Any other 4xx
# (403 refused, 404 moved) fails at once instead of repeating a refused request.
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER = 120.0


def _client() -> httpx.Client:
    return httpx.Client(follow_redirects=True, timeout=DEFAULT_TIMEOUT)


# tests replace this to serve canned responses
client_factory: Callable[[], httpx.Client] = _client


def _retry_after(resp: httpx.Response | None) -> float | None:
    value = resp.headers.get("Retry-After") if resp is not None else None
    if value and value.strip().isdigit():
        return min(float(value), MAX_RETRY_AFTER)
    return None


def _send(url: str, headers: dict[str, str], retries: int, limiter, *, stream_to: Path | None = None) -> httpx.Response:
    last_err: Exception | None = None
    for attempt in range(retries):
        if limiter is not None:
            limiter.wait()
        resp: httpx.Response | None = None
        try:
            with client_factory() as client:
                if stream_to is None:
                    resp = client.get(url, headers=headers)
                    if resp.status_code != 304:
                        resp.raise_for_status()
                    return resp
                with client.stream("GET", url, headers=headers) as resp:
                    if resp.status_code == 304:
                        return resp
                    resp.raise_for_status()
                    tmp = stream_to.with_suffix(stream_to.suffix + ".part")
                    with tmp.open("wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                            f.write(chunk)
                    tmp.replace(stream_to)
                    return resp
        except httpx.HTTPStatusError as exc:
            last_err = exc
            if exc.response.status_code not in RETRY_STATUS:
                break
            resp = exc.response
        except httpx.TransportError as exc:
            last_err = exc
        if attempt + 1 < retries:
            time.sleep(_retry_after(resp) or 2**attempt)
    raise RuntimeError(f"GET failed: {url}: {last_err}") from last_err


def _cache_file(dest: Path) -> Path:
    return dest.with_name(dest.name + ".http.json")


def download(url: str, dest: Path, retries: int = 3, *, user_agent: str = USER_AGENT, cache: bool = True) -> Path:
    """Stream url to dest. With cache, an unchanged file (ETag / Last-Modified) is not downloaded again."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": user_agent}
    meta_path = _cache_file(dest)
    if cache and dest.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("url") == url:
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                headers["If-Modified-Since"] = meta["last_modified"]
    resp = _send(url, headers, retries, web_limiter, stream_to=dest)
    if resp.status_code != 304 and cache:
        meta_path.write_text(
            json.dumps({"url": url, "etag": resp.headers.get("ETag"), "last_modified": resp.headers.get("Last-Modified")}),
            encoding="utf-8",
        )
    return dest


def get_text(url: str, retries: int = 3, *, user_agent: str = USER_AGENT) -> str:
    return _send(url, {"User-Agent": user_agent}, retries, web_limiter).text


def get_json(
    url: str,
    headers: dict | None = None,
    retries: int = 3,
    *,
    rate_limit: bool = True,
) -> dict[str, Any]:
    h = {"Accept": "application/ld+json", "User-Agent": USER_AGENT, **(headers or {})}
    try:
        resp = _send(url, h, retries, ep_limiter if rate_limit else None)
    except RuntimeError as exc:
        cause = exc.__cause__
        if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code == 404:
            return {"data": []}  # the EP API answers 404 when an MEP has no declarations
        raise
    if resp.status_code == 204 or not resp.content.strip():
        return {"data": []}
    return resp.json()
