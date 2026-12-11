import unittest
from types import SimpleNamespace

from qatoolkit import llm_eval
from qatoolkit.sample_data import EVAL_ANSWERS, EVAL_CASES


class EvalTests(unittest.TestCase):
    def setUp(self):
        self.cases = llm_eval.load_cases(EVAL_CASES)

    def test_correct_answer_passes(self):
        r = llm_eval.check_answer(self.cases[0], EVAL_ANSWERS["q1"])
        self.assertTrue(r.passed)
        self.assertEqual(r.score, 1.0)

    def test_forbidden_claim_is_caught(self):
        r = llm_eval.check_answer(self.cases[1], EVAL_ANSWERS["q2"])
        self.assertFalse(r.passed)
        self.assertTrue(any(f.startswith("forbidden_claim") for f in r.failures))

    def test_empty_answer_fails(self):
        r = llm_eval.check_answer(self.cases[4], "")
        self.assertIn("empty_answer", r.failures)

    def test_error_patterns_group_failures(self):
        results = llm_eval.evaluate(self.cases, EVAL_ANSWERS)
        patterns = llm_eval.error_patterns(results)
        self.assertGreaterEqual(patterns["forbidden_claim"], 2)
        self.assertIn("empty_answer", patterns)

    def test_parse_judge_reply_handles_code_fences(self):
        score, notes = llm_eval.parse_judge_reply('```json\n{"score": 4, "notes": "Clear."}\n```')
        self.assertEqual(score, 4.0)
        self.assertEqual(notes, "Clear.")

    def test_parse_judge_reply_bad_input(self):
        self.assertEqual(llm_eval.parse_judge_reply("no json here"), (None, None))

    def test_judge_uses_injected_client(self):
        block = SimpleNamespace(type="text", text='{"score": 5, "notes": "Great"}')
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(content=[block])))
        score, notes = llm_eval.judge_with_llm(client, "any-model", self.cases[0], "answer")
        self.assertEqual((score, notes), (5.0, "Great"))


if __name__ == "__main__":
    unittest.main()
