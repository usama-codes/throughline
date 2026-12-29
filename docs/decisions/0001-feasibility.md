# 0001: Is CodeBoarding's engine a good base?

Date: 2026-12-29. Engine commit: 9203710d. No AI was used in these runs.
Result: **yes.**

| | raqam-ai (091721c) | lost-and-found-app (231b8a9) |
|---|---|---|
| Files analysed | 171 | 69 |
| Time | 53 s | 44 s |
| Peak memory (cgroup, all processes) | 1,336 MB | 673 MB |
| Imported function calls found | 425/425 | 77/77 |
| JSX component uses found | 127/127 | 189/189 |
| Convex links found | 32/33 | n/a |
| Backend entry points found | 71/71 | 33/33 |
| Links from `fetch` to a Next.js route | n/a | 0 |

Expected links come from regexes over the source (`feasibility/score_graph.py`),
not from the engine. They cover named imports only and are not hand-checked.

## Gaps
1. Next.js: pages reach `ApiClient.request`, then stop. No edge enters a route.
2. Database: `ctx.db.insert` (Convex) and `Item.aggregate` (Mongoose) are not
   edges in the graph, so a trace stops before the database.
3. Convex cron: `internal.notifications.runAlertSweep` in `crons.ts` is missed.
4. Test files are left out, so Ripple cannot say which tests a change affects.

## Not measured
- Wrong links. These numbers show what was found, not what was invented.
- Links inside a file, default imports and calls through variables.
- Anything finer than a function. The graph does not say which line inside a
  function affects which caller.

## Reproduce
    export CODEBOARDING_TELEMETRY=false
    throughline add <repo>   # saves the graph as ~/.throughline/<repo>.json
    python feasibility/score_graph.py <repo> ~/.throughline/<repo>.json
