import { expect, test } from "vitest";
import { drawRequest, fit } from "./request";
import type { Step } from "./trace";

const step = (kind: Step["kind"], depth: number, title: string, file = "app/page.tsx"): Step => ({
  kind, depth, title, site: { file, line: 1 }, to: null, confidence: "proven", reason: "", when: [], code: "",
});

const DELETE = [
  step("start", 0, "Click Delete"),
  step("call", 1, "remove"),
  step("network", 2, "Runs goals.remove on Convex"),
  step("call", 3, "requireUser", "convex/goals.ts"),
  step("database", 4, "Reads users", "convex/auth.ts"),
  step("database", 3, "Deletes from goals", "convex/goals.ts"),
  step("call", 1, "showMessage"),
];

test("each step is in the lane where it runs", () => {
  const lanes = drawRequest(DELETE).boxes.map((box) => box.lane);
  expect(lanes).toEqual(["screen", "screen", "server", "server", "database", "database", "screen"]);
});

test("lines go from the caller, not from whatever was drawn before", () => {
  const links = drawRequest(DELETE).links.map(({ from, to }) => [from, to]);
  expect(links).toEqual([[0, 1], [1, 2], [2, 3], [3, 4], [2, 5], [0, 6]]);
});

test("server code that nothing on screen starts begins in the server lane", () => {
  const steps = [step("start", 0, "GET /api/items", "src/app/api/items/route.ts"), step("database", 1, "Reads Item")];
  expect(drawRequest(steps).boxes.map((box) => box.lane)).toEqual(["server", "database"]);
  expect(drawRequest([step("start", 0, "goals.create", "convex/goals.ts")]).boxes[0].lane).toBe("server");
});

test("a long request drops the calls in between and says so", () => {
  const calls = Array.from({ length: 20 }, (_, i) => step("call", i + 1, `f${i}`));
  const drawn = drawRequest([DELETE[0], ...calls, step("network", 21, "Sends POST /api/x")]);
  expect(drawn.boxes.map((box) => box.step.title)).toEqual(["Click Delete", "Sends POST /api/x"]);
  expect(drawn.leftOut).toBe(20);
  expect(drawn.links).toEqual([{ from: 0, to: 1 }]);
});

test("a very long request is cut at the end and says so", () => {
  const drawn = drawRequest([DELETE[0], ...Array.from({ length: 90 }, () => step("database", 1, "Reads goals"))]);
  expect(drawn.boxes.length).toBeLessThan(40);
  expect(drawn.boxes.length + drawn.cut).toBe(91);
});

test("text that does not fit is shortened at the end that says least", () => {
  expect(fit("short", 5)).toBe("short");
  expect(fit("Deletes from budgets", 8)).toBe("Deletes…");
  expect(fit("app/budgets/page.tsx:9", 11, "start")).toBe("…page.tsx:9");
});
