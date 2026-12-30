"""Work out every answer about some repos and save them as a snapshot for the demo."""

import json
import os
from collections.abc import Iterator
from itertools import groupby
from pathlib import Path

from fastapi.testclient import TestClient

from throughline.api import create_app
from throughline.library import Library, Repo
from throughline.live import with_code
from throughline.ripple import find_links
from throughline.snapshot import Snapshot, Writer
from throughline.trace import find_actions, gather_facts
from throughline.typescript import run_script_on_lines


def freeze(library: Library, ids: list[str], examples: list[dict], target: Path) -> None:
    """*examples*: {repo, question} about what people do, or with a file and maybe a line, about code. Asks the AI."""
    draft = target.with_suffix(".draft")
    draft.unlink(missing_ok=True)
    writer = Writer(draft)
    for id in ids:
        _add(writer, library.repo(id))
    writer.close()

    answered = list(_answered(draft, examples))
    writer = Writer(draft)
    for example, answer in answered:
        writer.add_example(example["repo"], example.get("file"), example.get("line"), example["question"], answer)
    writer.close()
    os.replace(draft, target)


def _add(writer: Writer, repo: Repo) -> None:
    graph, facts = repo.graph(), gather_facts(repo.root, repo.graph())
    files = {path: repo.read(path) for path in repo.files()}
    writer.add_repo(repo.id, files, graph, find_actions(repo.root, facts))
    lines = [(path, n) for path, text in files.items() for n in range(1, len(text.split("\n")) + 1)]
    print(f"{repo.id}: {len(lines)} lines", flush=True)
    for kind, script, question, key in (
        ("trace", "trace.js", facts, "steps"),
        ("ripple", "ripple.js", find_links(repo.root, graph), "effects"),
    ):
        writer.add_answers(repo.id, kind, _answers(repo, script, question, key, lines))
        print(f"{repo.id}: {kind} done", flush=True)


def _answers(
    repo: Repo, script: str, question: dict, key: str, lines: list[tuple[str, int]]
) -> Iterator[tuple[str, int, dict]]:
    left_out = []
    for (file, line), answer in zip(lines, run_script_on_lines(script, repo.root, question, lines), strict=True):
        if answer is None:
            left_out.append((file, line))
        else:
            yield file, line, with_code(repo, answer, key)
    # A file outside the project is added to it when asked about, as the live site does, so each one goes alone.
    for _, group in groupby(left_out, lambda place: place[0]):
        alone = list(group)
        for (file, line), answer in zip(alone, run_script_on_lines(script, repo.root, question, alone), strict=True):
            assert answer is not None
            yield file, line, with_code(repo, answer, key)


def _answered(draft: Path, examples: list[dict]) -> Iterator[tuple[dict, dict]]:
    if not examples:
        return
    snapshot = Snapshot(draft)
    site = TestClient(create_app(snapshot, snapshot))
    for example in examples:
        kind = "answer" if "file" in example else "ask"
        params = {key: value for key, value in example.items() if key != "repo"}
        reply = site.get(f"/repos/{example['repo']}/{kind}", params=params)
        if reply.status_code != 200:
            raise RuntimeError(f"{example['question']!r}: {json.dumps(reply.json())}")
        yield example, reply.json()
