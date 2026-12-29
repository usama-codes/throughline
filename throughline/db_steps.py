"""Find the database tables each function reads and writes.

TypeScript's type checker does the reading, in db_steps.js. Convex ids carry
their table in their type. Mongoose documents often lose their type, so those
are followed back to the model they came from.
"""

import json
import re
import subprocess
from pathlib import Path

from infra.tool_registry.paths import get_servers_dir, preferred_node_path
from throughline.graph import owner

SCRIPT = Path(__file__).with_name("db_steps.js")
MAYBE_DATABASE = re.compile(
    rb"\bdb\b|\.(save|create|find\w*|aggregate|count\w*|distinct|exists|\w+(One|Many)|bulkWrite)\s*[(<]"
)
TIMEOUT_SECONDS = 300
MEMORY_MB = 1500


def find_db_steps(repo: Path, graph: dict) -> dict:
    """The database steps in a dumped graph's files, and the calls whose table is not clear."""
    nodes = graph["nodes"]
    files = sorted({n["file"] for n in nodes.values() if re.search(r"(?<!\.d)\.[cm]?[jt]sx?$", n["file"])})
    files = [f for f in files if MAYBE_DATABASE.search((repo / f).read_bytes())]
    if not files:
        return {"links": [], "gaps": []}
    calls = _read_calls(repo, files)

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


def _read_calls(repo: Path, files: list[str]) -> dict:
    servers = get_servers_dir()
    node = preferred_node_path(servers)
    typescript = servers / "node_modules/typescript"
    if node is None or not typescript.is_dir():
        raise RuntimeError("Node.js and the engine's TypeScript are needed; run codeboarding-setup")
    done = subprocess.run(
        [node, f"--max-old-space-size={MEMORY_MB}", str(SCRIPT), str(typescript), str(repo)],
        input=json.dumps(files),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT_SECONDS,
    )
    if done.returncode:
        raise RuntimeError(f"reading database calls failed: {done.stderr[-2000:]}")
    return json.loads(done.stdout)
