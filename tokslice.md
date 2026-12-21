# tokslice — fetch one symbol's exact lines

Companion to tokskel: skeleton first to learn names and
ranges, then slice just the one body you need instead of
re-reading the whole file. tokslice finds a declaration by
name and prints its exact lines — signature, body, closing
brace, plus any decorator/attribute lines directly above.
Written in Tok (`slice.tok`; the heuristic scanner is
duplicated in `skel.tok`, house style — keep the copies in
sync).

```sh
tokslice src/main.rs:main           # FILE:SYMBOL
tokslice src/main.rs main           # or FILE SYMBOL
tokslice index.tok:scan_refs
cat file.py | tokslice - greet      # stdin
tokslice --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py slice.tok --target x86_64 --elf -o tokslice
```

## Output contract

- **One match:** the symbol's exact lines on stdout, nothing
  else — no header, pipeable straight into a patch or a
  diff. Verified byte-identical to `sed -n '614,655p'` for
  `tokslice index.tok:scan_refs` in testing. (CRLF input is
  normalised to LF, and a final newline is added if the file
  lacks one.)
- **Several matches** (overloads, a `struct Foo` plus its
  `impl Foo`, same-named methods in different classes): all
  of them, in file order, each under a header line and
  separated by a blank line:

  ```
  # -:1-2 greet
  def greet():
      return 1

  # -:5-6 greet
      def greet(self):
          return 2
  ```

- **Not found:** `tokslice: symbol 'X' not found in FILE` on
  stderr, **nothing on stdout**, exit 1 — safe to use in a
  pipeline that must not ingest a partial result.
- The symbol may be qualified (`Foo::bar` matches on the last
  segment, `bar`) and may carry a trailing `()`; matching is
  exact and case-sensitive otherwise. `impl Trait for Foo`
  is found under `Foo`. The `FILE:SYMBOL` form splits at the
  last single `:` (not part of `::`), so paths containing a
  colon should use the two-argument form.

## How the body is bounded

Same heuristic scanner as tokskel (see tokskel.md for the
full list): `fn`/`func`/`fun`/`def`/`function`, `struct` /
`enum` / `trait` / `class` / `interface` / `type` / `const`
and kin, C-ish definitions, JS/TS methods, arrow-function
values, Tok globals, Python `UPPER_CASE` constants.
Brace-language bodies end at the brace-depth-matched `}`
(strings, char literals and comments skipped, so a `"}"` in
the body does not end the slice early); Python `def`/`class`
bodies end at the last line indented deeper than the
declaration. Body-less declarations (`const MAX = 42;`,
prototypes, aliases) slice to their own line(s).

## Measured (honest)

```
tokslice index.tok:scan_refs
  42 lines, 1,133 chars out of a 23,815-char file (~95% saved
  vs reading the file; the tokskel line that led here was
  50 chars: "index.tok:614-655 fn scan_refs(fi:i64) !io { ... }")
```

Skeleton + slice together are the intended flow: ~5.7k chars
to map `index.tok`, then ~1.1k for the one function that
matters, instead of 23.8k for the file — and repeat visits
only pay the slice.

## Limits

- **Heuristic, not a parser** — same caveats as tokskel:
  macro-generated declarations are invisible (not found,
  exit 1, never a wrong body silently), several declarations
  on one line yield only the first, regex literals / Rust
  raw strings can throw off brace matching. If the range
  looks wrong, cross-check with the tokskel range and the
  file itself before editing.
- Name-only lookup: there is no way to ask for "the second
  `greet`" other than taking all matches and picking by the
  header ranges, and no line-range mode (that is `sed -n`).
- Limits: 500,000 lines and 200,000 symbols per file, 16 MiB
  slice output, 16 MiB stdin; exceeding one is an error
  (exit 1, nothing on stdout), not silent truncation.

Exit codes: 0 found and printed, 1 not found / cannot read
file / limit exceeded (stderr only), 2 usage error.
