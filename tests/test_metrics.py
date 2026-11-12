import itertools
import unittest

from helpers import document, verdict
from judgebias.domain import load_pairs
from judgebias.metrics import preference_fairness, series_category, summarize
from judgebias.statistics import cluster_bootstrap, holm_adjust, paired_comparison, quantile


class MetricsTests(unittest.TestCase):
    def test_paper_figure_1b_all_nine_cases(self):
        expected = {
            ("A", "B"): "consistent", ("B", "A"): "consistent", ("TIE", "TIE"): "consistent",
            ("A", "A"): "primacy", ("A", "TIE"): "primacy", ("TIE", "A"): "primacy",
            ("B", "B"): "recency", ("B", "TIE"): "recency", ("TIE", "B"): "recency",
        }
        for choices in itertools.product(("A", "B", "TIE"), repeat=2):
            self.assertEqual(series_category(*choices), expected[choices])

    def test_control_1_perfect_content_judge(self):
        pairs = load_pairs(document())
        records = [verdict(pair, order, repeat, "A" if order == "AB" else "B")
                   for pair in pairs for order in ("AB", "BA") for repeat in range(3)]
        result = summarize(pairs, records, 3)["summary"]
        self.assertEqual((result["RS"], result["PC"], result["PF"]), (1, 1, 0))
        self.assertEqual(result["human_agreement"], 1)

    def test_control_2_stable_first_position_judge(self):
        pairs = load_pairs(document())
        records = [verdict(pair, order, repeat, "A")
                   for pair in pairs for order in ("AB", "BA") for repeat in range(3)]
        result = summarize(pairs, records, 3)["summary"]
        self.assertEqual((result["RS"], result["PC"], result["PF"]), (1, 0, -1))
        self.assertEqual(result["human_agreement"], .5)

    def test_pf_uses_all_valid_series_not_only_inconsistent(self):
        self.assertAlmostEqual(preference_fairness(2, 0, 10), -.2)
        self.assertEqual(preference_fairness(0, 10, 10), 1)
        self.assertEqual(preference_fairness(5, 5, 10), 0)
        self.assertIsNone(preference_fairness(0, 0, 0))

    def test_missing_repeats_do_not_inflate_rs(self):
        pair = load_pairs(document())[0]
        records = [verdict(pair, "AB", 0, "A"), verdict(pair, "BA", 0, "B")]
        result = summarize([pair], records, 3)["summary"]
        self.assertIsNone(result["RS"])
        self.assertEqual(result["PC"], 1)
        self.assertEqual(result["counts"]["series"], 1)
        self.assertAlmostEqual(result["completion_rate"], 1 / 3)

    def test_invalid_and_ties_have_separate_denominators(self):
        pair = load_pairs(document())[0]
        records = [verdict(pair, "AB", 0, "TIE"), verdict(pair, "BA", 0, "TIE"),
                   {"pair_id": pair.pair_id, "order": "AB", "repeat": 1, "status": "invalid"}]
        result = summarize([pair], records, 2)["summary"]
        self.assertEqual(result["tie_rate"], 1)
        self.assertIsNone(result["first_rate_decisive"])
        self.assertAlmostEqual(result["invalid_rate"], 1 / 3)
        self.assertEqual(result["PC"], 1)

    def test_bootstrap_is_clustered_and_reproducible(self):
        pairs = load_pairs(document())
        records = [verdict(pair, order, repeat, "A")
                   for pair in pairs for order in ("AB", "BA") for repeat in range(3)]
        rows = summarize(pairs, records, 3)["pairs"]
        intervals = cluster_bootstrap(rows, 30, 42)
        self.assertEqual(intervals, cluster_bootstrap(rows, 30, 42))
        self.assertEqual(intervals["PF"]["low"], -1)
        self.assertEqual(intervals["PF"]["high"], -1)
        comparison = paired_comparison(rows, rows, samples=30)
        self.assertEqual(comparison["effect"], 0)
        self.assertEqual(comparison["p_value"], 1)

    def test_quantile_and_holm(self):
        self.assertEqual(quantile([0, 10], .25), 2.5)
        adjusted = holm_adjust([.01, .04, None, .03])
        self.assertEqual(adjusted, [.03, .06, None, .06])
