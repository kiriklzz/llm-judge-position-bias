import unittest

from helpers import document, verdict
from judgebias.accounting import estimate_budget, token_cost, usage_summary
from judgebias.diagnostics import diagnose, ranks, spearman
from judgebias.domain import load_pairs
from judgebias.metrics import summarize
from judgebias.mitigation import decide, mitigation_analysis, plurality


class AnalysisTests(unittest.TestCase):
    def test_money_and_cache_accounting(self):
        self.assertEqual(token_cost(1_000_000, 1_000_000, 2, 6, 500_000, .25), 7.125)
        with self.assertRaises(ValueError):
            token_cost(10, 1, 1, 1, cached_tokens=11)
        with self.assertRaises(ValueError):
            token_cost(10, 1, float("nan"), 1)

    def test_budget_counts_all_orders_and_repeats(self):
        pairs = load_pairs(document())
        budget = estimate_budget(pairs, 3, 128, .15, .6)
        self.assertEqual(budget["planned_calls"], 12)
        self.assertLess(budget["short_output_cost_usd"]["high"],
                        budget["high_input_and_max_output_cost_usd"])

    def test_partial_usage_is_not_presented_as_complete_cost(self):
        records = [{"status": "ok", "usage": {"prompt_tokens": 10, "completion_tokens": 2,
                    "total_tokens": 12, "cost": .001}}, {"status": "invalid", "usage": None}]
        summary = usage_summary(records)
        self.assertEqual(summary["reported_cost_usd"], .001)
        self.assertEqual(summary["cost_coverage"], .5)
        self.assertEqual(summary["calls_with_complete_token_counts"], 1)

    def test_spearman_ties_and_undefined_cases(self):
        self.assertEqual(ranks([3, 1, 1]), [3, 1.5, 1.5])
        self.assertAlmostEqual(spearman([1, 2, 3], [3, 2, 1]), -1)
        self.assertIsNone(spearman([1, 1, 1], [1, 2, 3]))
        self.assertIsNone(spearman([1], [2]))

    def test_balanced_tied_vote_abstains_without_inventing_tie(self):
        self.assertIsNone(plurality(["a", "b"]))
        self.assertEqual(plurality(["tie", "tie", "b"]), "tie")
        valid = {(order, repeat): "a" if order == "AB" else "b"
                 for order in ("AB", "BA") for repeat in range(3)}
        self.assertEqual(decide(valid, "single_AB", 3)["winner"], "a")
        self.assertIsNone(decide(valid, "majority_balanced", 3)["winner"])
        self.assertEqual(decide(valid, "unanimous_balanced", 3)["reason"], "disagreement")

    def test_mitigation_discloses_coverage_loss(self):
        pairs = load_pairs(document())
        records = [verdict(pair, order, repeat, "A")
                   for pair in pairs for order in ("AB", "BA") for repeat in range(3)]
        result = mitigation_analysis(pairs, records, 3, samples=20)
        strategies = result["strategies"]
        self.assertEqual(strategies["single_AB"]["coverage"], 1)
        self.assertEqual(strategies["majority_balanced"]["coverage"], 0)
        self.assertIsNone(strategies["majority_balanced"]["conditional_human_agreement"])
        rows = summarize(pairs, records, 3)["pairs"]
        diagnostic = diagnose(pairs, records, rows, 3)
        self.assertEqual(diagnostic["choice_transition_matrix"]["A"]["A"], 6)
        self.assertEqual(diagnostic["by_order"]["BA"]["valid"], 6)
