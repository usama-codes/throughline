"""The repos Throughline has analysed. Repos stay where they are; only the analysis is saved in our own folder."""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"}


@dataclass(frozen=True)
class Repo:
    id: str
    root: Path
    graph_file: Path

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def version(self) -> int:
        """Changes when the repo is analysed again."""
        return self.graph_file.stat().st_mtime_ns

    def files(self) -> list[str]:
        """Source files git tracks, so secrets such as .env.local are never listed or served."""
        tracked = _git(self.root, "ls-files", "-z").split("\0")
        return sorted(file for file in tracked if Path(file).suffix in SOURCE_SUFFIXES and self._is_inside(file))

    def read(self, file: str) -> str:
        return (self.root / file).read_text(encoding="utf-8", errors="replace")

    def graph(self) -> dict:
        return json.loads(self.graph_file.read_text())

    def _is_inside(self, file: str) -> bool:
        target = (self.root / file).resolve()
        return target.is_relative_to(self.root) and target.is_file()


class Library:
    def __init__(self, home: Path):
        self.home = home

    @classmethod
    def default(cls) -> "Library":
        return cls(Path(os.getenv("THROUGHLINE_HOME") or Path.home() / ".throughline"))

    def repos(self) -> list[Repo]:
        return [Repo(id, Path(root), self.home / f"{id}.json") for id, root in self._index().items()]

    def repo(self, id: str) -> Repo:
        """Raises KeyError when no such repo was added."""
        return {repo.id: repo for repo in self.repos()}[id]

    def add(self, root: Path, graph: dict) -> Repo:
        root = root.resolve()
        check_is_repo(root)
        index = self._index()
        id = next((known for known, path in index.items() if path == str(root)), "") or _free_id(root.name, index)
        self.home.mkdir(parents=True, exist_ok=True)
        repo = Repo(id, root, self.home / f"{id}.json")
        repo.graph_file.write_text(json.dumps(graph))
        self._index_file().write_text(json.dumps(index | {id: str(root)}, indent=2))
        return repo

    def _index(self) -> dict[str, str]:
        file = self._index_file()
        return json.loads(file.read_text()) if file.exists() else {}

    def _index_file(self) -> Path:
        return self.home / "repos.json"


def check_is_repo(root: Path) -> None:
    if not (root / ".git").exists():
        raise ValueError(f"{root} is not the top folder of a git repo")


def _free_id(name: str, taken: dict[str, str]) -> str:
    # "repos" would share its file name with the index.
    used = {*taken, "repos"}
    id, n = name, 2
    while id in used:
        id, n = f"{name}-{n}", n + 1
    return id


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", root, *args], check=True, capture_output=True, text=True
    ).stdout
