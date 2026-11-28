"""Topic tags on lobby register text, with the evidence for each tag.

Rules run only on what an organisation writes about itself (name, acronym, goals,
EU legislative files it follows). The register's broad policy-area checkboxes
("Food safety", "Foreign affairs and security policy") are not used: they tagged
thousands of unrelated organisations. Each rule is a phrase, not a lone short
word, and a few known false friends are excluded ("greenhouse gas", "food bank").
No rule refers to religion or origin.
"""

from __future__ import annotations

import re

TAG_RULES: dict[str, list[str]] = {
    "israel_palestine": [
        r"\bisrael(i|is)?\b",
        r"\bpalestin(e|ian|ians)\b",
        r"\bgaza\b",
        r"\bwest bank\b",
        r"\bknesset\b",
        r"\bhamas\b",
        r"\bzionis[mt]\b",
        r"\btwo[- ]state solution\b",
    ],
    "russia_energy": [
        r"\brussia(n)?\b",
        r"\bgazprom\b",
        r"\brosneft\b",
        r"\blukoil\b",
        r"\brosatom\b",
        r"\bnovatek\b",
        r"\bnord\s*stream\b",
    ],
    "tobacco": [
        r"\btobacco\b",
        r"\bcigar(ette)?s?\b",
        r"\be-cigarettes?\b",
        r"\bphilip\s*morris\b",
        r"\bbritish\s*american\s*tobacco\b",
        r"\bjapan\s*tobacco\b",
        r"\bimperial\s*brands\b",
        r"\bvap(e|es|ing)\b",
        r"\bnicotine\b",
    ],
    "defense": [
        r"\bdefen[cs]e\s+(industr\w*|sector|equipment|procurement|technolog\w*|compan\w*|manufactur\w*|market|capabilit\w*|fund|research)\b",
        r"\baerospace\s+(and|&)\s+defen[cs]e\b",
        r"\bsecurity\s+and\s+defen[cs]e\b",
        r"\bmilitary\b",
        r"\barmament\w*\b",
        r"\barms\s+(export|trade|industry|control)\w*\b",
        r"\bweapons?\b",
        r"\b(am)?munitions?\b",
        r"\bnato\b",
    ],
    "big_tech": [
        r"\bgoogle\b",
        r"\balphabet\s+inc\b",
        r"\bmeta\s+platforms\b",
        r"\bfacebook\b",
        r"\bmicrosoft\b",
        r"\bapple\s+(inc|distribution)\b",
        r"\bamazon(\.com|\s+web\s+services|\s+europe|\s+eu)\b",
        r"\btiktok\b",
        r"\bbytedance\b",
        r"\bdigital\s+services\s+act\b",
        r"\bdigital\s+markets\s+act\b",
    ],
    "finance": [
        r"\bbank(s|ing)?\b",
        r"\binsur(ance|er|ers)\b",
        r"\breinsur\w+\b",
        r"\basset\s+management\b",
        r"\bfintech\b",
        r"\binvestment\s+funds?\b",
        r"\bprivate\s+equity\b",
        r"\bhedge\s+funds?\b",
        r"\bcapital\s+markets?\b",
        r"\bstock\s+exchanges?\b",
        r"\bfinancial\s+services\b",
    ],
    "agriculture": [
        r"\bfarmers?\b",
        r"\bfarming\b",
        r"\bagricultur\w*\b",
        r"\bagri-?food\b",
        r"\blivestock\b",
        r"\bcommon\s+agricultural\s+policy\b",
        r"\bpesticides?\b",
        r"\bfertili[sz]ers?\b",
        r"\bcrop\s+protection\b",
        r"\bdairy\b",
    ],
    "fossil_fuels": [
        r"\boil\s+(and|&)\s+gas\b",
        r"\bpetroleum\b",
        r"\bcrude\s+oil\b",
        r"\boil\s+refin\w*\b",
        r"\bnatural\s+gas\b",
        r"\bliquefied\s+natural\s+gas\b",
        r"\blng\b",
        r"\bgas\s+(industry|supply|transmission|distribution|infrastructure|producers?|pipelines?)\b",
        r"\bfossil\s+fuels?\b",
        r"\bcoal\b",
        r"\blignite\b",
        r"\bshale\b",
        r"\b(exxon\w*|totalenergies|equinor|repsol|chevron)\b",
    ],
    "pharma": [
        r"\b(bio)?pharma\w*\b",
        r"\bmedicinal\s+products?\b",
        r"\bgeneric\s+medicines\b",
        r"\bmedicines\s+(industry|manufactur\w*)\b",
        r"\bclinical\s+trials?\b",
        r"\bvaccines?\b",
    ],
    "gambling": [
        r"\bgambl\w*\b",
        r"\bbetting\b",
        r"\bcasinos?\b",
        r"\blotter(y|ies)\b",
    ],
}

# Phrases that contain a rule's words but are about something else.
EXCLUDE: dict[str, list[str]] = {
    "fossil_fuels": [r"\bgreenhouse\s+gas", r"\bolive\s+oil", r"\bessential\s+oil", r"\bcoal\s+tit"],
    "finance": [r"\b(food|data|blood|seed|gene|tissue|milk|river|time|knowledge)\s+banks?\b", r"\bbank\s+holiday"],
    "big_tech": [],
}

TAG_FIELDS = ("name", "acronym", "goals", "legislative")

_COMPILED = {tag: [re.compile(p, re.I) for p in patterns] for tag, patterns in TAG_RULES.items()}
_EXCLUDED = {tag: [re.compile(p, re.I) for p in patterns] for tag, patterns in EXCLUDE.items()}


def tag_evidence(fields: dict[str, str | None], *, max_per_tag: int = 3) -> dict[str, list[dict[str, str]]]:
    """{tag: [{field, term, excerpt}]} for each tag a rule matched, field by field."""
    out: dict[str, list[dict[str, str]]] = {}
    for tag, patterns in _COMPILED.items():
        for field, text in fields.items():
            if not text:
                continue
            masked = text
            for ex in _EXCLUDED.get(tag, []):
                masked = ex.sub(lambda m: " " * len(m.group(0)), masked)
            for p in patterns:
                m = p.search(masked)
                if not m:
                    continue
                lo, hi = max(0, m.start() - 60), min(len(text), m.end() + 60)
                hits = out.setdefault(tag, [])
                if len(hits) < max_per_tag:
                    hits.append({"field": field, "term": text[m.start() : m.end()], "excerpt": text[lo:hi].strip()})
                break
    return out


def tag_text(*chunks: str | None) -> list[str]:
    """Tags for free text (generic use, no field evidence)."""
    return sorted(tag_evidence({"text": " ".join(c for c in chunks if c)}))
