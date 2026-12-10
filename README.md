# follow-through

> Finish the work in Claude Code, then hand it to your next session.

A Claude Code plugin with two skills and two subagents for the end of a task: a live task list, a check that the code does what was asked, a check for code that does more than was asked, and an end-of-session handoff. The handoff reads the session transcript for every "I'll do X" Claude said, so you can confirm each one happened before you close the terminal.

| Name | Type | What it does |
|---|---|---|
| `todo` | Skill | Breaks a request into 3 to 12 tasks and keeps their status current. Uses `TaskCreate`/`TaskUpdate` or `TodoWrite`, whichever your Claude Code version provides, and falls back to a chat checklist when neither is available. |
| `closeout` | Skill | Writes `NEXT-SESSION-PROMPT.md` (a paste-ready resume prompt) and a short session log into the project, lists open items by priority, and runs `promise_ledger.py` to pull every commitment Claude made in the session so each one gets marked done, moved, or dropped. |
| `implementation-verifier` | Subagent | Compares the code against the request and reports what isn't done: stubs, TODOs, placeholder returns, missing pieces, and spec drift, with file and line for each. Reports UNVERIFIED instead of passing when it can't find a spec. |
| `code-pragmatist` | Subagent | Reviews recent changes for over-engineering: single-use helpers, premature optimization, error handling for impossible cases, and features nobody asked for. Suggests the simpler version. |

Neither subagent can use Write or Edit, and both are instructed to stay read-only. They do have Bash, for `git` commands and running tests, so that instruction is what keeps them from changing files. Neither one returns a verdict on code it didn't read: with no diff, no commits, and no files named, each says so instead of reporting a clean result.

Built with Claude Code.

## Install

Requires Claude Code with plugin support. The promise check in `closeout` needs Python 3.9 or newer, standard library only.

In Claude Code:

```text
/plugin marketplace add texastentialism/follow-through
/plugin install follow-through@follow-through
```

Or from your shell:

```sh
claude plugin marketplace add texastentialism/follow-through
claude plugin install follow-through@follow-through
```

Plugin skills and agents carry the plugin name as a prefix: `/follow-through:closeout`, `/follow-through:todo`, `@agent-follow-through:implementation-verifier`, and `@agent-follow-through:code-pragmatist`.

### Copy Single Files Instead

Each item works on its own. To take one without the plugin, clone the repository and copy it into your user folder:

```sh
git clone https://github.com/texastentialism/follow-through.git
cd follow-through
mkdir -p ~/.claude/skills ~/.claude/agents
cp -r skills/closeout ~/.claude/skills/        # or skills/todo
cp agents/implementation-verifier.md ~/.claude/agents/   # or agents/code-pragmatist.md
```

Copied items run without the prefix: `/closeout`, `@agent-implementation-verifier`.

## Usage

Claude picks up the skills from what you say. You can also call them by name.

- **Track a multi-step request.** Say "track this" or "show me a checklist." On newer models Claude Code leaves the task-list tools out by default. If you want the live list panel rather than a chat checklist, start Claude Code with `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`.
- **Check that a feature is finished.** Ask Claude to "run the implementation verifier against the spec in docs/plan.md." It works best when you name the spec or paste the original request.
- **Check for over-engineering.** Ask Claude to "have code-pragmatist look at the last commit." With no target named, it reviews uncommitted changes, then the most recent commit.
- **End a session.** Say "do closeout" or "let's call it." Closeout writes:
  - `NEXT-SESSION-PROMPT.md` at the project root. Paste it into a fresh session to continue.
  - `session-logs/YYYY-MM-DD-HHMM-closeout.md`, unless the project already keeps session notes elsewhere.

  It doesn't commit. It lists the files and leaves version control to you, because a session log can hold details you may not want in a shared repository.

### The Promise Check

`closeout` runs this script, and you can run it yourself from inside a Claude Code session or a terminal:

```sh
python3 skills/closeout/scripts/promise_ledger.py                  # the current session
python3 skills/closeout/scripts/promise_ledger.py --session <id>   # a specific session
python3 skills/closeout/scripts/promise_ledger.py --since 2026-01-31T18:00   # UTC lower bound
```

It reads the session transcript under `~/.claude/projects/` (or `$CLAUDE_CONFIG_DIR/projects/`) and prints a numbered checklist of sentences from Claude's own replies that promise or claim follow-through, such as "I'll add a test" or "added to the backlog." It skips tool output, thinking, and your messages. It finds the session through `CLAUDE_CODE_SESSION_ID`, which Claude Code sets for commands it runs. Run from a plain terminal, it falls back to the newest transcript for the current folder and says so.

Exit codes: `0` when it scanned the transcript (including when it found no commitments), `1` on a bad argument or when it found no transcript, and `2` when the transcript held no assistant text to scan. API-error records that Claude Code writes in Claude's name, such as "Not logged in," don't count as text. A `2` means "not checked," not "nothing promised."

The list over-collects on purpose, so expect some narration such as "Logged all three" alongside real promises.

### Connect Your Own Notes System

If you keep project notes outside the repository, in a notes vault, a wiki, or a tracker, name the location and format in your project's `CLAUDE.md`. Closeout then also writes the session note and updates the open-items list there. Without that, it writes only into the project.

## Tests

```sh
python3 -m unittest discover -s tests
```

21 offline tests cover the promise check: which transcript it reads, what counts as a commitment, and the exit codes.

To check the plugin manifests:

```sh
claude plugin validate .
```

## Related Projects

[darcyegb/ClaudeCodeAgents](https://github.com/darcyegb/ClaudeCodeAgents) has subagents built on similar ideas (`code-quality-pragmatist`, `task-completion-validator`), written separately.

## License

[MIT](LICENSE)
