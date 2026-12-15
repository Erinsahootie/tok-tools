# Changelog — tok-tools

Family versioning: semver by stage/round (patch = fixes,
minor = feature stage, major = breaking), one version across
the whole Tok family, recorded in `VERSION`. Full family
changelog: tok-lang `CHANGELOG.md`.

## Unreleased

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
