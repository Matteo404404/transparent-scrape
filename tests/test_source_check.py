import httpx

from transparent_scrape.core.source_check import Check, markdown, run_checks


def test_status_moves_and_expected_refusals():
    def handler(req):
        if req.url.path == "/old":
            return httpx.Response(301, headers={"Location": "https://example.org/new"})
        if req.url.path == "/new":
            return httpx.Response(200)
        if req.url.path == "/refused":
            return httpx.Response(403)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    rows = run_checks(
        (
            Check("moved", "https://example.org/old"),
            Check("gone", "https://example.org/gone"),
            Check("latest", "https://example.org/old", redirects=True),
            Check("refused", "https://example.org/refused", frozenset({200, 403}), "known"),
        ),
        client,
    )
    by = {r["source"]: r for r in rows}
    assert by["moved"]["moved"] and by["moved"]["ok"]
    assert not by["gone"]["ok"]
    assert not by["latest"]["moved"]
    assert by["refused"]["ok"] and by["refused"]["note"] == "known"
    table = markdown(rows)
    assert "moved to https://example.org/new" in table and "FAILED" in table
