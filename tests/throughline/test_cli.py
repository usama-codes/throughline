import subprocess
from pathlib import Path

import pytest

from throughline import __main__ as cli
from throughline.library import Library

ANSWER = {
    "targets": ["rate"],
    "effects": [
        {
            "site": {"file": "b.test.ts", "line": 7},
            "distance": 1,
            "reason": "rate is used here",
            "confidence": "likely",
            "test": True,
        }
    ],
    "complete": False,
}


@pytest.fixture
def repo(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("THROUGHLINE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(cli, "analyse", lambda root: {"nodes": {}, "edges": [], "stats": {"files": 3, "seconds": 1.5}})
    root = tmp_path / "shop"
    subprocess.run(["git", "init", "-q", root], check=True)
    return root


def test_add_analyses_and_remembers_a_repo(repo, capsys):
    cli.main(["add", str(repo)])
    assert [r.id for r in Library.default().repos()] == ["shop"]
    assert "Added shop: 3 files in 1.5 s" in capsys.readouterr().out


def test_a_folder_that_is_not_a_repo_is_refused_before_the_slow_part(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "analyse", lambda root: pytest.fail("analysed anyway"))
    with pytest.raises(SystemExit, match="git repo"):
        cli.main(["add", str(tmp_path)])


def test_ripple_prints_each_effect(repo, monkeypatch, capsys):
    cli.main(["add", str(repo)])
    monkeypatch.setattr(cli, "find_ripple", lambda *_: ANSWER)
    cli.main(["ripple", "shop", "a.ts", "4"])
    out = capsys.readouterr().out
    assert "Changing rate (a.ts:4) could affect:" in out
    assert " 1  b.test.ts:7 [test]  rate is used here  (likely)" in out
    assert "There are more" in out


def test_ripple_on_an_unknown_repo_says_how_to_add_it(repo):
    with pytest.raises(SystemExit, match="throughline add"):
        cli.main(["ripple", "nope", "a.ts", "4"])
