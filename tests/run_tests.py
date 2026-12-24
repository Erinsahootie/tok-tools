#!/usr/bin/env python3
"""Integration tests for the twenty-five Tok AI tools.

Builds all twenty-five with tokc.py into a temp dir, creates synthetic
fixtures, and asserts behaviour. Exit 0 iff all checks pass.
"""
import os, subprocess, sys, tempfile, time, pathlib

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
         ("loop", "tokloop"), ("web", "tokweb"),
         ("fmt", "tokfmt"), ("lint", "toklint"), ("deps", "tokdeps"),
         ("bench", "tokbench"), ("doc", "tokdoc"), ("semdiff", "toksemdiff"),
         ("json", "tokjson"), ("pin", "tokpin"), ("dedup", "tokdedup"),
         ("read", "tokread"), ("skel", "tokskel"), ("slice", "tokslice"),
         ("grep", "tokgrep"), ("count", "tokcount"), ("state", "tokstate")]:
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

    # tokdigest: 20k lines, planted repeated errors (one
    # signature: digits/addr normalised) + unique errors
    log = td / "big.log"
    planted = []
    uniques = {500: "ERROR unique alpha meltdown",
               5500: "panic: unique beta frobnicate",
               15500: "ERROR unique gamma disk fire"}
    with log.open("w") as f:
        for i in range(20000):
            if i in uniques:
                f.write(uniques[i] + "\n")
            elif i % 2000 == 1000:
                e = f"2026-12-13 07:00:{i%60:02d} ERROR planted failure #{i//2000} addr 0x{i:08x}"
                planted.append(e)
                f.write(e + "\n")
            else:
                f.write(f"2026-12-13 07:{i//60%60:02d}:{i%60:02d} INFO heartbeat {i} addr 0x{i*7%16**8:08x}\n")
    r = run([bins["tokdigest"], str(log)])
    check("digest-exit", r.returncode == 0, r.stderr)
    body = r.stdout.split("---\n", 1)[1]
    check("digest-planted-clustered",
          "planted failure #0" in body
          and "[x10 total, lines 1001-19001]" in body
          and "planted failure #9" not in body, body)
    check("digest-unique-errors-kept",
          all(u in body for u in uniques.values()), body)
    out_lines = len(r.stdout.splitlines())
    check("digest-compression", out_lines < 500, f"out={out_lines}")
    check("digest-header", "lines in: 20000" in r.stdout)
    r2 = run([bins["tokdigest"]], inp=log.read_text())
    check("digest-stdin", r2.returncode == 0 and "lines in: 20000" in r2.stdout)
    r = run([bins["tokdigest"], str(td / "nope.log")])
    check("digest-missing-exit1", r.returncode == 1)

    # tokdigest clustering: paths/addresses/digits normalised,
    # error codes kept distinct, one exemplar per pattern in
    # first-appearance order, unique errors never hidden
    clog = td / "cluster.log"
    clog.write_text(
        "error[E0308]: mismatched types at /home/a/proj/src/foo.rs:10:5 addr 0x1111\n"
        "warning: unused import: `std::fmt` at src/a.rs:1:1\n"
        "error[E0599]: no method named `frobnicate` at src/a.rs:3:3\n"
        "error[E0308]: mismatched types at /other/path/bar.rs:99:12 addr 0x2222\n"
        "warning: unused import: `std::fmt` at src/b.rs:2:2\n"
        "panic: unique boom in worker-3\n"
        "warning: unused import: `std::fmt` at crates/z/src/c.rs:7:7\n"
        "INFO heartbeat 123 addr 0xaaaa\n"
        "INFO heartbeat 456 addr 0xbbbb\n"
        "error: disk on fire\n")
    r = run([bins["tokdigest"], str(clog)])
    body = r.stdout.split("---\n", 1)[1] if "---\n" in r.stdout else ""
    check("digest-cluster-counts-exact",
          "[x2 total, lines 1-4]" in body
          and "[x3 total, lines 2-7]" in body
          and "[x2 total, lines 8-9]" in body
          and "distinct patterns: 6 (3 repeated, 4 repeat lines clustered)"
              in r.stdout
          and "5 distinct patterns, all shown; 8 distinct exact, "
              "3 clustered repeats" in r.stdout, r.stdout)
    check("digest-cluster-one-exemplar",
          body.count("unused import") == 1
          and body.count("mismatched types") == 1
          and "bar.rs" not in body and "src/b.rs" not in body, body)
    check("digest-cluster-uniques-preserved",
          "error[E0599]: no method named `frobnicate`" in body
          and "panic: unique boom" in body
          and "error: disk on fire" in body, body)
    order = [body.index(t) for t in
             ("error[E0308]", "warning: unused import", "error[E0599]",
              "panic: unique boom", "INFO heartbeat", "error: disk on fire")]
    check("digest-cluster-first-appearance-order",
          order == sorted(order), body)
    r = run([bins["tokdigest"], "--no-cluster", str(clog)])
    check("digest-no-cluster-exact-errors",
          r.returncode == 0 and "bar.rs:99:12" in r.stdout
          and r.stdout.count("unused import") >= 3
          and "8 distinct, all kept" in r.stdout
          and "clustered:" not in r.stdout, r.stdout)
    r = run([bins["tokdigest"], "--cluster", str(clog)])
    check("digest-cluster-flag", "[x3 total, lines 2-7]" in r.stdout,
          r.stdout)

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

    # --- tokpack cache metadata fast path ---
    # state file (size+mtime/ctime ns+ino+dev per candidate)
    # serves repeats without hashing contents; any metadata
    # change falls back to the content hash.
    frepo = td / "fastrepo"
    (frepo / "src").mkdir(parents=True)
    fmain = frepo / "src" / "main.rs"
    fmain.write_text("pub fn arena_reset() { /* AAAA */ }\n"
                     + "// filler arena reset\n" * 20)
    fcache = td / "fastcache"
    fargs = [bins["tokpack"], str(frepo), "--budget", "600",
             "--query", "arena reset", "--cache-dir", str(fcache)]
    f1 = run(fargs)
    check("pack-fast-miss-first", "cache hit" not in f1.stdout
          and "AAAA" in f1.stdout, f1.stdout[:200])
    check("pack-fast-state-stored",
          len(list(fcache.glob("*.state"))) == 1
          and list(fcache.glob("*.state"))[0].read_text()
          .startswith("tokpack-state-v1 key="))
    f2 = run(fargs)
    check("pack-fast-hit", f2.stdout.startswith("# tokpack cache hit key=")
          and f2.stdout.split("\n", 1)[1] == f1.stdout, f2.stdout[:200])
    # touch only: metadata changes, content does not -> still a
    # hit (content-hash fallback), state refreshed for next run
    st = fmain.stat()
    os.utime(fmain, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    f3 = run(fargs)
    check("pack-fast-touch-still-hit",
          f3.stdout.startswith("# tokpack cache hit key=")
          and f3.stdout.split("\n", 1)[1] == f1.stdout, f3.stdout[:200])
    f3b = run(fargs)
    check("pack-fast-hit-after-touch",
          f3b.stdout.startswith("# tokpack cache hit key="), f3b.stdout[:200])
    # same-size edit must never serve stale
    time.sleep(0.02)
    fmain.write_text(fmain.read_text().replace("AAAA", "BBBB"))
    f4 = run(fargs)
    check("pack-fast-same-size-edit-miss", "cache hit" not in f4.stdout
          and "BBBB" in f4.stdout and "AAAA" not in f4.stdout,
          f4.stdout[:200])
    f5 = run(fargs)
    check("pack-fast-hit-after-edit",
          f5.stdout.startswith("# tokpack cache hit key=")
          and "BBBB" in f5.stdout, f5.stdout[:200])
    # same-size edit with mtime restored exactly: ctime moves,
    # so the fast path must not serve stale either
    time.sleep(0.02)
    st = fmain.stat()
    fmain.write_text(fmain.read_text().replace("BBBB", "CCCC"))
    os.utime(fmain, ns=(st.st_atime_ns, st.st_mtime_ns))
    f6 = run(fargs)
    check("pack-fast-mtime-restored-edit-miss",
          "cache hit" not in f6.stdout and "CCCC" in f6.stdout,
          f6.stdout[:200])
    # --strict-cache always content-hashes, still hits unchanged
    f7 = run(fargs + ["--strict-cache"])
    check("pack-strict-cache-hit",
          f7.stdout.startswith("# tokpack cache hit key=")
          and "CCCC" in f7.stdout, f7.stdout[:200])
    # corrupt state falls back to content hash and is repaired
    state_file = list(fcache.glob("*.state"))[0]
    state_file.write_text("garbage\n")
    f8 = run(fargs)
    check("pack-fast-corrupt-state-fallback",
          f8.stdout.startswith("# tokpack cache hit key=")
          and state_file.read_text().startswith("tokpack-state-v1 key="),
          f8.stdout[:200])
    # state intact but pack deleted: regenerate, never error
    for p in fcache.glob("*.pack"):
        p.unlink()
    f9 = run(fargs)
    check("pack-fast-missing-pack-regenerates",
          "cache hit" not in f9.stdout and "CCCC" in f9.stdout,
          f9.stdout[:200])
    # --no-cache writes no state either
    ncache = td / "nocache"
    run([bins["tokpack"], str(frepo), "--budget", "600",
         "--query", "arena reset", "--no-cache",
         "--cache-dir", str(ncache)])
    check("pack-no-cache-no-state", not ncache.exists()
          or not list(ncache.glob("*.state")))

    # --- tokpack delta packs ---
    # first --delta = full pack + baseline (.delta, separate
    # from .pack/.state cache); repeats emit only changed/new
    # sections + removed/renamed lists; unchanged = tiny pack
    drepo = td / "deltarepo"
    (drepo / "src").mkdir(parents=True)
    for i in range(8):
        (drepo / "src" / f"f{i}.rs").write_text(
            f"pub fn arena_reset_{i}() {{ /* MARK{i} */ }}\n"
            + "// arena reset filler\n" * 30)
    (drepo / "src" / "plain.rs").write_text("fn plain() { let x = 1; }\n")
    dcache = td / "deltacache"
    dargs = [bins["tokpack"], str(drepo), "--budget", "2000",
             "--query", "arena reset", "--cache-dir", str(dcache),
             "--delta"]
    d1 = run(dargs)
    check("pack-delta-baseline-full", d1.returncode == 0
          and d1.stdout.startswith("# tokpack delta\n")
          and "full pack, baseline recorded" in d1.stdout
          and "MARK0" in d1.stdout and "MARK7" in d1.stdout,
          d1.stdout[:200])
    check("pack-delta-state-separate",
          len(list(dcache.glob("*.delta"))) == 1
          and not list(dcache.glob("*.pack"))
          and not list(dcache.glob("*.state"))
          and list(dcache.glob("*.delta"))[0].read_text()
          .startswith("tokpack-delta-v1\n"))
    d2 = run(dargs)
    check("pack-delta-no-changes", "delta: no changes" in d2.stdout
          and "MARK0" not in d2.stdout
          and len(d2.stdout) < len(d1.stdout) // 10, d2.stdout[:200])
    # touch only: metadata moves, hash does not -> no changes
    st = (drepo / "src" / "f1.rs").stat()
    os.utime(drepo / "src" / "f1.rs",
             ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    d3 = run(dargs)
    check("pack-delta-touch-no-changes", "delta: no changes" in d3.stdout,
          d3.stdout[:200])
    # one edit: only that file's section
    time.sleep(0.02)
    f2 = drepo / "src" / "f2.rs"
    f2.write_text(f2.read_text().replace("MARK2", "CHANGED2"))
    d4 = run(dargs)
    full = run([bins["tokpack"], str(drepo), "--budget", "2000",
                "--query", "arena reset", "--no-cache"])
    check("pack-delta-edit-only", "1 changed, 0 new, 0 removed" in d4.stdout
          and "CHANGED2" in d4.stdout and "MARK0" not in d4.stdout
          and "MARK7" not in d4.stdout
          and len(d4.stdout) < len(full.stdout) // 3, d4.stdout[:300])
    # rename + delete + new + changed-but-no-query-match
    os.rename(drepo / "src" / "f3.rs", drepo / "src" / "moved.rs")
    (drepo / "src" / "f4.rs").unlink()
    (drepo / "src" / "new.rs").write_text(
        "pub fn arena_reset_new() { /* NEWFILE */ }\n")
    (drepo / "src" / "plain.rs").write_text("fn plain() { let x = 2; }\n")
    d5 = run(dargs)
    check("pack-delta-rename-delete-new",
          "1 changed, 1 new, 1 removed, 1 renamed" in d5.stdout
          and "renamed: " in d5.stdout and "moved.rs" in d5.stdout
          and "removed: " in d5.stdout and "f4.rs" in d5.stdout
          and "NEWFILE" in d5.stdout
          and "MARK3" not in d5.stdout and "MARK4" not in d5.stdout,
          d5.stdout[:400])
    check("pack-delta-changed-no-slices-named",
          "changed but no slices shown: " in d5.stdout
          and "plain.rs" in d5.stdout, d5.stdout[:400])
    # query change = fresh baseline; returning resumes the old one
    d6 = run([bins["tokpack"], str(drepo), "--budget", "2000",
              "--query", "other thing", "--cache-dir", str(dcache),
              "--delta"])
    check("pack-delta-query-change-full",
          "full pack, baseline recorded" in d6.stdout, d6.stdout[:200])
    d7 = run([bins["tokpack"], str(drepo), "--budget", "3000",
              "--query", "arena reset", "--cache-dir", str(dcache),
              "--delta"])
    check("pack-delta-budget-change-full",
          "full pack, baseline recorded" in d7.stdout, d7.stdout[:200])
    d8 = run(dargs)
    check("pack-delta-baseline-resumes", "delta: no changes" in d8.stdout,
          d8.stdout[:200])
    # corrupt baseline = full pack fallback, then repaired
    for p in dcache.glob("*.delta"):
        p.write_text("garbage\n")
    d9 = run(dargs)
    check("pack-delta-corrupt-fallback",
          "baseline corrupt/unusable; full pack fallback" in d9.stdout
          and "MARK0" in d9.stdout, d9.stdout[:200])
    d10 = run(dargs)
    check("pack-delta-corrupt-repaired",
          "delta: no changes" in d10.stdout, d10.stdout[:200])
    # a normal (non-delta) pack does not advance the baseline
    time.sleep(0.02)
    f0 = drepo / "src" / "f0.rs"
    f0.write_text(f0.read_text().replace("MARK0", "EDITED0"))
    run([bins["tokpack"], str(drepo), "--budget", "2000",
         "--query", "arena reset", "--no-cache"])
    d11 = run(dargs)
    check("pack-delta-normal-pack-no-advance",
          "1 changed" in d11.stdout and "EDITED0" in d11.stdout,
          d11.stdout[:200])
    # --strict-cache: always hash; same-size edit, mtime restored
    time.sleep(0.02)
    f1 = drepo / "src" / "f1.rs"
    st = f1.stat()
    f1.write_text(f1.read_text().replace("MARK1", "ZZZZ1"))
    os.utime(f1, ns=(st.st_atime_ns, st.st_mtime_ns))
    d12 = run(dargs + ["--strict-cache"])
    check("pack-delta-strict-hash-edit",
          "1 changed" in d12.stdout and "ZZZZ1" in d12.stdout,
          d12.stdout[:200])
    # --no-cache + --delta: saved-pack cache bypassed, delta
    # baseline still recorded (in --cache-dir), no .pack/.state
    dcache2 = td / "deltacache2"
    dargs2 = [bins["tokpack"], str(drepo), "--budget", "2000",
              "--query", "arena reset", "--cache-dir", str(dcache2),
              "--delta", "--no-cache"]
    d13 = run(dargs2)
    d14 = run(dargs2)
    check("pack-delta-no-cache-baseline",
          "full pack, baseline recorded" in d13.stdout
          and "delta: no changes" in d14.stdout
          and len(list(dcache2.glob("*.delta"))) == 1
          and not list(dcache2.glob("*.pack"))
          and not list(dcache2.glob("*.state")), d14.stdout[:200])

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
    # default: special dirs summarised — totals exact, but top
    # files/extensions skip their internals; report says so
    check("janitor-summarised", "summarised" in r.stdout
          and "--full" in r.stdout
          and "target/debug/app" not in r.stdout
          and "src/a.rs" in r.stdout, r.stdout)
    check("janitor-extensions", ".rs=" in r.stdout
          and "(none)=" not in r.stdout, r.stdout)
    r = run([bins["tokjanitor"], str(jan), "--top", "5", "--full"])
    check("janitor-full-top-files", "target/debug/app" in r.stdout
          and "(none)=" in r.stdout and "summarised" not in r.stdout,
          r.stdout)
    r = run([bins["tokjanitor"], str(jan), "--top", "3", "--json"])
    try:
        rep = _json.loads(r.stdout)
    except Exception:
        rep = {}
    check("janitor-json", rep.get("files") == 7
          and rep.get("special", {}).get("target", {}).get("bytes") == 50000
          and rep.get("special", {}).get(".git", {}).get("bytes") == 7000
          and rep["top_files"][0]["bytes"] == 3000
          and rep.get("full") is False
          and rep.get("summarised_special_dirs") == 4
          and rep.get("summarised_files") == 4
          and rep["total_bytes"] == 3000 + 1000 + 50000 + 20000 + 7000 + 500 + 100,
          r.stdout[:400])
    r = run([bins["tokjanitor"], str(jan), "--top", "3", "--json", "--full"])
    try:
        rep_full = _json.loads(r.stdout)
    except Exception:
        rep_full = {}
    check("janitor-json-full-equal",
          rep_full.get("full") is True
          and rep_full.get("summarised_special_dirs") == 0
          and rep_full["top_files"][0]["bytes"] == 50000
          and all(rep_full[k] == rep[k] for k in
                  ("roots", "total_bytes", "files", "dirs", "symlinks",
                   "unreadable", "special", "top_dirs")),
          r.stdout[:400])
    # nested special + symlinks inside target: summarised totals
    # must equal full totals, nested target not double-counted
    jan2 = td / "janwork2"
    (jan2 / "src").mkdir(parents=True)
    (jan2 / "target" / "sub" / "target").mkdir(parents=True)
    (jan2 / "src" / "big.rs").write_bytes(b"x" * 3000)
    (jan2 / "target" / "app").write_bytes(b"z" * 50000)
    (jan2 / "target" / "sub" / "target" / "deep.bin").write_bytes(b"d" * 7000)
    try:
        os.symlink("../src/big.rs", jan2 / "target" / "link")
        os.symlink("/nope-xyz", jan2 / "target" / "dangling")
    except OSError:
        pass
    reps = []
    for extra in ([], ["--full"]):
        r = run([bins["tokjanitor"], str(jan2), "--json", "--quiet"] + extra)
        try:
            reps.append(_json.loads(r.stdout))
        except Exception:
            reps.append({})
    check("janitor-nested-special-equal",
          len(reps) == 2 and reps[0] and reps[1]
          and all(reps[0][k] == reps[1][k] for k in
                  ("total_bytes", "files", "dirs", "symlinks",
                   "unreadable", "special", "top_dirs"))
          and reps[0]["special"]["target"]["dirs"] == 1
          and reps[0]["summarised_files"] == 2
          and reps[0]["top_files"][0]["bytes"] == 3000
          and reps[1]["top_files"][0]["bytes"] == 50000,
          str(reps)[:400])
    r = run([bins["tokjanitor"], str(td / "nope")])
    check("janitor-missing-exit1", r.returncode == 1)
    r = run([bins["tokjanitor"], "--version"])
    check("janitor-version", r.stdout.strip() == "tokjanitor 0.4.2", r.stdout)
    r = run([bins["tokjanitor"], str(jan), "--budget", "200"])
    check("janitor-budget", r.returncode == 0 and len(r.stdout) < 1200,
          f"len={len(r.stdout)}")
    # progress: >20k files prints to stderr, stdout stays clean;
    # --quiet suppresses it. Files live under target/ so this
    # also proves progress fires in the summarised walk.
    big = td / "janbig"
    for d in range(21):
        sub = big / "target" / f"d{d}"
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
    check("loop-version", r.stdout.strip() == "tokloop 0.4.2", r.stdout)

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
    check("web-version", r.stdout.strip() == "tokweb 0.4.2", r.stdout)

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

    # --- new tools fmt/lint/deps/bench/doc/semdiff ---
    f1 = td / "a.tok"; f1.write_text("// hi\nfn add(a:i64) -> i64 {\nret a + 1   \n}\n")
    r = run([bins["tokfmt"], str(f1)])
    check("fmt-indent", r.returncode == 0 and "  ret a + 1\n" in r.stdout, r.stdout)
    r = run([bins["tokfmt"], "--check", str(f1)])
    check("fmt-check", r.returncode == 1, r.stdout)
    r = run([bins["toklint"], str(f1)])
    check("lint-trailing", r.returncode == 1 and "trailing-ws" in r.stdout, r.stdout)
    f2 = td / "b.tok"; f2.write_text('use "a.tok"\nfn main() !io { print(add(1)) }\n')
    r = run([bins["tokdeps"], str(f1), str(f2)])
    check("deps-edge", "a.tok" in r.stdout and "edges:" in r.stdout, r.stdout)
    r = run([bins["tokbench"], "--runs", "2", "--", "/bin/true"])
    check("bench-true", r.returncode == 0 and "median" in r.stdout, r.stdout)
    r = run([bins["tokdoc"], "--llms", str(f1)])
    check("doc-sig", "fn add" in r.stdout, r.stdout)
    r = run([bins["toksemdiff"], str(f1), str(f2)])
    check("semdiff-change", r.returncode == 1 and ("added" in r.stdout), r.stdout)

    # --- tokjson / tokpin / tokdedup ---
    import json as _j2
    rows = [{"id": i, "kind": "row", "v": i * 2, "note": None} for i in range(50)]
    r = run([bins["tokjson"]], inp=_j2.dumps(rows, indent=2))
    check("json-columnar", r.returncode == 0 and "# cols:" in r.stdout
          and 'kind="row"' in r.stdout, r.stdout[:300])
    r2 = run([bins["tokjson"], "--expand"], inp=r.stdout)
    check("json-roundtrip", r2.returncode == 0
          and _j2.loads(r2.stdout) == rows, r2.stdout[:300])
    r = run([bins["tokjson"]], inp="{bad")
    check("json-invalid", r.returncode == 1 and r.stdout == "", r.stdout[:200])
    prompt = "Current date: 2026-12-20 17:32:00\n" + "Static rule.\n" * 10
    r = run([bins["tokpin"], "--check"], inp=prompt)
    check("pin-check-exit1", r.returncode == 1, r.stdout[:300])
    r = run([bins["tokpin"]], inp=prompt)
    check("pin-reorder", r.returncode == 0 and r.stdout.startswith("Static rule")
          and "tok-pin:volatile" in r.stdout, r.stdout[:300])
    r2 = run([bins["tokpin"], "--check"], inp=r.stdout)
    check("pin-check-ok", r2.returncode == 0, r2.stdout[:300])
    blk = "repeated dump " + "x" * 200
    r = run([bins["tokdedup"]], inp=blk + "\n\nunique\n\n" + blk + "\n")
    check("dedup-tombstone", r.returncode == 0
          and "duplicate of block 1" in r.stdout and r.stdout.count(blk) == 1,
          r.stdout[:300])

    # --- tokread / tokskel / tokslice / tokgrep / tokcount / tokstate ---
    rf = td / "readme_src.tok"
    rf.write_text("fn alpha() {\n  print(1)\n}\n" + "// filler line\n" * 50)
    st = str(td / "readstate")
    r = run([bins["tokread"], "--state", st, str(rf)])
    check("read-first", r.returncode == 0 and "fn alpha" in r.stdout, r.stdout[:200])
    r = run([bins["tokread"], "--state", st, str(rf)])
    check("read-unchanged-stub", r.returncode == 0 and "unchanged" in r.stdout and len(r.stdout) < 200, r.stdout[:200])
    rf.write_text(rf.read_text().replace("print(1)", "print(2)"))
    r = run([bins["tokread"], "--state", st, str(rf)])
    check("read-changed-hunk", r.returncode == 0 and "print(2)" in r.stdout and len(r.stdout) < 800, r.stdout[:300])
    r = run([bins["tokskel"], str(rf)])
    check("skel-sig", r.returncode == 0 and "alpha" in r.stdout and "filler" not in r.stdout, r.stdout[:300])
    r = run([bins["tokslice"], str(rf) + ":alpha"])
    check("slice-exact", r.returncode == 0 and "print(2)" in r.stdout, r.stdout[:300])
    r = run([bins["tokslice"], str(rf) + ":nope_nope"])
    check("slice-missing", r.returncode == 1 and r.stdout == "", r.stdout[:200])
    r = run([bins["tokgrep"], "arena_reset", str(repo)])
    check("grep-grouped", r.returncode == 0 and "arena.rs" in r.stdout and "matches=" in r.stdout, r.stdout[:300])
    r = run([bins["tokgrep"], "zzz_no_match_zzz", str(repo)])
    check("grep-none", r.returncode == 1, r.stdout[:200])
    r = run([bins["tokcount"], "--json"], inp="fn main() { print(\"hi\") }\n")
    import json as _j3
    try: cj = _j3.loads(r.stdout)
    except Exception: cj = {}
    check("count-json", r.returncode == 0 and cj.get("est_tokens", 0) > 0 and "chars_div_4" in cj, r.stdout[:300])
    sf = str(td / ".tokstate")
    r = run([bins["tokstate"], "init", "--file", sf])
    r = run([bins["tokstate"], "add", "decision", "use tokread first", "--file", sf])
    r = run([bins["tokstate"], "next", "ship it", "--file", sf])
    r = run([bins["tokstate"], "show", "--file", sf])
    check("state-show", r.returncode == 0 and "ship it" in r.stdout and "tokread" in r.stdout, r.stdout[:300])


print(f"\n{checks - len(fails)}/{checks} checks passed")
sys.exit(1 if fails else 0)
