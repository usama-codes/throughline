"""Do answers about code cite the lines a right answer needs? Calls Gemini.

Each question in answers.json lists groups of lines. A right answer cites at least one line from every group.
If it also says that part of the answer is missing, it counts as "partly".
No groups means the code cannot answer it, so a right answer says what is missing. This does not check that the
wording is true, so the answers are printed to be read. The instructions were tuned on the "tuned" questions; the
"fresh" ones were written afterwards.
Run: uv run --env-file <file with GEMINI_API_KEY> python -m evals.score_answers [tuned|fresh] [options for explain, as JSON]
"""

import json
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from itertools import groupby
from pathlib import Path

from throughline.ai import CannotAsk
from throughline.answer import answer, explain, gather_code
from throughline.library import Library
from throughline.ripple import find_ripple
from throughline.trace import find_trace, gather_facts

SECONDS_BETWEEN = 4.5  # a free key allows 15 questions a minute


def read(cases: list[list]) -> list[tuple]:
    repo = Library.default().repo(cases[0][0])
    graph, lines = repo.graph(), {path: repo.read(path).split("\n") for path in repo.files()}
    facts, ready = gather_facts(repo.root, graph), []
    for case in cases:
        _, file, line, *_ = case
        steps = find_trace(repo.root, facts, file, line)["steps"] if line else []
        effects = find_ripple(repo.root, graph, file, line)["effects"] if line else []
        ready.append((case, gather_code(lines, graph, file, line, steps, effects), lines))
    return ready


def score(result: dict, groups: list[list[str]]) -> str:
    if not groups:
        return "right" if result["missing"] else "wrong"
    cited = {f"{s['site']['file']}:{s['site']['line']}" for s in result["statements"]}
    cited |= {f"{s['site']['file']}:ANY" for s in result["statements"]}
    if not all(cited & set(group) for group in groups):
        return "wrong"
    return "partly" if result["missing"] else "right"


def read_all(which: str) -> list[tuple]:
    cases = json.loads((Path(__file__).parent / "answers.json").read_text())[which]
    with ThreadPoolExecutor(2) as pool:  # each reading can use 800 MB
        return [r for part in pool.map(read, [list(g) for _, g in groupby(cases, lambda c: c[0])]) for r in part]


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "fresh"
    options = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    ask_all(read_all(which), partial(explain, **options))


def ask_all(ready: list[tuple], ask: Callable[[str, dict], str]) -> None:
    totals = {"right": 0, "partly": 0, "wrong": 0, "no answer": 0}
    dropped = said = 0
    for (_, file, line, question, groups), code, lines in ready:
        started = time.monotonic()
        try:
            result = answer(question, file, line, code, lines, ask)
        except CannotAsk as error:
            totals["no answer"] += 1
            print(f"no answer  {question}: {error}")
        else:
            totals[score(result, groups)] += 1
            dropped, said = dropped + result["dropped"], said + len(result["statements"])
            size = sum(e.end - e.start + 1 for e in code)
            print(f"\n{score(result, groups):<6} {time.monotonic() - started:.1f}s, {size} lines read: {question}")
            for s in result["statements"]:
                print(f"   - {s['text']}  [{s['site']['file']}:{s['site']['line']}]")
            print(f"   missing: {result['missing'] or '-'}  dropped: {result['dropped']}", flush=True)
        time.sleep(max(0, SECONDS_BETWEEN - (time.monotonic() - started)))
    print(f"\n{json.dumps(totals)}, {said} statements kept, {dropped} dropped")


if __name__ == "__main__":
    main()
