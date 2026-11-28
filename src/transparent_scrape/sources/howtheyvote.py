"""HowTheyVote.eu roll-call exports (ODbL): current-term turnout and group loyalty per MEP."""

from __future__ import annotations

import csv
import gzip
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from transparent_scrape.core.config import (
    HTV_MEMBER_VOTES_URL,
    HTV_MEMBERS_URL,
    HTV_VOTES_URL,
)
from transparent_scrape.core.http import download
from transparent_scrape.core.storage import save_json, update_manifest

VALID_POSITIONS = frozenset({"FOR", "AGAINST", "ABSTENTION"})
NON_ATTACHED = "NI"
# First sitting of the 10th parliamentary term
TERM_10_START = "2024-07-16"
# Minimum votes cast to appear in the lowest-loyalty list
RANKING_MIN_VOTES = 500


def _download_gz(url: str, dest: Path, *, force: bool = False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return dest
    return download(url, dest)


def _vote_dates(votes_path: Path) -> dict[str, str]:
    """vote_id -> ISO date (YYYY-MM-DD) from votes.csv.gz."""
    dates: dict[str, str] = {}
    with gzip.open(votes_path, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            vid = (row.get("id") or "").strip()
            ts = (row.get("timestamp") or "").strip()
            if vid and ts:
                dates[vid] = ts[:10]
    return dates


def _group_majority_per_vote(member_votes_path: Path, votes: set[str]) -> dict[tuple[str, str], str]:
    """(vote_id, group_code) -> majority position among group members who voted.

    A tie between positions gives no majority, so nobody counts as voting against it.
    """
    buckets: dict[tuple[str, str], Counter[str]] = {}
    with gzip.open(member_votes_path, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            vote_id = (row.get("vote_id") or "").strip()
            group = (row.get("group_code") or "").strip()
            pos = (row.get("position") or "").strip().upper()
            if vote_id not in votes or not group or group == NON_ATTACHED or pos not in VALID_POSITIONS:
                continue
            buckets.setdefault((vote_id, group), Counter())[pos] += 1

    majority: dict[tuple[str, str], str] = {}
    for key, counts in buckets.items():
        top = counts.most_common(2)
        if len(top) == 1 or top[0][1] > top[1][1]:
            majority[key] = top[0][0]
    return majority


def compute_term_stats(
    member_votes_path: Path,
    votes_path: Path,
    *,
    since: str = TERM_10_START,
) -> tuple[dict[str, dict[str, Any]], int]:
    """Turnout and group loyalty per MEP for roll-call votes on or after `since`.

    turnout: votes cast (for, against, abstain) / roll-call votes the MEP was listed for.
    group_loyalty: votes with the group majority / votes where the group had a majority.
    Non-attached members (NI) are not a group, so they get no loyalty figure.
    """
    votes = {vid for vid, day in _vote_dates(votes_path).items() if day >= since}
    majority = _group_majority_per_vote(member_votes_path, votes)
    stats: dict[str, dict[str, Any]] = {}

    with gzip.open(member_votes_path, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            vote_id = (row.get("vote_id") or "").strip()
            mep_id = (row.get("member_id") or "").strip()
            group = (row.get("group_code") or "").strip()
            pos = (row.get("position") or "").strip().upper()
            if vote_id not in votes or not mep_id:
                continue
            b = stats.setdefault(
                mep_id,
                {"votes_cast": 0, "did_not_vote": 0, "with_group": 0, "against_group": 0, "group_code": group},
            )
            b["group_code"] = group or b["group_code"]
            if pos == "DID_NOT_VOTE":
                b["did_not_vote"] += 1
                continue
            if pos not in VALID_POSITIONS:
                continue
            b["votes_cast"] += 1
            maj = majority.get((vote_id, group))
            if maj:
                b["with_group" if pos == maj else "against_group"] += 1

    for b in stats.values():
        listed = b["votes_cast"] + b["did_not_vote"]
        b["turnout"] = round(b["votes_cast"] / listed, 4) if listed else None
        compared = b["with_group"] + b["against_group"]
        b["group_loyalty"] = (
            round(b["with_group"] / compared, 4) if compared and b["group_code"] != NON_ATTACHED else None
        )
    return stats, len(votes)


def _load_member_names(members_path: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    if not members_path.exists():
        return names
    with gzip.open(members_path, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            mid = (row.get("id") or "").strip()
            if not mid:
                continue
            first = (row.get("first_name") or "").strip()
            last = (row.get("last_name") or "").strip()
            names[mid] = f"{first} {last}".strip()
    return names


def build_payload(by_mep: dict[str, dict[str, Any]], names: dict[str, str], vote_count: int) -> dict[str, Any]:
    ranked = sorted(
        (
            {"mep_id": mid, "name": names.get(mid), **row}
            for mid, row in by_mep.items()
            if row.get("group_loyalty") is not None and row["votes_cast"] >= RANKING_MIN_VOTES
        ),
        key=lambda r: (r["group_loyalty"], -r["votes_cast"]),
    )
    return {
        "source": "howtheyvote",
        "license": "ODbL-1.0",
        "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "attribution": "HowTheyVote.eu — https://howtheyvote.eu/about",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "term": 10,
        "since": TERM_10_START,
        "vote_count": vote_count,
        "mep_count": len(by_mep),
        "ranking_min_votes": RANKING_MIN_VOTES,
        "by_mep_id": by_mep,
        "lowest_loyalty": ranked[:25],
    }


def compute_from_raw(parsed_dir: Path, raw_dir: Path) -> Path:
    """Recompute voting_summary.json from CSVs already in raw/howtheyvote (no download)."""
    raw_htv = raw_dir / "howtheyvote"
    by_mep, vote_count = compute_term_stats(raw_htv / "member_votes.csv.gz", raw_htv / "votes.csv.gz")
    payload = build_payload(by_mep, _load_member_names(raw_htv / "members.csv.gz"), vote_count)
    # date of the downloaded CSV, not of this computation
    mtime = (raw_htv / "member_votes.csv.gz").stat().st_mtime
    payload["fetched_at"] = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
    out_dir = parsed_dir / "howtheyvote"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = save_json(out_dir / "voting_summary.json", payload)
    update_manifest(parsed_dir, "howtheyvote", {"mep_count": len(by_mep), "vote_count": vote_count, "since": TERM_10_START})
    return path


def fetch_and_parse(
    parsed_dir: Path,
    raw_dir: Path,
    *,
    force: bool = False,
) -> Path:
    raw_htv = raw_dir / "howtheyvote"
    member_votes = _download_gz(HTV_MEMBER_VOTES_URL, raw_htv / "member_votes.csv.gz", force=force)
    members = _download_gz(HTV_MEMBERS_URL, raw_htv / "members.csv.gz", force=force)
    votes = _download_gz(HTV_VOTES_URL, raw_htv / "votes.csv.gz", force=force)

    del member_votes, members, votes  # downloaded into raw_htv; compute reads them there
    return compute_from_raw(parsed_dir, raw_dir)
