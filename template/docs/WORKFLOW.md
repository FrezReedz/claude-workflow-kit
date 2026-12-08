# Workflow

How work moves from an idea to a merged change. Each rule says when it applies and why, so you can judge the
cases it does not foresee. The tools behind it live in `tools/kit/` and read `.claude/kit.json`.

## 1. Cards and the Cola
- Every change to protected code is a **card**: `docs/tasks/<ID>-<slug>.md`, made from `docs/tasks/_card.md`.
  The ID is the file name up to its first `-`. Why: a card states the goal and how to tell it is done before any
  code exists, so the work can be checked against something other than its own author's memory.
- The **Cola** (`docs/tasks/README.md`) is the ordered queue. Work takes its first `todo` row whose
  dependencies are `done`. Why: one agreed order means nobody (human or agent) has to re-plan at every session.
- A card is sized so one session can finish it: a goal, testable criteria and a whitelist of the paths it may
  touch. If you cannot list the paths, the card is not ready; split it or ask.
- Changes outside protected paths (docs, notes, the Cola itself) need no card.

## 2. Lanes by risk
Set **Risk** on every card. It decides how much checking the change gets, because review costs time and
tokens and pays off only where a mistake is expensive.

| Risk | When | Final check |
|---|---|---|
| low | small, local, easy to revert; tests cover it | your own run of tests and lint |
| medium | touches shared code, data formats, user-visible behaviour | + one `reviewer` pass |
| high | security, money, data loss, migrations, anything hard to undo | + one `reviewer` pass; tell the user before merging |

When unsure between two levels, take the higher one.

## 3. A card's life
1. **Prepare**: check the card (goal, why, risk, criteria, whitelist). Read only the code it touches. Facts about
   external APIs or tools come from `docs/FACTS.md` or the official source, and new ones go into FACTS with
   their source. Why: a wrong assumption costs a whole attempt.
2. **Lock**: `python tools/kit/hooks.py lock docs/tasks/<card>.md [--attempt N]`. The edit guard then allows the
   protected paths in the card's whitelist and nothing else. Why: it keeps a card from spreading into
   unrelated code, which is what makes it reviewable.
3. **Implement**, test first where the code is testable. Things you notice outside the card go into its
   Evidence as follow-ups, not into the diff.
4. **Check**: run `test_cmd` and `lint_cmd`. Record the totals in the card's Evidence.
5. **Review** (medium and high only): see section 4.
6. **Close**: Status `done`, Attempts and a one-line Evidence; the Cola row `done`; `hooks.py unlock`; the
   STATE active-card line; one commit with a `Card: <ID>` trailer.

## 4. Review and the two attempts
- The `reviewer` agent gets only the card path, starts with a clean context, re-runs tests and lint, and
  answers **APPROVED** or **REJECTED** with findings (path, line, cause, failure, fix). Why clean: a reviewer
  who watched the work being done tends to accept its reasons; one that sees only the card and the diff judges
  the result.
- One final check per card, never one per step: checks in the middle catch little that the final one misses,
  and each costs a full read of the context.
- **REJECTED on attempt 1**: fix exactly the findings, lock with `--attempt 2`, check, review again.
- **REJECTED on attempt 2**: stop coding. Two rejections mean the card is wrong (too big, unclear criteria, a
  wrong assumption). Tell the user, re-scope it into new cards, and start those fresh. The lock refuses a third
  attempt so this cannot slide.

## 5. Delegation
Work in the main session by default. On long runs, **dispatch mode** spawns one `card-runner` per card: it runs
the whole card in a fresh context and returns a short report, so the main session stays small. Use it when the
prompt hook shows the context growing past what you want to re-read on every turn; skip it for a card or two.
There is no separate implementer: the runner, or you, writes the code.

## 6. Commits, push and pull requests
- One commit per closed card with `Card: <ID>`; docs-only work in its own commit. The commit gate (opt-in,
  `.githooks/commit-msg`) refuses protected changes over `card_required_lines` without the trailer, and over
  `max_lines` without `Split-Waiver: <reason>`, because big unsplit changes are where review fails.
- Never skip hooks (`--no-verify`) or force-push: the guard refuses both. Fix what the hook reports instead.
- Work happens on `work_branch`; pull requests go to `main_branch`, normally once per session at `/wrap`:
  `python tools/kit/pr.py --push --title "..." --body-file .tmp/pr-body.md`. With `push: "ask"` (the default)
  ask the user before pushing; `"auto"` means the user has agreed to pushes at every close.

## 7. Signals instead of rules
The prompt hook prints the context size, the session time and the active card before every message. Use them
to decide when to dispatch, when to wrap up and start a fresh session, or when a card is dragging. There is no
turn limit: stop when the Cola is empty, when a card needs the user, or when the user says so.

## 8. Asking the user
Ask only about what you cannot find out yourself: product behaviour, looks, scope, credentials, anything
irreversible. Ask in one short numbered list, with your recommendation first. Write the answer into
`docs/DECISIONS.md` so nobody asks again.
