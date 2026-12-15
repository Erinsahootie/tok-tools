# tokproof — build/test proof receipt

Run a build or test command; get back a one-screen receipt
instead of a log. The receipt ties the result to the exact tree
that was tested, so "it passed" becomes checkable: same tree,
same hash, same counts.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokproof -- cargo test
./tokproof --root ~/repo --json make test
./tokproof --root ~/repo --hash ~/repo/gen -- ./run-tests.sh
./tokproof --selftest
```

`--` is optional: the first non-option argument starts the
command, and everything after it belongs to the command. The
command runs directly via `fork`/`execvp` — no shell, so no
quoting games; use `sh -c '...'` explicitly if you want a shell.
Stdout and stderr are captured merged through a pipe. Up to
16 MiB is stored for analysis; beyond that output is drained and
discarded (the command never blocks on a full pipe), total
lines/bytes still count everything, and the receipt says
`truncated`.

## Receipt

```
# tokproof
cmd: cargo test
exit: 0  duration_ms: 4213  result: PASS
counts: passed=297 failed=0
tree: fnv1a64:49fcc64998e911a7 files=3 bytes=18 root=.
first_error: none
output: lines=55 bytes=532 distinct_errors=0
```

`--json` prints the same as one line of JSON: `cmd` (array),
`exit`, `duration_ms`, `result` (`"pass"`/`"fail"`), `passed`,
`failed` (each `null` if unknown), `tree_hash`
(`"fnv1a64:..."`), `files`, `bytes`, `root`, `first_error`
(string or `null`, trimmed, capped at 200 chars),
`output_lines`, `output_bytes`, `distinct_errors`, `truncated`.
In human mode an unknown side reads `passed=unknown`, both
unknown reads `counts: unknown`, and truncation appends
`truncated` to the output line. `duration_ms` is wall time
(`CLOCK_MONOTONIC`) around fork-to-reap. `result` is PASS iff
exit is 0.

## Counts heuristic

Recognised shapes, case-insensitive: `N passed`,
`N failed`/`N failure(s)`, `N tests passed/failed`,
`N/M passed`, `N/M checks passed`, `N of M passed` (fraction
forms also derive `failed = M - N`), and labelled
`passed: N` / `failed: N` (`=` works too). That covers cargo
(`test result: ok. N passed; M failed`), pytest
(`N passed, M failed`), and plain summaries.

Resolution: explicit summary lines win — a `test result:` line,
a fraction, `N tests passed`, or any line carrying both counts.
Otherwise the maximum `N` seen before the keyword wins. Counts
are never summed, so repeated summaries, echoed commands, and
per-test lines cannot inflate them; each side (passed/failed)
resolves independently, so a lone `5 tests passed` reports
`passed=5 failed=unknown` rather than inventing a zero. Numbers
glued to a word, a decimal point, a slash, or a `label:` are
ignored, so denominators and timestamps do not count. It is a
heuristic: a stray `3 passed` in prose is believed, and a
runner with an exotic summary may read `unknown` — the exit
code and first error still carry the proof.

## First error

The first line matching the tokdigest keywords — error, panic,
fault, fatal, exception, segfault, `trap:`, assert, failed,
failure, warn, denied, timeout, cannot, unable —
case-insensitive, excluding lines that are just summaries:
`0 failed`, `0 errors`, `errors: 0`, `no warnings`,
`test result: ok...`, and any line carrying both a passed and
a failed count (the real failure lines precede it).
`distinct_errors` counts distinct exact error lines (repeats
collapse; tracking caps at 8192 distinct lines / 1 MiB, beyond
which it is a lower bound). If the command failed but no error
line matched, `first_error` is the last non-empty output line.
Warnings count as error lines, so a passing run can still show
a `first_error`.

## Tree hash

FNV-1a 64-bit, computed **before** the command runs — the hash
names the tree as tested, even if the command then generates
files. The hashed set is `--root` (default `.`) plus each
`--hash PATH` (a file or a directory tree; up to 64). Every
regular file is included, any size or type, except skip-dirs
(`.git`, `target`, `build`, `node_modules`, `dist`,
`__pycache__`, `.next`, `vendor`, `coverage`, `.cache`, `.hg`,
`.svn`) and matches of each root's `.gitignore` (the shared
tok-tools approximation: basename/path globs with one `*`, plus
substring match — not full git semantics). Nested symlinks are
not followed or hashed; a symlinked root/`--hash` path is
followed. Overlapping roots are deduplicated by path.

Files are hashed in sorted path order; per file the hash feeds
the path bytes as walked, a NUL byte, the file size in decimal,
a NUL byte, then the file's content bytes streamed from disk.
Same tree and same root spelling → same hash; any content,
size, or path change → different hash. Note the path is part of
the hash, so `--root .` and `--root /abs/path` over the same
tree hash differently — pick one spelling per project. An empty
tree hashes to the FNV offset basis, `fnv1a64:cbf29ce484222325`.
`files`/`bytes` describe the hashed set (sizes from `lstat`).

A missing/unreadable `--root` or `--hash` path, an unreadable
file in the tree, or a tree too large to hash completely
(>60000 files, >4 MiB of paths, depth >40) refuses before
running, exit 2: a receipt tied to a nonexistent or partial
tree is worthless.

## Exit codes

The exit code mirrors the wrapped command. Death by signal is
`128 + signal` (segfault → 139). A command that cannot be
exec'd (not found, not executable) exits 127 with an empty
output section. Usage errors, unknown options, missing
`--root`/`--hash` values, and the tree refusals above exit 2
without running anything. `--help` exits 0; `--selftest`
exits 0/1 and prints `selftest: all passed` on success.

## Limits

No timeout is built in — wrap with `timeout 60 ...` as the
command if you want one (its 124 then mirrors through). Not a
sandbox: tokproof runs an arbitrary command with your
privileges, inheriting your environment and working directory;
only the receipt is constrained. Analysis (counts, errors)
covers the stored 16 MiB prefix when output is truncated, so a
summary printed after 16 MiB of noise is missed — totals and
the `truncated` flag still tell the truth. FNV-1a is a change
detector, not a cryptographic hash; do not use the receipt
where forgery matters. The tree is hashed as found: files
changing mid-hash or mid-run are not detected.
