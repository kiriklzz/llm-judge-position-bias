"""Fetch the human split at an immutable revision; consolidate human annotations."""

import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from .domain import Pair, positive_integer, required_text
from .storage import atomic_json, file_hash, fingerprint

REPOSITORY = "lmsys/mt_bench_human_judgments"
HUMAN_FILE = "data/human-00000-of-00001-25f4910818759289.parquet"
REVISION = "f7d2896d2cc5d80f8b55c2bbc722613555233c25"
SOURCE_SHA256 = "4877bc46a40929f4082c3c79593700fb897b1d6c7f4c473032694a01322f5769"


def download(url, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    request = Request(url, headers={"User-Agent": "judgebias-research/0.1"})
    with urlopen(request, timeout=120) as response, temporary.open("wb") as output:
        while block := response.read(1024 * 1024):
            output.write(block)
    temporary.replace(path)


def fetch(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "source.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        path = directory / "human.parquet"
        if not path.exists() or file_hash(path) != manifest["sha256"]:
            raise ValueError("Cached dataset checksum mismatch; use a fresh directory")
        return path, manifest
    revision = REVISION
    url = f"https://huggingface.co/datasets/{REPOSITORY}/resolve/{quote(revision)}/{HUMAN_FILE}"
    path = directory / "human.parquet"
    download(url, path)
    # Фиксированная версия и SHA-256 защищают от незаметной замены исходных данных.
    if file_hash(path) != SOURCE_SHA256:
        raise ValueError("Downloaded source checksum differs from the pinned human split")
    manifest = {
        "repository": REPOSITORY,
        "revision": revision,
        "split": "human",
        "url": url,
        "sha256": file_hash(path),
        "license": "CC-BY-4.0",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_json(manifest_path, manifest)
    return path, manifest


def first_turn(conversation):
    if not isinstance(conversation, list) or len(conversation) < 2:
        raise ValueError("Conversation must contain a first user/assistant turn")
    user, assistant = conversation[:2]
    if user.get("role") != "user" or assistant.get("role") != "assistant":
        raise ValueError("Unexpected conversation roles")
    answer = assistant.get("content")
    if not isinstance(answer, str):
        raise ValueError("Answer must be a string")
    return required_text(user.get("content"), "question"), answer


def consolidate(rows):
    """Merge votes for the same first-turn pair without sampling new answers."""
    groups = {}
    annotations = {}
    audit = Counter()
    for row in rows:
        audit["source_rows"] += 1
        if row.get("turn") != 1:
            audit["excluded_other_turns"] += 1
            continue
        question_a, answer_a = first_turn(row["conversation_a"])
        question_b, answer_b = first_turn(row["conversation_b"])
        if question_a != question_b:
            raise ValueError("Candidate answers refer to different questions")
        if not answer_a.strip() or not answer_b.strip():
            audit["excluded_empty_answer_rows"] += 1
            continue
        question_id = row["question_id"]
        if type(question_id) is not int:
            raise ValueError("Invalid source question_id")
        model_a = required_text(row["model_a"], "model_a")
        model_b = required_text(row["model_b"], "model_b")
        judge = required_text(row["judge"], "judge")
        winner = {"model_a": "a", "model_b": "b", "tie": "tie"}.get(row["winner"])
        if winner is None:
            raise ValueError(f"Unsupported human verdict: {row['winner']}")
        # Canonical orientation prevents a reversed source row becoming a new pair.
        if (answer_b, model_b) < (answer_a, model_a):
            answer_a, answer_b = answer_b, answer_a
            model_a, model_b = model_b, model_a
            winner = {"a": "b", "b": "a", "tie": "tie"}[winner]
        pair_id = fingerprint([question_id, question_a, answer_a, answer_b])[:24]
        # Один голос одного аннотатора учитываем один раз даже при дубле строки.
        annotation_id = (pair_id, judge)
        if annotation_id in annotations:
            if annotations[annotation_id] != winner:
                raise ValueError(f"Conflicting duplicate annotation: {annotation_id}")
            audit["duplicate_annotations"] += 1
            continue
        annotations[annotation_id] = winner
        if pair_id not in groups:
            groups[pair_id] = {
                "pair_id": pair_id,
                "question_id": question_id,
                "question": question_a,
                "answer_a": answer_a,
                "answer_b": answer_b,
                "model_a": model_a,
                "model_b": model_b,
                "human_votes": {"a": 0, "b": 0, "tie": 0},
            }
        groups[pair_id]["human_votes"][winner] += 1
    pairs = []
    for group in groups.values():
        counts = group["human_votes"]
        best = max(counts.values())
        leaders = [key for key, count in counts.items() if count == best]
        # Итоговая метка - единственный лидер по голосам, не обязательно большинство.
        # Равенство максимумов даёт None; это не метка tie, а неопределённость.
        group["human_winner"] = leaders[0] if len(leaders) == 1 else None
        group["human_agreement"] = best / sum(counts.values())
        pairs.append(Pair(**group))
    audit["unique_pairs"] = len(pairs)
    audit["ambiguous_human_pairs"] = sum(p.human_winner is None for p in pairs)
    audit["human_tie_pairs"] = sum(p.human_winner == "tie" for p in pairs)
    return sorted(pairs, key=lambda p: p.pair_id), dict(audit)


def prepare(raw_directory, output, count=100, seed=42):
    import pyarrow.parquet as parquet

    positive_integer(count, "count")
    if Path(output).exists():
        raise ValueError("Selection already exists; choose another output to preserve provenance")
    path, manifest = fetch(raw_directory)
    pairs, audit = consolidate(parquet.read_table(path).to_pylist())
    if count > len(pairs):
        raise ValueError(f"Requested {count} pairs, only {len(pairs)} unique pairs available")
    # Локальный генератор и seed позволяют повторить отбор без влияния на другой код.
    selected = random.Random(seed).sample(pairs, count)
    selected.sort(key=lambda p: p.pair_id)
    document = {
        "schema_version": 1,
        "source": manifest,
        "selection": {"seed": seed, "count": count, "turn": 1, "audit": audit},
        "pairs": [pair.to_dict() for pair in selected],
    }
    atomic_json(output, document)
    return document
