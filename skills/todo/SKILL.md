---
name: todo
description: Start a live, visible task list for a multi-step request and keep it current as work proceeds. Use when the user asks for a checklist, todo list, task list, or progress tracker, or says "track this", "show me a checklist", "show progress", "break this down", or "make a plan I can watch". Not for writing a plan document or a project backlog file.
---

# Todo: a live task list for the current request

Break the user's pending request into ordered tasks (usually 3 to 12), show them, and keep their status current while you work.

## Pick The Tool

Claude Code has shipped two task-list tool sets, and newer models get neither by default. Check your tool list and use the first that applies:

1. **`TaskCreate` is available**: create one task per step with `TaskCreate`, then change status with `TaskUpdate`. `TaskList` and `TaskGet` read the list back.
2. **`TodoWrite` is available**: send the whole list in one `TodoWrite` call. Each call replaces the full list, so always resend every task.
3. **Neither is available**: post the list in chat as a Markdown checklist (`- [ ]` / `- [x]`) and repost it, updated, whenever a task changes state. Tell the user once that a live list panel needs the task tools, which they can turn on by starting Claude Code with `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`. Don't claim a tracker is running when it is a chat checklist.

Start on invocation. Don't ask first.

## What Counts As A Task

- A user-visible step toward the request, not an internal sub-step.
- Verifiable and completable in one sitting: a file written, a test passing, a decision made.
- Worded so a glance says what is happening. Good: "Add retry to the upload client." Weak: "Do research."

The user asked for a list, so make one even when the request is small. Don't pad it: two real steps make a two-task list. If the request is still an open question with no concrete deliverable, agree on the deliverable first, then make the list.

## Status Rules

The only statuses are `pending`, `in_progress`, and `completed`. Don't invent others.

- Mark the first task `in_progress` when you create the list.
- Keep exactly one task `in_progress` at a time. If an urgent step appears mid-task, set the current task back to `pending` and start the new one.
- Mark a task `completed` as soon as it is done, not in a batch at the end. Done means verified: the test passed or the file exists, not "I wrote it."
- **Blocked**: keep it `pending` and prefix the text with `[blocked: reason]`.
- **Cancelled**: mark it `completed` with a `[cancelled: reason]` prefix, or remove it (with `TaskUpdate`, or by leaving it out of the next `TodoWrite` call).
- **Scope grows**: add tasks. Don't quietly widen the current one.
- **Finished**: every task `completed`, then a one-line summary of the result.
