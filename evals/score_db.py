"""Compare the database steps the tool finds with an answer key.

Usage: python evals/score_db.py <repo> <graph.json> <answers.txt>
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from throughline.db_steps import find_db_steps  # noqa: E402

repo, graph = Path(sys.argv[1]).resolve(), json.loads(Path(sys.argv[2]).read_text())
expected = {tuple(r.rsplit(" ", 2)) for r in Path(sys.argv[3]).read_text().splitlines() if r and r[0] != "#"}

result = find_db_steps(repo, graph)
steps = {
    (f"{x['site']['file']}:{x['site']['line']}", x["op"], x["dst"].removeprefix("table:")): x["confidence"]
    for x in result["links"]
}
print(f"right:    {len(expected & steps.keys())}/{len(expected)}")
print(f"missed:   {len(expected - steps.keys())}", *sorted(expected - steps.keys()), sep="\n  ")
print(f"invented: {len(steps.keys() - expected)}", *sorted(steps.keys() - expected), sep="\n  ")
print("labels:  ", {c: list(steps.values()).count(c) for c in ("proven", "likely")})
print("no function around:", sorted({x["src"] for x in result["links"]} - graph["nodes"].keys()))
print("gaps:", *(f"{g['site']['file']}:{g['site']['line']}  {g['reason']}" for g in result["gaps"]), sep="\n  ")
