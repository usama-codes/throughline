# 0005: How the web app is built

Date: 2026-12-29. Chosen by the project owner: **A, Next.js with a small Python API.**

## Options
- **A. Next.js and a Python API.** The engine is already Python. Two parts to run.
- **B. Python API and plain React.** Simpler to host.
- **C. Next.js with saved results.** Cheapest, but nobody can analyse their own repo.

## How it works
- `throughline add` analyses a repo once and saves the graph in `~/.throughline`.
- `throughline/api.py` lists repos and files and answers Ripple questions.
- `web/` is the site. Its server calls the API, so the browser never does and the
  API can stay private. The code appears at once; the Ripple follows when ready.
- The open file, line and change are in the address, so any view can be shared.

## Safety
- Only source files tracked by git are listed or served. `.env.local` is never
  readable, and neither is a link pointing outside the repo.
- One Ripple runs at a time, because each can use about 800 MB. Answers are kept
  in memory, so asking again is quick.
- The API listens on this computer only and has no login. It is not ready to be
  put on the internet by itself.

## Known limits
- A first Ripple on raqam-ai took 5 to 8 seconds in the browser on an 8 GB laptop.
- Repos are added from the terminal, not from the site.
- After editing a repo, run `throughline add` again to refresh the results.
