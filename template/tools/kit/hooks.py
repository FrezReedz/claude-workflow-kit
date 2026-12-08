#!/usr/bin/env python3
"""Kit hooks and the card lock (stdlib only, Python 3.9+).

Claude Code runs this file from .claude/settings.json with the hook's JSON on stdin:
  session-start  prints the reply language, the lock, docs/STATE.md, git status and the last commits
  prompt         prints one line of real signals: context size, session time, active card
  pretool        refuses edits to `protected` paths unless the locked card's whitelist lists them,
                 and git commands that destroy work or skip checks (a seatbelt, not a sandbox)
CLI: lock docs/tasks/<card>.md [--attempt N] | unlock | status | selftest
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ".claude/kit.json"
LOCK = ".tmp/kit-lock.json"
DEFAULTS = {"language": "en", "forge": "none", "main_branch": "main", "work_branch": "develop", "protected": [],
            "test_cmd": "", "lint_cmd": "", "card_required_lines": 80, "max_lines": 300, "push": "ask"}
LANGUAGES = {"en": "English", "es-ES": "Spanish (Spain)"}
MAX_ATTEMPTS = 2
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
STATE_LINES, STATUS_LINES, OUT_CAP, GIT_BUDGET, TAIL_BYTES = 60, 30, 9000, 3.5, 1_000_000
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


# ---------------------------------------------------------------- config, lock, paths
def load_config(root=ROOT):
    """Return (config, warning). A missing file means defaults; a broken one also warns."""
    cfg, path = dict(DEFAULTS), Path(root) / CONFIG
    if not path.is_file():
        return cfg, ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as exc:
        return cfg, f"{CONFIG} unreadable ({exc}); using defaults"
    cfg.update(data)
    return cfg, ""


def load_lock(root=ROOT):
    try:
        data = json.loads((Path(root) / LOCK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_lock(root, data):
    tmp = Path(root) / ".tmp"
    tmp.mkdir(exist_ok=True)
    if not (tmp / ".gitignore").exists():
        (tmp / ".gitignore").write_text("*\n", encoding="utf-8")
    (Path(root) / LOCK).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def norm(path):
    """Forward slashes, no surrounding blanks, no leading './'."""
    return re.sub(r"^(\./)+", "", str(path).strip().replace("\\", "/"))


def native(path):
    """On Windows, a Git Bash path such as /c/dev/x becomes c:/dev/x."""
    m = re.match(r"^/([A-Za-z])(/.*)?$", str(path)) if os.name == "nt" else None
    return f"{m.group(1)}:{m.group(2) or '/'}" if m else str(path)


def rel_to(path, root):
    """`path` relative to `root` with forward slashes, or None when it lies outside."""
    try:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))  # ignores case on Windows
    except ValueError:  # another drive on Windows
        return None
    rel = rel.replace("\\", "/")
    return None if rel == ".." or rel.startswith("../") else rel


def project_root(target):
    """Nearest folder above `target` holding .claude/kit.json or .git (a git worktree has its own)."""
    for parent in Path(target).parents:
        if (parent / CONFIG).is_file() or (parent / ".git").exists():
            return parent
    return None


def cli_root(path=None):
    return project_root(Path(path or Path.cwd() / "_").resolve()) or ROOT


def glob_regex(pattern):
    """`**/` = any folders (or none), `**` = anything, `*` and `?` stay in one folder, `dir/` = `dir/**`."""
    p = norm(pattern) + ("**" if norm(pattern).endswith("/") else "")
    parts = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    regex = "".join(parts.get(t, re.escape(t)) for t in re.split(r"(\*\*/|\*\*|\*|\?)", p) if t)
    return re.compile(regex + r"\Z", re.IGNORECASE)


def match_any(rel, patterns):
    return any(glob_regex(p).match(norm(rel)) for p in patterns or [] if norm(p))


# ---------------------------------------------------------------- the guard
def edit_decision(rel, cfg, lock):
    """'' allows the edit; any other text is the reason for refusing it."""
    if norm(rel).lower() == LOCK:
        return f"{LOCK} is written only by `python tools/kit/hooks.py lock <card>` and `unlock`."
    if not match_any(rel, cfg.get("protected")):
        return ""
    if not lock:
        return (f"{rel} is protected and no card is locked. Lock the card that covers this change first: "
                "`python tools/kit/hooks.py lock docs/tasks/<card>.md`.")
    if match_any(rel, lock.get("whitelist")):
        return ""
    return (f"{rel} is not in the whitelist of the locked card {lock.get('card')}. If the card truly needs it, "
            "add it to the card's whitelist block (say why in the card) and lock again; otherwise leave it.")


def check_edit(raw_path, cwd):
    target = Path(native(raw_path))
    if not target.is_absolute():
        target = Path(native(cwd or os.getcwd())) / target
    target = Path(os.path.abspath(target))
    root = project_root(target)
    if root is None:
        return ""
    if (root / CONFIG).is_file():
        cfg = load_config(root)[0]
    elif rel_to(root, ROOT) is not None:  # a worktree inside the project without its own kit.json
        cfg = load_config(ROOT)[0]
    else:  # another repository: not ours to guard
        return ""
    rel = rel_to(target, root)
    return edit_decision(rel, cfg, load_lock(root)) if rel else ""


GIT_WORD = re.compile(r"(^|[/\\])git(\.exe)?$", re.IGNORECASE)
SEGMENTS = re.compile(r"[;&|(){}\r\n]")
GLOBAL_ARG_OPTS = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix"}
READ_WORDS = {"--get", "get", "--local", "--global", "--system", "--worktree", "--show-origin", "--show-scope"}
REFUSE = {
    "hard": "`git reset --hard` throws away uncommitted work for good. Use `git stash` or `git reset --soft`; "
            "if the work really must go, the user does it.",
    "force": "A force push rewrites history others may have. Push a new commit; if history must change, the user does it.",
    "verify": "`--no-verify` (or `git commit -n`) skips the project's git hooks: fix what the hook reports. If a "
              "commit message only mentions such a flag, write it to a file and use `git commit -F <file>`.",
    "hooks": "core.hooksPath decides which git hooks run. Reading it (`git config --get core.hooksPath`) is fine; "
             "changing it is the user's call.",
}


def short_flag(word, flag, stops):
    """True when a short-option cluster such as -anm sets `flag` before an option that takes a value."""
    m = re.match(rf"^-[A-Za-z]*?([{flag}{stops}])[A-Za-z]*$", word)
    return bool(m) and m.group(1) == flag


def git_decision(words):
    start = next((i for i, w in enumerate(words) if GIT_WORD.search(w)), None)
    if start is None:
        return ""
    rest, j = words[start + 1:], 0
    while j < len(rest) and rest[j].startswith("-"):  # global options such as -C <dir>
        j += 2 if rest[j] in GLOBAL_ARG_OPTS else 1
    sub, args = (rest[j].lower() if j < len(rest) else ""), rest[j + 1:]
    lowered = [w.lower() for w in rest]
    if any("hookspath" in w for w in lowered):
        reads = [w.lower() for w in args if w.lower() not in READ_WORDS]
        if not (sub == "config" and reads == ["core.hookspath"] and sum("hookspath" in w for w in lowered) == 1):
            return REFUSE["hooks"]
    if sub == "commit" and any(short_flag(a, "n", "mFCcSt") for a in args):
        return REFUSE["verify"]
    if sub == "push" and any(a.startswith(("--for", "+")) or short_flag(a, "f", "o") for a in args):
        return REFUSE["force"]
    if sub == "reset" and any(a.startswith("--ha") for a in args):
        return REFUSE["hard"]
    return ""


def shell_decision(command):
    """Quotes are dropped first, so a refused flag inside a quoted message is refused too (see REFUSE)."""
    text = re.sub(r"[\\`]\r?\n", " ", command).replace('"', " ").replace("'", " ")
    if "--no-veri" in text.lower():
        return REFUSE["verify"]
    return next((r for r in (git_decision(seg.split()) for seg in SEGMENTS.split(text)) if r), "")


def pretool(payload):
    tool, tool_input = payload.get("tool_name") or "", payload.get("tool_input") or {}
    if tool in EDIT_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        return check_edit(raw, payload.get("cwd")) if raw else ""
    if tool in SHELL_TOOLS:
        return shell_decision(str(tool_input.get("command") or ""))
    return ""


# ---------------------------------------------------------------- the lock CLI
def parse_whitelist(text):
    """Entries of the card's first ```whitelist block; blank lines and # comments are dropped."""
    m = re.search(r"^```whitelist[ \t]*\r?\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    entries = (norm(line) for line in (m.group(1).splitlines() if m else []))
    return [e for e in entries if e and not e.startswith("#")]


def whitelist_errors(entries):
    return [e for e in entries if e.startswith("/") or re.match(r"^[A-Za-z]:", e) or ".." in e.split("/")]


def card_id(path):
    """docs/tasks/T12-login-form.md -> T12 (the file name up to its first '-')."""
    return Path(path).stem.split("-")[0]


def cmd_lock(card_path, attempt):
    card = Path(native(card_path))
    entries = parse_whitelist(card.read_text(encoding="utf-8")) if card.is_file() else []
    problem = (f"no card file at {card_path}" if not card.is_file() else
               f"attempt {attempt} refused. A card gets {MAX_ATTEMPTS} attempts; two rejections mean the card is "
               "wrong: re-scope it (split it or change its criteria) and lock the new card."
               if not 1 <= attempt <= MAX_ATTEMPTS else
               f"{card_path} has no ```whitelist block with at least one path." if not entries else
               "whitelist entries must be relative paths inside the project: " + ", ".join(whitelist_errors(entries))
               if whitelist_errors(entries) else "")
    if problem:
        print("lock: " + problem, file=sys.stderr)
        return 1
    root = cli_root(card)
    old = load_lock(root)
    lock = {"card": card_id(card), "path": rel_to(card.resolve(), root) or norm(card), "attempt": attempt,
            "whitelist": entries, "since": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    write_lock(root, lock)
    if old and old.get("card") != lock["card"]:
        print(f"(replaced the lock of card {old.get('card')})")
    print(f"Locked {lock['card']} attempt {attempt}/{MAX_ATTEMPTS}: {len(entries)} whitelist entries.")
    return 0


def cmd_unlock():
    path = cli_root() / LOCK
    print("Unlocked." if path.exists() else "No lock to remove.")
    if path.exists():
        path.unlink()
    return 0


def cmd_status():
    root = cli_root()
    cfg, warning = load_config(root)
    lock = load_lock(root)
    print(f"Project: {root}" + (f"\nWarning: {warning}" if warning else ""))
    print(f"Protected: {', '.join(cfg.get('protected') or []) or '(none: the edit guard is off)'}")
    print(f"Lock: {lock.get('card')} attempt {lock.get('attempt')}/{MAX_ATTEMPTS} since {lock.get('since')}\n"
          f"Whitelist: {', '.join(lock.get('whitelist') or [])}" if lock else "Lock: none")
    return 0


# ---------------------------------------------------------------- signals and session start
def parse_ts(text):
    """ISO time such as 2026-01-02T03:04:05.123Z -> aware datetime, or None."""
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?$", str(text or ""))
    if not m:
        return None
    zone = m.group(3) or "Z"
    zone = "+00:00" if zone == "Z" else (zone if ":" in zone else zone[:3] + ":" + zone[3:])
    return datetime.fromisoformat(f"{m.group(1)}.{(m.group(2) or '0')[:6].ljust(6, '0')}{zone}")


def context_tokens(lines):
    """Tokens in context after the last real model call: its input, both cache kinds and its output."""
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        msg = rec.get("message") if isinstance(rec, dict) else None
        if not isinstance(msg, dict) or rec.get("isSidechain") or msg.get("model") in (None, "<synthetic>"):
            continue
        if isinstance(msg.get("usage"), dict):
            return sum(int(msg["usage"].get(k) or 0) for k in USAGE_KEYS)
    return None


def first_timestamp(path):
    with open(path, "rb") as fh:
        head = fh.read(65536).decode("utf-8", "replace")
    stamps = (parse_ts(m.group(1)) for m in re.finditer(r'"timestamp"\s*:\s*"([^"]+)"', head))
    return next((s for s in stamps if s), None)


def tail_lines(path, size=TAIL_BYTES):
    with open(path, "rb") as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - size))
        return fh.read().decode("utf-8", "replace").splitlines()


def duration(seconds):
    minutes = max(0, int(seconds // 60))
    days, hours, mins = minutes // 1440, minutes // 60 % 24, minutes % 60
    return f"{days}d{hours}h" if days else (f"{hours}h{mins:02d}m" if hours else f"{mins}m")


def active_card(root):
    lock = load_lock(root)
    if lock:
        return f"card {lock.get('card')} attempt {lock.get('attempt')}/{MAX_ATTEMPTS} (locked)"
    try:
        text = (Path(root) / "docs/STATE.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r"Active card:\**[ \t]*([^\s·*]+)[^\n]*", text)
    if not m or m.group(1) in ("—", "-", "none"):
        return ""
    att = re.search(r"attempt\s*(\d+)\s*/\s*\d+", m.group(0))
    return f"card {m.group(1)}" + (f" attempt {att.group(1)}/{MAX_ATTEMPTS}" if att else "") + " (not locked)"


def signals_line(context, elapsed, card):
    parts = [f"context ~{round(context / 1000)}k tokens" if context is not None else "context n/a"]
    parts += ["session " + duration(elapsed)] if elapsed is not None else []
    return "[kit] " + " · ".join(parts + [card or "no active card"])


def payload_root(payload):
    return cli_root(Path(native(payload["cwd"])) / "_") if payload.get("cwd") else ROOT


def on_prompt(payload):
    context = elapsed = None
    path = Path(native(payload.get("transcript_path") or ""))
    if payload.get("transcript_path") and path.is_file():
        context, start = context_tokens(tail_lines(path)), first_timestamp(path)
        elapsed = (datetime.now(timezone.utc) - start).total_seconds() if start else None
    return signals_line(context, elapsed, active_card(payload_root(payload)))


def git_lines(root, args, deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        return [f"(git {args[0]} skipped: time budget used)"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        res = subprocess.run(["git", *args], cwd=str(root), env=env, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=left)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"(git {args[0]} unavailable: {type(exc).__name__})"]
    return [f"(git {args[0]} failed: {res.stderr.strip()[:200]})"] if res.returncode else res.stdout.splitlines()


def session_start(root, source=""):
    cfg, warning = load_config(root)
    lang, lock = str(cfg.get("language") or "en"), load_lock(root)
    out = [f"[kit] Session start{f' ({source})' if source else ''}. Reply to the user in "
           f"{LANGUAGES.get(lang, lang)} (kit.json language: {lang})."]
    out += [f"[kit] Warning: {warning}"] if warning else []
    out.append(f"[kit] Lock: {lock.get('card')} attempt {lock.get('attempt')}/{MAX_ATTEMPTS} since "
               f"{lock.get('since')}" if lock else "[kit] Lock: none")
    out.append("=== docs/STATE.md ===")
    try:
        lines = (Path(root) / "docs/STATE.md").read_text(encoding="utf-8").splitlines()
        more = [f"(... {len(lines) - STATE_LINES} more lines: read the file)"] if len(lines) > STATE_LINES else []
        out += lines[:STATE_LINES] + more
    except OSError:
        out.append("(missing: create it from the kit's template)")
    deadline = time.monotonic() + GIT_BUDGET
    status = git_lines(root, ["status", "--short"], deadline)
    out += ["=== git status --short ===", *status[:STATUS_LINES]]
    out += [f"(... {len(status) - STATUS_LINES} more)"] if len(status) > STATUS_LINES else []
    out += ["=== git log --oneline -3 ===", *git_lines(root, ["log", "--oneline", "-3"], deadline)]
    text = "\n".join(out)
    return text if len(text) <= OUT_CAP else text[:OUT_CAP] + f"\n(... cut at {OUT_CAP} characters)"


# ---------------------------------------------------------------- selftest and main
def selftest():
    """A quick smoke test of the guard and the lock; tests/test_kit.py in the kit's repo covers the rest."""
    cfg = dict(DEFAULTS, protected=["src/**", "tests/"])
    lock = {"card": "T1", "attempt": 1, "whitelist": ["src/app.py"]}
    checks = [
        ("glob", [match_any("src/a/b.py", ["src/**"]), match_any("src/a/b.py", ["src/*"]),
                  match_any("x/a.py", ["**/a.py"]), match_any("TESTS/y", ["tests/"])], [True, False, True, True]),
        ("edit rules", [bool(edit_decision(r, cfg, k)) for r, k in (("docs/x.md", None), ("src/app.py", None),
                        ("src/app.py", lock), ("src/b.py", lock), (LOCK, lock))], [False, True, False, True, True]),
        ("shell allowed", [shell_decision(c) for c in ("git push origin main", "git log -n 3",
                           "git config --get core.hooksPath", "git reset --soft HEAD~1")], [""] * 4),
        ("shell refused", [bool(shell_decision(c)) for c in ("git reset --hard", "git push -fu origin x",
                           "git commit -anm x", "x && git -C . push --force", "git config core.hooksPath .x")], [True] * 5),
        ("card", [parse_whitelist("```whitelist\n# note\nsrc/a.py\n.\\b\\c.py\n```\n"), card_id("tasks/T12-a.md")],
         [["src/a.py", "b/c.py"], "T12"]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".claude").mkdir()
        (root / CONFIG).write_text('{"protected": ["src/**"]}', encoding="utf-8")
        before = bool(check_edit(str(root / "src/ok.py"), tmp))
        write_lock(root, {"card": "T7", "attempt": 1, "whitelist": ["src/ok.py"]})
        checks.append(("guard in a project", [before, check_edit(str(root / "src/ok.py"), tmp),
                       bool(check_edit("src/no.py", tmp))], [True, "", True]))
    failed = [(name, got, want) for name, got, want in checks if got != want]
    for name, got, want in failed:
        print(f"FAIL {name}: got {got!r}, expected {want!r}")
    print(f"selftest: {len(checks) - len(failed)}/{len(checks)} groups passed")
    return 1 if failed else 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # hook output is read as UTF-8, whatever the console uses
        getattr(stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kit hooks and the card lock.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("session-start", "prompt", "pretool", "unlock", "status", "selftest"):
        sub.add_parser(name)
    lock = sub.add_parser("lock", help="lock a card: its whitelist opens those protected paths")
    lock.add_argument("card")
    lock.add_argument("--attempt", type=int, default=1)
    args = parser.parse_args(argv)
    if args.cmd == "lock":
        return cmd_lock(args.card, args.attempt)
    if args.cmd in ("unlock", "status", "selftest"):
        return {"unlock": cmd_unlock, "status": cmd_status, "selftest": selftest}[args.cmd]()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if args.cmd == "pretool":
            reason = pretool(payload)
            if reason:
                print("KIT GUARD: " + reason, file=sys.stderr)
                return 2
        elif args.cmd == "prompt":
            print(on_prompt(payload))
        else:
            print(session_start(payload_root(payload), str(payload.get("source") or "")))
    except Exception as exc:  # fail open: a broken hook must not stop the work
        print(f"[kit] hook error ({args.cmd}), allowed: {type(exc).__name__}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
