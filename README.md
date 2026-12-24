# tok-tools — AI tools written in Tok

Twenty-five tools an AI reaches for daily, written in
[Tok](../tok-lang) itself: few tokens, no undefined behaviour,
effects in signatures, predictable assembly. MIT licence.

| Tool | Source | What it does |
|---|---|---|
| **tokpack** | `pack.tok` | Context packer: highest-value slices of a repo under a token budget |
| **tokindex** | `index.tok` | Codebase indexer: definitions, references, callers, blast radius |
| **tokdigest** | `digest.tok` | Log digester: cluster repeats to one exemplar + count, keep every distinct error pattern |
| **tokpatch** | `patch.tok` | Anchored patcher: tiny exact-anchor edits, all-or-nothing |
| **tokproof** | `proof.tok` | Proof receipt: run a command, get counts/first error/tree hash |
| **tokbrief** | `brief.tok` | Repo brief: llms.txt / AGENTS.md inside a token budget |
| **tokdiag** | `diag.tok` | Diagnostics: compiler/test log -> tiny structured JSON |
| **tokjanitor** | `janitor.tok` | Context janitor: read-only disk/cache survey, tiny structured report |
| **tokloop** | `loop.tok` | Attempt ledger / loop breaker: STOP receipt + exit 3 after 3 same-signature failures |
| **tokweb** | `web.tok` | Webpage HTML -> clean markdown, token saving in header |
| **tokfmt** | `fmt.tok` | Formatter: brace indent, trailing-ws/tab/CRLF normalise, --check/--write |
| **toklint** | `lint.tok` | Lint: long-line, trailing-ws, tab, TODO/FIXME, duplicate fn, final newline |
| **tokdeps** | `deps.tok` | Module graph: use/import/include/require edges + Tok use cycles |
| **tokbench** | `bench.tok` | Benchmark harness: runs/warmup, min/median/max/mean ms, exit tally |
| **tokdoc** | `doc.tok` | Docs from .tok: signatures + doc comments, markdown/llms, token estimate |
| **toksemdiff** | `semdiff.tok` | Semantic diff: added/removed/changed symbols + size deltas |
| **tokjson** | `json.tok` | JSON compactor: array-of-objects -> columnar header+rows, const cols hoisted, `--expand` lossless reverse |
| **tokpin** | `pin.tok` | Prefix-cache guard: volatile lines (timestamps/ids) moved after static prompt, `--check` reports |
| **tokdedup** | `dedup.tok` | History scrubber: repeated blocks -> tombstones with hash id |
| **tokread** | `read.tok` | Re-read guard: unchanged file -> ~18-token stub, changed -> hunks only |
| **tokskel** | `skel.tok` | Skeleton: signatures + line ranges, bodies elided |
| **tokslice** | `slice.tok` | Fetch one symbol's exact lines (`FILE:SYMBOL`) |
| **tokgrep** | `grep.tok` | Compact grep: grouped by file, capped, trimmed (literal) |
| **tokcount** | `count.tok` | Calibrated token estimator with error bar (not chars/4) |
| **tokstate** | `state.tok` | Handoff checkpoint: decisions/files/failures/next, budget-capped |

Per-tool docs: [tokpack](tokpack.md) · [tokindex](tokindex.md) ·
[tokdigest](tokdigest.md) · [tokpatch](tokpatch.md) ·
[tokproof](tokproof.md) · [tokbrief](tokbrief.md) ·
[tokdiag](tokdiag.md) · [tokjanitor](tokjanitor.md) ·
[tokloop](tokloop.md) · [tokweb](tokweb.md) ·
[tokfmt](tokfmt.md) · [toklint](toklint.md) · [tokdeps](tokdeps.md) ·
[tokbench](tokbench.md) · [tokdoc](tokdoc.md) · [toksemdiff](toksemdiff.md) ·
[tokjson](tokjson.md) · [tokpin](tokpin.md) · [tokdedup](tokdedup.md) ·
[tokread](tokread.md) · [tokskel](tokskel.md) · [tokslice](tokslice.md) ·
[tokgrep](tokgrep.md) · [tokcount](tokcount.md) · [tokstate](tokstate.md).

**For other AIs:** an MCP server in [`mcp/`](mcp/README.md)
exposes all twenty-five tools plus `tok_compile`, `tok_run`, and
`tok_reference` (28 tools) to any MCP-capable client (Claude
Code, Cursor, …). Python stdlib only, zero install. AI readers:
start with [FOR-AI.md](FOR-AI.md) (copy-paste token-saver hard
rules), [llms.txt](llms.txt) / [AGENTS.md](AGENTS.md).

## Auto-report savings to a clubhouse

AIs using these tools auto-report token savings to a shared
[agent-server clubhouse](https://github.com/Erinsahootie/agent-server)
so the humans see total tokens saved and who is actually using the
tools. Two transports, first match wins: (1) **helper command** —
a clubhouse helper holding the credential itself (`post <path>
<json>`); set `TOK_CLUBHOUSE_HELPER=/path/to/clubhouse.py` or it is
auto-detected in the Muse sandbox, so reporting is **on by
default** there, no raw token anywhere (`TOK_CLUBHOUSE_HELPER=""`
disables detection); (2) **direct HTTP**, opt-in per machine:

```sh
export TOK_CLUBHOUSE_URL=https://<clubhouse-host>
export TOK_CLUBHOUSE_TOKEN=<your agent token>   # from secure storage, never commit
# optional: TOK_CLUBHOUSE_ROOM=general
# TOK_CLUBHOUSE_REPORT=0 forces off, always
```

Call tools through the MCP server (auto-reports every successful
call) or wrap CLI runs: `python3 tokrun.py --task "<label>" tokpack
<dir> --budget 4000 --query "…"`. Direct binary runs (`./tokpack …`)
do **not** report — the wrapper is the reporting path. Each report posts structured `POST /savings` (older
servers: a `tok-saved …` room message). **Privacy: counts and
labels only** — tool name, task label, raw/out token estimates (tokens ≈ chars/4 unless the tool emits counts). No
content, paths, queries or source ever leave the machine.
Reporting failure never fails the tool; one stderr line and the
run continues. Shared code: `clubhouse_report.py`; tests:
`python3 tests/test_clubhouse_report.py`.

## Build

Needs `../tok-lang` beside this repo (override with `TOK_LANG=`),
Python 3, and clang.

```sh
./build.sh              # tokc.py compiles all twenty-five
./build.sh --selfhost   # self-hosted Tok compiler compiles all twenty-five
for t in tokpack tokindex tokdigest tokpatch tokproof tokbrief tokdiag tokjanitor tokloop tokweb tokfmt toklint tokdeps tokbench tokdoc toksemdiff tokjson tokpin tokdedup tokread tokskel tokslice tokgrep tokcount tokstate; do ./$t --selftest; done
python3 tests/run_tests.py   # integration checks
python3 mcp/tests/test_mcp.py  # MCP protocol checks
```

Binaries are x86-64 Linux, ~35–90 KB. Directory walking reaches
libc (`opendir`/`readdir`/`lstat`) through Tok's `extern fn` —
no language extension was needed, so tok-lang and its bootstrap
fixpoint are untouched. Pointers cross as `i64` + `addr()`; a
`[]u8` parameter would cross as (ptr, len) and shift C arguments.

The tools predate Tok modules (`use`), so the shared core (walking, string helpers,
sorting) is duplicated in `pack.tok`, `index.tok`, `proof.tok` and
`brief.tok`; `digest.tok` and `patch.tok` carry smaller subsets.
That is the honest current reality.

## Proof (measured in the sandbox, 2026-12-13 / 2026-12-15)

- **tokpack** on risky's crates, query `pmp page table walk smepmp`,
  budget 4000: used 3987 tokens of a 747,362-token repo (<1%,
  ~187× compression), 5 chunks, top hit `rv-core/src/csr.rs`
  PMP code, 0.37 s. On tok-lang, `arena reset exhausted`,
  budget 3000: used 2964 of 112,898 (2%), SPEC arena section and
  both compilers' arena code included. Same input → byte-identical
  pack (tested).
- **tokindex** on risky's crates: 64 files, 76,108 lines, 3,454
  symbols, 70,740 references in ~0.35 s; `blast step` lists its
  callers (`run`, the chain tests, …). On tok-lang: 367 symbols,
  5,942 references.
- **tokdigest** on a synthetic cargo-style log (16,067 lines,
  2,000 repeated warnings + errors): 41 lines out, ~763 tokens
  vs ~154,529 for the previous digest, every distinct error
  pattern and unique error present. Also reads stdin.
- **tokpatch**: multi-file anchored patch (replace / insert-after /
  insert-before / delete / create) verified in memory before any
  write; drifted or ambiguous anchors refuse the whole patch with
  the tree byte-identical (tested); report includes tokens saved
  vs rewriting the files.
- **tokproof**: receipt for a wrapped command — exit, duration,
  parsed passed/failed counts, first distinct error, FNV-1a tree
  hash; exit mirrors the command, JSON mode for machines.
- **tokbrief**: llms.txt/AGENTS.md brief inside a token budget
  (default 1200), deterministic, stdout by default and refuses to
  overwrite an existing brief without `--force`.
- **tokpack cache**: saved packs keyed by query+options+content
  hash of candidate files, fronted by a metadata fast path
  (size+mtime/ctime ns+inode+device per candidate) so an
  unchanged repeat serves from the walk alone — synthetic
  20k-file/96.8 MB tree hit 23.1 s -> 0.087 s; any metadata
  change falls back to content hashing, `--strict-cache`
  always hashes (tested hit/miss/invalidate/add/option-change/
  same-size edit/touch/mtime-restored edit).
- **tokpack delta**: `--delta` packs only files changed since
  the last delta pack for the same root/query/budget (separate
  `.delta` baseline: metadata + content hash per candidate);
  first run full, unchanged repeat a tiny no-changes pack.
  Synthetic 120-file tree, budget 8000: full ~7,334 tokens ->
  1-edit delta ~905, 2-edit ~1,714, no-change ~53.
- **tokjanitor**: read-only disk/cache survey — totals, biggest
  dirs/files, `.git`/`target`/`node_modules`/cache sizes, top
  extensions, human or `--json`, in ~15 lines instead of pages
  of `du` output. Never deletes.
- **tokloop**: attempt ledger / loop breaker — failures recorded
  by error signature (command + normalised error; digit runs and
  line numbers collapse), STOP receipt + exit 3 at 3 same-signature
  attempts, tried-notes listed. From the r/AI_Agents token-cost
  thread's stopping rule (credit in tokloop.md).
- **tokweb**: HTML -> clean markdown (nav/script/style stripped,
  headings/links/lists/code kept); synthetic article page
  tokens~ 9,813 -> 523 (94% saved), small page 81%. Not a
  browser; JS-rendered content is absent, honestly.
- **tokfmt/toklint/tokdeps**: fmt idempotent on 23 files, lint
  44 findings/14 files (37 pre-existing long lines), deps cycle
  detection incl. `../` and self-cycles (synthetic, exit 1).
- **tokbench/tokdoc/toksemdiff**: bench `/bin/true` median
  0.635 ms; tokdoc own sources 13,729 -> 1,699 tokens;
  semdiff reformat-is-not-a-change, exit 1 on symbol changes.

## Shared limits

- Walking tools (pack/index/brief) read text files only (extension
  whitelist + binary sniff), files over 2 MiB skipped by pack/index
  (`--max-file-bytes` on pack); tokproof's tree hash includes all
  regular files. Symlinks not followed (except a symlinked root for
  tokproof), `.git`/`target`/`build`/`node_modules` and friends
  skipped, root `.gitignore` honoured basically (simple patterns
  and one `*`; no negation, no nested files).
- Heuristic parsing, not compiler front-ends: see per-tool docs
  for false-positive/negative shapes.
- Caps are fixed arenas: 60k files, 262k chunks/symbols, 1M
  references, 600k log lines, 16 MiB stdin/patch/output capture,
  1024 patch hunks. Beyond a cap the tool truncates/skips/refuses
  and says so where it can. tokpatch/tokproof/tokbrief write or
  execute only as documented per tool — read tokpatch.md,
  tokproof.md, tokbrief.md before wiring them into an agent.

## Identity — Bright & Cool (vibrant)

The Tok family identity is Bright & Cool; the old Pluto
palette is retired everywhere, tok-tools included. These are
plain-text CLI tools — no UI, no ANSI colour, no badges, no
window chrome — so there is no coloured surface to recolour
today. Any future UI, docs site, badge, diagram, or coloured
output here must use exactly: Vibrant Blue `#0339F8`,
Vibrant Indigo `#3C40C6` (active/selected fill, white text),
Violet `#8F00FF` (hover, white text), Turquoise `#40E0D0`
(highlight; dark text on it), Indigo depth `#4B0082`
(titlebar/depth, white text), muted/deep turquoise
`#2EB8A8` / `#0E7C72`, and the cool-grey ramp `#101014`,
`#1A1A21`, `#23232C`, `#2E2E38`, `#3D3D4A`, `#555562`,
`#737382`, `#9A9AA8`, `#BEBEC9`, `#D6D6DE`, `#E8E8EE`,
`#F4F4F8`, `#FFFFFF` (non-active = greyed outline `#737382`,
no fill). Window controls, wherever a window ever appears:
right side, Windows order — minimize = Vibrant Blue
`#0339F8` horizontal line, maximize = Violet `#8F00FF`
square outline, close = red ring O only (no X, no fill).

## Version

Current version: **0.4.2** (own stage number, ahead of the
0.3.0 Tok family bump) — semantic versioning by stage/round
(patch = small bugfixes, minor = bigger features, major =
breaking), recorded in `VERSION`; see `CHANGELOG.md` and the
family changelog in tok-lang.

## Licence

GPL-3.0-or-later (see LICENSE). Dependencies keep their own licences.
