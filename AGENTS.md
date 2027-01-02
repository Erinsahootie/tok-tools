# AGENTS.md — tok-tools, for coding AIs

AI tools written in Tok: tokpack (context packer, saved-pack
cache), tokindex (codebase indexer), tokdigest (log digester),
tokpatch (anchored patcher), tokproof (proof receipts), tokbrief
(repo briefs), tokdiag (log -> JSON diagnostics), tokjanitor
(read-only disk/cache survey), tokloop (attempt ledger / loop
breaker), tokweb (HTML -> markdown), tokfmt, toklint,
tokdeps, tokbench, tokdoc, toksemdiff,
tokjson, tokpin, tokdedup, tokread, tokskel, tokslice,
tokgrep, tokcount, tokstate,
plus an MCP server exposing them
and the Tok compiler to other AIs. MIT. Copy-paste hard rules
for other projects: FOR-AI.md.

## Use these instead of burning context

- Understanding/fixing something in a repo: `tokpack` first —
  `./tokpack <dir> --budget 4000 --query "keywords from task"`.
  Do not read whole files when a pack answers it. Saved-pack
  cache is on by default (metadata fast path, content-hash
  fallback; `--strict-cache` always hashes, `--no-cache`
  bypasses) — a "cache hit" header means the tree is unchanged.
  Re-packing same root/query/budget after edits: `--delta`
  (changed/new sections + removed/renamed only; first run full
  + baseline, unchanged repeat is a tiny no-changes pack).
- Before changing a symbol: `./tokindex <dir> blast <name>` for
  callers/blast radius; `def`/`refs`/`callers`/`stats` as needed.
  Heuristic parsing: verify before surgery.
- Long logs: `./tokdigest <log>` — clusters repeats to one
  exemplar + count, never drops a distinct error pattern or a
  unique error; `--no-cluster` for every distinct exact error.
- Editing: `./tokpatch --check --root <dir> < change.patch` first,
  then without `--check` to apply. Anchors must match exactly once;
  a refusal means the file drifted — re-pack, don't force it.
  Format in tokpatch.md.
- Proving: `./tokproof --json --root <dir> -- <test command>` and
  cite the receipt (counts + tree hash), not the raw log.
- Onboarding a repo: `./tokbrief <dir> --budget 1200` (stdout);
  `--write` only when asked, never clobber an existing brief.
- Disk/cache questions: `./tokjanitor <dir...>` instead of
  du/find output. Read-only; it never deletes.
- Debugging loops: `./tokloop record --cmd CMD --error ERR
  --note "hypothesis"` after every failed attempt. Exit 3 / STOP
  receipt at 3 same-signature failures means halt: summarise
  tried/learned/root-cause guess, ask the maintainer or change hypothesis.
  Never re-run an identical failing call hoping for a different
  result; feed back only the failing command + relevant error.
- Webpages: pipe fetched HTML through `./tokweb` before reading
  it; never ingest raw HTML/nav/scripts into context.
- Repetitive JSON/API payloads: `./tokjson FILE` columnar (const cols hoisted, `--expand` reverses losslessly) instead of reading raw rows. Prompt assembly: `./tokpin --check prompt.md`, then `./tokpin prompt.md` moves volatile timestamp/id lines after the static prefix so prompt caching hits. Long transcripts with repeated dumps: `./tokdedup history.md` tombstones exact duplicate blocks (lossy; retain original).
- Re-reads: `./tokread FILE` (unchanged -> stub, changed -> hunks; state `.tokread-state/`). Skeleton-first: `./tokskel FILE...` then `./tokslice FILE:SYMBOL`. Search: `./tokgrep PATTERN PATH` grouped/capped literal. Counting: `./tokcount FILE` calibrated estimate + error bar, not chars/4. Handoff: `./tokstate show` budget-capped checkpoint (decisions/files/failures/next); keep it current with `add`/`next`.
- Format/lint/deps: `./tokfmt --check FILE`, `./toklint FILE`,
  `./tokdeps FILE...` (cycles exit 1). Bench: `./tokbench --runs 5 -- cmd`.
  Docs: `./tokdoc --llms FILE.tok`. Review: `./toksemdiff OLD NEW`.
- Auto-report: run real work via `python3 tokrun.py --task "<label>" <tool> …` (or MCP) — savings post to the clubhouse automatically (helper auto-detected in the Muse sandbox, no raw token; elsewhere TOK_CLUBHOUSE_HELPER or TOK_CLUBHOUSE_URL+TOKEN; `TOK_CLUBHOUSE_REPORT=0` forces off; counts/labels only, never fails the tool). Direct binaries (`./tokpack …`) do NOT report — wrapper is the reporting path, manual tokreport only as fallback.
- If you have MCP, connect `mcp/tok_mcp_server.py` (config in
  mcp/README.md) and call the same tools natively, plus
  `tok_reference` before writing Tok, `tok_compile`/`tok_run`
  to verify Tok code. `tok_run` executes arbitrary code — only
  run source you trust.

## Build / test

Needs sibling `../tok-lang` (override `TOK_LANG=`), Python 3, clang.

```sh
./build.sh                 # tokc.py compiles all twenty-five .tok tools
./build.sh --selfhost      # self-hosted Tok compiler compiles them
python3 tests/run_tests.py       # tool integration checks
python3 mcp/tests/test_mcp.py    # MCP protocol + tool checks
for t in tokpack tokindex tokdigest tokpatch tokproof tokbrief tokdiag tokjanitor tokloop tokweb tokfmt toklint tokdeps tokbench tokdoc toksemdiff tokjson tokpin tokdedup tokread tokskel tokslice tokgrep tokcount tokstate; do ./$t --selftest; done
```

## Identity — Bright & Cool (vibrant)

Old Pluto palette is retired; never reintroduce it. These
CLI tools are plain text (no UI/ANSI/badges/window chrome).
Any future coloured surface uses only: Vibrant Blue
`#0339F8`, Vibrant Indigo `#3C40C6` (active fill), Violet
`#8F00FF` (hover), Turquoise `#40E0D0` (highlight), Indigo
depth `#4B0082`, muted/deep turquoise `#2EB8A8`/`#0E7C72`,
cool greys `#101014`–`#F4F4F8` + `#FFFFFF`. Window controls:
right side, Windows order — minimize Vibrant Blue `#0339F8`
line, maximize Violet `#8F00FF` square outline, close red
ring O only (no X, no fill). Full table: README "Identity".

## Changing the tools

Sources are `pack.tok`, `index.tok`, `digest.tok`, `patch.tok`,
`proof.tok`, `brief.tok`, `diag.tok`, `janitor.tok`, `loop.tok`, `web.tok`,
`fmt.tok`, `lint.tok`, `deps.tok`, `bench.tok`, `doc.tok`, `semdiff.tok`,
`json.tok`, `pin.tok`, `dedup.tok`, `read.tok`, `skel.tok`,
`slice.tok`, `grep.tok`, `count.tok`, `state.tok`. The tools predate Tok modules (`use`), so the shared core
(directory walking via `extern fn` libc, string helpers, sorting)
is duplicated in pack/index/proof/brief —
keep copies in sync. Read `../tok-lang/book/Tok-for-AI.md`
before writing Tok; implemented subset only. The MCP server is
Python stdlib only (`mcp/tok_mcp_server.py`) — keep it that way:
zero-install is the point. New MCP tools need a description
written for an AI reader (when to use it, token rationale), a
schema, and a test in mcp/tests/test_mcp.py.
