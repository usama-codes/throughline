"""The web app's API: which repos and files there are, what is in them, Ripple, Trace and questions."""

import hmac
import logging
import subprocess
from collections.abc import Callable, Sequence
from threading import Lock
from typing import Any, Protocol

from fastapi import FastAPI, HTTPException, Request, Response

from throughline.ai import CannotAsk, ask_gemini
from throughline.answer import answer, explain, gather_code, gather_files
from throughline.question import find_start, think

logger = logging.getLogger(__name__)

MAX_ANSWERS_KEPT = 200
LONGEST_QUESTION = 300


class Code(Protocol):
    """One repo's source code and call graph."""

    id: str
    name: str
    version: int

    def files(self) -> list[str]: ...
    def read(self, file: str) -> str: ...
    def graph(self) -> dict: ...


class Shelf(Protocol):
    """The repos on offer."""

    def repos(self) -> Sequence[Any]: ...
    def repo(self, id: str) -> Any: ...


class Analysis(Protocol):
    """Where answers come from: worked out now (`Live`), or saved earlier (`Snapshot`)."""

    def ripple(self, repo: Any, file: str, line: int) -> dict: ...
    def trace(self, repo: Any, file: str, line: int) -> dict: ...
    def actions(self, repo: Any) -> dict: ...


def create_app(shelf: Shelf, analysis: Analysis, examples: list[dict] | None = None, secret: str = "") -> FastAPI:
    """With *secret*, only callers that send it are answered. *examples* are questions with their saved answers."""
    app = FastAPI(title="Throughline")
    one_at_a_time = Lock()  # each analysis can use 800 MB
    answers: dict[tuple, dict] = {}
    prepared = {(e["repo"], e.get("file"), e.get("line"), e["question"].lower()): e["answer"] for e in examples or []}

    if secret:

        @app.middleware("http")
        async def only_our_site(request: Request, answer: Callable) -> Response:
            if not hmac.compare_digest(request.headers.get("x-throughline-secret", "").encode(), secret.encode()):
                return Response(status_code=403)
            return await answer(request)

    def repo_of(id: str) -> Code:
        try:
            return shelf.repo(id)
        except KeyError:
            raise HTTPException(404, "No repo with that name has been added.") from None

    def source_of(repo: Code, file: str) -> str:
        if file not in repo.files():
            raise HTTPException(404, "That file is not part of this repo's source code.")
        return repo.read(file)

    def lines_of(repo: Code) -> dict[str, list[str]]:
        return {path: repo.read(path).split("\n") for path in repo.files()}

    @app.get("/repos")
    def repos() -> list[dict]:
        return [{"id": repo.id, "name": repo.name, "files": len(repo.files())} for repo in shelf.repos()]

    @app.get("/repos/{id}/examples")
    def examples_of(id: str) -> list[dict]:
        """Questions worth trying first. Their answers are saved, so they work even when the AI is busy."""
        wanted = ("question", "file", "line")
        return [{k: e[k] for k in wanted if k in e} for e in examples or [] if e["repo"] == repo_of(id).id]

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
            lambda: analysis.ripple(repo, file, line),
        )

    @app.get("/repos/{id}/actions")
    def actions(id: str) -> dict:
        repo = repo_of(id)
        return kept(repo, ("actions",), lambda: analysis.actions(repo))

    @app.get("/repos/{id}/ask")
    def ask(id: str, question: str) -> dict:
        """The actions a question is about. When it is about something else, an answer from the code instead."""
        repo = repo_of(id)

        def work(question: str) -> dict:
            lines = lines_of(repo)
            start = find_start(question, actions(id)["actions"], lines, ask_gemini, think)
            if not start.files:
                return {"actions": start.actions, "answer": None}
            code = gather_files(lines, start.files)
            return {"actions": [], "answer": answer(question, None, None, code, lines, explain)}

        return asked(repo, None, None, question, work)

    @app.get("/repos/{id}/answer")
    def answer_about(id: str, file: str, question: str, line: int | None = None) -> dict:
        """The answer to a question about a file, or about one line and the function it is in."""
        repo = repo_of(id) if line is None else checked(id, file, line)
        source_of(repo, file)

        def work(question: str) -> dict:
            steps = trace(id, file, line)["steps"] if line else []
            effects = ripple(id, file, line)["effects"] if line else []
            lines = lines_of(repo)
            code = gather_code(lines, repo.graph(), file, line, steps, effects)
            return answer(question, file, line, code, lines, explain)

        return asked(repo, file, line, question, work)

    def asked(repo: Code, file: str | None, line: int | None, question: str, work: Callable[[str], dict]) -> dict:
        """The AI's answer, paid for once. It works outside the lock, so waiting for the AI never holds up an analysis."""
        question = " ".join(question.split())
        if not question or len(question) > LONGEST_QUESTION:
            raise HTTPException(422, f"Ask a question of up to {LONGEST_QUESTION} characters.")
        if ready := prepared.get((repo.id, file, line, question.lower())):
            return ready
        key = answer_key(repo, ("asked", file, line, question.lower()))
        if known := answers.get(key):
            return known
        try:
            result = work(question)
        except CannotAsk as error:
            raise HTTPException(503, str(error)) from None
        with one_at_a_time:
            keep(key, result)
        return result

    @app.get("/repos/{id}/trace")
    def trace(id: str, file: str, line: int) -> dict:
        repo = checked(id, file, line)
        return kept(
            repo,
            ("trace", file, line),
            lambda: analysis.trace(repo, file, line),
        )

    def checked(id: str, file: str, line: int) -> Code:
        repo = repo_of(id)
        if not 1 <= line <= len(source_of(repo, file).split("\n")):
            raise HTTPException(422, f"{file} has no line {line}.")
        return repo

    def kept(repo: Code, question: tuple, work: Callable[[], dict]) -> dict:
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

    def answer_key(repo: Code, question: tuple) -> tuple:
        return (repo.id, repo.version, *question)

    def keep(key: tuple, answer: dict) -> None:
        """Only called while holding the lock."""
        if len(answers) >= MAX_ANSWERS_KEPT:
            answers.pop(next(iter(answers)), None)
        answers[key] = answer

    return app
