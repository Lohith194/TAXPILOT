"""Opportunity Finder — eligibility badges and unused deduction limits."""

from __future__ import annotations

from typing import Any

from .calculator import calculate_tax, format_inr, load_rules


def find_opportunities(payload: dict[str, Any], result: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return structured opportunity cards with the four PRD badge states:

    - 'Claimed'
    - 'Room left'
    - 'Need info'
    - 'Not in this regime'
    """
    calc = result or calculate_tax(payload)
    data = calc["inputs"]
    rules = load_rules(data["tax_year"])
    limits = rules["limits"]
    labels = rules["section_labels"]
    winner = calc["comparison"]["winner"]
    is_new_best = winner in ("new", "tie")
    is_senior = data["age_group"] in ("60_79", "80_plus")

    # Estimate marginal old-regime slab rate for potential savings estimates
    old_taxable = calc["old_regime"]["taxable_income"]
    if old_taxable > 1_000_000:
        old_marginal = 0.30
    elif old_taxable > 500_000:
        old_marginal = 0.20
    elif (data["age_group"] == "below_60" and old_taxable > 250_000) or (
        data["age_group"] == "60_79" and old_taxable > 300_000
    ):
        old_marginal = 0.05
    else:
        old_marginal = 0.0

    def approx_tax_saving(extra_deduction: float) -> int:
        if extra_deduction <= 0 or old_marginal <= 0:
            return 0
        return int(round(extra_deduction * old_marginal * (1 + rules["cess_rate"])))

    opportunities: list[dict[str, Any]] = []

    # 1. Standard Deduction (available in BOTH regimes)
    opportunities.append(
        {
            "id": "standard_deduction",
            "title": "Standard Deduction",
            "section": "Both Regimes · Automatic",
            "status": "Claimed",
            "status_key": "claimed",
            "regime_scope": "Both",
            "claimed": calc["new_regime"]["standard_deduction"]
            if is_new_best
            else calc["old_regime"]["standard_deduction"],
            "limit": rules["new_regime"]["standard_deduction"]
            if is_new_best
            else rules["old_regime"]["standard_deduction"],
            "unused": 0,
            "potential_tax_saving": 0,
            "summary": f"Automatically deducted: {format_inr(rules['new_regime']['standard_deduction'])} in New Regime, {format_inr(rules['old_regime']['standard_deduction'])} in Old Regime.",
            "tip": "No proofs or investments needed — every salaried taxpayer receives this automatically.",
            "explain_topic": "standard deduction",
        }
    )

    # 2. Rebate Sec 156 / 87A
    new_rebate = calc["new_regime"]["rebate"]
    new_mr = calc["new_regime"]["marginal_relief"]
    old_rebate = calc["old_regime"]["rebate"]
    if new_rebate > 0 or new_mr > 0:
        badge_status = "Claimed"
        status_key = "claimed"
        summary = (
            f"You got {format_inr(new_rebate)} rebate in New Regime — zero slab tax up to ₹12 lakh taxable income!"
            if new_rebate > 0
            else f"Marginal relief saved you {format_inr(new_mr)} just above the ₹12 lakh taxable income cliff!"
        )
        claimed_val = new_rebate or new_mr
    elif calc["new_regime"]["taxable_income"] <= 1_275_000:
        badge_status = "Room left"
        status_key = "room_left"
        summary = "Your New Regime taxable income is just above ₹12 lakh. Marginal relief may soften the tax jump."
        claimed_val = 0
    elif old_rebate > 0:
        badge_status = "Claimed"
        status_key = "claimed"
        summary = f"Old Regime rebate of {format_inr(old_rebate)} applied because taxable income is ≤ ₹5 lakh."
        claimed_val = old_rebate
    else:
        badge_status = "Not in this regime"
        status_key = "not_in_regime"
        summary = f"Rebate requires taxable income ≤ ₹12 lakh (New) or ≤ ₹5 lakh (Old)."
        claimed_val = 0

    opportunities.append(
        {
            "id": "rebate",
            "title": "Tax Rebate & Marginal Relief",
            "section": labels["rebate"],
            "status": badge_status,
            "status_key": status_key,
            "regime_scope": "Both",
            "claimed": claimed_val,
            "limit": rules["new_regime"]["rebate"]["max_rebate"],
            "unused": max(0, rules["new_regime"]["rebate"]["max_rebate"] - claimed_val),
            "potential_tax_saving": 0,
            "summary": summary,
            "tip": "Under Section 202 (New Regime), salaried individuals earning up to ₹12.75 lakh pay ₹0 tax thanks to ₹75k standard deduction + ₹60k rebate.",
            "explain_topic": "rebate marginal relief",
        }
    )

    # 3. Sec 123 (earlier 80C)
    c_limit = limits["sec_123"]
    c_claimed = min(data["sec_123"], c_limit)
    c_unused = max(0, c_limit - c_claimed)
    if is_new_best and winner == "new":
        c_status = "Not in this regime" if c_unused >= 0 else "Claimed"
        c_key = "not_in_regime"
        c_summary = (
            f"Since New Regime wins for you right now, {labels['sec_123']} doesn't apply there. "
            f"In Old Regime, you still have {format_inr(c_unused)} unused out of {format_inr(c_limit)}."
        )
    elif c_unused == 0:
        c_status, c_key = "Claimed", "claimed"
        c_summary = f"You have maximized your full {format_inr(c_limit)} limit under {labels['sec_123']}."
    else:
        c_status, c_key = "Room left", "room_left"
        c_summary = f"You've used {format_inr(c_claimed)} of {format_inr(c_limit)}. {format_inr(c_unused)} room left in Old Regime."

    opportunities.append(
        {
            "id": "sec_123",
            "title": "Tax-Saving Investments",
            "section": labels["sec_123"],
            "status": c_status,
            "status_key": c_key,
            "regime_scope": "Old only",
            "claimed": c_claimed,
            "limit": c_limit,
            "unused": c_unused,
            "potential_tax_saving": approx_tax_saving(c_unused),
            "summary": c_summary,
            "tip": "Covers EPF, PPF, ELSS mutual funds, life insurance premiums, children's tuition fees, and home loan principal.",
            "explain_topic": "section 123 80c",
        }
    )

    # 4. Sec 126 (earlier 80D)
    d_self_limit = limits["sec_126_self_senior"] if is_senior else limits["sec_126_self_below_60"]
    d_par_limit = limits["sec_126_parents_senior"] if data["parents_senior"] else limits["sec_126_parents_below_60"]
    d_total_limit = d_self_limit + d_par_limit
    d_claimed = min(data["sec_126_self"], d_self_limit) + min(data["sec_126_parents"], d_par_limit)
    d_unused = max(0, d_total_limit - d_claimed)
    if winner == "new":
        d_status, d_key = "Not in this regime", "not_in_regime"
        d_summary = f"Not deducted in New Regime. In Old Regime, your combined limit is {format_inr(d_total_limit)} ({format_inr(d_unused)} unused)."
    elif d_unused == 0:
        d_status, d_key = "Claimed", "claimed"
        d_summary = f"Full {format_inr(d_total_limit)} health insurance limit claimed under {labels['sec_126']}."
    else:
        d_status, d_key = "Room left", "room_left"
        d_summary = f"Used {format_inr(d_claimed)} of {format_inr(d_total_limit)} ({format_inr(d_self_limit)} self + {format_inr(d_par_limit)} parents)."

    opportunities.append(
        {
            "id": "sec_126",
            "title": "Health Insurance",
            "section": labels["sec_126"],
            "status": d_status,
            "status_key": d_key,
            "regime_scope": "Old only",
            "claimed": d_claimed,
            "limit": d_total_limit,
            "unused": d_unused,
            "potential_tax_saving": approx_tax_saving(d_unused),
            "summary": d_summary,
            "tip": "Non-cash premiums for self/family and parents qualify (plus preventive health check-ups inside the limit).",
            "explain_topic": "section 126 80d",
        }
    )

    # 5. NPS Sec 124 (earlier 80CCD)
    n_limit = limits["sec_124_self"]
    n_claimed = min(data["nps_self"], n_limit)
    n_unused = max(0, n_limit - n_claimed)
    if winner == "new":
        n_status, n_key = "Not in this regime", "not_in_regime"
        n_summary = f"Self NPS extra deduction ({format_inr(n_limit)}) is Old Regime only. Tip: Employer NPS contribution is often eligible even under New Regime — check your CTC structure."
    elif n_unused == 0:
        n_status, n_key = "Claimed", "claimed"
        n_summary = f"You have claimed the full {format_inr(n_limit)} extra NPS deduction under {labels['sec_124']}."
    else:
        n_status, n_key = "Room left", "room_left"
        n_summary = f"{format_inr(n_unused)} extra NPS deduction room left above your {format_inr(c_limit)} Sec 123 cap."

    opportunities.append(
        {
            "id": "nps_self",
            "title": "NPS Retirement Contribution",
            "section": labels["sec_124"],
            "status": n_status,
            "status_key": n_key,
            "regime_scope": "Old only (self)",
            "claimed": n_claimed,
            "limit": n_limit,
            "unused": n_unused,
            "potential_tax_saving": approx_tax_saving(n_unused),
            "summary": n_summary,
            "tip": "Self Tier-1 NPS contributions qualify up to ₹50,000 in Old Regime. Ask HR about corporate NPS for New Regime planning.",
            "explain_topic": "section 124 nps 80ccd",
        }
    )

    # 6. HRA Exemption
    hra = calc["hra"]
    if not data["pays_rent"]:
        h_status, h_key = "Need info", "need_info"
        h_summary = "You didn't mark paying rent. If you pay rent to a landlord or parents, turn on Rent in your profile to test HRA exemption."
        h_claimed = 0
        h_limit = 0
    elif hra.get("missing_info"):
        h_status, h_key = "Need info", "need_info"
        h_summary = "We need your annual rent, HRA received, and basic salary + DA to calculate your exact exemption."
        h_claimed = 0
        h_limit = 0
    elif winner == "new":
        h_status, h_key = "Not in this regime", "not_in_regime"
        h_summary = f"HRA exemption of {format_inr(hra['exemption'])} applies only in Old Regime (even then, New Regime still wins by {format_inr(calc['comparison']['savings'])})."
        h_claimed = hra["exemption"]
        h_limit = hra["components"]["city_pct_of_salary"]
    else:
        h_status, h_key = "Claimed", "claimed"
        city_pct = hra["components"]["city_percent"]
        h_summary = f"Exempting {format_inr(hra['exemption'])} under Old Regime ({city_pct}% city rule applied)."
        h_claimed = hra["exemption"]
        h_limit = max(hra["components"]["actual_hra"], hra["exemption"])

    opportunities.append(
        {
            "id": "hra",
            "title": "House Rent Allowance (HRA)",
            "section": labels["hra"],
            "status": h_status,
            "status_key": h_key,
            "regime_scope": "Old only",
            "claimed": h_claimed,
            "limit": h_limit,
            "unused": max(0, h_limit - h_claimed) if h_key == "claimed" else 0,
            "potential_tax_saving": 0,
            "summary": h_summary,
            "tip": rules["hra"]["note"],
            "explain_topic": "hra metro cities",
        }
    )

    counts = {
        "claimed": sum(1 for o in opportunities if o["status_key"] == "claimed"),
        "room_left": sum(1 for o in opportunities if o["status_key"] == "room_left"),
        "need_info": sum(1 for o in opportunities if o["status_key"] == "need_info"),
        "not_in_regime": sum(1 for o in opportunities if o["status_key"] == "not_in_regime"),
    }

    return {
        "tax_year": data["tax_year"],
        "winner": winner,
        "counts": counts,
        "opportunities": opportunities,
        "disclaimer": "Educational estimate only. Check eligibility rules before investing.",
    }
