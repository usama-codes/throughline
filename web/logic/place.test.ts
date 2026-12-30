import { expect, test } from "vitest";
import { hrefTo, hrefToExample, readPlace } from "./place";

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

test("a link keeps the question and the code it is about", () => {
  const back = (href: string) => readPlace(Object.fromEntries(new URL(href, "http://x").searchParams));
  const about = { file: "a.ts", line: 4 };
  expect(back(hrefTo("shop", { file: "b.ts", line: 2, about, ask: "why?" }))).toEqual({ file: "b.ts", line: 2, about, ask: "why?" });
  expect(back(hrefTo("shop", { about: { file: "a.ts" }, ask: "why?" }))).toEqual({ about: { file: "a.ts" }, ask: "why?" });
});

test("an example opens the place it is about", () => {
  const back = (href: string) => readPlace(Object.fromEntries(new URL(href, "http://x").searchParams));
  expect(back(hrefToExample("shop", { question: "who?" }))).toEqual({ ask: "who?" });
  const place = { file: "a.ts", line: 3 };
  expect(back(hrefToExample("shop", { question: "why?", ...place }))).toEqual({ ...place, about: place, ask: "why?" });
});

test("what is picked on the map is kept in the address", () => {
  const address = new URL(hrefTo("shop", { page: "app/(a)/items/[id]/page.tsx" }), "http://x");
  expect(readPlace(Object.fromEntries(address.searchParams))).toEqual({ page: "app/(a)/items/[id]/page.tsx" });
  expect(readPlace({ table: "goals" })).toEqual({ table: "goals" });
});
