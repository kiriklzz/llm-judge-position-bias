"""Stable fingerprints, atomic files and an append-only experiment journal."""

import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path


def canonical(value):
    # Одинаковые данные дают одинаковый JSON независимо от порядка ключей.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    # Подменяем целевой файл после полной записи: читатель не увидит половину JSON.
    temporary.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_journal(path):
    path = Path(path)
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
            # Повреждённую строку не пропускаем: это изменило бы результаты молча.
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Corrupt journal {path}:{number}; preserve it and repair explicitly"
                ) from error
            if not isinstance(record, dict):
                raise ValueError(f"Journal record {number} is not an object")
            records.append(record)
    return records


def append_record(path, record):
    with Path(path).open("a", encoding="utf-8") as stream:
        # Каждая попытка - отдельная строка. fsync запрашивает её запись на диск.
        stream.write(canonical(record) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def run_lock(directory):
    """OS lock is released even after a crash; no stale sentinel to delete."""
    import fcntl

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another process is writing to this run") from error
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
