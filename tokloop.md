# tokloop — attempt ledger / loop breaker

Recursive debugging loops are where agent token bills explode:
same error, same fix attempt, the raw log re-read every round.
`tokloop` is a tiny ledger that makes the loop visible and then
breaks it. Written in Tok (`loop.tok`), ninth tok-tool.

```sh
tokloop record --cmd "cargo test" --error "E0308 mismatched types src/main.rs:42" --note "changed return type"
tokloop check  --cmd "cargo test" --error "E0308 mismatched types src/main.rs:97"
tokloop status [--json]
tokloop reset --all            # or --cmd CMD / --error TEXT
```

## How it works

- **Signature** = FNV-1a hash of command + normalised error text.
  Normalisation lowercases, collapses whitespace, and replaces
  digit runs with `#`, so timestamps, counts, addresses and line
  numbers do not mint a fresh signature for the same failure.
  (`src/main.rs:42` and `src/main.rs:97` are the same loop.)
- **Record** each failed attempt, with `--note` for the hypothesis
  you tried. Identical command+error repeats count up; a
  consecutive-repeat **streak** is tracked too.
- **STOP at the limit** (default 3, `--limit N`): the receipt
  says `STOP`, lists attempts/streak/first/last seen, the command,
  the error and every `tried:` note, and the process exits **3**
  so scripts and agents halt instead of paying for round four.
  The receipt's instruction: summarise tried / learned /
  root-cause guess in under 50 lines, ask a human, or change
  hypothesis. `check` asks without recording (exit 3 = already
  at the limit, do not retry).
- **State** is one small line-based file, `./.tokloop` by default
  (per project, so loops don't leak across repos), overridable
  with `--state FILE` or `$TOKLOOP_STATE`. `--json` everywhere
  for structured receipts. `reset --cmd CMD` clears a command's
  entries when it finally passes; `reset --all` only on a
  genuinely new hypothesis.
- Caps: 512 signatures, notes truncated — the ledger itself must
  never become the context problem it exists to prevent.

Exit codes: 0 ok, 3 STOP (limit reached), 2 usage, 1 I/O error.
`--error-file FILE` records from a log file instead of `--error`
(pair with `tokdiag`/`tokdigest` output, not the raw log).

## Credit

The stopping rule comes from the r/AI_Agents thread
["Best tools to save on token cost / usage in 2026?"](https://www.reddit.com/r/AI_Agents/s/WfEQnntexh),
researched 2026-12-15 at the maintainer's request:

- **u/cliff-simpkins** — the CLAUDE.md stopping rule: after 3
  failed attempts at the same error, stop, write a <50-line
  summary (tried / learned / root-cause guess), ask the human.
  tokloop is that rule as an enforceable tool with an exit code.
- **u/Worth_Influence_7324** — loop control: cap debug attempts
  at 2–3, then force a new hypothesis; feed back only the failing
  command and the relevant trace, not the raw log.
- **u/jul-ai** — hard iteration caps and repeated-identical-
  tool-call detection; the signature+streak counting is that.

The same thread's other techniques map to existing Tok tools:
log preprocessing (tokdigest/tokdiag), compression/context packs
(tokpack), and trimming MCP tool definitions — the tok MCP
server's tool descriptions were measured and trimmed alongside
tokloop's addition (see CHANGELOG).
