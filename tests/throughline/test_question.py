import json

import pytest

from throughline.ai import CannotAsk
from throughline.question import find_start


def action(name: str, label: str = "", reaches: tuple[str, ...] = ()) -> dict:
    site = {"file": "app/page.tsx", "line": 1}
    return {
        "name": name,
        "label": label,
        "trigger": "onClick",
        "component": "Page",
        "site": site,
        "reaches": list(reaches),
    }


ACTIONS = [action("handleDelete"), action("handleSave", "Save", ("Adds to goals",)), action("openPage")]


LINES = {
    "lib/limits.ts": ["export const MOST = 3;", "export async function isAllowed() {", "  const inner = 1;", "}"],
    "lib/limits.test.ts": ["test()"],
    "components/ui/button.tsx": ["export function Button() {}"],
    "convex/schema.ts": ["export default defineSchema({});"],
}


def reply(matches=(), files=()) -> str:
    return json.dumps({"matches": list(matches), "files": list(files)})


def start(text: str, actions=ACTIONS, lines=LINES):
    return find_start("save a goal", actions, lines, lambda *_: text, lambda *_: text)


def test_returns_the_picked_actions_best_first():
    assert start(reply(matches=[1, 0])) == ([ACTIONS[1], ACTIONS[0]], [])


def test_a_question_no_action_answers_gets_files_to_read():
    assert start(reply(files=[1, 0])) == ([], ["convex/schema.ts", "lib/limits.ts"])


def test_the_ai_sees_actions_and_the_names_in_each_file_but_no_code():
    seen = []

    def ask(prompt: str, _schema: dict) -> str:
        seen.append(prompt)
        return reply()

    find_start("save a goal", ACTIONS, LINES, ask, lambda *_: reply())
    assert "save a goal" in seen[0]
    listed = [json.loads(line) for line in seen[0].splitlines() if line.startswith('{"number"')]
    assert [a["number"] for a in listed] == [0, 1, 2]
    assert (listed[1]["name"], listed[1]["reaches"]) == ("handleSave", ["Adds to goals"])
    assert "0 lib/limits.ts: MOST, isAllowed\n" in seen[0]
    assert not any(hidden in seen[0] for hidden in ("inner", "limits.test.ts", "button.tsx", "= 3"))


def test_a_number_that_is_not_on_the_list_is_dropped():
    """Why: this is what stops the AI from inventing a starting point."""
    assert start(reply(matches=[7, -1, 1, 1])).actions == [ACTIONS[1]]
    assert start(reply(files=[9, -1, 0, 0])).files == ["lib/limits.ts"]


def test_it_never_returns_more_than_can_be_shown_or_read():
    assert len(start(reply(matches=range(6)), actions=[action(str(n)) for n in range(6)]).actions) == 3
    assert len(start(reply(files=range(9)), lines={f"{n}.ts": [""] for n in range(9)}).files) == 6


def test_files_are_only_read_when_no_action_fits():
    """Why: steps found in the code are surer than an explanation written by AI."""
    assert start(reply(matches=[0], files=[0])) == ([ACTIONS[0]], [])
    assert start(reply(matches=[9], files=[0])) == ([], ["lib/limits.ts"])


def test_it_looks_once_more_before_saying_that_nothing_fits():
    def again(*_) -> str:
        return reply(files=[1])

    assert find_start("limits?", ACTIONS, LINES, lambda *_: reply(), again).files == ["convex/schema.ts"]
    assert find_start("save", ACTIONS, LINES, lambda *_: reply([0]), lambda *_: pytest.fail("asked")).files == []


def test_nothing_fitting_is_an_answer():
    assert start(reply()) == ([], [])


def test_the_ai_is_not_asked_when_there_is_nothing_to_pick():
    assert find_start("save", [], {}, lambda *_: pytest.fail("asked"), lambda *_: "") == ([], [])


@pytest.mark.parametrize(
    "text", ["", "sorry", "[]", '{"matches": [1]}', reply(matches=["1"]), reply(matches=[True]), reply(files=[1.5])]
)
def test_an_unreadable_answer_is_an_error_not_a_guess(text):
    with pytest.raises(CannotAsk):
        start(text)
