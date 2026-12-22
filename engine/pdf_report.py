"""Zero-dependency pure-Python one-page PDF snapshot generator for TAXPILOT.

Produces a crisp, valid PDF 1.4 document with deep-teal branding, comparison
table, slab breakdown, key deductions, and educational disclaimer.
"""

from __future__ import annotations

from typing import Any

from .calculator import format_inr


def _pdf_escape(text: str) -> str:
    """Escape text for PDF WinAnsi string literals (replace ₹ with Rs.)."""
    safe = (
        str(text)
        .replace("\u20b9", "Rs. ")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2264", "<=")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2192", "->")
        .replace("\u00b7", "|")
    )
    safe = safe.encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _fmt(amount: float | int) -> str:
    return format_inr(amount).replace("\u20b9", "Rs. ")


class _PdfCanvas:
    """Minimal vector drawing helper for a single A4 page (595 x 842 pt)."""

    def __init__(self, width: float = 595.0, height: float = 842.0):
        self.w = width
        self.h = height
        self.cmds: list[str] = []

    def _rgb(self, hex_color: str) -> str:
        c = hex_color.lstrip("#")
        r = int(c[0:2], 16) / 255.0
        g = int(c[2:4], 16) / 255.0
        b = int(c[4:6], 16) / 255.0
        return f"{r:.3f} {g:.3f} {b:.3f}"

    def rect(self, x: float, y_top: float, w: float, h: float, fill: str | None = None, stroke: str | None = None, lw: float = 0.7):
        y = self.h - y_top - h
        parts = []
        if fill:
            parts.append(f"{self._rgb(fill)} rg")
        if stroke:
            parts.append(f"{self._rgb(stroke)} RG {lw:.2f} w")
        parts.append(f"{x:.1f} {y:.1f} {w:.1f} {h:.1f} re")
        if fill and stroke:
            parts.append("B")
        elif fill:
            parts.append("f")
        elif stroke:
            parts.append("S")
        self.cmds.append(" ".join(parts))

    def line(self, x1: float, y1_top: float, x2: float, y2_top: float, stroke: str = "#E2E0D8", lw: float = 0.7):
        self.cmds.append(
            f"{self._rgb(stroke)} RG {lw:.2f} w {x1:.1f} {self.h - y1_top:.1f} m {x2:.1f} {self.h - y2_top:.1f} l S"
        )

    def text(self, x: float, y_top: float, text: str, size: float = 10, font: str = "F1", color: str = "#162A30"):
        y = self.h - y_top
        esc = _pdf_escape(text)
        self.cmds.append(
            f"BT {self._rgb(color)} rg /{font} {size:.1f} Tf {x:.1f} {y:.1f} Td ({esc}) Tj ET"
        )

    def build_pdf(self) -> bytes:
        stream_data = "\n".join(self.cmds).encode("latin-1", "replace")
        objs: list[bytes] = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            (
                f"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.w:.0f} {self.h:.0f}] "
                "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >> endobj\n"
            ).encode("ascii"),
            b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >> endobj\n",
            f"6 0 obj << /Length {len(stream_data)} >> stream\n".encode("ascii")
            + stream_data
            + b"\nendstream endobj\n",
        ]

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for obj in objs:
            offsets.append(len(out))
            out.extend(obj)
        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        out.extend(
            f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        return bytes(out)


def generate_pdf_report(result: dict[str, Any], opportunities: dict[str, Any] | None = None) -> bytes:
    """Build a clean one-page TAXPILOT PDF tax snapshot."""
    c = _PdfCanvas()
    meta = result["meta"]
    inp = result["inputs"]
    new_r = result["new_regime"]
    old_r = result["old_regime"]
    comp = result["comparison"]

    # Background warm paper
    c.rect(0, 0, 595, 842, fill="#FAF9F6")

    # Header band
    c.rect(0, 0, 595, 108, fill="#0F4C5C")
    c.rect(0, 104, 595, 4, fill="#F4A259")
    c.text(36, 40, "TAXPILOT", size=22, font="F2", color="#FFFFFF")
    c.text(36, 62, f"One-Page Tax Snapshot  |  {meta['label']} ({meta['act_name']})", size=10.5, font="F1", color="#CBE4EA")
    c.text(36, 82, "Educational estimate only. Not professional tax advice.", size=8.5, font="F1", color="#F4A259")

    # Winner highlight card
    winner_fill = "#E8F6EF" if comp["winner"] != "tie" else "#EFF3F4"
    winner_border = "#5BBA8F" if comp["winner"] != "tie" else "#0F4C5C"
    c.rect(36, 128, 523, 64, fill=winner_fill, stroke=winner_border, lw=1.2)
    c.text(52, 152, comp["headline"].replace("\u20b9", "Rs. "), size=14.5, font="F2", color="#0F4C5C")
    sub_msg = (
        f"Gross Income: {_fmt(result['gross_income'])}   |   "
        f"New Tax: {_fmt(new_r['total_tax'])} ({new_r['effective_tax_rate']}%)   |   "
        f"Old Tax: {_fmt(old_r['total_tax'])} ({old_r['effective_tax_rate']}%)"
    )
    c.text(52, 174, sub_msg, size=9.5, font="F1", color="#2B4B54")

    # Comparison side-by-side table
    c.text(36, 220, "1. Side-by-Side Regime Comparison", size=12, font="F2", color="#0F4C5C")
    y = 232
    c.rect(36, y, 523, 24, fill="#0F4C5C")
    c.text(46, y + 16, "Component", size=9.5, font="F2", color="#FFFFFF")
    c.text(285, y + 16, "New Regime (Sec 202/115BAC)", size=9.5, font="F2", color="#FFFFFF")
    c.text(435, y + 16, "Old Regime", size=9.5, font="F2", color="#FFFFFF")

    rows = [
        ("Gross Income (Salary + Interest)", _fmt(result["gross_income"]), _fmt(result["gross_income"])),
        ("Standard Deduction", _fmt(-new_r["standard_deduction"]), _fmt(-old_r["standard_deduction"])),
        ("HRA Exemption", "Not allowed", _fmt(-old_r["hra_exemption"]) if old_r["hra_exemption"] > 0 else "Rs. 0"),
        ("Deductions (Sec 123/124/126/Int.)", "Not allowed", _fmt(-old_r["chapter_deductions"]) if old_r["chapter_deductions"] > 0 else "Rs. 0"),
        ("Taxable Income", _fmt(new_r["taxable_income"]), _fmt(old_r["taxable_income"])),
        ("Income Tax from Slabs", _fmt(new_r["slab_tax"]), _fmt(old_r["slab_tax"])),
        ("Rebate (Sec 156 / 87A)", _fmt(-new_r["rebate"]) if new_r["rebate"] > 0 else "Rs. 0", _fmt(-old_r["rebate"]) if old_r["rebate"] > 0 else "Rs. 0"),
        ("Marginal Relief", _fmt(-new_r["marginal_relief"]) if new_r["marginal_relief"] > 0 else "Rs. 0", "Rs. 0"),
        ("Health & Education Cess (4%)", _fmt(new_r["cess"]), _fmt(old_r["cess"])),
        ("Total Tax Payable", _fmt(new_r["total_tax"]), _fmt(old_r["total_tax"])),
        ("Est. Monthly Take-Home", _fmt(new_r["take_home_monthly"]), _fmt(old_r["take_home_monthly"])),
    ]

    for idx, (label, new_val, old_val) in enumerate(rows):
        row_y = y + 24 + idx * 21
        is_total = label == "Total Tax Payable"
        bg = "#E5EFF2" if is_total else ("#FFFFFF" if idx % 2 == 0 else "#F4F3EE")
        c.rect(36, row_y, 523, 21, fill=bg, stroke="#E5E3DA", lw=0.4)
        font = "F2" if is_total or label == "Taxable Income" else "F1"
        c.text(46, row_y + 14, label, size=9, font=font, color="#0F4C5C" if is_total else "#1E353C")
        c.text(285, row_y + 14, new_val, size=9, font=font, color="#0F4C5C" if is_total else "#1E353C")
        c.text(435, row_y + 14, old_val, size=9, font=font, color="#0F4C5C" if is_total else "#1E353C")

    # Section 2: Slab Breakdown (Winning Regime)
    win_obj = new_r if comp["winner"] in ("new", "tie") else old_r
    sy = 492
    c.text(36, sy, f"2. Slab Breakdown — {win_obj['name']} ({win_obj['section']})", size=12, font="F2", color="#0F4C5C")
    sy += 12
    c.rect(36, sy, 523, 21, fill="#1B6477")
    c.text(46, sy + 14, "Income Slab", size=9, font="F2", color="#FFFFFF")
    c.text(215, sy + 14, "Rate", size=9, font="F2", color="#FFFFFF")
    c.text(310, sy + 14, "Income in Slab", size=9, font="F2", color="#FFFFFF")
    c.text(455, sy + 14, "Tax", size=9, font="F2", color="#FFFFFF")

    for i, slab in enumerate(win_obj["slabs"]):
        ry = sy + 21 + i * 18
        bg = "#FFFFFF" if i % 2 == 0 else "#F4F3EE"
        c.rect(36, ry, 523, 18, fill=bg, stroke="#E5E3DA", lw=0.4)
        c.text(46, ry + 12.5, slab["label"], size=8.5, font="F1", color="#1E353C")
        c.text(215, ry + 12.5, f"{slab['rate_percent']}%", size=8.5, font="F1", color="#1E353C")
        c.text(310, ry + 12.5, _fmt(slab["taxable_in_slab"]), size=8.5, font="F1", color="#1E353C")
        c.text(455, ry + 12.5, _fmt(slab["tax"]), size=8.5, font="F2" if slab["tax"] > 0 else "F1", color="#1E353C")

    # Section 3: Profile Inputs & Opportunities
    py = 656
    c.text(36, py, "3. Key Inputs & Deduction Snapshot", size=12, font="F2", color="#0F4C5C")
    c.rect(36, py + 10, 523, 108, fill="#FFFFFF", stroke="#E5E3DA", lw=0.8)

    age_map = {"below_60": "Below 60", "60_79": "Senior (60-79)", "80_plus": "Super Senior (80+)"}
    lines = [
        f"Age group: {age_map.get(inp['age_group'], inp['age_group'])}    |    Salary: {_fmt(inp['annual_salary'])}    |    Interest: {_fmt(inp['interest_income'])}",
        f"Sec 123 (earlier 80C): {_fmt(inp['sec_123'])}    |    Sec 126 (earlier 80D): {_fmt(inp['sec_126_self'] + inp['sec_126_parents'])}    |    NPS Sec 124: {_fmt(inp['nps_self'])}",
        f"Paying rent: {'Yes' if inp['pays_rent'] else 'No'}    |    City tier: {'50% Metro' if inp['is_metro'] else '40% Non-Metro'}    |    HRA Exempt (Old): {_fmt(old_r['hra_exemption'])}",
    ]
    for idx, line_txt in enumerate(lines):
        c.text(48, py + 31 + idx * 18, line_txt, size=8.8, font="F1", color="#2B4B54")

    if opportunities and opportunities.get("opportunities"):
        counts = opportunities["counts"]
        c.line(48, py + 79, 545, py + 79, stroke="#E5E3DA")
        c.text(
            48,
            py + 96,
            f"Opportunity Badges:   {counts['claimed']} Claimed   |   {counts['room_left']} Room left   |   "
            f"{counts['need_info']} Need info   |   {counts['not_in_regime']} Not in winner regime",
            size=8.8,
            font="F2",
            color="#0F4C5C",
        )
        c.text(
            48,
            py + 111,
            "No PAN, Aadhaar, or bank details were collected or stored.",
            size=7.8,
            font="F1",
            color="#5E7379",
        )

    # Footer disclaimer
    c.line(36, 796, 559, 796, stroke="#D8D5CB", lw=0.8)
    c.text(
        36,
        812,
        "TAXPILOT  |  Your Intelligent Co-Pilot for Tax Planning. Verify slabs, HRA cities, and rules on incometaxindia.gov.in.",
        size=8,
        font="F1",
        color="#5E7379",
    )
    c.text(
        36,
        826,
        "Disclaimer: This snapshot is an educational estimate only and does not constitute professional tax or financial advice.",
        size=7.5,
        font="F1",
        color="#7C8E93",
    )

    return c.build_pdf()
