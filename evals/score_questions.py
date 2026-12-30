"""How often does a plain-English question find the right action? Calls Gemini, so it costs a little (or free quota).

Each expected action is "name" or "name@component or label". [] means the app has no such action.
Run: uv run python -m evals.score_questions
"""

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from throughline.ai import MODEL, CannotAsk, ask_gemini
from throughline.library import Library
from throughline.question import find_start, think
from throughline.trace import find_actions, gather_facts

SECONDS_BETWEEN = 4.5  # a free key allows 15 questions a minute


def is_expected(action: dict, expected: list[str]) -> bool:
    for name, _, where in (e.partition("@") for e in expected):
        if action["name"] == name and where in ("", action["component"], action["label"]):
            return True
    return False


def by_words(question: str, actions: list[dict]) -> list[dict]:
    """What a search without AI would pick: the action sharing the most words with the question."""

    def words(text: str) -> set[str]:
        return {w.lower().rstrip("s") for w in re.findall(r"[A-Z]?[a-z]+", text) if len(w) > 2}

    def shared(action: dict) -> int:
        about = [action["name"], action["label"], action["component"], *action["reaches"]]
        return len(words(question) & words(" ".join(about)))

    best = max(actions, key=shared)
    return [best] if shared(best) else []


def score(picked: list[dict], expected: list[str]) -> str:
    if not picked:
        return "right" if not expected else "missed"
    if is_expected(picked[0], expected):
        return "right"
    return "in top 3" if any(is_expected(p, expected) for p in picked) else "wrong"


def ask(question: str, actions: list[dict], lines: dict[str, list[str]], start: float) -> tuple[list[dict], float]:
    time.sleep(max(0, start - time.monotonic()))
    started = time.monotonic()
    return find_start(question, actions, lines, ask_gemini, think).actions, time.monotonic() - started


def main() -> None:
    key = json.loads((Path(__file__).parent / "questions.json").read_text())
    cases = []
    for id, asked in key.items():
        repo = Library.default().repo(id)
        actions = find_actions(repo.root, gather_facts(repo.root, repo.graph()))["actions"]
        lines = {path: repo.read(path).split("\n") for path in repo.files()}
        for question, expected in asked:
            if missing := [e for e in expected if not any(is_expected(a, [e]) for a in actions)]:
                sys.exit(f"The answer key names actions that do not exist in {id}: {missing}")
            cases.append((question, expected, actions, lines))
    print(f"{len(cases)} questions; every expected action exists.", flush=True)
    if "--check" in sys.argv:
        return

    totals: dict[str, dict[str, int]] = {"ai": {}, "words": {}}
    with ThreadPoolExecutor(4) as pool:
        now = time.monotonic()
        asking = [
            pool.submit(ask, question, actions, lines, now + n * SECONDS_BETWEEN)
            for n, (question, _, actions, lines) in enumerate(cases)
        ]
        for (question, expected, actions, _), answer in zip(cases, asking):
            try:
                picked, took = answer.result()
            except CannotAsk as error:
                totals["ai"]["no answer"] = totals["ai"].get("no answer", 0) + 1
                print(f"no answer  {question}: {error}", flush=True)
                continue
            results = {"ai": score(picked, expected), "words": score(by_words(question, actions), expected)}
            for way, result in results.items():
                totals[way][result] = totals[way].get(result, 0) + 1
            names = ", ".join(f"{p['name']}@{p['component']}" for p in picked) or "nothing"
            print(f"{results['ai']:<9} words: {results['words']:<9} {took:4.1f}s  {question}  ->  {names}", flush=True)
    print(MODEL, json.dumps(totals))


if __name__ == "__main__":
    main()
