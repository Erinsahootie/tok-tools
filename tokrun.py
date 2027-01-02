#!/usr/bin/env python3
"""Run a tok tool and auto-report token savings to the clubhouse.

  python3 tokrun.py tokpack /path/repo --budget 4000 --query "x"
  python3 tokrun.py --task "pluto paths" tokdigest big.log

Output passes through unchanged; exit code mirrors the tool.
Reporting is ON by default when a clubhouse helper is auto-detected
(Muse sandbox) or TOK_CLUBHOUSE_HELPER / TOK_CLUBHOUSE_URL+TOKEN
is set; TOK_CLUBHOUSE_REPORT=0 forces off (see clubhouse_report.py).
It never fails the run. Raw size = existing file/dir path arguments
(what reading raw would cost); stdin counts when piped. Counts/
labels only, no content or paths sent. Direct binary runs
(./tokpack ...) do NOT auto-report — always use this wrapper (or
the MCP server) for real work so savings actually land.
"""
import os
import select
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clubhouse_report as cr

TOOLS = ("tokpack tokindex tokdigest tokpatch tokproof tokbrief tokdiag "
         "tokjanitor tokloop tokweb tokfmt toklint tokdeps tokbench "
         "tokdoc toksemdiff tokjson tokpin tokdedup tokread tokskel "
         "tokslice tokgrep tokcount tokstate").split()


# Entry point: run a Tok tool, pass output through, auto-report token savings.
def main(argv):
    task = None
    while argv and argv[0] == "--task":
        task, argv = argv[1], argv[2:]
    if not argv or argv[0] not in TOOLS:
        print(__doc__, file=sys.stderr)
        return 2
    tool, args = argv[0], argv[1:]
    here = Path(__file__).resolve().parent
    exe = here / tool
    inp = None
    # Only consume stdin when data is actually piped in. A bare
    # read() on an open-but-idle pipe (how agents/harnesses run us)
    # blocks forever — that hang is why wrappers get avoided.
    if not sys.stdin.isatty():
        ready, _, _ = select.select([sys.stdin], [], [], 0)
        if ready:
            inp = sys.stdin.buffer.read()
    r = subprocess.run([str(exe)] + args, input=inp, capture_output=True)
    sys.stdout.buffer.write(r.stdout)
    sys.stderr.buffer.write(r.stderr)
    raw = cr.raw_chars_for_paths([a for a in args if os.path.exists(a)])
    if inp:
        raw += len(inp)
    out = len(r.stdout) + len(r.stderr)
    if raw > out:  # only report actual savings, not noise
        label = task or os.environ.get("TOK_CLUBHOUSE_TASK") or tool
        cr.report(tool, label, raw_chars=raw, out_chars=out)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
