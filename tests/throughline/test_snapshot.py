import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from infra.tool_registry.paths import get_servers_dir
from throughline import api, freeze
from throughline.library import Library
from throughline.live import Live
from throughline.snapshot import Snapshot

pytestmark = pytest.mark.skipif(
    not (get_servers_dir() / "node_modules/typescript").is_dir(), reason="the engine's TypeScript is not installed"
)

SOURCES = {
    "tsconfig.json": '{"compilerOptions": {"strict": true, "jsx": "preserve"}, "include": ["src", "convex"]}',
    "src/price.ts": "export const rate = 2;\n\nexport function price() {\n  return rate * 10;\n}\n",
    "src/page.tsx": 'import { price } from "./price";\nexport const Page = () => <p>{price()}</p>;\n',
    "convex/_generated/api.d.ts": "export declare const api: any;\n",
    "convex/goals.ts": "declare const query: any;\nexport const list = query({});\n",
    "src/a.ts": 'import { api } from "../convex/_generated/api";\nexport const one = [api.goals.list];\n',
    "src/z.ts": 'import { list } from "../convex/goals";\nimport { api } from "../convex/_generated/api";\n'
    "export const two = [api.goals.list, list];\n",
    "outside.ts": 'import { rate } from "./src/price";\nconsole.log(rate);\n',
}


@pytest.fixture
def library(tmp_path: Path) -> Library:
    root = tmp_path / "shop"
    for path, text in SOURCES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    subprocess.run(["git", "init", "-q", root], check=True)
    subprocess.run(["git", "-C", root, "add", "."], check=True)
    (root / ".env.local").write_text("SECRET=1\n")
    library = Library(tmp_path / "home")
    library.add(root, {"nodes": {}, "edges": []})
    return library


def test_the_snapshot_answers_exactly_as_the_live_analysis_does(library, tmp_path):
    freeze.freeze(library, ["shop"], [], tmp_path / "demo.db")
    snapshot = Snapshot(tmp_path / "demo.db")
    saved, live = TestClient(api.create_app(snapshot, snapshot)), TestClient(api.create_app(library, Live()))
    asks = ["/repos", "/repos/shop/files", "/repos/shop/actions", "/repos/shop/file?path=.env.local"]
    asks += [f"/repos/shop/file?path={path}" for path in SOURCES]
    for path in (path for path in SOURCES if path.endswith((".ts", ".tsx"))):
        for line in range(1, len(SOURCES[path].split("\n")) + 2):
            asks += [f"/repos/shop/{kind}?file={path}&line={line}" for kind in ("ripple", "trace")]
    for ask in asks:
        one, other = saved.get(ask), live.get(ask)
        assert (one.status_code, one.json()) == (other.status_code, other.json()), ask
    assert len(saved.get("/repos/shop/ripple?file=src/price.ts&line=1").json()["effects"]) >= 2


def test_examples_are_answered_once_and_then_without_the_ai(library, tmp_path, monkeypatch):
    asked = []

    def explain(prompt, _schema):
        asked.append(prompt)
        return json.dumps({"statements": [{"text": "Two.", "line": 1, "quote": "rate = 2"}], "missing": ""})

    monkeypatch.setattr(api, "explain", explain)
    example = {"repo": "shop", "file": "src/price.ts", "line": 1, "question": "What is the rate?"}
    freeze.freeze(library, ["shop"], [example], tmp_path / "demo.db")
    snapshot = Snapshot(tmp_path / "demo.db")
    site = TestClient(api.create_app(snapshot, snapshot, snapshot.examples()))
    assert site.get("/repos/shop/examples").json() == [
        {"question": "What is the rate?", "file": "src/price.ts", "line": 1}
    ]
    answer = site.get("/repos/shop/answer", params={k: v for k, v in example.items() if k != "repo"}).json()
    assert answer["statements"][0]["text"] == "Two."
    assert len(asked) == 1


def test_with_a_secret_only_our_site_is_answered(library):
    site = TestClient(api.create_app(library, Live(), secret="hush"))
    assert site.get("/repos").status_code == 403
    assert site.get("/repos", headers={"x-throughline-secret": "wrong"}).status_code == 403
    assert site.get("/repos", headers={"x-throughline-secret": "hush"}).status_code == 200
