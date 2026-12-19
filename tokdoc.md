# tokdoc — Tok source to tiny API docs

`tokdoc [--llms] FILE.tok [FILE.tok...]` extracts the
file-header comment, every top-level `fn`/`struct`/`enum`
signature (including `export`/`extern`/`pub` forms), and the
contiguous `//` doc block directly above each one. Bodies
never enter context:

```sh
$ tokdoc demo.tok
# tokdoc

files=1 source_tokens~=67 output_tokens~=81

## demo.tok

source tokens~=67 symbols=4

Demo module.
Does things.

- `fn inc(x:i64) -> i64`
  Adds one.

- `struct Point { x:i64, y:i64 }`

- `enum Shape { Circle(i64), Empty }`
  A shape.

- `extern fn fork() -> i32 !io`
```

On real files the saving is the point: `tokdoc proof.tok`
reports `source_tokens~=12802 output_tokens~=1622` for 83
symbols. `--llms` switches to llms.txt style, one plain line
per symbol with its doc flattened after `--`, for feeding a
whole repo's API surface to another AI:

```sh
$ tokdoc --llms bench.tok doc.tok semdiff.tok
# tokdoc files=3 source_tokens~=13729 output_tokens~=1699
# bench.tok (source tokens~=3524, symbols=25)
tokbench — run a command N times, report timing stats, in Tok. ...
extern fn fork() -> i32 !io
...
```

Rules of the heuristic parser: declarations must start at
column 0; a `fn` signature runs to its body brace (wrapped
signatures are joined, whitespace normalised); a
`struct`/`enum` signature includes its whole brace body so
fields and variants show; the first comment block in the file
is the header/intro; `// ----` divider comments are never
attached as docs; a doc block must be immediately above its
symbol (a blank line detaches it). Braces inside strings or
comments within a signature can confuse it. Token estimates
use the same estimator as tokproof (one per identifier/number
run, one per punctuation byte). Caps: 8192 symbols per file,
with a truncation note if hit.

Exit 0 on success, 1 if a file cannot be read, 2 on usage
error. `--selftest` runs built-in checks.

Written in Tok (`doc.tok`). Not yet wired into `build.sh`,
the MCP server, or the test suite — compile with
`python3 ../tok-lang/tokc.py doc.tok --target x86_64 --elf -o tokdoc`.
