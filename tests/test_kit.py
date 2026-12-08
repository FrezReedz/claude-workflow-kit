"""Tests for the kit's tools: python -m unittest discover -s tests -v"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # keep template/ free of __pycache__
REPO = Path(__file__).resolve().parents[1]
KIT = REPO / "template" / "tools" / "kit"
sys.path[:0] = [str(KIT), str(REPO)]

import commit_gate  # noqa: E402
import hooks  # noqa: E402
import install  # noqa: E402
import pr  # noqa: E402
import usage  # noqa: E402


def run_kit(script, args, stdin="", cwd=None):
    return subprocess.run([sys.executable, "-I", "-B", str(KIT / script), *args], input=stdin, capture_output=True,
                          text=True, encoding="utf-8", cwd=cwd)


class TempProject(unittest.TestCase):
    """A throwaway project with .claude/kit.json protecting src/**."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        (self.root / ".claude").mkdir()
        (self.root / hooks.CONFIG).write_text(json.dumps({"protected": ["src/**"], "language": "es-ES"}))

    def tearDown(self):
        self._tmp.cleanup()

    def card(self, name="T7-add-thing.md", block="src/a.py\n"):
        path = self.root / "docs" / "tasks" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# card\n```whitelist\n{block}```\n", encoding="utf-8")
        return path


class GuardTests(TempProject):
    def test_globs(self):
        cases = [("src/a/b.py", "src/**", True), ("src", "src/**", False), ("a.py", "**/a.py", True),
                 ("x/y/a.py", "**/a.py", True), ("src/a/b.py", "src/*", False), ("src/b.py", "src/*.py", True),
                 ("tests/x", "tests/", True), ("Src\\B.PY", "src/*.py", True), ("srcx/b.py", "src/**", False),
                 ("a/b", "a/?", True), ("a/bc", "a/?", False)]
        for path, pattern, want in cases:
            with self.subTest(path=path, pattern=pattern):
                self.assertEqual(hooks.match_any(path, [pattern]), want)

    def test_edit_decisions(self):
        cfg = dict(hooks.DEFAULTS, protected=["src/**"])
        lock = {"card": "T1", "whitelist": ["src/app.py", "src/new/**"]}
        self.assertEqual(hooks.edit_decision("README.md", cfg, None), "")
        self.assertIn("no card is locked", hooks.edit_decision("src/app.py", cfg, None))
        self.assertEqual(hooks.edit_decision("src/new/x.py", cfg, lock), "")
        self.assertIn("not in the whitelist", hooks.edit_decision("src/other.py", cfg, lock))
        self.assertIn("written only by", hooks.edit_decision(".tmp/kit-lock.json", dict(hooks.DEFAULTS), None))
        self.assertEqual(hooks.edit_decision("src/app.py", dict(hooks.DEFAULTS), None), "")  # nothing protected

    def test_check_edit_in_a_project(self):
        target = str(self.root / "src" / "a.py")
        self.assertIn("no card is locked", hooks.check_edit(target, str(self.root)))
        self.assertEqual(hooks.check_edit(str(self.root / "docs" / "x.md"), str(self.root)), "")
        hooks.write_lock(self.root, {"card": "T7", "attempt": 1, "whitelist": ["src/a.py"]})
        self.assertEqual(hooks.check_edit(target, str(self.root)), "")
        self.assertIn("not in the whitelist", hooks.check_edit("src/b.py", str(self.root)))
        self.assertEqual((self.root / ".tmp" / ".gitignore").read_text(), "*\n")

    def test_bad_config_falls_back_with_a_warning(self):
        (self.root / hooks.CONFIG).write_text("{not json")
        cfg, warning = hooks.load_config(self.root)
        self.assertEqual(cfg["protected"], [])
        self.assertIn("unreadable", warning)

    @unittest.skipUnless(os.name == "nt", "Git Bash paths exist only on Windows")
    def test_git_bash_paths(self):
        self.assertEqual(hooks.native("/c/dev/x"), "c:/dev/x")
        self.assertEqual(hooks.native("C:/dev/x"), "C:/dev/x")

    def test_pretool_cli_exit_codes(self):
        payload = {"tool_name": "Write", "cwd": str(self.root), "tool_input": {"file_path": str(self.root / "src/a.py")}}
        refused = run_kit("hooks.py", ["pretool"], json.dumps(payload))
        self.assertEqual(refused.returncode, 2)
        self.assertTrue(refused.stderr.startswith("KIT GUARD:"))
        payload["tool_input"]["file_path"] = str(self.root / "notes.md")
        self.assertEqual(run_kit("hooks.py", ["pretool"], json.dumps(payload)).returncode, 0)
        self.assertEqual(run_kit("hooks.py", ["pretool"], "not json").returncode, 0)  # fails open


class ShellTests(unittest.TestCase):
    ALLOWED = ["git status", "git push origin main", "git push -u origin develop", "git reset --soft HEAD~1",
               "git reset HEAD file.py", "git log -n 3", "git commit -m fix -a", "git commit -F .tmp/msg.txt",
               "git config --get core.hooksPath", "git config core.hooksPath", "git -C sub status",
               "grep -rn force docs", "gh pr create --fill", "echo reset --hard", "npm run build && git add ."]
    REFUSED = ["git reset --hard", "git reset --hard origin/main", "git -C sub reset --hard",
               "git push --force", "git push --force-with-lease origin x", "git push -f", "git push -uf origin x",
               "git push origin +main", "git commit -n -m x", "git commit -anm x", "git commit --no-verify",
               "git push --no-verify", "git config core.hooksPath .x", "git config --unset core.hooksPath",
               "git -c core.hooksPath=/dev/null commit -m x", "cd x && git push -f", "a; git reset --hard",
               "/usr/bin/git push --force", "C:\\Git\\bin\\git.exe push -f", "git push \\\n  --force",
               "git commit -m \"skip -n now\""]

    def test_allowed(self):
        for cmd in self.ALLOWED:
            with self.subTest(cmd=cmd):
                self.assertEqual(hooks.shell_decision(cmd), "")

    def test_refused(self):
        for cmd in self.REFUSED:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(hooks.shell_decision(cmd), "")

    def test_pretool_routes_shell_tools(self):
        for tool in ("Bash", "PowerShell"):
            self.assertTrue(hooks.pretool({"tool_name": tool, "tool_input": {"command": "git push -f"}}))
        self.assertEqual(hooks.pretool({"tool_name": "Read", "tool_input": {"file_path": "x"}}), "")


class LockTests(TempProject):
    def test_parse_whitelist(self):
        text = "intro\r\n```whitelist\r\n# a comment\r\n  ./src/a.py \r\n\r\nsrc\\b\\**\r\n```\r\n```whitelist\nx\n```"
        self.assertEqual(hooks.parse_whitelist(text), ["src/a.py", "src/b/**"])
        self.assertEqual(hooks.parse_whitelist("no block here"), [])
        self.assertEqual(hooks.whitelist_errors(["src/a", "../x", "a/../b", "/abs", "D:/x"]),
                         ["../x", "a/../b", "/abs", "D:/x"])
        self.assertEqual(hooks.card_id("docs/tasks/AB12-some-thing.md"), "AB12")

    def test_lock_cli(self):
        card = self.card()
        ok = run_kit("hooks.py", ["lock", str(card), "--attempt", "2"], cwd=self.root)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        lock = json.loads((self.root / hooks.LOCK).read_text())
        self.assertEqual((lock["card"], lock["attempt"], lock["whitelist"], lock["path"]),
                         ("T7", 2, ["src/a.py"], "docs/tasks/T7-add-thing.md"))
        third = run_kit("hooks.py", ["lock", str(card), "--attempt", "3"], cwd=self.root)
        self.assertEqual(third.returncode, 1)
        self.assertIn("re-scope", third.stderr)
        self.assertIn("Unlocked", run_kit("hooks.py", ["unlock"], cwd=self.root).stdout)
        self.assertFalse((self.root / hooks.LOCK).exists())

    def test_lock_refuses_bad_cards(self):
        empty = self.card("T8-empty.md", block="# only a comment\n")
        escape = self.card("T9-escape.md", block="../outside.py\n")
        for card, words in ((empty, "no ```whitelist"), (escape, "relative paths"), (self.root / "nope.md", "no card")):
            result = run_kit("hooks.py", ["lock", str(card)], cwd=self.root)
            self.assertEqual(result.returncode, 1)
            self.assertIn(words, result.stderr)


class SignalTests(TempProject):
    def test_parse_ts_and_duration(self):
        self.assertEqual(hooks.parse_ts("2026-01-02T03:04:05Z"), datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
        self.assertEqual(hooks.parse_ts("2026-01-02T03:04:05.5+0100").utcoffset().total_seconds(), 3600)
        self.assertIsNone(hooks.parse_ts("yesterday"))
        self.assertEqual([hooks.duration(s) for s in (0, 600, 3700, 86400 * 2 + 7200)], ["0m", "10m", "1h01m", "2d2h"])

    def test_context_tokens_skips_synthetic_and_sidechain(self):
        real = {"message": {"model": "m", "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100,
                                                    "cache_read_input_tokens": 80000, "output_tokens": 500}}}
        side = {"isSidechain": True, "message": {"model": "m", "usage": {"input_tokens": 9}}}
        fake = {"message": {"model": "<synthetic>", "usage": {"input_tokens": 1}}}
        lines = [json.dumps(r) for r in (real, side, fake)] + ["{broken"]
        self.assertEqual(hooks.context_tokens(lines), 80610)
        self.assertIsNone(hooks.context_tokens([json.dumps(fake)]))
        self.assertEqual(hooks.signals_line(80610, 4320, "card T1 attempt 1/2 (locked)"),
                         "[kit] context ~81k tokens · session 1h12m · card T1 attempt 1/2 (locked)")
        self.assertEqual(hooks.signals_line(None, None, ""), "[kit] context n/a · no active card")

    def test_active_card_from_lock_then_state(self):
        (self.root / "docs").mkdir()
        state = self.root / "docs" / "STATE.md"
        state.write_text("- **Active card:** — · attempt 0/2 · status —\n", encoding="utf-8")
        self.assertEqual(hooks.active_card(self.root), "")
        state.write_text("- **Active card:** T12 · attempt 1/2 · status doing\n", encoding="utf-8")
        self.assertEqual(hooks.active_card(self.root), "card T12 attempt 1/2 (not locked)")
        hooks.write_lock(self.root, {"card": "T13", "attempt": 2, "whitelist": ["x"]})
        self.assertEqual(hooks.active_card(self.root), "card T13 attempt 2/2 (locked)")

    def test_prompt_hook_reads_the_transcript(self):
        transcript = self.root / "t.jsonl"
        recs = [{"timestamp": "2026-01-01T00:00:00Z", "type": "user"},
                {"timestamp": "2026-01-01T00:01:00Z", "message": {"model": "m", "usage": {"input_tokens": 5000}}}]
        transcript.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
        line = hooks.on_prompt({"cwd": str(self.root), "transcript_path": str(transcript)})
        self.assertTrue(line.startswith("[kit] context ~5k tokens · session "), line)

    def test_session_start_output(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "STATE.md").write_text("\n".join(f"line {i}" for i in range(80)), encoding="utf-8")
        text = hooks.session_start(self.root, "startup")
        self.assertIn("Reply to the user in Spanish (Spain)", text)
        self.assertIn("line 59", text)
        self.assertNotIn("line 60\n", text)
        self.assertIn("20 more lines", text)
        self.assertIn("=== git status --short ===", text)


class CommitGateTests(unittest.TestCase):
    CFG = dict(hooks.DEFAULTS)

    def test_clean_message(self):
        text = "Subject\n# comment\n\nCard: T1\n# ------------------------ >8 ------------------------\nCard: T2"
        self.assertEqual(commit_gate.clean_message(text), "Subject\n\nCard: T1")

    def test_count_lines(self):
        numstat = "10\t5\tsrc/a.py\x003\t0\tdocs/x.md\x00-\t-\tsrc/logo.png\x00"
        self.assertEqual(commit_gate.count_lines(numstat, ["src/**"]), (15, ["src/a.py", "src/logo.png"]))
        self.assertEqual(commit_gate.count_lines(numstat, []), (0, ["src/a.py", "docs/x.md", "src/logo.png"]))

    def test_decisions(self):
        decide = commit_gate.decide_commit
        self.assertEqual(decide("fix", 80, self.CFG), "")
        self.assertIn("Card: <ID>", decide("fix", 81, self.CFG))
        self.assertIn("Card: <ID>", decide("fix\n# Card: T1", 81, self.CFG))  # comments do not count
        self.assertEqual(decide("feat\n\nCard: T1", 300, self.CFG), "")
        self.assertIn("Split-Waiver", decide("feat\n\nCard: T1", 301, self.CFG))
        self.assertEqual(decide("feat\n\nCard: T1\nSplit-Waiver: one migration", 900, self.CFG), "")
        self.assertEqual(decide("fix", 5000, dict(self.CFG, card_required_lines=0, max_lines=0)), "")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_gate_in_a_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / ".claude").mkdir()
            (root / hooks.CONFIG).write_text(json.dumps({"protected": ["src/**"], "card_required_lines": 3}))
            (root / "src").mkdir()
            (root / "src" / "a.py").write_text("".join(f"x{i} = {i}\n" for i in range(5)))
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
            message = root / "msg.txt"
            message.write_text("add a\n")
            refused = run_kit("commit_gate.py", [str(message)], cwd=root)
            self.assertEqual(refused.returncode, 1, refused.stderr)
            message.write_text("add a\n\nCard: T1\n")
            self.assertEqual(run_kit("commit_gate.py", [str(message)], cwd=root).returncode, 0)


class RemoteTests(unittest.TestCase):
    def test_parse_remote(self):
        cases = {
            "https://github.com/owner/repo.git": ("github.com", "owner", "repo"),
            "https://github.com/owner/repo": ("github.com", "owner", "repo"),
            "git@github.com:owner/repo.git": ("github.com", "owner", "repo"),
            "ssh://git@github.com/owner/repo.git": ("github.com", "owner", "repo"),
            "https://someone@bitbucket.org/workspace/repo-slug.git": ("bitbucket.org", "workspace", "repo-slug"),
            "git@bitbucket.org:workspace/repo-slug.git": ("bitbucket.org", "workspace", "repo-slug"),
            "ssh://git@bitbucket.org:22/workspace/repo-slug": ("bitbucket.org", "workspace", "repo-slug"),
        }
        for url, want in cases.items():
            with self.subTest(url=url):
                self.assertEqual(pr.parse_remote(url), want)
        self.assertIsNone(pr.parse_remote("not a remote"))

    def test_bitbucket_auth_and_payload(self):
        self.assertEqual(pr.auth_header({"BITBUCKET_TOKEN": "tok"}), "Bearer tok")
        self.assertEqual(pr.auth_header({"BITBUCKET_TOKEN": "tok", "BITBUCKET_EMAIL": "me"}), "Basic bWU6dG9r")
        with self.assertRaises(SystemExit):
            pr.auth_header({})
        body = pr.bitbucket_payload("Title", "Body", "develop", "main")
        self.assertEqual(body["source"]["branch"]["name"], "develop")
        self.assertEqual(body["destination"]["branch"]["name"], "main")


class UsageTests(unittest.TestCase):
    def test_summary_from_fixture(self):
        def rec(ts, mid, usage_, model="m", tools=(), side=False):
            content = [{"type": "tool_use", "name": t} for t in tools]
            return {"timestamp": ts, "isSidechain": side,
                    "message": {"id": mid, "model": model, "usage": usage_, "content": content}}
        u = {"input_tokens": 10, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 50000, "output_tokens": 200}
        main_lines = [rec("2026-01-01T00:00:00Z", "old", u),  # before --since
                      rec("2026-02-01T00:00:00Z", "a", u, tools=["Read"]),
                      rec("2026-02-01T00:00:01Z", "a", u, tools=["Bash"]),  # same call, streamed
                      rec("2026-02-01T00:00:02Z", "b", dict(u, cache_read_input_tokens=90000), tools=["Read"]),
                      rec("2026-02-01T00:00:03Z", "c", u, model="<synthetic>"),
                      {"timestamp": "2026-02-01T00:00:04Z", "type": "system", "subtype": "compact_boundary"}]
        sub_lines = [rec("2026-02-01T00:00:05Z", "s", u, side=True)]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "sess.jsonl").write_text("\n".join(json.dumps(r) for r in main_lines) + "\n{bad\n")
            (folder / "sess" / "subagents").mkdir(parents=True)
            (folder / "sess" / "subagents" / "agent-1.jsonl").write_text(json.dumps(sub_lines[0]) + "\n")
            since = usage.parse_since("2026-01-15")
            summary = usage.summarize(usage.transcripts(folder), since)
            text = usage.report(summary, since)
        roles = summary["roles"]
        self.assertEqual((roles["main"]["calls"], roles["sub"]["calls"]), (2, 1))
        self.assertEqual(roles["main"]["tokens"]["cache_read_input_tokens"], 140000)
        self.assertEqual(sorted(summary["contexts"]), [51010, 91010])
        self.assertEqual(summary["compactions"], 1)
        self.assertEqual(summary["tools"], {"Read": 2, "Bash": 1})
        self.assertIn("Main context per call: median 71k", text)
        self.assertAlmostEqual(usage.units({"input_tokens": 1, "cache_creation_input_tokens": 4,
                                            "cache_read_input_tokens": 10, "output_tokens": 1}), 12.0)

    def test_slug_and_folder_lookup(self):
        self.assertEqual(usage.project_slug("C:\\dev\\my_app"), "C--dev-my-app")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "projects" / "c--dev-my-app").mkdir(parents=True)
            self.assertEqual(usage.find_dir("C:\\dev\\my_app", tmp).name, "c--dev-my-app")
            self.assertIsNone(usage.find_dir("/elsewhere", tmp))


class InstallTests(unittest.TestCase):
    def test_install_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "CLAUDE.md").write_text("mine")
            copied, skipped = install.install(target)
            self.assertEqual(skipped, ["CLAUDE.md"])
            self.assertEqual((target / "CLAUDE.md").read_text(), "mine")
            for rel in (".claude/kit.json", ".claude/settings.json", "tools/kit/hooks.py", "docs/STATE.md",
                        ".githooks/commit-msg", ".claude/skills/ticket/SKILL.md", ".claude/agents/reviewer.md"):
                self.assertTrue((target / rel).is_file(), rel)
            self.assertIn(".claude/kit.json", copied)
            self.assertFalse(any("__pycache__" in rel for rel in copied))
            again, skipped_again = install.install(target)
            self.assertEqual(again, [])
            self.assertEqual(len(skipped_again), len(copied))

    @unittest.skipUnless(shutil.which("sh"), "needs a POSIX sh (Git Bash on Windows)")
    def test_settings_hook_command_runs(self):
        settings = json.loads((REPO / "template" / ".claude" / "settings.json").read_text())
        command = settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as tmp:
            install.install(Path(tmp))
            env = dict(os.environ, CLAUDE_PROJECT_DIR=tmp, PYTHONDONTWRITEBYTECODE="1")
            result = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                                    encoding="utf-8", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[kit] Session start", result.stdout)
        self.assertIn("=== docs/STATE.md ===", result.stdout)


if __name__ == "__main__":
    unittest.main()
