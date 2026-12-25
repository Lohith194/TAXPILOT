"""Comprehensive tests for TaxSaathi calculator, eligibility, AI retriever, and PDF report."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.prompts import answer_question
from engine.calculator import ValidationError, calculate_tax, format_inr
from engine.eligibility import find_opportunities
from engine.pdf_report import generate_pdf_report


class TestOfficialCases(unittest.TestCase):
    """Exact verification of all 5 test cases from TaxSaathi Architecture Section 6."""

    def test_case_1_12l_new(self):
        res = calculate_tax({"annual_salary": 1_200_000, "age_group": "below_60"})
        self.assertEqual(res["new_regime"]["total_tax"], 0)

    def test_case_2_12_75l_new(self):
        res = calculate_tax({"annual_salary": 1_275_000, "age_group": "below_60"})
        self.assertEqual(res["new_regime"]["taxable_income"], 1_200_000)
        self.assertEqual(res["new_regime"]["rebate"], 60_000)
        self.assertEqual(res["new_regime"]["total_tax"], 0)

    def test_case_3_12_85l_new_marginal_relief(self):
        res = calculate_tax({"annual_salary": 1_285_000, "age_group": "below_60"})
        self.assertEqual(res["new_regime"]["taxable_income"], 1_210_000)
        self.assertEqual(res["new_regime"]["marginal_relief"], 51_500)
        self.assertEqual(res["new_regime"]["cess"], 400)
        self.assertEqual(res["new_regime"]["total_tax"], 10_400)

    def test_case_4_20l_new(self):
        res = calculate_tax({"annual_salary": 2_000_000, "age_group": "below_60"})
        self.assertEqual(res["new_regime"]["total_tax"], 192_400)

    def test_case_5_12l_old_with_123_and_126(self):
        res = calculate_tax(
            {
                "annual_salary": 1_200_000,
                "age_group": "below_60",
                "sec_123": 50_000,
                "sec_126_self": 15_000,
                "pays_rent": False,
            }
        )
        self.assertEqual(res["old_regime"]["taxable_income"], 1_085_000)
        self.assertEqual(res["old_regime"]["total_tax"], 143_520)


class TestEdgeCasesAndFeatures(unittest.TestCase):
    def test_hra_metro_2026_includes_bengaluru(self):
        payload = {
            "tax_year": "2026-27",
            "annual_salary": 1_800_000,
            "pays_rent": True,
            "annual_rent": 480_000,
            "hra_received": 450_000,
            "basic_plus_da": 800_000,
            "city": "Bengaluru",
        }
        res_26 = calculate_tax(payload)
        self.assertTrue(res_26["inputs"]["is_metro"])
        self.assertEqual(res_26["hra"]["components"]["city_percent"], 50)
        self.assertEqual(res_26["hra"]["exemption"], 400_000)

        payload_25 = dict(payload, tax_year="2025-26")
        res_25 = calculate_tax(payload_25)
        self.assertFalse(res_25["inputs"]["is_metro"])
        self.assertEqual(res_25["hra"]["components"]["city_percent"], 40)
        self.assertEqual(res_25["hra"]["exemption"], 320_000)

    def test_deduction_capping_with_notices(self):
        res = calculate_tax(
            {
                "annual_salary": 1_500_000,
                "sec_123": 250_000,
                "sec_126_self": 60_000,
                "nps_self": 80_000,
            }
        )
        self.assertEqual(res["old_regime"]["chapter_deductions"], 225_000)  # 150k + 25k + 50k
        self.assertGreaterEqual(len(res["notices"]), 3)

    def test_senior_and_super_senior_old_slabs(self):
        senior = calculate_tax({"annual_salary": 600_000, "age_group": "60_79"})
        # taxable = 550k -> 3L nil, 2L@5% = 10k, 50k@20% = 10k -> 20k * 1.04 = 20,800
        self.assertEqual(senior["old_regime"]["total_tax"], 20_800)

        super_sr = calculate_tax({"annual_salary": 600_000, "age_group": "80_plus"})
        # taxable = 550k -> 5L nil, 50k@20% = 10k -> 10,400
        self.assertEqual(super_sr["old_regime"]["total_tax"], 10_400)

    def test_tie_regime(self):
        res = calculate_tax({"annual_salary": 450_000})
        self.assertEqual(res["comparison"]["winner"], "tie")
        self.assertEqual(res["new_regime"]["total_tax"], 0)
        self.assertEqual(res["old_regime"]["total_tax"], 0)

    def test_salary_above_50l_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            calculate_tax({"annual_salary": 5_500_000})
        self.assertEqual(ctx.exception.code, "outside_v1_scope")

    def test_negative_input_rejected(self):
        with self.assertRaises(ValidationError):
            calculate_tax({"annual_salary": -100_000})

    def test_opportunities_badges(self):
        res = calculate_tax(
            {
                "annual_salary": 1_800_000,
                "pays_rent": True,
                "annual_rent": 420_000,
                "hra_received": 360_000,
                "basic_plus_da": 720_000,
                "city": "Mumbai",
                "sec_123": 150_000,
                "sec_126_self": 15_000,
                "nps_self": 0,
            }
        )
        opps = find_opportunities(res["inputs"], res)
        self.assertEqual(len(opps["opportunities"]), 6)
        self.assertIn("claimed", opps["counts"])

    def test_ask_saathi_grounded_and_refusal(self):
        calc = calculate_tax({"annual_salary": 1_285_000})
        ans = answer_question("Why is marginal relief applied?", calc)
        self.assertTrue(ans["found"])
        self.assertGreaterEqual(len(ans["sources"]), 1)

        refusal = answer_question("How are crypto futures taxed?")
        self.assertFalse(refusal["found"])
        self.assertEqual(refusal["mode"], "refusal")

    def test_greeting_and_smalltalk_no_irrelevant_sources(self):
        for msg in ("hi", "Hello PILOT AI!", "Good morning", "Namaste"):
            res = answer_question(msg)
            self.assertTrue(res["found"])
            self.assertEqual(res["mode"], "intent_greeting")
            self.assertEqual(res["sources"], [])
            self.assertIn("PILOT AI", res["answer"])

        calc = calculate_tax({"annual_salary": 1_200_000})
        res_with_calc = answer_question("Hey", calc)
        self.assertEqual(res_with_calc["mode"], "intent_greeting")
        self.assertEqual(res_with_calc["sources"], [])
        self.assertIn("2026-27", res_with_calc["answer"])

        thanks = answer_question("Thank you!")
        self.assertEqual(thanks["mode"], "intent_thanks")
        self.assertEqual(thanks["sources"], [])

    def test_rag_chunking_synonyms_and_fy_distinction(self):
        from ai.retriever import retrieve_notes

        # Synonym + new knowledge base lookup (80E -> Section 129)
        chunks_80e, out = retrieve_notes("Is 80E education loan interest deductible?")
        self.assertFalse(out)
        self.assertTrue(any(c["filename"] == "tax_saving_strategies.md" for c in chunks_80e))

        # FY 2025-26 vs 2026-27 distinction
        chunks_fy, out2 = retrieve_notes("What changed between FY 2025-26 and Tax Year 2026-27 for Bangalore HRA?")
        self.assertFalse(out2)
        self.assertTrue(any(c["filename"] in ("fy_comparison_2025_2026.md", "hra.md") for c in chunks_fy))

        # Follow-up question with active context
        calc = calculate_tax({"annual_salary": 1_800_000, "sec_123": 50_000})
        calc["opportunities"] = find_opportunities(calc["inputs"], calc)
        followup = answer_question(
            "How much can I save?",
            calc,
            history=[{"role": "user", "text": "Explain Section 123 (earlier 80C)"}],
        )
        self.assertTrue(followup["found"])
        self.assertGreaterEqual(len(followup["sources"]), 1)

        # Deterministic python_simulations check
        import ai.prompts as prompts_mod
        ctx_json = prompts_mod._format_calc_context(calc)
        self.assertIn("python_simulations", ctx_json)
        self.assertIn("Max Section 123", ctx_json)

    def test_chatbot_definitions_regimes_deductions_hra_and_unrelated(self):
        # Basic tax definitions
        def_ans = answer_question("What is income tax?")
        self.assertTrue(def_ans["found"])
        self.assertGreaterEqual(len(def_ans["sources"]), 1)
        self.assertTrue(any(s["file"] == "income_tax_basics.md" for s in def_ans["sources"]))

        tds_ans = answer_question("What is Form 16 and TDS?")
        self.assertTrue(tds_ans["found"])
        self.assertTrue(any(s["file"] == "income_tax_basics.md" for s in tds_ans["sources"]))

        # Deductions
        ded_ans = answer_question("What is the 80D health insurance limit?")
        self.assertTrue(ded_ans["found"])
        self.assertTrue(any(s["file"] == "deductions.md" for s in ded_ans["sources"]))

        # HRA
        hra_ans = answer_question("How is HRA calculated in Bengaluru?")
        self.assertTrue(hra_ans["found"])
        self.assertTrue(any(s["file"] == "hra.md" for s in hra_ans["sources"]))

        # Tax regimes
        reg_ans = answer_question("Compare New vs Old tax regime")
        self.assertTrue(reg_ans["found"])
        self.assertTrue(any(s["file"] == "regimes.md" for s in reg_ans["sources"]))

        # Unrelated & out-of-scope questions still refused cleanly
        for bad_q in ("What is the weather today?", "Write a cricket poem", "How are crypto futures taxed?"):
            bad_ans = answer_question(bad_q)
            self.assertFalse(bad_ans["found"])
            self.assertEqual(bad_ans["mode"], "refusal")
            self.assertEqual(bad_ans["sources"], [])

    def test_ask_saathi_gemini_sdk_mocked(self):
        import ai.prompts as prompts_mod

        calc = calculate_tax({"annual_salary": 1_285_000})
        calc["opportunities"] = find_opportunities(calc["inputs"], calc)

        fake_resp = MagicMock()
        fake_resp.text = "New Regime saves you ₹10,400+ with Section 156 (earlier 87A) marginal relief."
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_resp
        fake_genai = MagicMock()
        fake_genai.Client.return_value = fake_client

        with patch.object(prompts_mod, "genai", fake_genai), patch.dict(
            os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"}
        ):
            ans = prompts_mod.answer_question(
                "Explain my marginal relief",
                calc,
                history=[{"role": "user", "text": "Hi"}, {"role": "bot", "text": "Hello!"}],
            )

        self.assertTrue(ans["found"])
        self.assertEqual(ans["mode"], "llm_grounded")
        self.assertIn("Section 156", ans["answer"])
        fake_genai.Client.assert_called_once_with(api_key="test-key")
        call_kwargs = fake_client.models.generate_content.call_args.kwargs
        self.assertEqual(call_kwargs["model"], "gemini-3.5-flash-lite")
        self.assertEqual(len(call_kwargs["contents"]), 3)  # 2 history turns + current prompt

    def test_pdf_report_is_valid_pdf(self):
        res = calculate_tax({"annual_salary": 1_285_000})
        opps = find_opportunities(res["inputs"], res)
        pdf = generate_pdf_report(res, opps)
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf)

    def test_format_inr(self):
        self.assertEqual(format_inr(1285000), "₹12,85,000")
        self.assertEqual(format_inr(0), "₹0")
        self.assertEqual(format_inr(-50000), "-₹50,000")


if __name__ == "__main__":
    unittest.main()
