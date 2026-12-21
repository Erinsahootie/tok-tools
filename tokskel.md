# tokskel — file skeleton (signatures only, bodies elided)

Reading a whole source file just to learn its shape burns
context. tokskel prints one line per declaration — signature
plus the exact line range of its body — so an AI can map a
file for a fraction of the chars, then fetch only the bodies
it needs with `tokslice FILE:SYMBOL`. Written in Tok
(`skel.tok`; the heuristic scanner is duplicated in
`slice.tok`, house style — keep the copies in sync).

```sh
tokskel src/main.rs                 # one file
tokskel a.rs b.py c.ts              # several files, one header
tokskel index.tok --no-header       # omit the stats header
cat file.rs | tokskel -             # stdin (path shown as "-")
tokskel --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py skel.tok --target x86_64 --elf -o tokskel
```

## Output format

First line is a stats header, then one line per symbol:

```
# tok-skel files=1 symbols=108 raw_chars=23815 out_chars=5660 saved~76%
index.tok:5-5 extern fn opendir(path:i64) -> i64 !io
index.tok:11-11 g_max_file := 2097152
index.tok:614-655 fn scan_refs(fi:i64) !io { ... }
index.tok:669-788 fn main() -> i64 !io { ... }
```

- `path:START-END` is the 1-based inclusive line range of the
  whole declaration, body included. Contiguous decorator
  (`@x`, Python) / attribute (`#[x]`, Rust) lines directly
  above are pulled into the range.
- The signature is the declaration text up to the body,
  whitespace collapsed (multi-line signatures join onto one
  line), capped at 160 chars including the elision suffix:
  ` { ... }` for a brace body, ` ...` after a Python
  `def`/`class` colon, nothing for a body-less declaration
  (`const MAX: i64 = 42;`, prototypes, type aliases).
- `out_chars` counts the whole output including the header
  line itself; `saved~` is `100 * (raw - out) / raw`, integer,
  and can go negative on tiny files where the header and
  ranges cost more than the bodies saved.
- Symbols are listed in file order, nested ones included
  (methods inside `impl`/`class`, inner `def`s). A file that
  cannot be read is reported on stderr and skipped; the
  skeleton for the rest still prints, exit 1.

## What counts as a symbol (heuristics)

Line-based heuristic parsing, no AST. Language is guessed
from the extension (`.py`, `.js`/`.ts`/…, `.go`; anything
else gets the brace-language rules, stdin included):

- Functions: `fn` / `func` (incl. Go receivers) / `fun` /
  `def` / `function`, with modifiers (`pub`, `pub(crate)`,
  `async`, `unsafe`, `extern "C"`, `export`, `default`,
  `static`, `const fn`, …). C-ish definitions and
  prototypes (`static int compute(int x) {`, `int proto(int);`,
  brace on the next line, multi-line parameter lists) and
  JS/TS/Java-style methods (`area(): number {`, constructors,
  `get`/`set`, Go interface methods) are recognised by shape;
  a bare `name(args);` is a call and never listed.
- Types: `struct` / `enum` / `trait` / `class` / `interface` /
  `union` / `record` / `protocol` / `mod` / `namespace` /
  `module` / `object` / `extension`, `type` aliases (incl.
  Go `type Foo struct {` and type-block inners), `typedef`,
  `using X = …`, `macro_rules!`. `impl Trait for Foo` is
  listed under the name `Foo`. `struct Foo bar;` (a variable)
  is not listed.
- Values: top-level or exported `const` / `var` / `let` /
  `val` / `static` (incl. C `const int MAX`, associated
  `const X: T = …` inside `impl`/`trait`), arrow/function
  values at any depth (`const make = (r) => {`,
  `handle = () => {`), Tok top-level globals (`g_x := …`),
  and Python/Go-style `UPPER_CASE = …` constants. Local
  `let`/`var`/plain `const` inside bodies are skipped.
- Bodies are elided by brace-depth matching (strings, char
  literals, `//` and `/* */` comments skipped; Rust lifetimes
  are not mistaken for char literals) or, for Python
  `def`/`class`, by indentation. Declarations inside block
  comments, Python triple-quoted strings and JS template
  literals are skipped.

## Measured (honest)

Real files in this repo, sandbox build:

```
index.tok          23,815 chars ->  5,660 out, 108 symbols, saved~76%
pack.tok           50,877 chars ->  9,288 out, 186 symbols, saved~81%
index.tok+pack.tok 74,692 chars -> 14,877 out, 294 symbols, saved~80%
tokrun.py + mcp/tok_mcp_server.py
                   50,994 chars ->  3,678 out,  55 symbols, saved~92%
```

The saving is bounded by signature density: files that are
mostly declarations (headers, interfaces, Tok globals) save
less; body-heavy files save more. Ranges are exact for the
declarations found — verify with `tokslice` before surgery,
same as tokindex.

## Limits

- **Heuristic, not a parser.** Macro-generated declarations
  are invisible; several declarations on one line yield only
  the first; enum variants, struct fields and interface
  members without `()` are elided with their parent body
  (methods inside are still listed). Regex literals, Rust raw
  strings, and braces inside exotic string forms can throw
  off body matching. A signature whose opening brace is
  preceded by an object-type generic (`fn f<T extends {…}>`)
  may end early.
- Signature text is capped at 160 chars, so a huge const
  initializer or parameter list is truncated with `...`.
  The line range is never truncated.
- Limits: 500,000 lines and 200,000 symbols per file, 16 MiB
  skeleton output, 16 MiB stdin; exceeding one is an error
  (exit 1), not silent truncation.

Exit codes: 0 ok, 1 unreadable file / limit exceeded
(skeleton for readable files still printed; nothing on
stdout if no file could be read), 2 usage error.
