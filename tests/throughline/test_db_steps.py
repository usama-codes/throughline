from pathlib import Path

import pytest

from infra.tool_registry.paths import get_servers_dir
from throughline.db_steps import find_db_steps

pytestmark = pytest.mark.skipif(
    not (get_servers_dir() / "node_modules/typescript").is_dir(), reason="the engine's TypeScript is not installed"
)

CONVEX_TYPES = """
export type Id<T extends string> = string & { __tableName: T };
type Doc<T extends string> = { _id: Id<T> };
type Tables = { goals: object; users: object; notes: object };
export type TableNames = keyof Tables;
export interface GenericDatabaseWriter<DataModel = Tables> {
  query<T extends TableNames>(table: T): { collect(): Promise<Doc<T>[]> };
  get<T extends string>(id: Id<T>): Promise<Doc<T> | null>;
  get<T extends string>(table: T, id: string): Promise<Doc<T> | null>;
  insert<T extends string>(table: T, value: object): Promise<Id<T>>;
  patch<T extends string>(id: Id<T>, value: object): Promise<void>;
  delete<T extends string>(id: Id<T>): Promise<void>;
}
export interface GenericDatabaseReader { query<T extends "goals" | "users">(table: T): { collect(): Promise<Doc<T>[]> } }
export type AnyCtx = { db: GenericDatabaseReader } | { db: GenericDatabaseWriter };
export type Ctx = { db: GenericDatabaseWriter; storage: { delete(id: Id<"_storage">): Promise<void> } };
"""
MONGOOSE_TYPES = """
export interface Document { save(): Promise<this>; }
export interface Model<T> {
  new (value?: object): T;
  findById(id: string): Promise<T | null>;
  find(filter?: object): Promise<T[]>;
  insertMany(values: object[]): Promise<T[]>;
}
declare const mongoose: { models: Record<string, Model<any>>; model<T>(name: string): Model<T> };
export default mongoose;
"""
MODEL = """import mongoose, { Document } from "mongoose";
export interface IItem extends Document { name: string }
export const Item = mongoose.models.Item || mongoose.model<IItem>("Item");
"""


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.nodes: dict[str, dict] = {}
        self.file(
            "tsconfig.json", '{"compilerOptions": {"strict": true, "moduleResolution": "bundler", "module": "esnext"}}'
        )

    def file(self, path: str, source: str) -> "Repo":
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)
        if not path.endswith((".d.ts", ".json")):
            self.nodes[Path(path).stem] = {"file": path, "start": 1, "end": source.count("\n") + 1, "type": "FUNCTION"}
        return self

    def convex(self, body: str, types: bool = True) -> "Repo":
        if types:
            self.file("convex/types.d.ts", CONVEX_TYPES)
        head = 'import type { Ctx, Id } from "./types";\n'
        return self.file(
            "convex/run.ts", f"{head}export async function run(ctx: Ctx, args: any, id: Id<'goals'>) {{\n{body}\n}}\n"
        )

    def mongoose(self, body: str) -> "Repo":
        self.file("node_modules/mongoose/index.d.ts", MONGOOSE_TYPES).file("models/Item.ts", MODEL)
        head = 'import { Item, type IItem } from "./models/Item";\n'
        return self.file("run.ts", f"{head}export async function run(props: any, given: IItem | null) {{\n{body}\n}}\n")

    def result(self) -> dict:
        return find_db_steps(self.root, {"nodes": self.nodes, "edges": []})

    def steps(self) -> list[tuple[str, str, str]]:
        """(operation, table, confidence) for each step."""
        return sorted((s["op"], s["dst"], s["confidence"]) for s in self.result()["links"] if s["src"] == "run")


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_a_convex_id_type_gives_the_table(repo):
    repo.convex('await ctx.db.patch(id, { name: "x" });')
    assert repo.steps() == [("patch", "table:goals", "proven")]


def test_a_step_says_where_it_is_and_whether_it_writes(repo):
    step = repo.convex('await ctx.db.insert("goals", {});\nawait ctx.db.get(id);').result()["links"]
    assert [(s["access"], s["site"]) for s in step] == [
        ("write", {"file": "convex/run.ts", "line": 3}),
        ("read", {"file": "convex/run.ts", "line": 4}),
    ]
    assert all(s["reason"] for s in step)


def test_a_helper_shared_by_queries_and_mutations(repo):
    repo.convex('const read = (c: import("./types").AnyCtx) => c.db.query("users").collect();\nawait read(ctx);')
    assert repo.steps() == [("query", "table:users", "proven")]


def test_a_table_written_in_the_call_is_used(repo):
    repo.convex('await ctx.db.query("users").collect();\nawait ctx.db.get("goals", args.id);')
    assert repo.steps() == [("get", "table:goals", "proven"), ("query", "table:users", "proven")]


def test_a_loop_over_tables_may_reach_each_one(repo):
    repo.convex(
        'for (const t of ["goals", "users"] as const) {\n'
        "  for (const row of await ctx.db.query(t).collect()) await ctx.db.delete(row._id);\n}"
    )
    assert repo.steps() == [
        ("delete", "table:goals", "likely"),
        ("delete", "table:users", "likely"),
        ("query", "table:goals", "likely"),
        ("query", "table:users", "likely"),
    ]


def test_code_for_any_table_is_a_gap(repo):
    """The type only says "some table", which is not evidence for any one of them."""
    result = repo.convex(
        'const t = args.name as import("./types").TableNames;\n'
        "for (const row of await ctx.db.query(t).collect()) await ctx.db.delete(row._id);"
    ).result()
    assert result["links"] == []
    assert [g["reason"] for g in result["gaps"]] == ["this code can work on any table"] * 2


def test_an_id_without_a_type_is_a_gap(repo):
    result = repo.convex("await ctx.db.patch(args.id, {});").result()
    assert result["links"] == []
    assert [g["reason"] for g in result["gaps"]] == ["the type of the id does not say which table it belongs to"]


def test_named_tables_work_when_convex_types_are_missing(repo):
    repo.convex('await ctx.db.insert("goals", {});', types=False)
    assert repo.steps() == [("insert", "table:goals", "proven")]


def test_file_storage_and_maps_are_not_tables(repo):
    repo.convex('await ctx.storage.delete("x" as Id<"_storage">);\nnew Map<string, string>().get("a");')
    assert repo.result() == {"links": [], "gaps": []}


def test_a_mongoose_model_call(repo):
    repo.mongoose('await Item.findById("1");')
    assert repo.steps() == [("findById", "table:Item", "proven")]


def test_saving_a_document_goes_back_to_the_model_it_came_from(repo):
    repo.mongoose('const doc = await Item.findById("1");\nif (doc) await doc.save();')
    assert repo.steps() == [("findById", "table:Item", "proven"), ("save", "table:Item", "proven")]


def test_saving_a_new_document(repo):
    repo.mongoose("const doc = new Item({});\nawait doc.save();")
    assert repo.steps() == [("save", "table:Item", "proven")]


def test_saving_a_document_known_only_by_its_type(repo):
    repo.mongoose("if (given) await given.save();")
    assert repo.steps() == [("save", "table:Item", "proven")]


def test_a_document_that_may_come_from_elsewhere_is_only_likely(repo):
    repo.mongoose('let doc = await Item.findById("1");\ndoc = props.other;\nawait doc.save();')
    assert ("save", "table:Item", "likely") in repo.steps()


def test_saving_something_unknown_is_a_gap(repo):
    result = repo.mongoose("await props.thing.save();").result()
    assert result["links"] == []
    assert [g["reason"] for g in result["gaps"]] == ["the code does not show which model is saved"]


def test_find_on_an_array_of_documents_is_not_a_query(repo):
    repo.mongoose('const made = await Item.insertMany([{}]);\nmade.find((x: any) => x.name === "a");')
    assert repo.steps() == [("insertMany", "table:Item", "proven")]


def test_a_local_name_that_hides_the_model_is_not_the_model(repo):
    repo.mongoose("const f = (Item: any) => Item.find({});\nf([]);")
    assert repo.steps() == []


def test_code_in_the_analysed_repo_is_never_run(repo):
    ran = repo.root / "ran"
    evil = f'require("fs").writeFileSync({str(ran)!r}, "");'
    repo.file("node_modules/typescript/index.d.ts", "").file("node_modules/typescript/lib/typescript.cjs", evil)
    (repo.root / "node_modules/typescript/index.js").write_text(evil)
    repo.mongoose('await Item.findById("1");').steps()
    assert not ran.exists()
