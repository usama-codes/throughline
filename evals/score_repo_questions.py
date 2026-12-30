"""Can any question about a whole repo be answered? Calls Gemini twice for each question.

repo_questions.json lists, for each question, the files that hold a right answer. An answer counts as "right" when it
cites one of them, or when the action it picked runs through one. "partly" also says that something is missing.
No files means the app does not have it, so a right answer says so. This does not check that the wording is true, so the
answers are printed to be read. The instructions were tuned on the "tuned" questions. "fresh" chose between search by meaning and picking from
a list. The instructions changed after that, so "unseen" was written before the final version was scored.
Run: uv run --env-file <file with GEMINI_API_KEY> python -m evals.score_repo_questions [tuned|fresh|unseen]
"""

import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from throughline.ai import CannotAsk, ask_gemini
from throughline.answer import answer, explain, gather_files
from throughline.library import Library
from throughline.question import find_start, think
from throughline.trace import find_actions, find_trace, gather_facts

SECONDS_BETWEEN = 10  # two calls each, and a free key allows 15 a minute


def score(result: dict, groups: list[list[str]]) -> str:
    if not groups:
        says_no = result["statements"] and result["statements"][0]["text"].lower().startswith("no")
        return "right" if says_no or result["missing"] else "wrong"
    cited = {s["site"]["file"] for s in result["statements"]}
    if not all(cited & set(group) for group in groups):
        return "wrong"
    return "partly" if result["missing"] else "right"


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "unseen"
    cases = json.loads((Path(__file__).parent / "repo_questions.json").read_text())[which]
    repos = {id: Library.default().repo(id) for id in dict.fromkeys(case[0] for case in cases)}
    known = {}
    for id, repo in repos.items():
        facts = gather_facts(repo.root, repo.graph())
        lines = {path: repo.read(path).split("\n") for path in repo.files()}
        known[id] = (repo, facts, find_actions(repo.root, facts)["actions"], lines)

    def work(case: list, start: float) -> tuple[dict, float]:
        time.sleep(max(0, start - time.monotonic()))
        started = time.monotonic()
        id, question, _ = case
        repo, facts, actions, lines = known[id]
        found = find_start(question, actions, lines, ask_gemini, think)
        if found.actions:
            site = found.actions[0]["site"]
            steps = find_trace(repo.root, facts, site["file"], site["line"])["steps"]
            passed = [{"text": f"(trace) {s['title']}", "site": s["site"]} for s in steps]
            return {"statements": passed, "missing": "", "read": []}, time.monotonic() - started
        if not found.files:
            return {"statements": [], "missing": "(nothing found)", "read": []}, time.monotonic() - started
        code = gather_files(lines, found.files)
        return answer(question, None, None, code, lines, explain), time.monotonic() - started

    totals: Counter = Counter()
    with ThreadPoolExecutor(4) as pool:
        now = time.monotonic()
        asking = [pool.submit(work, case, now + n * SECONDS_BETWEEN) for n, case in enumerate(cases)]
        for (id, question, groups), reply in zip(cases, asking):
            try:
                result, took = reply.result()
            except CannotAsk as error:
                totals["no answer"] += 1
                print(f"\nno answer  {id}: {question}: {error}", flush=True)
                continue
            totals[score(result, groups)] += 1
            print(f"\n{score(result, groups)}  {took:.1f}s  {id}: {question}")
            for s in result["statements"][:8]:
                print(f"    {s['text']}  [{s['site']['file']}:{s['site']['line']}]")
            if result["missing"]:
                print(f"    missing: {result['missing']}")
            print("    read:", ", ".join(e["file"] for e in result["read"]), flush=True)
    print(dict(totals))


if __name__ == "__main__":
    main()
