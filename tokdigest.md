# tokdigest — log digester

Feed it 16,000 lines of repeated cargo warnings; get back the
story in 41. Repeated and near-duplicate lines cluster to one
exemplar with a count, every distinct error pattern is shown,
and unique error lines are never hidden.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokdigest boot.log
./tokdigest boot.log --top 15
cat boot.log | ./tokdigest          # stdin
./tokdigest --no-cluster boot.log   # legacy exact-error digest
./tokdigest --selftest
```

Exit 0 ok, 1 unreadable/empty input, 2 usage. MCP: `tokdigest`
with `cluster: false` for the legacy digest.

## How it works

Each line is normalised to a signature (the tokloop idea —
case/whitespace/digit runs collapsed so timestamps and line
numbers do not mint new patterns — extended for logs):

- paths → `<path>.ext` (absolute, relative, `./`/`../`/`~/`,
  Windows drive paths; extension kept, prose like `and/or`
  stays literal)
- `0x…` addresses → `0x#`; long hex/UUID/MAC-ish runs → `#`
- standalone numbers → `#`, including separator runs
  (timestamps, IPs, `line:col`, sizes, `5.6ms`)
- digits embedded in a code/identifier are kept, so
  `error[E0308]` and `error[E0599]` never merge, nor do
  `utf8`/`x86_64` variants
- whitespace collapsed, lowercased

Lines sharing a signature are one pattern. The clustered
digest (default) emits exactly one exemplar per pattern — its
first occurrence, so body order is first-appearance order —
annotated `[xN total, lines F-L]` when it repeats. A unique
line is its own exemplar, so no unique error line is ever
hidden; every distinct error pattern is shown. The header
reports patterns/repeats and, for errors, distinct patterns
shown vs distinct exact lines and how many exact repeats were
clustered, so suppression is never silent. Top repeated
patterns are listed by count (`--top N`, 0 to omit).

`--no-cluster` is the legacy digest: every distinct exact
error line — error, panic, fault, fatal, exception, segfault,
trap:, assert, failed, warn, denied, timeout, cannot, unable
— with ±`--context` lines (default 2), plus `--head`/`--tail`
(default 20 each). Those three flags only affect
`--no-cluster`; in cluster mode exemplars already cover every
pattern, and re-emitting repeats as head/tail/context is
exactly the blow-up clustering removes.

## Proof

Synthetic cargo-style log: 2,000 diagnostics (4 warning kinds
× 500 across 97 files, each with `--> path:line:col`, source
snippet, caret and note lines), 20 repeated `error[E0308]`s,
3 unique final errors — 16,067 lines, 414,104 B, ~142,967
tokens (word/punctuation estimate). Previous digest:
14,088 lines out, 446,714 B, ~154,529 tokens (context around
every warning re-emitted nearly the whole log, larger than
the input). Clustered: 41 lines, 2,433 B, ~763 tokens —
99.5% smaller than the previous digest, all 9 distinct error
patterns and the 3 unique errors present, exact cluster
counts in the annotations. Integration tests assert exact
counts, one exemplar per pattern, unique-error preservation,
first-appearance order and `--no-cluster` exactness; MCP
tests cover `cluster` true/false/bad-type.

## Limits

Normalisation is aggressive by design: two errors differing
only in a standalone number or a path cluster as one pattern
(exemplar + count + first/last shown; `--no-cluster` prints
every distinct exact error). Quoted names/symbols are kept
literal, so an unused-variable warning for x and one for y
stay separate
patterns. Error detection is keyword-based; `0 errors` counts
as an error line, and a novel failure wording with no keyword
can still cluster if it repeats (its exemplar still prints).
Caps: 600k lines, 16 MiB stdin, 300k patterns; truncation is
noted in the header, and lines past the pattern cap print
unclustered rather than being hidden.
