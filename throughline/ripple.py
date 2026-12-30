"""Find what a change to one line could affect.

ripple.js follows what is on the line: a variable to its uses, a returned value
to the callers, a field to the code that reads it. The Next.js links let it
carry on from a route handler to the page that calls it.
"""

from pathlib import Path

from throughline.nextjs_links import link_fetches
from throughline.typescript import run_script


def find_ripple(repo: Path, graph: dict, file: str, line: int) -> dict:
    """What is on *line* of *file*, and each place a change to it could reach, nearest first."""
    repo = repo.resolve()
    target = (repo / file).resolve()
    if not target.is_relative_to(repo) or not target.is_file():
        raise ValueError(f"{file} is not a file in this repo")
    return run_script(
        "ripple.js", repo, find_links(repo, graph) | {"file": target.relative_to(repo).as_posix(), "line": line}
    )


def find_links(repo: Path, graph: dict) -> dict:
    """The network links ripple.js needs, the same for every line."""
    return {
        "links": [
            {
                "handler": {"file": graph["nodes"][x["dst"]]["file"], "name": x["method"]},
                "site": x["site"] | {"column": x["column"]},
                "confidence": x["confidence"],
                "reason": x["reason"],
            }
            for x in link_fetches(repo, graph)["links"]
        ]
    }
