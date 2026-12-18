"""Weekly check that each source still answers where the toolkit expects it.

Each check reads only the response headers, so large exports are not downloaded.
A redirect to another address is reported as a move. Sources known to refuse
scripted requests list 403 as expected, so the check tells "still refused" from
"now open" without failing every week.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from transparent_scrape.core.config import (
    EC_MEETINGS_BASE,
    EP_API,
    HTV_VOTES_URL,
    LOBBY_ACCRED_XML,
    LOBBY_ORG_XML,
    OPENSANCTIONS_EU_MEPS_CSV,
    PARLTRACK_DUMPS_PAGE,
    PARLTRACK_MEPS_DUMP,
)
from transparent_scrape.core.http import USER_AGENT


@dataclass(frozen=True)
class Check:
    source: str
    url: str
    expected: frozenset[int] = frozenset({200})
    note: str = ""
    redirects: bool = False  # "latest" download links that always forward to a dated file


REFUSED = "refuses scripted requests since 2026-11-28"
PARLTRACK_DOWN = "listing page down (502) since 2026-11-30; dump files still served"
CHECKS: tuple[Check, ...] = (
    Check("ep_api", f"{EP_API}/meps?parliamentary-term=10&format=application%2Fld%2Bjson&limit=1"),
    Check("lobby organisations", LOBBY_ORG_XML, redirects=True),
    Check("lobby accredited", LOBBY_ACCRED_XML, redirects=True),
    Check("ec_meetings", f"{EC_MEETINGS_BASE}?name=meetingscommissionrepresentatives2429"),
    Check("howtheyvote", HTV_VOTES_URL, redirects=True),
    Check("opensanctions", OPENSANCTIONS_EU_MEPS_CSV, redirects=True),
    Check("parltrack", PARLTRACK_MEPS_DUMP),
    Check("parltrack dumps page", PARLTRACK_DUMPS_PAGE, frozenset({200, 502}), PARLTRACK_DOWN),
    Check("wmm", "https://www.wheresmymep.eu/mep/101039"),
    Check("ep_declarations page", "https://www.europarl.europa.eu/meps/en/101039/PAOLO_BORCHIA/declarations", frozenset({200, 403}), REFUSED),
    Check("ep_meetings", "https://www.europarl.europa.eu/meps/standalone-views/en/loadmore-meetings?meetingType=PAST&memberId=101039&termId=10&page=0&pageSize=10", frozenset({200, 403}), REFUSED),
    Check("appf", "https://www.appf.europa.eu/telastatic/cmsdata/301299/2024%20PARTIES%20Contributions%20and%20Donations.xlsx", frozenset({200, 403}), REFUSED),
)


def run_checks(checks: tuple[Check, ...] = CHECKS, client: httpx.Client | None = None) -> list[dict[str, Any]]:
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60.0)
    rows = []
    try:
        for c in checks:
            row: dict[str, Any] = {"source": c.source, "url": c.url, "note": c.note}
            try:
                with client.stream("GET", c.url, headers={"User-Agent": USER_AGENT}) as resp:
                    row["status"] = resp.status_code
                    row["final_url"] = str(resp.url).split("?")[0]
                    row["content_type"] = resp.headers.get("content-type", "")
            except httpx.HTTPError as exc:
                row.update(status=None, final_url="", content_type="", error=str(exc)[:200])
            row["moved"] = not c.redirects and bool(row["final_url"]) and row["final_url"] != c.url.split("?")[0]
            row["ok"] = row["status"] in c.expected
            if c.note and row["status"] == 200:
                row["note"] = "answers again (200)"
            rows.append(row)
    finally:
        if own:
            client.close()
    return rows


def markdown(rows: list[dict[str, Any]]) -> str:
    lines = ["| Source | Status | Result | Note |", "|---|---|---|---|"]
    for r in rows:
        result = "ok" if r["ok"] and not r["moved"] else ("moved to " + r["final_url"] if r["moved"] else "FAILED")
        lines.append(f"| {r['source']} | {r['status']} | {result} | {r.get('note') or r.get('error', '')} |")
    return "\n".join(lines)
