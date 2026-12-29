# 0003: Finding the database table behind each call

Date: 2026-12-29. Chosen by the project owner: **A, use TypeScript's types.**

## Options
- **A. Types.** A Convex id's type names its table: `Id<"savingsGoals">`.
  Accurate, but needs TypeScript's checker and the repo's dependencies.
- **B. Trace where the value came from.** Simpler, but fails more often.
- **C. Just say "updates a record".** Never wrong, but less useful.

## What changed while building it
Types were enough for Convex but not for Mongoose. Models written as
`mongoose.models.Item || mongoose.model<IItem>("Item")` often give documents the
type `any`, so `item.save()` names nothing. For those, B is used as a fallback:
follow the variable back to `Item.findById(...)` or `new Item(...)`.

## Labels
- "Proven": the call, the type or the origin gives exactly one table.
- "Likely": one of several listed tables, or one origin is unknown.
- Gap: the table is unknown, or the code can work on any table.

## Safety
The analysed repo is read, never run. TypeScript is the engine's own copy, not
the one in the repo's `node_modules`.

## Results (`evals/score_db.py`)
| Repo | Right | Missed | Invented |
|---|---|---|---|
| raqam-ai (Convex) | 178/178 | 0 | 0 |
| lost-and-found-app (Mongoose) | 80/80 | 0 | 0 |
| a16z-infra/ai-town (Convex, unseen) | 106/106 | 0 | 0 |

These are the scores after fixes. The first runs found:
- raqam-ai: 2 missed, because `ctx` could be a query or a mutation context.
- lost-and-found-app: 3 "invented" steps that were real; the answer key was wrong.
- ai-town: 80 invented, because code for any table was linked to every table.

ai-town is no longer unseen: its first run changed the code. There has been no
unseen Mongoose repo yet.

Many rows are easy, because `insert` and `query` name their table. The hard ones,
with tables worked out by hand, are 70 in raqam-ai and 39 in ai-town.

## Known limits
- Without the repo's dependencies, Convex ids lose their type. In ai-town that
  leaves 67 of 106; the other 39 become gaps, not wrong links.
- Mongoose `populate()` and `$lookup` read a second collection and are not shown.
- Only Convex and Mongoose. Not Prisma, Drizzle or raw SQL.
