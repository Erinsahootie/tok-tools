# toklint — tiny line linter

`toklint FILE...` prints one finding per line per rule as
`FILE:LINE:RULE detail`, so an AI can act on the list without
reading the files:

```sh
$ toklint messy.tok
messy.tok:2:trailing-ws
messy.tok:2:duplicate-fn a (first defined line 1)
messy.tok:3:todo
messy.tok:4:missing-final-newline
```

Rules:

| Rule | Fires when |
|---|---|
| `long-line` | line over 100 bytes, newline excluded (detail shows the length) |
| `trailing-ws` | space or tab at end of line |
| `tab` | tab anywhere in the line |
| `todo` / `fixme` | `TODO` / `FIXME` as a whole word (`TODOS`, `xTODO` do not count) |
| `duplicate-fn` | a `fn NAME` / `def NAME` already defined earlier in the same file |
| `missing-final-newline` | file does not end with a newline (reported at the last line) |

Duplicate detection is heuristic: a trimmed line starting with
optional `pub`/`export`/`async`/`unsafe`/`static` modifiers
then `fn NAME`, or `def NAME`. `extern fn` declarations do not
count, so an extern plus its definition is not a duplicate;
same-name methods in different scopes will false-positive.
Findings are per file — the same function name in two files is
fine. Exit 0 when clean, 1 if there is any finding or a file
cannot be read (an empty file reads as an error), 2 on usage
error. `--selftest` runs built-in checks.

Written in Tok (`lint.tok`).
