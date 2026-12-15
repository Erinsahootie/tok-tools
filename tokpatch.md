# tokpatch — anchored patches for AI writers

An AI editing a file usually pays to re-emit the whole file.
tokpatch lets it send only the changed lines, each anchored to
exact existing text. Every hunk is verified against in-memory
content before anything is written: if the file drifted, the
anchor is missing or ambiguous, and tokpatch refuses and writes
nothing — no fuzzy matching, no partial apply, no silent
corruption. The report prices the patch against rewriting the
touched files whole.

## Use

```sh
./build.sh   # or ./build.sh --selfhost
./tokpatch --root path/to/repo change.patch
./tokpatch --check --root path/to/repo change.patch   # verify only
cat change.patch | ./tokpatch --root path/to/repo     # stdin
./tokpatch --selftest
```

`tokpatch [--check|--dry-run] [--root DIR] [patchfile|-]`.
No patchfile, or `-`, reads stdin. Paths in the patch are
relative to `--root` (default `.`). `--check` and `--dry-run`
are the same: full verification, no writes at all — no files,
no created parent directories, no temp files.

Exit 0 ok / check ok, 1 refusal (parse, anchor, path, or I/O —
see below), 2 usage error.

## Patch format

Directives are exact lines (LF-terminated; a trailing space or
CR makes a line content, not a directive). The five hunk forms:

```
@file src/a.rs
@find
exact old lines
@replace
new lines
@end
@file src/b.rs
@insert-after
anchor lines
@with
inserted lines
@end
@file src/c.rs
@insert-before
anchor
@with
inserted
@end
@file src/d.rs
@delete
anchor lines
@end
@create new/file.txt
content lines
@end
```

Rules:

- The path is the rest of the `@file `/`@create ` line (spaces
  allowed). It must be relative: absolute paths and any `..`
  component are refused (`bad-path`). `.` and empty components
  (`./a//b.rs`) are collapsed to `a/b.rs`, which is the path
  reported back.
- Content is every line up to the terminator directive
  (`@replace`/`@with`/`@end` as shown), taken byte-exact,
  blank lines included. A content line starting with `@@`
  emits a literal line starting with a single `@`, so content
  can itself contain `@end`, `@file x`, and friends:
  `@@end` in the patch is the line `@end` in the file.
  A bare directive line where it does not belong is a parse
  error, never content — escape it.
- Blank lines between hunks are allowed (and between `@file`
  and its operation directive). Blank lines inside a block are
  content.
- Anchors (`@find`/`@insert-*`/`@delete` blocks) must have at
  least one line. Replacement/`@with`/`@create` blocks may be
  empty: empty `@replace` deletes, empty `@with` inserts
  nothing, empty `@create` makes an empty file.
- Many hunks and files per patch. Hunks apply in order;
  several hunks on one file see each other's results (the
  evolving in-memory content). `@create` then `@file` hunks on
  the new file work; creating a file that exists — on disk,
  empty or not, or created earlier in the patch — refuses.
- The patch's last line may omit its newline. There are no
  comments.

## Semantics

The anchor is the exact bytes of its block, each line plus
`\n`. It must occur **exactly once** in the file's current
in-memory content, counting overlapping occurrences and
occurrences that start mid-line — matching is by bytes, not
by lines, so include enough context to be unique. Zero
occurrences refuses `anchor-missing`; more than one refuses
`anchor-ambiguous`.

One exception for a file whose last line has no trailing
newline: if the full anchor is absent, the anchor without its
trailing `\n` is tried as a suffix of the file. On that EOF
match, `@replace` writes the replacement without its trailing
`\n` too (empty replacement just removes the anchor),
`@insert-after` adds a `\n` then the inserted lines without a
final `\n`, `@insert-before` inserts its lines (each with
`\n`) ahead of the anchor, and `@delete` removes the anchor —
the file keeps its no-trailing-newline ending. If the full
anchor is present, the EOF form is not considered.

`@create` requires the file to not exist (checked with
`lstat`, so an existing empty file counts) and creates parent
directories as needed, including a missing `--root` chain.
Existing-file hunks require a regular file: directories and
symlinks refuse `io` (a symlinked ancestor directory is fine).
A hunk whose path is an ancestor or descendant of another
file claimed by the patch also refuses `io`.

Verification is all-or-nothing. The whole patch is parsed,
then every hunk simulated in memory, then temp paths checked
free — only then does apply start: create parent directories,
write each changed file to `<path>.tokpatch-tmp`, `chmod` the
temp to the original file's mode (0644 for `@create`,
regardless of umask), then `rename` each temp over its
target. A file whose final content equals its original is not
written at all. Failure before the rename phase leaves every
original untouched and temps cleaned up (directories already
created may remain); a failure mid-rename can leave earlier
files already replaced — that is the one non-atomic window,
and it is reported, not hidden. A pre-existing
`<path>.tokpatch-tmp` refuses `io` rather than being
clobbered; delete stale temps yourself. Ownership, ACLs,
xattrs, and timestamps are not preserved (the temp is a new
file owned by the invoking user); the mode bits are.

`--check` runs the same parse, simulation, ancestor, and
temp-availability checks, so a passing check means the patch
applies unless the tree changes or permissions intervene in
between.

## Refusals and report

A refusal is one line on stderr, exit 1, nothing written:

```
refuse: anchor-missing file=src/a.rs hunk=2
```

Reasons: `anchor-missing`, `anchor-ambiguous`, `file-missing`,
`file-exists` (`@create`), `bad-path`, `parse` (with
`line=N`, the patch line where the error was detected), and
`io`. Hunk numbers are 1-based in patch order. Cap violations
add `detail=cap`. Fields appear only when they apply
(`refuse: parse line=1` for an empty patch).

Success (or check) reports on stdout:

```
check ok: 1 files, 1 hunks, +1 -1 lines
  handlers.rs +1 -1
tokens: patch=33 rewrite=2000 saved=1967 (98%)
```

(Real run: one line changed in a generated 200-line file.)
First line is `ok: F files, H hunks, +A -B lines`, or
`check ok: ...` under `--check`/`--dry-run`; F counts
distinct files. Per-file lines follow in first-appearance
order. Line counts: replace is −anchor +replacement,
insert-* is +inserted, delete is −anchor, create is +content.

The token line compares sending this patch against rewriting
every touched file whole: `patch` is the estimate of the
patch input as received, `rewrite` the estimate of the whole
original files (for a created file, its final new content),
`saved = rewrite − patch`, percent `saved*100/rewrite`
truncated toward zero, shown only when `rewrite > 0`.
`saved` can be negative for tiny files — the patch overhead
is real, and the report says so. The estimator is tokpack's
lexical one (1 per identifier/number run, 1 per punctuation
byte, whitespace free), not a vendor BPE count.

## Limits

1024 hunks, 256 distinct files, 16 MiB patch input (stdin or
file), 16 MiB per target file, relative path ≤ 900 bytes and
full path < 1000 bytes. Patch, blocks, originals, and
intermediate versions all live in Tok's 64 MiB arena; work
that would pass ~60 MiB in memory refuses `io detail=cap`
instead of trapping, so many hunks churning one large file
can hit the cap before the hunk cap. Anchors are exact bytes:
no fuzz, no whitespace tolerance, no line-ending conversion
(a CRLF file needs CRLF content lines in the patch, and
directive lines must still be exact LF lines). No binary
diffing, no rename/move hunk, no permission-change hunk.
