"""Intent classifier and chunked BM25-lite retriever over TAXPILOT's verified notes."""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .nlu import normalize_query

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does",
    "for", "from", "get", "how", "i", "if", "in", "is", "it", "me", "my", "no",
    "not", "of", "on", "or", "should", "so", "that", "the", "this", "to", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your", "tell",
    "explain", "about", "please", "give", "much", "many",
}

TAX_SYNONYMS: dict[str, list[str]] = {
    "80c": ["123", "ppf", "elss", "epf", "lic"],
    "123": ["80c", "ppf", "elss", "epf"],
    "80d": ["126", "health", "insurance"],
    "126": ["80d", "health", "insurance"],
    "80ccd": ["124", "nps"],
    "80ccd2": ["124", "employer", "nps"],
    "124": ["80ccd", "nps"],
    "87a": ["156", "rebate"],
    "156": ["87a", "rebate"],
    "115bac": ["202", "new"],
    "202": ["115bac", "new"],
    "24b": ["22", "home", "loan"],
    "80e": ["129", "education", "loan"],
    "80g": ["133", "donation", "donations"],
    "bangalore": ["bengaluru"],
    "medical": ["health", "126", "80d"],
    "pf": ["epf", "ppf", "123", "80c"],
    "rent": ["hra", "metro"],
    "fy25": ["2025-26"],
    "fy26": ["2026-27"],
    "save": ["saving", "strategies", "deduction"],
    "meaning": ["definition", "basics", "what"],
    "define": ["definition", "basics"],
    "bracket": ["slab", "slabs"],
    "brackets": ["slab", "slabs"],
    "rate": ["slab", "slabs"],
    "rates": ["slab", "slabs"],
    "exempt": ["exemption", "hra", "deduction"],
    "exemption": ["hra", "deduction", "rebate"],
    "salary": ["salaried", "gross", "income"],
    "tds": ["form 16", "itr"],
    "filing": ["itr", "form 16"],
}

TAX_DOMAIN_HINTS = {
    "tax", "regime", "new", "old", "slab", "slabs", "deduction", "deductions",
    "rebate", "marginal", "relief", "hra", "rent", "metro", "city", "bengaluru",
    "bangalore", "hyderabad", "pune", "ahmedabad", "delhi", "mumbai", "kolkata",
    "chennai", "80c", "80d", "80ccd", "80ccd2", "87a", "115bac", "80tta", "80ttb",
    "80e", "80g", "24b", "123", "124", "126", "129", "133", "156", "202", "22",
    "nps", "ppf", "elss", "epf", "lic", "health", "medical", "insurance", "standard",
    "cess", "salary", "interest", "savings", "senior", "higher", "lower", "better",
    "compare", "difference", "save", "saving", "strategy", "strategies", "home",
    "loan", "education", "donation", "donations", "number", "result", "calculate",
    "waterfall", "take-home", "pan", "aadhaar", "privacy", "scope", "50", "lakh",
    "section", "sections", "act", "2025", "2026", "2025-26", "2026-27", "12",
    "12.75", "12.85", "cliff", "tuition", "basic", "da", "checkup", "parents",
    "winner", "why", "income", "taxable", "employer", "definition", "meaning",
    "basics", "tds", "form", "16", "itr", "filing", "bracket", "brackets", "rate",
    "rates", "exemption", "exemptions", "allowance", "allowances", "direct",
}

FOLLOWUP_HINTS = (
    "what about", "how about", "and ", "why?", "explain more", "tell me more",
    "can i save", "how much", "which one", "that", "it", "same",
)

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

GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|namaste|good\s+(?:morning|afternoon|evening)|how\s+are\s+you|what'?s\s+up|sup)(?:\s+(?:pilot(?:\s+ai)?|there|bot))?[\s!.,?]*$",
    re.IGNORECASE,
)
THANKS_BYE_RE = re.compile(
    r"^(?:thanks?(?:\s+you)?(?:\s+so\s+much)?|thx|ty|bye|goodbye|see\s+you|ok(?:ay)?|got\s+it|cool|great|awesome|nice)[\s!.,?]*$",
    re.IGNORECASE,
)
APP_HELP_RE = re.compile(
    r"^(?:who\s+are\s+you|what\s+(?:can\s+you\s+do|is\s+pilot\s+ai|is\s+taxpilot)|help(?:\s+me)?|how\s+do\s+i\s+use\s+this)[\s!.,?]*$",
    re.IGNORECASE,
)


def classify_intent(question: str) -> str:
    """Classify user message before RAG retrieval to prevent greeting false positives."""
    q = normalize_query(question)
    if not q:
        return "empty"
    if GREETING_RE.match(q):
        return "greeting"
    if THANKS_BYE_RE.match(q):
        return "thanks_bye"
    if APP_HELP_RE.match(q):
        return "app_help"
    q_lower = q.lower()
    for pattern in OUT_OF_SCOPE_PATTERNS:
        if re.search(pattern, q_lower):
            return "out_of_scope"
    return "tax_query"


def _char_trigram_sim(a: str, b: str) -> float:
    """Lightweight semantic-like character trigram cosine similarity (zero external deps)."""
    def trigrams(s: str) -> Counter[str]:
        clean = f" {re.sub(r'[^a-z0-9 ]+', ' ', s.lower()).strip()} "
        return Counter(clean[i : i + 3] for i in range(max(0, len(clean) - 2)))

    ca, cb = trigrams(a), trigrams(b)
    if not ca or not cb:
        return 0.0
    dot = sum(ca[k] * cb[k] for k in ca.keys() & cb.keys())
    norm = math.sqrt(sum(v * v for v in ca.values())) * math.sqrt(sum(v * v for v in cb.values()))
    return (dot / norm) if norm else 0.0


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower())
    return [t for t in tokens if t not in STOP_WORDS and len(t) > 1]


def _expand_tokens(tokens: list[str]) -> list[str]:
    expanded = list(tokens)
    seen = set(tokens)
    for tok in tokens:
        for syn in TAX_SYNONYMS.get(tok, []):
            if syn not in seen:
                seen.add(syn)
                expanded.append(syn)
    return expanded


def load_notes() -> list[dict[str, Any]]:
    """Load markdown knowledge notes and split each into section-level chunks."""
    chunks: list[dict[str, Any]] = []
    if not KNOWLEDGE_DIR.exists():
        return chunks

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

        full_body = "\n".join(body_lines).strip()
        # Chunk by ## section headings for sharper retrieval
        sections = re.split(r"(?m)^##\s+", full_body)
        intro = sections[0].strip()

        if len(sections) == 1:
            chunks.append(
                {
                    "id": path.stem,
                    "filename": path.name,
                    "title": title,
                    "section": title,
                    "source": source,
                    "tags": tags,
                    "body": full_body,
                    "searchable": (title + " " + " ".join(tags) + " " + full_body).lower(),
                }
            )
            continue

        for idx, sec in enumerate(sections[1:], start=1):
            sec_lines = sec.splitlines()
            heading = sec_lines[0].strip() if sec_lines else title
            sec_body = "\n".join(sec_lines[1:]).strip()
            combined = f"{intro}\n\n## {heading}\n{sec_body}".strip() if (idx == 1 and intro) else f"## {heading}\n{sec_body}".strip()
            chunks.append(
                {
                    "id": f"{path.stem}#{idx}",
                    "filename": path.name,
                    "title": title,
                    "section": heading,
                    "source": source,
                    "tags": tags,
                    "body": combined,
                    "searchable": (title + " " + heading + " " + " ".join(tags) + " " + combined).lower(),
                }
            )
    return chunks


def retrieve_notes(
    question: str,
    top_k: int = 3,
    has_context: bool = False,
) -> tuple[list[dict[str, Any]], bool]:
    """Return top matching verified chunks using whole-word BM25-lite + trigram similarity."""
    q_lower = normalize_query(question).lower()
    if not q_lower:
        return [], False

    for pattern in OUT_OF_SCOPE_PATTERNS:
        if re.search(pattern, q_lower):
            return [], True

    raw_tokens = _tokenize(q_lower)
    if not raw_tokens:
        return [], False

    q_tokens = _expand_tokens(raw_tokens)
    has_domain_word = any(tok in TAX_DOMAIN_HINTS for tok in q_tokens)
    is_followup = has_context and any(h in q_lower for h in FOLLOWUP_HINTS)

    chunks = load_notes()
    if not chunks:
        return [], False

    # Compute IDF across chunks for sharper discrimination
    n_docs = len(chunks)
    df: dict[str, int] = {}
    for tok in set(q_tokens):
        word_re = re.compile(rf"\b{re.escape(tok)}\b")
        df[tok] = sum(1 for c in chunks if word_re.search(c["searchable"]))

    scored: list[tuple[float, dict[str, Any]]] = []
    for chunk in chunks:
        score = 0.0
        title_lower = chunk["title"].lower()
        section_lower = chunk["section"].lower()

        for tok in q_tokens:
            word_re = re.compile(rf"\b{re.escape(tok)}\b")
            raw_idf = math.log(1.0 + (n_docs - df.get(tok, 0) + 0.5) / (df.get(tok, 0) + 0.5))
            idf = max(0.35, raw_idf)
            weight = 1.0 if tok in raw_tokens else 0.7

            if tok in chunk["tags"]:
                score += 3.2 * weight
            elif any(word_re.search(tag) for tag in chunk["tags"]):
                score += 2.0 * weight
            if word_re.search(section_lower):
                score += 4.2 * weight * idf
            if word_re.search(title_lower):
                score += 2.5 * weight * idf

            tf = len(word_re.findall(chunk["searchable"]))
            if tf > 0:
                tf_norm = (tf * 1.6) / (tf + 0.8)
                score += tf_norm * idf * weight

        for tag in chunk["tags"]:
            if " " in tag and tag in q_lower:
                score += 5.5

        sim = _char_trigram_sim(q_lower, f"{chunk['title']} {chunk['section']} {' '.join(chunk['tags'])}")
        score += sim * 2.2

        if score >= 1.8 and (has_domain_word or is_followup or score >= 5.0):
            scored.append((score, chunk))

    # Fallback for valid follow-up questions with active profile/chat context
    if not scored and is_followup:
        for chunk in chunks:
            if chunk["filename"] in ("regimes.md", "tax_saving_strategies.md"):
                scored.append((2.5, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:top_k]], False
