import { expect, test } from "vitest";
import { matches, titleOf, whenText, type Action } from "./trace";

test("conditions read as plain words", () => {
  expect(whenText(["editingId"])).toBe("only if editingId");
  expect(whenText(["not: editingId"])).toBe("unless editingId");
  expect(whenText(["something fails"])).toBe("if something fails");
  expect(whenText(["for each of rows", "row.selected"])).toBe("for each of rows, only if row.selected");
  expect(whenText(["later, on a schedule"])).toBe("later, on a schedule");
  expect(whenText([])).toBe("");
});

test("an action is found by any words about it, in any order", () => {
  const action: Action = {
    name: "handleSaveGoal",
    label: "Save",
    trigger: "onClick",
    component: "GoalsPage",
    site: { file: "app/goals/page.tsx", line: 97 },
    reaches: ["Runs goals.create on Convex", "Adds to savingsGoals"],
    pages: ["app/goals/page.tsx"],
    tables: [{ name: "savingsGoals", changes: true }],
  };
  expect(matches(action, "create goal")).toBe(true);
  expect(matches(action, "")).toBe(true);
  expect(matches(action, "goal delete")).toBe(false);
});

test("an action is titled by its function, or by its button when the function has no name", () => {
  const base = { trigger: "onClick", component: "", site: { file: "a.tsx", line: 1 }, reaches: [], pages: [], tables: [] };
  expect(titleOf({ ...base, name: "handleSaveGoal", label: "common.save" })).toBe("handleSaveGoal");
  expect(titleOf({ ...base, name: "onClick on Button", label: "Delete" })).toBe("Delete");
  expect(titleOf({ ...base, name: "onChange on Toggle", label: "" })).toBe("onChange on Toggle");
});
