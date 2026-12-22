"""Plain-language deterministic explanations for every calculated number."""

from __future__ import annotations

from typing import Any

from .calculator import format_inr


def build_summary_story(result: dict[str, Any]) -> dict[str, Any]:
    """Produce a clear, friendly plain-language narrative of the tax comparison."""
    new_r = result["new_regime"]
    old_r = result["old_regime"]
    comp = result["comparison"]
    meta = result["meta"]
    winner = comp["winner"]

    reasons: list[str] = []

    if winner == "new":
        reasons.append(
            f"The New Regime ({new_r['section']}) saves {format_inr(comp['savings'])} "
            f"compared to the Old Regime ({format_inr(new_r['total_tax'])} vs {format_inr(old_r['total_tax'])})."
        )
        if new_r["rebate"] > 0:
            reasons.append(
                f"Because your New Regime taxable income is {format_inr(new_r['taxable_income'])} (≤ ₹12,00,000), "
                f"the {new_r['rebate_section']} rebate wipes out {format_inr(new_r['rebate'])} of slab tax."
            )
        elif new_r["marginal_relief"] > 0:
            reasons.append(
                f"Marginal relief stepped in to save {format_inr(new_r['marginal_relief'])}, capping your tax before cess "
                "at the exact income above ₹12,00,000."
            )
        else:
            extra_needed = old_r["total_deductions"] - new_r["total_deductions"]
            reasons.append(
                f"Your Old Regime deductions total {format_inr(old_r['total_deductions'])}, "
                f"which is not yet high enough to offset the lower New Regime slabs "
                f"(you claimed {format_inr(max(0, extra_needed))} more than the ₹75k standard deduction)."
            )
    elif winner == "old":
        reasons.append(
            f"The Old Regime saves {format_inr(comp['savings'])} "
            f"({format_inr(old_r['total_tax'])} vs {format_inr(new_r['total_tax'])})."
        )
        reasons.append(
            f"Your combined Old Regime deductions & HRA ({format_inr(old_r['total_deductions'])}) "
            f"bring taxable income down to {format_inr(old_r['taxable_income'])}, beating the lower New Regime slabs."
        )
    else:
        reasons.append(
            f"Both regimes result in {format_inr(new_r['total_tax'])} total tax for {meta['label']}."
        )
        if new_r["total_tax"] == 0:
            reasons.append("You can pick the default New Regime for simpler, paperwork-free filing.")

    return {
        "headline": comp["headline"],
        "reasons": reasons,
        "monthly_difference": round(comp["savings"] / 12),
    }
