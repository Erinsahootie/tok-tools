# toksemdiff — what API changed between two Tok files

`toksemdiff [--json] OLD.tok NEW.tok` compares top-level
`fn`/`struct`/`enum` symbols by kind+name and normalised
signature, plus line/word/byte/token counts, so an AI sees
what changed semantically without reading a line diff:

```sh
$ toksemdiff doc.tok semdiff.tok
# toksemdiff
old: doc.tok lines=484 words=2441 bytes=15263 tokens~=4882
new: semdiff.tok lines=525 words=2566 bytes=15889 tokens~=5323
delta: lines=+41 words=+125 bytes=+626 tokens~=+441
symbols: added=10 removed=9 changed=1 unchanged=17
added:
+ fn line_count(a:[]u8) -> i64
...
removed:
- fn out_c(c:u8)
...
changed:
~ parse_text
  - fn parse_text(data:[]u8)
  + fn parse_text(side:i64, data:[]u8)
```

Signature rules match tokdoc: a `fn` signature runs to its
body brace, a `struct`/`enum` signature includes its whole
brace body (so adding a field or variant is a *changed*
symbol), and whitespace is normalised, so reformatting alone
is not a change. Body-only edits show as unchanged symbols
with moved counts — that distinction is the point. Duplicate
names pair off in order of appearance. `--json` emits one
JSON object with counts, `added`/`removed` signature arrays,
`changed` as `{name, old, new}` objects, and `unchanged`.

Same heuristic limits as tokdoc: column-0 declarations only,
braces in strings/comments inside a signature can confuse it.
Cap 4096 symbols per side, with a truncation note if hit.

Exit 0 when no symbols were added/removed/changed, 1 when
they were (like `diff`), 2 on usage error or unreadable file.
`--selftest` runs built-in checks.

Written in Tok (`semdiff.tok`). Not yet wired into
`build.sh`, the MCP server, or the test suite — compile with
`python3 ../tok-lang/tokc.py semdiff.tok --target x86_64 --elf -o toksemdiff`.
