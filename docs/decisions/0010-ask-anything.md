# 0010: Answering any question about a repo

Date: 2026-12-30. The first page could only match a question to an action, so "how
does login work?" got nothing. The project owner's choice: **try B, and use A if B
is weak.** Weak was defined first: under 80% right on fresh questions.

## Options
- **A. The AI picks from a list.** It sees the actions, and every file with the names
  defined in it. It picks an action, or up to 6 files to read. Chosen.
- **B. Search by meaning.** A model turns pieces of code into numbers in advance, and
  the pieces closest to the question are read.

## What the test showed
Both used the same model, prompt and checks to write the answer. "Right" means it
cites a file the answer key accepts (`evals/score_repo_questions.py`).

| 14 fresh questions, run once | Right | Partly | Wrong |
|---|---|---|---|
| A | 14 | 0 | 0 |
| B, with `bge-small-en-v1.5` on our own machine | 10 | 2 | 2 |

One "wrong" answer of B was true but cited a file the key did not list. Even then it
is 11 of 14, under the bar. B reads scattered pieces, so it saw how a login token is
made but not the line that says "7 days". It also needs about five minutes to index
the three repos. Gemini's own search model found the right file more often, but its
free tier allows 1,000 texts a day and raqam-ai alone needs 795.

## How it works (`throughline/question.py`, `throughline/answer.py`)
1. One AI call sees names only, no code. It answers with numbers from the lists, and
   other numbers are dropped. An action wins over files, because steps found by code
   are surer than an explanation by AI.
2. If it picks nothing, it is asked once more with more thinking.
3. For files, a second call reads up to 2,000 lines. Every statement must quote a
   real line, as in 0008.

## Measured on the final version
| Questions | Right | Wrong | Gemini gave no answer |
|---|---|---|---|
| 12 written before this version saw them | 10 | 1 | 1 |
| The 14 above, again | 14 | 0 | 0 |
| 24 about actions, from 0007: picks the action | 21 | 2 | 1 |

The 12 are not fully clean: a first run got 9, which led to three changes (step 2,
two lines in the prompts, and one file added to a key that was too narrow). Before
this change the 24 scored 24. The two misses now go to the files instead of an action.

## Found on the way
- Letting the AI first say whether a question is about an action or about the code
  dropped the 24 to 17. Thinking longer in the first call hurt too.
- On the free tier a call waits 1 to 20 seconds whatever its size. We gave up after
  12, so 8 of 40 questions failed. It is now 30.

## Known limits
- The list of files is sent whole. A repo with thousands of files would need B, or a
  first step that picks folders.
- A file is read from the top, at most 800 lines of it.
- When a repo holds two versions of the same code, the answer may describe either.
