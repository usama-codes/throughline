# 0007: How a plain-English question finds its starting point

Date: 2026-12-30.

## Options
- **A. AI picks from the list of actions; code builds the steps.** Chosen.
- B. Word search only: free, but "add a savings target" does not find "create goal".
- C. AI reads the code and writes the steps: flexible, but it can invent steps.

## How it works (`throughline/question.py`)
1. Code analysis lists the actions, such as clicks, forms and pages.
2. Gemini gets the question and the numbered list, and answers with up to three
   numbers, or none. It must answer in a fixed JSON shape.
3. Any number not on the list is dropped. So the AI can pick the wrong action,
   but it cannot invent one. The page shows what it picked.
4. `trace.js` builds the steps without AI.

## Model: `gemini-3.5-flash-lite`
Gemini was the user's choice. This is a small, cheap model with a free tier, and
picking from a list is a small job. The model is one constant.

Gemini sees function names, button labels, file paths and what each action
reaches. For this job it sees no code. On a free key Google may use this to improve its
products, so use a paid key for private repos.

## Measured (`evals/score_questions.py`)
24 questions over three repos, with the answers written before the first run. In
three of them the app has no such feature, so the right answer is "nothing".

| | Right first pick |
|---|---|
| Gemini | 24/24 |
| Most shared words, no AI | 8/24 |

This is a small, friendly test: Throughline's developers wrote the questions
after seeing the lists. Expect less from strangers' questions.

## Found on the way
- The SDK closes a client nobody holds, even while its request is being sent.
- It retries for minutes by default. Now: one quick retry (see 0008).
- The free tier allows 15 questions a minute. Past that, the page says so and the
  list still works. Repeated questions are answered from memory.

## Known limits
- A question can only find actions the analysis found.
- No daily spending cap yet. It is needed before a public demo.
