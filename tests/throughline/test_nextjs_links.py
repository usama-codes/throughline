from pathlib import Path

import pytest

from throughline.nextjs_links import link_fetches

ITEMS = "src/app/api/items/route.ts"
ITEM = "src/app/api/items/[id]/route.ts"
PAGE = "src/app/page.tsx"

WRAPPER = """class ApiClient {
  async request(endpoint: string, options: RequestInit = {}) {
    return fetch(`/api${endpoint}`, { ...options, headers: {} });
  }
  async get<T>(endpoint: string) {
    return this.request<T>(endpoint, { method: "GET" });
  }
  async post(endpoint: string, body: unknown) {
    return this.request(endpoint, { method: "POST", body: JSON.stringify(body) });
  }
  async remove(endpoint: string, extra?: RequestInit) {
    return this.request(endpoint, { method: "DELETE", ...(extra || {}) });
  }
}
export const api = new ApiClient();
"""
WRAPPER_FILE = "src/lib/api.ts"


class Repo:
    """A small repo on disk plus the graph the engine would report for it."""

    def __init__(self, root: Path):
        self.root = root
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    def file(self, path: str, source: str) -> "Repo":
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)
        return self

    def node(self, name: str, path: str, first: str, last: str | None = None, type: str = "FUNCTION") -> "Repo":
        """A node running from the line holding *first* to the line holding *last*, or the end of the file."""
        lines = (self.root / path).read_text().split("\n")
        start = next(i for i, line in enumerate(lines, 1) if first in line)
        end = next(i for i, line in enumerate(lines, 1) if i >= start and last in line) if last else len(lines)
        self.nodes[name] = {"file": path, "start": start, "end": end, "type": type}
        return self

    def call(self, src: str, dst: str, needle: str, name: str) -> "Repo":
        """A call edge at *name* inside the first line of *src* holding *needle*."""
        node = self.nodes[src]
        lines = (self.root / node["file"]).read_text().split("\n")
        line = next(i for i in range(node["start"], node["end"] + 1) if needle in lines[i - 1])
        column = lines[line - 1].index(name, lines[line - 1].index(needle)) + 1
        site = {"file": node["file"], "line": line, "column": column}
        self.edges.append({"src": src, "dst": dst, "sites": [site]})
        return self

    def route(self, path: str, methods: str = "GET POST") -> "Repo":
        self.file(path, "\n".join(f"export async function {m}() {{}}" for m in methods.split()))
        base = path.removesuffix(".ts").replace("/", ".")
        for m in methods.split():
            self.node(f"{base}.{m}", path, f"function {m}(", f"function {m}(")
        return self

    def page(self, body: str, path: str = PAGE, name: str = "Page") -> "Repo":
        return self.file(path, f"export function Page(props: any) {{\n{body}\n}}\n").node(name, path, "function Page")

    def wrapper(self) -> "Repo":
        self.file(WRAPPER_FILE, WRAPPER)
        for name in ("request", "get", "post", "remove"):
            self.node(f"api.{name}", WRAPPER_FILE, f"async {name}", "  }", "METHOD")
        for name in ("get", "post", "remove"):
            self.call(f"api.{name}", "api.request", "this.request", "request")
        return self

    def links(self) -> list[tuple[str, str, str]]:
        """(caller, handler, confidence) for each link found."""
        found = link_fetches(self.root, {"nodes": self.nodes, "edges": self.edges})
        return sorted((x["src"], x["dst"].replace("src.app.api.", ""), x["confidence"]) for x in found["links"])

    def gaps(self) -> list[str]:
        return [g["reason"] for g in link_fetches(self.root, {"nodes": self.nodes, "edges": self.edges})["gaps"]]


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_plain_fetch_reaches_the_get_handler(repo):
    repo.route(ITEMS).page('fetch("/api/items");')
    assert repo.links() == [("Page", "items.route.GET", "proven")]
    assert repo.gaps() == []


def test_link_says_where_the_call_is_and_why(repo):
    repo.route(ITEMS).page('fetch("/api/items");')
    link = link_fetches(repo.root, {"nodes": repo.nodes, "edges": repo.edges})["links"][0]
    assert link["site"] == {"file": PAGE, "line": 2}
    assert (link["method"], link["path"]) == ("GET", "/api/items")
    assert link["reason"]


def test_the_method_option_picks_the_handler(repo):
    repo.route(ITEMS).page('fetch("/api/items", { method: "POST" });')
    assert repo.links() == [("Page", "items.route.POST", "proven")]


def test_a_value_in_the_address_fills_a_dynamic_segment(repo):
    repo.route(ITEMS).route(ITEM).page("fetch(`/api/items/${props.id}`);")
    assert repo.links() == [("Page", "items.[id].route.GET", "proven")]


def test_a_value_that_could_match_two_routes_is_only_likely(repo):
    repo.route(ITEM).route("src/app/api/items/mine/route.ts").page("fetch(`/api/items/${props.id}`);")
    assert repo.links() == [
        ("Page", "items.[id].route.GET", "likely"),
        ("Page", "items.mine.route.GET", "likely"),
    ]


def test_a_fixed_route_beats_a_dynamic_one(repo):
    repo.route(ITEM).route("src/app/api/items/mine/route.ts").page('fetch("/api/items/mine");')
    assert repo.links() == [("Page", "items.mine.route.GET", "proven")]


def test_query_string_is_ignored(repo):
    repo.route(ITEMS).page('let url = "/api/items?";\nif (props.q) url += `q=${props.q}&`;\nfetch(url);')
    assert repo.links() == [("Page", "items.route.GET", "proven")]


def test_a_choice_between_addresses_links_to_both(repo):
    repo.route(ITEMS).route("src/app/api/users/route.ts")
    repo.page('const url = props.a ? "/api/items" : "/api/users";\nfetch(url);')
    assert repo.links() == [("Page", "items.route.GET", "proven"), ("Page", "users.route.GET", "proven")]


def test_joined_strings_and_constants(repo):
    repo.route(ITEMS).file(PAGE, 'const BASE = "/api";\nfunction Page() {\n  fetch(BASE + "/items");\n}\n')
    repo.node("Page", PAGE, "function Page")
    assert repo.links() == [("Page", "items.route.GET", "proven")]


def test_unknown_text_glued_to_a_name_is_only_likely(repo):
    repo.route(ITEMS).page("fetch(`/api/items${props.query}`);")
    assert repo.links() == [("Page", "items.route.GET", "likely")]


def test_an_unknown_host_is_only_likely(repo):
    repo.route(ITEMS).page("fetch(`${process.env.HOST}/api/items`);")
    assert repo.links() == [("Page", "items.route.GET", "likely")]


def test_wrapper_calls_link_the_page_not_the_wrapper(repo):
    repo.route(ITEMS).wrapper().page('api.get<{ a: string }>("/items");\napi.post("/items", {});')
    repo.call("Page", "api.get", "api.get", "get").call("Page", "api.post", "api.post", "post")
    assert repo.links() == [("Page", "items.route.GET", "proven"), ("Page", "items.route.POST", "proven")]
    assert repo.gaps() == ["no call to remove was found, so its address is unknown"]


def test_wrapper_link_lists_the_steps_in_between(repo):
    repo.route(ITEMS).wrapper().page('api.get("/items");').call("Page", "api.get", "api.get", "get")
    link = link_fetches(repo.root, {"nodes": repo.nodes, "edges": repo.edges})["links"][0]
    assert link["via"] == [{"file": WRAPPER_FILE, "line": 6}, {"file": WRAPPER_FILE, "line": 3}]


def test_extra_options_without_a_method_keep_the_wrappers_method(repo):
    repo.route(ITEMS, "GET DELETE").wrapper().page('api.remove("/items", { body: "x" });')
    repo.call("Page", "api.remove", "api.remove", "remove")
    assert repo.links() == [("Page", "items.route.DELETE", "proven")]


def test_unknown_extra_options_make_the_method_only_likely(repo):
    repo.route(ITEMS, "GET DELETE").wrapper().page('api.remove("/items", props.extra);')
    repo.call("Page", "api.remove", "api.remove", "remove")
    assert repo.links() == [("Page", "items.route.DELETE", "likely")]


def test_a_helper_with_its_own_route_is_the_caller(repo):
    """`loadItem(id)` makes the request; the page only calls loadItem, which the graph already shows."""
    repo.route(ITEM).file(
        PAGE, "function loadItem(id) {\n  fetch(`/api/items/${id}`);\n}\nfunction Page() {\n  loadItem(3);\n}\n"
    )
    repo.node("loadItem", PAGE, "function loadItem", "}").node("Page", PAGE, "function Page")
    repo.call("Page", "loadItem", "loadItem(3)", "loadItem")
    assert repo.links() == [("loadItem", "items.[id].route.GET", "proven")]


def test_each_app_calls_its_own_routes(repo):
    """The page's app decides, even when both apps share one wrapper."""
    old = "frontend/src/app"
    repo.route(ITEMS).route(f"{old}/api/items/route.ts").wrapper()
    repo.page('api.get("/items");', f"{old}/page.tsx", "OldPage").page('api.get("/items");')
    repo.call("OldPage", "api.get", "api.get", "get").call("Page", "api.get", "api.get", "get")
    assert repo.links() == [
        ("OldPage", "frontend.items.route.GET", "proven"),
        ("Page", "items.route.GET", "proven"),
    ]


def test_route_groups_are_not_part_of_the_address(repo):
    repo.route("app/(shop)/api/items/route.ts").page('fetch("/api/items");', "app/page.tsx")
    assert repo.links() == [("Page", "app.(shop).api.items.route.GET", "proven")]


def test_catch_all_routes_match_the_rest_of_the_address(repo):
    repo.route("src/app/api/files/[...path]/route.ts").page('fetch("/api/files/a/b");')
    assert repo.links() == [("Page", "files.[...path].route.GET", "proven")]


def test_a_missing_route_is_a_gap(repo):
    repo.route(ITEMS).page('fetch("/api/nope");')
    assert repo.links() == []
    assert repo.gaps() == ["no route matches /api/nope"]


def test_a_missing_method_is_a_gap(repo):
    repo.route(ITEMS, "GET").page('fetch("/api/items", { method: "PUT" });')
    assert repo.links() == []
    assert repo.gaps() == ["/api/items has no PUT handler"]


def test_an_unreadable_address_is_a_gap(repo):
    repo.route(ITEMS).page("fetch(props.url);")
    assert repo.links() == []
    assert repo.gaps() == ["the address cannot be read from the code"]


def test_other_websites_are_neither_links_nor_gaps(repo):
    repo.route(ITEMS).page("fetch(`https://example.com/api/items?k=${props.k}`);")
    assert repo.links() == []
    assert repo.gaps() == []


def test_a_callback_parameter_is_just_an_unknown_value(repo):
    repo.route(ITEM).page("props.ids.map((id) => fetch(`/api/items/${id}`));")
    assert repo.links() == [("Page", "items.[id].route.GET", "proven")]


def test_rewritten_addresses_are_only_likely(repo):
    repo.route(ITEMS).page('fetch("/api/items");').file(
        "next.config.ts", "export default { rewrites: async () => [] };"
    )
    assert repo.links() == [("Page", "items.route.GET", "likely")]


def test_a_wrapper_that_calls_itself_does_not_loop(repo):
    repo.route(ITEMS).file(PAGE, "function again(url) {\n  fetch(url);\n  again(url);\n}\n").node(
        "again", PAGE, "function again"
    )
    repo.call("again", "again", "again(url);", "again")
    assert repo.links() == []


def test_an_unknown_method_is_only_likely(repo):
    repo.route(ITEMS).page('fetch("/api/items", props.options);')
    assert repo.links() == [("Page", "items.route.GET", "likely"), ("Page", "items.route.POST", "likely")]


def test_a_choice_between_methods_links_to_both(repo):
    repo.route(ITEMS).page('fetch("/api/items", { method: props.a ? "POST" : "GET" });')
    assert repo.links() == [("Page", "items.route.GET", "proven"), ("Page", "items.route.POST", "proven")]


def test_a_shadowed_name_uses_the_nearest_value(repo):
    repo.route(ITEMS).file(
        PAGE, 'const url = "/api/nope";\nfunction Page() {\n  const url = "/api/items";\n  fetch(url);\n}\n'
    )
    repo.node("Page", PAGE, "function Page")
    assert repo.links() == [("Page", "items.route.GET", "proven")]


def test_a_wrapper_nobody_calls_is_a_gap(repo):
    repo.route(ITEMS).file(PAGE, "function load(url) {\n  fetch(url);\n}\n").node("load", PAGE, "function load")
    assert repo.gaps() == ["no call to load was found, so its address is unknown"]
