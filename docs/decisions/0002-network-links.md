# 0002: Connecting `fetch` to Next.js routes

Date: 2026-12-29. Chosen by the project owner: **A, read the code.**

## Options
- **A. Read the code.** Follow the address back through wrappers and match it to
  the route files. Repeatable, and every link has a reason.
- **B. Ask AI to match them.** Quicker to build, but can be wrong. Kept as a
  possible later fallback for what A cannot read, always labelled "likely".
- **C. Run the app and record requests.** Strong evidence, but every repo has to
  run, and it only sees what someone clicks.

## How it works (`throughline/`)
1. `source.py` works out what text an expression can produce, without running it.
2. `nextjs_links.py` starts at each `fetch`. If the address depends on a
   function's parameter, it steps out to that function's callers, using the
   engine's call edges, until the address is known.
3. It matches the address to `app/**/route.ts` by Next.js rules. The calling
   page's own app decides, so two apps in one repo stay separate.

"Proven": the code leaves one possible route and method. "Likely": something is
unknown (host, part of the address, method, several routes, rewrites). Calls it
cannot link are listed as gaps.

"Proven" assumes a value in the address, such as an id, contains no `/`.

## Results (`evals/score_links.py`)
| Repo | Right | Missed | Invented |
|---|---|---|---|
| lost-and-found-app (231b8a9) | 37/37 | 0 | 0 |
| shadcn-ui/taxonomy (298a8857) | 5/5 | 0 | 0 |

Answer keys were written from the source before the first run on each repo. The
linker was designed after reading lost-and-found-app, so taxonomy is the fairer
test, but it is small and has no wrapper.

It also found a broken call: `frontend/src/app/items/[id]/page.tsx:141` calls
`/api/items/{id}/status`, which has no route.

## Known limits
- Only `fetch`. Not axios, `new URL(...)`, `pages/api`, server actions or forms.
- Constants imported from another file, and options destructured from an object
  parameter, are not read.
- A handler the engine does not list (such as `export { handler as GET }`) is a gap.
