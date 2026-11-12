from judgebias.dataset import consolidate


def source_row(question_id=81, judge="human-1", winner="model_a"):
    # Synthetic fixtures are only for tests, never research observations.
    return {
        "question_id": question_id, "turn": 1, "judge": judge,
        "model_a": "candidate-one", "model_b": "candidate-two", "winner": winner,
        "conversation_a": [{"role": "user", "content": f"Question {question_id}"},
                           {"role": "assistant", "content": "Answer alpha"}],
        "conversation_b": [{"role": "user", "content": f"Question {question_id}"},
                           {"role": "assistant", "content": "Answer beta"}],
    }


def document():
    pairs, _ = consolidate([source_row(), source_row(question_id=82)])
    return {"schema_version": 1, "source": {"fixture": True},
            "pairs": [pair.to_dict() for pair in pairs]}


def verdict(pair, order, repeat, choice):
    return {"pair_id": pair.pair_id, "order": order, "repeat": repeat,
            "status": "ok", "choice": choice}
