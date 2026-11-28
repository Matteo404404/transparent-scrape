"""MEP meetings with interest representatives, from the Parliament's own MEP pages.

Each MEP page lists the meetings the MEP declared (Rules of Procedure, Rule 11 and
Annex I). The list loads in pages of ten from a standalone view that needs only the
MEP id and the term. When the MEP picked a registered organisation, the page links
its Transparency Register id; that id is kept exactly as published.

Known limit (November 2026): the Parliament's CDN answers HTTP 403 to non-browser
clients on these pages. The batch stops after a few refusals in a row and reports
it; it never retries with a disguised client.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lxml import html as lxml_html

from transparent_scrape.core.http import USER_AGENT
from transparent_scrape.core.rate_limit import web_limiter
from transparent_scrape.core.storage import load_json, save_json, save_text, update_manifest

PAGE_SIZE = 10
LIST_URL = (
    "https://www.europarl.europa.eu/meps/standalone-views/en/loadmore-meetings"
    "?meetingType=PAST&memberId={mep_id}&termId={term}&page={page}&pageSize=10"
)
PAGE_URL = "https://www.europarl.europa.eu/meps/en/{mep_id}/meetings/past"
_REGISTER_ID = re.compile(r"[?&]id=([0-9]{4,}-[0-9]{2})")


class Blocked(RuntimeError):
    """The site refused the request (HTTP 401/403/429)."""


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _texts(node, cls: str) -> list[str]:
    found = node.xpath(f'.//*[contains(@class,"{cls}")]')
    return [t for t in (_clean(n.text_content()) for n in found) if t]


def _attendees(node) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for span in node.xpath('.//span[contains(@class,"es_document-subtitle-author")]'):
        links = span.xpath(".//a")
        for a in links:
            name = _clean(a.text_content())
            m = _REGISTER_ID.search(a.get("href") or "")
            if name:
                out.append({"name": name, "register_id": m.group(1) if m else None})
        # names without a register link sit as plain text, one per line
        for chunk in [span.text or ""] + [a.tail or "" for a in links]:
            for line in chunk.splitlines():
                name = _clean(line)
                if name:
                    out.append({"name": name, "register_id": None})
    return out


def parse_meetings_html(text: str) -> list[dict[str, Any]]:
    """Meetings in one page of the standalone view (or in the full MEP page)."""
    if "es_document" not in text:
        return []
    doc = lxml_html.fromstring(text)
    rows: list[dict[str, Any]] = []
    for node in doc.xpath('//div[contains(concat(" ", normalize-space(@class), " "), " es_document ")]'):
        titles = _texts(node, "es_document-title")
        dates = node.xpath(".//time/@datetime")
        locations = _texts(node, "es_document-subtitle-location")
        capacities = _texts(node, "es_document-subtitle-capacity")
        rows.append(
            {
                "title": titles[0] if titles else "",
                "date": dates[0] if dates else None,
                "location": locations[0] if locations else "",
                "capacity": capacities[0] if capacities else "",
                "procedures": _texts(node, "es_document-subtitle-reference"),
                "committees": _texts(node, "es_badge-committee"),
                "attendees": _attendees(node),
            }
        )
    return rows


def _get(url: str) -> tuple[int, str]:
    import httpx

    web_limiter.wait()
    with httpx.Client(follow_redirects=True, timeout=60.0) as client:
        resp = client.get(url, headers={"User-Agent": USER_AGENT})
    return resp.status_code, resp.text


def fetch_mep(mep_id: str, raw_dir: Path, *, term: int = 10, max_pages: int = 80) -> list[dict[str, Any]]:
    """All past meetings of one MEP. Pages already saved in raw_dir are reused."""
    meetings: list[dict[str, Any]] = []
    for page in range(max_pages):
        cached = raw_dir / str(mep_id) / f"p{page}.html"
        if cached.exists():
            text = cached.read_text(encoding="utf-8")
        else:
            status, text = _get(LIST_URL.format(mep_id=mep_id, term=term, page=page))
            if status in (401, 403, 429):
                raise Blocked(f"HTTP {status} for MEP {mep_id}")
            if status != 200:
                raise RuntimeError(f"HTTP {status} for MEP {mep_id} page {page}")
            save_text(cached, text)
        rows = parse_meetings_html(text)
        meetings.extend(rows)
        if len(rows) < PAGE_SIZE:
            break
    return meetings


def mep_payload(mep_id: str, meetings: list[dict[str, Any]], term: int) -> dict[str, Any]:
    return {
        "source": "ep_meetings",
        "mep_id": str(mep_id),
        "term": term,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source_url": PAGE_URL.format(mep_id=mep_id),
        "meeting_count": len(meetings),
        "meetings": meetings,
    }


_MEMBER_IN_PAGE = re.compile(r"(?:memberId=|/meps/en/)(\d{3,7})\b")


def import_saved(folder: Path, parsed_dir: Path, *, term: int = 10) -> dict[str, Any]:
    """Parse meeting pages saved by hand (browser "Save page", or the paged standalone views).

    The MEP id is taken from the page (memberId=... or /meps/en/{id}/) or else from a number
    at the start of the file name. Meetings from several files of one MEP are merged; the
    same meeting saved twice is kept once. Files without an id are reported, not guessed.
    """
    by_mep: dict[str, dict[str, Any]] = {}
    skipped: list[str] = []
    for path in sorted(folder.glob("*.htm*")):
        text = path.read_text(encoding="utf-8", errors="replace")
        m = _MEMBER_IN_PAGE.search(text) or re.match(r"(\d{3,7})(?!\d)", path.name)
        if not m:
            skipped.append(path.name)
            continue
        bucket = by_mep.setdefault(m.group(1), {"meetings": {}, "files": []})
        bucket["files"].append(path.name)
        for row in parse_meetings_html(text):
            key = (row["date"], row["title"], tuple(a["name"] for a in row["attendees"]))
            bucket["meetings"].setdefault(key, row)
    out_dir = parsed_dir / "ep_meetings"
    for mep_id, bucket in by_mep.items():
        meetings = sorted(bucket["meetings"].values(), key=lambda r: r.get("date") or "", reverse=True)
        payload = mep_payload(mep_id, meetings, term)
        payload["imported_from"] = bucket["files"]
        save_json(out_dir / f"{mep_id}.json", payload)
    meta = {"imported_meps": len(by_mep), "skipped_files": skipped}
    update_manifest(parsed_dir, "ep_meetings_import", {"imported_meps": len(by_mep), "skipped_files": len(skipped)})
    return meta


def fetch_batch(
    parsed_dir: Path,
    raw_dir: Path,
    *,
    term: int = 10,
    limit: int | None = None,
    mep_ids: list[str] | None = None,
    skip_existing: bool = True,
    max_consecutive_errors: int = 3,
) -> dict[str, Any]:
    """Resumable batch: MEPs with a parsed file are skipped, saved pages are reused.

    Stops after max_consecutive_errors failures in a row (refused or site down).
    """
    out_dir = parsed_dir / "ep_meetings"
    page_dir = raw_dir / "ep_meetings"
    if mep_ids is None:
        roster = load_json(parsed_dir / "meps" / f"term_{term}.json").get("meps") or []
        mep_ids = [str(r["identifier"]) for r in roster]

    done = skipped = streak = 0
    errors: list[dict[str, str]] = []
    stop_reason = ""
    for mep_id in mep_ids:
        if limit is not None and done >= limit:
            break
        out = out_dir / f"{mep_id}.json"
        if skip_existing and out.exists():
            skipped += 1
            continue
        try:
            meetings = fetch_mep(mep_id, page_dir, term=term)
        except Exception as exc:  # refused, network, parse
            errors.append({"mep_id": mep_id, "error": str(exc)[:200]})
            streak += 1
            print(f"[tscrape] ep_meetings: error {mep_id}: {exc}")
            if streak >= max_consecutive_errors:
                stop_reason = f"{streak} errors in a row, last: {exc}"
                print(f"[tscrape] ep_meetings: stopping ({stop_reason}); rerun to resume")
                break
            time.sleep(5 * streak)
            continue
        streak = 0
        save_json(out, mep_payload(mep_id, meetings, term))
        done += 1
        if done % 10 == 0:
            print(f"[tscrape] ep_meetings: {done} MEPs fetched")

    meta = {
        "term": term,
        "meps_in_roster": len(mep_ids),
        "meps_collected": len(list(out_dir.glob("*.json"))) if out_dir.exists() else 0,
        "fetched_now": done,
        "errors": len(errors),
        "stop_reason": stop_reason,
    }
    update_manifest(parsed_dir, "ep_meetings", meta)
    return {**meta, "skipped": skipped, "error_list": errors}
