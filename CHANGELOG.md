# Changelog — tok-tools

Family versioning: semver by stage/round (patch = fixes,
minor = feature stage, major = breaking), one version across
the whole Tok family, recorded in `VERSION`. Full family
changelog: tok-lang `CHANGELOG.md`.

## Unreleased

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
