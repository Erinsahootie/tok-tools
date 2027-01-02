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
  tokread       re-read guard: unchanged stub, changed hunks
  tokskel       signatures + line ranges, bodies elided
  tokslice      one symbol's exact lines
  tokgrep       compact grouped/capped literal grep
  tokcount      calibrated token estimate + error bar
  tokstate      budget-capped handoff checkpoint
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


# Log a diagnostic line to stderr (stdout carries MCP JSON-RPC).
def log(*args):
    print("[tok-mcp]", *args, file=sys.stderr, flush=True)


# Truncate tool output to the character cap, reporting whether it was cut.
def truncate(text, limit=MAX_OUTPUT_CHARS):
    if len(text) <= limit:
        return text, False
    return text[:limit] + f"\n... [truncated at {limit} chars]", True


# Resolve a path and enforce the TOK_MCP_ROOTS allowlist when set.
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


# Build any missing Tok tool binaries before serving tool calls.
def ensure_binaries():
    bins = {n: TOOLS_DIR / n for n in ("tokpack", "tokindex", "tokdigest",
                                       "tokpatch", "tokproof", "tokbrief",
                                       "tokdiag", "tokjanitor", "tokloop", "tokweb",
                                       "tokfmt", "toklint", "tokdeps",
                                       "tokbench", "tokdoc", "toksemdiff",
                                       "tokjson", "tokpin", "tokdedup", "tokread", "tokskel",
                                       "tokslice", "tokgrep", "tokcount", "tokstate")}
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


# Run a subprocess with timeout/cwd/env and capture its output.
def run_cmd(cmd, inp=None, timeout=60, cwd=None, env=None):
    try:
        r = subprocess.run(cmd, input=inp, capture_output=True, text=True,
                           timeout=timeout, cwd=cwd, env=env)
    except subprocess.TimeoutExpired:
        raise ToolError(f"timed out after {timeout}s: {' '.join(map(str, cmd))}")
    except OSError as e:
        raise ToolError(f"could not run {cmd[0]}: {e}")
    return r


# Build an MCP tool result object from text and optional structured data.
def result(text, structured=None, is_error=False):
    text, truncated = truncate(text)
    out = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if structured is not None:
        if truncated:
            structured = dict(structured, truncated=True)
        out["structuredContent"] = structured
    return out


# Build an MCP tool result from a finished subprocess, flagging failures.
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

# MCP handler: pack a repository's relevant slices under a token budget.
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


# MCP handler: definitions, references, callers and blast radius of a symbol.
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


# MCP handler: cluster a log, keeping every distinct error pattern.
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


# MCP handler: apply anchored patch hunks (dry-run unless apply=true).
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


# MCP handler: run a command and return a tiny proof receipt.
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


# MCP handler: generate a repository brief in budget.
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



# MCP handler: compiler/test log to tiny structured JSON.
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


# MCP handler: read-only disk/cache survey, tiny structured report.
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


# MCP handler: attempt ledger / loop breaker.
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



# MCP handler: webpage HTML to clean markdown.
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

# MCP handler: whitespace/indent normaliser.
def t_tokfmt(a):
    bins=ensure_binaries(); cmd=[str(bins["tokfmt"])]
    mode=a.get("mode","stdout")
    if mode not in ("stdout","check","write"): raise ToolError("mode stdout|check|write")
    if mode!="stdout": cmd.append("--"+mode)
    return tool_result_from_process(run_cmd(cmd+_files(a)),"tokfmt",ok_codes=(0,1) if mode=="check" else (0,))

# MCP handler: tiny line linter.
def t_toklint(a):
    bins=ensure_binaries()
    return tool_result_from_process(run_cmd([str(bins["toklint"])]+_files(a)),"toklint",ok_codes=(0,1))

# MCP handler: dependency graph for given files.
def t_tokdeps(a):
    bins=ensure_binaries()
    return tool_result_from_process(run_cmd([str(bins["tokdeps"])]+_files(a)),"tokdeps",ok_codes=(0,1))

# MCP handler: run a command repeatedly, report timing statistics.
def t_tokbench(a):
    bins=ensure_binaries(); command=a.get("command")
    if not isinstance(command,list) or not command or not all(isinstance(x,str) and x for x in command):
        raise ToolError("command must be a non-empty array of strings")
    runs=a.get("runs",5)
    if not isinstance(runs,int) or isinstance(runs,bool) or not 1<=runs<=1000: raise ToolError("runs 1..1000")
    cmd=[str(bins["tokbench"]),"--runs",str(runs),"--json","--"]+command
    return tool_result_from_process(run_cmd(cmd,timeout=300),"tokbench",ok_codes=tuple(range(256)))

# MCP handler: Tok source to tiny API docs.
def t_tokdoc(a):
    bins=ensure_binaries(); cmd=[str(bins["tokdoc"])]
    if a.get("llms"): cmd.append("--llms")
    return tool_result_from_process(run_cmd(cmd+_files(a)),"tokdoc")

# MCP handler: semantic diff of two Tok files.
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

# MCP handler: schema-first JSON compactor, lossless expand.
def t_tokjson(a):
    bins = ensure_binaries()
    text, path = _text_or_path(a, "json", "tokjson")
    cmd = [str(bins["tokjson"])]
    if a.get("expand"): cmd.append("--expand")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd, inp=text, timeout=60), "tokjson")

# MCP handler: volatile prompt lines last (prefix-cache guard).
def t_tokpin(a):
    bins = ensure_binaries()
    text, path = _text_or_path(a, "prompt", "tokpin")
    cmd = [str(bins["tokpin"])]
    if a.get("check"): cmd.append("--check")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd, inp=text, timeout=60), "tokpin", ok_codes=(0,1))

# MCP handler: exact duplicate blocks to tombstones.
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


def _one_file(a,key="path"):
    return str(check_root(req_str(a,key)))

# MCP handler: re-read guard - unchanged stub, changed hunks.
def t_tokread(a):
    bins=ensure_binaries(); cmd=[str(bins["tokread"])]
    if a.get("force"): cmd.append("--force")
    if a.get("state"): cmd+=["--state",str(check_root(a["state"]))]
    cmd.append(_one_file(a))
    return tool_result_from_process(run_cmd(cmd),"tokread")

# MCP handler: signatures and line ranges, bodies elided.
def t_tokskel(a):
    bins=ensure_binaries()
    return tool_result_from_process(run_cmd([str(bins["tokskel"])]+_files(a)),"tokskel",ok_codes=(0,1))

# MCP handler: one symbol's exact lines.
def t_tokslice(a):
    bins=ensure_binaries()
    sym=req_str(a,"symbol")
    return tool_result_from_process(run_cmd([str(bins["tokslice"]),_one_file(a)+":"+sym]),"tokslice",ok_codes=(0,1))

# MCP handler: compact grouped/capped literal grep.
def t_tokgrep(a):
    bins=ensure_binaries(); cmd=[str(bins["tokgrep"])]
    if a.get("ignore_case"): cmd.append("--ignore-case")
    for k,flag in (("max_per_file","--max-per-file"),("max_files","--max-files"),("context","--context")):
        v=a.get(k)
        if v is not None:
            if not isinstance(v,int) or isinstance(v,bool) or v<0: raise ToolError(k+" non-negative int")
            cmd+=[flag,str(v)]
    cmd.append(req_str(a,"pattern"))
    paths=a.get("paths") or ["."]
    if not isinstance(paths,list) or not all(isinstance(x,str) and x for x in paths): raise ToolError("paths array")
    cmd+=[str(check_root(x)) for x in paths]
    return tool_result_from_process(run_cmd(cmd,timeout=120),"tokgrep",ok_codes=(0,1))

# MCP handler: calibrated token estimate with error bar.
def t_tokcount(a):
    bins=ensure_binaries(); cmd=[str(bins["tokcount"])]
    t=a.get("type","auto")
    if t not in ("code","json","prose","md","auto"): raise ToolError("type code|json|prose|md|auto")
    cmd+=["--type",t]
    if a.get("json"): cmd.append("--json")
    text,path=_text_or_path(a,"text","tokcount")
    if path: cmd.append(path)
    return tool_result_from_process(run_cmd(cmd,inp=text),"tokcount")

# MCP handler: budget-capped handoff checkpoint.
def t_tokstate(a):
    bins=ensure_binaries(); cmd=[str(bins["tokstate"])]
    action=a.get("action","show")
    if action not in ("show","init","set","add","next","clear"): raise ToolError("action show|init|set|add|next|clear")
    cmd.append(action)
    if a.get("file"): cmd+=["--file",str(check_root(a["file"]))]
    if action=="show" and a.get("budget") is not None:
        b=a["budget"]
        if not isinstance(b,int) or isinstance(b,bool) or b<30: raise ToolError("budget >=30")
        cmd+=["--budget",str(b)]
    if action=="set": cmd+=[req_str(a,"key"),req_str(a,"value")]
    if action=="add": cmd+=[req_str(a,"kind"),req_str(a,"text")]
    if action=="next": cmd.append(req_str(a,"text"))
    return tool_result_from_process(run_cmd(cmd),"tokstate",ok_codes=(0,1))

# Locate tokc.py for the compile/run/reference tools.
def tokc_path():
    p = LANG_DIR / "tokc.py"
    if not p.is_file():
        raise ToolError(
            f"tokc.py not found at {p}; clone tok-lang beside tok-tools "
            f"or set TOK_LANG_DIR")
    return p


# Compile Tok source to assembly in a temp directory via tokc.py.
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


# MCP handler: compile Tok source to RISC-V or x86-64 assembly.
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


# MCP handler: compile and run Tok source natively (x86-64).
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


# MCP handler: return a slice of the Tok reference on demand.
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


# Split reference text into headed sections for on-demand slices.
def split_sections(text):
    parts = re.split(r"(?m)^(#{1,3} .+)$", text)
    sections = []
    if parts and parts[0].strip():
        sections.append(("(intro)", parts[0]))
    for i in range(1, len(parts) - 1, 2):
        sections.append((parts[i].lstrip("# ").strip(),
                         parts[i] + "\n" + parts[i + 1]))
    return sections


# Required string argument from a tool call, or raise ToolError.
def req_str(a, key):
    v = a.get(key)
    if not isinstance(v, str) or not v:
        raise ToolError(f"{key} is required and must be a non-empty string")
    return v


# Required Tok source argument (inline or path) from a tool call.
def req_source(a):
    source = req_str(a, "source")
    if len(source) > MAX_SOURCE_CHARS:
        raise ToolError(f"source too large (>{MAX_SOURCE_CHARS} chars)")
    return source


TOOLS = [
    {"name":'tokpack',"description":'Pack repo slices by query, budgeted. Not one file: tokskel.',
     "inputSchema":{'type': 'object', 'properties': {'dir': {'type': 'string'}, 'query': {'type': 'string'}, 'budget': {'type': 'integer', 'minimum': 100, 'default': 4000}, 'delta': {'type': 'boolean', 'default': False}, 'cache': {'type': 'boolean', 'default': True}, 'strict_cache': {'type': 'boolean', 'default': False}, 'cache_dir': {'type': 'string'}}, 'required': ['dir']},"handler":t_tokpack},
    {"name":'tokindex',"description":'Symbol def/refs/callers/blast/stats. Not text search: tokgrep.',
     "inputSchema":{'type': 'object', 'properties': {'dir': {'type': 'string'}, 'command': {'type': 'string', 'enum': ['def', 'refs', 'callers', 'blast', 'stats'], 'default': 'stats'}, 'name': {'type': 'string'}, 'depth': {'type': 'integer', 'minimum': 1, 'maximum': 10}}, 'required': ['dir']},"handler":t_tokindex},
    {"name":'tokdigest',"description":'Digest log text/path: cluster repeats, keep errors. Not JSON: tokdiag.',
     "inputSchema":{'type': 'object', 'properties': {'text': {'type': 'string'}, 'path': {'type': 'string'}, 'context': {'type': 'integer', 'minimum': 0}, 'head': {'type': 'integer', 'minimum': 0}, 'tail': {'type': 'integer', 'minimum': 0}, 'top': {'type': 'integer', 'minimum': 0}, 'cluster': {'type': 'boolean', 'default': True}}, 'required': []},"handler":t_tokdigest},
    {"name":'tokpatch',"description":'Anchored patch, all-or-nothing. Dry-run unless apply.',
     "inputSchema":{'type': 'object', 'properties': {'patch': {'type': 'string'}, 'root': {'type': 'string'}, 'apply': {'type': 'boolean', 'default': False}}, 'required': ['patch']},"handler":t_tokpatch},
    {"name":'tokproof',"description":'Run cmd, receipt exit/counts/error/hash. Not timing: tokbench. Trusted.',
     "inputSchema":{'type': 'object', 'properties': {'command': {'type': 'array', 'items': {'type': 'string'}}, 'root': {'type': 'string'}, 'hash_paths': {'type': 'array', 'items': {'type': 'string'}}, 'timeout_seconds': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 600, 'default': 120}, 'budget_tokens': {'type': 'integer', 'minimum': 0}, 'max_seconds': {'type': 'integer', 'minimum': 0}}, 'required': ['command']},"handler":t_tokproof},
    {"name":'tokbrief',"description":'Whole-repo brief, budgeted. Not per-file: tokdoc. write saves.',
     "inputSchema":{'type': 'object', 'properties': {'dir': {'type': 'string'}, 'budget': {'type': 'integer', 'minimum': 100, 'default': 1200}, 'format': {'type': 'string', 'enum': ['llms', 'agents'], 'default': 'llms'}, 'write': {'type': 'boolean', 'default': False}, 'force': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokbrief},
    {"name":'tokdiag',"description":'Log file path -> tiny JSON diagnostics. Not prose digest: tokdigest.',
     "inputSchema":{'type': 'object', 'properties': {'log': {'type': 'string'}}, 'required': ['log']},"handler":t_tokdiag},
    {"name":'tokjanitor',"description":'Read-only disk/cache survey. Never deletes.',
     "inputSchema":{'type': 'object', 'properties': {'dirs': {'type': 'array', 'items': {'type': 'string'}}, 'dir': {'type': 'string'}, 'top': {'type': 'integer', 'minimum': 1, 'maximum': 100}, 'budget': {'type': 'integer', 'minimum': 100}, 'json': {'type': 'boolean', 'default': False}, 'full': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokjanitor},
    {"name":'tokloop',"description":'Failure ledger; STOP at 3 same. Not handoff: tokstate.',
     "inputSchema":{'type': 'object', 'properties': {'action': {'type': 'string', 'enum': ['record', 'check', 'status', 'reset'], 'default': 'record'}, 'command': {'type': 'string'}, 'error': {'type': 'string'}, 'note': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 3}, 'root': {'type': 'string'}, 'state': {'type': 'string'}, 'all': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokloop},
    {"name":'tokweb',"description":'HTML -> clean markdown. html or path. No JS.',
     "inputSchema":{'type': 'object', 'properties': {'html': {'type': 'string'}, 'path': {'type': 'string'}}, 'required': []},"handler":t_tokweb},
    {"name":'tokfmt',"description":'Reformat indent/ws. mode stdout|check|write. Not lint: toklint.',
     "inputSchema":{'type': 'object', 'properties': {'files': {'type': 'array', 'items': {'type': 'string'}}, 'mode': {'type': 'string', 'enum': ['stdout', 'check', 'write'], 'default': 'stdout'}}, 'required': ['files']},"handler":t_tokfmt},
    {"name":'toklint',"description":'Lint file:line:rule, never edits. Findings are normal.',
     "inputSchema":{'type': 'object', 'properties': {'files': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['files']},"handler":t_toklint},
    {"name":'tokdeps',"description":'Module edges + Tok use cycles. Not symbol callers: tokindex.',
     "inputSchema":{'type': 'object', 'properties': {'files': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['files']},"handler":t_tokdeps},
    {"name":'tokbench',"description":'Time cmd min/median/max ms. Not pass/fail: tokproof. Trusted only.',
     "inputSchema":{'type': 'object', 'properties': {'command': {'type': 'array', 'items': {'type': 'string'}}, 'runs': {'type': 'integer', 'minimum': 1, 'maximum': 1000, 'default': 5}}, 'required': ['command']},"handler":t_tokbench},
    {"name":'tokdoc',"description":'Per-.tok-file sigs+doc comments. Not repo brief: tokbrief.',
     "inputSchema":{'type': 'object', 'properties': {'files': {'type': 'array', 'items': {'type': 'string'}}, 'llms': {'type': 'boolean', 'default': False}}, 'required': ['files']},"handler":t_tokdoc},
    {"name":'toksemdiff',"description":'Symbol diff old vs new file + deltas. Not line diff.',
     "inputSchema":{'type': 'object', 'properties': {'old': {'type': 'string'}, 'new': {'type': 'string'}}, 'required': ['old', 'new']},"handler":t_toksemdiff},
    {"name":'tokjson',"description":'JSON rows -> columnar, const hoisted; expand reverses.',
     "inputSchema":{'type': 'object', 'properties': {'json': {'type': 'string'}, 'path': {'type': 'string'}, 'expand': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokjson},
    {"name":'tokpin',"description":'Volatile lines after static prompt (cache). check=report.',
     "inputSchema":{'type': 'object', 'properties': {'prompt': {'type': 'string'}, 'path': {'type': 'string'}, 'check': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokpin},
    {"name":'tokdedup',"description":'Duplicate blocks -> tombstones. Lossy; keep original.',
     "inputSchema":{'type': 'object', 'properties': {'text': {'type': 'string'}, 'path': {'type': 'string'}, 'min': {'type': 'integer', 'minimum': 0}, 'no_header': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokdedup},
    {"name":'tokread',"description":'Re-read: unchanged stub, changed hunks. First read: tokskel.',
     "inputSchema":{'type': 'object', 'properties': {'path': {'type': 'string'}, 'force': {'type': 'boolean', 'default': False}, 'state': {'type': 'string'}}, 'required': ['path']},"handler":t_tokread},
    {"name":'tokskel',"description":'Skeletons: sigs+ranges, bodies elided. Then tokslice.',
     "inputSchema":{'type': 'object', 'properties': {'files': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['files']},"handler":t_tokskel},
    {"name":'tokslice',"description":'One symbol exact lines. Map first: tokskel, not whole file.',
     "inputSchema":{'type': 'object', 'properties': {'path': {'type': 'string'}, 'symbol': {'type': 'string'}}, 'required': ['path', 'symbol']},"handler":t_tokslice},
    {"name":'tokgrep',"description":'Literal grep grouped/capped, not regex. Refs: tokindex.',
     "inputSchema":{'type': 'object', 'properties': {'pattern': {'type': 'string'}, 'paths': {'type': 'array', 'items': {'type': 'string'}}, 'max_per_file': {'type': 'integer', 'minimum': 0}, 'max_files': {'type': 'integer', 'minimum': 0}, 'context': {'type': 'integer', 'minimum': 0}, 'ignore_case': {'type': 'boolean', 'default': False}}, 'required': ['pattern']},"handler":t_tokgrep},
    {"name":'tokcount',"description":'Token estimate + error bar. Not a budget pack: tokpack.',
     "inputSchema":{'type': 'object', 'properties': {'text': {'type': 'string'}, 'path': {'type': 'string'}, 'type': {'type': 'string', 'enum': ['code', 'json', 'prose', 'md', 'auto'], 'default': 'auto'}, 'json': {'type': 'boolean', 'default': False}}, 'required': []},"handler":t_tokcount},
    {"name":'tokstate',"description":'Handoff checkpoint show/add/next. Not failure ledger: tokloop.',
     "inputSchema":{'type': 'object', 'properties': {'action': {'type': 'string', 'enum': ['show', 'init', 'set', 'add', 'next', 'clear'], 'default': 'show'}, 'file': {'type': 'string'}, 'budget': {'type': 'integer', 'minimum': 30}, 'key': {'type': 'string'}, 'value': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['decision', 'file', 'failure', 'note']}, 'text': {'type': 'string'}}, 'required': []},"handler":t_tokstate},
    {"name":'tok_compile',"description":'Tok -> asm only, no run. New to Tok? tok_reference first.',
     "inputSchema":{'type': 'object', 'properties': {'source': {'type': 'string'}, 'target': {'type': 'string', 'enum': ['x86_64', 'riscv'], 'default': 'x86_64'}, 'opt': {'type': 'boolean', 'default': True}}, 'required': ['source']},"handler":t_tok_compile},
    {"name":'tok_run',"description":'Compile+run Tok natively. Asm only: tok_compile. Trusted only.',
     "inputSchema":{'type': 'object', 'properties': {'source': {'type': 'string'}, 'timeout_seconds': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 30, 'default': 5}}, 'required': ['source']},"handler":t_tok_run},
    {"name":'tok_reference',"description":'Tok book slice by topic; none=contents. Read before writing Tok.',
     "inputSchema":{'type': 'object', 'properties': {'topic': {'type': 'string'}}, 'required': []},"handler":t_tok_reference},
]
TOOL_MAP = {t["name"]: t for t in TOOLS}


# ---------------------------------------------------------------- protocol

# Dispatch one MCP JSON-RPC message to its method handler.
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


# Build a JSON-RPC success response envelope.
def ok(mid, result_obj):
    return {"jsonrpc": "2.0", "id": mid, "result": result_obj}


# Build a JSON-RPC error response envelope.
def error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": code, "message": message}}


# Entry point: serve MCP over stdio until end of input.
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
