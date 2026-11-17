"""The demonstration must verify the reference, not merely print its values."""
import copy
import importlib.util
import unittest
from pathlib import Path

from judgebias.storage import read_json
from helpers import document, verdict

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_example", ROOT / "scripts/check_example.py")
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


class ExampleTests(unittest.TestCase):
    def test_saved_example_and_changed_reference(self):
        actual = example.evaluate(read_json(ROOT / "examples/control/input.json"))
        expected = read_json(ROOT / "examples/control/expected.json")
        example.verify(actual, expected)
        changed = dict(expected, PC=1.0)
        with self.assertRaisesRegex(ValueError, "Reference mismatch for PC"):
            example.verify(actual, changed)

    def test_missing_and_duplicate_trials_are_rejected(self):
        document = read_json(ROOT / "examples/control/input.json")
        for records in (document["records"][:-1], document["records"] + document["records"][:1]):
            changed = copy.deepcopy(document)
            changed["records"] = records
            with self.assertRaisesRegex(ValueError, "exactly one record"):
                example.evaluate(changed)

    def test_input_size_is_not_fixed_to_the_saved_example(self):
        from judgebias.domain import load_pairs
        dataset = document()
        records = [verdict(pair, order, repeat, "A" if order == "AB" else "B")
                   for pair in load_pairs(dataset) for order in ("AB", "BA")
                   for repeat in range(3)]
        result = example.evaluate({"dataset": dataset, "records": records, "repeats": 3})
        self.assertEqual(result["pairs"], 2)
        self.assertEqual(result["questions"], 2)
        self.assertEqual((result["RS"], result["PC"], result["PF"]), (1, 1, 0))
