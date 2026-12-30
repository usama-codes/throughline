import json

import pytest

from throughline import question
from throughline.question import CannotAsk, pick_actions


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
    return lambda _: text


def test_returns_the_picked_actions_best_first():
    assert pick_actions("save a goal", ACTIONS, answering('{"matches": [1, 0]}')) == [ACTIONS[1], ACTIONS[0]]


def test_the_ai_sees_the_question_and_every_action_but_no_code():
    seen = []

    def ask(prompt: str) -> str:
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
    assert pick_actions("save", [], lambda _: pytest.fail("asked")) == []


@pytest.mark.parametrize("text", ["", "sorry", "[]", '{"matches": "1"}', '{"matches": ["1"]}', '{"matches": [true]}'])
def test_an_unreadable_answer_is_an_error_not_a_guess(text):
    with pytest.raises(CannotAsk):
        pick_actions("save", ACTIONS, answering(text))


def test_without_a_key_it_says_what_to_do(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(CannotAsk, match="GEMINI_API_KEY"):
        question.ask_gemini("hello")


@pytest.mark.parametrize(("status", "words"), [(429, "limit"), (400, "could not answer"), (None, "could not answer")])
def test_a_failure_is_explained_without_details(monkeypatch, status, words):
    class Failing:
        def __init__(self, **_):
            self.interactions = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def create(self, **_):
            error = RuntimeError("secret detail")
            error.status_code = status  # type: ignore[attr-defined]
            raise error

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(question.genai, "Client", Failing)
    with pytest.raises(CannotAsk, match=words) as failure:
        question.ask_gemini("hello")
    assert "secret" not in str(failure.value)


def test_the_client_stays_open_until_gemini_answers(monkeypatch):
    """Why: the SDK closes a client as soon as nothing holds it, even while its request is being sent."""

    class Interactions:
        closed = False

        def create(self, **_):
            assert not self.closed
            return type("Reply", (), {"output_text": "hi"})

    class Client:
        def __init__(self, **_):
            self.interactions = Interactions()

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.interactions.closed = True

        def __del__(self):
            self.interactions.closed = True

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(question.genai, "Client", Client)
    assert question.ask_gemini("hello") == "hi"
