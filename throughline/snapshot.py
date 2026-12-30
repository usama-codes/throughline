"""Every answer about a few repos, worked out in advance and kept in one SQLite file.

The public demo runs on a free host that is too small for the engine, so it looks answers up here instead.
Writing one needs the engine; reading one needs nothing but this file.
"""

import json
import sqlite3
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

TABLES = """
CREATE TABLE repo (id TEXT PRIMARY KEY, graph BLOB, actions BLOB);
CREATE TABLE file (repo TEXT, path TEXT, text BLOB, PRIMARY KEY (repo, path)) WITHOUT ROWID;
CREATE TABLE body (id INTEGER PRIMARY KEY, hash TEXT UNIQUE, json BLOB);
CREATE TABLE answer (repo TEXT, kind TEXT, file TEXT, line INTEGER, body INTEGER REFERENCES body,
                     PRIMARY KEY (repo, kind, file, line)) WITHOUT ROWID;
CREATE TABLE example (repo TEXT, file TEXT, line INTEGER, question TEXT, answer BLOB);
"""


class Snapshot:
    """Both the shelf of repos and their analysis, for `create_app`."""

    def __init__(self, path: Path):
        # Only ever read, so threads can share it, and SQLite need not write next to it.
        self._db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True, check_same_thread=False)

    def repos(self) -> list["SavedRepo"]:
        return [SavedRepo(id, self._db) for (id,) in self._db.execute("SELECT id FROM repo ORDER BY rowid")]

    def repo(self, id: str) -> "SavedRepo":
        return {repo.id: repo for repo in self.repos()}[id]

    def ripple(self, repo: "SavedRepo", file: str, line: int) -> dict:
        return self._answer(repo, "ripple", file, line)

    def trace(self, repo: "SavedRepo", file: str, line: int) -> dict:
        return self._answer(repo, "trace", file, line)

    def actions(self, repo: "SavedRepo") -> dict:
        return _unpacked(self._db.execute("SELECT actions FROM repo WHERE id = ?", (repo.id,)).fetchone()[0])

    def examples(self) -> list[dict]:
        rows = self._db.execute("SELECT repo, file, line, question, answer FROM example ORDER BY rowid")
        found = []
        for repo, file, line, question, answer in rows:
            place = {key: value for key, value in (("file", file), ("line", line)) if value}
            found.append({"repo": repo, "question": question, "answer": _unpacked(answer)} | place)
        return found

    def _answer(self, repo: "SavedRepo", kind: str, file: str, line: int) -> dict:
        row = self._db.execute(
            "SELECT json FROM answer JOIN body ON body.id = body WHERE repo = ? AND kind = ? AND file = ? AND line = ?",
            (repo.id, kind, file, line),
        ).fetchone()
        return _unpacked(row[0])


@dataclass(frozen=True)
class SavedRepo:
    id: str
    db: sqlite3.Connection
    version: int = 0

    @property
    def name(self) -> str:
        return self.id

    def files(self) -> list[str]:
        return [path for (path,) in self.db.execute("SELECT path FROM file WHERE repo = ? ORDER BY path", (self.id,))]

    def read(self, file: str) -> str:
        row = self.db.execute("SELECT text FROM file WHERE repo = ? AND path = ?", (self.id, file)).fetchone()
        return zlib.decompress(row[0]).decode()

    def graph(self) -> dict:
        return _unpacked(self.db.execute("SELECT graph FROM repo WHERE id = ?", (self.id,)).fetchone()[0])


class Writer:
    """Fills a new file, or carries on with one it started."""

    def __init__(self, path: Path):
        is_new = not path.exists()
        self._db = sqlite3.connect(path)
        if is_new:
            self._db.executescript(TABLES)

    def add_repo(self, id: str, files: dict[str, str], graph: dict, actions: dict) -> None:
        self._db.execute("INSERT INTO repo VALUES (?, ?, ?)", (id, _packed(graph), _packed(actions)))
        rows = [(id, path, zlib.compress(text.encode())) for path, text in files.items()]
        self._db.executemany("INSERT INTO file VALUES (?, ?, ?)", rows)

    def add_answers(self, id: str, kind: str, answers: Iterator[tuple[str, int, dict]]) -> None:
        for file, line, answer in answers:
            body = _packed(answer)  # many lines share one answer, so each is kept once
            hash = sha256(body).hexdigest()
            self._db.execute("INSERT OR IGNORE INTO body (hash, json) VALUES (?, ?)", (hash, body))
            self._db.execute(
                "INSERT INTO answer SELECT ?, ?, ?, ?, id FROM body WHERE hash = ?", (id, kind, file, line, hash)
            )

    def add_example(self, repo: str, file: str | None, line: int | None, question: str, answer: dict) -> None:
        self._db.execute("INSERT INTO example VALUES (?, ?, ?, ?, ?)", (repo, file, line, question, _packed(answer)))

    def close(self) -> None:
        self._db.commit()
        self._db.close()


def _packed(value: dict) -> bytes:
    return zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def _unpacked(blob: bytes) -> dict:
    return json.loads(zlib.decompress(blob))
