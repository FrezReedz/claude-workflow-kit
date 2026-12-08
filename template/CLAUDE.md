# <Project name>

<!-- Fill in the placeholders. This file loads every session: keep it short and true. -->
- **What it is:** <one line: what the project does and for whom>
- **Stack:** <languages, frameworks, key tools>
- **Run / test / lint:** `<run>` · `<test>` · `<lint>` (also `test_cmd` and `lint_cmd` in `.claude/kit.json`)

## Where things live
- `docs/STATE.md`: where the work stands and the exact next step. The session-start hook prints it.
- `docs/tasks/README.md`: the Cola, the ordered queue of cards. One card per change: `docs/tasks/<ID>-<slug>.md`.
- `docs/WORKFLOW.md`: lanes by risk, a card's life, review, closing, pushing. Read it before your first card.
- `docs/DECISIONS.md` (the user's decisions), `docs/FACTS.md` (verified external facts with sources),
  `docs/LESSONS.md` (mistakes that repeated), `docs/knowledge/INDEX.md` (what the project has learned).
  Search them with Grep and read only what the task needs: they grow, your context should not.

## The loop
`/work` resumes the active card or takes the next Cola row; `/ticket <ID>` runs one card (lock, test first,
check, a clean-context review only for medium or high risk, close); `/wrap` closes the session (STATE, Cola,
commits with a `Card: <ID>` trailer, push and pull request). Paths listed in `protected` in `.claude/kit.json`
can be edited only while a card is locked and lists them; when the hook refuses, it says why and what to do.

## Invariants
<!-- The few rules every change must keep, each with its reason, so you can judge the edge cases. -->
- <rule> - because <reason>.
- Ask the user before anything that cannot be undone (deleting data, rewriting pushed history, spending
  money), because a wrong guess there costs more than a question.

## Language
Talk to the user in the language set in `.claude/kit.json` (`language`). <Code, comments and commit messages: English.>
