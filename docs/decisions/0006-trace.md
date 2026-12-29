# 0006: How Trace builds its steps

Date: 2026-12-29. The rule was set at the start: code finds the connections, AI
only interprets the question. So the steps use no AI. How a plain-English
question picks its starting point is a separate decision, still open.

## How it works (`throughline/trace.js`)
1. Start at a function and read it in the order it runs.
2. At each call, work out which function it is. This follows hooks, `useCallback`,
   React context and renamed Convex APIs back to the real function.
3. Cross the network with the links from 0002 and Convex's own names, and end at
   the database steps from 0003.
4. Keep only calls that reach the network or a database. The rest are counted.

Each step shows its condition, such as "unless editingGoalId", so two branches
are not mistaken for two steps. Actions (clicks, forms, pages) are found the same
way, and listed only if they reach something.

"Likely": the function was handed to code outside the repo that probably runs it.
Gap: the call cannot be read, or the function was passed in.

## Fixed after trying it on real code
- raqam-ai: `const typedApi = api as any` hid most Convex calls. Ripple had the
  same problem and is fixed too.
- taxonomy: opening a settings page was said to send its form. That was an
  invented step: `handleSubmit(save)` only prepares the handler.

## Checked, but not measured
In raqam-ai, 4 Convex functions named in frontend code are not reached by any
action found. `categories.create` is never used and one is called through
`anyApi`, but two are real misses: dismissing the monthly summary and voice input. There is no answer
key for whole traces yet; the 20 hand-written ones are needed.

## Known limits
- Checks that stop early (`if (!token) return`) are not shown.
- Convex functions called through `anyApi` or a computed name are gaps.
- Class inheritance, event emitters and server actions called by forms in other
  frameworks are not followed. Axios, Prisma and SQL are not followed.
- Only files covered by one `tsconfig.json`. Stops after 200 steps and says so.
