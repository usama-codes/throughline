"""Compare the links the tool finds with a hand-written answer key.

Usage: python evals/score_links.py <repo> <graph.json> <answers.txt>
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from throughline.nextjs_links import link_fetches  # noqa: E402

repo, graph = Path(sys.argv[1]).resolve(), json.loads(Path(sys.argv[2]).read_text())
rows = [r.rsplit(" ", 1 if r.endswith(" GAP") else 2) for r in Path(sys.argv[3]).read_text().splitlines()]
rows = [r for r in rows if r and not r[0].startswith("#")]
expected = {tuple(r) for r in rows if len(r) == 3}
expected_gaps = {r[0] for r in rows if len(r) == 2}

found = link_fetches(repo, graph)
links = {}
for x in found["links"]:
    key = (f"{x['site']['file']}:{x['site']['line']}", x["method"], graph["nodes"][x["dst"]]["file"])
    links[key] = x["confidence"]
gaps = {f"{g['site']['file']}:{g['site']['line']}": g["reason"] for g in found["gaps"]}

print(f"right:    {len(expected & links.keys())}/{len(expected)}")
print(f"missed:   {len(expected - links.keys())}", *sorted(expected - links.keys()), sep="\n  ")
print(f"invented: {len(links.keys() - expected)}", *sorted(links.keys() - expected), sep="\n  ")
print("labels:  ", {c: list(links.values()).count(c) for c in ("proven", "likely")})
print(f"broken calls found: {len(expected_gaps & gaps.keys())}/{len(expected_gaps)}")
print("gaps:", *(f"{k}  {v}" for k, v in sorted(gaps.items())), sep="\n  ")
