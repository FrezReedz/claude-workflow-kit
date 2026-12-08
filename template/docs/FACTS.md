# Facts

Verified facts about things outside this repository: APIs, libraries, services, file formats, limits. Code may
rely on a fact only once it is here with its source, because a remembered or guessed API costs a whole attempt
when it turns out wrong.

## Rules
- Each fact names its source: the official docs URL, the library version and file, or a command you ran and
  its output. Prefer official documentation and the code itself over blog posts and memory.
- Mark what you could not confirm `[unverified]` and say what would confirm it; code that uses it must say so too.
- When a source contradicts a fact, fix the row and note the date. Search this file with Grep.

## Format
| Fact | Source | Checked |
|---|---|---|
| <for example: `POST /v2/items` returns 201 with the new item's id> | <URL or file:line, version> | <YYYY-MM-DD> |
