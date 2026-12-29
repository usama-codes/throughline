"""The web app's API: which repos and files there are, what is in them, and Ripple."""

import logging
import subprocess
from threading import Lock

from fastapi import FastAPI, HTTPException

from throughline.library import Library, Repo
from throughline.ripple import find_ripple

logger = logging.getLogger(__name__)

MAX_ANSWERS_KEPT = 200


def create_app(library: Library) -> FastAPI:
    app = FastAPI(title="Throughline")
    one_at_a_time = Lock()  # each Ripple can use 800 MB
    answers: dict[tuple, dict] = {}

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
        repo = repo_of(id)
        if not 1 <= line <= len(source_of(repo, file).split("\n")):
            raise HTTPException(422, f"{file} has no line {line}.")
        question = (id, repo.graph_file.stat().st_mtime_ns, file, line)
        with one_at_a_time:
            if question not in answers:
                try:
                    answer = find_ripple(repo.root, repo.graph(), file, line)
                except (RuntimeError, subprocess.TimeoutExpired):
                    logger.exception("Ripple failed for %s:%s", file, line)
                    raise HTTPException(503, "The analysis stopped before it finished. Try another line.") from None
                if len(answers) >= MAX_ANSWERS_KEPT:
                    answers.pop(next(iter(answers)))
                answers[question] = _with_code(repo, answer)
            return answers[question]

    return app


def _with_code(repo: Repo, answer: dict) -> dict:
    allowed = set(repo.files())
    lines = {file: repo.read(file).split("\n") for file in {e["site"]["file"] for e in answer["effects"]} & allowed}

    def code(site: dict) -> str:
        there = lines.get(site["file"], [])
        return there[site["line"] - 1].strip() if site["line"] <= len(there) else ""

    return answer | {"effects": [effect | {"code": code(effect["site"])} for effect in answer["effects"]]}
