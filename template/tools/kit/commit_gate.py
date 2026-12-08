#!/usr/bin/env python3
"""Commit gate, run by .githooks/commit-msg with the path of the commit message file.

Why: big changes to protected code should trace back to a card, and very big ones should be split
(a reviewer cannot judge 1,000 lines at once). The rules read .claude/kit.json:
  lines changed in `protected` paths > card_required_lines  ->  the message needs `Card: <ID>`
  lines changed in `protected` paths > max_lines            ->  it also needs `Split-Waiver: <reason>`
  lint_cmd, if set, runs when the commit touches a protected path (every commit if none are set)
A value of 0 turns that limit off. Exit 1 refuses the commit and says why.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooks  # noqa: E402  (the kit's own module: config loading and glob matching)

CARD_RE = re.compile(r"^Card:[ \t]*([A-Za-z0-9][A-Za-z0-9_.-]*)[ \t]*$", re.MULTILINE)
WAIVER_RE = re.compile(r"^Split-Waiver:[ \t]*\S", re.MULTILINE)
SCISSORS = "# ------------------------ >8 ------------------------"


def clean_message(text):
    """The message as git will store it: comment lines and everything below the scissors line dropped."""
    kept = []
    for line in text.splitlines():
        if line.startswith(SCISSORS):
            break
        if not line.startswith("#"):
            kept.append(line)
    return "\n".join(kept)


def count_lines(numstat_z, protected):
    """Parse `git diff --cached --numstat -z --no-renames`: (lines in protected paths, staged protected paths).

    With no protected globs every staged path counts as touched but no lines count (no size rules)."""
    lines, touched = 0, []
    for record in numstat_z.split("\0"):
        parts = record.split("\t", 2)
        if len(parts) != 3 or not parts[2]:
            continue
        added, removed, path = parts
        if protected and not hooks.match_any(path, protected):
            continue
        touched.append(path)
        if protected:  # binary files show '-' and count as 0
            lines += sum(int(n) for n in (added, removed) if n.isdigit())
    return lines, touched


def decide_commit(message, lines, cfg):
    """'' lets the commit through; any other text is the reason for refusing it."""
    text = clean_message(message)
    need_card = int(cfg.get("card_required_lines") or 0)
    max_lines = int(cfg.get("max_lines") or 0)
    if need_card and lines > need_card and not CARD_RE.search(text):
        return (f"this commit changes {lines} lines in protected paths (limit {need_card} without a card). "
                "Add a trailer line `Card: <ID>` naming the card it implements.")
    if max_lines and lines > max_lines and not WAIVER_RE.search(text):
        return (f"this commit changes {lines} lines in protected paths (limit {max_lines}). Split the card into "
                "smaller ones, or add `Split-Waiver: <reason>` when it truly cannot be split.")
    return ""


def git(args, root):
    # Keep the GIT_* environment: inside a hook, GIT_INDEX_FILE names the index being committed.
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main(argv):
    if len(argv) != 2:
        print("usage: commit_gate.py <commit message file>", file=sys.stderr)
        return 2
    top = git(["rev-parse", "--show-toplevel"], Path.cwd())
    root = Path(top.stdout.strip()) if top.returncode == 0 else hooks.ROOT
    cfg, warning = hooks.load_config(root if (root / hooks.CONFIG).is_file() else hooks.ROOT)
    if warning:
        print(f"commit-gate: {warning}", file=sys.stderr)
    if git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], root).returncode == 0:
        return 0  # a merge brings in work that was gated on its own branch
    diff = git(["diff", "--cached", "--numstat", "-z", "--no-renames"], root)
    if diff.returncode:
        print(f"commit-gate: git diff failed, commit allowed: {diff.stderr.strip()}", file=sys.stderr)
        return 0
    protected = cfg.get("protected") or []
    lines, touched = count_lines(diff.stdout, protected)
    message = Path(argv[1]).read_text(encoding="utf-8", errors="replace")
    reason = decide_commit(message, lines, cfg)
    if reason:
        print(f"commit-gate: {reason}", file=sys.stderr)
        return 1
    lint = str(cfg.get("lint_cmd") or "").strip()
    if lint and touched:
        print(f"commit-gate: running lint_cmd: {lint}", file=sys.stderr)
        if subprocess.run(lint, shell=True, cwd=str(root)).returncode:
            print("commit-gate: lint_cmd failed; fix what it reports, then commit again.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
