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
./tokjanitor --selftest
```

Options: `--top N` (1..100, default 10; top dirs and top files),
`--budget N` (approx tokens; sets top ≈ budget/45, clamped
3..50, unless `--top` is explicit), `--json`, `--quiet`.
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
note: symlinks not followed; hardlinks counted per link; ...
```

`special` aggregates the topmost `.git`, `target`,
`node_modules`, and cache-like dirs (`.cache`, `__pycache__`,
`.pytest_cache`, `.mypy_cache`, `.next`, `.turbo`,
`.parcel-cache`, `.tox`) — bytes plus how many such dirs.
Top dirs list the topmost special dirs themselves but not their
descendants, so one huge `target/` does not flood the list.
`--json` emits the same fields structured (`roots`,
`total_bytes`, `files`, `dirs`, `symlinks`, `unreadable`,
`special`, `top_dirs`, `top_files`, `top_extensions`) for MCP /
machine readers.

## Limits

Sizes are file bytes (lstat `st_size`), not disk blocks — sparse
files and block rounding differ from `du`. Symlinks are counted
(size of the link) but never followed. Hardlinks count once per
link. Caps: 131,072 dirs listed (totals still accumulate beyond
that; `dirs_capped` reports it), depth 64, 256 extensions.
Unreadable entries are counted, not fatal.

Platforms: same extern surface as tokpack
(`opendir`/`readdir`/`lstat`/`memcpy`, reclen-bounded dirent
copy), so the Windows POSIX shim and the macOS offset patch in
tok-lang packaging apply unchanged; it ships in the Linux,
Windows and macOS packages like the other walking tools.
