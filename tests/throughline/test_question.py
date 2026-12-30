import json

import pytest

from throughline.ai import CannotAsk
from throughline.question import pick_actions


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


def answering(text: str):
    return lambda *_: text


def test_returns_the_picked_actions_best_first():
    assert pick_actions("save a goal", ACTIONS, answering('{"matches": [1, 0]}')) == [ACTIONS[1], ACTIONS[0]]


def test_the_ai_sees_the_question_and_every_action_but_no_code():
    seen = []

    def ask(prompt: str, _schema: dict) -> str:
        seen.append(prompt)
        return '{"matches": []}'

    pick_actions("save a goal", ACTIONS, ask)
    assert "save a goal" in seen[0]
    listed = [json.loads(line) for line in seen[0].splitlines() if line.startswith('{"number"')]
    assert [a["number"] for a in listed] == [0, 1, 2]
    assert listed[1]["name"] == "handleSave"
    assert listed[1]["reaches"] == ["Adds to goals"]


def test_a_number_that_is_not_on_the_list_is_dropped():
    """Why: this is what stops the AI from inventing a starting point."""
    assert pick_actions("save", ACTIONS, answering('{"matches": [7, -1, 1, 1]}')) == [ACTIONS[1]]


def test_at_most_three_are_returned():
    many = [action(str(n)) for n in range(6)]
    assert len(pick_actions("save", many, answering('{"matches": [0, 1, 2, 3, 4]}'))) == 3


def test_nothing_fitting_is_an_answer():
    assert pick_actions("what is the weather?", ACTIONS, answering('{"matches": []}')) == []


def test_the_ai_is_not_asked_when_there_is_nothing_to_pick():
    assert pick_actions("save", [], lambda *_: pytest.fail("asked")) == []


@pytest.mark.parametrize("text", ["", "sorry", "[]", '{"matches": "1"}', '{"matches": ["1"]}', '{"matches": [true]}'])
def test_an_unreadable_answer_is_an_error_not_a_guess(text):
    with pytest.raises(CannotAsk):
        pick_actions("save", ACTIONS, answering(text))
