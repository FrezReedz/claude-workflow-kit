# claude-workflow-kit

A small, reusable workflow for building software with [Claude Code](https://code.claude.com/docs): a state file
that hands work from one session to the next, task cards with clear completion criteria, one final review where
the risk is worth it, and a few hooks that stop the slips that cost the most. Plain files and stdlib Python,
nothing to run in the background. Distilled from the workflow of a private game-addon project.

[Leer en castellano](README.es.md)

## Principles
The kit follows the lessons of [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/):
scaffolding that helped weaker models gets in the way of strong ones, so keep only what still pays.

| Principle | In this kit |
|---|---|
| One final check against clear criteria, few retries | Cards state criteria up front; medium and high risk get one clean-context `reviewer` pass; 2 attempts, then re-scope |
| No per-step reviewers or double-check rituals | Low-risk cards close on their own test and lint run |
| Effort through the effort setting, not shouting | No MUST / CRITICAL in prompts; the reviewer sets `effort: high` |
| Goal, reasons and completion criteria; steps only where order matters | Every card has Goal, Why, Criteria; skills number steps only where order matters |
| Say when and why each rule applies | `docs/WORKFLOW.md` gives the reason next to each rule |
| Narrow tools only where they enforce a boundary | The reviewer is read-only; the edit guard is the only hard limit |
| Divide work by context, not by org chart | No mandatory delegation; an optional `card-runner` runs a card in a fresh context |
| Real signals, not artificial caps | Each prompt shows context size, session time and the active card; no turn limit |

## What you get
```
CLAUDE.md                       project brief: placeholders, where state lives, the loop, invariants
.claude/settings.json           hooks wiring and a deny list (git reset --hard, force push)
.claude/kit.json                your settings (created from kit.example.json)
.claude/skills/work|ticket|wrap /work starts or resumes, /ticket runs one card, /wrap closes the session
.claude/agents/card-runner.md   runs one whole card in a fresh context (optional)
.claude/agents/reviewer.md      read-only, clean-context final check: APPROVED or REJECTED with findings
.githooks/commit-msg            runs the commit gate (opt-in)
tools/kit/hooks.py              session start, prompt signals, edit guard, card lock CLI, selftest
tools/kit/commit_gate.py        Card trailer and size rules for protected paths, then your lint
tools/kit/pr.py                 opens the pull request on GitHub or Bitbucket
tools/kit/usage.py              where your tokens go, from the local session transcripts
docs/STATE.md                   the handoff: present only, about 40 lines
docs/WORKFLOW.md                lanes by risk, a card's life, review, close, push
docs/tasks/README.md, _card.md  the Cola (the ordered queue) and the card template
docs/DECISIONS.md, FACTS.md, LESSONS.md, knowledge/INDEX.md   what the project must not forget
```

## Install
Needs Python 3.9+ and git; on Windows, Git Bash (Claude Code runs hooks through it).
```
git clone <this repository> claude-workflow-kit
python claude-workflow-kit/install.py path/to/your-project            # add --git-hooks for the commit gate
```
The installer copies what is missing and never overwrites: existing files are listed and skipped. If your
project already has `.claude/settings.json` or `CLAUDE.md`, merge the kit's parts in by hand (it tells you
which). `--git-hooks` runs `git config core.hooksPath .githooks` in the project; leave it out if you already
use another hooks folder. Then fill in `CLAUDE.md` and `.claude/kit.json`, write a first card, and start Claude
Code in the project. Check the hooks with `python tools/kit/hooks.py selftest`.

## Daily use
1. `/work`: reads STATE, resumes the active card or takes the first ready row of the Cola. `/work dispatch`
   runs each card in its own `card-runner` context, which keeps long sessions small.
2. `/ticket <ID>`: prepare, lock, test first, check, review (medium and high risk), close and commit. The lock
   is `python tools/kit/hooks.py lock docs/tasks/<card>.md`; `status` and `unlock` do what they say.
3. `/wrap`: rewrites STATE for the next session, updates the Cola, records decisions and facts, commits, and
   pushes and opens the pull request (asking you first unless `push` is `auto`).

Before each message Claude sees one line such as
`[kit] context ~87k tokens · session 1h12m · card T12 attempt 1/2 (locked)`, and at session start the reply
language, the lock, STATE, `git status` and the last three commits.

## Configuration: `.claude/kit.json`
| Key | Default | Meaning |
|---|---|---|
| `language` | `"en"` | Language Claude replies in (`"en"`, `"es-ES"`, or any tag) |
| `forge` | `"none"` | `"github"`, `"bitbucket"` or `"none"`, for `pr.py` |
| `main_branch` / `work_branch` | `"main"` / `"develop"` | Pull requests go from the work branch to the main one |
| `protected` | `[]` | Globs that need a locked card to edit, e.g. `["src/**", "tests/**", "tools/kit/**", ".claude/settings.json"]`. Empty: no edit guard |
| `test_cmd` / `lint_cmd` | `""` | Your commands; the commit gate runs `lint_cmd` |
| `card_required_lines` | `80` | Over this many changed lines in protected paths, a commit needs `Card: <ID>` (0 = off) |
| `max_lines` | `300` | Over this, it also needs `Split-Waiver: <reason>` (0 = off) |
| `push` | `"ask"` | `"ask"`: Claude asks before pushing; `"auto"`: it pushes at every close |

Globs: `**/` is any folders or none, `**` anything, `*` and `?` stay within one folder, `dir/` means `dir/**`;
case is ignored. Protect `tools/kit/**` and `.claude/settings.json` if you want the guard to guard itself.

## Pull requests
`python tools/kit/pr.py --push --title "..." --body-file .tmp/pr-body.md` (`--dry-run` shows what it would do).
- **github**: runs `gh pr create`; install the [GitHub CLI](https://cli.github.com) and `gh auth login`.
- **bitbucket**: calls the Bitbucket Cloud REST API 2.0 (`POST /repositories/{workspace}/{repo}/pullrequests`),
  with workspace and repo taken from `git remote get-url origin`. Credentials come only from environment
  variables: `BITBUCKET_TOKEN`, either an [API token](https://support.atlassian.com/bitbucket-cloud/docs/using-api-tokens/)
  with Bitbucket scopes including pull request write, or a repository / project / workspace
  [access token](https://support.atlassian.com/bitbucket-cloud/docs/using-access-tokens/) with `pullrequest:write`.
  It is sent as `Authorization: Bearer`; set `BITBUCKET_EMAIL` as well to send an API token with Basic auth
  instead. App passwords are being retired by Atlassian and are not supported.
- **none**: prints the push command; open the pull request in your forge's web page.

## Usage report
`python tools/kit/usage.py --since 2026-12-01` reads this project's transcripts under `~/.claude/projects/`
(or `$CLAUDE_CONFIG_DIR`) and prints calls and tokens per category for the main sessions and for subagents,
weighted units (input 1, cache write 1.25, cache read 0.1, output 5), the context per call (median, p90, max),
compactions and the most used tools. Use it to see whether re-reading context or subagents dominate.

## Keeping the prompts healthy
Every few weeks run `claude update`, then `/doctor prompt-audit` in the project: it audits your instructions
(`CLAUDE.md`, skills) and needs a recent Claude Code, hence the update. Prune what no longer earns its
place; the kit is meant to stay small.

## Honest limits
- The edit guard is a seatbelt for slips, not a sandbox. It sees Edit, Write, MultiEdit and NotebookEdit, and
  a few git commands in Bash and PowerShell. A shell redirect, a script or an alias can still change protected
  files; review and the commit gate are the backstop. It fails open: if the hook breaks, work goes on.
- The shell check drops quotes before reading a command, so a refused flag quoted inside a commit message is
  refused too; write such messages to a file and use `git commit -F`.
- Without Python 3.9+ on PATH the hooks print a notice and do nothing. On Windows they need Git Bash.
- The Bitbucket scope names come from Atlassian's documentation; the exact scope list of an API token for
  creating pull requests was not confirmed on the endpoint's own page. If creation fails with 403, check the
  token's scopes.
- `usage.py` finds the transcripts folder from the project path; for very long paths Claude Code may name it
  differently: pass it with `--dir`. Its numbers are what transcripts record, a guide rather than a bill.
- The elapsed time in the prompt line counts from the transcript's first entry, so a resumed session includes
  the time it was idle.
- Tested in CI on Python 3.11 (Ubuntu and Windows); 3.9 is the intended floor.

## Development
`python -m unittest discover -s tests -v` and `python template/tools/kit/hooks.py selftest`.

## License
[MIT](LICENSE)
