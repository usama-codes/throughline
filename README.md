# Throughline

**Understand a TypeScript codebase by asking it questions, not by staring at a graph.**

Pick a line of code and Throughline shows what a change there could affect, step
by step, from the database to the button on screen. Every step links to a real
file and line and says why it is there.

![A change to one line of convex/goals.ts, followed through a hook to a button on the goals page](docs/images/ripple.png)

> **Status: early.** Ripple works, and Trace works from a list of actions. Asking
> in plain English is next. There is no public demo yet.

## What it does

- **Ripple:** what could a change to this line affect, directly and indirectly?
- **Trace:** what runs when someone clicks this, in order, from the page to the
  database? You pick from a list of actions; plain-English questions are next.
- **Ask** *(planned)*: questions about any file, function or step.

![What runs when a goal is saved: two branches, each followed to the database](docs/images/trace.png)

Code analysis finds the connections, not AI. Each one is labelled **proven** (the
code leaves one possibility) or **likely** (there is some doubt). What it cannot
follow is reported as a gap, never guessed. No AI is used yet.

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

These are the scores **after** fixing what the first runs got wrong, so expect
lower ones on new repos. The first runs' mistakes are in
[docs/decisions](docs/decisions). **Ripple and Trace are not measured yet.**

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

Or stay in the terminal: `uv run throughline ripple <repo> convex/goals.ts 148`

The analysed repo is only read. Its code is never run.

## Built on CodeBoarding

Throughline is a fork of [CodeBoarding](https://github.com/CodeBoarding/CodeBoarding)
(MIT, © 2025 CodeBoarding). Thank you to its authors.

| From CodeBoarding | Built for Throughline |
|---|---|
| The analysis engine: finds functions and who calls whom | `throughline/`: network links, database steps, Ripple, Trace, the API |
| Everything outside the folders on the right | `web/`: the web app |
| | `evals/`: answer keys and scoring |
| | `feasibility/`, `tests/throughline/`, `docs/decisions/` |

CodeBoarding's usage tracking is **off** here unless you turn it on; see
[TELEMETRY.md](TELEMETRY.md). Its own README is
[in its repo](https://github.com/CodeBoarding/CodeBoarding#readme).

[MIT License](LICENSE)
