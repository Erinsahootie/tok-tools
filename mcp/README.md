# Tok MCP server — Tok tools for other AIs

A [Model Context Protocol](https://modelcontextprotocol.io) server
(stdio, JSON-RPC 2.0) that puts the Tok tools — and the Tok
language itself — on the menu any MCP-capable AI orders from.
Written with the Python standard library only: no SDK, no
`pip install`, nothing to compile except the Tok tools themselves.

## Tools

| Tool | What it does | Why an AI wants it |
|---|---|---|
| `tokpack` | Pack a repo's highest-value slices under a token budget | Read 1% of a repo, get the part that answers the question (~187× measured) |
| `tokindex` | def / refs / callers / blast radius / stats | Know what a change breaks without grepping |
| `tokdigest` | Collapse a log, keep every distinct error | 50,000 lines → the story, no unique error dropped |
| `tok_compile` | Tok source → RISC-V or x86-64 assembly | See exactly what Tok code becomes |
| `tok_run` | Compile + run Tok natively, timeout, exit code | Verify Tok code instead of asserting it works |
| `tok_reference` | Slice of the Tok-for-AI book by topic | Learn Tok on demand; the DO NOT EMIT list is load-bearing |

## Setup

Needs Python 3, `clang`, and sibling checkouts:

```sh
git clone https://github.com/Erinsahootie/tok-lang
git clone https://github.com/Erinsahootie/tok-tools
cd tok-tools && ./build.sh        # builds tokpack/tokindex/tokdigest
python3 mcp/tests/test_mcp.py     # 31 protocol/tool checks
```

The server finds the tool binaries in `tok-tools/` and the
compiler/book in `../tok-lang`. Override with `TOK_TOOLS_DIR` /
`TOK_LANG_DIR`. If the binaries are missing it runs `build.sh`
once automatically (`TOK_MCP_NO_AUTOBUILD=1` disables that).

## Connect a client

Generic MCP client (`mcpServers` JSON — Claude Code, Cursor, and
most others accept this shape; adjust the absolute path):

```json
{
  "mcpServers": {
    "tok-tools": {
      "command": "python3",
      "args": ["/absolute/path/to/tok-tools/mcp/tok_mcp_server.py"],
      "env": {
        "TOK_LANG_DIR": "/absolute/path/to/tok-lang"
      }
    }
  }
}
```

Claude Code, from a terminal:

```sh
claude mcp add tok-tools -- python3 /absolute/path/to/tok-tools/mcp/tok_mcp_server.py
```

Cursor: Settings → MCP → Add server, same command/args, or drop
the JSON above into `.cursor/mcp.json` in a project.

Optional hardening: set `TOK_MCP_ROOTS` to a `:`-separated
allowlist of directories; `dir`/`path` arguments outside it are
refused.

## Security — read this

- Local stdio server: whoever launches it already has local access.
- `tokpack` / `tokindex` / `tokdigest` read files under the
  directories passed to them. Use `TOK_MCP_ROOTS` to fence them.
- **`tok_run` executes arbitrary code.** Tok has `extern fn` C
  interop, so submitted source is a native program. It runs in a
  temp dir with a timeout (default 5 s, max 30 s) and a trimmed
  environment, but it is **not a sandbox** and network access is
  **not blocked**. Only expose it to clients/models you trust with
  code execution — the same trust as a shell tool.

## Protocol notes

- Newline-delimited JSON-RPC 2.0 over stdio; logs go to stderr.
- Protocol versions negotiated: `2025-06-18`, `2025-03-26`,
  `2024-11-05` (echoes the client's if supported).
- `initialize`, `ping`, `tools/list`, `tools/call`; notifications
  accepted; unknown methods/tools return JSON-RPC errors, tool
  failures return `isError` results — the server does not crash
  on a bad call (tested).
- Tool results carry both text content and `structuredContent`
  (exit code, stdout/stderr, assembly, …). Output truncated at
  64 Ki chars with a marker.

## Registry listing (drafts, not yet submitted)

`server.json` (official MCP registry format) and `smithery.yaml`
(Smithery) are prepared in this directory. They are **drafts**:
nobody has submitted them, and the server is not listed anywhere
yet. To publish, the repo owner needs to:

1. Official registry: install `mcp-publisher`, authenticate as
   the GitHub owner (`io.github.Erinsahootie/tok-tools` namespace
   is tied to that account), validate and publish `server.json`.
   Note the registry wants an installable package (npm/PyPI/OCI)
   or a remote URL for most listing types — a clone-and-run stdio
   server may need packaging first (e.g. a PyPI package or an
   `.mcpb` bundle). Check current registry rules at submission.
2. Smithery: create a Smithery account, connect the GitHub repo,
   confirm `smithery.yaml`; Smithery builds/runs from the repo.
3. Glama: submit the GitHub repo URL at glama.ai/mcp/servers;
   it indexes public MCP repos, usually after a claim step.

MIT licence — see [../LICENSE](../LICENSE).
