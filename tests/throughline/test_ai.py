import pytest

from throughline import ai
from throughline.ai import CannotAsk


def test_without_a_key_it_says_what_to_do(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(CannotAsk, match="GEMINI_API_KEY"):
        ai.ask_gemini("hello", {})


@pytest.mark.parametrize(
    ("status", "details", "words"),
    [
        (429, "limit: 15 requests per minute, key 123", "Try again in a minute"),
        (429, "limit: 500 requests per day, key 123", "for today"),
        (400, "key 123", "could not answer"),
        (None, "key 123", "could not answer"),
    ],
)
def test_a_failure_is_explained_without_details(monkeypatch, status, details, words):
    class Failing:
        def __init__(self, **_):
            self.interactions = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def create(self, **_):
            error = RuntimeError(details)
            error.status_code = status  # type: ignore[attr-defined]
            raise error

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(ai.genai, "Client", Failing)
    with pytest.raises(CannotAsk, match=words) as failure:
        ai.ask_gemini("hello", {})
    assert "123" not in str(failure.value)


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
    monkeypatch.setattr(ai.genai, "Client", Client)
    assert ai.ask_gemini("hello", {}) == "hi"


@pytest.mark.parametrize(("failures", "works"), [(1, True), (2, False)])
def test_a_busy_reply_is_retried_once_and_soon(monkeypatch, failures, works):
    """Why: Google says to come back in 30 seconds and the SDK would wait that long with someone watching."""
    made, waits = [], []

    class Client:
        def __init__(self, http_options, **_):
            assert http_options.retry_options.attempts == 1
            self.interactions = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def create(self, **_):
            made.append(1)
            if len(made) <= failures:
                error = RuntimeError("busy")
                error.status_code = 503  # type: ignore[attr-defined]
                raise error
            return type("Reply", (), {"output_text": "hi"})

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(ai.genai, "Client", Client)
    monkeypatch.setattr(ai.time, "sleep", waits.append)
    if works:
        assert ai.ask_gemini("hello", {}) == "hi"
    else:
        with pytest.raises(CannotAsk, match="busy"):
            ai.ask_gemini("hello", {})
    assert (len(made), waits) == (2, [ai.RETRY_AFTER_SECONDS])
