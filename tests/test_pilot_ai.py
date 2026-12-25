"""Comprehensive automated tests for PILOT AI NLU, RAG, Python engine integration, memory & fallback."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ai.prompts as prompts
from ai.nlu import extract_tax_entities, normalize_query


class TestPilotAIComprehensive(unittest.TestCase):
    def setUp(self):
        # Force offline deterministic mode by default so unit tests never require network
        self._env = patch.dict(os.environ, {"GEMINI_API_KEY": ""})
        self._env.start()

    def tearDown(self):
        self._env.stop()

    def test_1_greetings_and_basic_tax_definitions(self):
        for g in ("hi", "Hello PILOT AI!", "Namaste", "Good morning"):
            res = prompts.answer_question(g)
            self.assertTrue(res["found"])
            self.assertEqual(res["mode"], "intent_greeting")
            self.assertEqual(res["sources"], [])

        # Including spelling typo 'incometax'
        res_def = prompts.answer_question("What is incometax?")
        self.assertTrue(res_def["found"])
        self.assertTrue(any(s["file"] == "income_tax_basics.md" for s in res_def["sources"]))

    def test_2_form16_tds_hra_and_deductions(self):
        tds = prompts.answer_question("Explain Form 16 and TDS for salaried employees")
        self.assertTrue(tds["found"])
        self.assertTrue(any(s["file"] == "income_tax_basics.md" for s in tds["sources"]))

        hra_fy = prompts.answer_question("How does Bengaluru HRA differ between FY 2025-26 and Tax Year 2026-27?")
        self.assertTrue(hra_fy["found"])
        self.assertTrue(any(s["file"] in ("fy_comparison_2025_2026.md", "hra.md") for s in hra_fy["sources"]))

        ded_80c = prompts.answer_question("What is the Section 123 (earlier 80-C) limit?")
        self.assertTrue(ded_80c["found"])
        self.assertTrue(any(s["file"] == "deductions.md" for s in ded_80c["sources"]))

    def test_3_old_vs_new_regime_comparison(self):
        cmp_res = prompts.answer_question("Compare Old vs New regime for 18 lakh salary with 1.5 lakh 80C")
        self.assertTrue(cmp_res["found"])
        self.assertEqual(cmp_res["mode"], "python_calculated")
        self.assertIn("| Component | New Regime", cmp_res["answer"])
        self.assertEqual(cmp_res["calculated"]["new_tax"], 150_800)
        self.assertEqual(cmp_res["calculated"]["old_tax"], 304_200)
        self.assertEqual(cmp_res["calculated"]["winner"], "new")

    def test_4_and_5_salary_calculations_rebate_cess_and_scope(self):
        # 12.75L New -> ₹0 tax via ₹75k std deduction + Sec 156 rebate
        r1 = prompts.answer_question("Calculate tax for 12.75 lakh salary")
        self.assertEqual(r1["calculated"]["new_tax"], 0)

        # 12.85L New -> ₹10,400 via marginal relief + 4% cess
        r2 = prompts.answer_question("Calculate tax for 12.85L salary")
        self.assertEqual(r2["calculated"]["new_tax"], 10_400)
        self.assertIn("Marginal Relief", r2["answer"])

        # 20L New -> ₹1,92,400
        r3 = prompts.answer_question("Calculate tax for 20 lakh salary")
        self.assertEqual(r3["calculated"]["new_tax"], 192_400)

        # >50L -> honest surcharge scope limit message, never guesses
        r_high = prompts.answer_question("Calculate tax for 75 lakh salary")
        self.assertEqual(r_high["mode"], "scope_limit")
        self.assertIn("surcharge", r_high["answer"].lower())

    def test_6_missing_information_asks_instead_of_guessing(self):
        res = prompts.answer_question("Calculate my income tax")
        self.assertEqual(res["mode"], "needs_info")
        self.assertIn("annual salary", res["answer"].lower())
        self.assertEqual(res["sources"], [])

    def test_7_followup_conversation_memory_and_recalculation(self):
        history = [
            {"role": "user", "text": "Calculate tax for 10 lakh salary"},
            {"role": "bot", "text": "Calculated for 10 lakh."},
        ]
        # Turn 2: Salary increases to 12 lakhs
        res2 = prompts.answer_question("What if my salary increases to 12 lakhs?", history=history)
        self.assertEqual(res2["calculated"]["new_tax"], 0)
        self.assertEqual(res2["calculated"]["old_tax"], 163_800)

        # Turn 3: Switch focus to Old Regime while remembering 12 lakhs
        history.extend([
            {"role": "user", "text": "What if my salary increases to 12 lakhs?"},
            {"role": "bot", "text": res2["answer"]},
        ])
        res3 = prompts.answer_question("Now calculate under the Old Regime.", history=history)
        self.assertEqual(res3["calculated"]["old_tax"], 163_800)
        self.assertIn("Step-by-step (Old Regime)", res3["answer"])

    def test_8_and_9_unrelated_and_unavailable_info_never_invents_citations(self):
        for q in (
            "What is the weather in Delhi?",
            "Who won yesterday's cricket match?",
            "How are crypto futures taxed?",
            "How are short term capital gains taxed?",
        ):
            res = prompts.answer_question(q)
            self.assertFalse(res["found"])
            self.assertEqual(res["mode"], "refusal")
            self.assertEqual(res["sources"], [])

    def test_10_gemini_api_failure_falls_back_gracefully(self):
        fake_genai = MagicMock()
        fake_genai.Client.side_effect = TimeoutError("Gemini timeout")

        with patch.object(prompts, "genai", fake_genai), patch.dict(
            os.environ, {"GEMINI_API_KEY": "fake-key"}
        ):
            # Calculation request falls back cleanly to Python engine table
            calc_res = prompts.answer_question("Calculate tax for 12.85 lakh salary")
            self.assertTrue(calc_res["found"])
            self.assertEqual(calc_res["mode"], "python_calculated")
            self.assertEqual(calc_res["calculated"]["new_tax"], 10_400)

            # Knowledge query falls back cleanly to verified_notes
            rag_res = prompts.answer_question("What is income tax?")
            self.assertTrue(rag_res["found"])
            self.assertEqual(rag_res["mode"], "verified_notes")
            self.assertGreaterEqual(len(rag_res["sources"]), 1)

    def test_typo_normalization_and_entity_extraction(self):
        self.assertIn("calculate", normalize_query("calulate salery 12 lac"))
        ents = extract_tax_entities("FY 2025-26 salary 15 lakh with 1.5 lakh 80c in Banglore")
        self.assertEqual(ents["tax_year"], "2025-26")
        self.assertEqual(ents["annual_salary"], 1_500_000)
        self.assertEqual(ents["sec_123"], 150_000)
        self.assertEqual(ents["city"], "Bengaluru")


if __name__ == "__main__":
    unittest.main()
