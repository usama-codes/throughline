# 0012: Trace and Ripple against answers written by hand

Date: 2026-12-30.

Ten traces and ten ripples, five of each from raqam-ai and lost-and-found-app, were
written from the source code and committed before the tool was run on them. Claude,
an AI assistant that had helped to build the tool, wrote them. **A person has not
checked them yet**, and the goal is twenty of each. `evals/by-hand.md` says how the
lines were chosen. Run `python -m evals.score_by_hand` to repeat it.

| | Expected | Found | Missed | Extra |
|---|---|---|---|---|
| Trace steps | 55 | 54 | 1 | 2 |
| Ripple lines | 72 | 48 | 24 | 234 |

**Trace:** both extra steps are real calls the answers left out, so nothing was
invented. The missed step is an email being sent, because only network and
database steps are followed.

**Ripple:** it finds two thirds of what matters and names many more lines. "Extra"
is not the same as wrong: some are true results left out by hand, and some are
noise. They have not been sorted one by one.

## Why Ripple misses
- One field is lost when a list is rebuilt with `.map` in a `useMemo`. For the name
  of a goal it found 0 of 9 and followed `goals.length` instead.
- A value is not followed into the function it is passed to.
- A value that is saved is not followed to the code that reads it later.

Nothing was tuned after seeing these scores. The next work on Ripple should start
here, and be scored on new answers.
