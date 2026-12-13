# tokdigest — log digester

Feed it 50,000 lines; get back the story. Repeated and
near-duplicate lines collapse, every distinct error line is
kept with context, head and tail survive.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokdigest boot.log
./tokdigest boot.log --context 3 --head 30 --tail 30 --top 15
cat boot.log | ./tokdigest          # stdin
./tokdigest --selftest
```

Exit 0 ok, 1 unreadable/empty input, 2 usage.

## How it works

Each line is normalised for grouping: digit runs (timestamps,
IPs, counters) → `#`, `0x…` → `0x#`, long hex/UUID-ish runs →
`#`, whitespace collapsed, lowercased. Lines sharing a
normalised form are one pattern with count and first/last line
numbers. The digest emits, in original order: head and tail,
the first occurrence of every pattern (annotated
`[xN total, last line L]` or `[xN consecutive]`), and every
distinct exact error line — error, panic, fault, fatal,
exception, segfault, trap:, assert, failed, warn, denied,
timeout, cannot, unable — with ±context lines (default 2).
Header summarises lines in/out, distinct patterns, error
counts, and top repeated patterns. Invariant, tested: no
distinct error line is ever dropped; exact repeats collapse
into the count.

## Proof

Synthetic 50,000-line log (heartbeat + warnings + 10 planted
distinct errors): 340 lines out, all 10 planted errors present,
3 distinct patterns, 0.95 s. Integration test asserts the
invariant at 20,000 lines and via stdin.

## Limits

Normalisation is aggressive: two errors differing only in a
number group as one pattern (both exact lines still print —
they are distinct errors). Error detection is keyword-based;
`0 errors` counts as an error line, and a novel failure wording
with no keyword can collapse if it repeats. Caps: 600k lines,
16 MiB stdin, 300k patterns; truncation is noted in the header.
