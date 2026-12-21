# tokgrep — compact grep (grouped, capped, windowed)

`grep -rn` repeats the full path on every hit and prints whole
lines, so a common pattern floods an AI's context. tokgrep prints
each matching path once, caps matches per file and files shown,
and windows long lines around the match. Written in Tok
(`grep.tok`); directory walking copies the `extern fn`
opendir/readdir idiom from `pack.tok`/`index.tok`.

```sh
tokgrep arena .                          # recursive from .
tokgrep arena src tests                  # several roots
tokgrep -i 'Arena Reset' . --context 2   # ASCII case-insensitive
tokgrep 'a.c' . --fixed                  # literal a.c, not regex
tokgrep hit . --max-per-file 2 --max-files 10
tokgrep -- -weird-pattern .              # pattern starting with '-'
tokgrep --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py grep.tok --target x86_64 --elf -o tokgrep
```

## What it does

- **Literal substring, always.** The pattern is plain bytes;
  `--fixed`/`-F` is accepted as a no-op for grep muscle memory.
  It is **not a regex and not a glob**: `a.c` matches only
  `a.c`, never `abc`; `*` matches a literal asterisk.
  `--ignore-case`/`-i` folds ASCII case only. A match is a
  *line* containing the pattern, however many times it occurs
  on that line (grep semantics).
- Paths may be files or directories (default `.`); options may
  come before or after the pattern, as `--opt N` or `--opt=N`;
  `--` ends option parsing. Results are sorted by path.
  Overlapping roots are not deduplicated (like grep).
- Directory walk is recursive (depth ≤ 40), skipping
  `.git .hg .svn target build node_modules __pycache__ dist
  .next vendor coverage .cache`, symlinks (a symlink given
  explicitly as a root *is* followed), files over 2 MiB, and
  binary files (NUL byte in the first 8192 bytes — checked even
  for an explicit file; an explicit file inside a skipped
  directory name *is* searched). There is no extension
  allowlist and no `.gitignore` handling, unlike tokpack.
- Output is grouped and capped:

  ```
  # tokgrep searched=N files=F matches=M shown=S skipped=K raw_chars~=R out_chars~=O saved~P%
  path/to/file.rs
    L123: trimmed line, windowed to ~160 chars with … if long
    L140- context line (only with --context)
    +N more in file
  +N more files (raise --max-files)
  ```

  `searched` = text files actually searched; `files` = files
  with at least one match; `matches` = matching lines in total;
  `shown` = match lines printed (context lines don't count);
  `skipped` = skipped dirs/files (binary, oversize, symlink,
  unreadable, inaccessible root — the last also warns on
  stderr). `--max-per-file` defaults to 5, `--max-files` to 50,
  `--context` to 0 (max 50); `0` for either cap means unlimited.
  Totals always cover the whole scan, even past the caps, so
  `+N more` counts are exact. With `--context`, a `  --`
  separator marks gaps between shown groups, and match lines
  beyond the per-file cap stay suppressed even when they fall
  inside another match's context range (the cap is a hard bound
  on match lines shown). Long lines are trimmed, then windowed
  around the first match to ~160 chars with `…` on each cut
  side; tabs/control bytes become spaces. No matches prints the
  header plus `no matches`.
- `raw_chars` models what `grep -rn` would have printed for the
  same hits (`path:line:content` per match); `out_chars` is the
  body below the header (header excluded, same convention as
  tokdedup). `saved` can go negative on tiny searches, where
  grouping saves nothing and the header is pure overhead.

Example (real output):

```console
$ tokgrep arena .
# tokgrep searched=62 files=15 matches=179 shown=58 skipped=23 raw_chars~=11354 out_chars~=2851 saved~74%
./README.md
  L104: PMP code, 0.37 s. On tok-lang, `arena reset exhausted`,
  L105: budget 3000: used 2964 of 112,898 (2%), SPEC arena section and
  L106: both compilers' arena code included. Same input → byte-identical
  L172: - Caps are fixed arenas: 60k files, 262k chunks/symbols, 1M
./brief.tok
  L247: mark := arena_mark()
  ...
  +10 more in file
```

## Measured (honest)

On this repo (tok-tools, 62 text files searched), against
`grep -rnI -F` with the same skip dirs excluded. Match counts
and `raw_chars` matched grep's line count and byte count
exactly on every pattern tried, so the header model is exact
here, not an estimate:

| pattern | matches | grep -rnI -F | tokgrep (incl. header) | saved |
|---|---:|---:|---:|---:|
| `arena` | 179 | 11,354 B | 2,957 B | 74% |
| `fn ` | 901 | 48,939 B | 6,823 B | 86% |
| `tokdedup` | 54 | 6,164 B | 3,572 B | 42% |

The saving is the caps plus path-once grouping: it grows with
hit density and shrinks to nothing (or slightly negative) for a
handful of hits. `--context` and raised caps trade it back for
completeness, deliberately.

## Limits

- **No regex, no glob, no word-boundary or invert modes.** If
  you need `foo|bar`, run tokgrep twice or use real grep.
  Case folding is ASCII-only; the ~160-char window is
  byte-counted (window edges avoid splitting a UTF-8 sequence,
  but a line of multibyte text shows fewer than 160 glyphs).
- **Lossy by design.** Capped matches and windowed line middles
  are not in the output; the `+N more` counts and line numbers
  tell you where to look with a raised cap or a file read.
- Fixed caps (same family as the other tools): 60,000 candidate
  files, 4 MiB of paths, 2 MiB per file, 300,000 lines scanned
  per file, 100,000 buffered output records / 8 MiB of display
  text. Hitting a record/text/line cap adds a
  `… output limit reached` footer rather than truncating
  silently; totals in the header still cover everything scanned
  up to that point (lines past 300k in one file are not scanned
  at all). Substring search is naive, so a pathological
  pattern/long-line pair is O(line × pattern).
- Unreadable/inaccessible paths warn on stderr and count as
  `skipped`; they do not change the exit code.

Exit codes: 0 matches found, 1 no matches, 2 usage error
(missing/empty pattern, unknown option, bad number,
`--context` over 50).
