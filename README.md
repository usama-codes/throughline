# Throughline (first version)

> **Throughline has moved to [throughline-app](https://github.com/usama-codes/throughline-app),** a new version built on
> Codeflow. It runs in the browser and its Ripple is far more accurate. This one is kept for its history.

**Understand a TypeScript codebase by asking it questions, not by staring at a graph.**

Pick a line of code and Throughline shows what a change there could affect, step
by step, from the database to the button on screen. Every step links to a real
file and line and says why it is there.

![A change to one line of convex/goals.ts, followed through a hook to a button on the goals page](docs/images/ripple.png)

**[Try the live demo](https://throughline-gray.vercel.app)** on three real repos,
with nothing to install. It is slower than running it yourself, and each visitor
can open 15 AI question pages in ten minutes.

> **Status: early.** Ripple, Trace and Ask all work. See [known limits](#known-limits).

## What it does

- **Ripple:** what could a change to this line affect, directly and indirectly?
- **Trace:** ask "what happens when a user creates a goal?" and get the steps in
  order, from the page to the database. Or pick from a list of actions.
- **Ask:** questions about the whole repo, or about any file, function or step.
  Every statement in the answer links to the line it came from.
- **Two small diagrams:** which pages use which data, and where each step of one
  request runs. Never the whole graph.

![Pages of the app joined to the database tables they use, with one page picked](docs/images/map.png)

![One request drawn in three lanes, screen, server and database, next to its steps](docs/images/request.png)

![A plain-English question, the action it matched, and the steps down to the database](docs/images/ask.png)

![A question about one line, answered with a link to the line that shows it](docs/images/answer.png)

Code analysis finds the connections, not AI. Each one is labelled **proven** (the
code leaves one possibility) or **likely** (there is some doubt). What it cannot
follow is reported as a gap, never guessed.

AI (Gemini) does two jobs:

- **It matches your question to an action** the analysis found, or picks which files
  to read when no action fits. It chooses from lists, so it cannot add an action, a
  step or a file, and at this point it sees only names and file paths.
- **It explains code in Ask,** from those files or from code the analysis picked. Each statement
  must copy words from a line, and is dropped if they are not on it. That proves the line is real, not that the explanation is right.

## Measured results

Answer keys were written from the source by hand or with simple scripts, then
compared with what the tool found.

| What | Repo | Right | Missed | Invented |
|---|---|---|---|---|
| `fetch` to its Next.js route | lost-and-found-app | 37/37 | 0 | 0 |
| | shadcn-ui/taxonomy | 5/5 | 0 | 0 |
| Code to its database table | raqam-ai (Convex) | 178/178 | 0 | 0 |
| | lost-and-found-app (Mongoose) | 80/80 | 0 | 0 |
| | a16z-infra/ai-town (Convex) | 106/106 | 0 | 0 |

**Questions about what happens:** the AI's first pick was the right action for 21 of
24 questions over three repos; matching words without AI got 8.

**Questions about a whole repo:** 24 of 26 answers cited a file that holds the
answer. Search by meaning, which we tried first, got 10 of 14 where this got 14.
See [0010](docs/decisions/0010-ask-anything.md).

**Questions about one place in the code:** 10 of 10 on questions written after the
instructions were final, and 13 of 14 on the ones used to tune them.

We wrote all these questions ourselves, so expect less from other people's.

The scores in the table are **after** fixing what the first runs got wrong, so expect
lower ones on new repos. The first runs' mistakes are in
[docs/decisions](docs/decisions).

**Trace and Ripple** were scored against ten answers each, written from the source
before running the tool:

| | Expected | Found | Missed | Extra |
|---|---|---|---|---|
| Trace steps | 55 | 54 | 1 | 2, both real calls |
| Ripple lines | 72 | 48 | 24 | 234, not sorted into true and noise |

**Ripple is the weak part:** it misses a third of what matters and lists far too
much. The answers were written by an AI assistant that helped build this, and no
person has checked them yet. See [0012](docs/decisions/0012-by-hand.md).

## Known limits

- TypeScript with Next.js App Router, Convex or Mongoose. Only `fetch` calls are
  followed across the network, not axios or server actions.
- Convex tables need the repo's dependencies installed; without them more
  connections become gaps.
- Ripple does not follow a value into the function or callback it is passed to.

More in [docs/decisions](docs/decisions), one short page per design choice.

## Try it

Needs Python 3.12, Node.js, [uv](https://docs.astral.sh/uv/) and Linux or macOS.

```bash
uv sync
uv run throughline add path/to/repo     # analyse a repo, about a minute
uv run throughline serve                # start the API, and leave it running

cd web                                  # in a second terminal
npm install
npm run build && npm start              # then open http://localhost:3000
```

To ask in plain English, get a [Gemini key](https://aistudio.google.com/apikey)
(free ones work) and set `GEMINI_API_KEY` before `throughline serve`. On a free
key Google may use what is sent, so use a paid one for private repos. Everything
else works without a key.

Or stay in the terminal: `uv run throughline ripple <repo> convex/goals.ts 148`

To put a demo online without the engine, save every answer in one file first:
`uv run throughline freeze demo.db <repo>...`. See
[0009](docs/decisions/0009-demo.md).

The analysed repo is only read. Its code is never run.

## Built on CodeBoarding

Throughline is a fork of [CodeBoarding](https://github.com/CodeBoarding/CodeBoarding)
(MIT, © 2025 CodeBoarding). Thank you to its authors.

| From CodeBoarding | Built for Throughline |
|---|---|
| The analysis engine: finds functions and who calls whom | `throughline/`: network links, database steps, Ripple, Trace, Ask, the API |
| Everything outside the folders on the right | `web/`: the web app |
| | `demo/`: the public demo's API |
| | `evals/`: answer keys and scoring |
| | `feasibility/`, `tests/throughline/`, `docs/decisions/` |

CodeBoarding's usage tracking is **off** here unless you turn it on; see
[TELEMETRY.md](TELEMETRY.md). Its own README is
[in its repo](https://github.com/CodeBoarding/CodeBoarding#readme).

[MIT License](LICENSE)
