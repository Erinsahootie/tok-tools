# tokdeps — dependency graph for given files

`tokdeps FILE...` parses dependency edges out of the given
files and prints the graph, one unique edge per line, then any
cycles and the counts:

```sh
$ tokdeps src/a.tok lib/b.tok c.tok
src/a.tok -> ../lib/b.tok
lib/b.tok -> ../src/a.tok
c.tok -> (none)
cycle: src/a.tok -> lib/b.tok -> src/a.tok
files: 3
edges: 2
cycles: 1
```

Recognised edge syntaxes, one heuristic pass per line:

- Tok `use "file.tok"`, Rust `use crate::foo::bar;`
- Python/JS/TS `import os, sys`, `from foo.bar import baz`,
  `import {x} from "react"`, `import "side.css"`,
  `export {z} from "./z.js"`, dynamic `import("./dyn.js")`
- Go `import "fmt"` and `import ( ... )` blocks
- C/C++ `#include <stdio.h>`, `#include "local.h"`
- JS `require("./y.js")` anywhere on a line (`obj.require(...)`
  and comment lines are skipped)

Duplicate edges from the same file collapse to one. Cycle
detection covers Tok `use "..."` edges between the given
files: targets resolve relative to the importing file (`./`
and `../` normalised textually), falling back to a unique
basename match among the given files. Other edge kinds are
listed but never form cycles, since their targets are module
names, not files. Exit 0 when acyclic, 1 if a cycle is found
or a file cannot be read (an empty file reads as an error),
2 on usage error. `--selftest` runs built-in checks.

Written in Tok (`deps.tok`).
