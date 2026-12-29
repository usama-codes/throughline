import { expect, test } from "vitest";
import { chainTo, groupBySteps, type Effect, type Site } from "./ripple";

const at = (file: string, line: number): Site => ({ file, line });
const effect = (file: string, line: number, distance: number, because: Site | null, isTest = false): Effect => ({
  site: at(file, line),
  distance,
  because,
  test: isTest,
  function: "f",
  confidence: "proven",
  reason: "r",
  code: "c",
});

const hook = effect("hook.ts", 52, 1, null);
const page = effect("page.tsx", 191, 2, at("hook.ts", 52));
const button = effect("page.tsx", 443, 3, at("page.tsx", 191));
const spec = effect("goals.test.ts", 40, 1, null, true);
const all = [hook, spec, page, button];

test("the chain runs from the first effect to the chosen one", () => {
  expect(chainTo(all, at("page.tsx", 443))).toEqual([hook, page, button]);
});

test("a place the change does not reach has no chain", () => {
  expect(chainTo(all, at("other.ts", 1))).toEqual([]);
});

test("a chain that loops still ends", () => {
  const a = effect("a.ts", 1, 1, at("b.ts", 1));
  const b = effect("b.ts", 1, 2, at("a.ts", 1));
  expect(chainTo([a, b], at("a.ts", 1))).toEqual([b, a]);
});

test("effects are grouped by how many steps away they are, tests apart", () => {
  expect(groupBySteps(all)).toEqual({
    steps: [
      { distance: 1, effects: [hook] },
      { distance: 2, effects: [page] },
      { distance: 3, effects: [button] },
    ],
    tests: [spec],
  });
});
