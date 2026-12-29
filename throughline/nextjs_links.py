"""Connect `fetch` calls to the Next.js route handlers that answer them.

Start at every `fetch`, work out its address, and while that address depends on
a parameter, step out to the function's callers using the engine's call edges.
A link is "proven" when the code leaves one possible route and method, and
"likely" otherwise. A call that cannot be linked is reported as a gap.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path

from throughline.source import UNKNOWN, Param, Source, Value, decode, fill, part

ROUTE_FILE = re.compile(r"^((?:.*?/)??)(?:src/)?app/((?:.*/)?)route\.(?:ts|js|tsx|jsx)$")
HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
FETCH = {"fetch", "window.fetch", "globalThis.fetch"}
HOLE = "\0"


@dataclass(frozen=True)
class Route:
    app: str  # Folder of the Next.js app, "" for the repo root.
    segments: tuple[str, ...]
    file: str
    handlers: tuple[tuple[str, str], ...]  # (method, graph node)


@dataclass(frozen=True)
class Request:
    """A network call as seen from one function; `via` lists the wrapper lines it goes through."""

    src: str
    file: str
    line: int
    url: Value
    method: Value
    via: tuple[tuple[str, int], ...] = ()
    passed: frozenset[tuple[str, int]] = frozenset()  # Functions already stepped out of.


@dataclass
class Outcome:
    links: list[dict]
    gaps: list[dict]


def link_fetches(repo: Path, graph: dict) -> dict:
    """The links from fetch calls to route handlers in a dumped graph, and the calls left unlinked."""
    linker = _Linker(repo, graph["nodes"], graph["edges"])
    links: dict[tuple, dict] = {}
    gaps: dict[tuple, dict] = {}
    for request in linker.requests():
        outcome = linker.resolve(request)
        for link in outcome.links:
            key = (link["src"], link["dst"], link["site"]["file"], link["site"]["line"])
            if key not in links or link["confidence"] == "likely":
                links[key] = link
        for gap in outcome.gaps:
            gaps[(gap["site"]["file"], gap["site"]["line"], gap["reason"])] = gap
    return {"links": list(links.values()), "gaps": list(gaps.values())}


class _Linker:
    def __init__(self, repo: Path, nodes: dict[str, dict], edges: list[dict]):
        self.repo, self.nodes = repo, nodes
        self.sources: dict[str, Source] = {}
        self.by_file: dict[str, list[str]] = defaultdict(list)
        for name, node in nodes.items():
            self.by_file[node["file"]].append(name)
        self.callers: dict[str, list[dict]] = defaultdict(list)
        for edge in edges:
            self.callers[edge["dst"]].append(edge)
        self.routes = self._routes()
        self.rewritten = {app for app in {r.app for r in self.routes} if self._rewrites(app)}

    def requests(self) -> list[Request]:
        found = []
        for file in sorted(self.by_file):
            if not re.search(r"\.(ts|tsx|js|jsx)$", file) or b"fetch" not in (self.repo / file).read_bytes():
                continue
            source = self._source(file)
            for call in source.nodes("call_expression"):
                callee = part(call, "function")
                arguments = part(call, "arguments")
                if decode(callee) not in FETCH or arguments.type != "arguments" or not arguments.named_children:
                    continue
                given = [a for a in arguments.named_children if a.type != "comment"]
                line = callee.start_point[0] + 1
                urls, methods = source.text(given[0]), source.options(given[1] if len(given) > 1 else None)
                found += [Request(self._owner(file, line), file, line, u, m) for u, m in product(urls, methods)]
        return found

    def resolve(self, request: Request) -> Outcome:
        """Link *request* where it is made if its own code settles the route, else from each caller."""
        params = [p for p in request.url + request.method if isinstance(p, Param)]
        here = self._match(request)
        if not params:
            return here
        inner = max(params, key=lambda p: p.function)
        function = self._function_node(inner)
        key = (inner.file, inner.function)
        if function is None:
            return self.resolve(self._fill(request, [p for p in params if (p.file, p.function) == key]))
        outcomes = []
        if key not in request.passed:
            outcomes = [self.resolve(r) for r in self._from_callers(request, function, key)]
        if not outcomes:
            if here.links:
                return here
            reason = f"no call to {function.split('.')[-1]} was found, so its address is unknown"
            return Outcome([], [self._gap(request, reason)])
        links = [link for o in outcomes for link in o.links]
        gaps = [gap for o in outcomes for gap in o.gaps]
        if here.links and not gaps and {x["dst"] for x in links} == {x["dst"] for x in here.links}:
            return here
        return Outcome(links, gaps)

    def _from_callers(self, request: Request, function: str, key: tuple[str, int]) -> list[Request]:
        params = [p for p in dict.fromkeys(request.url + request.method) if isinstance(p, Param)]
        params = [p for p in params if (p.file, p.function) == key]
        found = []
        for edge in self.callers[function]:
            for site in edge["sites"]:
                file = site.get("file") or self.nodes[edge["src"]]["file"]
                source = self._source(file)
                call = source.call_at(site["line"], site["column"])
                if edge["src"] == function:
                    continue
                values = [source.argument(call, p, self._source(p.file)) if call else [(UNKNOWN,)] for p in params]
                for chosen in product(*values):
                    outer = replace(
                        request,
                        src=edge["src"],
                        file=file,
                        line=site["line"],
                        via=((request.file, request.line), *request.via),
                        passed=request.passed | {key},
                    )
                    given = dict(zip(params, chosen))
                    outer = replace(
                        outer, url=fill(request.url, given, True), method=fill(request.method, given, False)
                    )
                    found.append(outer)
        return found

    def _fill(self, request: Request, params: list[Param]) -> Request:
        unknown: dict[Param, Value] = {p: (UNKNOWN,) for p in params}
        return replace(request, url=fill(request.url, unknown, True), method=fill(request.method, unknown, False))

    def _match(self, request: Request) -> Outcome:
        """Match an address to routes, treating whatever is still unknown as a hole."""
        doubts = []
        parts = [p if isinstance(p, str) else HOLE for p in request.url]
        if parts and parts[0] == HOLE and len(parts) > 1 and parts[1].startswith("/"):
            parts = parts[1:]
            doubts.append("the host is not known")
        address = re.split(r"[?#]", "".join(parts))[0]
        if re.match(r"[a-zA-Z][\w+.-]*:|//", address):
            return Outcome([], [])
        if not address.startswith("/"):
            return Outcome([], [self._gap(request, "the address cannot be read from the code")])
        segments = [s for s in address.split("/") if s]
        shown = "/" + "/".join(s.replace(HOLE, "{…}") for s in segments)
        if any(HOLE in s and s != HOLE for s in segments):
            doubts.append("part of the address is unknown")

        routes = self._candidates(request.file, segments)
        if not routes:
            return Outcome([], [self._gap(request, f"no route matches {shown}")])
        if len(routes) > 1:
            doubts.append(f"{len(routes)} routes could match")
        if any(r.app in self.rewritten for r in routes):
            doubts.append("next.config changes addresses")

        written = [p for p in request.method if isinstance(p, str)]
        if request.method and not isinstance(request.method[-1], str):
            doubts.append("the method could be changed by options that are not known")
        method = written[-1].upper() if written else None if request.method else "GET"
        links, missing = [], []
        for route in routes:
            handlers = [(m, node) for m, node in route.handlers if method in (None, m)]
            if not handlers:
                missing.append(self._gap(request, f"{shown} has no {method} handler"))
            for handler_method, node in handlers:
                reason = f"{handler_method} {shown} is answered by {route.file}"
                links.append(
                    {
                        "src": request.src,
                        "dst": node,
                        "kind": "http",
                        "confidence": "likely" if doubts else "proven",
                        "method": handler_method,
                        "path": shown,
                        "site": {"file": request.file, "line": request.line},
                        "via": [{"file": f, "line": n} for f, n in request.via],
                        "reason": reason + (f", but {' and '.join(doubts)}" if doubts else ""),
                    }
                )
        return Outcome(links, [] if links else missing[:1])

    def _candidates(self, caller: str, segments: list[str]) -> list[Route]:
        """The routes Next.js could pick: a fixed name beats [id], which beats [...rest]."""
        apps = [app for app in {r.app for r in self.routes} if caller.startswith(app)]
        app = max(apps, key=len) if apps else None
        routes = [r for r in self.routes if app in (None, r.app) and _fits(r.segments, segments)]
        for i, segment in enumerate(segments):
            fixed = [r for r in routes if _rank(r, i) == 0]
            open_ = [r for r in routes if _rank(r, i) > 0]
            best = min((_rank(r, i) for r in open_), default=0)
            open_ = [r for r in open_ if _rank(r, i) == best]
            routes = fixed if fixed and HOLE not in segment else fixed + open_
        return routes

    def _routes(self) -> list[Route]:
        routes = []
        for file, names in self.by_file.items():
            match = ROUTE_FILE.match(file)
            if not match:
                continue
            segments = tuple(s for s in match[2].split("/") if s and not re.match(r"\(.*\)$|@", s))
            handlers = [(m, n) for n in names for m in HTTP_METHODS if n.endswith(f".route.{m}")]
            routes.append(Route(match[1], segments, file, tuple(handlers)))
        return routes

    def _rewrites(self, app: str) -> bool:
        configs = (self.repo / app).glob("next.config.*")
        return any(re.search(r"\b(rewrites|basePath)\b", c.read_text(errors="replace")) for c in configs)

    def _function_node(self, param: Param) -> str | None:
        """The graph node of the function *param* belongs to; None for an unnamed callback."""
        function = self._source(param.file).function_at(param.function)
        start, end = function.start_point[0] + 1, function.end_point[0] + 1
        named = function.child_by_field_name("name")
        if named is None and function.parent and function.parent.type == "variable_declarator":
            named = function.parent.child_by_field_name("name")
        for name in self.by_file[param.file]:
            node = self.nodes[name]
            if named is not None and name.split(".")[-1] == decode(named):
                if node["start"] <= start and end <= node["end"]:
                    return name
        return None

    def _owner(self, file: str, line: int) -> str:
        """The innermost function around a line, or the file itself."""
        around = [
            (node["end"] - node["start"], name)
            for name in self.by_file[file]
            if (node := self.nodes[name])["type"] in ("FUNCTION", "METHOD") and node["start"] <= line <= node["end"]
        ]
        return min(around)[1] if around else file

    def _source(self, file: str) -> Source:
        if file not in self.sources:
            self.sources[file] = Source(self.repo, file)
        return self.sources[file]

    @staticmethod
    def _gap(request: Request, reason: str) -> dict:
        return {"src": request.src, "site": {"file": request.file, "line": request.line}, "reason": reason}


def _fits(route: tuple[str, ...], address: list[str]) -> bool:
    if route and route[0].startswith("[[..."):
        return True
    if not route or not address:
        return not route and not address
    if route[0].startswith("[..."):
        return True
    if not route[0].startswith("["):
        pattern = ".*".join(re.escape(piece) for piece in address[0].split(HOLE))
        if not re.fullmatch(pattern, route[0]):
            return False
    return _fits(route[1:], address[1:])


def _rank(route: Route, i: int) -> int:
    segment = route.segments[min(i, len(route.segments) - 1)]
    return 0 if not segment.startswith("[") else 2 if "..." in segment else 1
