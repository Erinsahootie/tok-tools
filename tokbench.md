# tokbench — run it N times, get the stats

`tokbench [--runs N] [--warmup N] [--json] [--show-output] -- command args...`
runs a command repeatedly (fork/execvp, no shell, like tokproof)
and prints one screen of timing stats, so an AI can judge
whether a change actually got faster without a page of noise:

```sh
$ tokbench --runs 5 --warmup 1 -- ./tokdoc --llms proof.tok
# tokbench
cmd: ./tokdoc --llms proof.tok
runs: 5  warmup: 1
min_ms: 1.561  median_ms: 1.653  max_ms: 3.423  mean_ms: 2.063  total_ms: 10.319
exits: 0x5
```

Timing is `CLOCK_MONOTONIC` around fork+wait per run, reported
in ms to microsecond precision. Median is the headline number
(robust to the one slow run); min is the noise floor. Child
stdout/stderr go to `/dev/null` unless `--show-output`, so a
chatty command cannot flood context. Warmup runs are executed
but discarded. `--runs` defaults to 5, max 10000; `--runs=N`
and `--warmup=N` spellings work too, and the `--` may be
omitted when the command does not start with `--`.

`exits:` tallies distinct exit codes (`0x5`, or `1x3` for a
failing command; a missing command tallies `127xN`, signals
count as 128+signal). `--json` emits the same receipt as one
JSON object (`cmd`, `runs`, `warmup`, `min_ms`, `median_ms`,
`max_ms`, `mean_ms`, `total_ms`, per-run `exits` array).

Exit code: 0 if every run exited 0, otherwise the first
non-zero run exit; 2 on usage error. `--selftest` runs
built-in checks (stats, parsing, JSON escaping).

Written in Tok (`bench.tok`). Not yet wired into `build.sh`,
the MCP server, or the test suite — compile with
`python3 ../tok-lang/tokc.py bench.tok --target x86_64 --elf -o tokbench`.
