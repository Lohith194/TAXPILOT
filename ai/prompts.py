"""Grounded prompt builder & official Google GenAI SDK integration for PILOT AI.

Strict safety guarantee:
- Answer ONLY from verified notes and Python-calculated numbers.
- Never recalculate tax inside the AI layer.
- Falls back cleanly to deterministic verified-note answers if GEMINI_API_KEY
  is missing or the Gemini API is unreachable.
"""

from __future__ import annotations

import json
import os
from typing import Any

from engine.calculator import calculate_tax, format_inr
from .retriever import classify_intent, retrieve_notes

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover - fallback when SDK isn't installed
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]


SYSTEM_PROMPT = """You are PILOT AI, Your Intelligent Tax Co-Pilot — an accurate, helpful Indian income tax assistant for TAXPILOT.
Rules you must follow:
1. Answer ONLY using the provided VERIFIED NOTES, CALCULATED RESULT JSON, and prior conversation turns.
2. Never recalculate, invent, or override any rupee figure from the calculated result or python_simulations.
3. Always show both Act labels when referencing sections, e.g. "Section 123 (earlier 80C)", "Section 126 (earlier 80D)", "Section 124 (earlier 80CCD)", "Section 156 (earlier 87A)", "Section 202 (earlier 115BAC)", "Section 22 (earlier 24(b))", "Section 129 (earlier 80E)", "Section 133 (earlier 80G)".
4. Clearly distinguish FY 2025-26 (Income-tax Act, 1961; 4 HRA metro cities) from Tax Year 2026-27 (Income-tax Act, 2025; 8 HRA metro cities) whenever relevant.
5. When CALCULATED RESULT and python_simulations are provided, give clear, structured, actionable Indian tax guidance using those exact rupee figures.
6. If the answer is not in the provided notes, say clearly: "I don't have a verified answer for that in TAXPILOT's notes."
7. Keep answers concise, warm, plain-language, and under 200 words. Use short bullet points when helpful.
8. Never ask for PAN, Aadhaar, or bank details."""


def _compute_tax_saving_simulations(calc_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Run deterministic Python what-if checks for unused Old Regime deductions."""
    inp = calc_result.get("inputs")
    if not isinstance(inp, dict):
        return []

    base_old_tax = calc_result["old_regime"]["total_tax"]
    base_new_tax = calc_result["new_regime"]["total_tax"]
    sims: list[dict[str, Any]] = []

    if inp.get("sec_123", 0) < 150_000:
        test_inp = dict(inp, sec_123=150_000)
        res = calculate_tax(test_inp)
        old_saved = max(0, base_old_tax - res["old_regime"]["total_tax"])
        if old_saved > 0:
            sims.append(
                {
                    "action": "Max Section 123 (earlier 80C) to ₹1,50,000",
                    "old_regime_tax_after": res["old_regime"]["total_tax"],
                    "old_regime_tax_saved": old_saved,
                    "new_regime_tax": base_new_tax,
                    "beats_new_regime": res["old_regime"]["total_tax"] < base_new_tax,
                }
            )

    if inp.get("nps_self", 0) < 50_000:
        test_inp = dict(inp, nps_self=50_000)
        res = calculate_tax(test_inp)
        old_saved = max(0, base_old_tax - res["old_regime"]["total_tax"])
        if old_saved > 0:
            sims.append(
                {
                    "action": "Add ₹50,000 self NPS under Section 124 (earlier 80CCD(1B))",
                    "old_regime_tax_after": res["old_regime"]["total_tax"],
                    "old_regime_tax_saved": old_saved,
                    "new_regime_tax": base_new_tax,
                    "beats_new_regime": res["old_regime"]["total_tax"] < base_new_tax,
                }
            )

    if inp.get("sec_123", 0) < 150_000 or inp.get("nps_self", 0) < 50_000:
        test_inp = dict(inp, sec_123=150_000, nps_self=50_000)
        res = calculate_tax(test_inp)
        old_saved = max(0, base_old_tax - res["old_regime"]["total_tax"])
        if old_saved > 0:
            sims.append(
                {
                    "action": "Max both Section 123 (₹1.5L) and NPS Section 124 (₹50k)",
                    "old_regime_tax_after": res["old_regime"]["total_tax"],
                    "old_regime_tax_saved": old_saved,
                    "new_regime_tax": base_new_tax,
                    "beats_new_regime": res["old_regime"]["total_tax"] < base_new_tax,
                }
            )

    return sims


def _build_grounded_offline_answer(
    question: str,
    notes: list[dict[str, Any]],
    calc_result: dict[str, Any] | None,
) -> str:
    """Compose a friendly, strictly grounded answer directly from Python figures + notes."""
    q = question.lower()
    parts: list[str] = []

    if calc_result:
        new_r = calc_result["new_regime"]
        old_r = calc_result["old_regime"]
        comp = calc_result["comparison"]
        hra = calc_result["hra"]
        inp = calc_result["inputs"]

        if any(k in q for k in ("higher", "lower", "better", "winner", "why", "my tax", "my result", "compare", "difference")):
            if comp["winner"] == "new":
                parts.append(
                    f"**New Regime ({new_r['section']}) is lower by {format_inr(comp['savings'])}** "
                    f"({format_inr(new_r['total_tax'])} vs {format_inr(old_r['total_tax'])} in Old Regime)."
                )
                if new_r["rebate"] > 0:
                    parts.append(
                        f"Your New Regime taxable income is **{format_inr(new_r['taxable_income'])}**, "
                        f"so the **{new_r['rebate_section']}** rebate wipes out **{format_inr(new_r['rebate'])}** of slab tax."
                    )
                elif new_r["marginal_relief"] > 0:
                    parts.append(
                        f"Marginal relief stepped in and saved **{format_inr(new_r['marginal_relief'])}**, "
                        f"capping tax before 4% cess at the income above ₹12,00,000 ({format_inr(new_r['tax_before_cess'])})."
                    )
                else:
                    parts.append(
                        f"Your Old Regime deductions total **{format_inr(old_r['total_deductions'])}** "
                        f"(bringing taxable income to {format_inr(old_r['taxable_income'])}), which is not enough to beat the wider New Regime slabs."
                    )
            elif comp["winner"] == "old":
                parts.append(
                    f"**Old Regime is lower by {format_inr(comp['savings'])}** "
                    f"({format_inr(old_r['total_tax'])} vs {format_inr(new_r['total_tax'])} in New Regime)."
                )
                parts.append(
                    f"Your combined Old Regime deductions & HRA of **{format_inr(old_r['total_deductions'])}** "
                    f"lower your taxable income to **{format_inr(old_r['taxable_income'])}**, outweighing the New Regime's lower slab rates."
                )
            else:
                parts.append(
                    f"Both regimes give the **exact same total tax: {format_inr(new_r['total_tax'])}**. "
                    "The default New Regime is usually simpler because you don't need to submit deduction proofs."
                )

        elif any(k in q for k in ("save", "saving", "reduce", "optimize", "80c", "123", "nps", "124", "80ccd")):
            sims = _compute_tax_saving_simulations(calc_result)
            if sims:
                lines = [f"• **{s['action']}**: saves **{format_inr(s['old_regime_tax_saved'])}** in Old Regime (tax becomes {format_inr(s['old_regime_tax_after'])} vs {format_inr(s['new_regime_tax'])} in New Regime)." for s in sims]
                parts.append("Here are your exact Python-calculated Old Regime tax-saving options:\n" + "\n".join(lines))
            elif comp["winner"] == "new" and new_r["total_tax"] == 0:
                parts.append(f"Your New Regime tax is already **₹0** — no extra tax-saving investments are needed for tax reduction.")

        elif "hra" in q or "rent" in q:
            if hra.get("eligible") and not hra.get("missing_info"):
                comp_h = hra["components"]
                parts.append(
                    f"Your **Old Regime HRA exemption is {format_inr(hra['exemption'])}** — the lowest of:\n"
                    f"• Actual HRA received: **{format_inr(comp_h['actual_hra'])}**\n"
                    f"• Rent minus 10% of basic + DA: **{format_inr(comp_h['rent_minus_10_pct'])}**\n"
                    f"• {comp_h['city_percent']}% of basic + DA: **{format_inr(comp_h['city_pct_of_salary'])}**"
                )
            elif not inp["pays_rent"]:
                parts.append("You currently marked that you do not pay rent, so HRA exemption is **₹0**.")
            else:
                parts.append("HRA exemption applies only in the Old Regime once rent, HRA received, and basic pay + DA are filled in.")

        elif any(k in q for k in ("marginal", "rebate", "156", "87a", "cliff")):
            if new_r["marginal_relief"] > 0:
                parts.append(
                    f"Marginal relief saved you **{format_inr(new_r['marginal_relief'])}** in the New Regime. "
                    f"Tax before cess was capped at **{format_inr(new_r['tax_before_cess'])}** (your income above ₹12,00,000), "
                    f"plus 4% cess ({format_inr(new_r['cess'])}) = **{format_inr(new_r['total_tax'])}**."
                )
            elif new_r["rebate"] > 0:
                parts.append(
                    f"Under **{new_r['rebate_section']}**, your New Regime rebate is **{format_inr(new_r['rebate'])}**, "
                    f"reducing your slab tax of {format_inr(new_r['slab_tax'])} to **₹0**."
                )

    if notes:
        primary = notes[0]
        body_paras = [p.strip() for p in primary["body"].split("\n\n") if p.strip()]
        q_words = set(w for w in q.split() if len(w) > 2)
        best_p = ""
        best_score = -1
        for p in body_paras:
            p_low = p.lower()
            score = sum(1 for w in q_words if w in p_low)
            if score > best_score and len(p) > 25:
                best_score = score
                best_p = p
        snippet = best_p or (body_paras[0] if body_paras else "")
        snippet = snippet.replace("## ", "**").replace("\n- ", "\n• ")
        if snippet.startswith("**") and "**" not in snippet[2:]:
            nl = snippet.find("\n")
            if nl != -1:
                snippet = snippet[:nl] + "**" + snippet[nl:]
            else:
                snippet += "**"
        if len(snippet) > 520:
            snippet = snippet[:517].rstrip() + "..."
        if not parts:
            parts.append(snippet)
        else:
            parts.append(f"From verified note **{primary['title']}**:\n{snippet}")

    return "\n\n".join(parts).strip()


def _format_calc_context(calc_result: dict[str, Any] | None) -> str:
    """Serialize Python-calculated breakdown, opportunities & simulations for Gemini."""
    if not calc_result:
        return "None provided."

    opportunities_summary = []
    opps_block = calc_result.get("opportunities")
    if isinstance(opps_block, dict):
        for opp in opps_block.get("opportunities", []):
            opportunities_summary.append(
                {
                    "title": opp.get("title"),
                    "section": opp.get("section"),
                    "status": opp.get("status"),
                    "claimed": opp.get("claimed"),
                    "limit": opp.get("limit"),
                    "unused": opp.get("unused"),
                    "potential_tax_saving": opp.get("potential_tax_saving"),
                }
            )

    simulations = _compute_tax_saving_simulations(calc_result)

    return json.dumps(
        {
            "tax_year": calc_result["meta"]["tax_year"],
            "act_name": calc_result["meta"]["act_name"],
            "age_group": calc_result["inputs"]["age_group"],
            "gross_income": calc_result["gross_income"],
            "hra": {
                "eligible": calc_result["hra"].get("eligible"),
                "exemption": calc_result["hra"].get("exemption"),
                "components": calc_result["hra"].get("components"),
            },
            "new_regime": {
                "total_tax": calc_result["new_regime"]["total_tax"],
                "effective_tax_rate": calc_result["new_regime"]["effective_tax_rate"],
                "taxable_income": calc_result["new_regime"]["taxable_income"],
                "slab_tax": calc_result["new_regime"]["slab_tax"],
                "rebate": calc_result["new_regime"]["rebate"],
                "marginal_relief": calc_result["new_regime"]["marginal_relief"],
                "cess": calc_result["new_regime"]["cess"],
                "standard_deduction": calc_result["new_regime"]["standard_deduction"],
                "slabs": calc_result["new_regime"]["slabs"],
            },
            "old_regime": {
                "total_tax": calc_result["old_regime"]["total_tax"],
                "effective_tax_rate": calc_result["old_regime"]["effective_tax_rate"],
                "taxable_income": calc_result["old_regime"]["taxable_income"],
                "slab_tax": calc_result["old_regime"]["slab_tax"],
                "hra_exemption": calc_result["old_regime"]["hra_exemption"],
                "chapter_deductions": calc_result["old_regime"]["chapter_deductions"],
                "total_deductions": calc_result["old_regime"]["total_deductions"],
                "rebate": calc_result["old_regime"]["rebate"],
                "cess": calc_result["old_regime"]["cess"],
                "slabs": calc_result["old_regime"]["slabs"],
            },
            "winner": calc_result["comparison"]["winner"],
            "savings": calc_result["comparison"]["savings"],
            "opportunities": opportunities_summary,
            "python_simulations": simulations,
        },
        indent=2,
    )


def _try_gemini_api(
    question: str,
    notes: list[dict[str, Any]],
    calc_result: dict[str, Any] | None,
    history: list[dict[str, Any]] | None = None,
) -> str | None:
    """Call Google Gemini API via the official google-genai SDK."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or genai is None or types is None:
        return None

    context_blocks = [
        f"--- NOTE: {n['title']} · {n.get('section', '')} (Source: {n['source']}) ---\n{n['body']}"
        for n in notes
    ]
    calc_json = _format_calc_context(calc_result)

    user_prompt = (
        "VERIFIED NOTES:\n\n"
        + "\n\n".join(context_blocks)
        + f"\n\nCALCULATED RESULT (use these exact figures, do NOT recalculate):\n{calc_json}"
        + f"\n\nUSER QUESTION: {question}"
    )

    contents: list[Any] = []
    if history:
        for turn in history[-10:]:
            if not isinstance(turn, dict):
                continue
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            raw_role = str(turn.get("role") or "user").lower()
            role = "user" if raw_role == "user" else "model"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)]))

    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                max_output_tokens=500,
            ),
        )
        text = (getattr(response, "text", None) or "").strip()
        return text or None
    except Exception:
        return None


def answer_question(
    question: str,
    calc_result: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Answer a user's question strictly from verified notes (+ Gemini SDK phrasing)."""
    cleaned = (question or "").strip()
    intent = classify_intent(cleaned)

    if intent == "empty":
        return {
            "found": False,
            "answer": "Ask me anything about your comparison, tax slabs, HRA, Section 123 (earlier 80C), Section 126 (earlier 80D), NPS, rebate, or marginal relief!",
            "sources": [],
            "mode": "prompt",
            "suggestions": [
                "Why is my old regime tax higher?",
                "How is marginal relief calculated?",
                "Which cities get 50% HRA?",
                "Explain Section 123 (earlier 80C)",
            ],
        }

    if intent == "greeting":
        if calc_result:
            comp = calc_result["comparison"]
            year_label = calc_result["meta"]["label"]
            greeting_msg = (
                f"Hello! I'm **PILOT AI**, Your Intelligent Tax Co-Pilot. "
                f"I can see your **{year_label}** calculation ({comp['headline']}). "
                "Ask me anything about why this regime wins, your HRA, deductions, or how to save more tax!"
            )
        else:
            greeting_msg = (
                "Hello! I'm **PILOT AI**, Your Intelligent Tax Co-Pilot. "
                "Ask me about Old vs New tax regimes, slabs, HRA, Section 123 (earlier 80C), "
                "Section 126 (earlier 80D), NPS, or Section 156 (earlier 87A) rebate."
            )
        return {
            "found": True,
            "answer": greeting_msg,
            "sources": [],
            "mode": "intent_greeting",
            "suggestions": [
                "Why is my old regime tax higher?",
                "Which cities get 50% HRA in 2026-27?",
                "Explain Section 123 (earlier 80C)",
            ],
        }

    if intent == "thanks_bye":
        return {
            "found": True,
            "answer": "You're welcome! Let me know anytime you want to compare regimes, check deductions, or test a What-If scenario.",
            "sources": [],
            "mode": "intent_thanks",
            "suggestions": [
                "How can I save more tax?",
                "Compare FY 2025-26 vs Tax Year 2026-27",
            ],
        }

    if intent == "app_help":
        return {
            "found": True,
            "answer": (
                "I'm **PILOT AI**, Your Intelligent Tax Co-Pilot inside TAXPILOT. "
                "Python calculates all your exact tax numbers, and I explain them using verified Indian income tax notes "
                "for **FY 2025-26** and **Tax Year 2026-27** (resident salaried individuals up to ₹50 lakh)."
            ),
            "sources": [],
            "mode": "intent_help",
            "suggestions": [
                "Why is my old regime tax higher?",
                "How is marginal relief calculated?",
                "Explain Section 126 (earlier 80D)",
            ],
        }

    if intent == "out_of_scope":
        return {
            "found": False,
            "answer": (
                "I don't have a verified answer for that in TAXPILOT's notes. "
                "Version 1 covers resident salaried income up to ₹50 lakh, both tax regimes, slabs, HRA, "
                "rebate/marginal relief, and Sections 123, 124, and 126 (earlier 80C, 80CCD, 80D). "
                "For other topics (like capital gains, business income, crypto, or filing advice), please check incometaxindia.gov.in or a qualified CA."
            ),
            "sources": [],
            "mode": "refusal",
            "suggestions": [
                "Why is my old regime tax higher?",
                "What is Section 156 (earlier 87A) rebate?",
                "Which cities get 50% HRA in 2026-27?",
            ],
        }

    has_context = bool(calc_result) or bool(history and len(history) > 1)
    matches, is_out_of_scope = retrieve_notes(cleaned, top_k=3, has_context=has_context)

    if is_out_of_scope or not matches:
        return {
            "found": False,
            "answer": (
                "I don't have a verified answer for that in TAXPILOT's notes. "
                "Version 1 covers resident salaried income up to ₹50 lakh, both tax regimes, slabs, HRA, "
                "rebate/marginal relief, and Sections 123, 124, and 126 (earlier 80C, 80CCD, 80D). "
                "For other topics (like capital gains, business income, crypto, or filing advice), please check incometaxindia.gov.in or a qualified CA."
            ),
            "sources": [],
            "mode": "refusal",
            "suggestions": [
                "Why is my old regime tax higher?",
                "What is Section 156 (earlier 87A) rebate?",
                "Which cities get 50% HRA in 2026-27?",
            ],
        }

    llm_answer = _try_gemini_api(cleaned, matches, calc_result, history=history)
    if llm_answer:
        answer_text = llm_answer
        mode = "llm_grounded"
    else:
        answer_text = _build_grounded_offline_answer(cleaned, matches, calc_result)
        mode = "verified_notes"

    # Deduplicate source pills by file so chunked hits don't repeat the same document title
    seen_files: set[str] = set()
    sources: list[dict[str, str]] = []
    for n in matches:
        if n["filename"] in seen_files:
            continue
        seen_files.add(n["filename"])
        sources.append(
            {
                "title": n["title"],
                "source": n["source"],
                "file": n["filename"],
            }
        )

    return {
        "found": True,
        "answer": answer_text,
        "sources": sources,
        "mode": mode,
        "disclaimer": "Educational explanation grounded in TAXPILOT verified notes. Not professional tax advice.",
        "suggestions": [
            "Why is my old regime tax higher?",
            "How is HRA calculated?",
            "Compare FY 2025-26 vs 2026-27",
        ],
    }
