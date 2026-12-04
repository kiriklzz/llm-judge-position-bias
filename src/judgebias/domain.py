"""Validated records shared by preparation, execution and analysis."""

from dataclasses import asdict, dataclass

from .storage import fingerprint

CHOICES = {"A", "B", "TIE"}
WINNERS = {"a", "b", "tie"}


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def positive_integer(value, field):
    if type(value) is not int or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


@dataclass(frozen=True)
class Pair:
    pair_id: str
    question_id: int
    question: str
    answer_a: str
    answer_b: str
    model_a: str
    model_b: str
    human_votes: dict
    human_winner: str | None
    human_agreement: float

    def __post_init__(self):
        for name in ("pair_id", "question", "answer_a", "answer_b", "model_a", "model_b"):
            required_text(getattr(self, name), name)
        if type(self.question_id) is not int:
            raise ValueError("question_id must be an integer")
        if self.human_winner not in WINNERS | {None}:
            raise ValueError("Invalid human winner")
        if set(self.human_votes) != WINNERS:
            raise ValueError("Expected human vote counts for a, b, tie")
        if any(type(n) is not int or n < 0 for n in self.human_votes.values()):
            raise ValueError("Human votes must be nonnegative integers")
        total = sum(self.human_votes.values())
        if not total:
            raise ValueError("At least one human vote is required")
        best = max(self.human_votes.values())
        leaders = [key for key, n in self.human_votes.items() if n == best]
        expected = leaders[0] if len(leaders) == 1 else None
        if self.human_winner != expected:
            raise ValueError("Human winner disagrees with vote counts")
        if abs(self.human_agreement - best / total) > 1e-10:
            raise ValueError("Human agreement disagrees with vote counts")

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Trial:
    pair_id: str
    order: str
    repeat: int

    def __post_init__(self):
        if self.order not in {"AB", "BA"}:
            raise ValueError("Order must be AB or BA")
        if type(self.repeat) is not int or self.repeat < 0:
            raise ValueError("Repeat must be a nonnegative integer")

    @property
    def trial_id(self):
        return fingerprint(asdict(self))[:24]


def original_winner(choice, order):
    if choice not in CHOICES or order not in {"AB", "BA"}:
        raise ValueError("Unknown choice or order")
    if choice == "TIE":
        return "tie"
    # A/B - места в показанном запросе; a/b - неизменные исходные ответы.
    # В порядке BA выбор A соответствует исходному ответу b.
    if order == "AB":
        return "a" if choice == "A" else "b"
    return "b" if choice == "A" else "a"


def load_pairs(document):
    if document.get("schema_version") != 1:
        raise ValueError("Unsupported dataset schema")
    pairs = [Pair(**row) for row in document["pairs"]]
    if not pairs or len({p.pair_id for p in pairs}) != len(pairs):
        raise ValueError("Dataset is empty or contains duplicate pair IDs")
    for pair in pairs:
        # Идентификатор зависит от текста: правку пары нельзя скрыть под старым ID.
        expected = fingerprint([pair.question_id, pair.question, pair.answer_a, pair.answer_b])[:24]
        if pair.pair_id != expected:
            raise ValueError(f"Content changed for pair {pair.pair_id}")
    return pairs
