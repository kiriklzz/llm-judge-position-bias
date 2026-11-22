"""Every judge belongs to the same multiplicity family, including Llama."""

import importlib.util
import itertools
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    spec = importlib.util.spec_from_file_location("all_comparison", SCRIPTS / "compare_all_models.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


class AllModelComparisonTests(unittest.TestCase):
    def test_equal_treatment_and_shared_holm_family_sizes(self):
        # These rows are fixtures for checking comparison design, not measurements.
        fixture = {(n, t): {"pairs": []} for n in module.NAMES for t in module.TEMPERATURES}
        with patch.object(module, "paired_comparison", side_effect=lambda *args: {"p_value": .01}):
            families = module.comparisons(fixture)
        self.assertEqual(len(families), 6)
        pairs = set(itertools.combinations(module.NAMES, 2))
        for family, rows in families.items():
            if family.startswith("models_"):
                self.assertEqual(len(rows), 24)
                self.assertEqual({(r["left_model"], r["right_model"]) for r in rows}, pairs)
                expected_p = .24
            else:
                self.assertEqual(len(rows), 16)
                self.assertEqual({r["model"] for r in rows}, set(module.NAMES))
                expected_p = .16
                for row in rows:
                    self.assertEqual(row["precision_changed"],
                                     row["model"] == "qwen" and row["right_temperature"] == 1)
            self.assertTrue(all(abs(r["p_holm"] - expected_p) < 1e-12 for r in rows))

    def test_missing_condition_is_not_silently_dropped(self):
        with self.assertRaisesRegex(ValueError, "All four models"):
            module.comparisons({})
