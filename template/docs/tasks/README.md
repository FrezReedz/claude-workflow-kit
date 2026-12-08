# Tasks

## The Cola
The ordered queue of cards. `/work` takes the first `todo` row whose dependencies are all `done`. Reorder rows
to change priorities; the user has the last word on order. Status: `todo`, `doing`, `done`, `blocked` (say on what).

| # | Card | Title | Depends on | Risk | Status |
|---|---|---|---|---|---|
| 1 | <ID> | <short title> | — | low | todo |

## Backlog
Ideas not yet shaped into cards. When one is ready (goal, criteria, paths), write its card from `_card.md` and
add a Cola row.

- <idea, one line>
