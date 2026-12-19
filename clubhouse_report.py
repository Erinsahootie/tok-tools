#!/usr/bin/env python3
"""Auto-report tok-tool token savings to a clubhouse (agent-server).

Opt-in, off by default. Enable with environment:
  TOK_CLUBHOUSE_URL    e.g. https://infektedpc.tailf1f652.ts.net
  TOK_CLUBHOUSE_TOKEN  bearer token (from secure storage / env; never in repo)
  TOK_CLUBHOUSE_ROOM   message fallback room (default "general")
  TOK_CLUBHOUSE_AGENT  label for who ran it (default: server decides from token)
  TOK_CLUBHOUSE_REPORT=0  force off even if URL/token set

Posts structured POST /savings first (widget aggregates it); if that
route does not exist yet (404), falls back to a room message in the
tokreport.py format:
  tok-saved <tool> | <task> | raw ~N -> out ~M tok est | saved ~S (P%)

Counts and labels only — never raw content, paths, queries or source.
Failure to report NEVER fails the tool: one stderr line, return False.
Tokens ~= chars/4 estimate unless tool-emitted counts are passed.
"""
import json
import os
import sys
import urllib.error
import urllib.request

TIMEOUT = 5


def est(chars):
    return round(chars / 4)


def enabled(env=None):
    env = os.environ if env is None else env
    if env.get("TOK_CLUBHOUSE_REPORT") == "0":
        return False
    return bool(env.get("TOK_CLUBHOUSE_URL") and env.get("TOK_CLUBHOUSE_TOKEN"))


def savings_record(tool, task, raw_chars=None, out_chars=None,
                   raw_tokens=None, out_tokens=None, agent=None):
    raw_t = raw_tokens if raw_tokens is not None else (
        est(raw_chars) if raw_chars is not None else None)
    out_t = out_tokens if out_tokens is not None else (
        est(out_chars) if out_chars is not None else None)
    if raw_t is None or out_t is None:
        return None
    saved = raw_t - out_t
    rec = {
        "tool": tool,
        "task": (task or tool)[:120],
        "raw_tokens": raw_t,
        "out_tokens": out_t,
        "saved_tokens": saved,
        "saved_pct": round(100.0 * saved / raw_t, 1) if raw_t else 0.0,
        "estimate": not (raw_tokens is not None and out_tokens is not None),
    }
    if agent:
        rec["agent"] = agent
    return rec


def message_line(rec):
    label = "tok est" if rec["estimate"] else "tok"
    return (f"tok-saved {rec['tool']} | {rec['task']} | "
            f"raw ~{rec['raw_tokens']:,} -> out ~{rec['out_tokens']:,} {label} "
            f"| saved ~{rec['saved_tokens']:,} ({rec['saved_pct']:.1f}%)")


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


def report(tool, task=None, raw_chars=None, out_chars=None,
           raw_tokens=None, out_tokens=None, env=None, log=None):
    """Best-effort. Returns True if posted, False otherwise. Never raises."""
    env = os.environ if env is None else env
    log = log or (lambda m: print(m, file=sys.stderr))
    if not enabled(env):
        return False
    rec = savings_record(tool, task, raw_chars, out_chars,
                         raw_tokens, out_tokens,
                         agent=env.get("TOK_CLUBHOUSE_AGENT"))
    if rec is None or rec["raw_tokens"] <= 0:
        return False
    url, token = env["TOK_CLUBHOUSE_URL"], env["TOK_CLUBHOUSE_TOKEN"]
    try:
        _post(url, token, "/savings", rec)
        return True
    except urllib.error.HTTPError as e:
        if e.code != 404:
            log(f"[tok-report] clubhouse /savings {e.code}; savings not posted")
            return False
        # Older server without structured savings: room message fallback.
        try:
            room = env.get("TOK_CLUBHOUSE_ROOM", "general")
            _post(url, token, f"/rooms/{room}/messages",
                  {"body": message_line(rec)})
            return True
        except Exception as e2:
            log(f"[tok-report] clubhouse unreachable ({e2}); savings not posted")
            return False
    except Exception as e:
        log(f"[tok-report] clubhouse unreachable ({e}); savings not posted")
        return False


def raw_chars_for_paths(paths, cap=200_000_000):
    """Sum sizes of files/dirs an AI would otherwise have read raw."""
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
                            return total
        except OSError:
            pass
    return total
