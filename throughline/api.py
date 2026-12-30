"""The web app's API: which repos and files there are, what is in them, Ripple, Trace and questions."""

import logging
import subprocess
from collections.abc import Callable
from threading import Lock

from fastapi import FastAPI, HTTPException

from throughline.library import Library, Repo
from throughline.question import CannotAsk, ask_gemini, pick_actions
from throughline.ripple import find_ripple
from throughline.trace import find_actions, find_trace, gather_facts

logger = logging.getLogger(__name__)

MAX_ANSWERS_KEPT = 200
LONGEST_QUESTION = 300


def create_app(library: Library) -> FastAPI:
    app = FastAPI(title="Throughline")
    one_at_a_time = Lock()  # each analysis can use 800 MB
    answers: dict[tuple, dict] = {}
    gathered: dict[tuple, dict] = {}

    def repo_of(id: str) -> Repo:
        try:
            return library.repo(id)
        except KeyError:
            raise HTTPException(404, "No repo with that name has been added.") from None

    def source_of(repo: Repo, file: str) -> str:
        if file not in repo.files():
            raise HTTPException(404, "That file is not part of this repo's source code.")
        return repo.read(file)

    @app.get("/repos")
    def repos() -> list[dict]:
        return [{"id": repo.id, "name": repo.root.name, "files": len(repo.files())} for repo in library.repos()]

    @app.get("/repos/{id}/files")
    def files(id: str) -> list[str]:
        return repo_of(id).files()

    @app.get("/repos/{id}/file")
    def file(id: str, path: str) -> dict:
        return {"path": path, "text": source_of(repo_of(id), path)}

    @app.get("/repos/{id}/ripple")
    def ripple(id: str, file: str, line: int) -> dict:
        repo = checked(id, file, line)
        return kept(
            repo,
            ("ripple", file, line),
            lambda: _with_code(repo, find_ripple(repo.root, repo.graph(), file, line), "effects"),
        )

    @app.get("/repos/{id}/actions")
    def actions(id: str) -> dict:
        repo = repo_of(id)
        return kept(repo, ("actions",), lambda: find_actions(repo.root, facts(repo)))

    @app.get("/repos/{id}/ask")
    def ask(id: str, question: str) -> dict:
        repo = repo_of(id)
        question = " ".join(question.split())
        if not question or len(question) > LONGEST_QUESTION:
            raise HTTPException(422, f"Ask a question of up to {LONGEST_QUESTION} characters.")
        key = answer_key(repo, ("ask", question.lower()))
        if known := answers.get(key):
            return known
        found = actions(id)["actions"]
        try:  # outside the lock, so waiting for the AI never holds up an analysis
            answer = {"actions": pick_actions(question, found, ask_gemini)}
        except CannotAsk as error:
            raise HTTPException(503, str(error)) from None
        with one_at_a_time:
            keep(key, answer)
        return answer

    @app.get("/repos/{id}/trace")
    def trace(id: str, file: str, line: int) -> dict:
        repo = checked(id, file, line)
        return kept(
            repo,
            ("trace", file, line),
            lambda: _with_code(repo, find_trace(repo.root, facts(repo), file, line), "steps"),
        )

    def checked(id: str, file: str, line: int) -> Repo:
        repo = repo_of(id)
        if not 1 <= line <= len(source_of(repo, file).split("\n")):
            raise HTTPException(422, f"{file} has no line {line}.")
        return repo

    def kept(repo: Repo, question: tuple, work: Callable[[], dict]) -> dict:
        """The answer to *question*, worked out once for each analysis of the repo."""
        key = answer_key(repo, question)
        with one_at_a_time:
            if key not in answers:
                try:
                    answer = work()
                except (RuntimeError, subprocess.TimeoutExpired):
                    logger.exception("The analysis failed for %s", key)
                    raise HTTPException(503, "The analysis stopped before it finished. Try another one.") from None
                keep(key, answer)
            return answers[key]

    def answer_key(repo: Repo, question: tuple) -> tuple:
        return (repo.id, repo.graph_file.stat().st_mtime_ns, *question)

    def keep(key: tuple, answer: dict) -> None:
        """Only called while holding the lock."""
        if len(answers) >= MAX_ANSWERS_KEPT:
            answers.pop(next(iter(answers)), None)
        answers[key] = answer

    def facts(repo: Repo) -> dict:
        """Only called from inside `kept`, which holds the lock."""
        key = (repo.id, repo.graph_file.stat().st_mtime_ns)
        if key not in gathered:
            for old in [k for k in gathered if k[0] == repo.id]:
                del gathered[old]
            gathered[key] = gather_facts(repo.root, repo.graph())
        return gathered[key]

    return app


def _with_code(repo: Repo, answer: dict, key: str) -> dict:
    allowed = set(repo.files())
    lines = {file: repo.read(file).split("\n") for file in {e["site"]["file"] for e in answer[key]} & allowed}

    def code(site: dict) -> str:
        there = lines.get(site["file"], [])
        return there[site["line"] - 1].strip() if site["line"] <= len(there) else ""

    return answer | {key: [effect | {"code": code(effect["site"])} for effect in answer[key]]}
