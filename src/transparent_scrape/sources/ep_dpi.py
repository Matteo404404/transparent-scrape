"""Structured fields from MEP declarations already downloaded as PDF text.

Two document types, recognised by the URL path the EP uses:

- DPI, declaration of private interests (Annex I, Article 4). The form has the same
  sections (A)-(G) in all 24 languages, so sections are found by their letters and
  items by their numbers ("1. ..."), not by translated headings.
- DAT, declaration of attendance at events paid by third parties (Article 6(3)).
  The PDF text interleaves two columns, so only language-independent facts are
  taken: register ids, the attendance date range and the declaration date.

Every item keeps the exact source text it came from. Amounts and periodicity are
read with fixed rules; anything the rules do not recognise stays unclassified.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from transparent_scrape.core.storage import load_json, save_json, update_manifest

SECTIONS = {
    "A": "previous_occupations",  # three years before taking office
    "B": "paid_outside_activities",  # remunerated activities alongside the mandate
    "C": "memberships_and_other_activities",  # boards, committees, other outside activities
    "D": "holdings",
    "E": "third_party_support",  # financial, staff or material support for political work
    "F": "other_interests",
    "G": "additional_information",
}

_SECTION = re.compile(r"^\(([A-G])\)", re.M)
_ITEM = re.compile(r"^(\d{1,2})\.\s+(.*)$")
_LANG_CODE = re.compile(r"^[A-Z]{2}$")
_DATE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_DATE_RANGE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})\b")
_REGISTER_ID = re.compile(r"\b(\d{6,15}-\d{2})\b")
_CURRENCY = r"EUR|EURO|Euro|euro|eur|€|PLN|zł|CZK|Kč|DKK|SEK|HUF|Ft|RON|lei|BGN|лв"
# Thousands may be grouped by space, dot, comma or apostrophe, but only in groups of three, so a
# postcode or year written just before the amount ("28008 2000 EUR") is not absorbed into it.
_AMOUNT = re.compile(
    r"(?<![\w/.,])(\d{1,3}(?:[ .,'\xa0]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*("
    + _CURRENCY
    + r")(?![\w])\.?"
)
_CURRENCY_NORM = {"€": "EUR", "EURO": "EUR", "Euro": "EUR", "euro": "EUR", "eur": "EUR", "zł": "PLN", "Kč": "CZK", "Ft": "HUF", "lei": "RON", "лв": "BGN"}

# Stems of the periodicity words members write, in the EU languages seen in the data.
_PERIOD_STEMS = {
    "monthly": ("monat", "month", "mensu", "mensil", "mensal", "maand", "havonta", "havi ", "měsíč",
                "miesięcz", "månad", "måned", "kuukau", "μηνια", "mjeseč", "mesač", "mesečn", "месеч",
                "lunar", "kuus", "mėnes", "mēnes", "per month"),
    "yearly": ("jähr", "jahr", "year", "annu", "anual", "roczn", "årlig", "årsvis", "vuosit", "roční",
               "per jaar", "évente", "ετήσ", "ετησ", "годиш", "godišn", "gadā", "ročn", "årlig"),
    "one_off": ("einmal", "one-time", "one time", "once", "único", "unico", "jednoraz", "unique",
                "kertaluont", "ponctuel"),
    "per_session": ("sitzung", "session", "meeting", "vergadering", "kokouspalkkio", "sessão", "sesión",
                    "seduta", "posiedzen"),
}


def doc_type(pdf_url: str) -> str | None:
    m = re.search(r"/mep-documents/([A-Z]+)/", pdf_url or "")
    return m.group(1) if m else None


def parse_amount(text: str) -> tuple[float | None, str | None, str]:
    """First amount with a currency in text -> (value, currency, text after it)."""
    m = _AMOUNT.search(text)
    if not m:
        return None, None, ""
    raw = re.sub(r"[\s'\xa0]", "", m.group(1))
    if "," in raw and "." in raw:
        dec = "," if raw.rfind(",") > raw.rfind(".") else "."
        raw = raw.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif raw.count(",") == 1 and len(raw.split(",")[1]) == 2:
        raw = raw.replace(",", ".")
    elif raw.count(".") == 1 and len(raw.split(".")[1]) == 2:
        pass
    else:
        raw = raw.replace(",", "").replace(".", "")
    try:
        value = float(raw)
    except ValueError:
        return None, None, ""
    cur = _CURRENCY_NORM.get(m.group(2), m.group(2))
    return value, cur, text[m.end():]


def classify_period(text: str) -> str | None:
    low = text.lower()
    found = [kind for kind, stems in _PERIOD_STEMS.items() if any(s in low for s in stems)]
    return found[0] if len(found) == 1 else None


def _clean_lines(block: str) -> list[str]:
    return [ln.rstrip() for ln in block.splitlines() if ln.strip() and not _LANG_CODE.match(ln.strip())]


def _numbered_items(lines: list[str], *, read_x: bool = True) -> list[dict[str, Any]]:
    items: list[list[str]] = []
    for ln in lines:
        if _ITEM.match(ln.strip()):
            items.append([ln.strip()])
        elif items:
            items[-1].append(ln.strip())
    out = []
    for chunk in items:
        first = _ITEM.match(chunk[0]).group(2)
        source = " ".join(chunk)
        value, cur, tail = parse_amount(first)
        if value is None:  # amount may sit on a continuation line
            value, cur, tail = parse_amount(source)
        name = first
        if value is not None:
            name = _AMOUNT.split(first)[0].strip() if _AMOUNT.search(first) else first
        # in sections A-C a lone X marks "no income"; in D the X columns mean other things
        unpaid = read_x and value is None and bool(re.search(r"\sX$", first))
        if unpaid:
            name = first[:-1].strip()
        name = " ".join([name, *chunk[1:]]).strip() if value is None or _AMOUNT.search(first) else name
        period = classify_period(tail + " " + " ".join(chunk[1:])) if value is not None else None
        out.append(
            {
                "text": name,
                "source_line": source,
                "amount": value,
                "currency": cur,
                "period": period,
                "unpaid": unpaid,
            }
        )
    return out


def _text_items(lines: list[str]) -> list[dict[str, str]]:
    """Numbered answers become one item each (continuation lines attached); else one paragraph."""
    if not lines:
        return []
    if not any(_ITEM.match(ln) for ln in lines):
        joined = " ".join(lines)
        return [{"text": joined, "source_line": joined}]
    items: list[list[str]] = []
    for ln in lines:
        if _ITEM.match(ln) or not items:
            items.append([ln])
        else:
            items[-1].append(ln)
    return [{"text": " ".join(c), "source_line": " ".join(c)} for c in items]


def _after_heading(lines: list[str]) -> list[str]:
    """Free-text answers start after the heading, which ends with a colon."""
    for i, ln in enumerate(lines):
        if re.search(r"[:：][\"“”»]?\s*$", ln):
            return lines[i + 1 :]
    return []


def parse_dpi_text(text: str) -> dict[str, Any] | None:
    marks = list(_SECTION.finditer(text or ""))
    if [m.group(1) for m in marks] != list("ABCDEFG"):
        return None  # unreadable text (e.g. PDF fonts without a text layer) or another form
    out: dict[str, Any] = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        block = text[m.start() : end]
        lines = _clean_lines(block)
        key = SECTIONS[m.group(1)]
        if m.group(1) in "ABCD":
            out[key] = _numbered_items(lines, read_x=m.group(1) != "D")
        else:
            body = _after_heading(lines)
            if m.group(1) == "G":
                # the answer ends at the signature date line
                cut = next((j for j, ln in enumerate(body) if _DATE.search(ln) and ":" in ln), len(body))
                body = body[:cut]
            if m.group(1) == "E":
                # the form's footnote "(*) Identity of the third party..." closes the answer
                cut = next((j for j, ln in enumerate(body) if ln.strip() == "(*)" and j + 1 < len(body)
                            and not body[j + 1].startswith("(*)")), len(body))
                tail = body[cut + 1 :]
                body = body[:cut]
                if tail and len(tail) > 1:
                    body += tail[1:]  # anything written after the footnote line
            out[key] = _text_items([ln.strip() for ln in body if ln.strip() != "(*)"])
    dates = _DATE.findall(text[marks[-1].start():])
    out["declared_on"] = f"{dates[0][2]}-{dates[0][1]}-{dates[0][0]}" if dates else None
    return out


def parse_dat_text(text: str) -> dict[str, Any]:
    rng = _DATE_RANGE.search(text or "")
    first_date = _DATE.search(text or "")
    ids = []
    for m in _REGISTER_ID.finditer(text or ""):
        line = text[text.rfind("\n", 0, m.start()) + 1 : text.find("\n", m.end()) if text.find("\n", m.end()) != -1 else len(text)]
        if m.group(1) not in [i["register_id"] for i in ids]:
            ids.append({"register_id": m.group(1), "source_line": line.strip()})

    def iso(d: str) -> str:
        dd, mm, yy = d.split("/")
        return f"{yy}-{mm}-{dd}"

    return {
        "attended_from": iso(rng.group(1)) if rng else None,
        "attended_to": iso(rng.group(2)) if rng else None,
        "attendance_source_line": rng.group(0) if rng else None,
        "declared_on": iso("/".join(first_date.groups())) if first_date else None,
        "third_party_register_ids": ids,
    }


def _timestamp(doc_id: str) -> int:
    m = re.search(r"_(\d{12,14})$", doc_id or "")
    return int(m.group(1)) if m else 0


def structure_mep(financial: dict[str, Any]) -> dict[str, Any]:
    """Latest readable DPI plus all DAT declarations of one MEP."""
    dpis, dats = [], []
    for d in financial.get("declarations") or []:
        kind = doc_type(d.get("pdf_url") or "")
        if kind == "DPI":
            dpis.append(d)
        elif kind == "DAT":
            parsed = parse_dat_text(d.get("pdf_text") or "")
            dats.append({"pdf_url": d.get("pdf_url"), **parsed})
    dpis.sort(key=lambda d: _timestamp(d.get("doc_id") or ""), reverse=True)
    latest, unreadable = None, 0
    for d in dpis:
        parsed = parse_dpi_text(d.get("pdf_text") or "")
        if parsed is None:
            unreadable += 1
            continue
        latest = {"pdf_url": d.get("pdf_url"), "is_latest_filed": unreadable == 0, **parsed}
        break
    dats.sort(key=lambda r: r.get("attended_from") or "", reverse=True)
    return {
        "source": "ep_declarations_structured",
        "mep_id": financial.get("mep_id"),
        "dpi_count": len(dpis),
        "dpi_unreadable_newer": unreadable,
        "dpi": latest,
        "attendance": dats,
    }


def structure_all(parsed_dir: Path) -> dict[str, Any]:
    src = parsed_dir / "declarations" / "financial"
    out_dir = parsed_dir / "declarations" / "structured"
    out_dir.mkdir(parents=True, exist_ok=True)
    done = with_dpi = with_dat = 0
    for path in sorted(src.glob("*.json")):
        if path.name.startswith("_"):
            continue
        payload = structure_mep(load_json(path))
        payload["structured_at"] = datetime.now(timezone.utc).isoformat()
        save_json(out_dir / path.name, payload)
        done += 1
        with_dpi += payload["dpi"] is not None
        with_dat += bool(payload["attendance"])
    meta = {"meps": done, "with_readable_dpi": with_dpi, "with_attendance": with_dat}
    update_manifest(parsed_dir, "declarations_structured", meta)
    return meta
