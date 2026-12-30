from pathlib import Path

import pytest

from infra.tool_registry.paths import get_servers_dir
from throughline.trace import find_actions, find_trace, gather_facts

pytestmark = pytest.mark.skipif(
    not (get_servers_dir() / "node_modules/typescript").is_dir(), reason="the engine's TypeScript is not installed"
)

CONFIG = '{"compilerOptions": {"strict": true, "jsx": "preserve", "module": "esnext", "moduleResolution": "bundler"}}'
API = "export declare const api: any;\nexport declare const internal: any;\n"
SERVER = """import { mutation } from "./server";
export const create = mutation({
  args: {},
  handler: async (ctx: any, args: any) => {
    if (!args.name) throw new Error("empty");
    return await ctx.db.insert("goals", args);
  },
});
"""
HOOK = """import { useCallback } from "react";
import { api } from "./convex/_generated/api";
declare const useMutation: any;
interface Goals { createGoal: (name: string) => Promise<void>; other: () => void }
export function useGoals(): Goals {
  const create = useMutation(api.goals.create);
  const createGoal = useCallback(async (name: string) => {
    await create({ name });
  }, [create]);
  const other = () => {};
  return { createGoal, other };
}
"""


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.nodes: dict[str, dict] = {}
        self.file("tsconfig.json", CONFIG)
        self.file(
            "node_modules/ctx/index.d.ts",
            "export interface GenericDatabaseWriter { insert(table: string, value: object): Promise<void> }\n"
            "export declare const ctx: { db: GenericDatabaseWriter };\n",
        )
        self.file("node_modules/react/index.d.ts", "export function useCallback<T>(f: T, d: any): T;\n")
        self.file("convex/_generated/api.d.ts", API)
        self.file("convex/server.ts", "export declare const mutation: any;\nexport declare const action: any;\n")

    def file(self, path: str, source: str) -> "Repo":
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)
        if path.endswith((".ts", ".tsx")) and "node_modules" not in path and "_generated" not in path:
            self.nodes[path] = {"file": path, "start": 1, "end": source.count("\n") + 1, "type": "MODULE"}
        return self

    def handler(self, path: str, method: str) -> "Repo":
        self.nodes[f"{path.removesuffix('.ts')}.{method}".replace("/", ".")] = self.nodes[path] | {"type": "FUNCTION"}
        return self

    def graph(self) -> dict:
        return {"nodes": self.nodes, "edges": []}

    def result(self, file: str, needle: str) -> dict:
        lines = (self.root / file).read_text().split("\n")
        line = next(i for i, text in enumerate(lines, 1) if needle in text)
        return find_trace(self.root, gather_facts(self.root, self.graph()), file, line)

    def steps(self, file: str, needle: str) -> list[tuple[int, str]]:
        return [(s["depth"], s["title"]) for s in self.result(file, needle)["steps"]]

    def actions(self) -> list[dict]:
        return find_actions(self.root, gather_facts(self.root, self.graph()))["actions"]


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def goals(repo: Repo, body: str) -> Repo:
    repo.file("convex/goals.ts", SERVER).file("hook.ts", HOOK)
    return repo.file(
        "page.tsx",
        'import { useGoals } from "./hook";\nexport function Page() {\n  const { createGoal, other } = useGoals();\n'
        f"  const save = async () => {{\n{body}\n  }};\n"
        "  return <button onClick={save}>Save goal</button>;\n}\n",
    )


def test_a_convex_call_is_followed_from_the_page_to_the_table(repo):
    goals(repo, '    await createGoal("x");')
    assert repo.steps("page.tsx", "const save") == [
        (0, "save runs"),
        (1, "createGoal runs"),
        (2, "Runs goals.create on Convex"),
        (3, "Adds to goals"),
    ]


def test_each_step_says_where_it_is_and_what_it_opens(repo):
    goals(repo, '    await createGoal("x");')
    start, call, network, database = repo.result("page.tsx", "const save")["steps"]
    assert start["site"] == {"file": "page.tsx", "line": 4}
    assert call["site"] == {"file": "page.tsx", "line": 5}
    assert call["to"] == {"file": "hook.ts", "line": 7}
    assert (network["kind"], network["site"]) == ("network", {"file": "hook.ts", "line": 8})
    assert network["to"] == {"file": "convex/goals.ts", "line": 4}
    assert (database["kind"], database["site"]) == ("database", {"file": "convex/goals.ts", "line": 6})
    assert {s["confidence"] for s in (start, call, network, database)} == {"proven"}


def test_calls_that_reach_nothing_are_only_counted(repo):
    goals(repo, '    other();\n    await createGoal("x");\n    other();')
    result = repo.result("page.tsx", "const save")
    assert [s["title"] for s in result["steps"]][:2] == ["save runs", "createGoal runs"]
    assert result["left_out"] == 2


def test_a_step_inside_a_condition_says_so(repo):
    """Why: listing both branches as if they always run would invent a flow."""
    goals(repo, '    if (name) {\n      other();\n    } else {\n      await createGoal("x");\n    }')
    assert repo.result("page.tsx", "const save")["steps"][1]["when"] == ["not: name"]


def test_a_step_that_only_runs_on_failure_says_so(repo):
    goals(repo, '    try {\n      other();\n    } catch {\n      await createGoal("x");\n    }')
    assert repo.result("page.tsx", "const save")["steps"][1]["when"] == ["something fails"]


def test_a_short_circuit_is_a_condition(repo):
    goals(repo, '    ready && createGoal("x");')
    assert repo.result("page.tsx", "const save")["steps"][1]["when"] == ["ready"]


def test_a_function_written_inside_a_call_runs_there(repo):
    goals(repo, "    names.forEach(async (n) => {\n      await createGoal(n);\n    });")
    assert (1, "createGoal runs") in repo.steps("page.tsx", "const save")


def test_a_function_that_is_only_defined_does_not_run(repo):
    goals(repo, '    const later = () => createGoal("x");')
    assert repo.steps("page.tsx", "const save") == [(0, "save runs")]


def test_steps_come_in_the_order_they_run(repo):
    repo.file(
        "a.ts",
        ""
        'import { ctx } from "ctx";\nasync function first() { return ctx.db.insert("a", {}); }\n'
        'async function second(x: any) { return ctx.db.insert("b", {}); }\n'
        "export async function go() {\n  await second(await first());\n}\n",
    )
    assert [title for _, title in repo.steps("a.ts", "function go")] == [
        "go runs",
        "first runs",
        "Adds to a",
        "second runs",
        "Adds to b",
    ]


def test_functions_that_call_each_other_end(repo):
    repo.file(
        "a.ts",
        ""
        'import { ctx } from "ctx";\nexport function ping() {\n  ctx.db.insert("a", {});\n  pong();\n}\nfunction pong() {\n  ping();\n}\n',
    )
    assert repo.steps("a.ts", "function ping") == [(0, "ping runs"), (1, "Adds to a")]


def test_a_convex_function_running_another_is_followed(repo):
    repo.file("convex/goals.ts", SERVER)
    repo.file(
        "convex/jobs.ts",
        'import { action } from "./server";\nimport { internal } from "./_generated/api";\n'
        "export const nightly = action({\n  handler: async (ctx: any) => {\n"
        "    await ctx.runMutation(internal.goals.create, {});\n"
        "    await ctx.scheduler.runAfter(0, internal.goals.create, {});\n  },\n});\n",
    )
    result = repo.result("convex/jobs.ts", "export const nightly")
    assert [(s["title"], s["when"]) for s in result["steps"]] == [
        ("nightly runs", []),
        ("Runs goals.create on Convex", []),
        ("Adds to goals", []),
        ("Runs goals.create on Convex", ["later, on a schedule"]),
        ("Adds to goals", []),
    ]


def test_a_fetch_is_followed_into_its_route(repo):
    repo.file(
        "app/api/items/route.ts",
        'import { ctx } from "ctx";\nexport async function POST(request: Request) {\n'
        '  await ctx.db.insert("items", {});\n  return Response.json({});\n}\n',
    ).handler("app/api/items/route.ts", "POST")
    repo.file("app/page.tsx", 'export function send() {\n  return fetch("/api/items", { method: "POST" });\n}\n')
    assert repo.steps("app/page.tsx", "function send") == [
        (0, "send runs"),
        (1, "Sends POST /api/items"),
        (2, "Adds to items"),
    ]


def test_a_request_with_no_known_route_is_a_gap(repo):
    repo.file("app/page.tsx", "export function send(url: string) {\n  return fetch(url);\n}\n")
    (_, gap) = repo.result("app/page.tsx", "function send")["steps"]
    assert (gap["kind"], gap["site"]["line"]) == ("gap", 2)


def test_a_function_passed_in_is_a_gap_not_a_guess(repo):
    repo.file("a.ts", "export function run(onDone: () => void) {\n  onDone();\n}\n")
    (_, gap) = repo.result("a.ts", "function run")["steps"]
    assert gap["kind"] == "gap"
    assert gap["title"] == "onDone is passed in, so what it runs is not known here"


def test_a_function_from_react_context_is_found(repo):
    repo.file(
        "auth.tsx",
        'import { createContext, useContext } from "react";\nimport { ctx } from "ctx";\n'
        "const Auth = createContext<{ login: () => void } | null>(null);\n"
        "export function Provider({ children }: any) {\n"
        '  const login = () => { ctx.db.insert("sessions", {}); };\n'
        "  return <Auth.Provider value={{ login }}>{children}</Auth.Provider>;\n}\n"
        "export function useAuth() {\n  const value = useContext(Auth);\n"
        '  if (!value) throw new Error("no provider");\n  return value;\n}\n',
    )
    repo.file(
        "node_modules/react/index.d.ts",
        "export function useContext<T>(c: any): T;\nexport function createContext<T>(v: T): any;\n",
    )
    repo.file(
        "page.tsx",
        'import { useAuth } from "./auth";\nexport function Page() {\n  const { login } = useAuth();\n'
        "  const go = () => login();\n  return <a onClick={go}>Sign in</a>;\n}\n",
    )
    assert repo.steps("page.tsx", "const go") == [(0, "go runs"), (1, "login runs"), (2, "Adds to sessions")]


def test_a_line_with_no_function_has_no_trace(repo):
    repo.file("a.ts", "export const a = 1;\n")
    assert repo.result("a.ts", "const a")["steps"] == []


def test_actions_are_what_a_person_can_do_and_what_it_reaches(repo):
    goals(repo, '    await createGoal("x");')
    (action,) = [a for a in repo.actions() if a["trigger"] == "onClick"]
    assert (action["name"], action["label"], action["component"]) == ("save", "Save goal", "Page")
    assert action["site"] == {"file": "page.tsx", "line": 4}
    assert action["reaches"] == ["Runs goals.create on Convex", "Adds to goals"]


def test_actions_leave_out_handlers_that_reach_nothing(repo):
    goals(repo, "    other();")
    assert [a for a in repo.actions() if a["trigger"] == "onClick"] == []


def test_server_functions_nothing_on_screen_reaches_are_actions_too(repo):
    repo.file("convex/goals.ts", SERVER)
    (action,) = repo.actions()
    assert (action["name"], action["trigger"], action["site"]) == (
        "goals.create",
        "server",
        {"file": "convex/goals.ts", "line": 2},
    )


@pytest.mark.parametrize("name", ["loose.goals.create", "(api as any).goals.create"])
def test_a_renamed_convex_api_is_still_recognised(repo, name):
    """Why: `const typedApi = api as any` is a common way around Convex's deep types."""
    repo.file("convex/goals.ts", SERVER)
    repo.file(
        "page.tsx",
        'import { api } from "./convex/_generated/api";\ndeclare const useMutation: any;\n'
        f"export function Page() {{\n  const loose = api as any;\n  const create = useMutation({name});\n"
        "  const save = () => create({});\n  return <button onClick={save} />;\n}\n",
    )
    assert repo.steps("page.tsx", "const save") == [
        (0, "save runs"),
        (1, "Runs goals.create on Convex"),
        (2, "Adds to goals"),
    ]


def test_a_layout_runs_for_every_page_inside_it(repo):
    repo.file("convex/goals.ts", SERVER)
    repo.file(
        "app/(main)/shop/layout.tsx",
        'import { api } from "../../../convex/_generated/api";\ndeclare const useQuery: any;\n'
        "export default function Layout() {\n  useQuery(api.goals.create);\n  return null;\n}\n",
    )
    assert [a["name"] for a in repo.actions()] == ["Open any page under /shop"]


def test_a_convex_query_that_can_be_skipped_is_conditional(repo):
    repo.file("convex/goals.ts", SERVER)
    repo.file(
        "page.tsx",
        'import { api } from "./convex/_generated/api";\ndeclare const useQuery: any;\n'
        'export function Page({ id }: any) {\n  useQuery(id ? api.goals.create : "skip", {});\n  return null;\n}\n',
    )
    step = repo.result("page.tsx", "function Page")["steps"][1]
    assert (step["title"], step["when"]) == ("Runs goals.create on Convex", ["id"])


def test_a_function_run_on_the_spot_is_not_a_step_of_its_own(repo):
    goals(repo, '    if (name) (async () => { if (ready) await createGoal("x"); })();')
    step = repo.result("page.tsx", "const save")["steps"][1]
    assert (step["title"], step["when"]) == ("createGoal runs", ["name", "ready"])


FORM = (
    'import { useForm } from "forms";\nimport { ctx } from "ctx";\nexport default function Page() {\n'
    "  const { handleSubmit } = useForm();\n"
    '  async function onSubmit() {\n    ctx.db.insert("a", {});\n  }\n'
    "  return <form onSubmit={handleSubmit(onSubmit)}><button>Save</button></form>;\n}\n"
)


def test_opening_a_page_does_not_submit_its_form(repo):
    """Why: `handleSubmit(onSubmit)` is a call made while the page is drawn, but it only prepares the handler."""
    repo.file(
        "node_modules/forms/index.d.ts", "export function useForm(): { handleSubmit(f: () => any): () => void };\n"
    )
    repo.file("app/page.tsx", FORM)
    assert repo.steps("app/page.tsx", "function Page") == [(0, "Page runs")]
    (action,) = repo.actions()
    assert (action["name"], action["trigger"], action["reaches"]) == ("onSubmit", "onSubmit", ["Adds to a"])


@pytest.mark.parametrize(("call", "confidence"), [("list.forEach", "proven"), ("outside", "likely")])
def test_a_function_given_to_unknown_code_only_likely_runs(repo, call, confidence):
    repo.file(
        "a.ts",
        'import { ctx } from "ctx";\ndeclare const list: any;\ndeclare const outside: any;\n'
        f'export function go() {{\n  {call}(() => ctx.db.insert("a", {{}}));\n}}\n',
    )
    assert repo.result("a.ts", "function go")["steps"][1]["confidence"] == confidence


def test_an_action_names_the_pages_that_can_show_it(repo):
    """Why: the map of a repo joins pages to tables, and most buttons are in components, not in the page itself."""
    goals(repo, '    await createGoal("x");')
    repo.file("list.tsx", 'import { Page as Form } from "./page";\nexport const List = () => <Form />;\n')
    repo.file("app/goals/page.tsx", 'import { List } from "../../list";\nexport default () => <List />;\n')
    repo.file("app/about/page.tsx", 'import type { List } from "../../list";\nexport default () => null;\n')
    (action,) = [a for a in repo.actions() if a["trigger"] == "onClick"]
    assert action["pages"] == ["app/goals/page.tsx"]


def test_a_page_does_not_take_over_the_actions_of_a_page_it_imports(repo):
    goals(repo, '    await createGoal("x");')
    repo.file("app/one/page.tsx", 'import { Page } from "../../page";\nexport default () => <Page />;\n')
    repo.file("app/two/page.tsx", 'import One from "../one/page";\nexport const x = One;\nexport default () => null;\n')
    (action,) = [a for a in repo.actions() if a["trigger"] == "onClick"]
    assert action["pages"] == ["app/one/page.tsx"]


def test_an_action_says_which_tables_it_reads_and_which_it_changes(repo):
    repo.file("node_modules/ctx/index.d.ts", "").file("convex/goals.ts", SERVER)
    repo.file(
        "app/page.tsx",
        'import { api } from "../convex/_generated/api";\ndeclare const useQuery: any;\n'
        "export default function Page() {\n  useQuery(api.goals.create);\n  return null;\n}\n",
    )
    (action,) = repo.actions()
    assert (action["pages"], action["tables"]) == (["app/page.tsx"], [{"name": "goals", "changes": True}])
