# tokread — re-read guard (full → stub → changed hunks)

Agents re-read the same file turn after turn and pay full price
every time, even when nothing changed. tokread remembers the
exact bytes it last showed for a path: the first read prints
the file, an unchanged re-read prints a ~20-token stub, and a
changed re-read prints only the changed hunks. Written in Tok
(`read.tok`).

```sh
tokread src/main.rs                  # first: full file + header
tokread src/main.rs                  # unchanged: one-line stub
tokread src/main.rs                  # after an edit: hunks only
tokread src/main.rs --force          # full file regardless
tokread src/main.rs --no-header      # omit the '# tok-read' header
tokread src/main.rs --state DIR      # state dir (default .tokread-state)
tokread --selftest | --version | --help
```

Build (not yet wired into `build.sh`):

```sh
python3 ../tok-lang/tokc.py read.tok --target x86_64 --elf -o tokread
```

## What it prints

First read (and `--force`), header then the file verbatim:

```
# tok-read read #1 src/main.rs fnv1a=8f7dbe61 chars=2022 lines=40 tokens~=720
<file content>
```

Unchanged re-read — the whole output is the stub, no content:

```
# tok-read unchanged since read #1 src/main.rs fnv1a=8f7dbe61 chars=2022
```

Changed re-read — header, then unified-style hunks with 3
context lines; elided unchanged runs are marked, never silent:

```
# tok-read changed since read #3 (now read #4) src/main.rs fnv1a=6b1c05cd chars=2022 lines=40 tokens~=720 +1 -1 lines
... (16 unchanged lines elided) ...
@@ -17,7 +17,7 @@
 line 17 ...
-line 20 handler_20 ... ret x + 20
+line 20 handler_20 ... ret x + 99
 line 21 ...
... (17 unchanged lines elided) ...
```

Details:

- Read numbers count every tokread of that path (first = #1).
  "unchanged/changed since read #N" names the last read whose
  content you were shown; the stub itself is the next read.
- `fnv1a=` is the FNV-1a 32-bit hash of the current content,
  `chars=` its byte length. `tokens~=` is the lexical estimate
  used by tokdedup/tokpack (alphanumeric runs count 1, each
  punctuation byte counts 1, whitespace free), not a real
  tokenizer.
- `--no-header` omits the header line for full and changed
  output (hunks keep their `@@` markers). The unchanged stub
  is still printed — it is the payload, and printing nothing
  would be indistinguishable from an empty file.
- If the hunk output would be larger than the file itself
  (wholesale rewrite), tokread prints the full new content
  instead and says so in the header.
- A change to only the trailing newline is reported as such
  (`+0 -0 lines`, all lines identical), and a last line with
  no newline gets the usual `\ No newline at end of file`
  marker in hunks.
- Empty files work: first read is a header with `chars=0`,
  then the stub; empty ↔ non-empty diffs normally.
- Binary files (any NUL byte in the current or previous
  content) are never stubbed or diffed: full pass-through
  every read, header says `binary pass-through`. With
  `--no-header` the output is the raw bytes, exactly like
  `cat`. The read is still recorded.
- Missing/unreadable file or a directory: nothing on stdout,
  `tokread: cannot read PATH` on stderr, exit 1. Usage errors
  exit 2. Stdin is not supported (state is keyed by path);
  `--` allows a filename starting with `-`.

## State

`--state DIR` defaults to `.tokread-state` in the current
directory — deliberately not `$HOME`. A stub asserts "*you*
have already seen this content", so state is scoped to the
project/session directory, like tokloop's `./.tokloop`. Two
agents (or two sessions) that must not share that assertion
should use different `--state` dirs; sharing one on purpose
is how a second agent inherits the first one's reads.

The directory holds one file per path, named by the FNV-1a-64
of the normalised path (`<16 hex>.state`), containing the
read count, the path, and the exact bytes last shown:

```
tokread-state-v1 reads=3 fnv1a=8f7dbe61 chars=2022 pathlen=12
sub/code.txt
<previous content verbatim>
```

Safety invariant: a stub or diff is emitted only after the
stored record parses, its path matches, and its content
matches its recorded length and hash. Missing, corrupt,
truncated or hash-colliding state, or an unwritable state
directory (warning on stderr), all fall back to a full read —
never to a false "unchanged". State is written via temp file
+ rename, so a crash cannot leave a torn record that parses.
Delete the state directory (or one `.state` file) to reset.

Path keys are normalised lexically: `./a/b`, `a//b` and
`a/./b` are the same entry. `..` components, symlinks, and
relative-vs-absolute spellings are *not* resolved — they get
separate entries and an extra full read, the safe direction.

**Privacy:** state files contain a full copy of every file
read. Don't commit `.tokread-state/` (add it to `.gitignore`),
and don't point `--state` anywhere shared if the files are
sensitive. Files are created with the default mode (0644
subject to umask), same as `writefile` elsewhere in tok-tools.

## Diff

Line-based. Common prefix/suffix lines are trimmed, then the
changed middle is diffed with an LCS dynamic program (exact,
minimal). If the middle is too large for the DP table
(> 4M line pairs — e.g. small edits scattered across a big
file), a resync-window heuristic takes over and the header
says `diff=coarse`: any context/delete/add sequence covering
both sides in order is a valid transform, so coarse output
may be non-minimal but is never wrong about what the new
content is. Hunks merge when their context would overlap;
elided runs are counted in `... (N unchanged lines elided) ...`
markers.

## Measured (honest)

Real file: `dedup.tok`, 11,307 chars / 360 lines.

| read | output | tokens~ |
| --- | ---: | ---: |
| first | 11,384 bytes | 3,632 |
| unchanged | 70 bytes (stub) | 18 |
| one line changed | 455 bytes | 138 |

So an unchanged re-read costs ~0.5% of the file, and a
one-line edit ~4%. A 200,000-line file with one changed line
diffs in ~0.14 s (prefix/suffix trim makes the DP middle
tiny). The first read costs slightly *more* than `cat` (the
header line); the saving starts at the second read, and only
pays if the same agent actually re-reads through tokread —
mixing in plain reads of the same file defeats the guard,
since tokread cannot know you saw the content elsewhere
(though `--force` re-syncs its record with what you see).

## Limits

- **One previous version.** State keeps only the last content
  shown; there is no history to diff against an older read.
- **No locking.** Concurrent tokreads of the same path race
  on the state file (last rename wins). The next read still
  diffs/stubs against a real stored version, but the read
  count may regress. Give parallel agents separate `--state`
  dirs — which the stub semantics want anyway.
- **Whole file in memory**, a few copies over (current +
  previous + output). No explicit size cap; paths must be
  under ~1000 bytes (the Tok `writefile` limit).
- **Line diff only.** A minified one-line file that changes
  produces a one-line hunk as large as the file (then the
  larger-than-file fallback prints it whole). Word/char diff
  is out of scope.
- Header paths with control characters (including newlines)
  are shown with `?` substituted; the state key stays exact.
- The 32-bit `fnv1a=` in headers is an identifier, not a
  proof; equality decisions always compare exact bytes.

Exit codes: 0 ok, 1 cannot read file, 2 usage error.
`--selftest` exercises hashing, path normalisation, the stub
format, state encode/decode (including corrupt/truncated/
wrong-path records) and the diff (identical, insert, delete,
empty↔non-empty, merged/split/coarse hunks, no-newline
markers) entirely in memory.
