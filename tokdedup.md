# tokdedup — turn-history scrubber (exact duplicate blocks → tombstones)

Long agent transcripts repeat whole blocks turn after turn: the
same file dump re-read, the same tool output pasted again, the
same instructions re-injected. tokdedup keeps the first occurrence
of each block verbatim and replaces every later exact duplicate
with a one-line tombstone, so the history an AI re-reads carries
each distinct block once. Written in Tok (`dedup.tok`).

```sh
tokdedup transcript.txt                 # file
cat transcript.txt | tokdedup           # stdin (or tokdedup -)
tokdedup transcript.txt --min 200       # only dedupe blocks >= 200 chars
tokdedup transcript.txt --no-header     # omit the stats header
tokdedup --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py dedup.tok --target x86_64 --elf -o tokdedup
```

## What it does

- Splits the input into **blocks separated by blank lines**
  (empty, or spaces/tabs only). Block text is kept exact,
  including internal newlines.
- The first occurrence of a block is kept verbatim. A later block
  that **exactly equals** an earlier block (byte-for-byte) and is
  at least `--min` chars long (default 80) is replaced by:

  ```
  [tok-dedup: duplicate of block N, M chars, fnv1a=xxxxxxxx]
  ```

  `N` is the 1-based index of the first block, `M` its length in
  chars, `xxxxxxxx` its FNV-1a 32-bit hash as 8 hex digits.
  Equality is always the exact byte comparison; the hash is only
  the tombstone id (length + hash are a pre-filter, so a hash
  collision can never cause a false replacement).
- Blocks are re-joined with exactly one blank line; leading and
  trailing blank lines are dropped and the output ends with a
  newline. Kept block text itself is unchanged.
- First line is a stats header comment, then a blank line, then
  the scrubbed body (`--no-header` suppresses it):

  ```
  # tok-dedup blocks=B dupes=D raw_tokens~=X out_tokens~=Y saved~Z%
  ```

  Token counts are the lexical estimate used by tokweb/tokpack
  (alphanumeric runs count 1, each punctuation byte counts 1,
  whitespace is free), not a real tokenizer. `out_tokens` counts
  the body only, not the header line.

Example:

```console
$ printf 'short intro\n\n<86-char block>\n\n<same 86-char block>\n' | tokdedup
# tok-dedup blocks=3 dupes=1 raw_tokens~=30 out_tokens~=33 saved~-10%

short intro

alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november

[tok-dedup: duplicate of block 2, 86 chars, fnv1a=3056e91e]
```

## Measured (honest)

Synthetic transcript: a 2,081-char / 25-line source dump repeated
5 times, with a unique user/assistant/tool block around each copy
(16 blocks, 11,022 bytes):

```
# tok-dedup blocks=16 dupes=4 raw_tokens~=3136 out_tokens~=804 saved~74%
```

11,022 → 3,016 bytes including the header. The saving is bounded
by how much of the transcript is literal repetition — unique
content is never touched.

Note the example above: an 86-char prose block is only ~14 tokens,
less than the ~17-token tombstone, so `saved` can go negative at
the default `--min 80`. The char threshold does not guarantee a
token saving for wordy prose; raise `--min` (e.g. 200) if the
transcript is mostly prose. For code/log dumps, which are
token-dense, 80 is fine.

## Limits

- **Exact match only.** One changed character, different
  whitespace, reordered lines, or the same content re-wrapped at a
  different width all count as different blocks and are kept.
  There is no fuzzy/near-duplicate detection.
- **Blank-line block model.** A repeated dump that itself contains
  blank lines is split into sub-blocks, each deduped on its own
  (usually fine — you get one tombstone per repeated piece). The
  flip side: the same text with blank lines in different places
  will not match as a whole, and a transcript with no blank lines
  at all is one giant block that can never dedupe.
- **Lossy.** The scrubbed output does not contain the removed
  copies. The tombstone (block number, char count, FNV-1a hash)
  identifies which earlier block it duplicated *within this
  document*, and the first copy is still present in the output —
  but the original transcript must be retained elsewhere if exact
  reconstruction (original blank-line spacing, copy count beyond
  the tombstones) matters. A 32-bit hash is an identifier, not a
  proof: collisions are possible across different blocks, so do
  not use `fnv1a=` alone as a global content address.
- Separator normalisation: runs of blank lines collapse to one,
  so output spacing may differ from input spacing even where
  nothing was deduped.
- Input limits: stdin is capped at 16 MiB (same as tokweb);
  at most 1,000,000 blocks (exceeding it is an error, exit 1,
  not silent truncation). Duplicate search is O(blocks²) in the
  worst case, with length + hash pre-filtering before any byte
  comparison.

Exit codes: 0 ok, 1 cannot read file / too many blocks,
2 usage error.
