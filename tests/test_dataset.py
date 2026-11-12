import copy
import unittest

from judgebias.dataset import consolidate, first_turn
from judgebias.domain import load_pairs, original_winner
from judgebias.protocol import messages, parse_verdict, trial_plan
from helpers import document, source_row


class DatasetTests(unittest.TestCase):
    def test_reversed_source_pair_is_one_pair_and_vote_is_remapped(self):
        first = source_row()
        second = copy.deepcopy(first)
        second["judge"] = "human-2"
        second["model_a"], second["model_b"] = first["model_b"], first["model_a"]
        second["conversation_a"], second["conversation_b"] = first["conversation_b"], first["conversation_a"]
        second["winner"] = "model_b"
        pairs, audit = consolidate([first, second])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0].human_votes, {"a": 2, "b": 0, "tie": 0})
        self.assertEqual(audit["unique_pairs"], 1)

    def test_duplicate_judge_does_not_inflate_human_votes(self):
        pairs, audit = consolidate([source_row(), source_row()])
        self.assertEqual(sum(pairs[0].human_votes.values()), 1)
        self.assertEqual(audit["duplicate_annotations"], 1)

    def test_conflicting_duplicate_judge_fails(self):
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            consolidate([source_row(), source_row(winner="model_b")])

    def test_tied_vote_tally_is_different_from_human_tie(self):
        pairs, _ = consolidate([source_row(), source_row(judge="human-2", winner="model_b")])
        self.assertIsNone(pairs[0].human_winner)
        self.assertEqual(pairs[0].human_agreement, .5)
        ties, _ = consolidate([source_row(winner="tie")])
        self.assertEqual(ties[0].human_winner, "tie")

    def test_other_turns_are_excluded(self):
        second_turn = source_row()
        second_turn["turn"] = 2
        pairs, audit = consolidate([source_row(), second_turn])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(audit["excluded_other_turns"], 1)

    def test_empty_source_answer_is_excluded_with_audit(self):
        empty = source_row(question_id=82)
        empty["conversation_a"][1]["content"] = ""
        pairs, audit = consolidate([source_row(), empty])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(audit["excluded_empty_answer_rows"], 1)

    def test_prompt_is_blind_and_only_answer_order_changes(self):
        import json

        pair = load_pairs(document())[0]
        original, swapped = messages(pair, "AB"), messages(pair, "BA")
        self.assertEqual(original[0], swapped[0])
        a, b = json.loads(original[1]["content"]), json.loads(swapped[1]["content"])
        self.assertEqual(a["question"], b["question"])
        self.assertEqual(a["answer_A"], b["answer_B"])
        self.assertEqual(a["answer_B"], b["answer_A"])
        self.assertEqual(set(a), {"question", "answer_A", "answer_B"})

    def test_content_hash_detects_modified_dataset(self):
        data = document()
        data["pairs"][0]["answer_a"] = "tampered"
        with self.assertRaisesRegex(ValueError, "Content changed"):
            load_pairs(data)

    def test_strict_parser_does_not_salvage_ambiguous_answers(self):
        self.assertEqual(parse_verdict('{"winner":"TIE"}'), "TIE")
        for text in ('A', '```json\n{"winner":"A"}\n```', '{"winner":"a"}',
                     '{"winner":["A"]}', '{"winner":"A","other":1}', 'null'):
            self.assertIsNone(parse_verdict(text))

    def test_plan_is_balanced_and_reproducible(self):
        pairs = load_pairs(document())
        plan = trial_plan(pairs, 3, 42)
        self.assertEqual(plan, trial_plan(pairs, 3, 42))
        self.assertEqual(len({trial.trial_id for trial in plan}), 12)
        self.assertEqual(original_winner("A", "BA"), "b")
        self.assertEqual(original_winner("B", "BA"), "a")
        self.assertEqual(original_winner("TIE", "BA"), "tie")
