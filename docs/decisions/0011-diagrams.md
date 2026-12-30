# 0011: Two small diagrams, never the whole graph

Date: 2026-12-30. Chosen by the project owner: **C, both.**

## Options
- A. A map of the repo: which pages use which database tables.
- B. A diagram of one request: which steps run on the screen, the server and the
  database.
- **C. Both, and the first leads to the second.** Chosen.

Drawing every function and call was never an option. That is the ball of dots this
project was started to avoid.

## How they work
**The map** (`web/logic/map.ts`) joins two things people know: pages and data.
`trace.js` finds what each click and page does. It now also says which page files
import that code, directly or through other files, and which tables it reads or
changes. A line is pink when anything on the page changes the table, and grey when
the page only reads it. Clicking a page or a table lists the actions behind it.

**The request** (`web/logic/request.ts`) draws the steps Trace already found in
three lanes. A line goes from a step to what it sets off, dashed when likely.

Both are drawn as SVG by our own code. A graph library would choose the layout for
us and add to what visitors download, and these layouts are two or three columns.

AI draws nothing here.

## Kept small on purpose
- A table that every page uses is named under the map, not drawn (`users` in raqam-ai).
- With more than 14 steps, plain calls are left to the list. At most 30 are drawn.
  The caption says what is missing.

## Known limits
- A page counts as using what its imports can do, even if that is behind a
  setting. Files loaded with `import()` are not followed.
- No map without Convex or Mongoose. taxonomy uses Prisma, so its page says so.
- Code that no page imports, such as scheduled jobs, is in the list of actions
  but not on the map.
