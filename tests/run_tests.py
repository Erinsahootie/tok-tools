#!/usr/bin/env python3
"""Integration tests for the ten Tok AI tools.

Builds all ten with tokc.py into a temp dir, creates synthetic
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
    for t, out in [("pack", "tokpack"), ("index", "tokindex"), ("digest", "tokdigest"),
         ("patch", "tokpatch"), ("proof", "tokproof"), ("brief", "tokbrief"),
         ("diag", "tokdiag"), ("janitor", "tokjanitor"),
         ("loop", "tokloop"), ("web", "tokweb")]:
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
    r1 = run([bins["tokpack"], str(repo), "--budget", "600", "--no-cache",
              "--query", "arena reset exhausted"])
    r2 = run([bins["tokpack"], str(repo), "--budget", "600", "--no-cache",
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

    # --- tokpatch ---
    import hashlib, json as _json
    def tree_hash(d):
        h = hashlib.sha256()
        for f in sorted(pathlib.Path(d).rglob("*")):
            if f.is_file():
                h.update(str(f.relative_to(d)).encode()); h.update(f.read_bytes())
        return h.hexdigest()
    work = td / "patchwork"; (work / "src").mkdir(parents=True)
    (work / "src" / "a.txt").write_text("one\ntwo\nthree\n")
    (work / "b.txt").write_text("alpha\nbeta\n")
    patch = ("@file src/a.txt\n@find\ntwo\n@replace\nTWO\n@end\n"
             "@file b.txt\n@insert-after\nalpha\n@with\ninserted\n@end\n"
             "@file b.txt\n@delete\nbeta\n@end\n"
             "@create new/c.txt\nfresh\n@end\n")
    before = tree_hash(work)
    r = run([bins["tokpatch"], "--check", "--root", str(work)], inp=patch)
    check("patch-check-ok", r.returncode == 0 and "check ok:" in r.stdout
          and "saved=" in r.stdout, r.stdout + r.stderr)
    check("patch-dry-run-writes-nothing", tree_hash(work) == before
          and not (work / "new").exists())
    r = run([bins["tokpatch"], "--root", str(work)], inp=patch)
    check("patch-apply-multifile", r.returncode == 0 and "ok: 3 files, 4 hunks" in r.stdout,
          r.stdout + r.stderr)
    check("patch-apply-contents",
          (work / "src/a.txt").read_text() == "one\nTWO\nthree\n"
          and (work / "b.txt").read_text() == "alpha\ninserted\n"
          and (work / "new/c.txt").read_text() == "fresh\n")
    # drift refusal leaves tree byte-identical
    before = tree_hash(work)
    drift = "@file src/a.txt\n@find\nTWO changed elsewhere\n@replace\nx\n@end\n"
    r = run([bins["tokpatch"], "--root", str(work)], inp=drift)
    check("patch-drift-refused", r.returncode == 1 and "refuse: anchor-missing" in r.stderr,
          r.stdout + r.stderr)
    check("patch-drift-untouched", tree_hash(work) == before)
    # ambiguous anchor
    (work / "dup.txt").write_text("same\nsame\n")
    before = tree_hash(work)
    amb = "@file dup.txt\n@find\nsame\n@replace\nother\n@end\n"
    r = run([bins["tokpatch"], "--root", str(work)], inp=amb)
    check("patch-ambiguous-refused", r.returncode == 1
          and "refuse: anchor-ambiguous" in r.stderr, r.stdout + r.stderr)
    check("patch-ambiguous-untouched", tree_hash(work) == before)
    # create-existing + bad path
    r = run([bins["tokpatch"], "--root", str(work)],
            inp="@create b.txt\nnope\n@end\n")
    check("patch-create-exists-refused", r.returncode == 1
          and "file-exists" in r.stderr, r.stderr)
    r = run([bins["tokpatch"], "--root", str(work)],
            inp="@file ../escape.txt\n@find\nx\n@replace\ny\n@end\n")
    check("patch-bad-path-refused", r.returncode == 1 and "bad-path" in r.stderr, r.stderr)

    # --- tokproof ---
    proof_root = td / "proofwork"; proof_root.mkdir()
    (proof_root / "code.txt").write_text("v1\n")
    r = run([bins["tokproof"], "--json", "--root", str(proof_root), "--",
             "sh", "-c", "echo '12 passed, 0 failed'"])
    ok = r.returncode == 0
    try:
        receipt = _json.loads(r.stdout)
    except Exception:
        receipt = {}
    check("proof-pass-json", ok and receipt.get("result") == "pass"
          and receipt.get("passed") == 12 and receipt.get("failed") == 0
          and str(receipt.get("tree_hash", "")).startswith("fnv1a64:"), r.stdout + r.stderr)
    hash1 = receipt.get("tree_hash")
    noisy = ("for i in $(seq 1 50); do echo noise $i; done; "
             "echo 'error: first boom' >&2; echo 'error: first boom'; "
             "echo 'panic: second thing'; echo '3 passed, 2 failed'; exit 3")
    r = run([bins["tokproof"], "--root", str(proof_root), "--", "sh", "-c", noisy])
    check("proof-fail-mirrors-exit", r.returncode == 3, f"rc={r.returncode} {r.stdout}")
    check("proof-fail-receipt", "result: FAIL" in r.stdout
          and "counts: passed=3 failed=2" in r.stdout
          and "first_error: error: first boom" in r.stdout
          and "distinct_errors=2" in r.stdout, r.stdout)
    (proof_root / "code.txt").write_text("v2 changed\n")
    r = run([bins["tokproof"], "--json", "--root", str(proof_root), "--", "true"])
    receipt2 = _json.loads(r.stdout)
    check("proof-hash-changes", receipt2.get("tree_hash") not in (None, hash1),
          f"{hash1} -> {receipt2.get('tree_hash')}")
    r = run([bins["tokproof"], "--root", str(proof_root)])
    check("proof-usage-exit2", r.returncode == 2)

    # --- tokbrief ---
    def token_est(text):
        n = i = 0
        while i < len(text):
            c = text[i]
            if c.isalnum() or c == "_":
                n += 1
                while i < len(text) and (text[i].isalnum() or text[i] == "_"):
                    i += 1
            elif c in " \t\n\r":
                i += 1
            else:
                n += 1; i += 1
        return n
    for label, target in [("tok-tools", ROOT), ("tok-lang", TOK)]:
        r1 = run([bins["tokbrief"], str(target), "--budget", "600"])
        r2 = run([bins["tokbrief"], str(target), "--budget", "600"])
        check(f"brief-{label}-exit", r1.returncode == 0, r1.stderr)
        check(f"brief-{label}-budget", token_est(r1.stdout) <= 600,
              f"est={token_est(r1.stdout)}")
        check(f"brief-{label}-deterministic", r1.stdout == r2.stdout)
        check(f"brief-{label}-content", r1.stdout.startswith("# ")
              and "Build / test" in r1.stdout, r1.stdout[:300])
    brief_fix = td / "briefwork"; brief_fix.mkdir()
    (brief_fix / "README.md").write_text("# Demo\nA demo repo.\n")
    (brief_fix / "main.py").write_text("def main():\n    pass\n")
    r = run([bins["tokbrief"], str(brief_fix)])
    check("brief-stdout-writes-nothing", r.returncode == 0
          and not (brief_fix / "llms.txt").exists(), r.stdout + r.stderr)
    (brief_fix / "llms.txt").write_text("mine, keep\n")
    r = run([bins["tokbrief"], str(brief_fix), "--write"])
    check("brief-existing-protected", r.returncode == 1
          and (brief_fix / "llms.txt").read_text() == "mine, keep\n",
          r.stdout + r.stderr)
    r = run([bins["tokbrief"], str(brief_fix), "--write", "--force"])
    check("brief-force-writes", r.returncode == 0
          and (brief_fix / "llms.txt").read_text().startswith("# "), r.stdout + r.stderr)
    r = run([bins["tokbrief"], str(brief_fix), "--format", "agents"])
    check("brief-agents-format", r.returncode == 0 and "Working here" in r.stdout,
          r.stdout[:300])

    # --- tokdiag ---
    import json as _json
    log = td / "build.log"
    log.write_text('noise\ntokc: hello.tok: line 3: unknown name "x"\n'
                   'trap: index out of bounds\n268 passed, 0 failed\n'
                   'FAIL thing\n')
    r = run([bins["tokdiag"], str(log)])
    try:
        d = _json.loads(r.stdout)
    except Exception:
        d = {}
    check("diag-json", r.returncode == 0 and d.get("count") == 3
          and d["diags"][0] == {"kind": "compile", "file": "hello.tok",
                                "line": 3, "msg": 'unknown name "x"'}
          and d["diags"][1]["kind"] == "trap", r.stdout[:300])
    r = run([bins["tokdiag"], str(td / "missing.log")])
    check("diag-missing-file", r.returncode == 1, f"rc={r.returncode}")


    # --- tokpack saved-pack cache ---
    cache_dir = td / "packcache"
    args = [bins["tokpack"], str(repo), "--budget", "600",
            "--query", "arena reset exhausted",
            "--cache-dir", str(cache_dir)]
    r1 = run(args)
    check("pack-cache-miss-first", r1.returncode == 0
          and "cache hit" not in r1.stdout, r1.stdout[:200])
    check("pack-cache-stored", cache_dir.is_dir()
          and len(list(cache_dir.glob("*.pack"))) == 1)
    r2 = run(args)
    check("pack-cache-hit", r2.returncode == 0
          and r2.stdout.startswith("# tokpack cache hit key=")
          and "saved~" in r2.stdout.splitlines()[0]
          and "tree unchanged" in r2.stdout.splitlines()[0], r2.stdout[:200])
    check("pack-cache-hit-same-pack",
          r2.stdout.split("\n", 1)[1] == r1.stdout)
    # content edit invalidates
    main_rs = repo / "src" / "main.rs"
    orig = main_rs.read_text()
    main_rs.write_text(orig + "// changed\n")
    r3 = run(args)
    check("pack-cache-invalidated-by-edit", "cache hit" not in r3.stdout
          and len(list(cache_dir.glob("*.pack"))) == 2, r3.stdout[:200])
    main_rs.write_text(orig)
    r4 = run(args)
    check("pack-cache-hit-after-restore", "cache hit" in r4.stdout.splitlines()[0])
    # option change misses
    r5 = run([bins["tokpack"], str(repo), "--budget", "700",
              "--query", "arena reset exhausted",
              "--cache-dir", str(cache_dir)])
    check("pack-cache-option-miss", "cache hit" not in r5.stdout)
    # added file invalidates
    (repo / "src" / "new.rs").write_text("pub fn arena_new() {}\n")
    r6 = run(args)
    check("pack-cache-invalidated-by-add", "cache hit" not in r6.stdout)
    (repo / "src" / "new.rs").unlink()
    # --no-cache neither reads nor writes
    before = sorted(p.name for p in cache_dir.glob("*.pack"))
    r7 = run([bins["tokpack"], str(repo), "--budget", "600",
              "--query", "arena reset exhausted", "--no-cache",
              "--cache-dir", str(cache_dir)])
    check("pack-no-cache", "cache hit" not in r7.stdout
          and sorted(p.name for p in cache_dir.glob("*.pack")) == before)

    # --- tokjanitor ---
    jan = td / "janwork"
    (jan / "src").mkdir(parents=True)
    (jan / "target" / "debug").mkdir(parents=True)
    (jan / "node_modules" / "pkg").mkdir(parents=True)
    (jan / ".git" / "objects").mkdir(parents=True)
    (jan / "__pycache__").mkdir()
    (jan / "src" / "a.rs").write_bytes(b"x" * 3000)
    (jan / "src" / "b.rs").write_bytes(b"y" * 1000)
    (jan / "target" / "debug" / "app").write_bytes(b"z" * 50000)
    (jan / "node_modules" / "pkg" / "index.js").write_bytes(b"j" * 20000)
    (jan / ".git" / "objects" / "blob").write_bytes(b"g" * 7000)
    (jan / "__pycache__" / "m.pyc").write_bytes(b"p" * 500)
    (jan / "README.md").write_bytes(b"r" * 100)
    before = tree_hash(jan)
    r = run([bins["tokjanitor"], str(jan), "--top", "5"])
    check("janitor-exit", r.returncode == 0, r.stderr)
    check("janitor-read-only", tree_hash(jan) == before)
    check("janitor-special", "target=48.8 KiB(1)" in r.stdout
          and "node_modules=19.5 KiB(1)" in r.stdout
          and ".git=6.8 KiB(1)" in r.stdout
          and "cache=500 B(1)" in r.stdout, r.stdout)
    check("janitor-top-dirs", "target" in r.stdout.split("top dirs:")[1]
          and "node_modules" in r.stdout.split("top dirs:")[1], r.stdout)
    check("janitor-top-files", "target/debug/app" in r.stdout, r.stdout)
    check("janitor-extensions", "(none)=" in r.stdout and ".rs=" in r.stdout,
          r.stdout)
    r = run([bins["tokjanitor"], str(jan), "--top", "3", "--json"])
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("janitor-json", rep.get("files") == 7
          and rep.get("special", {}).get("target", {}).get("bytes") == 50000
          and rep.get("special", {}).get(".git", {}).get("bytes") == 7000
          and rep["top_files"][0]["bytes"] == 50000
          and rep["total_bytes"] == 3000 + 1000 + 50000 + 20000 + 7000 + 500 + 100,
          r.stdout[:400])
    r = run([bins["tokjanitor"], str(td / "nope")])
    check("janitor-missing-exit1", r.returncode == 1)
    r = run([bins["tokjanitor"], "--version"])
    check("janitor-version", r.stdout.strip() == "tokjanitor 0.2.0", r.stdout)
    r = run([bins["tokjanitor"], str(jan), "--budget", "200"])
    check("janitor-budget", r.returncode == 0 and len(r.stdout) < 1200,
          f"len={len(r.stdout)}")
    # progress: >20k files prints to stderr, stdout stays clean;
    # --quiet suppresses it
    big = td / "janbig"
    for d in range(21):
        sub = big / f"d{d}"
        sub.mkdir(parents=True)
        for f in range(1000):
            (sub / f"f{f}").touch()
    r = run([bins["tokjanitor"], str(big), "--top", "1"])
    check("janitor-progress", r.returncode == 0
          and "tokjanitor: scanning..." in r.stderr
          and "scanning" not in r.stdout, r.stderr[:200])
    r = run([bins["tokjanitor"], str(big), "--top", "1", "--quiet"])
    check("janitor-quiet", r.returncode == 0 and r.stderr == "",
          r.stderr[:200])

    # --- tokloop ---
    state = td / "loop.tokloop"
    for i in (1, 2):
        r = run([bins["tokloop"], "record", "--state", str(state),
                 "--cmd", "cargo test",
                 "--error", f"E0308 mismatched types src/main.rs:{40+i}",
                 "--note", f"try {i}"])
        check(f"loop-record-{i}", r.returncode == 0
              and f"attempts: {i}/3" in r.stdout, r.stdout)
    r = run([bins["tokloop"], "record", "--state", str(state),
             "--cmd", "cargo test",
             "--error", "E0308 mismatched types src/main.rs:99",
             "--note", "try 3"])
    check("loop-stop-exit3", r.returncode == 3
          and r.stdout.startswith("STOP") and "tried: try 1" in r.stdout
          and "tried: try 3" in r.stdout, r.stdout)
    r = run([bins["tokloop"], "check", "--state", str(state),
             "--cmd", "cargo test", "--error",
             "e0308 mismatched types src/main.rs:7", "--json"])
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("loop-check-json-stop", r.returncode == 3
          and rep.get("stop") is True and rep.get("attempts") == 3
          and rep.get("notes") == ["try 1", "try 2", "try 3"], r.stdout)
    r = run([bins["tokloop"], "check", "--state", str(state),
             "--cmd", "cargo test", "--error", "different failure"])
    check("loop-check-new-ok", r.returncode == 0
          and "attempts: 0/3" in r.stdout, r.stdout)
    r = run([bins["tokloop"], "status", "--state", str(state)])
    check("loop-status", "attempts=3 STOP" in r.stdout, r.stdout)
    r = run([bins["tokloop"], "reset", "--state", str(state),
             "--cmd", "cargo test"])
    check("loop-reset-cmd", r.returncode == 0
          and "removed 1" in r.stdout, r.stdout)
    r = run([bins["tokloop"], "--version"])
    check("loop-version", r.stdout.strip() == "tokloop 0.2.0", r.stdout)

    # --- tokweb ---
    html = ("<html><head><title>T</title><style>.x{color:red}</style>"
            "<script>var secret=1;</script></head><body>"
            "<nav>menu junk</nav><main><h1>Hello &amp; welcome</h1>"
            "<p>See <a href=\"https://example.com\">the docs</a>.</p>"
            "<ul><li>one</li><li>two</li></ul>"
            "<pre>code  line</pre></main>"
            "<footer>foot junk</footer></body></html>")
    r = run([bins["tokweb"]], inp=html)
    check("web-markdown", r.returncode == 0
          and "# Hello & welcome" in r.stdout
          and "[the docs](https://example.com)" in r.stdout
          and "- one" in r.stdout and "code  line" in r.stdout,
          r.stdout)
    check("web-strips-junk", "menu junk" not in r.stdout
          and "secret" not in r.stdout and "foot junk" not in r.stdout
          and "<h1>" not in r.stdout, r.stdout)
    check("web-header", r.stdout.startswith("# tokweb:")
          and "saved " in r.stdout.splitlines()[0], r.stdout[:120])
    r = run([bins["tokweb"], "--json"], inp=html)
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("web-json", rep.get("tokens_after", 999) < rep.get("tokens_before", 0)
          and rep.get("saved_pct", 0) > 50
          and "# Hello" in rep.get("markdown", ""), r.stdout[:300])
    r = run([bins["tokweb"], "--version"])
    check("web-version", r.stdout.strip() == "tokweb 0.2.0", r.stdout)

    # --- tokproof budget guard ---
    r = run([bins["tokproof"], "--json", "--root", str(repo),
             "--budget-tokens", "3", "--", "echo",
             "hello", "world", "many", "tokens", "here"])
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("proof-budget-trip", r.returncode == 4
          and rep.get("over_budget") is True
          and rep.get("budget_tokens") == 3, r.stdout)
    r = run([bins["tokproof"], "--json", "--root", str(repo),
             "--budget-tokens", "100", "--max-seconds", "60",
             "--", "echo", "ok"])
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("proof-budget-ok", r.returncode == 0
          and rep.get("over_budget") is False, r.stdout)

print(f"\n{checks - len(fails)}/{checks} checks passed")
sys.exit(1 if fails else 0)
