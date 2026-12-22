"""Deterministic Indian income tax calculator for TaxSaathi.

Guiding principle: Python calculates, AI explains.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
DEFAULT_TAX_YEAR = "2026-27"
TAX_YEAR_FILE_MAP = {
    "2026-27": "2026_27.json",
    "2025-26": "2025_26.json",
}
VALID_AGE_GROUPS = ("below_60", "60_79", "80_plus")
SUPPORTED_MAX_SALARY = 5_000_000
MAX_SANE_AMOUNT = 100_000_000


class ValidationError(ValueError):
    """Raised when user inputs fail server-side validation."""

    def __init__(self, message: str, field: str | None = None, code: str = "invalid_input"):
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


def load_rules(tax_year: str = DEFAULT_TAX_YEAR) -> dict[str, Any]:
    """Load year-specific tax rules JSON."""
    key = str(tax_year or DEFAULT_TAX_YEAR).strip()
    if key not in TAX_YEAR_FILE_MAP:
        raise ValidationError(
            f"Unsupported tax year '{key}'. Choose 2026-27 or 2025-26.",
            field="tax_year",
            code="unsupported_year",
        )
    path = RULES_DIR / TAX_YEAR_FILE_MAP[key]
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def format_inr(amount: float | int) -> str:
    """Format a number in Indian Rupee grouping (e.g., ₹12,85,000)."""
    rounded = int(round(amount))
    negative = rounded < 0
    s = str(abs(rounded))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted = ",".join(groups) + "," + last3
    else:
        formatted = s
    return f"-₹{formatted}" if negative else f"₹{formatted}"


def _parse_amount(raw: Any, field: str, default: float = 0.0) -> float:
    """Safely parse non-negative numeric input."""
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValidationError(f"'{field}' must be a number.", field=field)
    if isinstance(raw, str):
        cleaned = raw.replace(",", "").replace("₹", "").strip()
        if cleaned == "":
            return default
        raw = cleaned
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Please enter a valid number for {field}.", field=field) from exc
    if math.isnan(value) or math.isinf(value):
        raise ValidationError(f"Please enter a finite number for {field}.", field=field)
    if value < 0:
        raise ValidationError(f"{field.replace('_', ' ').title()} cannot be negative.", field=field)
    if value > MAX_SANE_AMOUNT:
        raise ValidationError(
            f"{field.replace('_', ' ').title()} is unrealistically large for version 1.",
            field=field,
        )
    return value


def _parse_bool(raw: Any, default: bool = False) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    return str(raw).strip().lower() in {"true", "1", "yes", "y", "on"}


def validate_inputs(payload: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and normalize raw request payload against the year's rules."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    tax_year = str(payload.get("tax_year") or DEFAULT_TAX_YEAR).strip()
    rules = load_rules(tax_year)

    age_group = str(payload.get("age_group") or "below_60").strip()
    if age_group not in VALID_AGE_GROUPS:
        raise ValidationError(
            "Age group must be below_60, 60_79, or 80_plus.",
            field="age_group",
        )

    annual_salary = _parse_amount(payload.get("annual_salary"), "annual_salary")
    max_salary = rules.get("max_salary_supported", SUPPORTED_MAX_SALARY)
    if annual_salary > max_salary:
        raise ValidationError(
            f"Version 1 supports salaried income up to {format_inr(max_salary)}. "
            "Higher incomes involve surcharge rules outside v1 scope.",
            field="annual_salary",
            code="outside_v1_scope",
        )

    interest_income = _parse_amount(payload.get("interest_income"), "interest_income")
    pays_rent = _parse_bool(payload.get("pays_rent"), False)

    annual_rent = _parse_amount(payload.get("annual_rent"), "annual_rent") if pays_rent else 0.0
    if pays_rent and annual_rent == 0 and payload.get("monthly_rent"):
        annual_rent = _parse_amount(payload.get("monthly_rent"), "monthly_rent") * 12

    hra_received = _parse_amount(payload.get("hra_received"), "hra_received") if pays_rent else 0.0
    basic_plus_da = _parse_amount(payload.get("basic_plus_da"), "basic_plus_da") if pays_rent else 0.0

    # Infer reasonable city metro status if city name is supplied
    city_name = str(payload.get("city") or "").strip()
    metro_cities_lower = {c.lower() for c in rules["hra"]["metro_cities"]}
    if "is_metro" in payload and payload.get("is_metro") is not None and str(payload.get("is_metro")) != "":
        is_metro = _parse_bool(payload.get("is_metro"), False)
    elif city_name:
        is_metro = city_name.lower() in metro_cities_lower
    else:
        is_metro = False

    # Support either annual field names or friendly aliases
    sec_123 = _parse_amount(payload.get("sec_123", payload.get("deduction_80c")), "sec_123")
    sec_126_self = _parse_amount(payload.get("sec_126_self", payload.get("deduction_80d")), "sec_126_self")
    sec_126_parents = _parse_amount(payload.get("sec_126_parents"), "sec_126_parents")
    parents_senior = _parse_bool(payload.get("parents_senior"), False)
    nps_self = _parse_amount(payload.get("nps_self", payload.get("deduction_80ccd")), "nps_self")

    normalized = {
        "tax_year": tax_year,
        "age_group": age_group,
        "annual_salary": round(annual_salary),
        "interest_income": round(interest_income),
        "pays_rent": pays_rent,
        "annual_rent": round(annual_rent),
        "hra_received": round(hra_received),
        "basic_plus_da": round(basic_plus_da),
        "city": city_name,
        "is_metro": is_metro,
        "sec_123": round(sec_123),
        "sec_126_self": round(sec_126_self),
        "sec_126_parents": round(sec_126_parents),
        "parents_senior": parents_senior,
        "nps_self": round(nps_self),
    }
    return normalized, rules


def calculate_hra(data: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """Compute HRA exemption under Old Regime (lowest of 3 rules)."""
    if not data["pays_rent"]:
        return {
            "eligible": False,
            "exemption": 0,
            "components": None,
            "missing_info": False,
            "note": "No rent declared.",
        }

    rent = data["annual_rent"]
    hra_received = data["hra_received"]
    basic = data["basic_plus_da"]

    if rent <= 0 or hra_received <= 0 or basic <= 0:
        return {
            "eligible": True,
            "exemption": 0,
            "components": {
                "actual_hra": round(hra_received),
                "rent_minus_10_pct": 0,
                "city_pct_of_salary": 0,
                "city_percent": 50 if data["is_metro"] else 40,
            },
            "missing_info": True,
            "note": "Enter annual rent, HRA received, and basic pay + DA to compute HRA exemption.",
        }

    hra_rules = rules["hra"]
    city_rate = hra_rules["metro_percent"] if data["is_metro"] else hra_rules["non_metro_percent"]
    rent_minus_10 = max(0, round(rent - hra_rules["rent_salary_threshold_percent"] * basic))
    city_limit = round(city_rate * basic)
    actual_hra = round(hra_received)

    exemption = min(actual_hra, rent_minus_10, city_limit)
    limiting_rule = (
        "actual_hra"
        if exemption == actual_hra
        else "rent_minus_10_pct"
        if exemption == rent_minus_10
        else "city_pct_of_salary"
    )
    return {
        "eligible": True,
        "exemption": exemption,
        "missing_info": False,
        "limiting_rule": limiting_rule,
        "components": {
            "actual_hra": actual_hra,
            "rent_minus_10_pct": rent_minus_10,
            "city_pct_of_salary": city_limit,
            "city_percent": int(city_rate * 100),
            "basic_plus_da": round(basic),
            "annual_rent": round(rent),
            "is_metro": data["is_metro"],
            "city": data["city"],
        },
        "note": f"Lowest of HRA received ({format_inr(actual_hra)}), rent minus 10% of basic ({format_inr(rent_minus_10)}), and {int(city_rate * 100)}% of basic ({format_inr(city_limit)}).",
    }


def _apply_slabs(taxable_income: float, slabs: list[dict[str, Any]]) -> tuple[float, list[dict[str, Any]]]:
    """Apply progressive tax slabs and return total slab tax + per-slab breakdown."""
    total_tax = 0.0
    breakdown: list[dict[str, Any]] = []
    for slab in slabs:
        lower = slab["min"]
        upper = slab["max"]
        rate = slab["rate"]
        if taxable_income <= lower:
            taxable_in_slab = 0.0
        elif upper is None:
            taxable_in_slab = taxable_income - lower
        else:
            taxable_in_slab = min(taxable_income, upper) - lower
        tax_in_slab = taxable_in_slab * rate
        total_tax += tax_in_slab
        breakdown.append(
            {
                "label": slab["label"],
                "min": lower,
                "max": upper,
                "rate": rate,
                "rate_percent": int(round(rate * 100)),
                "taxable_in_slab": round(taxable_in_slab),
                "tax": round(tax_in_slab),
            }
        )
    return total_tax, breakdown


def _calculate_new_regime(data: dict[str, Any], rules: dict[str, Any], gross_income: float) -> dict[str, Any]:
    cfg = rules["new_regime"]
    std_deduction = min(data["annual_salary"], cfg["standard_deduction"])
    total_deductions = std_deduction
    taxable_income = max(0.0, gross_income - total_deductions)

    slab_tax_raw, slab_breakdown = _apply_slabs(taxable_income, cfg["slabs"])

    rebate_cfg = cfg["rebate"]
    rebate = 0.0
    marginal_relief = 0.0
    tax_after_rebate = slab_tax_raw

    if taxable_income <= rebate_cfg["max_taxable_income"]:
        rebate = min(slab_tax_raw, rebate_cfg["max_rebate"])
        tax_after_rebate = max(0.0, slab_tax_raw - rebate)
    elif cfg.get("marginal_relief"):
        excess_income = taxable_income - rebate_cfg["max_taxable_income"]
        if slab_tax_raw > excess_income:
            marginal_relief = slab_tax_raw - excess_income
            tax_after_rebate = excess_income

    cess = tax_after_rebate * rules["cess_rate"]
    total_tax = round(tax_after_rebate + cess)
    effective_rate = round((total_tax / gross_income) * 100, 2) if gross_income > 0 else 0.0

    deductions_list = [
        {
            "key": "standard_deduction",
            "label": "Standard Deduction",
            "section": cfg["section"],
            "claimed": round(std_deduction),
            "entered": cfg["standard_deduction"],
            "limit": cfg["standard_deduction"],
            "capped": False,
        }
    ]

    waterfall = [
        {"step": "Gross Income", "amount": round(gross_income), "kind": "start"},
        {"step": "Standard Deduction", "amount": -round(std_deduction), "kind": "deduction"},
        {"step": "Taxable Income", "amount": round(taxable_income), "kind": "subtotal"},
        {"step": "Slab Tax", "amount": round(slab_tax_raw), "kind": "tax"},
    ]
    if rebate > 0:
        waterfall.append({"step": "Rebate (Sec 156/87A)", "amount": -round(rebate), "kind": "relief"})
    if marginal_relief > 0:
        waterfall.append({"step": "Marginal Relief", "amount": -round(marginal_relief), "kind": "relief"})
    waterfall.append({"step": "Health & Ed. Cess (4%)", "amount": round(cess), "kind": "tax"})
    waterfall.append({"step": "Total Tax", "amount": total_tax, "kind": "end"})

    return {
        "regime": "new",
        "name": cfg["name"],
        "section": cfg["section"],
        "gross_income": round(gross_income),
        "standard_deduction": round(std_deduction),
        "hra_exemption": 0,
        "chapter_deductions": 0,
        "total_deductions": round(total_deductions),
        "deductions": deductions_list,
        "taxable_income": round(taxable_income),
        "slab_tax": round(slab_tax_raw),
        "slabs": slab_breakdown,
        "rebate": round(rebate),
        "rebate_section": rebate_cfg["section"],
        "marginal_relief": round(marginal_relief),
        "tax_before_cess": round(tax_after_rebate),
        "cess": round(cess),
        "cess_rate_percent": int(round(rules["cess_rate"] * 100)),
        "total_tax": total_tax,
        "effective_tax_rate": effective_rate,
        "take_home_annual": round(gross_income - total_tax),
        "take_home_monthly": round((gross_income - total_tax) / 12),
        "notices": [],
        "waterfall": waterfall,
    }


def _calculate_old_regime(
    data: dict[str, Any],
    rules: dict[str, Any],
    gross_income: float,
    hra_result: dict[str, Any],
) -> dict[str, Any]:
    cfg = rules["old_regime"]
    limits = rules["limits"]
    labels = rules["section_labels"]
    notices: list[dict[str, str]] = []

    std_deduction = min(data["annual_salary"], cfg["standard_deduction"])
    hra_exemption = hra_result["exemption"]

    sec_123_limit = limits["sec_123"]
    sec_123_claimed = min(data["sec_123"], sec_123_limit)
    if data["sec_123"] > sec_123_limit:
        notices.append(
            {
                "field": "sec_123",
                "message": f"{labels['sec_123']} capped at {format_inr(sec_123_limit)} (you entered {format_inr(data['sec_123'])}).",
            }
        )

    is_senior = data["age_group"] in ("60_79", "80_plus")
    sec_126_self_limit = limits["sec_126_self_senior"] if is_senior else limits["sec_126_self_below_60"]
    sec_126_parents_limit = (
        limits["sec_126_parents_senior"] if data["parents_senior"] else limits["sec_126_parents_below_60"]
    )
    sec_126_self_claimed = min(data["sec_126_self"], sec_126_self_limit)
    sec_126_parents_claimed = min(data["sec_126_parents"], sec_126_parents_limit)
    sec_126_entered = data["sec_126_self"] + data["sec_126_parents"]
    sec_126_limit = sec_126_self_limit + sec_126_parents_limit
    sec_126_claimed = sec_126_self_claimed + sec_126_parents_claimed

    if data["sec_126_self"] > sec_126_self_limit:
        notices.append(
            {
                "field": "sec_126_self",
                "message": f"{labels['sec_126']} (self & family) capped at {format_inr(sec_126_self_limit)} (you entered {format_inr(data['sec_126_self'])}).",
            }
        )
    if data["sec_126_parents"] > sec_126_parents_limit:
        notices.append(
            {
                "field": "sec_126_parents",
                "message": f"{labels['sec_126']} (parents) capped at {format_inr(sec_126_parents_limit)} (you entered {format_inr(data['sec_126_parents'])}).",
            }
        )

    nps_limit = limits["sec_124_self"]
    nps_claimed = min(data["nps_self"], nps_limit)
    if data["nps_self"] > nps_limit:
        notices.append(
            {
                "field": "nps_self",
                "message": f"{labels['sec_124']} (additional self NPS) capped at {format_inr(nps_limit)} (you entered {format_inr(data['nps_self'])}).",
            }
        )

    savings_limit = limits["savings_interest_senior"] if is_senior else limits["savings_interest_below_60"]
    savings_claimed = min(data["interest_income"], savings_limit) if data["interest_income"] > 0 else 0

    chapter_deductions = sec_123_claimed + sec_126_claimed + nps_claimed + savings_claimed
    total_deductions = std_deduction + hra_exemption + chapter_deductions
    taxable_income = max(0.0, gross_income - total_deductions)

    slabs = cfg["slabs_by_age"][data["age_group"]]
    slab_tax_raw, slab_breakdown = _apply_slabs(taxable_income, slabs)

    rebate_cfg = cfg["rebate"]
    rebate = 0.0
    tax_after_rebate = slab_tax_raw
    if taxable_income <= rebate_cfg["max_taxable_income"]:
        rebate = min(slab_tax_raw, rebate_cfg["max_rebate"])
        tax_after_rebate = max(0.0, slab_tax_raw - rebate)

    cess = tax_after_rebate * rules["cess_rate"]
    total_tax = round(tax_after_rebate + cess)
    effective_rate = round((total_tax / gross_income) * 100, 2) if gross_income > 0 else 0.0

    deductions_list = [
        {
            "key": "standard_deduction",
            "label": "Standard Deduction",
            "section": "Old Regime",
            "claimed": round(std_deduction),
            "entered": cfg["standard_deduction"],
            "limit": cfg["standard_deduction"],
            "capped": False,
        },
        {
            "key": "hra",
            "label": "HRA Exemption",
            "section": labels["hra"],
            "claimed": round(hra_exemption),
            "entered": round(data["hra_received"]),
            "limit": round(hra_exemption) if hra_result.get("eligible") and not hra_result.get("missing_info") else 0,
            "capped": hra_result.get("eligible") and data["hra_received"] > hra_exemption and not hra_result.get("missing_info"),
        },
        {
            "key": "sec_123",
            "label": "Investments & PF/ELSS",
            "section": labels["sec_123"],
            "claimed": round(sec_123_claimed),
            "entered": round(data["sec_123"]),
            "limit": sec_123_limit,
            "capped": data["sec_123"] > sec_123_limit,
        },
        {
            "key": "sec_126",
            "label": "Health Insurance",
            "section": labels["sec_126"],
            "claimed": round(sec_126_claimed),
            "entered": round(sec_126_entered),
            "limit": sec_126_limit,
            "capped": data["sec_126_self"] > sec_126_self_limit or data["sec_126_parents"] > sec_126_parents_limit,
        },
        {
            "key": "nps_self",
            "label": "NPS (Self Extra)",
            "section": labels["sec_124"],
            "claimed": round(nps_claimed),
            "entered": round(data["nps_self"]),
            "limit": nps_limit,
            "capped": data["nps_self"] > nps_limit,
        },
        {
            "key": "savings_interest",
            "label": "Interest Deduction",
            "section": labels["savings_interest"],
            "claimed": round(savings_claimed),
            "entered": round(data["interest_income"]),
            "limit": savings_limit,
            "capped": data["interest_income"] > savings_limit,
        },
    ]

    waterfall = [
        {"step": "Gross Income", "amount": round(gross_income), "kind": "start"},
        {"step": "Standard Deduction", "amount": -round(std_deduction), "kind": "deduction"},
    ]
    if hra_exemption > 0:
        waterfall.append({"step": "HRA Exemption", "amount": -round(hra_exemption), "kind": "deduction"})
    if chapter_deductions > 0:
        waterfall.append({"step": "Deductions (123/124/126)", "amount": -round(chapter_deductions), "kind": "deduction"})
    waterfall.append({"step": "Taxable Income", "amount": round(taxable_income), "kind": "subtotal"})
    waterfall.append({"step": "Slab Tax", "amount": round(slab_tax_raw), "kind": "tax"})
    if rebate > 0:
        waterfall.append({"step": "Rebate (Sec 156/87A)", "amount": -round(rebate), "kind": "relief"})
    waterfall.append({"step": "Health & Ed. Cess (4%)", "amount": round(cess), "kind": "tax"})
    waterfall.append({"step": "Total Tax", "amount": total_tax, "kind": "end"})

    return {
        "regime": "old",
        "name": cfg["name"],
        "section": cfg["section"],
        "gross_income": round(gross_income),
        "standard_deduction": round(std_deduction),
        "hra_exemption": round(hra_exemption),
        "chapter_deductions": round(chapter_deductions),
        "total_deductions": round(total_deductions),
        "deductions": deductions_list,
        "taxable_income": round(taxable_income),
        "slab_tax": round(slab_tax_raw),
        "slabs": slab_breakdown,
        "rebate": round(rebate),
        "rebate_section": rebate_cfg["section"],
        "marginal_relief": 0,
        "tax_before_cess": round(tax_after_rebate),
        "cess": round(cess),
        "cess_rate_percent": int(round(rules["cess_rate"] * 100)),
        "total_tax": total_tax,
        "effective_tax_rate": effective_rate,
        "take_home_annual": round(gross_income - total_tax),
        "take_home_monthly": round((gross_income - total_tax) / 12),
        "notices": notices,
        "waterfall": waterfall,
    }


def calculate_tax(payload: dict[str, Any]) -> dict[str, Any]:
    """Calculate both New and Old regimes and compare them deterministically."""
    data, rules = validate_inputs(payload)
    gross_income = data["annual_salary"] + data["interest_income"]
    hra_result = calculate_hra(data, rules)

    new_res = _calculate_new_regime(data, rules, gross_income)
    old_res = _calculate_old_regime(data, rules, gross_income, hra_result)

    diff = old_res["total_tax"] - new_res["total_tax"]
    if diff > 0:
        winner = "new"
        savings = diff
        headline = f"New Regime saves you {format_inr(savings)} per year"
    elif diff < 0:
        winner = "old"
        savings = abs(diff)
        headline = f"Old Regime saves you {format_inr(savings)} per year"
    else:
        winner = "tie"
        savings = 0
        headline = "Both regimes result in the exact same tax"

    # Compute break-even extra deductions needed for Old to match New (informational)
    all_notices = list(old_res["notices"])
    if hra_result.get("missing_info"):
        all_notices.append({"field": "hra", "message": hra_result["note"]})

    return {
        "inputs": data,
        "meta": {
            "tax_year": rules["tax_year"],
            "label": rules["label"],
            "sublabel": rules["sublabel"],
            "act_name": rules["act_name"],
            "metro_cities": rules["hra"]["metro_cities"],
            "hra_note": rules["hra"]["note"],
            "disclaimer": "Educational estimate only — not professional tax advice. Verify rules against incometaxindia.gov.in before filing.",
        },
        "gross_income": round(gross_income),
        "hra": hra_result,
        "new_regime": new_res,
        "old_regime": old_res,
        "comparison": {
            "winner": winner,
            "savings": round(savings),
            "difference_old_minus_new": round(diff),
            "headline": headline,
            "new_effective_rate": new_res["effective_tax_rate"],
            "old_effective_rate": old_res["effective_tax_rate"],
        },
        "notices": all_notices,
    }
