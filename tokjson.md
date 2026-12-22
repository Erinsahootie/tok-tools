# tokjson — schema-first JSON compactor

A JSON array of objects repeats every key on every row, and an
AI reader pays tokens for that schema again and again. `tokjson`
states the schema once, hoists columns that are identical in
every row, and writes one tab-separated row of raw JSON values
per line. `--expand` reverses it back to a JSON array of objects
(semantically identical; key order follows `# cols:`).

```sh
tokjson [FILE|-] [--expand]   # stdin if no FILE or '-'
tokjson --version | --selftest | --help
```

## Example

```sh
$ cat users.json
[
  {"src": "api", "id": 1, "name": "ann", "tag": null},
  {"src": "api", "id": 2, "name": "bob"},
  {"src": "api", "id": 3, "name": "cy", "tag": "z"}
]
$ tokjson users.json
# tokjson 0.4.1 rows=3 raw=... chars (~... tok) out=... chars (~... tok) saved=...%
# cols:	src	id	name	tag
# const:	src="api"
1	"ann"	~
2	"bob"
3	"cy"	"z"
$ tokjson users.json | tokjson --expand
[{"src":"api","id":1,"name":"ann","tag":null},{"src":"api","id":2,"name":"bob"},{"src":"api","id":3,"name":"cy","tag":"z"}]
```

## Format

- Header lines start with `#`. Line 1 reports row count and
  raw/out sizes with token estimates (chars/4, a rough rule of
  thumb, not a real tokenizer). `saved` can be negative on tiny
  inputs — the header is not free.
- `# cols:` — tab-separated column names in first-seen order
  across all rows (the full key order, const columns included).
  Names are the raw key text between the JSON quotes, so escape
  sequences in keys survive verbatim.
- `# const:` — tab-separated `k=v` for columns present with the
  identical value in every row. They are dropped from the body
  and reinserted by `--expand`. Always present in columnar
  output, empty if nothing is constant. A single-row array makes
  every column const.
- Body: one row per line, tab-separated raw JSON values in
  non-const column order. Strings keep their quotes and escapes
  (so a literal tab/pipe/quote inside a string is safe), numbers
  and booleans are verbatim, nested objects/arrays are kept as
  minified raw JSON slices. `null` is written `~`; a missing key
  is an empty field. That is unambiguous: the string `"~"` stays
  quoted, and no raw JSON value is ever empty.
- Input that is not an array of objects (a lone object, an array
  of scalars/mixed values, a scalar) is minified instead —
  whitespace outside strings stripped — with the same stats
  header (marked `minified`, no `# cols:`/`# const:`). An empty
  array `[]` is columnar with `rows=0` and expands back to `[]`.
- `--expand` needs the `# cols:` line (then `# const:`); other
  `#` lines are ignored. It validates every value it emits and
  the field count of every row.
- Invalid JSON (or invalid columnar input for `--expand`) exits
  1 with a message on stderr and nothing on stdout. Unreadable
  file exits 1, usage errors exit 2.

## Measured savings

100 repetitive rows (10 keys: two constant strings, a constant
array, id/name/email/bool/score/plan, a sometimes-null note),
generated fixture, `tokjson` 0.4.1:

```
# tokjson 0.4.1 rows=100 raw=26368 chars (~6592 tok) out=5931 chars (~1482 tok) saved=77%
# cols:	source	region	id	user_name	email	active	score	plan	note	tags
# const:	source="api-v2"	region="us-east-1"	tags=["alpha","beta"]
```

That is against pretty-printed input. Against the same data
already minified (17,867 chars) the columnar form still saves
66%, because the keys and constants are the bulk of the bytes.
50,000 similar rows: 3,020,372 → 1,120,514 chars (62% saved),
compacted in ~0.1 s, expanded in ~0.03 s, round-trip verified
semantically equal. Savings shrink as values get longer relative
to keys, and as rows get more heterogeneous (more missing keys
still cost their tab).

## Honest limits

- Buffers are fixed: 16 MiB input (stdin) and output, 4096
  columns, nesting depth 512. Over the limit exits 1 rather than
  truncating. Expanding can produce output much larger than the
  columnar input (keys repeat per row again); that is bounded by
  the same 16 MiB.
- "Identical" for `# const:` is byte-identical raw value text.
  `1` vs `1.0`, or nested values differing only in whitespace,
  are *not* hoisted (they still round-trip; just less saving).
- Keys are compared by their raw inner text: `"a"` and
  `"\u0061"` are treated as two columns. A key containing `=`
  cannot be a const column on expand (the `k=v` split is at the
  first `=`). Duplicate keys inside one object: last value wins,
  matching most JSON parsers.
- Values are never reinterpreted: no number reformatting, no
  string unescaping, no dictionary coding of repeated non-const
  values. Deeply nested or very heterogeneous JSON gains little
  beyond minification — this tool is for arrays of flat-ish
  records (API lists, log rows, table dumps).
- Token estimates are chars/4. Real tokenizers will differ,
  especially on tabs and punctuation; treat `saved=` as a guide.

Written in Tok (`json.tok`), two passes over the input (collect
columns/const stats, then emit) so row count is not limited by
table memory. Build: `python3 ../tok-lang/tokc.py json.tok
--target x86_64 --elf -o tokjson`. `--selftest` checks the
columnar round-trip (const column, null, missing key, nested
value, string with tab/pipe/escaped quote), the minify path,
empty/single-row round-trips, and invalid-input rejection.
