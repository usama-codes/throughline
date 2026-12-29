"""Find the database tables each function reads and writes.

TypeScript's type checker does the reading, in db_steps.js. Convex ids carry
their table in their type. Mongoose documents often lose their type, so those
are followed back to the model they came from.
"""

import re
from pathlib import Path

from throughline.graph import owner
from throughline.typescript import run_script

MAYBE_DATABASE = re.compile(
    rb"\bdb\b|\.(save|create|find\w*|aggregate|count\w*|distinct|exists|\w+(One|Many)|bulkWrite)\s*[(<]"
)


def find_db_steps(repo: Path, graph: dict) -> dict:
    """The database steps in a dumped graph's files, and the calls whose table is not clear."""
    nodes = graph["nodes"]
    files = sorted({n["file"] for n in nodes.values() if re.search(r"(?<!\.d)\.[cm]?[jt]sx?$", n["file"])})
    files = [f for f in files if MAYBE_DATABASE.search((repo / f).read_bytes())]
    if not files:
        return {"links": [], "gaps": []}
    calls = run_script("db_steps.js", repo, files)

    links = [
        {
            "src": owner(nodes, call["file"], call["line"]),
            "dst": f"table:{table}",
            "kind": "db",
            "confidence": "proven" if call["sure"] else "likely",
            "op": call["op"],
            "access": call["access"],
            "site": {"file": call["file"], "line": call["line"]},
            "via": [],
            "reason": f"{call['op']} on {table}: {call['reason']}",
        }
        for call in calls["found"]
        for table in call["tables"]
    ]
    gaps = [
        {
            "src": owner(nodes, call["file"], call["line"]),
            "site": {"file": call["file"], "line": call["line"]},
            "reason": call["reason"],
        }
        for call in calls["unresolved"]
    ]
    return {"links": links, "gaps": gaps}
