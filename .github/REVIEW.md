# Review rules for the automatic PR review

The "Claude review" workflow (`.github/workflows/claude-review.yml`) gives
these rules to an independent Claude that reviews every pull request from a
branch of this repository. Change this file to make the review stricter or more
lenient.

## What to read

- The diff (`gh pr diff`) and the PR description (`gh pr view`).
- The `CLAUDE.md` files (root, `raspberry/`, `firmware/`): they are the
  project's rules. Read the one for every area the diff touches.
- The surrounding code of every changed function, not only the changed lines.
- Earlier review comments on this PR: verify that each earlier finding is
  fixed or answered convincingly. Don't repeat a finding that was answered
  with a good reason, and don't invent new nits on unchanged code.

## Blocking findings (the check fails)

Only these block the merge:

1. **Correctness bugs** in the change: wrong behaviour, crashes, data loss,
   race conditions, resource leaks, broken error handling. Describe a concrete
   input or situation that goes wrong.
2. **Protocol breakage:** a change to the Pi ↔ mainboard protocol that isn't
   reflected in `protocol/transcripts/`, a transcript changed to make a refactor
   pass, or one side changed without the other (see "Changes that touch both
   sides" in the root `CLAUDE.md`).
3. **Broken project rules** from a `CLAUDE.md`, for example:
   - a finished backlog item not moved to `BACKLOG_DONE.md`, or IDs reused
   - a new firmware command without a success and a failure transcript case
   - error codes renumbered, or new ones inserted instead of appended
   - user-facing GUI text not in German, code or comments not in English
   - tests that read or write the real `~/.config/barbot`
4. **Missing tests** for changed behaviour, or tests weakened, skipped or
   deleted to get green.
5. **Security problems:** secrets in the repository, workflows that run
   untrusted code with secrets, injection of PR text into shell commands.
6. **Release breakage:** changes that would break `raspberry_archive.yml`,
   `install.sh`, or the firmware builds CI doesn't cover.

## Non-blocking findings (posted, but the check passes)

Style, naming, readability, small simplifications, documentation wording,
ideas for later. Mark them as `Nit:` at the start of the comment. Don't post
more than five nits per round.

## How to report

- Post every finding as an inline comment on the line it is about, with
  `confirmed: true`. Start with **Blocking:** or **Nit:**, say what is wrong,
  why, and what a fix looks like.
- Then post one summary comment with `gh pr comment` (format in the workflow
  prompt).
- Be specific and verifiable. If you aren't sure something is a bug, check the
  code; if you still aren't sure, it's a nit, not a blocker.
- Never approve, merge, push or change the PR. You only comment.
