"""Compare Trace and Ripple with the answers written by hand in by_hand.json. Needs `throughline serve` running.

A place counts as found when the tool names the same file within 2 lines. "Extra" places are ones the hand-written
answer does not have: some are true but were left out by hand, so they are printed to be read, not called wrong.
Run: python -m evals.score_by_hand [address of the API]
"""

import json
import sys
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import urlopen

NEAR = 2


def main() -> None:
    api = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    answers = json.loads((Path(__file__).parent / "by_hand.json").read_text())
    for kind, key, place, wanted in (
        ("traces", "steps", "start", "steps"),
        ("ripples", "effects", "line", "affects"),
    ):
        found = expected = extra = named = 0
        for case in answers[kind]:
            file, line = case[place]
            query = urlencode({"file": file, "line": line})
            with urlopen(f"{api}/repos/{quote(case['repo'])}/{kind[:-1]}?{query}") as reply:
                results = [(r["site"]["file"], r["site"]["line"], r) for r in json.load(reply)[key]]
            missed = [w for w in case[wanted] if not any(_same(w, r) for r in results)]
            known = [*case[wanted], *case.get("may", []), [file, line]]
            more = [r for r in results if not any(_same(k, r) for k in known)]
            found, expected = found + len(case[wanted]) - len(missed), expected + len(case[wanted])
            extra, named = extra + len(more), named + len(results)
            print(f"\n{case.get('question') or f'{file}:{line}, ' + case['what']}")
            print(f"  found {len(case[wanted]) - len(missed)} of {len(case[wanted])}")
            for file_, line_, *what in missed:
                print(f"  missed {file_}:{line_} {' '.join(what)}")
            for file_, line_, result in more:
                print(f"  extra  {file_}:{line_} [{result.get('confidence', '')}] {result['code'][:90]}")
        print(f"\n== {kind}: {found} of {expected} found, {extra} extra out of {named} named ==")


def _same(wanted: list, result: tuple) -> bool:
    return wanted[0] == result[0] and abs(wanted[1] - result[1]) <= NEAR


if __name__ == "__main__":
    main()
