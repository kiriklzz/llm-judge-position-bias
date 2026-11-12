import copy
import unittest

from judgebias.dataset import consolidate, first_turn
from judgebias.domain import load_pairs, original_winner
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


    def test_content_hash_detects_modified_dataset(self):
        data = document()
        data["pairs"][0]["answer_a"] = "tampered"
        with self.assertRaisesRegex(ValueError, "Content changed"):
            load_pairs(data)


