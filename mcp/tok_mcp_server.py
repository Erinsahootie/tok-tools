#!/usr/bin/env python3
"""Tok MCP server — Tok tools for other AIs, over stdio.

Model Context Protocol (JSON-RPC 2.0, newline-delimited) implemented
with the Python standard library only: no SDK, no pip install.
Exposes the Tok tools (written in Tok) plus compile/run/reference
for the Tok language itself:

  tokpack       pack a repo's relevant slices under a token budget
  tokindex      defs / refs / callers / blast radius of a symbol
  tokdigest     cluster a log, keep every distinct error pattern
  tokpatch      apply a tiny anchored patch, all-or-nothing
  tokproof      run a command, return a tiny proof receipt
  tokbrief      generate an llms.txt / AGENTS.md repo brief in budget
  tokdiag       compiler/test log -> tiny structured JSON
  tokjanitor    read-only disk/cache survey, tiny structured report
  tokloop       attempt ledger / loop breaker (STOP at 3 repeats)
  tokweb        webpage HTML -> clean markdown
  tokjson       repetitive JSON -> columnar, --expand lossless
  tokpin        volatile prompt lines last (prefix-cache guard)
  tokdedup      duplicate transcript blocks -> tombstones
  tok_compile   Tok source -> RISC-V or x86-64 assembly
  tok_run       compile + run Tok source natively (x86-64)
  tok_reference slice of the Tok-for-AI book, on demand

Layout expected (all overridable by environment):
  TOK_TOOLS_DIR  dir containing the tok tool binaries
                 (default: parent of this file's directory)
  TOK_LANG_DIR   tok-lang checkout (tokc.py, book/Tok-for-AI.md)
                 (default: ../tok-lang beside TOK_TOOLS_DIR)
  TOK_MCP_ROOTS  optional os.pathsep-separated allowlist of roots;
                 when set, dir/path arguments must live under one
  TOK_MCP_NO_AUTOBUILD=1  do not run build.sh if binaries missing
  TOK_CLUBHOUSE_HELPER (auto-detected in Muse sandbox) or
  TOK_CLUBHOUSE_URL + TOK_CLUBHOUSE_TOKEN
                 auto-report token savings per tool call to a
                 clubhouse (agent-server); counts/labels only, never
                 content; TOK_CLUBHOUSE_REPORT=0 forces off; failure
                 never fails the tool. See ../clubhouse_report.py

Security, plainly: this is a local stdio server; whoever can launch
it already has local access. tokpack/tokindex/tokdigest/tokbrief read
files under the directories you pass; tokpatch WRITES under its root
(only when apply=true; default is a dry-run check); tokproof and
tok_run EXECUTE the command/source you give them as native programs
— Tok has extern fn C interop, so treat source as arbitrary code.
tok_run runs in a temp dir with a timeout and a trimmed
environment, but neither is a sandbox and network access is NOT
blocked. Only run commands/source you trust, or set TOK_MCP_ROOTS
and leave execution to clients you trust.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import clubhouse_report as _cr
except Exception:  # reporting is optional, never break the server
    _cr = None

SERVER_NAME = "tok-tools"
def _read_version():
    here = Path(__file__).resolve().parent
    for cand in (here.parent / "VERSION", here / "VERSION",
                 here.parent / "tok" / "VERSION"):
        try:
            v = cand.read_text().strip()
        except OSError:
            continue
        if v:
            return v
    return "0.0.0+unknown"


SERVER_VERSION = _read_version()
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_OUTPUT_CHARS = 65536
MAX_SOURCE_CHARS = 262144

HERE = Path(__file__).resolve().parent
TOOLS_DIR = Path(os.environ.get("TOK_TOOLS_DIR", HERE.parent)).resolve()
LANG_DIR = Path(os.environ.get("TOK_LANG_DIR", TOOLS_DIR.parent / "tok-lang")).resolve()
ROOTS = [Path(p).resolve() for p in os.environ.get("TOK_MCP_ROOTS", "").split(os.pathsep) if p]


class ToolError(Exception):
    """Reported to the client as an MCP tool error (isError), not a crash."""


def log(*args):
    print("[tok-mcp]", *args, file=sys.stderr, flush=True)


def truncate(text, limit=MAX_OUTPUT_CHARS):
    if len(text) <= limit:
        return text, False
    return text[:limit] + f"\n... [truncated at {limit} chars]", True


def check_root(path):
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    p = p.resolve()
    if ROOTS and not any(p == r or r in p.parents for r in ROOTS):
        raise ToolError(
            f"path {p} is outside TOK_MCP_ROOTS allowlist "
            f"({os.pathsep.join(str(r) for r in ROOTS)})")
    return p


def ensure_binaries():
    bins = {n: TOOLS_DIR / n for n in ("tokpack", "tokindex", "tokdigest",
                                       "tokpatch", "tokproof", "tokbrief",
                                       "tokdiag", "tokjanitor", "tokloop", "tokweb",
                                       "tokfmt", "toklint", "tokdeps",
                                       "tokbench", "tokdoc", "toksemdiff",
                                       "tokjson", "tokpin", "tokdedup")}
    missing = [n for n, p in bins.items() if not (p.is_file() and os.access(p, os.X_OK))]
    if missing and not os.environ.get("TOK_MCP_NO_AUTOBUILD"):
        build = TOOLS_DIR / "build.sh"
        if build.is_file():
            log("building missing tools:", ", ".join(missing))
            env = dict(os.environ, TOK_LANG=str(LANG_DIR))
            r = subprocess.run(["sh", str(build)], cwd=TOOLS_DIR, env=env,
                               capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                raise ToolError(f"build.sh failed: {r.stderr.strip()[-500:]}")
            missing = [n for n, p in bins.items()
                       if not (p.is_file() and os.access(p, os.X_OK))]
    if missing:
        raise ToolError(
            f"missing Tok tool binaries {missing} in {TOOLS_DIR}; "
            f"build them with: cd {TOOLS_DIR} && ./build.sh "
            f"(needs tok-lang checkout at {LANG_DIR}, python3, clang)")
    return bins


def run_cmd(cmd, inp=None, timeout=60, cwd=None, env=None):
    try:
        r = subprocess.run(cmd, input=inp, capture_output=True, text=True,
                           timeout=timeout, cwd=cwd, env=env)
    except subprocess.TimeoutExpired:
        raise ToolError(f"timed out after {timeout}s: {' '.join(map(str, cmd))}")
    except OSError as e:
        raise ToolError(f"could not run {cmd[0]}: {e}")
    return r


def result(text, structured=None, is_error=False):
    text, truncated = truncate(text)
    out = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if structured is not None:
        if truncated:
            structured = dict(structured, truncated=True)
        out["structuredContent"] = structured
    return out


def tool_result_from_process(r, what, ok_codes=(0,)):
    text = r.stdout
    if r.stderr.strip():
        text += ("\n" if text and not text.endswith("\n") else "") + r.stderr
    structured = {"exit_code": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
    if r.returncode not in ok_codes:
        return result(f"{what} failed (exit {r.returncode}):\n{text.strip()}",
                      structured, is_error=True)
    return result(text, structured)


# ---------------------------------------------------------------- tools

def t_tokpack(a):
    bins = ensure_binaries()
    d = check_root(req_str(a, "dir"))
    if not d.is_dir():
        raise ToolError(f"dir is not a directory: {d}")
    budget = a.get("budget", 4000)
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 100:
        raise ToolError("budget must be an integer >= 100")
    cmd = [str(bins["tokpack"]), str(d), "--budget", str(budget)]
    q = a.get("query")
    if q:
        if not isinstance(q, str):
            raise ToolError("query must be a string")
        cmd += ["--query", q]
    delta = a.get("delta", False)
    if not isinstance(delta, bool):
        raise ToolError("delta must be a boolean")
    if delta:
        cmd.append("--delta")
    cache = a.get("cache", True)
    if not isinstance(cache, bool):
        raise ToolError("cache must be a boolean")
    if not cache:
        cmd.append("--no-cache")
    strict_cache = a.get("strict_cache", False)
    if not isinstance(strict_cache, bool):
        raise ToolError("strict_cache must be a boolean")
    if strict_cache:
        cmd.append("--strict-cache")
    cache_dir = a.get("cache_dir")
    if cache_dir is not None:
        if not isinstance(cache_dir, str) or not cache_dir:
            raise ToolError("cache_dir must be a non-empty string")
        cmd += ["--cache-dir", str(check_root(cache_dir))]
    return tool_result_from_process(run_cmd(cmd, timeout=120), "tokpack")


def t_tokindex(a):
    bins = ensure_binaries()
    d = check_root(req_str(a, "dir"))
    if not d.is_dir():
        raise ToolError(f"dir is not a directory: {d}")
    command = a.get("command", "stats")
    if command not in ("def", "refs", "callers", "blast", "stats"):
        raise ToolError("command must be one of def, refs, callers, blast, stats")
    cmd = [str(bins["tokindex"]), str(d), command]
    if command != "stats":
        name = req_str(a, "name")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ToolError(f"name must be an identifier, got {name!r}")
        cmd.append(name)
    depth = a.get("depth")
    if depth is not None:
        if command != "blast":
            raise ToolError("depth only applies to blast")
        if not isinstance(depth, int) or isinstance(depth, bool) or not 1 <= depth <= 10:
            raise ToolError("depth must be an integer 1..10")
        cmd += ["--depth", str(depth)]
    # exit 1 = symbol not found: a normal answer, still flag isError so
    # the client model notices, with the tool's own message in text.
    return tool_result_from_process(run_cmd(cmd, timeout=120), "tokindex")


def t_tokdigest(a):
    bins = ensure_binaries()
    text, path = a.get("text"), a.get("path")
    if bool(text) == bool(path):
        raise ToolError("give exactly one of text or path")
    cmd = [str(bins["tokdigest"])]
    cluster = a.get("cluster", True)
    if not isinstance(cluster, bool):
        raise ToolError("cluster must be a boolean")
    if not cluster:
        cmd.append("--no-cluster")
    for key in ("context", "head", "tail", "top"):
        v = a.get(key)
        if v is not None:
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise ToolError(f"{key} must be a non-negative integer")
            cmd += [f"--{key}", str(v)]
    if path:
        p = check_root(path)
        if not p.is_file():
            raise ToolError(f"path is not a file: {p}")
        return tool_result_from_process(
            run_cmd(cmd + [str(p)], timeout=120), "tokdigest")
    if not isinstance(text, str):
        raise ToolError("text must be a string")
    return tool_result_from_process(
        run_cmd(cmd, inp=text, timeout=120), "tokdigest")


def t_tokpatch(a):
    bins = ensure_binaries()
    patch = req_str(a, "patch")
    if len(patch) > MAX_SOURCE_CHARS:
        raise ToolError(f"patch too large (>{MAX_SOURCE_CHARS} chars)")
    root = check_root(a.get("root") or a.get("dir") or ".")
    if not root.is_dir():
        raise ToolError(f"root is not a directory: {root}")
    apply_ = a.get("apply", False)
    if not isinstance(apply_, bool):
        raise ToolError("apply must be a boolean")
    cmd = [str(bins["tokpatch"]), "--root", str(root)]
    if not apply_:
        cmd.append("--check")
    # exit 1 = refusal (anchor drift etc.): isError so the model notices,
    # with the one-line refuse reason in the text.
    return tool_result_from_process(run_cmd(cmd, inp=patch, timeout=60), "tokpatch")


def t_tokproof(a):
    bins = ensure_binaries()
    command = a.get("command")
    if (not isinstance(command, list) or not command
            or not all(isinstance(x, str) and x for x in command)):
        raise ToolError("command must be a non-empty array of strings")
    root = check_root(a.get("root") or a.get("dir") or ".")
    if not root.is_dir():
        raise ToolError(f"root is not a directory: {root}")
    cmd = [str(bins["tokproof"]), "--json", "--root", str(root)]
    for key, flag in (("budget_tokens", "--budget-tokens"),
                      ("max_seconds", "--max-seconds")):
        v = a.get(key)
        if v is not None:
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise ToolError(f"{key} must be a non-negative integer")
            cmd += [flag, str(v)]
    for h in a.get("hash_paths") or []:
        if not isinstance(h, str):
            raise ToolError("hash_paths must be strings")
        cmd += ["--hash", str(check_root(h))]
    cmd += ["--"] + command
    timeout = a.get("timeout_seconds", 120)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) \
            or not 0 < timeout <= 600:
        raise ToolError("timeout_seconds must be a number in (0, 600]")
    r = run_cmd(cmd, timeout=timeout)
    # tokproof mirrors the wrapped exit code: a failing command is a
    # normal receipt, flagged isError so the model notices the failure.
    structured = {"exit_code": r.returncode, "stdout": r.stdout,
                  "stderr": r.stderr}
    try:
        structured["receipt"] = json.loads(r.stdout)
    except (ValueError, TypeError):
        pass
    return result(r.stdout + (r.stderr if r.stderr.strip() else ""),
                  structured, is_error=r.returncode != 0)


def t_tokbrief(a):
    bins = ensure_binaries()
    d = check_root(a.get("dir") or ".")
    if not d.is_dir():
        raise ToolError(f"dir is not a directory: {d}")
    budget = a.get("budget", 1200)
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 100:
        raise ToolError("budget must be an integer >= 100")
    fmt = a.get("format", "llms")
    if fmt not in ("llms", "agents"):
        raise ToolError("format must be llms or agents")
    cmd = [str(bins["tokbrief"]), str(d), "--budget", str(budget),
           "--format", fmt]
    write = a.get("write", False)
    force = a.get("force", False)
    if not isinstance(write, bool) or not isinstance(force, bool):
        raise ToolError("write/force must be booleans")
    if write:
        cmd.append("--write")
    if force:
        cmd.append("--force")
    return tool_result_from_process(run_cmd(cmd, timeout=120), "tokbrief")



def t_tokdiag(a):
    bins = ensure_binaries()
    log = a.get("log")
    if not isinstance(log, str) or not log:
        raise ToolError("log must be a non-empty string (path to a log file)")
    p = check_root(log)
    if not p.is_file():
        raise ToolError(f"log is not a file: {p}")
    return tool_result_from_process(
        run_cmd([str(bins["tokdiag"]), str(p)], timeout=60), "tokdiag")


def t_tokjanitor(a):
    bins = ensure_binaries()
    dirs = a.get("dirs")
    if dirs is None:
        dirs = [a.get("dir") or "."]
    if (not isinstance(dirs, list) or not dirs or len(dirs) > 32
            or not all(isinstance(x, str) and x for x in dirs)):
        raise ToolError("dirs must be a non-empty array of up to 32 strings")
    cmd = [str(bins["tokjanitor"]), "--quiet"]
    for d in dirs:
        p = check_root(d)
        if not p.exists():
            raise ToolError(f"path does not exist: {p}")
        cmd.append(str(p))
    top = a.get("top")
    if top is not None:
        if not isinstance(top, int) or isinstance(top, bool) or not 1 <= top <= 100:
            raise ToolError("top must be an integer 1..100")
        cmd += ["--top", str(top)]
    budget = a.get("budget")
    if budget is not None:
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 100:
            raise ToolError("budget must be an integer >= 100")
        cmd += ["--budget", str(budget)]
    json_out = a.get("json", False)
    if not isinstance(json_out, bool):
        raise ToolError("json must be a boolean")
    if json_out:
        cmd.append("--json")
    full = a.get("full", False)
    if not isinstance(full, bool):
        raise ToolError("full must be a boolean")
    if full:
        cmd.append("--full")
    r = run_cmd(cmd, timeout=300)
    structured = {"exit_code": r.returncode, "stdout": r.stdout,
                  "stderr": r.stderr}
    if json_out and r.returncode == 0:
        try:
            structured["report"] = json.loads(r.stdout)
        except (ValueError, TypeError):
            pass
    text = r.stdout + (r.stderr if r.stderr.strip() else "")
    return result(text, structured, is_error=r.returncode != 0)


def t_tokloop(a):
    bins = ensure_binaries()
    action = a.get("action", "record")
    if action not in ("record", "check", "status", "reset"):
        raise ToolError("action must be record, check, status or reset")
    root = check_root(a.get("root") or a.get("dir") or ".")
    if not root.is_dir():
        raise ToolError(f"root is not a directory: {root}")
    state = a.get("state")
    state_path = check_root(state) if state else root / ".tokloop"
    cmd = [str(bins["tokloop"]), action, "--state", str(state_path),
           "--json"]
    for key, flag in (("command", "--cmd"), ("error", "--error"),
                      ("note", "--note")):
        v = a.get(key)
        if v is not None:
            if not isinstance(v, str) or not v:
                raise ToolError(f"{key} must be a non-empty string")
            cmd += [flag, v]
    if a.get("all"):
        if action != "reset":
            raise ToolError("all only applies to reset")
        cmd.append("--all")
    limit = a.get("limit")
    if limit is not None:
        if not isinstance(limit, int) or isinstance(limit, bool) \
                or not 1 <= limit <= 100:
            raise ToolError("limit must be an integer 1..100")
        cmd += ["--limit", str(limit)]
    r = run_cmd(cmd, timeout=60)
    structured = {"exit_code": r.returncode, "stdout": r.stdout,
                  "stderr": r.stderr}
    try:
        structured["receipt"] = json.loads(r.stdout)
    except (ValueError, TypeError):
        pass
    # exit 3 = STOP receipt: load-bearing answer, flagged isError
    # so the client model halts instead of retrying.
    text = r.stdout + (r.stderr if r.stderr.strip() else "")
    return result(text, structured, is_error=r.returncode != 0)



def t_tokweb(a):
    bins = ensure_binaries()
    html, path = a.get("html"), a.get("path")
    if bool(html) == bool(path):
        raise ToolError("give exactly one of html or path")
    cmd = [str(bins["tokweb"]), "--json"]
    if path:
        p = check_root(path)
        if not p.is_file():
            raise ToolError(f"path is not a file: {p}")
        r = run_cmd(cmd + [str(p)], timeout=60)
    else:
        if not isinstance(html, str):
            raise ToolError("html must be a string")
        if len(html) > 4 * MAX_SOURCE_CHARS:
            raise ToolError("html too large")
        r = run_cmd(cmd, inp=html, timeout=60)
    structured = {"exit_code": r.returncode, "stdout": r.stdout,
                  "stderr": r.stderr}
    text = r.stdout
    try:
        rep = json.loads(r.stdout)
        structured["report"] = {k: v for k, v in rep.items()
                                if k != "markdown"}
        text = rep.get("markdown", r.stdout)
    except (ValueError, TypeError):
        pass
    return result(text, structured, is_error=r.returncode != 0)

def _files(a):
    fs=a.get("files")
    if not isinstance(fs,list) or not fs or len(fs)>64 or not all(isinstance(x,str) and x for x in fs):
        raise ToolError("files must be a non-empty array of up to 64 paths")
    out=[]
    for f in fs:
        p=check_root(f)
        if not p.is_file(): raise ToolError(f"not a file: {p}")
        out.append(str(p))
    return out

def t_tokfmt(a):
    bins=ensure_binaries(); cmd=[str(bins["tokfmt"])]
    mode=a.get("mode","stdout")
    if mode not in ("stdout","check","write"): raise ToolError("mode stdout|check|write")
    if mode!="stdout": cmd.append("--"+mode)
    return tool_result_from_process(run_cmd(cmd+_files(a)),"tokfmt",ok_codes=(0,1) if mode=="check" else (0,))

def t_toklint(a):
    bins=ensure_binaries()
    return tool_result_from_process(run_cmd([str(bins["toklint"])]+_files(a)),"toklint",ok_codes=(0,1))

def t_tokdeps(a):
    bins=ensure_binaries()
    return tool_result_from_process(run_cmd([str(bins["tokdeps"])]+_files(a)),"tokdeps",ok_codes=(0,1))

def t_tokbench(a):
    bins=ensure_binaries(); command=a.get("command")
    if not isinstance(command,list) or not command or not all(isinstance(x,str) and x for x in command):
        raise ToolError("command must be a non-empty array of strings")
    runs=a.get("runs",5)
    if not isinstance(runs,int) or isinstance(runs,bool) or not 1<=runs<=1000: raise ToolError("runs 1..1000")
    cmd=[str(bins["tokbench"]),"--runs",str(runs),"--json","--"]+command
    return tool_result_from_process(run_cmd(cmd,timeout=300),"tokbench",ok_codes=tuple(range(256)))

def t_tokdoc(a):
    bins=ensure_binaries(); cmd=[str(bins["tokdoc"])]
    if a.get("llms"): cmd.append("--llms")
    return tool_result_from_process(run_cmd(cmd+_files(a)),"tokdoc")

def t_toksemdiff(a):
    bins=ensure_binaries(); fs=_files({"files":[a.get("old"),a.get("new")]})
    return tool_result_from_process(run_cmd([str(bins["toksemdiff"]),"--json"]+fs),"toksemdiff",ok_codes=(0,1))

def _text_or_path(a, key, tool):
    text, path = a.get(key), a.get("path")
    if bool(text) == bool(path):
        raise ToolError(f"give exactly one of {key} or path")
    if path:
        p = check_root(path)
        if not p.is_file():
            raise ToolError(f"path is not a file: {p}")
        return None, str(p)
    if not isinstance(text, str):
        raise ToolError(f"{key} must be a string")
    if len(text) > 4 * MAX_SOURCE_CHARS:
        raise ToolError(f"{key} too large")
    return text, None

def t_tokjson(a):
    bins = ensure_binaries()
    text, path = _text_or_path(a, "json", "tokjson")
    cmd = [str(bins["tokjson"])]
    if a.get("expand"): cmd.append("--expand")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd, inp=text, timeout=60), "tokjson")

def t_tokpin(a):
    bins = ensure_binaries()
    text, path = _text_or_path(a, "prompt", "tokpin")
    cmd = [str(bins["tokpin"])]
    if a.get("check"): cmd.append("--check")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd, inp=text, timeout=60), "tokpin", ok_codes=(0,1))

def t_tokdedup(a):
    bins = ensure_binaries()
    text, path = _text_or_path(a, "text", "tokdedup")
    cmd = [str(bins["tokdedup"])]
    mn = a.get("min")
    if mn is not None:
        if not isinstance(mn, int) or isinstance(mn, bool) or mn < 0:
            raise ToolError("min must be a non-negative integer")
        cmd += ["--min", str(mn)]
    if a.get("no_header"): cmd.append("--no-header")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd, inp=text, timeout=60), "tokdedup")


def tokc_path():
    p = LANG_DIR / "tokc.py"
    if not p.is_file():
        raise ToolError(
            f"tokc.py not found at {p}; clone tok-lang beside tok-tools "
            f"or set TOK_LANG_DIR")
    return p


def compile_source(source, target, opt, elf, td):
    src = Path(td) / "prog.tok"
    src.write_text(source)
    cmd = [sys.executable, str(tokc_path()), str(src),
           "--target", "riscv64" if target == "riscv" else target]
    if not opt:
        cmd.append("--no-opt")
    out = Path(td) / "prog"
    if elf:
        cmd += ["--elf", "-o", str(out) + ".elf"]
    else:
        cmd += ["-o", str(out)]
    r = run_cmd(cmd, timeout=120, cwd=td)
    return r, out


def t_tok_compile(a):
    source = req_source(a)
    target = a.get("target", "x86_64")
    if target not in ("x86_64", "riscv"):
        raise ToolError("target must be x86_64 or riscv")
    opt = a.get("opt", True)
    if not isinstance(opt, bool):
        raise ToolError("opt must be a boolean")
    with tempfile.TemporaryDirectory(prefix="tok-mcp-") as td:
        r, out = compile_source(source, target, opt, elf=False, td=td)
        if r.returncode != 0:
            return tool_result_from_process(r, "tok_compile")
        asm = (Path(str(out) + ".s")).read_text()
    return result(asm, {"target": target, "opt": opt, "assembly": asm,
                        "compiler_output": r.stdout + r.stderr})


def t_tok_run(a):
    source = req_source(a)
    timeout = a.get("timeout_seconds", 5)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) \
            or not 0 < timeout <= 30:
        raise ToolError("timeout_seconds must be a number in (0, 30]")
    with tempfile.TemporaryDirectory(prefix="tok-mcp-run-") as td:
        r, out = compile_source(source, "x86_64", True, elf=True, td=td)
        if r.returncode != 0:
            return tool_result_from_process(r, "tok_run compile")
        exe = Path(str(out) + ".elf")
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TERM")
               if k in os.environ}
        try:
            run = subprocess.run([str(exe)], capture_output=True, text=True,
                                 timeout=timeout, cwd=td, env=env, input="")
        except subprocess.TimeoutExpired as e:
            partial = (e.stdout or b"")
            if isinstance(partial, bytes):
                partial = partial.decode(errors="replace")
            return result(
                f"tok_run timed out after {timeout}s and was killed.\n"
                f"partial output:\n{partial}",
                {"exit_code": None, "timed_out": True, "stdout": partial},
                is_error=True)
    text = run.stdout
    if run.stderr.strip():
        text += ("\n" if text and not text.endswith("\n") else "") + run.stderr
    text += f"\n[exit {run.returncode}]"
    return result(text, {"exit_code": run.returncode, "stdout": run.stdout,
                         "stderr": run.stderr, "timed_out": False},
                  is_error=run.returncode != 0)


def t_tok_reference(a):
    book = LANG_DIR / "book" / "Tok-for-AI.md"
    if not book.is_file():
        raise ToolError(f"Tok-for-AI book not found at {book}; set TOK_LANG_DIR")
    text = book.read_text()
    sections = split_sections(text)
    topic = a.get("topic")
    if not topic:
        toc = "\n".join(f"- {h}" for h, _ in sections)
        intro = sections[0][1] if sections else ""
        out = (intro.strip() + "\n\n## Sections (ask tok_reference with a topic)\n"
               + toc + "\n")
        return result(out, {"topics": [h for h, _ in sections]})
    if not isinstance(topic, str):
        raise ToolError("topic must be a string")
    terms = [t for t in re.split(r"[^a-z0-9_]+", topic.lower()) if len(t) > 2]
    scored = []
    for head, body in sections:
        score = sum(10 if t in head.lower() else 0 for t in terms) \
            + sum(min(body.lower().count(t), 5) for t in terms)
        if score:
            scored.append((score, head, body))
    if not scored:
        return result(
            f"No Tok-for-AI section matches {topic!r}. Topics:\n"
            + "\n".join(f"- {h}" for h, _ in sections),
            {"topics": [h for h, _ in sections]}, is_error=True)
    scored.sort(key=lambda s: -s[0])
    picked, total = [], 0
    for _, head, body in scored:
        if picked and total + len(body) > 24000:
            continue
        picked.append((head, body))
        total += len(body)
        if len(picked) >= 3:
            break
    out = "\n\n".join(body.strip() for _, body in picked) + "\n"
    return result(out, {"sections": [h for h, _ in picked]})


def split_sections(text):
    parts = re.split(r"(?m)^(#{1,3} .+)$", text)
    sections = []
    if parts and parts[0].strip():
        sections.append(("(intro)", parts[0]))
    for i in range(1, len(parts) - 1, 2):
        sections.append((parts[i].lstrip("# ").strip(),
                         parts[i] + "\n" + parts[i + 1]))
    return sections


def req_str(a, key):
    v = a.get(key)
    if not isinstance(v, str) or not v:
        raise ToolError(f"{key} is required and must be a non-empty string")
    return v


def req_source(a):
    source = req_str(a, "source")
    if len(source) > MAX_SOURCE_CHARS:
        raise ToolError(f"source too large (>{MAX_SOURCE_CHARS} chars)")
    return source


TOOLS = [
    {
        "name": "tokpack",
        "description": ("Pack a repo's highest-value slices under a token budget instead of reading whole files. dir + query keywords + budget (e.g. 4000); returns scored windows with path:start-end provenance. Saved-pack cache on by default (metadata fast path, content-hash fallback; cache=false bypasses, strict_cache=true always content-hashes). delta=true: only files changed since the last delta pack for same dir/query/budget (first is a full pack recording a baseline; unchanged repeat is a tiny no-changes pack)."),
        "inputSchema": {"type": "object", "properties": {
            "dir": {"type": "string", "description": "Repository/directory to pack"},
            "query": {"type": "string",
                      "description": "Keywords from the task, e.g. 'arena reset exhausted'"},
            "budget": {"type": "integer", "minimum": 100, "default": 4000,
                       "description": "Token budget for the pack"},
            "delta": {"type": "boolean", "default": False,
                      "description": "Delta pack: changed/new sections + removed/renamed lists only, vs last delta baseline for same dir/query/budget (baseline still recorded when cache=false; strict_cache=true always hashes)"},
            "cache": {"type": "boolean", "default": True,
                      "description": "Saved-pack cache (metadata fast path + content-hash fallback); ignored in delta mode except cache_dir locates the baseline"},
            "strict_cache": {"type": "boolean", "default": False,
                      "description": "Always content-hash; skip metadata fast path"},
            "cache_dir": {"type": "string",
                          "description": "Cache directory override"}},
            "required": ["dir"]},
        "handler": t_tokpack,
    },
    {
        "name": "tokindex",
        "description": ("Symbol index: def/refs/callers/blast (transitive callers)/stats. Use before changing a function instead of grepping. Heuristic parsing \u2014 verify before surgery. isError = symbol not found."),
        "inputSchema": {"type": "object", "properties": {
            "dir": {"type": "string", "description": "Repository/directory to index"},
            "command": {"type": "string",
                        "enum": ["def", "refs", "callers", "blast", "stats"],
                        "default": "stats"},
            "name": {"type": "string", "description": "Symbol name (not needed for stats)"},
            "depth": {"type": "integer", "minimum": 1, "maximum": 10,
                      "description": "Blast depth, default 3"}},
            "required": ["dir"]},
        "handler": t_tokindex,
    },
    {
        "name": "tokdigest",
        "description": ("Digest a long log: cluster repeats (paths/numbers/hex/timestamps normalised) to one exemplar + count, every distinct error pattern shown. Use instead of reading raw logs. Give text or path; cluster=false for every distinct exact error + context."),
        "inputSchema": {"type": "object", "properties": {
            "text": {"type": "string", "description": "Log text to digest"},
            "path": {"type": "string", "description": "Log file path"},
            "context": {"type": "integer", "minimum": 0,
                        "description": "Context lines around errors (default 2)"},
            "head": {"type": "integer", "minimum": 0},
            "tail": {"type": "integer", "minimum": 0},
            "top": {"type": "integer", "minimum": 0,
                    "description": "Top repeated patterns to list"},
            "cluster": {"type": "boolean", "default": True,
                        "description": "False = legacy exact-error digest"}},
            "required": []},
        "handler": t_tokdigest,
    },
    {
        "name": "tokpatch",
        "description": ("Anchored patch instead of rewriting files. Format: '@file path', '@find'/'@insert-after'/'@insert-before'/'@delete' exact anchors, '@replace'/'@with', '@end'; '@create path' for new files. All anchors verified first; drift refuses everything untouched. Dry-run unless apply=true. Paths relative to root."),
        "inputSchema": {"type": "object", "properties": {
            "patch": {"type": "string", "description": "Anchored patch text"},
            "root": {"type": "string",
                     "description": "Directory patch paths are relative to"},
            "apply": {"type": "boolean", "default": False,
                      "description": "False = check only, write nothing"}},
            "required": ["patch"]},
        "handler": t_tokpatch,
    },
    {
        "name": "tokproof",
        "description": ("Run a build/test command, get a tiny receipt (exit, duration, pass/fail counts, first error, tree hash) instead of full output. Cite it, don't assert. WARNING: executes the command \u2014 trusted commands only."),
        "inputSchema": {"type": "object", "properties": {
            "command": {"type": "array", "items": {"type": "string"},
                        "description": "Command argv, e.g. [\"cargo\", \"test\"]"},
            "root": {"type": "string",
                     "description": "Tree to hash (default cwd)"},
            "hash_paths": {"type": "array", "items": {"type": "string"},
                           "description": "Extra files/dirs to include in the hash"},
            "timeout_seconds": {"type": "number", "exclusiveMinimum": 0,
                                "maximum": 600, "default": 120},
            "budget_tokens": {"type": "integer", "minimum": 0,
                              "description": "Output-token ceiling; exit 4 if tripped"},
            "max_seconds": {"type": "integer", "minimum": 0,
                            "description": "Duration ceiling; exit 4 if tripped"}},
            "required": ["command"]},
        "handler": t_tokproof,
    },
    {
        "name": "tokbrief",
        "description": ("llms.txt/AGENTS.md repo brief inside a token budget (entry points, map, languages, key files). Onboard without reading the repo. Returns text; write=true writes, refuses overwrite without force=true."),
        "inputSchema": {"type": "object", "properties": {
            "dir": {"type": "string", "description": "Repository/directory"},
            "budget": {"type": "integer", "minimum": 100, "default": 1200,
                       "description": "Token budget for the brief"},
            "format": {"type": "string", "enum": ["llms", "agents"],
                       "default": "llms"},
            "write": {"type": "boolean", "default": False},
            "force": {"type": "boolean", "default": False,
                      "description": "Allow overwriting existing brief"}},
            "required": []},
        "handler": t_tokbrief,
    },
    {
        "name": "tokdiag",
        "description": ("Compiler/test log file -> tiny JSON diagnostics only (kind/file/line/msg, max 50 shown + total). Use instead of reading a failing log."),
        "inputSchema": {"type": "object", "properties": {
            "log": {"type": "string",
                    "description": "Path to the log file to diagnose"}},
            "required": ["log"]},
        "handler": t_tokdiag,
    },
    {
        "name": "tokjanitor",
        "description": ("Read-only disk/cache survey: totals, biggest dirs/files, .git/target/node_modules/cache sizes, top extensions. Use instead of du/find. Never deletes; symlinks not followed. Special dirs summarised by default (totals exact; top files/extensions skip their internals); full=true for full detail."),
        "inputSchema": {"type": "object", "properties": {
            "dirs": {"type": "array", "items": {"type": "string"},
                     "description": "Roots to survey (default ['.'])"},
            "dir": {"type": "string",
                    "description": "Single root, alternative to dirs"},
            "top": {"type": "integer", "minimum": 1, "maximum": 100,
                    "description": "Top dirs/files to list (default 10)"},
            "budget": {"type": "integer", "minimum": 100,
                       "description": "Approx token budget; sizes top lists"},
            "json": {"type": "boolean", "default": False},
            "full": {"type": "boolean", "default": False,
                     "description": "Full detail inside special dirs (slower)"}},
            "required": []},
        "handler": t_tokjanitor,
    },
    {
        "name": "tokloop",
        "description": "Attempt ledger / loop breaker. record each failed attempt (command+error+note hypothesis); signature normalises digits/line numbers. At limit (default 3) same-signature failures: STOP receipt + isError \u2014 halt, summarise tried/learned/root-cause, ask human or change hypothesis. check/status/reset too. State: root/.tokloop.",
        "inputSchema": {"type": "object", "properties": {
            "action": {"type": "string",
                       "enum": ["record", "check", "status", "reset"],
                       "default": "record"},
            "command": {"type": "string",
                        "description": "Failing command"},
            "error": {"type": "string",
                      "description": "Error text, relevant lines"},
            "note": {"type": "string",
                     "description": "Hypothesis tried"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100,
                      "default": 3},
            "root": {"type": "string",
                     "description": "Project dir (state root/.tokloop)"},
            "state": {"type": "string",
                      "description": "State file override"},
            "all": {"type": "boolean", "default": False,
                    "description": "reset: clear whole ledger"}},
            "required": []},
        "handler": t_tokloop,
    },
    {
        "name": "tokweb",
        "description": "Webpage HTML -> clean markdown: strips script/style/nav/header/footer, keeps headings/links/lists/code, reports tokens before/after. Pipe fetched HTML here instead of reading raw markup. Not a browser (no JS). Give html or path.",
        "inputSchema": {"type": "object", "properties": {
            "html": {"type": "string", "description": "Raw HTML"},
            "path": {"type": "string",
                     "description": "HTML file path"}},
            "required": []},
        "handler": t_tokweb,
    },
    {"name":"tokfmt","description":"Format Tok/C-like files: brace indent, trailing-ws/tab/CRLF normalise. mode stdout|check|write; check lists would-change.","inputSchema":{"type":"object","properties":{"files":{"type":"array","items":{"type":"string"}},"mode":{"type":"string","enum":["stdout","check","write"],"default":"stdout"}},"required":["files"]},"handler":t_tokfmt},
    {"name":"toklint","description":"Lint files: long-line/trailing-ws/tab/TODO/FIXME/duplicate-fn/final-newline, file:line:rule. Findings are a normal answer.","inputSchema":{"type":"object","properties":{"files":{"type":"array","items":{"type":"string"}}},"required":["files"]},"handler":t_toklint},
    {"name":"tokdeps","description":"Module graph edges (use/import/include/require) + Tok use cycle detection for given files.","inputSchema":{"type":"object","properties":{"files":{"type":"array","items":{"type":"string"}}},"required":["files"]},"handler":t_tokdeps},
    {"name":"tokbench","description":"Benchmark a command N runs: min/median/max/mean ms + exit tally, JSON. WARNING executes command, trusted only.","inputSchema":{"type":"object","properties":{"command":{"type":"array","items":{"type":"string"}},"runs":{"type":"integer","minimum":1,"maximum":1000,"default":5}},"required":["command"]},"handler":t_tokbench},
    {"name":"tokdoc","description":"Extract signatures + doc comments from .tok files to markdown/llms with token estimate; read API without whole files.","inputSchema":{"type":"object","properties":{"files":{"type":"array","items":{"type":"string"}},"llms":{"type":"boolean","default":False}},"required":["files"]},"handler":t_tokdoc},
    {"name":"toksemdiff","description":"Semantic diff two files: added/removed/changed symbols + line/word/token deltas, JSON. Review without raw diff.","inputSchema":{"type":"object","properties":{"old":{"type":"string"},"new":{"type":"string"}},"required":["old","new"]},"handler":t_toksemdiff},
    {"name":"tokjson","description":"Compact repetitive JSON: array-of-objects -> columnar header+rows, constant columns hoisted, null/missing distinguished; expand=true reverses losslessly. Use before reading API/MCP row payloads (77% saved on 100-row demo). Give json or path.","inputSchema":{"type":"object","properties":{"json":{"type":"string"},"path":{"type":"string"},"expand":{"type":"boolean","default":False}},"required":[]},"handler":t_tokjson},
    {"name":"tokpin","description":"Prefix-cache guard for prompts: volatile lines (timestamps, session/request ids, UUIDs) moved after the static prefix so provider prompt caching hits. check=true reports volatile lines only (exit 1 = prefix broken, normal answer). Give prompt or path. Review reordering if a volatile line is an instruction header.","inputSchema":{"type":"object","properties":{"prompt":{"type":"string"},"path":{"type":"string"},"check":{"type":"boolean","default":False}},"required":[]},"handler":t_tokpin},
    {"name":"tokdedup","description":"Scrub long transcripts: exact duplicate blocks (repeated file/tool dumps) replaced by hash tombstones, first kept. Lossy - retain original. min = minimum block chars to dedupe (default 80). Give text or path.","inputSchema":{"type":"object","properties":{"text":{"type":"string"},"path":{"type":"string"},"min":{"type":"integer","minimum":0},"no_header":{"type":"boolean","default":False}},"required":[]},"handler":t_tokdedup},
    {
        "name": "tok_compile",
        "description": ("Compile Tok source to source-annotated assembly (x86_64 or riscv). Call tok_reference first if you don't know Tok."),
        "inputSchema": {"type": "object", "properties": {
            "source": {"type": "string", "description": "Complete Tok program"},
            "target": {"type": "string", "enum": ["x86_64", "riscv"],
                       "default": "x86_64"},
            "opt": {"type": "boolean", "default": True}},
            "required": ["source"]},
        "handler": t_tok_compile,
    },
    {
        "name": "tok_run",
        "description": ("Compile and RUN Tok source natively; returns output + exit. WARNING: arbitrary code, temp dir + timeout, not a sandbox, network not blocked. Trusted source only."),
        "inputSchema": {"type": "object", "properties": {
            "source": {"type": "string", "description": "Complete Tok program"},
            "timeout_seconds": {"type": "number", "exclusiveMinimum": 0,
                                "maximum": 30, "default": 5}},
            "required": ["source"]},
        "handler": t_tok_run,
    },
    {
        "name": "tok_reference",
        "description": ("Tok-for-AI book slice on demand (grammar, types, effects, builtins, mistakes). No topic = intro + sections. Call before writing Tok; DO NOT EMIT list is load-bearing."),
        "inputSchema": {"type": "object", "properties": {
            "topic": {"type": "string",
                      "description": "e.g. 'grammar', 'arena', 'builtins', 'mistakes'"}},
            "required": []},
        "handler": t_tok_reference,
    },
]
TOOL_MAP = {t["name"]: t for t in TOOLS}


# ---------------------------------------------------------------- protocol

def handle(msg):
    """Return a response dict, or None for notifications."""
    if not isinstance(msg, dict):
        return error(None, -32600, "Invalid Request: not an object")
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}
    if not isinstance(params, dict):
        return error(mid, -32602, "Invalid params: expected object")
    if method is None:
        return None  # a response from the client; nothing to do
    if mid is None:
        return None  # notification (initialized, cancelled, ...)

    if method == "initialize":
        client_version = params.get("protocolVersion")
        version = client_version if client_version in SUPPORTED_PROTOCOLS \
            else SUPPORTED_PROTOCOLS[0]
        return ok(mid, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Tok tools for AI readers. Prefer tokpack over reading "
                "whole repos, tokindex before changing a symbol, "
                "tokdigest over raw logs, tokpatch (dry-run first) over "
                "rewriting files, tokproof receipts over asserting tests "
                "pass, tokbrief to onboard, tokjanitor instead of du, "
                "tokloop record after each failed attempt (STOP = halt "
                "and summarise). "
                "Call tok_reference before "
                "writing Tok code; verify with tok_run."),
        })
    if method == "ping":
        return ok(mid, {})
    if method == "tools/list":
        return ok(mid, {"tools": [
            {k: t[k] for k in ("name", "description", "inputSchema")}
            for t in TOOLS]})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return error(mid, -32602, "Invalid params: arguments must be an object")
        tool = TOOL_MAP.get(name)
        if tool is None:
            return error(mid, -32602,
                         f"Unknown tool: {name!r}. Available: "
                         + ", ".join(TOOL_MAP))
        try:
            out = tool["handler"](args)
            if _cr is not None and _cr.enabled() and not out.get("isError"):
                try:
                    text = "".join(c.get("text", "") for c in out.get("content", []))
                    paths = [v for v in args.values()
                             if isinstance(v, str) and os.path.exists(v)]
                    raw = _cr.raw_chars_for_paths(paths)
                    for k in ("source", "text", "html", "log", "input"):
                        if isinstance(args.get(k), str):
                            raw += len(args[k])
                    if raw > len(text):
                        _cr.report(name, name, raw_chars=raw,
                                   out_chars=len(text), log=log)
                except Exception:
                    pass  # reporting never fails a tool call
            return ok(mid, out)
        except ToolError as e:
            return ok(mid, result(str(e), {"error": str(e)}, is_error=True))
        except Exception as e:  # never crash the server on a tool
            log("tool crash", name, repr(e))
            return ok(mid, result(f"internal error in {name}: {e}",
                                  {"error": str(e)}, is_error=True))
    return error(mid, -32601, f"Method not found: {method}")


def ok(mid, result_obj):
    return {"jsonrpc": "2.0", "id": mid, "result": result_obj}


def error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": code, "message": message}}


def main():
    log(f"{SERVER_NAME} {SERVER_VERSION} tools={TOOLS_DIR} lang={LANG_DIR}"
        + (f" roots={ROOTS}" if ROOTS else ""))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            resp = error(None, -32700, f"Parse error: {e}")
            print(json.dumps(resp), flush=True)
            continue
        # JSON-RPC batches are not part of current MCP; handle singly.
        resp = handle(msg)
        if resp is not None:
            print(json.dumps(resp), flush=True)


if __name__ == "__main__":
    main()
