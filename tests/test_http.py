from pathlib import Path

import httpx
import pytest

from transparent_scrape.core import http


@pytest.fixture
def serve(monkeypatch):
    calls = []

    def use(handler):
        def factory():
            return httpx.Client(transport=httpx.MockTransport(lambda req: (calls.append(req), handler(req))[1]))

        monkeypatch.setattr(http, "client_factory", factory)
        monkeypatch.setattr(http.time, "sleep", lambda s: calls.append(("sleep", s)))
        monkeypatch.setattr(http.web_limiter, "wait", lambda: None)
        monkeypatch.setattr(http.ep_limiter, "wait", lambda: None)
        return calls

    return use


def test_403_is_not_retried(serve):
    calls = serve(lambda req: httpx.Response(403))
    with pytest.raises(RuntimeError):
        http.get_text("https://example.org/x")
    assert len([c for c in calls if not isinstance(c, tuple)]) == 1


def test_429_waits_retry_after_then_succeeds(serve):
    answers = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, text="ok")])
    calls = serve(lambda req: next(answers))
    assert http.get_text("https://example.org/x") == "ok"
    assert ("sleep", 7.0) in calls


def test_get_json_404_means_no_data(serve):
    serve(lambda req: httpx.Response(404))
    assert http.get_json("https://example.org/api") == {"data": []}


def test_download_uses_etag_cache(serve, tmp_path: Path):
    def handler(req):
        if req.headers.get("If-None-Match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, content=b"data", headers={"ETag": '"v1"'})

    calls = serve(handler)
    dest = tmp_path / "f.bin"
    http.download("https://example.org/f.bin", dest)
    assert dest.read_bytes() == b"data"
    http.download("https://example.org/f.bin", dest)
    assert dest.read_bytes() == b"data"
    reqs = [c for c in calls if not isinstance(c, tuple)]
    assert reqs[1].headers["If-None-Match"] == '"v1"'
