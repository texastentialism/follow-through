"""Offline tests for skills/closeout/scripts/promise_ledger.py.

Run from the repository root:  python3 -m unittest discover -s tests
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "closeout", "scripts", "promise_ledger.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import promise_ledger as pl  # noqa: E402


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def assistant(*blocks, ts="2026-01-10T12:00:00.000Z", sidechain=False):
    rec = {"type": "assistant", "timestamp": ts,
           "message": {"role": "assistant", "content": list(blocks)}}
    if sidechain:
        rec["isSidechain"] = True
    return rec


def text(t):
    return {"type": "text", "text": t}


def write_jsonl(path, records, extra_lines=()):
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
        for line in extra_lines:
            fh.write(line + "\n")


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "s.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def texts(self, records, since=None, extra_lines=()):
        write_jsonl(self.path, records, extra_lines)
        items, scanned = pl.extract(self.path, since)
        return [i["text"] for i in items], scanned

    def test_finds_commitments_in_assistant_text(self):
        got, scanned = self.texts([
            user("fix the login bug"),
            assistant(text("I'll add the retry test after the fix lands. The build is green.")),
        ])
        self.assertEqual(scanned, 1)
        self.assertEqual(got, ["I'll add the retry test after the fix lands."])

    def test_ignores_tool_calls_thinking_and_user_turns(self):
        got, scanned = self.texts([
            user("I'll do it myself, I will handle the deploy"),
            assistant({"type": "tool_use", "name": "Bash",
                       "input": {"command": "echo I'll log this"}},
                      {"type": "thinking", "thinking": "I will add it to the backlog"}),
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "content": "I'll queue it"}]}},
        ])
        self.assertEqual(got, [])
        self.assertEqual(scanned, 0)

    def test_ignores_sidechain_code_fences_and_table_rows(self):
        got, _ = self.texts([
            assistant(text("I'll fix the subagent thing."), sidechain=True),
            assistant(text("Here:\n```\nI'll be ignored inside a fence\n```\n"
                           "| I'll | be ignored in a table |\nNothing to do here.")),
        ])
        self.assertEqual(got, [])

    def test_past_tense_claims_are_collected(self):
        got, _ = self.texts([assistant(text(
            "Added it to the backlog for next week. Saved to notes/todo.md as well."))])
        self.assertEqual(len(got), 2)

    def test_passive_logged_is_not_a_claim(self):
        got, _ = self.texts([assistant(text("The error was logged by the server."))])
        self.assertEqual(got, [])

    def test_since_filter_and_space_separated_time(self):
        recs = [assistant(text("I'll do the early thing now."), ts="2026-01-10T08:00:00Z"),
                assistant(text("I'll do the late thing now."), ts="2026-01-10T20:00:00Z")]
        got, scanned = self.texts(recs, since="2026-01-10T18:00")
        self.assertEqual(got, ["I'll do the late thing now."])
        self.assertEqual(scanned, 1)

    def test_skips_malformed_lines(self):
        got, scanned = self.texts([assistant(text("I'll write the docs next."))],
                                  extra_lines=["{not json", "[1, 2]", ""])
        self.assertEqual(got, ["I'll write the docs next."])
        self.assertEqual(scanned, 1)

    def test_skips_synthetic_api_error_records(self):
        err = assistant(text("Not logged in · Please run /login. Request logged."))
        err["isApiErrorMessage"] = True
        err["message"]["model"] = "<synthetic>"
        got, scanned = self.texts([user("hi"), err])
        self.assertEqual((got, scanned), ([], 0))

    def test_dedupe_drops_near_repeats(self):
        items = [{"text": "I'll add the retry test after the fix lands."},
                 {"text": "I'll add the retry test after the fix lands!"},
                 {"text": "I'll update the README."}]
        self.assertEqual(len(pl.dedupe(items)), 2)


class EncodeCwdTests(unittest.TestCase):
    def test_current_scheme_replaces_every_non_alphanumeric(self):
        names = pl.encode_cwd("/Users/a/my_app.v2/Project X")
        self.assertEqual(names[0], "-Users-a-my-app-v2-Project-X")

    def test_legacy_scheme_kept_as_fallback(self):
        names = pl.encode_cwd("/Users/a/.config/Project X")
        self.assertIn("-Users-a-.config-Project-X", names)

    def test_no_duplicate_when_schemes_agree(self):
        self.assertEqual(pl.encode_cwd("/Users/a/proj"), ["-Users-a-proj"])


class CliTests(unittest.TestCase):
    """Runs the script as a subprocess against a fake ~/.claude/projects."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = self.tmp.name
        self.projects = os.path.join(self.config, "projects")
        os.makedirs(self.projects)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, env_extra=None, cwd=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        env["CLAUDE_CONFIG_DIR"] = self.config
        env.update(env_extra or {})
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                              text=True, env=env, cwd=cwd)

    def make(self, dirname, session, records):
        d = os.path.join(self.projects, dirname)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, session + ".jsonl")
        write_jsonl(path, records)
        return path

    def test_session_id_from_environment(self):
        self.make("-x-proj", "aaa", [assistant(text("I'll ship the fix today."))])
        self.make("-x-proj", "bbb", [assistant(text("I'll do the other session's thing."))])
        r = self.run_cli(env_extra={"CLAUDE_CODE_SESSION_ID": "aaa"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ship the fix", r.stdout)
        self.assertNotIn("other session", r.stdout)

    def test_cwd_with_dot_and_underscore_resolves(self):
        work = os.path.join(self.tmp.name, "my_app.v2")
        os.makedirs(work)
        real = os.path.realpath(work)
        enc = pl.encode_cwd(real)[0]
        self.make(enc, "ccc", [assistant(text("I'll write the migration next."))])
        r = self.run_cli("--cwd", real)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("migration", r.stdout)
        self.assertIn("newest transcript", r.stderr)

    def test_cwd_picks_newest_transcript(self):
        old = self.make("-x-proj", "old", [assistant(text("I'll do the old thing."))])
        self.make("-x-proj", "new", [assistant(text("I'll do the new thing."))])
        past = time.time() - 3600
        os.utime(old, (past, past))
        r = self.run_cli("--cwd", "/x/proj")
        self.assertIn("new thing", r.stdout)
        self.assertNotIn("old thing", r.stdout)

    def test_zero_commitments_is_success_with_scan_count(self):
        p = self.make("-x-proj", "ddd", [assistant(text("The tests pass."))])
        r = self.run_cli(p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Assistant messages scanned: 1", r.stdout)
        self.assertIn("Commitments found: 0", r.stdout)

    def test_no_assistant_text_is_not_a_clean_ledger(self):
        p = self.make("-x-proj", "eee", [user("hello")])
        r = self.run_cli(p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("NOT clear", r.stderr)
        self.assertNotIn("Commitments found", r.stdout)

    def test_since_after_last_message_is_not_clean(self):
        p = self.make("-x-proj", "fff", [assistant(text("I'll do it."),
                                                   ts="2026-01-10T08:00:00Z")])
        r = self.run_cli(p, "--since", "2026-02-01T00:00")
        self.assertEqual(r.returncode, 2)

    def test_only_api_errors_is_not_a_clean_ledger(self):
        err = assistant(text("API Error: Not logged in. Logged the failure."))
        err["isApiErrorMessage"] = True
        err["message"]["model"] = "<synthetic>"
        p = self.make("-x-proj", "ggg", [user("do the thing"), err])
        r = self.run_cli(p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("NOT clear", r.stderr)

    def test_bad_since_and_max_exit_1(self):
        p = self.make("-x-proj", "hhh", [assistant(text("I'll do it."))])
        for args in (["--since", "yesterday"], ["--since", "2026-1-5"],
                     ["--since", "2026-13-01"], ["--max", "-1"], ["--max", "0"]):
            r = self.run_cli(p, *args)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("error", r.stderr)
        for ok in ("2026-02-05", "2026-02-05 08:00", "2026-02-05T08:00:00"):
            self.assertEqual(self.run_cli(p, "--since", ok).returncode, 2, ok)  # after the message
        self.assertEqual(self.run_cli(p, "--max", "1").returncode, 0)

    def test_missing_inputs_exit_1(self):
        self.assertEqual(self.run_cli("/nonexistent/x.jsonl").returncode, 1)
        self.assertEqual(self.run_cli("--session", "nope").returncode, 1)
        self.assertEqual(self.run_cli("--cwd", "/no/such/dir").returncode, 1)


if __name__ == "__main__":
    unittest.main()
