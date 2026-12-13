#!/usr/bin/env python3
"""Integration tests for tokpack / tokindex / tokdigest.

Builds all three with tokc.py into a temp dir, creates synthetic
fixtures, and asserts behaviour. Exit 0 iff all checks pass.
"""
import os, subprocess, sys, tempfile, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOK = pathlib.Path(os.environ.get("TOK_LANG", ROOT.parent / "tok-lang"))
fails = []
checks = 0

def check(name, cond, detail=""):
    global checks
    checks += 1
    if cond:
        print(f"PASS {name}")
    else:
        print(f"FAIL {name} {detail}")
        fails.append(name)

def run(cmd, inp=None):
    return subprocess.run(cmd, capture_output=True, text=True, input=inp)

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    bins = {}
    for t, out in [("pack", "tokpack"), ("index", "tokindex"), ("digest", "tokdigest")]:
        r = run([sys.executable, str(TOK / "tokc.py"), str(ROOT / f"{t}.tok"),
                 "--target", "x86_64", "--elf", "-o", str(td / f"{out}.elf")])
        check(f"build-{out}", r.returncode == 0, r.stderr[-300:])
        bins[out] = str(td / f"{out}.elf")
        r = run([bins[out], "--selftest"])
        check(f"selftest-{out}", r.returncode == 0 and "all passed" in r.stdout)

    # --- synthetic repo ---
    repo = td / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "target").mkdir()
    (repo / ".git").mkdir()
    (repo / "src" / "arena.rs").write_text(
        "// arena management\n"
        "pub fn arena_reset(mark: usize) {\n"
        "    // rewind the arena bump pointer; exhaustion traps\n"
        "    reset_to(mark);\n"
        "}\n"
        "pub fn arena_alloc(n: usize) -> usize { n }\n"
        + "".join(f"fn filler_{i}() {{ let x = {i}; }}\n" for i in range(200)))
    (repo / "src" / "main.rs").write_text(
        "fn main() { arena_reset(0); helper(); }\n"
        "fn helper() { arena_reset(1); }\n")
    (repo / "README.md").write_text("# Demo\nArena reset documentation lives here.\n")
    (repo / "target" / "junk.rs").write_text("pub fn arena_reset() {}\n")
    (repo / ".git" / "config").write_text("arena reset secret\n")
    (repo / "ignored.rs").write_text("pub fn arena_reset() {}\n")
    (repo / ".gitignore").write_text("ignored.rs\n")

    # tokpack
    r1 = run([bins["tokpack"], str(repo), "--budget", "600",
              "--query", "arena reset exhausted"])
    r2 = run([bins["tokpack"], str(repo), "--budget", "600",
              "--query", "arena reset exhausted"])
    check("pack-exit", r1.returncode == 0, r1.stderr)
    check("pack-deterministic", r1.stdout == r2.stdout)
    used = int([l for l in r1.stdout.splitlines() if l.startswith("budget:")][0]
               .split("used:")[1].strip())
    check("pack-budget", used <= 600, f"used={used}")
    check("pack-relevant", "pub fn arena_reset" in r1.stdout)
    check("pack-provenance", "arena.rs:" in r1.stdout)
    check("pack-skips-target-git-ignored",
          "target/junk" not in r1.stdout and ".git/config" not in r1.stdout
          and "ignored.rs" not in r1.stdout)
    r = run([bins["tokpack"]])
    check("pack-usage-exit2", r.returncode == 2)
    r = run([bins["tokpack"], str(td / "nope"), "--query", "x"])
    check("pack-missing-exit1", r.returncode == 1)

    # tokindex
    r = run([bins["tokindex"], str(repo), "def", "arena_reset"])
    check("index-def", r.returncode == 0 and "arena.rs:2" in r.stdout
          and "target" not in r.stdout, r.stdout + r.stderr)
    r = run([bins["tokindex"], str(repo), "callers", "arena_reset"])
    check("index-callers", "fn main" in r.stdout and "fn helper" in r.stdout, r.stdout)
    r = run([bins["tokindex"], str(repo), "refs", "arena_reset"])
    check("index-refs", r.stdout.count("main.rs") >= 2, r.stdout)
    r = run([bins["tokindex"], str(repo), "blast", "arena_reset", "--depth", "2"])
    check("index-blast", "depth 1" in r.stdout and "fn main" in r.stdout, r.stdout)
    r = run([bins["tokindex"], str(repo), "stats"])
    check("index-stats", "symbols:" in r.stdout and "references:" in r.stdout)
    r = run([bins["tokindex"], str(repo), "def", "no_such_symbol_xyz"])
    check("index-notfound-exit1", r.returncode == 1)

    # tokdigest: 20k lines, planted distinct errors
    log = td / "big.log"
    planted = []
    with log.open("w") as f:
        for i in range(20000):
            if i % 2000 == 1000:
                e = f"2026-12-13 07:00:{i%60:02d} ERROR planted failure #{i//2000} addr 0x{i:08x}"
                planted.append(e)
                f.write(e + "\n")
            else:
                f.write(f"2026-12-13 07:{i//60%60:02d}:{i%60:02d} INFO heartbeat {i} addr 0x{i*7%16**8:08x}\n")
    r = run([bins["tokdigest"], str(log)])
    check("digest-exit", r.returncode == 0, r.stderr)
    check("digest-all-planted-errors",
          all(f"planted failure #{k}" in r.stdout for k in range(len(planted))))
    out_lines = len(r.stdout.splitlines())
    check("digest-compression", out_lines < 500, f"out={out_lines}")
    check("digest-header", "lines in: 20000" in r.stdout)
    r2 = run([bins["tokdigest"]], inp=log.read_text())
    check("digest-stdin", r2.returncode == 0 and "lines in: 20000" in r2.stdout)
    r = run([bins["tokdigest"], str(td / "nope.log")])
    check("digest-missing-exit1", r.returncode == 1)

print(f"\n{checks - len(fails)}/{checks} checks passed")
sys.exit(1 if fails else 0)
