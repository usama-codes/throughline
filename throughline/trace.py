"""Follow what runs, in order, from one function to the network and the database.

trace.js reads the code with TypeScript. The Next.js links and database steps
found elsewhere are handed to it, so Trace and the scored results agree.
"""

from pathlib import Path

from throughline.db_steps import find_db_steps
from throughline.nextjs_links import link_fetches
from throughline.typescript import run_script


def gather_facts(repo: Path, graph: dict) -> dict:
    """The network links and database steps of a repo. Slow, so worth keeping between questions."""
    nodes = graph["nodes"]
    fetches, database = link_fetches(repo, graph), find_db_steps(repo, graph)
    return {
        "links": [
            {
                "site": link["site"] | {"column": link["column"]},
                "handler": {"file": nodes[link["dst"]]["file"], "name": link["method"]},
                "request": f"{link['method']} {link['path']}",
                "confidence": link["confidence"],
                "reason": link["reason"],
            }
            for link in fetches["links"]
        ],
        "database": [
            {key: step[key] for key in ("site", "op", "access", "confidence", "reason")}
            | {"table": step["dst"].removeprefix("table:")}
            for step in database["links"]
        ],
        "gaps": [{"site": gap["site"], "reason": gap["reason"]} for gap in fetches["gaps"] + database["gaps"]],
    }


def find_trace(repo: Path, facts: dict, file: str, line: int) -> dict:
    """The ordered steps that running the function at *line* of *file* leads to."""
    return run_script("trace.js", repo, facts | {"file": file, "line": line})


def find_actions(repo: Path, facts: dict) -> dict:
    """What can set off a trace: what people do on screen, pages opening, and server code nothing on screen reaches."""
    places = [fact["site"]["file"] for fact in facts["links"] + facts["database"] + facts["gaps"]]
    return run_script("trace.js", repo, facts | {"file": places[0]}) if places else {"actions": []}
