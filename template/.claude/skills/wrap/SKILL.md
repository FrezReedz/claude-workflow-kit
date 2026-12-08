---
name: wrap
description: Close a work session - bring docs/STATE.md up to date (present only), update the Cola, record decisions and facts, commit, then push and open a pull request (asking first unless push is "auto"). Use when the user says wrap up, close or stop, or when /work reaches a stop.
---

# Close the session

Goal: the next session, which remembers nothing of this one, can start from `docs/STATE.md` alone, and the
work is safely committed (and pushed, if the user agrees).

1. **STATE** (`docs/STATE.md`, about 40 lines, present tense): where the work stands, the active-card line, the
   exact next step, what the user must do or decide, open risks marked `[unverified]`. Delete what is no longer
   true: history lives in git log, and a long STATE costs every future session.
2. **Cola** (`docs/tasks/README.md`): closed cards `done`, new cards found this session added in order.
3. **What was learned**: the user's decisions not yet written go to `docs/DECISIONS.md` (quoted, dated); verified
   external facts to `docs/FACTS.md` with their source; domain knowledge that took effort to a fragment in
   `docs/knowledge/` plus its INDEX row; a mistake seen twice to `docs/LESSONS.md`.
4. **Commit** what is not committed yet: each closed card in its own commit with a `Card: <ID>` trailer, the docs
   of this close in one more. If the commit gate refuses, do what it says.
5. **Push and pull request.** Read `push`, `forge`, `main_branch` and `work_branch` in `.claude/kit.json`.
   With `push: "ask"` ask the user first ("push <branch> and open a pull request to <main>?"); with `"auto"` go
   ahead. Write a short body (cards closed, checks, anything to look at) to `.tmp/pr-body.md`, then run
   `python tools/kit/pr.py --push --title "<summary>" --body-file .tmp/pr-body.md`. If a pull request for the
   branch is already open, `git push origin <work_branch>` is enough.
6. **End** with two lines: what this session did, and the exact first thing to type next session (usually `/work`).
