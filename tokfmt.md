# tokfmt — whitespace and brace-indent normaliser

`tokfmt FILE...` prints each file with normalised whitespace:
CRLF/CR become LF, trailing whitespace is stripped, tabs outside
strings expand to two spaces, runs of blank lines collapse to
one (none leading or trailing), the file ends with exactly one
newline, and lines are reindented by brace depth at two spaces
per level. A line starting with `}` (e.g. `} else {`) dedents
one level per leading closer; preprocessor lines (`#include`,
`#define`, …) stay at column 0.

```sh
$ tokfmt messy.tok          # formatted text to stdout
$ tokfmt --check *.tok      # lists files that would change
messy.tok                   # exit 1 if any listed, else 0
$ tokfmt --write *.tok      # rewrite in place
formatted: messy.tok        # one line per file changed
```

Braces inside strings, char literals, `//` comments, `/* */`
block comments and `# ` comments are ignored when computing
depth — roughly: raw/triple-quoted strings, regex literals and
multi-line strings are not parsed, and continuation lines get
the current brace indent rather than alignment. That makes it
safe for Tok/C/Rust/JS-style code, not for indentation-sensitive
languages like Python. Formatting is idempotent. Empty input
formats to empty output; note an empty file cannot be read
(`tryreadfile` treats it as an error), so it exits 1 like a
missing file. Exit 0 on success, 1 on `--check` differences or
an unreadable/unwritable file, 2 on usage error (including
`--check` with `--write`). `--selftest` runs built-in checks.

Written in Tok (`fmt.tok`).
