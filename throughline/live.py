"""Works answers out from the code when they are asked for. Needs the engine and about 800 MB for each question."""

from functools import lru_cache

from throughline.library import Repo
from throughline.ripple import find_ripple
from throughline.trace import find_actions, find_trace, gather_facts


class Live:
    """Not for use from several threads at once; the API asks one question at a time."""

    def __init__(self) -> None:
        self._facts: dict[str, tuple[int, dict]] = {}

    def ripple(self, repo: Repo, file: str, line: int) -> dict:
        return with_code(repo, find_ripple(repo.root, repo.graph(), file, line), "effects")

    def trace(self, repo: Repo, file: str, line: int) -> dict:
        return with_code(repo, find_trace(repo.root, self._facts_of(repo), file, line), "steps")

    def actions(self, repo: Repo) -> dict:
        return find_actions(repo.root, self._facts_of(repo))

    def _facts_of(self, repo: Repo) -> dict:
        version, facts = self._facts.get(repo.id, (None, {}))
        if version != repo.version:
            facts = gather_facts(repo.root, repo.graph())
            self._facts[repo.id] = (repo.version, facts)
        return facts


@lru_cache(maxsize=1)
def _lines(repo: Repo, version: int) -> dict[str, list[str]]:
    return {file: repo.read(file).split("\n") for file in repo.files()}


def with_code(repo: Repo, answer: dict, key: str) -> dict:
    """*answer* with the text of each line it names, but only from files the site may show."""
    lines = _lines(repo, repo.version)

    def code(site: dict) -> str:
        there = lines.get(site["file"], [])
        return there[site["line"] - 1].strip() if site["line"] <= len(there) else ""

    return answer | {key: [effect | {"code": code(effect["site"])} for effect in answer[key]]}
