import { expect, test } from "vitest";
import { drawMap, pageName } from "./map";
import type { Action } from "./trace";

const action = (pages: string[], tables: Record<string, boolean>): Action => ({
  name: "save", label: "", trigger: "onClick", component: "", site: { file: "a.tsx", line: 1 }, reaches: [],
  pages, tables: Object.entries(tables).map(([name, changes]) => ({ name, changes })),
});

test("a page is named by its address", () => {
  expect(pageName("app/(clerk)/(app)/budgets/page.tsx")).toBe("/budgets");
  expect(pageName("src/app/items/[id]/page.tsx")).toBe("/items/[id]");
  expect(pageName("app/page.tsx")).toBe("/");
  expect(pageName("app/(clerk)/onboarding/layout.tsx")).toBe("any page under /onboarding");
});

test("two apps in one repo are told apart", () => {
  const map = drawMap([action(["frontend/src/app/items/page.tsx", "src/app/items/page.tsx"], { Item: false })]);
  expect(map.pages.map((p) => p.name)).toEqual(["/items (frontend)", "/items"]);
});

test("a page and a table are joined once, as a change if anything there changes it", () => {
  const map = drawMap([action(["app/a/page.tsx"], { goals: false }), action(["app/a/page.tsx"], { goals: true })]);
  expect(map.links).toEqual([{ page: "app/a/page.tsx", table: "goals", changes: true }]);
});

test("a table that every page uses is named, not drawn", () => {
  const pages = ["a", "b", "c", "d"].map((p) => `app/${p}/page.tsx`);
  const map = drawMap([action(pages, { users: false }), action([pages[0]], { goals: true })]);
  expect(map.everywhere).toEqual(["users"]);
  expect(map.tables.map((t) => t.name)).toEqual(["goals"]);
  expect(map.pages).toHaveLength(4);
});

test("a table is placed near the pages that use it", () => {
  const map = drawMap([action(["app/a/page.tsx"], { z: true }), action(["app/b/page.tsx"], { y: true })]);
  expect(map.tables.map((t) => t.name)).toEqual(["z", "y"]);
});

test("nothing to join means nothing to draw", () => {
  expect(drawMap([action(["app/a/page.tsx"], {})]).links).toEqual([]);
});
