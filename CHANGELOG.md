# Changelog — tok-tools

Family versioning: semver by stage/round (patch = small
bugfixes, minor = bigger features, major = breaking),
recorded in `VERSION`. tok-tools carries its own stage
number (0.4.1, ahead of the 0.3.0 family bump of
2026-12-21) and is never downgraded to match. Full family
changelog: tok-lang `CHANGELOG.md`.

## 0.4.2 — 2026-12-23

- Licence changed to GPL-3.0-or-later (Erin: keeping stuff open over maximum adoption). See LICENSE.

## 0.4.1 — 2026-12-22

- MCP descriptions distinct use-when-X-not-Y (Erin rule):
  confusable pairs name the sibling to use instead
  (tokdigest/tokdiag, tokproof/tokbench, tokbrief/tokdoc,
  tokloop/tokstate, tokindex/tokgrep, tokskel/tokslice/
  tokread/tokpack, tok_compile/tok_run, …); fixed tokdiag
  claiming text-or-path when its schema is path-only.
  tools/list 9,390 -> 9,340 chars (tokcount est ~2,962 ->
  ~2,953 tokens, resent every call), longest description
  80 -> 71 chars. Guard tests cap descriptions at 80 chars,
  require uniqueness and the sibling names.
- MCP integration tests for the six tools that had none
  (tokfmt stdout/check/bad-mode/missing-file, toklint
  findings/clean, tokdeps edges/cycle, tokbench, tokdoc
  markdown/llms, toksemdiff added/identical) plus nested
  slices through tok_run and tok_reference: 95/95 checks.
- Clubhouse savings honest-credit cap in
  `clubhouse_report.py` (raw credit capped, `capped`
  flagged, tests in `tests/test_clubhouse_report.py`);
  FOR-AI wrapper-reporting rule updated.

## 0.4.0 — 2026-12-20
- Six new tools (25 total, MCP 28), Claude-pitched, all Tok:
  tokread (re-read guard: unchanged stub ~18 tokens, changed
  hunks only; corrupt state always full read), tokskel+tokslice
  (signatures/line ranges ~80% saved, one-symbol fetch ~95%),
  tokgrep (grouped/capped literal grep, 74-86% vs grep -rn),
  tokcount (calibrated per-type token estimate + error bar;
  heuristic, no real tokenizer in sandbox to validate against),
  tokstate (budget-capped handoff checkpoint). --selftest each,
  MCP handlers/schemas/tests, tokrun auto-report whitelist.
- MCP descriptions/schemas shortened terse: tools/list JSON
  15,228 -> 9,283 chars; tokcount est ~4,478 -> ~2,941 tokens
  (-34%, resent every call).

## 0.3.0 — 2026-12-20
- Three new tools (19 total, MCP 22), Gemini-suggested, all Tok:
  tokjson (JSON array-of-objects -> columnar header+rows, const
  cols hoisted, --expand lossless; 100 rows 77% saved), tokpin
  (volatile timestamp/id lines after static prompt prefix for
  prompt-cache hits; --check exit 1 on broken prefix; stable
  prefix 0 -> 8,262 chars in demo), tokdedup (exact duplicate
  transcript blocks -> hash tombstones; 74% on repeated-dump
  demo). --selftest each, MCP handlers/schemas/tests.
- Identity: Bright & Cool vibrant palette adopted (README +
  AGENTS); audit found no old Pluto palette, UI, colour, or
  window controls in these plain-text CLI tools to replace.

- Six new tools (16 total, MCP 19): tokfmt, toklint, tokdeps,
  tokbench, tokdoc, toksemdiff — all Tok, --selftest each,
  MCP handlers/schemas/tests, dogfooded (see README proof).

- tokjanitor summarised special dirs (default; `--full` / MCP
  `full: true` = legacy full-detail walk): topmost
  `.git`/`target`/`node_modules`/cache dirs are summed by a lean
  pass that still `lstat`s every file, so totals, counts,
  `special` and top dirs stay exact (identical to `--full` and
  to `du -sb --apparent-size` on the test tree), while skipping
  per-dir listing, extension/top-file bookkeeping and per-entry
  path alloc/copy inside them (one reusable path buffer;
  subdirs via dirent `d_type`, `DT_UNKNOWN`/non-dirs still
  `lstat`'d). Top files/extensions therefore exclude special
  internals by default; the report notes it (`summarised_special_dirs`/
  `summarised_files`/`full` in JSON). Progress/`--quiet`
  unchanged. Synthetic tmpfs tree (62,002 files, 60,001 in
  `target/`, 325 dirs): 212 ms -> 178 ms median (1.19x);
  `--full` 211 ms; totals identical (30,755,555 B).

- tokdigest clustering (default; `--no-cluster` / MCP
  `cluster: false` = legacy digest): lines grouped by
  normalised signature — paths -> `<path>.ext`, addresses and
  long hex/UUID runs -> `#`, standalone digit runs (timestamps,
  IPs, line:col) -> `#`, digits in codes kept (`E0308` !=
  `E0599`) — one exemplar per pattern in first-appearance
  order, `[xN total, lines F-L]`; every distinct error pattern
  shown, unique error lines never hidden, header counts exact
  repeats clustered. Legacy mode keeps every distinct exact
  error with context + head/tail (those flags are legacy-only).
  Synthetic cargo-style log (2,000 warnings in 4 kinds across
  97 files + 20 repeated errors + 3 unique, 16,067 lines):
  previous digest 14,088 lines / 446,714 B / ~154,529 tok ->
  clustered 41 lines / 2,433 B / ~763 tok (99.5% smaller).

- tokpack delta packs (`--delta`, MCP `delta`): pack only files
  changed since the last `--delta` pack for the same
  root/query/budget/max-file-bytes. Separate `.delta` baseline
  in the cache dir (per candidate: stage-1 metadata + content
  hash + token estimate; all candidates tracked, not just packed
  ones). First run = full pack + baseline; repeat = header +
  changed/new sections + `removed:`/`renamed:` lists (rename =
  new path with a vanished path's hash, no section);
  unchanged repeat = tiny no-changes pack; changed files with
  no selected slice are named, not dropped. Query/options
  change = fresh baseline (returning resumes the old one);
  corrupt baseline = full-pack fallback. Delta mode neither
  reads nor writes the saved-pack cache: `--no-cache` changes
  nothing for `--delta` (baseline still recorded in
  `--cache-dir`/`~/.cache/tokpack`), `--strict-cache` always
  hashes instead of trusting metadata. Synthetic 120-file /
  93,962-token tree, budget 8000: full 35,235 B/~7,334 tok ->
  1-edit delta 4,350 B/~905, 2-edit 8,306 B/~1,714, no-change
  226 B/~53.

- tokpack cache fast path: a per-options state file records
  each candidate's size + mtime/ctime (ns) + inode + device;
  an unchanged repeat serves the pack from the walk alone
  without reading candidate contents (synthetic 20k-file /
  96.8 MB tree: hit 23.1 s -> 0.087 s). Any metadata change
  falls back to the content hash (touch-only still hits and
  refreshes state; same-size and mtime-restored edits miss,
  ctime catches the latter). Residual same-size/same-inode
  edit inside timestamp granularity documented in tokpack.md;
  `--strict-cache` (MCP `strict_cache`) always content-hashes.

- tokjanitor progress: long scans print
  `tokjanitor: scanning... N files, M dirs` to stderr every
  20,000 files (stdout report/JSON unchanged), `--quiet`
  suppresses it, MCP passes `--quiet`. From Erin's first
  on-box run over the whole Workspace, which sat silent.

- tokloop, ninth tool: attempt ledger / loop breaker. Failures
  recorded by error signature (command + normalised error text,
  digit runs/line numbers collapsed); STOP receipt + exit 3 at 3
  same-signature attempts (attempts, streak, first/last, tried
  notes), `check`/`status`/`reset`, `--json`, state in `./.tokloop`.
  MCP tool #12 (tokweb #13). Stopping rule credited to the r/AI_Agents
  token-cost thread (u/cliff-simpkins, u/Worth_Influence_7324,
  u/jul-ai) in tokloop.md. MCP tool descriptions trimmed in the
  same batch (measured in tokloop.md / commit notes).

- tokweb, tenth tool: webpage HTML -> clean markdown (strips
  script/style/nav/header/footer, keeps headings/links/lists/
  code; token before/after header; synthetic article 94% saved).
  MCP tool #13. Credit r/AI_Agents u/cactus12333 (tokweb.md).
- tokproof budget guard: `--budget-tokens N` / `--max-seconds N`
  spend ceiling in the receipt, exit 4 when tripped (post-hoc,
  does not kill the command). Idea: u/jul-ai iteration/spend caps.
- FOR-AI.md: context/state discipline, log hygiene, model
  routing + prompt caching, spend caps (credits inline).
- tokpack saved-pack cache (on by default, `--no-cache` /
  `--cache-dir`): keyed by query+options+content hash of
  candidate files; repeat on an unchanged tree returns the
  cached pack with a cache-hit header, any relevant edit
  invalidates. MCP `tokpack` gains `cache`/`cache_dir`.
- tokjanitor, eighth tool: read-only disk/cache survey (totals,
  biggest dirs/files, .git/target/node_modules/cache sizes, top
  extensions; human + `--json`), MCP tool #11.
- FOR-AI.md: copy-paste token-saver hard rules for other AIs'
  AGENTS.md.

## 0.2.0 — 2026-12-15

- tokpatch, tokproof, tokbrief (anchored patches, proof
  receipts, repo briefs) and tokdiag (log -> structured JSON):
  seven tools, all written in Tok, each with `--version`.
- MCP server exposes 10 tools and reports the family version
  from `VERSION`.

## 0.1.0 — 2026-12-15

First packaged release, as part of the unified `tok` package.
See tok-lang `CHANGELOG.md` for the family entry.
