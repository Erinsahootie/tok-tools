# tokpin — prefix-cache guard for prompts

Prompt files often carry volatile lines near the top — a
timestamp, session/request id, UUID, epoch. LLM prefix (KV)
caches key on the exact leading bytes, so one changed line at
the top invalidates the cache for the whole prompt on every
call: the long static system prompt after it gets re-processed
(and re-billed, where cached input is cheaper) every time.

`tokpin` moves volatile lines below all static lines —
relative order kept within both groups — separated by a marker
line, so the static prefix stays byte-identical between calls
and can actually be cached. Written in Tok (`pin.tok`).
Idea credit: Gemini, via the tok-tools idea round.

```sh
tokpin prompt.txt > prompt.pinned.txt   # stats on stderr
cat prompt.txt | tokpin                 # stdin if no FILE (or "-")
tokpin prompt.txt --check               # report only, CI-friendly
tokpin --selftest | --version | --help
```

## Example

Input (3 volatile lines on top of a 60-line static body,
8,381 bytes total):

```text
Current date: 2026-12-20 17:32:33 MST
Session id: 550e8400-e29b-41d4-a716-446655440000
request_id=req_9f8e7d6c5b4a3210
Rule 1: You are a careful assistant; ...
...
Rule 60: ...
```

Output: the 60 static lines first, then
`<!-- tok-pin:volatile -->`, then the 3 volatile lines in
their original order. Stats on stderr:

```text
tokpin: volatile lines: 3 (first at line 1), stable prefix chars: 0 -> 8262, stable prefix tokens~: 0 -> 1680
```

Stable prefix = chars before the first volatile line, before
vs after (after = static-line total; the marker line itself is
not counted). Token figures are the same lexical estimate the
other tok-tools use (word/punctuation runs), not a real
tokenizer. Before: nothing was cacheable past line 1. After:
8,262 chars (~1,680 tokens) of prefix can hit the cache on
every call, and only the 3 volatile lines at the tail change.

`--check` prints one `line N: reason` per volatile line plus
a summary, and exits 1 if any volatile line appears before
the last static line (i.e. it would break the prefix), else
0 — so it can guard a prompt file in CI. On the example above
it exits 1 (`prefix: broken`); on tokpin's own output it
exits 0 (`prefix: ok`, volatile lines listed at the tail).
Re-running tokpin on its own output is byte-identical: an
existing marker line is recognised, dropped, and re-emitted
once. With no volatile lines the input is printed unchanged.
Exit codes: 0 ok, 1 unreadable file or `--check` prefix
broken, 2 usage error.

## Detection (heuristic, case-insensitive where sensible)

A line is volatile if it contains any of:

- ISO date `YYYY-MM-DD` (plausible year/month/day checked)
- time `HH:MM:SS` (ranges checked; bare `HH:MM` is not flagged)
- keywords: `timestamp`, `session id`/`session_id`/`session-id`,
  `request id`/`request_id`/`request-id`, `current date`,
  `current time`, `generated at`, `today is`, `now:`
- UUID shape (8-4-4-4-12 hex)
- `id:`/`id=` followed by a token of 8+ chars (`user_id=...`
  counts; the tail of a longer word like `valid: ...` doesn't)
- a run of 10+ digits (epoch seconds/millis)
- a run of 16+ hex chars (hashes, long ids)

Plain prose, version numbers (`1.2.3`), and short numbers are
deliberately not flagged; `--selftest` covers positives and
negatives for each rule, reorder correctness, and
already-pinned stability.

## Honest limits

- **Reordering can change semantics.** If a volatile line is
  an instruction header for the lines under it ("Current date:
  …" scoping what follows, a session block heading), moving it
  to the tail changes what the model reads. Review the diff
  before shipping a pinned prompt; tokpin cannot know which
  lines are headers.
- Heuristic detection cuts both ways: a line *discussing*
  timestamps will be flagged, and a volatile value in an
  unrecognised shape (a bare random word, a short id) will be
  missed. `--check` shows exactly what was flagged and why.
- The marker line is part of the prompt the model sees. It is
  an HTML comment, inert in most prompt formats, but it is
  there; delete it by hand if your format objects (the
  volatile lines stay at the tail either way).
- Stats count the static lines only, not the marker, so on an
  already-pinned file "before" (which includes the marker)
  can read slightly higher than "after".
- Input is read up to 16 MiB; prompts bigger than that are
  truncated. A final line without a trailing newline gains
  one when reordering happens (unchanged input stays exact).
