# tokstate — handoff checkpoint (restart small, not from history)

A long agent session's history is the expensive way to restart:
the next agent re-reads every file dump and tool output to
recover a handful of facts. tokstate keeps those facts in one
small structured plain-text file — the next step, key=value
facts, open files, decisions, recent failures (e.g. tokloop
STOP receipts) and notes — updated as work happens. On restart,
read only `tokstate show`: a compact checkpoint capped at a
token budget (default 800). Written in Tok (`state.tok`).

```sh
tokstate init                                  # .tokstate, never clobbers
tokstate set goal "ship the checkpoint tool"   # key=value fact
tokstate add decision "plain-text sections, no json"
tokstate add file state.tok                    # open/touched file
tokstate add failure "tokloop STOP: E0308 x3, tried cast + clone"
tokstate add note "budget default 800"
tokstate next "wire into build.sh after review"
tokstate show                                  # restart: read this only
tokstate show --budget 200                     # tighter cap
tokstate clear
tokstate --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py state.tok --target x86_64 --elf -o tokstate
```

## Commands

- `init [--file PATH] [--force]` — create an empty checkpoint.
  If the file already exists it is left **unchanged** (exit 0,
  `exists ... --force resets`); `--force` resets it. A handoff
  is never silently clobbered by a stray init.
- `set KEY VALUE...` — set/replace a key=value fact (key:
  letters, digits, `_`, `-`, `.`, max 64 chars; value is the
  rest of the line, spaces included). `set next TEXT` is the
  next step, same as `next`.
- `add decision|file|failure|note TEXT...` — append an entry
  (plurals accepted; `add next TEXT` also works). Adding a
  file already listed moves it to the end (most recently
  touched last) instead of duplicating it.
- `next TEXT...` — replace the single next step.
- `show [--budget N]` — print the capped checkpoint (below).
  Bare `tokstate` is `show`. Missing file: exit 1 with the
  `init` hint, not an empty render.
- `clear` — empty the checkpoint, keeping the file.

Options may appear anywhere (`--file PATH` / `--file=PATH`,
`--budget N` / `--budget=N`, `--force`); `--` makes the rest
literal text, so `tokstate add note -- --force is literal`
stores that text. Default file is `.tokstate`, or
`$TOKSTATE_FILE` when set; `--file` wins over both. Parent
directories of `--file` are created. Mutating commands
(`set`/`add`/`next`/`clear`) auto-create a missing file, so
`init` is a deliberate-start marker, not a prerequisite.
Every mutation prints one compact line with the section
counts, e.g.
`tokstate: saved .tokstate next=1 kv=2 decisions=1 files=2 failures=1 notes=1`.

## Storage format

Plain text, sections, one entry per line — parseable by eye,
by grep, or by the next agent, and safe to hand-edit:

```
# tokstate v1
[next]
wire into build.sh and README after parent review
[kv]
goal=handoff checkpoint for agent restarts
branch=main
[decisions]
- plain-text sections, no json, hand-editable
[files]
- tokstate.md
- state.tok
[failures]
- tokloop STOP: E0308 mismatch x3, tried cast + clone
[notes]
- budget default 800, elide oldest first
```

Tabs/newlines/CR/backslash inside an entry are escaped
(`\t`, `\n`, `\r`, `\\`) so an entry is always one line.
Parsing is tolerant: comments and blank lines are ignored,
unknown sections are skipped, a multi-line `[next]` is joined
with spaces, bare lines in a list section count as entries,
and kv values may contain `=`.

Storage is size-capped so the file cannot grow back into a
transcript: at most 100 decisions, 100 files, 50 failures,
100 notes and 64 kv pairs (a full section drops its oldest
entry), and each entry is truncated at 1000 bytes with a
` [...]` marker — marked, never silent.

## `show`: the capped restart read

```
# tokstate tokens~=80/800
next: wire into build.sh and README after parent review
kv: goal=handoff checkpoint for agent restarts; branch=main
files: tokstate.md, state.tok
failures:
- tokloop STOP: E0308 mismatch x3, tried cast + clone
decisions:
- plain-text sections, no json, hand-editable
notes:
- budget default 800, elide oldest first
```

The header token count includes the header itself. Token
counts are the lexical estimate used by tokdedup/tokpack
(alphanumeric runs count 1, each punctuation byte counts 1,
whitespace free), not a real tokenizer.

When the render exceeds `--budget` (default 800, min 30),
entries are elided oldest-first in this priority order until
it fits: **notes, then decisions, then failures beyond the
most recent 3, then kv, then files, then failures down to
the most recent 1, then the next step itself is truncated**
(marked `[...]`). Next step, files and recent failures are
therefore the last things a tight budget can take. Elision is
always announced right under the next step:

```
# tokstate tokens~=187/200
next: parent review, then wire build.sh README AGENTS and run full gate
[... elided 52 older notes=25 decisions=25 failures=2 ...]
kv: goal=ship tokstate handoff checkpoint; branch=main
files: state.tok, tokstate.md, build.sh, README.md, AGENTS.md
failures:
- failure 3: tokloop STOP same signature x3, tried fix variants, root cause still open
...
```

Elided entries still exist in the file; only the render is
capped. Raise the budget to see more.

## Measured (honest)

- The small checkpoint above (2 kv, 1 decision, 2 files,
  1 failure, 1 note, next step) renders at **80 tokens~** —
  that is the whole restart read.
- Synthetic bloat test: 25 decisions + 25 notes + 8 failures
  + 5 files + 2 kv + next (65 entries, 5,511-byte file).
  `show` rendered **790/800 tokens~**, eliding the 16 oldest
  notes; `show --budget 200` rendered **187/200 tokens~**
  (807 bytes), eliding 52 entries and keeping next, kv, all
  files and the 6 most recent failures.
- Against history size (arithmetic, illustrative): restarting
  from a 50,000-token transcript via the default cap is
  800 tokens instead — 98.4% less restart context; at
  `--budget 200`, 99.6% less. The saving is only real if the
  checkpoint was kept current; tokstate cannot recover facts
  nobody recorded.

## Limits

- **It records what you tell it.** No automatic extraction
  from a transcript — pair it with tokloop (record failures,
  paste the STOP summary into `add failure`) and tokdedup
  (scrub the history you keep elsewhere).
- **Lossy caps.** Section caps drop the oldest entries from
  the file itself, and entries over 1000 bytes are truncated.
  Decisions that must survive forever belong in the repo
  (README/AGENTS), with tokstate pointing at them.
- **No locking.** Concurrent writers are last-writer-wins;
  one checkpoint per agent/task, or use distinct `--file`s.
- **Plain text, no secrets.** The file is meant to be read by
  the next agent; do not put tokens or passwords in it.
- Budget minimum is 30 tokens~ (below that the header, next
  step and elision marker alone do not fit honestly).
  `--budget` above 100000 is a usage error.

Exit codes: 0 ok, 1 io error / no checkpoint for `show`,
2 usage error.
