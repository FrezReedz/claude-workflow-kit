# <ID> · <title>
<!-- Copy to docs/tasks/<ID>-<slug>.md. The ID is the file name up to its first "-". -->

## Goal
<What is true when this card is done, in one or two sentences, from the user's side.>

## Why
<The reason this matters now. It lets whoever runs the card make sensible calls in cases the criteria miss.>

## Risk
low | medium | high. <One line on why: what breaks, and for whom, if this goes wrong.>

## Criteria
<!-- Each one checkable by a test, a command or a look at the result. These are what the review judges. -->
- [ ] <criterion>
- [ ] <criterion>

## Whitelist
Every path this card may change. `python tools/kit/hooks.py lock` reads the block below: relative paths, globs
allowed (`src/auth/**`, `tests/test_auth*.py`), `#` starts a comment.
```whitelist
<path/or/glob>
```

## Tests
<Which tests prove the criteria: new ones to write first, existing ones to keep green.>

## Status
todo · Attempts: 0/2

## Evidence
<!-- One line when closing: tests and lint totals, review verdict, commit. Follow-ups found on the way below it. -->
