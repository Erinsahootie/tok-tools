# tokpack — context packer

An AI's biggest cost is reading. tokpack walks a repo, scores
line windows against your query, and packs the highest-value
slices under a token budget, each with `path:start-end`
provenance. Every token earns its place.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokpack <dir> --budget 4000 --query "pmp page table walk smepmp"
./tokpack ../tok-lang --budget 3000 --query "arena reset exhausted"
./tokpack <dir> --budget 8000            # no query: README/SPEC/main first
./tokpack --selftest
```

Options: `--budget N` (default 8000, min 100), `--query "words"`
(repeatable; extra bare words join the query),
`--max-file-bytes N` (default 2 MiB), `--no-cache`,
`--cache-dir DIR`. Exit 0 ok, 1 unreadable root, 2 usage error.

## Saved-pack cache

On by default (`~/.cache/tokpack`, override `--cache-dir`,
disable `--no-cache`). The key is an FNV-1a hash of the tool
version + root + raw query + budget + max-file-bytes +
skipped/file counts + every candidate file's path, size and
**content** (sorted order). Any relevant change — edit, add,
remove, rename, a `.gitignore` change that alters the candidate
set, an option change — yields a different key, so a hit can
never serve a stale pack. Conservative the other way: a
differently spelled root/query with the same meaning misses
rather than hits wrongly.

A hit prints one header line, then the cached pack verbatim:

```
# tokpack cache hit key=daf340c307873c13 used=169 whole=747362 saved~747193 tokens vs reading repo; tree unchanged
```

(`saved~` = whole-repo tokens − pack tokens, clamped at 0.)
Honest scope: a hit still reads candidate files to hash their
contents — the saving is tokens and the re-scan/scoring, not
disk IO. Packs over the 8 MiB output buffer are emitted
directly and not cached. Keep the cache dir outside the packed
root (the default is); if it must live inside, name it
`.tokpack-cache`, which the walker skips.

## How it scores

- Query split into terms (stopwords dropped). Per line: 10 per
  term hit, +40 if the line is a definition (`fn`/`def`/`class`/
  `struct`/…), +term length per hit; +50 per term found in the
  file path.
- A matching line opens a window (−6/+18 lines); overlapping
  windows merge, capped at 64 lines so one hot file cannot eat
  the whole budget.
- Chunks sort by score desc, then tokens asc, then path/start —
  deterministic: same input, byte-identical pack.
- Greedy fill: a chunk that does not fit is skipped and smaller
  ones still pack. Header reports budget/used, files scanned/
  skipped, chunks selected, whole-repo tokens and pack share.

Token estimate: 1 per identifier/number run + 1 per punctuation
byte, whitespace free, +14 per chunk for its provenance header.
It is a lexical estimate, not any vendor's BPE count; treat the
budget as approximate and leave headroom.

## Proof

Risky crates, `pmp page table walk smepmp`, budget 4000: used
3987 of 747,362 whole-repo tokens, top chunks in
`rv-core/src/csr.rs` and `mmu.rs`, 0.37 s. Tok-lang,
`arena reset exhausted`, budget 3000: used 2964 of 112,898,
SPEC §7 plus arena code in both compilers.

## Limits

Windows are line-based, not function-boundary-aware (definition
lines get a score boost, not extraction). Comments are not
stripped — they often carry the why. `.gitignore` support is
basic (root file, simple patterns, one `*`, no negation).
Symlinks not followed; binary and >2 MiB files skipped.
