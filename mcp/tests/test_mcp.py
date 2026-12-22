#!/usr/bin/env python3
"""Drive the Tok MCP server with real JSON-RPC over stdio.

Exit 0 iff all checks pass. Uses fixtures in a temp dir plus the
real tok-lang checkout for tokpack/tokindex/tok_reference.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SERVER = HERE.parent / "tok_mcp_server.py"
TOOLS = HERE.parent.parent
LANG = pathlib.Path(os.environ.get("TOK_LANG", TOOLS.parent / "tok-lang"))

fails = []
checks = 0


def check(name, cond, detail=""):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" {detail}"))
    if not cond:
        fails.append(name)


class Client:
    def __init__(self, env_extra=None):
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        self.p = subprocess.Popen(
            [sys.executable, str(SERVER)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.next_id = 0

    def send_raw(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def request(self, method, params=None):
        self.next_id += 1
        mid = self.next_id
        self.send_raw(json.dumps({"jsonrpc": "2.0", "id": mid,
                                  "method": method, "params": params or {}}))
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f"server closed stdout; stderr: {self.p.stderr.read()}")
        return json.loads(line)

    def notify(self, method):
        self.send_raw(json.dumps({"jsonrpc": "2.0", "method": method}))

    def call(self, name, args):
        r = self.request("tools/call", {"name": name, "arguments": args})
        assert "result" in r, r
        return r["result"]

    def text(self, name, args):
        res = self.call(name, args)
        return res, res["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    repo = td / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "arena.rs").write_text(
        "// arena management\n"
        "pub fn arena_reset(mark: usize) {\n"
        "    // rewind the bump pointer; exhaustion traps\n"
        "    reset_to(mark);\n}\n"
        + "".join(f"fn filler_{i}() {{ let x = {i}; }}\n" for i in range(100)))
    (repo / "src" / "main.rs").write_text(
        "fn main() { arena_reset(0); helper(); }\n"
        "fn helper() { arena_reset(1); }\n")
    log = td / "boot.log"
    log.write_text("".join(
        f"[{i}] heartbeat ok\n" for i in range(2000))
        + "panic: widget frobnicate failed\n"
        + "".join(f"[{i}] heartbeat ok\n" for i in range(2000, 4000))
        + "error: disk on fire\n")

    c = Client()
    # protocol
    r = c.request("initialize", {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"}})
    check("initialize-version-negotiated",
          r["result"]["protocolVersion"] == "2025-03-26", str(r))
    check("initialize-server-info",
          r["result"]["serverInfo"]["name"] == "tok-tools")
    c.notify("notifications/initialized")
    r = c.request("ping")
    check("ping", r.get("result") == {})
    r = c.request("tools/list")
    names = [t["name"] for t in r["result"]["tools"]]
    check("tools-list", names == ["tokpack", "tokindex", "tokdigest",
                                  "tokpatch", "tokproof", "tokbrief",
                                  "tokdiag", "tokjanitor", "tokloop", "tokweb",
                                  "tokfmt", "toklint", "tokdeps",
                                  "tokbench", "tokdoc", "toksemdiff",
                                  "tokjson", "tokpin", "tokdedup", "tokread", "tokskel",
                                  "tokslice", "tokgrep", "tokcount", "tokstate",
                                  "tok_compile", "tok_run", "tok_reference"],
          str(names))
    check("tools-have-schemas",
          all(t["inputSchema"]["type"] == "object" and t["description"]
              for t in r["result"]["tools"]))
    # Erin rule: descriptions short + distinct use-when-X-not-Y.
    # tools/list is resent every call, so cap each at 80 chars
    # and require confusable pairs to name the sibling to use
    # instead; a rename/merge must update this map deliberately.
    descs = {t["name"]: t["description"] for t in r["result"]["tools"]}
    check("descriptions-short-unique",
          all(len(d) <= 80 for d in descs.values())
          and len(set(descs.values())) == len(descs),
          str({k: len(v) for k, v in descs.items() if len(v) > 80}))
    siblings = {"tokpack": "tokskel", "tokindex": "tokgrep",
                "tokgrep": "tokindex", "tokdigest": "tokdiag",
                "tokdiag": "tokdigest", "tokproof": "tokbench",
                "tokbench": "tokproof", "tokbrief": "tokdoc",
                "tokdoc": "tokbrief", "tokloop": "tokstate",
                "tokstate": "tokloop", "tokfmt": "toklint",
                "tokdeps": "tokindex", "tokread": "tokskel",
                "tokskel": "tokslice", "tokslice": "tokskel",
                "tokcount": "tokpack", "tok_compile": "tok_reference",
                "tok_run": "tok_compile"}
    check("descriptions-name-sibling",
          all(sib in descs[name] for name, sib in siblings.items()),
          str({k: descs[k] for k, v in siblings.items()
               if v not in descs[k]}))
    r = c.request("nope/method")
    check("unknown-method", r["error"]["code"] == -32601, str(r))
    c.send_raw("{not json")
    r = json.loads(c.p.stdout.readline())
    check("parse-error", r["error"]["code"] == -32700, str(r))

    # tokpack on fixture + real tok-lang
    res, text = c.text("tokpack", {"dir": str(repo), "budget": 600,
                                   "query": "arena reset exhausted"})
    check("tokpack-fixture", not res["isError"] and "arena_reset" in text
          and "arena.rs" in text, text[:300])
    res, text = c.text("tokpack", {"dir": str(LANG), "budget": 3000,
                                   "query": "arena reset exhausted"})
    check("tokpack-tok-lang", not res["isError"] and "arena" in text.lower(),
          text[:300])
    res, text = c.text("tokpack", {"dir": "/nonexistent-xyz"})
    check("tokpack-bad-dir-iserror", res["isError"])

    # tokindex
    res, text = c.text("tokindex", {"dir": str(repo), "command": "def",
                                    "name": "arena_reset"})
    check("tokindex-def", not res["isError"] and "arena.rs" in text, text[:300])
    res, text = c.text("tokindex", {"dir": str(repo), "command": "blast",
                                    "name": "arena_reset", "depth": 2})
    check("tokindex-blast", not res["isError"] and "helper" in text
          and "main" in text, text[:300])
    res, text = c.text("tokindex", {"dir": str(repo), "command": "stats"})
    check("tokindex-stats", not res["isError"] and "symbols" in text.lower(),
          text[:300])
    res, text = c.text("tokindex", {"dir": str(repo), "command": "def",
                                    "name": "no_such_symbol_xyz"})
    check("tokindex-not-found-iserror", res["isError"])
    res, text = c.text("tokindex", {"dir": str(repo), "command": "def",
                                    "name": "bad;name"})
    check("tokindex-bad-name", res["isError"])

    # tokdigest text + path
    res, text = c.text("tokdigest", {"path": str(log)})
    check("tokdigest-path", not res["isError"]
          and "panic: widget frobnicate failed" in text
          and "error: disk on fire" in text, text[:300])
    res, text = c.text("tokdigest", {"text": "ok\n" * 500 + "fatal: boom\n"})
    check("tokdigest-text", not res["isError"] and "fatal: boom" in text)
    res, text = c.text("tokdigest", {"text": "x", "path": str(log)})
    check("tokdigest-both-rejected", res["isError"])
    # clustering default + cluster=false legacy exact errors
    ctext = ("warning: unused import at src/a.rs:1:1\n"
             "warning: unused import at src/b.rs:2:2\n"
             "warning: unused import at crates/z/src/c.rs:7:7\n"
             "error: unique disk fire\n")
    res, text = c.text("tokdigest", {"text": ctext})
    cbody = text.split("---\n", 1)[1] if "---\n" in text else ""
    check("tokdigest-cluster-default",
          not res["isError"] and "[x3 total, lines 1-3]" in cbody
          and cbody.count("unused import") == 1
          and "error: unique disk fire" in cbody, text)
    res, text = c.text("tokdigest", {"text": ctext, "cluster": False})
    check("tokdigest-cluster-false",
          not res["isError"] and "src/b.rs:2:2" in text
          and "distinct, all kept" in text, text)
    res, text = c.text("tokdigest", {"text": ctext, "cluster": "no"})
    check("tokdigest-cluster-bad-type", res["isError"], text)

    # tokpatch: dry-run default, apply, drift refusal
    patchwork = td / "patchwork"; patchwork.mkdir()
    (patchwork / "a.txt").write_text("one\ntwo\n")
    patch = "@file a.txt\n@find\ntwo\n@replace\nTWO\n@end\n"
    res, text = c.text("tokpatch", {"patch": patch, "root": str(patchwork)})
    check("tokpatch-dry-run-default", not res["isError"]
          and "check ok:" in text
          and (patchwork / "a.txt").read_text() == "one\ntwo\n", text[:300])
    res, text = c.text("tokpatch", {"patch": patch, "root": str(patchwork),
                                    "apply": True})
    check("tokpatch-apply", not res["isError"] and "saved=" in text
          and (patchwork / "a.txt").read_text() == "one\nTWO\n", text[:300])
    res, text = c.text("tokpatch", {"patch": patch, "root": str(patchwork),
                                    "apply": True})
    check("tokpatch-drift-iserror", res["isError"]
          and "anchor-missing" in text
          and (patchwork / "a.txt").read_text() == "one\nTWO\n", text[:300])

    # tokproof: pass receipt, fail receipt mirrors exit
    res, text = c.text("tokproof", {"command": ["sh", "-c",
                                    "echo '7 passed, 0 failed'"],
                                    "root": str(repo)})
    receipt = res["structuredContent"].get("receipt", {})
    check("tokproof-pass", not res["isError"]
          and receipt.get("result") == "pass" and receipt.get("passed") == 7
          and str(receipt.get("tree_hash", "")).startswith("fnv1a64:"),
          text[:300])
    res, text = c.text("tokproof", {"command": ["sh", "-c",
                                    "echo 'error: mcp boom'; exit 4"],
                                    "root": str(repo)})
    receipt = res["structuredContent"].get("receipt", {})
    check("tokproof-fail", res["isError"]
          and res["structuredContent"]["exit_code"] == 4
          and receipt.get("first_error") == "error: mcp boom", text[:300])
    res, text = c.text("tokproof", {"command": "echo hi", "root": str(repo)})
    check("tokproof-bad-command", res["isError"])

    # tokbrief: stdout brief, budget, write protection
    res, text = c.text("tokbrief", {"dir": str(repo), "budget": 600})
    check("tokbrief-llms", not res["isError"] and text.startswith("# ")
          and "Build / test" in text and not (repo / "llms.txt").exists(),
          text[:300])
    res, text = c.text("tokbrief", {"dir": str(repo), "format": "agents"})
    check("tokbrief-agents", not res["isError"] and "Working here" in text,
          text[:300])
    (repo / "llms.txt").write_text("mine\n")
    res, text = c.text("tokbrief", {"dir": str(repo), "write": True})
    check("tokbrief-write-protected", res["isError"]
          and (repo / "llms.txt").read_text() == "mine\n", text[:300])
    res, text = c.text("tokbrief", {"dir": str(repo), "write": True,
                                    "force": True})
    check("tokbrief-write-force", not res["isError"]
          and (repo / "llms.txt").read_text().startswith("# "), text[:300])


    # tokdiag
    log = repo / "build.log"
    log.write_text("tokc: a.tok: line 2: bad thing\nnoise\n")
    res, text = c.text("tokdiag", {"log": str(log)})
    check("tokdiag-json", not res["isError"] and '"count":1' in text
          and '"line":2' in text, text[:300])

    # tokpack cache passthrough: miss then hit, cache=false bypasses
    cache_dir = repo.parent / "packcache-mcp"  # outside packed root
    res, text = c.text("tokpack", {"dir": str(repo), "budget": 600,
                                   "query": "arena reset",
                                   "cache_dir": str(cache_dir)})
    check("tokpack-cache-miss", not res["isError"]
          and "cache hit" not in text, text[:200])
    res, text = c.text("tokpack", {"dir": str(repo), "budget": 600,
                                   "query": "arena reset",
                                   "cache_dir": str(cache_dir)})
    check("tokpack-cache-hit", not res["isError"]
          and text.startswith("# tokpack cache hit"), text[:200])
    res, text = c.text("tokpack", {"dir": str(repo), "budget": 600,
                                   "query": "arena reset", "cache": False,
                                   "cache_dir": str(cache_dir)})
    check("tokpack-cache-bypass", not res["isError"]
          and "cache hit" not in text, text[:200])
    res, text = c.text("tokpack", {"dir": str(repo), "budget": 600,
                                   "query": "arena reset",
                                   "strict_cache": True,
                                   "cache_dir": str(cache_dir)})
    check("tokpack-strict-cache-hit", not res["isError"]
          and text.startswith("# tokpack cache hit"), text[:200])

    # tokpack delta passthrough: baseline, no-changes, edit-only
    delta_dir = repo.parent / "deltacache-mcp"
    dargs = {"dir": str(repo), "budget": 600, "query": "arena reset",
             "delta": True, "cache_dir": str(delta_dir)}
    res, text = c.text("tokpack", dargs)
    check("tokpack-delta-baseline", not res["isError"]
          and text.startswith("# tokpack delta")
          and "full pack, baseline recorded" in text, text[:200])
    res, text = c.text("tokpack", dargs)
    check("tokpack-delta-no-changes", not res["isError"]
          and "delta: no changes" in text, text[:200])
    main_rs = repo / "src" / "main.rs"
    main_rs.write_text(main_rs.read_text()
                       + "// arena reset delta edit\n")
    res, text = c.text("tokpack", dargs)
    check("tokpack-delta-edit-only", not res["isError"]
          and "1 changed" in text and "main.rs" in text
          and "arena.rs:" not in text, text[:300])
    # cache=false still records/uses the delta baseline
    res, text = c.text("tokpack", dict(dargs, cache=False))
    check("tokpack-delta-no-cache", not res["isError"]
          and "delta: no changes" in text, text[:200])

    # tokjanitor human + json
    res, text = c.text("tokjanitor", {"dirs": [str(repo)], "top": 3})
    check("tokjanitor-human", not res["isError"]
          and text.startswith("# tokjanitor") and "special:" in text,
          text[:300])
    res, text = c.text("tokjanitor", {"dir": str(repo), "top": 3,
                                      "json": True})
    rep = res.get("structuredContent", {}).get("report", {})
    check("tokjanitor-json", not res["isError"]
          and rep.get("files", 0) > 0 and "special" in rep
          and rep.get("full") is False
          and "summarised_special_dirs" in rep, text[:300])
    res, text = c.text("tokjanitor", {"dir": str(repo), "top": 3,
                                      "json": True, "full": True})
    rep = res.get("structuredContent", {}).get("report", {})
    check("tokjanitor-full", not res["isError"]
          and rep.get("full") is True
          and rep.get("summarised_special_dirs") == 0, text[:300])
    res, text = c.text("tokjanitor", {"dir": str(repo), "full": "yes"})
    check("tokjanitor-full-type-iserror", res["isError"])
    res, text = c.text("tokjanitor", {"dirs": ["/nonexistent-xyz"]})
    check("tokjanitor-bad-dir-iserror", res["isError"])

    # tokloop record -> STOP at limit -> reset
    for i in (1, 2, 3):
        res, text = c.text("tokloop", {
            "action": "record", "root": str(repo),
            "command": "cargo test",
            "error": f"E0308 mismatched types src/main.rs:{40+i}",
            "note": f"try {i}"})
        rep = res.get("structuredContent", {}).get("receipt", {})
        if i < 3:
            check(f"tokloop-record-{i}", not res["isError"]
                  and rep.get("attempts") == i
                  and rep.get("stop") is False, text[:300])
        else:
            check("tokloop-stop", res["isError"]
                  and rep.get("attempts") == 3
                  and rep.get("stop") is True
                  and rep.get("notes") == ["try 1", "try 2", "try 3"],
                  text[:300])
    res, text = c.text("tokloop", {"action": "status",
                                   "root": str(repo)})
    rep = res.get("structuredContent", {}).get("receipt", {})
    check("tokloop-status", not res["isError"]
          and rep.get("count") == 1, text[:300])
    res, text = c.text("tokloop", {"action": "reset", "all": True,
                                   "root": str(repo)})
    rep = res.get("structuredContent", {}).get("receipt", {})
    check("tokloop-reset", not res["isError"]
          and rep.get("removed") == 1, text[:300])

    # tokweb html -> markdown
    res, text = c.text("tokweb", {"html":
        "<html><head><script>secret()</script></head><body>"
        "<nav>junk</nav><h1>Hi &amp; bye</h1>"
        "<p>See <a href=\"/x\">link</a></p></body></html>"})
    rep = res.get("structuredContent", {}).get("report", {})
    check("tokweb-markdown", not res["isError"]
          and "# Hi & bye" in text and "[link](/x)" in text
          and "secret" not in text and "junk" not in text, text[:300])
    check("tokweb-report", rep.get("saved_pct", 0) > 0
          and rep.get("tokens_after", 999) < rep.get("tokens_before", 0),
          str(rep))

    # tokjson / tokpin / tokdedup
    rows = [{"id": i, "kind": "row", "v": i * 2, "note": None} for i in range(20)]
    res, text = c.text("tokjson", {"json": json.dumps(rows)})
    check("tokjson-columnar", not res["isError"] and "# cols:" in text
          and 'kind="row"' in text, text[:300])
    res, text2 = c.text("tokjson", {"json": text, "expand": True})
    check("tokjson-roundtrip", not res["isError"]
          and json.loads(text2) == rows, text2[:300])
    prompt = "Current date: 2026-12-20 17:32:00\nSession id: abcdef0123456789\n" + "Static rule line.\n" * 10
    res, text = c.text("tokpin", {"prompt": prompt, "check": True})
    check("tokpin-check", "volatile" in text.lower() or "line 1" in text, text[:300])
    res, text = c.text("tokpin", {"prompt": prompt})
    check("tokpin-reorder", text.startswith("Static rule")
          and "tok-pin:volatile" in text, text[:300])
    blk = "repeated dump " + "x" * 200
    res, text = c.text("tokdedup", {"text": blk + "\n\nunique\n\n" + blk + "\n"})
    check("tokdedup-tombstone", not res["isError"]
          and "duplicate of block 1" in text and text.count(blk) == 1, text[:300])

    # tokread / tokskel / tokslice / tokgrep / tokcount / tokstate
    res, text = c.text("tokskel", {"files": [str(repo / "src" / "arena.rs")]})
    check("tokskel-sig", not res["isError"] and "arena_reset" in text, text[:300])
    res, text = c.text("tokslice", {"path": str(repo / "src" / "arena.rs"), "symbol": "arena_reset"})
    check("tokslice-exact", not res["isError"] and "reset_to" in text, text[:300])
    res, text = c.text("tokgrep", {"pattern": "arena_reset", "paths": [str(repo)]})
    check("tokgrep-grouped", not res["isError"] and "arena.rs" in text, text[:300])
    res, text = c.text("tokcount", {"text": "fn main() { print(1) }", "json": True})
    check("tokcount-json", not res["isError"] and json.loads(text)["est_tokens"] > 0, text[:300])
    sf = str(repo / ".tokstate-test")
    c.text("tokstate", {"action": "init", "file": sf})
    c.text("tokstate", {"action": "next", "file": sf, "text": "ship it"})
    res, text = c.text("tokstate", {"action": "show", "file": sf})
    check("tokstate-show", not res["isError"] and "ship it" in text, text[:300])
    res, text = c.text("tokread", {"path": str(repo / "src" / "main.rs"), "state": str(repo / "readstate")})
    check("tokread-first", not res["isError"] and "arena_reset" in text, text[:300])
    res, text = c.text("tokread", {"path": str(repo / "src" / "main.rs"), "state": str(repo / "readstate")})
    check("tokread-stub", not res["isError"] and "unchanged" in text and len(text) < 300, text[:300])


    # tokfmt / toklint / tokdeps / tokbench / tokdoc / toksemdiff
    # (the six tools with no MCP integration test before)
    messy = td / "messy.tok"
    messy.write_text("fn  main() !io {\nprint(1)   \n}\n// TODO fix\n")
    res, text = c.text("tokfmt", {"files": [str(messy)]})
    check("tokfmt-stdout", not res["isError"]
          and "  print(1)" in text, text[:300])
    res, text = c.text("tokfmt", {"files": [str(messy)],
                                  "mode": "check"})
    check("tokfmt-check-names-file", not res["isError"]
          and "messy.tok" in text, text[:300])
    res, text = c.text("tokfmt", {"files": [str(messy)],
                                  "mode": "bogus"})
    check("tokfmt-bad-mode-iserror", res["isError"], text[:300])
    res, text = c.text("toklint", {"files": [str(messy)]})
    check("toklint-findings-normal", not res["isError"]
          and "trailing-ws" in text and "todo" in text, text[:300])
    clean = td / "clean.tok"
    clean.write_text("fn main() !io { print(1) }\n")
    res, text = c.text("toklint", {"files": [str(clean)]})
    check("toklint-clean", not res["isError"] and "todo" not in text,
          text[:300])
    lib = td / "lib.tok"
    lib.write_text("// greet someone\n"
                   "fn greet(name:[]u8) -> []u8 { ret name }\n")
    app = td / "app.tok"
    app.write_text('use "lib.tok"\n'
                   'fn main() !io { print(greet("hi")) }\n')
    res, text = c.text("tokdeps", {"files": [str(app), str(lib)]})
    check("tokdeps-edges", not res["isError"]
          and "app.tok -> lib.tok" in text and "cycles: 0" in text,
          text[:300])
    cyc_a = td / "cyc_a.tok"
    cyc_b = td / "cyc_b.tok"
    cyc_a.write_text('use "cyc_b.tok"\nfn a() -> i64 { ret 1 }\n')
    cyc_b.write_text('use "cyc_a.tok"\nfn b() -> i64 { ret 2 }\n')
    res, text = c.text("tokdeps", {"files": [str(cyc_a), str(cyc_b)]})
    check("tokdeps-cycle-reported", not res["isError"]
          and "cycles: 0" not in text, text[:300])
    res, text = c.text("tokbench", {"command": ["true"], "runs": 3})
    check("tokbench-json", not res["isError"]
          and "median" in text.lower(), text[:300])
    res, text = c.text("tokbench", {"command": [], "runs": 3})
    check("tokbench-empty-command-iserror", res["isError"], text[:300])
    res, text = c.text("tokdoc", {"files": [str(lib)]})
    check("tokdoc-sigs", not res["isError"]
          and "fn greet(name:[]u8) -> []u8" in text
          and "greet someone" in text, text[:300])
    res, text = c.text("tokdoc", {"files": [str(lib)], "llms": True})
    check("tokdoc-llms", not res["isError"]
          and text.startswith("# tokdoc"), text[:300])
    lib2 = td / "lib2.tok"
    lib2.write_text("fn greet(name:[]u8) -> []u8 { ret name }\n"
                    "fn extra() -> i64 { ret 1 }\n")
    res, text = c.text("toksemdiff", {"old": str(lib),
                                      "new": str(lib2)})
    check("toksemdiff-added", not res["isError"]
          and "extra" in text and "added" in text.lower(),
          text[:300])
    res, text = c.text("toksemdiff", {"old": str(lib),
                                      "new": str(lib)})
    check("toksemdiff-identical", not res["isError"], text[:300])
    res, text = c.text("tokfmt", {"files": ["/nonexistent-xyz.tok"]})
    check("tokfmt-missing-file-iserror", res["isError"], text[:300])

    # tok_compile both targets + error
    src = 'fn main() !io {\n  print("hello from tok\\n")\n}\n'
    res, text = c.text("tok_compile", {"source": src, "target": "x86_64"})
    check("tok-compile-x86", not res["isError"] and "tok_main" in text,
          text[:300])
    res, text = c.text("tok_compile", {"source": src, "target": "riscv",
                                       "opt": False})
    check("tok-compile-riscv-noopt",
          not res["isError"] and ".section" in text, text[:300])
    res, text = c.text("tok_compile", {"source": "fn main() { print(1) }"})
    check("tok-compile-error-iserror", res["isError"] and "line" in text.lower(),
          text[:300])

    # tok_run success, trap, timeout
    res, text = c.text("tok_run", {"source": src})
    check("tok-run", not res["isError"] and "hello from tok" in text
          and res["structuredContent"]["exit_code"] == 0, text[:300])
    res, text = c.text("tok_run", {"source":
                       "fn main() !io {\n  xs := [1, 2]\n  print(xs[5])\n}\n"})
    check("tok-run-trap", res["isError"] and "trap" in text.lower(), text[:300])
    res, text = c.text("tok_run", {"source":
                       "fn main() !io {\n  for true { }\n}\n",
                       "timeout_seconds": 1})
    check("tok-run-timeout", res["isError"]
          and res["structuredContent"]["timed_out"], text[:300])

    # nested slices through tok_run (string table)
    res, text = c.text("tok_run", {"source":
                       'fn main() !io { xs := ["ada", "grace"];'
                       ' print(xs[1]); print(" ");'
                       ' print(len(xs)) }'})
    check("tok-run-nested-slices", not res["isError"]
          and "grace 2" in text, text[:300])

    # tok_reference
    res, text = c.text("tok_reference", {})
    check("tok-reference-toc", not res["isError"] and "Grammar" in text,
          text[:300])
    res, text = c.text("tok_reference", {"topic": "arena reset"})
    check("tok-reference-arena", not res["isError"]
          and "arena" in text.lower(), text[:300])
    res, text = c.text("tok_reference", {"topic": "nested slices"})
    check("tok-reference-nested-slices", not res["isError"]
          and "[][]u8" in text, text[:300])
    res, text = c.text("tok_reference", {"topic": "zzqq nonexistent"})
    check("tok-reference-no-match", res["isError"])

    # unknown tool is a protocol error, server survives
    r = c.request("tools/call", {"name": "nope", "arguments": {}})
    check("unknown-tool", r["error"]["code"] == -32602, str(r))
    r = c.request("ping")
    check("server-alive-after-errors", r.get("result") == {})
    c.close()

    # allowlist enforcement
    c2 = Client({"TOK_MCP_ROOTS": str(repo)})
    c2.request("initialize", {"protocolVersion": "2024-11-05",
                              "capabilities": {}, "clientInfo": {}})
    res, text = c2.text("tokpack", {"dir": str(LANG), "budget": 500})
    check("roots-allowlist-blocks", res["isError"]
          and "allowlist" in text, text[:300])
    res, text = c2.text("tokpack", {"dir": str(repo), "budget": 500,
                                    "query": "arena"})
    check("roots-allowlist-allows", not res["isError"], text[:300])
    c2.close()

print(f"\n{checks - len(fails)}/{checks} checks passed")
sys.exit(1 if fails else 0)
