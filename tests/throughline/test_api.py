import json
import subprocess
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from throughline import api, live
from throughline.library import Library
from throughline.question import Start


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "src").mkdir(parents=True)
    (root / "src/price.ts").write_text("export const rate = 2;\nexport const price = rate * 10;\n")
    (root / "README.md").write_text("# Shop\n")
    (root / ".env.local").write_text("SECRET=1\n")
    (root / "src/untracked.ts").write_text("const key = 'private';\n")
    subprocess.run(["git", "init", "-q", root], check=True)
    subprocess.run(["git", "-C", root, "add", "src/price.ts", "README.md"], check=True)
    return root


@pytest.fixture
def client(tmp_path: Path, repo: Path) -> TestClient:
    library = Library(tmp_path / "home")
    library.add(repo, {"nodes": {}, "edges": []})
    return TestClient(api.create_app(library, live.Live()))


def effect(file: str, line: int) -> dict:
    return {"site": {"file": file, "line": line}, "distance": 1, "because": None, "reason": "r"}


def test_lists_the_added_repos(client):
    assert client.get("/repos").json() == [{"id": "shop", "name": "shop", "files": 1}]


def test_lists_only_tracked_source_files(client):
    assert client.get("/repos/shop/files").json() == ["src/price.ts"]


def test_reads_a_file(client):
    assert client.get("/repos/shop/file", params={"path": "src/price.ts"}).json() == {
        "path": "src/price.ts",
        "text": "export const rate = 2;\nexport const price = rate * 10;\n",
    }


@pytest.mark.parametrize("path", [".env.local", "src/untracked.ts", "README.md", "../shop/src/price.ts", "/etc/passwd"])
def test_never_serves_anything_but_tracked_source(client, path):
    assert client.get("/repos/shop/file", params={"path": path}).status_code == 404
    assert client.get("/repos/shop/ripple", params={"file": path, "line": 1}).status_code == 404


def test_never_follows_a_link_out_of_the_repo(client, repo, tmp_path):
    (tmp_path / "outside.ts").write_text("secret\n")
    (repo / "src/link.ts").symlink_to(tmp_path / "outside.ts")
    subprocess.run(["git", "-C", repo, "add", "src/link.ts"], check=True)
    assert client.get("/repos/shop/file", params={"path": "src/link.ts"}).status_code == 404


def test_an_unknown_repo_is_not_found(client):
    assert client.get("/repos/nope/files").status_code == 404
    assert client.get("/repos/..%2Fshop/files").status_code == 404


def test_ripple_shows_the_code_on_each_affected_line(client, monkeypatch):
    answer = {"targets": ["rate"], "effects": [effect("src/price.ts", 2)], "complete": True}
    monkeypatch.setattr(live, "find_ripple", lambda *_: answer)
    result = client.get("/repos/shop/ripple", params={"file": "src/price.ts", "line": 1}).json()
    assert result["targets"] == ["rate"]
    assert result["effects"][0]["code"] == "export const price = rate * 10;"


def test_ripple_hides_the_code_of_files_it_may_not_serve(client, monkeypatch):
    answer = {"targets": ["rate"], "effects": [effect("src/untracked.ts", 1)], "complete": True}
    monkeypatch.setattr(live, "find_ripple", lambda *_: answer)
    result = client.get("/repos/shop/ripple", params={"file": "src/price.ts", "line": 1}).json()
    assert result["effects"][0]["code"] == ""


@pytest.mark.parametrize("line", [0, -1, 99])
def test_a_line_outside_the_file_is_refused(client, line):
    assert client.get("/repos/shop/ripple", params={"file": "src/price.ts", "line": line}).status_code == 422


def test_the_same_question_is_worked_out_once(client, monkeypatch):
    asked = []

    def answer(*question):
        asked.append(question)
        return {"targets": [], "effects": [], "complete": True}

    monkeypatch.setattr(live, "find_ripple", answer)
    for _ in range(3):
        client.get("/repos/shop/ripple", params={"file": "src/price.ts", "line": 1})
    assert len(asked) == 1


def test_one_ripple_runs_at_a_time(client, monkeypatch):
    """Why: each can use 800 MB, so two at once could take down a small server."""
    running, most, guard = 0, 0, threading.Lock()

    def slow(*_):
        nonlocal running, most
        with guard:
            running += 1
            most = max(most, running)
        threading.Event().wait(0.05)
        with guard:
            running -= 1
        return {"targets": [], "effects": [], "complete": True}

    monkeypatch.setattr(live, "find_ripple", slow)
    asks = [
        threading.Thread(
            target=client.get, args=("/repos/shop/ripple",), kwargs={"params": {"file": "src/price.ts", "line": n}}
        )
        for n in (1, 2)
    ]
    for ask in asks:
        ask.start()
    for ask in asks:
        ask.join()
    assert most == 1


def test_a_failed_analysis_does_not_leak_details(client, monkeypatch):
    def fail(*_):
        raise RuntimeError("ripple.js failed: /home/someone/secret")

    monkeypatch.setattr(live, "find_ripple", fail)
    answer = client.get("/repos/shop/ripple", params={"file": "src/price.ts", "line": 1})
    assert answer.status_code == 503
    assert "secret" not in answer.text


def test_adding_a_repo_twice_updates_it(tmp_path, repo):
    library = Library(tmp_path / "home")
    library.add(repo, {"nodes": {}, "edges": []})
    library.add(repo, {"nodes": {"a": {}}, "edges": []})
    assert [r.id for r in library.repos()] == ["shop"]
    assert library.repo("shop").graph()["nodes"] == {"a": {}}


def test_two_repos_with_one_name_are_kept_apart(tmp_path, repo):
    other = tmp_path / "else" / "shop"
    other.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", other], check=True)
    library = Library(tmp_path / "home")
    library.add(repo, {"nodes": {}, "edges": []})
    library.add(other, {"nodes": {}, "edges": []})
    assert [r.id for r in library.repos()] == ["shop", "shop-2"]


def test_adding_changes_nothing_in_the_repo(tmp_path, repo):
    before = sorted(p.name for p in repo.iterdir())
    Library(tmp_path / "home").add(repo, {"nodes": {}, "edges": []})
    assert sorted(p.name for p in repo.iterdir()) == before
    assert json.loads((tmp_path / "home/repos.json").read_text())["shop"] == str(repo)


def test_a_folder_without_git_is_refused(tmp_path):
    (tmp_path / "plain").mkdir()
    with pytest.raises(ValueError, match="git"):
        Library(tmp_path / "home").add(tmp_path / "plain", {"nodes": {}, "edges": []})


def test_lists_actions_and_follows_one(client, monkeypatch):
    gathered = []

    def facts(*_):
        gathered.append(1)
        return {"facts": True}

    step = {"site": {"file": "src/price.ts", "line": 2}, "title": "t", "depth": 0}
    monkeypatch.setattr(live, "gather_facts", facts)
    monkeypatch.setattr(live, "find_actions", lambda *_: {"actions": [{"name": "save"}]})
    monkeypatch.setattr(live, "find_trace", lambda *_: {"steps": [step], "left_out": 1, "complete": True})
    assert client.get("/repos/shop/actions").json() == {"actions": [{"name": "save"}]}
    trace = client.get("/repos/shop/trace", params={"file": "src/price.ts", "line": 1}).json()
    assert trace["steps"][0]["code"] == "export const price = rate * 10;"
    assert len(gathered) == 1


def test_a_trace_only_starts_in_tracked_source(client):
    assert client.get("/repos/shop/trace", params={"file": ".env.local", "line": 1}).status_code == 404
    assert client.get("/repos/shop/trace", params={"file": "src/price.ts", "line": 99}).status_code == 422


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    asked: list[str] = []

    def pick(question, actions, _lines, *_ask):
        asked.append(question)
        return Start(actions[:1], [])

    monkeypatch.setattr(live, "gather_facts", lambda *_: {})
    monkeypatch.setattr(live, "find_actions", lambda *_: {"actions": [{"name": "save"}, {"name": "delete"}]})
    monkeypatch.setattr(api, "find_start", pick)
    return asked


def test_a_question_is_answered_with_actions_from_the_list(client, asked):
    answer = client.get("/repos/shop/ask", params={"question": "how is it saved?"})
    assert answer.json() == {"actions": [{"name": "save"}], "answer": None}


def test_the_same_question_is_paid_for_once(client, asked):
    for question in ("How is it saved?", "  how is  it saved? "):
        client.get("/repos/shop/ask", params={"question": question})
    assert len(asked) == 1


@pytest.mark.parametrize("question", ["", "   ", "x" * 301])
def test_an_empty_or_huge_question_never_reaches_the_ai(client, asked, question):
    assert client.get("/repos/shop/ask", params={"question": question}).status_code == 422
    assert asked == []


def test_a_question_the_ai_cannot_take_is_explained_and_not_kept(client, asked, monkeypatch):
    def refuse(*_):
        raise api.CannotAsk("Try again later.")

    works = api.find_start
    monkeypatch.setattr(api, "find_start", refuse)
    answer = client.get("/repos/shop/ask", params={"question": "save"})
    assert (answer.status_code, answer.json()["detail"]) == (503, "Try again later.")
    monkeypatch.setattr(api, "find_start", works)
    assert client.get("/repos/shop/ask", params={"question": "save"}).status_code == 200


@pytest.fixture
def explained(monkeypatch) -> list[str]:
    """The prompts the AI is sent."""
    prompts: list[str] = []

    def ask(prompt, _schema):
        prompts.append(prompt)
        return json.dumps({"statements": [{"text": "It is two.", "line": 1, "quote": "rate = 2"}], "missing": ""})

    monkeypatch.setattr(live, "gather_facts", lambda *_: {})
    monkeypatch.setattr(live, "find_trace", lambda *_: {"steps": [], "left_out": 0, "complete": True})
    monkeypatch.setattr(live, "find_ripple", lambda *_: {"targets": [], "effects": [], "complete": True})
    monkeypatch.setattr(api, "explain", ask)
    return prompts


@pytest.mark.parametrize("place", [{"file": "src/price.ts"}, {"file": "src/price.ts", "line": 1}])
def test_answers_about_a_file_or_a_line_and_pays_once(client, explained, place):
    for question in ("What is the rate?", "what is  the rate?"):
        found = client.get("/repos/shop/answer", params=place | {"question": question}).json()
        assert found["statements"][0]["site"] == {"file": "src/price.ts", "line": 1}
    assert len(explained) == 1


def test_a_question_no_action_answers_is_answered_from_the_picked_files(client, asked, explained, monkeypatch):
    monkeypatch.setattr(api, "find_start", lambda _q, _actions, lines, *_ask: Start([], list(lines)))
    found = client.get("/repos/shop/ask", params={"question": "What is the rate?"}).json()
    assert found["actions"] == []
    assert found["answer"]["statements"][0]["site"] == {"file": "src/price.ts", "line": 1}
    assert "about this app." in explained[0]


@pytest.mark.parametrize("path", [".env.local", "src/untracked.ts", "../shop/src/price.ts"])
def test_code_git_does_not_track_is_never_sent_to_the_ai(client, explained, path):
    for place in ({"file": path}, {"file": path, "line": 1}):
        assert client.get("/repos/shop/answer", params=place | {"question": "why?"}).status_code == 404
    assert explained == []
