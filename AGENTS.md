# AGENTS.md — tok-tools, for coding AIs

AI tools written in Tok: tokpack (context packer), tokindex
(codebase indexer), tokdigest (log digester), plus an MCP server
exposing them and the Tok compiler to other AIs. MIT.

## Use these instead of burning context

- Understanding/fixing something in a repo: `tokpack` first —
  `./tokpack <dir> --budget 4000 --query "keywords from task"`.
  Do not read whole files when a pack answers it.
- Before changing a symbol: `./tokindex <dir> blast <name>` for
  callers/blast radius; `def`/`refs`/`callers`/`stats` as needed.
  Heuristic parsing: verify before surgery.
- Long logs: `./tokdigest <log>` — never drop a distinct error.
- If you have MCP, connect `mcp/tok_mcp_server.py` (config in
  mcp/README.md) and call the same tools natively, plus
  `tok_reference` before writing Tok, `tok_compile`/`tok_run`
  to verify Tok code. `tok_run` executes arbitrary code — only
  run source you trust.

## Build / test

Needs sibling `../tok-lang` (override `TOK_LANG=`), Python 3, clang.

```sh
./build.sh                 # tokc.py compiles pack/index/digest .tok
./build.sh --selfhost      # self-hosted Tok compiler compiles them
python3 tests/run_tests.py       # tool integration checks
python3 mcp/tests/test_mcp.py    # MCP protocol + tool checks
./tokpack --selftest && ./tokindex --selftest && ./tokdigest --selftest
```

## Changing the tools

Sources are `pack.tok`, `index.tok`, `digest.tok`. Tok has no
imports, so the shared core (directory walking via `extern fn`
libc, string helpers, sorting) is duplicated in pack/index —
keep copies in sync. Read `../tok-lang/book/Tok-for-AI.md`
before writing Tok; implemented subset only. The MCP server is
Python stdlib only (`mcp/tok_mcp_server.py`) — keep it that way:
zero-install is the point. New MCP tools need a description
written for an AI reader (when to use it, token rationale), a
schema, and a test in mcp/tests/test_mcp.py.
