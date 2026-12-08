---
name: ticket
description: Run one card end to end - prepare it, lock its whitelist, implement test first, run tests and lint, get a clean-context review when its risk is medium or high, then close and commit it. Use for every change to protected paths.
argument-hint: "<card ID>"
---

# Run card $ARGUMENTS

Goal: the card's criteria met and proven by tests that ran, with the diff inside the card's whitelist, closed
and committed. The reasons behind each step are in `docs/WORKFLOW.md` sections 3 and 4. The order matters:
the lock comes before code, and the review sees the finished change.

1. **Prepare.** Open `docs/tasks/<ID>-*.md`; if there is none, write it from `docs/tasks/_card.md`. It needs a
   goal, the why, a risk (low, medium, high), criteria you can test, and a whitelist block naming every path it
   may touch. Read only the code the card touches. Check external APIs and tools in `docs/FACTS.md` or their
   official source, and add new facts there with the source.
2. **Lock.** `python tools/kit/hooks.py lock docs/tasks/<card file> --attempt <N>` (1, or 2 on the retry).
   Protected paths outside the whitelist stay refused. If the card truly needs another path, add it to the
   whitelist with a reason and lock again.
3. **Implement**, test first where the code is testable: a failing test, then the code that passes it. Keep to
   the card; write anything else you notice into its Evidence as a follow-up.
4. **Check.** Run `test_cmd` and `lint_cmd` from `.claude/kit.json`; fix until both pass. Note the totals.
5. **Review** only when the card's risk is medium or high: spawn the `reviewer` agent with nothing but the card
   path, so it judges the result and not the story of how it was made.
   - APPROVED: go to step 6.
   - REJECTED on attempt 1: fix exactly its findings, lock with `--attempt 2`, then steps 4 and 5 again.
   - REJECTED on attempt 2: stop coding. Tell the user the card needs re-scoping (split it, or change its
     criteria) and propose the new cards. The lock refuses a third attempt.
   For low risk, step 4 is the final check.
6. **Close.** In the card: Status `done`, Attempts, one Evidence line (tests, lint, verdict). Mark the Cola row
   `done`, run `python tools/kit/hooks.py unlock`, update the active-card line in `docs/STATE.md`, and commit the
   card's changes with a `Card: <ID>` trailer line. If the commit gate refuses, do what it says; never
   `--no-verify`.
