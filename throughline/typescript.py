"""Run one of our scripts with the engine's own copy of TypeScript."""

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any

from infra.tool_registry.paths import get_servers_dir, preferred_node_path

TIMEOUT_SECONDS = 300
MEMORY_MB = 1500


def run_script(name: str, repo: Path, question: Any) -> dict:
    """Send *question* to a script in this folder and return its answer. Nothing in *repo* is run."""
    done = subprocess.run(
        _command(name, repo),
        input=json.dumps(question),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT_SECONDS,
    )
    if done.returncode:
        raise RuntimeError(f"{name} failed: {done.stderr[-2000:]}")
    return json.loads(done.stdout)


def run_script_on_lines(name: str, repo: Path, question: dict, lines: list[tuple[str, int]]) -> Iterator[dict | None]:
    """An answer for each (file, line), as they come. None: outside the project of the first file, so ask it alone."""
    with TemporaryFile("w+", encoding="utf-8") as asked, TemporaryFile("w+", encoding="utf-8") as errors:
        json.dump(question | {"file": lines[0][0], "lines": lines}, asked)
        asked.seek(0)
        with subprocess.Popen(
            _command(name, repo), stdin=asked, stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8"
        ) as running:
            assert running.stdout is not None
            for answer in running.stdout:
                yield json.loads(answer)
        if running.returncode:
            errors.seek(0)
            raise RuntimeError(f"{name} failed: {errors.read()[-2000:]}")


def _command(name: str, repo: Path) -> list[str | Path]:
    servers = get_servers_dir()
    node = preferred_node_path(servers)
    typescript = servers / "node_modules/typescript"
    if node is None or not typescript.is_dir():
        raise RuntimeError("Node.js and the engine's TypeScript are needed; run codeboarding-setup")
    return [node, f"--max-old-space-size={MEMORY_MB}", Path(__file__).with_name(name), typescript, repo]
