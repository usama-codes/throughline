"""Run CodeBoarding's static engine on a repo, without AI, and return its raw graph."""

import tempfile
import time
from pathlib import Path

from infra.install import enable_on_demand_install, ensure_tools
from static_analyzer import get_static_analysis


def analyse(repo: Path) -> dict:
    """Functions, calls between them, and how long it took."""
    repo = repo.resolve()
    ensure_tools(auto_install_npm=True, languages=())
    enable_on_demand_install(auto_install_npm=True)

    def rel(path: str) -> str:
        p = Path(path)
        return str(p.relative_to(repo)) if p.is_relative_to(repo) else path

    started = time.monotonic()
    with tempfile.TemporaryDirectory() as cache:
        results = get_static_analysis(repo, Path(cache), skip_cache=True, source_file_hashes={})
    seconds = round(time.monotonic() - started, 1)

    nodes, edges, refs = {}, [], []
    for graph in results.available_cfgs().values():
        for name, n in graph.nodes.items():
            nodes[name] = {"file": rel(n.file_path), "start": n.line_start, "end": n.line_end, "type": n.type.name}
        for e in graph.edges:
            sites = [s | {"file": rel(s["file"])} if s.get("file") else s for s in e.call_sites]
            edges.append({"src": e.get_source(), "dst": e.get_destination(), "sites": sites})
        refs += [{"src": r.src, "dst": r.dst, "kind": str(r.kind)} for r in graph.reference_edges]
    stats = {
        "seconds": seconds,
        "peak_mb": _peak_memory_mb(),
        "files": len(results.get_all_source_files()),
        "nodes": len(nodes),
        "calls": len(edges),
        "refs": len(refs),
        "failed": [str(x) for x in results.failed_languages],
    }
    return {"stats": stats, "nodes": nodes, "edges": edges, "refs": refs}


def _peak_memory_mb() -> int | None:
    """Peak memory of this run's cgroup, which includes the language servers."""
    try:
        group = Path("/proc/self/cgroup").read_text().strip().split("::")[-1]
        return int(Path(f"/sys/fs/cgroup{group}/memory.peak").read_text()) // 2**20
    except OSError:
        return None
