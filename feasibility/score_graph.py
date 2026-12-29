"""Score a dumped graph against links read straight from the source text.

Expected links come from regexes over the source, not from the engine, so the
engine is never marking its own work. They are approximate, not hand-checked.

Usage: python feasibility/score_graph.py <repo> <graph.json>
"""

import json
import re
import subprocess
import sys
from pathlib import Path

repo, data = Path(sys.argv[1]).resolve(), json.loads(Path(sys.argv[2]).read_text())
nodes, edges = data["nodes"], data["edges"]
tracked = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True).stdout.split("\n")
files = [f for f in tracked if re.search(r"\.tsx?$", f) and "_generated" not in f and (repo / f).is_file()]
text = {f: (repo / f).read_text(errors="replace") for f in files}
TEST_FILE = re.compile(r"(^|/)tests?/|\.test\.tsx?")
by_site: dict[tuple[str, int], list[dict]] = {}
for e in edges:
    for s in e["sites"]:
        by_site.setdefault((s.get("file") or nodes[e["src"]]["file"], s["line"]), []).append(e)


def line_of(f: str, pos: int) -> int:
    return text[f].count("\n", 0, pos) + 1


def node_at(f: str, line: int) -> list[str]:
    return [n for n, d in nodes.items() if d["file"] == f and d["start"] <= line <= d["end"]]


def report(title: str, hits: list[str], misses: list[str]) -> None:
    """Score app code only; the engine leaves test files out on purpose."""
    tests = [x for x in hits + misses if TEST_FILE.search(x)]
    hits, misses = ([x for x in group if not TEST_FILE.search(x)] for group in (hits, misses))
    total = len(hits) + len(misses)
    print(f"\n{title}: {len(hits)}/{total}" + (f" ({100 * len(hits) // total}%)" if total else ""))
    if tests:
        print(f"   ({len(tests)} more in test files, not scored)")
    for m in misses[:40]:
        print("   missed", m)


def resolve(importer: str, spec: str) -> str | None:
    if spec.startswith("@/"):
        bases = [Path(spec[2:]), Path("src") / spec[2:]]
    elif spec.startswith("."):
        bases = [Path((Path("/") / Path(importer).parent / spec).resolve().relative_to("/"))]
    else:
        return None
    for b in bases:
        for c in (f"{b}.ts", f"{b}.tsx", f"{b}/index.ts", f"{b}/index.tsx", str(b)):
            if c in text:
                return c
    return None


# 1. Ordinary calls and JSX use of functions imported from another file in the repo.
for title, pattern in (
    ("Imported function calls", r"(?<![\w.]){0}\s*(?:<[^<>()]*>)?\("),
    ("JSX components", r"<{0}[\s/>]"),
):
    hits, misses = [], []
    for f in files:
        for m in re.finditer(r"^import\s+(?!type)([^;]*?)\s+from\s+[\"']([^\"']+)[\"']", text[f], re.M | re.S):
            target = resolve(f, m[2])
            braces = re.search(r"\{([^}]*)\}", m[1])
            if not target or not braces:
                continue
            for part in braces[1].split(","):
                names = part.strip().split(" as ")
                if not re.fullmatch(r"\w+", names[0].strip()):
                    continue
                orig, local = names[0].strip(), names[-1].strip()
                if not re.search(rf"export\s+(?:async\s+)?(?:function|const|class)\s+{orig}\b", text[target]):
                    continue
                for use in re.finditer(pattern.format(re.escape(local)), text[f]):
                    line = line_of(f, use.start())
                    if re.match(r"\s*(//|\*|/\*)", text[f].split("\n")[line - 1]):
                        continue
                    ok = any(nodes[e["dst"]]["file"] == target and orig in e["dst"] for e in by_site.get((f, line), []))
                    (hits if ok else misses).append(f"{f}:{line} {local} -> {target}")
    report(title, hits, misses)

# 2. Convex references: api.module.fn / internal.module.fn -> convex/module.ts.
hits, misses = [], []
for f in files:
    for m in re.finditer(r"\b(?:api|internal)\.(\w+)\.(\w+)", text[f]):
        target = f"convex/{m[1]}.ts"
        if target not in text or not re.search(rf"export const {m[2]}\b", text[target]):
            continue
        line = line_of(f, m.start())
        ok = any(nodes[e["dst"]]["file"] == target and m[2] in e["dst"] for e in by_site.get((f, line), []))
        (hits if ok else misses).append(f"{f}:{line} {m[0]} -> {target}")
report("Convex network links", hits, misses)

# 3. Backend entry points: is each one a node, and does the graph continue from it?
entry = []
for f in files:
    if f.startswith("convex/"):
        entry += [
            (f, m[1], line_of(f, m.start()))
            for m in re.finditer(r"^export const (\w+) = \w*(?:[qQ]uery|[mM]utation|[aA]ction)\(", text[f], re.M)
        ]
    if re.search(r"/api/.*route\.ts$", f):
        entry += [
            (f, m[1], line_of(f, m.start()))
            for m in re.finditer(r"^export (?:async )?(?:function|const) (GET|POST|PUT|PATCH|DELETE)\b", text[f], re.M)
        ]
sources = {e["src"] for e in edges}
found = {(f, n): [x for x in node_at(f, line) if n in x] for f, n, line in entry}
report(
    "Backend entry points present as nodes",
    [str(k) for k, v in found.items() if v],
    [str(k) for k, v in found.items() if not v],
)
cont = {k: any(s == x or s.startswith(x + ".") for x in v for s in sources) for k, v in found.items() if v}
report(
    "Entry points with calls continuing from them",
    [str(k) for k, v in cont.items() if v],
    [str(k) for k, v in cont.items() if not v],
)
print("\n", data["stats"])
