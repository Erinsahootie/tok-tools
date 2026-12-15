# tokbrief — repo brief generator

An AI's first read of a repo should cost hundreds of tokens, not
tens of thousands. tokbrief walks a repo once and writes the
brief an AI actually needs first — what it is, how to build and
test it, where things live, which files and symbols matter — as
an `llms.txt` or an `AGENTS.md`, inside a token budget you set.
Deterministic: same repo, byte-identical brief. No timestamps,
no absolute paths; every path is repo-relative.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokbrief                      # brief for . to stdout, writes nothing
./tokbrief ../tok-lang --budget 1200
./tokbrief . --format agents --budget 800
./tokbrief . --write            # write ./llms.txt (or AGENTS.md)
./tokbrief . --format agents --write --force
./tokbrief . --out /tmp/brief.txt
./tokbrief --selftest
```

Options: `[dir]` (default `.`), `--budget N` (default 1200, min
100), `--format llms|agents` (default `llms`), `--write`,
`--force`, `--out PATH` (implies write). Exit 0 ok, 1 unreadable
directory / refused overwrite / write failure, 2 usage error.

Default is print-only: nothing is written unless you ask.
`--write` targets `<dir>/llms.txt` or `<dir>/AGENTS.md` by
format; `--out PATH` writes there instead. A successful write
prints one line: `wrote <path> (T tokens, budget B)`.

## Overwrite protection

An existing target is never overwritten without `--force` —
existence is checked with `access(2)`, so even an empty
hand-written `llms.txt` counts. Without `--force` tokbrief
refuses with a clear message and exit 1, before scanning, and
writes nothing. Hand-written briefs are precious; regenerating
one is an explicit act.

## Budget

The brief's token estimate never exceeds `--budget`. The
estimator is the shared lexical one (1 token per
identifier/number run + 1 per punctuation byte, whitespace
free), not any vendor's BPE count — treat the budget as
approximate and leave headroom. Sections are assembled in
priority order and each line is added only if it still fits, so
a tight budget cuts from the bottom, never mid-line, and never
leaves a dangling section header. Title and one-line summary
are always emitted, even at the minimum budget of 100.

Priority order: title + summary, build/test, map, languages,
key files, symbols, then docs links (`llms`) or working notes
(`agents`).

## Formats

- `llms`: `# name`, a `> summary` line (first README
  heading/paragraph, cleaned of markdown links/emphasis, else a
  generated `N files, M lines; languages: ...`), then sections
  ending in a markdown link list of key docs and files.
- `agents`: same facts, summary as a plain line, ending in an
  imperative "Working here" section: read README/SPEC first
  (only when they exist), where the main areas are, run the
  build/test commands above, use tokpack/tokindex if available,
  keep edits scoped, verify by building and testing.

## Detection

Only what files prove is claimed, and the build/test section is
labelled detected. Root files are checked by existence (so
`go.mod` counts even though the text walk skips it):

| Found | Brief says |
|---|---|
| `Cargo.toml` | `cargo build`; `cargo test` |
| `go.mod` | `go build ./...`; `go test ./...` |
| `package.json` | `npm test`, plus `npm run build` if a `"build"` script is present |
| `Makefile` / `makefile` / `GNUmakefile` | `make`; `make test` |
| `CMakeLists.txt` | `cmake -S . -B build`; `cmake --build build` |
| `pyproject.toml` | `python3 -m build`; `python3 -m pytest` (hint, if a test dir exists) |
| `setup.py` | `pip install -e .`; pytest hint as above |
| `build.sh` | `./build.sh` |
| `tests/run_tests.py` | `python3 tests/run_tests.py` |
| `tests/` or `test/` only | test directory present, runner not detected |
| `.tok` files | compile with tokc (`tokc.py <file>.tok --target x86_64 --elf`; exact path when `tokc.py` is at the root) |

Map lists top-level directories with file counts and key root
files (README/SPEC/LICENSE/CHANGELOG/CONTRIBUTING/`llms.txt`/
`AGENTS.md`). Languages are extension counts, top 8. Key files
are entry points (`main.*`, `lib.*`, `src/main.*`, `cmd/`) plus
the most-symbol source files with line/symbol counts. Symbols
are a strided sample of heuristic definitions (`kind name
path:line`, same extraction as tokindex) from those key files.

## Limits

Heuristic, not a compiler front-end: symbol extraction is
textual and can miss or invent definitions — verify before
surgery. The walk shares the tok-tools core filters: `.git`,
`target`, `node_modules`, `build`, `dist`, `vendor` and friends
are skipped, `.gitignore` support is basic (root file, simple
patterns, one `*`, no negation), symlinks are not followed, and
binary or >2 MiB files are skipped, so file/line counts cover
walked text files only. Build detection looks at the repo root
only; nested packages (workspaces, monorepos) are mapped but
their build commands are not claimed. Caps: 60,000 files,
262,144 symbols, 512 extensions/directories tallied. The
summary is one README line, cleaned and truncated — a repo
with a vague README gets a vague summary.
