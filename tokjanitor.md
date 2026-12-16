# tokjanitor — context janitor

Disk/cache questions ("where did the space go?", "what can be
cleaned?") usually cost pages of `du`/`find` output. tokjanitor
answers in one tiny structured report: per-root totals, biggest
dirs and files, `.git`/`target`/`node_modules`/cache sizes, file
counts, top extensions. **Read-only: it never deletes or writes
anything** — deciding what to remove stays with the human/AI.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokjanitor                 # survey '.'
./tokjanitor ~/projects --top 20
./tokjanitor repo-a repo-b --json
./tokjanitor . --budget 400  # approx token budget sizes the lists
./tokjanitor . --full        # full detail inside special dirs
./tokjanitor --selftest
```

Options: `--top N` (1..100, default 10; top dirs and top files),
`--budget N` (approx tokens; sets top ≈ budget/45, clamped
3..50, unless `--top` is explicit), `--json`, `--quiet`,
`--full` (MCP `full: true`).
Long scans print `tokjanitor: scanning... N files, M dirs` to
stderr every 20,000 files so they never look hung (stdout
report/JSON stays clean); `--quiet` suppresses that, and the
MCP server passes it. Up to 32 roots;
a root may be a single file. Exit 0 ok, 1 unreadable root,
2 usage error.

## Report

Human form (~15 lines at `--top 5`):

```
# tokjanitor (read-only; nothing deleted)
root: . 775.5 KiB (794102 bytes)
total: 775.5 KiB files=40 dirs=7 symlinks=0 unreadable=0
special: .git=0 B(0) target=0 B(0) node_modules=0 B(0) cache=75.7 KiB(3)
top dirs:
  106.8 KiB files=7 ./mcp
  ...
top files:
  88.1 KiB ./tokbrief
  ...
top extensions: (none)=408.4 KiB(11) .tok=191.6 KiB(8) ...
note: 3 special dir(s) summarised (1234 files): totals exact; ...
note: symlinks not followed; hardlinks counted per link; ...
```

`special` aggregates the topmost `.git`, `target`,
`node_modules`, and cache-like dirs (`.cache`, `__pycache__`,
`.pytest_cache`, `.mypy_cache`, `.next`, `.turbo`,
`.parcel-cache`, `.tox`) — bytes plus how many such dirs.
Top dirs list the topmost special dirs themselves but not their
descendants, so one huge `target/` does not flood the list.

**Summarised special dirs (default).** The topmost special dirs
are walked by a lean summing pass: every file/symlink inside is
still `lstat`'d and its `st_size` added, so `total_bytes`,
per-root bytes, file/dir/symlink/unreadable counts, `special`,
and top-dirs bytes/files are **exact — identical to `--full`**
(and to `du -sb --apparent-size` on the test tree below). What
is skipped is only bookkeeping the report never showed for
special internals: per-dir listing entries, extension tally,
top-file tracking, category checks — plus per-entry path
alloc/copy (one reusable path buffer, append/truncate) and the
`lstat` for subdirectories (recognised via dirent `d_type`;
`DT_UNKNOWN` and every non-dir still go through `lstat`, so
filesystems without `d_type` stay exact). The visible
consequence: **top files and top extensions exclude special
internals** by default, and the report says so
(`note: N special dir(s) summarised (M files): totals exact;
top files/extensions skip special internals (--full for
detail)`). `--full` restores the legacy full-detail walk
exactly, top files/extensions included — use it when the
biggest file inside `target/` is the question. A root that is
itself a special dir (`./tokjanitor target`) is summarised the
same way. Nested special dirs are part of the outer summary,
never double-counted. Progress/`--quiet` behave the same in
both walks. `--json` emits the same fields structured (`roots`,
`total_bytes`, `files`, `dirs`, `symlinks`, `unreadable`,
`special`, `top_dirs`, `top_files`, `top_extensions`) plus
`full`, `summarised_special_dirs`, `summarised_files`, for MCP /
machine readers.

Measured (synthetic tmpfs tree, warm cache: 62,002 files —
60,001 under `target/debug/deps/...`, 2,000 `src/*.rs`, 325
dirs, 2 symlinks; median of 11 interleaved runs): before
212 ms -> summarised 178 ms (1.19x), `--full` 211 ms,
`du -sb --apparent-size` 136 ms. Totals identical in all four
(30,755,555 bytes; also matched an independent Python
`os.walk`+`lstat` sum). The remaining cost is the unavoidable
`readdir`+`lstat` per file — exact apparent sizes require it;
`du` is faster mainly via dirfd-relative `fstatat`, which would
need new `extern fn` surface and Windows-shim support.

## Limits

Sizes are file bytes (lstat `st_size`), not disk blocks — sparse
files and block rounding differ from `du` without
`--apparent-size`. Symlinks are counted
(size of the link) but never followed. Hardlinks count once per
link. Caps: 131,072 dirs listed (totals still accumulate beyond
that; `dirs_capped` reports it — summarised special internals
no longer consume listing slots), depth 64, 256 extensions.
Unreadable entries are counted, not fatal.

Platforms: same extern surface as tokpack
(`opendir`/`readdir`/`lstat`/`memcpy`, reclen-bounded dirent
copy), so the Windows POSIX shim and the macOS offset patch in
tok-lang packaging apply unchanged; it ships in the Linux,
Windows and macOS packages like the other walking tools.
