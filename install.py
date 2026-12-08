#!/usr/bin/env python3
"""Install the kit into a project:  python install.py <target-dir> [--git-hooks]

Copies template/ into the target without overwriting anything: files that already exist are listed
and skipped, so running it again only adds what is missing. Creates .claude/kit.json from the example.
--git-hooks also points the target's git at .githooks (git config core.hooksPath .githooks), so the
commit gate runs on every commit; it is opt-in because it replaces any hooks folder you use now.
"""
import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template"
EXECUTABLES = (".githooks/commit-msg", "tools/kit/hooks.py", "tools/kit/commit_gate.py",
               "tools/kit/pr.py", "tools/kit/usage.py")
MERGE_BY_HAND = {
    ".claude/settings.json": "merge the kit's `hooks` and `permissions.deny` entries into yours by hand",
    "CLAUDE.md": "add the kit's 'Where things live' and 'The loop' sections to yours by hand",
}


def template_files(src=TEMPLATE):
    """Every file of the template, as paths relative to it, without Python caches."""
    files = []
    for path in sorted(src.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files.append(path.relative_to(src).as_posix())
    return files


def install(target, src=TEMPLATE):
    """Copy what is missing. Returns (copied, skipped) lists of relative paths."""
    copied, skipped = [], []
    for rel in template_files(src):
        dest = target / rel
        if dest.exists():
            skipped.append(rel)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, dest)
        copied.append(rel)
    config, example = target / ".claude/kit.json", target / ".claude/kit.example.json"
    if not config.exists() and example.exists():
        shutil.copyfile(example, config)
        copied.append(".claude/kit.json")
    if os.name != "nt":
        for rel in EXECUTABLES:
            path = target / rel
            if path.exists():
                path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return copied, skipped


def set_git_hooks(target):
    inside = subprocess.run(["git", "-C", str(target), "rev-parse", "--is-inside-work-tree"],
                            capture_output=True, text=True)
    if inside.returncode != 0:
        print("--git-hooks: the target is not a git repository; run `git init` there, then install again.")
        return 1
    subprocess.run(["git", "-C", str(target), "config", "core.hooksPath", ".githooks"], check=True)
    print("git now runs the hooks in .githooks (core.hooksPath); the commit gate is on.")
    return 0


def main(argv=None):
    if sys.version_info < (3, 9):
        print("The kit needs Python 3.9 or newer.")
        return 1
    parser = argparse.ArgumentParser(description="Install the workflow kit into a project.")
    parser.add_argument("target", help="the project folder")
    parser.add_argument("--git-hooks", action="store_true", help="set core.hooksPath to .githooks (commit gate)")
    args = parser.parse_args(argv)
    target = Path(args.target).resolve()
    if not target.is_dir():
        print(f"No such folder: {target}")
        return 1
    copied, skipped = install(target)
    print(f"Copied {len(copied)} files into {target}.")
    if skipped:
        print(f"Skipped {len(skipped)} files that already exist (nothing was overwritten):")
        for rel in skipped:
            print(f"  {rel}" + (f"  -> {MERGE_BY_HAND[rel]}" if rel in MERGE_BY_HAND else ""))
    status = set_git_hooks(target) if args.git_hooks else 0
    print("\nNext:\n"
          "  1. Fill in CLAUDE.md's placeholders and .claude/kit.json (protected, test_cmd, lint_cmd, forge).\n"
          "  2. Write your first cards in docs/tasks/ and list them in the Cola (docs/tasks/README.md).\n"
          "  3. Start Claude Code in the project and type /work.")
    return status


if __name__ == "__main__":
    sys.exit(main())
