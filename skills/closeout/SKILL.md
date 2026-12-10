---
name: closeout
description: End-of-session handoff for a project that continues later. Writes NEXT-SESSION-PROMPT.md (a paste-ready resume prompt) and a short session log into the project, checks the session's own promises against what is on disk, and lists open items by priority. Use when the user says "do closeout", "write a prompt for next session", "set things up so I can resume later", "let's call it", "park this", or "wrap this up" on work that will continue. Not for one-off tasks or short breaks.
---

# Closeout: hand the project to your next session

A fresh session should pick up the work without re-reading this conversation. Closeout writes that handoff to disk and checks it against reality before it says you're done.

## When To Run

Run on an explicit request ("do closeout", "write a prompt for next session"), or when the user signals the end of a session ("let's call it", "park this", "wrap this up") and the work clearly continues: the project already has a `NEXT-SESSION-PROMPT.md` or session logs, or this session produced commits, a deployable change, or a decision document.

Skip it for one-off tasks, sessions that produced nothing, and short breaks.

## What It Produces

1. **`NEXT-SESSION-PROMPT.md`** at the project root: a paste-ready resume prompt.
2. **A session log** at `session-logs/YYYY-MM-DD-HHMM-closeout.md` under the project root. If the project already keeps session notes somewhere else (check `CLAUDE.md` and existing folders such as `docs/sessions/`), use that location instead.
3. **A promise check**: every commitment you made this session, marked done, moved, or dropped.
4. **A prioritized open-items list** in chat.
5. **Optionally, a clipboard copy** of the resume prompt, done last and verified.

Put every link the next session needs directly into the prompt and the log: pull requests, deploy and preview URLs, hosted documents, screenshot paths. Include only links that exist. Never invent one.

## The NEXT-SESSION-PROMPT.md Template

Include a section only when the project has that thing. Never fabricate a table, document, or fact to fill a heading.

```markdown
# Resume prompt: [project name]

Paste this into a fresh Claude Code session to continue.

---

I'm continuing [project type] for [context]. In earlier sessions we got from "[starting question]" to [current state]. **Read the project state first, then ask me about [the open decision].** Don't start from scratch.

## Read These First (In Order)

1. `[path to the project's CLAUDE.md or README]`
2. `[path to the session log you are writing now]`
3. `[live deliverable URL or path]`

## Verified Facts (Don't Re-Research)

[Facts that took work to establish: constraints, IDs, config values, measurements.]

## The Goal In One Sentence

[The user's actual ask, with its key constraints.]

## Open Decisions

[Only if the user is choosing between options: the options and what matters for each.]

## Where Everything Lives

- Project root: `[path]`
- Repository: `[remote URL]` at `[branch or tag]`
- Live URLs: [list]

## Links

- Pull requests: [URLs]
- Live or preview: [URL, or local URL plus the command that starts it]
- Screenshots or other visual record: [paths or URLs]

## Open Items In Priority Order

[Numbered, most blocking first.]

## What Worked And What Didn't

**Worked:** [list]
**Didn't work (don't retry):** [list]

## Preferences The User Stated This Session

[Communication style, constraints, things they said matter. Quote them; don't paraphrase a preference into something stronger.]

## First Tasks For The Next Session

1. Read the files listed above before responding.
2. [First user-facing action]
3. [Next actions in order]
```

## Steps

Run in order.

### 1. Take Stock

- Set `PROJECT_ROOT` to the project's absolute path (usually the current directory, or `git rev-parse --show-toplevel`).
- List what this session produced: commits (`git log --oneline` since the session started), files, deployments, decisions.
- List facts that took work to establish, and mistakes you made and corrected.

### 2. Build The Open-Items List

Give every item:
- **Priority**: P0 (blocking), P1 (important), or P2 (backlog)
- **Owner**: user, Claude, or someone else
- **Effort**: 5 minutes, 1 hour, 1 day, or unknown

### 3. Check Your Own Promises

Run this before you write anything that says the session is finished. Agents often say "I'll add that to the backlog" or "logged" and then don't. This step checks those claims against disk.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/promise_ledger.py"
```

The script reads this session's transcript from `~/.claude/projects/` and prints a numbered list of sentences from your own replies that promise or claim follow-through ("I'll...", "logged...", "added to the backlog", "once X lands..."). It ignores tool output and the user's messages. It finds the session through the `CLAUDE_CODE_SESSION_ID` environment variable. If that is unset, it falls back to the newest transcript for the current folder and says so on stderr. In that case confirm the transcript path it printed is this session, or pass `--session <id>`. For a multi-day transcript, add `--since 2026-01-31T18:00` (UTC) to skip earlier days.

If it exits with status 2, it found no assistant text to scan. Treat that as "not checked," never as "no promises."

Mark every item:
- **done**: name the file, commit, pull request, or record that proves it. Open it and check; don't rely on memory.
- **moved**: added to the open items in the resume prompt and the session log.
- **dropped**: one-line reason (superseded, the user declined, conversational filler).

The list over-collects on purpose. Past-tense narration such as "Logged all three" shows up too. Dismiss those quickly, but verify anything that names a file or a system of record.

### 4. Write NEXT-SESSION-PROMPT.md

Use the template. Save it to `$PROJECT_ROOT/NEXT-SESSION-PROMPT.md`.

Then reconcile copies: run `find "$PROJECT_ROOT" -name NEXT-SESSION-PROMPT.md -not -path '*/node_modules/*'`. A stale copy at a path the user actually opens reads as "no resume prompt was written." For each other copy, either delete it (with the user's agreement) or add a first line pointing to the current one. Grep every copy to confirm.

### 5. Write The Session Log

Path: `$PROJECT_ROOT/session-logs/YYYY-MM-DD-HHMM-closeout.md`, local time. If that file already exists (two sessions closing in the same minute), add `-2`. Never overwrite another session's log.

Keep it short, with these sections:

```markdown
# Session log: [project], [YYYY-MM-DD HH:MM]

**Summary:** [one sentence]

## What We Did
## Files Changed
## Decisions Made
## Open Items
## Lessons
## Links
```

Leave out **Links** if there are none. Write "None" under any other empty section rather than inventing content.

### 6. Optional Extension: Your Own Notes System

If the user keeps project notes outside the repository (a notes vault, a wiki, a tracker) and their `CLAUDE.md` or the conversation names the location and format, also write or update the session note and the project's open-items list there, in that format. If neither names one, skip this step. Don't search the user's disk for a notes app.

### 7. Commit Only If Asked

Don't commit, branch, or push on your own. If the project is a git repository, list the new and changed files and give the user the commit command. The session log may hold details the user doesn't want in a shared repository, so let them decide whether it belongs in version control or in `.gitignore`.

### 8. Clipboard Copy: Last, And Verified

Skip this step if `pbcopy` isn't available (it ships with macOS). Otherwise make it the final tool call, so nothing runs between the copy and the user's paste:

```bash
F="$PROJECT_ROOT/NEXT-SESSION-PROMPT.md"
pbcopy < "$F"
if diff <(pbpaste) "$F" >/dev/null 2>&1; then
  echo "clipboard verified: $(wc -c < "$F" | tr -d ' ') bytes"
else
  echo "clipboard changed by something else; use the file path instead"
fi
```

The clipboard is shared by every app and every concurrent Claude Code session, so another session can overwrite it seconds after your copy. Report "copied to clipboard" only when the `diff` passes. If it fails, say so and give the path. Don't retry in a loop.

### 9. Summary In Chat

- The open items as a numbered list, P0 first.
- The full path to `NEXT-SESSION-PROMPT.md`, always, and whether the clipboard copy verified.
- The promise check result: how many items were done, moved, and dropped.
- Live URLs, if any.
- One honest sentence on where things stand.

Lead with the answer. Be plain about what's unfinished. End with the next concrete action the user owns.
