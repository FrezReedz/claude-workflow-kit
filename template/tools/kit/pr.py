#!/usr/bin/env python3
"""Open a pull request on the forge set in .claude/kit.json ("forge").

  python tools/kit/pr.py --title "..." [--body-file F | --body "..."] [--base B] [--head H] [--push] [--dry-run]

--base defaults to main_branch, --head to work_branch; --push runs `git push -u origin <head>` first.
  github     runs `gh pr create` (install the GitHub CLI and sign in with `gh auth login`).
  bitbucket  calls the Bitbucket Cloud REST API 2.0: POST /repositories/{workspace}/{repo}/pullrequests,
             with workspace and repo read from `git remote get-url origin`. Credentials come only from
             environment variables, never from files:
               BITBUCKET_TOKEN  an Atlassian API token with Bitbucket scopes (pull request write
                                included), or a repository / project / workspace access token with
                                the pullrequest:write scope; sent as `Authorization: Bearer <token>`.
               BITBUCKET_EMAIL  optional: with an API token, sends Basic auth (email:token) instead.
             App passwords are retired by Atlassian; use one of the tokens above.
  none       prints the push command; open the pull request in your forge's web page.
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooks  # noqa: E402  (the kit's own module: config loading)

API = "https://api.bitbucket.org/2.0"
REMOTE_RES = (
    re.compile(r"^(?:https?|ssh|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)/([^/]+?)(?:\.git)?/?$"),
    re.compile(r"^(?:[^@/]+@)?([^/:]+):(?!//)(.+)/([^/]+?)(?:\.git)?/?$"),
)


def parse_remote(url):
    """'https://host/owner/repo.git', 'git@host:owner/repo.git' or 'ssh://git@host/owner/repo' -> (host, owner, repo)."""
    for regex in REMOTE_RES:
        m = regex.match(url.strip())
        if m:
            return m.group(1).lower(), m.group(2), m.group(3)
    return None


def auth_header(env):
    """Bearer for an API or access token; Basic when BITBUCKET_EMAIL is set too. Raises without a token."""
    token, email = env.get("BITBUCKET_TOKEN", "").strip(), env.get("BITBUCKET_EMAIL", "").strip()
    if not token:
        raise SystemExit("pr: set BITBUCKET_TOKEN in the environment (an API token with pull request write "
                         "scope, or an access token with pullrequest:write). See the top of this file.")
    if email:
        return "Basic " + base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii")
    return f"Bearer {token}"


def bitbucket_payload(title, body, head, base):
    return {"title": title, "description": body, "close_source_branch": False,
            "source": {"branch": {"name": head}}, "destination": {"branch": {"name": base}}}


def bitbucket_pr(workspace, repo, payload, env, dry_run=False):
    url = f"{API}/repositories/{urllib.parse.quote(workspace)}/{urllib.parse.quote(repo)}/pullrequests"
    if dry_run:
        print(f"POST {url}\n{json.dumps(payload, indent=2)}")
        return 0
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": auth_header(env), "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc).get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            detail = ""
        print(f"pr: Bitbucket answered {exc.code} {exc.reason}. {detail}".strip(), file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"pr: could not reach Bitbucket: {exc.reason}", file=sys.stderr)
        return 1
    print(data.get("links", {}).get("html", {}).get("href") or f"Pull request #{data.get('id')} created.")
    return 0


def github_pr(title, body, head, base, dry_run=False):
    cmd = ["gh", "pr", "create", "--base", base, "--head", head, "--title", title, "--body", body]
    if dry_run:
        print(f"gh pr create --base {base} --head {head} --title {title!r} --body <{len(body)} characters>")
        return 0
    if not shutil.which("gh"):
        print("pr: the GitHub CLI (gh) is not installed: https://cli.github.com", file=sys.stderr)
        return 1
    return subprocess.run(cmd).returncode


def git_out(args):
    res = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return res.stdout.strip() if res.returncode == 0 else ""


def main(argv=None):
    cfg = hooks.load_config(hooks.cli_root())[0]
    parser = argparse.ArgumentParser(description="Open a pull request on the configured forge.")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", default="")
    parser.add_argument("--body-file")
    parser.add_argument("--base", default=cfg.get("main_branch") or "main")
    parser.add_argument("--head", default=cfg.get("work_branch") or git_out(["branch", "--show-current"]))
    parser.add_argument("--push", action="store_true", help="push the head branch first")
    parser.add_argument("--dry-run", action="store_true", help="print what would happen, send nothing")
    args = parser.parse_args(argv)
    body = Path(args.body_file).read_text(encoding="utf-8") if args.body_file else args.body
    forge = str(cfg.get("forge") or "none").lower()
    push = ["git", "push", "-u", "origin", args.head]
    if forge == "none":
        print(f"forge is 'none': push with `{' '.join(push)}`, then open the pull request "
              f"{args.head} -> {args.base} in your forge's web page.")
        return 0
    if args.push and not args.dry_run and subprocess.run(push).returncode:
        print("pr: the push failed; no pull request opened.", file=sys.stderr)
        return 1
    if forge == "github":
        return github_pr(args.title, body, args.head, args.base, args.dry_run)
    if forge == "bitbucket":
        remote = parse_remote(git_out(["remote", "get-url", "origin"]))
        if not remote or "bitbucket" not in remote[0]:
            print("pr: origin is not a Bitbucket remote (git remote get-url origin).", file=sys.stderr)
            return 1
        payload = bitbucket_payload(args.title, body, args.head, args.base)
        return bitbucket_pr(remote[1], remote[2], payload, os.environ, args.dry_run)
    print(f"pr: unknown forge '{forge}' in .claude/kit.json (github, bitbucket or none).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
