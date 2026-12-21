# tokcount — calibrated token estimator (heuristic, not a tokenizer)

Estimates how many BPE tokens a file or stream will cost, better
than the naive `chars/4` rule, by modelling the features BPE
actually splits on — per content type (code / json / prose / md).
Written in Tok (`count.tok`). Use it for budgeting context:
"roughly how big is this dump?" — not for exact billing counts.

```sh
tokcount file.rs                  # type from extension
cat notes.md | tokcount           # stdin (or tokcount -), sniffed
tokcount data.txt --type json     # force a type
tokcount file.py --json           # machine-readable, one line
tokcount --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py count.tok --target x86_64 --elf -o tokcount
```

## Output

```
$ printf 'The quick brown fox jumps over the lazy dog.\n' | tokcount
file: stdin
type: prose
chars: 45
bytes: 45
lines: 1
est_tokens: ~10 (range 8-12, +/-12%)
chars_per_token: 4.50
chars_div_4: 11.3
```

- `chars` is Unicode codepoints (UTF-8 continuation bytes don't
  count); `bytes` is raw length. They differ on non-ASCII input.
- `lines` counts `\n`, plus one for a final unterminated line;
  empty input is 0.
- `est_tokens` is the estimate; `range` is its error bar (below).
- `chars_div_4` is the naive baseline on the same input, so you
  can see where the model disagrees with it — JSON and dense code
  come out well above chars/4, long-word prose below it.
- `--json` emits the same fields as one JSON object:
  `file, type, chars, bytes, lines, est_tokens, range_low,
  range_high, range_pct, chars_per_token, chars_div_4`
  (`file` is `"stdin"` for piped input).

## The model

Costs are milli-tokens internally, summed and rounded:

- **Alphanumeric runs** split into segments at case / digit /
  underscore transitions: `getUserName` → 3, `XMLHttpRequest` →
  `XML|Http|Request`, `estimated_token_count` → 3 segments,
  `value2name` → 3, `don't` → `don|'t`. Each segment costs
  1 token up to ~6 effective chars (an underscore counts half —
  `_count` is about one token), then a subword slope per extra
  char: +0.22 prose, +0.25 md, +0.28 code/json (identifiers and
  keys split sooner than prose words). Acronyms (`JSON`, `HTTP`)
  are 1 token to 4 chars, then chunk ~3 chars/token.
- **Digits** chunk 3 per token (`123456789` → 3).
- **Punctuation** ~1 token each (0.90–1.00 by type), but common
  merged pairs/triples count once: `:: -> == != <= >= && || =>
  () [] {} ""`, `=== !== ...`, repeated markup runs (` ``` `,
  `###`, `---`), JSON structural merges (`{"`, `":`, `",`), and
  markdown `](` / `![`.
- **Whitespace** is mostly free — a single space merges with the
  next token. Indentation, tabs and newlines cost a fraction
  each (newline 0.35 prose / 0.40 md / 0.50 code+json, extra
  indent spaces 0.18 each, tabs 0.40), capped per run.
- **Non-ASCII** codepoints cost by UTF-8 length: ~1.0 (2-byte,
  e.g. `é`), ~1.2 (3-byte, e.g. CJK), ~1.8 (4-byte, e.g. emoji).
  Invalid/stray bytes cost 1 each.
- **Opaque runs** (base64/hash-like: ≥24 chars with many short
  case segments) cost ~1 token per 3.3 chars instead of
  1 per segment, which is how BPE actually chunks them.

## Type selection (`--type auto`, the default)

1. Known extension wins: `.json/.jsonl` → json,
   `.md/.markdown` → md, `.txt/.text` → prose, and a list of
   code extensions (`.rs .tok .py .js .ts .c .cpp .java .go
   .rb .sh .toml .yaml .html .css .sql …`) → code.
   Case-insensitive.
2. Otherwise (stdin, unknown extension) the content is sniffed:
   JSON if it opens with `{`/`[` and has quoted keys (`"key":`),
   markdown on code fences or headings combined with lists/links,
   code on punctuation density (≥4% code punctuation) or
   `;` + braces, else prose.
3. `--type code|json|prose|md` (or `--type=…`) overrides both.

## Calibration honesty

This is **not a real tokenizer** and has no vocabulary. The
ratios above are heuristic estimates tuned to the known shape of
BPE tokenizers, and the reported range is the error bar to
budget with: **±12% prose, ±15% md/json, ±18% code**. Small
inputs round coarsely (a 1-token estimate ranges 1–2).

Validation status, plainly: `tiktoken` was checked for in the
build sandbox and is **not installed**, so the model has not
been validated against a real tokenizer's counts. The selftest
pins known-shape strings to plausible BPE ranges (below), which
catches model regressions but is not ground truth. If a real
tokenizer becomes available, re-tune the slopes against it and
narrow (or widen) the ranges to match the observed error.

## Measured (honest)

Selftest (`--selftest`, all passed) pins, among others:
`Hello world` = 2, the fox sentence 9–12, `getUserName` = 3,
`a::b->c==d` = 7, `123456789` = 3, a JSON object above its
chars/4 baseline, CJK/emoji/accented ranges, base64 chunking,
and auto-type sniffing/extension cases.

Functional runs of the compiled binary:

| Input | Type | Chars | Est. tokens | Range | chars/4 |
|---|---|---|---|---|---|
| `The quick brown fox…` | prose | 45 | ~10 | 8–12 | 11.3 |
| `{"name": "Alice", "age": 30, "tags": ["a", "b"]}` | json | 49 | ~21 | 17–25 | 12.3 |
| one-line Rust-ish `fn main() { … }` | code | 70 | ~24 | 19–29 | 17.5 |
| `dedup.tok` (this repo) | code | 11,303 | ~4,051 | 3,321–4,781 | 2,825.8 |
| `tokdedup.md` (this repo) | md | 4,976 | ~1,289 | 1,095–1,483 | 1,244.0 |

Note how far chars/4 sits below the estimate on code/JSON —
that gap is the point of the tool — and how close it is on
markdown prose, where chars/4 was never far off.

## Limits

- Heuristic only (see Calibration honesty). Different real
  tokenizers (cl100k, o200k, SentencePiece, …) disagree with
  each other by several percent on the same text; no single
  estimate matches all of them.
- English/code-shaped assumptions: other languages, heavy
  symbol/math text, and minified code will skew the estimate;
  the range is the defence, widen your own margin for those.
- Sniffing is shallow: a prose file full of `{`/`;` reads as
  code, JSON without quoted keys reads as code/prose. Force
  `--type` when you know better.
- Input limits: stdin is capped at 16 MiB (same as tokweb/
  tokdedup); files are read whole. Binary input is counted
  byte-wise (invalid UTF-8 bytes cost 1 token each) — the
  number is meaningless for binaries, just not a crash.

Exit codes: 0 ok, 1 cannot read file, 2 usage error.
