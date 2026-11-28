"""EU Transparency Register — download and parse."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from lxml import etree

from transparent_scrape.core.config import LOBBY_ACCRED_XML, LOBBY_ORG_XML
from transparent_scrape.core.http import download
from transparent_scrape.core.storage import save_json, update_manifest
from transparent_scrape.core.tags import tag_evidence

ORG_FILENAME = "lobby_organisations.xml"
ACCRED_FILENAME = "lobby_accredited.xml"


def fetch_lobby_register(raw_dir: Path) -> list[Path]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    org_path = download(LOBBY_ORG_XML, raw_dir / ORG_FILENAME)
    accred_path = download(LOBBY_ACCRED_XML, raw_dir / ACCRED_FILENAME)
    return [org_path, accred_path]


def _text(el: etree._Element | None) -> str:
    if el is None:
        return ""
    return (el.text or "").strip()


def _child_by_suffix(parent: etree._Element, suffix: str) -> etree._Element | None:
    for c in parent:
        if c.tag.endswith(suffix):
            return c
    return None


def _budget_max(ir: etree._Element) -> int | None:
    for costs in ir.iter():
        if not costs.tag.endswith("costs"):
            continue
        for mx in costs.iter():
            if mx.tag.endswith("max") and mx.text:
                try:
                    return int(mx.text.replace(",", "").strip())
                except ValueError:
                    pass
    return None


_KIND = {
    "ClosedYearIntermediaryFinancialInformation": "own_interests",
    "ClosedYearNGOFinancialInformation": "non_commercial",
    "ClosedYearClientFinancialInformation": "consultancy",
}


def _kid(parent: etree._Element | None, name: str) -> etree._Element | None:
    if parent is None:
        return None
    for c in parent:
        if isinstance(c.tag, str) and _local(c.tag) == name:
            return c
    return None


def _kids(parent: etree._Element | None, name: str) -> list[etree._Element]:
    if parent is None:
        return []
    return [c for c in parent if isinstance(c.tag, str) and _local(c.tag) == name]


def _int(text: str | None) -> int | None:
    try:
        return int(round(float((text or "").replace(",", "").strip())))
    except ValueError:
        return None


def _amount(el: etree._Element | None) -> dict[str, int | None] | None:
    """Exact figure or declared range in EUR, as {"min", "max"} (equal when exact)."""
    if el is None:
        return None
    exact = _int(_text(_kid(el, "absoluteCost")))
    if exact is not None:
        return {"min": exact, "max": exact}
    rng = _kid(el, "range")
    lo, hi = _int(_text(_kid(rng, "min"))), _int(_text(_kid(rng, "max")))
    if lo is None and hi is None:
        return None
    return {"min": lo, "max": hi}


def _named_amounts(parent: etree._Element | None, item: str, label: str, amount_tag: str) -> list[dict]:
    rows = []
    for node in _kids(parent, item):
        name = _text(_kid(node, label))
        if name:
            rows.append({"name": name, "amount_eur": _amount(_kid(node, amount_tag))})
    return rows


def parse_finance(ir: etree._Element) -> dict | None:
    """Closed-year money fields from <financialData>, all self-declared by the organisation."""
    closed = _kid(_kid(ir, "financialData"), "closedYear")
    if closed is None or len(closed) == 0:  # new organisations publish an empty <closedYear/>
        return None
    grants = _named_amounts(_kid(closed, "grants"), "grant", "source", "amount")
    out = {
        "kind": _KIND.get(closed.get("type") or "", "other"),
        "period_start": _text(_kid(closed, "startDate")) or None,
        "period_end": _text(_kid(closed, "endDate")) or None,
        "lobby_costs_eur": _amount(_kid(closed, "costs")),
        "total_budget_eur": _amount(_kid(closed, "totalBudget")),
        "revenue_eur": _amount(_kid(closed, "totalAnnualRevenue")),
        "eu_grants": grants,
        "eu_grants_total_eur": sum((g["amount_eur"] or {}).get("max") or 0 for g in grants) or None,
        "funding_sources": [
            _text(_kid(fs, "source")) for fs in _kids(_kid(closed, "fundingSources"), "fundingSource")
            if _text(_kid(fs, "source"))
        ],
        "contributions": _named_amounts(_kid(closed, "contributions"), "contributor", "name", "amount"),
        "clients": _named_amounts(_kid(closed, "clients"), "client", "name", "revenue"),
        "intermediaries": _named_amounts(
            _kid(closed, "intermediaries"), "intermediary", "name", "representationCosts"
        ),
    }
    return out


def _free_text(el: etree._Element | None, limit: int) -> str:
    text = _text(el).replace("\r", "")
    return "" if text.upper() in ("", "N/A", "NA", "NONE", "-") else text[:limit]


def parse_profile_extras(ir: etree._Element) -> dict:
    """Staff, memberships and dates that sit next to the money fields."""
    members = _kid(ir, "members")
    structure = _kid(ir, "structure")
    try:
        fte = float(_text(_kid(members, "membersFTE")))
    except ValueError:
        fte = None
    return {
        "registration_date": _text(_kid(ir, "registrationDate"))[:10] or None,
        "last_update": _text(_kid(ir, "lastUpdateDate"))[:10] or None,
        "staff_persons": _int(_text(_kid(members, "members"))),
        "staff_fte": round(fte, 2) if fte is not None else None,
        "member_of": _free_text(_kid(structure, "isMemberOf"), 600),
        "has_members": _free_text(_kid(structure, "organisationMembers"), 600),
        "intergroups": _free_text(_kid(ir, "interOrUnofficalGroupings"), 400),
    }


def parse_organizations(xml_path: Path) -> Iterator[dict]:
    parser = etree.XMLParser(recover=True, huge_tree=True)
    tree = etree.parse(str(xml_path), parser)
    for ir in tree.iter():
        if not ir.tag.endswith("interestRepresentative"):
            continue

        reg_id = _text(_child_by_suffix(ir, "identificationCode"))
        name_block = _child_by_suffix(ir, "name")
        name_el = _child_by_suffix(name_block, "originalName") if name_block is not None else None
        if name_el is None:
            for c in ir.iter():
                if c.tag.endswith("originalName"):
                    name_el = c
                    break
        name = _text(name_el)
        acronym = _text(_child_by_suffix(ir, "acronym"))
        category = _text(_child_by_suffix(ir, "registrationCategory"))
        country = ""
        for c in ir.iter():
            if c.tag.endswith("country") and c.text:
                country = c.text.strip()
                break

        goals = _text(_child_by_suffix(ir, "goals"))

        interests = []
        for block in ir.iter():
            if block.tag.endswith("interests"):
                for item in block:
                    if item.tag.endswith("interest"):
                        for nm in item:
                            if nm.tag.endswith("name") and nm.text:
                                interests.append(nm.text.strip())
        interests = interests[:20]

        ep_acc = 0
        for c in ir.iter():
            if c.tag.endswith("EPAccreditedNumber") and c.text:
                try:
                    ep_acc = int(float(c.text))
                except ValueError:
                    pass
                break

        legislative = ""
        for c in ir.iter():
            if c.tag.endswith("EULegislativeProposals"):
                legislative = _text(c)[:2000]
                break

        evidence = tag_evidence({"name": name, "acronym": acronym, "goals": goals, "legislative": legislative})
        tags = sorted(evidence)

        yield {
            "register_id": reg_id,
            "name": name,
            "acronym": acronym,
            "category": category,
            "country": country,
            "goals": goals[:1500] if goals else "",
            "interests": interests[:15],
            "ep_accredited": ep_acc,
            "budget_max_eur": _budget_max(ir),
            "tags": tags,
            "tag_evidence": evidence,
            "finance": parse_finance(ir),
            **parse_profile_extras(ir),
            "register_url": (
                f"https://transparency-register.europa.eu/search-register-or-update/"
                f"organisation-detail_en?id={reg_id}"
                if reg_id
                else ""
            ),
        }


def load_organizations(xml_path: Path, limit: int | None = None) -> list[dict]:
    rows = []
    for row in parse_organizations(xml_path):
        rows.append(row)
        if limit and len(rows) >= limit:
            break
    return rows


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _child_text(node: etree._Element, name: str) -> str:
    for c in node:
        if _local(c.tag) == name and c.text:
            return c.text.strip()
    return ""


def load_accredited(xml_path: Path) -> list[dict]:
    rows = []
    parser = etree.XMLParser(recover=True, huge_tree=True)
    tree = etree.parse(str(xml_path), parser)
    for node in tree.iter():
        if _local(node.tag) != "accreditedPerson":
            continue
        reg_id = _child_text(node, "orgIdentificationCode")
        rows.append(
            {
                "register_id": reg_id,
                "first_name": _child_text(node, "firstName"),
                "last_name": _child_text(node, "lastName"),
                "organisation": _child_text(node, "orgName"),
                "accreditation_start": _child_text(node, "accreditationStartDate"),
                "accreditation_end": _child_text(node, "accreditationEndDate"),
            }
        )
    return rows


def aggregate_by_org(accredited: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in accredited:
        rid = row.get("register_id")
        if rid:
            counts[rid] = counts.get(rid, 0) + 1
    return counts


def parse_lobby_register(
    org_xml: Path,
    accred_xml: Path | None = None,
) -> tuple[dict, dict]:
    orgs = load_organizations(org_xml)
    accred_counts: dict[str, int] = {}
    accredited_rows: list[dict] = []
    if accred_xml and accred_xml.exists():
        accredited_rows = load_accredited(accred_xml)
        accred_counts = aggregate_by_org(accredited_rows)
        for org in orgs:
            org["accredited_persons"] = accred_counts.get(org["register_id"], 0)

    tag_counts = Counter()
    for org in orgs:
        for t in org.get("tags") or []:
            tag_counts[t] += 1

    org_payload = {
        "source": "lobby_register",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": len(orgs),
        "tag_counts": dict(tag_counts),
        "organizations": orgs,
    }
    accred_payload = {
        "source": "lobby_register",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": len(accredited_rows),
        "persons": accredited_rows,
        "counts_by_register_id": accred_counts,
    }
    return org_payload, accred_payload


def fetch_and_parse_lobby(data_root: Path) -> list[Path]:
    """Download to raw/, write parsed/lobby/*.json."""
    raw_dir = data_root / "raw"
    parsed_dir = data_root / "parsed" / "lobby"
    parsed_dir.mkdir(parents=True, exist_ok=True)

    paths = fetch_lobby_register(raw_dir)
    org_xml, accred_xml = paths[0], paths[1]
    org_payload, accred_payload = parse_lobby_register(org_xml, accred_xml)

    org_path = save_json(parsed_dir / "organizations.json", org_payload)
    accred_path = save_json(parsed_dir / "accredited.json", accred_payload)
    update_manifest(
        data_root / "parsed",
        "lobby",
        {"organizations": len(org_payload["organizations"]), "accredited": accred_payload["total"]},
    )
    return [org_path, accred_path]


def parse_from_raw(raw_dir: Path, parsed_dir: Path) -> list[Path]:
    org_xml = raw_dir / ORG_FILENAME
    accred_xml = raw_dir / ACCRED_FILENAME
    if not org_xml.exists():
        raise FileNotFoundError(f"missing {org_xml}")
    parsed_dir.mkdir(parents=True, exist_ok=True)
    org_payload, accred_payload = parse_lobby_register(org_xml, accred_xml if accred_xml.exists() else None)
    org_path = save_json(parsed_dir / "organizations.json", org_payload)
    accred_path = save_json(parsed_dir / "accredited.json", accred_payload)
    return [org_path, accred_path]
