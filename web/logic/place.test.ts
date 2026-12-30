import { expect, test } from "vitest";
import { hrefTo, readPlace } from "./place";

test("a link opens a place and keeps the change being followed", () => {
  const href = hrefTo("shop", { file: "app/(main)/[id]/page.tsx", line: 7, change: { file: "db.ts", line: 3 } });
  const query = Object.fromEntries(new URL(href, "http://x").searchParams);
  expect(readPlace(query)).toEqual({
    file: "app/(main)/[id]/page.tsx",
    line: 7,
    change: { file: "db.ts", line: 3 },
  });
});

test("a link to only a file has no line and no change", () => {
  expect(hrefTo("shop", { file: "a.ts" })).toBe("/shop?file=a.ts");
});

test("nonsense in the address is ignored", () => {
  expect(readPlace({ file: ["a.ts", "b.ts"], line: "x", change: "a.ts:-2" })).toEqual({ file: "a.ts" });
  expect(readPlace({ change: "nocolon" })).toEqual({});
});

test("a link keeps the trace being followed", () => {
  const href = hrefTo("shop", { file: "a.ts", line: 2, trace: { file: "b.ts", line: 9 } });
  const query = Object.fromEntries(new URL(href, "http://x").searchParams);
  expect(readPlace(query)).toEqual({ file: "a.ts", line: 2, trace: { file: "b.ts", line: 9 } });
});

test("a question is kept in the address, unless it is blank", () => {
  const href = hrefTo("shop", { ask: "what happens when a user saves?" });
  const query = Object.fromEntries(new URL(href, "http://x").searchParams);
  expect(readPlace(query)).toEqual({ ask: "what happens when a user saves?" });
  expect(readPlace({ ask: "  " })).toEqual({});
});
