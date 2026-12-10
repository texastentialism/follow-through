#!/usr/bin/env python3
"""Promise ledger: list every commitment the assistant made in a session transcript.

Reads a Claude Code session JSONL and pulls sentences from the assistant's own
text blocks that promise or claim follow-through ("I'll...", "logged to...",
"added to the backlog", "next I..."). Tool calls, tool results, thinking, and
user turns are ignored, so a commitment that only appears inside command output
is not reported.

Output is a numbered markdown checklist to reconcile at closeout: each item is
either done (point to the file/PR/record), moved to Open Items, or dropped with
a reason.

Usage:
  promise_ledger.py                      # this session if $CLAUDE_CODE_SESSION_ID is set,
                                         # else the newest .jsonl for the current cwd
  promise_ledger.py PATH.jsonl
  promise_ledger.py --session <uuid>     # search every project dir
  promise_ledger.py --cwd /some/dir      # newest .jsonl for that cwd
  promise_ledger.py --since 2026-09-22T18:00   # only items at/after this UTC time

Exit status: 0 on success (including zero commitments found in a transcript
that has assistant text), 1 on bad arguments or when no transcript is found,
2 when the transcript holds no assistant text to scan (API-error records
written in Claude's name do not count), so "0 commitments" is never reported for a
file the script could not read.

Stdlib only.
"""
import argparse
import datetime
import difflib
import glob
import json
import os
import re
import sys

PROJECTS = os.path.join(
    os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")

# Commitment / follow-through phrases. Case-insensitive, matched per sentence.
PATTERNS = [
    r"\bI['’]ll\b",
    r"\bI will\b",
    r"\bI['’]m going to\b",
    r"\bI am going to\b",
    r"\bwill do\b",
    r"\blet me (?:also )?(?:add|log|file|queue|save|note|capture|follow up)\b",
    r"(?<!was )(?<!were )(?<!been )\b(?:logged|filed|queued)\b",
    r"\bcaptured (?:to|in|as)\b",
    r"\bsaved (?:to|in|as)\b",
    r"\b(?:added|appended) (?:it |this |that |them )?to (?:the )?(?:backlog|open items|index|todo|queue|log)\b",
    r"\b(?:next|then|after that),? I(?:['\u2019]ll| will| can| need)\b",
    r"\bafter (?:\S+ ){1,6}(?:lands|merges|finishes|completes|returns|is merged|is done)\b",
    r"\bonce (?:\S+ ){1,6}(?:lands|merges|finishes|completes|returns|is merged|is done)\b",
    r"\bfollow[- ]up\b.*\b(?:I|will)\b",
    r"\bremind(?:er)? (?:set|created)\b",
    r"\bstill (?:need|owe) to\b",
]
RX = re.compile("|".join(PATTERNS), re.IGNORECASE)

CODE_FENCE = re.compile(r"```.*?```", re.DOTALL)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(*\[`])|\n+")


def encode_cwd(path):
    """Project-dir names Claude Code has used for a cwd, current scheme first.

    Current versions replace every character other than a letter or digit
    with "-"; older ones replaced only "/" and " ".
    """
    names = [re.sub(r"[^A-Za-z0-9]", "-", path), re.sub(r"[/ ]", "-", path)]
    return list(dict.fromkeys(names))


def newest_jsonl(directories):
    files = []
    for d in directories:
        files.extend(glob.glob(os.path.join(d, "*.jsonl")))
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def find_session(uuid):
    hits = glob.glob(os.path.join(PROJECTS, "*", uuid + ".jsonl"))
    return hits[0] if hits else None


def clean(s):
    s = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", s)  # list bullets
    s = re.sub(r"^#+\s*", "", s)  # headings
    s = s.replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def user_text(msg):
    c = msg.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts = [b.get("text", "") for b in c
                 if isinstance(b, dict) and b.get("type") == "text"]
        return " ".join(parts)
    return ""


def extract(path, since=None):
    """Return (items, number of assistant text blocks scanned)."""
    items = []
    scanned = 0
    last_user = ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or rec.get("isSidechain"):
                continue
            typ = rec.get("type")
            msg = rec.get("message") or {}
            if typ == "user":
                if rec.get("isMeta") or rec.get("isCompactSummary"):
                    continue
                t = user_text(msg).strip()
                # tool_result-only user records have no text blocks; keep prior prompt
                if t and not t.startswith("<"):
                    last_user = t
                continue
            if typ != "assistant":
                continue
            # Claude Code writes API failures ("Not logged in", network errors)
            # as synthetic assistant records. Claude never said them.
            if rec.get("isApiErrorMessage") or msg.get("model") == "<synthetic>":
                continue
            ts = rec.get("timestamp", "")
            if since and ts and ts < since:
                continue
            for block in msg.get("content") or []:
                if not isinstance(block, dict) or block.get("type") != "text":
                    continue  # skip tool_use, thinking, anything else
                scanned += 1
                text = CODE_FENCE.sub(" ", block.get("text", ""))
                for raw in SENT_SPLIT.split(text):
                    s = clean(raw)
                    if len(s) < 12 or not RX.search(s):
                        continue
                    if s.startswith("|"):  # table rows are rarely promises
                        continue
                    items.append({"ts": ts, "text": s, "ctx": last_user})
    return items, scanned


def dedupe(items, threshold=0.85):
    kept = []
    norms = []
    for it in items:
        n = re.sub(r"[^a-z0-9 ]", "", it["text"].lower())
        if any(n == k or difflib.SequenceMatcher(None, n, k).ratio() >= threshold
               for k in norms[-200:]):
            continue
        norms.append(n)
        kept.append(it)
    return kept


def trim(s, n):
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def since_arg(value):
    """Validate --since as an ISO date or date-time; return it with a T separator."""
    v = value.strip().replace(" ", "T")
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            datetime.datetime.strptime(v, fmt)
        except ValueError:
            continue
        if len(v) in (10, 16, 19):  # strptime accepts 2026-1-5; transcripts don't
            return v
    raise argparse.ArgumentTypeError(
        f"invalid date/time {value!r}; use UTC YYYY-MM-DD, YYYY-MM-DDTHH:MM, or YYYY-MM-DDTHH:MM:SS")


def positive_int(value):
    try:
        n = int(value)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {value!r}")
    return n


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Exit 1 for bad input; exit 2 is reserved for "transcript not scanned".
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main():
    ap = Parser(description=__doc__.split("\n")[0])
    ap.add_argument("path", nargs="?", help="session .jsonl (default: newest for cwd)")
    ap.add_argument("--session", help="session UUID; searched across all project dirs")
    ap.add_argument("--cwd", default=os.getcwd(), help="cwd whose project dir to use")
    ap.add_argument("--since", type=since_arg,
                    help="ISO timestamp (UTC) lower bound, e.g. 2026-09-22T18:00")
    ap.add_argument("--max", type=positive_int, help="cap on items printed (default: all)")
    a = ap.parse_args()

    session = a.session or (None if a.path else os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if a.path:
        path = a.path
        if not os.path.isfile(path):
            sys.exit(f"no such transcript: {path}")
    elif session:
        path = find_session(session)
        if not path:
            sys.exit(f"no transcript found for session {session} under {PROJECTS}")
    else:
        dirs = [os.path.join(PROJECTS, n) for n in encode_cwd(os.path.abspath(a.cwd))]
        path = newest_jsonl(dirs)
        if not path:
            sys.exit("no .jsonl transcripts in " + " or ".join(dirs))
        print(f"note: no session id given; using the newest transcript for this folder. "
              f"If another session ran here more recently, pass --session.", file=sys.stderr)

    since = a.since
    found, scanned = extract(path, since)
    if scanned == 0:
        print(f"error: no assistant text found in {path}"
              + (f" at or after {since}" if since else "")
              + ". Wrong file, a format this script does not recognize, or --since too late; "
              "the ledger is NOT clear.", file=sys.stderr)
        sys.exit(2)
    items = dedupe(found)
    shown = items[: a.max] if a.max else items
    print(f"# Promise ledger\n\nTranscript: `{path}`  \n"
          f"Assistant messages scanned: {scanned}  \n"
          f"Commitments found: {len(items)}"
          + (f" (showing {len(shown)})" if len(shown) != len(items) else "") + "\n")
    print("Mark each: **done** (cite file/PR/record), **moved** to Open Items, or **dropped** (reason).\n")
    for i, it in enumerate(shown, 1):
        ts = it["ts"][:16].replace("T", " ") if it["ts"] else "?"
        ctx = trim(re.sub(r"\s+", " ", it["ctx"]), 80) if it["ctx"] else "(no prior user prompt)"
        print(f"{i}. [ ] `{ts}Z` {trim(it['text'], 200)}  \n   _context: after user: \"{ctx}\"_")


if __name__ == "__main__":
    main()
