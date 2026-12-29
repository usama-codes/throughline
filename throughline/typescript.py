"""Run one of our scripts with the engine's own copy of TypeScript."""

import json
import subprocess
from pathlib import Path
from typing import Any

from infra.tool_registry.paths import get_servers_dir, preferred_node_path

TIMEOUT_SECONDS = 300
MEMORY_MB = 1500


def run_script(name: str, repo: Path, question: Any) -> dict:
    """Send *question* to a script in this folder and return its answer. Nothing in *repo* is run."""
    servers = get_servers_dir()
    node = preferred_node_path(servers)
    typescript = servers / "node_modules/typescript"
    if node is None or not typescript.is_dir():
        raise RuntimeError("Node.js and the engine's TypeScript are needed; run codeboarding-setup")
    script = Path(__file__).with_name(name)
    done = subprocess.run(
        [node, f"--max-old-space-size={MEMORY_MB}", str(script), str(typescript), str(repo)],
        input=json.dumps(question),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT_SECONDS,
    )
    if done.returncode:
        raise RuntimeError(f"{name} failed: {done.stderr[-2000:]}")
    return json.loads(done.stdout)
