# tokindex — codebase indexer

Definitions, references, callers, and blast radius without
grepping and guessing.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokindex <dir> stats
./tokindex <dir> def arena_reset
./tokindex <dir> refs arena_reset
./tokindex <dir> callers walk_root
./tokindex <dir> blast step --depth 2
./tokindex --selftest
```

Exit 0 found/ok, 1 no such symbol or unreadable root, 2 usage.
The index is built fresh per invocation (fast: risky's 76k lines
in ~0.35 s) — there is no persisted index file to go stale.

## How it works

Two passes. Pass 1 extracts definitions heuristically per line:
`fn`/`pub fn`/`async fn`/`extern fn`, `struct`, `enum`, `trait`,
`type`, `impl`, `const` (Tok/Rust), `def`/`class` (Python),
`function`/`func`/`class` (JS/Go), and C definitions at column 0
with a brace. Keyword and following-character checks keep prose
(`defaults to…`, `compares them (…`) out. Pass 2 tokenises
identifiers (skipping `//` comments and string literals),
hash-lookups each against definitions, and records references
with the enclosing function as caller. Same-file definitions win;
otherwise a reference attaches to up to 8 same-name definitions.

`blast` is BFS over callers, depth-limited (default 3, max 10),
each caller printed once with its depth.

## Proof

Risky crates: 64 files, 76,108 lines, 3,454 symbols, 70,740
references; `blast step` depth 1 gives `run` and the chain
tests. Tok-lang: 367 symbols, 5,942 references. RustyIDE:
41 files, 1,696 symbols, 29,316 references.

## Limits — read this

Textual heuristics, not compiler front-ends. Expect:
false positives from macros, generated code, and definitions
inside comments/strings that look real; false negatives for
multi-line signatures, C definitions without a brace on the
line, methods defined via macros, and names built dynamically.
References are name-based: same-name symbols in different
modules can cross-attach (capped at 8). Enclosing-caller
tracking is nearest-preceding-definition, so nested functions
and closures attribute to the outer definition. Treat results
as a map, verify before surgery.
