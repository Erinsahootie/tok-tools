# tokdiag — errors to tiny JSON

`tokdiag FILE` reads a compiler/test log and prints only the
diagnostics as compact JSON, so an AI does not spend context on
the log around them:

```sh
$ tokdiag build.log
{"diags":[{"kind":"compile","file":"hello.tok","line":3,"msg":"unknown name \"x\""},{"kind":"trap","file":"","line":0,"msg":"index out of bounds"}],"count":2,"shown":2}
```

Recognises `tokc: FILE: line N: MSG`, `trap: MSG`, test
failures (`FAIL ...`, non-zero `... failed`, `AssertionError`),
and generic `error` lines. At most 50 diagnostics are shown;
`count` is the total. Exit 0 on success, 1 if the file cannot
be read, 2 on usage error. `--selftest` runs built-in checks.

Written in Tok (`diag.tok`); it dogfoods the new error values
(`tryreadfile` returning `![]u8`, exhaustive `match Ok/Err`).
Also exposed over MCP as the `tokdiag` tool.
