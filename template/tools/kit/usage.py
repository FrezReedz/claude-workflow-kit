#!/usr/bin/env python3
"""Where this project's Claude Code tokens go, read from the local session transcripts.

  python tools/kit/usage.py [--since 2026-12-01] [--project PATH] [--dir TRANSCRIPTS_FOLDER]

Reads <config>/projects/<slug>/*.jsonl and each session's subagents/*.jsonl. <config> is $CLAUDE_CONFIG_DIR
or ~/.claude; <slug> is the project path with every character other than a letter or digit turned into '-'.
If that folder is not found (very long paths may be named differently), pass it with --dir.
Prints, for the main sessions and for subagents: calls, tokens per category and weighted units (input 1,
cache write 1.25, cache read 0.1, output 5: the API's price ratios); for the main sessions also the context
per call (median, p90, max), compactions and the most used tools. These are the numbers the transcripts
record: a guide to where usage goes, not a bill.
"""
import argparse
import json
import os
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooks  # noqa: E402  (the kit's own module: timestamps and the project root)

CATEGORIES = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
LABELS = ("input", "cache write", "cache read", "output")
WEIGHTS = dict(zip(CATEGORIES, (1.0, 1.25, 0.1, 5.0)))


def project_slug(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def find_dir(project, config_dir=None):
    base = Path(config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    slug = project_slug(project).lower()
    matches = [c for c in base.iterdir() if c.is_dir() and c.name.lower() == slug] if base.is_dir() else []
    return matches[0] if matches else None


def transcripts(folder):
    folder = Path(folder)
    return ([(p, "main") for p in sorted(folder.glob("*.jsonl"))]
            + [(p, "sub") for p in sorted(folder.glob("*/subagents/*.jsonl"))])


def read_calls(path, since=None):
    """One transcript's model calls, one per message id (streamed parts repeat it), and its compactions."""
    calls, compactions = {}, 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for number, line in enumerate(fh):
            if '"usage"' not in line and '"compact_boundary"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            stamp = hooks.parse_ts(rec.get("timestamp")) if isinstance(rec, dict) else None
            if not isinstance(rec, dict) or (since and (stamp is None or stamp < since)):
                continue
            if rec.get("subtype") == "compact_boundary":
                compactions += 1
            msg = rec.get("message")
            if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                continue
            if msg.get("model") in (None, "<synthetic>"):
                continue
            call = calls.setdefault(msg.get("id") or f"line-{number}", {"tools": set()})
            call["usage"], call["side"] = msg["usage"], bool(rec.get("isSidechain"))
            for block in msg.get("content") if isinstance(msg.get("content"), list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    call["tools"].add(str(block.get("name") or "?"))
    return list(calls.values()), compactions


def summarize(files, since=None):
    roles = {role: {"files": 0, "calls": 0, "tokens": Counter()} for role in ("main", "sub")}
    contexts, tools, compactions = [], Counter(), 0
    for path, role in files:
        calls, found = read_calls(path, since)
        roles[role]["files"] += 1
        compactions += found if role == "main" else 0
        for call in calls:
            who = "sub" if role == "sub" or call["side"] else "main"
            usage = call["usage"]
            roles[who]["calls"] += 1
            roles[who]["tokens"].update({k: int(usage.get(k) or 0) for k in CATEGORIES})
            if who == "main":
                contexts.append(sum(int(usage.get(k) or 0) for k in CATEGORIES[:3]))
                tools.update(call["tools"])
    return {"roles": roles, "contexts": contexts, "tools": tools, "compactions": compactions}


def units(tokens):
    return sum(tokens[k] * WEIGHTS[k] for k in CATEGORIES)


def short(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else (f"{n / 1e3:.0f}k" if n >= 1e3 else f"{n:.0f}")


def report(summary, since=None):
    roles = summary["roles"]
    total = sum(units(r["tokens"]) for r in roles.values()) or 1
    out = [f"Transcripts: {roles['main']['files']} sessions, {roles['sub']['files']} subagent runs"
           + (f" (calls since {since.isoformat()})" if since else ""),
           f"{'':10}{'calls':>7}" + "".join(f"{label:>13}" for label in LABELS) + f"{'units':>10}{'share':>7}"]
    for role, name in (("main", "main"), ("sub", "subagents")):
        r = roles[role]
        out.append(f"{name:10}{r['calls']:>7}" + "".join(f"{short(r['tokens'][k]):>13}" for k in CATEGORIES)
                   + f"{short(units(r['tokens'])):>10}{units(r['tokens']) / total:>7.0%}")
    ctx = sorted(summary["contexts"])
    if ctx:
        p90 = ctx[int(0.9 * (len(ctx) - 1))]
        out.append(f"Main context per call: median {short(statistics.median(ctx))}, p90 {short(p90)}, "
                   f"max {short(ctx[-1])} tokens; compactions: {summary['compactions']}")
    top = ", ".join(f"{name} {count}" for name, count in summary["tools"].most_common(8))
    out.append(f"Top tools (main): {top or 'none'}")
    return "\n".join(out)


def parse_since(text):
    stamp = hooks.parse_ts(text) or hooks.parse_ts(f"{text}T00:00:00Z")
    if stamp is None:
        raise SystemExit(f"usage: --since takes an ISO date or time such as 2026-12-01, not {text!r}")
    return stamp


def main(argv=None):
    parser = argparse.ArgumentParser(description="Token use of this project's Claude Code sessions.")
    parser.add_argument("--since", help="ISO date or time (UTC when no zone is given)")
    parser.add_argument("--project", default=str(hooks.cli_root()), help="project path (default: this project)")
    parser.add_argument("--dir", help="the transcripts folder, if it is not found from the project path")
    args = parser.parse_args(argv)
    folder = Path(args.dir) if args.dir else find_dir(args.project)
    if folder is None or not folder.is_dir():
        print(f"usage: no transcripts folder for {args.project} (slug {project_slug(args.project)}); "
              "pass it with --dir.", file=sys.stderr)
        return 1
    since = parse_since(args.since) if args.since else None
    print(report(summarize(transcripts(folder), since), since))
    return 0


if __name__ == "__main__":
    sys.exit(main())
