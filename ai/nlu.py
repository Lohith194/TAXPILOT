"""Natural-language tax entity extraction and conversational memory for PILOT AI."""

from __future__ import annotations

import re
from typing import Any

TYPO_MAP: tuple[tuple[str, str], ...] = (
    (r"\bcalulat\w*\b", "calculate"),
    (r"\bcalculat\b", "calculate"),
    (r"\bsalery\b", "salary"),
    (r"\bsalry\b", "salary"),
    (r"\bregiem\b", "regime"),
    (r"\bregim\b", "regime"),
    (r"\bdedcution\w*\b", "deduction"),
    (r"\bdeducton\w*\b", "deduction"),
    (r"\brebat\b", "rebate"),
    (r"\bincometax\b", "income tax"),
    (r"\bform\s*16\b", "form 16"),
    (r"\b80\s*-\s*c\b", "80c"),
    (r"\b80\s*-\s*d\b", "80d"),
    (r"\b80\s*-\s*ccd\b", "80ccd"),
    (r"\b80\s*-\s*e\b", "80e"),
    (r"\b80\s*-\s*g\b", "80g"),
    (r"\b87\s*-\s*a\b", "87a"),
    (r"\bbanglore\b", "bengaluru"),
    (r"\bbengalore\b", "bengaluru"),
    (r"\bhydrabad\b", "hyderabad"),
    (r"\blac\b", "lakh"),
    (r"\blacs\b", "lakhs"),
)

METRO_CITY_MAP = {
    "delhi": "Delhi",
    "mumbai": "Mumbai",
    "kolkata": "Kolkata",
    "chennai": "Chennai",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "hyderabad": "Hyderabad",
    "pune": "Pune",
    "ahmedabad": "Ahmedabad",
}

AMOUNT_PATTERN = r"(?:₹|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(crores?|cr|lakhs?|lakh|l|k|thousand)?"

CALC_INTENT_RE = re.compile(
    r"\b(?:calculate|compute|estimate|what\s+if|increase[sd]?\s+to|drop[ps]?\s+to|change[sd]?\s+to|"
    r"suppose|assume|now\s+calculate|under\s+(?:the\s+)?(?:old|new)\s+regime|how\s+much\s+tax|"
    r"tax\s+for|tax\s+on|my\s+tax|salary\s+(?:is|of))\b",
    re.IGNORECASE,
)


def normalize_query(text: str) -> str:
    """Normalize common Indian tax spelling variations and formatting."""
    out = (text or "").strip()
    for pattern, repl in TYPO_MAP:
        out = re.sub(pattern, repl, out, flags=re.IGNORECASE)
    return out


def parse_inr_amount(num_str: str, unit: str | None) -> int:
    """Convert Indian numeric expressions (lakh, L, k, Cr, plain) into integer rupees."""
    val = float(num_str.replace(",", ""))
    u = (unit or "").strip().lower()
    if u in ("cr", "crore", "crores"):
        val *= 10_000_000
    elif u in ("l", "lakh", "lakhs"):
        val *= 100_000
    elif u in ("k", "thousand"):
        val *= 1_000
    return int(round(val))


def extract_tax_entities(text: str, allow_bare_salary: bool = False) -> dict[str, Any]:
    """Extract structured tax parameters from a natural-language user message."""
    norm = normalize_query(text)
    low = norm.lower()
    entities: dict[str, Any] = {}

    # Tax year detection
    if re.search(r"\b(?:fy\s*)?2025\s*[-–]\s*26\b", low):
        entities["tax_year"] = "2025-26"
    elif re.search(r"\b(?:fy\s*|tax\s*year\s*)?2026\s*[-–]\s*27\b", low):
        entities["tax_year"] = "2026-27"

    # Regime preference
    has_old = bool(re.search(r"\bold\s+regime\b", low))
    has_new = bool(re.search(r"\bnew\s+regime\b", low))
    if has_old and not has_new:
        entities["preferred_regime"] = "old"
    elif has_new and not has_old:
        entities["preferred_regime"] = "new"
    elif has_old and has_new:
        entities["preferred_regime"] = "both"

    # Age group
    if re.search(r"\b(?:80\+|super\s+senior|above\s+80)\b", low):
        entities["age_group"] = "80_plus"
    elif re.search(r"\b(?:senior\s+citizen|60\s*[-–]\s*79|above\s+60)\b", low):
        entities["age_group"] = "60_79"

    # Specific deductions (extract before general salary scan)
    sec123_m = re.search(
        rf"(?:{AMOUNT_PATTERN}\s+(?:in\s+|under\s+)?(?:sec(?:tion)?\s*123|80c|ppf|elss|epf)|"
        rf"(?:sec(?:tion)?\s*123|80c|ppf|elss|epf)\s*(?:of|is|=|:)?\s*{AMOUNT_PATTERN})",
        low,
    )
    if sec123_m:
        num = sec123_m.group(1) or sec123_m.group(3)
        unit = sec123_m.group(2) or sec123_m.group(4)
        if num:
            entities["sec_123"] = parse_inr_amount(num, unit)

    sec126_m = re.search(
        rf"(?:{AMOUNT_PATTERN}\s+(?:in\s+|under\s+)?(?:sec(?:tion)?\s*126|80d|health\s+insurance)|"
        rf"(?:sec(?:tion)?\s*126|80d|health\s+insurance)\s*(?:of|is|=|:)?\s*{AMOUNT_PATTERN})",
        low,
    )
    if sec126_m:
        num = sec126_m.group(1) or sec126_m.group(3)
        unit = sec126_m.group(2) or sec126_m.group(4)
        if num:
            entities["sec_126_self"] = parse_inr_amount(num, unit)

    nps_m = re.search(
        rf"(?:{AMOUNT_PATTERN}\s+(?:in\s+|under\s+)?(?:sec(?:tion)?\s*124|80ccd(?:\(1b\))?|nps)|"
        rf"(?:sec(?:tion)?\s*124|80ccd(?:\(1b\))?|nps)\s*(?:of|is|=|:)?\s*{AMOUNT_PATTERN})",
        low,
    )
    if nps_m:
        num = nps_m.group(1) or nps_m.group(3)
        unit = nps_m.group(2) or nps_m.group(4)
        if num:
            entities["nps_self"] = parse_inr_amount(num, unit)

    # City / Metro detection
    for key, canonical in METRO_CITY_MAP.items():
        if re.search(rf"\b{key}\b", low):
            entities["city"] = canonical
            entities["is_metro"] = True
            break

    # Salary detection (explicit salary phrases)
    sal_patterns = [
        rf"(?:salary|income|earning|ctc|package)\s+(?:is|of|at|to|increases?\s+to|drops?\s+to|changes?\s+to|=|:)?\s*{AMOUNT_PATTERN}",
        rf"(?:tax\s+(?:for|on)|calculate\s+(?:tax\s+)?(?:for|on)?)\s*{AMOUNT_PATTERN}",
        rf"{AMOUNT_PATTERN}\s+(?:salary|annual\s+salary|income|ctc|package)\b",
    ]
    for pat in sal_patterns:
        m = re.search(pat, low)
        if m:
            amt = parse_inr_amount(m.group(1), m.group(2))
            if amt >= 10_000:
                entities["annual_salary"] = amt
                break

    if "annual_salary" not in entities and allow_bare_salary:
        bare = re.fullmatch(rf"\s*{AMOUNT_PATTERN}\s*", low)
        if bare:
            amt = parse_inr_amount(bare.group(1), bare.group(2))
            if amt >= 10_000:
                entities["annual_salary"] = amt

    return entities


def is_calculation_request(
    question: str,
    entities: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
) -> bool:
    """Return True if the user is asking for a numerical tax calculation or what-if."""
    norm = normalize_query(question)
    if "annual_salary" in entities:
        return True
    if CALC_INTENT_RE.search(norm):
        return True
    if "preferred_regime" in entities and re.search(r"\b(?:now|calculate|show|check|use|switch|what\s+about)\b", norm, re.I):
        return True
    # Check if bot just asked for salary in previous turn and user supplied a deduction/year/amount
    if history:
        last_bot = next((t for t in reversed(history) if str(t.get("role", "")).lower() != "user"), None)
        if last_bot and "annual salary" in str(last_bot.get("text", "")).lower() and entities:
            return True
    return False


def build_conversational_profile(
    question: str,
    history: list[dict[str, Any]] | None = None,
    base_profile: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Merge UI profile + chat history entities + current message entities."""
    profile: dict[str, Any] = {
        "tax_year": "2026-27",
        "age_group": "below_60",
        "interest_income": 0,
        "pays_rent": False,
        "sec_123": 0,
        "sec_126_self": 0,
        "sec_126_parents": 0,
        "parents_senior": False,
        "nps_self": 0,
    }
    if isinstance(base_profile, dict):
        for k, v in base_profile.items():
            if v not in (None, ""):
                profile[k] = v

    meta: dict[str, Any] = {"preferred_regime": "both", "from_chat": False}

    if history:
        prev_bot_asked_salary = False
        for turn in history:
            if not isinstance(turn, dict):
                continue
            role = str(turn.get("role") or "user").lower()
            text = str(turn.get("text") or "")
            if role != "user":
                prev_bot_asked_salary = "annual salary" in text.lower()
                continue
            ents = extract_tax_entities(text, allow_bare_salary=prev_bot_asked_salary)
            prev_bot_asked_salary = False
            if ents:
                meta["from_chat"] = True
                for k, v in ents.items():
                    if k == "preferred_regime":
                        meta["preferred_regime"] = v
                    else:
                        profile[k] = v

    last_bot_asked_salary = False
    if history:
        last_bot = next((t for t in reversed(history) if str(t.get("role", "")).lower() != "user"), None)
        if last_bot:
            last_bot_asked_salary = "annual salary" in str(last_bot.get("text", "")).lower()

    curr_ents = extract_tax_entities(question, allow_bare_salary=last_bot_asked_salary)
    if curr_ents:
        meta["from_chat"] = True
        for k, v in curr_ents.items():
            if k == "preferred_regime":
                meta["preferred_regime"] = v
            else:
                profile[k] = v

    return profile, meta
