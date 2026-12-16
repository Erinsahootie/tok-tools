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
`--max-file-bytes N` (default 2 MiB), `--delta`, `--no-cache`,
`--strict-cache`, `--cache-dir DIR`. Exit 0 ok, 1 unreadable root, 2 usage error.

## Saved-pack cache

On by default (`~/.cache/tokpack`, override `--cache-dir`,
disable `--no-cache`). Two layers:

1. **Metadata fast path.** A state file
   (`<options-key>.state`, options = tool version + root + raw
   query + budget + max-file-bytes + skipped/file counts)
   records the pack's content key plus, per candidate file in
   sorted order, size, mtime (sec+ns), ctime (sec+ns), inode
   and device from the walk's `lstat`. A repeat run whose walk
   reproduces that metadata exactly serves the cached pack
   without opening candidate files — the walk itself is the
   only IO. Measured on a synthetic 20,000-file / 96.8 MB
   tree: content-hash hit 23.1 s → fast hit 0.087 s (~265x);
   on tok-lang, strict hit 0.187 s → fast hit 0.003-0.005 s.
2. **Content-hash fallback.** Any metadata mismatch — edit,
   touch, add, remove, rename, replace, a `.gitignore` change
   that alters the candidate set, an option change — falls
   back to the original key: FNV-1a of version + root + raw
   query + budget + max-file-bytes + skipped/file counts +
   every candidate file's path, size and **content** (sorted
   order), pack at `<content-key>.pack`. A touch-only change
   still hits there and refreshes the state file, so the next
   run is fast again. A corrupt/missing state or pack likewise
   falls back and repairs itself; it never errors.

Residual risk, honestly: the fast path trusts metadata. An
edit that keeps the same size, inode and device AND lands
within the filesystem's timestamp granularity for both mtime
and ctime could serve a stale pack. Restoring mtime after an
edit does **not** fool it — ctime cannot be reset by
`utimens`, so that edit is caught (tested, as are same-size
edits and touch-only hits). On nanosecond-timestamp
filesystems the window is ~ns; on coarse-timestamp
filesystems (FAT, some network mounts) it can be seconds.
`--strict-cache` skips the fast path and always
content-hashes (the pre-fast-path behaviour); `--no-cache`
bypasses both layers and writes nothing. Conservative the
other way: a differently spelled root/query with the same
meaning misses rather than hits wrongly. Metadata offsets
assume Linux x86-64 `struct stat`, like the rest of the
walker.

A hit prints one header line, then the cached pack verbatim:

```
# tokpack cache hit key=daf340c307873c13 used=169 whole=747362 saved~747193 tokens vs reading repo; tree unchanged
```

(`saved~` = whole-repo tokens - pack tokens, clamped at 0.)
Packs over the 8 MiB output buffer are emitted directly and
not cached. Keep the cache dir outside the packed root (the
default is); if it must live inside, name it
`.tokpack-cache`, which the walker skips. Old `.pack`/`.state`
files are not garbage-collected.

## Delta packs (`--delta`, MCP `delta=true`)

For the re-pack-after-editing loop: instead of re-sending the
whole pack, send only what changed since the last `--delta`
pack for the same root/query/budget/max-file-bytes.

```sh
./tokpack <dir> --budget 8000 --query "arena reset" --delta
# first run: full pack + baseline recorded
# ...edit a file or two...
./tokpack <dir> --budget 8000 --query "arena reset" --delta
# header + sections for changed/new files only, removed and
# renamed files listed, unchanged files omitted entirely
# no edits at all: a tiny "delta: no changes" pack, no sections
```

State: `<delta-key>.delta` in the cache dir (`--cache-dir`, else
`~/.cache/tokpack`), separate from the saved-pack cache files.
The delta key is version + root + raw query + budget +
max-file-bytes — deliberately not the candidate/skipped counts,
so adds and removes diff against the baseline instead of
missing it. Per candidate file (sorted) the baseline records
the stage-1 metadata (size, mtime/ctime sec+ns, inode, device)
plus a content hash and token estimate. All candidates are
tracked, not just packed ones, so a previously unpacked file
that changes into relevance is still caught.

Change detection mirrors the cache fast path: metadata-identical
files are unchanged without being opened; metadata-changed files
are content-hashed (touch-only = unchanged, baseline metadata
refreshed); hash-changed files are `changed`. A new path whose
size+hash matches a vanished path is a `renamed:` line with no
section (you already have the content; only provenance moved);
a rename-plus-edit is removed + new section. Vanished files are
`removed:` lines — including files that stopped being candidates
(deleted, ignored, oversize, binary). Changed/new files are
scored and packed under the same budget, but the budget now
covers only their sections (plus the header/lists), so a changed
file can show more than it did in the full pack — delta is not
"full pack minus unchanged sections". A changed file with no
selected slice (no query match, or budget exhausted) is named on
a `changed but no slices shown:` line, never silently dropped,
even though the baseline then advances past it.

Measured on a synthetic 120-file tree (93,962 whole-repo
tokens, query hits on every line so each changed file's chunk is
its whole 60 lines), budget 8000: full pack 35,235 bytes /
~7,334 tokens; delta after 1 edit 4,350 B / ~905 (88% saved),
after 2 edits 8,306 B / ~1,714 (77% saved), unchanged repeat
226 B / ~53 (99% saved). At budget 4000 the same deltas save
73% / 48% / 98% — the saving scales with how much of the full
pack was unchanged files.

Composition with the cache, exactly: delta mode neither reads
nor writes `.pack`/`.state` — `--no-cache` therefore changes
nothing for `--delta`, and the `.delta` baseline is still
recorded in the cache dir (that is the point of the mode; there
is no stateless delta). `--cache-dir` locates the baseline.
`--strict-cache` in delta mode means always content-hash, never
trust metadata; without it, the residual metadata risk is the
same as the cache fast path above (same-size/same-inode edit
inside timestamp granularity). Only `--delta` runs read or
advance a baseline: an interleaved normal pack does not move
it, so the next delta still shows edits made before that pack.
A query/budget/root/max-file-bytes change names a different
`.delta` file, so it is a fresh full-pack baseline — and
returning to the earlier options resumes that baseline where it
left off. A corrupt/truncated/unsorted baseline likewise falls
back to a full pack and is rewritten; it never errors. Old
`.delta` files are not garbage-collected. If no state dir is
available (no `HOME`, no `--cache-dir`), `--delta` emits a full
pack and records nothing, and says so in the header.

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
