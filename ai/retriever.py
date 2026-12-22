"""Keyword + phrase retriever over TAXPILOT's verified markdown tax notes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does",
    "for", "from", "get", "how", "i", "if", "in", "is", "it", "me", "my", "no",
    "not", "of", "on", "or", "should", "so", "that", "the", "this", "to", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your", "tell",
    "explain", "about", "please", "give", "much", "many",
}

TAX_DOMAIN_HINTS = {
    "tax", "regime", "new", "old", "slab", "slabs", "deduction", "deductions",
    "rebate", "marginal", "relief", "hra", "rent", "metro", "city", "bengaluru",
    "bangalore", "hyderabad", "pune", "ahmedabad", "delhi", "mumbai", "kolkata",
    "chennai", "80c", "80d", "80ccd", "87a", "115bac", "80tta", "80ttb", "123",
    "124", "126", "156", "202", "nps", "ppf", "elss", "epf", "lic", "health",
    "insurance", "standard", "cess", "salary", "interest", "savings", "senior",
    "higher", "lower", "better", "compare", "difference", "save", "saving",
    "number", "result", "calculate", "waterfall", "take-home", "pan", "aadhaar",
    "privacy", "scope", "50", "lakh", "section", "sections", "act", "2025", "2026",
    "12", "12.75", "12.85", "cliff", "tuition", "basic", "da", "checkup", "parents",
    "winner", "why", "income", "taxable",
}

OUT_OF_SCOPE_PATTERNS = (
    r"\bcrypto\b",
    r"\bbitcoin\b",
    r"\bcapital\s+gain",
    r"\bstock\s+market\b",
    r"\bf&o\b",
    r"\bfutures\b",
    r"\bbusiness\s+income\b",
    r"\bfreelanc",
    r"\bgst\b",
    r"\bforeign\s+asset",
    r"\bnri\b",
    r"\bsurcharge\b",
    r"\bhuf\b",
    r"\bcompany\s+tax\b",
    r"\bcorporate\s+tax\b",
    r"\bweather\b",
    r"\brecipe\b",
    r"\bmovie\b",
    r"\bcricket\b",
    r"\bpoem\b",
)


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    return [t for t in tokens if t not in STOP_WORDS and len(t) > 1]


def load_notes() -> list[dict[str, Any]]:
    """Load and parse markdown knowledge notes with metadata headers."""
    notes: list[dict[str, Any]] = []
    if not KNOWLEDGE_DIR.exists():
        return notes

    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = path.stem.replace("_", " ").title()
        source = "TAXPILOT Verified Notes"
        tags: list[str] = []
        body_lines: list[str] = []

        for line in lines:
            if line.startswith("# ") and title == path.stem.replace("_", " ").title():
                title = line[2:].strip()
            elif line.lower().startswith("source:"):
                source = line.split(":", 1)[1].strip()
            elif line.lower().startswith("tags:"):
                tags = [t.strip().lower() for t in line.split(":", 1)[1].split(",") if t.strip()]
            else:
                body_lines.append(line)

        body = "\n".join(body_lines).strip()
        notes.append(
            {
                "id": path.stem,
                "filename": path.name,
                "title": title,
                "source": source,
                "tags": tags,
                "body": body,
                "searchable": (title + " " + " ".join(tags) + " " + body).lower(),
            }
        )
    return notes


def retrieve_notes(question: str, top_k: int = 2) -> tuple[list[dict[str, Any]], bool]:
    """Return top matching verified notes and whether question is out of scope.

    Returns (matches, is_out_of_scope).
    """
    q_lower = (question or "").lower().strip()
    if not q_lower:
        return [], False

    # Flag clearly out-of-scope or non-tax topics immediately
    for pattern in OUT_OF_SCOPE_PATTERNS:
        if re.search(pattern, q_lower):
            return [], True

    q_tokens = _tokenize(q_lower)
    if not q_tokens:
        return [], False

    # Check if query even touches tax domain
    has_domain_word = any(tok in TAX_DOMAIN_HINTS for tok in q_tokens)

    notes = load_notes()
    scored: list[tuple[float, dict[str, Any]]] = []
    for note in notes:
        score = 0.0
        tag_text = " ".join(note["tags"])
        title_lower = note["title"].lower()

        for tok in q_tokens:
            if tok in note["tags"]:
                score += 4.0
            elif tok in tag_text:
                score += 2.5
            if tok in title_lower:
                score += 3.0
            count = note["searchable"].count(tok)
            if count > 0:
                score += min(count, 4) * 0.8

        # Bonus for exact multi-word phrase match on tags
        for tag in note["tags"]:
            if " " in tag and tag in q_lower:
                score += 5.0

        if score >= 2.4 and (has_domain_word or score >= 5.0):
            scored.append((score, note))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:top_k]], False
