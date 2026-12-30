from pathlib import Path

import pytest

from infra.tool_registry.paths import get_servers_dir
from throughline.ripple import find_ripple

pytestmark = pytest.mark.skipif(
    not (get_servers_dir() / "node_modules/typescript").is_dir(), reason="the engine's TypeScript is not installed"
)

CONFIG = '{"compilerOptions": {"strict": true, "jsx": "preserve", "module": "esnext", "moduleResolution": "bundler"}}'


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.nodes: dict[str, dict] = {}
        self.file("tsconfig.json", CONFIG)

    def file(self, path: str, source: str) -> "Repo":
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)
        return self

    def result(self, file: str, needle: str) -> dict:
        """The ripple from the first line of *file* holding *needle*."""
        lines = (self.root / file).read_text().split("\n")
        line = next(i for i, text in enumerate(lines, 1) if needle in text)
        return find_ripple(self.root, {"nodes": self.nodes, "edges": []}, file, line)

    def hits(self, file: str, needle: str) -> list[tuple[str, int]]:
        """(text of the affected line, distance) for each effect."""
        found = []
        for effect in self.result(file, needle)["effects"]:
            text = (self.root / effect["site"]["file"]).read_text().split("\n")[effect["site"]["line"] - 1]
            found.append((text.strip(), effect["distance"]))
        return found


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_a_variable_reaches_only_its_own_uses(repo):
    repo.file("a.ts", "export function f() {\n  const a = 1;\n  const b = 2;\n  console.log(b);\n  return a;\n}\n")
    repo.file("b.ts", 'import { f } from "./a";\nexport const total = f() + 1;\n')
    assert repo.hits("a.ts", "const a") == [("return a;", 1), ("export const total = f() + 1;", 2)]


def test_values_are_followed_through_other_variables(repo):
    repo.file("a.ts", "const rate = 2;\nconst price = rate * 10;\nconsole.log(price);\n")
    assert repo.hits("a.ts", "const rate") == [("const price = rate * 10;", 1), ("console.log(price);", 2)]


def test_each_effect_gives_its_reason_and_what_led_to_it(repo):
    repo.file("a.ts", "const rate = 2;\nconst price = rate * 10;\nconsole.log(price);\n")
    first, second = repo.result("a.ts", "const rate")["effects"]
    assert first["reason"] == "rate is used to work out price"
    assert first["because"] is None
    assert second["because"] == first["site"]


def test_a_return_line_reaches_the_callers(repo):
    repo.file("a.ts", "export function f() {\n  return 1;\n}\nfunction g() {\n  f();\n}\ng();\n")
    assert repo.hits("a.ts", "return 1") == [("f();", 1), ("g();", 2)]


def test_a_field_reaches_the_places_that_read_and_set_it(repo):
    repo.file("a.ts", "export interface Goal {\n  name: string;\n  target: number;\n}\n")
    repo.file(
        "b.ts",
        'import type { Goal } from "./a";\nconst g: Goal = {\n  name: "x",\n  target: 1,\n};\nconsole.log(g.name);\nconsole.log(g.target);\n',
    )
    assert repo.hits("a.ts", "name: string") == [('name: "x",', 1), ("console.log(g.name);", 1)]


def test_a_prop_is_followed_into_the_component(repo):
    repo.file("Card.tsx", "export function Card({ title }: { title: string }) {\n  return <p>{title}</p>;\n}\n")
    repo.file(
        "Page.tsx",
        'import { Card } from "./Card";\nexport function Page() {\n  const heading = "x";\n  return <Card title={heading} />;\n}\n',
    )
    assert repo.hits("Page.tsx", "const heading") == [
        ("return <Card title={heading} />;", 1),
        ("return <p>{title}</p>;", 2),
    ]


def test_a_component_reaches_the_places_that_render_it_and_stops(repo):
    repo.file("Card.tsx", "export function Card() {\n  return <p>hi</p>;\n}\n")
    repo.file(
        "Page.tsx",
        'import { Card } from "./Card";\nexport function Page() {\n  return <Card />;\n}\nexport function App() {\n  return <Page />;\n}\n',
    )
    assert repo.hits("Card.tsx", "return <p>") == [("return <Card />;", 1)]


def test_callbacks_pass_the_value_on(repo):
    repo.file("a.ts", "const tax = 2;\nconst totals = [1].map((n) => n * tax);\nconsole.log(totals);\n")
    assert repo.hits("a.ts", "const tax") == [
        ("const totals = [1].map((n) => n * tax);", 1),
        ("console.log(totals);", 2),
    ]


def test_a_helper_does_not_spread_to_its_other_callers(repo):
    """`mine` goes into show(), but that does not change what `other` shows."""
    repo.file(
        "a.ts",
        "function show(x: number) {\n  return x;\n}\nconst mine = 1;\nconst a = show(mine);\nconst b = show(2);\nexport { a, b };\n",
    )
    assert repo.hits("a.ts", "const mine") == [("const a = show(mine);", 1)]


def test_a_convex_function_reaches_the_code_that_calls_it(repo):
    repo.file("convex/_generated/api.d.ts", "export declare const api: any;\nexport declare const internal: any;\n")
    repo.file(
        "convex/goals.ts",
        "const query = (x: any) => x;\nexport const list = query({\n  handler: async () => {\n    return [1];\n  },\n});\n",
    )
    repo.file(
        "page.tsx",
        'import { api } from "./convex/_generated/api";\ndeclare const useQuery: any;\nexport function Page() {\n  const goals = useQuery(api.goals.list);\n  return <p>{goals}</p>;\n}\n',
    )
    assert repo.hits("convex/goals.ts", "return [1]") == [
        ("const goals = useQuery(api.goals.list);", 1),
        ("return <p>{goals}</p>;", 2),
    ]


def test_a_route_handler_reaches_the_page_that_fetches_it(repo):
    route = "app/api/items/route.ts"
    repo.file(route, "export async function GET() {\n  return Response.json([]);\n}\n")
    repo.file(
        "app/page.tsx",
        'export async function load() {\n  const res = await fetch("/api/items");\n  console.log(res);\n}\n',
    )
    repo.nodes = {
        "app.api.items.route.GET": {"file": route, "start": 1, "end": 3, "type": "FUNCTION"},
        "app.page.load": {"file": "app/page.tsx", "start": 1, "end": 4, "type": "FUNCTION"},
    }
    assert repo.hits(route, "return Response") == [
        ('const res = await fetch("/api/items");', 1),
        ("console.log(res);", 2),
    ]
    assert repo.result(route, "return Response")["effects"][0]["reason"].startswith("GET /api/items is answered by")


def test_doubt_carries_on_to_later_effects(repo):
    route = "app/api/items/route.ts"
    repo.file(route, "export async function GET() {\n  return Response.json([]);\n}\n")
    repo.file(
        "app/page.tsx",
        "export async function load() {\n  const res = await fetch(`${process.env.H}/api/items`);\n  console.log(res);\n}\n",
    )
    repo.nodes = {
        "app.api.items.route.GET": {"file": route, "start": 1, "end": 3, "type": "FUNCTION"},
        "app.page.load": {"file": "app/page.tsx", "start": 1, "end": 4, "type": "FUNCTION"},
    }
    assert [e["confidence"] for e in repo.result(route, "return Response")["effects"]] == ["likely", "likely"]


def test_affected_tests_are_marked(repo):
    repo.file("a.ts", "export const one = 1;\n").file("a.test.ts", 'import { one } from "./a";\nconsole.log(one);\n')
    assert [e["test"] for e in repo.result("a.ts", "one")["effects"]] == [True]


def test_recursion_ends(repo):
    repo.file("a.ts", "export function f(n: number): number {\n  return n ? f(n - 1) : 0;\n}\n")
    assert repo.hits("a.ts", "export function f") == [("return n ? f(n - 1) : 0;", 1)]


def test_a_line_with_no_code_says_so(repo):
    repo.file("a.ts", "// a note\nexport const a = 1;\n")
    assert repo.result("a.ts", "a note") == {"targets": [], "effects": [], "complete": True}


def test_the_result_names_what_is_on_the_line(repo):
    repo.file("a.ts", "export const [a, b] = [1, 2];\n")
    assert repo.result("a.ts", "export")["targets"] == ["a", "b"]


def test_files_outside_the_repo_are_refused(repo):
    with pytest.raises(ValueError):
        find_ripple(repo.root, {"nodes": {}, "edges": []}, "../secret.ts", 1)


def test_only_the_changed_part_of_a_returned_object_is_followed(repo):
    repo.file(
        "a.ts",
        "export function useGoals() {\n  const add = () => 1;\n  const remove = () => 2;\n  return {\n    add,\n    remove,\n  };\n}\n",
    )
    repo.file("b.ts", 'import { useGoals } from "./a";\nconst { add, remove } = useGoals();\nadd();\nremove();\n')
    assert repo.hits("a.ts", "const add") == [("add,", 1), ("add();", 2)]


def test_a_prop_does_not_spread_to_other_users_of_the_component(repo):
    repo.file(
        "Button.tsx",
        "export function Button({ press }: { press: () => void }) {\n  return <button onClick={press} />;\n}\n",
    )
    repo.file(
        "a.tsx",
        'import { Button } from "./Button";\nconst mine = () => {};\nexport const A = () => <Button press={mine} />;\n',
    )
    repo.file("b.tsx", 'import { Button } from "./Button";\nexport const B = () => <Button press={() => {}} />;\n')
    assert repo.hits("a.tsx", "const mine") == [
        ("export const A = () => <Button press={mine} />;", 1),
        ("return <button onClick={press} />;", 2),
    ]


def test_changing_the_type_of_a_prop_does_reach_every_user(repo):
    repo.file(
        "Button.tsx", "type Props = {\n  size: number;\n};\nexport const Button = (p: Props) => <b>{p.size}</b>;\n"
    )
    repo.file("a.tsx", 'import { Button } from "./Button";\nexport const A = () => <Button size={1} />;\n')
    assert sorted(text for text, _ in repo.hits("Button.tsx", "size: number")) == [
        "export const A = () => <Button size={1} />;",
        "export const Button = (p: Props) => <b>{p.size}</b>;",
    ]


def test_results_that_are_awaited_together_stay_apart(repo):
    repo.file(
        "a.ts",
        "const one = async () => 1;\nconst two = async () => 2;\nconst [a, b] = await Promise.all([one(), two()]);\nconsole.log(a);\nconsole.log(b);\nexport {};\n",
    )
    assert repo.hits("a.ts", "const two") == [
        ("const [a, b] = await Promise.all([one(), two()]);", 1),
        ("console.log(b);", 2),
    ]


def test_react_state_carries_the_value_to_the_screen(repo):
    repo.file(
        "a.tsx",
        "declare function useState<T>(x: T): [T, (x: T) => void];\nexport function Page() {\n  const [items, setItems] = useState(0);\n  const loaded = 1;\n  setItems(loaded);\n  return <p>{items}</p>;\n}\n",
    )
    assert repo.hits("a.tsx", "const loaded") == [("setItems(loaded);", 1), ("return <p>{items}</p>;", 2)]


def test_a_later_write_is_not_an_effect(repo):
    repo.file("a.ts", "let a = 1;\nconsole.log(a);\na = 2;\n")
    assert repo.hits("a.ts", "let a") == [("console.log(a);", 1)]


def test_a_convex_schema_field_reaches_code_using_that_table(repo):
    """Convex builds its document types in a way that hides the field from "find references"."""
    repo.file(
        "convex/schema.ts",
        "declare const defineSchema: any, defineTable: any, v: any;\nexport default defineSchema({\n"
        "  goals: defineTable({\n    amount: v.number(),\n  }),\n  bills: defineTable({ amount: v.number() }),\n});\n",
    )
    repo.file(
        "convex/goals.ts",
        "type Id<T extends string> = string & { __tableName: T };\n"
        'declare const goal: { _id: Id<"goals">; amount: number };\n'
        'declare const bill: { _id: Id<"bills">; amount: number };\n'
        "declare const db: any;\n"
        "console.log(goal.amount);\nconsole.log(bill.amount);\n"
        'db.insert("goals", { amount: 1 });\ndb.patch(goal._id, { amount: 2 });\ndb.insert("bills", { amount: 3 });\nexport {};\n',
    )
    assert repo.hits("convex/schema.ts", "    amount: v.number()") == [
        ("console.log(goal.amount);", 1),
        ('db.insert("goals", { amount: 1 });', 1),
        ("db.patch(goal._id, { amount: 2 });", 1),
    ]


def test_a_convex_call_says_it_crosses_the_network(repo):
    """Why: "contribute is used to work out contribute" is what the plain reason says for the usual naming."""
    repo.file("convex/_generated/api.d.ts", "export declare const api: any;\n")
    repo.file("convex/goals.ts", "declare const mutation: any;\nexport const contribute = mutation({});\n")
    repo.file(
        "hook.ts",
        'import { api } from "./convex/_generated/api";\ndeclare const useMutation: any;\nexport const contribute = useMutation(api.goals.contribute);\n',
    )
    effects = repo.result("convex/goals.ts", "export const contribute")["effects"]
    assert effects[0]["reason"] == "contribute is called here through Convex"


def test_a_renamed_convex_api_is_still_recognised(repo):
    repo.file("convex/_generated/api.d.ts", "export declare const api: any;\n")
    repo.file("convex/goals.ts", "declare const query: any;\nexport const list = query({});\n")
    repo.file(
        "page.ts",
        'import { api } from "./convex/_generated/api";\ndeclare const useQuery: any;\n'
        "export function usePage() {\n  const loose = api as any;\n  return useQuery(loose.goals.list);\n}\n",
    )
    assert repo.hits("convex/goals.ts", "export const list")[0] == ("return useQuery(loose.goals.list);", 1)


LIBRARY = (
    "export interface Attributes { className?: string; title?: string }\nexport declare class Request { url: string }\n"
)


@pytest.mark.parametrize(
    "button",
    [
        "export function Button({ className }: Attributes) {\n  return <i className={className} />;\n}\n",
        "export const Button = wrap(({ className }: Attributes) => {\n  return <i className={className} />;\n});\n",
        "export function Button(props: Attributes) {\n  return <i className={props.className} />;\n}\n",
    ],
)
def test_a_library_attribute_reaches_only_the_component_it_is_given_to(repo, button):
    """Why: every component shares React's className, so following it everywhere invented effects all over the app."""
    repo.file("node_modules/lib/index.d.ts", LIBRARY)
    start = 'import type { Attributes } from "lib";\ndeclare function wrap<T>(x: T): T;\n'
    repo.file("button.tsx", start + button)
    repo.file("card.tsx", start + button.replace("Button", "Card").replace("<i ", "<b "))
    repo.file(
        "page.tsx",
        'import { Button } from "./button";\nimport { Card } from "./card";\nconst look = "big";\n'
        'export const page = <Button className={look} />;\nexport const other = <Card className="small" />;\n',
    )
    hits = [text for text, _ in repo.hits("page.tsx", "const look")]
    assert "export const page = <Button className={look} />;" in hits
    assert any("<i className" in text for text in hits)
    assert not any("<b className" in text or "small" in text for text in hits)


def test_changing_an_import_from_a_library_reaches_only_its_own_file(repo):
    repo.file("node_modules/lib/index.d.ts", LIBRARY)
    for name in ("a", "b"):
        repo.file(f"{name}.ts", f'import {{ Request }} from "lib";\nexport function {name}(r: Request) {{}}\n')
    assert repo.hits("a.ts", "import") == [("export function a(r: Request) {}", 1)]


def test_changing_an_import_of_our_own_code_reaches_only_its_own_file(repo):
    repo.file("rate.ts", "export const rate = 2;\n")
    for name in ("a", "b"):
        repo.file(f"{name}.ts", 'import { rate } from "./rate";\nconsole.log(rate, "' + name + '");\n')
    assert repo.hits("a.ts", "import") == [('console.log(rate, "a");', 1)]
    assert len(repo.hits("rate.ts", "rate = 2")) == 2
