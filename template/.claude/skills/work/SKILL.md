---
name: work
description: Start or resume work in this project. Reads the state, then runs the active card or the next one in the Cola, card after card. Use when the user says to start, continue or resume, or types /work.
argument-hint: "[card ID | dispatch]"
---

# Start or resume work

Goal: pick up exactly where the last session stopped, then move the Cola forward one card at a time until it is
empty, a card needs the user, or the user says stop.

1. **Read the state.** The session-start hook printed `docs/STATE.md`; open the file only if the print was cut.
   It is the only handoff between sessions, so trust it over your guesses, and check it against `git status`
   (also printed) when they disagree.
2. **Pick the card**, in this order:
   - the active card in STATE, if its status is not `done`: resume it at the step STATE names;
   - the card in `$ARGUMENTS`, if it names one;
   - the first `todo` row of the Cola (`docs/tasks/README.md`) whose dependencies are `done`.
   If none qualifies, say so, suggest the next card to write from the backlog, and stop.
3. **Run it.** By default run `/ticket <ID>` here. In dispatch mode (`$ARGUMENTS` is `dispatch`, or STATE says
   so) spawn one `card-runner` agent per card, passing only `Card: <ID>` and any of the user's decisions for it
   quoted word for word, and relay its report in a few lines. Dispatch keeps this session small on long runs;
   the direct way is simpler for a card or two. Let the context size the prompt hook shows guide the choice.
4. **Keep going.** After each closed card, take the next Cola row. Stop when the Cola is empty, when a card needs
   a decision or a check only the user can make, or when the user says stop. Ask in one short numbered list,
   your recommendation first. Then run `/wrap`.
