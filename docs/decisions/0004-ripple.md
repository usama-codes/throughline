# 0004: What Ripple follows from a line

Date: 2026-12-29. Chosen by the project owner: **B, what is on the line.**

## Options
- **A. The whole function.** Quick, but lists everything that uses the function.
- **B. What is on the line.** Follow the variable, field or function there.
- **C. Ask AI what might break.** Easy, but it can invent things.

## How it works (`throughline/ripple.js`)
TypeScript's own "find references" gives each use. From a use we walk outwards to
the first thing it changes (a variable, a return value, a prop, React state) and
follow that next. Nearest effects come first, each with a reason and the line
that led to it. It crosses from Convex functions and Next.js routes to the code
that calls them. Tests are included and marked.

"Proven" means the connection is certain, not that the change will break it.

## Fixed after trying it on real code
- One field of a returned object no longer flags all the others.
- A button's `onClick` no longer spreads to every page using that button.
- `Promise.all` results are kept apart.
- `setItems(x)` is followed to `items`.
- Convex schema fields are matched by table, because Convex's types hide them.

## Not measured
There is no answer key for Ripple yet, only unit tests and results read by eye.
The 20 hand-written ripples are needed before quoting any accuracy.

## Known limits
- A value passed into a function or callback is not followed inside it, so
  `goals.map((g) => <GoalCard goal={g} />)` does not reach inside `GoalCard`.
- A database write does not lead to the code that later reads that table.
- React context, and state set by anything but `useState`, are not followed.
- Only files covered by the same `tsconfig.json` as the line.
- Stops after 300 affected lines and says so.
