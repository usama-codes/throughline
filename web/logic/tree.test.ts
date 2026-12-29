import { expect, test } from "vitest";
import { buildTree } from "./tree";

test("folders come first, then files, both by name", () => {
  expect(buildTree(["z.ts", "lib/b.ts", "app/a.ts", "a.ts"]).map((n) => n.name)).toEqual(["app", "lib", "a.ts", "z.ts"]);
});

test("a folder holding only one folder is joined to it", () => {
  expect(buildTree(["src/app/page.tsx", "src/app/layout.tsx"])).toEqual([
    {
      name: "src/app",
      path: "src/app",
      children: [
        { name: "layout.tsx", path: "src/app/layout.tsx", children: [] },
        { name: "page.tsx", path: "src/app/page.tsx", children: [] },
      ],
    },
  ]);
});
