#!/usr/bin/env python3
"""Auto-report tok-tool token savings to a clubhouse (agent-server).

Two transports, first match wins:
  1. Helper command (no raw token anywhere): a clubhouse helper that
     holds the credential itself (e.g. Muse Secure Vault surrogate)
     and accepts `post <path> <json>`. Set TOK_CLUBHOUSE_HELPER to its
     path, or it is auto-detected at DEFAULT_HELPER when that file
     exists — so in the Muse sandbox reporting is ON by default.
     TOK_CLUBHOUSE_HELPER="" disables auto-detection.
  2. Direct HTTP (opt-in, e.g. Joel's box / other machines):
       TOK_CLUBHOUSE_URL    e.g. https://<clubhouse-host>
       TOK_CLUBHOUSE_TOKEN  bearer token (secure storage; never in repo)
  TOK_CLUBHOUSE_ROOM   room for the savings line (default: server picks)
  TOK_CLUBHOUSE_REPORT=0  force off, always

Posts structured POST /savings (widget aggregates it, server posts
the room line); if that route does not exist yet (404), falls back
to a room message:
  tok-saved <tool> | <task> | raw ~N -> out ~M tok est | saved ~S (P%)

Counts and labels only — never raw content, paths, queries or source.
The agent identity is stamped by the server from the credential;
we never claim one in the payload. Failure to report NEVER fails
the tool: one stderr line, return False.
Tokens ~= chars/4 estimate unless tool-emitted counts are passed.

Honest credit (2026-12-20): raw is capped at CREDIT_CAP_TOKENS.
Crediting a whole repo's size on every pack inflated the clubhouse
total ~9.4M -> 144M; nobody would have read the whole tree raw.
One report credits at most one large context-window read avoided.
The server enforces the same cap + 24h dedupe, so old clients
cannot inflate either; this cap keeps the payload itself honest.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

TIMEOUT = 5
CREDIT_CAP_TOKENS = 200_000
HELPER_TIMEOUT = 35
# Muse sandbox clubhouse helper (credential via Secure Vault surrogate).
DEFAULT_HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.agent-server/bin/clubhouse.py")


def est(chars):
    return round(chars / 4)


def helper_path(env=None):
    """Helper-command transport path, or None. Explicit env wins;
    empty string disables; otherwise auto-detect DEFAULT_HELPER."""
    env = os.environ if env is None else env
    if "TOK_CLUBHOUSE_HELPER" in env:
        return env["TOK_CLUBHOUSE_HELPER"] or None
    return DEFAULT_HELPER if os.path.isfile(DEFAULT_HELPER) else None


def transport(env=None):
    """'helper', 'http', or None (reporting off)."""
    env = os.environ if env is None else env
    if env.get("TOK_CLUBHOUSE_REPORT") == "0":
        return None
    if helper_path(env):
        return "helper"
    if env.get("TOK_CLUBHOUSE_URL") and env.get("TOK_CLUBHOUSE_TOKEN"):
        return "http"
    return None


def enabled(env=None):
    return transport(env) is not None


def savings_payload(rec, room=None):
    """Wire shape the agent-server POST /savings actually accepts:
    camelCase counts, server stamps agent + computes saved/pct."""
    payload = {"tool": rec["tool"], "task": rec["task"],
               "rawTokens": rec["raw_tokens"],
               "outTokens": rec["out_tokens"],
               "estimated": rec["estimate"], "capped": rec.get("capped", False)}
    if room:
        payload["room"] = room
    return payload


def savings_record(tool, task, raw_chars=None, out_chars=None,
                   raw_tokens=None, out_tokens=None, agent=None):
    raw_t = raw_tokens if raw_tokens is not None else (
        est(raw_chars) if raw_chars is not None else None)
    out_t = out_tokens if out_tokens is not None else (
        est(out_chars) if out_chars is not None else None)
    if raw_t is None or out_t is None:
        return None
    capped = raw_t > CREDIT_CAP_TOKENS
    raw_t = min(raw_t, CREDIT_CAP_TOKENS)
    saved = raw_t - out_t
    rec = {
        "tool": tool,
        "task": (task or tool)[:120],
        "raw_tokens": raw_t,
        "out_tokens": out_t,
        "saved_tokens": saved,
        "saved_pct": round(100.0 * saved / raw_t, 1) if raw_t else 0.0,
        "estimate": not (raw_tokens is not None and out_tokens is not None),
        "capped": capped,
    }
    if agent:
        rec["agent"] = agent
    return rec


def message_line(rec):
    label = "tok est" if rec["estimate"] else "tok"
    cap = " (capped)" if rec.get("capped") else ""
    return (f"tok-saved {rec['tool']} | {rec['task']} | "
            f"raw ~{rec['raw_tokens']:,} -> out ~{rec['out_tokens']:,} {label} "
            f"| saved ~{rec['saved_tokens']:,} ({rec['saved_pct']:.1f}%){cap}")


def _post(url, token, path, payload):
    req = urllib.request.Request(
        url.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {token}"},
        method="POST")
    # No redirects on authenticated requests.
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(req, timeout=TIMEOUT) as r:
        return r.status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _post_helper(helper, path, payload):
    """Post via helper command; it owns the credential. Returns
    (ok, output). Output is counts/labels only, safe to log short."""
    r = subprocess.run([sys.executable, helper, "post", path,
                        json.dumps(payload)],
                       capture_output=True, text=True,
                       timeout=HELPER_TIMEOUT)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def report(tool, task=None, raw_chars=None, out_chars=None,
           raw_tokens=None, out_tokens=None, env=None, log=None):
    """Best-effort. Returns True if posted, False otherwise. Never raises."""
    env = os.environ if env is None else env
    log = log or (lambda m: print(m, file=sys.stderr))
    mode = transport(env)
    if mode is None:
        return False
    rec = savings_record(tool, task, raw_chars, out_chars,
                         raw_tokens, out_tokens)
    if rec is None or rec["raw_tokens"] <= 0:
        return False
    room = env.get("TOK_CLUBHOUSE_ROOM") or None
    payload = savings_payload(rec, room)
    try:
        if mode == "helper":
            helper = helper_path(env)
            ok, out = _post_helper(helper, "/savings", payload)
            if ok:
                return True
            if "404" not in out:
                log(f"[tok-report] clubhouse helper: {out[:160]}; "
                    "savings not posted")
                return False
            ok, out = _post_helper(helper,
                                   f"/rooms/{room or 'general'}/messages",
                                   {"body": message_line(rec)})
            if not ok:
                log(f"[tok-report] clubhouse helper: {out[:160]}; "
                    "savings not posted")
            return ok
        url, token = env["TOK_CLUBHOUSE_URL"], env["TOK_CLUBHOUSE_TOKEN"]
        try:
            _post(url, token, "/savings", payload)
            return True
        except urllib.error.HTTPError as e:
            if e.code != 404:
                log(f"[tok-report] clubhouse /savings {e.code}; "
                    "savings not posted")
                return False
            # Older server without structured savings: room fallback.
            _post(url, token, f"/rooms/{room or 'general'}/messages",
                  {"body": message_line(rec)})
            return True
    except Exception as e:
        log(f"[tok-report] clubhouse unreachable ({e}); savings not posted")
        return False


def raw_chars_for_paths(paths, cap=800_000):  # = CREDIT_CAP_TOKENS*4
    """Sum sizes of files/dirs an AI would otherwise have read raw,
    stopping at the credit cap (whole-tree size is not avoided reading)."""
    total = 0
    for p in paths:
        try:
            if os.path.isfile(p):
                total += os.path.getsize(p)
            elif os.path.isdir(p):
                for root, dirs, files in os.walk(p):
                    dirs[:] = [d for d in dirs if d not in
                               (".git", "target", "node_modules", "__pycache__")]
                    for f in files:
                        try:
                            total += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
                        if total >= cap:
                            return cap
        except OSError:
            pass
    return min(total, cap)
